// nosp_x197_count - idea 197 (curved surface traversal cutoff), step 1: the count. UNTIMED.
//
//   nosp_x197_count --mesh OBJ --views CSV [--fov-scale S] [--res N] [--tmax FILE:LABEL:TILES]...
//                   [--hits-out FILE] [--hitcell-out FILE] [--bucket N] [--threads N] --out CSV
//                   [--shadow-lights A,B,C;A,B,C;... --shadow-out FILE [--shadow-res N] [--shadow-tiles T]
//                    [--shadow-margin M] [--shadow-eps E]]
//   nosp_x197_count --self-check [--mesh OBJ] [--bucket N]
//
// Rays: one primary ray per pixel of an N x N grid per view. Pixel centres, origin at the eye, unit direction,
// vertical field of view min(fovy * S, 120) degrees, square image. The tool builds its own grid because
// nosp::camera::ViewpointMetricProfiler::GenerateRayGrid clamps the resolution to [16, 128] and this count uses 256.
// Camera basis: f = normalize(target - eye), r = normalize(cross(f, up)), u = cross(r, f); row 0 is the top of the image.
//
// Tree: BuildCountedBvhIndex over every triangle (bucket = --bucket, bins 16, maxDepth 48, traversal cost 1.0,
// intersection cost 1.2), the same build as idea 75's tool. Cells are NOT tree nodes: a cell is the 64-triangle cluster
// of TriangleClusterSet (the one idea 183's labels use), read through ClusterOfTriangle() for the hit triangle.
//
// Arms per ray: none (no limit) is traced once. Each --tmax FILE:LABEL:TILES adds one limited arm, traced in the same
// pass. The file is float32, views x T x T, row-major, T = TILES, row 0 = top; a limit of 0 means the ray is not traced.
// The pixel's tile is (px * T / N, py * T / N). The label names the arm in the output (labels are unique; "none" is
// reserved). FILE may contain colons (Windows drive letters): LABEL and TILES are the last two colon fields.
//   hits lost     a hit of the unlimited trace that the limited trace misses
//   hits changed  both traces hit, but with another primitive or another t (or a miss became a hit)
//
// Output CSV: view,arm,ray_kind,rays,box_tests,tri_tests,hits_lost,hits_changed
//   view      row number of the view in the views file (0-based)
//   arm       none, or the LABEL of a --tmax argument
//   ray_kind  hit or miss, by the UNLIMITED trace
// --hits-out:    float32 views x N x N, the unlimited hit's ray parameter or -1
// --hitcell-out: int32 views x N x N, the cluster of the unlimited hit's triangle or -1
// stderr always prints "clusters=<n>" (the cells of the mesh; the flow checks it against the held units file).
// Shadow rays (added 2026-11-27 on the owner's word; the rows above are unchanged, the shadow rows go to --shadow-out):
//   for each pixel whose primary ray hits, one any-hit ray from the hit point toward each light. The hit point is
//   pushed off the surface by shadow-eps x half diagonal along the normal, on the light's side.
//   Lights are directions in the view frame: A = right, B = up, C = toward the viewer (C > 0 lights the visible side).
//   Surface normals are oriented toward the camera; a hit whose camera-facing normal has Dot(n, toLight) <= 0 is
//   back-facing to that light: it is not counted in any arm and is tallied in the backfacing column.
//   Directional lights: the light side is an orthographic grid over the mesh box (--shadow-res, --shadow-tiles); s is the
//   depth along the light direction. Best possible: a tile's limit is the deepest EXACTLY LIT origin of this view in the
//   tile (a tile with none declares all its points). Control: nothing declared (equals the baseline).
//   Point lights: best possible is the cell rule in the point rows below; control declares nothing.
//   A point that is not declared in shadow runs the any-hit walk, so its arm answer is the exact answer.
//   The any-hit walk visits the near child first at two-child nodes (the primary walk's order).
//   The learned-surface arm from the light is not produced (see the README: blocked).
//
// Shadow CSV: view,light,arm,rays,in_shadow,box_tests,tri_tests,declared_shadow,false_shadow,missed_shadow,light_kind,light_view,backfacing
//   backfacing    hit points of this view back-facing to this light (every arm row of the light carries the same count;
//                 these points are not in rays, in_shadow or any arm)
//   light_kind    directional (light_view -1) or point_at_eye (light_view = the view whose recorded eye the light stands at;
//                 the light stands at the eye of view (view + offset) mod V; --point-offsets, one --point-kept FILE:LABEL per
//                 model seed: uint8 views x cells, 1 = kept from that eye). Point arms: any_hit_no_limit,
//                 surface_from_light_<label>, best_possible_from_light, control_all_cells_from_light.
//                 A point light's shadow ray ends at the light (any occluder beyond it does not count).
//   cell          the cell of a hit point is ClusterOfTriangle of its triangle: the same ids as the units file and the masks
//   rays          shadow rays cast (hit pixels, one per light)
//   in_shadow     exact: the any-hit walk found an occluder
//   declared_shadow  the arm declared the point in shadow (zero traversal)
//   false_shadow     declared in shadow but exactly lit
//   missed_shadow    answered lit but exactly in shadow (zero by construction: an undeclared point runs the walk)
//
// Exit codes: 0 ok, 1 usage, 2 failure.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <limits>
#include <mutex>
#include <span>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

using namespace nosp::spatial;

namespace {

constexpr float kPi = 3.14159265358979f;
constexpr float kFovCapDeg = 120.0f;
constexpr float kInfT = 1.0e30f;
constexpr std::size_t kKinds = 2;  // 0 = hit, 1 = miss (by the unlimited trace)

struct LimitSpec {
    std::string file;
    std::string label;
    std::uint32_t tiles = 0;
};

struct Args {
    std::string meshPath;
    std::string viewsPath;
    std::vector<LimitSpec> limits;
    std::string hitsPath;
    std::string hitcellPath;
    std::string outPath;
    float fovScale = 1.0f;
    std::uint32_t res = 256;
    std::uint32_t bucket = 4;
    std::uint32_t threads = 1;
    bool selfCheck = false;
    std::string shadowLights;     // "A,B,C;A,B,C;..." in the view frame
    std::string shadowPath;       // --shadow-out CSV (empty: no shadow rays)
    std::uint32_t shadowRes = 256;
    std::uint32_t shadowTiles = 16;
    float shadowMargin = 1.0f;    // cell radii, the control arm
    float shadowEps = 1.0e-4f;    // relative to the mesh half diagonal
    std::string pointOffsets;             // "O1,O2,..." : point light p of view v is the eye of view (v + O_p) mod V
    std::vector<std::string> pointKept;   // "FILE:LABEL" per model seed: views x cells, uint8 (1 = kept from that eye)
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x197_count --mesh OBJ --views CSV [--fov-scale S] [--res N] [--tmax FILE:LABEL:TILES]...\n"
                 "                       [--hits-out FILE] [--hitcell-out FILE] [--bucket N] [--threads N] --out CSV\n"
                 "                       [--shadow-lights A,B,C;... --shadow-out FILE [--shadow-res N] [--shadow-tiles T]\n"
                 "                        [--shadow-margin M] [--shadow-eps E]]\n"
                 "                       [--point-offsets O1,O2,... --point-kept FILE:LABEL ...]\n"
                 "       nosp_x197_count --self-check [--mesh OBJ] [--bucket N]\n");
}

