#pragma once

// Idea 154 (part level of detail, margin labels, GPU inference): the weight file, the camera features and the CPU reference
// of the level network and of the level rules. Plain C++, no GL and no raylib: the tool loads its files with these functions
// and the checks compare the compute shaders against them.
// Plan: .ignore/implementation/plan_part_lod_margin_gpu.md, sections 3 and 4.
//
// Weight file (--net-arm NAME=WEIGHTS:TAU:TAU_DROP), little-endian:
//   uint32 L (2 to 16), then L pairs uint32 (in, out), then float32 values: for each layer in order, W (out x in, row-major,
//   W[j * in + i]) followed by b (out). The first layer takes the 5 camera features, hidden layers use ReLU, the last
//   layer is linear and its out is 4 x G: logit k of group g is output 4 * g + k (k = level 0, 1, 2, 3).
// Features (the shader computes the same): delta = camera - rigCentre, dist = max(|delta|, 1e-12),
//   f = (delta / dist, log(dist / unit), 1).
// Level from the 4 logits of a group (the finer level when unsure): with p = softmax(logits),
//   level 3 when p3 >= tauDrop; else level 2 when p2 + p3 >= tau; else level 1 when p1 + p2 + p3 >= tau; else level 0.
//   tau and tauDrop are fitted in Python on held-out poses; a tauDrop above 1 never drops a group.
// Distance rule: d = |camera - centre of the group|; level 2 when d > t2, else 1 when d > t1, else 0. Never level 3.

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::x154 {

inline constexpr std::uint32_t kFeatureCount = 5;
inline constexpr std::uint32_t kMaxLayers = 16;
inline constexpr std::uint32_t kLevelCount = 4;

struct Point3 {
    float x = 0.0f;
    float y = 0.0f;
    float z = 0.0f;
};

/// One dense layer: its sizes and where its W and b start in NetWeights::data (float indices).
struct NetLayer {
    std::uint32_t in = 0;
    std::uint32_t out = 0;
    std::size_t wOffset = 0;
    std::size_t bOffset = 0;
};

struct NetWeights {
    std::vector<float> data;        ///< all layers: W then b, layer after layer
    std::vector<NetLayer> layers;
    std::uint32_t groupCount = 0;   ///< G: the last layer's out / 4
    std::uint32_t hiddenWidth = 0;  ///< the widest hidden layer output (sizes the ping-pong activations)
};

/// Parses a weight file held in \p bytes. False with \p err on a malformed header, a size mismatch or a non-finite value.
[[nodiscard]] bool ParseWeights(std::string_view bytes, NetWeights& out, std::string& err);
[[nodiscard]] bool ReadWeights(const std::string& path, NetWeights& out, std::string& err);

/// The five features of a camera position, as the shader computes them.
void CameraFeatures(Point3 camera, Point3 rigCentre, float unit, float out[kFeatureCount]) noexcept;

/// The level of one group from its 4 logits (see the header comment). A NaN logit gives level 0.
[[nodiscard]] std::uint8_t LevelFromLogits(const float logits[kLevelCount], float tau, float tauDrop) noexcept;

/// The distance rule's level for a camera distance \p d.
[[nodiscard]] std::uint8_t RuleLevel(float d, float t1, float t2) noexcept;

/// CPU forward pass and level rule for every group (the same arithmetic as the shaders, float32). \p levels holds G bytes.
void ReferenceLevels(const NetWeights& net, Point3 camera, Point3 rigCentre, float unit, float tau, float tauDrop,
                     std::span<std::uint8_t> levels);

/// Level bytes packed four per uint32 word (group g is byte g % 4 of word g / 4), the layout the select shader reads.
inline std::size_t WordsForGroups(std::size_t groups) noexcept { return (groups + 3) / 4; }
void PackLevels(std::span<const std::uint8_t> levels, std::span<std::uint32_t> words) noexcept;

} // namespace nosp::x154
