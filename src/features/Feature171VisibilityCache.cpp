// Winner 171 as a runnable scene feature (step 4 of plan_app_runnable_winners.md): the visibility caches of onion4,
// the cache and the network in VisibilityCache171 (shared with winner 175). This file times the two parts and reports,
// and draws the debug view (key G, off by default): each kept object tinted GREEN when its parts came from the cache and
// ORANGE when the network ran (a flash at the moment of a miss); for the object nearest the screen centre, its cached
// anchor eyes as small dots, the answering anchor's zone as a faint cone, and a label. Skipped parts are not drawn: they
// are chosen on the GPU, so drawing them would need a read-back.
#include "nosp/features/SceneFeature.hpp"
#include "nosp/features/StoredTable168Io.hpp" // DebugLine168 and the shared debug helpers (winner 168's view)
#include "nosp/features/VisibilityCache171.hpp"
#include "nosp/render/gl/GlApi.hpp"

#include "raymath.h"
#include "rlgl.h"

#include <array>
#include <chrono>
#include <cmath>
#include <string>
#include <vector>

namespace nosp::features {

namespace {

constexpr float kPi = 3.14159265f;
constexpr int kFlashFrames = 15;                               // a miss lights its object for this many debug frames
constexpr std::array<float, 3> kGreen{ 0.20f, 0.90f, 0.35f };  // answered from the cache
constexpr std::array<float, 3> kOrange{ 1.00f, 0.55f, 0.10f }; // worked out fresh (the network ran)
const Color kFaintDot{ 150, 160, 176, 200 };
const Color kLitDot{ 255, 220, 40, 255 };
const Color kZoneLine{ 120, 200, 255, 150 };

/// A small cross (three segments) at \p p, arms \p arm.
void AppendCross(std::vector<DebugLine168>& lines, Vector3 p, float arm, Color c) {
    lines.push_back(DebugLine168{ Vector3{ p.x - arm, p.y, p.z }, Vector3{ p.x + arm, p.y, p.z }, c });
    lines.push_back(DebugLine168{ Vector3{ p.x, p.y - arm, p.z }, Vector3{ p.x, p.y + arm, p.z }, c });
    lines.push_back(DebugLine168{ Vector3{ p.x, p.y, p.z - arm }, Vector3{ p.x, p.y, p.z + arm }, c });
}

/// A circle of radius \p radius about \p centre in the plane of the unit vectors \p u and \p v.
void AppendRing(std::vector<DebugLine168>& lines, Vector3 centre, Vector3 u, Vector3 v, float radius, Color c) {
    constexpr int kSegments = 24;
    Vector3 prev = Vector3Add(centre, Vector3Scale(u, radius));
    for (int s = 1; s <= kSegments; ++s) {
        const float t = 2.0f * kPi * static_cast<float>(s) / static_cast<float>(kSegments);
        const Vector3 next = Vector3Add(centre, Vector3Add(Vector3Scale(u, radius * std::cos(t)), Vector3Scale(v, radius * std::sin(t))));
        lines.push_back(DebugLine168{ prev, next, c });
        prev = next;
    }
}

/// The zone of an anchor as a cone about the rig: half angle \p halfDeg, cut at the two distance shells on either side of
/// the anchor's distance (half a shell is 0.5 / shells octaves, the zone test of the cache), with four rays to the far rim.
void AppendCone(std::vector<DebugLine168>& lines, Vector3 rig, Vector3 anchor, float halfDeg, float shellsPerOctave, Color c) {
    const Vector3 d = Vector3Subtract(anchor, rig);
    const float dist = Vector3Length(d);
    if (!(dist > 1.0e-6f)) return;
    const Vector3 axis = Vector3Scale(d, 1.0f / dist);
    const Vector3 helper = std::fabs(axis.y) < 0.9f ? Vector3{ 0.0f, 1.0f, 0.0f } : Vector3{ 1.0f, 0.0f, 0.0f };
    const Vector3 u = Vector3Normalize(Vector3CrossProduct(axis, helper));
    const Vector3 v = Vector3CrossProduct(axis, u);
    const float tanHalf = std::tan(halfDeg * kPi / 180.0f);
    const float half = 0.5f / shellsPerOctave;
    const float dNear = dist * std::exp2(-half), dFar = dist * std::exp2(half);
    for (const float dk : { dNear, dFar }) {
        AppendRing(lines, Vector3Add(rig, Vector3Scale(axis, dk)), u, v, dk * tanHalf, c);
    }
    const Vector3 farCentre = Vector3Add(rig, Vector3Scale(axis, dFar));
    for (int q = 0; q < 4; ++q) {
        const float t = 0.5f * kPi * static_cast<float>(q);
        const Vector3 rim = Vector3Add(farCentre, Vector3Add(Vector3Scale(u, dFar * tanHalf * std::cos(t)), Vector3Scale(v, dFar * tanHalf * std::sin(t))));
        lines.push_back(DebugLine168{ rig, rim, c });
    }
}

class VisibilityCacheFeature final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "171"; }
    const char* Title() const noexcept override { return "171 visibility caches"; }
    const char* Summary() const noexcept override {
        return "Each object keeps the parts it drew from a few recent camera positions and reuses them; a new position "
               "runs idea 149's network on the GPU to pick the parts.";
    }
    const char* Limit() const noexcept override {
        return "May hide parts that are seen: about 0.1 to 0.4 % of visible pixels in the recorded checks.";
    }

