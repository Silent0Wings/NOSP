// nosp_x188_pick - idea 188 (a learned picker over idea 75's joined trees). Copy of 75's counting tool with:
//   --cap-poses P --min-cap-angle-deg A   dense-view guard: every pose keeps >= A degrees to every cap pose
//   --reference-costs F                   self-check: this run's costs.bin must equal F byte for byte
//   --sah                                 also count the default SAH tree on every view (PREFIX_sah.csv)
//   --latency --queries Q [--knn K] [--mlp M] [--table T] --out PREFIX [--repeat N]
//                                         time each picker arm at batch 1 in native code. Each sample is the
//                                         mean of 256 calls on one query (the clock resolution is about 100 ns).
//                                         Arms: features4 (the 4-column build the kNN needs), features (the full
//                                         build the network needs), then knn, mlp, table, as given. Feature build
//                                         is timed on its own arm, not inside the pick arms.
// Counting itself is unchanged from 75.
//
//   nosp_x188_pick --poses CSV --out PREFIX [--mesh OBJ] --rays M --bucket N --bins N --ct X --ci X
//                     [--threads N]
//   nosp_x188_pick --self-check [--mesh OBJ] [--bucket N] [--bins N]
//
// For each of the 153 AxisFamily planes (plane-outer, one tree per worker):
//   1. MeshSplitter::ClassifyTriangles and ValidateSplit, as OptimalSliceEvaluator.cpp:39-45 does. A rejected
//      plane has no tree and no cost (NaN in the output).
//   2. BuildCountedBvhIndex over each side's subset of the per-triangle boxes (bucketSize = --bucket).
//   3. The two subtrees are joined under a new root (constant-offset merge, audit CPP-01): slot 0 is the root,
//      slots 1 and 2 are the two subtree roots, A's node j >= 1 goes to j + 2, B's to |A| + 1 + j. Each side's
//      primIndices are remapped through its id list. The root box is the union of the child boxes, the root
//      axis is the plane's axis, and the LOW-coordinate child (the h < 0 side of a positive-normal plane) is the
//      first child (audit CPP-04, SplitConstrainedBuilder.hpp:143-149). maxDepth = 1 + max(depthA, depthB).
//   4. ValidateCountedTree, then the tree is traced on every view with TraverseCountedTree<true> after
//      CountedScratch::Reserve (audit CPP-08), composite = Ct * boxTests + Ci * triTests summed over the rays.
// One plain bvh-index tree (BuildCountedBvhIndex over every triangle) is counted the same way.
//
// Output files, PREFIX being a path prefix:
//   PREFIX_costs.bin   views x 153 little-endian doubles, row-major, NaN where the plane is rejected
//   PREFIX_plain.csv   view,plain_composite
//   PREFIX_planes.csv  plane,axis,offset,status,low_count,high_count,nodes,max_depth
// Exit codes: 0 ok, 1 usage, 2 failure.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstring>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <limits>
#include <mutex>
#include <numeric>
#include <span>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

using namespace nosp::spatial;

namespace {

constexpr std::size_t kPlaneCount = 153;  // AxisFamily(50): 3 * (50 + 1)

struct Args {
    std::string posesPath;
    std::string outPrefix;
    std::string meshPath;
    std::uint32_t rays = 64;
    std::uint32_t threads = 1;
    std::size_t bucket = 4;
    std::size_t bins = 16;
    float ct = 1.0f;
    float ci = 1.2f;
    bool selfCheck = false;
    std::string capPosesPath;        // --cap-poses
    float minCapAngleDeg = -1.0f;    // --min-cap-angle-deg (off when not given)
    std::string referenceCostsPath;  // --reference-costs
    bool sah = false;                // --sah
    bool latency = false;            // --latency
    std::string queriesPath, knnPath, mlpPath, tablePath;
    std::uint32_t repeat = 3;        // --repeat
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x188_pick --poses CSV --out PREFIX [--mesh OBJ] --rays M --bucket N --bins N\n"
                 "                         --ct X --ci X [--threads N]\n"
                 "       nosp_x188_pick --self-check [--mesh OBJ] [--bucket N] [--bins N]\n"
                 "  --poses CSV   pose list from `nosp_datagen --dump-poses` (required to measure)\n"
                 "  --out PREFIX  writes PREFIX_costs.bin, PREFIX_plain.csv and PREFIX_planes.csv\n"
                 "  --mesh OBJ    mesh (default: the canonical bunny, SHA-256 verified; a small built-in\n"
                 "                mesh in --self-check)\n"
                 "  --rays M      M x M rays per view, clamped [16,128]\n");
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
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--self-check") {
            a.selfCheck = true;
            continue;
        }
        if (arg == "--sah") { a.sah = true; continue; }
        if (arg == "--latency") { a.latency = true; continue; }
        const bool known = arg == "--poses" || arg == "--out" || arg == "--mesh" || arg == "--rays" ||
                           arg == "--threads" || arg == "--bucket" || arg == "--bins" || arg == "--ct" ||
                           arg == "--ci" || arg == "--cap-poses" || arg == "--min-cap-angle-deg" ||
                           arg == "--reference-costs" || arg == "--queries" || arg == "--knn" ||
                           arg == "--mlp" || arg == "--table" || arg == "--repeat";
        if (!known) {
            std::fprintf(stderr, "[x188_pick] unknown argument: %s\n", arg.c_str());
            return false;
        }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "[x188_pick] %s needs a value\n", arg.c_str());
            return false;
        }
        const char* v = argv[++i];
        std::uint32_t u = 0;
        if (arg == "--poses") a.posesPath = v;
        else if (arg == "--out") a.outPrefix = v;
        else if (arg == "--mesh") a.meshPath = v;
        else if (arg == "--cap-poses") a.capPosesPath = v;
        else if (arg == "--reference-costs") a.referenceCostsPath = v;
        else if (arg == "--queries") a.queriesPath = v;
        else if (arg == "--knn") a.knnPath = v;
        else if (arg == "--mlp") a.mlpPath = v;
        else if (arg == "--table") a.tablePath = v;
        else if (arg == "--min-cap-angle-deg") { if (!ParseF(v, a.minCapAngleDeg)) return false; }
        else if (arg == "--ct") { if (!ParseF(v, a.ct)) return false; haveCt = true; }
        else if (arg == "--ci") { if (!ParseF(v, a.ci)) return false; haveCi = true; }
        else {
            if (!ParseU32(v, u)) return false;
            if (arg == "--rays") { a.rays = std::clamp<std::uint32_t>(u, 16, 128); haveRays = true; }
            else if (arg == "--threads") { if (u == 0) return false; a.threads = u; }
            else if (arg == "--repeat") { if (u == 0) return false; a.repeat = u; }
            else if (arg == "--bucket") { if (u == 0) return false; a.bucket = u; haveBucket = true; }
            else { if (u < 2) return false; a.bins = u; haveBins = true; }  // --bins
        }
    }
    if (a.selfCheck) return true;
    if (a.latency) {
        const bool model = !a.knnPath.empty() || !a.mlpPath.empty() || !a.tablePath.empty();
        return model && !a.queriesPath.empty() && !a.outPrefix.empty();
    }
    if (a.posesPath.empty() || a.outPrefix.empty()) return false;
    if (!(haveRays && haveBucket && haveBins && haveCt && haveCi)) {
        std::fprintf(stderr, "[x188_pick] --rays --bucket --bins --ct --ci are all required\n");
        return false;
    }
    return true;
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

