// nosp_x216_shadow_timed - idea 216: shadow rays with winner 183's learned surface seen from the light's side, TIMED.
// Plan: .ignore/implementation/plan_216_shadow_ray_surface_timed.md.
//
// STATUS (2026-11-27, round 2): the first version was built and its self-check passed. This version (decision 347:
// the timed unit is one frame of 3 lights, one scoring pass per frame) is REBUILT AND RE-PINNED by the main session.
//
// What is called by path and never copied or edited: idea 182's tree builder call and n32 packing (x182_rebuild.hpp,
// x182_layout.hpp) and its GL loader (x149_gl.*); idea 179's field (x179_field.hpp, through x216_field_host.*); the
// engine's OBJ loader, BuildCountedBvhIndex, the counted kernel and TriangleClusterSet (build/nosp_core.lib).
//
// Usage: nosp_x216_shadow_timed --mode MODE [--key value]...     (every option is a key and a value)
//   self-check                                CPU only, no file: mask packing, the any-hit rule, the tree build and
//                                             packing on a built-in mesh, the arm order rule, the light matrix.
//   truth   --mesh --views --lights --out     CPU only: primary hits and exact any-hit answers. Writes OUT/truth.csv
//                                             (view,light,set,rays,in_shadow,backfacing,hit_pixels) and
//                                             OUT/truth_counts.i32 (per light and cell: facing points, lit points).
//   mask    --mesh --lights --fields --labels --out
//                                             GPU: the cell mask of every light, scored once per light. Writes
//                                             OUT/seed<label>/masks.u32 (lights x words). Prints, per model,
//                                             "mask[label]: lights=.. cells=.. differ=.. hard=.. outside=.." against
//                                             idea 179's scalar CPU scorer (hard = differs and |f - tau| > --mask-tol),
//                                             and how many cells the vertex-stage pass scores differently.
//   verify  --mesh --views --lights --fields --labels --stored --out
//                                             GPU answers of every arm, read back per ray, against this tool's CPU
//                                             any-hit walk. A ray arm may differ from the exact answer only where its
//                                             mask hides the ray's cell. Writes OUT/seed<label>/verify.csv
//                                             (view,light,set,arm,rays,exact_shadow,declared,wrong_shadow,wrong_lit,
//                                             mismatch,backfacing). Prints "verify: rays=R mismatches=M".
//   count   --mesh --views --lights --fields --labels --out      (check 2; views and lights are idea 197's)
//                                             GPU counting builds: box and triangle tests per shadow ray, plain and
//                                             with the surface mask, and the same counts from the CPU walk. Writes
//                                             OUT/seed<label>/count.csv in idea 197's shadow CSV columns.
//                                             Prints "count: rays=R count_diff_rays=N".
//   time    --mesh --views --lights --fields --labels --stored --out [--sets a,b] [--warmup 5] [--repeats 20]
//           [--order-seed N] [--score-pass vertex|compute] [--allow-battery 1]
//                                             Writes OUT/seed<label>/time.csv with the header
//                                             view,set,arm,round,lights,rays,cpu_us,gpu_score_us,gpu_shadow_us,wall_us
//                                             (one row per FRAME: the lights of one set of one view). Prints
//                                             "renderer: ..." and "score_pass: ...".
//   profile (the options of time) [--max-views 2]
//                                             Writes OUT/profile.csv: arm,part,median_us (first model).
//   shots   --mesh --views --lights --fields --labels --stored --out [--shot-views 3] [--shot-sets on_range]
//                                             PPM pictures of every arm and difference pictures (first model).
// Common: --size WxH (default 1920x1080), --fov-scale S (1), --eps E (0.0001, of the mesh half diagonal),
//   --threads N, --max-views N, --tree-cache FILE (the built tree is written there with idea 182's WriteTreeFile and
//   read back on the next call), --bias B (0.002, shadow map), --mask-tol T (0.001).
// Exit codes: 0 done, 1 error or a failed self-check, 2 usage, 3 not on AC power (time, profile), 5 the GL context
// cannot run the passes.
//
// The tree: BuildCountedBvhIndex over every triangle, bucket 4, depth 48, 16 bins, costs 1.0 and 1.2: idea 182's
// recipe `plain,4,48,16` through its Rebuild(), which is the build idea 197's count tool uses. Packed with PackN32.
// Cells: TriangleClusterSet (64 triangles), ids by ClusterOfTriangle(): the ids of the field's units and of idea 197.
//
// Shadow ray rule (idea 197's, in float, the same order of operations): the hit point's normal is turned toward the
// camera; a point with dot(n, light - p) <= 0 is back-facing: dark by that test, no ray in any arm. A facing point
// sends one ray from p + n * eps * half diagonal to the light; the ray ends at the light.
//
// Masks on the GPU: one uint per cell; a light reads one bit of it. The scoring pass of a frame writes bit l for
// light l of the frame, so one pass over the table serves the 3 lights.
//
// Timed step (mode time) = one arm on one FRAME (the lights of one set of one view, 3 point lights):
//   wall_us        glFinish, clock, the whole step, glFinish, clock: the frame from an empty queue to an empty queue.
//   cpu_us         host time of the step before that last glFinish: the arm's maths (for `surface`: view terms,
//                  shell test, nearest anchors, blend and coefficients of each light) and its GL calls.
//   gpu_score_us   GL_TIME_ELAPSED of the passes that prepare the answer: the scoring pass(es), or the depth passes.
//   gpu_shadow_us  GL_TIME_ELAPSED of the passes that answer the rays: the shadow dispatches, or the compare passes.
// Queries are read after the view's last round. No read-back and no heap allocation inside the rounds.
// Arms: any_hit and any_hit_b (plain walk; the twin is a second program object); surface (ONE scoring pass for the
// frame's lights, the vertex-stage pass by default, then the masked walk per light); surface_per_light (one compute
// scoring pass per light, as the first version); surface_static / best_possible / stored_mask (masked walk, the mask
// made outside timing); shadow_map_1024 / 2048 / 4096 (depth pass + compare pass per light). A light outside the
// trained shells keeps every cell; a frame with no light inside them runs no scoring pass.
// Arm order: a fresh seeded shuffle every round (one random stream per view and model).

#include "182_gpu_tracer_remeasure/cpp/src/x149_gl.hpp"
#include "182_gpu_tracer_remeasure/cpp/src/x182_layout.hpp"
#include "182_gpu_tracer_remeasure/cpp/src/x182_rebuild.hpp"

#include "x216_field_host.hpp"
#include "x216_shaders.hpp"  // generated by CMake from shaders/

#include "PowerStatus.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"

#include "raylib.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <mutex>
#include <random>
#include <span>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

// A laptop with two GPUs: ask for the discrete one (as ideas 149 to 182 do). The flow still checks the renderer name.
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}

namespace {

using namespace nosp::x149;
using namespace nosp::x216;
namespace x182 = nosp::x182;
using nosp::spatial::CountedNode;
using nosp::spatial::CountedScratch;
using nosp::spatial::CountedTree;
using nosp::spatial::RayHit;
using nosp::spatial::Triangle;

constexpr char kTag[] = "[x216]";
constexpr float kPi = 3.14159265358979f;
constexpr float kFovCapDeg = 120.0f;
constexpr float kInfT = 1.0e30f;
constexpr std::uint32_t kShaderStack = 64;          // the fixed stack of shadow.comp
constexpr std::uint32_t kFrameLights = 3;           // lights of one frame (the scoring pass holds 3 sets of coefficients)
constexpr GLenum kMaxStorageBindings = 0x90DD;      // GL_MAX_SHADER_STORAGE_BUFFER_BINDINGS
constexpr GLenum kMaxVertexStorageBlocks = 0x90D6;  // GL_MAX_VERTEX_SHADER_STORAGE_BLOCKS
constexpr GLenum kRasterizerDiscard = 0x8C89, kPoints = 0x0000;
constexpr char kTimeHeader[] = "view,set,arm,round,lights,rays,cpu_us,gpu_score_us,gpu_shadow_us,wall_us";
constexpr char kProfileHeader[] = "arm,part,median_us";
constexpr char kVerifyHeader[] = "view,light,set,arm,rays,exact_shadow,declared,wrong_shadow,wrong_lit,mismatch,backfacing";
constexpr char kCountHeader[] =
    "view,light,arm,rays,in_shadow,box_tests,tri_tests,declared_shadow,false_shadow,missed_shadow,light_kind,light_view,backfacing";

using Clock = std::chrono::steady_clock;

struct ToolError : std::runtime_error {
    int code;
    ToolError(const std::string& what, int c) : std::runtime_error(what), code(c) {}
};

[[noreturn]] void Fail(const std::string& what, int code = 1) { throw ToolError(what, code); }

// -- command line ----------------------------------------------------------------------------------------------------------

struct Args {
    std::map<std::string, std::string> kv;
    [[nodiscard]] bool Has(const std::string& k) const { return kv.find(k) != kv.end(); }
    [[nodiscard]] std::string Str(const std::string& k, const std::string& def = "") const {
        const auto it = kv.find(k);
        return it == kv.end() ? def : it->second;
    }
    [[nodiscard]] std::string Need(const std::string& k) const {
        const auto it = kv.find(k);
        if (it == kv.end() || it->second.empty()) Fail("missing option " + k, 2);
        return it->second;
    }
    [[nodiscard]] double Num(const std::string& k, double def) const {
        const auto it = kv.find(k);
        if (it == kv.end()) return def;
        char* end = nullptr;
        const double v = std::strtod(it->second.c_str(), &end);
        if (end == it->second.c_str() || *end != '\0') Fail("bad number for " + k + ": " + it->second, 2);
        return v;
    }
};

Args ParseArgs(int argc, char** argv) {
    Args a;
    if ((argc - 1) % 2 != 0) Fail("every option is a key and a value", 2);
    for (int i = 1; i + 1 < argc; i += 2) a.kv[argv[i]] = argv[i + 1];
    return a;
}

std::vector<std::string> SplitList(const std::string& text, char sep = ',') {
    std::vector<std::string> out;
    std::stringstream ss(text);
    std::string item;
    while (std::getline(ss, item, sep)) {
        while (!item.empty() && (item.back() == '\r' || item.back() == ' ')) item.pop_back();
        if (!item.empty()) out.push_back(item);
    }
    return out;
}

void WriteText(const std::string& path, const std::string& text) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) Fail("cannot write " + path);
    const bool ok = std::fwrite(text.data(), 1, text.size(), f) == text.size();
    if (std::fclose(f) != 0 || !ok) Fail("failed writing " + path);
}

void WriteBytes(const std::string& path, const void* data, std::size_t bytes) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) Fail("cannot write " + path);
    const bool ok = bytes == 0 || std::fwrite(data, 1, bytes, f) == bytes;
    if (std::fclose(f) != 0 || !ok) Fail("failed writing " + path);
}

void MakeDir(const std::string& path) {
    std::error_code ec;
    std::filesystem::create_directories(path, ec);
    if (ec) Fail("cannot make the folder " + path);
}

