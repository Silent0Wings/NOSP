// nosp_x176_shadow - idea 176: sun shadow rays through a two-level tree, COUNTED ONLY (never timed).
//
// Built from a copy of idea 75's nosp_x75_root_bvh.cpp. The plane join and its helpers (source lines 167-331 of
// that file) are copied verbatim below, so the 75 rule is the same code that reproduced 75's recorded counts.
// New here: the top tree over instance boxes, the rigid object-frame transform, the any-hit and closest-hit walks
// with their own counters, the best-panel choice, and the dump of triangles for the Python side.
//
// Modes (all counts, no timer anywhere):
//   --dump         --meshes CSV --out-dir DIR                       triangles as float64 N x 9 per mesh
//   --sah-fit      --poses CSV --mesh OBJ --rays M --out CSV        per view: default-SAH composite, engine counts
//   --panel-select --meshes CSV --panel-rays F64 --out CSV          best panel member per mesh (separate sample)
//   --count        --meshes CSV --panel-choice CSV --cases CSV --out-dir DIR    all four arms, any-hit + closest
//   --self-check   --meshes CSV --panel-choice CSV --case-row CSV  arms agree, mixed-mesh swap, top brute force,
//                                                                   rigid round trip, tree validity
// Exit codes: 0 ok, 1 usage, 2 failure, 3 self-check failure.
//
// Count convention of the shadow walk (all four arms, the same code): a box test is one slab test of a node box
// (each child when its parent is visited, the root once) or of an instance box at the top level; a node visit is
// one node taken off the stack; a triangle test is one ray-triangle test. Children are ordered near-first by slab
// entry distance. The any-hit walk stops at the first occluder. The closest-hit walk shrinks tmax.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <fstream>
#include <limits>
#include <map>
#include <numeric>
#include <span>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

using namespace nosp::spatial;

namespace {

constexpr std::size_t kPlaneCount = 153;  // AxisFamily(50): 3 * (50 + 1)
constexpr int kArms = 4;
const char* const kArmName[kArms] = { "sah_default", "bvh_index", "best_panel", "rule75_sun" };
const char* const kPanelName[] = { "default-sah", "bvh-index", "tinybvh", "rtree", "pca-oriented", "flatbvh-sah" };
constexpr int kPanelCount = 6;
constexpr double kTMin = 1e-7;    // closest distance along a ray (scene units)
constexpr double kPad = 1e-5;     // box padding, absolute, so a box cannot cut a true hit
constexpr std::size_t kStackCap = 64;  // initial size; a walk's stack grows
constexpr std::size_t kMaxChildren = 256;  // the R-tree export is wide
constexpr std::size_t kRecWords = 12;  // per arm: any (topBox, topVisits, meshBox, meshVisits, meshTri, occluded), closest (..., tBits)

struct Args {
    std::size_t bucket = 4;   // bvh-index: 75's config B
    std::size_t bins = 16;
    std::size_t sahBucket = 4;  // default SAH = 72's config B (bucket 4, depth 48, bins 16); reproduced exactly
    std::size_t sahDepth = 48;
    float ct = 1.0f;
    float ci = 1.2f;
};

// Used by the copied join block (Context::args).
struct Opts {
    std::map<std::string, std::string> v;
    bool has(const std::string& k) const { return v.count(k) != 0; }
    std::string get(const std::string& k) const {
        const auto it = v.find(k);
        if (it == v.end()) throw std::runtime_error("missing --" + k);
        return it->second;
    }
    std::string getOr(const std::string& k, const std::string& dflt) const {
        const auto it = v.find(k);
        return it == v.end() ? dflt : it->second;
    }
};

[[noreturn]] void Fail(const std::string& msg) { throw std::runtime_error(msg); }

Opts ParseOpts(int argc, char** argv) {
    Opts o;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a.rfind("--", 0) != 0) Fail("unexpected argument: " + a);
        const std::string key = a.substr(2);
        if (i + 1 < argc && std::string(argv[i + 1]).rfind("--", 0) != 0) {
            o.v[key] = argv[++i];
        } else {
            o.v[key] = "1";
        }
    }
    return o;
}

std::vector<std::vector<std::string>> ReadCsv(const std::string& path) {
    std::ifstream f(path);
    if (!f) Fail("cannot open " + path);
    std::vector<std::vector<std::string>> rows;
    std::string line;
    while (std::getline(f, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        std::vector<std::string> cells;
        std::stringstream ss(line);
        std::string c;
        while (std::getline(ss, c, ',')) cells.push_back(c);
        rows.push_back(cells);
    }
    return rows;  // row 0 is the header
}

double Num(const std::string& s) {
    char* end = nullptr;
    const double v = std::strtod(s.c_str(), &end);
    if (end == s.c_str()) Fail("not a number: " + s);
    return v;
}

std::vector<double> ReadF64(const std::string& path) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    if (!f) Fail("cannot open " + path);
    const std::streamsize bytes = f.tellg();
    f.seekg(0, std::ios::beg);
    std::vector<double> v(static_cast<std::size_t>(bytes) / sizeof(double));
    if (!v.empty()) f.read(reinterpret_cast<char*>(v.data()), static_cast<std::streamsize>(v.size() * sizeof(double)));
    if (!f) Fail("short read " + path);
    return v;
}

