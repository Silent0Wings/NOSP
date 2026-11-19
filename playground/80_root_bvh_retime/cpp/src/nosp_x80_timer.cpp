// nosp_x80_timer - idea 80 (time idea 75's root split again, with a clean A/A control): wall-clock traversal of GIVEN (view, tree)
// rows, with one uncounted kernel for every arm.
//
//   nosp_x80_timer --poses CSV --arms CSV --out CSV [--mesh OBJ] --rays M --bucket N --bins N --ct X --ci X
//                  --warmup W --repeats R --order-seed S [--allow-battery]
//   nosp_x80_timer --self-check [--bucket N] [--bins N]
//
// --arms CSV: header "view,arm,tree", then one line per (view, arm); the lines of a view are consecutive. `tree` is
//   -2  the default SAH tree (BuildCountedSahTree: bucket, depth 48, bins, Ct, Ci)
//   -1  plain bvh-index (BuildCountedBvhIndex over every triangle, bucket)
//   0..152  idea 75's joined tree for that AxisFamily plane (two bvh-index subtrees under a root on the plane's axis)
// Every arm traces a fresh deep copy with its own scratch, made per view in a shuffled order, so no arm keeps the
// builder's allocation. The two copies of the default SAH tree are the A/A control. An arm whose plane is rejected
// traces its own copy of plain bvh-index. The header's adjacent_same_tree counts every pass that followed the same
// tree, warm-up included, from the arms' source trees and independently of the order rule; it must be 0.
// A plane the splitter rejects is traced as plain bvh-index and the row carries rejected = 1.
//
// Trees are built once, outside every timed loop: lazily at the first view that needs them and released after the
// last, so a mesh with 262k triangles never holds more than the trees of the views in flight.
//
// Timing: TraverseCountedTree<false> over the view's whole ray grid, one thread, std::chrono::steady_clock.
// Per view: `warmup` rounds over all arms, then `repeats` timed rounds of ONE pass per arm. The arm order is a shuffle
// from one std::mt19937 stream (--order-seed), redrawn before each round until no two arms of one tree are adjacent,
// across rounds too. The statistic per arm is the median of the timed passes.
// The counted pass (TraverseCountedTree<true>, CompositeTraversalCost) is made per arm per view, outside timing,
// and its composite is written for the flow's parity check against the recorded costs.
//
// Output (CSV): view,arm,tree,median_ns,min_ns,composite,rejected, headed by `#` lines (settings, power, order rule).
// Second file (out path with `.csv` replaced by `_trees.csv`): tree,status,nodes,prims,bytes,build_ns,used for the
// default SAH tree, plain bvh-index and all 153 planes. build_ns is the median of 3 builds for the default SAH, the
// plain tree and a sample of 5 planes (the non-rejected planes at positions i * (m - 1) / 4, i = 0..4, m being the
// number of non-rejected planes); it is empty elsewhere, because it was not measured.
//
// One thread. Power is read at the start and the end (1 AC, 0 battery, -1 unknown). The caller owns the quiet machine.
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.

#include "PowerStatus.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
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
#include <vector>

using namespace nosp::spatial;

namespace {

constexpr std::size_t kPlaneCount = 153;  // AxisFamily(50): 3 * (50 + 1)
constexpr int kSahTree = -2;
constexpr int kPlainTree = -1;
constexpr int kNoTree = -3;  // no arm was timed before this round
constexpr int kMaxOrderDraws = 10000;
constexpr std::size_t kSampledPlanes = 5;
constexpr int kBuildRepeats = 3;

struct Args {
    std::string posesPath;
    std::string armsPath;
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
                 "usage: nosp_x80_timer --poses CSV --arms CSV --out CSV [--mesh OBJ] --rays M --bucket N --bins N\n"
                 "                      --ct X --ci X --warmup W --repeats R --order-seed S [--allow-battery]\n"
                 "       nosp_x80_timer --self-check [--bucket N] [--bins N]\n"
                 "  --arms   header 'view,arm,tree'; tree -2 default SAH, -1 plain bvh-index, 0..152 joined plane;\n"
                 "           a view's lines consecutive\n"
                 "  --mesh   mesh (default: the canonical bunny, SHA-256 verified)\n"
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
        const bool known = arg == "--poses" || arg == "--arms" || arg == "--out" || arg == "--mesh" ||
                           arg == "--rays" || arg == "--bucket" || arg == "--bins" || arg == "--ct" ||
                           arg == "--ci" || arg == "--warmup" || arg == "--repeats" || arg == "--order-seed";
        if (!known) {
            std::fprintf(stderr, "[x80_timer] unknown argument: %s\n", arg.c_str());
            return false;
        }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "[x80_timer] %s needs a value\n", arg.c_str());
            return false;
        }
        const char* v = argv[++i];
        std::uint32_t u = 0;
        if (arg == "--poses") a.posesPath = v;
        else if (arg == "--arms") a.armsPath = v;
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
    if (a.posesPath.empty() || a.armsPath.empty() || a.outPath.empty()) return false;
    if (!(haveRays && haveBucket && haveBins && haveCt && haveCi && haveWarmup && haveRepeats && haveSeed)) {
        std::fprintf(stderr, "[x80_timer] --rays --bucket --bins --ct --ci --warmup --repeats --order-seed are all required\n");
        return false;
    }
    return true;
}

