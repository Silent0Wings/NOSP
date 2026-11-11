// nosp_x90_split_timer - idea 90 (idea 75's per-view root split over tinybvh's 8-wide tree): the tinybvh trees behind an
// opaque interface.
//
// It takes plain float arrays: tiny_bvh_base.h includes <windows.h>, whose USER and GDI declarations collide with
// raylib's (CloseWindow, ShowCursor), so no nosp or raylib header may share a translation unit with tinybvh.
//
// tiny_bvh.h needs AVX2 (BVH_USEAVX2, from /arch:AVX2) and defines its implementation once per program, so it is
// included by x90_tinybvh.cpp only. This header names no tinybvh type and is safe in every translation unit.
//
// Link risk: src/spatial/TinyBVHImpl.cpp in build/nosp_core.lib also compiles tinybvh (without AVX2). Linking this tool
// may report duplicate symbols (LNK2005) against nosp_core.lib. The orchestrator resolves that at link time.

#pragma once

#include <cstddef>
#include <memory>
#include <span>

namespace nosp::x90 {

/// One tinybvh BVH8_CPU over a triangle set. It owns its vertices, cannot be copied (as tinybvh's trees cannot), and is
/// built once per arm.
class WideTree {
public:
    WideTree();
    ~WideTree();
    WideTree(const WideTree&) = delete;
    WideTree& operator=(const WideTree&) = delete;
    WideTree(WideTree&&) noexcept;
    WideTree& operator=(WideTree&&) noexcept;

    /// Builds over `xyz`: nine floats per triangle (v0, v1, v2, each x, y, z).
    void Build(std::span<const float> xyz);

    /// The two halves of Build, so a build can be timed without the copy: SetVertices copies `xyz` (untimed), Rebuild
    /// builds a fresh BVH8_CPU over the stored vertices, single-threaded (tinybvh's thread pool is switched off so its
    /// build time compares with ours). Prepared rays are kept across a Rebuild.
    void SetVertices(std::span<const float> xyz);
    void Rebuild();

    /// Converts a ray set once, outside timing: six floats per ray (origin x, y, z, then direction x, y, z).
    void PrepareRays(std::span<const float> originDirection);

    /// Timed pass over the prepared rays: resets each ray's far distance, traces it, and returns the sum of the distances
    /// (a sink that keeps the traversal observable). Allocates nothing.
    [[nodiscard]] float TracePass();

    /// Untimed: writes each prepared ray's closest-hit distance, or -1 for a miss. `out` must hold one value per ray.
    void TraceTo(std::span<float> out);

    /// Bytes of the acceleration structure: the 64-byte blocks of the BVH8_CPU, which hold the interior nodes and the
    /// 4-triangle leaves with their triangles embedded. The vertex copy is not counted.
    [[nodiscard]] std::size_t Bytes() const noexcept;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

/// Two BVH8_CPU trees, one over each side of a plane (the low side, h < 0, and the high side, h >= 0), with ONE shared
/// prepared ray array. A split pass traces the side the caller names first, carries the closest hit into the second
/// side's Intersect (which prunes against it), and reports the result.
class SplitPair {
public:
    SplitPair();
    ~SplitPair();
    SplitPair(const SplitPair&) = delete;
    SplitPair& operator=(const SplitPair&) = delete;
    SplitPair(SplitPair&&) noexcept;
    SplitPair& operator=(SplitPair&&) noexcept;

    /// Builds both sides: SetVertices, then Rebuild(false), then Rebuild(true).
    void Build(std::span<const float> lowXyz, std::span<const float> highXyz);

    /// The two halves of Build, so each side's build can be timed on its own. SetVertices copies both sides (untimed).
    /// Rebuild(high) builds the low side (high = false) or the high side (high = true). Prepared rays are kept.
    void SetVertices(std::span<const float> lowXyz, std::span<const float> highXyz);
    void Rebuild(bool high);

    /// Converts a ray set once, outside timing: six floats per ray (origin, then direction). Both sides trace this set.
    void PrepareRays(std::span<const float> originDirection);

    /// Timed pass: for each ray, the far distance is reset, the side named by `highFirst` is traced, then the other side
    /// is traced with the carried hit distance, and the ray's final distance is summed. Allocates nothing.
    /// highFirst = true traces the high side first (the camera is on the high side).
    [[nodiscard]] float TracePass(bool highFirst);

    /// Untimed: each prepared ray's closest-hit distance over both sides, traced in the order `highFirst` names, or -1
    /// for a miss. `out` must hold one value per ray.
    void TraceTo(bool highFirst, std::span<float> out);

    /// Bytes of one side's acceleration structure, and of both sides.
    [[nodiscard]] std::size_t SideBytes(bool high) const noexcept;
    [[nodiscard]] std::size_t Bytes() const noexcept;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}  // namespace nosp::x90