void WriteBytes(const std::string& path, const void* data, std::size_t bytes) {
    std::ofstream f(path, std::ios::binary);
    if (!f) Fail("cannot write " + path);
    f.write(reinterpret_cast<const char*>(data), static_cast<std::streamsize>(bytes));
    if (!f) Fail("short write " + path);
}

double Now() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}

// ---- the plane join: copied verbatim from idea 75 (source lines 167-331) ----------------------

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


// ---- geometry for the shadow walks (double precision) -----------------------------------------

struct DRay {
    double o[3];
    double d[3];
    double inv[3];
};

DRay MakeRay(const double o[3], const double d[3]) {
    DRay r{};
    for (int a = 0; a < 3; ++a) {
        r.o[a] = o[a];
        r.d[a] = d[a];
        r.inv[a] = std::fabs(d[a]) > 1e-300 ? 1.0 / d[a] : (std::signbit(d[a]) ? -1e300 : 1e300);
    }
    return r;
}

/// Slab test of a float box, padded by kPad. Hit when the box is entered before tmax and in front of the origin.
bool SlabHit(const BoundingBox& b, const DRay& r, double tmax, double& entry) {
    double t0 = -std::numeric_limits<double>::infinity();
    double t1 = std::numeric_limits<double>::infinity();
    for (int a = 0; a < 3; ++a) {
        const double lo = static_cast<double>(Comp(b.min, a)) - kPad;
        const double hi = static_cast<double>(Comp(b.max, a)) + kPad;
        double ta = (lo - r.o[a]) * r.inv[a];
        double tb = (hi - r.o[a]) * r.inv[a];
        if (ta > tb) std::swap(ta, tb);
        t0 = std::max(t0, ta);
        t1 = std::min(t1, tb);
    }
    if (t0 > t1 || t1 < 0.0 || t0 > tmax) return false;
    entry = std::max(t0, 0.0);
    return true;
}

/// Moller-Trumbore in double. Hit when t is in (kTMin, tmax).
bool TriHit(const Triangle& tr, const DRay& r, double tmax, double& t) {
    const double v0[3] = { tr.v0.x, tr.v0.y, tr.v0.z };
    const double v1[3] = { tr.v1.x, tr.v1.y, tr.v1.z };
    const double v2[3] = { tr.v2.x, tr.v2.y, tr.v2.z };
    double e1[3], e2[3], p[3], s[3], q[3];
    for (int a = 0; a < 3; ++a) {
        e1[a] = v1[a] - v0[a];
        e2[a] = v2[a] - v0[a];
    }
    p[0] = r.d[1] * e2[2] - r.d[2] * e2[1];
    p[1] = r.d[2] * e2[0] - r.d[0] * e2[2];
    p[2] = r.d[0] * e2[1] - r.d[1] * e2[0];
    const double det = e1[0] * p[0] + e1[1] * p[1] + e1[2] * p[2];
    if (std::fabs(det) < 1e-300) return false;
    const double inv = 1.0 / det;
    for (int a = 0; a < 3; ++a) s[a] = r.o[a] - v0[a];
    const double u = (s[0] * p[0] + s[1] * p[1] + s[2] * p[2]) * inv;
    if (u < 0.0 || u > 1.0) return false;
    q[0] = s[1] * e1[2] - s[2] * e1[1];
    q[1] = s[2] * e1[0] - s[0] * e1[2];
    q[2] = s[0] * e1[1] - s[1] * e1[0];
    const double v = (r.d[0] * q[0] + r.d[1] * q[1] + r.d[2] * q[2]) * inv;
    if (v < 0.0 || u + v > 1.0) return false;
    const double tt = (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2]) * inv;
    if (tt > kTMin && tt < tmax) {
        t = tt;
        return true;
    }
    return false;
}

struct Stats {
    std::uint64_t box = 0;     // box tests (node boxes, and instance boxes at the top)
    std::uint64_t visits = 0;  // nodes taken off the stack
    std::uint64_t tri = 0;     // triangle tests
};

struct StackItem {
    std::uint32_t node;
    double entry;
};

