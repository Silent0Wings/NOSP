// Winner 56 (the classifier against SAH) with its confirmation 62 as a runnable feature (batch 2, owner 2026-11-21).
// The header says what it is; this file is the feature's life:
//   Load: the bunny (LoadBunnyMesh), the dataset of the winner's 1080 directions x 6 shells (LoadDatasetForReplay,
//     which regenerates the recorded poses from its provenance), the normalization and the three classifiers of
//     the winner's cap_holdout split, then the proof: the held-out picks of every seed equal the winner's picks
//     (picks.json), and four views' counted costs equal the dataset's stored costs (the labels' own numbers).
//   Decide (CPU): the view of the camera (a recorded view, else nothing is counted); when the view changes, the
//     classifier's pick, the label-grid rejection and the two trees; when the ray setting changes, the counted costs.
//   Submit (GPU): the bunny and the two root planes (the classifier's pick, SAH's root), with two shader passes.
// The counts are counted traversal cost, not time: nothing here is timed (the winner is not faster when timed).
#include "nosp/features/SplitClassifier56.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/features/DataRoot.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "raymath.h"
#include "rlgl.h"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <limits>

namespace nosp::features {

namespace {

// The winner's inputs, read only: the dataset it was collected into (the winner reads it from here), and its
// frozen run folder (the networks, the normalization, the picks and the held-out views).
constexpr const char* kDatasetPath = "playground/_cache/datasets/bunny_v1080_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds";
constexpr const char* kRunDir = "winning_ideas/_output/56_classifier_vs_sah/full";
constexpr const char* kSplit = "cap_holdout";
/// A session keeps its collected dataset under this name (the recorded run reads kDatasetPath).
constexpr const char* kSessionDataset = "01_dataset/dataset.nospds";
/// The winner's run-folder files, through the data root: the recorded run, or the active session (same relative names).
std::string RunFile(const std::string& relative) { return dataroot::ResolveIdeaPath("56", relative, std::string(kRunDir) + "/" + relative); }

constexpr std::size_t kVertexFloats = 10; // position(3), normal(3), colour(4)
constexpr std::size_t kVertexBytes = kVertexFloats * sizeof(float);

constexpr const char* kVertexShader = R"(#version 430
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec4 aColor;
uniform mat4 uVp;
uniform vec3 uEye;
uniform float uLit;
out vec4 vColor;
void main() {
    gl_Position = uVp * vec4(aPos, 1.0);
    vec3 n = normalize(aNormal);
    if (dot(n, uEye - aPos) < 0.0) n = -n;
    const vec3 light = normalize(vec3(0.45, 0.8, 0.35));
    float shade = mix(1.0, 0.22 + 0.78 * max(dot(n, light), 0.0), uLit);
    vColor = vec4(aColor.rgb * shade, aColor.a);
}
)";

constexpr const char* kFragmentShader = R"(#version 430
in vec4 vColor;
out vec4 fragColor;
void main() {
    fragColor = vColor;
}
)";

const char* GridName(RayGrid56 grid) noexcept {
    switch (grid) {
    case RayGrid56::LabelGrid: return "traversal cost (counted, 64 x 64 rays, idea 56's grid)";
    case RayGrid56::Jitter1: return "traversal cost (counted, 64 x 64 rays, idea 62 jitter 1)";
    case RayGrid56::Jitter2: return "traversal cost (counted, 64 x 64 rays, idea 62 jitter 2)";
    case RayGrid56::Jitter3: return "traversal cost (counted, 64 x 64 rays, idea 62 jitter 3)";
    case RayGrid56::Jitter4: return "traversal cost (counted, 64 x 64 rays, idea 62 jitter 4)";
    case RayGrid56::Pooled1To4: return "traversal cost (counted, 64 x 64 rays, idea 62 mean of jitters 1-4)";
    }
    return "traversal cost (counted)";
}

