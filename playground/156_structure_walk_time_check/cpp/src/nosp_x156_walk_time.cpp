// nosp_x156_walk_time - idea 156 (structure walk time check): the real wall time of a ray walk per acceleration
// structure, beside the counted operations the structure-selection gates use.
//
//   nosp_x156_walk_time selfcheck [--out DIR]      (--out: also write the measure files for the built-in mesh)
//   nosp_x156_walk_time measure --poses CSV --out DIR [--mesh OBJ] --rays M --bucket N --depth N --bins N
//                               --ct X --ci X [--views-file TXT] [--warmup W] [--repeats R] [--min-sample-ms X]
//                               [--core C] [--order-seed S] [--aa-of NAME] [--time-bruteforce]
//
// The structures are the ones nosp_structsel builds (ideas 14, 40, 46, 65, 71, 72, 76, 141-144): the same
// StructureSelector with the vendored exporters and the uniform grid, the same PartitionConfig, the same
// GenerateRayGrid rays. The LBVH is idea 72's builder, copied (x156_lbvh.hpp). Nothing is learned here.
//
// What is timed: the walk those ideas count, with the counters compiled out. Trees: TraverseCountedTree<false>
// (the one common kernel). Uniform grid: TraverseCountedGrid<false> (the counted DDA). It is "that structure walked
// by the common kernel" on the CPU, one thread; it is not a library's native traversal.
//
// How it is timed, per view: every structure gets one counted pass (node tests, triangle tests, composite) and one
// uncounted pass whose hits must equal the counted ones. Then `warmup` untimed rounds and `repeats` timed rounds;
// in each round the structures are visited in a fresh shuffled order (seeded), each timed over all rays of the view
// `inner` times, where `inner` is fixed per (view, structure) so that one sample lasts at least --min-sample-ms.
// An A/A copy (a deep copy of one tree, in its own memory) is timed as one more structure: the noise control.
// The thread is pinned to one core at high priority.
//
// Output in DIR: walk_views.csv (one row per view x structure: counts and the time summary), walk_raw.csv (every
// timed sample) and walk_meta.json (mesh, config, structures, pinning, seconds).
// Exit codes: 0 ok, 1 usage or a failed selfcheck, 2 input/output failure.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/GridDdaTraversal.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/StructureSelector.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include "x156_lbvh.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <limits>
#include <memory>
#include <random>
#include <span>
#include <string>
#include <vector>

// The few Win32 calls used for pinning, declared here: <windows.h> clashes with raylib's names.
extern "C" {
__declspec(dllimport) void* __stdcall GetCurrentThread(void);
__declspec(dllimport) void* __stdcall GetCurrentProcess(void);
__declspec(dllimport) std::uintptr_t __stdcall SetThreadAffinityMask(void*, std::uintptr_t);
__declspec(dllimport) int __stdcall GetProcessAffinityMask(void*, std::uintptr_t*, std::uintptr_t*);
__declspec(dllimport) int __stdcall SetPriorityClass(void*, unsigned long);
__declspec(dllimport) int __stdcall SetThreadPriority(void*, int);
}

namespace fs = std::filesystem;
using namespace nosp::spatial;

namespace {

constexpr unsigned long kHighPriorityClass = 0x00000080ul;
constexpr int kThreadPriorityHighest = 2;
const char* const kAaName = "aa-copy";

struct Args {
    std::string posesPath, outDir, meshPath, viewsFile;
    std::string aaOf = "tinybvh";
    std::uint32_t rays = 64;
    std::size_t bucket = 8, depth = 12, bins = 16;
    float ct = 1.0f, ci = 1.2f;
    std::uint32_t warmup = 2, repeats = 15, core = 2, orderSeed = 20261118;
    double minSampleMs = 2.0;
    bool timeBruteforce = false;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x156_walk_time selfcheck [--out DIR]\n"
                 "       nosp_x156_walk_time measure --poses CSV --out DIR [--mesh OBJ] --rays M --bucket N --depth N\n"
                 "                                   --bins N --ct X --ci X [--views-file TXT] [--warmup W]\n"
                 "                                   [--repeats R] [--min-sample-ms X] [--core C] [--order-seed S]\n"
                 "                                   [--aa-of NAME] [--time-bruteforce]\n");
}