/// Counted walk of \p tree. \p primBoxes (top level only) gives a box test per leaf primitive before the leaf call.
/// leaf(prim, tmax) returns true to stop the walk (any-hit). Returns true when a leaf stopped it.
template <class Leaf>
bool Walk(std::vector<StackItem>& stack, const CountedTree& tree, std::span<const BoundingBox> primBoxes, const DRay& r,
          double& tmax, Stats& st, Leaf&& leaf) {
    if (tree.nodes.empty()) return false;
    if (stack.size() < kStackCap) stack.resize(kStackCap);
    st.box++;
    double e0 = 0.0;
    if (!SlabHit(tree.nodes[0].box, r, tmax, e0)) return false;
    std::size_t sp = 0;
    stack[sp++] = StackItem{ 0, e0 };
    while (sp > 0) {
        const StackItem it = stack[--sp];
        if (it.entry > tmax) continue;
        const CountedNode& n = tree.nodes[it.node];
        st.visits++;
        if (n.childCount == 0) {
            for (std::uint32_t k = 0; k < n.primCount; ++k) {
                const std::uint32_t prim = tree.primIndices[n.firstPrim + k];
                if (!primBoxes.empty()) {
                    st.box++;
                    double e = 0.0;
                    if (!SlabHit(primBoxes[prim], r, tmax, e)) continue;
                }
                if (leaf(prim, tmax)) return true;
            }
            continue;
        }
        if (n.childCount > kMaxChildren) Fail("node has too many children for the walk");
        StackItem kids[kMaxChildren];
        std::size_t m = 0;
        for (std::uint32_t c = 0; c < n.childCount; ++c) {
            const std::uint32_t ci = n.firstChild + c;
            st.box++;
            double e = 0.0;
            if (SlabHit(tree.nodes[ci].box, r, tmax, e)) kids[m++] = StackItem{ ci, e };
        }
        // Insertion sort by entry, ascending; then push far first so the nearest pops first.
        for (std::size_t i = 1; i < m; ++i) {
            const StackItem x = kids[i];
            std::size_t j = i;
            while (j > 0 && kids[j - 1].entry > x.entry) {
                kids[j] = kids[j - 1];
                --j;
            }
            kids[j] = x;
        }
        for (std::size_t j = m; j-- > 0;) {
            if (sp >= stack.size()) stack.resize(2 * stack.size());
            stack[sp++] = kids[j];
        }
    }
    return false;
}

/// Walks one mesh tree (object frame). any: stop at the first hit. Returns whether a hit was found.
bool MeshWalk(const CountedTree& tree, const std::vector<Triangle>& tris, const DRay& r, bool any, double& tmax,
              Stats& st) {
    bool hit = false;
    auto leaf = [&](std::uint32_t prim, double& tm) -> bool {
        st.tri++;
        double t = 0.0;
        if (!TriHit(tris[prim], r, tm, t)) return false;
        tm = t;
        hit = true;
        return any;
    };
    static thread_local std::vector<StackItem> ms;  // mesh walks never nest in each other
    std::span<const BoundingBox> none{};
    Walk(ms, tree, none, r, tmax, st, leaf);
    return hit;
}

// ---- scene ------------------------------------------------------------------------------------

struct MeshData {
    std::string name;
    std::vector<Triangle> tris;
    std::vector<BoundingBox> boxes;
    double lo[3] = { 0.0, 0.0, 0.0 };
    double hi[3] = { 0.0, 0.0, 0.0 };
    std::vector<FamilyCandidate> cands;
    bool haveCands = false;
    std::map<std::string, CountedTree> members;  // panel and default trees, built on demand
    std::map<int, CountedTree> joined;            // 75's joined tree per root plane, built on demand
};

struct Inst {
    int mesh = 0;
    double R[3][3]{};
    double RT[3][3]{};
    double T[3]{};
    int plane = -1;  // rule75_sun pick (plane id), -1 = none
    BoundingBox wbox{};
};

struct Scene {
    std::vector<MeshData> meshes;
    std::vector<std::string> panelChoice;  // per mesh: the panel member chosen for arm best_panel
    std::vector<Inst> inst;
    std::vector<BoundingBox> instBoxes;
    std::vector<int> owner;                // mesh whose tree AND triangles an instance uses (swap check)
    CountedTree top;
};

Context MakeCtx(const MeshData& m, const Args& a) {
    Context c;
    c.tris = std::span<const Triangle>{ m.tris };
    c.boxes = std::span<const BoundingBox>{ m.boxes };
    c.args = &a;
    return c;
}

void LoadMeshes(Scene& sc, const std::string& csv) {
    const auto rows = ReadCsv(csv);
    sc.meshes.clear();
    for (std::size_t r = 1; r < rows.size(); ++r) {
        if (rows[r].size() < 3) Fail("meshes csv: short row " + std::to_string(r));
        if (std::stoul(rows[r][0]) != sc.meshes.size()) Fail("meshes csv: ids must be 0..n-1 in order");
        MeshData m;
        m.name = rows[r][1];
        nosp::render::MeshLoadResult mr = nosp::render::LoadObjMesh(rows[r][2]);
        if (!mr.ok || mr.mesh.Empty()) Fail("mesh has no usable triangles: " + rows[r][2]);
        m.tris = mr.mesh.triangles;
        ComputeTriangleBounds(std::span<const Triangle>{ m.tris }, m.boxes);
        for (int a = 0; a < 3; ++a) {
            m.lo[a] = std::numeric_limits<double>::infinity();
            m.hi[a] = -std::numeric_limits<double>::infinity();
        }
        for (const BoundingBox& b : m.boxes) {
            for (int a = 0; a < 3; ++a) {
                m.lo[a] = std::min(m.lo[a], static_cast<double>(Comp(b.min, a)));
                m.hi[a] = std::max(m.hi[a], static_cast<double>(Comp(b.max, a)));
            }
        }
        std::fprintf(stderr, "[x176] mesh %s: %zu triangles\n", m.name.c_str(), m.tris.size());
        sc.meshes.push_back(std::move(m));
    }
    sc.panelChoice.assign(sc.meshes.size(), std::string("bvh-index"));
}