/// The jitter seeds a setting counts on: 0 is idea 56's label grid.
void JitterSeeds(RayGrid56 grid, std::uint32_t (&seeds)[4], std::size_t& count) noexcept {
    switch (grid) {
    case RayGrid56::LabelGrid: seeds[0] = 0; count = 1; return;
    case RayGrid56::Jitter1: seeds[0] = 1; count = 1; return;
    case RayGrid56::Jitter2: seeds[0] = 2; count = 1; return;
    case RayGrid56::Jitter3: seeds[0] = 3; count = 1; return;
    case RayGrid56::Jitter4: seeds[0] = 4; count = 1; return;
    case RayGrid56::Pooled1To4:
        seeds[0] = 1, seeds[1] = 2, seeds[2] = 3, seeds[3] = 4;
        count = 4;
        return;
    }
    count = 0;
}

/// SAH's root plane, drawn only (never counted): the root's two children are separated along the root's split
/// axis; the plane sits midway between the nearer edges of their triangle centroids on that axis.
bool SahRootPlane(const spatial::FlatBVH& bvh, std::span<const spatial::Triangle> tris, spatial::SplitPlane& out) {
    if (!spatial::HasUsableRoot(bvh)) return false;
    const spatial::BvhNode& root = bvh.nodes[0];
    const int axis = std::min<int>(root.axis, 2);
    const std::uint32_t kids[2] = { root.leftOrFirst, root.leftOrFirst + 1 };
    double lo[2] = { std::numeric_limits<double>::max(), std::numeric_limits<double>::max() };
    double hi[2] = { std::numeric_limits<double>::lowest(), std::numeric_limits<double>::lowest() };
    for (int side = 0; side < 2; ++side) {
        std::vector<std::uint32_t> stack{ kids[side] };
        while (!stack.empty()) {
            const spatial::BvhNode& node = bvh.nodes[stack.back()];
            stack.pop_back();
            if (node.count > 0) {
                for (std::uint16_t k = 0; k < node.count; ++k) {
                    const spatial::Triangle& t = tris[bvh.primIndices[node.leftOrFirst + k]];
                    const Vector3 c = Vector3Scale(Vector3Add(Vector3Add(t.v0, t.v1), t.v2), 1.0f / 3.0f);
                    const double v = axis == 0 ? c.x : (axis == 1 ? c.y : c.z);
                    lo[side] = std::min(lo[side], v);
                    hi[side] = std::max(hi[side], v);
                }
            } else {
                stack.push_back(node.leftOrFirst);
                stack.push_back(node.leftOrFirst + 1);
            }
        }
    }
    if (!(lo[0] <= hi[0]) || !(lo[1] <= hi[1])) return false;
    const int low = hi[0] <= lo[1] ? 0 : 1; // the side with the lower centroids
    const int high = 1 - low;
    out.normal = axis == 0 ? Vector3{ 1, 0, 0 } : (axis == 1 ? Vector3{ 0, 1, 0 } : Vector3{ 0, 0, 1 });
    out.d = static_cast<float>(0.5 * (hi[low] + lo[high]));
    return true;
}

} // namespace

// --- the feature --------------------------------------------------------------------

SplitClassifier56Feature::SplitClassifier56Feature() = default;
SplitClassifier56Feature::~SplitClassifier56Feature() = default;

const char* SplitClassifier56Feature::Summary() const noexcept {
    return "A small network picks the root split of the bunny for each view; SAH builds the rest of the tree.";
}

const char* SplitClassifier56Feature::Limit() const noexcept {
    return "Counted gain only; not faster when timed (idea 58). 0.2-0.5 % cheaper than SAH on unseen directions.";
}

