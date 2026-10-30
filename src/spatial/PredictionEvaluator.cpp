#include "nosp/spatial/PredictionEvaluator.hpp"

#include "nosp/camera/OrbitTrajectory.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/FamilyDatasetSchema.hpp"
#include "nosp/spatial/HeadroomEvaluator.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PredictionEvaluatorDetail.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <memory>
#include <sstream>

namespace nosp::spatial {

namespace {

bool ParseKeyValues(const std::string& s, std::map<std::string, float>& kv) {
    std::size_t start = 0;
    while (start < s.size()) {
        const std::size_t semi = s.find(';', start);
        const std::string item = s.substr(start, semi == std::string::npos ? std::string::npos : semi - start);
        const std::size_t eq = item.find('=');
        if (eq == std::string::npos) return false;
        char* end = nullptr;
        const float v = std::strtof(item.c_str() + eq + 1, &end);
        if (end == item.c_str() + eq + 1) return false;
        kv[item.substr(0, eq)] = v;
        if (semi == std::string::npos) break;
        start = semi + 1;
    }
    return true;
}

/// The family as the labels were collected (MakeSplitFamilyAsCollected).
std::shared_ptr<ISplitFamily> FamilyById(std::uint16_t id, const std::string& splitFamilies) {
    return MakeSplitFamilyAsCollected(id, splitFamilies);
}

} // namespace

namespace detail {

static double Percentile(std::vector<double> v, double q) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const double pos = q * double(v.size() - 1);
    const std::size_t lo = std::size_t(pos);
    const std::size_t hi = std::min(v.size() - 1, lo + 1);
    return v[lo] + (pos - double(lo)) * (v[hi] - v[lo]);
}

void ReportAcc::Add(ViewScore& s, const PredEvalOptions& opts, PredEvalReport& report) {
    s.eta = HeadroomEvaluator::ComputeEta(s.sahCostDataset, s.optCost, s.predCost);
    etas.push_back(double(s.eta));
    if (s.predCost > s.sahCostDataset) ++report.regressionCount;
    sumSahMinusPred += double(s.sahCostDataset) - s.predCost;
    sumSahMinusOpt += double(s.sahCostDataset) - s.optCost;
    sumPred += s.predCost;
    sumSah += s.sahCostDataset;
    sumOpt += s.optCost;
    const double headroom = s.sahCostDataset > 0.0f
                                ? (double(s.sahCostDataset) - s.optCost) / s.sahCostDataset * 100.0 : 0.0;
    if (headroom >= double(opts.minHeadroomPct)) etasB.push_back(double(s.eta));
}

void ReportAcc::Finish(PredEvalReport& report, std::size_t views, const PredEvalOptions& opts) const {
    report.views = std::uint32_t(views);
    if (!etas.empty()) {
        double sum = 0.0;
        for (const double e : etas) sum += e;
        report.meanEta = sum / double(etas.size());
        report.medianEta = Percentile(etas, 0.5);
        report.p10Eta = Percentile(etas, 0.1);
    }
    report.etaPooled = (sumSahMinusOpt != 0.0) ? sumSahMinusPred / sumSahMinusOpt : 0.0;
    report.costRatio = (sumSah > 0.0) ? sumPred / sumSah : 0.0;
    report.oracleCostRatio = (sumSah > 0.0) ? sumOpt / sumSah : 0.0;
    report.populationBViews = std::uint32_t(etasB.size());
    if (!etasB.empty()) {
        double sum = 0.0;
        for (const double e : etasB) sum += e;
        report.populationBMeanEta = sum / double(etasB.size());
    }
    report.gatePassed = report.views > 0 && report.etaPooled >= double(opts.requiredEta) && report.costRatio < 1.0;
}

PredEvalStatus LoadLabelContext(const std::filesystem::path& labels, std::span<const Triangle> tris,
                                LabelContext& lc, std::string& err) {
    if (!DatasetFile::Read(labels, lc.hdr, lc.recs, &err)) return PredEvalStatus::IoError;
    if (!ReadProvenance(ProvenancePathFor(labels), lc.prov, &err)) return PredEvalStatus::IoError;
    if (lc.prov.triangleCount != tris.size()) {
        err = "mesh has " + std::to_string(tris.size()) + " triangles, the labels were collected on " +
              std::to_string(lc.prov.triangleCount);
        return PredEvalStatus::IoError;
    }
    if (!RegenerateCollectorPoses(lc.prov, lc.poses, err)) return PredEvalStatus::IoError;
    if (lc.poses.size() != lc.recs.size()) {
        err = "regenerated " + std::to_string(lc.poses.size()) + " poses for " + std::to_string(lc.recs.size()) +
              " records";
        return PredEvalStatus::IoError;
    }
    lc.cfg.stepCount = lc.prov.gridSteps;
    lc.cfg.rayGridResolution = lc.prov.rayGrid;
    lc.cfg.aspectRatio = lc.prov.aspectRatio;
    lc.cfg.minTriangleRatio = lc.prov.minTriangleRatio;
    lc.cfg.ct = lc.prov.ct;
    lc.cfg.ci = lc.prov.ci;
    return PredEvalStatus::Ok;
}

/// SAH parity for one view (stored label vs rebuilt); false + err naming the view.
bool CheckSahParity(ViewScore& s, const PredEvalOptions& opts, PredEvalReport& report, std::string& err) {
    const double relErr = (s.sahCostDataset != 0.0f)
                              ? std::fabs(double(s.sahCostRebuilt) - s.sahCostDataset) / std::fabs(double(s.sahCostDataset))
                              : std::fabs(double(s.sahCostRebuilt));
    report.sahParityMaxRelErr = std::max(report.sahParityMaxRelErr, relErr);
    if (!(relErr <= double(opts.sahParityRelTol))) {
        char msg[200];
        std::snprintf(msg, sizeof(msg), "SAH parity refused at view %u: stored %.9g, rebuilt %.9g (rel %.3e > %.1e)",
                      s.viewId, double(s.sahCostDataset), double(s.sahCostRebuilt), relErr,
                      double(opts.sahParityRelTol));
        err = msg;
        return false;
    }
    return true;
}

} // namespace detail