/// A panel member or the default SAH tree, counted with the shadow walk's own Stats only through the walk (the tree
/// itself is an engine export). Built once per mesh.
const CountedTree& Member(MeshData& m, const std::string& name, const Args& a) {
    const auto it = m.members.find(name);
    if (it != m.members.end()) return it->second;
    CountedTree t;
    std::string why;
    if (name == "bvh-index") {
        std::vector<std::uint32_t> all(m.tris.size());
        std::iota(all.begin(), all.end(), 0u);
        const Context c = MakeCtx(m, a);
        if (!BuildBvhIndexOver(c, all, t, why)) Fail("bvh-index: " + why);
    } else {
        ExportInputs in{};
        in.triangles = std::span<const Triangle>{ m.tris };
        in.objectBoxes = std::span<const BoundingBox>{ m.boxes };
        const bool dflt = name == "default-sah";
        in.bucketSize = dflt ? a.sahBucket : 8;  // the other panel members: 72's config A (bucket 8, depth 12)
        in.maxDepth = dflt ? a.sahDepth : 12;
        in.binCount = a.bins;
        in.traversalCost = a.ct;
        in.intersectionCost = a.ci;
        ExportResult r;
        if (name == "default-sah") r = BuildCountedSahTree(in, t);
        else if (name == "tinybvh") r = BuildCountedTinyBvh(in, t);
        else if (name == "rtree") r = BuildCountedRTree(in, t);
        else if (name == "pca-oriented") r = BuildCountedPcaOriented(in, t);
        else if (name == "flatbvh-sah") r = BuildCountedEntrant(static_cast<std::uint16_t>(EntrantId::FlatBvhSah), in, t);
        else Fail("unknown panel member " + name);
        if (!r.ok()) Fail(name + ": " + r.reason);
    }
    std::string vwhy;
    if (!ValidateCountedTree(t, m.tris.size(), &vwhy)) Fail(name + " tree invalid: " + vwhy);
    return m.members.emplace(name, std::move(t)).first->second;
}

/// 75's joined tree for root plane \p plane (the rule as copied). Built once per mesh and plane.
const CountedTree& Joined(MeshData& m, int plane, const Args& a) {
    const auto it = m.joined.find(plane);
    if (it != m.joined.end()) return it->second;
    if (!m.haveCands) {
        m.cands = AxisCandidates(std::span<const Triangle>{ m.tris });
        m.haveCands = true;
        if (m.cands.size() != kPlaneCount) Fail("axis candidates: expected 153");
    }
    const Context c = MakeCtx(m, a);
    CountedTree t;
    PlaneInfo info;
    std::string why;
    const PlaneResult r = BuildJoined(c, m.cands[static_cast<std::size_t>(plane)], t, info, why);
    if (r != PlaneResult::Ok) Fail("plane " + std::to_string(plane) + " did not join: " + why);
    return m.joined.emplace(plane, std::move(t)).first->second;
}

/// The tree an instance uses for an arm. rule75_sun uses the joined tree of its pick; no pick = plain bvh-index.
const CountedTree& TreeFor(Scene& sc, int meshIdx, int arm, int plane, const Args& a) {
    MeshData& m = sc.meshes[static_cast<std::size_t>(meshIdx)];
    switch (arm) {
        case 0: return Member(m, "default-sah", a);
        case 1: return Member(m, "bvh-index", a);
        case 2: return Member(m, sc.panelChoice[static_cast<std::size_t>(meshIdx)], a);
        default: return plane < 0 ? Member(m, "bvh-index", a) : Joined(m, plane, a);
    }
}

void BindTrees(Scene& sc, int arm, const Args& a, std::vector<const CountedTree*>& out) {
    out.assign(sc.inst.size(), nullptr);
    for (std::size_t i = 0; i < sc.inst.size(); ++i) {
        out[i] = &TreeFor(sc, sc.owner[i], arm, sc.inst[i].plane, a);
    }
}

