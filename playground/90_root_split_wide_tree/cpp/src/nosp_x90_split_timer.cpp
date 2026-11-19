// nosp_x90_split_timer - idea 90 (idea 75's per-view root split over tinybvh's 8-wide tree): wall-clock traversal of GIVEN
// views, four arms, each arm its own tree object.
//
//   nosp_x90_split_timer --poses CSV --views FILE --out CSV [--mesh OBJ] --rays M --bucket N --bins N
//                        --ct X --ci X --warmup W --repeats R --order-seed S [--allow-battery]
//   nosp_x90_split_timer --self-check
//
// --views FILE: a header line "view,plane", then one line per view: the pose row number and the picked plane id, 0..152
//   (an index into AxisCandidates: AxisFamily(50), 153 candidates), or -1 for a pick the flow already knows is rejected.
//   Refused (exit 2) on any other line, a row outside the poses, a row named twice, or no rows.
// Arms, in this order:
//   sah       BuildCountedSahTree (bucket, depth 48, bins, Ct, Ci), TraverseCountedTree<false>
//   plain8    tinybvh BVH8_CPU over every triangle, its own TracePass
//   plain8_b  a second, separately built BVH8_CPU over every triangle (the A/A control of plain8)
//   split8    the view's plane. Its triangles are split as idea 80's BuildJoined does (MeshSplitter::ClassifyTriangles,
//             ValidateSplit), one BVH8_CPU per side (a SplitPair). The side holding the camera is traced first and the far
//             side second, with each ray's closest-hit distance carried over, so the far side is pruned by the near hit.
//             A view whose plane is -1 or rejected traces plain8_c instead: a separately built copy of plain8, rejected = 1.
// Near side: h = plane.SignedDistance(camera.position), with the same SplitPlane object ClassifyTriangles uses for that
//   plane, so h >= 0 is the high side and near_high = (h >= 0). A view with plane -1 records near_high = 0.
// The trees depend on the mesh only, so they are built once, before the views: sah, plain8, plain8_b, plain8_c, and one
//   SplitPair per distinct non-rejected plane the views name. Each build is timed: sah, plain8 and plain8_b as the median
//   of three builds, the others once (a SplitPair per side). Each view gets a fresh copy of the sah tree, untimed, as
//   idea 86 does, and the tinybvh rays are converted once per view, outside timing.
// Rays: ViewpointMetricProfiler::GenerateRayGrid of each view's camera, jitter 0 (as idea 86).
// Correctness, outside timing, per view: each arm's closest-hit distance must equal sah's, both misses counting as equal
//   and two hits within 1e-4 relative. The output carries the hit and mismatch counts; the flow stops on any mismatch.
// Timing: one thread, std::chrono::steady_clock. Per view: `warmup` rounds over all arms, then `repeats` timed rounds of
//   ONE pass per arm. The arm order is a shuffle from one std::mt19937 stream (--order-seed), redrawn until no two arms of
//   one tree are adjacent, across rounds too. The four arms have four trees, so the rule only binds across rounds. The
//   statistic per arm is the median of the timed passes (and the minimum). Zero allocation inside the timed passes.
//
// Output CSV (--out): '#' header lines, then view,arm,median_ns,min_ns,hits,mismatches.
// Second file (--out with .csv replaced by _views.csv): view,plane,rejected,near_high,low_triangles,high_triangles.
//   low is the h < 0 side, high the h >= 0 side; the counts are 0 for a rejected view.
// Third file (--out with .csv replaced by _trees.csv): tree,bytes,build_ns, for sah, plain8, plain8_b, plain8_c and
//   plane<id>_low, plane<id>_high for each distinct non-rejected plane.
//
// One thread. Power is read at the start and the end (1 AC, 0 battery, -1 unknown). The caller owns the quiet machine.
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.

#include "PowerStatus.hpp"

#include "x90_tinybvh.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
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
#include <map>
#include <memory>
#include <numeric>
#include <random>
#include <set>
#include <span>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

using namespace nosp::spatial;
using nosp::x90::SplitPair;
using nosp::x90::WideTree;