bool ParseU32(const std::string& s, std::uint32_t& out) {
    if (s.empty()) return false;
    char* end = nullptr;
    const unsigned long v = std::strtoul(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v > 0xFFFFFFFFul) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseF(const std::string& s, float& out) {
    char* end = nullptr;
    const float v = std::strtof(s.c_str(), &end);
    if (end == s.c_str() || *end != '\0') return false;
    out = v;
    return true;
}

/// FILE:LABEL:TILES. LABEL and TILES are the last two colon fields, so FILE may hold a drive letter.
bool ParseLimit(const std::string& text, LimitSpec& out) {
    const std::size_t c2 = text.rfind(':');
    if (c2 == std::string::npos || c2 == 0) return false;
    const std::size_t c1 = text.rfind(':', c2 - 1);
    if (c1 == std::string::npos || c1 == 0) return false;
    out.file = text.substr(0, c1);
    out.label = text.substr(c1 + 1, c2 - c1 - 1);
    return ParseU32(text.substr(c2 + 1), out.tiles) && !out.label.empty() && out.label != "none" && out.tiles > 0 &&
           !out.file.empty();
}

bool ParseArgs(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--self-check") {
            a.selfCheck = true;
            continue;
        }
        if (i + 1 >= argc) return false;
        const std::string v = argv[++i];
        std::uint32_t u = 0;
        float f = 0.0f;
        if (arg == "--mesh") a.meshPath = v;
        else if (arg == "--views") a.viewsPath = v;
        else if (arg == "--hits-out") a.hitsPath = v;
        else if (arg == "--hitcell-out") a.hitcellPath = v;
        else if (arg == "--out") a.outPath = v;
        else if (arg == "--tmax") {
            LimitSpec spec;
            if (!ParseLimit(v, spec)) return false;
            for (const LimitSpec& other : a.limits) {
                if (other.label == spec.label) return false;  // labels are unique
            }
            a.limits.push_back(spec);
        }
        else if (arg == "--shadow-lights") a.shadowLights = v;
        else if (arg == "--shadow-out") a.shadowPath = v;
        else if (arg == "--shadow-res") { if (!ParseU32(v, u) || u == 0 || u > 1024) return false; a.shadowRes = u; }
        else if (arg == "--shadow-tiles") { if (!ParseU32(v, u) || u == 0) return false; a.shadowTiles = u; }
        else if (arg == "--shadow-margin") { if (!ParseF(v, f) || f < 0.0f) return false; a.shadowMargin = f; }
        else if (arg == "--shadow-eps") { if (!ParseF(v, f) || f <= 0.0f) return false; a.shadowEps = f; }
        else if (arg == "--point-offsets") a.pointOffsets = v;
        else if (arg == "--point-kept") a.pointKept.push_back(v);
        else if (arg == "--fov-scale") { if (!ParseF(v, f) || f <= 0.0f) return false; a.fovScale = f; }
        else if (arg == "--res") { if (!ParseU32(v, u) || u == 0 || u > 1024) return false; a.res = u; }
        else if (arg == "--bucket") { if (!ParseU32(v, u) || u == 0) return false; a.bucket = u; }
        else if (arg == "--threads") { if (!ParseU32(v, u) || u == 0) return false; a.threads = u; }
        else return false;
    }
    if (a.selfCheck) return true;
    if (a.meshPath.empty() || a.viewsPath.empty() || a.outPath.empty()) return false;
    for (const LimitSpec& spec : a.limits) {
        if (a.res % spec.tiles != 0) return false;  // tiles are whole pixel blocks
    }
    const bool anyShadow = !a.shadowLights.empty() || !a.shadowPath.empty() || !a.pointOffsets.empty() || !a.pointKept.empty();
    if (anyShadow) {
        if (a.shadowPath.empty()) return false;                                   // the shadow CSV is required
        if (a.shadowLights.empty() && a.pointOffsets.empty()) return false;       // at least one light kind
        if (a.pointOffsets.empty() != a.pointKept.empty()) return false;          // point lights need offsets and masks
        if (a.shadowRes % a.shadowTiles != 0) return false;                       // light tiles are whole pixel blocks
    }
    return true;
}

// ---- small vector helpers (no raylib operators) ---------------------------------------------------------------------

struct V3 {
    float x, y, z;
};

V3 Add(V3 a, V3 b) { return { a.x + b.x, a.y + b.y, a.z + b.z }; }
V3 Sub(V3 a, V3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
V3 Scale(V3 a, float s) { return { a.x * s, a.y * s, a.z * s }; }
V3 Cross(V3 a, V3 b) { return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; }
float Len(V3 a) { return std::sqrt(a.x * a.x + a.y * a.y + a.z * a.z); }
V3 Norm(V3 a) {
    const float l = Len(a);
    if (l <= 0.0f) throw std::runtime_error("zero-length camera vector");
    return Scale(a, 1.0f / l);
}
float Dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
V3 FromVec(const Vector3& p) { return { p.x, p.y, p.z }; }

/// Box of every triangle vertex.
void MeshBounds(std::span<const Triangle> tris, V3& lo, V3& hi) {
    lo = { 1e30f, 1e30f, 1e30f };
    hi = { -1e30f, -1e30f, -1e30f };
    for (const Triangle& tri : tris) {
        for (const Vector3& p : { tri.v0, tri.v1, tri.v2 }) {
            lo = { std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z) };
            hi = { std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z) };
        }
    }
}

/// "A,B,C;A,B,C;..." (one light per ';'). A light along the view axis (A = B = 0) is refused.
std::vector<V3> ParseLights(const std::string& text) {
    std::vector<V3> out;
    std::stringstream all(text);
    std::string item;
    while (std::getline(all, item, ';')) {
        std::vector<float> p;
        std::stringstream one(item);
        std::string num;
        while (std::getline(one, num, ',')) p.push_back(std::strtof(num.c_str(), nullptr));
        if (p.size() != 3) throw std::runtime_error("--shadow-lights: each light is A,B,C");
        if (p[0] == 0.0f && p[1] == 0.0f) throw std::runtime_error("--shadow-lights: a light must not lie along the view axis");
        out.push_back(V3{ p[0], p[1], p[2] });
    }
    if (out.empty()) throw std::runtime_error("--shadow-lights: no light");
    return out;
}

// ---- views and rays -------------------------------------------------------------------------------------------------

struct View {
    V3 eye;
    V3 target;
    V3 up;
    float fovy;
};

/// The views file: index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy (the engine's poses.csv columns, as idea 179 reads them).
std::vector<View> ReadViews(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("cannot open views " + path);
    std::vector<View> out;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#' || line[0] == 'i') continue;
        std::vector<float> v;
        std::stringstream ss(line);
        std::string item;
        while (std::getline(ss, item, ',')) v.push_back(std::strtof(item.c_str(), nullptr));
        if (v.size() < 11) throw std::runtime_error("bad view line in " + path + ": " + line);
        View w{};
        w.eye = { v[1], v[2], v[3] };
        w.target = { v[4], v[5], v[6] };
        w.up = { v[7], v[8], v[9] };
        w.fovy = v[10];
        out.push_back(w);
    }
    if (out.empty()) throw std::runtime_error("no views in " + path);
    return out;
}

struct Basis {
    V3 eye;
    V3 f;
    V3 r;
    V3 u;
    float tanHalf;
};

