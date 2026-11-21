// Winner 149 as a runnable scene feature (batch 2, owner 2026-11-21), with the 160 and 165 modes. The GPU work is in
// GpuVisibility149.cpp (see its header). This file is the SceneFeature adapter: an own scene (one mesh, its recorded
// path), the baseline (the whole mesh, timed in the same frame), the counts for the panel, and two keys: M cycles the
// mode, N the mesh (the interface has no key hook; these keys are read here, in Decide).
#include "nosp/features/SceneFeature.hpp"
#include "nosp/features/GpuVisibility149.hpp"

#include "raylib.h"

#include <cstdio>
#include <cstdlib>
#include <string>

namespace nosp::features {

namespace {

class GpuVisibilityFeature final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "149"; }
    const char* Title() const noexcept override { return title_.c_str(); }
    const char* Summary() const noexcept override {
        return "The network picks the visible parts on the GPU; a stored list is reused per camera cell, zone or anchor "
               "(modes 149, 160 and 165).";
    }
    const char* Limit() const noexcept override {
        return "The recorded path is a slow 4-degree sway, and pose-keyed caches win only for a slow camera (idea 163: "
               "about 0.3 to 1.8 degrees a frame); 165's hardware record was invalid.";
    }

    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        stats_ = FrameStats{};
        baseline_ = FrameStats{};
        // Smoke runs choose the mode and the mesh from the environment (the app has no other switch for them):
        // NOSP_149_MODE = V1 | V2 | V3 | V4 | 165, NOSP_149_MESH = 0..8 (default V3, mesh 0 = T100k_1).
        if (const char* m = std::getenv("NOSP_149_MODE")) {
            const std::string want = m;
            for (int k = 0; k < kGpuVisModeCount; ++k) {
                if (want == ModeTag(static_cast<GpuVisMode>(k))) core_.SetMode(static_cast<GpuVisMode>(k));
            }
        }
        if (const char* mesh = std::getenv("NOSP_149_MESH")) mesh_ = std::atoi(mesh);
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
        if (IsKeyPressed(KEY_N)) {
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
    }

    const FrameStats& Stats() const noexcept override { return stats_; }
    const FrameStats* OwnBaselineStats() const noexcept override { return &baseline_; }
    const char* OwnBaselineName() const noexcept override { return "the whole mesh, one draw"; }

private:
    static const char* ModeTag(GpuVisMode m) {
        switch (m) {
        case GpuVisMode::V1: return "V1";
        case GpuVisMode::V2: return "V2";
        case GpuVisMode::V3: return "V3";
        case GpuVisMode::V4: return "V4";
        case GpuVisMode::Onion165: return "165";
        }
        return "?";
    }

    void RefreshTitle() {
        title_ = std::string("149 GPU visibility: ") + GpuVisModeName(core_.Mode()) + ", " + GpuVisibility149::MeshName(mesh_);
    }

    GpuVisibility149 core_;
    int mesh_ = 0;
    std::size_t ownFrame_ = 0;
    std::string title_ = "149 GPU visibility";
    FrameStats stats_{};
    FrameStats baseline_{};
};

} // namespace

std::unique_ptr<SceneFeature> MakeGpuVisibility149() { return std::make_unique<GpuVisibilityFeature>(); }

} // namespace nosp::features