// ---- the arm order -----------------------------------------------------------------------------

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

// ---- local copy of the near-first hint --------------------------------------------------------

// nosp_core.lib predates the inline AssignNearFirstHints, so calling the header's copy would clash at link time
// (LNK2005); this body must stay identical to StructureExporters.hpp's. BuildCountedBvhIndex already applies it to
// each subtree, so the join never calls it: applying it to the joined root would replace the plane's axis. It is
// used only by --self-check, to show that the subtrees' hints are already in place.
void ApplyNearFirstHints(CountedTree& tree) noexcept {
    const auto centre = [](const BoundingBox& b, std::uint8_t axis) {
        return axis == 0 ? b.min.x + b.max.x : axis == 1 ? b.min.y + b.max.y : b.min.z + b.max.z;
    };
    for (CountedNode& node : tree.nodes) {
        if (node.childCount != 2) continue;
        CountedNode& a = tree.nodes[node.firstChild];
        CountedNode& b = tree.nodes[node.firstChild + 1];
        const float d[3] = { std::fabs(centre(a.box, 0) - centre(b.box, 0)),
                             std::fabs(centre(a.box, 1) - centre(b.box, 1)),
                             std::fabs(centre(a.box, 2) - centre(b.box, 2)) };
        node.axis = (d[0] >= d[1] && d[0] >= d[2]) ? 0 : (d[1] >= d[2] ? 1 : 2);
        if (centre(a.box, node.axis) > centre(b.box, node.axis)) std::swap(a, b);
    }
}

// ---- the join, a copy of idea 75's (C++ cannot be imported) ----------------------------------

BoundingBox UnionBox(const BoundingBox& a, const BoundingBox& b) noexcept {
    BoundingBox o = a;
    o.min.x = std::min(a.min.x, b.min.x);
    o.min.y = std::min(a.min.y, b.min.y);
    o.min.z = std::min(a.min.z, b.min.z);
    o.max.x = std::max(a.max.x, b.max.x);
    o.max.y = std::max(a.max.y, b.max.y);
    o.max.z = std::max(a.max.z, b.max.z);
    return o;
}

/// Join \p low (first child) and \p high (second child) under a new root whose axis is \p axis. \p lowIds and
/// \p highIds map each subtree's local primitive ids to global ones. False with \p why when a subtree is empty.
bool JoinSubtrees(const CountedTree& low, std::span<const std::uint32_t> lowIds, const CountedTree& high,
                  std::span<const std::uint32_t> highIds, int axis, CountedTree& out, std::string& why) {
    if (low.nodes.empty() || high.nodes.empty()) {
        why = "a subtree is empty";
        return false;
    }
    const std::size_t na = low.nodes.size();
    const std::size_t nb = high.nodes.size();
    const std::uint32_t offA = 2;                                  // A node j >= 1 -> j + 2
    const std::uint32_t offB = static_cast<std::uint32_t>(na) + 1; // B node j >= 1 -> |A| + 1 + j
    const std::uint32_t primShiftB = static_cast<std::uint32_t>(low.primIndices.size());

    out.nodes.assign(1 + na + nb, CountedNode{});
    out.primIndices.clear();
    out.primIndices.reserve(low.primIndices.size() + high.primIndices.size());
    for (const std::uint32_t p : low.primIndices) {
        if (p >= lowIds.size()) { why = "low subtree primitive id out of range"; return false; }
        out.primIndices.push_back(lowIds[p]);
    }
    for (const std::uint32_t p : high.primIndices) {
        if (p >= highIds.size()) { why = "high subtree primitive id out of range"; return false; }
        out.primIndices.push_back(highIds[p]);
    }

    const auto place = [&](const CountedTree& sub, std::uint32_t slotOfRoot, std::uint32_t offset,
                           std::uint32_t primShift) {
        for (std::size_t j = 0; j < sub.nodes.size(); ++j) {
            CountedNode n = sub.nodes[j];
            if (n.childCount > 0) n.firstChild += offset;
            else n.firstPrim += primShift;
            const std::size_t slot = (j == 0) ? slotOfRoot : j + offset;
            out.nodes[slot] = n;
        }
    };
    place(low, 1u, offA, 0u);
    place(high, 2u, offB, primShiftB);

    CountedNode& root = out.nodes[0];
    root.box = UnionBox(out.nodes[1].box, out.nodes[2].box);
    root.firstChild = 1;
    root.childCount = 2;
    root.axis = static_cast<std::uint8_t>(axis);
    out.maxChildren = 2;
    out.maxDepth = 1u + std::max(low.maxDepth, high.maxDepth);
    return true;
}