double MedianOf(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    return n % 2 == 1 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

double MicrosBetween(Clock::time_point a, Clock::time_point b) { return std::chrono::duration<double, std::micro>(b - a).count(); }

/// fn(worker) on `threads` threads; the first error is passed on.
template <typename Fn>
void Parallel(unsigned threads, Fn&& fn) {
    std::mutex mu;
    std::string err;
    std::vector<std::thread> pool;
    pool.reserve(threads);
    for (unsigned w = 0; w < threads; ++w) {
        pool.emplace_back([&, w] {
            try {
                fn(w);
            } catch (const std::exception& e) {
                std::lock_guard<std::mutex> lock(mu);
                if (err.empty()) err = e.what();
            }
        });
    }
    for (std::thread& t : pool) t.join();
    if (!err.empty()) Fail(err);
}

// -- small vector helpers (idea 197's, float) ------------------------------------------------------------------------------

struct V3 {
    float x = 0.0f, y = 0.0f, z = 0.0f;
};
V3 Add(V3 a, V3 b) { return { a.x + b.x, a.y + b.y, a.z + b.z }; }
V3 Sub(V3 a, V3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
V3 Scale(V3 a, float s) { return { a.x * s, a.y * s, a.z * s }; }
V3 Cross(V3 a, V3 b) { return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; }
float Dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
float Len(V3 a) { return std::sqrt(a.x * a.x + a.y * a.y + a.z * a.z); }
V3 Norm(V3 a) {
    const float l = Len(a);
    if (l <= 0.0f) throw std::runtime_error("zero-length camera vector");
    return Scale(a, 1.0f / l);
}
V3 FromVec(const Vector3& p) { return { p.x, p.y, p.z }; }

// -- mask words (the files; on the GPU a mask is one uint per cell) ------------------------------------------------------------

/// Cell c is bit (c & 31) of word (c >> 5): the layout of masks.u32 and of idea 179's stored-mask rows.
inline bool MaskBit(const std::uint32_t* words, std::uint32_t cell) noexcept {
    return ((words[cell >> 5] >> (cell & 31u)) & 1u) != 0u;
}
inline void SetMaskBit(std::uint32_t* words, std::uint32_t cell) noexcept { words[cell >> 5] |= 1u << (cell & 31u); }
inline std::uint32_t WordsFor(std::uint32_t cells) noexcept { return (cells + 31u) / 32u; }

// -- the arms --------------------------------------------------------------------------------------------------------------

enum Arm : int {
    kAnyHit = 0, kAnyHitB, kSurface, kSurfacePerLight, kSurfaceStatic, kBest, kStored, kMap1024, kMap2048, kMap4096, kArmCount
};
constexpr const char* kArmNames[kArmCount] = { "any_hit",        "any_hit_b",     "surface",     "surface_per_light",
                                               "surface_static", "best_possible", "stored_mask", "shadow_map_1024",
                                               "shadow_map_2048", "shadow_map_4096" };
constexpr int kMapRes[3] = { 1024, 2048, 4096 };
inline bool IsMapArm(int arm) noexcept { return arm >= kMap1024; }

using ArmOrder = std::array<int, kArmCount>;

inline ArmOrder IdentityOrder() noexcept {
    ArmOrder order{};
    for (int i = 0; i < kArmCount; ++i) order[static_cast<std::size_t>(i)] = i;
    return order;
}

/// The arm order of the next round: a fresh shuffle (Fisher-Yates, in place, no allocation). Every arm once per round.
inline void ShuffleArms(std::mt19937& rng, ArmOrder& order) noexcept {
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

// -- views and lights ------------------------------------------------------------------------------------------------------

struct ViewRow {
    V3 eye, target, up;
    float fovy = 45.0f;
};

/// The views file: index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy (idea 183's and 197's columns).
std::vector<ViewRow> ReadViews(const std::string& path) {
    std::ifstream in(path);
    if (!in) Fail("cannot open views " + path);
    std::vector<ViewRow> out;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#' || line[0] == 'i') continue;
        std::vector<float> v;
        std::stringstream ss(line);
        std::string item;
        while (std::getline(ss, item, ',')) v.push_back(std::strtof(item.c_str(), nullptr));
        if (v.size() < 11) Fail("bad view line in " + path + ": " + line);
        ViewRow w;
        w.eye = { v[1], v[2], v[3] };
        w.target = { v[4], v[5], v[6] };
        w.up = { v[7], v[8], v[9] };
        w.fovy = v[10];
        out.push_back(w);
    }
    if (out.empty()) Fail("no views in " + path);
    return out;
}

struct LightRow {
    std::uint32_t view = 0;
    std::string set;
    V3 pos;
};

/// The lights file: a header line, then view,set,light,px,py,pz[,...]. Rows are grouped by view, then by set.
std::vector<LightRow> ReadLights(const std::string& path) {
    std::ifstream in(path);
    if (!in) Fail("cannot open lights " + path);
    std::vector<LightRow> out;
    std::string line;
    std::getline(in, line);  // header
    while (std::getline(in, line)) {
        if (line.empty() || line == "\r") continue;
        const std::vector<std::string> f = SplitList(line);
        if (f.size() < 6) Fail("bad light line in " + path + ": " + line);
        LightRow l;
        l.view = static_cast<std::uint32_t>(std::strtoul(f[0].c_str(), nullptr, 10));
        l.set = f[1];
        l.pos = { std::strtof(f[3].c_str(), nullptr), std::strtof(f[4].c_str(), nullptr), std::strtof(f[5].c_str(), nullptr) };
        out.push_back(l);
    }
    if (out.empty()) Fail("no lights in " + path);
    return out;
}

struct Basis {
    V3 eye, f, r, u;
    float tanHalf = 0.0f;
};

/// Idea 197's camera basis: f = normalize(target - eye), r = normalize(cross(f, up)), u = cross(r, f).
Basis MakeBasis(const ViewRow& v, float fovScale) {
    Basis b;
    b.eye = v.eye;
    b.f = Norm(Sub(v.target, v.eye));
    b.r = Norm(Cross(b.f, Norm(v.up)));
    b.u = Cross(b.r, b.f);
    const float fov = std::min(v.fovy * fovScale, kFovCapDeg);
    b.tanHalf = std::tan(fov * kPi / 360.0f);
    return b;
}

/// The ray of a pixel centre; row 0 is the top row. With aspect 1 this is idea 197's PixelRay bit for bit.
Ray PixelRay(const Basis& b, std::uint32_t px, std::uint32_t py, std::uint32_t width, std::uint32_t height, float aspect) {
    const float nx = (static_cast<float>(px) + 0.5f) / static_cast<float>(width) * 2.0f - 1.0f;
    const float ny = 1.0f - (static_cast<float>(py) + 0.5f) / static_cast<float>(height) * 2.0f;
    const V3 d = Norm(Add(b.f, Add(Scale(b.r, nx * b.tanHalf * aspect), Scale(b.u, ny * b.tanHalf))));
    Ray ray{};
    ray.position = Vector3{ b.eye.x, b.eye.y, b.eye.z };
    ray.direction = Vector3{ d.x, d.y, d.z };
    return ray;
}

// -- the scene on the CPU --------------------------------------------------------------------------------------------------

struct Scene {
    nosp::render::MeshLoadResult mesh;
    std::span<const Triangle> tris;
    CountedTree tree;
    x182::PackedTree packed;
    bool hasTree = false;
    std::vector<std::uint32_t> cellOf;   // per triangle: its cell (ClusterOfTriangle)
    std::vector<float> centroids;        // 3 per cell, cell order
    std::uint32_t cells = 0, words = 0, centroidCrc = 0;
    V3 lo, hi, centre;
    float half = 1.0f;         // half diagonal of the mesh box (the shadow offset's unit, as idea 197)
    float boundRadius = 1.0f;  // largest vertex distance from the box centre (the shadow map's fitted sphere)
};

/// The engine's bucket-4 tree through idea 182's Rebuild (recipe plain,4,48,16), checked by idea 182's CheckTree.
void BuildTree(std::span<const Triangle> tris, CountedTree& tree) {
    std::vector<BoundingBox> boxes;
    nosp::spatial::ComputeTriangleBounds(tris, boxes);
    x182::RebuildContext ctx{};
    ctx.tris = tris;
    ctx.boxes = boxes;
    ctx.sceneBounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    ctx.ct = 1.0f;
    ctx.ci = 1.2f;
    x182::TreeSpec spec;
    spec.id = "x216";
    spec.kind = "plain";
    spec.args = { "4", "48", "16" };
    std::string why;
    if (x182::Rebuild(ctx, spec, tree, why) != x182::BuildStatus::Ok) Fail("tree build: " + why);
}

void FinishTree(Scene& sc) {
    std::string why;
    if (!x182::CheckTree(sc.tree, sc.tris.size(), why)) Fail("the tree fails the checks before packing: " + why);
    if (!x182::PackN32(sc.tree, sc.packed, why)) Fail("the tree cannot be packed: " + why);
    if (sc.packed.stackNeed > kShaderStack) {
        Fail("the tree needs a stack of " + std::to_string(sc.packed.stackNeed) + " entries, the shader has " + std::to_string(kShaderStack));
    }
    sc.hasTree = true;
}

void FillCells(Scene& sc) {
    const nosp::spatial::TriangleClusterSet set = nosp::spatial::TriangleClusterSet::Build(sc.tris, nosp::spatial::ClusterConfig{ 64 });
    const auto clusters = set.Clusters();
    const auto of = set.ClusterOfTriangle();
    sc.cellOf.assign(of.begin(), of.end());
    sc.cells = static_cast<std::uint32_t>(clusters.size());
    sc.words = WordsFor(sc.cells);
    sc.centroids.resize(3 * clusters.size());
    for (std::size_t c = 0; c < clusters.size(); ++c) {
        sc.centroids[3 * c] = clusters[c].centroid.x;
        sc.centroids[3 * c + 1] = clusters[c].centroid.y;
        sc.centroids[3 * c + 2] = clusters[c].centroid.z;
    }
    sc.centroidCrc = CentroidCrc(sc.centroids.data(), sc.centroids.size());
    sc.lo = { 1e30f, 1e30f, 1e30f };
    sc.hi = { -1e30f, -1e30f, -1e30f };
    for (const Triangle& t : sc.tris) {
        for (const Vector3& p : { t.v0, t.v1, t.v2 }) {
            sc.lo = { std::min(sc.lo.x, p.x), std::min(sc.lo.y, p.y), std::min(sc.lo.z, p.z) };
            sc.hi = { std::max(sc.hi.x, p.x), std::max(sc.hi.y, p.y), std::max(sc.hi.z, p.z) };
        }
    }
    sc.centre = Scale(Add(sc.lo, sc.hi), 0.5f);
    sc.half = 0.5f * Len(Sub(sc.hi, sc.lo));
    if (!(sc.half > 0.0f)) Fail("the mesh box has no size");
    sc.boundRadius = 0.0f;
    for (const Triangle& t : sc.tris) {
        for (const Vector3& p : { t.v0, t.v1, t.v2 }) sc.boundRadius = std::max(sc.boundRadius, Len(Sub(FromVec(p), sc.centre)));
    }
}

/// The mesh, its cells and (when asked) its tree. With --tree-cache the built tree is written with idea 182's
/// WriteTreeFile and read back on a later call (checked again by CheckTree, so a stale file cannot pass).
void LoadScene(Scene& sc, const Args& a, bool needTree) {
    const std::string path = a.Need("--mesh");
    sc.mesh = nosp::render::LoadObjMesh(path);
    if (!sc.mesh.ok || sc.mesh.mesh.Empty()) Fail("mesh has no usable triangles: " + path);
    sc.tris = std::span<const Triangle>{ sc.mesh.mesh.triangles };
    FillCells(sc);
    std::printf("%s mesh: triangles=%zu clusters=%u centroid_crc=%08x\n", kTag, sc.tris.size(), sc.cells, sc.centroidCrc);
    std::fflush(stdout);
    if (!needTree) return;
    const std::string cache = a.Str("--tree-cache");
    bool loaded = false;
    if (!cache.empty()) {
        std::string why;
        std::ifstream probe(cache, std::ios::binary);
        if (probe && x182::ReadTreeFile(cache, sc.tree, why)) {
            std::string bad;
            loaded = x182::CheckTree(sc.tree, sc.tris.size(), bad);
            if (!loaded) std::printf("%s tree cache %s does not fit this mesh (%s); building\n", kTag, cache.c_str(), bad.c_str());
        }
    }
    if (!loaded) {
        BuildTree(sc.tris, sc.tree);
        if (!cache.empty() && !x182::WriteTreeFile(cache, sc.tree)) Fail("cannot write the tree cache " + cache);
    }
    FinishTree(sc);
    std::printf("%s tree: nodes=%zu prims=%zu depth=%u stack=%u %s\n", kTag, sc.tree.nodes.size(), sc.tree.primIndices.size(),
                sc.tree.maxDepth, sc.packed.stackNeed, loaded ? "(from the cache)" : "(built)");
    std::fflush(stdout);
}

// -- the CPU walks ---------------------------------------------------------------------------------------------------------

struct WalkOut {
    bool hit = false;
    std::uint32_t box = 0, tri = 0;
};

/// The any-hit walk of the binary tree with the engine's own slab and triangle tests: a node's box is tested when it
/// is popped, the near child is visited first, and the walk stops at the first triangle with 0 <= t <= tMax. This is
/// the walk of idea 197's count tool and of shadow.comp. `stack` holds at least nodes + 2 entries.
WalkOut AnyHitCpu(const CountedTree& tree, std::span<const Triangle> tris, const Ray& ray, float tMax,
                  std::vector<std::uint32_t>& stack) {
    WalkOut out;
    if (tree.nodes.empty()) return out;
    const Vector3 invDir = { 1.0f / ray.direction.x, 1.0f / ray.direction.y, 1.0f / ray.direction.z };
    const std::size_t cap = stack.size();
    std::size_t sp = 0;
    stack[sp++] = 0;
    while (sp > 0) {
        const std::uint32_t idx = stack[--sp];
        const CountedNode& node = tree.nodes[idx];
        ++out.box;
        if (nosp::spatial::detail::SlabTestInv(node.box, ray, invDir, tMax) < 0.0f) continue;
        if (node.childCount == 0) {
            for (std::uint32_t k = 0; k < node.primCount; ++k) {
                const std::uint32_t prim = tree.primIndices[node.firstPrim + k];
                ++out.tri;
                const float t = nosp::spatial::detail::TriIntersect(tris[prim], ray);
                if (t >= 0.0f && t <= tMax) {
                    out.hit = true;
                    return out;
                }
            }
            continue;
        }
        if (sp + 2 > cap) throw std::runtime_error("any-hit walk: stack too small for the tree");
        const std::uint32_t first = node.firstChild;
        const std::uint32_t nearIdx = nosp::spatial::detail::NearIsFirstChild(node.axis, ray) ? first : first + 1u;
        const std::uint32_t farIdx = nearIdx == first ? first + 1u : first;
        stack[sp++] = farIdx;
        stack[sp++] = nearIdx;
    }
    return out;
}

struct Hit {
    std::uint32_t pixel = 0;  // y * width + x
    V3 p, n;                  // the point, and the normal turned toward the camera
    std::uint32_t cell = 0;
};

/// Idea 197's MakeSeed: the point, the triangle's unit normal turned toward the camera, the triangle's cell.
Hit MakeHit(const Ray& ray, float t, const Triangle& tri, std::uint32_t cell, std::uint32_t pixel) {
    const V3 v0 = FromVec(tri.v0), v1 = FromVec(tri.v1), v2 = FromVec(tri.v2);
    const V3 dir{ ray.direction.x, ray.direction.y, ray.direction.z };
    V3 n = Cross(Sub(v1, v0), Sub(v2, v0));
    const float l = Len(n);
    n = (l > 0.0f) ? Scale(n, 1.0f / l) : Scale(dir, -1.0f);
    if (Dot(n, dir) > 0.0f) n = Scale(n, -1.0f);
    Hit h;
    h.pixel = pixel;
    h.p = { ray.position.x + ray.direction.x * t, ray.position.y + ray.direction.y * t, ray.position.z + ray.direction.z * t };
    h.n = n;
    h.cell = cell;
    return h;
}

/// The primary picture of one view on the CPU (the engine's counted kernel, as idea 197), row-major hit order.
void PrimaryHits(const Scene& sc, const Basis& b, std::uint32_t width, std::uint32_t height, unsigned threads, std::vector<Hit>& out) {
    const float aspect = static_cast<float>(width) / static_cast<float>(height);
    std::vector<std::vector<Hit>> parts(threads);
    Parallel(threads, [&](unsigned w) {
        CountedScratch scratch;
        scratch.Reserve(sc.tree);
        const std::uint32_t y0 = static_cast<std::uint32_t>(std::uint64_t{ height } * w / threads);
        const std::uint32_t y1 = static_cast<std::uint32_t>(std::uint64_t{ height } * (w + 1) / threads);
        std::vector<Hit>& mine = parts[w];
        for (std::uint32_t py = y0; py < y1; ++py) {
            for (std::uint32_t px = 0; px < width; ++px) {
                const Ray ray = PixelRay(b, px, py, width, height, aspect);
                const RayHit h = nosp::spatial::TraverseCountedTree<true>(sc.tree, sc.tris, ray, scratch, nullptr, 0.0f, kInfT);
                if (h.t < 0.0f) continue;
                if (h.prim >= sc.cellOf.size()) throw std::runtime_error("a hit triangle is outside the mesh");
                mine.push_back(MakeHit(ray, h.t, sc.tris[h.prim], sc.cellOf[h.prim], py * width + px));
            }
        }
    });
    out.clear();
    for (const std::vector<Hit>& part : parts) out.insert(out.end(), part.begin(), part.end());
}

struct LightSlot {
    std::uint32_t rayBase = 0, rayCount = 0, backfacing = 0;
    V3 pos;
    std::size_t row = 0;   // row of the lights file
    float vp[16] = {};     // the shadow map's light view-projection (column-major)
};

/// One frame: the lights of one set of one view (consecutive slots, at most kFrameLights).
struct Frame {
    std::uint32_t first = 0, count = 0;
    std::uint32_t rays = 0;  // facing rays of the frame's lights
};

/// One view's shadow rays, all its lights in one array (the layout of the GPU buffers).
struct ViewData {
    std::vector<Hit> hits;
    std::vector<float> rays;              // 8 per ray: origin, tmax, direction, 0
    std::vector<std::uint32_t> cell;      // per ray
    std::vector<std::uint32_t> hitIndex;  // per ray: index into hits
    std::vector<LightSlot> slots;         // per light of the view
    std::vector<Frame> frames;            // the lights grouped by set
    std::vector<std::uint8_t> exact;      // per ray: 1 = in shadow by the exact walk
    std::vector<std::uint32_t> best;      // per light and cell: 1 = kept by the exact per-cell mask (lights x cells)
    [[nodiscard]] std::size_t RayCount() const noexcept { return cell.size(); }
};

/// The light view-projection of the shadow map: a perspective frustum from the light, fitted to the mesh's sphere.
void LightViewProj(V3 light, V3 centre, float radius, float out[16]) {
    const double lx = light.x, ly = light.y, lz = light.z;
    double f[3] = { centre.x - lx, centre.y - ly, centre.z - lz };
    const double dist = std::sqrt(f[0] * f[0] + f[1] * f[1] + f[2] * f[2]);
    if (!(dist > 0.0)) {
        f[0] = 0.0; f[1] = 0.0; f[2] = -1.0;
    } else {
        for (double& c : f) c /= dist;
    }
    const double up[3] = { std::fabs(f[1]) > 0.99 ? 1.0 : 0.0, std::fabs(f[1]) > 0.99 ? 0.0 : 1.0, 0.0 };
    double s[3] = { f[1] * up[2] - f[2] * up[1], f[2] * up[0] - f[0] * up[2], f[0] * up[1] - f[1] * up[0] };
    const double sl = std::sqrt(s[0] * s[0] + s[1] * s[1] + s[2] * s[2]);
    for (double& c : s) c /= sl;
    const double u[3] = { s[1] * f[2] - s[2] * f[1], s[2] * f[0] - s[0] * f[2], s[0] * f[1] - s[1] * f[0] };
    const double view[4][4] = { { s[0], s[1], s[2], -(s[0] * lx + s[1] * ly + s[2] * lz) },
                                { u[0], u[1], u[2], -(u[0] * lx + u[1] * ly + u[2] * lz) },
                                { -f[0], -f[1], -f[2], f[0] * lx + f[1] * ly + f[2] * lz },
                                { 0.0, 0.0, 0.0, 1.0 } };
    const double r = radius;
    const double sinA = std::min(dist > 0.0 ? r / dist : 0.995, 0.995);
    const double tanHalf = std::tan(std::asin(sinA)) * 1.02;
    const double zn = std::max(dist - r, 1.0e-3 * std::max(dist, 1.0e-6)) * 0.98;
    const double zf = (dist + r) * 1.02;
    const double a = 1.0 / tanHalf;
    const double proj[4][4] = { { a, 0.0, 0.0, 0.0 },
                                { 0.0, a, 0.0, 0.0 },
                                { 0.0, 0.0, -(zf + zn) / (zf - zn), -2.0 * zf * zn / (zf - zn) },
                                { 0.0, 0.0, -1.0, 0.0 } };
    for (int row = 0; row < 4; ++row) {
        for (int col = 0; col < 4; ++col) {
            double acc = 0.0;
            for (int k = 0; k < 4; ++k) acc += proj[row][k] * view[k][col];
            out[col * 4 + row] = static_cast<float>(acc);
        }
    }
}

/// The facing shadow rays of every light of a view (idea 197's rule and float order), and the view's frames.
void BuildRays(const Scene& sc, const std::vector<LightRow>& lights, const std::vector<std::size_t>& rows, float epsRel, ViewData& vd) {
    const float tol = epsRel * sc.half;
    vd.rays.clear();
    vd.cell.clear();
    vd.hitIndex.clear();
    vd.frames.clear();
    vd.slots.assign(rows.size(), LightSlot{});
    for (std::size_t li = 0; li < rows.size(); ++li) {
        LightSlot& s = vd.slots[li];
        s.row = rows[li];
        s.pos = lights[rows[li]].pos;
        s.rayBase = static_cast<std::uint32_t>(vd.cell.size());
        LightViewProj(s.pos, sc.centre, sc.boundRadius, s.vp);
        for (std::size_t i = 0; i < vd.hits.size(); ++i) {
            const Hit& h = vd.hits[i];
            if (Dot(h.n, Sub(s.pos, h.p)) <= 0.0f) {
                ++s.backfacing;
                continue;
            }
            const V3 o = Add(h.p, Scale(h.n, tol));
            const V3 d = Sub(s.pos, o);
            const float dist = Len(d);
            if (!(dist > 0.0f)) Fail("a light sits on a visible point");
            const V3 dir = Scale(d, 1.0f / dist);
            const float ray[8] = { o.x, o.y, o.z, dist, dir.x, dir.y, dir.z, 0.0f };
            vd.rays.insert(vd.rays.end(), ray, ray + 8);
            vd.cell.push_back(h.cell);
            vd.hitIndex.push_back(static_cast<std::uint32_t>(i));
        }
        s.rayCount = static_cast<std::uint32_t>(vd.cell.size()) - s.rayBase;
        const bool sameFrame = !vd.frames.empty() && vd.frames.back().count < kFrameLights &&
                               lights[rows[vd.frames.back().first]].set == lights[rows[li]].set;
        if (!sameFrame) vd.frames.push_back(Frame{ static_cast<std::uint32_t>(li), 0u, 0u });
        ++vd.frames.back().count;
        vd.frames.back().rays += s.rayCount;
    }
}

/// The exact answers of every ray of the view by the CPU walk (and its test counts, when asked).
void ExactCpu(const Scene& sc, ViewData& vd, unsigned threads, std::vector<std::uint32_t>* box, std::vector<std::uint32_t>* tri) {
    const std::size_t n = vd.RayCount();
    vd.exact.assign(n, 0);
    if (box != nullptr) box->assign(n, 0);
    if (tri != nullptr) tri->assign(n, 0);
    Parallel(threads, [&](unsigned w) {
        std::vector<std::uint32_t> stack(sc.tree.nodes.size() + 2);
        const std::size_t i0 = n * w / threads, i1 = n * (w + 1) / threads;
        for (std::size_t i = i0; i < i1; ++i) {
            const float* r = vd.rays.data() + 8 * i;
            Ray ray{};
            ray.position = Vector3{ r[0], r[1], r[2] };
            ray.direction = Vector3{ r[4], r[5], r[6] };
            const WalkOut o = AnyHitCpu(sc.tree, sc.tris, ray, r[3], stack);
            vd.exact[i] = o.hit ? 1 : 0;
            if (box != nullptr) (*box)[i] = o.box;
            if (tri != nullptr) (*tri)[i] = o.tri;
        }
    });
}

/// The best possible mask of every light of the view, one value per cell (1 = kept): a cell is hidden only when it
/// has facing rays and every one of them is occluded (idea 197's rule). It can declare no lit point.
void BuildBest(const Scene& sc, ViewData& vd) {
    vd.best.assign(vd.slots.size() * std::size_t{ sc.cells }, 0u);
    std::vector<std::uint32_t> in(sc.cells), occluded(sc.cells);
    for (std::size_t li = 0; li < vd.slots.size(); ++li) {
        const LightSlot& s = vd.slots[li];
        std::fill(in.begin(), in.end(), 0u);
        std::fill(occluded.begin(), occluded.end(), 0u);
        for (std::uint32_t i = s.rayBase; i < s.rayBase + s.rayCount; ++i) {
            ++in[vd.cell[i]];
            if (vd.exact[i] != 0) ++occluded[vd.cell[i]];
        }
        std::uint32_t* keep = vd.best.data() + li * std::size_t{ sc.cells };
        for (std::uint32_t c = 0; c < sc.cells; ++c) keep[c] = (in[c] > 0 && occluded[c] == in[c]) ? 0u : 1u;
    }
}

void PrepareCpu(const Scene& sc, const ViewRow& view, const std::vector<LightRow>& lights, const std::vector<std::size_t>& rows,
                std::uint32_t width, std::uint32_t height, float fovScale, float epsRel, unsigned threads, ViewData& vd) {
    const Basis b = MakeBasis(view, fovScale);
    PrimaryHits(sc, b, width, height, threads, vd.hits);
    BuildRays(sc, lights, rows, epsRel, vd);
}

// -- run settings shared by the modes --------------------------------------------------------------------------------------

struct Run {
    std::vector<ViewRow> views;
    std::vector<LightRow> lights;
    std::vector<std::vector<std::size_t>> rowsOfView;  // per view: its rows of the lights file
    std::uint32_t maxLights = 0;
    std::uint32_t width = 1920, height = 1080;
    float fovScale = 1.0f, epsRel = 1.0e-4f;
    unsigned threads = 1;
    std::string outDir;
};

Run ReadRun(const Args& a, bool needViews) {
    Run r;
    r.outDir = a.Need("--out");
    MakeDir(r.outDir);
    int w = 0, h = 0;
    if (std::sscanf(a.Str("--size", "1920x1080").c_str(), "%dx%d", &w, &h) != 2 || w <= 0 || h <= 0 || w > 8192 || h > 8192) {
        Fail("--size WxH expected", 2);
    }
    r.width = static_cast<std::uint32_t>(w);
    r.height = static_cast<std::uint32_t>(h);
    r.fovScale = static_cast<float>(a.Num("--fov-scale", 1.0));
    r.epsRel = static_cast<float>(a.Num("--eps", 1.0e-4));
    if (!(r.fovScale > 0.0f) || !(r.epsRel > 0.0f)) Fail("bad --fov-scale or --eps", 2);
    const unsigned hw = std::max(1u, std::thread::hardware_concurrency());
    r.threads = static_cast<unsigned>(a.Num("--threads", std::min(16u, hw)));
    if (r.threads == 0 || r.threads > 256) Fail("bad --threads", 2);
    r.lights = ReadLights(a.Need("--lights"));
    const std::vector<std::string> sets = SplitList(a.Str("--sets"));
    std::size_t viewCount = 0;
    if (needViews) {
        r.views = ReadViews(a.Need("--views"));
        const std::size_t maxViews = static_cast<std::size_t>(a.Num("--max-views", 0));
        if (maxViews != 0 && maxViews < r.views.size()) r.views.resize(maxViews);
        viewCount = r.views.size();
    } else {
        for (const LightRow& l : r.lights) viewCount = std::max<std::size_t>(viewCount, l.view + 1u);
    }
    r.rowsOfView.assign(viewCount, {});
    for (std::size_t i = 0; i < r.lights.size(); ++i) {
        const LightRow& l = r.lights[i];
        if (l.view >= viewCount) continue;  // a view cut by --max-views
        if (!sets.empty() && std::find(sets.begin(), sets.end(), l.set) == sets.end()) continue;
        r.rowsOfView[l.view].push_back(i);
    }
    for (const auto& rows : r.rowsOfView) r.maxLights = std::max<std::uint32_t>(r.maxLights, static_cast<std::uint32_t>(rows.size()));
    if (r.maxLights == 0) Fail("no light belongs to a view of this run");
    return r;
}

// -- the window and the GPU ------------------------------------------------------------------------------------------------

struct Window {
    std::string renderer, version;
    Window() {
        SetTraceLogLevel(LOG_WARNING);
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(64, 64, "nosp_x216_shadow_timed");
        if (!IsWindowReady()) Fail("no window: the GL context could not be made", 5);
        std::string err;
        if (!LoadGl(err)) Fail(err, 5);
        renderer = reinterpret_cast<const char*>(gl.GetString(kRenderer));
        GLint major = 0, minor = 0;
        gl.GetIntegerv(kMajor, &major);
        gl.GetIntegerv(kMinor, &minor);
        version = std::to_string(major) + "." + std::to_string(minor);
        if (major < 4 || (major == 4 && minor < 3)) Fail("OpenGL " + version + ": compute shaders need 4.3", 5);
        GLint bindings = 0;
        gl.GetIntegerv(kMaxStorageBindings, &bindings);
        if (bindings < 11) Fail("the GL context has " + std::to_string(bindings) + " storage buffer bindings, the passes need 11", 5);
        std::printf("renderer: %s (GL %s)\n", renderer.c_str(), version.c_str());
        std::fflush(stdout);
    }
    ~Window() {
        if (IsWindowReady()) CloseWindow();
    }
    Window(const Window&) = delete;
    Window& operator=(const Window&) = delete;
};

struct ShadowProg {
    GLuint id = 0;
    GLint rays = -1, rayBase = -1, root = -1, maskBase = -1, maskBit = -1;
};

struct ScoreProg {
    GLuint id = 0;
    GLint th = -1, d = -1, units = -1, lights = -1, inside = -1, outBase = -1, tau = -1;
    bool vertex = false;
};

struct Gpu {
    std::uint32_t cells = 0, words = 0, maxLights = 0;
    GLuint nodes = 0, prims = 0, tris = 0;
    GLuint rays = 0, cellBuf = 0, answer = 0, counts = 0;
    std::size_t rayCap = 0;
    ShadowProg plain, plainB, masked, plainCount, maskedCount;
    ScoreProg scoreCompute, scoreVertex;  // one source, two builds (idea 179's two passes)
    bool vertexOk = false;                // the driver lets a vertex shader write storage buffers
    bool frameVertex = false;             // the pass the `surface` arm uses for its frame
    std::uint32_t featureCount = 0;       // D of the models (one scoring program serves them all)
    std::uint32_t thVecs = 0;             // 1 + D / 2: vec4 count of one light's coefficients
    std::size_t thetaFloats = 0;          // 4 + 2 D
    GLuint emptyVao = 0;
    GLuint depth = 0, compare = 0;
    GLint depthVp = -1, cmpDepth = -1, cmpVp = -1, cmpRes = -1, cmpBias = -1, cmpRays = -1, cmpRayBase = -1;
    GLuint vao = 0, vbo = 0, fbo[3] = { 0, 0, 0 }, depthTex[3] = { 0, 0, 0 };
    GLsizei vertexCount = 0;
    float bias = 0.002f;
    std::vector<float> theta;             // the coefficients of a frame's lights (kFrameLights blocks of thetaFloats)
    std::vector<std::uint32_t> readback;  // answers read back (untimed)
    // Regions of a model's mask buffer, each `cells` values (one uint per cell): all ones, the scratch of the scoring
    // arms, one static mask per light of the view, one best possible mask per light, one stored mask per light.
    [[nodiscard]] std::uint32_t OnesBase() const noexcept { return 0; }
    [[nodiscard]] std::uint32_t ScratchBase() const noexcept { return cells; }
    [[nodiscard]] std::uint32_t StaticBase(std::size_t li) const noexcept { return static_cast<std::uint32_t>(2 + li) * cells; }
    [[nodiscard]] std::uint32_t BestBase(std::size_t li) const noexcept { return static_cast<std::uint32_t>(2 + maxLights + li) * cells; }
    [[nodiscard]] std::uint32_t StoredBase(std::size_t li) const noexcept { return static_cast<std::uint32_t>(2 + 2 * maxLights + li) * cells; }
    [[nodiscard]] std::size_t RegionValues() const noexcept { return (2 + 3 * std::size_t{ maxLights }) * cells; }
};

GLuint NewBuffer(GLenum target, std::size_t bytes, const void* data, GLenum usage) {
    GLuint id = 0;
    gl.GenBuffers(1, &id);
    gl.BindBuffer(target, id);
    gl.BufferData(target, static_cast<GLsizeiptr>(std::max<std::size_t>(bytes, 16)), data, usage);
    return id;
}

ShadowProg MakeShadowProg(const std::string& defines) {
    ShadowProg p;
    std::string err;
    p.id = MakeProgram({ { kComputeShader, WithDefines(kShadowShaderSource, defines) } }, err);
    if (p.id == 0) Fail(err, 5);
    p.rays = gl.GetUniformLocation(p.id, "uRays");
    p.rayBase = gl.GetUniformLocation(p.id, "uRayBase");
    p.root = gl.GetUniformLocation(p.id, "uRoot");
    p.maskBase = gl.GetUniformLocation(p.id, "uMaskBase");
    p.maskBit = gl.GetUniformLocation(p.id, "uMaskBit");
    gl.UseProgram(p.id);
    gl.Uniform1ui(p.root, 0u);  // one tree, its root is node 0
    return p;
}

ScoreProg MakeScoreProg(std::uint32_t thVecs, bool vertex) {
    ScoreProg p;
    p.vertex = vertex;
    std::string err;
    const std::string defines = "#define X216_TH_VECS " + std::to_string(thVecs) + "\n" + (vertex ? "#define VERTEX_PASS\n" : "");
    if (vertex) {
        p.id = MakeProgram({ { kVertexShader, WithDefines(kScoreShaderSource, defines) }, { kFragmentShader, std::string(kDepthFragSource) } }, err);
    } else {
        p.id = MakeProgram({ { kComputeShader, WithDefines(kScoreShaderSource, defines) } }, err);
    }
    if (p.id == 0) Fail(err, 5);
    p.th = gl.GetUniformLocation(p.id, "th[0]");
    p.d = gl.GetUniformLocation(p.id, "featureCount");
    p.units = gl.GetUniformLocation(p.id, "unitCount");
    p.lights = gl.GetUniformLocation(p.id, "lightCount");
    p.inside = gl.GetUniformLocation(p.id, "insideBits");
    p.outBase = gl.GetUniformLocation(p.id, "outBase");
    p.tau = gl.GetUniformLocation(p.id, "tau");
    return p;
}

/// The two builds of the scoring pass for models of D features. `wantVertex`: the `surface` arm asks for the
/// vertex-stage pass (it falls back to the compute pass when the driver cannot write storage buffers from a vertex shader).
void MakeScorePrograms(Gpu& g, std::uint32_t featureCount, bool wantVertex) {
    g.featureCount = featureCount;
    g.thVecs = 1u + featureCount / 2u;
    g.thetaFloats = 4u + 2u * std::size_t{ featureCount };
    g.theta.assign(kFrameLights * g.thetaFloats, 0.0f);
    g.scoreCompute = MakeScoreProg(g.thVecs, false);
    GLint blocks = 0;
    gl.GetIntegerv(kMaxVertexStorageBlocks, &blocks);
    g.vertexOk = blocks >= 3;
    gl.GenVertexArrays(1, &g.emptyVao);
    if (g.vertexOk) g.scoreVertex = MakeScoreProg(g.thVecs, true);
    g.frameVertex = wantVertex && g.vertexOk;
    std::printf("score_pass: %s (vertex stage %s)\n", g.frameVertex ? "vertex" : "compute", g.vertexOk ? "available" : "not available");
    std::fflush(stdout);
}

/// The tree, the walk programs and the per-view buffers. `maps`: also the shadow map passes. `counting`: also the
/// counting builds. Buffer bindings stay fixed for the whole run (the scoring pass uses 8, 9 and 10).
void InitGpu(Gpu& g, const Scene& sc, std::uint32_t maxLights, bool maps, bool counting, float bias) {
    g.cells = sc.cells;
    g.words = sc.words;
    g.maxLights = maxLights;
    g.bias = bias;
    g.nodes = NewBuffer(kStorageBuffer, sc.packed.words.size() * 4, sc.packed.words.data(), kStaticDraw);
    g.prims = NewBuffer(kStorageBuffer, sc.packed.prims.size() * 4, sc.packed.prims.data(), kStaticDraw);
    {
        std::vector<float> packed(sc.tris.size() * 12u, 0.0f);
        for (std::size_t i = 0; i < sc.tris.size(); ++i) {
            const Triangle& t = sc.tris[i];
            float* p = packed.data() + 12u * i;
            p[0] = t.v0.x; p[1] = t.v0.y; p[2] = t.v0.z;
            p[4] = t.v1.x - t.v0.x; p[5] = t.v1.y - t.v0.y; p[6] = t.v1.z - t.v0.z;    // e1, as the CPU test computes it
            p[8] = t.v2.x - t.v0.x; p[9] = t.v2.y - t.v0.y; p[10] = t.v2.z - t.v0.z;   // e2
        }
        g.tris = NewBuffer(kStorageBuffer, packed.size() * 4, packed.data(), kStaticDraw);
    }
    gl.GenBuffers(1, &g.rays);
    gl.GenBuffers(1, &g.cellBuf);
    gl.GenBuffers(1, &g.answer);
    gl.GenBuffers(1, &g.counts);

    g.plain = MakeShadowProg("");
    g.plainB = MakeShadowProg("");
    g.masked = MakeShadowProg("#define X216_MASKED\n");
    if (counting) {
        g.plainCount = MakeShadowProg("#define X216_COUNT\n");
        g.maskedCount = MakeShadowProg("#define X216_MASKED\n#define X216_COUNT\n");
    }
    std::string err;
    if (maps) {
        g.depth = MakeProgram({ { kVertexShader, std::string(kDepthVertSource) }, { kFragmentShader, std::string(kDepthFragSource) } }, err);
        if (g.depth == 0) Fail(err, 5);
        g.depthVp = gl.GetUniformLocation(g.depth, "uLightViewProj");
        g.compare = MakeProgram({ { kComputeShader, std::string(kCompareShaderSource) } }, err);
        if (g.compare == 0) Fail(err, 5);
        g.cmpDepth = gl.GetUniformLocation(g.compare, "uDepth");
        g.cmpVp = gl.GetUniformLocation(g.compare, "uLightViewProj");
        g.cmpRes = gl.GetUniformLocation(g.compare, "uRes");
        g.cmpBias = gl.GetUniformLocation(g.compare, "uBias");
        g.cmpRays = gl.GetUniformLocation(g.compare, "uRays");
        g.cmpRayBase = gl.GetUniformLocation(g.compare, "uRayBase");
        gl.UseProgram(g.compare);
        gl.Uniform1i(g.cmpDepth, 0);
        gl.Uniform1f(g.cmpBias, g.bias);
        // The whole statue as a triangle soup (three floats per vertex).
        std::vector<float> soup(sc.tris.size() * 9u);
        for (std::size_t i = 0; i < sc.tris.size(); ++i) {
            const Triangle& t = sc.tris[i];
            const float v[9] = { t.v0.x, t.v0.y, t.v0.z, t.v1.x, t.v1.y, t.v1.z, t.v2.x, t.v2.y, t.v2.z };
            std::memcpy(soup.data() + 9u * i, v, sizeof(v));
        }
        gl.GenVertexArrays(1, &g.vao);
        gl.BindVertexArray(g.vao);
        g.vbo = NewBuffer(kArrayBuffer, soup.size() * 4, soup.data(), kStaticDraw);
        gl.VertexAttribPointer(0, 3, kFloat, 0, 0, nullptr);
        gl.EnableVertexAttribArray(0);
        g.vertexCount = static_cast<GLsizei>(sc.tris.size() * 3u);
        for (int r = 0; r < 3; ++r) {
            gl.GenTextures(1, &g.depthTex[r]);
            gl.BindTexture(kTexture2D, g.depthTex[r]);
            gl.TexStorage2D(kTexture2D, 1, kDepth32F, kMapRes[r], kMapRes[r]);
            gl.TexParameteri(kTexture2D, kMinFilter, static_cast<GLint>(kNearest));
            gl.TexParameteri(kTexture2D, kMagFilter, static_cast<GLint>(kNearest));
            gl.TexParameteri(kTexture2D, kWrapS, static_cast<GLint>(kClampToEdge));
            gl.TexParameteri(kTexture2D, kWrapT, static_cast<GLint>(kClampToEdge));
            gl.GenFramebuffers(1, &g.fbo[r]);
            gl.BindFramebuffer(kFramebuffer, g.fbo[r]);
            gl.FramebufferTexture2D(kFramebuffer, kDepthAttachment, kTexture2D, g.depthTex[r], 0);
            if (gl.CheckFramebufferStatus(kFramebuffer) != kFramebufferComplete) {
                // A driver that wants a colour target: add one of the same size (nothing is written to it).
                GLuint colour = 0;
                gl.GenTextures(1, &colour);
                gl.BindTexture(kTexture2D, colour);
                gl.TexStorage2D(kTexture2D, 1, kRGBA8, kMapRes[r], kMapRes[r]);
                gl.FramebufferTexture2D(kFramebuffer, kColorAttachment0, kTexture2D, colour, 0);
                if (gl.CheckFramebufferStatus(kFramebuffer) != kFramebufferComplete) Fail("the shadow map framebuffer is incomplete", 5);
            }
        }
        gl.BindFramebuffer(kFramebuffer, 0);
        gl.Enable(kDepthTest);
        gl.DepthFunc(kLess);
        gl.DepthMask(1);
        gl.Disable(kCullFaceCap);  // both sides, as the double-sided ray test
        gl.ActiveTexture(kTexture0);
    }
    gl.BindBufferBase(kStorageBuffer, 0, g.nodes);
    gl.BindBufferBase(kStorageBuffer, 1, g.prims);
    gl.BindBufferBase(kStorageBuffer, 2, g.tris);
    gl.BindBufferBase(kStorageBuffer, 3, g.rays);
    gl.BindBufferBase(kStorageBuffer, 4, g.cellBuf);
    gl.BindBufferBase(kStorageBuffer, 5, g.answer);
    gl.BindBufferBase(kStorageBuffer, 7, g.counts);
    if (gl.GetError() != 0) Fail("a GL error while the passes were set up", 5);
}

/// The rays and cells of a view on the GPU (outside timing). The buffers grow, never shrink.
void UploadView(Gpu& g, const ViewData& vd) {
    const std::size_t n = std::max<std::size_t>(vd.RayCount(), 1);
    if (n > g.rayCap) {
        const std::size_t cap = n + n / 4;
        gl.BindBuffer(kStorageBuffer, g.rays);
        gl.BufferData(kStorageBuffer, static_cast<GLsizeiptr>(cap * 32), nullptr, kDynamicDraw);
        gl.BindBuffer(kStorageBuffer, g.cellBuf);
        gl.BufferData(kStorageBuffer, static_cast<GLsizeiptr>(cap * 4), nullptr, kDynamicDraw);
        gl.BindBuffer(kStorageBuffer, g.answer);
        gl.BufferData(kStorageBuffer, static_cast<GLsizeiptr>(cap * 4), nullptr, kDynamicDraw);
        gl.BindBuffer(kStorageBuffer, g.counts);
        gl.BufferData(kStorageBuffer, static_cast<GLsizeiptr>(cap * 8), nullptr, kDynamicDraw);
        g.rayCap = cap;
        g.readback.resize(cap * 2);
        // The indexed bindings are made again after a new store.
        gl.BindBufferBase(kStorageBuffer, 3, g.rays);
        gl.BindBufferBase(kStorageBuffer, 4, g.cellBuf);
        gl.BindBufferBase(kStorageBuffer, 5, g.answer);
        gl.BindBufferBase(kStorageBuffer, 7, g.counts);
    }
    if (vd.RayCount() > 0) {
        gl.BindBuffer(kStorageBuffer, g.rays);
        gl.BufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(vd.rays.size() * 4), vd.rays.data());
        gl.BindBuffer(kStorageBuffer, g.cellBuf);
        gl.BufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(vd.cell.size() * 4), vd.cell.data());
    }
    gl.Finish();
}

