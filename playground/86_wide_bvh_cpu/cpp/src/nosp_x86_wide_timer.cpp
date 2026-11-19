// nosp_x86_wide_timer - idea 86 (an 8-wide CPU BVH against the default SAH tree): wall-clock traversal of GIVEN views,
// five arms, each arm its own tree object.
//
//   nosp_x86_wide_timer --poses CSV --view-rows FILE --out CSV [--mesh OBJ] --rays M --bucket N --bins N
//                       --ct X --ci X --warmup W --repeats R --order-seed S [--allow-battery]
//   nosp_x86_wide_timer --self-check
//
// --view-rows FILE: a text file with one pose row number per line (no header).
// Arms, in this order:
//   sah     BuildCountedSahTree (bucket, depth 48, bins, Ct, Ci), TraverseCountedTree<false>
//   sah_b   a deep copy of sah's tree, the same kernel, its own scratch (the A/A control)
//   plain   BuildCountedBvhIndex over every triangle, the same kernel
//   tb_bvh  tinybvh's binary BVH (BVH::Build), its own Intersect
//   tb_bvh8 tinybvh's BVH8_CPU (AVX2, BVH8_CPU::Build), its own Intersect
// sah and sah_b are one tree for the order rule; every other arm is its own tree.
// The trees depend on the mesh only, so they are built once, before the views. Each build is timed three times.
//
// Rays: ViewpointMetricProfiler::GenerateRayGrid of each view's camera, jitter 0 (as idea 80). The tinybvh rays are
// converted once per view, outside timing.
//
// Correctness, outside timing, per view: each arm's closest-hit distance must equal sah's, both misses counting as equal
// and two hits within 1e-4 relative. The tool writes the counts of hit rays and mismatching rays per (view, arm); the
// flow stops on any mismatch.
//
// Timing: one thread, std::chrono::steady_clock. Per view: `warmup` rounds over all arms, then `repeats` timed rounds
// of ONE pass per arm. The arm order is a shuffle from one std::mt19937 stream (--order-seed), redrawn until no two arms
// of one tree are adjacent, across rounds too. The statistic per arm is the median of the timed passes (and the minimum).
// Zero allocation inside the timed passes.
//
// Output CSV (--out): '#' header lines, then view,arm,median_ns,min_ns,hits,mismatches.
// Second file (--out with .csv replaced by _trees.csv): arm,bytes,build_ns. build_ns is the median of 3 builds; sah_b
// reports sah's build time, since it is a copy and not a build.
//
// One thread. Power is read at the start and the end (1 AC, 0 battery, -1 unknown). The caller owns the quiet machine.
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.

#include "PowerStatus.hpp"

#include "x86_tinybvh.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <fstream>
#include <limits>
#include <numeric>
#include <random>
#include <set>
#include <span>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

using namespace nosp::spatial;
using nosp::x86::TinyLayout;
using nosp::x86::TinyTree;

namespace {

/// The tinybvh interface takes plain floats (x86_tinybvh.hpp says why): nine per triangle.
std::vector<float> TriangleFloats(std::span<const Triangle> tris) {
    std::vector<float> xyz;
    xyz.reserve(tris.size() * 9);
    for (const Triangle& t : tris) {
        for (const Vector3& v : { t.v0, t.v1, t.v2 }) xyz.insert(xyz.end(), { v.x, v.y, v.z });
    }
    return xyz;
}

/// Six floats per ray (origin, direction), into a buffer reused across views, outside every timed loop.
std::span<const float> RayFloats(std::span<const Ray> rays, std::vector<float>& buffer) {
    buffer.clear();
    for (const Ray& r : rays) {
        buffer.insert(buffer.end(), { r.position.x, r.position.y, r.position.z, r.direction.x, r.direction.y, r.direction.z });
    }
    return buffer;
}
}  // namespace

