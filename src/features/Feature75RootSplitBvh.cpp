// Winner 75 (root split over bvh-index) and winner 81 (its timed walk), as a runnable own-scene feature (batch 2,
// owner 2026-11-21). Read the pattern from Feature168StoredTable.cpp; the inputs, the kNN pick and the 153 trees are
// in RootSplit75Io.hpp / .cpp.
//
// Scene: the canonical bunny (4,968 triangles). Load builds the 153 joined trees, the plain bvh-index tree and the
// default SAH tree, and checks the picks and the counted costs against the winner's recorded outputs on all 216
// held-out views (the path). Each frame of the path:
//   Decide (CPU): the kNN pick for the view's key (not timed, as the winner's time excludes it), then the view's 64 x
//     64 rays traced with the picked tree and with the default SAH tree (TraverseCountedTree<false>, steady_clock: the
//     winner's 81 timer), and the counted cost of both (TraverseCountedTree<true>, outside the clock);
//   Submit (GPU): the ray-cast depth image of the picked tree, drawn across the viewport and timed with a GPU query.
// The panel's baseline is the default SAH tree on the same rays (OwnBaselineStats).
#include "nosp/features/SceneFeature.hpp"

#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/DataRoot.hpp"
#include "nosp/features/RootSplit75Io.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "raylib.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>
#include <vector>