/// The answers of the view's rays (untimed: a barrier and a read-back).
void ReadAnswers(Gpu& g, std::size_t rays, std::vector<std::uint32_t>& out) {
    out.assign(rays, 0u);
    if (rays == 0) return;
    gl.MemoryBarrier(kAllBarriers);
    gl.BindBuffer(kStorageBuffer, g.answer);
    gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(rays * 4), out.data());
}

// -- models on the GPU -----------------------------------------------------------------------------------------------------

struct ModelGpu {
    std::string label, path;
    FieldHost* host = nullptr;
    StoredHost* stored = nullptr;
    FieldInfo info;
    std::vector<float> xn;      // cells x 3, the normalised centroids
    GLuint xnBuf = 0, tableBuf = 0, maskBuf = 0;
    // Per light of the current view:
    std::vector<std::uint8_t> inside;        // inside the trained shells
    std::vector<std::uint32_t> staticBase;   // the static mask's region (the ones region when outside)
    std::vector<std::uint32_t> storedBase;   // the stored mask's region (the ones region when outside)
    std::vector<std::uint32_t> storedCells;  // the stored masks of the view, one value per cell (lights x cells)
    std::string csv;            // this model's output rows
};

void FreeModels(std::vector<ModelGpu>& models) {
    for (ModelGpu& m : models) {
        FreeField(m.host);
        FreeStored(m.stored);
        m.host = nullptr;
        m.stored = nullptr;
    }
}