namespace {

constexpr std::size_t kArmCount = 5;
enum Arm : std::size_t { kSah = 0, kSahB = 1, kPlain = 2, kTbBvh = 3, kTbBvh8 = 4 };
constexpr const char* kArmNames[kArmCount] = { "sah", "sah_b", "plain", "tb_bvh", "tb_bvh8" };
// The order keys: sah and sah_b are one tree, the others one tree each.
constexpr int kArmKeys[kArmCount] = { 0, 0, 1, 2, 3 };
constexpr int kNoTree = -1;  // no arm was timed before this round
constexpr int kMaxOrderDraws = 10000;
constexpr int kBuildRepeats = 3;
constexpr float kRelTol = 1.0e-4f;
// idea 80's order rule text: the flow's header check compares it with its own copy.
constexpr const char* kOrderRule =
    "shuffle: one mt19937 stream, redrawn each round until no two arms of one tree are adjacent, across rounds too";

struct Args {
    std::string posesPath;
    std::string viewRowsPath;
    std::string outPath;
    std::string meshPath;
    std::uint32_t rays = 64;
    std::uint32_t warmup = 20;
    std::uint32_t repeats = 50;
    std::uint32_t orderSeed = 0;
    std::size_t bucket = 4;
    std::size_t bins = 16;
    float ct = 1.0f;
    float ci = 1.2f;
    bool allowBattery = false;
    bool selfCheck = false;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x86_wide_timer --poses CSV --view-rows FILE --out CSV [--mesh OBJ] --rays M --bucket N\n"
                 "                           --bins N --ct X --ci X --warmup W --repeats R --order-seed S [--allow-battery]\n"
                 "       nosp_x86_wide_timer --self-check\n"
                 "  --view-rows  text file, one pose row number per line\n"
                 "  --mesh       mesh (default: the canonical bunny, SHA-256 verified)\n"
                 "exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery\n");
}

bool ParseU32(const char* s, std::uint32_t& out) {
    if (s == nullptr || *s == '-' || *s == '+') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s, &end, 10);
    if (end == s || *end != '\0' || v > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseF(const char* s, float& out) {
    char* end = nullptr;
    const float v = std::strtof(s, &end);
    if (end == s || *end != '\0' || !(v > 0.0f)) return false;
    out = v;
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    bool haveRays = false, haveBucket = false, haveBins = false, haveCt = false, haveCi = false;
    bool haveWarmup = false, haveRepeats = false, haveSeed = false;
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        if (arg == "--self-check") { a.selfCheck = true; continue; }
        const bool known = arg == "--poses" || arg == "--view-rows" || arg == "--out" || arg == "--mesh" ||
                           arg == "--rays" || arg == "--bucket" || arg == "--bins" || arg == "--ct" ||
                           arg == "--ci" || arg == "--warmup" || arg == "--repeats" || arg == "--order-seed";
        if (!known) {
            std::fprintf(stderr, "[x86_wide] unknown argument: %s\n", arg.c_str());
            return false;
        }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "[x86_wide] %s needs a value\n", arg.c_str());
            return false;
        }
        const char* v = argv[++i];
        std::uint32_t u = 0;
        if (arg == "--poses") a.posesPath = v;
        else if (arg == "--view-rows") a.viewRowsPath = v;
        else if (arg == "--out") a.outPath = v;
        else if (arg == "--mesh") a.meshPath = v;
        else if (arg == "--ct") { if (!ParseF(v, a.ct)) return false; haveCt = true; }
        else if (arg == "--ci") { if (!ParseF(v, a.ci)) return false; haveCi = true; }
        else {
            if (!ParseU32(v, u)) return false;
            if (arg == "--rays") { a.rays = std::clamp<std::uint32_t>(u, 16, 128); haveRays = true; }
            else if (arg == "--bucket") { if (u == 0) return false; a.bucket = u; haveBucket = true; }
            else if (arg == "--bins") { if (u < 2) return false; a.bins = u; haveBins = true; }
            else if (arg == "--warmup") { a.warmup = u; haveWarmup = true; }
            else if (arg == "--order-seed") { a.orderSeed = u; haveSeed = true; }
            else { if (u == 0) return false; a.repeats = u; haveRepeats = true; }  // --repeats
        }
    }
    if (a.selfCheck) return true;
    if (a.posesPath.empty() || a.viewRowsPath.empty() || a.outPath.empty()) return false;
    if (!(haveRays && haveBucket && haveBins && haveCt && haveCi && haveWarmup && haveRepeats && haveSeed)) {
        std::fprintf(stderr, "[x86_wide] --rays --bucket --bins --ct --ci --warmup --repeats --order-seed are all required\n");
        return false;
    }
    return true;
}