bool SplitClassifier56Feature::Load(const scene::WinnerScene&, std::string& error, const ProgressFn& progress) {
    Unload();
    const auto report = [&](const char* label, float fraction) {
        if (progress) progress(label, fraction);
    };

    report("56: the bunny", 0.0f);
    const bool session = dataroot::ActiveFor("56");
    const render::MeshLoadResult mesh =
        session ? render::LoadObjMesh(dataroot::ActiveSession().meshPath) : render::LoadBunnyMesh();
    if (!mesh.ok || mesh.mesh.Empty()) {
        error = session ? "56: your session's mesh is missing or empty: " + dataroot::ActiveSession().meshPath
                        : "56: the bunny is missing (external/3d/bunny.obj.txt); run from inside the repository";
        return false;
    }
    tris_ = mesh.mesh.triangles;
    {
        Vector3 lo{ std::numeric_limits<float>::max(), std::numeric_limits<float>::max(), std::numeric_limits<float>::max() };
        Vector3 hi{ std::numeric_limits<float>::lowest(), std::numeric_limits<float>::lowest(), std::numeric_limits<float>::lowest() };
        for (const spatial::Triangle& t : tris_) {
            for (const Vector3* p : { &t.v0, &t.v1, &t.v2 }) {
                lo = Vector3{ std::min(lo.x, p->x), std::min(lo.y, p->y), std::min(lo.z, p->z) };
                hi = Vector3{ std::max(hi.x, p->x), std::max(hi.y, p->y), std::max(hi.z, p->z) };
            }
        }
        boundsCenter_ = Vector3Scale(Vector3Add(lo, hi), 0.5f);
        boundsRadius_ = std::max(1e-6f, Vector3Length(Vector3Subtract(hi, boundsCenter_)));
    }

    report(session ? "56: the views of your session" : "56: the 6480 recorded views", 0.15f);
    const std::string datasetPath = dataroot::ResolveIdeaPath("56", kSessionDataset, kDatasetPath);
    const std::string datasetFile = render::ResolveAssetPath(datasetPath);
    if (datasetFile.empty()) {
        error = "56: the dataset is missing: " + datasetPath;
        return false;
    }
    std::string err;
    if (spatial::LoadDatasetForReplay(datasetFile, tris_, ds_, err) != spatial::DatasetVerifyStatus::Ok) {
        error = "56: " + datasetFile + ": " + err;
        return false;
    }
    expectedViews_ = dataroot::ExpectedViewCount("56", split56::kViews);
    if (ds_.records.size() != expectedViews_ || ds_.poses.size() != ds_.records.size()) {
        error = "56: the dataset has " + std::to_string(ds_.records.size()) + " views, " +
                (session ? "your session's is " : "the winner's is ") + std::to_string(expectedViews_);
        return false;
    }
    // The recorded run pins the bunny's sha256; a session is checked against the hash its session.json holds.
    const std::string expectedSha = dataroot::ExpectedMeshSha256("56", render::kBunnyAssetSha256);
    if (!ds_.provenance.meshSha256.empty() && !expectedSha.empty() && ds_.provenance.meshSha256 != expectedSha) {
        error = "56: the dataset was collected on another mesh";
        return false;
    }
    axis_ = std::make_unique<spatial::AxisFamily>(ds_.evalCfg.stepCount);
    if (axis_->CandidateCount() != split56::kCells) {
        error = "56: the axis family has " + std::to_string(axis_->CandidateCount()) + " cells, the winner's has " +
                std::to_string(split56::kCells);
        return false;
    }
    candidates_.resize(axis_->CandidateCount());

    report("56: the classifiers and their normalization", 0.4f);
    const std::string normFile = render::ResolveAssetPath(RunFile(std::string("02_prepare/norm_stats_") + kSplit + ".json"));
    if (normFile.empty() || !split56::ReadNormalization(normFile, norm_, err)) {
        error = "56: the normalization is missing or wrong" + (err.empty() ? std::string() : ": " + err);
        return false;
    }
    nets_.clear();
    for (const std::uint32_t seed : split56::kSeeds) {
        const std::string model = render::ResolveAssetPath(
            RunFile(std::string("03_train/") + kSplit + "/seed" + std::to_string(seed) + "/model.onnx"));
        auto net = std::make_unique<split56::Classifier>();
        if (model.empty() || !net->Open(model, err)) {
            error = "56: classifier seed " + std::to_string(seed) + " is missing or does not open" +
                    (err.empty() ? std::string() : ": " + err);
            return false;
        }
        nets_.push_back(std::move(net));
    }

    report("56: checking the winner's answers", 0.6f);
    indices_.resize(tris_.size());
    if (!RunSameAnswersAndCounts(checkReport_)) {
        error = "56: the check failed: " + checkReport_;
        Unload();
        return false;
    }

    report("56: GPU buffers", 0.9f);
    if (!BuildGpu(error)) {
        Unload();
        return false;
    }
    records_ = ds_.records.size();
    stats_ = FrameStats{};
    stats_.objectsTotal = 1;
    stats_.objectsKept = 1;
    stats_.trianglesDrawn = tris_.size();
    baseline_ = stats_;
    decision_ = Decision{};
    countedView_ = -1;
    loaded_ = true;
    report("56: ready", 1.0f);
    std::printf("[NOSP] 56 + 62: %zu views, %zu triangles, %s\n", records_, tris_.size(), checkReport_.c_str());
    std::printf("[NOSP] 56 extra memory: %.1f MB\n", static_cast<double>(ExtraMemoryBytes()) / (1024.0 * 1024.0));
    return true;
}

