// Idea 205's growth rule as a runnable feature (plan_app_ports_180_183_205_212.md, section 205). An own-scene feature: one
// mesh and its group boxes, moved along the record's synthetic motion (paths 64 to 95, 32 frames each; the owner's own mesh
// when a session is active, its tree and motion from the session folder). Each frame GrowthRule205 plays one frame with both
// rules, the two updates timed on the CPU in alternating order. The panel shows, for both rules, the mean update time per
// frame over the last complete 32-frame path (the headline; the last frame alone is not shown), and the tree quality (the
// growth rule's SAH sum over the engine rule's, over the last complete path) against the 5 % limit (1.05). The live numbers are
// illustrative: they are measured in this app's frame, not in the record's timed rounds. Drawn: the group boxes (grey), the
// subtrees the growth rule rebuilt this frame (orange) and the whole tree when the engine rule rebuilt (blue).
#include "nosp/features/SceneFeature.hpp"
#include "nosp/features/DataRoot.hpp"
#include "nosp/features/GrowthRule205.hpp"
#include "nosp/render/MeshAsset.hpp"

#include "raylib.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <memory>
#include <string>
#include <vector>

namespace nosp::features {

namespace {

// The record's inputs (read only): the tree of the fresh test mesh F1_T100k_1. The motion: the cut of paths 64 to 95 when it is
// packaged (tools/package/replay_data/205, layout in GrowthRule205.hpp), else the full recorded motion (96 paths).
constexpr const char* kTreeRel = "winning_ideas/_output/205_growth_rule_five_percent/full/04_tree/F1_T100k_1/tree.bin";
constexpr const char* kCutRel = "tools/package/replay_data/205/F1_T100k_1_motion_paths64_95.bin";
constexpr const char* kSahName = "tree quality against the engine rule (limit 1.05)";
constexpr float kPi = 3.14159265f;

const Color kGroupBox{ 120, 130, 145, 90 };
const Color kGrowthRoot{ 255, 150, 40, 255 }; // a subtree the growth rule re-split this frame
const Color kEngineRoot{ 60, 150, 255, 255 }; // the whole tree, when the engine rule rebuilt it this frame

BoundingBox ToBox(const std::array<float, GrowthRule205::kBoxFloats>& b) {
    return BoundingBox{ Vector3{ b[0], b[1], b[2] }, Vector3{ b[3], b[4], b[5] } };
}

BoundingBox GroupBox(const float* b) {
    return BoundingBox{ Vector3{ b[0], b[1], b[2] }, Vector3{ b[3], b[4], b[5] } };
}

class GrowthRuleFeature205 final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "205"; }
    const char* Title() const noexcept override { return "205 growth rule (5 % limit)"; }
    const char* Summary() const noexcept override {
        return "Each frame the tree's boxes are refit, and only the subtrees whose boxes grew past 2.5 times their area are "
               "re-split, instead of rebuilding the whole tree when its SAH sum grows past 1.2 times; no network, CPU only. "
               "Live numbers are illustrative.";
    }
    const char* Limit() const noexcept override {
        return "Recorded for meshes of about 80k to 130k triangles only, with the tree up to 5 % worse in SAH sum; on 250k and "
               "500k triangle meshes the trees are 5.0 % and 9.5 % worse.";
    }

