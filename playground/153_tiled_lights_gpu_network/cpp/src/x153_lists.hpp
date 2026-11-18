#pragma once

// Idea 153 (idea 140's tile light lists, the network evaluated on the GPU): the pure CPU parts, no GL and no window, so the
// self-check's first half runs anywhere. Plan: .ignore/implementation/plan_tiled_lights_gpu_network.md.
//
// The tile test is idea 106's (x106_tiles, compiled by path): a light is in a tile when its sphere is not behind any of the
// tile's four side planes (through the eye) by more than its radius. The boundary planes and the separable rule are idea
// 148's (x148_binned BuildPlanes and the bit-set rule, copied here, scalar only):
//   plane x[i] through the eye and the image column px = i * tile (normal to the right of the image), i = 0..across
//   plane y[j] through the eye and the image row    py = j * tile (normal down the image),            j = 0..down
//   column i keeps a light when  x[i] . d >= -r  and  x[i + 1] . d <= r
//   row j keeps a light when     y[j] . d >= -r  and  y[j + 1] . d <= r       d = (light centre + offset) - eye
//   lights(tile i, j) = column set(i) AND row set(j); the dot is (nx*dx + ny*dy) + nz*dz everywhere (CPU and shaders).
// Everything here is the REFERENCE the GPU passes are checked against (untimed); nothing here is on a timed path except
// BuildPlanes and ViewFeatures (the per-frame camera data every arm uploads).
//
// The network (one hidden layer, trained by the flow on the GPU). Inputs per (view, tile), 8 floats:
//   view part (6): unit(eye - ball) (3), log(|eye - ball| / region radius) (1), the ball centre's position on the image in
//                  normalised device coordinates (2: x to the right, y up; clamped to [-8, 8]); ball = light set centre.
//   tile part (2): the tile centre u, v in [0, 1].
// Output: one logit per light; a light is a candidate of the tile when logit >= z (the calibrated threshold, logit space,
// no sigmoid). The learned list of a tile = its candidates that pass the exact tile test (so it never holds a wrong light;
// it may miss lights: the holes, counted and reported only).
// Weight file (little endian), written by gpu_net_core.write_net:
//   char[4] "X153", int32 version (1), int32 view inputs (6), int32 tile inputs (2), int32 hidden H, int32 outputs L,
//   float32 W0[H][8], b0[H], W1[L][H], b1[L].
// GPU layout (PackNet), one float buffer: tileBias[tiles][H] (b0 + the tile part of W0, folded at load), W0v[H][6],
//   W1[L][H], b1[L]. Per tile the shader does h = relu(tileBias[t] + W0v . view), logit[l] = b1[l] + W1[l] . h.

#include "x106_tiles.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::x153 {

using nosp::x106::Light;
using nosp::x106::TileFrustum;
using nosp::x106::Vec3;
using nosp::x106::View;

inline constexpr std::size_t kViewInputs = 6;
inline constexpr std::size_t kTileInputs = 2;
inline constexpr std::size_t kInputs = kViewInputs + kTileInputs;
inline constexpr std::size_t kFrameHead = 4; ///< vec4 slots before the planes in the frame buffer

/// The boundary planes of one view as vec4 (nx, ny, nz, 0): the layout the frame buffer holds.
struct Planes {
    std::size_t across = 0;
    std::size_t down = 0;
    std::vector<float> x; ///< 4 * (across + 1)
    std::vector<float> y; ///< 4 * (down + 1)
};

void BuildPlanes(const View& view, std::uint32_t width, std::uint32_t height, std::uint32_t tile, Planes& out);

/// The planes as idea 106's tile frusta (across * down entries, row-major; inward normals y[j], -x[i+1], -y[j+1], x[i]).
void MaterialiseFrusta(const Planes& planes, std::span<TileFrustum> out) noexcept;

/// The per-frame camera data every arm uploads (floats): offset (vec4), eye (vec4), the 6 view inputs (2 vec4, last two
/// floats 0), then the planes x and y. Size FrameFloats(across, down).
[[nodiscard]] constexpr std::size_t FrameFloats(std::size_t across, std::size_t down) noexcept {
    return 4 * (kFrameHead + across + 1 + down + 1);
}
void FillFrame(const Planes& planes, const float offset[3], Vec3 eye, const float viewInputs[kViewInputs],
               std::span<float> out) noexcept;

/// The reference pair list (t * lights + l, increasing) of the exact test by the separable rule (bit sets, scalar).
/// \p lights are the base lights; \p offset is added to each centre first (float), then the eye is subtracted.
void BinnedPairs(const Planes& planes, Vec3 eye, std::span<const Light> lights, const float offset[3],
                 std::vector<std::uint32_t>& pairs);

/// The same lights with the offset added (float), as the per-tile reference and the shaders see them.
void MovedLights(std::span<const Light> lights, const float offset[3], std::vector<Light>& out);

/// The 6 view inputs, computed in double and cast to float (as numpy does). False when the eye is at the ball centre, the
/// radius is not positive, or the view axis has no length or is along the world up.
[[nodiscard]] bool ViewInputs(const double eye[3], const double target[3], const double ball[3], double radius,
                              double fovyDegrees, double aspect, float out[kViewInputs]) noexcept;

/// (tiles, 2) u, v of each tile centre, row-major, as float.
[[nodiscard]] std::vector<float> TileUV(std::uint32_t width, std::uint32_t height, std::uint32_t tile);

struct Net {
    std::size_t hidden = 0;
    std::size_t outputs = 0;
    std::vector<float> w0; ///< hidden x 8
    std::vector<float> b0; ///< hidden
    std::vector<float> w1; ///< outputs x hidden
    std::vector<float> b1; ///< outputs
};

bool ParseNet(std::span<const std::uint8_t> bytes, Net& net, std::string& err);
bool ReadNet(const std::string& path, Net& net, std::string& err);
[[nodiscard]] std::vector<std::uint8_t> SerialiseNet(const Net& net);

/// The GPU float buffer of a network for a tile grid (see the header comment). Offsets in floats.
struct PackedNet {
    std::size_t tiles = 0, hidden = 0, outputs = 0;
    std::size_t offW0v = 0, offW1 = 0, offB1 = 0;
    std::vector<float> data;
};
[[nodiscard]] PackedNet PackNet(const Net& net, std::span<const float> tileUV);

/// The logits of one tile, with the shader's arithmetic order (plain float, no FMA asked for).
void ReferenceLogits(const PackedNet& net, std::size_t tile, const float viewInputs[kViewInputs], std::span<float> logits);

/// The reference learned pair list: the pairs of \p exact (increasing) whose logit is at or above \p z. \p margin > 0 also
/// returns in \p unsure the pairs of exact with |logit - z| <= margin (a GPU rounding difference may flip only those).
void LearnedPairs(const PackedNet& net, const float viewInputs[kViewInputs], float z, std::span<const std::uint32_t> exact,
                  float margin, std::vector<std::uint32_t>& learned, std::vector<std::uint32_t>& unsure);

} // namespace nosp::x153