// ---- the arm order (idea 80's rule) ------------------------------------------------------------

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates).
void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's arm order: a shuffle, redrawn until no two arms of one tree are adjacent, counting the arm timed last
/// before the round. \p keys holds each arm's tree; \p previous is that last arm's tree, or kNoTree when there is none.
std::vector<std::size_t> DrawOrder(std::mt19937& rng, std::span<const int> keys, int previous) {
    const std::size_t n = keys.size();
    std::vector<std::size_t> order(n);
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        ShuffleIndices(rng, order);
        bool ok = keys[order[0]] != previous;
        for (std::size_t k = 1; ok && k < n; ++k) ok = keys[order[k]] != keys[order[k - 1]];
        if (ok) return order;
    }
    throw std::runtime_error("no arm order keeps the arms of one tree apart");
}

// ---- trees -------------------------------------------------------------------------------------

ExportInputs MakeInputs(std::span<const Triangle> tris, std::span<const BoundingBox> boxes, const Args& a) {
    ExportInputs in{};
    in.triangles = tris;  // the bvh-index builder reads only the boxes; the SAH builder reads both
    in.objectBoxes = boxes;
    in.bucketSize = a.bucket;
    in.maxDepth = 48;
    in.binCount = a.bins;
    in.traversalCost = a.ct;
    in.intersectionCost = a.ci;
    return in;
}

std::size_t TreeBytes(const CountedTree& t) noexcept {
    return t.nodes.size() * sizeof(CountedNode) + t.primIndices.size() * sizeof(std::uint32_t);
}

void ReserveChecked(CountedScratch& scratch, const CountedTree& tree) {
    scratch.Reserve(tree);
    if (!scratch.IsReservedFor(tree)) throw std::runtime_error("scratch is not reserved for the tree");
}

/// Every arm's tree and scratch. Built once: the trees depend on the mesh, not on the view.
struct Arms {
    CountedTree sah, sahB, plain;
    CountedScratch sahScratch, sahBScratch, plainScratch;
    TinyTree tbBvh{ TinyLayout::Binary };
    TinyTree tbBvh8{ TinyLayout::Wide8 };
};

/// The timed pass of one arm over the view's rays. Returns the sum of the distances, which keeps it observable.
float Pass(std::size_t arm, Arms& a, std::span<const Triangle> tris, std::span<const Ray> rays) {
    float sink = 0.0f;
    switch (arm) {
        case kSah:
            for (const Ray& ray : rays) sink += TraverseCountedTree<false>(a.sah, tris, ray, a.sahScratch).t;
            break;
        case kSahB:
            for (const Ray& ray : rays) sink += TraverseCountedTree<false>(a.sahB, tris, ray, a.sahBScratch).t;
            break;
        case kPlain:
            for (const Ray& ray : rays) sink += TraverseCountedTree<false>(a.plain, tris, ray, a.plainScratch).t;
            break;
        case kTbBvh:
            sink += a.tbBvh.TracePass();
            break;
        default:
            sink += a.tbBvh8.TracePass();
            break;
    }
    return sink;
}

/// The untimed closest-hit distances of one arm over the view's rays (-1 for a miss).
void TraceTo(std::size_t arm, Arms& a, std::span<const Triangle> tris, std::span<const Ray> rays, std::span<float> out) {
    switch (arm) {
        case kSah:
            for (std::size_t i = 0; i < rays.size(); ++i) out[i] = TraverseCountedTree<false>(a.sah, tris, rays[i], a.sahScratch).t;
            break;
        case kSahB:
            for (std::size_t i = 0; i < rays.size(); ++i) out[i] = TraverseCountedTree<false>(a.sahB, tris, rays[i], a.sahBScratch).t;
            break;
        case kPlain:
            for (std::size_t i = 0; i < rays.size(); ++i) out[i] = TraverseCountedTree<false>(a.plain, tris, rays[i], a.plainScratch).t;
            break;
        case kTbBvh:
            a.tbBvh.TraceTo(out);
            break;
        default:
            a.tbBvh8.TraceTo(out);
            break;
    }
}