bool SplitClassifier56Feature::RunSameAnswersAndCounts(std::string& report) {
    report.clear();
    const auto readJson = [](const std::string& file, nlohmann::json& out, std::string& why) {
        std::ifstream in(file);
        if (!in) {
            why = "cannot open " + file;
            return false;
        }
        try {
            out = nlohmann::json::parse(in);
        } catch (const std::exception& e) {
            why = file + ": " + e.what();
            return false;
        }
        return true;
    };
    std::string why;
    nlohmann::json state, picksJson;
    const std::string stateFile = render::ResolveAssetPath(RunFile("state.json"));
    const std::string picksFile = render::ResolveAssetPath(RunFile("04_picks/picks.json"));
    if (stateFile.empty() || !readJson(stateFile, state, why)) {
        report = "the winner's state is missing: " + why;
        return false;
    }
    if (picksFile.empty() || !readJson(picksFile, picksJson, why)) {
        report = "the winner's picks are missing: " + why;
        return false;
    }
    std::vector<std::uint32_t> heldout;
    try {
        heldout = state.at("stages").at("prepare").at("outputs").at("splits").at(kSplit).at("heldout")
                      .get<std::vector<std::uint32_t>>();
    } catch (const std::exception& e) {
        report = std::string("the winner's held-out views are not in its state: ") + e.what();
        return false;
    }
    if (heldout.empty()) {
        report = "the winner's held-out views are empty";
        return false;
    }
    for (const std::uint32_t v : heldout) {
        if (v >= expectedViews_) {
            report = "a held-out view is outside the dataset";
            return false;
        }
    }

    // 1. the picks of every seed on every held-out view, against the winner's picks.
    std::string lines;
    std::vector<std::uint32_t> picks0; // seed 1337's picks, the ones shown
    for (std::size_t k = 0; k < nets_.size(); ++k) {
        const std::string key = std::string(kSplit) + "/" + std::to_string(split56::kSeeds[k]);
        std::vector<std::uint32_t> want;
        try {
            want = picksJson.at(key).get<std::vector<std::uint32_t>>();
        } catch (const std::exception& e) {
            report = "the winner's picks for " + key + " are missing: " + e.what();
            return false;
        }
        if (want.size() != heldout.size()) {
            report = key + ": " + std::to_string(want.size()) + " picks for " + std::to_string(heldout.size()) + " views";
            return false;
        }
        std::size_t equal = 0;
        for (std::size_t i = 0; i < heldout.size(); ++i) {
            std::array<float, split56::kPoseDim> enc{};
            split56::EncodePose(ds_.records[heldout[i]].pose, norm_, enc);
            std::uint32_t cell = 0;
            std::string err;
            if (!nets_[k]->Pick(enc, cell, err)) {
                report = key + ": " + err;
                return false;
            }
            equal += cell == want[i] ? 1 : 0;
        }
        if (k == 0) picks0 = want;
        char buf[160];
        std::snprintf(buf, sizeof(buf), "seed %u %zu of %zu picks equal; ", split56::kSeeds[k], equal, heldout.size());
        lines += buf;
        if (equal != heldout.size()) {
            report = lines + "a pick differs from the winner's (" + key + ")";
            return false;
        }
    }

    // 2. four held-out views: the tree of the classifier's pick, counted on the label grid (jitter 0), equals the
    //    dataset's stored cost of that cell (or of SAH when the label grid rejects the pick); SAH equals sahCost.
    const std::size_t checks = std::min<std::size_t>(4, heldout.size());
    std::size_t clsEqual = 0, sahEqual = 0, rejected = 0;
    for (std::size_t i = 0; i < checks; ++i) {
        const std::uint32_t view = heldout[i];
        const spatial::DatasetRecord& rec = ds_.records[view];
        DecideTrees(static_cast<int>(view));
        if (!decision_.valid || decision_.cell != picks0[i]) {
            report = lines + "view " + std::to_string(view) + ": the picked cell differs from the winner's";
            return false;
        }
        labelRays_.clear();
        camera::ViewpointMetricProfiler::GenerateRayGrid(ds_.poses[view].camera, ds_.evalCfg.rayGridResolution,
                                                         ds_.evalCfg.aspectRatio, labelRays_, 0);
        const Counted cls = Count(*shownTree_, labelRays_);
        const Counted sah = Count(sahTree_, labelRays_);
        rejected += decision_.degenerate ? 1 : 0;
        const float storedCls = decision_.degenerate ? rec.sahCost : rec.costVector[decision_.cell];
        clsEqual += static_cast<float>(cls.cost) == storedCls ? 1 : 0;
        sahEqual += static_cast<float>(sah.cost) == rec.sahCost ? 1 : 0;
    }
    char buf[256];
    std::snprintf(buf, sizeof(buf), "%zu of %zu views: classifier counted cost equals the stored label, %zu of %zu SAH; "
                  "%zu rejected on the label grid",
                  clsEqual, checks, sahEqual, checks, rejected);
    report = lines + buf;
    decision_ = Decision{};
    countedView_ = -1;
    return clsEqual == checks && sahEqual == checks;
}

