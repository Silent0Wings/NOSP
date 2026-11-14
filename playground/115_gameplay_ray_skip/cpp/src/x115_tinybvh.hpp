#pragma once

// nosp_x115_gameplay_ray_skip - idea 115 (gameplay line-of-sight queries that reuse idea 103's subtree skip): tinybvh's
// BVH8_CPU behind a plain interface. A copy of idea 103's tinybvh header and source (idea 103's files are not edited) with
// ONE change: Pass and ReferencePass take a tMax, so a query walks only the segment's own length (audit S0 item 2). Plan:
// .ignore/implementation/plan_gameplay_ray_skip.md, sections 3 and 4.
//
// It takes plain float arrays and returns plain integers: tiny_bvh_base.h includes <windows.h>, whose USER and GDI
// declarations collide with raylib's (CloseWindow, ShowCursor), so no nosp or raylib header may share a translation unit
// with tinybvh. The only translation unit that includes tiny_bvh.h is x115_tinybvh.cpp (compiled with /arch:AVX2 by
// cpp/CMakeLists.txt, as idea 86 does). This header names no tinybvh type and is safe in every translation unit.
//
// A tree is built once per arm. Its skip state lives in a caller-owned byte array with one entry per 64-byte block of the
// tree (BlockCount() entries): 1 = the walk skips the subtree, or the leaf, that starts at that block. MarkDisabled derives
// the bytes from one removal flag per triangle. Pass traces primary rays closest-hit, scalar and single-threaded, and
// allocates nothing (its stack is a fixed local array). Both arms of a comparison use this one walk; the full arm passes an
// all-zero byte array.

#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>

namespace nosp::x115 {

/// A primary ray as origin and direction (six floats; the direction need not be unit length).
struct PrimaryRay {
    float ox = 0.0f, oy = 0.0f, oz = 0.0f;
    float dx = 0.0f, dy = 0.0f, dz = 0.0f;
};

/// The triangle id reported for a ray that hits nothing.
inline constexpr std::uint32_t kNoPrim = 0xFFFFFFFFu;

/// One tinybvh 8-wide tree over a triangle soup. Owns its vertices. Not copyable (as tinybvh's trees are not).
class WideTree {
public:
    WideTree();
    ~WideTree();
    WideTree(const WideTree&) = delete;
    WideTree& operator=(const WideTree&) = delete;
    WideTree(WideTree&&) noexcept;
    WideTree& operator=(WideTree&&) noexcept;

    /// Builds over \p xyz: nine floats per triangle (v0, v1, v2, each x, y, z). Triangle i keeps id i. Single-threaded, so
    /// the build time is comparable between arms. Replaces any earlier build.
    void Build(std::span<const float> xyz);

    /// Number of 64-byte blocks the tree uses: the length of every skip-state array for this tree.
    [[nodiscard]] std::size_t BlockCount() const noexcept;

    /// Bytes of the acceleration structure (its 64-byte blocks). The vertex copy is not counted.
    [[nodiscard]] std::size_t Bytes() const noexcept;

    /// Untimed. blockOff[b] = 1 for every block b whose subtree (or leaf) holds only triangles with removeTri != 0; every
    /// other entry is 0. removeTri has one entry per triangle; blockOff has BlockCount() entries. The root's entry is set
    /// when the whole tree is removed, and the walk then misses every ray.
    void MarkDisabled(std::span<const std::uint8_t> removeTri, std::span<std::uint8_t> blockOff) const;

    /// Timed pass over \p rays, in order: each ray is traced for its closest hit within (0, tMax), skipping every block
    /// whose blockOff entry is nonzero. Writes tOut[i] (the hit distance, or tMax on a miss) and primOut[i] (the triangle
    /// id, or kNoPrim on a miss). Returns the number of blocks visited, summed over the rays. The three spans must match in
    /// size (rays and the two outputs) and blockOff must have BlockCount() entries.
    /// Untimed: the same rays through tinybvh's own BVH8_CPU::Intersect on the full tree (no skip), for the parity check
    /// of the custom walk (audit S2). Same outputs as Pass.
    void ReferencePass(std::span<const PrimaryRay> rays, float tMax, std::span<float> tOut,
                       std::span<std::uint32_t> primOut) const;

    [[nodiscard]] std::uint64_t Pass(std::span<const PrimaryRay> rays, std::span<const std::uint8_t> blockOff, float tMax,
                                     std::span<float> tOut, std::span<std::uint32_t> primOut) const;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

} // namespace nosp::x115
