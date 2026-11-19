// nosp_x104_draw_order - idea 104 (a learned draw order for early depth rejection). Two modes.
// Plan: .ignore/implementation/plan_occlusion_draw_order.md, sections 3 and 4. Idea 92's tool, copied and modified.
// Geometry (topology and groups): idea 79's sources, compiled by path, never copied. Pure helpers: x104_draw_order.hpp.
//
//   nosp_x104_draw_order --self-check
//   nosp_x104_draw_order [--mode draw] [--mesh OBJ] --poses CSV --view-rows FILE --out PREFIX --width 1024 --height 1024
//                        --fovy F --warmup W --repeats R --draws N --order-seed S --max-group N [--shader-steps K]
//                        --order NAME=PATH [--order NAME=PATH]... [--no-discrete] [--allow-battery]
//   nosp_x104_draw_order --mode labels [--mesh OBJ] --poses CSV --view-rows FILE --out PREFIX --width 1024 --height 1024
//                        --max-group N --node-of-group PATH --nodes N
//
// Draw mode. Every --order file is (rows x G) int32, little-endian, row k for the k-th row of --view-rows: the group order
// of that view, a permutation of 0..G-1 (G = the group count of --max-group). Each arm draws the whole mesh with its groups
// in that order (a fresh upload per view, as idea 92), with a fixed-cost fragment shader of --shader-steps dependent steps.
// Writes PREFIX_draw.csv (columns view,entry,arm,kept_triangles,median_ns,min_ns: idea 92's layout, read by idea 87's
// gpu_core), PREFIX_clear.csv (columns view,median_ns,min_ns: the N depth clears alone, per clear, reported only),
// PREFIX_overdraw.csv (columns view,arm,overdraw), PREFIX_upload.csv (columns entry,arm,kept_triangles,
// upload_ns), PREFIX_cpu.csv (columns view,arm,cpu_ns) and PREFIX_cover.csv (columns view,covered_pixels). Every per-view
// arm reports entry -2. median_ns and min_ns are PER DRAW: the query time of the N = --draws consecutive draws, divided by
// N. Each draw is preceded by a clear of the depth buffer (colour untouched, the same in every arm), so every one of the N
// draws starts from an empty depth buffer and meets the draw-order effect (owner round 51). overdraw is the
// GL_SAMPLES_PASSED count of one depth-only draw of the arm's mesh divided by covered_pixels (nan when nothing is covered).
// Round order: idea 80's rule, one std::mt19937 stream seeded by --order-seed, redrawn until no two draws of one mesh are
// adjacent, including across rounds.
//
// Labels mode (plan section 3, labels). For each row of --view-rows, the full mesh is drawn with each triangle stamped with its
// group (the stamp is group + 1 in the colour's red, green and blue), and the pixels of each group are counted. Writes
// PREFIX_group_pixels.bin (float32 little-endian, rows x G), PREFIX_labels.bin (float32 little-endian, rows x N: the group
// pixels summed per tree node, through --node-of-group: G int32 values, each the node of that group or -1 for none) and
// PREFIX_rows.txt (the rows in order). The node map is written by the flow from idea 100's tree.
//
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery (draw mode only).
//
// --no-discrete only records the request in the header. The discrete-GPU exports are compiled in (NOSP_X104_DISCRETE_EXPORTS,
// set by CMake), and the driver reads them when the exe starts, so this binary cannot drop them at run time. The renderer
// line of the header is the record of which GPU drew.

#include "x79_contract.hpp"

#include "x104_draw_order.hpp"
#include "x104_gl_timer.hpp"

#include "PowerStatus.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include "raylib.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <fstream>
#include <initializer_list>
#include <iterator>
#include <limits>
#include <numeric>
#include <random>
#include <set>
#include <span>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

using namespace nosp::x79;
using namespace nosp::x104;

// Hybrid-graphics hints. NvOptimusEnablement and AmdPowerXpressRequestHighPerformance are read by the NVIDIA and AMD
// drivers when the exe starts (the same exports as NeuralIndexDemo's NOSP_PREFER_DISCRETE_GPU build). They are compiled in
// only when CMake sets NOSP_X104_DISCRETE_EXPORTS to 1, which is the default.
#if !defined(NOSP_X104_DISCRETE_EXPORTS)
#define NOSP_X104_DISCRETE_EXPORTS 0
#endif
#if NOSP_X104_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

constexpr const char* kTag = "[x104_draw_order]";
constexpr int kNoUnit = -3;        // no draw was timed before this round
constexpr int kPerViewEntry = -2;  // the entry column of every per-view arm
constexpr int kMaxOrderDraws = 10000;
constexpr std::uint32_t kMaxSide = 8192;
constexpr std::uint32_t kMaxShaderSteps = 4096;

// ---- arguments -----------------------------------------------------------------------------------------

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string mode = "draw";   ///< draw | labels
    std::string meshPath;
    std::string posesPath;
    std::string viewRowsPath;
    std::string outPrefix;
    std::uint32_t width = 1024;
    std::uint32_t height = 1024;
    float fovy = 0.0f;
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t draws = 0; ///< N draws of the arm's mesh inside one timer query (required, >= 1)
    std::uint32_t orderSeed = 0;
    std::uint32_t maxGroup = 0;
    std::uint32_t shaderSteps = kDefaultShaderSteps;
    std::uint32_t nodes = 0; ///< labels: the number of tree nodes N
    std::string nodeOfGroupPath;
    std::vector<std::string> orderSpecs;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x104_draw_order --self-check\n"
                 "       nosp_x104_draw_order [--mode draw] [--mesh OBJ] --poses CSV --view-rows FILE --out PREFIX\n"
                 "                        [--width W] [--height H] --fovy F --warmup W --repeats R --draws N --order-seed S\n"
                 "                        --max-group N [--shader-steps K] --order NAME=PATH [--order NAME=PATH]...\n"
                 "                        [--no-discrete] [--allow-battery]\n"
                 "       nosp_x104_draw_order --mode labels [--mesh OBJ] --poses CSV --view-rows FILE --out PREFIX\n"
                 "                        [--width W] [--height H] --max-group N --node-of-group PATH --nodes N\n"
                 "exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery\n");
}

bool Bad(const std::string& flag, const char* what) {
    std::fprintf(stderr, "%s %s needs %s\n", kTag, flag.c_str(), what);
    return false;
}

bool ParseU32(const std::string& s, std::uint32_t& out) {
    if (s.empty() || s[0] == '-' || s[0] == '+') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseFloat(const std::string& s, float& out) {
    char* end = nullptr;
    const float v = std::strtof(s.c_str(), &end);
    if (end == s.c_str() || *end != '\0' || !std::isfinite(v)) return false;
    out = v;
    return true;
}

std::string Trim(const std::string& s) {
    const std::size_t b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) return {};
    const std::size_t e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
}

bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--mode") { a.mode = v; return true; }
    if (flag == "--mesh") { a.meshPath = v; return true; }
    if (flag == "--poses") { a.posesPath = v; return true; }
    if (flag == "--view-rows") { a.viewRowsPath = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--order") { a.orderSpecs.push_back(v); return true; }
    if (flag == "--node-of-group") { a.nodeOfGroupPath = v; return true; }
    if (flag == "--fovy") {
        float f = 0.0f;
        if (!ParseFloat(v, f) || !(f > 0.0f)) return Bad(flag, "a finite value > 0");
        a.fovy = f;
        return true;
    }

    std::uint32_t u = 0;
    if (!ParseU32(v, u)) return Bad(flag, "a non-negative integer");
    if (flag == "--warmup") { a.warmup = u; return true; }
    if (flag == "--order-seed") { a.orderSeed = u; return true; }
    if (u == 0) return Bad(flag, "an integer > 0");
    if (flag == "--repeats") a.repeats = u;
    else if (flag == "--draws") a.draws = u;
    else if (flag == "--nodes") a.nodes = u;
    else if (flag == "--max-group") {
        if (u > kMaxStampGroups) return Bad(flag, "an integer in 1..16777215");
        a.maxGroup = u;
    }
    else if (flag == "--shader-steps") {
        if (u > kMaxShaderSteps) return Bad(flag, "an integer in 1..4096");
        a.shaderSteps = u;
    }
    else if (flag == "--width") {
        if (u > kMaxSide) return Bad(flag, "an integer in 1..8192");
        a.width = u;
    }
    else if (flag == "--height") {
        if (u > kMaxSide) return Bad(flag, "an integer in 1..8192");
        a.height = u;
    }
    else return Bad(flag, "a known flag");
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    static const char* const kValueFlags[] = {
        "--mode", "--mesh", "--poses", "--view-rows", "--out", "--width", "--height", "--fovy", "--warmup", "--repeats",
        "--draws", "--order-seed", "--max-group", "--shader-steps", "--order", "--node-of-group", "--nodes"};
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--self-check") { a.selfCheck = true; continue; }
        if (arg == "--no-discrete") { a.noDiscrete = true; continue; }
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        const bool known = std::any_of(std::begin(kValueFlags), std::end(kValueFlags),
                                       [&arg](const char* f) { return arg == f; });
        if (!known) {
            std::fprintf(stderr, "%s unknown argument: %s\n", kTag, arg.c_str());
            return false;
        }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "%s %s needs a value\n", kTag, arg.c_str());
            return false;
        }
        const std::string v = argv[++i];
        a.given.insert(arg);
        if (!SetArg(arg, v, a)) return false;
    }
    return true;
}

bool Need(const Args& a, const char* flag) {
    if (a.given.count(flag) != 0) return true;
    std::fprintf(stderr, "%s %s is required\n", kTag, flag);
    return false;
}

bool ValidateArgs(const Args& a) {
    if (a.selfCheck) return true;
    if (a.mode != "draw" && a.mode != "labels") {
        std::fprintf(stderr, "%s --mode needs draw or labels\n", kTag);
        return false;
    }
    bool ok = true;
    if (a.mode == "labels") {
        for (const char* f : {"--poses", "--view-rows", "--out", "--max-group", "--node-of-group", "--nodes"}) {
            ok = Need(a, f) && ok;
        }
        if (!a.orderSpecs.empty()) {
            std::fprintf(stderr, "%s --order is for --mode draw only\n", kTag);
            ok = false;
        }
        return ok;
    }
    for (const char* f : {"--poses", "--view-rows", "--out", "--fovy", "--warmup", "--repeats", "--draws", "--order-seed",
                          "--max-group"}) {
        ok = Need(a, f) && ok;
    }
    if (a.orderSpecs.size() < 2) {
        // Two arms at least: with one mesh alone no round can keep its draws apart (idea 80's rule).
        std::fprintf(stderr, "%s needs at least two --order NAME=PATH arms (the A/A pair and the learned arm)\n", kTag);
        ok = false;
    }
    return ok;
}

// ---- files ---------------------------------------------------------------------------------------------

bool ReadFileBytes(const std::string& path, std::string& bytes, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    bytes.assign((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    return true;
}

bool ReadViewRows(const std::string& path, std::size_t poseCount, std::vector<std::uint32_t>& rows, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open view rows " + path;
        return false;
    }
    std::string line;
    while (std::getline(in, line)) {
        const std::string t = Trim(line);
        if (t.empty()) continue;
        std::uint32_t row = 0;
        if (!ParseU32(t, row)) {
            err = "bad view row '" + t + "' in " + path;
            return false;
        }
        if (row >= poseCount) {
            err = "view row " + t + " is outside the " + std::to_string(poseCount) + " poses";
            return false;
        }
        rows.push_back(row);
    }
    if (rows.empty()) {
        err = "no view rows in " + path;
        return false;
    }
    return true;
}

bool WriteRaw(const std::string& path, const void* data, std::size_t size) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, path.c_str());
        return false;
    }
    const bool wrote = std::fwrite(data, 1, size, f) == size;
    const bool closed = std::fclose(f) == 0;
    if (!(wrote && closed)) {
        std::fprintf(stderr, "%s failed writing %s\n", kTag, path.c_str());
        return false;
    }
    return true;
}

bool WriteText(const std::string& path, const std::string& text) { return WriteRaw(path, text.data(), text.size()); }

// ---- mesh ----------------------------------------------------------------------------------------------

// Canonical bunny when \p meshArg is empty (SHA-256 verified, as idea 79's tool does); otherwise the OBJ at that path.
bool LoadMesh(const std::string& meshArg, nosp::render::MeshLoadResult& out) {
    std::string meshPath = meshArg;
    if (meshPath.empty()) {
        meshPath = nosp::render::ResolveBunnyAssetPath();
        if (meshPath.empty()) {
            std::fprintf(stderr, "%s canonical mesh not found: %s\n", kTag, nosp::render::kBunnyAssetRelativePath);
            return false;
        }
        std::string sha;
        std::string shaErr;
        if (!nosp::spatial::ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
            std::fprintf(stderr, "%s refusing an unverified canonical bunny at %s\n", kTag, meshPath.c_str());
            return false;
        }
    }
    out = nosp::render::LoadObjMesh(meshPath);
    if (!out.ok || out.mesh.Empty()) {
        std::fprintf(stderr, "%s mesh has no usable triangles: %s\n", kTag, meshPath.c_str());
        return false;
    }
    return true;
}