using detail::ReportAcc;
using detail::LabelContext;
using detail::LoadLabelContext;
using detail::CheckSahParity;

namespace {

void ResolveNode(std::span<const Triangle> tris, const BoundingBox& box, const Camera3D& camera,
                 std::span<const FamilyTreeNode, kFamilyTreeInternalNodes> nodes, float minTriangleRatio,
                 std::uint32_t labelIdx, std::uint32_t slot, ResolvedFamilyTree& out) {
    if (labelIdx >= kFamilyTreeInternalNodes || !nodes[labelIdx].present || tris.empty()) return;
    out.triCount[labelIdx] = std::uint32_t(tris.size());
    const FamilyTreeNode& fn = nodes[labelIdx];
    const auto family = MakeSplitFamilyById(fn.familyId);
    const PcaFrame pca = fn.familyId == kFamilyIdPca ? ComputePcaFrame(tris) : PcaFrame{};
    const FamilyContext ctx{ camera, box, tris, &pca, minTriangleRatio };
    SplitPlane plane{};
    if (!family || !family->PlaneFromParams(ctx, std::span<const float, 4>(fn.params.data(), 4), plane)) {
        ++out.refusedNodes;
        return;
    }
    std::vector<std::uint32_t> order(tris.size());
    for (std::uint32_t i = 0; i < order.size(); ++i) order[i] = i;
    std::uint32_t left = 0;
    MeshSplitter::ClassifyTriangles(plane, tris, order, left);
    const std::uint32_t right = std::uint32_t(tris.size()) - left;
    if (left == 0 || right == 0 || MeshSplitter::ValidateSplit(left, right, minTriangleRatio) != SplitReject::None) {
        ++out.refusedNodes;
        return;
    }
    out.builder[slot] = SplitConstrainedBuilder::PlaneNode{ SplitConstrainedBuilder::kOrientedAxis, 0.5f, true,
                                                           plane.normal, plane.d };
    ++out.forcedNodes;
    const SplitStats stats = MeshSplitter::ComputeStats(tris, order, left);
    std::vector<Triangle> near, far; // h >= 0 side, h < 0 side
    near.reserve(left);
    far.reserve(right);
    for (std::uint32_t i = 0; i < order.size(); ++i) (i < left ? near : far).push_back(tris[order[i]]);
    // The builder puts the LOWER side along OrderingAxis in the left slot: the
    // h >= 0 side is the upper one when the normal points toward +axis.
    const int axis = OrderingAxis(plane);
    const float na = axis == 0 ? plane.normal.x : (axis == 1 ? plane.normal.y : plane.normal.z);
    const std::uint32_t nearSlot = na > 0.0f ? 2u * slot + 2u : 2u * slot + 1u;
    const std::uint32_t farSlot = na > 0.0f ? 2u * slot + 1u : 2u * slot + 2u;
    ResolveNode(near, stats.leftBox, camera, nodes, minTriangleRatio, 2u * labelIdx + 1u, nearSlot, out);
    ResolveNode(far, stats.rightBox, camera, nodes, minTriangleRatio, 2u * labelIdx + 2u, farSlot, out);
}


/// A predictions row is fully consumed: only whitespace may follow the parsed
/// fields, so a row with an extra column is refused instead of silently truncated.
bool RowEndsAt(const std::string& line, int used) {
    if (used <= 0 || static_cast<std::size_t>(used) > line.size()) return false;
    for (std::size_t i = static_cast<std::size_t>(used); i < line.size(); ++i) {
        if (!std::isspace(static_cast<unsigned char>(line[i]))) return false;
    }
    return true;
}
} // namespace

