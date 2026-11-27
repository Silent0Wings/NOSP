// nosp_x197_count - idea 197 (curved surface traversal cutoff), step 1: the count. UNTIMED.
//
//   nosp_x197_count --mesh OBJ --views CSV [--fov-scale S] [--res N] [--tmax FILE:LABEL:TILES]...
//                   [--hits-out FILE] [--hitcell-out FILE] [--bucket N] [--threads N] --out CSV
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
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x197_count --mesh OBJ --views CSV [--fov-scale S] [--res N] [--tmax FILE:LABEL:TILES]...\n"
                 "                       [--hits-out FILE] [--hitcell-out FILE] [--bucket N] [--threads N] --out CSV\n"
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
};

void TraceView(std::size_t v, const Ctx& c, CountedScratch& scratch) {
    const Basis b = MakeBasis(c.views[v], c.fovScale);
    const std::size_t base = v * static_cast<std::size_t>(c.res) * c.res;
    ViewCells& a = c.acc[v];
    for (std::uint32_t py = 0; py < c.res; ++py) {
        for (std::uint32_t px = 0; px < c.res; ++px) {
            const Ray ray = PixelRay(b, px, py, c.res);
            const RayHit u = TraverseCountedTree<true>(c.tree, c.tris, ray, scratch, nullptr, 0.0f, kInfT);
            const std::size_t idx = base + static_cast<std::size_t>(py) * c.res + px;
            const bool hit = u.t >= 0.0f;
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

int RunCount(const Args& a) {
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(a.meshPath);
    if (!mesh.ok || mesh.mesh.Empty()) throw std::runtime_error("mesh has no usable triangles: " + a.meshPath);
    const std::span<const Triangle> tris{ mesh.mesh.triangles };
    const CountedTree tree = BuildTree(tris, a.bucket);

    const TriangleClusterSet set = TriangleClusterSet::Build(tris, ClusterConfig{ 64 });
    const std::size_t clusters = set.Clusters().size();
    const std::span<const std::uint32_t> clusterOf = set.ClusterOfTriangle();
    std::fprintf(stderr, "[x197_count] clusters=%zu triangles=%zu\n", clusters, tris.size());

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

    const Ctx ctx{ tree, tris, clusterOf, views, arms, a.res, a.fovScale, depth.data(),
                   cellOut.empty() ? nullptr : cellOut.data(), acc };
    const std::size_t threads = a.threads;
    RunViews(ctx, static_cast<std::uint32_t>(threads));

    WriteCsv(a.outPath, acc, arms);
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