/// The triangles \p triOrder of \p tris as a raylib mesh: non-indexed, three vertices per triangle, normals per face, and
/// every vertex coloured with its triangle's group stamp (red, green, blue; alpha 255). Built in CPU memory only; the
/// caller uploads it. Its arrays belong to the mesh until UnloadMesh (or until UploadMesh frees them).
Mesh BuildStampedMesh(std::span<const Triangle> tris, std::span<const std::uint32_t> triOrder,
                      std::span<const std::uint32_t> groupOf) {
    const std::size_t vertexCount = triOrder.size() * 3;
    Mesh m{};
    m.triangleCount = static_cast<int>(triOrder.size());
    m.vertexCount = static_cast<int>(vertexCount);
    m.vertices = static_cast<float*>(MemAlloc(static_cast<unsigned>(vertexCount * 3 * sizeof(float))));
    m.normals = static_cast<float*>(MemAlloc(static_cast<unsigned>(vertexCount * 3 * sizeof(float))));
    m.colors = static_cast<unsigned char*>(MemAlloc(static_cast<unsigned>(vertexCount * 4)));

    std::size_t v = 0;
    for (const std::uint32_t t : triOrder) {
        const Vector3 p[3] = { tris[t].v0, tris[t].v1, tris[t].v2 };
        const Vector3 n = Vector3Normalize(Vector3CrossProduct(Vector3Subtract(p[1], p[0]), Vector3Subtract(p[2], p[0])));
        std::uint8_t rgb[3] = {};
        StampRgb(GroupStamp(groupOf[t]), rgb);
        for (int k = 0; k < 3; ++k, ++v) {
            m.vertices[3 * v + 0] = p[k].x;
            m.vertices[3 * v + 1] = p[k].y;
            m.vertices[3 * v + 2] = p[k].z;
            m.normals[3 * v + 0] = n.x;
            m.normals[3 * v + 1] = n.y;
            m.normals[3 * v + 2] = n.z;
            m.colors[4 * v + 0] = rgb[0];
            m.colors[4 * v + 1] = rgb[1];
            m.colors[4 * v + 2] = rgb[2];
            m.colors[4 * v + 3] = 255;
        }
    }
    return m;
}

// ---- raylib and GL owners (created after the plan, destroyed before CloseWindow) -----------------------

/// Hidden window with a current GL context. Its destructor is the last resource released.
class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x104_draw_order");
    }
    ~RaylibWindow() {
        if (IsWindowReady()) CloseWindow();
    }
    RaylibWindow(const RaylibWindow&) = delete;
    RaylibWindow& operator=(const RaylibWindow&) = delete;
};

/// Offscreen colour and depth target of the draws (strict RAII: UnloadRenderTexture while the window is alive).
class OffscreenTarget {
public:
    OffscreenTarget(int width, int height) : target_(LoadRenderTexture(width, height)) {}
    ~OffscreenTarget() {
        if (target_.id != 0 && IsWindowReady()) UnloadRenderTexture(target_);
    }
    OffscreenTarget(const OffscreenTarget&) = delete;
    OffscreenTarget& operator=(const OffscreenTarget&) = delete;

    [[nodiscard]] bool Valid() const noexcept { return target_.id != 0; }
    [[nodiscard]] RenderTexture2D Get() const noexcept { return target_; }

private:
    RenderTexture2D target_{};
};

/// A GLSL program from source strings (strict RAII: UnloadShader while the window is alive).
class GlShader {
public:
    GlShader(const char* vsCode, const char* fsCode) : shader_(LoadShaderFromMemory(vsCode, fsCode)) {}
    ~GlShader() {
        if (shader_.id != 0 && IsWindowReady()) UnloadShader(shader_);
    }
    GlShader(const GlShader&) = delete;
    GlShader& operator=(const GlShader&) = delete;

    [[nodiscard]] bool Valid() const noexcept { return shader_.id != 0; }
    [[nodiscard]] Shader Get() const noexcept { return shader_; }

private:
    Shader shader_{};
};

/// The GPU copy of one arm's mesh (strict RAII: UnloadMesh while the window is alive). Uploaded once per view.
class GpuMesh {
public:
    GpuMesh() = default;
    ~GpuMesh() { Release(); }
    GpuMesh(const GpuMesh&) = delete;
    GpuMesh& operator=(const GpuMesh&) = delete;

    /// Takes ownership of an uploaded mesh.
    void Set(const Mesh& uploaded) {
        Release();
        mesh_ = uploaded;
        loaded_ = true;
    }
    /// Unloads the GPU copy now (a per-view mesh is freed after its view).
    void Free() noexcept { Release(); }
    [[nodiscard]] bool Loaded() const noexcept { return loaded_; }
    [[nodiscard]] const Mesh& Get() const noexcept { return mesh_; }

private:
    void Release() noexcept {
        if (loaded_ && IsWindowReady()) UnloadMesh(mesh_);
        loaded_ = false;
    }
    Mesh mesh_{};
    bool loaded_ = false;
};

// ---- order (idea 80's rule, copied) --------------------------------------------------------------------

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates).
void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's draw order: a shuffle, redrawn until no two draws of one mesh are adjacent, counting the draw timed last
/// before the round. \p keys holds each draw's mesh; \p previous is that last mesh, or kNoUnit when there is none.
std::vector<std::size_t> DrawOrder(std::mt19937& rng, std::span<const int> keys, int previous) {
    const std::size_t n = keys.size();
    std::vector<std::size_t> order(n);
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        ShuffleIndices(rng, order);
        bool ok = keys[order[0]] != previous;
        for (std::size_t k = 1; ok && k < n; ++k) ok = keys[order[k]] != keys[order[k - 1]];
        if (ok) return order;
    }
    throw std::runtime_error("no draw order keeps the draws of one mesh apart");
}

// ---- the draws -----------------------------------------------------------------------------------------