int SplitClassifier56Feature::FindView(const Camera3D& camera) const noexcept {
    int best = -1;
    float bestD2 = std::numeric_limits<float>::max();
    for (std::size_t v = 0; v < ds_.poses.size(); ++v) {
        const Vector3 d = Vector3Subtract(ds_.poses[v].camera.position, camera.position);
        const float d2 = Vector3DotProduct(d, d);
        if (d2 < bestD2) {
            bestD2 = d2;
            best = static_cast<int>(v);
        }
    }
    const float tol = 1e-3f * boundsRadius_;
    return best >= 0 && bestD2 <= tol * tol ? best : -1;
}

void SplitClassifier56Feature::DecideTrees(int view) {
    decision_ = Decision{};
    decision_.view = view;
    const spatial::EvaluatorConfig& cfg = ds_.evalCfg;
    const Camera3D& camera = ds_.poses[static_cast<std::size_t>(view)].camera;

    std::array<float, split56::kPoseDim> enc{};
    split56::EncodePose(ds_.records[static_cast<std::size_t>(view)].pose, norm_, enc);
    std::uint32_t cell = 0;
    std::string err;
    if (!nets_[0]->Pick(enc, cell, err) || cell >= split56::kCells) return; // not valid: nothing shown
    decision_.valid = true;
    decision_.cell = cell;

    const spatial::FamilyContext ctx{ camera, ds_.provenance.sceneBounds, tris_, nullptr, cfg.minTriangleRatio };
    axis_->Generate(ctx, candidates_);
    const spatial::FamilyCandidate& cand = candidates_[cell];
    decision_.plane = cand.plane;

    // The label grid decides a rejection, as the winner's labeler and nosp_pred_eval do.
    labelRays_.clear();
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, cfg.rayGridResolution, cfg.aspectRatio, labelRays_, 0);
    hits_.assign(labelRays_.size(), spatial::RayHit{});
    const spatial::OptimalSliceEvaluator::FixedPlaneScore score =
        spatial::OptimalSliceEvaluator::ScoreFixedPlane(tris_, cand.plane, labelRays_, hits_, indices_, arena_, cfg);
    spatial::SplitConstrainedBuilder::BuildDefaultSAH(tris_, cfg.buildConfig, arena_, sahTree_);
    decision_.degenerate = !(score.valid && !cand.degenerate);
    if (decision_.degenerate) {
        shownTree_ = &sahTree_;
    } else {
        spatial::SplitConstrainedBuilder::BuildWithSplit(tris_, cand.plane, cfg.buildConfig, arena_, clsTree_);
        shownTree_ = &clsTree_;
    }
    decision_.haveSahPlane = SahRootPlane(sahTree_, tris_, decision_.sahPlane);
}

