// Winner 149 as a runnable scene feature (batch 2, owner 2026-11-21), with the 160 and 165 modes. The GPU work is in
// GpuVisibility149.cpp (see its header). This file is the SceneFeature adapter: an own scene (one mesh, its recorded
// path), the baseline (the whole mesh, timed in the same frame), the counts for the panel, and two keys: M cycles the
// mode, N the mesh (the interface has no key hook; these keys are read here, in Decide).
#include "nosp/features/SceneFeature.hpp"
#include "nosp/features/GpuVisibility149.hpp"
#include "nosp/features/DataRoot.hpp"
#include "nosp/features/StoredTable168Io.hpp" // DebugLine168 and the shared debug helpers (winner 168's view)

#include "raylib.h"
#include "raymath.h"
#include "rlgl.h"

#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace nosp::features {

namespace {

constexpr float kPi = 3.14159265f;
constexpr int kFlashFrames = 15;                               // a miss lights the mesh for this many debug frames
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

/// The zone of a stored eye as a cone about the rig: half angle \p halfDeg, cut at the two distance shells either side of
/// the eye's distance (half a shell is 0.5 / shells octaves, the zone test of the cache), with four rays to the far rim.
void AppendCone(std::vector<DebugLine168>& lines, Vector3 rig, Vector3 eye, float halfDeg, float shellsPerOctave, Color c) {
    const Vector3 d = Vector3Subtract(eye, rig);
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

class GpuVisibilityFeature final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "149"; }
    /// Mode 180 shows winner 180's recorded sentence; the other modes show feature 149's.
    const char* RecordedId() const override { return core_.Mode() == GpuVisMode::TwoLayer180 ? "180" : "149"; }
    const char* Title() const noexcept override { return title_.c_str(); }
    const char* Summary() const noexcept override {
        return "The network picks the visible parts on the GPU; a stored list is reused per camera cell, zone or anchor "
               "(modes 149, 160, 165 and 180).";
    }
    const char* Limit() const noexcept override {
        if (core_.Mode() == GpuVisMode::TwoLayer180) {
            if (!core_.TwoLayerReady()) return "No lean pass for this network size: mode 180 runs as V2 (160).";
            return "On fast camera motion the small tier (T100k) loses to the whole-mesh draw: 18 % slower at 2 degrees a "
                   "frame and about 120 % slower on the no-momentum walk (recorded, idea 180). The slowest 1 % of frames are "
                   "about 140 to 370 % longer than the median (largest at 100k triangles).";
        }
        return "The recorded path is a slow 4-degree sway, and pose-keyed caches win only for a slow camera (idea 163: "
               "about 0.3 to 1.8 degrees a frame); 165's recorded run had a performance hiccup.";
    }

    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        stats_ = FrameStats{};
        baseline_ = FrameStats{};
        // Smoke runs choose the mode and the mesh from the environment (the app has no other switch for them):
        // NOSP_149_MODE = V1 | V2 | V3 | V4 | 165 | 180, NOSP_149_MESH = 0..8 (default V3, mesh 0 = T100k_1).
        if (const char* m = std::getenv("NOSP_149_MODE")) {
            const std::string want = m;
            for (int k = 0; k < kGpuVisModeCount; ++k) {
                if (want == ModeTag(static_cast<GpuVisMode>(k))) core_.SetMode(static_cast<GpuVisMode>(k));
            }
        }
        if (const char* mesh = std::getenv("NOSP_149_MESH")) mesh_ = std::atoi(mesh);
        if (dataroot::ActiveFor("149")) {
            mesh_ = 0; // a session has the one mesh it was trained on
            // 160 is V2 (one stored answer, 2 degrees), 165 the onion cache with the session's own K and zone; 180 the two-layer
            // onion; 149 keeps the app's default mode. The player can still cycle the modes with M.
            const dataroot::Session& ses = dataroot::ActiveSession();
            if (ses.idea == "160") core_.SetMode(GpuVisMode::V2);
            if (ses.idea == "180") core_.SetMode(GpuVisMode::TwoLayer180);
            if (ses.idea == "165") {
                core_.SetOnion(ses.onionAnchors > 0 ? ses.onionAnchors : 4, ses.zoneDeg > 0.0f ? ses.zoneDeg : 4.0f);
                core_.SetMode(GpuVisMode::Onion165);
            }
        }
        if (!core_.Load(mesh_, error, progress)) return false;
        RefreshTitle();
        return true;
    }
    void Unload() override { core_.Unload(); }

    std::size_t ExtraMemoryBytes() const noexcept override { return core_.ExtraBytes(); }

    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override { return core_.PathLength(); }
    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override { return core_.CameraAt(frame, out); }

    void Decide(const Camera3D& incoming, float aspect) override {
        // Smoke runs only (NOSP_149_OWN_PATH=1): the feature drives its own recorded path, whatever camera the caller
        // passes (the app's smoke runs play the scene's camera, which is not this feature's path).
        Camera3D camera = incoming;
        if (std::getenv("NOSP_149_OWN_PATH") != nullptr && core_.PathLength() > 0) {
            CameraAt(ownFrame_ % core_.PathLength(), camera);
            ++ownFrame_;
        }
        if (IsKeyPressed(KEY_M)) {
            core_.SetMode(static_cast<GpuVisMode>((static_cast<int>(core_.Mode()) + 1) % kGpuVisModeCount));
            RefreshTitle();
        }
        if (IsKeyPressed(KEY_N) && !dataroot::ActiveFor("149")) {
            std::string error;
            const int next = (mesh_ + 1) % GpuVisibility149::kMeshCount;
            if (core_.Load(next, error, {})) {
                mesh_ = next;
            } else {
                std::printf("[NOSP] 149: mesh %s not loaded: %s\n", GpuVisibility149::MeshName(next), error.c_str());
            }
            RefreshTitle();
        }
        core_.Decide(camera, aspect);
        UpdateLive();
        stats_.objectsKept = 1;
        stats_.objectsTotal = 1;
        stats_.decideUs = core_.DecideUs();
    }

    void Submit() override {
        core_.Submit();
        stats_.gpuUs = core_.GpuUs();
        stats_.groupsDrawn = static_cast<std::size_t>(core_.GroupsDrawn());
        stats_.trianglesDrawn = core_.TrianglesDrawn();
        baseline_.objectsKept = 1;
        baseline_.objectsTotal = 1;
        baseline_.gpuUs = core_.BaselineGpuUs();
        baseline_.groupsDrawn = core_.Parts();
        baseline_.trianglesDrawn = core_.Triangles();
        baseline_.decideUs = 0.0;
        if (debugOn_) DrawDebug(); // after the timed span: the debug view is never timed
    }

    const FrameStats& Stats() const noexcept override { return stats_; }
    const FrameStats* OwnBaselineStats() const noexcept override { return &baseline_; }
    const char* OwnBaselineName() const noexcept override { return "the whole mesh, one draw"; }

    void SetDebugView(bool on) override { debugOn_ = on; }
    const char* KeysHelp() const noexcept override {
        return dataroot::ActiveFor("149") ? "M: next mode (V1, V2 = 160, V3 = 149, V4, 165, 180)"
                                          : "M: next mode (V1, V2 = 160, V3 = 149, V4, 165, 180)   N: next mesh";
    }
    const char* DebugLegend() const noexcept override {
        return "Green means the picture came from the cache this frame and orange means the network ran (it flashes at the "
               "moment of a miss); the dots and the cone are the stored eyes of the mode's cache.";
    }

