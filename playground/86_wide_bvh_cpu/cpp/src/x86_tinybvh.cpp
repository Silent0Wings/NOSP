// nosp_x86_wide_timer - idea 86: the only translation unit that includes tinybvh. Compiled with /arch:AVX2 (set in
// cpp/CMakeLists.txt), which defines __AVX2__ and so BVH_USEAVX2, without which BVH8_CPU does not exist.
//
// Each tree is built by tinybvh's own Build over the vertices this object copies, so the tree never reads memory it
// does not own. Rays are converted once per view (PrepareRays, untimed). A pass resets each ray's far distance and
// calls Intersect, which shrinks it to the closest hit; a miss leaves the far value, which is how a miss is recognised.

#include "x86_tinybvh.hpp"

#include <cstdint>
#include <memory>
#include <stdexcept>
#include <vector>

// The header's own implementation section (explicit instantiations of the templated classes) is emitted here, once.
// No nosp or raylib header is included here (see x86_tinybvh.hpp).
#define TINYBVH_IMPLEMENTATION
#include "tiny_bvh.h"

#ifndef BVH_USEAVX2
#error "x86_tinybvh.cpp needs AVX2 (/arch:AVX2): BVH8_CPU is not available without it"
#endif

namespace nosp::x86 {

namespace {

/// The far distance of every ray. A miss leaves a ray's hit distance at this value (it is set before each trace).
constexpr float kTinyFar = 1.0e30f;

}  // namespace

struct TinyTree::Impl {
    std::vector<tinybvh::bvhvec4> verts;  // the tree reads its vertices from here, so they must outlive it
    std::vector<tinybvh::Ray> rays;       // the prepared ray set
    tinybvh::BVH binary;                  // used when layout is Binary
    tinybvh::BVH8_CPU wide;               // used when layout is Wide8

    float Pass(TinyLayout layout) {
        float sink = 0.0f;
        if (layout == TinyLayout::Binary) {
            for (tinybvh::Ray& ray : rays) {
                ray.hit.t = kTinyFar;
                (void)binary.Intersect(ray);
                sink += ray.hit.t;
            }
        } else {
            for (tinybvh::Ray& ray : rays) {
                ray.hit.t = kTinyFar;
                (void)wide.Intersect(ray);
                sink += ray.hit.t;
            }
        }
        return sink;
    }

    void To(TinyLayout layout, std::span<float> out) {
        if (out.size() != rays.size()) throw std::runtime_error("tinybvh: the output span does not match the rays");
        for (std::size_t i = 0; i < rays.size(); ++i) {
            tinybvh::Ray& ray = rays[i];
            ray.hit.t = kTinyFar;
            if (layout == TinyLayout::Binary) (void)binary.Intersect(ray);
            else (void)wide.Intersect(ray);
            out[i] = (ray.hit.t < kTinyFar) ? ray.hit.t : -1.0f;
        }
    }
};

TinyTree::TinyTree(TinyLayout layout) : layout_(layout), impl_(std::make_unique<Impl>()) {}
TinyTree::~TinyTree() = default;
TinyTree::TinyTree(TinyTree&&) noexcept = default;
TinyTree& TinyTree::operator=(TinyTree&&) noexcept = default;

void TinyTree::Build(std::span<const float> xyz) {
    SetVertices(xyz);
    Rebuild();
}

void TinyTree::SetVertices(std::span<const float> xyz) {
    if (xyz.empty() || xyz.size() % 9 != 0) throw std::runtime_error("tinybvh: the vertex array is not nine floats per triangle");
    std::vector<tinybvh::bvhvec4> verts;
    verts.reserve(xyz.size() / 3);
    for (std::size_t i = 0; i < xyz.size(); i += 3) verts.emplace_back(xyz[i], xyz[i + 1], xyz[i + 2], 0.0f);
    impl_ = std::make_unique<Impl>();
    impl_->verts = std::move(verts);
}

void TinyTree::Rebuild() {
    if (impl_->verts.empty()) throw std::runtime_error("tinybvh: Rebuild before SetVertices");
    std::vector<tinybvh::bvhvec4> verts = std::move(impl_->verts);
    impl_ = std::make_unique<Impl>();  // a fresh tinybvh object for every build
    impl_->verts = std::move(verts);
    impl_->binary.settings.enableThreading = false;
    impl_->wide.settings.enableThreading = false;
    const auto prims = static_cast<std::uint32_t>(impl_->verts.size() / 3);
    if (layout_ == TinyLayout::Binary) impl_->binary.Build(impl_->verts.data(), prims);
    else impl_->wide.Build(impl_->verts.data(), prims);
}

void TinyTree::PrepareRays(std::span<const float> originDirection) {
    if (originDirection.size() % 6 != 0) throw std::runtime_error("tinybvh: the ray array is not six floats per ray");
    impl_->rays.clear();  // keeps its capacity after the first view, so later views allocate nothing
    impl_->rays.reserve(originDirection.size() / 6);
    for (std::size_t i = 0; i < originDirection.size(); i += 6) {
        const float* r = originDirection.data() + i;
        impl_->rays.emplace_back(tinybvh::bvhvec3(r[0], r[1], r[2]), tinybvh::bvhvec3(r[3], r[4], r[5]), kTinyFar);
    }
}

float TinyTree::TracePass() {
    return impl_->Pass(layout_);
}

void TinyTree::TraceTo(std::span<float> out) {
    impl_->To(layout_, out);
}

std::size_t TinyTree::Bytes() const noexcept {
    if (layout_ == TinyLayout::Binary) {
        return static_cast<std::size_t>(impl_->binary.usedNodes) * sizeof(tinybvh::BVH::BVHNode) +
               static_cast<std::size_t>(impl_->binary.idxCount) * sizeof(std::uint32_t);
    }
    return static_cast<std::size_t>(impl_->wide.usedBlocks) * 64u;
}

}  // namespace nosp::x86