/// Reads --fields, --labels and (when needed) --stored; checks each model against the mesh's cells; builds the
/// scoring programs; uploads each table and makes each model's mask buffer. `cpuTable`: also keep the decoded table.
std::vector<ModelGpu> LoadModels(const Args& a, const Scene& sc, Gpu& g, bool needStored, bool cpuTable) {
    const std::vector<std::string> fields = SplitList(a.Need("--fields"));
    const std::vector<std::string> labels = SplitList(a.Need("--labels"));
    const std::vector<std::string> stored = SplitList(a.Str("--stored"));
    if (fields.empty() || labels.size() != fields.size()) Fail("--fields and --labels need the same number of entries", 2);
    if (needStored && stored.size() != fields.size()) Fail("--stored needs one stored-mask file per model", 2);
    const std::string pass = a.Str("--score-pass", "vertex");
    if (pass != "vertex" && pass != "compute") Fail("--score-pass is vertex or compute", 2);
    std::vector<ModelGpu> models(fields.size());
    for (std::size_t i = 0; i < fields.size(); ++i) {
        ModelGpu& m = models[i];
        m.label = labels[i];
        m.path = fields[i];
        m.host = LoadField(fields[i]);
        m.info = InfoOf(m.host);
        if (!m.info.hostMaths) Fail(fields[i] + ": a network model is not timed here (the coefficients must be closed form)");
        if (!m.info.uniformTheta) Fail(fields[i] + ": D must be a multiple of 4 and at most 256 (the uniform path of idea 179)");
        if (m.info.U != sc.cells) Fail(fields[i] + ": made for " + std::to_string(m.info.U) + " units, the mesh has " + std::to_string(sc.cells));
        if (m.info.unitsCrc != sc.centroidCrc) Fail(fields[i] + ": made for other units (centroid hash)");
        if (i == 0) MakeScorePrograms(g, m.info.D, pass == "vertex");
        if (m.info.D != g.featureCount) Fail(fields[i] + ": the models of one run must have the same feature count");
        m.xn.resize(3 * std::size_t{ sc.cells });
        std::vector<float> xn4(4 * std::size_t{ sc.cells }, 0.0f);
        for (std::uint32_t c = 0; c < sc.cells; ++c) {
            for (int k = 0; k < 3; ++k) {
                const float v = (sc.centroids[3 * std::size_t{ c } + static_cast<std::size_t>(k)] - m.info.centre[k]) / m.info.radius;
                m.xn[3 * std::size_t{ c } + static_cast<std::size_t>(k)] = v;
                xn4[4 * std::size_t{ c } + static_cast<std::size_t>(k)] = v;
            }
        }
        const std::vector<std::uint32_t> half = HalfTable(m.host, m.xn);
        if (cpuTable) SetCpuTable(m.host, half);
        m.xnBuf = NewBuffer(kStorageBuffer, xn4.size() * 4, xn4.data(), kStaticDraw);
        m.tableBuf = NewBuffer(kStorageBuffer, half.size() * 4, half.data(), kStaticDraw);
        if (needStored) {
            m.stored = LoadStored(stored[i]);
            if (StoredUnits(m.stored) != sc.cells || StoredWords(m.stored) != sc.words) Fail(stored[i] + ": made for other units");
        }
        std::vector<std::uint32_t> init(g.RegionValues(), 0u);
        std::fill(init.begin(), init.begin() + g.cells, 0xFFFFFFFFu);  // the all-ones region: every bit of every cell
        m.maskBuf = NewBuffer(kStorageBuffer, init.size() * 4, init.data(), kDynamicCopy);
        m.inside.assign(g.maxLights, 0);
        m.staticBase.assign(g.maxLights, 0);
        m.storedBase.assign(g.maxLights, 0);
        m.storedCells.assign(std::size_t{ g.maxLights } * g.cells, 1u);
    }
    gl.Finish();
    if (gl.GetError() != 0) Fail("a GL error while the models were uploaded", 5);
    return models;
}