bool ParseU32(const char* s, std::uint32_t& out) {
    if (s == nullptr || *s == '-' || *s == '+') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s, &end, 10);
    if (end == s || *end != '\0' || v > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseD(const char* s, double& out) {
    char* end = nullptr;
    const double v = std::strtod(s, &end);
    if (end == s || *end != '\0' || !(v > 0.0)) return false;
    out = v;
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    bool haveRays = false, haveBucket = false, haveDepth = false, haveBins = false, haveCt = false, haveCi = false;
    for (int i = 2; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--time-bruteforce") { a.timeBruteforce = true; continue; }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "[x156] %s needs a value or is unknown\n", arg.c_str());
            return false;
        }
        const char* v = argv[++i];
        std::uint32_t u = 0;
        double d = 0.0;
        if (arg == "--poses") a.posesPath = v;
        else if (arg == "--out") a.outDir = v;
        else if (arg == "--mesh") a.meshPath = v;
        else if (arg == "--views-file") a.viewsFile = v;
        else if (arg == "--aa-of") a.aaOf = v;
        else if (arg == "--ct") { if (!ParseD(v, d)) return false; a.ct = static_cast<float>(d); haveCt = true; }
        else if (arg == "--ci") { if (!ParseD(v, d)) return false; a.ci = static_cast<float>(d); haveCi = true; }
        else if (arg == "--min-sample-ms") { if (!ParseD(v, d)) return false; a.minSampleMs = d; }
        else if (arg == "--rays") { if (!ParseU32(v, u)) return false; a.rays = std::clamp<std::uint32_t>(u, 16, 128); haveRays = true; }
        else if (arg == "--bucket") { if (!ParseU32(v, u) || u == 0) return false; a.bucket = u; haveBucket = true; }
        else if (arg == "--depth") { if (!ParseU32(v, u) || u == 0) return false; a.depth = u; haveDepth = true; }
        else if (arg == "--bins") { if (!ParseU32(v, u) || u < 2) return false; a.bins = u; haveBins = true; }
        else if (arg == "--warmup") { if (!ParseU32(v, u)) return false; a.warmup = u; }
        else if (arg == "--repeats") { if (!ParseU32(v, u) || u == 0) return false; a.repeats = u; }
        else if (arg == "--core") { if (!ParseU32(v, u) || u > 63) return false; a.core = u; }
        else if (arg == "--order-seed") { if (!ParseU32(v, u)) return false; a.orderSeed = u; }
        else {
            std::fprintf(stderr, "[x156] unknown argument: %s\n", arg.c_str());
            return false;
        }
    }
    if (a.posesPath.empty() || a.outDir.empty()) return false;
    if (!(haveRays && haveBucket && haveDepth && haveBins && haveCt && haveCi)) {
        std::fprintf(stderr, "[x156] --rays --bucket --depth --bins --ct --ci are all required\n");
        return false;
    }
    return true;
}

// ---- the structures -------------------------------------------------------------------------

/// One timed structure: a counted tree or the counted grid, with its own scratch.
struct Walker {
    std::string name;
    const CountedTree* tree = nullptr;
    const CountedGrid* grid = nullptr;
    CountedScratch treeScratch;
    GridScratch gridScratch;
    std::size_t nodes = 0;  ///< tree nodes, or grid cells
};

struct NotTimed {
    std::string name, reason;
};

/// Everything built once per mesh. Owns the trees the walkers point to.
struct Built {
    StructureSelector selector;
    CountedTree lbvh;
    CountedTree aaCopy;
    std::vector<Walker> walkers;
    std::vector<NotTimed> notTimed;
    std::string aaReference;
    double buildSeconds = 0.0;
};

void AddTree(Built& b, std::string name, const CountedTree* tree) {
    Walker w;
    w.name = std::move(name);
    w.tree = tree;
    w.treeScratch.Reserve(*tree);
    w.nodes = tree->nodes.size();
    b.walkers.push_back(std::move(w));
}