struct Context {
    std::span<const Triangle> tris;
    std::span<const BoundingBox> boxes;
    const Args* args = nullptr;
    const std::vector<FamilyCandidate>* cands = nullptr;
};

enum class BuildResult { Ok, Rejected, Failed };

ExportInputs MakeInputs(const Context& c, std::span<const BoundingBox> boxes) {
    ExportInputs in{};
    in.triangles = c.tris;  // the bvh-index builder reads only the boxes; the SAH builder reads both
    in.objectBoxes = boxes;
    in.bucketSize = c.args->bucket;
    in.maxDepth = 48;
    in.binCount = c.args->bins;
    in.traversalCost = c.args->ct;
    in.intersectionCost = c.args->ci;
    return in;
}

bool BuildBvhIndexOver(const Context& c, std::span<const std::uint32_t> ids, CountedTree& out, std::string& why) {
    std::vector<BoundingBox> sub;
    sub.reserve(ids.size());
    for (const std::uint32_t id : ids) sub.push_back(c.boxes[id]);
    const ExportResult r = BuildCountedBvhIndex(MakeInputs(c, sub), out);
    if (!r.ok()) {
        why = "BuildCountedBvhIndex: " + r.reason;
        return false;
    }
    return true;
}

BuildResult BuildJoined(const Context& c, const FamilyCandidate& cand, CountedTree& out, std::string& why) {
    const int axis = static_cast<int>(cand.params[0]);
    std::vector<std::uint32_t> idx(c.tris.size());
    std::iota(idx.begin(), idx.end(), 0u);
    std::uint32_t leftCount = 0;  // the h >= 0 (high-coordinate) side
    MeshSplitter::ClassifyTriangles(cand.plane, c.tris, idx, leftCount);
    const std::uint32_t rightCount = static_cast<std::uint32_t>(c.tris.size()) - leftCount;
    if (MeshSplitter::ValidateSplit(leftCount, rightCount) != SplitReject::None) return BuildResult::Rejected;

    std::vector<std::uint32_t> highIds(idx.begin(), idx.begin() + leftCount);
    std::vector<std::uint32_t> lowIds(idx.begin() + leftCount, idx.end());
    std::sort(highIds.begin(), highIds.end());
    std::sort(lowIds.begin(), lowIds.end());

    CountedTree low, high;
    if (!BuildBvhIndexOver(c, lowIds, low, why) || !BuildBvhIndexOver(c, highIds, high, why)) return BuildResult::Failed;
    // The low-coordinate child is first, as BuildWithSplit does; which side is h >= 0 does not decide the slot.
    if (!JoinSubtrees(low, lowIds, high, highIds, axis, out, why)) return BuildResult::Failed;
    std::string vwhy;
    if (!ValidateCountedTree(out, c.tris.size(), &vwhy)) {
        why = "ValidateCountedTree: " + vwhy;
        return BuildResult::Failed;
    }
    return BuildResult::Ok;
}

/// One tree by id: -2 default SAH, -1 plain bvh-index, 0..152 joined plane.
BuildResult BuildTree(const Context& c, int id, CountedTree& out, std::string& why) {
    std::string vwhy;
    if (id == kSahTree) {
        const ExportResult r = BuildCountedSahTree(MakeInputs(c, c.boxes), out);
        if (!r.ok()) {
            why = "BuildCountedSahTree: " + r.reason;
            return BuildResult::Failed;
        }
    } else if (id == kPlainTree) {
        std::vector<std::uint32_t> all(c.tris.size());
        std::iota(all.begin(), all.end(), 0u);
        if (!BuildBvhIndexOver(c, all, out, why)) return BuildResult::Failed;
    } else {
        return BuildJoined(c, (*c.cands)[static_cast<std::size_t>(id)], out, why);
    }
    if (!ValidateCountedTree(out, c.tris.size(), &vwhy)) {
        why = "ValidateCountedTree: " + vwhy;
        return BuildResult::Failed;
    }
    return BuildResult::Ok;
}