ResolvedFamilyTree ResolveFamilyTree(std::span<const Triangle> tris, const Camera3D& camera,
                                     std::span<const FamilyTreeNode, kFamilyTreeInternalNodes> nodes,
                                     float minTriangleRatio) {
    ResolvedFamilyTree out;
    ResolveNode(tris, OptimalSliceEvaluator::ComputeSceneBounds(tris), camera, nodes, minTriangleRatio, 0u, 0u, out);
    return out;
}

bool LabelTreeToFamilyTree(const HierarchicalLabel& label, std::array<FamilyTreeNode, kFamilyTreeInternalNodes>& out) {
    out = {};
    if (label.nodes.empty()) return true;
    // (label index, heap index) walk from the root.
    std::vector<std::pair<std::uint32_t, std::uint32_t>> stack{ { 0u, 0u } };
    while (!stack.empty()) {
        const auto [li, hi] = stack.back();
        stack.pop_back();
        if (li >= label.nodes.size()) return false;
        const LabelNode& n = label.nodes[li];
        if (n.isLeaf) continue;
        if (hi >= kFamilyTreeInternalNodes) return false; // deeper than depth 3
        out[hi].present = true;
        out[hi].familyId = n.familyId;
        out[hi].params = n.params;
        if (n.child[0] == kInvalidLabelNode || n.child[1] == kInvalidLabelNode) return false;
        stack.push_back({ n.child[0], 2u * hi + 1u });
        stack.push_back({ n.child[1], 2u * hi + 2u });
    }
    return true;
}

