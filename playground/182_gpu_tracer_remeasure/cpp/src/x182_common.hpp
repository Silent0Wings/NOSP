// Idea 182: what the tool's modes share: the inputs (mesh, poses, tree recipes, arms), the built trees, the arm order
// rule (idea 80's), and small helpers. No GL here.
#pragma once

#include "x182_layout.hpp"
#include "x182_rebuild.hpp"
#include "x182_tracer.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <map>
#include <numeric>
#include <random>
#include <set>
#include <span>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

namespace nosp::x182 {

inline constexpr char kTag[] = "[x182]";
inline constexpr int kNoKey = -1;
inline constexpr int kMaxOrderDraws = 10000;
inline constexpr char kOrderRule[] =
    "shuffle: one mt19937 stream, redrawn each round until no two frames of one tree, layout and size are adjacent, across rounds too";

using Clock = std::chrono::steady_clock;
inline double ElapsedNs(Clock::time_point start) {
    return std::chrono::duration<double, std::nano>(Clock::now() - start).count();
}

struct Args {
    std::string mode;  // verify | count | time | shot
    std::string meshPath, posesPath, provenancePath, treesPath, armsPath, outPrefix, saveTrees;
    std::vector<Layout> layouts{ Layout::N32 };
    std::vector<std::pair<int, int>> sizes{ { 1920, 1080 } };
    std::uint32_t grid = 64;
    float gridAspect = 1.0f;
    std::vector<std::uint32_t> jitters{ 0 };
    float ct = 1.0f, ci = 1.2f;
    std::uint32_t warmup = 5, repeats = 20, orderSeed = 20261125, stream = 8, extraSamples = 3;
    std::uint32_t stack = 0;        // 0: the smallest of 32, 48, 64, ... that holds every tree
    std::uint32_t poolMb = 2048;    // GPU bytes for the resident trees of one layout
    std::uint32_t maxViews = 0;     // 0: every view of the arms file
    bool allowBattery = false, selfCheck = false, glCheck = false;
};

struct PerLayout {
    std::uint64_t bytes = 0;
    std::uint32_t nodes = 0, stackNeed = 0;
    double packNs = 0.0, uploadNs = -1.0;
    TreeHandle handle{};
    bool resident = false;
};

struct TreeEntry {
    TreeSpec spec;
    BuildStatus status = BuildStatus::Failed;
    std::string why;
    CountedTree tree;
    int source = -1;  ///< the tree this one is a copy of, else its own index
    double buildNs = -1.0;
    PerLayout lay[kLayoutCount];
    bool used = false;
};

struct Arm {
    std::string name;
    int tree = -1;
    int fallback = -1;
    int traced = -1;      ///< tree, or the fallback when the tree's plane is rejected
    bool rejected = false;
};

struct ViewGroup {
    std::uint32_t view = 0;
    std::vector<Arm> arms;
};

struct Scene {
    nosp::render::MeshLoadResult mesh;
    std::span<const Triangle> tris;
    std::vector<BoundingBox> boxes;
    std::vector<nosp::camera::OrbitPose> poses;
    BoundingBox sceneBounds{};
    float minTriangleRatio = MeshSplitter::kDefaultMinTriangleRatio;
    std::vector<FamilyCandidate> axisCandidates;
    std::vector<TreeEntry> trees;
    std::map<std::string, int> treeIndex;
    std::vector<ViewGroup> groups;
    BuildArena arena;
};

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates), as idea 80's timer.
inline void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's frame order (idea 80's rule): a shuffle, redrawn until no two frames with one key are adjacent,
/// counting the frame timed last before the round.
inline std::vector<std::size_t> DrawOrder(std::mt19937& rng, std::span<const int> keys, int previous) {
    const std::size_t n = keys.size();
    std::vector<std::size_t> order(n);
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        ShuffleIndices(rng, order);
        bool ok = keys[order[0]] != previous;
        for (std::size_t k = 1; ok && k < n; ++k) ok = keys[order[k]] != keys[order[k - 1]];
        if (ok) return order;
    }
    throw std::runtime_error("no frame order keeps the frames of one tree apart");
}

inline double Quantile(std::vector<double> v, double q) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const double pos = q * static_cast<double>(v.size() - 1);
    const std::size_t lo = static_cast<std::size_t>(pos);
    const std::size_t hi = std::min(lo + 1, v.size() - 1);
    return v[lo] + (v[hi] - v[lo]) * (pos - static_cast<double>(lo));
}

inline bool WriteAll(const std::string& path, const std::string& text) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) return false;
    const bool wrote = std::fwrite(text.data(), 1, text.size(), f) == text.size();
    return std::fclose(f) == 0 && wrote;
}