/// Makes a model the current one: its table and mask buffer on the fixed bindings, its constants in the scoring programs.
void BindModel(const Gpu& g, const ModelGpu& m) {
    gl.BindBufferBase(kStorageBuffer, 8, m.xnBuf);
    gl.BindBufferBase(kStorageBuffer, 9, m.tableBuf);
    gl.BindBufferBase(kStorageBuffer, 10, m.maskBuf);
    gl.BindBufferBase(kStorageBuffer, 6, m.maskBuf);
    for (const ScoreProg* p : { &g.scoreCompute, &g.scoreVertex }) {
        if (p->id == 0) continue;
        gl.UseProgram(p->id);
        gl.Uniform1ui(p->d, m.info.D);
        gl.Uniform1ui(p->units, g.cells);
        gl.Uniform1f(p->tau, m.info.tau);
    }
}

/// One scoring pass over the table for `lights` lights (their coefficients in `theta`, one block per light): one
/// value per cell at `outBase`, bit l for light l. A compute dispatch, or the vertex stage of a point draw with the
/// rasterizer off. With `timed` the pass is inside the query. Then the barrier before a walk reads the values.
inline void ScorePass(const Gpu& g, const ScoreProg& p, std::uint32_t lights, std::uint32_t insideBits, std::uint32_t outBase,
                      const float* theta, GLuint query, bool timed) noexcept {
    gl.UseProgram(p.id);
    gl.Uniform4fv(p.th, static_cast<GLsizei>(lights * g.thVecs), theta);
    gl.Uniform1ui(p.lights, lights);
    gl.Uniform1ui(p.inside, insideBits);
    gl.Uniform1ui(p.outBase, outBase);
    if (p.vertex) {
        gl.BindVertexArray(g.emptyVao);
        gl.Enable(kRasterizerDiscard);
        if (timed) gl.BeginQuery(kTimeElapsed, query);
        gl.DrawArrays(kPoints, 0, static_cast<GLsizei>(g.cells));
        if (timed) gl.EndQuery(kTimeElapsed);
        gl.Disable(kRasterizerDiscard);
    } else {
        if (timed) gl.BeginQuery(kTimeElapsed, query);
        gl.DispatchCompute((g.cells + 63u) / 64u, 1, 1);
        if (timed) gl.EndQuery(kTimeElapsed);
    }
    gl.MemoryBarrier(kStorageBarrier);
}

void ReadMaskRegion(const ModelGpu& m, std::uint32_t base, std::uint32_t values, std::uint32_t* out) {
    gl.MemoryBarrier(kAllBarriers);
    gl.BindBuffer(kStorageBuffer, m.maskBuf);
    gl.GetBufferSubData(kStorageBuffer, static_cast<GLintptr>(std::size_t{ base } * 4), static_cast<GLsizeiptr>(std::size_t{ values } * 4), out);
}

/// Per light of the view, for the current model: the shell test, the static mask (scored once, compute pass) and the
/// stored mask of the nearest stored view (one value per cell, uploaded). Outside timing.
void SetupModelView(Gpu& g, ModelGpu& m, const ViewData& vd) {
    BindModel(g, m);
    for (std::size_t li = 0; li < vd.slots.size(); ++li) {
        const LightSlot& s = vd.slots[li];
        const bool in = LightTheta(m.host, s.pos.x, s.pos.y, s.pos.z, g.theta.data());
        m.inside[li] = in ? 1 : 0;
        m.staticBase[li] = g.OnesBase();
        m.storedBase[li] = g.OnesBase();
        std::uint32_t* cells = m.storedCells.data() + li * std::size_t{ g.cells };
        std::fill(cells, cells + g.cells, 1u);
        if (!in) continue;
        ScorePass(g, g.scoreCompute, 1u, 1u, g.StaticBase(li), g.theta.data(), 0, false);
        m.staticBase[li] = g.StaticBase(li);
        if (m.stored != nullptr) {
            const std::uint32_t row = NearestStoredRow(m.stored, s.pos.x, s.pos.y, s.pos.z);
            const std::uint32_t* bits = StoredBits(m.stored).data() + std::size_t{ row } * g.words;
            for (std::uint32_t c = 0; c < g.cells; ++c) cells[c] = MaskBit(bits, c) ? 1u : 0u;
            m.storedBase[li] = g.StoredBase(li);
        }
    }
    if (m.stored != nullptr && !vd.slots.empty()) {
        gl.BindBuffer(kStorageBuffer, m.maskBuf);
        gl.BufferSubData(kStorageBuffer, static_cast<GLintptr>(std::size_t{ g.StoredBase(0) } * 4),
                         static_cast<GLsizeiptr>(vd.slots.size() * std::size_t{ g.cells } * 4), m.storedCells.data());
    }
    gl.MemoryBarrier(kAllBarriers);
    gl.Finish();
}

/// The best possible masks of the view into a model's mask buffer (outside timing).
void UploadBest(const Gpu& g, const ModelGpu& m, const ViewData& vd) {
    if (vd.best.empty()) return;
    gl.BindBuffer(kStorageBuffer, m.maskBuf);
    gl.BufferSubData(kStorageBuffer, static_cast<GLintptr>(std::size_t{ g.BestBase(0) } * 4), static_cast<GLsizeiptr>(vd.best.size() * 4),
                     vd.best.data());
}

// -- one step: one arm, one frame ------------------------------------------------------------------------------------------

/// The queries of one step: kFrameLights for the preparing passes, then kFrameLights for the answering passes.
constexpr std::size_t kStepQueries = 2 * kFrameLights;
const GLuint kNoQueries[kStepQueries] = { 0, 0, 0, 0, 0, 0 };

struct StepOut {
    double cpuUs = 0.0;
    std::uint32_t usedA = 0, usedB = 0;  // bit l: the preparing / answering query l was used
};

inline void ShadowDispatch(const ShadowProg& p, const LightSlot& s, std::uint32_t maskBase, std::uint32_t maskBit, GLuint query,
                           bool timed) noexcept {
    gl.UseProgram(p.id);
    gl.Uniform1ui(p.rays, s.rayCount);
    gl.Uniform1ui(p.rayBase, s.rayBase);
    if (p.maskBase >= 0) gl.Uniform1ui(p.maskBase, maskBase);
    if (p.maskBit >= 0) gl.Uniform1ui(p.maskBit, maskBit);
    if (timed) gl.BeginQuery(kTimeElapsed, query);
    gl.DispatchCompute((s.rayCount + 63u) / 64u, 1, 1);
    if (timed) gl.EndQuery(kTimeElapsed);
}

/// One arm on one frame (the lights f.first .. f.first + f.count - 1 of the view). With `timed`, every preparing pass
/// is inside one of q[0..2] and every answering pass inside one of q[3..5]. The host clock covers everything between
/// entry and return. Nothing here allocates, uploads or reads back.
inline void RunFrame(Gpu& g, ModelGpu& m, int arm, const ViewData& vd, const Frame& f, const GLuint* q, bool timed, StepOut& out) noexcept {
    out.usedA = 0;
    out.usedB = (1u << f.count) - 1u;
    const Clock::time_point t0 = Clock::now();
    const LightSlot* slots = vd.slots.data() + f.first;
    switch (arm) {
        case kAnyHit:
        case kAnyHitB: {
            const ShadowProg& p = arm == kAnyHit ? g.plain : g.plainB;
            for (std::uint32_t l = 0; l < f.count; ++l) ShadowDispatch(p, slots[l], 0u, 0u, q[kFrameLights + l], timed);
        } break;
        case kSurface: {
            // One scoring pass for the frame: the host maths of each light, then one pass over the table.
            std::uint32_t inside = 0;
            for (std::uint32_t l = 0; l < f.count; ++l) {
                if (!HostWeights(m.host, slots[l].pos.x, slots[l].pos.y, slots[l].pos.z)) continue;
                HostCoefficients(m.host, g.theta.data() + l * g.thetaFloats);
                inside |= 1u << l;
            }
            std::uint32_t base = g.OnesBase();
            if (inside != 0u) {
                ScorePass(g, g.frameVertex ? g.scoreVertex : g.scoreCompute, f.count, inside, g.ScratchBase(), g.theta.data(), q[0], timed);
                out.usedA = 1u;
                base = g.ScratchBase();
            }
            for (std::uint32_t l = 0; l < f.count; ++l) ShadowDispatch(g.masked, slots[l], base, l, q[kFrameLights + l], timed);
        } break;
        case kSurfacePerLight: {
            // One scoring pass per light (the first version's arm): score, walk, score, walk, ...
            for (std::uint32_t l = 0; l < f.count; ++l) {
                std::uint32_t base = g.OnesBase();
                if (HostWeights(m.host, slots[l].pos.x, slots[l].pos.y, slots[l].pos.z)) {
                    HostCoefficients(m.host, g.theta.data());
                    ScorePass(g, g.scoreCompute, 1u, 1u, g.ScratchBase(), g.theta.data(), q[l], timed);
                    out.usedA |= 1u << l;
                    base = g.ScratchBase();
                }
                ShadowDispatch(g.masked, slots[l], base, 0u, q[kFrameLights + l], timed);
            }
        } break;
        case kSurfaceStatic:
            for (std::uint32_t l = 0; l < f.count; ++l) ShadowDispatch(g.masked, slots[l], m.staticBase[f.first + l], 0u, q[kFrameLights + l], timed);
            break;
        case kBest:
            for (std::uint32_t l = 0; l < f.count; ++l) ShadowDispatch(g.masked, slots[l], g.BestBase(f.first + l), 0u, q[kFrameLights + l], timed);
            break;
        case kStored:
            for (std::uint32_t l = 0; l < f.count; ++l) ShadowDispatch(g.masked, slots[l], m.storedBase[f.first + l], 0u, q[kFrameLights + l], timed);
            break;
        default: {
            const int r = arm - kMap1024;
            gl.BindVertexArray(g.vao);
            for (std::uint32_t l = 0; l < f.count; ++l) {
                const LightSlot& s = slots[l];
                gl.BindFramebuffer(kFramebuffer, g.fbo[r]);
                gl.Viewport(0, 0, kMapRes[r], kMapRes[r]);
                gl.UseProgram(g.depth);
                gl.UniformMatrix4fv(g.depthVp, 1, 0, s.vp);
                if (timed) gl.BeginQuery(kTimeElapsed, q[l]);
                gl.Clear(kDepthBit);
                gl.DrawArrays(kTriangles, 0, g.vertexCount);
                if (timed) gl.EndQuery(kTimeElapsed);
                gl.BindFramebuffer(kFramebuffer, 0);
                gl.UseProgram(g.compare);
                gl.BindTexture(kTexture2D, g.depthTex[r]);
                gl.UniformMatrix4fv(g.cmpVp, 1, 0, s.vp);
                gl.Uniform1i(g.cmpRes, kMapRes[r]);
                gl.Uniform1ui(g.cmpRays, s.rayCount);
                gl.Uniform1ui(g.cmpRayBase, s.rayBase);
                if (timed) gl.BeginQuery(kTimeElapsed, q[kFrameLights + l]);
                gl.DispatchCompute((s.rayCount + 63u) / 64u, 1, 1);
                if (timed) gl.EndQuery(kTimeElapsed);
            }
            out.usedA = out.usedB;
        } break;
    }
    out.cpuUs = MicrosBetween(t0, Clock::now());
}

/// The exact answers of the view from the plain GPU walk (the modes that do not run the CPU walk; `verify` shows the
/// two are equal).
void ExactGpu(Gpu& g, ModelGpu& m, ViewData& vd) {
    StepOut so;
    for (const Frame& f : vd.frames) RunFrame(g, m, kAnyHit, vd, f, kNoQueries, false, so);
    ReadAnswers(g, vd.RayCount(), g.readback);
    vd.exact.resize(vd.RayCount());
    for (std::size_t i = 0; i < vd.RayCount(); ++i) vd.exact[i] = g.readback[i] != 0u ? 1 : 0;
}

// -- answers against the exact walk ----------------------------------------------------------------------------------------

struct Tally {
    std::uint64_t rays = 0, exactShadow = 0, declared = 0, wrongShadow = 0, wrongLit = 0, mismatch = 0;
};

/// One light of one arm against the exact answers. `keep` (one value per cell; null: every cell kept) and `bit`: a
/// ray whose cell is hidden must be answered "in shadow" (declared); any other ray must carry the exact answer.
/// Anything else is a mismatch. With `rayArm` false (the shadow map) wrong answers are counted and nothing is a mismatch.
Tally Evaluate(const ViewData& vd, const LightSlot& s, const std::uint32_t* answers, const std::uint32_t* keep, std::uint32_t bit,
               bool rayArm) {
    Tally t;
    for (std::uint32_t i = s.rayBase; i < s.rayBase + s.rayCount; ++i) {
        const bool exact = vd.exact[i] != 0;
        const bool ans = answers[i] != 0u;
        ++t.rays;
        if (exact) ++t.exactShadow;
        if (ans && !exact) ++t.wrongShadow;
        if (!ans && exact) ++t.wrongLit;
        if (!rayArm) continue;
        const bool kept = keep == nullptr || ((keep[vd.cell[i]] >> bit) & 1u) != 0u;
        if (!kept) {
            ++t.declared;
            if (!ans) ++t.mismatch;
        } else if (ans != exact) {
            ++t.mismatch;
        }
    }
    return t;
}

// -- mode truth (CPU only) -------------------------------------------------------------------------------------------------

int RunTruth(const Args& a) {
    Scene sc;
    LoadScene(sc, a, true);
    const Run run = ReadRun(a, true);
    std::vector<std::int32_t> counts(run.lights.size() * std::size_t{ sc.cells } * 2, 0);
    std::string csv = "view,light,set,rays,in_shadow,backfacing,hit_pixels\n";
    char buf[256];
    std::uint64_t points = 0, facing = 0;
    ViewData vd;
    for (std::size_t v = 0; v < run.views.size(); ++v) {
        PrepareCpu(sc, run.views[v], run.lights, run.rowsOfView[v], run.width, run.height, run.fovScale, run.epsRel, run.threads, vd);
        ExactCpu(sc, vd, run.threads, nullptr, nullptr);
        points += vd.hits.size();
        for (const LightSlot& s : vd.slots) {
            std::uint64_t shadow = 0;
            for (std::uint32_t i = s.rayBase; i < s.rayBase + s.rayCount; ++i) {
                const std::size_t k = (s.row * sc.cells + vd.cell[i]) * 2;
                counts[k] += 1;
                if (vd.exact[i] == 0) counts[k + 1] += 1;
                else ++shadow;
            }
            facing += s.rayCount;
            std::snprintf(buf, sizeof(buf), "%zu,%zu,%s,%u,%llu,%u,%zu\n", v, s.row, run.lights[s.row].set.c_str(), s.rayCount,
                          static_cast<unsigned long long>(shadow), s.backfacing, vd.hits.size());
            csv += buf;
        }
        std::printf("%s truth: view %zu of %zu\n", kTag, v + 1, run.views.size());
        std::fflush(stdout);
    }
    WriteText(run.outDir + "/truth.csv", csv);
    WriteBytes(run.outDir + "/truth_counts.i32", counts.data(), counts.size() * sizeof(std::int32_t));
    std::printf("truth: points=%llu facing=%llu lights=%zu cells=%u\n", static_cast<unsigned long long>(points),
                static_cast<unsigned long long>(facing), run.lights.size(), sc.cells);
    return 0;
}