bool RegenerateCollectorPoses(const DatasetProvenance& prov, std::vector<camera::OrbitPose>& out,
                              std::string& err) {
    out.clear();
    const BoundingBox& bounds = prov.sceneBounds;
    if (prov.orbitPathKind == "poses_file") {
        // orbit_path_params = "sha256=<hex>;path=<absolute path>" (BatchDataCollector).
        const std::string& s = prov.orbitPathParams;
        const auto shaAt = s.find("sha256="), pathAt = s.find(";path=");
        if (shaAt != 0 || pathAt == std::string::npos) {
            err = "cannot parse orbit_path_params '" + s + "'";
            return false;
        }
        const std::string sha = s.substr(7, pathAt - 7);
        const std::string path = s.substr(pathAt + 6);
        std::string now;
        if (!ComputeFileSha256Hex(path, now, &err)) return false;
        if (now != sha) {
            err = "poses file " + path + " changed since the collection (sha256 " + now + ", recorded " + sha + ")";
            return false;
        }
        return ReadPosesCsv(path, out, err);
    }
    if (prov.orbitPathKind == "great_circle" || prov.orbitPathKind == "helix") {
        std::map<std::string, float> kv;
        if (!ParseKeyValues(prov.orbitPathParams, kv)) {
            err = "cannot parse orbit_path_params '" + prov.orbitPathParams + "'";
            return false;
        }
        if (prov.orbitPathKind == "great_circle") {
            camera::GreatCircleParams g;
            g.count = int(prov.orbitViewCount);
            g.inclinationDeg = kv["inclination_deg"];
            g.phaseDeg = kv["phase_deg"];
            g.radius = prov.orbitRadiusRequested;
            g.fovyDeg = prov.orbitFovyDeg;
            out = camera::OrbitTrajectory::GreatCircle(bounds, g);
        } else {
            camera::HelixParams h;
            h.count = int(prov.orbitViewCount);
            h.turns = kv["turns"];
            h.bandDeg = kv["band_deg"];
            h.phaseDeg = kv["phase_deg"];
            h.radius = prov.orbitRadiusRequested;
            h.fovyDeg = prov.orbitFovyDeg;
            out = camera::OrbitTrajectory::Helix(bounds, h);
        }
    } else if (prov.orbitPathKind == "scatter") {
        camera::OrbitParams p;
        p.count = int(prov.orbitViewCount);
        p.radius = prov.orbitRadiusRequested;
        p.fovyDeg = prov.orbitFovyDeg;
        p.relaxSteps = prov.orbitRelaxSteps;
        p.relaxSeed = prov.orbitRelaxSeed;
        p.elevMinDeg = prov.orbitElevMinDeg;
        p.elevMaxDeg = prov.orbitElevMaxDeg;
        p.radiusAbsolute = prov.radiusAbsolute;
        p.rollDeg = prov.orbitRollDeg; // v1/v2 sidecars read as 0 (orbit-target-fov-roll-sweeps)
        p.targetOffsetFrac = prov.orbitTargetOffsetFrac;
        p.targetBearingDeg = prov.orbitTargetBearingDeg;
        if (prov.radiusMode == "fixed") {
            p.radiusMode = camera::RadiusMode::Fixed;
        } else if (prov.radiusMode == "shells") {
            p.radiusMode = camera::RadiusMode::Shells;
            std::stringstream ss(prov.radiusScalesCsv);
            std::string item;
            while (std::getline(ss, item, ',')) p.radiusScales.push_back(std::strtof(item.c_str(), nullptr));
        } else if (prov.radiusMode == "log_uniform") {
            p.radiusMode = camera::RadiusMode::LogUniform;
            p.radiusMin = prov.radiusMin;
            p.radiusMax = prov.radiusMax;
            p.radiusSeed = prov.radiusSeedValue;
        } else {
            err = "unknown radius_mode '" + prov.radiusMode + "'";
            return false;
        }
        out = camera::OrbitRig::Generate(bounds, p);
    } else {
        err = "unknown orbit_path_kind '" + prov.orbitPathKind + "'";
        return false;
    }
    if (out.empty()) {
        err = "pose regeneration produced 0 poses";
        return false;
    }
    return true;
}