// ---- geometry helpers -------------------------------------------------------------------------

float Comp(const Vector3& v, int axis) noexcept { return axis == 0 ? v.x : (axis == 1 ? v.y : v.z); }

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

/// True when \p inner lies inside \p outer, up to a relative tolerance (float box arithmetic).
bool Contains(const BoundingBox& outer, const BoundingBox& inner) noexcept {
    for (int a = 0; a < 3; ++a) {
        const float extent = std::max(Comp(outer.max, a) - Comp(outer.min, a), 1.0f);
        const float tol = 1e-5f * extent;
        if (Comp(inner.min, a) < Comp(outer.min, a) - tol) return false;
        if (Comp(inner.max, a) > Comp(outer.max, a) + tol) return false;
    }
    return true;
}

// ---- the join ---------------------------------------------------------------------------------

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
};

struct PlaneInfo {
    int axis = 0;
    float offset = 0.0f;
    std::uint32_t lowCount = 0;
    std::uint32_t highCount = 0;
};

enum class PlaneResult { Ok, Rejected, Failed };

bool BuildBvhIndexOver(const Context& c, std::span<const std::uint32_t> ids, CountedTree& out, std::string& why) {
    std::vector<BoundingBox> sub;
    sub.reserve(ids.size());
    for (const std::uint32_t id : ids) sub.push_back(c.boxes[id]);
    ExportInputs in{};
    in.triangles = c.tris;  // BuildCountedBvhIndex reads only the boxes
    in.objectBoxes = sub;
    in.bucketSize = c.args->bucket;
    in.maxDepth = 48;
    in.binCount = c.args->bins;
    in.traversalCost = c.args->ct;
    in.intersectionCost = c.args->ci;
    const ExportResult r = BuildCountedBvhIndex(in, out);
    if (!r.ok()) {
        why = "BuildCountedBvhIndex: " + r.reason;
        return false;
    }
    return true;
}

/// Classify with the candidate plane, then build and join. Rejected planes leave \p out untouched.
PlaneResult BuildJoined(const Context& c, const FamilyCandidate& cand, CountedTree& out, PlaneInfo& info,
                        std::string& why) {
    info.axis = static_cast<int>(cand.params[0]);
    info.offset = cand.params[1];
    std::vector<std::uint32_t> idx(c.tris.size());
    std::iota(idx.begin(), idx.end(), 0u);
    std::uint32_t leftCount = 0;  // the h >= 0 (high-coordinate) side
    MeshSplitter::ClassifyTriangles(cand.plane, c.tris, idx, leftCount);
    const std::uint32_t rightCount = static_cast<std::uint32_t>(c.tris.size()) - leftCount;
    info.highCount = leftCount;
    info.lowCount = rightCount;
    if (MeshSplitter::ValidateSplit(leftCount, rightCount) != SplitReject::None) return PlaneResult::Rejected;

    std::vector<std::uint32_t> highIds(idx.begin(), idx.begin() + leftCount);
    std::vector<std::uint32_t> lowIds(idx.begin() + leftCount, idx.end());
    std::sort(highIds.begin(), highIds.end());
    std::sort(lowIds.begin(), lowIds.end());

    CountedTree low, high;
    if (!BuildBvhIndexOver(c, lowIds, low, why) || !BuildBvhIndexOver(c, highIds, high, why)) return PlaneResult::Failed;
    // The low-coordinate child is first, as BuildWithSplit does; which side is h >= 0 does not decide the slot.
    if (!JoinSubtrees(low, lowIds, high, highIds, info.axis, out, why)) return PlaneResult::Failed;
    std::string vwhy;
    if (!ValidateCountedTree(out, c.tris.size(), &vwhy)) {
        why = "ValidateCountedTree: " + vwhy;
        return PlaneResult::Failed;
    }
    return PlaneResult::Ok;
}

double TraceView(const CountedTree& tree, std::span<const Triangle> tris, std::span<const Ray> rays,
                 CountedScratch& scratch, double ct, double ci) {
    TraversalStats stats{};
    for (const Ray& ray : rays) (void)TraverseCountedTree<true>(tree, tris, ray, scratch, &stats);
    return CompositeTraversalCost(stats.boxTests, stats.triTests, ct, ci);
}

void ReserveChecked(CountedScratch& scratch, const CountedTree& tree) {
    scratch.Reserve(tree);
    if (!scratch.IsReservedFor(tree)) throw std::runtime_error("scratch is not reserved for the tree");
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

// ---- dense-view guard (--cap-poses) -----------------------------------------------------------

/// Unit view direction of a pose: eye minus target (idea 72's poses.csv convention).
Vector3 PoseDirection(const nosp::camera::OrbitPose& pose) {
    const float dx = pose.camera.position.x - pose.camera.target.x;
    const float dy = pose.camera.position.y - pose.camera.target.y;
    const float dz = pose.camera.position.z - pose.camera.target.z;
    const float len = std::sqrt(dx * dx + dy * dy + dz * dz);
    return Vector3{ dx / len, dy / len, dz / len };
}

/// Every pose of \p dense keeps at least \p minDeg to every pose of \p cap. False with \p why otherwise.
bool CapGuardHolds(const std::vector<nosp::camera::OrbitPose>& dense,
                   const std::vector<nosp::camera::OrbitPose>& cap, float minDeg, std::string& why) {
    const double cosMin = std::cos(static_cast<double>(minDeg) * 3.14159265358979 / 180.0);
    std::vector<Vector3> capDirs;
    capDirs.reserve(cap.size());
    for (const auto& c : cap) capDirs.push_back(PoseDirection(c));
    for (std::size_t i = 0; i < dense.size(); ++i) {
        const Vector3 d = PoseDirection(dense[i]);
        for (const Vector3& e : capDirs) {
            const double dot = static_cast<double>(d.x) * e.x + static_cast<double>(d.y) * e.y +
                               static_cast<double>(d.z) * e.z;
            if (dot > cosMin) {
                why = "dense pose " + std::to_string(i) + " is closer than " + std::to_string(minDeg) +
                      " degrees to a cap pose";
                return false;
            }
        }
    }
    return true;
}

// ---- self-check -------------------------------------------------------------------------------

/// A bumpy sphere, 768 triangles, deterministic. Used when --self-check gets no --mesh.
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

struct Check {
    int failures = 0;
    void Expect(bool ok, const char* what, std::size_t plane) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "[x188_pick] self-check FAILED (plane %zu): %s\n", plane, what);
    }
};