SplitClassifier56Feature::Counted SplitClassifier56Feature::Count(const spatial::FlatBVH& bvh, std::span<const Ray> rays) {
    const spatial::EvaluatorConfig& cfg = ds_.evalCfg;
    camera::ViewpointProfilerConfig prof;
    prof.gridResolution = cfg.rayGridResolution;
    prof.aspectRatio = cfg.aspectRatio;
    prof.ct = cfg.ct;
    prof.ci = cfg.ci;
    hits_.assign(rays.size(), spatial::RayHit{});
    const camera::ViewpointMetrics m = camera::ViewpointMetricProfiler::ProfileViewpoint(bvh, tris_, rays, hits_, prof);
    return Counted{ m.primaryCost, m.boxTests, m.triTests };
}

void SplitClassifier56Feature::CountTrees(int view) {
    const Camera3D& camera = ds_.poses[static_cast<std::size_t>(view)].camera;
    const spatial::EvaluatorConfig& cfg = ds_.evalCfg;
    std::uint32_t seeds[4] = {};
    std::size_t count = 0;
    JitterSeeds(grid_, seeds, count);
    Counted cls{}, sah{};
    for (std::size_t k = 0; k < count; ++k) {
        rays_.clear();
        camera::ViewpointMetricProfiler::GenerateRayGrid(camera, cfg.rayGridResolution, cfg.aspectRatio, rays_, seeds[k]);
        const Counted c = Count(*shownTree_, rays_);
        const Counted s = Count(sahTree_, rays_);
        cls.cost += c.cost;
        cls.boxTests += c.boxTests;
        cls.triTests += c.triTests;
        sah.cost += s.cost;
        sah.boxTests += s.boxTests;
        sah.triTests += s.triTests;
    }
    const double n = static_cast<double>(std::max<std::size_t>(count, 1));
    clsCount_ = Counted{ cls.cost / n, cls.boxTests / std::max<std::size_t>(count, 1), cls.triTests / std::max<std::size_t>(count, 1) };
    sahCount_ = Counted{ sah.cost / n, sah.boxTests / std::max<std::size_t>(count, 1), sah.triTests / std::max<std::size_t>(count, 1) };
    countedView_ = view;
    countedGrid_ = grid_;
}

void SplitClassifier56Feature::Decide(const Camera3D& camera, float aspect) {
    const auto t0 = std::chrono::steady_clock::now();
    viewProj_ = PlainPipeline::ViewProjection(camera, aspect);
    eye_ = camera.position;
    if (loaded_) {
        const int view = FindView(camera);
        if (view < 0) {
            decision_ = Decision{};
            countedView_ = -1;
        } else {
            if (view != decision_.view) DecideTrees(view);
            if (decision_.valid && (view != countedView_ || grid_ != countedGrid_)) CountTrees(view);
        }
    }
    stats_.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
    stats_.objectsKept = loaded_ ? 1 : 0;
    stats_.objectsTotal = loaded_ ? 1 : 0;
    stats_.trianglesDrawn = loaded_ ? tris_.size() : 0;
    stats_.countedCost = -1.0;
    stats_.countedCostName = nullptr;
    baseline_ = stats_;
    baseline_.countedCost = -1.0;
    if (loaded_ && countedView_ >= 0 && decision_.valid && countedView_ == decision_.view) {
        stats_.countedCost = clsCount_.cost;
        stats_.countedCostName = GridName(countedGrid_);
        baseline_.countedCost = sahCount_.cost;
        baseline_.countedCostName = GridName(countedGrid_);
    }
}

void SplitClassifier56Feature::AppendPlane(const spatial::SplitPlane& plane, float r, float g, float b, float a,
                                           std::vector<float>& out) const {
    // The plane n . x = d through the bunny's centre, as a square of 1.3 bounding radii on each side.
    const Vector3 n = Vector3Normalize(plane.normal);
    const float offset = Vector3DotProduct(n, boundsCenter_) - plane.d;
    const Vector3 p0 = Vector3Subtract(boundsCenter_, Vector3Scale(n, offset));
    const Vector3 helper = std::fabs(n.x) < 0.9f ? Vector3{ 1, 0, 0 } : Vector3{ 0, 1, 0 };
    const Vector3 u = Vector3Normalize(Vector3CrossProduct(n, helper));
    const Vector3 v = Vector3CrossProduct(n, u);
    const float L = 1.3f * boundsRadius_;
    const Vector3 corner[4] = {
        Vector3Add(p0, Vector3Add(Vector3Scale(u, L), Vector3Scale(v, L))),
        Vector3Add(p0, Vector3Add(Vector3Scale(u, -L), Vector3Scale(v, L))),
        Vector3Add(p0, Vector3Add(Vector3Scale(u, -L), Vector3Scale(v, -L))),
        Vector3Add(p0, Vector3Add(Vector3Scale(u, L), Vector3Scale(v, -L))),
    };
    const int order[6] = { 0, 1, 2, 0, 2, 3 };
    for (const int k : order) {
        const Vector3& p = corner[k];
        out.insert(out.end(), { p.x, p.y, p.z, n.x, n.y, n.z, r, g, b, a });
    }
}