// -- mode mask (check 3) ---------------------------------------------------------------------------------------------------

int RunMask(const Args& a) {
    Scene sc;
    LoadScene(sc, a, false);
    Run run = ReadRun(a, false);
    const float tol = static_cast<float>(a.Num("--mask-tol", 1.0e-3));
    Window win;
    Gpu g;
    g.cells = sc.cells;
    g.words = sc.words;
    g.maxLights = 1;
    std::vector<ModelGpu> models = LoadModels(a, sc, g, false, true);
    std::vector<float> scores(sc.cells);
    std::vector<std::uint32_t> keep(sc.cells), keepVertex(sc.cells);
    for (ModelGpu& m : models) {
        BindModel(g, m);
        std::vector<std::uint32_t> masks(run.lights.size() * sc.words, 0u);
        std::uint64_t differ = 0, hard = 0, outside = 0, vertexDiffer = 0;
        for (std::size_t li = 0; li < run.lights.size(); ++li) {
            const V3 p = run.lights[li].pos;
            std::uint32_t* words = masks.data() + li * sc.words;
            if (!LightTheta(m.host, p.x, p.y, p.z, g.theta.data())) {
                ++outside;
                for (std::uint32_t c = 0; c < sc.cells; ++c) SetMaskBit(words, c);  // the field keeps every cell there
                continue;
            }
            ScorePass(g, g.scoreCompute, 1u, 1u, g.StaticBase(0), g.theta.data(), 0, false);
            ReadMaskRegion(m, g.StaticBase(0), sc.cells, keep.data());
            if (g.vertexOk) {
                ScorePass(g, g.scoreVertex, 1u, 1u, g.ScratchBase(), g.theta.data(), 0, false);
                ReadMaskRegion(m, g.ScratchBase(), sc.cells, keepVertex.data());
            }
            ScoreCpuScalar(m.host, m.xn.data(), sc.cells, g.theta.data(), scores.data());
            for (std::uint32_t c = 0; c < sc.cells; ++c) {
                const bool kept = (keep[c] & 1u) != 0u;
                if (kept) SetMaskBit(words, c);
                if (g.vertexOk && (keepVertex[c] & 1u) != (keep[c] & 1u)) ++vertexDiffer;
                const bool ref = scores[c] >= m.info.tau;
                if (ref == kept) continue;
                ++differ;
                if (std::fabs(scores[c] - m.info.tau) > tol) ++hard;
            }
        }
        const std::string dir = run.outDir + "/seed" + m.label;
        MakeDir(dir);
        WriteBytes(dir + "/masks.u32", masks.data(), masks.size() * 4);
        std::printf("mask[%s]: lights=%zu cells=%u differ=%llu hard=%llu outside=%llu vertex_differ=%llu\n", m.label.c_str(),
                    run.lights.size(), sc.cells, static_cast<unsigned long long>(differ), static_cast<unsigned long long>(hard),
                    static_cast<unsigned long long>(outside), static_cast<unsigned long long>(vertexDiffer));
        std::fflush(stdout);
    }
    FreeModels(models);
    return 0;
}

// -- mode verify (check 1, and the quality rows) ---------------------------------------------------------------------------

void AppendVerifyRow(std::string& csv, std::size_t view, const LightSlot& s, const std::string& set, const char* arm, const Tally& t) {
    char buf[320];
    std::snprintf(buf, sizeof(buf), "%zu,%zu,%s,%s,%llu,%llu,%llu,%llu,%llu,%llu,%u\n", view, s.row, set.c_str(), arm,
                  static_cast<unsigned long long>(t.rays), static_cast<unsigned long long>(t.exactShadow),
                  static_cast<unsigned long long>(t.declared), static_cast<unsigned long long>(t.wrongShadow),
                  static_cast<unsigned long long>(t.wrongLit), static_cast<unsigned long long>(t.mismatch), s.backfacing);
    csv += buf;
}

int RunVerify(const Args& a) {
    Scene sc;
    LoadScene(sc, a, true);
    const Run run = ReadRun(a, true);
    Window win;
    Gpu g;
    InitGpu(g, sc, run.maxLights, true, false, static_cast<float>(a.Num("--bias", 0.002)));
    std::vector<ModelGpu> models = LoadModels(a, sc, g, true, false);
    for (ModelGpu& m : models) m.csv = std::string(kVerifyHeader) + "\n";
    std::uint64_t rays = 0, mismatches = 0, stepDiffers = 0;
    ViewData vd;
    const std::size_t C = sc.cells;
    // Per light of the view, one value per cell: the static mask, the mask the frame pass made (bit = the light's
    // place in its frame) and the mask the per-light pass made.
    std::vector<std::uint32_t> answers, staticCpu(run.maxLights * C), frameCpu(run.maxLights * C), lightCpu(run.maxLights * C);
    StepOut so;
    for (std::size_t v = 0; v < run.views.size(); ++v) {
        PrepareCpu(sc, run.views[v], run.lights, run.rowsOfView[v], run.width, run.height, run.fovScale, run.epsRel, run.threads, vd);
        ExactCpu(sc, vd, run.threads, nullptr, nullptr);
        BuildBest(sc, vd);
        UploadView(g, vd);
        rays += vd.RayCount();
        const std::size_t L = vd.slots.size();
        // The plain walk and its twin: every ray must equal the CPU walk.
        for (const int arm : { kAnyHit, kAnyHitB }) {
            for (const Frame& f : vd.frames) RunFrame(g, models[0], arm, vd, f, kNoQueries, false, so);
            ReadAnswers(g, vd.RayCount(), answers);
            for (std::size_t li = 0; li < L; ++li) {
                const Tally t = Evaluate(vd, vd.slots[li], answers.data(), nullptr, 0u, true);
                mismatches += t.mismatch;
                for (ModelGpu& m : models) AppendVerifyRow(m.csv, v, vd.slots[li], run.lights[vd.slots[li].row].set, kArmNames[arm], t);
            }
        }
        for (ModelGpu& m : models) {
            UploadBest(g, m, vd);
            SetupModelView(g, m, vd);
            for (std::size_t li = 0; li < L; ++li) {
                if (m.inside[li] != 0) ReadMaskRegion(m, g.StaticBase(li), sc.cells, staticCpu.data() + li * C);
            }
            for (int arm = kSurface; arm < kArmCount; ++arm) {
                if (arm == kSurfacePerLight) {
                    // One light at a time, so the mask each pass made can be read before the next pass replaces it.
                    for (std::size_t li = 0; li < L; ++li) {
                        const Frame one{ static_cast<std::uint32_t>(li), 1u, vd.slots[li].rayCount };
                        RunFrame(g, m, arm, vd, one, kNoQueries, false, so);
                        if (m.inside[li] != 0) ReadMaskRegion(m, g.ScratchBase(), sc.cells, lightCpu.data() + li * C);
                    }
                } else {
                    for (const Frame& f : vd.frames) {
                        RunFrame(g, m, arm, vd, f, kNoQueries, false, so);
                        if (arm != kSurface || so.usedA == 0u) continue;
                        ReadMaskRegion(m, g.ScratchBase(), sc.cells, frameCpu.data() + f.first * C);
                        for (std::uint32_t l = 1; l < f.count; ++l) {
                            std::memcpy(frameCpu.data() + (f.first + l) * C, frameCpu.data() + f.first * C, C * 4);
                        }
                    }
                }
                ReadAnswers(g, vd.RayCount(), answers);
                for (const Frame& f : vd.frames) {
                    for (std::uint32_t l = 0; l < f.count; ++l) {
                        const std::size_t li = f.first + l;
                        const bool in = m.inside[li] != 0;
                        const std::uint32_t* keep = nullptr;
                        std::uint32_t bit = 0;
                        if (arm == kSurface && in) { keep = frameCpu.data() + li * C; bit = l; }
                        if (arm == kSurfacePerLight && in) keep = lightCpu.data() + li * C;
                        if (arm == kSurfaceStatic && in) keep = staticCpu.data() + li * C;
                        if (arm == kBest) keep = vd.best.data() + li * C;
                        if (arm == kStored && in) keep = m.storedCells.data() + li * C;
                        if ((arm == kSurface || arm == kSurfacePerLight) && in) {
                            // The mask scored inside a step against the mask scored once: counted, cell by cell.
                            const std::uint32_t* once = staticCpu.data() + li * C;
                            for (std::size_t c = 0; c < C; ++c) {
                                if (((keep[c] >> bit) & 1u) != (once[c] & 1u)) ++stepDiffers;
                            }
                        }
                        const Tally t = Evaluate(vd, vd.slots[li], answers.data(), keep, bit, !IsMapArm(arm));
                        mismatches += t.mismatch;
                        AppendVerifyRow(m.csv, v, vd.slots[li], run.lights[vd.slots[li].row].set, kArmNames[arm], t);
                    }
                }
            }
        }
        std::printf("%s verify: view %zu of %zu, rays so far %llu, mismatches so far %llu\n", kTag, v + 1, run.views.size(),
                    static_cast<unsigned long long>(rays), static_cast<unsigned long long>(mismatches));
        std::fflush(stdout);
    }
    for (ModelGpu& m : models) {
        const std::string dir = run.outDir + "/seed" + m.label;
        MakeDir(dir);
        WriteText(dir + "/verify.csv", m.csv);
    }
    FreeModels(models);
    std::printf("verify: scored_in_step_differs=%llu\n", static_cast<unsigned long long>(stepDiffers));
    std::printf("verify: rays=%llu mismatches=%llu\n", static_cast<unsigned long long>(rays), static_cast<unsigned long long>(mismatches));
    return 0;
}

// -- mode count (check 2: idea 197's views and lights) ---------------------------------------------------------------------

struct CountSum {
    std::uint64_t rays = 0, inShadow = 0, box = 0, tri = 0, declared = 0, falseShadow = 0;
};

void AppendCountRow(std::string& csv, std::size_t view, std::size_t light, const std::string& arm, const CountSum& c, std::uint32_t backfacing) {
    char buf[320];
    std::snprintf(buf, sizeof(buf), "%zu,%zu,%s,%llu,%llu,%llu,%llu,%llu,%llu,0,point_at_eye,-1,%u\n", view, light, arm.c_str(),
                  static_cast<unsigned long long>(c.rays), static_cast<unsigned long long>(c.inShadow), static_cast<unsigned long long>(c.box),
                  static_cast<unsigned long long>(c.tri), static_cast<unsigned long long>(c.declared),
                  static_cast<unsigned long long>(c.falseShadow), backfacing);
    csv += buf;
}

int RunCount(const Args& a) {
    Scene sc;
    LoadScene(sc, a, true);
    const Run run = ReadRun(a, true);
    Window win;
    Gpu g;
    InitGpu(g, sc, run.maxLights, false, true, 0.0f);
    std::vector<ModelGpu> models = LoadModels(a, sc, g, false, false);
    for (ModelGpu& m : models) m.csv = std::string(kCountHeader) + "\n";
    ViewData vd;
    std::vector<std::uint32_t> cpuBox, cpuTri, answers, counts, keep(sc.cells);
    std::uint64_t rays = 0, diffRays = 0, answerDiff = 0;
    const auto readCounts = [&](std::size_t n) {
        counts.assign(2 * n, 0u);
        if (n == 0) return;
        gl.MemoryBarrier(kAllBarriers);
        gl.BindBuffer(kStorageBuffer, g.counts);
        gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(n * 8), counts.data());
    };
    for (std::size_t v = 0; v < run.views.size(); ++v) {
        PrepareCpu(sc, run.views[v], run.lights, run.rowsOfView[v], run.width, run.height, run.fovScale, run.epsRel, run.threads, vd);
        ExactCpu(sc, vd, run.threads, &cpuBox, &cpuTri);
        UploadView(g, vd);
        const std::size_t L = vd.slots.size(), n = vd.RayCount();
        rays += n;
        // The plain counting build: answers and counts of every ray, against the CPU walk's.
        for (std::size_t li = 0; li < L; ++li) ShadowDispatch(g.plainCount, vd.slots[li], 0u, 0u, 0, false);
        ReadAnswers(g, n, answers);
        readCounts(n);
        for (std::size_t i = 0; i < n; ++i) {
            if ((answers[i] != 0u) != (vd.exact[i] != 0)) ++answerDiff;
            if (counts[2 * i] != cpuBox[i] || counts[2 * i + 1] != cpuTri[i]) ++diffRays;
        }
        std::vector<CountSum> base(L), baseCpu(L);
        for (std::size_t li = 0; li < L; ++li) {
            const LightSlot& s = vd.slots[li];
            for (std::uint32_t i = s.rayBase; i < s.rayBase + s.rayCount; ++i) {
                ++base[li].rays;
                ++baseCpu[li].rays;
                if (vd.exact[i] != 0) { ++base[li].inShadow; ++baseCpu[li].inShadow; }
                base[li].box += counts[2 * std::size_t{ i }];
                base[li].tri += counts[2 * std::size_t{ i } + 1];
                baseCpu[li].box += cpuBox[i];
                baseCpu[li].tri += cpuTri[i];
            }
        }
        for (ModelGpu& m : models) {
            SetupModelView(g, m, vd);
            for (std::size_t li = 0; li < L; ++li) ShadowDispatch(g.maskedCount, vd.slots[li], m.staticBase[li], 0u, 0, false);
            ReadAnswers(g, n, answers);
            readCounts(n);
            for (std::size_t li = 0; li < L; ++li) {
                const LightSlot& s = vd.slots[li];
                const bool in = m.inside[li] != 0;
                if (in) ReadMaskRegion(m, g.StaticBase(li), sc.cells, keep.data());
                CountSum arm, armCpu;
                for (std::uint32_t i = s.rayBase; i < s.rayBase + s.rayCount; ++i) {
                    const bool kept = !in || (keep[vd.cell[i]] & 1u) != 0u;
                    const bool exact = vd.exact[i] != 0;
                    ++arm.rays;
                    ++armCpu.rays;
                    if (exact) { ++arm.inShadow; ++armCpu.inShadow; }
                    arm.box += counts[2 * std::size_t{ i }];
                    arm.tri += counts[2 * std::size_t{ i } + 1];
                    if (!kept) {
                        ++arm.declared;
                        ++armCpu.declared;
                        if (!exact) { ++arm.falseShadow; ++armCpu.falseShadow; }
                        if (answers[i] == 0u || counts[2 * std::size_t{ i }] != 0u) ++diffRays;  // a declared ray walked
                    } else {
                        armCpu.box += cpuBox[i];
                        armCpu.tri += cpuTri[i];
                        if (counts[2 * std::size_t{ i }] != cpuBox[i] || counts[2 * std::size_t{ i } + 1] != cpuTri[i]) ++diffRays;
                    }
                }
                AppendCountRow(m.csv, v, li, "any_hit_no_limit", base[li], s.backfacing);
                AppendCountRow(m.csv, v, li, "surface_from_light_seed" + m.label, arm, s.backfacing);
                AppendCountRow(m.csv, v, li, "cpu_any_hit_no_limit", baseCpu[li], s.backfacing);
                AppendCountRow(m.csv, v, li, "cpu_surface_from_light_seed" + m.label, armCpu, s.backfacing);
            }
        }
        if ((v + 1) % 10 == 0 || v + 1 == run.views.size()) {
            std::printf("%s count: view %zu of %zu\n", kTag, v + 1, run.views.size());
            std::fflush(stdout);
        }
    }
    for (ModelGpu& m : models) {
        const std::string dir = run.outDir + "/seed" + m.label;
        MakeDir(dir);
        WriteText(dir + "/count.csv", m.csv);
    }
    FreeModels(models);
    std::printf("count: answer_diff_rays=%llu\n", static_cast<unsigned long long>(answerDiff));
    std::printf("count: rays=%llu count_diff_rays=%llu\n", static_cast<unsigned long long>(rays), static_cast<unsigned long long>(diffRays));
    return 0;
}