Basis MakeBasis(const View& v, float fovScale) {
    Basis b{};
    b.eye = v.eye;
    b.f = Norm(Sub(v.target, v.eye));
    b.r = Norm(Cross(b.f, Norm(v.up)));
    b.u = Cross(b.r, b.f);
    const float fov = std::min(v.fovy * fovScale, kFovCapDeg);
    b.tanHalf = std::tan(fov * kPi / 360.0f);
    return b;
}

Ray PixelRay(const Basis& b, std::uint32_t px, std::uint32_t py, std::uint32_t res) {
    const float nx = (static_cast<float>(px) + 0.5f) / static_cast<float>(res) * 2.0f - 1.0f;
    const float ny = 1.0f - (static_cast<float>(py) + 0.5f) / static_cast<float>(res) * 2.0f;
    const V3 d = Norm(Add(b.f, Add(Scale(b.r, nx * b.tanHalf), Scale(b.u, ny * b.tanHalf))));
    Ray ray{};
    ray.position = Vector3{ b.eye.x, b.eye.y, b.eye.z };
    ray.direction = Vector3{ d.x, d.y, d.z };
    return ray;
}

// ---- tree and clusters ----------------------------------------------------------------------------------------------

CountedTree BuildTree(std::span<const Triangle> tris, std::uint32_t bucket) {
    std::vector<BoundingBox> boxes;
    ComputeTriangleBounds(tris, boxes);
    ExportInputs in{};
    in.triangles = tris;
    in.objectBoxes = boxes;
    in.bucketSize = bucket;
    in.maxDepth = 48;
    in.binCount = 16;
    in.traversalCost = 1.0f;
    in.intersectionCost = 1.2f;
    CountedTree tree;
    const ExportResult r = BuildCountedBvhIndex(in, tree);
    if (!r.ok()) throw std::runtime_error("BuildCountedBvhIndex: " + r.reason);
    std::string why;
    if (!ValidateCountedTree(tree, tris.size(), &why)) throw std::runtime_error("ValidateCountedTree: " + why);
    return tree;
}

// ---- shadow rays (added 2026-11-27 on the owner's word; the primary-ray rows are unchanged) -----------------------------

// ---- centroid hash (the value idea 179's units_hash gives for the same centroids) -----------------------------------------

/// Reflected CRC-32 (polynomial 0xEDB88320, initial and final xor 0xFFFFFFFF): the value zlib.crc32 gives.
std::uint32_t Crc32(const unsigned char* data, std::size_t count) {
    std::uint32_t crc = 0xFFFFFFFFu;
    for (std::size_t i = 0; i < count; ++i) {
        crc ^= data[i];
        for (int bit = 0; bit < 8; ++bit) {
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
        }
    }
    return crc ^ 0xFFFFFFFFu;
}

/// crc32 of the cluster centroids in cluster order, as float32 x, y, z per cluster (little-endian, the layout of the units
/// file's centroid column: units_hash = crc32 of np.ascontiguousarray(centroids, "<f4").tobytes()).
std::uint32_t CentroidCrc(std::span<const Cluster> clusters) {
    std::vector<float> flat;
    flat.reserve(clusters.size() * 3);
    for (const Cluster& cl : clusters) {
        flat.push_back(cl.centroid.x);
        flat.push_back(cl.centroid.y);
        flat.push_back(cl.centroid.z);
    }
    return Crc32(reinterpret_cast<const unsigned char*>(flat.data()), flat.size() * sizeof(float));
}

// ---- shadow rays (added 2026-11-27 on the owner's word; the primary-ray rows are unchanged) -----------------------------

constexpr std::size_t kShadowArms = 3;  // any_hit_no_limit, best_possible_from_light, control_all_cells_from_light

/// One shadow arm's counts for one view and light.
struct ShadowCell {
    std::uint64_t rays = 0;          // shadow rays (hit pixels)
    std::uint64_t inShadow = 0;      // exact: the any-hit walk found an occluder
    std::uint64_t box = 0;           // box tests of the walks the arm ran (zero for declared points)
    std::uint64_t tri = 0;           // triangle tests of the walks the arm ran
    std::uint64_t declared = 0;      // declared in shadow with zero traversal
    std::uint64_t falseShadow = 0;   // declared in shadow, exactly lit
    std::uint64_t missedShadow = 0;  // answered lit, exactly in shadow (zero by construction)
    std::uint64_t backfacing = 0;    // hit points back-facing to this light: not counted in any arm (set on every arm)
};

/// Outcome of the any-hit walk: stops at the first triangle with t >= 0.
struct AnyHit {
    bool hit = false;
    std::uint32_t box = 0;
    std::uint32_t tri = 0;
};

/// Any-hit walk of a CountedTree (no ordering, no closest hit). A hit counts only for t <= tMax (a point light's distance;
/// kInfT for a directional light). Bounded: each node is pushed at most once in a walk of a valid tree, and the reserved
/// stack is checked before every push (an overflow throws, it never undercounts).
AnyHit AnyHitWalk(const CountedTree& tree, std::span<const Triangle> tris, const Ray& ray, CountedScratch& scratch,
                  float tMax) {
    AnyHit out{};
    if (tree.nodes.empty()) return out;
    auto& stack = scratch.stack;
    const std::size_t cap = stack.size();
    if (cap == 0) throw std::runtime_error("any-hit walk: scratch is not reserved");
    const Vector3 invDir = { 1.0f / ray.direction.x, 1.0f / ray.direction.y, 1.0f / ray.direction.z };
    std::size_t sp = 0;
    stack[sp++] = 0;
    while (sp > 0) {
        const std::uint32_t idx = stack[--sp];
        if (idx >= tree.nodes.size()) continue;
        const CountedNode& node = tree.nodes[idx];
        ++out.box;
        if (nosp::spatial::detail::SlabTestInv(node.box, ray, invDir, tMax) < 0.0f) continue;
        if (node.childCount == 0) {
            for (std::uint32_t k = 0; k < node.primCount; ++k) {
                const std::uint32_t slot = node.firstPrim + k;
                if (slot >= tree.primIndices.size()) break;
                const std::uint32_t prim = tree.primIndices[slot];
                if (prim >= tris.size()) continue;
                ++out.tri;
                const float t = nosp::spatial::detail::TriIntersect(tris[prim], ray);
                if (t >= 0.0f && t <= tMax) {
                    out.hit = true;
                    return out;
                }
            }
            continue;
        }
        const std::uint32_t first = node.firstChild;
        const std::uint32_t avail = first < tree.nodes.size() ? static_cast<std::uint32_t>(tree.nodes.size() - first) : 0u;
        const std::uint32_t n = std::min<std::uint32_t>(node.childCount, avail);
        if (sp + n > cap) throw std::runtime_error("any-hit walk: stack too small for the tree");
        if (n == 2) {
            // Two children: the near one first, ordered as the primary walk orders them (push far, then near).
            const std::uint32_t nearIdx = nosp::spatial::detail::NearIsFirstChild(node.axis, ray) ? first : first + 1;
            const std::uint32_t farIdx = (nearIdx == first) ? first + 1 : first;
            stack[sp++] = farIdx;
            stack[sp++] = nearIdx;
        } else {
            for (std::uint32_t k = n; k > 0; --k) stack[sp++] = first + k - 1;
        }
    }
    return out;
}

/// The hit of a primary ray: the point, the unit normal of the hit triangle oriented toward the camera (the ray's reverse
/// when degenerate), and the
/// cell of the hit triangle (ClusterOfTriangle: the same cell ids as the units file and the kept masks).
struct ShadowSeed {
    V3 p;
    V3 n;
    std::uint32_t cell;
};