/// Build every structure the selection ideas use. Never substitutes one structure for another: a structure that is
/// not Ok is listed in notTimed with the exporter's own reason.
void BuildAll(std::span<const Triangle> tris, const Args& a, Built& b) {
    const auto t0 = std::chrono::steady_clock::now();
    PartitionConfig cfg{};
    cfg.bucketSize = a.bucket;
    cfg.maxDepth = a.depth;
    cfg.binCount = a.bins;
    cfg.traversalCost = a.ct;
    cfg.intersectionCost = a.ci;
    StructureSelectorOptions options{};
    options.entrantBuilder = &BuildCountedEntrantWithVendored;
    options.includeUniformGrid = true;
    b.selector.BuildViewIndependent(tris, cfg, options);

    const std::uint16_t gridId = static_cast<std::uint16_t>(EntrantId::UniformGrid);
    const std::uint16_t bruteId = static_cast<std::uint16_t>(EntrantId::BruteForce);
    const std::uint16_t oracleId = static_cast<std::uint16_t>(EntrantId::NospOracle);
    const std::span<const std::uint16_t> ids = b.selector.EntrantIds();
    std::vector<bool> hasSlot(kEntrantCount, false);
    for (std::uint16_t slot = 0; slot < b.selector.Size(); ++slot) {
        const std::uint16_t id = ids[slot];
        hasSlot[id] = true;
        if (id == bruteId && !a.timeBruteforce) {
            b.notTimed.push_back({ std::string(EntrantName(id)),
                                   "not timed: the linear scan is the cost ceiling, never picked by a selection idea "
                                   "(--time-bruteforce times it)" });
            continue;
        }
        AddTree(b, std::string(EntrantName(id)), b.selector.Tree(slot));
    }
    const CountedGrid& grid = b.selector.Grid();
    if (!grid.cellStart.empty()) {
        Walker w;
        w.name = std::string(EntrantName(gridId));
        w.grid = &grid;
        w.gridScratch.Reserve(grid);
        w.nodes = grid.cellStart.size() - 1;
        b.walkers.push_back(std::move(w));
        hasSlot[gridId] = true;
    }
    for (std::uint16_t id = 0; id < static_cast<std::uint16_t>(kEntrantCount); ++id) {
        if (hasSlot[id]) continue;
        if (id == oracleId) {
            b.notTimed.push_back({ std::string(EntrantName(id)), "not timed: built per view, a reference, never a label" });
            continue;
        }
        const ExportResult& r = b.selector.ExportResults()[id];
        b.notTimed.push_back({ std::string(EntrantName(id)), r.reason.empty() ? "no counted form" : r.reason });
    }

    // The LBVH of idea 72 (not a nosp_structsel entrant).
    std::vector<BoundingBox> boxes;
    ComputeTriangleBounds(tris, boxes);
    ExportInputs in{};
    in.triangles = tris;
    in.objectBoxes = boxes;
    in.bucketSize = a.bucket;
    in.maxDepth = a.depth;
    in.binCount = a.bins;
    in.traversalCost = a.ct;
    in.intersectionCost = a.ci;
    const ExportResult lb = x156::BuildCountedLbvh(in, b.lbvh);
    std::string why;
    if (!lb.ok()) b.notTimed.push_back({ "lbvh", lb.reason });
    else if (!ValidateCountedTree(b.lbvh, tris.size(), &why)) b.notTimed.push_back({ "lbvh", "invalid tree: " + why });
    else AddTree(b, "lbvh", &b.lbvh);

    // The A/A copy: the reference tree again, in its own memory. Falls back to the first tree.
    const Walker* ref = nullptr;
    for (const Walker& w : b.walkers) {
        if (w.tree != nullptr && w.name == a.aaOf) ref = &w;
    }
    if (ref == nullptr) {
        for (const Walker& w : b.walkers) {
            if (w.tree != nullptr) { ref = &w; break; }
        }
    }
    if (ref != nullptr) {
        b.aaReference = ref->name;
        b.aaCopy = *ref->tree;
        AddTree(b, kAaName, &b.aaCopy);
    }
    b.buildSeconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
}

// ---- walking --------------------------------------------------------------------------------

struct HitSum {
    std::uint64_t hits = 0;
    std::uint64_t primSum = 0;
    double tSum = 0.0;
    bool operator==(const HitSum& o) const noexcept { return hits == o.hits && primSum == o.primSum && tSum == o.tSum; }
};

/// One pass over all rays. Count = true fills `stats`. Returns the hit summary.
template <bool Count>
HitSum WalkAll(Walker& w, std::span<const Triangle> tris, std::span<const Ray> rays, TraversalStats* stats) {
    HitSum s;
    if (w.tree != nullptr) {
        for (const Ray& ray : rays) {
            const RayHit h = TraverseCountedTree<Count>(*w.tree, tris, ray, w.treeScratch, stats);
            if (h.t >= 0.0f) { ++s.hits; s.primSum += h.prim; s.tSum += static_cast<double>(h.t); }
        }
    } else {
        for (const Ray& ray : rays) {
            const RayHit h = TraverseCountedGrid<Count>(*w.grid, tris, ray, w.gridScratch, stats);
            if (h.t >= 0.0f) { ++s.hits; s.primSum += h.prim; s.tSum += static_cast<double>(h.t); }
        }
    }
    return s;
}

/// The timed sample: `inner` uncounted passes; nanoseconds per ray. `sink` keeps the walk from being removed.
double TimeSample(Walker& w, std::span<const Triangle> tris, std::span<const Ray> rays, std::uint32_t inner,
                  double& sink) {
    const auto t0 = std::chrono::steady_clock::now();
    for (std::uint32_t k = 0; k < inner; ++k) sink += WalkAll<false>(w, tris, rays, nullptr).tSum;
    const auto t1 = std::chrono::steady_clock::now();
    const double ns = std::chrono::duration<double, std::nano>(t1 - t0).count();
    return ns / (static_cast<double>(inner) * static_cast<double>(rays.size()));
}

/// Linear-interpolated quantile of an unsorted sample (q in [0, 1]).
double Quantile(std::vector<double> v, double q) {
    if (v.empty()) return std::numeric_limits<double>::quiet_NaN();
    std::sort(v.begin(), v.end());
    const double pos = q * static_cast<double>(v.size() - 1);
    const std::size_t lo = static_cast<std::size_t>(std::floor(pos));
    const std::size_t hi = std::min(lo + 1, v.size() - 1);
    return v[lo] + (v[hi] - v[lo]) * (pos - static_cast<double>(lo));
}