void SplitClassifier56Feature::Submit() {
    if (!loaded_) return;
    rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written
    rlEnableDepthTest();
    rlDisableBackfaceCulling();
    rlDisableColorBlend();
    rlEnableShader(program_);
    rlSetUniformMatrix(vpLoc_, viewProj_);
    const float eye[3] = { eye_.x, eye_.y, eye_.z };
    rlSetUniform(eyeLoc_, eye, RL_SHADER_UNIFORM_VEC3, 1);

    const float lit = 1.0f;
    rlSetUniform(litLoc_, &lit, RL_SHADER_UNIFORM_FLOAT, 1);
    rlEnableVertexArray(meshVao_);
    rlDrawVertexArray(0, static_cast<int>(meshVertices_));
    rlDisableVertexArray();

    // The two root planes: the classifier's pick (orange; none when the label grid rejects it) and SAH's (blue).
    planeData_.clear();
    if (decision_.valid && !decision_.degenerate) AppendPlane(decision_.plane, 1.0f, 0.55f, 0.15f, 0.55f, planeData_);
    if (decision_.valid && decision_.haveSahPlane) AppendPlane(decision_.sahPlane, 0.25f, 0.55f, 1.0f, 0.45f, planeData_);
    if (!planeData_.empty()) {
        const float unlit = 0.0f;
        rlSetUniform(litLoc_, &unlit, RL_SHADER_UNIFORM_FLOAT, 1);
        rlUpdateVertexBuffer(planeVbo_, planeData_.data(), static_cast<int>(planeData_.size() * sizeof(float)), 0);
        rlEnableColorBlend();
        rlSetBlendMode(RL_BLEND_ALPHA);
        rlEnableVertexArray(planeVao_);
        rlDrawVertexArray(0, static_cast<int>(planeData_.size() / kVertexFloats));
        rlDisableVertexArray();
    }
    rlDisableShader();
    // raylib draws with alpha blending on by default (text glyphs need it): restore that state for the panel.
    rlSetBlendMode(RL_BLEND_ALPHA);
    rlEnableColorBlend();
}

bool SplitClassifier56Feature::BuildGpu(std::string& error) {
    // The bunny: flat normals and one colour, one static buffer.
    std::vector<float> mesh;
    mesh.reserve(tris_.size() * 3 * kVertexFloats);
    for (const spatial::Triangle& t : tris_) {
        Vector3 n = Vector3CrossProduct(Vector3Subtract(t.v1, t.v0), Vector3Subtract(t.v2, t.v0));
        n = Vector3Length(n) > 0.0f ? Vector3Normalize(n) : Vector3{ 0, 0, 1 };
        for (const Vector3* p : { &t.v0, &t.v1, &t.v2 }) {
            mesh.insert(mesh.end(), { p->x, p->y, p->z, n.x, n.y, n.z, 0.86f, 0.80f, 0.72f, 1.0f });
        }
    }
    meshVertices_ = mesh.size() / kVertexFloats;

    program_ = rlLoadShaderProgram(kVertexShader, kFragmentShader);
    if (program_ == 0 || program_ == rlGetShaderIdDefault()) {
        program_ = 0;
        error = "56: the shader failed to build (see the log above)";
        return false;
    }
    vpLoc_ = rlGetLocationUniform(program_, "uVp");
    eyeLoc_ = rlGetLocationUniform(program_, "uEye");
    litLoc_ = rlGetLocationUniform(program_, "uLit");

    const auto layout = [] {
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, static_cast<int>(kVertexBytes), 0);
        rlEnableVertexAttribute(0);
        rlSetVertexAttribute(1, 3, RL_FLOAT, false, static_cast<int>(kVertexBytes), 12);
        rlEnableVertexAttribute(1);
        rlSetVertexAttribute(2, 4, RL_FLOAT, false, static_cast<int>(kVertexBytes), 24);
        rlEnableVertexAttribute(2);
    };
    meshVao_ = rlLoadVertexArray();
    rlEnableVertexArray(meshVao_);
    meshVbo_ = rlLoadVertexBuffer(mesh.data(), static_cast<int>(mesh.size() * sizeof(float)), false);
    layout();
    rlDisableVertexArray();

    // The planes: two squares, rewritten each frame.
    planeVao_ = rlLoadVertexArray();
    rlEnableVertexArray(planeVao_);
    planeVbo_ = rlLoadVertexBuffer(nullptr, static_cast<int>(12 * kVertexBytes), true);
    layout();
    rlDisableVertexArray();

    if (meshVao_ == 0 || meshVbo_ == 0 || planeVao_ == 0 || planeVbo_ == 0) {
        error = "56: GPU buffer creation failed";
        return false;
    }
    return true;
}