void CollectPrims(const CountedTree& t, std::uint32_t node, std::vector<std::uint32_t>& out) {
    const CountedNode& n = t.nodes[node];
    if (n.childCount == 0) {
        for (std::uint32_t k = 0; k < n.primCount; ++k) out.push_back(t.primIndices[n.firstPrim + k]);
        return;
    }
    for (std::uint32_t k = 0; k < n.childCount; ++k) CollectPrims(t, n.firstChild + k, out);
}

void CheckStructure(const CountedTree& t, const Context& c, const FamilyCandidate& cand, std::size_t plane,
                    Check& chk) {
    const std::size_t n = c.tris.size();
    // 1. every primitive exactly once
    std::vector<std::uint32_t> all;
    CollectPrims(t, 0, all);
    chk.Expect(all.size() == n, "leaves hold a different number of primitives than the mesh", plane);
    std::vector<std::uint8_t> seen(n, 0);
    bool once = true;
    for (const std::uint32_t p : all) {
        if (p >= n || seen[p] != 0) { once = false; break; }
        seen[p] = 1;
    }
    chk.Expect(once, "a primitive is missing or appears twice", plane);
    // 2. parent box contains child boxes, and a leaf box contains its triangles' boxes
    bool boxesOk = true;
    for (const CountedNode& node : t.nodes) {
        if (node.childCount > 0) {
            for (std::uint32_t k = 0; k < node.childCount; ++k) {
                if (!Contains(node.box, t.nodes[node.firstChild + k].box)) boxesOk = false;
            }
        } else {
            for (std::uint32_t k = 0; k < node.primCount; ++k) {
                if (!Contains(node.box, c.boxes[t.primIndices[node.firstPrim + k]])) boxesOk = false;
            }
        }
    }
    chk.Expect(boxesOk, "a parent box does not contain a child or primitive box", plane);
    // 3. near-first at the root: the cut axis, the low side first, for a +/- ray pair
    const CountedNode& root = t.nodes[0];
    const int axis = static_cast<int>(cand.params[0]);
    chk.Expect(root.childCount == 2 && root.axis == axis, "root axis is not the plane's axis", plane);
    std::vector<std::uint32_t> first, second;
    CollectPrims(t, 1, first);
    CollectPrims(t, 2, second);
    bool sides = true;
    for (const std::uint32_t p : first) {
        const Triangle& tr = c.tris[p];
        const Vector3 cen{ (tr.v0.x + tr.v1.x + tr.v2.x) / 3.0f, (tr.v0.y + tr.v1.y + tr.v2.y) / 3.0f,
                           (tr.v0.z + tr.v1.z + tr.v2.z) / 3.0f };
        if (Comp(cen, axis) > static_cast<float>(cand.plane.d) + 1e-4f) sides = false;
    }
    for (const std::uint32_t p : second) {
        const Triangle& tr = c.tris[p];
        const Vector3 cen{ (tr.v0.x + tr.v1.x + tr.v2.x) / 3.0f, (tr.v0.y + tr.v1.y + tr.v2.y) / 3.0f,
                           (tr.v0.z + tr.v1.z + tr.v2.z) / 3.0f };
        if (Comp(cen, axis) < static_cast<float>(cand.plane.d) - 1e-4f) sides = false;
    }
    chk.Expect(sides, "the first child does not hold the low-coordinate side", plane);
    Ray plus{}, minus{};
    plus.direction = Vector3{ axis == 0 ? 1.0f : 0.0f, axis == 1 ? 1.0f : 0.0f, axis == 2 ? 1.0f : 0.0f };
    minus.direction = Vector3{ -plus.direction.x, -plus.direction.y, -plus.direction.z };
    chk.Expect(nosp::spatial::detail::NearIsFirstChild(root.axis, plus) &&
                   !nosp::spatial::detail::NearIsFirstChild(root.axis, minus),
               "root is not near-first for a +/- ray pair", plane);
}

int RunSelfCheck(const Args& args, std::span<const Triangle> tris) {
    std::vector<BoundingBox> boxes;
    ComputeTriangleBounds(tris, boxes);
    const Context ctx{ tris, boxes, &args };
    const std::vector<FamilyCandidate> cands = AxisCandidates(tris);
    if (cands.size() != kPlaneCount) {
        std::fprintf(stderr, "[x188_pick] self-check: %zu candidates, expected %zu\n", cands.size(), kPlaneCount);
        return 2;
    }

    // Reference: the default SAH tree. Rays from three viewpoints.
    ExportInputs in{};
    in.triangles = tris;
    in.objectBoxes = boxes;
    in.bucketSize = 8;
    in.maxDepth = 12;
    in.binCount = args.bins;
    CountedTree sah;
    const ExportResult sr = BuildCountedSahTree(in, sah);
    if (!sr.ok()) {
        std::fprintf(stderr, "[x188_pick] self-check: default SAH tree: %s\n", sr.reason.c_str());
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

    Check chk;
    CountedScratch scratch, refScratch;
    ReserveChecked(refScratch, sah);
    std::size_t tested = 0, rejected = 0, ties = 0, hits = 0;
    for (std::size_t p = 0; p < cands.size(); p += 3) {
        CountedTree joined;
        PlaneInfo info;
        std::string why;
        const PlaneResult r = BuildJoined(ctx, cands[p], joined, info, why);
        if (r == PlaneResult::Rejected) { ++rejected; continue; }
        if (r == PlaneResult::Failed) {
            std::fprintf(stderr, "[x188_pick] self-check: plane %zu: %s\n", p, why.c_str());
            return 2;
        }
        ++tested;
        CheckStructure(joined, ctx, cands[p], p, chk);
        ReserveChecked(scratch, joined);
        bool parity = true;
        for (const Ray& ray : rays) {
            const RayHit a = TraverseCountedTree<true>(joined, tris, ray, scratch);
            const RayHit b = TraverseCountedTree<true>(sah, tris, ray, refScratch);
            if (a.t != b.t) { parity = false; break; }
            if (a.t >= 0.0f) {
                ++hits;
                if (a.prim != b.prim) ++ties;  // an exactly equal t on two triangles (a shared edge)
            }
        }
        chk.Expect(parity, "closest-hit t differs from the default SAH tree", p);
    }
    chk.Expect(tested >= 20, "fewer than 20 planes were testable", 0);
    chk.Expect(hits > 0, "no ray hit the mesh", 0);
    chk.Expect(ties * 200 <= hits, "closest-hit prim differs from the default SAH tree on more than 0.5 % of hits", 0);

    // The plain bvh-index tree: same primitives, same closest hit, and its subtrees' hints are already applied.
    std::vector<std::uint32_t> allIds(tris.size());
    std::iota(allIds.begin(), allIds.end(), 0u);
    CountedTree plain;
    std::string why;
    if (!BuildBvhIndexOver(ctx, allIds, plain, why)) {
        std::fprintf(stderr, "[x188_pick] self-check: plain bvh-index: %s\n", why.c_str());
        return 2;
    }
    ReserveChecked(scratch, plain);
    bool plainParity = true;
    for (const Ray& ray : rays) {
        const RayHit a = TraverseCountedTree<true>(plain, tris, ray, scratch);
        const RayHit b = TraverseCountedTree<true>(sah, tris, ray, refScratch);
        if (a.t != b.t) { plainParity = false; break; }
    }
    chk.Expect(plainParity, "plain bvh-index closest-hit t differs from the default SAH tree", 0);
    CountedTree hinted = plain;
    ApplyNearFirstHints(hinted);
    bool hintsStable = hinted.nodes.size() == plain.nodes.size();
    for (std::size_t i = 0; hintsStable && i < plain.nodes.size(); ++i) {
        hintsStable = hinted.nodes[i].axis == plain.nodes[i].axis &&
                      hinted.nodes[i].box.min.x == plain.nodes[i].box.min.x &&
                      hinted.nodes[i].box.max.x == plain.nodes[i].box.max.x;
    }
    chk.Expect(hintsStable, "the exporter's near-first hints are not already applied to the bvh-index tree", 0);

    std::fprintf(stderr, "[x188_pick] self-check: %zu triangles, %zu planes tested, %zu rejected, %zu rays, "
                         "%zu hits, %zu equal-t ties, %d failure(s)\n",
                 tris.size(), tested, rejected, rays.size(), hits, ties, chk.failures);
    if (chk.failures != 0) return 2;
    std::fprintf(stderr, "[x188_pick] self-check OK\n");
    return 0;
}

// ---- output -----------------------------------------------------------------------------------

bool WriteAll(const std::string& path, const char* mode, const std::string& text) {
    std::FILE* f = std::fopen(path.c_str(), mode);
    if (f == nullptr) return false;
    const bool wrote = std::fwrite(text.data(), 1, text.size(), f) == text.size();
    return std::fclose(f) == 0 && wrote;
}

}  // namespace