ShadowSeed MakeSeed(const Ray& ray, float t, const Triangle& tri, std::uint32_t cell) {
    const V3 v0 = FromVec(tri.v0);
    const V3 v1 = FromVec(tri.v1);
    const V3 v2 = FromVec(tri.v2);
    const V3 dir{ ray.direction.x, ray.direction.y, ray.direction.z };
    V3 n = Cross(Sub(v1, v0), Sub(v2, v0));
    const float l = Len(n);
    n = (l > 0.0f) ? Scale(n, 1.0f / l) : Scale(dir, -1.0f);
    if (Dot(n, dir) > 0.0f) n = Scale(n, -1.0f);  // toward the camera: the primary ray's direction points into the surface
    const V3 p{ ray.position.x + ray.direction.x * t, ray.position.y + ray.direction.y * t,
                ray.position.z + ray.direction.z * t };
    return ShadowSeed{ p, n, cell };
}

/// One light of one view: the unit direction toward the light and the light grid's axes (both perpendicular to it).
struct LightFrame {
    V3 toLight;
    V3 r;
    V3 u;
};

LightFrame MakeLightFrame(const Basis& b, const V3& abc) {
    const V3 dir = Add(Add(Scale(b.r, abc.x), Scale(b.u, abc.y)), Scale(b.f, -abc.z));  // C > 0: toward the viewer
    LightFrame L{};
    L.toLight = Norm(dir);
    const V3 ref = (std::fabs(Dot(b.u, L.toLight)) < 0.9f) ? b.u : b.r;
    L.r = Norm(Cross(ref, L.toLight));
    L.u = Cross(L.toLight, L.r);
    return L;
}

/// floor(v) clamped to [0, hi]; NaN gives 0.
int ClampFloorIndex(float v, int hi) {
    const float f = std::floor(v);
    if (!(f > 0.0f)) return 0;
    if (f >= static_cast<float>(hi)) return hi;
    return static_cast<int>(f);
}

/// A learned mask of one model seed: kept[view * U + cell] = 1 when the cell is drawn from that view (not hidden).
struct PointMask {
    std::string label;
    std::vector<std::uint8_t> kept;  // views x U
};

/// One view's shadow cells: directional lights (kShadowArms per light) and point lights (masks + 3 per light).
struct ViewShadow {
    std::vector<ShadowCell> dir;
    std::vector<ShadowCell> point;
};

/// The shadow settings of the run and the per-view output.
struct ShadowSetup {
    std::vector<V3> lights;                              // (A, B, C) in the view frame
    std::uint32_t res = 256;                             // light grid, res x res
    std::uint32_t tiles = 16;                            // light tiles, tiles x tiles
    float margin = 1.0f;                                 // cell radii, the control arm
    float epsRel = 1.0e-4f;                              // offset and tolerance, relative to the half diagonal
    V3 centre{ 0.0f, 0.0f, 0.0f };                       // centre of the mesh box
    float half = 1.0f;                                   // half diagonal of the mesh box (the light grid covers its sphere)
    std::vector<std::uint32_t> pointOffsets;             // point light p of view v stands at the eye of (v + offset) mod V
    std::vector<PointMask> masks;                        // one per model seed: the surface_from_light arm of each
    const std::vector<View>* views = nullptr;            // the views file (the eyes of the point lights)
    std::size_t clusterCount = 0;                        // U: the cells of the mesh
    std::vector<ViewShadow>* out = nullptr;
};

/// Tally of one arm for one shadow ray. A declared point runs no walk, so it costs nothing.
void Tally(ShadowCell& cell, const AnyHit& w, bool declared) {
    ++cell.rays;
    if (w.hit) ++cell.inShadow;
    if (!declared) {
        cell.box += w.box;
        cell.tri += w.tri;
    } else {
        ++cell.declared;
    }
    if (declared && !w.hit) ++cell.falseShadow;
    const bool answer = declared || w.hit;
    if (!answer && w.hit) ++cell.missedShadow;  // answered lit but exactly in shadow: zero by construction (answer >= hit)
}

/// The directional lights of one view. Per light: the exact any-hit walk of every camera-facing shadow origin that faces the
/// light (Dot(n, toLight) > 0; the others are back-facing and counted only in `backfacing`). The best possible limit of each
/// light tile is the largest depth along the light direction among this view's exactly LIT origins in that tile: a point
/// deeper than its tile's limit is declared in shadow with zero tests. A tile with no lit origin declares all its points.
/// Declared points are in shadow by construction (a lit point has depth <= its tile's limit), so this arm has no false
/// shadows. Control: nothing is declared (equal to the baseline; a model-free control can declare nothing).
void ShadowView(std::size_t v, const CountedTree& tree, std::span<const Triangle> tris, const ShadowSetup& s,
                const Basis& b, const std::vector<ShadowSeed>& seeds, CountedScratch& scratch) {
    const std::uint32_t T = s.tiles;
    const std::uint32_t R = s.res;
    const std::uint32_t ts = R / T;
    const float H = s.half;
    const float tol = s.epsRel * H;
    const float minusInf = -std::numeric_limits<float>::infinity();
    const int hiR = static_cast<int>(R) - 1;

    struct Origin {
        AnyHit w;
        std::size_t tile;
        float depth;  // along the light direction, from the centre: -dot(p - centre, toLight)
    };
    std::vector<ShadowCell> cells(s.lights.size() * kShadowArms);
    std::vector<float> limitS(static_cast<std::size_t>(T) * T);
    std::vector<Origin> origins;
    origins.reserve(seeds.size());

    for (std::size_t k = 0; k < s.lights.size(); ++k) {
        const LightFrame L = MakeLightFrame(b, s.lights[k]);
        origins.clear();
        std::uint64_t backfacing = 0;
        for (const ShadowSeed& sd : seeds) {
            if (Dot(sd.n, L.toLight) <= 0.0f) {  // back-facing to this light: a renderer rejects it, no arm counts it
                ++backfacing;
                continue;
            }
            const V3 rel = Sub(sd.p, s.centre);
            const V3 o = Add(sd.p, Scale(sd.n, tol));  // offset along the camera-facing normal (the light's side here)
            Ray sr{};
            sr.position = Vector3{ o.x, o.y, o.z };
            sr.direction = Vector3{ L.toLight.x, L.toLight.y, L.toLight.z };
            Origin org{};
            org.w = AnyHitWalk(tree, tris, sr, scratch, kInfT);
            const std::uint32_t qx = static_cast<std::uint32_t>(
                ClampFloorIndex((Dot(rel, L.r) / H + 1.0f) * 0.5f * static_cast<float>(R), hiR));
            const std::uint32_t qy = static_cast<std::uint32_t>(
                ClampFloorIndex((1.0f - Dot(rel, L.u) / H) * 0.5f * static_cast<float>(R), hiR));
            org.tile = static_cast<std::size_t>(qy / ts) * T + qx / ts;
            org.depth = -Dot(rel, L.toLight);
            origins.push_back(org);
        }

        // Best possible limit per tile: the deepest exactly lit origin of the tile (-inf when it has none).
        std::fill(limitS.begin(), limitS.end(), minusInf);
        for (const Origin& org : origins) {
            if (!org.w.hit) limitS[org.tile] = std::max(limitS[org.tile], org.depth);
        }
        for (const Origin& org : origins) {
            Tally(cells[k * kShadowArms + 0], org.w, false);
            Tally(cells[k * kShadowArms + 1], org.w, org.depth > limitS[org.tile]);
            Tally(cells[k * kShadowArms + 2], org.w, false);
        }
        for (std::size_t arm = 0; arm < kShadowArms; ++arm) cells[k * kShadowArms + arm].backfacing = backfacing;
    }
    (*s.out)[v].dir = std::move(cells);
}