namespace {

using Clock = std::chrono::steady_clock;

double ElapsedNs(Clock::time_point start) {
    return std::chrono::duration<double, std::nano>(Clock::now() - start).count();
}

double MedianOf(std::vector<double> v) {
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    return (n % 2 == 1) ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

std::vector<std::uint32_t> AllIds(std::size_t n) {
    std::vector<std::uint32_t> ids(n);
    std::iota(ids.begin(), ids.end(), 0u);
    return ids;
}

/// The tinybvh interface takes plain floats (x90_tinybvh.hpp says why): nine per triangle, for the triangles `ids` names.
std::vector<float> TriangleFloats(std::span<const Triangle> tris, std::span<const std::uint32_t> ids) {
    std::vector<float> xyz;
    xyz.reserve(ids.size() * 9);
    for (const std::uint32_t id : ids) {
        const Triangle& t = tris[id];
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

constexpr std::size_t kArmCount = 4;
enum Arm : std::size_t { kSah = 0, kPlain8 = 1, kPlain8B = 2, kSplit8 = 3 };
constexpr const char* kArmNames[kArmCount] = { "sah", "plain8", "plain8_b", "split8" };
// The order keys: each arm has its own tree (split8's tree is the view's pair, or plain8_c for a rejected view).
constexpr int kArmKeys[kArmCount] = { 0, 1, 2, 3 };
constexpr int kNoTree = -1;  // no arm was timed before this round
constexpr int kMaxOrderDraws = 10000;
constexpr int kBuildRepeats = 3;
constexpr float kRelTol = 1.0e-4f;
constexpr std::size_t kPlaneCount = 153;  // AxisFamily(50): 3 * (50 + 1)
constexpr int kMaxPlane = 152;
constexpr std::size_t kSelfCheckPlaneStep = 17;
// idea 80's order rule text: the flow's header check compares it with its own copy.
constexpr const char* kOrderRule =
    "shuffle: one mt19937 stream, redrawn each round until no two arms of one tree are adjacent, across rounds too";

struct Args {
    std::string posesPath;
    std::string viewsPath;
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
                 "usage: nosp_x90_split_timer --poses CSV --views FILE --out CSV [--mesh OBJ] --rays M --bucket N\n"
                 "                            --bins N --ct X --ci X --warmup W --repeats R --order-seed S [--allow-battery]\n"
                 "       nosp_x90_split_timer --self-check\n"
                 "  --views   text file: header 'view,plane', then one 'row,plane' line per view (plane -1..152, or -1)\n"
                 "  --mesh    mesh (default: the canonical bunny, SHA-256 verified)\n"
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
        const bool known = arg == "--poses" || arg == "--views" || arg == "--out" || arg == "--mesh" ||
                           arg == "--rays" || arg == "--bucket" || arg == "--bins" || arg == "--ct" ||
                           arg == "--ci" || arg == "--warmup" || arg == "--repeats" || arg == "--order-seed";
        if (!known) {
            std::fprintf(stderr, "[x90_split] unknown argument: %s\n", arg.c_str());
            return false;
        }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "[x90_split] %s needs a value\n", arg.c_str());
            return false;
        }
        const char* v = argv[++i];
        std::uint32_t u = 0;
        if (arg == "--poses") a.posesPath = v;
        else if (arg == "--views") a.viewsPath = v;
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
    if (a.posesPath.empty() || a.viewsPath.empty() || a.outPath.empty()) return false;
    if (!(haveRays && haveBucket && haveBins && haveCt && haveCi && haveWarmup && haveRepeats && haveSeed)) {
        std::fprintf(stderr, "[x90_split] --rays --bucket --bins --ct --ci --warmup --repeats --order-seed are all required\n");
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

// ---- same hit ----------------------------------------------------------------------------------

/// Same closest hit: both misses (t < 0), or both hits within kRelTol relative. One miss and one hit differ.
bool SameHit(float a, float b) noexcept {
    const bool missA = a < 0.0f, missB = b < 0.0f;
    if (missA || missB) return missA && missB;
    return std::abs(a - b) <= kRelTol * std::max(std::abs(a), std::abs(b));
}

/// The number of rays whose closest hit differs from the reference's.
std::size_t CountDiffering(std::span<const float> got, std::span<const float> ref) {
    std::size_t bad = 0;
    for (std::size_t i = 0; i < got.size(); ++i) bad += SameHit(got[i], ref[i]) ? 0 : 1;
    return bad;
}

// ---- planes ------------------------------------------------------------------------------------

/// AxisFamily(50)'s candidates, as idea 80's AxisCandidates: the plane ids of the views file index this list. Candidate
/// k is axis k / 51 and offset (k % 51) / 50 of the scene bounds, through SplitPlane::AxisAligned.
std::vector<FamilyCandidate> AxisCandidates(std::span<const Triangle> tris) {
    const AxisFamily family(50);
    std::vector<FamilyCandidate> cands(family.CandidateCount());
    Camera3D camera{};  // the axis family reads no camera
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const FamilyContext ctx{ camera, bounds, tris, nullptr, MeshSplitter::kDefaultMinTriangleRatio };
    family.Generate(ctx, cands);
    return cands;
}

/// idea 80's BuildJoined split: \p idx becomes [high | low] by MeshSplitter::ClassifyTriangles (h >= 0 first), and the
/// plane is accepted unless MeshSplitter::ValidateSplit refuses it.
bool ClassifyPlane(const FamilyCandidate& cand, std::span<const Triangle> tris, std::vector<std::uint32_t>& idx,
                   std::uint32_t& highCount) {
    idx = AllIds(tris.size());
    MeshSplitter::ClassifyTriangles(cand.plane, tris, idx, highCount);
    const auto lowCount = static_cast<std::uint32_t>(tris.size()) - highCount;
    return MeshSplitter::ValidateSplit(highCount, lowCount) == SplitReject::None;
}

/// Times one Rebuild of one side of a pair, in nanoseconds.
double TimeRebuild(SplitPair& pair, bool high) {
    const auto start = Clock::now();
    pair.Rebuild(high);
    return ElapsedNs(start);
}

/// Builds one pair over the two sides of an accepted classification, each side's Rebuild timed once. The sides are the
/// sorted ids of the two halves of \p idx, as idea 80's BuildJoined does.
std::unique_ptr<SplitPair> MakePair(std::span<const Triangle> tris, const std::vector<std::uint32_t>& idx,
                                    std::uint32_t highCount, double& lowNs, double& highNs) {
    std::vector<std::uint32_t> highIds(idx.begin(), idx.begin() + highCount);
    std::vector<std::uint32_t> lowIds(idx.begin() + highCount, idx.end());
    std::sort(highIds.begin(), highIds.end());
    std::sort(lowIds.begin(), lowIds.end());
    const std::vector<float> lowXyz = TriangleFloats(tris, lowIds);
    const std::vector<float> highXyz = TriangleFloats(tris, highIds);
    auto pair = std::make_unique<SplitPair>();
    pair->SetVertices(lowXyz, highXyz);  // copied, untimed
    lowNs = TimeRebuild(*pair, false);
    highNs = TimeRebuild(*pair, true);
    return pair;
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

void CheckCounted(const CountedTree& t, std::span<const Triangle> tris, const char* what) {
    std::string why;
    if (!ValidateCountedTree(t, tris.size(), &why)) throw std::runtime_error(std::string(what) + ": " + why);
}

/// Every arm's tree and scratch. Built once: the trees depend on the mesh, not on the view.
struct Arms {
    CountedTree sah;
    CountedScratch sahScratch;
    WideTree plain8;
    WideTree plain8B;
    WideTree plain8C;  // the copy that rejected views trace as split8
};

/// One plane the views name: its classification and, when it is accepted, its pair. Built once per mesh.
struct PlaneSplit {
    FamilyCandidate cand{};
    bool rejected = true;
    std::uint32_t highCount = 0;      // triangles on the h >= 0 (high) side
    std::unique_ptr<SplitPair> pair;  // built for the accepted planes only
    double lowNs = 0.0;
    double highNs = 0.0;
    std::size_t lowBytes = 0;
    std::size_t highBytes = 0;
};

/// One view as the timed loop uses it.
struct ViewPlan {
    std::uint32_t view = 0;
    int plane = -1;
    bool rejected = true;
    bool nearHigh = false;
    std::size_t lowTriangles = 0;
    std::size_t highTriangles = 0;
    SplitPair* pair = nullptr;  // the plane's pair; null when split8 traces plain8_c
};

struct TreeRow {
    std::string name;
    std::size_t bytes = 0;
    double buildNs = 0.0;
};

/// Rebuilds \p t \p count times over its stored vertices. Returns the median build time; the tree left behind is the last.
double TimedRebuilds(WideTree& t, int count) {
    std::vector<double> samples;
    for (int b = 0; b < count; ++b) {
        const auto start = Clock::now();
        t.Rebuild();
        samples.push_back(ElapsedNs(start));
    }
    return MedianOf(samples);
}

/// Builds every tree, times its builds, and builds one pair per accepted plane in \p splits. Throws on a failed build.
/// Returns the tree rows of the trees csv.
std::vector<TreeRow> BuildAll(Arms& a, std::map<int, PlaneSplit>& splits, std::span<const Triangle> tris,
                              std::span<const BoundingBox> boxes, const Args& args) {
    std::vector<TreeRow> rows;
    std::vector<double> samples;
    for (int b = 0; b < kBuildRepeats; ++b) {
        const auto start = Clock::now();
        const ExportResult r = BuildCountedSahTree(MakeInputs(tris, boxes, args), a.sah);
        samples.push_back(ElapsedNs(start));
        if (!r.ok()) throw std::runtime_error("BuildCountedSahTree: " + r.reason);
    }
    CheckCounted(a.sah, tris, "sah");
    rows.push_back(TreeRow{ "sah", TreeBytes(a.sah), MedianOf(samples) });

    const std::vector<float> all = TriangleFloats(tris, AllIds(tris.size()));
    a.plain8.SetVertices(all);
    a.plain8B.SetVertices(all);
    a.plain8C.SetVertices(all);
    const double ns8 = TimedRebuilds(a.plain8, kBuildRepeats);
    rows.push_back(TreeRow{ "plain8", a.plain8.Bytes(), ns8 });
    const double ns8b = TimedRebuilds(a.plain8B, kBuildRepeats);
    rows.push_back(TreeRow{ "plain8_b", a.plain8B.Bytes(), ns8b });
    const double ns8c = TimedRebuilds(a.plain8C, 1);
    rows.push_back(TreeRow{ "plain8_c", a.plain8C.Bytes(), ns8c });

    for (auto& entry : splits) {
        PlaneSplit& s = entry.second;
        std::vector<std::uint32_t> idx;
        s.rejected = !ClassifyPlane(s.cand, tris, idx, s.highCount);
        if (s.rejected) continue;
        s.pair = MakePair(tris, idx, s.highCount, s.lowNs, s.highNs);
        s.lowBytes = s.pair->SideBytes(false);
        s.highBytes = s.pair->SideBytes(true);
    }
    for (const auto& entry : splits) {
        const PlaneSplit& s = entry.second;
        if (s.rejected) continue;
        const std::string id = std::to_string(entry.first);
        rows.push_back(TreeRow{ "plane" + id + "_low", s.lowBytes, s.lowNs });
        rows.push_back(TreeRow{ "plane" + id + "_high", s.highBytes, s.highNs });
    }
    return rows;
}

// ---- traversal ---------------------------------------------------------------------------------

/// Untimed: the sah closest-hit distances over \p rays (-1 for a miss).
void TraceSah(Arms& a, std::span<const Triangle> tris, std::span<const Ray> rays, std::span<float> out) {
    for (std::size_t i = 0; i < rays.size(); ++i) out[i] = TraverseCountedTree<false>(a.sah, tris, rays[i], a.sahScratch).t;
}

/// The timed pass of one arm over the view's rays. Returns the sum of the distances, which keeps it observable.
float Pass(std::size_t arm, Arms& a, const ViewPlan& plan, std::span<const Triangle> tris, std::span<const Ray> rays) {
    float sink = 0.0f;
    switch (arm) {
        case kSah:
            for (const Ray& ray : rays) sink += TraverseCountedTree<false>(a.sah, tris, ray, a.sahScratch).t;
            break;
        case kPlain8:
            sink += a.plain8.TracePass();
            break;
        case kPlain8B:
            sink += a.plain8B.TracePass();
            break;
        default:
            sink += (plan.pair != nullptr) ? plan.pair->TracePass(plan.nearHigh) : a.plain8C.TracePass();
            break;
    }
    return sink;
}

/// The untimed closest-hit distances of one arm over the view's rays (-1 for a miss).
void TraceArm(std::size_t arm, Arms& a, const ViewPlan& plan, std::span<const Triangle> tris, std::span<const Ray> rays,
              std::span<float> out) {
    switch (arm) {
        case kSah:
            TraceSah(a, tris, rays, out);
            break;
        case kPlain8:
            a.plain8.TraceTo(out);
            break;
        case kPlain8B:
            a.plain8B.TraceTo(out);
            break;
        default:
            if (plan.pair != nullptr) plan.pair->TraceTo(plan.nearHigh, out);
            else a.plain8C.TraceTo(out);
            break;
    }
}

// ---- view rows ---------------------------------------------------------------------------------

struct ViewRow {
    std::uint32_t view = 0;
    int plane = -1;
};

/// A plane id from the views file: -1, or 0..kMaxPlane.
bool ParsePlane(const std::string& s, int& out) {
    if (s.empty()) return false;
    char* end = nullptr;
    const long v = std::strtol(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v < -1 || v > kMaxPlane) return false;
    out = static_cast<int>(v);
    return true;
}

/// The views to time, in file order. Refused unless the first line is "view,plane", every other line is "row,plane" with
/// a row inside the poses (no row repeats) and a plane of -1 or 0..152, and there is at least one row.
bool ReadViews(const std::string& path, std::size_t poseCount, std::vector<ViewRow>& rows, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    std::set<std::uint32_t> seen;
    bool header = false;
    for (std::string line; std::getline(in, line);) {
        while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
        if (line.empty()) continue;
        if (!header) {
            if (line != "view,plane") {
                err = path + ": the header must be view,plane";
                return false;
            }
            header = true;
            continue;
        }
        const std::size_t comma = line.find(',');
        if (comma == std::string::npos || line.find(',', comma + 1) != std::string::npos) {
            err = path + ": not two fields: " + line;
            return false;
        }
        const std::string rowText = line.substr(0, comma);
        const std::string planeText = line.substr(comma + 1);
        std::uint32_t v = 0;
        int plane = -1;
        if (!ParseU32(rowText.c_str(), v)) {
            err = path + ": not a row number: " + line;
            return false;
        }
        if (!ParsePlane(planeText, plane)) {
            err = path + ": not a plane id (-1..152): " + line;
            return false;
        }
        if (v >= poseCount) {
            err = path + ": row " + rowText + " but there are " + std::to_string(poseCount) + " poses";
            return false;
        }
        if (!seen.insert(v).second) {
            err = path + ": row " + rowText + " appears twice";
            return false;
        }
        rows.push_back(ViewRow{ v, plane });
    }
    if (!header) {
        err = path + ": no header (expected view,plane)";
        return false;
    }
    if (rows.empty()) {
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
        std::fprintf(stderr, "[x90_split] self-check FAILED: %s\n", what);
    };

    // The order rule over the four arms: every round is a permutation, and no two arms of one tree are back to back.
    {
        std::mt19937 orderRng(20261110u);
        const std::vector<int> keys(kArmKeys, kArmKeys + kArmCount);
        constexpr int kRounds = 20000;
        int previous = kNoTree;
        for (int r = 0; r < kRounds; ++r) {
            const std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
            const std::set<std::size_t> arms(order.begin(), order.end());
            expect(arms.size() == kArmCount, "a round does not time every arm exactly once");
            for (const std::size_t arm : order) {
                expect(kArmKeys[arm] != previous, "two arms of one tree were timed back to back");
                previous = kArmKeys[arm];
            }
        }
    }

    // Every tree agrees with sah on every ray, for three cameras, as idea 86's self-check does.
    const std::vector<Triangle> tris = BuiltinMesh();
    std::vector<BoundingBox> boxes;
    ComputeTriangleBounds(tris, boxes);
    const std::vector<FamilyCandidate> cands = AxisCandidates(tris);
    expect(cands.size() == kPlaneCount, "AxisFamily(50) does not give 153 candidates");
    std::map<int, PlaneSplit> splits;
    for (std::size_t p = 0; p < cands.size(); p += kSelfCheckPlaneStep) splits[static_cast<int>(p)].cand = cands[p];
    Arms arms;
    try {
        (void)BuildAll(arms, splits, tris, boxes, args);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[x90_split] self-check: %s\n", e.what());
        return 2;
    }
    ReserveChecked(arms.sahScratch, arms.sah);
    std::size_t accepted = 0;
    for (const auto& entry : splits) accepted += entry.second.rejected ? 0 : 1;
    expect(accepted > 0, "no sampled plane was accepted by the splitter");

    const BoundingBox sb = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const Vector3 centre{ 0.5f * (sb.min.x + sb.max.x), 0.5f * (sb.min.y + sb.max.y), 0.5f * (sb.min.z + sb.max.z) };
    const float radius = 0.5f * std::max({ sb.max.x - sb.min.x, sb.max.y - sb.min.y, sb.max.z - sb.min.z });
    const Vector3 dirs[3] = { { 1.0f, 0.3f, 0.2f }, { -0.4f, 1.0f, 0.5f }, { 0.2f, -0.6f, -1.0f } };
    std::vector<std::vector<Ray>> camRays;
    for (const Vector3& d : dirs) {
        const float len = std::sqrt(d.x * d.x + d.y * d.y + d.z * d.z);
        Camera3D cam{};
        cam.position = Vector3{ centre.x + 3.0f * radius * d.x / len, centre.y + 3.0f * radius * d.y / len,
                                centre.z + 3.0f * radius * d.z / len };
        cam.target = centre;
        cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;
        cam.projection = 0;
        std::vector<Ray> grid;  // GenerateRayGrid clears its output
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(cam, 32, 1.0f, grid, 0);
        camRays.push_back(std::move(grid));
    }

    std::vector<float> rayFloats, ref, got;
    for (std::size_t c = 0; c < camRays.size(); ++c) {
        const std::vector<Ray>& rays = camRays[c];
        RayFloats(rays, rayFloats);
        arms.plain8.PrepareRays(rayFloats);
        arms.plain8B.PrepareRays(rayFloats);
        arms.plain8C.PrepareRays(rayFloats);
        ref.assign(rays.size(), 0.0f);
        got.assign(rays.size(), 0.0f);
        TraceSah(arms, tris, rays, ref);
        std::size_t hits = 0;
        for (const float t : ref) hits += (t >= 0.0f) ? 1 : 0;
        expect(hits > 0, "no ray hit the mesh");

        const auto report = [&](const std::string& what, std::size_t bad) {
            std::fprintf(stderr, "[x90_split] self-check: camera %zu, %s: %zu of %zu rays differ from sah\n", c,
                         what.c_str(), bad, rays.size());
            expect(bad <= 1, "an arm's closest hits differ from sah's on more than one ray of a camera");
        };
        const struct { const char* name; WideTree* tree; } wide[] = {
            { "plain8", &arms.plain8 }, { "plain8_b", &arms.plain8B }, { "plain8_c", &arms.plain8C } };
        for (const auto& w : wide) {
            w.tree->TraceTo(got);
            report(w.name, CountDiffering(got, ref));
        }
        for (auto& entry : splits) {
            PlaneSplit& s = entry.second;
            if (s.rejected) continue;
            s.pair->PrepareRays(rayFloats);
            for (const bool highFirst : { true, false }) {
                s.pair->TraceTo(highFirst, got);
                report("split8 plane " + std::to_string(entry.first) + (highFirst ? " high first" : " low first"),
                       CountDiffering(got, ref));
            }
        }
    }

    std::fprintf(stderr, "[x90_split] self-check: %zu cameras, %zu planes (%zu accepted), %d failure(s)\n", camRays.size(),
                 splits.size(), accepted, failures);
    if (failures != 0) return 2;
    std::fprintf(stderr, "[x90_split] self-check OK\n");
    return 0;
}

// ---- output ------------------------------------------------------------------------------------

bool WriteAll(const std::string& path, const std::string& text) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) return false;
    const bool wrote = std::fwrite(text.data(), 1, text.size(), f) == text.size();
    return std::fclose(f) == 0 && wrote;
}

/// The side file of --out: the out path with its .csv replaced by \p suffix (for example "_views.csv").
std::string SidePath(const std::string& out, const std::string& suffix) {
    const std::string tail = ".csv";
    if (out.size() > tail.size() && out.compare(out.size() - tail.size(), tail.size(), tail) == 0) {
        return out.substr(0, out.size() - tail.size()) + suffix;
    }
    return out + suffix;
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
                std::fprintf(stderr, "[x90_split] canonical mesh not found: %s\n", nosp::render::kBunnyAssetRelativePath);
                return 2;
            }
            std::string sha;
            std::string shaErr;
            if (!ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
                std::fprintf(stderr, "[x90_split] refusing an unverified canonical bunny at %s\n", meshPath.c_str());
                return 2;
            }
        }
        const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
        if (!mesh.ok || mesh.mesh.Empty()) {
            std::fprintf(stderr, "[x90_split] mesh has no usable triangles: %s\n", meshPath.c_str());
            return 2;
        }
        const std::span<const Triangle> tris{ mesh.mesh.triangles };

        std::vector<nosp::camera::OrbitPose> poses;
        std::string err;
        if (!ReadPosesCsv(args.posesPath, poses, err) || poses.empty()) {
            std::fprintf(stderr, "[x90_split] cannot read poses %s: %s\n", args.posesPath.c_str(), err.c_str());
            return 2;
        }
        std::vector<ViewRow> viewRows;
        if (!ReadViews(args.viewsPath, poses.size(), viewRows, err)) {
            std::fprintf(stderr, "[x90_split] %s\n", err.c_str());
            return 2;
        }

        const int powerStart = nosp::tools::AcLineStatus();
        if (powerStart != 1 && !args.allowBattery) {
            std::fprintf(stderr, "[x90_split] power: %s -- refusing to time (about 3x throttling); plug in or pass "
                                 "--allow-battery\n", powerStart == 0 ? "on battery" : "unknown");
            return 3;
        }

        std::vector<BoundingBox> boxes;
        ComputeTriangleBounds(tris, boxes);
        const std::vector<FamilyCandidate> cands = AxisCandidates(tris);
        if (cands.size() != kPlaneCount) {
            std::fprintf(stderr, "[x90_split] AxisFamily(50) gave %zu candidates, not 153\n", cands.size());
            return 2;
        }
        std::map<int, PlaneSplit> splits;
        for (const ViewRow& vr : viewRows) {
            if (vr.plane >= 0) splits[vr.plane].cand = cands[static_cast<std::size_t>(vr.plane)];
        }
        Arms arms;
        const std::vector<TreeRow> trees = BuildAll(arms, splits, tris, boxes, args);
        ReserveChecked(arms.sahScratch, arms.sah);

        // The view plans: the plane's near side from the camera, and the pair split8 traces (null for plain8_c).
        std::vector<ViewPlan> plans;
        plans.reserve(viewRows.size());
        for (const ViewRow& vr : viewRows) {
            ViewPlan p;
            p.view = vr.view;
            p.plane = vr.plane;
            if (vr.plane >= 0) {
                PlaneSplit& s = splits.at(vr.plane);
                const Camera3D& cam = poses[vr.view].camera;
                p.nearHigh = s.cand.plane.SignedDistance(cam.position) >= 0.0f;
                p.rejected = s.rejected;
                if (!s.rejected) {
                    p.lowTriangles = tris.size() - s.highCount;
                    p.highTriangles = s.highCount;
                    p.pair = s.pair.get();
                }
            }
            plans.push_back(p);
        }

        std::size_t distinct = 0;
        for (const auto& entry : splits) distinct += entry.second.rejected ? 0 : 1;
        std::fprintf(stderr, "[x90_split] %zu triangles, %zu views, %zu planes (%zu accepted), %u rays per side, warmup %u, "
                             "repeats %u, bucket %zu\n", tris.size(), plans.size(), splits.size(), distinct, args.rays,
                     args.warmup, args.repeats, args.bucket);

        std::vector<TimedRow> rows;
        rows.reserve(plans.size() * kArmCount);
        std::vector<Ray> rayGrid;
        std::vector<float> ref, got, rayFloats;
        std::mt19937 orderRng(args.orderSeed);
        std::mt19937 rebuildRng(args.orderSeed ^ 0x9E3779B9u);  // the per-view rebuild order, apart from the arm order
        // The SAH build is kept untraced; each view gets a fresh copy of it, with its own scratch (idea 86's rule).
        const CountedTree sahSource = arms.sah;
        std::size_t adjacentSameTree = 0;
        float sink = 0.0f;  // keeps the timed traversal observable
        const auto t0 = Clock::now();
        for (std::size_t v = 0; v < plans.size(); ++v) {
            const ViewPlan& plan = plans[v];
            const std::uint32_t view = plan.view;
            arms.sah = sahSource;
            ReserveChecked(arms.sahScratch, arms.sah);
            rayGrid.clear();
            nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(poses[view].camera, args.rays, 1.0f, rayGrid, 0);
            if (rayGrid.empty()) {
                std::fprintf(stderr, "[x90_split] view %u: the ray generator returned no rays\n", view);
                return 2;
            }
            // Fresh tree copies per view (the gate's rule; the first full run's A/A control read up to 2.7 % apart on two
            // trees built once per mesh): every BVH8 this view traces is rebuilt over its stored vertices, untimed, in an
            // order shuffled from its own stream, so no arm keeps a lucky or unlucky placement across views.
            {
                std::vector<std::size_t> rebuild{ 0, 1, 2, 3 };  // plain8, plain8_b, then plain8_c or the pair's two sides
                ShuffleIndices(rebuildRng, rebuild);
                for (const std::size_t r : rebuild) {
                    if (r == 0) arms.plain8.Rebuild();
                    else if (r == 1) arms.plain8B.Rebuild();
                    else if (plan.pair == nullptr) { if (r == 2) arms.plain8C.Rebuild(); }
                    else plan.pair->Rebuild(r == 3);
                }
            }
            // Outside timing: the tinybvh rays, the reference hits and each arm's correctness count.
            RayFloats(rayGrid, rayFloats);
            arms.plain8.PrepareRays(rayFloats);
            arms.plain8B.PrepareRays(rayFloats);
            arms.plain8C.PrepareRays(rayFloats);
            if (plan.pair != nullptr) plan.pair->PrepareRays(rayFloats);
            ref.assign(rayGrid.size(), 0.0f);
            got.assign(rayGrid.size(), 0.0f);
            TraceSah(arms, tris, rayGrid, ref);
            std::size_t refHits = 0;
            for (const float t : ref) refHits += (t >= 0.0f) ? 1 : 0;
            std::vector<TimedRow> viewRowsOut(kArmCount);
            for (std::size_t arm = 0; arm < kArmCount; ++arm) {
                viewRowsOut[arm].view = view;
                viewRowsOut[arm].arm = arm;
            }
            viewRowsOut[kSah].hits = refHits;
            for (std::size_t arm = kPlain8; arm < kArmCount; ++arm) {
                TraceArm(arm, arms, plan, tris, rayGrid, got);
                std::size_t hits = 0;
                for (const float t : got) hits += (t >= 0.0f) ? 1 : 0;
                viewRowsOut[arm].hits = hits;
                viewRowsOut[arm].mismatches = CountDiffering(got, ref);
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
                    sink += Pass(arm, arms, plan, tris, rayGrid);
                }
            }
            for (std::uint32_t r = 0; r < args.repeats; ++r) {
                for (const std::size_t arm : drawRound()) {
                    notePass(arm);
                    const auto start = Clock::now();
                    sink += Pass(arm, arms, plan, tris, rayGrid);
                    times[arm][r] = ElapsedNs(start);
                }
            }
            for (std::size_t arm = 0; arm < kArmCount; ++arm) {
                viewRowsOut[arm].medianNs = MedianOf(times[arm]);
                viewRowsOut[arm].minNs = *std::min_element(times[arm].begin(), times[arm].end());
                rows.push_back(viewRowsOut[arm]);
            }
            if ((v + 1) % 10 == 0 || v + 1 == plans.size()) {
                std::fprintf(stderr, "[x90_split] views done %zu / %zu\n", v + 1, plans.size());
            }
        }
        const double seconds = std::chrono::duration<double>(Clock::now() - t0).count();
        const int powerEnd = nosp::tools::AcLineStatus();
        if (sink == 12345.678f) std::printf("%f\n", static_cast<double>(sink));
        if (powerEnd != 1 && !args.allowBattery) {
            std::fprintf(stderr, "[x90_split] power: %s at the end of the run -- the timings are void; not written\n",
                         powerEnd == 0 ? "on battery" : "unknown");
            return 3;
        }

