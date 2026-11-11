// nosp_x90_split_timer - idea 90: the only translation unit that includes tinybvh. Compiled with /arch:AVX2 (set in
// cpp/CMakeLists.txt), which defines __AVX2__ and so BVH_USEAVX2, without which BVH8_CPU does not exist.
//
// Every tree is a fresh BVH8_CPU, built single-threaded over vertices this object copies, so the tree never reads memory
// it does not own. Rays are converted once per view (PrepareRays, untimed). A pass resets each ray's far distance and
// calls Intersect, which shrinks it to the closest hit; a miss leaves the far value, which is how a miss is recognised.
// A split pass hands the near side's closest hit to the far side's Intersect, which then prunes against it.

#include "x90_tinybvh.hpp"

#include <cstdint>
#include <memory>
#include <stdexcept>
#include <vector>

// The header's own implementation section (explicit instantiations of the templated classes) is emitted here, once.
// No nosp or raylib header is included here (see x90_tinybvh.hpp).
#define TINYBVH_IMPLEMENTATION
#include "tiny_bvh.h"

#ifndef BVH_USEAVX2
#error "x90_tinybvh.cpp needs AVX2 (/arch:AVX2): BVH8_CPU is not available without it"
#endif

namespace nosp::x90 {

namespace {

/// The far distance of every ray. A miss leaves a ray's hit distance at this value (it is set before each trace).
constexpr float kTinyFar = 1.0e30f;

using Verts = std::vector<tinybvh::bvhvec4>;

/// Nine floats per triangle, copied as three vec4 vertices (w unused).
Verts ToVerts(std::span<const float> xyz) {
    if (xyz.empty() || xyz.size() % 9 != 0) {
        throw std::runtime_error("tinybvh: the vertex array is not nine floats per triangle");
    }
    Verts verts;
    verts.reserve(xyz.size() / 3);
    for (std::size_t i = 0; i < xyz.size(); i += 3) verts.emplace_back(xyz[i], xyz[i + 1], xyz[i + 2], 0.0f);
    return verts;
}

/// A fresh BVH8_CPU over \p verts (three per triangle), single-threaded.
std::unique_ptr<tinybvh::BVH8_CPU> BuildWide(Verts& verts) {
    auto tree = std::make_unique<tinybvh::BVH8_CPU>();
    tree->settings.enableThreading = false;
    tree->Build(verts.data(), static_cast<std::uint32_t>(verts.size() / 3));
    return tree;
}

std::vector<tinybvh::Ray> ToRays(std::span<const float> originDirection) {
    if (originDirection.size() % 6 != 0) throw std::runtime_error("tinybvh: the ray array is not six floats per ray");
    std::vector<tinybvh::Ray> rays;
    rays.reserve(originDirection.size() / 6);
    for (std::size_t i = 0; i < originDirection.size(); i += 6) {
        const float* r = originDirection.data() + i;
        rays.emplace_back(tinybvh::bvhvec3(r[0], r[1], r[2]), tinybvh::bvhvec3(r[3], r[4], r[5]), kTinyFar);
    }
    return rays;
}

/// Index of a side: 0 is the low side (h < 0), 1 the high side (h >= 0).
constexpr std::size_t Side(bool high) noexcept { return high ? 1u : 0u; }

}  // namespace

// ---- WideTree ----------------------------------------------------------------------------------

struct WideTree::Impl {
    Verts verts;                               // the tree reads its vertices from here, so they must outlive it
    std::unique_ptr<tinybvh::BVH8_CPU> tree;  // null until the first Rebuild
    std::vector<tinybvh::Ray> rays;           // the prepared ray set
};

WideTree::WideTree() : impl_(std::make_unique<Impl>()) {}
WideTree::~WideTree() = default;
WideTree::WideTree(WideTree&&) noexcept = default;
WideTree& WideTree::operator=(WideTree&&) noexcept = default;

void WideTree::Build(std::span<const float> xyz) {
    SetVertices(xyz);
    Rebuild();
}

void WideTree::SetVertices(std::span<const float> xyz) {
    impl_->verts = ToVerts(xyz);
    impl_->tree.reset();
}

void WideTree::Rebuild() {
    if (impl_->verts.empty()) throw std::runtime_error("tinybvh: Rebuild before SetVertices");
    impl_->tree = BuildWide(impl_->verts);
}

void WideTree::PrepareRays(std::span<const float> originDirection) {
    impl_->rays = ToRays(originDirection);
}

float WideTree::TracePass() {
    if (!impl_->tree) throw std::runtime_error("tinybvh: TracePass before Rebuild");
    tinybvh::BVH8_CPU& tree = *impl_->tree;
    float sink = 0.0f;
    for (tinybvh::Ray& ray : impl_->rays) {
        ray.hit.t = kTinyFar;
        (void)tree.Intersect(ray);
        sink += ray.hit.t;
    }
    return sink;
}

void WideTree::TraceTo(std::span<float> out) {
    if (!impl_->tree) throw std::runtime_error("tinybvh: TraceTo before Rebuild");
    if (out.size() != impl_->rays.size()) throw std::runtime_error("tinybvh: the output span does not match the rays");
    tinybvh::BVH8_CPU& tree = *impl_->tree;
    for (std::size_t i = 0; i < impl_->rays.size(); ++i) {
        tinybvh::Ray& ray = impl_->rays[i];
        ray.hit.t = kTinyFar;
        (void)tree.Intersect(ray);
        out[i] = (ray.hit.t < kTinyFar) ? ray.hit.t : -1.0f;
    }
}

std::size_t WideTree::Bytes() const noexcept {
    return impl_->tree ? static_cast<std::size_t>(impl_->tree->usedBlocks) * 64u : 0u;
}

// ---- SplitPair ---------------------------------------------------------------------------------

struct SplitPair::Impl {
    Verts verts[2];                              // [0] the low side, [1] the high side
    std::unique_ptr<tinybvh::BVH8_CPU> tree[2];  // null until the side's Rebuild
    std::vector<tinybvh::Ray> rays;              // the prepared ray set, shared by both sides
};

SplitPair::SplitPair() : impl_(std::make_unique<Impl>()) {}
SplitPair::~SplitPair() = default;
SplitPair::SplitPair(SplitPair&&) noexcept = default;
SplitPair& SplitPair::operator=(SplitPair&&) noexcept = default;

void SplitPair::Build(std::span<const float> lowXyz, std::span<const float> highXyz) {
    SetVertices(lowXyz, highXyz);
    Rebuild(false);
    Rebuild(true);
}

void SplitPair::SetVertices(std::span<const float> lowXyz, std::span<const float> highXyz) {
    impl_->verts[Side(false)] = ToVerts(lowXyz);
    impl_->verts[Side(true)] = ToVerts(highXyz);
    impl_->tree[Side(false)].reset();
    impl_->tree[Side(true)].reset();
}

void SplitPair::Rebuild(bool high) {
    const std::size_t s = Side(high);
    if (impl_->verts[s].empty()) throw std::runtime_error("tinybvh: Rebuild before SetVertices");
    impl_->tree[s] = BuildWide(impl_->verts[s]);
}

void SplitPair::PrepareRays(std::span<const float> originDirection) {
    impl_->rays = ToRays(originDirection);
}

float SplitPair::TracePass(bool highFirst) {
    if (!impl_->tree[0] || !impl_->tree[1]) throw std::runtime_error("tinybvh: TracePass before both sides are built");
    tinybvh::BVH8_CPU& first = *impl_->tree[Side(highFirst)];
    tinybvh::BVH8_CPU& second = *impl_->tree[Side(!highFirst)];
    float sink = 0.0f;
    for (tinybvh::Ray& ray : impl_->rays) {
        ray.hit.t = kTinyFar;
        (void)first.Intersect(ray);   // the camera's side: its closest hit
        (void)second.Intersect(ray);  // the far side, pruned by that hit (Intersect stops at ray.hit.t)
        sink += ray.hit.t;
    }
    return sink;
}

void SplitPair::TraceTo(bool highFirst, std::span<float> out) {
    if (!impl_->tree[0] || !impl_->tree[1]) throw std::runtime_error("tinybvh: TraceTo before both sides are built");
    if (out.size() != impl_->rays.size()) throw std::runtime_error("tinybvh: the output span does not match the rays");
    tinybvh::BVH8_CPU& first = *impl_->tree[Side(highFirst)];
    tinybvh::BVH8_CPU& second = *impl_->tree[Side(!highFirst)];
    for (std::size_t i = 0; i < impl_->rays.size(); ++i) {
        tinybvh::Ray& ray = impl_->rays[i];
        ray.hit.t = kTinyFar;
        (void)first.Intersect(ray);
        (void)second.Intersect(ray);
        out[i] = (ray.hit.t < kTinyFar) ? ray.hit.t : -1.0f;
    }
}

std::size_t SplitPair::SideBytes(bool high) const noexcept {
    const auto& tree = impl_->tree[Side(high)];
    return tree ? static_cast<std::size_t>(tree->usedBlocks) * 64u : 0u;
}

std::size_t SplitPair::Bytes() const noexcept {
    return SideBytes(false) + SideBytes(true);
}

}  // namespace nosp::x90