/// Point lights at the recorded eyes of other views of the same set. A learned mask is valid at a recorded eye, so the
/// surface arm declares a cell shadow when it is not kept from the light's eye. Light p of view v stands at the eye of view
/// (v + pointOffsets[p]) mod V. Each shadow ray runs from the hit point toward the light; its walk stops at the light.
/// Arms per light: any_hit_no_limit (baseline); surface_from_light, one per mask (a cell not kept from the eye is declared);
/// best_possible_from_light (a cell is declared when every shadow ray of this view that starts in it is occluded by this
/// light); control_all_cells_from_light (every cell kept: nothing declared).
void PointLightsView(std::size_t v, const CountedTree& tree, std::span<const Triangle> tris, const ShadowSetup& s,
                     const std::vector<ShadowSeed>& seeds, CountedScratch& scratch, std::vector<ShadowCell>& out) {
    const std::size_t V = s.views->size();
    const std::size_t U = s.clusterCount;
    const std::size_t S = s.masks.size();
    const std::size_t arms = S + 3;
    const float tol = s.epsRel * s.half;
    out.assign(s.pointOffsets.size() * arms, ShadowCell{});
    std::vector<std::size_t> live;  // the seeds that face this light (back-facing ones are only counted)
    std::vector<AnyHit> walks;
    std::vector<std::uint32_t> inCell(U);
    std::vector<std::uint32_t> occludedInCell(U);
    live.reserve(seeds.size());
    walks.reserve(seeds.size());

    for (std::size_t p = 0; p < s.pointOffsets.size(); ++p) {
        const std::size_t j = (v + s.pointOffsets[p]) % V;
        const V3 eye = (*s.views)[j].eye;
        std::fill(inCell.begin(), inCell.end(), 0u);
        std::fill(occludedInCell.begin(), occludedInCell.end(), 0u);
        live.clear();
        std::uint64_t backfacing = 0;
        for (std::size_t i = 0; i < seeds.size(); ++i) {
            if (Dot(seeds[i].n, Sub(eye, seeds[i].p)) <= 0.0f) {  // back-facing to this light
                ++backfacing;
            } else {
                live.push_back(i);
            }
        }

        // The exact walk of every facing shadow ray of this light, and the per-cell counts for the best possible arm.
        walks.assign(live.size(), AnyHit{});
        for (std::size_t q = 0; q < live.size(); ++q) {
            const ShadowSeed& sd = seeds[live[q]];
            if (sd.cell >= U) throw std::runtime_error("shadow: a hit cell is outside the mask");
            const V3 o = Add(sd.p, Scale(sd.n, tol));  // offset along the camera-facing normal
            const V3 d = Sub(eye, o);
            const float dist = Len(d);
            if (dist > 0.0f) {
                const V3 dir = Scale(d, 1.0f / dist);
                Ray pr{};
                pr.position = Vector3{ o.x, o.y, o.z };
                pr.direction = Vector3{ dir.x, dir.y, dir.z };
                walks[q] = AnyHitWalk(tree, tris, pr, scratch, dist);
            }
            ++inCell[sd.cell];
            if (walks[q].hit) ++occludedInCell[sd.cell];
        }

        // The tallies: one row of arms for this light.
        ShadowCell* row = &out[p * arms];
        for (std::size_t q = 0; q < live.size(); ++q) {
            const ShadowSeed& sd = seeds[live[q]];
            const AnyHit& w = walks[q];
            Tally(row[0], w, false);
            for (std::size_t m = 0; m < S; ++m) {
                Tally(row[1 + m], w, s.masks[m].kept[j * U + sd.cell] == 0);
            }
            const bool hidden = inCell[sd.cell] > 0 && occludedInCell[sd.cell] == inCell[sd.cell];
            Tally(row[S + 1], w, hidden);
            Tally(row[S + 2], w, false);
        }
        for (std::size_t arm = 0; arm < arms; ++arm) row[arm].backfacing = backfacing;
    }
}

// ---- the count ------------------------------------------------------------------------------------------------------

struct Cell {
    std::uint64_t rays = 0;
    std::uint64_t box = 0;
    std::uint64_t tri = 0;
    std::uint64_t lost = 0;
    std::uint64_t changed = 0;
};

/// One limited arm: its label, its tile count and its limits (views x T x T, float32, row 0 top).
struct Arm {
    std::string label;
    std::uint32_t tiles = 0;
    std::vector<float> tmax;
};

using ViewCells = std::vector<Cell>;  // (1 + arms) x kKinds: arm 0 is none, arm k+1 is arms[k]

struct Ctx {
    const CountedTree& tree;
    std::span<const Triangle> tris;
    std::span<const std::uint32_t> cluster;
    const std::vector<View>& views;
    const std::vector<Arm>& arms;
    std::uint32_t res;
    float fovScale;
    float* depth;           // views x res x res
    std::int32_t* cellOut;  // views x res x res, or nullptr
    std::vector<ViewCells>& acc;
    const ShadowSetup* shadow = nullptr;  // nullptr: no shadow rays
};

void TraceView(std::size_t v, const Ctx& c, CountedScratch& scratch) {
    const Basis b = MakeBasis(c.views[v], c.fovScale);
    const std::size_t base = v * static_cast<std::size_t>(c.res) * c.res;
    ViewCells& a = c.acc[v];
    std::vector<ShadowSeed> seeds;
    for (std::uint32_t py = 0; py < c.res; ++py) {
        for (std::uint32_t px = 0; px < c.res; ++px) {
            const Ray ray = PixelRay(b, px, py, c.res);
            const RayHit u = TraverseCountedTree<true>(c.tree, c.tris, ray, scratch, nullptr, 0.0f, kInfT);
            const std::size_t idx = base + static_cast<std::size_t>(py) * c.res + px;
            const bool hit = u.t >= 0.0f;
            if (c.shadow != nullptr && hit) seeds.push_back(MakeSeed(ray, u.t, c.tris[u.prim], c.cluster[u.prim]));
            const std::size_t kind = hit ? 0 : 1;
            c.depth[idx] = hit ? u.t : -1.0f;
            if (c.cellOut != nullptr) {
                c.cellOut[idx] = hit ? static_cast<std::int32_t>(c.cluster[u.prim]) : -1;
            }
            Cell& none = a[0 * kKinds + kind];
            ++none.rays;
            none.box += u.boxTests;
            none.tri += u.triTests;
            for (std::size_t k = 0; k < c.arms.size(); ++k) {
                const Arm& arm = c.arms[k];
                const std::uint32_t tx = px * arm.tiles / c.res;
                const std::uint32_t ty = py * arm.tiles / c.res;
                const float tm = arm.tmax[v * arm.tiles * arm.tiles + static_cast<std::size_t>(ty) * arm.tiles + tx];
                RayHit l{};
                if (tm > 0.0f) l = TraverseCountedTree<true>(c.tree, c.tris, ray, scratch, nullptr, 0.0f, tm);
                Cell& lim = a[(k + 1) * kKinds + kind];
                ++lim.rays;
                lim.box += l.boxTests;
                lim.tri += l.triTests;
                if (hit && l.t < 0.0f) ++lim.lost;
                if (hit && l.t >= 0.0f && (l.prim != u.prim || l.t != u.t)) ++lim.changed;
                if (!hit && l.t >= 0.0f) ++lim.changed;
            }
        }
    }
    if (c.shadow != nullptr) {
        ShadowView(v, c.tree, c.tris, *c.shadow, b, seeds, scratch);
        if (!c.shadow->pointOffsets.empty()) {
            PointLightsView(v, c.tree, c.tris, *c.shadow, seeds, scratch, (*c.shadow->out)[v].point);
        }
    }
}