// ---- latency (--latency): every picker arm at batch 1, native code -----------------------------
// Input layouts are written by scripts/native_infer.py. Timing covers the pick only: the query features are
// already built, so feature build is reported separately by the caller.

constexpr float kKnnEps = 1e-9f;  // knn_core's EPS
volatile std::int32_t gSink = 0;

struct FileGuard {
    std::FILE* f = nullptr;
    ~FileGuard() { if (f != nullptr) std::fclose(f); }
};

struct Queries {
    std::uint32_t n = 0, f = 0;
    std::vector<float> feat;
    std::vector<std::int32_t> shell, table;
    std::vector<float> rawDir, rawLogr;  // inputs of the feature build: direction (3) and log radius
};

struct KnnModel {
    std::uint32_t m = 0, planes = 0, k = 0;
    bool sameShell = false;
    float beta = 1.0f, lam = 0.0f;
    std::vector<float> keys, cbar, ratio;
    std::vector<std::int32_t> shell;
};

struct MlpModel {
    std::vector<std::uint32_t> dims;
    std::vector<std::int32_t> planeIds;
    std::vector<std::vector<float>> w, b;
};

struct TableModel {
    std::uint32_t dirs = 0, shells = 0;
    std::vector<std::int32_t> pick;
};

bool ReadBytes(std::FILE* f, void* dst, std::size_t bytes) { return std::fread(dst, 1, bytes, f) == bytes; }

template <typename T>
bool ReadVec(std::FILE* f, std::vector<T>& v, std::size_t count) {
    v.resize(count);
    return ReadBytes(f, v.data(), count * sizeof(T));
}

bool ReadU32(std::FILE* f, std::uint32_t& v) { return ReadBytes(f, &v, sizeof v); }
bool ReadF32(std::FILE* f, float& v) { return ReadBytes(f, &v, sizeof v); }

bool LoadQueries(const std::string& path, Queries& q) {
    FileGuard g{ std::fopen(path.c_str(), "rb") };
    if (g.f == nullptr) return false;
    const bool ok = ReadU32(g.f, q.n) && ReadU32(g.f, q.f) && ReadVec(g.f, q.feat, std::size_t(q.n) * q.f) &&
                    ReadVec(g.f, q.shell, q.n) && ReadVec(g.f, q.table, q.n) &&
                    ReadVec(g.f, q.rawDir, std::size_t(q.n) * 3) && ReadVec(g.f, q.rawLogr, q.n);
    return ok && (q.f == 4 || q.f == 9 || q.f == 28);
}

/// The 4-column build (unit direction and log radius) only: what the kNN reads.
void BuildFeatures4(const Queries& q, std::size_t i, float* out) {
    const float* d = &q.rawDir[i * 3];
    const float len = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    out[0] = d[0] / len;
    out[1] = d[1] / len;
    out[2] = d[2] / len;
    out[3] = q.rawLogr[i];
}

/// The 28-column build (scripts/picker_core.features, kind dir_logr_ff): the unit direction, the log radius, then for
/// k = 0..3 and for x, y, z in turn, sin and cos of 2^k * pi * v. Computed in double (pi as numpy's), cast to float.
/// Writes into the caller's buffer; no allocation.
void BuildFeaturesFf(const Queries& q, std::size_t i, float* out) {
    constexpr double kPi = 3.14159265358979323846;
    const float* d = &q.rawDir[i * 3];
    const double dx = d[0], dy = d[1], dz = d[2];
    const double len = std::sqrt(dx * dx + dy * dy + dz * dz);
    const double v[3] = { dx / len, dy / len, dz / len };
    out[0] = static_cast<float>(v[0]);
    out[1] = static_cast<float>(v[1]);
    out[2] = static_cast<float>(v[2]);
    out[3] = q.rawLogr[i];
    std::size_t col = 4;
    for (int k = 0; k < 4; ++k) {
        const double freq = static_cast<double>(1 << k) * kPi;
        for (int c = 0; c < 3; ++c) {
            out[col++] = static_cast<float>(std::sin(freq * v[c]));
            out[col++] = static_cast<float>(std::cos(freq * v[c]));
        }
    }
}