struct ViewRow {
    std::uint64_t nodeTests = 0, triTests = 0;
    double composite = 0.0;
    HitSum hits;
    bool hitsEqual = false;   ///< the uncounted walk returned the counted walk's hits
    std::uint32_t inner = 1;
    std::vector<double> samples;         ///< ns per ray, one per timed round
    std::vector<std::uint32_t> slots;    ///< position in the round's order, per sample
};

/// Count and time every walker on one view's rays.
void MeasureView(Built& b, std::span<const Triangle> tris, std::span<const Ray> rays, const Args& a,
                 std::uint32_t viewIndex, std::vector<ViewRow>& rows, double& sink) {
    const std::size_t n = b.walkers.size();
    rows.assign(n, ViewRow{});
    for (std::size_t e = 0; e < n; ++e) {
        Walker& w = b.walkers[e];
        ViewRow& r = rows[e];
        TraversalStats stats{};
        r.hits = WalkAll<true>(w, tris, rays, &stats);
        r.nodeTests = stats.boxTests;
        r.triTests = stats.triTests;
        r.composite = CompositeTraversalCost(stats.boxTests, stats.triTests, a.ct, a.ci);
        // The uncounted pass: same hits, and the first estimate of one pass for `inner`.
        const auto t0 = std::chrono::steady_clock::now();
        const HitSum plain = WalkAll<false>(w, tris, rays, nullptr);
        const double passMs = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        r.hitsEqual = plain == r.hits;
        const double want = passMs > 0.0 ? std::ceil(a.minSampleMs / passMs) : 1.0;
        r.inner = static_cast<std::uint32_t>(std::clamp(want, 1.0, 4096.0));
        r.samples.reserve(a.repeats);
        r.slots.reserve(a.repeats);
    }
    // The A/A copy and its reference (same tree, other memory) form one block in every round, its two members in
    // alternating order from round to round: neither copy follows the other more often. Without this, a copy that
    // runs right after its reference finds the walk's nodes cached and reads faster (quick run, dragon_res3/B: 2.4 %).
    const std::uint32_t kBlock = static_cast<std::uint32_t>(n);  // sentinel: the block, in the unit list
    std::uint32_t iAa = kBlock, iRef = kBlock;
    for (std::size_t e = 0; e < n; ++e) {
        if (b.walkers[e].name == kAaName) iAa = static_cast<std::uint32_t>(e);
        if (b.walkers[e].name == a.aaOf) iRef = static_cast<std::uint32_t>(e);
    }
    const bool paired = iAa != kBlock && iRef != kBlock;
    std::vector<std::uint32_t> units;
    for (std::size_t e = 0; e < n; ++e) {
        if (!paired || (e != iAa && e != iRef)) units.push_back(static_cast<std::uint32_t>(e));
    }
    if (paired) units.push_back(kBlock);
    std::mt19937 rng(a.orderSeed ^ (viewIndex * 2654435761u));
    for (std::uint32_t round = 0; round < a.warmup + a.repeats; ++round) {
        std::shuffle(units.begin(), units.end(), rng);
        std::vector<std::uint32_t> order;
        order.reserve(n);
        const bool refFirst = ((round - a.warmup) & 1u) == 0;  // unsigned wrap keeps the parity right in warm-up rounds
        for (const std::uint32_t u : units) {
            if (u != kBlock) {
                order.push_back(u);
            } else if (refFirst) {
                order.push_back(iRef);
                order.push_back(iAa);
            } else {
                order.push_back(iAa);
                order.push_back(iRef);
            }
        }
        for (std::uint32_t slot = 0; slot < n; ++slot) {
            const std::uint32_t e = order[slot];
            const double ns = TimeSample(b.walkers[e], tris, rays, rows[e].inner, sink);
            if (round >= a.warmup) {
                rows[e].samples.push_back(ns);
                rows[e].slots.push_back(slot);
            }
        }
    }
}

struct Pinning {
    bool affinity = false, priorityClass = false, threadPriority = false;
};

// The cores this process may use (its affinity mask; under the run queue, cores 4 and 5 = 0x30). 0 when unknown.
std::uintptr_t AllowedCores() {
    std::uintptr_t proc = 0, sys = 0;
    if (GetProcessAffinityMask(GetCurrentProcess(), &proc, &sys) == 0) return 0;
    return proc;
}

// The core to pin to: `wanted` when the process may use it, else the lowest core it may use (the lowest set bit).
// With no known mask (allowed == 0) it is `wanted`, and the pin itself decides.
std::uint32_t ChooseCore(std::uintptr_t allowed, std::uint32_t wanted) {
    if (allowed == 0 || wanted >= 64 || ((allowed >> wanted) & 1u) != 0) return wanted;
    std::uint32_t c = 0;
    while (((allowed >> c) & 1u) == 0) ++c;
    return c;
}