/// The winners' kernel on a ray set, in parallel (hits only; one scratch per thread).
inline void KernelHits(const CountedTree& tree, std::span<const Triangle> tris, std::span<const Ray> rays, std::vector<Hit>& out) {
    out.assign(rays.size(), Hit{});
    const unsigned threads = std::max(1u, std::min(16u, std::thread::hardware_concurrency()));
    const std::size_t chunk = (rays.size() + threads - 1) / threads;
    std::vector<std::thread> pool;
    for (unsigned w = 0; w < threads; ++w) {
        const std::size_t lo = w * chunk, hi = std::min(rays.size(), lo + chunk);
        if (lo >= hi) break;
        pool.emplace_back([&, lo, hi] {
            CountedScratch scratch;
            scratch.Reserve(tree);
            for (std::size_t i = lo; i < hi; ++i) {
                const RayHit h = TraverseCountedTree<false>(tree, tris, rays[i], scratch);
                if (h.t >= 0.0f) out[i] = Hit{ h.prim, h.t };
            }
        });
    }
    for (std::thread& t : pool) t.join();
}

/// How two pictures of the same rays differ. A tie is a pixel whose distance is bit-equal but whose triangle is
/// not: two triangles hit at exactly the same distance, and the walk order picks one. Ties are listed, not errors.
struct PictureDiff {
    std::uint64_t pixels = 0, hitPx = 0, idDiff = 0, tDiff = 0, ties = 0;
    [[nodiscard]] bool Same() const noexcept { return tDiff == 0 && idDiff == ties; }
};

inline PictureDiff ComparePictures(std::span<const Hit> a, std::span<const Hit> b, std::vector<std::size_t>* tiePixels = nullptr) {
    PictureDiff d;
    d.pixels = a.size();
    for (std::size_t i = 0; i < a.size() && i < b.size(); ++i) {
        const bool hitA = a[i].t >= 0.0f, hitB = b[i].t >= 0.0f;
        if (hitA) ++d.hitPx;
        const bool sameT = hitA == hitB && (!hitA || FloatBits(a[i].t) == FloatBits(b[i].t));
        if (!sameT) ++d.tDiff;
        if (hitA && hitB && a[i].prim != b[i].prim) {
            ++d.idDiff;
            if (sameT) {
                ++d.ties;
                if (tiePixels != nullptr) tiePixels->push_back(i);
            }
        }
    }
    if (a.size() != b.size()) d.tDiff += 1;
    return d;
}

/// A bumpy sphere, 768 triangles, deterministic (idea 80's self-check mesh).
inline std::vector<Triangle> BuiltinMesh() {
    constexpr int kLat = 16, kLon = 24;
    constexpr float kPi = 3.14159265358979f;
    const auto point = [](int i, int j) {
        const float th = kPi * static_cast<float>(i) / static_cast<float>(kLat);
        const float ph = 2.0f * kPi * static_cast<float>(j % kLon) / static_cast<float>(kLon);
        const float r = 1.0f + 0.25f * std::sin(3.0f * th) * std::cos(2.0f * ph) + 0.1f * std::sin(5.0f * ph);
        return Vector3{ r * std::sin(th) * std::cos(ph), 1.4f * r * std::cos(th), r * std::sin(th) * std::sin(ph) };
    };
    std::vector<Triangle> tris;
    for (int i = 0; i < kLat; ++i) {
        for (int j = 0; j < kLon; ++j) {
            tris.push_back(Triangle{ point(i, j), point(i + 1, j), point(i + 1, j + 1) });
            tris.push_back(Triangle{ point(i, j), point(i + 1, j + 1), point(i, j + 1) });
        }
    }
    return tris;
}

/// Three cameras around the mesh (idea 80's self-check views).
inline std::vector<nosp::camera::OrbitPose> BuiltinPoses(std::span<const Triangle> tris) {
    const BoundingBox sb = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const Vector3 centre{ 0.5f * (sb.min.x + sb.max.x), 0.5f * (sb.min.y + sb.max.y), 0.5f * (sb.min.z + sb.max.z) };
    const float radius = 0.5f * std::max({ sb.max.x - sb.min.x, sb.max.y - sb.min.y, sb.max.z - sb.min.z });
    const Vector3 dirs[3] = { { 1.0f, 0.3f, 0.2f }, { -0.4f, 1.0f, 0.5f }, { 0.2f, -0.6f, -1.0f } };
    std::vector<nosp::camera::OrbitPose> poses;
    for (int i = 0; i < 3; ++i) {
        const Vector3 d = dirs[i];
        const float len = std::sqrt(d.x * d.x + d.y * d.y + d.z * d.z);
        nosp::camera::OrbitPose p{};
        p.index = i;
        p.camera.position = Vector3{ centre.x + 3.0f * radius * d.x / len, centre.y + 3.0f * radius * d.y / len,
                                     centre.z + 3.0f * radius * d.z / len };
        p.camera.target = centre;
        p.camera.up = Vector3{ 0.0f, 1.0f, 0.0f };
        p.camera.fovy = 45.0f;
        p.camera.projection = 0;
        p.position = p.camera.position;
        p.target = centre;
        p.up = p.camera.up;
        poses.push_back(p);
    }
    return poses;
}

}  // namespace nosp::x182