void LoadInstances(Scene& sc, const std::string& csv, const Args& a) {
    const auto rows = ReadCsv(csv);
    sc.inst.clear();
    sc.instBoxes.clear();
    for (std::size_t r = 1; r < rows.size(); ++r) {
        const auto& row = rows[r];
        if (row.size() < 14) Fail("instances csv: short row " + std::to_string(r));
        if (std::stoul(row[0]) != r - 1) Fail("instances csv: ids must be 0..n-1 in order");
        Inst I;
        I.mesh = std::stoi(row[1]);
        if (I.mesh < 0 || static_cast<std::size_t>(I.mesh) >= sc.meshes.size()) Fail("instance mesh id out of range");
        double M[3][4];
        for (int i = 0; i < 3; ++i) {
            for (int j = 0; j < 4; ++j) M[i][j] = Num(row[static_cast<std::size_t>(2 + 4 * i + j)]);
        }
        for (int i = 0; i < 3; ++i) {
            for (int j = 0; j < 3; ++j) {
                I.R[i][j] = M[i][j];
                I.RT[j][i] = M[i][j];
            }
            I.T[i] = M[i][3];
        }
        // Rigid check: R is orthonormal (the inverse is the transpose).
        for (int i = 0; i < 3; ++i) {
            for (int j = 0; j < 3; ++j) {
                double s = 0.0;
                for (int k = 0; k < 3; ++k) s += I.R[i][k] * I.R[j][k];
                if (std::fabs(s - (i == j ? 1.0 : 0.0)) > 1e-9) Fail("instance transform is not a rigid rotation");
            }
        }
        // World box: the eight corners of the mesh box, transformed, then padded outward.
        const MeshData& m = sc.meshes[static_cast<std::size_t>(I.mesh)];
        double wlo[3] = { std::numeric_limits<double>::infinity(), std::numeric_limits<double>::infinity(),
                          std::numeric_limits<double>::infinity() };
        double whi[3] = { -std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity(),
                          -std::numeric_limits<double>::infinity() };
        for (int corner = 0; corner < 8; ++corner) {
            double c[3];
            for (int a2 = 0; a2 < 3; ++a2) c[a2] = ((corner >> a2) & 1) ? m.hi[a2] : m.lo[a2];
            for (int i = 0; i < 3; ++i) {
                const double p = I.R[i][0] * c[0] + I.R[i][1] * c[1] + I.R[i][2] * c[2] + I.T[i];
                wlo[i] = std::min(wlo[i], p);
                whi[i] = std::max(whi[i], p);
            }
        }
        I.wbox.min = Vector3{ static_cast<float>(wlo[0] - 1e-4), static_cast<float>(wlo[1] - 1e-4),
                              static_cast<float>(wlo[2] - 1e-4) };
        I.wbox.max = Vector3{ static_cast<float>(whi[0] + 1e-4), static_cast<float>(whi[1] + 1e-4),
                              static_cast<float>(whi[2] + 1e-4) };
        sc.instBoxes.push_back(I.wbox);
        sc.inst.push_back(I);
    }
    sc.owner.resize(sc.inst.size());
    for (std::size_t i = 0; i < sc.inst.size(); ++i) sc.owner[i] = sc.inst[i].mesh;
    // The top tree: plain bvh-index (75's config B) over the instance boxes, the same in every arm.
    std::vector<Triangle> dummy(sc.inst.size());
    ExportInputs in{};
    in.triangles = std::span<const Triangle>{ dummy };
    in.objectBoxes = std::span<const BoundingBox>{ sc.instBoxes };
    in.bucketSize = 4;
    in.maxDepth = 48;
    in.binCount = a.bins;
    in.traversalCost = a.ct;
    in.intersectionCost = a.ci;
    const ExportResult r = BuildCountedBvhIndex(in, sc.top);
    if (!r.ok()) Fail("top tree: " + r.reason);
    std::string vwhy;
    if (!ValidateCountedTree(sc.top, sc.inst.size(), &vwhy)) Fail("top tree invalid: " + vwhy);
}

/// Instance pick file: instance,plane (plane -1 = none). Rows in instance order.
void LoadPicks(Scene& sc, const std::string& csv) {
    const auto rows = ReadCsv(csv);
    if (rows.size() != sc.inst.size() + 1) Fail("picks csv: one row per instance expected");
    for (std::size_t r = 1; r < rows.size(); ++r) {
        if (std::stoul(rows[r][0]) != r - 1) Fail("picks csv: ids must be in order");
        sc.inst[r - 1].plane = std::stoi(rows[r][1]);
    }
}

void LoadPanelChoice(Scene& sc, const std::string& csv) {
    const auto rows = ReadCsv(csv);  // mesh,member,composite,chosen
    for (std::size_t r = 1; r < rows.size(); ++r) {
        if (rows[r].size() < 4) Fail("panel choice csv: short row");
        if (rows[r][3] == "1") sc.panelChoice[std::stoul(rows[r][0])] = rows[r][1];
    }
}

DRay ToObject(const Inst& I, const DRay& w) {
    const double p[3] = { w.o[0] - I.T[0], w.o[1] - I.T[1], w.o[2] - I.T[2] };
    double o[3], d[3];
    for (int i = 0; i < 3; ++i) {
        o[i] = I.RT[i][0] * p[0] + I.RT[i][1] * p[1] + I.RT[i][2] * p[2];
        d[i] = I.RT[i][0] * w.d[0] + I.RT[i][1] * w.d[1] + I.RT[i][2] * w.d[2];
    }
    return MakeRay(o, d);
}

struct Outcome {
    Stats top;
    Stats mesh;
    bool occluded = false;
    double tHit = -1.0;
};

/// One ray through the two-level scene. any: stop at the first occluder; else the closest hit.
Outcome Trace(Scene& sc, const std::vector<const CountedTree*>& trees, const DRay& w, bool any) {
    Outcome out;
    double tmax = std::numeric_limits<double>::infinity();
    auto leaf = [&](std::uint32_t i, double& tm) -> bool {
        const DRay r = ToObject(sc.inst[i], w);
        double tloc = tm;
        const bool hit = MeshWalk(*trees[i], sc.meshes[static_cast<std::size_t>(sc.owner[i])].tris, r, any, tloc,
                                  out.mesh);
        if (!hit) return false;
        if (any) return true;
        tm = tloc;
        return false;
    };
    std::span<const BoundingBox> prim{ sc.instBoxes };
    static thread_local std::vector<StackItem> ts;  // the top walk
    out.occluded = Walk(ts, sc.top, prim, w, tmax, out.top, leaf);
    if (!any && std::isfinite(tmax)) out.tHit = tmax;
    return out;
}