Pinning PinThread(std::uint32_t core) {
    Pinning p;
    p.affinity = SetThreadAffinityMask(GetCurrentThread(), static_cast<std::uintptr_t>(1) << core) != 0;
    p.priorityClass = SetPriorityClass(GetCurrentProcess(), kHighPriorityClass) != 0;
    p.threadPriority = SetThreadPriority(GetCurrentThread(), kThreadPriorityHighest) != 0;
    return p;
}

std::string JsonEscape(const std::string& s) {
    std::string out;
    for (const char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += c; }
        else if (c == '\n' || c == '\r' || c == '\t') out += ' ';
        else out += c;
    }
    return out;
}

// ---- selfcheck ------------------------------------------------------------------------------

/// A small bumpy sphere: enough triangles for every structure to have real depth.
std::vector<Triangle> SelfcheckMesh() {
    const int stacks = 20, slices = 32;
    const auto at = [&](int i, int j) {
        const float th = 3.14159265f * static_cast<float>(i) / static_cast<float>(stacks);
        const float ph = 2.0f * 3.14159265f * static_cast<float>(j) / static_cast<float>(slices);
        const float r = 1.0f + 0.15f * std::sin(5.0f * th) * std::cos(3.0f * ph);
        return Vector3{ r * std::sin(th) * std::cos(ph), r * std::cos(th), r * std::sin(th) * std::sin(ph) };
    };
    std::vector<Triangle> tris;
    for (int i = 0; i < stacks; ++i) {
        for (int j = 0; j < slices; ++j) {
            const Vector3 p00 = at(i, j), p01 = at(i, j + 1), p10 = at(i + 1, j), p11 = at(i + 1, j + 1);
            if (i > 0) tris.push_back(Triangle{ p00, p01, p11 });
            if (i + 1 < stacks) tris.push_back(Triangle{ p00, p11, p10 });
        }
    }
    return tris;
}

Camera3D SelfcheckCamera(int k) {
    const float az = 1.3f * static_cast<float>(k), el = 0.5f * std::sin(0.9f * static_cast<float>(k));
    const float radius = 2.5f + 1.5f * static_cast<float>(k % 3);
    Camera3D cam{};
    cam.position = Vector3{ radius * std::cos(el) * std::cos(az), radius * std::sin(el), radius * std::cos(el) * std::sin(az) };
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = 0;  // perspective
    return cam;
}

int WriteMeasurement(std::span<const Triangle> meshTris, const std::string& meshPath,
                     const std::vector<Camera3D>& cameras, const std::vector<std::uint32_t>& views,
                     const Args& args);