namespace nosp::features {

namespace {

using root75::Inputs;
using root75::Picker;
using root75::Trees;
using spatial::CountedScratch;
using spatial::CountedTree;
using spatial::RayHit;
using spatial::TraversalStats;

constexpr double kMiB = 1024.0 * 1024.0;
constexpr int kImage = static_cast<int>(root75::kRays); // the depth picture: one pixel per ray
constexpr const char* kCountedName = "traversal cost (counted, 64 x 64 rays)";

/// Walk every ray of \p rays on \p tree, uncounted, and keep each ray's hit. Returns the wall time in microseconds.
double TimedWalk(const CountedTree& tree, std::span<const spatial::Triangle> tris, std::span<const Ray> rays,
                 CountedScratch& scratch, std::vector<RayHit>& hits) {
    const auto t0 = std::chrono::steady_clock::now();
    for (std::size_t i = 0; i < rays.size(); ++i) hits[i] = spatial::TraverseCountedTree<false>(tree, tris, rays[i], scratch);
    return std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
}

class RootSplitFeature75 final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "75"; }
    const char* Title() const noexcept override { return "75 + 81 root split over the BVH"; }
    const char* Summary() const noexcept override {
        return "Each view picks one of 153 root splits, each with two bvh-index subtrees under it, by a nearest-neighbour "
               "lookup, and ray-casts the view with that tree and with the default SAH tree.";
    }
    const char* Limit() const noexcept override {
        return "Counted cost and walk time on the bunny's 216 held-out views only; the walk time leaves out the kNN lookup "
               "and the 153 prebuilt trees.";
    }

    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override { return inputs_.path.size(); }
    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        if (frame >= inputs_.path.size()) return false;
        out = inputs_.poses[inputs_.path[frame]].camera;
        return true;
    }

    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (progress) progress("root split: reading the bunny", 0.0f);
        // The recorded run pins the canonical bunny; a session's mesh is checked against its session.json hash.
        const bool session = features::dataroot::ActiveFor("75");
        const std::string meshPath = session ? features::dataroot::ActiveSession().meshPath : render::ResolveBunnyAssetPath();
        if (meshPath.empty()) {
            error = std::string("the canonical mesh is missing: ") + render::kBunnyAssetRelativePath;
            return false;
        }
        const std::string expectedSha = features::dataroot::ExpectedMeshSha256("75", render::kBunnyAssetSha256);
        std::string sha, shaErr;
        if (!spatial::ComputeFileSha256Hex(meshPath, sha, &shaErr) || (!expectedSha.empty() && sha != expectedSha)) {
            error = session ? "your session's mesh does not match its session.json hash: " + meshPath
                            : "refusing an unverified canonical bunny at " + meshPath;
            return false;
        }
        render::MeshLoadResult mesh = render::LoadObjMesh(meshPath);
        if (!mesh.ok || mesh.mesh.Empty()) {
            error = "the bunny has no usable triangles: " + meshPath;
            return false;
        }
        tris_ = mesh.mesh.triangles;

        if (progress) progress("root split: reading the winner's inputs", 0.05f);
        if (!root75::LoadInputs(inputs_, error)) return false;
        picker_.Build(inputs_);

        if (progress) progress("root split: building 153 trees", 0.1f);
        const auto onPlane = [&](std::size_t done, std::size_t total) {
            if (progress) progress("root split: tree " + std::to_string(done) + " of " + std::to_string(total),
                                   0.1f + 0.8f * static_cast<float>(done) / static_cast<float>(total));
        };
        if (!root75::BuildTrees(tris_, trees_, error, onPlane)) return false;
        std::printf("[NOSP] 75 root split: %zu triangles, 153 planes (%zu rejected), plain and SAH trees built; "
                    "build %.2f s, %.1f MB of trees\n",
                    tris_.size(), static_cast<std::size_t>(std::count(trees_.rejected.begin(), trees_.rejected.end(), 1)),
                    trees_.buildSeconds, static_cast<double>(trees_.bytes) / kMiB);

        if (progress) progress("root split: checking against the winner's outputs", 0.92f);
        CheckAgainstWinner();

        rays_.reserve(static_cast<std::size_t>(kImage) * kImage);
        hitsPicked_.assign(static_cast<std::size_t>(kImage) * kImage, RayHit{});
        hitsSah_.assign(static_cast<std::size_t>(kImage) * kImage, RayHit{});
        pixels_.assign(static_cast<std::size_t>(kImage) * kImage * 4, 0);
        const Image image{ pixels_.data(), kImage, kImage, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8 };
        texture_ = LoadTextureFromImage(image);
        if (texture_.id == 0) {
            error = "the depth picture's texture could not be created";
            Unload();
            return false;
        }
        rlTextureParameters(texture_.id, RL_TEXTURE_MAG_FILTER, RL_TEXTURE_FILTER_NEAREST);
        rlTextureParameters(texture_.id, RL_TEXTURE_MIN_FILTER, RL_TEXTURE_FILTER_NEAREST);
        loaded_ = true;
        if (progress) progress("root split: ready", 1.0f);
        std::printf("[NOSP] 75 extra memory: %.1f MB\n", static_cast<double>(ExtraMemoryBytes()) / kMiB);
        return true;
    }

    void Unload() override {
        if (texture_.id != 0) UnloadTexture(texture_);
        texture_ = Texture2D{};
        trees_ = Trees{};
        inputs_ = Inputs{};
        tris_.clear();
        rays_.clear();
        hitsPicked_.clear();
        hitsSah_.clear();
        pixels_.clear();
        stats_ = FrameStats{};
        baseline_ = FrameStats{};
        loaded_ = false;
    }

    std::size_t ExtraMemoryBytes() const noexcept override {
        std::size_t bytes = trees_.bytes;
        bytes += inputs_.costs.capacity() * sizeof(double) + inputs_.sah.capacity() * sizeof(double) +
                 inputs_.plain.capacity() * sizeof(double) + inputs_.keyDirection.capacity() * sizeof(double) +
                 inputs_.keyLogRadius.capacity() * sizeof(double);
        bytes += picker_.Bytes();
        bytes += rays_.capacity() * sizeof(Ray) + (hitsPicked_.capacity() + hitsSah_.capacity()) * sizeof(RayHit);
        bytes += pixels_.capacity();
        bytes += static_cast<std::size_t>(kImage) * kImage * 4; // the texture on the GPU
        return bytes;
    }

    void Decide(const Camera3D& camera, float /*aspect*/) override {
        if (!loaded_) return;
        // The view's key: the pose of the path view nearest to the camera (exact on the path).
        const std::size_t row = NearestPathRow(camera);
        const double key[3] = { inputs_.keyDirection[row * 3], inputs_.keyDirection[row * 3 + 1],
                                inputs_.keyDirection[row * 3 + 2] };
        const std::uint32_t plane = picker_.Pick(key, inputs_.keyLogRadius[row]);
        const bool rejected = trees_.rejected[plane] != 0;
        const CountedTree& picked = rejected ? trees_.plain : trees_.planes[plane];
        const CountedTree& sah = trees_.sah;

        GenerateRays(camera);

        // Both walks, alternating which goes first from frame to frame, so neither keeps the warmer caches. The
        // scratch is reserved for each tree before its clock starts.
        double tPicked = 0.0, tSah = 0.0;
        if ((frame_++ & 1u) == 0u) {
            tPicked = TimedWalkTree(picked, hitsPicked_);
            tSah = TimedWalkTree(sah, hitsSah_);
        } else {
            tSah = TimedWalkTree(sah, hitsSah_);
            tPicked = TimedWalkTree(picked, hitsPicked_);
        }
        const double countedPicked = root75::CountedCost(picked, tris_, rays_, scratch_);
        const double countedSah = root75::CountedCost(sah, tris_, rays_, scratch_);

        stats_ = FrameStats{};
        stats_.objectsTotal = 1;
        stats_.objectsKept = 1;
        stats_.decideUs = tPicked;
        stats_.countedCost = countedPicked;
        stats_.countedCostName = kCountedName;
        baseline_ = FrameStats{};
        baseline_.objectsTotal = 1;
        baseline_.objectsKept = 1;
        baseline_.decideUs = tSah;
        baseline_.countedCost = countedSah;
        baseline_.countedCostName = kCountedName;
        BuildDepthPicture();
    }

    void Submit() override {
        if (!loaded_ || texture_.id == 0) return;
        UpdateTexture(texture_, pixels_.data());
        rlDisableDepthTest(); // the picture is 2D; restored below
        const int width = rlGetFramebufferWidth();
        const int height = rlGetFramebufferHeight();
        const float side = 0.9f * static_cast<float>(std::min(width, height));
        const Rectangle src{ 0.0f, 0.0f, static_cast<float>(kImage), static_cast<float>(kImage) };
        const Rectangle dst{ 0.5f * (static_cast<float>(width) - side), 0.5f * (static_cast<float>(height) - side),
                             side, side };
        timer_.Begin();
        DrawTexturePro(texture_, src, dst, Vector2{ 0.0f, 0.0f }, 0.0f, WHITE);
        rlDrawRenderBatchActive(); // flush inside the timed region
        timer_.End();
        rlEnableDepthTest(); // restore the depth test the mesh features leave on
        stats_.gpuUs = timer_.LastMicroseconds();
    }

    const FrameStats& Stats() const noexcept override { return stats_; }
    const FrameStats* OwnBaselineStats() const noexcept override { return &baseline_; }
    const char* OwnBaselineName() const noexcept override { return "default SAH tree (same rays, same counted kernel)"; }