std::vector<FamilyCandidate> AxisCandidates(std::span<const Triangle> tris) {
    const AxisFamily family(50);
    std::vector<FamilyCandidate> cands(family.CandidateCount());
    Camera3D camera{};  // the axis family reads no camera
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const FamilyContext ctx{ camera, bounds, tris, nullptr, MeshSplitter::kDefaultMinTriangleRatio };
    family.Generate(ctx, cands);
    return cands;
}

std::size_t TreeBytes(const CountedTree& t) noexcept {
    return t.nodes.size() * sizeof(CountedNode) + t.primIndices.size() * sizeof(std::uint32_t);
}

void ReserveChecked(CountedScratch& scratch, const CountedTree& tree) {
    scratch.Reserve(tree);
    if (!scratch.IsReservedFor(tree)) throw std::runtime_error("scratch is not reserved for the tree");
}

double CountedComposite(const CountedTree& tree, std::span<const Triangle> tris, std::span<const Ray> rays,
                        CountedScratch& scratch, double ct, double ci) {
    TraversalStats stats{};
    for (const Ray& ray : rays) (void)TraverseCountedTree<true>(tree, tris, ray, scratch, &stats);
    return CompositeTraversalCost(stats.boxTests, stats.triTests, ct, ci);
}

// ---- arms file ---------------------------------------------------------------------------------

struct ArmRow {
    std::uint32_t view = 0;
    std::string arm;
    int tree = kSahTree;
};

std::vector<std::string> SplitComma(const std::string& line) {
    std::vector<std::string> out;
    std::stringstream ss(line);
    for (std::string tok; std::getline(ss, tok, ',');) {
        while (!tok.empty() && (tok.back() == '\r' || tok.back() == ' ')) tok.pop_back();
        out.push_back(tok);
    }
    return out;
}

bool ParseTreeId(const std::string& s, int& out) {
    if (s.empty()) return false;
    char* end = nullptr;
    const long v = std::strtol(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v < kSahTree || v >= static_cast<long>(kPlaneCount)) return false;
    out = static_cast<int>(v);
    return true;
}