int SelfCheck(const std::string& outDir) {
    int checks = 0, failed = 0;
    const auto check = [&](bool ok, const std::string& what) {
        ++checks;
        if (!ok) {
            ++failed;
            std::fprintf(stderr, "[x156] selfcheck FAILED: %s\n", what.c_str());
        }
    };

    check(std::fabs(Quantile({ 4.0, 1.0, 3.0, 2.0 }, 0.5) - 2.5) < 1e-12, "median of 1..4 is 2.5");
    check(std::fabs(Quantile({ 5.0 }, 0.95) - 5.0) < 1e-12, "quantile of one sample is the sample");

    const std::vector<Triangle> mesh = SelfcheckMesh();
    Args a;
    a.warmup = 1;
    a.repeats = 4;  // even: the block order (A/A copy after its reference) splits exactly in half
    a.minSampleMs = 0.2;
    a.timeBruteforce = true;  // here the linear scan is the reference every structure must agree with
    auto built = std::make_unique<Built>();
    BuildAll(mesh, a, *built);
    const std::span<const Triangle> tris = built->selector.Triangles();

    const auto find = [&](const std::string& name) -> int {
        for (std::size_t e = 0; e < built->walkers.size(); ++e) {
            if (built->walkers[e].name == name) return static_cast<int>(e);
        }
        return -1;
    };
    const int brute = find("bruteforce"), aa = find(kAaName), ref = find(built->aaReference);
    check(brute >= 0, "the linear scan is built");
    check(find("uniform-grid") >= 0, "the uniform grid is built");
    check(find("lbvh") >= 0, "the LBVH is built and valid");
    check(find("tinybvh") >= 0 && find("bvh-index") >= 0 && find("flatbvh-sah") >= 0, "tinybvh, bvh-index and flatbvh-sah are built");
    check(aa >= 0 && ref >= 0 && built->aaReference == "tinybvh", "the A/A copy is a copy of tinybvh");
    check(built->walkers.size() >= 6, "at least 6 structures are timed");
    if (failed != 0 || brute < 0 || aa < 0 || ref < 0) return 1;
    check(built->walkers[static_cast<std::size_t>(aa)].tree != built->walkers[static_cast<std::size_t>(ref)].tree,
          "the A/A copy has its own memory");

    std::vector<Ray> rays;
    std::vector<ViewRow> rows, again;
    double sink = 0.0;
    std::uint64_t hitRays = 0;
    for (int k = 0; k < 4; ++k) {
        rays.clear();
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(SelfcheckCamera(k), 16, 1.0f, rays, 0);
        check(rays.size() == 256, "16 x 16 rays per view");
        MeasureView(*built, tris, rays, a, static_cast<std::uint32_t>(k), rows, sink);
        MeasureView(*built, tris, rays, a, static_cast<std::uint32_t>(k), again, sink);
        const ViewRow& b = rows[static_cast<std::size_t>(brute)];
        hitRays += b.hits.hits;
        check(b.triTests > 0 && b.triTests % tris.size() == 0 &&
                  b.triTests <= static_cast<std::uint64_t>(rays.size()) * tris.size(),
              "the linear scan tests every triangle for every ray that enters the mesh box");
        for (std::size_t e = 0; e < rows.size(); ++e) {
            const std::string& name = built->walkers[e].name;
            const ViewRow& r = rows[e];
            check(r.hitsEqual, name + ": the uncounted walk returns the counted walk's hits");
            check(r.hits.hits == b.hits.hits, name + ": the same rays hit as with the linear scan");
            check(std::fabs(r.hits.tSum - b.hits.tSum) <= 1e-3 * std::max(1.0, std::fabs(b.hits.tSum)),
                  name + ": the same hit distances as the linear scan");
            check(r.nodeTests > 0 && r.composite > 0.0, name + ": counted operations are positive");
            check(r.nodeTests == again[e].nodeTests && r.triTests == again[e].triTests, name + ": counts repeat exactly");
            check(r.samples.size() == a.repeats && r.slots.size() == a.repeats, name + ": one sample per timed round");
            bool positive = true;
            for (const double ns : r.samples) positive = positive && std::isfinite(ns) && ns > 0.0;
            check(positive, name + ": every timed sample is positive and finite");
            if (static_cast<int>(e) != brute && name != "uniform-grid") {
                check(r.triTests < b.triTests, name + ": fewer triangle tests than the linear scan");
            }
        }
        const ViewRow& ra = rows[static_cast<std::size_t>(aa)];
        const ViewRow& rr = rows[static_cast<std::size_t>(ref)];
        check(ra.nodeTests == rr.nodeTests && ra.triTests == rr.triTests && ra.hits == rr.hits,
              "the A/A copy counts exactly what its reference counts");
    }
    check(hitRays > 0, "some rays hit the mesh");

    // The round order is a permutation and differs between rounds or views (it is shuffled).
    bool sawOtherSlot = false;
    for (const ViewRow& r : rows) {
        for (const std::uint32_t s : r.slots) {
            check(s < rows.size(), "a slot is inside the round");
            if (s != r.slots[0]) sawOtherSlot = true;
        }
    }
    check(sawOtherSlot, "the order changes between rounds");
    {
        // The A/A copy and its reference alternate inside the round's block: the copy follows its reference in half the rounds.
        const ViewRow& ca = rows[static_cast<std::size_t>(aa)];
        const ViewRow& cr = rows[static_cast<std::size_t>(ref)];
        std::size_t after = 0;
        for (std::size_t k = 0; k < ca.slots.size() && k < cr.slots.size(); ++k) {
            if (ca.slots[k] == cr.slots[k] + 1) ++after;
        }
        check(ca.slots.size() == 4 && after * 2 == ca.slots.size(), "the A/A copy follows its reference in half of the rounds");
    }
    // The pin must lie inside the process's allowed cores (the run queue restricts them to cores 4 and 5).
    const std::uintptr_t allowed = AllowedCores();
    check(allowed != 0, "the process affinity mask can be read");
    check(ChooseCore(0x30, 2) == 4 && ChooseCore(0x30, 5) == 5 && ChooseCore(0x30, 0) == 4,
          "a wanted core outside the allowed mask gives the lowest allowed core; an allowed one is kept");
    check(ChooseCore(0x30, 63) == 4 && ChooseCore(0, 2) == 2, "the core choice holds at the edges and with no mask");
    check(PinThread(ChooseCore(allowed, 0)).affinity, "the thread can be pinned to a core the process may use");

    if (failed != 0) {
        std::fprintf(stderr, "[x156] selfcheck: %d of %d checks FAILED\n", failed, checks);
        return 1;
    }
    if (!outDir.empty()) {
        // The measure path end to end on the built-in mesh: the files the flow's scorer reads.
        Args w = a;
        w.outDir = outDir;
        w.rays = 16;
        w.timeBruteforce = false;
        std::vector<Camera3D> cameras;
        std::vector<std::uint32_t> views;
        for (int k = 0; k < 6; ++k) {
            cameras.push_back(SelfcheckCamera(k));
            views.push_back(static_cast<std::uint32_t>(k));
        }
        if (WriteMeasurement(mesh, "selfcheck: built-in bumpy sphere", cameras, views, w) != 0) {
            std::fprintf(stderr, "[x156] selfcheck FAILED: the measure path wrote no files in %s\n", outDir.c_str());
            return 1;
        }
    }
    std::printf("selfcheck: OK (%d checks, %zu structures, %zu triangles; sink %.3g)\n", checks, built->walkers.size(),
                tris.size(), sink);
    return 0;
}

