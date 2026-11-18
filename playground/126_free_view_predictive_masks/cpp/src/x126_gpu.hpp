#pragma once

// Idea 126: the mask network ON THE GPU. The network (9 inputs, two ReLU hidden layers, one sigmoid per cell) is evaluated by
// one compute pass with its weights in a storage buffer; the thresholded mask stays in a GPU buffer (one slot per target
// frame); a second compute pass turns the mask of the current frame, minus the cone-culled cells, into merged indirect draw
// commands, and the draw reads them from the GPU (glMultiDrawElementsIndirectCount: the draw count stays on the GPU too).
// Nothing in Infer, BuildDrawList or Draw reads a buffer back; the Read* calls are for the untimed checks and reports only.
// Needs a GL 4.3 context (this tool builds raylib at 4.3: cpp/CMakeLists.txt).

#include "x126_core.hpp"
#include "x126_gl.hpp"
#include "x126_net.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>

namespace nosp::x126 {

/// Cells of one merged draw command at most (bounds the loop of one shader invocation).
constexpr std::uint32_t kRunCap = 64;

class GpuMaskNet {
public:
    GpuMaskNet() = default;
    ~GpuMaskNet(); // GL objects die with the context
    GpuMaskNet(const GpuMaskNet&) = delete;
    GpuMaskNet& operator=(const GpuMaskNet&) = delete;

    /// Compiles the two compute programs and uploads the weights and the cells. \p weights is the flow's file (outputs in
    /// group order); \p order maps a tree position to its group (empty: identity), so output j of the GPU network is the cell
    /// at tree position j. \p cells are in tree order (their count must be the network's). \p slots mask slots are kept
    /// (horizon + 1). False with \p error on a GL failure or a context below 4.3.
    [[nodiscard]] bool Create(const GlApi& gl, const NetWeights& weights, std::span<const std::uint32_t> order,
                              std::span<const Cell> cells, float tau, std::uint32_t slots, std::string& error);

    /// Timed path. Evaluates the network for \p features (kNetInputs floats) and writes the thresholded mask into \p slot:
    /// 1 when the probability is at least tau or the cell is not removable. One dispatch, no read-back.
    void Infer(const float* features, std::uint32_t slot) const noexcept;

    /// Timed path. Builds the indirect draw commands of mask \p slot for the eye \p eye: kept = mask and not cone-culled,
    /// neighbours merged into one command (at most kRunCap cells each). One dispatch, no read-back.
    void BuildDrawList(std::uint32_t slot, V3 eye) const noexcept;

    /// Timed path. Draws the commands built last (the caller binds the vertex array and the draw program first).
    void Draw() const noexcept;

    // Untimed read-backs (call after GlFinish).
    void ReadProbs(std::span<float> out) const noexcept;                          ///< one per cell, tree order
    void ReadMask(std::uint32_t slot, std::span<std::uint32_t> out) const noexcept; ///< one per cell
    void ReadFlags(std::span<std::uint32_t> out) const noexcept;                  ///< cells drawn by the last list
    [[nodiscard]] std::uint32_t ReadRunCount() const noexcept;                    ///< commands of the last list

    [[nodiscard]] bool IndirectCount() const noexcept { return indirectCount_; }
    [[nodiscard]] std::uint64_t ResidentBytes() const noexcept { return residentBytes_; }
    [[nodiscard]] std::uint32_t Cells() const noexcept { return cells_; }

private:
    void BindBuffers() const noexcept;

    static const GpuMaskNet* sBound; ///< the network whose buffers are on the storage bindings (render thread only)
    const GlApi* gl_ = nullptr;
    GLuint progNet_ = 0;
    GLuint progRanges_ = 0;
    GLint featLoc_ = -1;
    GLint netMaskOffLoc_ = -1;
    GLint rangesMaskOffLoc_ = -1;
    GLint eyeLoc_ = -1;
    GLuint weights_ = 0;
    GLuint probs_ = 0;
    GLuint mask_ = 0;
    GLuint cellData_ = 0;
    GLuint commands_ = 0;
    GLuint counter_ = 0;
    GLuint flags_ = 0;
    std::uint32_t cells_ = 0;
    std::uint32_t slots_ = 1;
    std::uint64_t residentBytes_ = 0;
    bool indirectCount_ = false;
};

} // namespace nosp::x126
