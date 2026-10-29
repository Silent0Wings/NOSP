#include "nosp/spatial/CollectionViewer.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <numeric>

namespace nosp::spatial {

void AssignShells(std::span<const float> radii, std::span<const float> scales, bool absolute,
                  std::vector<std::uint16_t>& out) {
    out.assign(radii.size(), 0);
    if (scales.size() < 2 || radii.empty()) return;
    float minScale = scales[0], minRadius = radii[0];
    for (const float s : scales) minScale = std::min(minScale, s);
    for (const float r : radii) minRadius = std::min(minRadius, r);
    const double base = absolute ? 1.0 : double(minRadius) / double(minScale);
    for (std::size_t i = 0; i < radii.size(); ++i) {
        double best = std::numeric_limits<double>::infinity();
        for (std::size_t k = 0; k < scales.size(); ++k) {
            const double d = std::fabs(double(radii[i]) - double(scales[k]) * base);
            if (d < best) { best = d; out[i] = static_cast<std::uint16_t>(k); }
        }
    }
}

DatasetVerifyStatus CollectionViewerModel::Load(const std::filesystem::path& dataset, std::span<const Triangle> tris,
                                                std::string& err) {
    tris_ = tris;
    if (const DatasetVerifyStatus st = LoadDatasetForReplay(dataset, tris, data_, err); st != DatasetVerifyStatus::Ok) {
        return st;
    }
    {
        // viewer-shells: shell index per pose, once (the HUD / colouring only read it).
        std::vector<float> scales, radii(data_.poses.size());
        const std::string& csv = data_.provenance.radiusScalesCsv;
        for (std::size_t pos = 0; pos < csv.size();) {
            std::size_t end = csv.find(',', pos);
            if (end == std::string::npos) end = csv.size();
            if (end > pos) scales.push_back(std::strtof(csv.substr(pos, end - pos).c_str(), nullptr));
            pos = end + 1;
        }
        for (std::size_t i = 0; i < radii.size(); ++i) radii[i] = data_.poses[i].radius;
        AssignShells(radii, scales, data_.provenance.radiusAbsolute, shell_);
        shellCounts_.assign(std::max<std::size_t>(1, scales.size()), 0);
        for (const std::uint16_t s : shell_) ++shellCounts_[s];
    }
    descriptors_.clear();
    famViews_.clear();
    families_.clear();
    const std::filesystem::path fam(dataset.string() + ".nospfam");
    if (std::filesystem::exists(fam)) {
        if (!FamilyDatasetFile::Read(fam, descriptors_, famViews_, err)) return DatasetVerifyStatus::IoError;
        if (famViews_.size() != data_.records.size()) {
            err = "sidecar has " + std::to_string(famViews_.size()) + " views, dataset " +
                  std::to_string(data_.records.size());
            return DatasetVerifyStatus::IoError;
        }
        for (const FamilyDescriptorRecord& d : descriptors_) {
            auto f = MakeSplitFamilyAsCollected(d.familyId, data_.provenance.splitFamilies);
            if (!f || f->CandidateCount() != d.candidateCount) {
                err = "family " + std::to_string(d.familyId) + " cannot be rebuilt with " +
                      std::to_string(d.candidateCount) + " candidates";
                return DatasetVerifyStatus::IoError;
            }
            families_.push_back(std::move(f));
        }
    }
    pca_ = ComputePcaFrame(tris);
    {
        // SAH baseline root: the same builder and config ScoreDefaultSah uses.
        sahRoot_ = SahRoot{};
        BuildArena arena;
        const FlatBVH sah = SplitConstrainedBuilder::BuildDefaultSAH(tris, data_.evalCfg.buildConfig, arena);
        if (HasUsableRoot(sah)) {
            const BvhNode& root = sah.nodes[0];
            const std::uint32_t l = root.leftOrFirst, r = root.leftOrFirst + 1;
            sahRoot_.valid = r < sah.nodes.size();
            if (sahRoot_.valid) {
                sahRoot_.axis = root.axis;
                sahRoot_.leftBox = sah.nodes[l].box;
                sahRoot_.rightBox = sah.nodes[r].box;
                sahRoot_.inLeft.assign(tris.size(), 0);
                std::vector<std::uint32_t> stack{ l };
                while (!stack.empty()) {
                    const BvhNode& nd = sah.nodes[stack.back()];
                    stack.pop_back();
                    if (nd.count > 0) {
                        for (std::uint32_t p = 0; p < nd.count; ++p) {
                            sahRoot_.inLeft[sah.primIndices[nd.leftOrFirst + p]] = 1;
                        }
                    } else {
                        stack.push_back(nd.leftOrFirst);
                        stack.push_back(nd.leftOrFirst + 1);
                    }
                }
                for (std::uint8_t v : sahRoot_.inLeft) (v ? sahRoot_.leftCount : sahRoot_.rightCount) += 1;
            }
        }
    }
    // bestT is the evaluator grid's offset (GenerateCandidateGrid: t = i / steps),
    // so the labeler's cell is looked up on that grid. The PLANE drawn for the axis
    // best is AxisFamily's candidate (t = i * (1 / steps)), the one the cost was
    // scored at; the two t values can differ by one ulp (axis-grid-t-label-ulp).
    axisT_.clear();
    for (const CandidateSplit& k : OptimalSliceEvaluator::GenerateCandidateGrid(data_.provenance.gridSteps)) {
        axisT_.push_back(k.offset);
    }
    parity_.assign(data_.records.size(), ViewerParity::Unchecked);
    parityDiff_.assign(data_.records.size(), std::string());
    scratch_.arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    return DatasetVerifyStatus::Ok;
}

int CollectionViewerModel::LabelerAxisIndex(std::size_t i) const {
    const DatasetRecord& r = data_.records[i];
    const std::uint32_t per = static_cast<std::uint32_t>(kCandidateCount / 3);
    if (axisT_.size() != kCandidateCount || r.bestAxis > 2) return -1;
    for (std::uint32_t j = 0; j < per; ++j) {
        const std::uint32_t k = r.bestAxis * per + j;
        if (std::memcmp(&axisT_[k], &r.bestT, sizeof(float)) == 0) return int(k);
    }
    return -1;
}

std::vector<ViewerFamilyBest> CollectionViewerModel::FamilyBests(std::size_t i) const {
    std::vector<ViewerFamilyBest> out;
    const FamilyContext ctx{ data_.poses[i].camera, data_.provenance.sceneBounds, tris_, &pca_,
                             data_.provenance.minTriangleRatio };
    std::vector<FamilyCandidate> cand;
    std::vector<std::uint32_t> idx(tris_.size());
    auto fill = [&](const ISplitFamily& fam, ViewerFamilyBest& b) {
        cand.resize(fam.CandidateCount());
        fam.Generate(ctx, cand);
        b.plane = cand[b.index].plane;
        std::iota(idx.begin(), idx.end(), 0u);
        MeshSplitter::ClassifyTriangles(b.plane, tris_, idx, b.leftCount);
        b.rightCount = static_cast<std::uint32_t>(tris_.size()) - b.leftCount;
    };

    const AxisFamily axis(data_.provenance.gridSteps);
    ViewerFamilyBest a;
    a.familyId = kFamilyIdAxis;
    a.name = "axis";
    const int am = LabelerAxisIndex(i);
    if (am >= 0 && axis.CandidateCount() == kCandidateCount) {
        a.index = std::uint32_t(am);
        a.cost = data_.records[i].bestCost;
        a.valid = true;
        fill(axis, a);
    }
    out.push_back(a);
    for (std::size_t f = 0; f < descriptors_.size(); ++f) {
        ViewerFamilyBest b;
        b.familyId = descriptors_[f].familyId;
        b.name = families_[f]->Name();
        const FamilyViewSummary& s = famViews_[i].entries[f].summary;
        if (s.valid && s.bestIndex < descriptors_[f].candidateCount) {
            b.index = s.bestIndex;
            b.cost = s.bestCost;
            b.valid = true;
            fill(*families_[f], b);
        }
        out.push_back(b);
    }
    return out;
}

CollectionViewerModel::FamilyCandidates CollectionViewerModel::CandidatesOf(std::size_t i, std::size_t slot) const {
    FamilyCandidates out;
    if (slot >= FamilySlots() || i >= data_.records.size()) return out;
    const FamilyContext ctx{ data_.poses[i].camera, data_.provenance.sceneBounds, tris_, &pca_,
                             data_.provenance.minTriangleRatio };
    std::vector<FamilyCandidate> cand;
    if (slot == 0) {
        const AxisFamily axis(data_.provenance.gridSteps);
        out.name = "axis";
        cand.resize(axis.CandidateCount());
        axis.Generate(ctx, cand);
        out.costs.assign(data_.records[i].costVector, data_.records[i].costVector + kCandidateCount);
    } else {
        const ISplitFamily& fam = *families_[slot - 1];
        out.name = fam.Name();
        cand.resize(fam.CandidateCount());
        fam.Generate(ctx, cand);
        out.costs = famViews_[i].entries[slot - 1].costs;
    }
    std::vector<std::uint32_t> idx(tris_.size());
    const std::uint32_t total = static_cast<std::uint32_t>(tris_.size());
    for (const FamilyCandidate& k : cand) {
        out.planes.push_back(k.plane);
        out.degenerate.push_back(k.degenerate);
        std::iota(idx.begin(), idx.end(), 0u);
        std::uint32_t left = 0;
        MeshSplitter::ClassifyTriangles(k.plane, tris_, idx, left);
        out.leftCounts.push_back(left);
        out.reasons.push_back(MeshSplitter::ValidateSplit(left, total - left, data_.provenance.minTriangleRatio));
    }
    out.costs.resize(out.planes.size(), std::numeric_limits<float>::infinity());
    return out;
}

std::vector<float> CollectionViewerModel::SlideCurve(std::size_t i, std::vector<float>* distances) const {
    for (std::size_t f = 0; f < descriptors_.size(); ++f) {
        const auto* vd = dynamic_cast<const ViewDepthFamily*>(families_[f].get());
        if (vd == nullptr || vd->Range() != ViewDepthRange::CameraToFar) continue;
        if (distances != nullptr) {
            std::vector<FamilyCandidate> cand(vd->CandidateCount());
            vd->Generate(FamilyContext{ data_.poses[i].camera, data_.provenance.sceneBounds, tris_, nullptr,
                                        data_.provenance.minTriangleRatio },
                         cand);
            distances->clear();
            for (const auto& c : cand) distances->push_back(c.params[0]);
        }
        return famViews_[i].entries[f].costs;
    }
    if (distances != nullptr) distances->clear();
    return {};
}

const char* CandidateReasonLabel(SplitReject r, bool viewDepth) noexcept {
    switch (r) {
        case SplitReject::None: return "scoreable";
        case SplitReject::LeftEmpty: return viewDepth ? "camera side empty" : "near side (h >= 0) empty";
        case SplitReject::RightEmpty: return "far side empty";
        case SplitReject::LeftTooSmall:
        case SplitReject::RightTooSmall: return "under the 5 % guard";
        case SplitReject::EmptyParent: return "no triangles";
    }
    return "unknown";
}

std::vector<std::size_t> RankFamilyBests(const std::vector<ViewerFamilyBest>& bests) {
    std::vector<std::size_t> order(bests.size());
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    std::stable_sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) {
        if (bests[a].valid != bests[b].valid) return bests[a].valid;
        return bests[a].valid && bests[a].cost < bests[b].cost;
    });
    return order;
}