void RunViews(const Ctx& c, std::uint32_t threads) {
    std::atomic<std::size_t> claim{ 0 };
    std::mutex errMu;
    std::string err;
    auto work = [&]() {
        try {
            CountedScratch scratch;
            scratch.Reserve(c.tree);  // once per worker; the ray loop never allocates
            if (!scratch.IsReservedFor(c.tree)) throw std::runtime_error("scratch is not reserved for the tree");
            for (;;) {
                const std::size_t v = claim.fetch_add(1, std::memory_order_relaxed);
                if (v >= c.views.size()) break;
                TraceView(v, c, scratch);
            }
        } catch (const std::exception& e) {
            std::lock_guard<std::mutex> lock(errMu);
            if (err.empty()) err = e.what();
        }
    };
    const std::size_t n = std::min<std::size_t>(threads, c.views.size());
    std::vector<std::thread> pool;
    for (std::size_t t = 0; t < n; ++t) pool.emplace_back(work);
    for (auto& th : pool) th.join();
    if (!err.empty()) throw std::runtime_error(err);
}

std::vector<float> ReadTmax(const std::string& path, std::size_t count) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("cannot open tmax " + path);
    std::vector<float> v(count);
    in.read(reinterpret_cast<char*>(v.data()), static_cast<std::streamsize>(count * sizeof(float)));
    if (in.gcount() != static_cast<std::streamsize>(count * sizeof(float)) || in.peek() != std::char_traits<char>::eof()) {
        throw std::runtime_error("tmax " + path + " is not " + std::to_string(count) + " float32 values");
    }
    return v;
}

template <typename T>
void WriteRaw(const std::string& path, const std::vector<T>& v) {
    std::ofstream out(path, std::ios::binary);
    if (!out) throw std::runtime_error("cannot write " + path);
    out.write(reinterpret_cast<const char*>(v.data()), static_cast<std::streamsize>(v.size() * sizeof(T)));
    if (!out) throw std::runtime_error("short write " + path);
}

void WriteCsv(const std::string& path, const std::vector<ViewCells>& acc, const std::vector<Arm>& arms) {
    std::ofstream out(path);
    if (!out) throw std::runtime_error("cannot write " + path);
    out << "view,arm,ray_kind,rays,box_tests,tri_tests,hits_lost,hits_changed\n";
    const char* kindNames[2] = { "hit", "miss" };
    for (std::size_t v = 0; v < acc.size(); ++v) {
        for (std::size_t arm = 0; arm <= arms.size(); ++arm) {
            const std::string armName = arm == 0 ? std::string("none") : arms[arm - 1].label;
            for (std::size_t k = 0; k < kKinds; ++k) {
                const Cell& c = acc[v][arm * kKinds + k];
                out << v << ',' << armName << ',' << kindNames[k] << ',' << c.rays << ',' << c.box << ',' << c.tri << ','
                    << c.lost << ',' << c.changed << '\n';
            }
        }
    }
}

/// A uint8 file of views x cells (1 = kept from that view's eye, 0 = hidden). Every value must be 0 or 1.
std::vector<std::uint8_t> ReadKept(const std::string& path, std::size_t count) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("cannot open kept mask " + path);
    std::vector<std::uint8_t> v(count);
    in.read(reinterpret_cast<char*>(v.data()), static_cast<std::streamsize>(count));
    if (in.gcount() != static_cast<std::streamsize>(count) || in.peek() != std::char_traits<char>::eof()) {
        throw std::runtime_error("kept mask " + path + " is not " + std::to_string(count) + " bytes");
    }
    for (std::uint8_t x : v) {
        if (x > 1) throw std::runtime_error("kept mask " + path + " holds a value other than 0 or 1");
    }
    return v;
}

/// "a,b,c" -> {"a", "b", "c"} (empty items dropped).
std::vector<std::string> SplitComma(const std::string& text) {
    std::vector<std::string> out;
    std::stringstream ss(text);
    std::string item;
    while (std::getline(ss, item, ',')) {
        if (!item.empty()) out.push_back(item);
    }
    return out;
}

/// Shadow rows: directional lights (light_kind directional, light_view -1) then point lights (point_at_eye, light_view = the
/// view whose eye the light stands at). The point arms are any_hit_no_limit, one surface_from_light_<label> per mask,
/// best_possible_from_light and control_all_cells_from_light.
void WriteShadowCsv(const std::string& path, const std::vector<ViewShadow>& acc, const ShadowSetup& s) {
    std::ofstream out(path);
    if (!out) throw std::runtime_error("cannot write " + path);
    out << "view,light,arm,rays,in_shadow,box_tests,tri_tests,declared_shadow,false_shadow,missed_shadow,light_kind,light_view,"
           "backfacing\n";
    const std::size_t dirLights = s.lights.size();
    const std::size_t S = s.masks.size();
    const std::size_t V = s.views != nullptr ? s.views->size() : 0;
    const char* dirArms[kShadowArms] = { "any_hit_no_limit", "best_possible_from_light", "control_all_cells_from_light" };
    auto row = [&out](std::size_t v, std::size_t light, const std::string& arm, const ShadowCell& c, const char* kind,
                      long long lightView) {
        out << v << ',' << light << ',' << arm << ',' << c.rays << ',' << c.inShadow << ',' << c.box << ',' << c.tri << ','
            << c.declared << ',' << c.falseShadow << ',' << c.missedShadow << ',' << kind << ',' << lightView << ','
            << c.backfacing << '\n';
    };
    for (std::size_t v = 0; v < acc.size(); ++v) {
        if (acc[v].dir.size() != dirLights * kShadowArms) throw std::runtime_error("shadow output missing for a view");
        for (std::size_t k = 0; k < dirLights; ++k) {
            for (std::size_t arm = 0; arm < kShadowArms; ++arm) {
                row(v, k, dirArms[arm], acc[v].dir[k * kShadowArms + arm], "directional", -1);
            }
        }
        const std::size_t arms = S + 3;
        if (acc[v].point.size() != s.pointOffsets.size() * arms) throw std::runtime_error("point shadow output missing for a view");
        for (std::size_t p = 0; p < s.pointOffsets.size(); ++p) {
            const long long j = static_cast<long long>((v + s.pointOffsets[p]) % V);
            std::vector<std::string> names{ "any_hit_no_limit" };
            for (std::size_t m = 0; m < S; ++m) names.push_back("surface_from_light_" + s.masks[m].label);
            names.push_back("best_possible_from_light");
            names.push_back("control_all_cells_from_light");
            for (std::size_t arm = 0; arm < arms; ++arm) {
                row(v, dirLights + p, names[arm], acc[v].point[p * arms + arm], "point_at_eye", j);
            }
        }
    }
}