/// Number of instance boxes the top tree reports hit (box tests counted by the walk; this is the hit count only).
std::uint32_t BoxHits(Scene& sc, const DRay& w) {
    Stats s;
    double tmax = std::numeric_limits<double>::infinity();
    std::uint32_t n = 0;
    std::span<const BoundingBox> prim{ sc.instBoxes };
    std::vector<StackItem> ts;
    Walk(ts, sc.top, prim, w, tmax, s, [&](std::uint32_t, double&) -> bool {
        ++n;
        return false;
    });
    return n;
}

std::uint32_t TBits(double t) {
    const float f = t >= 0.0 ? static_cast<float>(t) : -1.0f;
    std::uint32_t u = 0;
    std::memcpy(&u, &f, sizeof(u));
    return u;
}

// ---- modes ------------------------------------------------------------------------------------

int RunDump(const Opts& o) {
    Scene sc;
    LoadMeshes(sc, o.get("meshes"));
    const std::string dir = o.get("out-dir");
    for (const MeshData& m : sc.meshes) {
        std::vector<double> v;
        v.reserve(m.tris.size() * 9);
        for (const Triangle& t : m.tris) {
            v.insert(v.end(), { t.v0.x, t.v0.y, t.v0.z, t.v1.x, t.v1.y, t.v1.z, t.v2.x, t.v2.y, t.v2.z });
        }
        WriteBytes(dir + "/" + m.name + "_tris.f64", v.data(), v.size() * sizeof(double));
        std::fprintf(stderr, "[x176] dumped %s: %zu triangles\n", m.name.c_str(), m.tris.size());
    }
    return 0;
}

int RunSahFit(const Opts& o) {
    // Engine counts (TraverseCountedTree), as idea 75's TraceView: the same convention as the 75 rule's costs.
    const std::string posesPath = o.get("poses");
    const std::string meshPath = o.get("mesh");
    const std::uint32_t rays = static_cast<std::uint32_t>(Num(o.get("rays")));
    std::vector<nosp::camera::OrbitPose> poses;
    std::string poseErr;
    if (!ReadPosesCsv(posesPath, poses, poseErr) || poses.empty()) Fail("cannot read poses: " + poseErr);
    nosp::render::MeshLoadResult mr = nosp::render::LoadObjMesh(meshPath);
    if (!mr.ok || mr.mesh.Empty()) Fail("mesh has no usable triangles: " + meshPath);
    MeshData m;
    m.name = "fit";
    m.tris = mr.mesh.triangles;
    ComputeTriangleBounds(std::span<const Triangle>{ m.tris }, m.boxes);
    Args a;
    a.sahBucket = static_cast<std::size_t>(Num(o.getOr("bucket", "4")));
    a.sahDepth = static_cast<std::size_t>(Num(o.getOr("depth", "48")));
    const CountedTree& sah = Member(m, "default-sah", a);
    CountedScratch scratch;
    scratch.Reserve(sah);
    if (!scratch.IsReservedFor(sah)) Fail("scratch not reserved");
    std::string csv = "view,sah_composite\n";
    char buf[96];
    for (std::size_t v = 0; v < poses.size(); ++v) {
        std::vector<Ray> grid;
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(poses[v].camera, rays, 1.0f, grid, 0);
        const double c = TraceView(sah, std::span<const Triangle>{ m.tris }, grid, scratch, a.ct, a.ci);
        std::snprintf(buf, sizeof(buf), "%zu,%.17g\n", v, c);
        csv += buf;
    }
    WriteBytes(o.get("out"), csv.data(), csv.size());
    std::fprintf(stderr, "[x176] sah-fit: %zu views, %u x %u rays\n", poses.size(), rays, rays);
    return 0;
}

int RunPanelSelect(const Opts& o) {
    Scene sc;
    LoadMeshes(sc, o.get("meshes"));
    const std::vector<double> rows = ReadF64(o.get("panel-rays"));  // 8 doubles: mesh, kind, o3, d3
    if (rows.size() % 8 != 0) Fail("panel rays: 8 doubles per row");
    Args a;
    std::string csv = "mesh,member,composite,chosen\n";
    char buf[160];
    for (std::size_t mi = 0; mi < sc.meshes.size(); ++mi) {
        MeshData& m = sc.meshes[mi];
        double best = std::numeric_limits<double>::infinity();
        std::string bestName;
        std::vector<std::pair<std::string, double>> scores;
        for (int p = 0; p < kPanelCount; ++p) {
            const std::string name = kPanelName[p];
            const CountedTree& tree = Member(m, name, a);
            Stats st;
            for (std::size_t r = 0; r < rows.size(); r += 8) {
                if (static_cast<std::size_t>(rows[r]) != mi) continue;
                const double o3[3] = { rows[r + 2], rows[r + 3], rows[r + 4] };
                const double d3[3] = { rows[r + 5], rows[r + 6], rows[r + 7] };
                double tmax = std::numeric_limits<double>::infinity();
                MeshWalk(tree, m.tris, MakeRay(o3, d3), true, tmax, st);
            }
            const double comp = a.ct * static_cast<double>(st.box) + a.ci * static_cast<double>(st.tri);
            scores.emplace_back(name, comp);
            if (comp < best) {
                best = comp;
                bestName = name;
            }
        }
        for (const auto& s : scores) {
            std::snprintf(buf, sizeof(buf), "%zu,%s,%.17g,%d\n", mi, s.first.c_str(), s.second,
                          s.first == bestName ? 1 : 0);
            csv += buf;
        }
        std::fprintf(stderr, "[x176] panel %s: best %s\n", m.name.c_str(), bestName.c_str());
    }
    WriteBytes(o.get("out"), csv.data(), csv.size());
    return 0;
}