/// Same closest hit: both misses (t < 0), or both hits within kRelTol relative. One miss and one hit differ.
bool SameHit(float a, float b) noexcept {
    const bool missA = a < 0.0f, missB = b < 0.0f;
    if (missA || missB) return missA && missB;
    return std::abs(a - b) <= kRelTol * std::max(std::abs(a), std::abs(b));
}

/// Builds every tree, times its builds, and copies the default SAH tree for sah_b. Throws on a failed build.
struct BuildTimes {
    double ns[kArmCount] = { 0.0, 0.0, 0.0, 0.0, 0.0 };
    std::size_t bytes[kArmCount] = { 0, 0, 0, 0, 0 };
};

double MedianOf(std::vector<double> v);

BuildTimes BuildAll(Arms& a, std::span<const Triangle> tris, std::span<const BoundingBox> boxes, const Args& args) {
    using Clock = std::chrono::steady_clock;
    const auto elapsedNs = [](Clock::time_point start) {
        return std::chrono::duration<double, std::nano>(Clock::now() - start).count();
    };
    const auto checked = [&](const CountedTree& t, const char* what) {
        std::string vwhy;
        if (!ValidateCountedTree(t, tris.size(), &vwhy)) throw std::runtime_error(std::string(what) + ": " + vwhy);
    };
    BuildTimes times;
    std::vector<double> samples;

    samples.clear();
    for (int b = 0; b < kBuildRepeats; ++b) {
        const auto start = Clock::now();
        const ExportResult r = BuildCountedSahTree(MakeInputs(tris, boxes, args), a.sah);
        samples.push_back(elapsedNs(start));
        if (!r.ok()) throw std::runtime_error("BuildCountedSahTree: " + r.reason);
    }
    checked(a.sah, "sah");
    times.ns[kSah] = MedianOf(samples);
    times.bytes[kSah] = TreeBytes(a.sah);
    a.sahB = a.sah;  // a deep copy of the one build: its own nodes, its own scratch
    if (a.sahB.nodes.data() == a.sah.nodes.data()) throw std::runtime_error("the sah_b copy shares its nodes with sah");
    times.ns[kSahB] = times.ns[kSah];
    times.bytes[kSahB] = TreeBytes(a.sahB);

    samples.clear();
    for (int b = 0; b < kBuildRepeats; ++b) {
        const auto start = Clock::now();
        const ExportResult r = BuildCountedBvhIndex(MakeInputs(tris, boxes, args), a.plain);
        samples.push_back(elapsedNs(start));
        if (!r.ok()) throw std::runtime_error("BuildCountedBvhIndex: " + r.reason);
    }
    checked(a.plain, "plain");
    times.ns[kPlain] = MedianOf(samples);
    times.bytes[kPlain] = TreeBytes(a.plain);

    {
        const std::vector<float> xyz = TriangleFloats(tris);  // converted once, outside the timed builds
        a.tbBvh.SetVertices(xyz);
        a.tbBvh8.SetVertices(xyz);
    }
    samples.clear();
    for (int b = 0; b < kBuildRepeats; ++b) {
        const auto start = Clock::now();
        a.tbBvh.Rebuild();
        samples.push_back(elapsedNs(start));
    }
    times.ns[kTbBvh] = MedianOf(samples);
    times.bytes[kTbBvh] = a.tbBvh.Bytes();

    samples.clear();
    for (int b = 0; b < kBuildRepeats; ++b) {
        const auto start = Clock::now();
        a.tbBvh8.Rebuild();
        samples.push_back(elapsedNs(start));
    }
    times.ns[kTbBvh8] = MedianOf(samples);
    times.bytes[kTbBvh8] = a.tbBvh8.Bytes();
    return times;
}

// ---- statistics --------------------------------------------------------------------------------