void SplitClassifier56Feature::FreeGpu() {
    if (planeVbo_ != 0) rlUnloadVertexBuffer(planeVbo_);
    if (planeVao_ != 0) rlUnloadVertexArray(planeVao_);
    if (meshVbo_ != 0) rlUnloadVertexBuffer(meshVbo_);
    if (meshVao_ != 0) rlUnloadVertexArray(meshVao_);
    if (program_ != 0) rlUnloadShaderProgram(program_);
    planeVbo_ = planeVao_ = meshVbo_ = meshVao_ = program_ = 0;
}

void SplitClassifier56Feature::Unload() {
    FreeGpu();
    tris_.clear();
    tris_.shrink_to_fit();
    ds_ = spatial::LoadedDataset{};
    records_ = 0;
    nets_.clear();
    axis_.reset();
    candidates_.clear();
    candidates_.shrink_to_fit();
    labelRays_.clear();
    labelRays_.shrink_to_fit();
    rays_.clear();
    rays_.shrink_to_fit();
    hits_.clear();
    hits_.shrink_to_fit();
    indices_.clear();
    indices_.shrink_to_fit();
    arena_ = spatial::BuildArena{};
    sahTree_ = spatial::FlatBVH{};
    clsTree_ = spatial::FlatBVH{};
    shownTree_ = nullptr;
    decision_ = Decision{};
    countedView_ = -1;
    planeData_.clear();
    planeData_.shrink_to_fit();
    meshVertices_ = 0;
    checkReport_.clear();
    stats_ = FrameStats{};
    baseline_ = FrameStats{};
    loaded_ = false;
}

std::size_t SplitClassifier56Feature::ExtraMemoryBytes() const noexcept {
    std::size_t bytes = ds_.records.capacity() * sizeof(spatial::DatasetRecord) +
                        ds_.poses.capacity() * sizeof(camera::OrbitPose) + tris_.capacity() * sizeof(spatial::Triangle);
    for (const auto& net : nets_) bytes += net->FileBytes();
    for (const spatial::FlatBVH* t : { &sahTree_, &clsTree_ }) {
        bytes += t->nodes.capacity() * sizeof(spatial::BvhNode) + t->primIndices.capacity() * sizeof(std::uint32_t);
    }
    bytes += (labelRays_.capacity() + rays_.capacity()) * sizeof(Ray) + hits_.capacity() * sizeof(spatial::RayHit);
    bytes += indices_.capacity() * sizeof(std::uint32_t) + candidates_.capacity() * sizeof(spatial::FamilyCandidate);
    bytes += planeData_.capacity() * sizeof(float);
    bytes += (meshVertices_ + 12) * kVertexBytes; // GPU: the bunny and the two planes
    return bytes;
}

bool SplitClassifier56Feature::CameraAt(std::size_t frame, Camera3D& out) const noexcept {
    if (!loaded_ || frame >= ds_.poses.size()) return false;
    out = ds_.poses[frame].camera;
    return true;
}

std::unique_ptr<SceneFeature> MakeSplitClassifier56() { return std::make_unique<SplitClassifier56Feature>(); }

} // namespace nosp::features