// ---- measure --------------------------------------------------------------------------------

/// Build, count, time and write: the one path of `measure` and of `selfcheck --out`.
int WriteMeasurement(std::span<const Triangle> meshTris, const std::string& meshPath,
                     const std::vector<Camera3D>& cameras, const std::vector<std::uint32_t>& views,
                     const Args& args) {
    // The configured core when the process may use it; else the lowest allowed one (reported, never silent).
    const std::uint32_t core = ChooseCore(AllowedCores(), args.core);
    const Pinning pin = PinThread(core);
    if (core != args.core) {
        std::fprintf(stderr, "[x156] config core %u is not an allowed core of this process; pinned to core %u instead\n",
                     args.core, core);
    }
    auto built = std::make_unique<Built>();
    BuildAll(meshTris, args, *built);
    const std::span<const Triangle> tris = built->selector.Triangles();
    std::fprintf(stderr, "[x156] mesh %s: %zu triangles, %zu of %zu views, %ux%u rays, %zu structures timed, core %u\n",
                 meshPath.c_str(), tris.size(), views.size(), cameras.size(), args.rays, args.rays,
                 built->walkers.size(), core);
    for (const NotTimed& nt : built->notTimed) {
        std::fprintf(stderr, "[x156]   not timed: %-14s %s\n", nt.name.c_str(), nt.reason.c_str());
    }

    std::error_code ec;
    fs::create_directories(args.outDir, ec);
    std::ofstream viewsCsv(fs::path(args.outDir) / "walk_views.csv", std::ios::binary);
    std::ofstream rawCsv(fs::path(args.outDir) / "walk_raw.csv", std::ios::binary);
    viewsCsv << "view,entrant,node_tests,tri_tests,composite,rays,hits,hits_equal,inner,"
                "ns_per_ray_median,ns_per_ray_min,ns_per_ray_p05,ns_per_ray_p95\n";
    rawCsv << "view,entrant,rep,slot,ns_per_ray\n";
    viewsCsv.precision(17);
    rawCsv.precision(9);

    std::vector<Ray> rays;
    std::vector<ViewRow> rows;
    double sink = 0.0;
    std::uint64_t hitMismatch = 0;
    const auto t0 = std::chrono::steady_clock::now();
    for (std::size_t k = 0; k < views.size(); ++k) {
        const std::uint32_t v = views[k];
        rays.clear();
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(cameras[v], args.rays, 1.0f, rays, 0);
        if (rays.empty()) {
            std::fprintf(stderr, "[x156] view %u: no rays generated\n", v);
            return 2;
        }
        MeasureView(*built, tris, rays, args, v, rows, sink);
        for (std::size_t e = 0; e < rows.size(); ++e) {
            const ViewRow& r = rows[e];
            if (!r.hitsEqual) ++hitMismatch;
            viewsCsv << v << ',' << built->walkers[e].name << ',' << r.nodeTests << ',' << r.triTests << ','
                     << r.composite << ',' << rays.size() << ',' << r.hits.hits << ',' << (r.hitsEqual ? 1 : 0) << ','
                     << r.inner << ',' << Quantile(r.samples, 0.5) << ','
                     << *std::min_element(r.samples.begin(), r.samples.end()) << ',' << Quantile(r.samples, 0.05)
                     << ',' << Quantile(r.samples, 0.95) << '\n';
            for (std::size_t s = 0; s < r.samples.size(); ++s) {
                rawCsv << v << ',' << built->walkers[e].name << ',' << s << ',' << r.slots[s] << ',' << r.samples[s] << '\n';
            }
        }
        if ((k + 1) % 50 == 0 || k + 1 == views.size()) {
            const double el = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
            std::fprintf(stderr, "[x156]   %zu / %zu views, %.1f s\n", k + 1, views.size(), el);
        }
    }
    const double measureSeconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    viewsCsv.close();
    rawCsv.close();

    std::ofstream meta(fs::path(args.outDir) / "walk_meta.json", std::ios::binary);
    meta.precision(9);
    meta << "{\n \"tool\": \"nosp_x156_walk_time\",\n \"mesh\": \"" << JsonEscape(meshPath) << "\",\n \"triangles\": "
         << tris.size() << ",\n \"poses\": " << cameras.size() << ",\n \"views\": " << views.size()
         << ",\n \"rays_per_view\": " << args.rays * args.rays << ",\n \"bucket\": " << args.bucket << ",\n \"depth\": "
         << args.depth << ",\n \"bins\": " << args.bins << ",\n \"ct\": " << args.ct << ",\n \"ci\": " << args.ci
         << ",\n \"warmup\": " << args.warmup << ",\n \"repeats\": " << args.repeats << ",\n \"min_sample_ms\": "
         << args.minSampleMs << ",\n \"order_seed\": " << args.orderSeed << ",\n \"core\": " << core
         << ",\n \"config_core\": " << args.core << ",\n \"core_differs\": " << (core != args.core ? "true" : "false")
         << ",\n \"pinned\": " << (pin.affinity ? "true" : "false") << ",\n \"high_priority\": "
         << ((pin.priorityClass && pin.threadPriority) ? "true" : "false")
         << ",\n \"device\": \"CPU, one thread; no GPU and no network\",\n \"timed_walk\": \"TraverseCountedTree<false> "
            "(trees) and TraverseCountedGrid<false> (uniform grid): the common kernel with the counters compiled out\""
         << ",\n \"aa_copy\": \"" << kAaName << "\",\n \"aa_reference\": \"" << JsonEscape(built->aaReference)
         << "\",\n \"hit_mismatch\": " << hitMismatch << ",\n \"build_seconds\": " << built->buildSeconds
         << ",\n \"measure_seconds\": " << measureSeconds << ",\n \"sink\": " << sink << ",\n \"timed\": [";
    for (std::size_t e = 0; e < built->walkers.size(); ++e) {
        const Walker& w = built->walkers[e];
        meta << (e ? ", " : "") << "{\"name\": \"" << w.name << "\", \"kind\": \"" << (w.tree ? "tree" : "grid")
             << "\", \"nodes\": " << w.nodes << "}";
    }
    meta << "],\n \"not_timed\": [";
    for (std::size_t e = 0; e < built->notTimed.size(); ++e) {
        meta << (e ? ", " : "") << "{\"name\": \"" << built->notTimed[e].name << "\", \"reason\": \""
             << JsonEscape(built->notTimed[e].reason) << "\"}";
    }
    meta << "]\n}\n";
    meta.close();
    if (!viewsCsv || !rawCsv || !meta) {
        std::fprintf(stderr, "[x156] cannot write the output files in %s\n", args.outDir.c_str());
        return 2;
    }
    std::fprintf(stderr, "[x156] wrote %s (%zu views, %.1f s, hit mismatches %llu)\n", args.outDir.c_str(), views.size(),
                 measureSeconds, static_cast<unsigned long long>(hitMismatch));
    return 0;
}