double MedianOf(std::vector<double> v) {
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    return (n % 2 == 1) ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

using Clock = std::chrono::steady_clock;

double ElapsedNs(Clock::time_point start) {
    return std::chrono::duration<double, std::nano>(Clock::now() - start).count();
}

// ---- view rows ---------------------------------------------------------------------------------

/// The pose rows to time, in file order. Refused unless every line is a row number inside the poses, no row repeats,
/// and there is at least one row.
bool ReadViewRows(const std::string& path, std::size_t poseCount, std::vector<std::uint32_t>& views, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    std::set<std::uint32_t> seen;
    for (std::string line; std::getline(in, line);) {
        while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
        if (line.empty()) continue;
        std::uint32_t v = 0;
        if (!ParseU32(line.c_str(), v)) {
            err = path + ": not a row number: " + line;
            return false;
        }
        if (v >= poseCount) {
            err = path + ": row " + line + " but there are " + std::to_string(poseCount) + " poses";
            return false;
        }
        if (!seen.insert(v).second) {
            err = path + ": row " + line + " appears twice";
            return false;
        }
        views.push_back(v);
    }
    if (views.empty()) {
        err = path + ": no rows";
        return false;
    }
    return true;
}

// ---- self-check --------------------------------------------------------------------------------

/// A bumpy sphere, 768 triangles, deterministic.
std::vector<Triangle> BuiltinMesh() {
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

int RunSelfCheck(const Args& args) {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "[x86_wide] self-check FAILED: %s\n", what);
    };

    // The order rule: every round is a permutation of the arms, no two arms of one tree are adjacent (across rounds
    // too), and the two arms of the default SAH tree are treated alike.
    std::mt19937 orderRng(20261110u);
    for (const std::vector<int>& keys : { std::vector<int>{ 0, 0, 1, 2, 3 }, std::vector<int>{ 0, 0, 1, 1 } }) {
        const std::size_t n = keys.size();
        constexpr int kRounds = 20000;
        std::vector<int> position(n * n, 0);
        int previous = kNoTree;
        for (int r = 0; r < kRounds; ++r) {
            const std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
            const std::set<std::size_t> arms(order.begin(), order.end());
            expect(arms.size() == n, "a round does not time every arm exactly once");
            for (std::size_t k = 0; k < n; ++k) {
                expect(keys[order[k]] != previous, "two arms of one tree were timed back to back");
                previous = keys[order[k]];
                ++position[order[k] * n + k];
            }
        }
        if (n == kArmCount) {  // the five arms: sah (0) and sah_b (1) must be timed in equal measure
            for (std::size_t k = 0; k < n; ++k) {
                expect(std::abs(position[k] - position[n + k]) <= kRounds / 20, "the two SAH arms are not treated alike");
            }
        }
    }

    // Every arm agrees with sah on every ray of a few views.
    const std::vector<Triangle> tris = BuiltinMesh();
    std::vector<BoundingBox> boxes;
    ComputeTriangleBounds(tris, boxes);
    Arms arms;
    try {
        (void)BuildAll(arms, tris, boxes, args);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[x86_wide] self-check: %s\n", e.what());
        return 2;
    }
    ReserveChecked(arms.sahScratch, arms.sah);
    ReserveChecked(arms.sahBScratch, arms.sahB);
    ReserveChecked(arms.plainScratch, arms.plain);

    const BoundingBox sb = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const Vector3 centre{ 0.5f * (sb.min.x + sb.max.x), 0.5f * (sb.min.y + sb.max.y), 0.5f * (sb.min.z + sb.max.z) };
    const float radius = 0.5f * std::max({ sb.max.x - sb.min.x, sb.max.y - sb.min.y, sb.max.z - sb.min.z });
    const Vector3 dirs[3] = { { 1.0f, 0.3f, 0.2f }, { -0.4f, 1.0f, 0.5f }, { 0.2f, -0.6f, -1.0f } };
    std::vector<Ray> rays;
    for (const Vector3& d : dirs) {
        const float len = std::sqrt(d.x * d.x + d.y * d.y + d.z * d.z);
        Camera3D cam{};
        cam.position = Vector3{ centre.x + 3.0f * radius * d.x / len, centre.y + 3.0f * radius * d.y / len,
                                centre.z + 3.0f * radius * d.z / len };
        cam.target = centre;
        cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;
        cam.projection = 0;
        std::vector<Ray> grid;  // GenerateRayGrid clears its output, so each camera's grid is appended
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(cam, 32, 1.0f, grid, 0);
        rays.insert(rays.end(), grid.begin(), grid.end());
    }
    std::vector<float> rayFloats;
    arms.tbBvh.PrepareRays(RayFloats(rays, rayFloats));
    arms.tbBvh8.PrepareRays(rayFloats);
    std::vector<float> ref(rays.size()), got(rays.size());
    TraceTo(kSah, arms, tris, rays, ref);
    std::size_t hits = 0;
    for (const float t : ref) hits += (t >= 0.0f) ? 1 : 0;
    expect(hits > 0, "no ray hit the mesh");
    for (std::size_t arm = kSahB; arm < kArmCount; ++arm) {
        TraceTo(arm, arms, tris, rays, got);
        std::size_t bad = 0;
        for (std::size_t i = 0; i < rays.size(); ++i) bad += SameHit(got[i], ref[i]) ? 0 : 1;
        if (bad != 0) {
            std::fprintf(stderr, "[x86_wide] self-check: arm %s differs from sah on %zu rays\n", kArmNames[arm], bad);
        }
        expect(bad == 0, "an arm's closest hits differ from sah's");
    }

    std::fprintf(stderr, "[x86_wide] self-check: %zu rays, %zu hits, %d failure(s)\n", rays.size(), hits, failures);
    if (failures != 0) return 2;
    std::fprintf(stderr, "[x86_wide] self-check OK\n");
    return 0;
}