bool ReadPredictionsCsvV1(const std::filesystem::path& path, PredictionsCsv& out, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open predictions " + path.string();
        return false;
    }
    out = PredictionsCsv{};
    bool sawVersion = false, sawMode = false, sawTrain = false, sawEval = false, sawModel = false;
    std::string line;
    std::size_t lineNo = 0;
    while (std::getline(in, line)) {
        ++lineNo;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        if (line[0] == '#') {
            auto value = [&](const char* key) -> const char* {
                const std::string k = std::string("# ") + key + "=";
                return line.rfind(k, 0) == 0 ? line.c_str() + k.size() : nullptr;
            };
            if (line == "# nosp_predictions v1") sawVersion = true;
            else if (const char* m = value("mode")) {
                const std::string mode = m;
                if (mode == "root") out.mode = PredictionMode::Root;
                else if (mode == "tree") out.mode = PredictionMode::Tree;
                else if (mode == "side_budget") out.mode = PredictionMode::SideBudget;
                else { err = "unknown mode '" + mode + "'"; return false; }
                sawMode = true;
            } else if (const char* v = value("train_dataset_sha256")) { out.trainDatasetSha256 = v; sawTrain = true; }
            else if (const char* v2 = value("eval_dataset_sha256")) { out.evalDatasetSha256 = v2; sawEval = true; }
            else if (const char* v3 = value("model_sha256")) { out.modelSha256 = v3; sawModel = true; }
            continue;
        }
        if (out.mode == PredictionMode::Tree) {
            TreePrediction t;
            unsigned long id = 0, node = 0;
            unsigned fam = 0;
            int used = 0;
            if (std::sscanf(line.c_str(), "%lu,%lu,%u,%f,%f,%f,%f%n", &id, &node, &fam, &t.params[0], &t.params[1],
                            &t.params[2], &t.params[3], &used) != 7 || fam > 0xFFFFu || !RowEndsAt(line, used) ||
                id > 0xFFFFFFFFul || node > 0xFFFFFFFFul) {
                err = "predictions line " + std::to_string(lineNo) +
                      " is not viewId,node,familyId,p0,p1,p2,p3";
                return false;
            }
            t.viewId = std::uint32_t(id);
            t.node = std::uint32_t(node);
            t.familyId = std::uint16_t(fam);
            out.treeRows.push_back(t);
            continue;
        }
        if (out.mode == PredictionMode::SideBudget) {
            SideBudgetPrediction sp;
            unsigned long id = 0;
            unsigned dn = 0, df = 0;
            int used = 0;
            if (std::sscanf(line.c_str(), "%lu,%u,%u%n", &id, &dn, &df, &used) != 3 || dn > kSideBudgetMax ||
                df > kSideBudgetMax || !RowEndsAt(line, used) || id > 0xFFFFFFFFul) {
                err = "predictions line " + std::to_string(lineNo) + " is not viewId,dNear,dFar (integers 0..3)";
                return false;
            }
            sp.viewId = std::uint32_t(id);
            sp.dNear = dn;
            sp.dFar = df;
            out.sideRows.push_back(sp);
            continue;
        }
        if (out.mode != PredictionMode::Root) continue;
        RootPrediction p;
        unsigned long id = 0;
        unsigned fam = 0;
        int used = 0;
        if (std::sscanf(line.c_str(), "%lu,%u,%f,%f,%f,%f%n", &id, &fam, &p.params[0], &p.params[1],
                        &p.params[2], &p.params[3], &used) != 6 || fam > 0xFFFFu || !RowEndsAt(line, used) ||
            id > 0xFFFFFFFFul) {
            err = "predictions line " + std::to_string(lineNo) + " is not viewId,familyId,p0,p1,p2,p3";
            return false;
        }
        p.viewId = std::uint32_t(id);
        p.familyId = std::uint16_t(fam);
        out.rows.push_back(p);
    }
    if (!(sawVersion && sawMode && sawTrain && sawEval && sawModel)) {
        err = "predictions CSV is not v1: the five comment lines (# nosp_predictions v1, # mode=, "
              "# train_dataset_sha256=, # eval_dataset_sha256=, # model_sha256=) are required";
        return false;
    }
    return true;
}