/// \p draws consecutive draws of \p mesh inside ONE timer query, into the offscreen target. Before EACH draw the depth
/// buffer is cleared inside the query (GlClearDepth, the same in every arm), so every draw starts from an empty depth buffer
/// and the draw order decides its early depth rejection (owner round 51; audit S0 item 1: without the clear only the first
/// of the N draws would see the order). The batch is flushed before the query begins and after the last draw, so the query
/// brackets the clears and the draws only; the colour clear is before it. Returns the CPU time spent submitting the draws
/// (steady_clock from the query's begin to its end), reported only: when it is close to the GPU query time, the GPU was
/// waiting on submission and the query measures the CPU (audit S1).
std::uint64_t DrawUnit(RenderTexture2D target, const Camera3D& camera, const Mesh& mesh, const Material& material,
                       GlQueryPool& timer, std::size_t slot, std::uint32_t draws) {
    BeginTextureMode(target);
    ClearBackground(BLACK);
    BeginMode3D(camera);
    rlDrawRenderBatchActive();
    const auto c0 = std::chrono::steady_clock::now();
    timer.Begin(slot);
    for (std::uint32_t d = 0; d < draws; ++d) {
        GlClearDepth();
        DrawMesh(mesh, material, MatrixIdentity());
    }
    rlDrawRenderBatchActive();
    timer.End();
    const auto c1 = std::chrono::steady_clock::now();
    EndMode3D();
    EndTextureMode();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(c1 - c0).count());
}

/// One depth-only draw of \p mesh (colour writes off) inside the samples query \p slot. The count is read after GlFinish.
void DrawSamples(RenderTexture2D target, const Camera3D& camera, const Mesh& mesh, const Material& material,
                 GlQueryPool& samples, std::size_t slot) {
    BeginTextureMode(target);
    ClearBackground(BLACK);
    BeginMode3D(camera);
    rlDrawRenderBatchActive();
    rlColorMask(false, false, false, false);
    samples.Begin(slot);
    DrawMesh(mesh, material, MatrixIdentity());
    rlDrawRenderBatchActive();
    samples.End();
    rlColorMask(true, true, true, true);
    EndMode3D();
    EndTextureMode();
}

/// One stamp pass of \p mesh into the target, read back into \p stamps (one value per pixel). False when the read-back
/// does not match the target. Untimed; it allocates the read-back image.
bool RenderStamps(RenderTexture2D target, const Camera3D& camera, const Mesh& mesh, const Material& material,
                  std::span<std::uint32_t> stamps) {
    BeginTextureMode(target);
    ClearBackground(BLACK);
    BeginMode3D(camera);
    DrawMesh(mesh, material, MatrixIdentity());
    rlDrawRenderBatchActive();
    EndMode3D();
    EndTextureMode();
    GlFinish();
    Image img = LoadImageFromTexture(target.texture);
    const bool ok = img.data != nullptr && img.format == PIXELFORMAT_UNCOMPRESSED_R8G8B8A8 &&
                    static_cast<std::size_t>(img.width) * static_cast<std::size_t>(img.height) == stamps.size();
    if (ok) {
        const auto* px = static_cast<const std::uint8_t*>(img.data);
        for (std::size_t i = 0; i < stamps.size(); ++i) stamps[i] = StampFromRgb(px + 4 * i);
    }
    UnloadImage(img);
    return ok;
}

/// Median and minimum of the timed samples of one draw, in nanoseconds PER DRAW: each sample is the query time of \p draws
/// draws, so both statistics are divided by \p draws. Allocates, so it runs outside the timed rounds.
void Stats(const std::vector<std::uint64_t>& samples, std::uint32_t draws, double& median, double& minimum) {
    median = 0.0;
    minimum = 0.0;
    if (samples.empty()) return;
    std::vector<std::uint64_t> sorted = samples;
    std::sort(sorted.begin(), sorted.end());
    const std::size_t n = sorted.size();
    median = (n % 2 == 1) ? static_cast<double>(sorted[n / 2])
                          : (static_cast<double>(sorted[n / 2 - 1]) + static_cast<double>(sorted[n / 2])) / 2.0;
    minimum = static_cast<double>(sorted.front());
    const auto per = static_cast<double>(draws);
    median /= per;
    minimum /= per;
}

std::string OverdrawText(double v) {
    if (std::isnan(v)) return "nan";
    char buf[32];
    std::snprintf(buf, sizeof buf, "%.6f", v);
    return buf;
}

struct DrawRow {
    std::uint32_t view = 0;
    std::int32_t entry = kPerViewEntry;
    std::string arm;
    std::size_t kept = 0;
    double median = 0.0;   ///< ns per draw
    double minimum = 0.0;  ///< ns per draw
    double cpuMedian = 0.0; ///< CPU submission ns per draw (steady_clock around the query), reported only
    double overdraw = 0.0;
};

struct UploadRow {
    std::int32_t entry = kPerViewEntry;
    std::string arm;
    std::size_t kept = 0;
    std::uint64_t uploadNs = 0;
};

struct CoverRow {
    std::uint32_t view = 0;
    std::uint64_t covered = 0;
};

/// The clear-only query of one view: the N depth clears alone, per clear (ns), reported and never gated (re-audit item 2).
struct ClearRow {
    std::uint32_t view = 0;
    double median = 0.0;  ///< ns per clear
    double minimum = 0.0; ///< ns per clear
};

/// One order arm: the group order of every view row, (rows x G) int32, row-major.
struct OrderArm {
    std::string name;
    std::vector<std::int32_t> order;
};

// ---- the run (draw mode) -------------------------------------------------------------------------------

