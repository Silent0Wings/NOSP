#pragma once

// Idea 106 (a learned light list per screen tile): the tile frusta and the two culls, pure C++ with no GL, so the self-check
// runs without a window. Plan: .ignore/implementation/plan_tiled_light_lists.md, sections 3.1 and 3.4.
//
// A tile is a rectangle of the image of tile px on a width x height image, row-major (t = ty * tilesX + tx). Its frustum is
// four side planes through the eye with unit inward normals; there is no near or far plane (the baseline and the learned
// list share this). Inside() is the usual conservative sphere test against those planes.
//
// Pairs are (tile, light) indices, encoded as t * L + l. The baseline tests every light against every tile; the learned
// list tests only the lights whose probability for the tile is at or above tau.

#include <cstddef>
#include <cstdint>
#include <span>

namespace nosp::x106 {

struct Vec3 {
    float x = 0.0f;
    float y = 0.0f;
    float z = 0.0f;
};

struct Light {
    Vec3 centre{};
    float radius = 0.0f;
};

/// The camera basis of one view: unit forward, right and up, and the half extents of the image plane at unit distance.
struct View {
    Vec3 eye{};
    Vec3 forward{};
    Vec3 right{};
    Vec3 up{};
    float tanHalfY = 0.0f;
    float tanHalfX = 0.0f;
};

/// The four side planes of one tile: unit normals, inward, through the eye.
struct TileFrustum {
    Vec3 normal[4]{};
};

/// The view from \p eye towards \p target with world up (0, 1, 0), a vertical field of view in degrees and an aspect ratio.
[[nodiscard]] View MakeView(Vec3 eye, Vec3 target, float fovyDegrees, float aspect);

/// Number of tiles across and down; the image must be a whole number of tiles (checked by the caller).
[[nodiscard]] std::size_t TilesAcross(std::uint32_t width, std::uint32_t tile) noexcept;
[[nodiscard]] std::size_t TilesDown(std::uint32_t height, std::uint32_t tile) noexcept;

/// Writes one frustum per tile into \p out, which must hold TilesAcross * TilesDown entries.
void BuildFrusta(const View& view, std::uint32_t width, std::uint32_t height, std::uint32_t tile,
                 std::span<TileFrustum> out) noexcept;

/// True when the light's sphere is not behind any side plane of the frustum by more than its radius.
[[nodiscard]] bool Inside(const TileFrustum& frustum, Vec3 eye, const Light& light) noexcept;

/// The baseline: every light against every tile. Writes the kept pairs into \p out (capacity at least tiles * lights) and
/// returns their count. \p tests grows by one for each pair tested.
std::size_t CullBaseline(std::span<const TileFrustum> frusta, Vec3 eye, std::span<const Light> lights,
                         std::span<std::uint32_t> out, std::uint64_t& tests) noexcept;

/// The learned list: only the pairs whose probability (probs[t * lights + l]) is at or above \p tau are tested. Writes the
/// kept pairs into \p out as CullBaseline does. \p probs holds tiles * lights floats.
std::size_t CullLearned(std::span<const TileFrustum> frusta, Vec3 eye, std::span<const Light> lights,
                        std::span<const float> probs, float tau, std::span<std::uint32_t> out,
                        std::uint64_t& tests) noexcept;

/// Sets mask[p] = 1 for every pair p in list[0..) and 0 elsewhere. mask holds tiles * lights bytes.
void MarkPairs(std::span<const std::uint32_t> list, std::span<std::uint8_t> mask) noexcept;

/// Number of tiles with at least one kept pair. The list is tile-major (pairs t * lights + l in increasing order, as the
/// culls write it), so the lit tiles are the changes of t = pair / lightCount.
[[nodiscard]] std::size_t LitTiles(std::span<const std::uint32_t> list, std::size_t lightCount) noexcept;

/// FNV-1a 64-bit hash of the kept pair indices, in order. The same pairs in the same order hash alike; the flow reads it
/// to tell when a learned list is the same on every view (the network-must-decide guard).
[[nodiscard]] std::uint64_t ListHash(std::span<const std::uint32_t> list) noexcept;

/// Pairs the exact mask keeps and the learned mask skips (the holes, reported only).
[[nodiscard]] std::size_t CountHoles(std::span<const std::uint8_t> exact, std::span<const std::uint8_t> learned) noexcept;

} // namespace nosp::x106