// ---- output ------------------------------------------------------------------------------------

bool WriteAll(const std::string& path, const std::string& text) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) return false;
    const bool wrote = std::fwrite(text.data(), 1, text.size(), f) == text.size();
    return std::fclose(f) == 0 && wrote;
}

std::string TreesPath(const std::string& out) {
    const std::string tail = ".csv";
    if (out.size() > tail.size() && out.compare(out.size() - tail.size(), tail.size(), tail) == 0) {
        return out.substr(0, out.size() - tail.size()) + "_trees.csv";
    }
    return out + "_trees.csv";
}

struct TimedRow {
    std::uint32_t view = 0;
    std::size_t arm = 0;
    double medianNs = 0.0;
    double minNs = 0.0;
    std::size_t hits = 0;
    std::size_t mismatches = 0;
};

}  // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args)) {
        Usage();
        return 2;
    }
    try {
        if (args.selfCheck) return RunSelfCheck(args);

        std::string meshPath = args.meshPath;
        if (meshPath.empty()) {
            meshPath = nosp::render::ResolveBunnyAssetPath();
            if (meshPath.empty()) {
                std::fprintf(stderr, "[x86_wide] canonical mesh not found: %s\n", nosp::render::kBunnyAssetRelativePath);
                return 2;
            }
            std::string sha;
            std::string shaErr;
            if (!ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
                std::fprintf(stderr, "[x86_wide] refusing an unverified canonical bunny at %s\n", meshPath.c_str());
                return 2;
            }
        }
        const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
        if (!mesh.ok || mesh.mesh.Empty()) {
            std::fprintf(stderr, "[x86_wide] mesh has no usable triangles: %s\n", meshPath.c_str());
            return 2;
        }
        const std::span<const Triangle> tris{ mesh.mesh.triangles };

        std::vector<nosp::camera::OrbitPose> poses;
        std::string err;
        if (!ReadPosesCsv(args.posesPath, poses, err) || poses.empty()) {
            std::fprintf(stderr, "[x86_wide] cannot read poses %s: %s\n", args.posesPath.c_str(), err.c_str());
            return 2;
        }
        std::vector<std::uint32_t> views;
        if (!ReadViewRows(args.viewRowsPath, poses.size(), views, err)) {
            std::fprintf(stderr, "[x86_wide] %s\n", err.c_str());
            return 2;
        }

        const int powerStart = nosp::tools::AcLineStatus();
        if (powerStart != 1 && !args.allowBattery) {
            std::fprintf(stderr, "[x86_wide] power: %s -- refusing to time (about 3x throttling); plug in or pass "
                                 "--allow-battery\n", powerStart == 0 ? "on battery" : "unknown");
            return 3;
        }

        std::vector<BoundingBox> boxes;
        ComputeTriangleBounds(tris, boxes);
        Arms arms;
        const BuildTimes built = BuildAll(arms, tris, boxes, args);
        ReserveChecked(arms.sahScratch, arms.sah);
        ReserveChecked(arms.sahBScratch, arms.sahB);
        ReserveChecked(arms.plainScratch, arms.plain);

        std::fprintf(stderr, "[x86_wide] %zu triangles, %zu views, %u rays per side, warmup %u, repeats %u, bucket %zu\n",
                     tris.size(), views.size(), args.rays, args.warmup, args.repeats, args.bucket);

        std::vector<TimedRow> rows;
        rows.reserve(views.size() * kArmCount);
        std::vector<Ray> rayGrid;
        std::vector<float> ref, got, rayFloats;
        std::mt19937 orderRng(args.orderSeed);
        // The SAH build is kept untraced; each view gets two fresh copies of it, allocated in a shuffled order, so
        // neither arm keeps the builder's allocation or one place in the heap (idea 80's rule).
        const CountedTree sahSource = arms.sah;
        std::size_t adjacentSameTree = 0;
        float sink = 0.0f;  // keeps the timed traversal observable
        const auto t0 = Clock::now();
        for (std::size_t v = 0; v < views.size(); ++v) {
            const std::uint32_t view = views[v];
            arms.sah = CountedTree{};
            arms.sahB = CountedTree{};
            if ((orderRng() & 1u) != 0u) {
                arms.sah = sahSource;
                arms.sahB = sahSource;
            } else {
                arms.sahB = sahSource;
                arms.sah = sahSource;
            }
            if (arms.sah.nodes.data() == arms.sahB.nodes.data()) throw std::runtime_error("the two SAH copies share their nodes");
            ReserveChecked(arms.sahScratch, arms.sah);
            ReserveChecked(arms.sahBScratch, arms.sahB);
            rayGrid.clear();
            nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(poses[view].camera, args.rays, 1.0f, rayGrid, 0);
            if (rayGrid.empty()) {
                std::fprintf(stderr, "[x86_wide] view %u: the ray generator returned no rays\n", view);
                return 2;
            }
            // Outside timing: the tinybvh rays, the reference hits and each arm's correctness count.
            arms.tbBvh.PrepareRays(RayFloats(rayGrid, rayFloats));
            arms.tbBvh8.PrepareRays(rayFloats);
            ref.assign(rayGrid.size(), 0.0f);
            got.assign(rayGrid.size(), 0.0f);
            TraceTo(kSah, arms, tris, rayGrid, ref);
            std::size_t refHits = 0;
            for (const float t : ref) refHits += (t >= 0.0f) ? 1 : 0;
            TimedRow base;
            base.view = view;
            std::vector<TimedRow> viewRows(kArmCount, base);
            for (std::size_t arm = 0; arm < kArmCount; ++arm) {
                viewRows[arm].arm = arm;
                if (arm == kSah) {
                    viewRows[arm].hits = refHits;
                    continue;
                }
                TraceTo(arm, arms, tris, rayGrid, got);
                std::size_t hits = 0, bad = 0;
                for (std::size_t i = 0; i < got.size(); ++i) {
                    hits += (got[i] >= 0.0f) ? 1 : 0;
                    if (SameHit(got[i], ref[i])) continue;
                    ++bad;
                    // Diagnostic only, off unless NOSP_X86_MISMATCH_DUMP names a file: the differing ray and both answers,
                    // with the SAH tree's closest triangle. The flow never sets it.
                    if (const char* dump = std::getenv("NOSP_X86_MISMATCH_DUMP"); dump != nullptr && *dump != '\0') {
                        if (std::FILE* f = std::fopen(dump, "ab")) {
                            const Ray& r = rayGrid[i];
                            const auto h = TraverseCountedTree<false>(arms.sah, tris, r, arms.sahScratch);
                            std::fprintf(f, "%u,%zu,%zu,%.9g,%.9g,%d,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g\n", view, arm, i, ref[i],
                                         got[i], h.t >= 0.0f ? static_cast<int>(h.prim) : -1, r.position.x, r.position.y,
                                         r.position.z, r.direction.x, r.direction.y, r.direction.z);
                            std::fclose(f);
                        }
                    }
                }
                viewRows[arm].hits = hits;
                viewRows[arm].mismatches = bad;
            }

            // The timed rounds of this view. The order is drawn outside every timed pass.
            std::vector<std::vector<double>> times(kArmCount, std::vector<double>(args.repeats, 0.0));
            int previous = kNoTree;
            int lastKey = kNoTree;
            const auto drawRound = [&]() {
                std::vector<std::size_t> order = DrawOrder(orderRng, kArmKeys, previous);
                previous = kArmKeys[order.back()];
                return order;
            };
            const auto notePass = [&](std::size_t arm) {
                if (kArmKeys[arm] == lastKey) ++adjacentSameTree;
                lastKey = kArmKeys[arm];
            };
            for (std::uint32_t w = 0; w < args.warmup; ++w) {
                for (const std::size_t arm : drawRound()) {
                    notePass(arm);
                    sink += Pass(arm, arms, tris, rayGrid);
                }
            }
            for (std::uint32_t r = 0; r < args.repeats; ++r) {
                for (const std::size_t arm : drawRound()) {
                    notePass(arm);
                    const auto start = Clock::now();
                    sink += Pass(arm, arms, tris, rayGrid);
                    times[arm][r] = ElapsedNs(start);
                }
            }
            for (std::size_t arm = 0; arm < kArmCount; ++arm) {
                viewRows[arm].medianNs = MedianOf(times[arm]);
                viewRows[arm].minNs = *std::min_element(times[arm].begin(), times[arm].end());
                rows.push_back(viewRows[arm]);
            }
            if ((v + 1) % 10 == 0 || v + 1 == views.size()) {
                std::fprintf(stderr, "[x86_wide] views done %zu / %zu\n", v + 1, views.size());
            }
        }
        const double seconds = std::chrono::duration<double>(Clock::now() - t0).count();
        const int powerEnd = nosp::tools::AcLineStatus();
        if (sink == 12345.678f) std::printf("%f\n", static_cast<double>(sink));
        if (powerEnd != 1 && !args.allowBattery) {
            std::fprintf(stderr, "[x86_wide] power: %s at the end of the run -- the timings are void; not written\n",
                         powerEnd == 0 ? "on battery" : "unknown");
            return 3;
        }

        std::ostringstream os;
        char buf[400];
        os << "# nosp_x86_wide_timer v1\n"
           << "# order=" << kOrderRule << "\n"
           << "# rays=" << args.rays << " warmup=" << args.warmup << " repeats=" << args.repeats << " bucket=" << args.bucket
           << " bins=" << args.bins << " ct=" << args.ct << " ci=" << args.ci << " order_seed=" << args.orderSeed << "\n"
           << "# power_start=" << powerStart << " power_end=" << powerEnd << " allow_battery=" << (args.allowBattery ? 1 : 0)
           << "\n"
           << "# adjacent_same_tree=" << adjacentSameTree << "\n";
        std::snprintf(buf, sizeof(buf), "# seconds=%.3f\n", seconds);
        os << buf << "view,arm,median_ns,min_ns,hits,mismatches\n";
        for (const TimedRow& r : rows) {
            std::snprintf(buf, sizeof(buf), "%u,%s,%.1f,%.1f,%zu,%zu\n", r.view, kArmNames[r.arm], r.medianNs, r.minNs,
                          r.hits, r.mismatches);
            os << buf;
        }
        std::ostringstream ts;
        ts << "arm,bytes,build_ns\n";
        for (std::size_t arm = 0; arm < kArmCount; ++arm) {
            std::snprintf(buf, sizeof(buf), "%s,%zu,%.1f\n", kArmNames[arm], built.bytes[arm], built.ns[arm]);
            ts << buf;
        }
        if (!WriteAll(args.outPath, os.str()) || !WriteAll(TreesPath(args.outPath), ts.str())) {
            std::fprintf(stderr, "[x86_wide] cannot write %s or %s\n", args.outPath.c_str(), TreesPath(args.outPath).c_str());
            return 1;
        }
        std::printf("nosp_x86_wide_timer: %zu rows over %zu views, %.1f s, power %d -> %d -> %s\n", rows.size(), views.size(),
                    seconds, powerStart, powerEnd, args.outPath.c_str());
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[x86_wide] FAILED: %s\n", e.what());
        return 2;
    }
}