int RunCount(const Args& a) {
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(a.meshPath);
    if (!mesh.ok || mesh.mesh.Empty()) throw std::runtime_error("mesh has no usable triangles: " + a.meshPath);
    const std::span<const Triangle> tris{ mesh.mesh.triangles };
    const CountedTree tree = BuildTree(tris, a.bucket);

    const TriangleClusterSet set = TriangleClusterSet::Build(tris, ClusterConfig{ 64 });
    const std::size_t clusters = set.Clusters().size();
    const std::span<const std::uint32_t> clusterOf = set.ClusterOfTriangle();
    std::fprintf(stderr, "[x197_count] clusters=%zu triangles=%zu centroid_crc=%08x\n", clusters, tris.size(),
                 static_cast<unsigned>(CentroidCrc(set.Clusters())));

    const std::vector<View> views = ReadViews(a.viewsPath);
    std::vector<Arm> arms;
    for (const LimitSpec& spec : a.limits) {
        Arm arm;
        arm.label = spec.label;
        arm.tiles = spec.tiles;
        arm.tmax = ReadTmax(spec.file, views.size() * spec.tiles * spec.tiles);
        arms.push_back(std::move(arm));
    }

    const std::size_t perView = static_cast<std::size_t>(a.res) * a.res;
    std::vector<float> depth(views.size() * perView, -1.0f);
    std::vector<std::int32_t> cellOut;
    if (!a.hitcellPath.empty()) cellOut.assign(views.size() * perView, -1);
    std::vector<ViewCells> acc(views.size(), ViewCells((1 + arms.size()) * kKinds));

    std::vector<ViewShadow> shadowAcc;
    ShadowSetup shadow;
    const bool useShadow = !a.shadowPath.empty();
    if (useShadow) {
        V3 lo{}, hi{};
        MeshBounds(tris, lo, hi);
        if (!a.shadowLights.empty()) shadow.lights = ParseLights(a.shadowLights);
        shadow.res = a.shadowRes;
        shadow.tiles = a.shadowTiles;
        shadow.margin = a.shadowMargin;
        shadow.epsRel = a.shadowEps;
        shadow.centre = Scale(Add(lo, hi), 0.5f);
        shadow.half = 0.5f * Len(Sub(hi, lo));
        if (!(shadow.half > 0.0f)) throw std::runtime_error("mesh box has no size: " + a.meshPath);
        shadow.clusterCount = clusters;
        shadow.views = &views;
        for (const std::string& part : SplitComma(a.pointOffsets)) {
            std::uint32_t o = 0;
            if (!ParseU32(part, o)) throw std::runtime_error("--point-offsets: not a number: " + part);
            if (o % views.size() == 0) {
                throw std::runtime_error("--point-offsets: an offset that is a multiple of the view count would put the light at the view's own eye");
            }
            shadow.pointOffsets.push_back(o);
        }
        for (const std::string& spec : a.pointKept) {
            const std::size_t colon = spec.rfind(':');
            if (colon == std::string::npos || colon == 0 || colon + 1 >= spec.size()) {
                throw std::runtime_error("--point-kept: expected FILE:LABEL");
            }
            PointMask mask;
            mask.label = spec.substr(colon + 1);
            mask.kept = ReadKept(spec.substr(0, colon), views.size() * clusters);
            shadow.masks.push_back(std::move(mask));
        }
        shadowAcc.assign(views.size(), ViewShadow{});
        shadow.out = &shadowAcc;
        std::fprintf(stderr, "[x197_count] shadow directional=%zu point=%zu masks=%zu res=%u tiles=%u\n", shadow.lights.size(),
                     shadow.pointOffsets.size(), shadow.masks.size(), a.shadowRes, a.shadowTiles);
    }

    const Ctx ctx{ tree, tris, clusterOf, views, arms, a.res, a.fovScale, depth.data(),
                   cellOut.empty() ? nullptr : cellOut.data(), acc, useShadow ? &shadow : nullptr };
    const std::size_t threads = a.threads;
    RunViews(ctx, static_cast<std::uint32_t>(threads));

    WriteCsv(a.outPath, acc, arms);
    if (useShadow) WriteShadowCsv(a.shadowPath, shadowAcc, shadow);
    if (!a.hitsPath.empty()) WriteRaw(a.hitsPath, depth);
    if (!a.hitcellPath.empty()) WriteRaw(a.hitcellPath, cellOut);
    std::fprintf(stderr, "[x197_count] views=%zu res=%u fov_scale=%g arms=%zu done\n", views.size(), a.res,
                 static_cast<double>(a.fovScale), arms.size());
    return 0;
}

// ---- self-check -----------------------------------------------------------------------------------------------------

struct Check {
    int failures = 0;
    void Expect(bool ok, const char* what) {
        if (!ok) {
            ++failures;
            std::fprintf(stderr, "[x197_count] self-check FAILED: %s\n", what);
        }
    }
};

RayHit Trace(const CountedTree& t, std::span<const Triangle> tris, const Ray& ray, CountedScratch& s, float tMax) {
    return TraverseCountedTree<true>(t, tris, ray, s, nullptr, 0.0f, tMax);
}