/// Feature build for one query: unit direction, log radius, and (f == 9) the five real l = 2 harmonics, or (f == 28)
/// the Fourier lift. Output matches scripts/picker_core.features(); RunLatency checks that against the stored features.
void BuildFeatures(const Queries& q, std::size_t i, float* out) {
    if (q.f == 28) {
        BuildFeaturesFf(q, i, out);
        return;
    }
    const float* d = &q.rawDir[i * 3];
    const float len = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    const float x = d[0] / len, y = d[1] / len, z = d[2] / len;
    out[0] = x;
    out[1] = y;
    out[2] = z;
    out[3] = q.rawLogr[i];
    if (q.f == 9) {
        out[4] = x * y;
        out[5] = y * z;
        out[6] = 3.0f * z * z - 1.0f;
        out[7] = x * z;
        out[8] = x * x - y * y;
    }
}

bool LoadKnn(const std::string& path, KnnModel& km) {
    FileGuard g{ std::fopen(path.c_str(), "rb") };
    if (g.f == nullptr) return false;
    std::uint32_t same = 0;
    const bool ok = ReadU32(g.f, km.m) && ReadU32(g.f, km.planes) && ReadU32(g.f, km.k) && ReadU32(g.f, same) &&
                    ReadF32(g.f, km.beta) && ReadF32(g.f, km.lam) && ReadVec(g.f, km.keys, std::size_t(km.m) * 4) &&
                    ReadVec(g.f, km.shell, km.m) && ReadVec(g.f, km.cbar, km.planes) &&
                    ReadVec(g.f, km.ratio, std::size_t(km.m) * km.planes);
    km.sameShell = same != 0;
    return ok && km.k >= 1;
}

bool LoadMlp(const std::string& path, MlpModel& mm) {
    FileGuard g{ std::fopen(path.c_str(), "rb") };
    if (g.f == nullptr) return false;
    std::uint32_t layers = 0;
    if (!ReadU32(g.f, layers) || layers == 0) return false;
    mm.dims.resize(layers + 1);
    for (std::uint32_t& d : mm.dims) {
        if (!ReadU32(g.f, d)) return false;
    }
    if (!ReadVec(g.f, mm.planeIds, mm.dims.back())) return false;
    for (std::uint32_t l = 0; l < layers; ++l) {
        std::vector<float> w, b;
        if (!ReadVec(g.f, w, std::size_t(mm.dims[l + 1]) * mm.dims[l]) || !ReadVec(g.f, b, mm.dims[l + 1])) return false;
        mm.w.push_back(std::move(w));
        mm.b.push_back(std::move(b));
    }
    return true;
}

bool LoadTable(const std::string& path, TableModel& tb) {
    FileGuard g{ std::fopen(path.c_str(), "rb") };
    if (g.f == nullptr) return false;
    return ReadU32(g.f, tb.dirs) && ReadU32(g.f, tb.shells) && ReadVec(g.f, tb.pick, std::size_t(tb.dirs) * tb.shells);
}

/// knn_core.fit_predict for one query: k nearest fit rows (same shell when asked), weight 1 / (distance + EPS),
/// value = (sum w r + lam * cbar) / (sum w + lam), argmin with ties to the lowest plane id.
std::int32_t KnnPick(const KnnModel& km, const float* q, std::int32_t qShell,
                     std::vector<std::pair<float, std::uint32_t>>& cand, std::vector<float>& num, std::vector<float>& den) {
    cand.clear();
    for (std::uint32_t j = 0; j < km.m; ++j) {
        if (km.sameShell && km.shell[j] != qShell) continue;
        float d2 = 0.0f;
        for (int a = 0; a < 3; ++a) {
            const float t = q[a] - km.keys[std::size_t(j) * 4 + a];
            d2 += t * t;
        }
        const float tl = km.beta * (q[3] - km.keys[std::size_t(j) * 4 + 3]);
        d2 += tl * tl;
        cand.emplace_back(d2, j);
    }
    const std::size_t kk = std::min<std::size_t>(km.k, cand.size());
    const auto nearer = [](const std::pair<float, std::uint32_t>& x, const std::pair<float, std::uint32_t>& y) {
        return x.first != y.first ? x.first < y.first : x.second < y.second;
    };
    std::partial_sort(cand.begin(), cand.begin() + static_cast<std::ptrdiff_t>(kk), cand.end(), nearer);
    num.assign(km.planes, 0.0f);
    den.assign(km.planes, 0.0f);
    for (std::size_t i = 0; i < kk; ++i) {
        const float w = 1.0f / (std::sqrt(cand[i].first) + kKnnEps);
        const float* row = &km.ratio[std::size_t(cand[i].second) * km.planes];
        for (std::uint32_t c = 0; c < km.planes; ++c) {
            num[c] += w * row[c];
            den[c] += w;
        }
    }
    std::int32_t best = -1;
    float bestValue = std::numeric_limits<float>::infinity();
    for (std::uint32_t c = 0; c < km.planes; ++c) {
        const float cb = km.cbar[c];
        const bool cFinite = std::isfinite(cb);
        bool eligible = den[c] > 0.0f;
        float value = std::numeric_limits<float>::infinity();
        if (km.lam > 0.0f) {
            eligible = eligible || cFinite;
            value = (num[c] + km.lam * (cFinite ? cb : 0.0f)) / (den[c] + km.lam);
        } else if (eligible) {
            value = num[c] / den[c];
        }
        if (eligible && value < bestValue) {
            bestValue = value;
            best = static_cast<std::int32_t>(c);
        }
    }
    if (best < 0) {  // no evidence anywhere: the best constant
        float bestConst = std::numeric_limits<float>::infinity();
        for (std::uint32_t c = 0; c < km.planes; ++c) {
            if (std::isfinite(km.cbar[c]) && km.cbar[c] < bestConst) {
                bestConst = km.cbar[c];
                best = static_cast<std::int32_t>(c);
            }
        }
    }
    return best;
}

/// Dense forward (ReLU between hidden layers) and argmin over the output, ties to the lowest output index.
std::int32_t MlpPick(const MlpModel& mm, const float* x, std::vector<float>& bufA, std::vector<float>& bufB) {
    const std::size_t layers = mm.w.size();
    const float* in = x;
    std::size_t inDim = mm.dims[0];
    std::vector<float>* nxt = &bufA;
    for (std::size_t l = 0; l < layers; ++l) {
        const std::size_t outDim = mm.dims[l + 1];
        nxt->assign(outDim, 0.0f);
        for (std::size_t o = 0; o < outDim; ++o) {
            float s = mm.b[l][o];
            const float* wrow = &mm.w[l][o * inDim];
            for (std::size_t i = 0; i < inDim; ++i) s += wrow[i] * in[i];
            (*nxt)[o] = (l + 1 < layers) ? std::max(s, 0.0f) : s;
        }
        in = nxt->data();
        inDim = outDim;
        nxt = (nxt == &bufA) ? &bufB : &bufA;
    }
    std::size_t best = 0;
    for (std::size_t o = 1; o < inDim; ++o) {
        if (in[o] < in[best]) best = o;
    }
    return mm.planeIds[best];
}