PredEvalStatus EvaluateRootPredictions(const std::filesystem::path& labels, std::span<const Triangle> tris,
                                       const PredictionsCsv& csv, const PredEvalOptions& opts,
                                       std::vector<ViewScore>& perView, PredEvalReport& report,
                                       std::string& err) {
    report = PredEvalReport{};
    report.requiredEta = opts.requiredEta;
    report.minHeadroomPct = opts.minHeadroomPct;
    perView.clear();
    if (csv.mode == PredictionMode::Tree) {
        err = "tree-mode predictions are scored by EvaluateTreePredictions (nosp_pred_eval --hier PATH.hier)";
        report.mode = "tree";
        return PredEvalStatus::ModeUnavailable;
    }
    if (csv.mode == PredictionMode::SideBudget) {
        err = "side_budget predictions are scored by EvaluateSideBudgetPredictions (nosp_pred_eval dispatches by mode)";
        report.mode = "side_budget";
        return PredEvalStatus::ModeUnavailable;
    }

    LabelContext lc;
    if (const PredEvalStatus st = LoadLabelContext(labels, tris, lc, err); st != PredEvalStatus::Ok) return st;
    const std::vector<DatasetRecord>& recs = lc.recs;
    const DatasetProvenance& prov = lc.prov;
    const std::vector<camera::OrbitPose>& poses = lc.poses;

    // Family oracles other than axis come from the sidecar, loaded only if needed.
    std::vector<FamilyDescriptorRecord> famDesc;
    std::vector<ViewFamilyRecord> famViews;
    bool famLoaded = false;
    auto optFor = [&](std::uint32_t view, std::uint16_t familyId, float& opt) -> bool {
        if (familyId == kFamilyIdAxis) { opt = recs[view].bestCost; return true; }
        if (!famLoaded) {
            std::string ferr;
            if (!FamilyDatasetFile::Read(std::filesystem::path(labels.string() + ".nospfam"), famDesc, famViews, ferr)) {
                err = "labels for family " + std::to_string(familyId) + " need " + labels.string() +
                      ".nospfam (collect with nosp_datagen --families ...): " + ferr;
                return false;
            }
            famLoaded = true;
        }
        for (std::size_t f = 0; f < famDesc.size(); ++f) {
            if (famDesc[f].familyId != familyId) continue;
            const auto& e = famViews[view].entries[f];
            if (!e.summary.valid) { err = "family " + std::to_string(familyId) + " has no valid oracle at view " + std::to_string(view); return false; }
            opt = e.summary.bestCost;
            return true;
        }
        err = "family " + std::to_string(familyId) + " is not in " + labels.string() + ".nospfam";
        return false;
    };

    const EvaluatorConfig& cfg = lc.cfg;
    const PcaFrame pca = ComputePcaFrame(tris);

    std::vector<Ray> rays;
    std::vector<RayHit> hits;
    std::vector<std::uint32_t> idx(tris.size());
    BuildArena arena;
    arena.Reserve(std::uint32_t(tris.size()));
    ReportAcc acc;
    for (const RootPrediction& p : csv.rows) {
        if (p.viewId >= recs.size()) {
            err = "prediction for view " + std::to_string(p.viewId) + " but the labels have " +
                  std::to_string(recs.size()) + " views";
            return PredEvalStatus::IoError;
        }
        const auto family = FamilyById(p.familyId, prov.splitFamilies);
        if (!family) {
            err = "unknown familyId " + std::to_string(p.familyId);
            return PredEvalStatus::IoError;
        }
        float opt = 0.0f;
        if (!optFor(p.viewId, p.familyId, opt)) return PredEvalStatus::IoError;

        const camera::OrbitPose& pose = poses[p.viewId];
        rays.clear();
        camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
        hits.assign(rays.size(), RayHit{});
        ViewScore s;
        s.viewId = p.viewId;
        s.familyId = p.familyId;
        s.sahCostDataset = recs[p.viewId].sahCost;
        s.sahCostRebuilt = OptimalSliceEvaluator::ScoreDefaultSah(tris, rays, hits, arena, cfg);
        if (!CheckSahParity(s, opts, report, err)) return PredEvalStatus::ParityRefused;
        s.optCost = opt;
        FamilyContext ctx{ pose.camera, prov.sceneBounds, tris, &pca, cfg.minTriangleRatio };
        SplitPlane plane{};
        bool scored = false;
        if (family->PlaneFromParams(ctx, std::span<const float, 4>(p.params.data(), 4), plane)) {
            s.orderMismatchFrac = float(OrderingMismatchFraction(plane, rays));
            hits.assign(rays.size(), RayHit{});
            const auto fs = OptimalSliceEvaluator::ScoreFixedPlane(tris, plane, rays, hits, idx, arena, cfg);
            if (fs.valid) {
                s.predCost = float(fs.composite);
                scored = true;
            }
        }
        if (!scored) {
            // No plane / rejected split: the build falls back to the SAH tree.
            s.predCost = s.sahCostRebuilt;
            s.degenerate = true;
            ++report.degenerateCount;
        }
        acc.Add(s, opts, report);
        perView.push_back(s);
    }
    acc.Finish(report, perView.size(), opts);
    return PredEvalStatus::Ok;
}