// -- modes time and profile ------------------------------------------------------------------------------------------------

struct PartTimes {
    std::vector<double> host, a, b, wall;
};

int RunTimed(const Args& a, bool profile) {
    const bool allowBattery = a.Num("--allow-battery", 0) != 0;
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !allowBattery) {
        std::printf("power: %s -- refusing to time; plug in or pass --allow-battery 1\n", powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }
    Scene sc;
    LoadScene(sc, a, true);
    Args local = a;
    if (profile && !a.Has("--max-views")) local.kv["--max-views"] = "2";
    const Run run = ReadRun(local, true);
    const int warmup = static_cast<int>(a.Num("--warmup", 5));
    const int repeats = static_cast<int>(a.Num("--repeats", 20));
    const std::uint32_t orderSeed = static_cast<std::uint32_t>(a.Num("--order-seed", 216));
    if (warmup < 0 || repeats < 1 || repeats > 10000) Fail("bad --warmup or --repeats", 2);
    Window win;
    Gpu g;
    InitGpu(g, sc, run.maxLights, true, false, static_cast<float>(a.Num("--bias", 0.002)));
    std::vector<ModelGpu> models = LoadModels(a, sc, g, true, profile);
    if (profile && models.size() > 1) {  // the profile reads the first model only
        std::vector<ModelGpu> rest(models.begin() + 1, models.end());
        FreeModels(rest);
        models.resize(1);
    }
    const std::size_t maxF = run.maxLights;  // a view has at most one frame per light
    const std::size_t samples = static_cast<std::size_t>(repeats) * kArmCount * maxF;
    std::vector<GLuint> queries(kStepQueries * samples, 0);
    gl.GenQueries(static_cast<GLsizei>(queries.size()), queries.data());
    GLuint scratchQ[kStepQueries] = { 0, 0, 0, 0, 0, 0 };
    gl.GenQueries(static_cast<GLsizei>(kStepQueries), scratchQ);
    std::vector<double> cpuUs(samples, 0.0), wallUs(samples, 0.0);
    std::vector<std::uint32_t> usedA(samples, 0), usedB(samples, 0);
    for (ModelGpu& m : models) {
        m.csv = std::string(kTimeHeader) + "\n";
        m.csv.reserve(run.views.size() * samples * 80 + 256);
    }
    std::array<PartTimes, kArmCount> parts;
    if (profile) {
        for (PartTimes& p : parts) {
            p.host.reserve(run.views.size() * samples);
            p.a.reserve(run.views.size() * samples);
            p.b.reserve(run.views.size() * samples);
            p.wall.reserve(run.views.size() * samples);
        }
    }
    std::uint64_t timedSteps = 0;
    const Clock::time_point start = Clock::now();
    ViewData vd;
    StepOut so;
    char buf[256];
    for (std::size_t v = 0; v < run.views.size(); ++v) {
        // Outside timing: the primary picture, the rays, the exact answers, the offline masks.
        PrepareCpu(sc, run.views[v], run.lights, run.rowsOfView[v], run.width, run.height, run.fovScale, run.epsRel, run.threads, vd);
        UploadView(g, vd);
        ExactGpu(g, models[0], vd);
        BuildBest(sc, vd);
        const std::size_t F = vd.frames.size();
        for (std::size_t mi = 0; mi < models.size(); ++mi) {
            ModelGpu& m = models[mi];
            UploadBest(g, m, vd);
            SetupModelView(g, m, vd);
            std::mt19937 orderRng(orderSeed + static_cast<std::uint32_t>(1000 * v + mi));
            ArmOrder order = IdentityOrder();
            // The rounds. Warm-up rounds run the same steps into spare queries.
            for (int r = -warmup; r < repeats; ++r) {
                const bool keep = r >= 0;
                ShuffleArms(orderRng, order);  // a fresh order every round
                for (int slot = 0; slot < kArmCount; ++slot) {
                    const int arm = order[static_cast<std::size_t>(slot)];
                    for (std::size_t fi = 0; fi < F; ++fi) {
                        const std::size_t idx = keep ? (static_cast<std::size_t>(r) * kArmCount + static_cast<std::size_t>(arm)) * maxF + fi : 0;
                        gl.Finish();  // an empty queue before the step
                        const Clock::time_point w0 = Clock::now();
                        RunFrame(g, m, arm, vd, vd.frames[fi], keep ? &queries[kStepQueries * idx] : scratchQ, true, so);
                        gl.Finish();  // the step is done: finish to finish is the frame's wall time
                        const Clock::time_point w1 = Clock::now();
                        if (!keep) continue;
                        cpuUs[idx] = so.cpuUs;
                        wallUs[idx] = MicrosBetween(w0, w1);
                        usedA[idx] = so.usedA;
                        usedB[idx] = so.usedB;
                    }
                }
            }
            gl.Finish();
            // The results, read once the view's last timed step is submitted.
            for (int r = 0; r < repeats; ++r) {
                for (int arm = 0; arm < kArmCount; ++arm) {
                    for (std::size_t fi = 0; fi < F; ++fi) {
                        const std::size_t idx = (static_cast<std::size_t>(r) * kArmCount + static_cast<std::size_t>(arm)) * maxF + fi;
                        std::uint64_t nsA = 0, nsB = 0;
                        for (std::uint32_t l = 0; l < kFrameLights; ++l) {
                            std::uint64_t ns = 0;
                            if (((usedA[idx] >> l) & 1u) != 0u) {
                                gl.GetQueryObjectui64v(queries[kStepQueries * idx + l], kQueryResult, &ns);
                                nsA += ns;
                            }
                            if (((usedB[idx] >> l) & 1u) != 0u) {
                                gl.GetQueryObjectui64v(queries[kStepQueries * idx + kFrameLights + l], kQueryResult, &ns);
                                nsB += ns;
                            }
                        }
                        const Frame& f = vd.frames[fi];
                        const double usA = static_cast<double>(nsA) / 1000.0, usB = static_cast<double>(nsB) / 1000.0;
                        std::snprintf(buf, sizeof(buf), "%zu,%s,%s,%d,%u,%u,%.3f,%.3f,%.3f,%.3f\n", v,
                                      run.lights[vd.slots[f.first].row].set.c_str(), kArmNames[arm], r, f.count, f.rays, cpuUs[idx], usA,
                                      usB, wallUs[idx]);
                        m.csv += buf;
                        ++timedSteps;
                        if (profile) {
                            PartTimes& p = parts[static_cast<std::size_t>(arm)];
                            p.host.push_back(cpuUs[idx]);
                            if (usedA[idx] != 0u) p.a.push_back(usA);
                            p.b.push_back(usB);
                            p.wall.push_back(wallUs[idx]);
                        }
                    }
                }
            }
        }
        std::printf("%s %s: view %zu of %zu, frames %zu, facing rays %zu\n", kTag, profile ? "profile" : "time", v + 1, run.views.size(),
                    vd.frames.size(), vd.RayCount());
        std::fflush(stdout);
    }
    const double seconds = std::chrono::duration<double>(Clock::now() - start).count();

    std::string profileCsv;
    if (profile) {
        // Beside the arms, on the first frame of the last view: the host maths in two parts, the scoring done on the
        // CPU (idea 179's AVX2 scorer and the packing of its answer), and the scoring pass alone in its builds.
        ModelGpu& m = models[0];
        BindModel(g, m);
        std::vector<double> hostWeights, hostCoef, cpuScore, passCompute3, passVertex3, passCompute1;
        std::vector<float> scores(sc.cells);
        std::vector<std::uint32_t> words(sc.words);
        const int reps = std::max(repeats, 5);
        for (int r = 0; r < reps + 2; ++r) {
            for (const LightSlot& s : vd.slots) {
                const Clock::time_point t0 = Clock::now();
                const bool in = HostWeights(m.host, s.pos.x, s.pos.y, s.pos.z);
                const Clock::time_point t1 = Clock::now();
                if (!in) continue;
                HostCoefficients(m.host, g.theta.data());
                const Clock::time_point t2 = Clock::now();
                ScoreCpuAvx2(m.host, m.xn.data(), sc.cells, g.theta.data(), scores.data());
                std::fill(words.begin(), words.end(), 0u);
                for (std::uint32_t c = 0; c < sc.cells; ++c) {
                    if (scores[c] >= m.info.tau) SetMaskBit(words.data(), c);
                }
                const Clock::time_point t3 = Clock::now();
                if (r < 2) continue;  // two warm-up passes
                hostWeights.push_back(MicrosBetween(t0, t1));
                hostCoef.push_back(MicrosBetween(t1, t2));
                cpuScore.push_back(MicrosBetween(t2, t3));
            }
        }
        if (!vd.frames.empty()) {
            const Frame& f = vd.frames[0];
            std::uint32_t inside = 0;
            for (std::uint32_t l = 0; l < f.count; ++l) {
                const LightSlot& s = vd.slots[f.first + l];
                if (LightTheta(m.host, s.pos.x, s.pos.y, s.pos.z, g.theta.data() + l * g.thetaFloats)) inside |= 1u << l;
            }
            const auto timePass = [&](const ScoreProg& p, std::uint32_t lights, std::uint32_t bits, std::vector<double>& out) {
                for (int r = 0; r < reps + 2; ++r) {
                    gl.Finish();
                    ScorePass(g, p, lights, bits, g.ScratchBase(), g.theta.data(), scratchQ[0], true);
                    std::uint64_t ns = 0;
                    gl.GetQueryObjectui64v(scratchQ[0], kQueryResult, &ns);
                    if (r >= 2) out.push_back(static_cast<double>(ns) / 1000.0);
                }
            };
            if (inside != 0u) {
                timePass(g.scoreCompute, f.count, inside, passCompute3);
                if (g.vertexOk) timePass(g.scoreVertex, f.count, inside, passVertex3);
                if ((inside & 1u) != 0u) timePass(g.scoreCompute, 1u, 1u, passCompute1);
            }
        }
        profileCsv = std::string(kProfileHeader) + "\n";
        const auto row = [&](const std::string& arm, const char* part, const std::vector<double>& values) {
            if (values.empty()) return;
            std::snprintf(buf, sizeof(buf), "%s,%s,%.3f\n", arm.c_str(), part, MedianOf(values));
            profileCsv += buf;
        };
        for (int arm = 0; arm < kArmCount; ++arm) {
            const PartTimes& p = parts[static_cast<std::size_t>(arm)];
            row(kArmNames[arm], "host_step", p.host);
            row(kArmNames[arm], IsMapArm(arm) ? "depth_passes" : "scoring_passes", p.a);
            row(kArmNames[arm], IsMapArm(arm) ? "compare_passes" : "shadow_dispatches", p.b);
            row(std::string(kArmNames[arm]) + "_wall", "finish_to_finish", p.wall);
        }
        row("surface_host_detail", "terms_shell_test_nearest_anchors_blend_per_light", hostWeights);
        row("surface_host_detail", "coefficients_per_light", hostCoef);
        row("scoring_on_cpu", "avx2_score_and_pack_per_light", cpuScore);
        row("scoring_pass_alone", "compute_dispatch_frame_lights", passCompute3);
        row("scoring_pass_alone", "vertex_stage_frame_lights", passVertex3);
        row("scoring_pass_alone", "compute_dispatch_one_light", passCompute1);
    }

    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !allowBattery) {
        std::printf("power: %s at the end of the run -- the timings are void; not written\n", powerEnd == 0 ? "on battery" : "unknown");
        FreeModels(models);
        return 3;
    }
    std::string meta;
    meta += "tool=nosp_x216_shadow_timed mode=" + std::string(profile ? "profile" : "time") + "\n";
    meta += "renderer=" + win.renderer + "\ngl_version=" + win.version + "\n";
    meta += "unit=one frame: the lights of one set of one view\n";
    meta += "timer=GL_TIME_ELAPSED per pass, summed per frame; wall = glFinish to glFinish around the frame; results read after the view's last round\n";
    meta += "order=a fresh seeded shuffle of the arms every round, one random stream per view and model\n";
    meta += std::string("score_pass=") + (g.frameVertex ? "vertex" : "compute") + "\nvertex_pass_available=" + (g.vertexOk ? "1" : "0") + "\n";
    std::snprintf(buf, sizeof(buf), "size=%ux%u warmup=%d repeats=%d order_seed=%u threads=%u\n", run.width, run.height, warmup, repeats,
                  orderSeed, run.threads);
    meta += buf;
    std::snprintf(buf, sizeof(buf), "power_start=%d power_end=%d allow_battery=%d\ntimed_steps=%llu\nseconds=%.3f\n", powerStart, powerEnd,
                  allowBattery ? 1 : 0, static_cast<unsigned long long>(timedSteps), seconds);
    meta += buf;
    if (profile) {
        WriteText(run.outDir + "/profile.csv", profileCsv);
        WriteText(run.outDir + "/profile_meta.txt", meta);
    } else {
        for (ModelGpu& m : models) {
            const std::string dir = run.outDir + "/seed" + m.label;
            MakeDir(dir);
            WriteText(dir + "/time.csv", m.csv);
            WriteText(dir + "/time_meta.txt", meta);
        }
    }
    FreeModels(models);
    std::printf("%s: %llu timed steps over %zu views, %.1f s, power %d -> %d\n", profile ? "profile" : "time",
                static_cast<unsigned long long>(timedSteps), run.views.size(), seconds, powerStart, powerEnd);
    return 0;
}

// -- mode shots ------------------------------------------------------------------------------------------------------------

void WritePpm(const std::string& path, const std::vector<unsigned char>& rgb, std::uint32_t width, std::uint32_t height) {
    std::string out = "P6\n" + std::to_string(width) + " " + std::to_string(height) + "\n255\n";
    out.append(reinterpret_cast<const char*>(rgb.data()), rgb.size());
    WriteText(path, out);
}

/// The picture of one light: a miss is dark blue-grey; a point facing away from the light is dark grey; a lit point is
/// grey by its angle to the light; a point in shadow is dark blue. `answers` are per ray of the view.
void ShadePicture(const ViewData& vd, const LightSlot& s, const std::uint32_t* answers, std::uint32_t width, std::uint32_t height,
                  std::vector<unsigned char>& rgb) {
    rgb.assign(std::size_t{ width } * height * 3u, 0);
    for (std::size_t i = 0; i < rgb.size(); i += 3) { rgb[i] = 18; rgb[i + 1] = 22; rgb[i + 2] = 34; }
    for (const Hit& h : vd.hits) {
        unsigned char* p = rgb.data() + 3u * std::size_t{ h.pixel };
        p[0] = 46; p[1] = 46; p[2] = 46;
    }
    for (std::uint32_t i = s.rayBase; i < s.rayBase + s.rayCount; ++i) {
        const Hit& h = vd.hits[vd.hitIndex[i]];
        unsigned char* p = rgb.data() + 3u * std::size_t{ h.pixel };
        if (answers[i] != 0u) {
            p[0] = 24; p[1] = 28; p[2] = 70;
        } else {
            const V3 toLight = Sub(s.pos, h.p);
            const float len = Len(toLight);
            const float ndl = len > 0.0f ? std::max(0.0f, Dot(h.n, toLight) / len) : 0.0f;
            const unsigned char grey = static_cast<unsigned char>(90.0f + 165.0f * ndl);
            p[0] = p[1] = p[2] = grey;
        }
    }
}

