// nosp_x86_wide_timer - idea 86: tinybvh's trees behind an opaque interface.
//
// It takes plain float arrays: tiny_bvh_base.h includes <windows.h>, whose USER and GDI declarations collide with
// raylib's (CloseWindow, ShowCursor), so no nosp or raylib header may share a translation unit with tinybvh.
//
// tiny_bvh.h needs AVX2 (BVH_USEAVX2, from /arch:AVX2) and defines its implementation once per program, so it is
// included by x86_tinybvh.cpp only. This header names no tinybvh type and is safe in every translation unit.
//
// Link risk: src/spatial/TinyBVHImpl.cpp in build/nosp_core.lib also compiles tinybvh (without AVX2). Linking this tool
// may report duplicate symbols (LNK2005) against nosp_core.lib. The orchestrator resolves that at link time.

#pragma once

#include <cstddef>
#include <memory>
#include <span>

namespace nosp::x86 {

enum class TinyLayout { Binary, Wide8 };  // tinybvh::BVH (binary), tinybvh::BVH8_CPU (8-wide, AVX2)

/// One tinybvh tree. It owns its vertices, cannot be copied (as tinybvh's trees cannot), and is built once per arm.
class TinyTree {
public:
    explicit TinyTree(TinyLayout layout);
    ~TinyTree();
    TinyTree(const TinyTree&) = delete;
    TinyTree& operator=(const TinyTree&) = delete;
    TinyTree(TinyTree&&) noexcept;
    TinyTree& operator=(TinyTree&&) noexcept;

    /// Builds over `xyz`: nine floats per triangle (v0, v1, v2, each x, y, z). Each call makes a fresh tinybvh object, so
    /// earlier prepared rays are dropped.
    void Build(std::span<const float> xyz);

    /// The two halves of Build, so a build can be timed without the copy: SetVertices copies `xyz` (untimed), Rebuild
    /// builds a fresh tinybvh object over the stored vertices, single-threaded (tinybvh's thread pool is switched off
    /// so its build time compares with ours).
    void SetVertices(std::span<const float> xyz);
    void Rebuild();

    /// Converts a ray set once, outside timing: six floats per ray (origin x, y, z, then direction x, y, z). The passes
    /// below trace this set.
    void PrepareRays(std::span<const float> originDirection);

    /// Timed pass over the prepared rays: resets each ray's far distance, traces it with the tree's Intersect, and
    /// returns the sum of the distances (a sink that keeps the traversal observable). Allocates nothing.
    [[nodiscard]] float TracePass();

    /// Untimed: writes each prepared ray's closest-hit distance, or -1 for a miss. `out` must hold one value per ray.
    void TraceTo(std::span<float> out);

    /// Bytes of the acceleration structure: nodes and primitive indices for the binary tree; for BVH8_CPU its 64-byte
    /// blocks, which hold interior nodes and 4-triangle leaves with the triangles embedded. The vertex copy is not counted.
    [[nodiscard]] std::size_t Bytes() const noexcept;

    [[nodiscard]] TinyLayout Layout() const noexcept { return layout_; }

private:
    struct Impl;
    TinyLayout layout_;
    std::unique_ptr<Impl> impl_;
};

}  // namespace nosp::x86
