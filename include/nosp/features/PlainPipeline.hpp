// The plain pipeline: the baseline every scene winner is compared to (the winners' "obj_frustum"
// arm, winning_ideas/171_*/cpp/src/nosp_x171_*.cpp DecideKept / SceneRig::Draw, the same in 168).
// plan_app_runnable_winners.md, step 2.
//
//   Decide (CPU): each object's world box against the six planes of the camera (45 degrees,
//     near 0.1, far 4000, as the winners' harness draws); a kept object keeps every group.
//   Submit (GPU): one glMultiDrawElementsIndirect over the kept objects' commands. All meshes
//     share one vertex and one index buffer (indices in group order, the winners' BuildMesh
//     layout); a command covers its object's groups back to back, baseInstance picks the
//     object's model matrix from an instanced attribute.
//   Shading: lambert with a fixed light, flat normals from screen derivatives (175's shading
//     comes in a later step).
//
// The winners draw a kept object with one glDrawElements and a model-matrix uniform; the
// triangles drawn and the objects kept are the same, only the submission is one call.
#pragma once

#include "nosp/Core.hpp"
#include "nosp/math/Frustum.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/scene/WinnerScene.hpp"

#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::features {

/// Live numbers of the last frame (shown, never recorded).
struct FrameStats {
    std::size_t objectsKept = 0;
    std::size_t objectsTotal = 0;
    std::size_t groupsDrawn = 0;
    std::uint64_t trianglesDrawn = 0;
    double decideUs = 0.0; ///< CPU, steady_clock
    double gpuUs = -1.0;   ///< GPU timer query, a few frames old; negative until one finished
    /// Batch 2: winners measured by a COUNTED cost, not by time (the ray-tracing splits 09/47/56/75/157, the
    /// structure choice 14): the counted traversal cost of this view (e.g. the SAH-weighted node and triangle
    /// tests of the view's rays), negative when the feature has none. The panels compare it with the baseline's
    /// counted cost and never call it a speed.
    double countedCost = -1.0;
    const char* countedCostName = nullptr; ///< e.g. "traversal cost (counted, 64 x 64 rays)"
};

class PlainPipeline {
public:
    static constexpr float kFovyDeg = 45.0f; ///< the winners' path camera
    static constexpr float kNear = 0.1f;
    static constexpr float kFar = 4000.0f;

    PlainPipeline() = default;
    ~PlainPipeline();
    PlainPipeline(const PlainPipeline&) = delete;
    PlainPipeline& operator=(const PlainPipeline&) = delete;

    [[nodiscard]] static const char* Name() noexcept { return "plain (per-object frustum, every group)"; }

    /// Upload the scene's meshes and objects. Needs the GL 4.3 helpers (gl::Load) and a window.
    [[nodiscard]] bool Load(const scene::WinnerScene& scene, std::string& error);
    void Unload();

    /// CPU part: the frustum test and the kept objects' commands.
    void Decide(const Camera3D& camera, float aspect);
    /// GPU part: the one indirect multi-draw of the decided commands, timed with a GPU timer query.
    void Submit();

    [[nodiscard]] const FrameStats& Stats() const noexcept { return stats_; }
    [[nodiscard]] std::span<const std::uint32_t> Kept() const noexcept { return kept_; }

    /// The world view-projection the pipeline draws with (raylib layout).
    [[nodiscard]] static Matrix ViewProjection(const Camera3D& camera, float aspect) noexcept;
    /// The camera of one recorded path frame: eye, eye + view, up y, 45 degrees.
    [[nodiscard]] static Camera3D PathCamera(const scene::PathFrame& frame) noexcept;
    /// The kept objects: world box meets the frustum (positive-vertex test), ascending ids.
    static void KeepObjects(std::span<const scene::SceneObject> objects, const math::Frustum& frustum,
                            std::vector<std::uint32_t>& kept);

private:
    struct DrawCommand { // GL's DrawElementsIndirectCommand, 20 bytes
        std::uint32_t count = 0, instanceCount = 1, firstIndex = 0;
        std::int32_t baseVertex = 0;
        std::uint32_t baseInstance = 0;
    };
    struct MeshRange {
        std::uint32_t firstIndex = 0, indexCount = 0;
        std::int32_t baseVertex = 0;
        std::uint32_t groups = 0;
    };

    std::vector<scene::SceneObject> objects_;
    std::vector<MeshRange> meshes_;
    std::vector<std::uint32_t> kept_;
    std::vector<DrawCommand> commands_;
    Matrix viewProj_{};
    Vector3 eye_{};
    FrameStats stats_{};
    render::gl::GpuTimer timer_;

    unsigned int program_ = 0, vao_ = 0, positionVbo_ = 0, instanceVbo_ = 0, ebo_ = 0, commandBuffer_ = 0;
    int vpLoc_ = -1, eyeLoc_ = -1;
    bool loaded_ = false;
};

} // namespace nosp::features
