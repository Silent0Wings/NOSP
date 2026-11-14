// nosp_x114_pick_ray_first_node - idea 114: the only translation unit that includes tinybvh (the reference arm). Plain binary
// BVH, no AVX2 needed (BVH8_CPU is not used). See x114_tinybvh.hpp. No nosp or raylib header is included here.
//
// Link risk, as idea 103 notes: build/nosp_core.lib may also contain a tinybvh implementation, so a duplicate-symbol link
// error is possible. The orchestrator resolves it at link time; this file does not hide it.

#include "x114_tinybvh.hpp"

#include <cstdint>
#include <stdexcept>
#include <vector>

#define TINYBVH_IMPLEMENTATION
#include "tiny_bvh.h"

namespace nosp::x114 {

struct RefBvh::Impl {
    std::vector<tinybvh::bvhvec4> verts; ///< 3 per triangle, kept with the tree (the build reads them)
    tinybvh::BVH bvh;
    std::uint32_t triCount = 0;
};

RefBvh::RefBvh() : impl_(std::make_unique<Impl>()) {}
RefBvh::~RefBvh() = default;

void RefBvh::Build(std::span<const float> xyz) {
    if (xyz.empty() || xyz.size() % 9 != 0) throw std::runtime_error("x114 reference: needs nine floats per triangle");
    impl_->verts.clear();
    impl_->verts.reserve(xyz.size() / 3);
    for (std::size_t i = 0; i < xyz.size(); i += 3) impl_->verts.emplace_back(xyz[i], xyz[i + 1], xyz[i + 2], 0.0f);
    impl_->triCount = static_cast<std::uint32_t>(xyz.size() / 9);
    impl_->bvh.Build(impl_->verts.data(), impl_->triCount);
}

std::size_t RefBvh::Trace(std::span<const RefRay> rays, std::span<std::int32_t> primOut) const {
    if (primOut.size() != rays.size()) throw std::runtime_error("x114 reference: one output per ray");
    std::size_t hits = 0;
    for (std::size_t i = 0; i < rays.size(); ++i) {
        const RefRay& q = rays[i];
        tinybvh::Ray ray(tinybvh::bvhvec3(q.ox, q.oy, q.oz), tinybvh::bvhvec3(q.dx, q.dy, q.dz));
        impl_->bvh.Intersect(ray);
        const bool hit = ray.hit.t < 1.0e30f;
        primOut[i] = hit ? static_cast<std::int32_t>(ray.hit.prim) : -1;
        hits += hit ? 1u : 0u;
    }
    return hits;
}

} // namespace nosp::x114