int Measure(const Args& args) {
    std::string meshPath = args.meshPath;
    if (meshPath.empty()) {
        meshPath = nosp::render::ResolveBunnyAssetPath();
        if (meshPath.empty()) {
            std::fprintf(stderr, "[x156] canonical mesh not found: %s\n", nosp::render::kBunnyAssetRelativePath);
            return 2;
        }
        std::string sha, shaErr;
        if (!ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
            std::fprintf(stderr, "[x156] refusing an unverified canonical bunny at %s\n", meshPath.c_str());
            return 2;
        }
    }
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::fprintf(stderr, "[x156] mesh has no usable triangles: %s\n", meshPath.c_str());
        return 2;
    }
    std::vector<nosp::camera::OrbitPose> poses;
    std::string poseErr;
    if (!ReadPosesCsv(args.posesPath, poses, poseErr) || poses.empty()) {
        std::fprintf(stderr, "[x156] cannot read poses %s: %s\n", args.posesPath.c_str(), poseErr.c_str());
        return 2;
    }
    std::vector<std::uint32_t> views;
    if (args.viewsFile.empty()) {
        for (std::uint32_t i = 0; i < poses.size(); ++i) views.push_back(i);
    } else {
        std::ifstream in(args.viewsFile);
        std::string line;
        while (std::getline(in, line)) {
            if (line.empty() || line[0] == '#') continue;
            std::uint32_t v = 0;
            if (!ParseU32(line.c_str(), v) || v >= poses.size()) {
                std::fprintf(stderr, "[x156] bad view index '%s' in %s (%zu poses)\n", line.c_str(),
                             args.viewsFile.c_str(), poses.size());
                return 2;
            }
            views.push_back(v);
        }
        if (views.empty()) {
            std::fprintf(stderr, "[x156] no view index in %s\n", args.viewsFile.c_str());
            return 2;
        }
    }

    std::vector<Camera3D> cameras;
    cameras.reserve(poses.size());
    for (const nosp::camera::OrbitPose& p : poses) cameras.push_back(p.camera);
    return WriteMeasurement(mesh.mesh.triangles, meshPath, cameras, views, args);
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        Usage();
        return 1;
    }
    const std::string mode = argv[1];
    if (mode == "selfcheck") {
        const bool withOut = argc == 4 && std::string(argv[2]) == "--out";
        if (argc != 2 && !withOut) {
            Usage();
            return 1;
        }
        return SelfCheck(withOut ? argv[3] : "");
    }
    if (mode != "measure") {
        Usage();
        return 1;
    }
    Args args;
    if (!ParseArgs(argc, argv, args)) {
        Usage();
        return 1;
    }
    return Measure(args);
}