struct ArmStats {
    std::string arm;
    std::size_t queries = 0, samples = 0;
    double p50 = 0.0, p95 = 0.0, mean = 0.0;  // microseconds per pick
};

/// Times pickOne(i) for every query, `repeat` passes. First-pass picks go to `first`.
template <typename Fn>
ArmStats TimeArm(const std::string& name, std::size_t n, std::uint32_t repeat, Fn pickOne,
                 std::vector<std::int32_t>& first) {
    using Clock = std::chrono::steady_clock;
    std::vector<double> ns;
    ns.reserve(n * repeat);
    first.assign(n, -1);
    // The clock ticks at about 100 ns, so each sample times kInner calls on the same query and divides.
    constexpr std::size_t kInner = 256;
    for (std::uint32_t r = 0; r < repeat; ++r) {
        for (std::size_t i = 0; i < n; ++i) {
            std::int32_t p = 0;
            const auto t0 = Clock::now();
            for (std::size_t k = 0; k < kInner; ++k) {
                p = pickOne(i);
                gSink = p;
            }
            const auto t1 = Clock::now();
            if (r == 0) first[i] = p;
            ns.push_back(std::chrono::duration<double, std::nano>(t1 - t0).count() / static_cast<double>(kInner));
        }
    }
    std::vector<double> sorted = ns;
    std::sort(sorted.begin(), sorted.end());
    const auto pct = [&](double q) {
        const double pos = std::ceil(q * static_cast<double>(sorted.size())) - 1.0;
        const std::size_t idx = static_cast<std::size_t>(std::clamp(pos, 0.0, static_cast<double>(sorted.size() - 1)));
        return sorted[idx] / 1000.0;
    };
    ArmStats s;
    s.arm = name;
    s.queries = n;
    s.samples = ns.size();
    s.p50 = pct(0.50);
    s.p95 = pct(0.95);
    double sum = 0.0;
    for (const double v : ns) sum += v;
    s.mean = sum / static_cast<double>(ns.size()) / 1000.0;
    return s;
}