private:
    /// DEBUG VIEW: the mesh's list tinted (fill and edges; green from the cache, orange when the network ran), then the stored
    /// eyes, the zone and the label at the rig. Leaves the state Submit leaves.
    void DrawDebug() {
        if (core_.NetworkRanThisFrame()) flash_ = kFlashFrames;
        // A miss flashes: more opaque while the flash lasts; the colour stays saturated.
        const float f = static_cast<float>(flash_) / static_cast<float>(kFlashFrames);
        const bool miss = core_.NetworkRanThisFrame();
        const std::array<float, 3>& base = miss ? kOrange : kGreen;
        float fill[4]{ base[0], base[1], base[2], (miss ? 0.42f : 0.30f) + 0.25f * f };
        float edge[4]{ base[0], base[1], base[2], 0.95f };
        const bool drawn = core_.DrawDebug(fill, edge);
        if (flash_ > 0) --flash_;
        if (!drawn) return;

        const GpuVisibility149::DebugFrame149 d = core_.DebugFrame();
        lines_.clear();
        for (int i = 0; i < d.count; ++i) {
            if (d.full[i]) AppendCross(lines_, d.eyes[i], 0.10f * d.unit, i == d.focus ? kLitDot : kFaintDot);
        }
        if (d.zoneDeg > 0.0f && d.focus >= 0 && d.full[d.focus]) {
            AppendCone(lines_, d.rig, d.eyes[d.focus], 0.5f * d.zoneDeg, d.shellsPerOctave, kZoneLine);
        }
        DrawDebugLines168(lines_, d.viewProj);

        std::string text;
        if (!d.hasCache) {
            text = "miss: network ran (V1 keeps no cache)";
        } else if (d.netRan) {
            text = "miss: network ran";
        } else if (d.count > 1) {
            text = "cache: hit (anchor " + std::to_string(d.focus + 1) + " of " + std::to_string(d.count) + ")";
        } else if (d.zoneDeg > 0.0f) {
            text = "cache: hit (stored zone)";
        } else {
            text = "cache: hit (stored cell)";
        }
        Vector2 at{};
        if (ScreenOfWorld168(d.viewProj, d.rig, at)) DrawDebugLabel168(at, text);
        rlDisableDepthTest(); // the state Submit leaves
        rlDisableBackfaceCulling();
    }

    bool debugOn_ = false;       ///< DEBUG VIEW (key G): off by default
    int flash_ = 0;              ///< debug frames left of the miss flash
    std::vector<DebugLine168> lines_;

    static const char* ModeTag(GpuVisMode m) {
        switch (m) {
        case GpuVisMode::V1: return "V1";
        case GpuVisMode::V2: return "V2";
        case GpuVisMode::V3: return "V3";
        case GpuVisMode::V4: return "V4";
        case GpuVisMode::Onion165: return "165";
        case GpuVisMode::TwoLayer180: return "180";
        }
        return "?";
    }

    /// Mode 180's live line (under 60 characters): the rule's counts since the view started, written into a fixed buffer
    /// (no allocation per frame). The interface has no row for it yet, so the title stays short and the line is not shown.
    void UpdateLive() {
        liveOn_ = core_.Mode() == GpuVisMode::TwoLayer180 && core_.Loaded();
        if (!liveOn_ || !core_.TwoLayerReady()) return;
        const TwoLayerStats180 t = core_.TwoLayerStats();
        const unsigned long long misses = static_cast<unsigned long long>(t.v2Misses);
        const unsigned long long own = static_cast<unsigned long long>(t.layer1Runs);
        std::snprintf(live_, sizeof live_, "prefetch %llu, promos %llu, avoided %llu of %llu",
                      static_cast<unsigned long long>(t.prefetchRuns), static_cast<unsigned long long>(t.promotions),
                      misses > own ? misses - own : 0ull, misses);
    }

    void RefreshTitle() {
        if (core_.Mode() == GpuVisMode::TwoLayer180) {
            title_ = "180 two-layer onion";
            return;
        }
        std::string mode = GpuVisModeName(core_.Mode());
        if (core_.Mode() == GpuVisMode::Onion165) {
            char buf[64];
            std::snprintf(buf, sizeof buf, "165 onion, %d anchor%s, %g deg", core_.OnionAnchors(), core_.OnionAnchors() == 1 ? "" : "s",
                          static_cast<double>(core_.OnionZoneDeg()));
            mode = buf;
        }
        title_ = std::string("149 GPU visibility: ") + mode + ", " + GpuVisibility149::MeshName(mesh_);
    }

    GpuVisibility149 core_;
    int mesh_ = 0;
    std::size_t ownFrame_ = 0;
    std::string title_ = "149 GPU visibility";
    char live_[256] = {};        ///< mode 180's live line (UpdateLive)
    bool liveOn_ = false;
    FrameStats stats_{};
    FrameStats baseline_{};
};

} // namespace

std::unique_ptr<SceneFeature> MakeGpuVisibility149() { return std::make_unique<GpuVisibilityFeature>(); }

} // namespace nosp::features
