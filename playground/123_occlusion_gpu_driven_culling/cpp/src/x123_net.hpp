#pragma once

// Idea 123 (GPU-driven culling): the file layouts and the CPU reference of the network and of the cell rule. Plain C++, no GL
// and no raylib: the tool loads its files with these functions, the self-check tests them.
// Plan: .ignore/implementation/plan_occlusion_gpu_driven_culling.md, sections 3 and 4.
//
// Weight file (--net-arm NAME=WEIGHTS:TAU), little-endian:
//   uint32 L (2 to 16), then L pairs uint32 (in, out), then float32 values: for each layer in order, W (out x in, row-major,
//   W[j * in + i]) followed by b (out). The first layer takes the 5 camera features, the last layer's out is N (the nodes).
//   Hidden layers use ReLU, the last layer a sigmoid; keep_prob of node j is the last layer's output j.
// Path file (--paths): per cell in cell order, uint32 n (1 or more), then n uint32 node ids, root first, each below N.
// Flag file (--removable, --constant): one uint8 per cell, each 0 or 1. Mask file (--mask-arm): views x cells, row-major.
//
// Features (the shader computes the same): delta = camera - rigCentre, dist = max(|delta|, 1e-12),
//   f = (delta / dist, log(dist / unit), 1).
// Cell rule: a cell is kept when it is not removable, or every node on its path has keep >= tau (a NaN keep drops the cell).

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::x123 {

inline constexpr std::uint32_t kFeatureCount = 5;
inline constexpr std::uint32_t kMaxLayers = 16;
inline constexpr std::uint32_t kMaxPathLength = 4096;

struct Point3 {
    float x = 0.0f;
    float y = 0.0f;
    float z = 0.0f;
};

/// One dense layer: its input and output sizes and where its W and b start in NetWeights::data (float indices).
struct NetLayer {
    std::uint32_t in = 0;
    std::uint32_t out = 0;
    std::size_t wOffset = 0;
    std::size_t bOffset = 0;
};

struct NetWeights {
    std::vector<float> data;         ///< all layers: W then b, layer after layer
    std::vector<NetLayer> layers;
    std::uint32_t nodeCount = 0;     ///< N: the outputs of the last layer
    std::uint32_t hiddenWidth = 0;   ///< the widest hidden layer output (sizes the ping-pong activations)
};

/// Parses a weight file held in \p bytes. False with \p err on any malformed or mismatched header or size.
[[nodiscard]] bool ParseWeights(std::string_view bytes, NetWeights& out, std::string& err);
[[nodiscard]] bool ReadWeights(const std::string& path, NetWeights& out, std::string& err);

/// Ancestor lists of the cells: offset[c] indexes data, where data[offset[c]] = n and the n node ids follow.
struct CellPaths {
    std::vector<std::uint32_t> offset;
    std::vector<std::uint32_t> data;
};

/// Parses a path file of exactly \p cellCount cells over \p nodeCount nodes. False with \p err otherwise.
[[nodiscard]] bool ParsePaths(std::string_view bytes, std::size_t cellCount, std::uint32_t nodeCount, CellPaths& out,
                              std::string& err);
[[nodiscard]] bool ReadPaths(const std::string& path, std::size_t cellCount, std::uint32_t nodeCount, CellPaths& out,
                             std::string& err);

/// Parses \p expected bytes, each 0 or 1. False with \p err otherwise.
[[nodiscard]] bool ParseFlags(std::string_view bytes, std::size_t expected, std::vector<std::uint8_t>& out, std::string& err);
[[nodiscard]] bool ReadFlags(const std::string& path, std::size_t expected, std::vector<std::uint8_t>& out, std::string& err);

/// Words needed for \p cells flags, four per uint32.
inline std::size_t WordsForCells(std::size_t cells) noexcept { return (cells + 3) / 4; }

/// Packs flags four per uint32 word: cell c is byte c % 4 of word c / 4, the layout the shader reads. \p words must hold
/// WordsForCells(flags.size()) entries; it is zeroed first.
void PackFlags(std::span<const std::uint8_t> flags, std::span<std::uint32_t> words) noexcept;

/// The five features of a camera position, as the shader computes them.
void CameraFeatures(Point3 camera, Point3 rigCentre, float unit, float out[kFeatureCount]) noexcept;

/// CPU forward pass of the network (the same arithmetic as the shader). Writes min(N, keep.size()) keep_prob values.
void ForwardReference(const NetWeights& net, Point3 camera, Point3 rigCentre, float unit, std::span<float> keep);

/// The cell rule for one cell: kept when not removable, or when every node in \p path has keep >= tau.
[[nodiscard]] bool CellKept(bool removable, std::span<const float> keep, std::span<const std::uint32_t> path, float tau) noexcept;

/// The cell rule over all cells: out[c] = 1 when CellKept(removable[c], keep, path of c, tau).
void ReferenceCellMask(std::span<const float> keep, const CellPaths& paths, std::span<const std::uint8_t> removable, float tau,
                       std::span<std::uint8_t> out);

} // namespace nosp::x123