    bool Load(const scene::WinnerScene& scene, std::string& error, const ProgressFn& progress) override {
        stats_ = FrameStats{};
        stats_.objectsTotal = scene.file.objects.size();
        if (!cache_.Load(scene, error, progress)) return false;
        flash_.assign(cache_.ObjectCount(), 0);
        return true;
    }
    void Unload() override {
        cache_.Unload();
        flash_.clear();
    }

    std::size_t ExtraMemoryBytes() const noexcept override { return cache_.ExtraBytes(); }

    void Decide(const Camera3D& camera, float aspect) override {
        const auto t0 = std::chrono::steady_clock::now();
        cache_.Decide(camera, aspect);
        stats_.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
        stats_.objectsKept = cache_.Kept().size();
        stats_.objectsTotal = cache_.ObjectCount();
    }

    void Submit() override {
        timer_.Begin();
        cache_.Submit();
        timer_.End();
        stats_.gpuUs = timer_.LastMicroseconds();
        // The panel's counts: three frames back (the GPU has finished them, so this read does not stall the frame).
        const VisibilityFrameCounts counts = cache_.ReadBackLagged();
        stats_.groupsDrawn = static_cast<std::size_t>(counts.groupsDrawn);
        stats_.trianglesDrawn = counts.trianglesDrawn;
        if (debugOn_) DrawDebug(); // after the timed span: the debug view is never timed
    }

    const FrameStats& Stats() const noexcept override { return stats_; }

    void SetDebugView(bool on) override { debugOn_ = on; }
    const char* DebugLegend() const noexcept override {
        return "Green objects were answered from the cache this frame and orange ones were worked out fresh by the network "
               "(orange flashes at the moment of a miss); the dots and the cone are the cached anchor eyes of the object nearest "
               "the centre.";
    }

private:
    /// Fill or edge colour of object \p k: green or orange. A miss flashes: its fill is more opaque while the flash lasts
    /// (the colour itself stays saturated, so the flash reads as orange, not as white).
    std::array<float, 4> ObjectColour(std::uint32_t k, bool wire) const {
        const bool miss = cache_.DecisionOf(k).miss;
        const float f = static_cast<float>(flash_[k]) / static_cast<float>(kFlashFrames);
        const std::array<float, 3>& base = miss ? kOrange : kGreen;
        std::array<float, 4> c{ base[0], base[1], base[2], 0.0f };
        c[3] = wire ? 0.95f : (miss ? 0.42f : 0.30f) + 0.25f * f;
        return c;
    }

    /// DEBUG VIEW: the kept objects tinted (fill and edges), then the cached anchors, the zone and the label of the object
    /// nearest the centre. Leaves the state Submit leaves.
    void DrawDebug() {
        if (!cache_.Loaded()) return;
        const std::vector<std::uint32_t>& kept = cache_.Kept();
        for (const std::uint32_t k : kept) {
            if (cache_.DecisionOf(k).miss) flash_[k] = kFlashFrames;
        }
        const bool drawn = cache_.DrawDebugLists([this](std::uint32_t k, bool wire) { return ObjectColour(k, wire); });
        for (int& f : flash_) {
            if (f > 0) --f;
        }
        if (!drawn || kept.empty()) return;

        // The kept object nearest the screen centre: its anchors, its zone and its label.
        rigs_.clear();
        for (const std::uint32_t k : kept) rigs_.push_back(cache_.DebugOf(k).rigWorld);
        std::size_t pick = 0;
        if (!NearestToCentre168(cache_.ViewProjection(), rigs_, pick)) return;
        const VisibilityCache171::DebugObject171 d = cache_.DebugOf(kept[pick]);
        const int focus = static_cast<int>(d.decision.slot); // the answering anchor (hit) or the one stored now (miss)

        lines_.clear();
        for (std::uint32_t s = 0; s < VisibilityCache171::kAnchors; ++s) {
            if (d.anchorFull[s]) AppendCross(lines_, d.anchorWorld[s], 0.10f * d.unit, static_cast<int>(s) == focus ? kLitDot : kFaintDot);
        }
        if (d.anchorFull[focus]) {
            AppendCone(lines_, d.rigWorld, d.anchorWorld[focus], 0.5f * VisibilityCache171::kZoneDeg,
                       VisibilityCache171::kShellsPerOctave, kZoneLine);
        }
        DrawDebugLines168(lines_, cache_.ViewProjection());

        Vector2 at{};
        if (ScreenOfWorld168(cache_.ViewProjection(), d.rigWorld, at)) {
            const std::string text = d.decision.miss
                                         ? std::string("miss: network ran")
                                         : "cache: hit (anchor " + std::to_string(focus + 1) + " of " +
                                               std::to_string(VisibilityCache171::kAnchors) + ")";
            DrawDebugLabel168(at, text);
        }
        rlEnableDepthTest();
        rlEnableDepthMask();
        rlEnableBackfaceCulling();
        rlEnableColorBlend();
        rlSetBlendMode(RL_BLEND_ALPHA);
    }

    VisibilityCache171 cache_;
    render::gl::GpuTimer timer_;
    FrameStats stats_{};
    // DEBUG VIEW (key G): off by default; the buffers below are used only while it is on.
    bool debugOn_ = false;
    std::vector<int> flash_; ///< per object: debug frames left of its miss flash
    std::vector<Vector3> rigs_;
    std::vector<DebugLine168> lines_;
};

} // namespace

std::unique_ptr<SceneFeature> MakeVisibilityCache171() { return std::make_unique<VisibilityCacheFeature>(); }

} // namespace nosp::features