    bool OwnScene() const noexcept override { return true; }
    // One turn of the orbit is one pass over the test paths: 32 paths of 32 frames, the frames in the order Advance plays them.
    std::size_t OwnPathLength() const noexcept override { return gr_.Frames() * GrowthRule205::kPathCount; }
    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        const std::size_t length = OwnPathLength();
        if (!gr_.Loaded() || frame >= length) return false;
        // A slow orbit about the scene's centre: one full turn over all of the test paths' frames.
        const float a = 2.0f * kPi * static_cast<float>(frame) / static_cast<float>(length);
        const float d = 1.1f * diag_;
        out.target = centre_;
        out.up = Vector3{ 0.0f, 1.0f, 0.0f };
        out.fovy = 45.0f;
        out.projection = CAMERA_PERSPECTIVE;
        out.position = Vector3{ centre_.x + d * std::cos(a), centre_.y + 0.35f * d, centre_.z + d * std::sin(a) };
        return true;
    }

    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (progress) progress("growth rule: finding the tree and the motion", 0.05f);
        std::string treePath;
        std::string motionPath;
        if (dataroot::ActiveFor("205")) {
            // The owner's own mesh: the session folder's tree and motion (tools/sessions_sandbox/ideas/x205.py).
            const std::string mesh = dataroot::ActiveSession().meshName;
            treePath = dataroot::ResolveIdeaPath("205", "03_tree/" + mesh + "/tree.bin", "");
            motionPath = dataroot::ResolveIdeaPath("205", "04_motion/" + mesh + "/motion.bin", "");
            if (treePath.empty() || motionPath.empty()) {
                error = "the session's tree or motion path is not inside the session folder (mesh " + mesh + ")";
                return false;
            }
        } else {
            treePath = render::ResolveAssetPath(kTreeRel);
            if (treePath.empty()) {
                error = std::string("the recorded tree is missing: ") + kTreeRel;
                return false;
            }
            motionPath = render::ResolveAssetPath(kCutRel);
            if (motionPath.empty()) {
                error = std::string("the recorded motion cut is missing (written from idea 205's recorded motion, paths 64 to 95): ") + kCutRel;
                return false;
            }
        }
        if (progress) progress("growth rule: reading the tree and the test paths", 0.5f);
        if (!gr_.Load(treePath, motionPath, error)) return false;

        const std::array<float, GrowthRule205::kBoxFloats> box = gr_.RootBox();
        centre_ = Vector3{ 0.5f * (box[0] + box[3]), 0.5f * (box[1] + box[4]), 0.5f * (box[2] + box[5]) };
        const float dx = box[3] - box[0], dy = box[4] - box[1], dz = box[5] - box[2];
        diag_ = std::max(1.0e-3f, std::sqrt(dx * dx + dy * dy + dz * dz));
        stats_ = FrameStats{};
        baseline_ = FrameStats{};
        stats_.objectsTotal = gr_.Groups();
        baseline_.objectsTotal = gr_.Groups();
        if (progress) progress("growth rule: ready", 1.0f);
        return true;
    }

    void Unload() override {
        gr_.Unload();
        update_ = GrowthRule205::FrameUpdate{};
        stats_ = FrameStats{};
        baseline_ = FrameStats{};
    }

    std::size_t ExtraMemoryBytes() const noexcept override { return gr_.ExtraBytes(); }

    void Decide(const Camera3D& camera, float /*aspect*/) override {
        camera_ = camera;
        if (!gr_.Loaded()) return;
        GrowthRule205::FrameUpdate u;
        if (!gr_.Advance(u)) return;
        update_ = u;
        const std::size_t groups = gr_.Groups();
        stats_.objectsTotal = groups;
        stats_.objectsKept = groups; // every group box is refit each frame: nothing is skipped
        stats_.groupsDrawn = u.growthRoots;
        // Headline: the mean update per frame over the last complete path, for each rule (not the last frame alone).
        stats_.decideUs = gr_.LastPathGrowthUs();
        stats_.countedCost = gr_.LastPathSahRatio(); // tree quality: shown against the limit, see CountedCostIsQualityLimit
        stats_.countedCostName = kSahName;
        baseline_.objectsTotal = groups;
        baseline_.objectsKept = groups;
        baseline_.groupsDrawn = u.engineRebuilds;
        baseline_.decideUs = gr_.LastPathEngineUs();
        baseline_.countedCost = 1.0;
        baseline_.countedCostName = kSahName;
    }

    void Submit() override {
        if (!gr_.Loaded()) return;
        const float* boxes = gr_.GroupBoxes();
        if (boxes == nullptr) return;
        BeginMode3D(camera_);
        for (std::size_t g = 0; g < gr_.Groups(); ++g) {
            DrawBoundingBox(GroupBox(boxes + g * GrowthRule205::kBoxFloats), kGroupBox);
        }
        for (const std::int32_t root : gr_.GrowthRoots()) {
            DrawBoundingBox(ToBox(gr_.GrowthNodeBox(root)), kGrowthRoot);
        }
        if (update_.engineRebuilds > 0) DrawBoundingBox(ToBox(gr_.RootBox()), kEngineRoot);
        EndMode3D();
    }

    const FrameStats& Stats() const noexcept override { return stats_; }
    const FrameStats* OwnBaselineStats() const noexcept override { return &baseline_; }
    const char* OwnBaselineName() const noexcept override {
        return "engine rule (refit each frame, rebuild the whole tree past 1.2 times the SAH sum)";
    }

    // The counted figure is the tree quality against the 5 % limit (1.05), and the time verdict still runs.
    bool CountedCostIsQualityLimit() const override { return true; }

    // Shown, not recorded: the rebuild counts so far, the means over the last path, and the tree quality against the limit.
    void LiveRows(std::vector<std::string>& rows) const override {
        if (!gr_.Loaded()) return;
        std::array<char, 110> line{};
        std::snprintf(line.data(), line.size(), "rebuilds so far: growth rule %zu subtrees, engine rule %zu whole-tree rebuilds",
                      gr_.GrowthRebuilds(), gr_.EngineRebuilds());
        rows.emplace_back(line.data());
        std::snprintf(line.data(), line.size(),
                      "mean update per frame over the last %zu-frame path: growth %.1f us, engine %.1f us", gr_.Frames(),
                      gr_.LastPathGrowthUs(), gr_.LastPathEngineUs());
        rows.emplace_back(line.data());
        std::snprintf(line.data(), line.size(), "tree quality %.3f against the engine rule (the limit is 1.050, 5 %% worse)",
                      gr_.LastPathSahRatio());
        rows.emplace_back(line.data());
    }

private:
    GrowthRule205 gr_;
    GrowthRule205::FrameUpdate update_{};
    FrameStats stats_{};
    FrameStats baseline_{};
    Camera3D camera_{};
    Vector3 centre_{ 0.0f, 0.0f, 0.0f };
    float diag_ = 1.0f;
};

} // namespace

std::unique_ptr<SceneFeature> MakeGrowthRule205() { return std::make_unique<GrowthRuleFeature205>(); }

} // namespace nosp::features