int RunSelfCheck(const Args& a) {
    Check ck;

    // Two stacked quads, one leaf holding all four triangles: front quad z = 0 (tris 0, 1), back quad z = -1 (tris 2, 3).
    const std::vector<Triangle> quads = {
        { Vector3{ -1, -1, 0 }, Vector3{ 1, -1, 0 }, Vector3{ 1, 1, 0 } },
        { Vector3{ -1, -1, 0 }, Vector3{ 1, 1, 0 }, Vector3{ -1, 1, 0 } },
        { Vector3{ -1, -1, -1 }, Vector3{ 1, -1, -1 }, Vector3{ 1, 1, -1 } },
        { Vector3{ -1, -1, -1 }, Vector3{ 1, 1, -1 }, Vector3{ -1, 1, -1 } },
    };
    CountedTree t;
    CountedNode root{};
    root.box = BoundingBox{ Vector3{ -1, -1, -1 }, Vector3{ 1, 1, 0 } };
    root.childCount = 0;
    root.firstPrim = 0;
    root.primCount = 4;
    t.nodes.push_back(root);
    t.primIndices = { 0, 1, 2, 3 };
    t.maxChildren = 2;
    t.maxDepth = 1;
    CountedScratch s;
    s.Reserve(t);
    Ray hitRay{};
    hitRay.position = Vector3{ 0.3f, 0.1f, 5.0f };   // inside tri 0 on the front quad
    hitRay.direction = Vector3{ 0.0f, 0.0f, -1.0f };
    Ray missRay{};
    missRay.position = Vector3{ 3.0f, 3.0f, 5.0f };  // outside the box in x and y
    missRay.direction = Vector3{ 0.0f, 0.0f, -1.0f };

    const RayHit none = Trace(t, quads, hitRay, s, kInfT);
    ck.Expect(none.t > 4.999f && none.t < 5.001f && none.prim == 0, "hit ray: front quad at t = 5, tri 0");
    ck.Expect(none.boxTests == 1 && none.triTests == 4, "hit ray, no limit: 1 box test, 4 triangle tests (one leaf)");
    const RayHit inf = Trace(t, quads, hitRay, s, 1.0e30f);
    ck.Expect(inf.boxTests == none.boxTests && inf.triTests == none.triTests && inf.t == none.t && inf.prim == none.prim,
              "infinite limit gives the counts and the hit of no limit");
    const RayHit short45 = Trace(t, quads, hitRay, s, 4.5f);
    ck.Expect(short45.t < 0.0f && short45.boxTests == 1 && short45.triTests == 0,
              "limit 4.5 (short of the quad): miss, 1 box test, 0 triangle tests");
    const RayHit zero = Trace(t, quads, hitRay, s, 0.0f);
    ck.Expect(zero.t < 0.0f && zero.boxTests == 1 && zero.triTests == 0, "limit 0: no hit");
    const RayHit miss = Trace(t, quads, missRay, s, kInfT);
    ck.Expect(miss.t < 0.0f && miss.boxTests == 1 && miss.triTests == 0, "miss ray: 1 box test, 0 triangle tests");

    // Any-hit walk on the same quads: the hit ray stops at tri 0 (1 box, 1 triangle test); the miss ray costs 1 box test.
    const AnyHit ah = AnyHitWalk(t, quads, hitRay, s, kInfT);
    ck.Expect(ah.hit && ah.box == 1 && ah.tri == 1, "any-hit, front quad: first triangle hits (1 box, 1 triangle test)");
    const AnyHit am = AnyHitWalk(t, quads, missRay, s, kInfT);
    ck.Expect(!am.hit && am.box == 1 && am.tri == 0, "any-hit, miss ray: 1 box test, 0 triangle tests");

    // A 2 x 2 tile case through the real arm path: one view, a 2 x 2 image, the tmax values written to a file and read
    // back. The eye (0.2, 0, 1) looks down -z with tan(fov / 2) = 0.5, so the four pixel rays hit the front quad at
    // t = sqrt(1.125) = 1.0607 at (-0.05, 0.25), (0.45, 0.25), (-0.05, -0.25), (0.45, -0.25) (none on the diagonal y = x).
    // Limits [ty][tx]: tile(0,0) = 0 (not traced), tile(0,1) = 2 (kept), tile(1,0) = 1.0 (cut: the front is at 1.0607),
    // tile(1,1) = 1.5 (kept). Expected: none box 4, tri 16; arm box 3 (1 + 1 + 1), tri 8 (4 + 4), hits lost 2, changed 0.
    {
        const std::vector<Triangle>& tr = quads;
        const std::vector<float> lim2 = { 0.0f, 2.0f, 1.0f, 1.5f };
        const std::filesystem::path tmaxFile = std::filesystem::temp_directory_path() / "x197_selfcheck_tmax.f32";
        WriteRaw(tmaxFile.string(), lim2);
        Arm arm;
        arm.label = "selfcheck";
        arm.tiles = 2;
        arm.tmax = ReadTmax(tmaxFile.string(), 4);
        std::error_code ec;
        std::filesystem::remove(tmaxFile, ec);
        View v{};
        v.eye = V3{ 0.2f, 0.0f, 1.0f };
        v.target = V3{ 0.2f, 0.0f, 0.0f };
        v.up = V3{ 0.0f, 1.0f, 0.0f };
        v.fovy = 53.13010235f;
        const std::vector<View> views{ v };
        const std::vector<Arm> arms{ arm };
        const std::vector<std::uint32_t> cluster(tr.size(), 0u);
        std::vector<float> depth(4, -1.0f);
        std::vector<ViewCells> acc(1, ViewCells((1 + arms.size()) * kKinds));
        const Ctx ctx{ t, tr, cluster, views, arms, 2, 1.0f, depth.data(), nullptr, acc };
        CountedScratch cs;
        cs.Reserve(t);
        TraceView(0, ctx, cs);
        const Cell& n = acc[0][0];
        const Cell& n2 = acc[0][1];
        const Cell& l = acc[0][2];
        const Cell& l2 = acc[0][3];
        const std::uint64_t noneBox = n.box + n2.box;
        const std::uint64_t noneTri = n.tri + n2.tri;
        ck.Expect(noneBox == 4 && noneTri == 16, "2 x 2 case: no limit gives 4 box tests and 16 triangle tests");
        ck.Expect(l.box + l2.box == 3 && l.tri + l2.tri == 8, "2 x 2 case: limited arm gives 3 box and 8 triangle tests");
        ck.Expect(l.lost + l2.lost == 2 && l.changed + l2.changed == 0, "2 x 2 case: 2 hits lost, none changed");
        ck.Expect(l.rays + l2.rays == 4, "2 x 2 case: all four rays are counted in the limited arm");
    }

    if (!a.meshPath.empty()) {
        const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(a.meshPath);
        ck.Expect(mesh.ok && !mesh.mesh.Empty(), "self-check mesh loads");
        if (mesh.ok && !mesh.mesh.Empty()) {
            const std::span<const Triangle> tris{ mesh.mesh.triangles };
            const CountedTree mt = BuildTree(tris, a.bucket);
            CountedScratch ms;
            ms.Reserve(mt);
            ck.Expect(ms.IsReservedFor(mt), "scratch reserved for the mesh tree");
            V3 lo{ 1e30f, 1e30f, 1e30f }, hi{ -1e30f, -1e30f, -1e30f };
            for (const Triangle& tri : tris) {
                for (const Vector3& p : { tri.v0, tri.v1, tri.v2 }) {
                    lo = { std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z) };
                    hi = { std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z) };
                }
            }
            const V3 centre = Scale(Add(lo, hi), 0.5f);
            const float diag = Len(Sub(hi, lo));
            View v{};
            v.eye = Add(centre, V3{ 0.0f, 0.0f, 2.0f * diag });
            v.target = centre;
            v.up = V3{ 0.0f, 1.0f, 0.0f };
            v.fovy = 45.0f;
            const Basis b = MakeBasis(v, 1.0f);
            std::uint64_t boxA = 0, triA = 0, boxB = 0, triB = 0;
            std::uint64_t hitsZero = 0;
            for (std::uint32_t py = 0; py < 64; ++py) {
                for (std::uint32_t px = 0; px < 64; ++px) {
                    const Ray r = PixelRay(b, px, py, 64);
                    const RayHit x = TraverseCountedTree<true>(mt, tris, r, ms, nullptr, 0.0f, kInfT);
                    const RayHit y = TraverseCountedTree<true>(mt, tris, r, ms, nullptr, 0.0f, 1.0e30f);
                    const RayHit z = TraverseCountedTree<true>(mt, tris, r, ms, nullptr, 0.0f, 0.0f);
                    boxA += x.boxTests; triA += x.triTests;
                    boxB += y.boxTests; triB += y.triTests;
                    if (z.t >= 0.0f) ++hitsZero;
                }
            }
            ck.Expect(boxA == boxB && triA == triB, "mesh: infinite limit gives the counts of no limit (64 x 64 rays)");
            ck.Expect(hitsZero == 0, "mesh: limit 0 gives no hit (64 x 64 rays)");
            std::printf("[x197_count] self-check mesh: boxTests=%llu triTests=%llu (64 x 64 rays, no limit)\n",
                        static_cast<unsigned long long>(boxA), static_cast<unsigned long long>(triA));
        }
    }

    if (ck.failures == 0) {
        std::printf("[x197_count] self-check OK (failures=0)\n");
        return 0;
    }
    std::printf("[x197_count] self-check failures=%d\n", ck.failures);
    return 2;
}

}  // namespace

int main(int argc, char** argv) {
    Args a;
    if (!ParseArgs(argc, argv, a)) {
        Usage();
        return 1;
    }
    try {
        if (a.selfCheck) return RunSelfCheck(a);
        return RunCount(a);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[x197_count] FAILED: %s\n", e.what());
        return 2;
    }
}