/// Refused unless every line parses, every tree id is -2, -1 or a plane, every view exists, a view's lines are
/// consecutive with distinct arm names, and every view has at least one arm.
bool ReadArms(const std::string& path, std::size_t views, std::vector<std::vector<ArmRow>>& groups, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    std::string line;
    if (!std::getline(in, line) || SplitComma(line) != std::vector<std::string>{ "view", "arm", "tree" }) {
        err = path + ": the header must be 'view,arm,tree'";
        return false;
    }
    std::set<std::uint32_t> seen;
    for (std::size_t n = 2; std::getline(in, line); ++n) {
        if (line.empty() || line == "\r") continue;
        const std::vector<std::string> f = SplitComma(line);
        ArmRow row;
        std::uint32_t v = 0;
        if (f.size() != 3 || !ParseU32(f[0].c_str(), v) || f[1].empty() || !ParseTreeId(f[2], row.tree)) {
            err = path + ":" + std::to_string(n) + ": not 'view,arm,tree' with tree in -2..152";
            return false;
        }
        row.view = v;
        row.arm = f[1];
        if (row.view >= views) {
            err = path + ":" + std::to_string(n) + ": view " + f[0] + " but there are " + std::to_string(views) + " poses";
            return false;
        }
        if (groups.empty() || groups.back().front().view != row.view) {
            if (!seen.insert(row.view).second) {
                err = path + ":" + std::to_string(n) + ": view " + f[0] + " again after another view";
                return false;
            }
            groups.emplace_back();
        }
        for (const ArmRow& other : groups.back()) {
            if (other.arm == row.arm) {
                err = path + ":" + std::to_string(n) + ": arm '" + row.arm + "' twice for view " + f[0];
                return false;
            }
        }
        groups.back().push_back(row);
    }
    if (groups.empty()) {
        err = path + ": no rows";
        return false;
    }
    return true;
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
        std::fprintf(stderr, "[x80_timer] self-check FAILED: %s\n", what);
    };
    // The order rule: every round is a permutation of the arms, no two arms of one tree are adjacent (across rounds too),
    // and the two arms of the default SAH tree are treated alike.
    std::mt19937 orderRng(20261110u);
    for (const std::vector<int>& keys : { std::vector<int>{ kSahTree, kSahTree, kPlainTree, kPlainTree },
                                          std::vector<int>{ kSahTree, kSahTree, kPlainTree, 7 } }) {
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
        for (std::size_t k = 0; k < n; ++k) {
            expect(std::abs(position[k] - position[n + k]) <= kRounds / 20, "the two SAH arms are not treated alike");
        }
    }

    const std::vector<Triangle> tris = BuiltinMesh();
    std::vector<BoundingBox> boxes;
    ComputeTriangleBounds(tris, boxes);
    const std::vector<FamilyCandidate> cands = AxisCandidates(tris);
    if (cands.size() != kPlaneCount) {
        std::fprintf(stderr, "[x80_timer] self-check: %zu candidates, expected %zu\n", cands.size(), kPlaneCount);
        return 2;
    }
    const Context ctx{ tris, boxes, &args, &cands };
    CountedTree sah, plain;
    std::string why;
    if (BuildTree(ctx, kSahTree, sah, why) != BuildResult::Ok || BuildTree(ctx, kPlainTree, plain, why) != BuildResult::Ok) {
        std::fprintf(stderr, "[x80_timer] self-check: %s\n", why.c_str());
        return 2;
    }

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
        std::vector<Ray> grid;
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(cam, 32, 1.0f, grid, 0);
        rays.insert(rays.end(), grid.begin(), grid.end());
    }

    CountedScratch ref, scratch;
    ReserveChecked(ref, sah);
    std::size_t tested = 0, hits = 0;
    for (std::size_t p = 0; p < kPlaneCount; p += 17) {
        CountedTree joined;
        const BuildResult r = BuildTree(ctx, static_cast<int>(p), joined, why);
        if (r == BuildResult::Rejected) continue;
        if (r == BuildResult::Failed) {
            std::fprintf(stderr, "[x80_timer] self-check: plane %zu: %s\n", p, why.c_str());
            return 2;
        }
        ++tested;
        ReserveChecked(scratch, joined);
        bool same = true;
        for (const Ray& ray : rays) {
            const RayHit a = TraverseCountedTree<false>(joined, tris, ray, scratch);
            const RayHit b = TraverseCountedTree<false>(sah, tris, ray, ref);
            if (a.t != b.t) { same = false; break; }
            if (a.t >= 0.0f) ++hits;
        }
        expect(same, "a joined tree's closest-hit t differs from the default SAH tree");
    }
    expect(tested >= 5, "fewer than 5 planes were testable");
    expect(hits > 0, "no ray hit the mesh");

    CountedTree hinted = plain;
    ApplyNearFirstHints(hinted);
    bool stable = hinted.nodes.size() == plain.nodes.size();
    for (std::size_t i = 0; stable && i < plain.nodes.size(); ++i) {
        stable = hinted.nodes[i].axis == plain.nodes[i].axis && hinted.nodes[i].box.min.x == plain.nodes[i].box.min.x &&
                 hinted.nodes[i].box.max.x == plain.nodes[i].box.max.x;
    }
    expect(stable, "the near-first hints are not already applied to the bvh-index tree");

    // A copy is a separate object with the same answers: what the A/A arm traces.
    CountedTree copy = sah;
    CountedScratch copyScratch;
    ReserveChecked(copyScratch, copy);
    expect(copy.nodes.data() != sah.nodes.data(), "a tree copy shares its nodes with the original");
    bool copySame = true;
    for (const Ray& ray : rays) {
        if (TraverseCountedTree<false>(copy, tris, ray, copyScratch).t != TraverseCountedTree<false>(sah, tris, ray, ref).t) {
            copySame = false;
        }
    }
    expect(copySame, "a tree copy's closest hits differ from the original's");

    std::fprintf(stderr, "[x80_timer] self-check: %zu planes tested, %zu hits, %d failure(s)\n", tested, hits, failures);
    if (failures != 0) return 2;
    std::fprintf(stderr, "[x80_timer] self-check OK\n");
    return 0;
}

// ---- output ------------------------------------------------------------------------------------

bool WriteAll(const std::string& path, const std::string& text) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) return false;
    const bool wrote = std::fwrite(text.data(), 1, text.size(), f) == text.size();
    return std::fclose(f) == 0 && wrote;
}

struct TimedRow {
    std::uint32_t view = 0;
    std::string arm;
    int tree = 0;
    double medianNs = 0.0;
    double minNs = 0.0;
    double composite = 0.0;
    bool rejected = false;
};

struct TreeStat {
    bool rejected = false;
    std::size_t nodes = 0;
    std::size_t prims = 0;
    std::size_t bytes = 0;
    double buildNs = -1.0;  // < 0: not measured
    bool used = false;
};