int RunLatency(const Args& args) {
    Queries q;
    if (!LoadQueries(args.queriesPath, q) || q.n == 0) {
        std::fprintf(stderr, "[x188_pick] cannot read queries %s\n", args.queriesPath.c_str());
        return 2;
    }
    std::vector<ArmStats> stats;
    std::string picksCsv = "arm,query,pick\n";
    std::vector<std::int32_t> first;
    // Feature build, timed on its own; its output is checked against the features the flow wrote.
    std::vector<float> fb(q.f);
    double worstDiff = 0.0;
    for (std::size_t i = 0; i < q.n; ++i) {
        BuildFeatures(q, i, fb.data());
        for (std::uint32_t c = 0; c < q.f; ++c) {
            worstDiff = std::max(worstDiff, static_cast<double>(std::fabs(fb[c] - q.feat[i * q.f + c])));
        }
    }
    std::fprintf(stderr, "[x188_pick] feature build vs stored features: worst abs difference %.3g\n", worstDiff);
    if (worstDiff > 1e-4) {
        std::fprintf(stderr, "[x188_pick] feature build disagrees with the stored features\n");
        return 2;
    }
    stats.push_back(TimeArm("features", q.n, args.repeat, [&](std::size_t i) {
        BuildFeatures(q, i, fb.data());
        return static_cast<std::int32_t>(fb[0] * 1000.0f);
    }, first));
    const auto append = [&](const std::string& arm) {
        char buf[96];
        for (std::size_t i = 0; i < first.size(); ++i) {
            std::snprintf(buf, sizeof(buf), "%s,%zu,%d\n", arm.c_str(), i, static_cast<int>(first[i]));
            picksCsv += buf;
        }
    };
    // The kNN needs only the 4 columns (direction and log radius): its feature build is charged only that much.
    stats.push_back(TimeArm("features4", q.n, args.repeat, [&](std::size_t i) {
        BuildFeatures4(q, i, fb.data());
        return static_cast<std::int32_t>(fb[0] * 1000.0f);
    }, first));
    if (!args.knnPath.empty()) {
        KnnModel km;
        if (!LoadKnn(args.knnPath, km) || q.f < 4) {
            std::fprintf(stderr, "[x188_pick] cannot read the kNN model %s\n", args.knnPath.c_str());
            return 2;
        }
        std::vector<std::pair<float, std::uint32_t>> cand;
        std::vector<float> num, den;
        stats.push_back(TimeArm("knn", q.n, args.repeat, [&](std::size_t i) {
            return KnnPick(km, &q.feat[i * q.f], q.shell[i], cand, num, den);
        }, first));
        append("knn");
    }
    if (!args.mlpPath.empty()) {
        MlpModel mm;
        if (!LoadMlp(args.mlpPath, mm) || mm.dims[0] != q.f) {
            std::fprintf(stderr, "[x188_pick] cannot read the network %s (input %u, queries %u)\n",
                         args.mlpPath.c_str(), mm.dims.empty() ? 0u : mm.dims[0], q.f);
            return 2;
        }
        std::vector<float> bufA, bufB;
        stats.push_back(TimeArm("mlp", q.n, args.repeat, [&](std::size_t i) {
            return MlpPick(mm, &q.feat[i * q.f], bufA, bufB);
        }, first));
        append("mlp");
    }
    if (!args.tablePath.empty()) {
        TableModel tb;
        if (!LoadTable(args.tablePath, tb)) {
            std::fprintf(stderr, "[x188_pick] cannot read the table %s\n", args.tablePath.c_str());
            return 2;
        }
        for (std::size_t i = 0; i < q.n; ++i) {
            if (q.table[i] < 0 || static_cast<std::size_t>(q.table[i]) >= tb.pick.size()) {
                std::fprintf(stderr, "[x188_pick] query %zu is outside the table\n", i);
                return 2;
            }
        }
        stats.push_back(TimeArm("table", q.n, args.repeat, [&](std::size_t i) {
            return tb.pick[static_cast<std::size_t>(q.table[i])];
        }, first));
        append("table");
    }
    std::string latCsv = "arm,queries,samples,p50_us,p95_us,mean_us\n";
    char buf[160];
    for (const ArmStats& s : stats) {
        std::snprintf(buf, sizeof(buf), "%s,%zu,%zu,%.4f,%.4f,%.4f\n", s.arm.c_str(), s.queries, s.samples, s.p50,
                      s.p95, s.mean);
        latCsv += buf;
        std::fprintf(stderr, "[x188_pick] %-6s p50 %.3f us  p95 %.3f us per pick (%zu samples)\n", s.arm.c_str(),
                     s.p50, s.p95, s.samples);
    }
    if (!WriteAll(args.outPrefix + "_latency.csv", "wb", latCsv) ||
        !WriteAll(args.outPrefix + "_picks.csv", "wb", picksCsv)) {
        std::fprintf(stderr, "[x188_pick] cannot write the latency outputs at %s\n", args.outPrefix.c_str());
        return 2;
    }
    return 0;
}

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args)) {
        Usage();
        return 1;
    }

    if (args.latency) return RunLatency(args);

    std::vector<Triangle> builtin;
    std::span<const Triangle> tris;
    nosp::render::MeshLoadResult mesh;
    if (args.selfCheck && args.meshPath.empty()) {
        builtin = BuiltinMesh();
        tris = std::span<const Triangle>{ builtin };
    } else {
        std::string meshPath = args.meshPath;
        if (meshPath.empty()) {
            meshPath = nosp::render::ResolveBunnyAssetPath();
            if (meshPath.empty()) {
                std::fprintf(stderr, "[x188_pick] canonical mesh not found: %s\n",
                             nosp::render::kBunnyAssetRelativePath);
                return 2;
            }
            std::string sha;
            std::string shaErr;
            if (!ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
                std::fprintf(stderr, "[x188_pick] refusing an unverified canonical bunny at %s\n", meshPath.c_str());
                return 2;
            }
        }
        mesh = nosp::render::LoadObjMesh(meshPath);
        if (!mesh.ok || mesh.mesh.Empty()) {
            std::fprintf(stderr, "[x188_pick] mesh has no usable triangles: %s\n", meshPath.c_str());
            return 2;
        }
        tris = std::span<const Triangle>{ mesh.mesh.triangles };
    }

    try {
        if (args.selfCheck) return RunSelfCheck(args, tris);

        std::vector<nosp::camera::OrbitPose> poses;
        std::string poseErr;
        if (!ReadPosesCsv(args.posesPath, poses, poseErr) || poses.empty()) {
            std::fprintf(stderr, "[x188_pick] cannot read poses %s: %s\n", args.posesPath.c_str(), poseErr.c_str());
            return 2;
        }
        if (args.minCapAngleDeg > 0.0f) {
            if (args.capPosesPath.empty()) {
                std::fprintf(stderr, "[x188_pick] --min-cap-angle-deg needs --cap-poses\n");
                return 1;
            }
            std::vector<nosp::camera::OrbitPose> capPoses;
            std::string capErr, guardWhy;
            if (!ReadPosesCsv(args.capPosesPath, capPoses, capErr) || capPoses.empty()) {
                std::fprintf(stderr, "[x188_pick] cannot read cap poses %s: %s\n", args.capPosesPath.c_str(),
                             capErr.c_str());
                return 2;
            }
            if (!CapGuardHolds(poses, capPoses, args.minCapAngleDeg, guardWhy)) {
                std::fprintf(stderr, "[x188_pick] cap guard FAILED: %s\n", guardWhy.c_str());
                return 2;
            }
            std::fprintf(stderr, "[x188_pick] cap guard OK: %zu poses keep %g degrees to %zu cap poses\n",
                         poses.size(), static_cast<double>(args.minCapAngleDeg), capPoses.size());
        }
        const std::size_t views = poses.size();
        std::vector<BoundingBox> boxes;
        ComputeTriangleBounds(tris, boxes);
        const Context ctx{ tris, boxes, &args };
        const std::vector<FamilyCandidate> cands = AxisCandidates(tris);
        if (cands.size() != kPlaneCount) {
            std::fprintf(stderr, "[x188_pick] %zu axis candidates, expected %zu\n", cands.size(), kPlaneCount);
            return 2;
        }
        std::fprintf(stderr, "[x188_pick] %zu triangles, %zu views, %ux%u rays, %zu planes, bucket %zu, %u threads\n",
                     tris.size(), views, args.rays, args.rays, kPlaneCount, args.bucket, args.threads);

        const std::size_t threadCount = std::min<std::size_t>(args.threads, std::max<std::size_t>(views, 1));
        std::atomic<bool> failed{ false };
        std::mutex errMutex;
        std::string workerError;
        const auto fail = [&](const std::string& msg) {
            std::lock_guard<std::mutex> lock(errMutex);
            if (workerError.empty()) workerError = msg;
            failed.store(true);
        };

        // Rays once per view (jitter 0), shared by every tree.
        std::vector<std::vector<Ray>> rays(views);
        {
            std::atomic<std::size_t> claim{ 0 };
            auto gen = [&]() {
                try {
                    while (!failed.load(std::memory_order_relaxed)) {
                        const std::size_t v = claim.fetch_add(1, std::memory_order_relaxed);
                        if (v >= views) break;
                        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(poses[v].camera, args.rays, 1.0f,
                                                                               rays[v], 0);
                    }
                } catch (const std::exception& e) { fail(e.what()); }
            };
            std::vector<std::jthread> pool;
            for (std::size_t t = 0; t < threadCount; ++t) pool.emplace_back(gen);
        }
        if (failed.load()) {
            std::fprintf(stderr, "[x188_pick] FAILED: %s\n", workerError.c_str());
            return 2;
        }

        // The plain bvh-index tree, counted on every view.
        std::vector<std::uint32_t> allIds(tris.size());
        std::iota(allIds.begin(), allIds.end(), 0u);
        CountedTree plain;
        std::string why;
        if (!BuildBvhIndexOver(ctx, allIds, plain, why)) {
            std::fprintf(stderr, "[x188_pick] plain bvh-index: %s\n", why.c_str());
            return 2;
        }
        {
            std::string vwhy;
            if (!ValidateCountedTree(plain, tris.size(), &vwhy)) {
                std::fprintf(stderr, "[x188_pick] plain bvh-index tree is invalid: %s\n", vwhy.c_str());
                return 2;
            }
        }
        std::vector<double> plainCost(views, 0.0);
        {
            std::atomic<std::size_t> claim{ 0 };
            auto trace = [&]() {
                try {
                    CountedScratch scratch;
                    ReserveChecked(scratch, plain);
                    while (!failed.load(std::memory_order_relaxed)) {
                        const std::size_t v = claim.fetch_add(1, std::memory_order_relaxed);
                        if (v >= views) break;
                        plainCost[v] = TraceView(plain, tris, rays[v], scratch, args.ct, args.ci);
                    }
                } catch (const std::exception& e) { fail(e.what()); }
            };
            std::vector<std::jthread> pool;
            for (std::size_t t = 0; t < threadCount; ++t) pool.emplace_back(trace);
        }
        if (failed.load()) {
            std::fprintf(stderr, "[x188_pick] FAILED: %s\n", workerError.c_str());
            return 2;
        }

        // The default SAH tree on every view (--sah): the same cost the dataset stores as sahCost, checked by the flow.
        std::vector<double> sahCost;
        if (args.sah) {
            ExportInputs sahIn{};
            sahIn.triangles = tris;
            sahIn.objectBoxes = boxes;
            sahIn.bucketSize = args.bucket;  // idea 72's default-sah member: config B (bucket 4, depth 48)
            sahIn.maxDepth = 48;
            sahIn.binCount = args.bins;
            CountedTree sahTree;
            const ExportResult sr = BuildCountedSahTree(sahIn, sahTree);
            if (!sr.ok()) {
                std::fprintf(stderr, "[x188_pick] default SAH tree: %s\n", sr.reason.c_str());
                return 2;
            }
            std::string sahWhy;
            if (!ValidateCountedTree(sahTree, tris.size(), &sahWhy)) {
                std::fprintf(stderr, "[x188_pick] default SAH tree is invalid: %s\n", sahWhy.c_str());
                return 2;
            }
            CountedScratch sahScratch;
            ReserveChecked(sahScratch, sahTree);
            sahCost.assign(views, 0.0);
            for (std::size_t v = 0; v < views; ++v) {
                sahCost[v] = TraceView(sahTree, tris, rays[v], sahScratch, args.ct, args.ci);
            }
        }

        // Plane-outer: a worker claims a plane, builds its one tree, counts it on every view.
        const double nan = std::numeric_limits<double>::quiet_NaN();
        std::vector<double> costs(views * kPlaneCount, nan);
        std::vector<PlaneInfo> infos(kPlaneCount);
        std::vector<std::uint8_t> status(kPlaneCount, 0);  // 0 ok, 1 rejected
        std::vector<std::size_t> nodeCount(kPlaneCount, 0);
        std::vector<std::uint32_t> depth(kPlaneCount, 0);
        std::atomic<std::size_t> claim{ 0 };
        std::atomic<std::size_t> done{ 0 };
        auto planeWorker = [&]() {
            try {
                CountedScratch scratch;
                CountedTree joined;
                while (!failed.load(std::memory_order_relaxed)) {
                    const std::size_t p = claim.fetch_add(1, std::memory_order_relaxed);
                    if (p >= kPlaneCount) break;
                    std::string pwhy;
                    const PlaneResult r = BuildJoined(ctx, cands[p], joined, infos[p], pwhy);
                    if (r == PlaneResult::Failed) {
                        fail("plane " + std::to_string(p) + ": " + pwhy);
                        break;
                    }
                    if (r == PlaneResult::Rejected) {
                        status[p] = 1;
                    } else {
                        nodeCount[p] = joined.nodes.size();
                        depth[p] = joined.maxDepth;
                        ReserveChecked(scratch, joined);
                        for (std::size_t v = 0; v < views; ++v) {
                            costs[v * kPlaneCount + p] = TraceView(joined, tris, rays[v], scratch, args.ct, args.ci);
                        }
                    }
                    const std::size_t d = done.fetch_add(1, std::memory_order_relaxed) + 1;
                    if (d % 10 == 0 || d == kPlaneCount) {
                        std::fprintf(stderr, "[x188_pick] planes done %zu / %zu\n", d, kPlaneCount);
                    }
                }
            } catch (const std::exception& e) { fail(e.what()); }
        };
        {
            std::vector<std::jthread> pool;
            const std::size_t n = std::min<std::size_t>(args.threads, kPlaneCount);
            for (std::size_t t = 0; t < n; ++t) pool.emplace_back(planeWorker);
        }
        if (failed.load()) {
            std::fprintf(stderr, "[x188_pick] FAILED: %s\n", workerError.c_str());
            return 2;
        }

        if (!args.referenceCostsPath.empty()) {
            std::vector<double> ref(costs.size());
            bool same = false;
            {
                FileGuard rg{ std::fopen(args.referenceCostsPath.c_str(), "rb") };
                if (rg.f == nullptr) {
                    std::fprintf(stderr, "[x188_pick] cannot read the reference %s\n", args.referenceCostsPath.c_str());
                    return 2;
                }
                const bool got = std::fread(ref.data(), sizeof(double), ref.size(), rg.f) == ref.size();
                const bool atEnd = std::fgetc(rg.f) == EOF;
                same = got && atEnd &&
                       std::memcmp(ref.data(), costs.data(), costs.size() * sizeof(double)) == 0;
            }
            std::fprintf(stderr, "[x188_pick] self-check: costs %s the reference %s\n", same ? "EQUAL" : "DIFFER from",
                         args.referenceCostsPath.c_str());
            if (!same) return 2;
        }
        std::FILE* f = std::fopen((args.outPrefix + "_costs.bin").c_str(), "wb");
        if (f == nullptr) {
            std::fprintf(stderr, "[x188_pick] cannot write %s_costs.bin\n", args.outPrefix.c_str());
            return 2;
        }
        const bool wrote = std::fwrite(costs.data(), sizeof(double), costs.size(), f) == costs.size();
        if (std::fclose(f) != 0 || !wrote) {
            std::fprintf(stderr, "[x188_pick] cannot finish writing %s_costs.bin\n", args.outPrefix.c_str());
            return 2;
        }
        std::string plainCsv = "view,plain_composite\n";
        char buf[96];
        for (std::size_t v = 0; v < views; ++v) {
            std::snprintf(buf, sizeof(buf), "%zu,%.17g\n", v, plainCost[v]);
            plainCsv += buf;
        }
        std::string planesCsv = "plane,axis,offset,status,low_count,high_count,nodes,max_depth\n";
        for (std::size_t p = 0; p < kPlaneCount; ++p) {
            std::snprintf(buf, sizeof(buf), "%zu,%d,%.9g,%s,%u,%u,%zu,%u\n", p, infos[p].axis,
                          static_cast<double>(infos[p].offset), status[p] == 0 ? "ok" : "rejected",
                          infos[p].lowCount, infos[p].highCount, nodeCount[p], depth[p]);
            planesCsv += buf;
        }
        if (args.sah) {
            std::string sahCsv = "view,sah_composite\n";
            for (std::size_t v = 0; v < views; ++v) {
                std::snprintf(buf, sizeof(buf), "%zu,%.17g\n", v, sahCost[v]);
                sahCsv += buf;
            }
            if (!WriteAll(args.outPrefix + "_sah.csv", "wb", sahCsv)) {
                std::fprintf(stderr, "[x188_pick] cannot write %s_sah.csv\n", args.outPrefix.c_str());
                return 2;
            }
        }
        if (!WriteAll(args.outPrefix + "_plain.csv", "wb", plainCsv) ||
            !WriteAll(args.outPrefix + "_planes.csv", "wb", planesCsv)) {
            std::fprintf(stderr, "[x188_pick] cannot write the csv outputs at %s\n", args.outPrefix.c_str());
            return 2;
        }
        std::fprintf(stderr, "[x188_pick] wrote %s_costs.bin (%zu views x %zu planes), _plain.csv, _planes.csv\n",
                     args.outPrefix.c_str(), views, kPlaneCount);
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[x188_pick] FAILED: %s\n", e.what());
        return 2;
    }
}