private:
    /// The nearest path view by eye and target: the app passes the path's own cameras, so its distance is 0.
    std::size_t NearestPathRow(const Camera3D& camera) const {
        std::size_t best = 0;
        double bestD = std::numeric_limits<double>::infinity();
        for (std::size_t i = 0; i < inputs_.path.size(); ++i) {
            const Camera3D& c = inputs_.poses[inputs_.path[i]].camera;
            const double dx = c.position.x - camera.position.x, dy = c.position.y - camera.position.y,
                         dz = c.position.z - camera.position.z;
            const double ex = c.target.x - camera.target.x, ey = c.target.y - camera.target.y,
                         ez = c.target.z - camera.target.z;
            const double d = dx * dx + dy * dy + dz * dz + ex * ex + ey * ey + ez * ez;
            if (d < bestD) {
                bestD = d;
                best = i;
            }
        }
        return inputs_.path[best];
    }

    /// The winner's rays: 64 x 64 on this camera, jitter 0, aspect 1 (as the winner's tool).
    void GenerateRays(const Camera3D& camera) {
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera, root75::kRays, 1.0f, rays_, 0);
        hitsPicked_.resize(rays_.size());
        hitsSah_.resize(rays_.size());
    }

    /// Reserve the scratch for \p tree (outside the clock), then the timed walk of the rays.
    double TimedWalkTree(const CountedTree& tree, std::vector<RayHit>& hits) {
        if (!scratch_.IsReservedFor(tree)) scratch_.Reserve(tree);
        return TimedWalk(tree, tris_, rays_, scratch_, hits);
    }

    /// Depth picture of the picked tree: near is bright, far is dark, a miss is navy.
    void BuildDepthPicture() {
        float tMin = std::numeric_limits<float>::infinity(), tMax = -1.0f;
        for (const RayHit& h : hitsPicked_) {
            if (h.t < 0.0f) continue;
            tMin = std::min(tMin, h.t);
            tMax = std::max(tMax, h.t);
        }
        const float span = std::max(tMax - tMin, 1e-6f);
        for (std::size_t i = 0; i < hitsPicked_.size(); ++i) {
            unsigned char* px = &pixels_[i * 4];
            if (hitsPicked_[i].t < 0.0f) {
                px[0] = 18; px[1] = 22; px[2] = 34;
            } else {
                const float v = 1.0f - (hitsPicked_[i].t - tMin) / span; // 1 at the nearest hit
                const unsigned char g = static_cast<unsigned char>(40.0f + 215.0f * v);
                px[0] = g; px[1] = g; px[2] = static_cast<unsigned char>(60.0f + 195.0f * v);
            }
            px[3] = 255;
        }
    }

    /// The winner's own answers, on all 216 held-out views: the picked plane against the recorded pick, the picked
    /// tree's counted cost against the recorded joined cost (or plain, when rejected), and the default SAH tree's
    /// counted cost against idea 72's dataset SAH cost. Printed, never a reason to stop.
    void CheckAgainstWinner() {
        const auto t0 = std::chrono::steady_clock::now();
        std::size_t picksSame = 0, rejectedFlagsDiffer = 0, costSame = 0, sahSame = 0;
        double sumPicked = 0.0, sumSah = 0.0;
        CountedScratch scratch;
        std::vector<Ray> rays;
        for (std::size_t i = 0; i < inputs_.path.size(); ++i) {
            const std::size_t row = inputs_.path[i];
            const double key[3] = { inputs_.keyDirection[row * 3], inputs_.keyDirection[row * 3 + 1],
                                    inputs_.keyDirection[row * 3 + 2] };
            const std::uint32_t plane = picker_.Pick(key, inputs_.keyLogRadius[row]);
            if (static_cast<std::int32_t>(plane) == inputs_.recordedPicks[i]) ++picksSame;
            const bool rejected = trees_.rejected[plane] != 0;
            const double recorded = inputs_.costs[row * root75::kPlanes + plane];
            if (rejected != !std::isfinite(recorded)) ++rejectedFlagsDiffer;

            nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(inputs_.poses[row].camera, root75::kRays, 1.0f, rays, 0);
            const CountedTree& picked = rejected ? trees_.plain : trees_.planes[plane];
            const double expect = rejected ? inputs_.plain[row] : recorded;
            const double got = root75::CountedCost(picked, tris_, rays, scratch);
            if (std::fabs(got - expect) <= 1e-6 * std::max(1.0, std::fabs(expect))) ++costSame;
            const double sahGot = root75::CountedCost(trees_.sah, tris_, rays, scratch);
            sumPicked += got;
            sumSah += sahGot;
            if (std::fabs(sahGot - inputs_.sah[row]) <= 1e-6 * std::max(1.0, std::fabs(inputs_.sah[row]))) ++sahSame;
        }
        const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        const std::size_t n = inputs_.path.size();
        std::printf("[NOSP] 75 same answers on %zu held-out views: pick %zu, rejected flag differs %zu, picked counted "
                    "cost %zu, default SAH counted cost %zu (%.2f s)\n",
                    n, picksSame, rejectedFlagsDiffer, costSame, sahSame, seconds);
        std::printf("[NOSP] 75 counted (not time): picked / default SAH over the %zu held-out views = %.3f (sum ratio)\n",
                    n, sumSah > 0.0 ? sumPicked / sumSah : 0.0);
    }

    Inputs inputs_;
    Picker picker_;
    Trees trees_;
    std::vector<spatial::Triangle> tris_;
    std::vector<Ray> rays_;
    std::vector<RayHit> hitsPicked_, hitsSah_;
    std::vector<unsigned char> pixels_;
    CountedScratch scratch_;
    FrameStats stats_{};
    FrameStats baseline_{};
    render::gl::GpuTimer timer_;
    Texture2D texture_{};
    unsigned int frame_ = 0;
    bool loaded_ = false;
};

} // namespace

std::unique_ptr<SceneFeature> MakeRootSplitBvh75() { return std::make_unique<RootSplitFeature75>(); }

} // namespace nosp::features
