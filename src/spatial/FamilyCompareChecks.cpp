#include "nosp/spatial/FamilyCompareChecks.hpp"

#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/FamilyDatasetSchema.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <memory>
#include <numeric>
#include <sstream>

namespace nosp::spatial {

namespace {

const char* FamilyName(std::uint32_t id) {
    static const char* kNames[kLevelFamilies] = { "axis", "view_depth", "camera_frame", "free_oriented", "pca" };
    return id < kLevelFamilies ? kNames[id] : "unknown";
}

} // namespace

bool CheckFamilyWinnersGuard(const std::filesystem::path& dataset, std::span<const Triangle> tris,
                             FamilyGuardReport& out, std::string& err) {
    out = FamilyGuardReport{};
    DatasetHeader hdr{};
    std::vector<DatasetRecord> recs;
    if (!DatasetFile::Read(dataset, hdr, recs, &err)) {
        if (err.empty()) err = "cannot read dataset " + dataset.string();
        return false;
    }
    DatasetProvenance prov;
    if (!ReadProvenance(ProvenancePathFor(dataset), prov, &err)) return false;
    if (prov.triangleCount != tris.size()) {
        err = "mesh has " + std::to_string(tris.size()) + " triangles, the dataset was collected on " +
              std::to_string(prov.triangleCount);
        return false;
    }
    std::vector<camera::OrbitPose> poses;
    if (!RegenerateCollectorPoses(prov, poses, err)) return false;
    if (poses.size() != recs.size()) {
        err = "regenerated " + std::to_string(poses.size()) + " poses for " + std::to_string(recs.size()) + " records";
        return false;
    }
    std::vector<FamilyDescriptorRecord> desc;
    std::vector<ViewFamilyRecord> views;
    const std::filesystem::path famPath(dataset.string() + ".nospfam");
    const bool haveSidecar = std::filesystem::exists(famPath);
    if (haveSidecar && !FamilyDatasetFile::Read(famPath, desc, views, err)) return false;
    if (haveSidecar && views.size() != recs.size()) {
        err = "sidecar has " + std::to_string(views.size()) + " views, dataset " + std::to_string(recs.size());
        return false;
    }

    // Families exactly as collected (family 1's mode from the provenance token).
    std::vector<std::shared_ptr<ISplitFamily>> families;
    families.push_back(std::make_shared<AxisFamily>());
    for (const FamilyDescriptorRecord& d : desc) {
        std::shared_ptr<ISplitFamily> f = MakeSplitFamilyAsCollected(d.familyId, prov.splitFamilies);
        if (!f || f->CandidateCount() != d.candidateCount) {
            err = "family " + std::to_string(d.familyId) + " cannot be rebuilt with " +
                  std::to_string(d.candidateCount) + " candidates";
            return false;
        }
        families.push_back(std::move(f));
    }
    if (families[0]->CandidateCount() != kCandidateCount) {
        err = "axis family does not have the dataset's 153 candidates";
        return false;
    }

    const PcaFrame pca = ComputePcaFrame(tris);
    out.views = std::uint32_t(recs.size());
    out.minTriangleRatio = prov.minTriangleRatio;
    std::vector<FamilyCandidate> cand;
    std::vector<std::uint32_t> idx(tris.size());
    const std::uint32_t total = std::uint32_t(tris.size());
    for (std::size_t v = 0; v < recs.size(); ++v) {
        const FamilyContext ctx{ poses[v].camera, prov.sceneBounds, tris, &pca, prov.minTriangleRatio };
        for (std::size_t f = 0; f < families.size(); ++f) {
            std::uint32_t winner = 0;
            if (f == 0) {
                float best = std::numeric_limits<float>::infinity();
                bool any = false;
                for (std::uint32_t k = 0; k < kCandidateCount; ++k) {
                    const float c = recs[v].costVector[k];
                    if (std::isfinite(c) && c < best) { best = c; winner = k; any = true; }
                }
                if (!any) continue;
            } else {
                const FamilyViewSummary& s = views[v].entries[f - 1].summary;
                if (!s.valid) continue;
                winner = s.bestIndex;
            }
            cand.resize(families[f]->CandidateCount());
            families[f]->Generate(ctx, cand);
            if (winner >= cand.size()) {
                err = "view " + std::to_string(v) + ": " + families[f]->Name() + " winner index out of range";
                return false;
            }
            std::iota(idx.begin(), idx.end(), 0u);
            std::uint32_t left = 0;
            MeshSplitter::ClassifyTriangles(cand[winner].plane, tris, idx, left);
            ++out.winnersChecked;
            if (cand[winner].degenerate ||
                MeshSplitter::ValidateSplit(left, total - left, prov.minTriangleRatio) != SplitReject::None) {
                out.violations.push_back(GuardViolation{ std::uint32_t(v), families[f]->Name(), winner, left,
                                                         total - left });
            }
        }
    }
    return true;
}

std::string FormatFamilyGuardMarkdown(const FamilyGuardReport& r) {
    std::ostringstream os;
    char buf[200];
    os << "## Guard check\n\n";
    std::snprintf(buf, sizeof(buf),
                  "Every family's per-view winner re-classified at its regenerated pose against the %.0f %% "
                  "guard: %u winners over %u views, %zu violations.\n",
                  double(r.minTriangleRatio) * 100.0, r.winnersChecked, r.views, r.violations.size());
    os << buf;
    if (!r.violations.empty()) {
        os << "\n| view | family | candidate | left | right |\n|---:|---|---:|---:|---:|\n";
        const std::size_t shown = std::min<std::size_t>(r.violations.size(), 20);
        for (std::size_t i = 0; i < shown; ++i) {
            const GuardViolation& g = r.violations[i];
            std::snprintf(buf, sizeof(buf), "| %u | %s | %u | %u | %u |\n", g.view, g.family.c_str(), g.candidate,
                          g.leftCount, g.rightCount);
            os << buf;
        }
        if (shown < r.violations.size()) os << "\n(" << r.violations.size() - shown << " more not shown)\n";
    }
    return os.str();
}

bool ComputeHierLevelWins(const std::filesystem::path& hier, FamilyLevelWins& out, std::string& err) {
    out = FamilyLevelWins{};
    HierarchicalDatasetHeader hh{};
    std::vector<HierarchicalExportView> hviews;
    if (!HierarchicalDatasetFile::Read(hier, hh, hviews, &err)) {
        if (err.empty()) err = "cannot read " + hier.string();
        return false;
    }
    out.views = std::uint32_t(hviews.size());
    out.version = hh.version;
    for (const HierarchicalExportView& hv : hviews) {
        for (const LabelNode& n : hv.label.nodes) {
            if (n.isLeaf) continue;
            const std::size_t d = n.depth;
            if (out.internalNodes.size() <= d) {
                out.internalNodes.resize(d + 1, 0);
                out.wins.resize(d + 1, {});
                out.finite.resize(d + 1, {});
                out.gapSumPct.resize(d + 1, {});
            }
            ++out.internalNodes[d];
            if (n.familyId >= kLevelFamilies) {
                err = "node with unknown family id " + std::to_string(n.familyId);
                return false;
            }
            ++out.wins[d][n.familyId];
            if (hh.version < kHierDatasetVersionV2) continue; // v1: no per-family bests
            const float best = n.cost;
            if (!(std::isfinite(best) && best > 0.0f)) continue;
            for (std::uint32_t f = 0; f < kLevelFamilies; ++f) {
                const float c = n.perFamilyBestCost[f];
                if (!std::isfinite(c)) continue;
                ++out.finite[d][f];
                out.gapSumPct[d][f] += (double(c) - double(best)) / double(best) * 100.0;
            }
        }
    }
    return true;
}

std::string FormatFamilyLevelMarkdown(const FamilyLevelWins& w, const std::string& source) {
    std::ostringstream os;
    char buf[200];
    os << "## Per-level hierarchical wins\n\n";
    os << "Source: `" << source << "` (" << w.views << " views, .hier v" << w.version << "). A win is the family "
       << "the labeler chose at an internal node (first minimum across families).";
    if (w.version < kHierDatasetVersionV2) os << " Version 1 carries the axis family only.";
    os << "\n\n| depth | internal nodes |";
    for (std::uint32_t f = 0; f < kLevelFamilies; ++f) os << " " << FamilyName(f) << " wins |";
    os << "\n|---:|---:|";
    for (std::uint32_t f = 0; f < kLevelFamilies; ++f) os << "---:|";
    os << "\n";
    for (std::size_t d = 0; d < w.internalNodes.size(); ++d) {
        os << "| " << d << " | " << w.internalNodes[d] << " |";
        for (std::uint32_t f = 0; f < kLevelFamilies; ++f) {
            const double pct = w.internalNodes[d] ? 100.0 * double(w.wins[d][f]) / double(w.internalNodes[d]) : 0.0;
            std::snprintf(buf, sizeof(buf), " %u (%.1f %%) |", w.wins[d][f], pct);
            os << buf;
        }
        os << "\n";
    }
    if (w.version >= kHierDatasetVersionV2) {
        os << "\nMean gap of each family's best to the node best, over the nodes where it has a finite best "
              "(0 = it is the winner everywhere):\n\n| depth |";
        for (std::uint32_t f = 0; f < kLevelFamilies; ++f) os << " " << FamilyName(f) << " |";
        os << "\n|---:|";
        for (std::uint32_t f = 0; f < kLevelFamilies; ++f) os << "---:|";
        os << "\n";
        for (std::size_t d = 0; d < w.internalNodes.size(); ++d) {
            os << "| " << d << " |";
            for (std::uint32_t f = 0; f < kLevelFamilies; ++f) {
                if (w.finite[d][f] == 0) {
                    os << " n/a |";
                } else {
                    std::snprintf(buf, sizeof(buf), " +%.3f %% (%u) |", w.gapSumPct[d][f] / double(w.finite[d][f]),
                                  w.finite[d][f]);
                    os << buf;
                }
            }
            os << "\n";
        }
    }
    return os.str();
}

} // namespace nosp::spatial