/// The difference picture against the exact answers: red = answered shadow, exactly lit (a wrong shadow); cyan =
/// answered lit, exactly in shadow; light grey = both lit; dark grey = both in shadow or facing away.
void DiffPicture(const ViewData& vd, const LightSlot& s, const std::uint32_t* answers, std::uint32_t width, std::uint32_t height,
                 std::vector<unsigned char>& rgb, std::uint64_t& wrong) {
    rgb.assign(std::size_t{ width } * height * 3u, 0);
    for (const Hit& h : vd.hits) {
        unsigned char* p = rgb.data() + 3u * std::size_t{ h.pixel };
        p[0] = p[1] = p[2] = 40;
    }
    wrong = 0;
    for (std::uint32_t i = s.rayBase; i < s.rayBase + s.rayCount; ++i) {
        unsigned char* p = rgb.data() + 3u * std::size_t{ vd.hits[vd.hitIndex[i]].pixel };
        const bool ans = answers[i] != 0u, exact = vd.exact[i] != 0;
        if (ans && !exact) { p[0] = 255; p[1] = 30; p[2] = 30; ++wrong; }
        else if (!ans && exact) { p[0] = 30; p[1] = 220; p[2] = 255; ++wrong; }
        else if (!ans) { p[0] = p[1] = p[2] = 170; }
        else { p[0] = p[1] = p[2] = 70; }
    }
}

int RunShots(const Args& a) {
    Scene sc;
    LoadScene(sc, a, true);
    Args local = a;
    if (!a.Has("--size")) local.kv["--size"] = "960x540";
    local.kv["--max-views"] = a.Str("--shot-views", "3");
    local.kv["--sets"] = a.Str("--shot-sets", "on_range");
    const Run run = ReadRun(local, true);
    Window win;
    Gpu g;
    InitGpu(g, sc, run.maxLights, true, false, static_cast<float>(a.Num("--bias", 0.002)));
    std::vector<ModelGpu> models = LoadModels(a, sc, g, true, false);
    ModelGpu& m = models[0];
    ViewData vd;
    std::vector<std::uint32_t> answers;
    std::vector<unsigned char> rgb;
    StepOut so;
    std::string index = "file,view,light,set,arm,kind,wrong_pixels\n";
    std::size_t pictures = 0;
    for (std::size_t v = 0; v < run.views.size(); ++v) {
        if (run.rowsOfView[v].empty()) continue;
        PrepareCpu(sc, run.views[v], run.lights, run.rowsOfView[v], run.width, run.height, run.fovScale, run.epsRel, run.threads, vd);
        UploadView(g, vd);
        ExactGpu(g, m, vd);
        BuildBest(sc, vd);
        UploadBest(g, m, vd);
        SetupModelView(g, m, vd);
        const LightSlot& s = vd.slots[0];  // the first light of the chosen set
        const Frame one{ 0u, 1u, s.rayCount };
        const std::string set = run.lights[s.row].set;
        for (int arm = 0; arm < kArmCount; ++arm) {
            RunFrame(g, m, arm, vd, one, kNoQueries, false, so);
            ReadAnswers(g, vd.RayCount(), answers);
            const std::string stem = "v" + std::to_string(v) + "_" + set + "_" + kArmNames[arm];
            ShadePicture(vd, s, answers.data(), run.width, run.height, rgb);
            WritePpm(run.outDir + "/" + stem + ".ppm", rgb, run.width, run.height);
            index += stem + ".ppm," + std::to_string(v) + "," + std::to_string(s.row) + "," + set + "," + kArmNames[arm] + ",picture,\n";
            std::uint64_t wrong = 0;
            DiffPicture(vd, s, answers.data(), run.width, run.height, rgb, wrong);
            WritePpm(run.outDir + "/" + stem + "_diff.ppm", rgb, run.width, run.height);
            index += stem + "_diff.ppm," + std::to_string(v) + "," + std::to_string(s.row) + "," + set + "," + kArmNames[arm] + ",difference," +
                     std::to_string(wrong) + "\n";
            pictures += 2;
        }
        std::printf("%s shots: view %zu of %zu, hit pixels %zu, facing rays %u\n", kTag, v + 1, run.views.size(), vd.hits.size(), s.rayCount);
        std::fflush(stdout);
    }
    WriteText(run.outDir + "/shots.csv", index);
    FreeModels(models);
    std::printf("shots: pictures=%zu\n", pictures);
    return 0;
}

// -- self-check (CPU only) -------------------------------------------------------------------------------------------------

struct CheckLog {
    int failures = 0;
    void Expect(bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::printf("%s self-check FAILED: %s\n", kTag, what);
    }
};

/// A bumpy sphere, 768 triangles, deterministic (the shape of idea 182's self-check mesh, made here).
std::vector<Triangle> BumpySphere() {
    constexpr int kLat = 16, kLon = 24;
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

int RunSelfCheck() {
    CheckLog ck;
    // Mask packing: cell 0 is bit 0 of word 0, cell 33 is bit 1 of word 1.
    std::uint32_t words[2] = { 0, 0 };
    SetMaskBit(words, 0);
    SetMaskBit(words, 33);
    ck.Expect(words[0] == 1u && words[1] == 2u, "mask packing: cell i is bit i & 31 of word i >> 5");
    ck.Expect(MaskBit(words, 33) && !MaskBit(words, 32) && WordsFor(33) == 2 && WordsFor(64) == 2, "mask bits read back");

    // The arm order: every round holds every arm once, and the rounds do not all share one order.
    {
        std::mt19937 rng(216u);
        ArmOrder order = IdentityOrder();
        ArmOrder first{};
        int changed = 0;
        for (int round = 0; round < 3 * kArmCount; ++round) {
            ShuffleArms(rng, order);
            std::array<int, kArmCount> seen{};
            for (const int arm : order) ++seen[static_cast<std::size_t>(arm)];
            bool once = true;
            for (const int n : seen) once = once && n == 1;
            ck.Expect(once, "a round does not run every arm once");
            if (round == 0) first = order;
            else if (order != first) ++changed;
        }
        ck.Expect(changed > 0, "the arm order is the same in every round");
    }

    // The any-hit rule on idea 197's hand case: two stacked quads in one leaf.
    {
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
        std::vector<std::uint32_t> stack(t.nodes.size() + 2);
        Ray hitRay{};
        hitRay.position = Vector3{ 0.3f, 0.1f, 5.0f };
        hitRay.direction = Vector3{ 0.0f, 0.0f, -1.0f };
        Ray missRay{};
        missRay.position = Vector3{ 3.0f, 3.0f, 5.0f };
        missRay.direction = Vector3{ 0.0f, 0.0f, -1.0f };
        const WalkOut h = AnyHitCpu(t, quads, hitRay, kInfT, stack);
        ck.Expect(h.hit && h.box == 1 && h.tri == 1, "any-hit, front quad: the first triangle hits (1 box, 1 triangle test)");
        const WalkOut s = AnyHitCpu(t, quads, hitRay, 4.5f, stack);
        ck.Expect(!s.hit && s.box == 1 && s.tri == 0, "any-hit, the ray ends before the quad: no hit");
        const WalkOut mi = AnyHitCpu(t, quads, missRay, kInfT, stack);
        ck.Expect(!mi.hit && mi.box == 1 && mi.tri == 0, "any-hit, miss ray: 1 box test, 0 triangle tests");
    }

    // The tree build through idea 182's Rebuild, its packing, and the walk against a test of every triangle.
    {
        static const std::vector<Triangle> mesh = BumpySphere();
        Scene sc;
        sc.tris = std::span<const Triangle>{ mesh };
        BuildTree(sc.tris, sc.tree);
        FinishTree(sc);
        FillCells(sc);
        ck.Expect(sc.packed.nodeCount == sc.tree.nodes.size() && sc.packed.words.size() == sc.tree.nodes.size() * 8u, "n32 packing: 8 words per node");
        ck.Expect(sc.packed.prims == sc.tree.primIndices, "n32 packing: the prim list is the tree's own");
        ck.Expect(sc.cells == 12 && sc.cellOf.size() == mesh.size(), "768 triangles make 12 cells of 64");
        std::vector<std::uint32_t> stack(sc.tree.nodes.size() + 2);
        std::uint32_t lcg = 216u;
        const auto next = [&lcg]() {
            lcg = lcg * 1664525u + 1013904223u;
            return static_cast<float>(lcg >> 8) / 16777216.0f * 2.0f - 1.0f;
        };
        int differ = 0, hits = 0;
        for (int i = 0; i < 2000; ++i) {
            const V3 o{ 3.0f * next(), 3.0f * next(), 3.0f * next() };
            const V3 target{ 0.8f * next(), 0.8f * next(), 0.8f * next() };
            const V3 d = Sub(target, o);
            const float len = Len(d);
            if (!(len > 0.0f)) continue;
            Ray ray{};
            ray.position = Vector3{ o.x, o.y, o.z };
            ray.direction = Vector3{ d.x / len, d.y / len, d.z / len };
            const float tMax = (i % 2 == 0) ? kInfT : len;
            bool brute = false;
            for (const Triangle& t : mesh) {
                const float tt = nosp::spatial::detail::TriIntersect(t, ray);
                if (tt >= 0.0f && tt <= tMax) { brute = true; break; }
            }
            const WalkOut w = AnyHitCpu(sc.tree, sc.tris, ray, tMax, stack);
            if (w.hit != brute) ++differ;
            if (w.hit) ++hits;
        }
        ck.Expect(differ == 0, "the any-hit walk of the built tree differs from a test of every triangle");
        ck.Expect(hits > 100, "too few rays of the self-check hit the mesh");

        // The shadow rays of one view and four lights of two sets: frames, facing rays, the best possible mask.
        ViewRow view;
        view.eye = { 0.0f, 0.5f, 6.0f };
        view.target = sc.centre;
        view.up = { 0.0f, 1.0f, 0.0f };
        std::vector<LightRow> lights(4);
        const V3 where[4] = { { 4.0f, 5.0f, 3.0f }, { -5.0f, 2.0f, 4.0f }, { 1.0f, -6.0f, 5.0f }, { 6.0f, 0.5f, 6.0f } };
        for (std::size_t i = 0; i < 4; ++i) {
            lights[i].set = i < 3 ? "on_range" : "between";
            lights[i].pos = where[i];
        }
        ViewData vd;
        const std::vector<std::size_t> rows{ std::size_t{ 0 }, std::size_t{ 1 }, std::size_t{ 2 }, std::size_t{ 3 } };
        PrepareCpu(sc, view, lights, rows, 64, 36, 1.0f, 1.0e-4f, 2, vd);
        ExactCpu(sc, vd, 2, nullptr, nullptr);
        BuildBest(sc, vd);
        ck.Expect(!vd.hits.empty() && vd.slots.size() == 4, "the self-check view sees the mesh");
        ck.Expect(vd.frames.size() == 2 && vd.frames[0].first == 0 && vd.frames[0].count == 3 && vd.frames[1].first == 3 &&
                      vd.frames[1].count == 1,
                  "the lights of a view are not grouped into one frame per set");
        ck.Expect(vd.frames[0].rays == vd.slots[0].rayCount + vd.slots[1].rayCount + vd.slots[2].rayCount, "a frame's ray count is not its lights' sum");
        ck.Expect(vd.slots[0].rayCount + vd.slots[0].backfacing == vd.hits.size(), "facing rays and back-facing points do not add up");
        std::uint64_t falseBest = 0;
        for (std::size_t li = 0; li < vd.slots.size(); ++li) {
            const LightSlot& s = vd.slots[li];
            for (std::uint32_t i = s.rayBase; i < s.rayBase + s.rayCount; ++i) {
                if (vd.best[li * std::size_t{ sc.cells } + vd.cell[i]] == 0u && vd.exact[i] == 0) ++falseBest;
            }
        }
        ck.Expect(falseBest == 0, "the best possible mask hides a lit point");
        // The light matrix: the mesh centre lands in the middle of the map, inside the depth range.
        const float* m = vd.slots[0].vp;
        const float cx = m[0] * sc.centre.x + m[4] * sc.centre.y + m[8] * sc.centre.z + m[12];
        const float cy = m[1] * sc.centre.x + m[5] * sc.centre.y + m[9] * sc.centre.z + m[13];
        const float cz = m[2] * sc.centre.x + m[6] * sc.centre.y + m[10] * sc.centre.z + m[14];
        const float cw = m[3] * sc.centre.x + m[7] * sc.centre.y + m[11] * sc.centre.z + m[15];
        ck.Expect(cw > 0.0f && std::fabs(cx / cw) < 1.0e-3f && std::fabs(cy / cw) < 1.0e-3f && std::fabs(cz / cw) < 1.0f,
                  "the light matrix does not centre the mesh");
        bool inside = true;
        for (const Triangle& t : mesh) {
            for (const Vector3& p : { t.v0, t.v1, t.v2 }) {
                const float x = m[0] * p.x + m[4] * p.y + m[8] * p.z + m[12], y = m[1] * p.x + m[5] * p.y + m[9] * p.z + m[13];
                const float z = m[2] * p.x + m[6] * p.y + m[10] * p.z + m[14], w = m[3] * p.x + m[7] * p.y + m[11] * p.z + m[15];
                inside = inside && w > 0.0f && std::fabs(x) <= w && std::fabs(y) <= w && std::fabs(z) <= w;
            }
        }
        ck.Expect(inside, "the fitted light frustum does not hold the whole mesh");
    }

    if (ck.failures == 0) std::printf("self-check OK (failures=0)\n");
    else std::printf("self-check FAILED (failures=%d)\n", ck.failures);
    return ck.failures == 0 ? 0 : 1;
}

void Usage() {
    std::printf("usage: nosp_x216_shadow_timed --mode self-check|truth|mask|verify|count|time|profile|shots [--key value]...\n"
                "       see the header of cpp/src/nosp_x216_shadow_timed.cpp for the options of each mode\n");
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const Args a = ParseArgs(argc, argv);
        const std::string mode = a.Str("--mode");
        if (mode == "self-check") return RunSelfCheck();
        if (mode == "truth") return RunTruth(a);
        if (mode == "mask") return RunMask(a);
        if (mode == "verify") return RunVerify(a);
        if (mode == "count") return RunCount(a);
        if (mode == "time") return RunTimed(a, false);
        if (mode == "profile") return RunTimed(a, true);
        if (mode == "shots") return RunShots(a);
        Usage();
        return 2;
    } catch (const ToolError& e) {
        std::printf("%s FAILED: %s\n", kTag, e.what());
        if (e.code == 2) Usage();
        return e.code;
    } catch (const std::exception& e) {
        std::printf("%s FAILED: %s\n", kTag, e.what());
        return 1;
    }
}