PredEvalStatus EvaluateTreePredictions(const std::filesystem::path& labels, const std::filesystem::path& hier,
                                       std::span<const Triangle> tris, const PredictionsCsv& csv,
                                       const PredEvalOptions& opts, std::vector<ViewScore>& perView,
                                       PredEvalReport& report, std::string& err) {
    report = PredEvalReport{};
    report.mode = "tree";
    report.requiredEta = opts.requiredEta;
    report.minHeadroomPct = opts.minHeadroomPct;
    perView.clear();
    if (csv.mode != PredictionMode::Tree) {
        err = "EvaluateTreePredictions needs a mode=tree predictions CSV";
        return PredEvalStatus::ModeUnavailable;
    }
    LabelContext lc;
    if (const PredEvalStatus st = LoadLabelContext(labels, tris, lc, err); st != PredEvalStatus::Ok) return st;
    HierarchicalDatasetHeader hh{};
    std::vector<HierarchicalExportView> hviews;
    if (!HierarchicalDatasetFile::Read(hier, hh, hviews, &err)) return PredEvalStatus::IoError;
    if (hviews.size() != lc.recs.size()) {
        err = hier.string() + " has " + std::to_string(hviews.size()) + " views, the labels have " +
              std::to_string(lc.recs.size());
        return PredEvalStatus::IoError;
    }

    // Group the rows by view (sorted, duplicates refused).
    std::map<std::uint32_t, std::array<FamilyTreeNode, kFamilyTreeInternalNodes>> byView;
    for (const TreePrediction& t : csv.treeRows) {
        if (t.viewId >= lc.recs.size()) {
            err = "prediction for view " + std::to_string(t.viewId) + " but the labels have " +
                  std::to_string(lc.recs.size()) + " views";
            return PredEvalStatus::IoError;
        }
        if (t.node >= kFamilyTreeInternalNodes) {
            err = "view " + std::to_string(t.viewId) + " node " + std::to_string(t.node) +
                  " is deeper than a depth-3 tree's internal nodes (0..6)";
            return PredEvalStatus::IoError;
        }
        if (!MakeSplitFamilyById(t.familyId)) {
            err = "unknown familyId " + std::to_string(t.familyId);
            return PredEvalStatus::IoError;
        }
        FamilyTreeNode& n = byView[t.viewId][t.node];
        if (n.present) {
            err = "duplicate row for view " + std::to_string(t.viewId) + " node " + std::to_string(t.node);
            return PredEvalStatus::IoError;
        }
        n = FamilyTreeNode{ true, t.familyId, t.params };
    }

    // A node present under an absent parent is undefined in the preorder
    // contract: refused, never silently dropped (plan_fake_data_idea_06 §6.5).
    for (const auto& [view, predNodes] : byView) {
        for (std::uint32_t n = 1; n < kFamilyTreeInternalNodes; ++n) {
            if (predNodes[n].present && !predNodes[(n - 1) / 2].present) {
                err = "view " + std::to_string(view) + " node " + std::to_string(n) + " is present but its parent " +
                      std::to_string((n - 1) / 2) + " is absent";
                return PredEvalStatus::BadPredictions;
            }
        }
    }

    const EvaluatorConfig& cfg = lc.cfg;
    std::vector<Ray> rays;
    std::vector<RayHit> hits;
    BuildArena arena;
    arena.Reserve(std::uint32_t(tris.size()));
    ReportAcc acc;
    for (const auto& [view, predNodes] : byView) {
        const camera::OrbitPose& pose = lc.poses[view];
        rays.clear();
        camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
        hits.assign(rays.size(), RayHit{});
        ViewScore s;
        s.viewId = view;
        s.familyId = predNodes[0].familyId;
        s.sahCostDataset = lc.recs[view].sahCost;
        s.sahCostRebuilt = OptimalSliceEvaluator::ScoreDefaultSah(tris, rays, hits, arena, cfg);
        if (!CheckSahParity(s, opts, report, err)) return PredEvalStatus::ParityRefused;

        // Oracle: the label tree, resolved and traced exactly like the prediction.
        std::array<FamilyTreeNode, kFamilyTreeInternalNodes> labelNodes{};
        if (!LabelTreeToFamilyTree(hviews[view].label, labelNodes)) {
            err = "label tree of view " + std::to_string(view) + " is malformed or deeper than 3";
            return PredEvalStatus::IoError;
        }
        const ResolvedFamilyTree labelTree = ResolveFamilyTree(tris, pose.camera, labelNodes, cfg.minTriangleRatio);
        bool reproduced = labelTree.refusedNodes == 0;
        {
            std::vector<std::pair<std::uint32_t, std::uint32_t>> stack{ { 0u, 0u } };
            const auto& ln = hviews[view].label.nodes;
            while (reproduced && !stack.empty()) {
                const auto [li, hi] = stack.back();
                stack.pop_back();
                if (li >= ln.size() || ln[li].isLeaf) continue;
                if (labelTree.triCount[hi] != ln[li].triCount) reproduced = false;
                stack.push_back({ ln[li].child[0], 2u * hi + 1u });
                stack.push_back({ ln[li].child[1], 2u * hi + 2u });
            }
        }
        if (!reproduced) {
            err = "label tree of view " + std::to_string(view) +
                  " is not reproduced by the resolver (refused node or node triangle count differs)";
            return PredEvalStatus::ParityRefused;
        }
        hits.assign(rays.size(), RayHit{});
        s.optCost = OptimalSliceEvaluator::ScoreTree(tris, labelTree.builder, rays, hits, arena, cfg);

        const ResolvedFamilyTree predTree = ResolveFamilyTree(tris, pose.camera, predNodes, cfg.minTriangleRatio);
        hits.assign(rays.size(), RayHit{});
        s.predCost = OptimalSliceEvaluator::ScoreTree(tris, predTree.builder, rays, hits, arena, cfg);
        if (predTree.refusedNodes > 0) {
            s.degenerate = true; // at least one node fell back to SAH
            ++report.degenerateCount;
        }
        acc.Add(s, opts, report);
        perView.push_back(s);
    }
    acc.Finish(report, perView.size(), opts);
    return PredEvalStatus::Ok;
}