std::string TreesPath(const std::string& out) {
    const std::string tail = ".csv";
    if (out.size() > tail.size() && out.compare(out.size() - tail.size(), tail.size(), tail) == 0) {
        return out.substr(0, out.size() - tail.size()) + "_trees.csv";
    }
    return out + "_trees.csv";
}

}  // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args)) {
        Usage();
        return 2;
    }
    try {
        if (args.selfCheck) return RunSelfCheck(args);

        nosp::render::MeshLoadResult mesh;
        std::string meshPath = args.meshPath;
        if (meshPath.empty()) {
            meshPath = nosp::render::ResolveBunnyAssetPath();
            if (meshPath.empty()) {
                std::fprintf(stderr, "[x80_timer] canonical mesh not found: %s\n", nosp::render::kBunnyAssetRelativePath);
                return 2;
            }
            std::string sha;
            std::string shaErr;
            if (!ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
                std::fprintf(stderr, "[x80_timer] refusing an unverified canonical bunny at %s\n", meshPath.c_str());
                return 2;
            }
        }
        mesh = nosp::render::LoadObjMesh(meshPath);
        if (!mesh.ok || mesh.mesh.Empty()) {
            std::fprintf(stderr, "[x80_timer] mesh has no usable triangles: %s\n", meshPath.c_str());
            return 2;
        }
        const std::span<const Triangle> tris{ mesh.mesh.triangles };

        std::vector<nosp::camera::OrbitPose> poses;
        std::string err;
        if (!ReadPosesCsv(args.posesPath, poses, err) || poses.empty()) {
            std::fprintf(stderr, "[x80_timer] cannot read poses %s: %s\n", args.posesPath.c_str(), err.c_str());
            return 2;
        }
        std::vector<std::vector<ArmRow>> groups;
        if (!ReadArms(args.armsPath, poses.size(), groups, err)) {
            std::fprintf(stderr, "[x80_timer] %s\n", err.c_str());
            return 2;
        }

        const int powerStart = nosp::tools::AcLineStatus();
        if (powerStart != 1 && !args.allowBattery) {
            std::fprintf(stderr, "[x80_timer] power: %s -- refusing to time (about 3x throttling); plug in or pass "
                                 "--allow-battery\n", powerStart == 0 ? "on battery" : "unknown");
            return 3;
        }

        std::vector<BoundingBox> boxes;
        ComputeTriangleBounds(tris, boxes);
        const std::vector<FamilyCandidate> cands = AxisCandidates(tris);
        if (cands.size() != kPlaneCount) {
            std::fprintf(stderr, "[x80_timer] %zu axis candidates, expected %zu\n", cands.size(), kPlaneCount);
            return 2;
        }
        const Context ctx{ tris, boxes, &args, &cands };

        // The last group that names each tree id, so a tree is released once its last view is timed.
        std::map<int, std::size_t> lastUse;
        std::set<int> requested;
        for (std::size_t g = 0; g < groups.size(); ++g) {
            for (const ArmRow& row : groups[g]) {
                lastUse[row.tree] = g;
                requested.insert(row.tree);
            }
        }

        struct Entry {
            CountedTree tree;
            CountedScratch scratch;
        };
        std::map<int, std::unique_ptr<Entry>> live;
        std::set<int> rejectedPlanes;
        std::map<int, TreeStat> stats;
        const auto acquire = [&](int id) -> Entry* {
            if (id >= 0 && rejectedPlanes.count(id) != 0) return nullptr;
            const auto it = live.find(id);
            if (it != live.end()) return it->second.get();
            auto e = std::make_unique<Entry>();
            std::string why;
            const BuildResult r = BuildTree(ctx, id, e->tree, why);
            if (r == BuildResult::Failed) throw std::runtime_error("tree " + std::to_string(id) + ": " + why);
            if (r == BuildResult::Rejected) {
                rejectedPlanes.insert(id);
                stats[id].rejected = true;
                return nullptr;
            }
            ReserveChecked(e->scratch, e->tree);
            TreeStat& s = stats[id];
            s.nodes = e->tree.nodes.size();
            s.prims = e->tree.primIndices.size();
            s.bytes = TreeBytes(e->tree);
            return (live[id] = std::move(e)).get();
        };

        std::fprintf(stderr, "[x80_timer] %zu triangles, %zu views, %ux%u rays, warmup %u, repeats %u, bucket %zu\n",
                     tris.size(), groups.size(), args.rays, args.rays, args.warmup, args.repeats, args.bucket);

        std::vector<TimedRow> rows;
        std::vector<Ray> rays;
        std::mt19937 orderRng(args.orderSeed);
        std::size_t adjacentSameTree = 0;
        float sink = 0.0f;  // keeps the timed traversal observable
        const auto t0 = Clock::now();
        for (std::size_t g = 0; g < groups.size(); ++g) {
            const std::vector<ArmRow>& group = groups[g];
            const std::size_t n = group.size();
            rays.clear();
            nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(poses[group.front().view].camera, args.rays, 1.0f,
                                                                   rays, 0);
            if (rays.empty()) {
                std::fprintf(stderr, "[x80_timer] view %u: the ray generator returned no rays\n", group.front().view);
                return 2;
            }
            // Every tree of the view first, outside every timed loop. A rejected plane is traced as plain bvh-index.
            std::vector<Entry*> sources(n, nullptr);  // the tree each arm copies; never traced
            std::vector<int> keys(n, kNoTree);  // the tree each arm really traces
            std::vector<TimedRow> view(n);
            for (std::size_t k = 0; k < n; ++k) {
                Entry* e = acquire(group[k].tree);
                view[k].rejected = (e == nullptr);
                if (e == nullptr) e = acquire(kPlainTree);
                if (e == nullptr) throw std::runtime_error("plain bvh-index tree could not be built");
                keys[k] = view[k].rejected ? kPlainTree : group[k].tree;
                sources[k] = e;
                view[k].view = group[k].view;
                view[k].arm = group[k].arm;
                view[k].tree = group[k].tree;
            }
            // A fresh copy per arm, allocated in a shuffled order: no arm keeps the builder's allocation or one place in
            // the heap, and the roles of the two copies of one tree are exchangeable.
            std::vector<std::unique_ptr<Entry>> copies(n);
            std::vector<Entry*> entries(n, nullptr);
            std::vector<std::size_t> copyOrder(n);
            ShuffleIndices(orderRng, copyOrder);
            for (const std::size_t k : copyOrder) {
                copies[k] = std::make_unique<Entry>();
                copies[k]->tree = sources[k]->tree;
                ReserveChecked(copies[k]->scratch, copies[k]->tree);
                entries[k] = copies[k].get();
            }
            std::set<const CountedNode*> distinctNodes;
            for (std::size_t k = 0; k < n; ++k) {
                distinctNodes.insert(entries[k]->tree.nodes.data());
                view[k].composite = CountedComposite(entries[k]->tree, tris, rays, entries[k]->scratch, args.ct, args.ci);
            }
            if (distinctNodes.size() != n) throw std::runtime_error("two arms of a view share a tree object");

            const auto pass = [&](std::size_t k) {
                Entry& e = *entries[k];
                for (const Ray& ray : rays) sink += TraverseCountedTree<false>(e.tree, tris, ray, e.scratch).t;
            };
            const Entry* lastSource = nullptr;
            const auto noteSameTree = [&](std::size_t a) {
                if (sources[a] == lastSource) ++adjacentSameTree;
                lastSource = sources[a];
            };
            int previous = kNoTree;
            const auto drawRound = [&]() {
                std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
                previous = keys[order.back()];
                return order;
            };
            for (std::uint32_t w = 0; w < args.warmup; ++w) {
                for (const std::size_t a : drawRound()) {
                    noteSameTree(a);
                    pass(a);
                }
            }
            std::vector<std::vector<double>> times(n, std::vector<double>(args.repeats, 0.0));
            for (std::uint32_t r = 0; r < args.repeats; ++r) {
                for (const std::size_t a : drawRound()) {
                    noteSameTree(a);
                    const auto start = Clock::now();
                    pass(a);
                    times[a][r] = ElapsedNs(start);
                }
            }
            for (std::size_t k = 0; k < n; ++k) {
                view[k].medianNs = MedianOf(times[k]);
                view[k].minNs = *std::min_element(times[k].begin(), times[k].end());
                rows.push_back(view[k]);
            }
            for (const ArmRow& row : group) {
                if (row.tree >= 0 && lastUse[row.tree] == g) live.erase(row.tree);
            }
            if ((g + 1) % 10 == 0 || g + 1 == groups.size()) {
                std::fprintf(stderr, "[x80_timer] views done %zu / %zu\n", g + 1, groups.size());
            }
        }
        const double seconds = std::chrono::duration<double>(Clock::now() - t0).count();
        const int powerEnd = nosp::tools::AcLineStatus();
        if (sink == 12345.678f) std::printf("%f\n", static_cast<double>(sink));
        if (powerEnd != 1 && !args.allowBattery) {
            std::fprintf(stderr, "[x80_timer] power: %s at the end of the run -- the timings are void; not written\n",
                         powerEnd == 0 ? "on battery" : "unknown");
            return 3;
        }
        live.clear();

        // Sizes of the default SAH tree, plain bvh-index and all 153 planes, and the build time of a sample.
        std::vector<int> ids{ kSahTree, kPlainTree };
        for (std::size_t p = 0; p < kPlaneCount; ++p) ids.push_back(static_cast<int>(p));
        std::vector<int> okPlanes;
        for (const int id : ids) {
            CountedTree t;
            std::string why;
            const BuildResult r = BuildTree(ctx, id, t, why);
            if (r == BuildResult::Failed) throw std::runtime_error("tree " + std::to_string(id) + ": " + why);
            TreeStat& s = stats[id];
            s.rejected = (r == BuildResult::Rejected);
            if (!s.rejected) {
                s.nodes = t.nodes.size();
                s.prims = t.primIndices.size();
                s.bytes = TreeBytes(t);
                if (id >= 0) okPlanes.push_back(id);
            }
        }
        std::set<int> sample{ kSahTree, kPlainTree };
        if (!okPlanes.empty()) {
            for (std::size_t i = 0; i < kSampledPlanes; ++i) {
                sample.insert(okPlanes[i * (okPlanes.size() - 1) / (kSampledPlanes - 1)]);
            }
        }
        for (const int id : sample) {
            std::vector<double> builds;
            for (int b = 0; b < kBuildRepeats; ++b) {
                CountedTree t;
                std::string why;
                const auto start = Clock::now();
                const BuildResult r = BuildTree(ctx, id, t, why);
                const double ns = ElapsedNs(start);
                if (r != BuildResult::Ok) throw std::runtime_error("tree " + std::to_string(id) + " rebuild: " + why);
                builds.push_back(ns);
            }
            stats[id].buildNs = MedianOf(builds);
        }
        for (const int id : requested) stats[id].used = true;

        std::ostringstream os;
        os << "# nosp_x80_timer v1\n"
           << "# kernel=TraverseCountedTree<false> uncounted single-thread steady_clock\n"
           << "# order=shuffle: one mt19937 stream, redrawn each round until no two arms of one tree are adjacent, across rounds too\n"
           << "# rays=" << args.rays << " warmup=" << args.warmup << " repeats=" << args.repeats << " bucket=" << args.bucket
           << " bins=" << args.bins << " ct=" << args.ct << " ci=" << args.ci << " order_seed=" << args.orderSeed << "\n"
           << "# power_start=" << powerStart << " power_end=" << powerEnd << " allow_battery=" << (args.allowBattery ? 1 : 0)
           << "\n"
           << "# adjacent_same_tree=" << adjacentSameTree << "\n";
        char buf[400];
        std::snprintf(buf, sizeof(buf), "# seconds=%.3f\n", seconds);
        os << buf << "view,arm,tree,median_ns,min_ns,composite,rejected\n";
        for (const TimedRow& r : rows) {
            std::snprintf(buf, sizeof(buf), "%u,%s,%d,%.1f,%.1f,%.17g,%d\n", r.view, r.arm.c_str(), r.tree, r.medianNs,
                          r.minNs, r.composite, r.rejected ? 1 : 0);
            os << buf;
        }
        std::ostringstream ts;
        ts << "tree,status,nodes,prims,bytes,build_ns,used\n";
        for (const int id : ids) {
            const TreeStat& s = stats[id];
            std::string build;
            if (s.buildNs >= 0.0) {
                std::snprintf(buf, sizeof(buf), "%.1f", s.buildNs);
                build = buf;
            }
            std::snprintf(buf, sizeof(buf), "%d,%s,%zu,%zu,%zu,%s,%d\n", id, s.rejected ? "rejected" : "ok", s.nodes,
                          s.prims, s.bytes, build.c_str(), s.used ? 1 : 0);
            ts << buf;
        }
        if (!WriteAll(args.outPath, os.str()) || !WriteAll(TreesPath(args.outPath), ts.str())) {
            std::fprintf(stderr, "[x80_timer] cannot write %s or %s\n", args.outPath.c_str(), TreesPath(args.outPath).c_str());
            return 1;
        }
        std::printf("nosp_x80_timer: %zu rows over %zu views, %.1f s, power %d -> %d -> %s\n", rows.size(), groups.size(),
                    seconds, powerStart, powerEnd, args.outPath.c_str());
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[x80_timer] FAILED: %s\n", e.what());
        return 2;
    }
}