        std::ostringstream os;
        char buf[400];
        os << "# nosp_x90_split_timer v1\n"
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
        std::ostringstream vs;
        vs << "view,plane,rejected,near_high,low_triangles,high_triangles\n";
        for (const ViewPlan& p : plans) {
            vs << p.view << ',' << p.plane << ',' << (p.rejected ? 1 : 0) << ',' << (p.nearHigh ? 1 : 0) << ','
               << p.lowTriangles << ',' << p.highTriangles << '\n';
        }
        std::ostringstream ts;
        ts << "tree,bytes,build_ns\n";
        for (const TreeRow& t : trees) {
            std::snprintf(buf, sizeof(buf), "%s,%zu,%.1f\n", t.name.c_str(), t.bytes, t.buildNs);
            ts << buf;
        }
        const std::string viewsOut = SidePath(args.outPath, "_views.csv");
        const std::string treesOut = SidePath(args.outPath, "_trees.csv");
        if (!WriteAll(args.outPath, os.str()) || !WriteAll(viewsOut, vs.str()) || !WriteAll(treesOut, ts.str())) {
            std::fprintf(stderr, "[x90_split] cannot write %s, %s or %s\n", args.outPath.c_str(), viewsOut.c_str(),
                         treesOut.c_str());
            return 1;
        }
        std::printf("nosp_x90_split_timer: %zu rows over %zu views, %.1f s, power %d -> %d -> %s\n", rows.size(), plans.size(),
                    seconds, powerStart, powerEnd, args.outPath.c_str());
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[x90_split] FAILED: %s\n", e.what());
        return 2;
    }
}