int RunDraw(const Args& a, std::span<const Triangle> tris) {
    const std::size_t triCount = tris.size();
    const Topology topo = AnalyseTopology(tris);
    const Groups groups = BuildGroups(tris, topo, a.maxGroup);
    const std::size_t groupCount = groups.desc.size();
    if (groupCount == 0 || groupCount > kMaxStampGroups) {
        std::fprintf(stderr, "%s %zu groups: need 1 to %u\n", kTag, groupCount, kMaxStampGroups);
        return 2;
    }

    std::string err;
    std::vector<nosp::camera::OrbitPose> poses;
    if (!nosp::spatial::ReadPosesCsv(a.posesPath, poses, err) || poses.empty()) {
        std::fprintf(stderr, "%s cannot read poses %s: %s\n", kTag, a.posesPath.c_str(), err.c_str());
        return 2;
    }
    std::vector<std::uint32_t> rows;
    if (!ReadViewRows(a.viewRowsPath, poses.size(), rows, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    // The draw camera is the pose's own camera (as idea 79's PrepareViews); --fovy must name the same field of view.
    for (const std::uint32_t row : rows) {
        if (std::fabs(poses[row].camera.fovy - a.fovy) > 1.0e-3f * a.fovy) {
            std::fprintf(stderr, "%s --fovy %.6g differs from the pose %u camera fovy %.6g\n", kTag,
                         static_cast<double>(a.fovy), row, static_cast<double>(poses[row].camera.fovy));
            return 2;
        }
    }

    std::vector<OrderArm> arms;
    for (const std::string& text : a.orderSpecs) {
        OrderArg spec;
        if (!ParseOrderArg(text, spec, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        for (const OrderArm& other : arms) {
            if (other.name == spec.name) {
                std::fprintf(stderr, "%s duplicate order name %s\n", kTag, spec.name.c_str());
                return 2;
            }
        }
        std::string bytes;
        std::vector<std::int32_t> values;
        if (!ReadFileBytes(spec.path, bytes, err) || !ParseInt32Bytes(bytes, rows.size() * groupCount, values, err) ||
            !ValidateOrderRows(values, rows.size(), groupCount, err)) {
            std::fprintf(stderr, "%s order %s (%s): %s\n", kTag, spec.name.c_str(), spec.path.c_str(), err.c_str());
            return 2;
        }
        arms.push_back(OrderArm{ spec.name, std::move(values) });
    }

    std::vector<std::uint32_t> memberOffsets;
    std::vector<std::uint32_t> members;
    BuildGroupMembers(groups.groupOf, groupCount, memberOffsets, members);
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu order arms, %zu views\n", kTag, triCount, groupCount, arms.size(),
                 rows.size());

    // Power: a laptop on battery throttles about 3x, so the timing refuses to run unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }
    if (a.noDiscrete && kDiscreteExportsCompiled != 0) {
        std::fprintf(stderr, "%s note: --no-discrete only records the request; this exe still exports the discrete-GPU "
                             "hints (build with NOSP_X104_DISCRETE_EXPORTS=OFF for a binary without them)\n", kTag);
    }

    RaylibWindow window(static_cast<int>(a.width), static_cast<int>(a.height));
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s cannot open the hidden window\n", kTag);
        return 2;
    }
    OffscreenTarget target(static_cast<int>(a.width), static_cast<int>(a.height));
    if (!target.Valid()) {
        std::fprintf(stderr, "%s cannot create the %u x %u render target\n", kTag, a.width, a.height);
        return 2;
    }
    GlQueryPool timer(kGlTimeElapsed);
    if (!timer.Init(arms.size(), err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    GlQueryPool samples(kGlSamplesPassed);
    if (!samples.Init(arms.size(), err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::string renderer = GlString(kGlRenderer);
    const std::string vendor = GlString(kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    // Declared after the window so they are released before CloseWindow: the fixed-cost program, the stamp program, and
    // raylib's default material with each program swapped in. The default material is not unloaded here, as in idea 92:
    // its maps (the shapes texture) and default shader belong to raylib, and UnloadMaterial would free them under raylib.
    // Only the two copies' shaders differ; they are our own programs, released by their GlShader owners.
    const std::string costSource = BuildCostFragmentSource(a.shaderSteps);
    GlShader costShader(kStampVertexSource, costSource.c_str());
    GlShader stampShader(kStampVertexSource, kStampFragmentSource);
    if (!costShader.Valid() || !stampShader.Valid()) {
        std::fprintf(stderr, "%s a shader failed to compile\n", kTag);
        return 2;
    }
    const Material base = LoadMaterialDefault();
    Material costMaterial = base;
    costMaterial.shader = costShader.Get();
    Material stampMaterial = base;
    stampMaterial.shader = stampShader.Get();

    std::vector<GpuMesh> gpu(arms.size());
    std::vector<std::uint32_t> triOrder;
    triOrder.reserve(triCount);
    std::vector<std::uint32_t> stamps(static_cast<std::size_t>(a.width) * a.height);
    std::vector<DrawRow> drawRows;
    std::vector<UploadRow> uploadRows;
    std::vector<CoverRow> coverRows;
    std::vector<ClearRow> clearRows;
    drawRows.reserve(rows.size() * arms.size());
    uploadRows.reserve(rows.size() * arms.size());
    coverRows.reserve(rows.size());

    std::mt19937 orderRng(a.orderSeed);
    std::mt19937 uploadRng(a.orderSeed ^ 0x9E3779B9u);  // the per-view upload order, apart from the draw order
    std::uint64_t adjacent = 0;
    const auto clock0 = std::chrono::steady_clock::now();

    std::vector<int> keys(arms.size());
    for (std::size_t k = 0; k < arms.size(); ++k) keys[k] = static_cast<int>(k);
    std::vector<std::size_t> uploadOrder(arms.size());

    for (std::size_t r = 0; r < rows.size(); ++r) {
        const std::uint32_t row = rows[r];
        const Camera3D& camera = poses[row].camera;

        // Fresh uploads per view (idea 92's rule): every arm's mesh is built from this view's group order and uploaded
        // again, untimed, in an order shuffled from its own stream. The upload report keeps every view.
        ShuffleIndices(uploadRng, uploadOrder);
        for (const std::size_t k : uploadOrder) {
            const auto rowOrder = std::span<const std::int32_t>(arms[k].order).subspan(r * groupCount, groupCount);
            OrderedTriangles(memberOffsets, members, rowOrder, triOrder);
            Mesh m = BuildStampedMesh(tris, triOrder, groups.groupOf);
            GlFinish();
            const auto t0 = std::chrono::steady_clock::now();
            UploadMesh(&m, false);
            GlFinish();
            const auto t1 = std::chrono::steady_clock::now();
            gpu[k].Set(m);
            UploadRow up;
            up.arm = arms[k].name;
            up.kept = triCount;
            up.uploadNs = static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
            uploadRows.push_back(std::move(up));
        }

        // Covered pixels of the view: the stamp pass of the first arm (every arm draws every triangle, so the coverage is
        // the same for each).
        if (!RenderStamps(target.Get(), camera, gpu[0].Get(), stampMaterial, stamps)) {
            std::fprintf(stderr, "%s stamp read-back does not match the %u x %u target\n", kTag, a.width, a.height);
            return 2;
        }
        const std::uint64_t covered = CoveredPixels(stamps);
        coverRows.push_back(CoverRow{ row, covered });

        std::vector<std::vector<std::uint64_t>> samplesNs(arms.size());
        for (auto& s : samplesNs) s.reserve(a.repeats);
        std::vector<std::vector<std::uint64_t>> cpuSamples(arms.size());
        for (auto& s : cpuSamples) s.reserve(a.repeats);
        std::vector<std::uint64_t> cpuRound(arms.size(), 0);

        int previous = kNoUnit;
        const std::uint32_t rounds = a.warmup + a.repeats;
        for (std::uint32_t rd = 0; rd < rounds; ++rd) {
            const std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
            for (std::size_t k = 0; k < arms.size(); ++k) {
                const std::size_t u = order[k];
                if (keys[u] == previous) ++adjacent; // DrawOrder keeps this at 0
                previous = keys[u];
                cpuRound[u] = DrawUnit(target.Get(), camera, gpu[u].Get(), costMaterial, timer, k, a.draws);
            }
            GlFinish();
            if (rd >= a.warmup) {
                for (std::size_t k = 0; k < arms.size(); ++k) samplesNs[order[k]].push_back(timer.Result(k));
                for (std::size_t u = 0; u < arms.size(); ++u) cpuSamples[u].push_back(cpuRound[u]);
            }
        }

        // Clear-only query (reported, never gated): the same timer shape as a timed draw query, with the N depth clears and no
        // draw, so the clears' share of every timed figure is known. One warm-up query, then --repeats queries; slot 0 is
        // free here because the timed rounds are over.
        {
            std::vector<std::uint64_t> clearSamples;
            clearSamples.reserve(a.repeats);
            BeginTextureMode(target.Get());
            ClearBackground(BLACK);
            BeginMode3D(camera);
            rlDrawRenderBatchActive();
            for (std::uint32_t rd = 0; rd < a.warmup + a.repeats; ++rd) {
                timer.Begin(0);
                for (std::uint32_t d = 0; d < a.draws; ++d) GlClearDepth();
                rlDrawRenderBatchActive();
                timer.End();
                GlFinish();
                if (rd >= a.warmup) clearSamples.push_back(timer.Result(0));
            }
            EndMode3D();
            EndTextureMode();
            ClearRow cr;
            cr.view = row;
            double clearMin = 0.0;
            Stats(clearSamples, a.draws, cr.median, clearMin);
            cr.minimum = clearMin;
            clearRows.push_back(cr);
        }

        // Overdraw: one depth-only pass per arm, after the timed rounds, so it cannot disturb them.
        for (std::size_t u = 0; u < arms.size(); ++u) {
            DrawSamples(target.Get(), camera, gpu[u].Get(), stampMaterial, samples, u);
        }
        GlFinish();

        for (std::size_t u = 0; u < arms.size(); ++u) {
            DrawRow d;
            d.view = row;
            d.arm = arms[u].name;
            d.kept = triCount;
            Stats(samplesNs[u], a.draws, d.median, d.minimum);
            double cpuMin = 0.0;
            Stats(cpuSamples[u], a.draws, d.cpuMedian, cpuMin);
            d.overdraw = Overdraw(samples.Result(u), covered);
            drawRows.push_back(std::move(d));
        }

        // The per-view meshes of this view are released before the next view builds its own.
        for (GpuMesh& g : gpu) g.Free();
    }

    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string drawCsv = "# nosp_x104_draw_order v1\n";
    char buf[512];
    drawCsv += "# renderer=" + renderer + "\n# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# discrete_requested=%d discrete_exports_compiled=%d\n", a.noDiscrete ? 0 : 1,
                  kDiscreteExportsCompiled);
    drawCsv += buf;
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    drawCsv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# adjacent_same_mesh=%llu\n", a.orderSeed,
                  static_cast<unsigned long long>(adjacent));
    drawCsv += buf;
    std::snprintf(buf, sizeof buf, "# warmup=%u repeats=%u draws=%u shader_steps=%u\n", a.warmup, a.repeats, a.draws,
                  a.shaderSteps);
    drawCsv += buf;
    std::snprintf(buf, sizeof buf, "# width=%u height=%u fovy=%.9g\n", a.width, a.height, static_cast<double>(a.fovy));
    drawCsv += buf;
    std::snprintf(buf, sizeof buf, "# triangles=%zu groups=%zu arms=%zu views=%zu seconds=%.3f\n", triCount, groupCount,
                  arms.size(), rows.size(), seconds);
    drawCsv += buf;
    drawCsv += "# depth_clear=per_draw\n";
    drawCsv += "view,entry,arm,kept_triangles,median_ns,min_ns\n";
    for (const DrawRow& d : drawRows) {
        std::snprintf(buf, sizeof buf, "%u,%d,%s,%zu,%.3f,%.3f\n", d.view, d.entry, d.arm.c_str(), d.kept, d.median,
                      d.minimum);
        drawCsv += buf;
    }

    std::string overdrawCsv = "view,arm,overdraw\n";
    for (const DrawRow& d : drawRows) {
        overdrawCsv += std::to_string(d.view) + "," + d.arm + "," + OverdrawText(d.overdraw) + "\n";
    }

    std::string cpuCsv = "view,arm,cpu_ns\n";
    for (const DrawRow& d : drawRows) {
        std::snprintf(buf, sizeof buf, "%u,%s,%.3f\n", d.view, d.arm.c_str(), d.cpuMedian);
        cpuCsv += buf;
    }

    std::string uploadCsv = "entry,arm,kept_triangles,upload_ns\n";
    for (const UploadRow& u : uploadRows) {
        std::snprintf(buf, sizeof buf, "%d,%s,%zu,%llu\n", u.entry, u.arm.c_str(), u.kept,
                      static_cast<unsigned long long>(u.uploadNs));
        uploadCsv += buf;
    }

    std::string coverCsv = "view,covered_pixels\n";
    for (const CoverRow& c : coverRows) {
        std::snprintf(buf, sizeof buf, "%u,%llu\n", c.view, static_cast<unsigned long long>(c.covered));
        coverCsv += buf;
    }

    if (!WriteText(a.outPrefix + "_draw.csv", drawCsv)) return 1;
    std::string clearCsv = "view,median_ns,min_ns\n";
    for (const ClearRow& c : clearRows) {
        std::snprintf(buf, sizeof buf, "%u,%.3f,%.3f\n", c.view, c.median, c.minimum);
        clearCsv += buf;
    }

    if (!WriteText(a.outPrefix + "_overdraw.csv", overdrawCsv)) return 1;
    if (!WriteText(a.outPrefix + "_clear.csv", clearCsv)) return 1;
    if (!WriteText(a.outPrefix + "_upload.csv", uploadCsv)) return 1;
    if (!WriteText(a.outPrefix + "_cpu.csv", cpuCsv)) return 1;
    if (!WriteText(a.outPrefix + "_cover.csv", coverCsv)) return 1;
    std::fprintf(stderr, "%s done: %zu views, %zu draw rows, %zu uploads, renderer %s, adjacent %llu\n", kTag,
                 rows.size(), drawRows.size(), uploadRows.size(), renderer.c_str(),
                 static_cast<unsigned long long>(adjacent));
    return 0;
}

// ---- the run (labels mode) -----------------------------------------------------------------------------

int RunLabels(const Args& a, std::span<const Triangle> tris) {
    const std::size_t triCount = tris.size();
    const Topology topo = AnalyseTopology(tris);
    const Groups groups = BuildGroups(tris, topo, a.maxGroup);
    const std::size_t groupCount = groups.desc.size();
    if (groupCount == 0 || groupCount > kMaxStampGroups) {
        std::fprintf(stderr, "%s %zu groups: need 1 to %u\n", kTag, groupCount, kMaxStampGroups);
        return 2;
    }

    std::string err;
    std::vector<nosp::camera::OrbitPose> poses;
    if (!nosp::spatial::ReadPosesCsv(a.posesPath, poses, err) || poses.empty()) {
        std::fprintf(stderr, "%s cannot read poses %s: %s\n", kTag, a.posesPath.c_str(), err.c_str());
        return 2;
    }
    std::vector<std::uint32_t> rows;
    if (!ReadViewRows(a.viewRowsPath, poses.size(), rows, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    std::string nodeBytes;
    std::vector<std::int32_t> nodeOfGroup;
    if (!ReadFileBytes(a.nodeOfGroupPath, nodeBytes, err) || !ParseInt32Bytes(nodeBytes, groupCount, nodeOfGroup, err)) {
        std::fprintf(stderr, "%s --node-of-group %s: %s\n", kTag, a.nodeOfGroupPath.c_str(), err.c_str());
        return 2;
    }
    const std::size_t nodes = a.nodes;
    std::vector<float> groupPixels(rows.size() * groupCount, 0.0f);
    std::vector<float> nodePixels(rows.size() * nodes, 0.0f);

    RaylibWindow window(static_cast<int>(a.width), static_cast<int>(a.height));
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s cannot open the hidden window\n", kTag);
        return 2;
    }
    OffscreenTarget target(static_cast<int>(a.width), static_cast<int>(a.height));
    if (!target.Valid()) {
        std::fprintf(stderr, "%s cannot create the %u x %u render target\n", kTag, a.width, a.height);
        return 2;
    }
    GlShader stampShader(kStampVertexSource, kStampFragmentSource);
    if (!stampShader.Valid()) {
        std::fprintf(stderr, "%s the stamp shader failed to compile\n", kTag);
        return 2;
    }
    const Material base = LoadMaterialDefault();
    Material stampMaterial = base;
    stampMaterial.shader = stampShader.Get();

    // The full mesh, every triangle once in triangle order, uploaded once (no timing in labels mode).
    std::vector<std::uint32_t> allTriangles(triCount);
    std::iota(allTriangles.begin(), allTriangles.end(), std::uint32_t{ 0 });
    GpuMesh full;
    {
        Mesh m = BuildStampedMesh(tris, allTriangles, groups.groupOf);
        UploadMesh(&m, false);
        full.Set(m);
    }

    std::vector<std::uint32_t> stamps(static_cast<std::size_t>(a.width) * a.height);
    std::vector<std::uint32_t> counts(groupCount);
    for (std::size_t r = 0; r < rows.size(); ++r) {
        const Camera3D& camera = poses[rows[r]].camera;
        if (!RenderStamps(target.Get(), camera, full.Get(), stampMaterial, stamps)) {
            std::fprintf(stderr, "%s stamp read-back does not match the %u x %u target\n", kTag, a.width, a.height);
            return 2;
        }
        std::fill(counts.begin(), counts.end(), 0u);
        std::uint64_t covered = 0;
        if (!CountStamps(stamps, counts, covered)) {
            std::fprintf(stderr, "%s a stamp is above the group count\n", kTag);
            return 2;
        }
        for (std::size_t g = 0; g < groupCount; ++g) groupPixels[r * groupCount + g] = static_cast<float>(counts[g]);
    }
    if (!SumByNode(groupPixels, rows.size(), groupCount, nodeOfGroup, nodes, nodePixels)) {
        std::fprintf(stderr, "%s --node-of-group names a node outside 0..%zu (or -1)\n", kTag, nodes - 1);
        return 2;
    }

    std::string groupBytes;
    std::string nodeOut;
    FloatsToBytes(groupPixels, groupBytes);
    FloatsToBytes(nodePixels, nodeOut);
    std::string rowsText;
    char buf[32];
    for (const std::uint32_t row : rows) {
        std::snprintf(buf, sizeof buf, "%u\n", row);
        rowsText += buf;
    }
    if (!WriteRaw(a.outPrefix + "_group_pixels.bin", groupBytes.data(), groupBytes.size())) return 1;
    if (!WriteRaw(a.outPrefix + "_labels.bin", nodeOut.data(), nodeOut.size())) return 1;
    if (!WriteText(a.outPrefix + "_rows.txt", rowsText)) return 1;
    std::fprintf(stderr, "%s labels: %zu groups, %zu nodes, %zu views, %zu triangles\n", kTag, groupCount, nodes,
                 rows.size(), triCount);
    return 0;
}

// ---- self-check (no window, no GL) ---------------------------------------------------------------------

int RunToolSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };

    // The order argument: accepted forms, and the rejected ones, including a drive-letter path.
    OrderArg spec;
    std::string err;
    expect(ParseOrderArg("front_to_back=C:/tmp/o.bin", spec, err) && spec.name == "front_to_back" &&
               spec.path == "C:/tmp/o.bin",
           "NAME=PATH keeps a drive-letter path");
    expect(ParseOrderArg("learned_seed1.a-b=o.bin", spec, err) && spec.name == "learned_seed1.a-b",
           "a name with digits, dots and dashes is accepted");
    expect(!ParseOrderArg("=o.bin", spec, err), "an empty name is rejected");
    expect(!ParseOrderArg("x=", spec, err), "an empty path is rejected");
    expect(!ParseOrderArg("bad name=o.bin", spec, err), "a name with a space is rejected");
    expect(!ParseOrderArg("noequals", spec, err), "a missing = is rejected");

    // Int32 files: little-endian, exact size.
    std::vector<std::int32_t> ints;
    expect(ParseInt32Bytes(std::string("\x01\x00\x00\x00\xff\xff\xff\xff", 8), 2, ints, err) &&
               ints == std::vector<std::int32_t>({ 1, -1 }),
           "two little-endian int32 values are read");
    expect(!ParseInt32Bytes(std::string("\x01\x00\x00\x00\xff\xff\xff", 7), 2, ints, err), "a short int32 file is rejected");
    expect(!ParseInt32Bytes(std::string("\x01\x00\x00\x00", 4), 2, ints, err), "a too short count is rejected");

    // Float output: 1.0f is 0x3F800000, little-endian.
    std::string floatBytes;
    const std::vector<float> one{ 1.0f };
    FloatsToBytes(one, floatBytes);
    expect(floatBytes == std::string("\x00\x00\x80\x3f", 4), "1.0f is written as 00 00 80 3F");

    // Order rows: each row of G values must be a permutation of 0..G-1.
    const std::vector<std::int32_t> goodOrders{ 1, 0, 0, 1 };
    const std::vector<std::int32_t> repeatedOrders{ 0, 0, 0, 1 };
    const std::vector<std::int32_t> outOfRangeOrders{ 0, 2, 0, 1 };
    expect(ValidateOrderRows(goodOrders, 2, 2, err), "two permutations of 2 groups are valid");
    expect(!ValidateOrderRows(repeatedOrders, 2, 2, err), "a repeated group is rejected");
    expect(!ValidateOrderRows(outOfRangeOrders, 2, 2, err), "a group above G - 1 is rejected");
    expect(!ValidateOrderRows(goodOrders, 3, 2, err), "a row count mismatch is rejected");

    // Group members and the per-view triangle order. groupOf = {0,1,0,2,1}, G = 3: members g0 {0,2}, g1 {1,4}, g2 {3}.
    const std::vector<std::uint32_t> groupOf{ 0, 1, 0, 2, 1 };
    std::vector<std::uint32_t> offsets;
    std::vector<std::uint32_t> members;
    BuildGroupMembers(groupOf, 3, offsets, members);
    expect(offsets == std::vector<std::uint32_t>({ 0, 2, 4, 5 }) && members == std::vector<std::uint32_t>({ 0, 2, 1, 4, 3 }),
           "group members are listed per group in triangle order");
    std::vector<std::uint32_t> triOrder;
    triOrder.reserve(5);
    const std::vector<std::int32_t> rowOrder{ 2, 0, 1 };
    OrderedTriangles(offsets, members, rowOrder, triOrder);
    expect(triOrder == std::vector<std::uint32_t>({ 3, 0, 2, 1, 4 }), "triangles follow the group order of the row");

    // Stamps: group + 1, through the three colour bytes; the largest group still fits.
    std::uint8_t rgb[3] = {};
    StampRgb(GroupStamp(0), rgb);
    expect(rgb[0] == 1 && rgb[1] == 0 && rgb[2] == 0 && StampFromRgb(rgb) == 1, "group 0 has stamp 1 in the red byte");
    StampRgb(GroupStamp(kMaxStampGroups - 1), rgb);
    expect(StampFromRgb(rgb) == kMaxStampGroups && rgb[0] == 255 && rgb[1] == 255 && rgb[2] == 255,
           "the largest group stamps to 0xFFFFFF");
    StampRgb(0x123456u, rgb);
    expect(rgb[0] == 0x56 && rgb[1] == 0x34 && rgb[2] == 0x12 && StampFromRgb(rgb) == 0x123456u,
           "stamp bytes are little-endian");

    // Covered pixels and per-group counts.
    const std::vector<std::uint32_t> stamps{ 0, 1, 3, 3 };
    expect(CoveredPixels(stamps) == 3, "covered pixels are the non-zero stamps");
    std::vector<std::uint32_t> counts(3, 0u);
    std::uint64_t covered = 0;
    expect(CountStamps(stamps, counts, covered) && counts == std::vector<std::uint32_t>({ 1, 0, 2 }) && covered == 3,
           "stamps count per group, group = stamp - 1");
    std::vector<std::uint32_t> smallCounts(2, 0u);
    expect(!CountStamps(stamps, smallCounts, covered), "a stamp above the group count is rejected");

    // Node sums: two views, three groups, group 2 in no node.
    const std::vector<float> groupPixels{ 1.0f, 2.0f, 3.0f, 4.0f, 5.0f, 6.0f };
    const std::vector<std::int32_t> nodeOfGroup{ 0, 1, -1 };
    std::vector<float> nodePixels(4, 0.0f);
    expect(SumByNode(groupPixels, 2, 3, nodeOfGroup, 2, nodePixels) &&
               nodePixels == std::vector<float>({ 1.0f, 2.0f, 4.0f, 5.0f }),
           "group pixels sum per node, -1 adds nothing");
    const std::vector<std::int32_t> badNode{ 0, 2, -1 };
    expect(!SumByNode(groupPixels, 2, 3, badNode, 2, nodePixels), "a node index at N is rejected");

    // Overdraw: samples over covered pixels, nan when nothing is covered.
    expect(Overdraw(10, 4) == 2.5, "overdraw is samples over covered pixels");
    expect(std::isnan(Overdraw(3, 0)), "overdraw is nan when nothing is covered");
    expect(OverdrawText(std::numeric_limits<double>::quiet_NaN()) == "nan", "nan is written as nan");

    // The fixed-cost shader carries its step count.
    const std::string costSource = BuildCostFragmentSource(64);
    expect(costSource.find("i < 64;") != std::string::npos, "the fixed-cost shader loops over the step count");
    expect(BuildCostFragmentSource(7).find("i < 7;") != std::string::npos, "a different step count is baked in");

    // The order rule over many rounds, for distinct keys: each round is a permutation, no two draws of one mesh are
    // adjacent, including across rounds, and the first draw of a round never repeats the last of the previous.
    std::mt19937 rng(20261118u);
    for (const std::vector<int>& keys : { std::vector<int>{ 0, 1 }, std::vector<int>{ 0, 1, 2 },
                                          std::vector<int>{ 0, 1, 2, 3, 4 } }) {
        const std::size_t n = keys.size();
        constexpr int kRounds = 20000;
        int previous = kNoUnit;
        bool allPermutations = true;
        bool allApart = true;
        bool drew = true;
        try {
            for (int r = 0; r < kRounds; ++r) {
                const std::vector<std::size_t> order = DrawOrder(rng, keys, previous);
                std::vector<std::size_t> sorted = order;
                std::sort(sorted.begin(), sorted.end());
                for (std::size_t k = 0; k < n; ++k) {
                    if (sorted[k] != k) allPermutations = false;
                    if (keys[order[k]] == previous) allApart = false;
                    previous = keys[order[k]];
                }
            }
        } catch (const std::exception&) {
            drew = false;
        }
        expect(drew, "the order rule found a feasible order");
        expect(allPermutations, "every round is a permutation of the draws");
        expect(allApart, "no two draws of one mesh are adjacent, across rounds too");
    }

    if (failures == 0) std::fprintf(stderr, "%s self-check ok\n", kTag);
    return failures == 0 ? 0 : 2;
}

} // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args) || !ValidateArgs(args)) {
        Usage();
        return 2;
    }
    try {
        if (args.selfCheck) return RunToolSelfCheck();
        nosp::render::MeshLoadResult mesh;
        if (!LoadMesh(args.meshPath, mesh)) return 2;
        const std::span<const Triangle> tris{ mesh.mesh.triangles };
        return args.mode == "labels" ? RunLabels(args, tris) : RunDraw(args, tris);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