/// One case: rays (7 doubles: kind, origin, direction), instances, picks. Writes 4 arms x 12 words + 1 box-hit word
/// per ray (49 uint32 per ray) and returns the arm mismatch counts.
struct Mismatch {
    std::uint64_t occ = 0;
    std::uint64_t tval = 0;
    std::uint64_t boxBrute = 0;
};

Mismatch RunCase(Scene& sc, const Args& a, const std::string& name, const std::string& raysPath,
                 const std::string& outDir, bool writeOut) {
    const std::vector<double> rays = ReadF64(raysPath);
    if (rays.size() % 7 != 0) Fail("rays file: 7 doubles per row");
    const std::size_t n = rays.size() / 7;
    std::vector<std::vector<const CountedTree*>> trees(kArms);
    for (int arm = 0; arm < kArms; ++arm) BindTrees(sc, arm, a, trees[static_cast<std::size_t>(arm)]);
    std::vector<std::uint32_t> rec;
    if (writeOut) rec.reserve(n * (kArms * kRecWords + 1));
    Mismatch mm;
    const double t0 = Now();
    for (std::size_t r = 0; r < n; ++r) {
        const double* row = &rays[r * 7];
        const double o[3] = { row[1], row[2], row[3] };
        const double d[3] = { row[4], row[5], row[6] };
        const DRay w = MakeRay(o, d);
        bool occ[kArms];
        std::uint64_t tb[kArms];
        for (int arm = 0; arm < kArms; ++arm) {
            const Outcome an = Trace(sc, trees[static_cast<std::size_t>(arm)], w, true);
            const Outcome cl = Trace(sc, trees[static_cast<std::size_t>(arm)], w, false);
            occ[arm] = an.occluded;
            tb[arm] = TBits(cl.tHit);
            if (writeOut) {
                rec.insert(rec.end(), { static_cast<std::uint32_t>(an.top.box), static_cast<std::uint32_t>(an.top.visits),
                                        static_cast<std::uint32_t>(an.mesh.box), static_cast<std::uint32_t>(an.mesh.visits),
                                        static_cast<std::uint32_t>(an.mesh.tri), an.occluded ? 1u : 0u,
                                        static_cast<std::uint32_t>(cl.top.box), static_cast<std::uint32_t>(cl.top.visits),
                                        static_cast<std::uint32_t>(cl.mesh.box), static_cast<std::uint32_t>(cl.mesh.visits),
                                        static_cast<std::uint32_t>(cl.mesh.tri), TBits(cl.tHit) });
            }
        }
        const std::uint32_t bh = BoxHits(sc, w);
        if (writeOut) rec.push_back(bh);
        for (int arm = 1; arm < kArms; ++arm) {
            if (occ[arm] != occ[0]) mm.occ++;
            if (tb[arm] != tb[0]) mm.tval++;
        }
    }
    if (writeOut) WriteBytes(outDir + "/" + name + "_counts.u32", rec.data(), rec.size() * sizeof(std::uint32_t));
    std::fprintf(stderr, "[x176] case %s: %zu rays, %zu instances, %.1f s\n", name.c_str(), n, sc.inst.size(),
                 Now() - t0);
    return mm;
}

int RunCount(const Opts& o) {
    Scene sc;
    Args a;
    LoadMeshes(sc, o.get("meshes"));
    LoadPanelChoice(sc, o.get("panel-choice"));
    const auto cases = ReadCsv(o.get("cases"));  // case,instances,rays,picks
    const std::string outDir = o.get("out-dir");
    std::uint64_t total = 0;
    for (std::size_t r = 1; r < cases.size(); ++r) {
        const auto& c = cases[r];
        if (c.size() < 4) Fail("cases csv: short row");
        LoadInstances(sc, c[1], a);
        LoadPicks(sc, c[3]);
        const Mismatch mm = RunCase(sc, a, c[0], c[2], outDir, true);
        total += mm.occ + mm.tval;
        std::printf("case %s instances %zu arm_mismatch_occluded %llu arm_mismatch_closest_t %llu\n", c[0].c_str(),
                    sc.inst.size(), static_cast<unsigned long long>(mm.occ), static_cast<unsigned long long>(mm.tval));
        std::fflush(stdout);
    }
    return total == 0 ? 0 : 2;
}