std::string PredEvalJson(const PredEvalReport& r) {
    char buf[1024];
    std::snprintf(buf, sizeof(buf),
                  "{\n  \"mode\": \"%s\",\n  \"views\": %u,\n  \"meanEta\": %.9g,\n  \"medianEta\": %.9g,\n"
                  "  \"p10Eta\": %.9g,\n  \"etaPooled\": %.9g,\n  \"costRatio\": %.9g,\n  \"oracleCostRatio\": %.9g,\n"
                  "  \"regressionCount\": %u,\n  \"degenerateCount\": %u,\n  \"sahParityMaxRelErr\": %.9g,\n"
                  "  \"populationB\": {\"views\": %u, \"meanEta\": %.9g, \"minHeadroomPct\": %.9g},\n"
                  "  \"gatePassed\": %s,\n  \"requiredEta\": %.9g\n}\n",
                  r.mode.c_str(), r.views, r.meanEta, r.medianEta, r.p10Eta, r.etaPooled, r.costRatio,
                  r.oracleCostRatio, r.regressionCount, r.degenerateCount, r.sahParityMaxRelErr,
                  r.populationBViews, r.populationBMeanEta, double(r.minHeadroomPct),
                  r.gatePassed ? "true" : "false", double(r.requiredEta));
    return buf;
}

std::string PredEvalMarkdown(const PredEvalReport& r, const std::string& splitName) {
    std::ostringstream os;
    char buf[256];
    os << "# nosp_pred_eval (" << r.mode << ")" << (splitName.empty() ? "" : " -- " + splitName) << "\n\n"
       << "Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).\n\n"
       << "| metric | value |\n|---|---|\n";
    auto row = [&](const char* k, double v) {
        std::snprintf(buf, sizeof(buf), "| %s | %.6f |\n", k, v);
        os << buf;
    };
    os << "| views | " << r.views << " |\n";
    row("etaPooled (GATE)", r.etaPooled);
    row("costRatio (GATE, < 1)", r.costRatio);
    row("oracleCostRatio", r.oracleCostRatio);
    row("meanEta", r.meanEta);
    row("medianEta", r.medianEta);
    row("p10Eta", r.p10Eta);
    os << "| regressionCount (pred > SAH) | " << r.regressionCount << " |\n"
       << "| degenerateCount | " << r.degenerateCount << " |\n";
    row("sahParityMaxRelErr", r.sahParityMaxRelErr);
    os << "| population b views (headroom >= " << r.minHeadroomPct << " %) | " << r.populationBViews << " |\n";
    row("population b meanEta", r.populationBMeanEta);
    row("requiredEta", r.requiredEta);
    os << "| verdict | " << (r.gatePassed ? "PASS" : "FAIL") << " (etaPooled >= requiredEta && costRatio < 1) |\n";
    return os.str();
}

std::string PredEvalViewsCsv(const std::vector<ViewScore>& perView) {
    std::ostringstream os;
    os << "view_id,family_id,sah_cost_dataset,sah_cost_rebuilt,opt_cost,pred_cost,eta,degenerate,"
          "order_mismatch_frac\n";
    char buf[240];
    for (const auto& s : perView) {
        std::snprintf(buf, sizeof(buf), "%u,%u,%.9g,%.9g,%.9g,%.9g,%.9g,%d,%.9g\n", s.viewId, s.familyId,
                      double(s.sahCostDataset), double(s.sahCostRebuilt), double(s.optCost), double(s.predCost),
                      double(s.eta), s.degenerate ? 1 : 0, double(s.orderMismatchFrac));
        os << buf;
    }
    return os.str();
}

} // namespace nosp::spatial