bool CollectionViewerModel::LoadHier(const std::filesystem::path& hier, std::string& err) {
    hierLabels_.clear();
    HierarchicalDatasetHeader hh{};
    std::vector<HierarchicalExportView> views;
    if (!HierarchicalDatasetFile::Read(hier, hh, views, &err)) {
        if (err.empty()) err = "cannot read " + hier.string();
        return false;
    }
    if (views.size() != data_.records.size()) {
        err = hier.string() + " has " + std::to_string(views.size()) + " views, the dataset " +
              std::to_string(data_.records.size());
        return false;
    }
    for (std::size_t v = 0; v < views.size(); ++v) {
        if (std::memcmp(&views[v].pose, &data_.records[v].pose, sizeof(CameraPoseRecord)) != 0) {
            err = "view " + std::to_string(v) + ": the .hier pose differs from the dataset record (not the same views)";
            return false;
        }
    }
    for (auto& v : views) hierLabels_.push_back(std::move(v.label));
    return true;
}

CollectionViewerModel::TreeTile CollectionViewerModel::TreeAt(std::size_t i) const {
    TreeTile out;
    if (i >= hierLabels_.size()) return out;
    std::array<FamilyTreeNode, kFamilyTreeInternalNodes> nodes{};
    if (!LabelTreeToFamilyTree(hierLabels_[i], nodes)) return out;
    const Camera3D& cam = data_.poses[i].camera;
    const float ratio = data_.provenance.minTriangleRatio;
    const ResolvedFamilyTree rt = ResolveFamilyTree(tris_, cam, nodes, ratio);
    out.forcedNodes = rt.forcedNodes;
    out.refusedNodes = rt.refusedNodes;
    out.triCount = rt.triCount;
    for (std::size_t k = 0; k < nodes.size(); ++k) out.familyId[k] = nodes[k].present ? int(nodes[k].familyId) : -1;

    // Regions: walk the builder table (preorder slots, complete depth-3 shape:
    // left child s + 1, right child s + 1 + half), forcing each active node's
    // explicit plane with the builder's own classification, guard and
    // left-slot rule (the lower side along OrderingAxis goes left).
    out.region.assign(tris_.size(), 0);
    std::vector<std::uint32_t> all(tris_.size());
    std::iota(all.begin(), all.end(), 0u);
    struct Item { std::uint32_t slot, size; std::vector<std::uint32_t> idx; };
    std::vector<Item> stack;
    stack.push_back(Item{ 0, kFamilyTreeSlots, std::move(all) });
    std::vector<bool> used(kFamilyTreeSlots, false);
    while (!stack.empty()) {
        Item it = std::move(stack.back());
        stack.pop_back();
        const SplitConstrainedBuilder::PlaneNode* pn = it.slot < rt.builder.size() ? &rt.builder[it.slot] : nullptr;
        bool split = false;
        if (pn != nullptr && pn->Active() && it.size > 1 && it.idx.size() > 1) {
            SplitPlane plane{};
            if (pn->axis == SplitConstrainedBuilder::kOrientedAxis) {
                plane = SplitPlane::Oriented(pn->normal, pn->d);
            } else {
                BoundingBox box{ { INFINITY, INFINITY, INFINITY }, { -INFINITY, -INFINITY, -INFINITY } };
                for (std::uint32_t t : it.idx) {
                    for (const Vector3& p : { tris_[t].v0, tris_[t].v1, tris_[t].v2 }) {
                        box.min = { std::min(box.min.x, p.x), std::min(box.min.y, p.y), std::min(box.min.z, p.z) };
                        box.max = { std::max(box.max.x, p.x), std::max(box.max.y, p.y), std::max(box.max.z, p.z) };
                    }
                }
                plane = SplitPlane::AxisAligned(pn->axis, box, pn->t);
            }
            std::uint32_t lc = 0;
            MeshSplitter::ClassifyTriangles(plane, tris_, it.idx, lc); // h >= 0 first
            const std::uint32_t n = static_cast<std::uint32_t>(it.idx.size());
            if (lc > 0 && lc < n && MeshSplitter::ValidateSplit(lc, n - lc, ratio) == SplitReject::None) {
                split = true;
                std::vector<std::uint32_t> pos(it.idx.begin(), it.idx.begin() + lc);
                std::vector<std::uint32_t> neg(it.idx.begin() + lc, it.idx.end());
                const int ax = OrderingAxis(plane);
                const float na = ax == 0 ? plane.normal.x : (ax == 1 ? plane.normal.y : plane.normal.z);
                const std::uint32_t half = (it.size - 1) / 2;
                std::vector<std::uint32_t>& left = na > 0.0f ? neg : pos;
                std::vector<std::uint32_t>& right = na > 0.0f ? pos : neg;
                stack.push_back(Item{ it.slot + 1 + half, half, std::move(right) });
                stack.push_back(Item{ it.slot + 1, half, std::move(left) });
            }
        }
        if (!split) {
            for (std::uint32_t t : it.idx) out.region[t] = static_cast<std::uint8_t>(it.slot);
            if (!used[it.slot]) { used[it.slot] = true; ++out.regions; }
        }
    }
    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(cam, data_.provenance.rayGrid, data_.provenance.aspectRatio, rays, 0);
    std::vector<RayHit> hits(rays.size());
    BuildArena arena;
    out.cost = OptimalSliceEvaluator::ScoreTree(tris_, rt.builder, rays, hits, arena, data_.evalCfg);
    out.valid = true;
    return out;
}

bool CollectionViewerModel::CheckParity(std::size_t i, std::string& err) {
    if (parity_[i] != ViewerParity::Unchecked) return true;
    std::string diff;
    if (!VerifyDatasetRecord(data_, tris_, std::uint32_t(i), scratch_, diff, err)) return false;
    parity_[i] = diff.empty() ? ViewerParity::Match : ViewerParity::Mismatch;
    parityDiff_[i] = diff;
    return true;
}

} // namespace nosp::spatial
