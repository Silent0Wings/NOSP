#pragma once

// nosp_x114_pick_ray_first_node - idea 114: tinybvh's binary BVH as the REPORTED reference arm (closest hit on the same rays,
// never gated). Pattern of idea 103's x103_tinybvh.hpp: plain floats and integers only, because tiny_bvh_base.h includes
// <windows.h>, whose USER and GDI declarations collide with raylib's. The only translation unit that includes tiny_bvh.h is
// x114_tinybvh.cpp. This header names no tinybvh type and is safe in every translation unit.
//
// Plan: .ignore/implementation/plan_pick_ray_first_node.md, section 3.4 (the reference arm).

#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>

namespace nosp::x114 {

/// A primary ray as origin and direction (six floats; the direction need not be unit length).
struct RefRay {
    float ox = 0.0f, oy = 0.0f, oz = 0.0f;
    float dx = 0.0f, dy = 0.0f, dz = 0.0f;
};

/// tinybvh's binary BVH over a triangle soup. Owns its vertices. Not copyable.
class RefBvh {
public:
    RefBvh();
    ~RefBvh();
    RefBvh(const RefBvh&) = delete;
    RefBvh& operator=(const RefBvh&) = delete;

    /// Builds over \p xyz: nine floats per triangle (v0, v1, v2, each x, y, z). Triangle i keeps id i. Untimed by the tool.
    void Build(std::span<const float> xyz);

    /// Closest hit of every ray, in order. primOut[i] gets the triangle id, or -1 for a miss. Returns the number of hits.
    /// Allocates nothing; primOut must have as many entries as rays.
    std::size_t Trace(std::span<const RefRay> rays, std::span<std::int32_t> primOut) const;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

} // namespace nosp::x114