int RunSelfCheck(const Opts& o) {
    Scene sc;
    Args a;
    LoadMeshes(sc, o.get("meshes"));
    LoadPanelChoice(sc, o.get("panel-choice"));
    const auto rowsCase = ReadCsv(o.get("case-row"));  // case,instances,rays,picks
    if (rowsCase.size() < 2 || rowsCase[1].size() < 4) Fail("case-row: one case row expected");
    const auto& c = rowsCase[1];
    LoadInstances(sc, c[1], a);
    LoadPicks(sc, c[3]);
    int failures = 0;

    // 1. Every arm gives the same occlusion and the same closest t on every ray.
    const Mismatch mm = RunCase(sc, a, "selfcheck", c[2], o.get("out-dir"), false);
    std::printf("arms: occluded mismatches %llu, closest-t mismatches %llu\n",
                static_cast<unsigned long long>(mm.occ), static_cast<unsigned long long>(mm.tval));
    if (mm.occ != 0 || mm.tval != 0) ++failures;

    // 2. Top tree visits the same instance boxes as a brute-force box test.
    const std::vector<double> rays = ReadF64(c[2]);
    const std::size_t n = rays.size() / 7;
    std::uint64_t boxBad = 0, occTotal = 0, hitTotal = 0;
    std::vector<const CountedTree*> base(sc.inst.size());
    BindTrees(sc, 1, a, base);
    for (std::size_t r = 0; r < n; ++r) {
        const double* row = &rays[r * 7];
        const DRay w = MakeRay(&row[1], &row[4]);
        std::uint32_t brute = 0;
        for (const BoundingBox& b : sc.instBoxes) {
            double e = 0.0;
            double tmax = std::numeric_limits<double>::infinity();
            if (SlabHit(b, w, tmax, e)) ++brute;
        }
        if (brute != BoxHits(sc, w)) ++boxBad;
        hitTotal += brute > 0 ? 1 : 0;
        occTotal += Trace(sc, base, w, true).occluded ? 1 : 0;
    }
    std::printf("top tree vs brute force instance boxes: differing rays %llu of %zu (rays hitting any box %llu, "
                "occluded %llu)\n",
                static_cast<unsigned long long>(boxBad), n, static_cast<unsigned long long>(hitTotal),
                static_cast<unsigned long long>(occTotal));
    if (boxBad != 0) ++failures;

    // 3. Mixed-mesh: swap the tree and triangles of two instances whose meshes differ; count the changed occlusions.
    std::size_t first = 0, other = sc.inst.size();
    for (std::size_t j = 1; j < sc.inst.size(); ++j) {
        if (sc.inst[j].mesh != sc.inst[0].mesh) { other = j; break; }
    }
    if (other < sc.inst.size()) {
        std::vector<bool> before(n);
        for (std::size_t r = 0; r < n; ++r) {
            const double* row = &rays[r * 7];
            before[r] = Trace(sc, base, MakeRay(&row[1], &row[4]), true).occluded;
        }
        std::swap(sc.owner[first], sc.owner[other]);
        BindTrees(sc, 1, a, base);
        std::uint64_t changed = 0;
        for (std::size_t r = 0; r < n; ++r) {
            const double* row = &rays[r * 7];
            if (Trace(sc, base, MakeRay(&row[1], &row[4]), true).occluded != before[r]) ++changed;
        }
        std::swap(sc.owner[first], sc.owner[other]);
        BindTrees(sc, 1, a, base);
        std::printf("mixed-mesh swap (instances %zu and %zu, meshes %d and %d): occlusions changed on %llu of %zu rays; "
                    "restored\n", first, other, sc.inst[first].mesh, sc.inst[other].mesh,
                    static_cast<unsigned long long>(changed), n);
        if (changed == 0) ++failures;
    } else {
        std::printf("mixed-mesh swap: skipped (all instances share one mesh)\n");
    }

    // 4. Rigid transform round trip: world -> object -> world.
    double maxErr = 0.0;
    std::uint64_t seed = 12345u;
    auto rnd = [&seed]() {
        seed = seed * 6364136223846793005ull + 1442695040888963407ull;
        return static_cast<double>(seed >> 11) / 9007199254740992.0;
    };
    for (const Inst& I : sc.inst) {
        for (int k = 0; k < 200; ++k) {
            const double pw[3] = { rnd() * 20.0 - 10.0, rnd() * 20.0 - 10.0, rnd() * 20.0 - 10.0 };
            const double p[3] = { pw[0] - I.T[0], pw[1] - I.T[1], pw[2] - I.T[2] };
            double po[3];
            for (int i = 0; i < 3; ++i) po[i] = I.RT[i][0] * p[0] + I.RT[i][1] * p[1] + I.RT[i][2] * p[2];
            for (int i = 0; i < 3; ++i) {
                const double back = I.R[i][0] * po[0] + I.R[i][1] * po[1] + I.R[i][2] * po[2] + I.T[i];
                maxErr = std::max(maxErr, std::fabs(back - pw[i]));
            }
        }
    }
    std::printf("rigid round trip: max error %.3g over %zu instances x 200 points\n", maxErr, sc.inst.size());
    if (!(maxErr < 1e-12)) ++failures;

    std::printf("self-check failures: %d\n", failures);
    return failures == 0 ? 0 : 3;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const Opts o = ParseOpts(argc, argv);
        if (o.has("dump")) return RunDump(o);
        if (o.has("sah-fit")) return RunSahFit(o);
        if (o.has("panel-select")) return RunPanelSelect(o);
        if (o.has("count")) return RunCount(o);
        if (o.has("self-check")) return RunSelfCheck(o);
        std::fprintf(stderr, "usage: see the header of nosp_x176_shadow.cpp\n");
        return 1;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[x176] FAILED: %s\n", e.what());
        return 2;
    }
}
