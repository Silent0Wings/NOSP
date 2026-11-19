// nosp_x101_query_skip - idea 101 (learned skipping of GPU occlusion queries): the GPU and CPU time of one occlusion pass
// per view, with every node test made (allquery) or only where idea 100's network is unsure (learned:PROBS:LO:HI).
// Plan: .ignore/implementation/plan_occlusion_query_skip.md, sections 3 and 4. Idea 100's tool, copied and renamed.
// Groups (topology, groups): idea 79's sources, compiled by path, never copied. Tree and probabilities: x101_tree.*.
// The walk: x101_walk.hpp. The queries and the timer: x101_gl_timer.*.
//
//   nosp_x101_query_skip --self-check
//   nosp_x101_query_skip [--mesh OBJ] --max-group N --tree FILE --poses CSV --view-rows FILE --out PREFIX
//                        [--width W] [--height H] --fovy F --warmup W --repeats R --order-seed S
//                        [--probs NAME=PATH]...
//                        --arm NAME=allquery | --arm NAME=learned:PROBSNAME:TAULO:TAUHI  (one or more)
//                        [--no-discrete] [--allow-battery]
//
// One pass per arm per view, each timed as one GL_TIME_ELAPSED query (steady_clock for the CPU, around the same work):
//   1. depth pre-pass: the groups the arm kept on the previous view (every group on the first view), colour writes off;
//   2. the walk over the tree: a node is kept or dropped without a test, or its box is drawn inside a GL_ANY_SAMPLES_PASSED
//      query (colour and depth writes off, back-face culling off). One level's queries are read back together;
//   3. the kept groups drawn.
// Every group of every arm is uploaded once, before the rounds, so no arm shares a buffer with another (the A/A arms
// allquery and allquery_b are two separate uploads). The round order is a shuffle from --order-seed, one std::mt19937
// stream; idea 80's no-adjacent rule is then met by construction, since two arms never draw the same mesh.
//
// Writes PREFIX_query.csv (columns view,arm,queries,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median; queries and
// kept_triangles are those of the view's last round, the times are medians and minima over the --repeats rounds, after
// --warmup) and PREFIX_kept_NAME.bin per arm (uint8, views x groups, row-major, 1 = kept on that view), for the hole report.
// The times are per pass, not per draw. Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power
// without --allow-battery.
//
// --no-discrete only records the request in the header. The discrete-GPU exports are compiled in (NOSP_X101_DISCRETE_EXPORTS,
// set by CMake), and the driver reads them when the exe starts, so this binary cannot drop them at run time. The renderer
// line of the header is the record of which GPU drew.

#include "x79_contract.hpp"

#include "x101_gl_timer.hpp"
#include "x101_tree.hpp"
#include "x101_walk.hpp"

#include "PowerStatus.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/StructureExporters.hpp"

#include "raylib.h"
#include "rlgl.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <fstream>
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

// Hybrid-graphics hints. NvOptimusEnablement and AmdPowerXpressRequestHighPerformance are read by the NVIDIA and AMD
// drivers when the exe starts (the same exports as NeuralIndexDemo's NOSP_PREFER_DISCRETE_GPU build). They are compiled in
// only when CMake sets NOSP_X101_DISCRETE_EXPORTS to 1, which is the default.
#if !defined(NOSP_X101_DISCRETE_EXPORTS)
#define NOSP_X101_DISCRETE_EXPORTS 0
#endif
#if NOSP_X101_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

using nosp::x101::NodeTree;
using nosp::x101::NodeAction;
using nosp::x101::WalkBuffers;

constexpr const char* kTag = "[x101_query_skip]";
constexpr std::uint32_t kMaxSide = 8192;
/// A node box grows by this share of its diagonal on every side, so a flat box still rasterises (a zero-volume box never
/// passes the depth test, which would read as hidden).
constexpr float kBoxPadRel = 1.0e-4f;

// ---- arguments -----------------------------------------------------------------------------------------

struct ArmArg {
    enum class Kind { AllQuery, Learned };
    std::string name;
    Kind kind = Kind::AllQuery;
    std::string probsName;          ///< Learned: the --probs name
    std::size_t probsIndex = 0;     ///< Learned: resolved against the --probs list in Run
    float tauLo = 0.0f;             ///< Learned: nodes below are dropped unqueried
    float tauHi = 0.0f;             ///< Learned: nodes above are kept unqueried
};

struct ProbsArg {
    std::string name;
    std::string path;
};

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string meshPath;
    std::uint32_t maxGroup = 0;
    std::string treePath;
    std::string posesPath;
    std::string viewRowsPath;
    std::string outPrefix;
    std::uint32_t width = 1024;
    std::uint32_t height = 1024;
    float fovy = 0.0f;
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t orderSeed = 0;
    std::vector<std::string> probsSpecs;
    std::vector<std::string> armSpecs;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x101_query_skip --self-check\n"
                 "       nosp_x101_query_skip [--mesh OBJ] --max-group N --tree FILE --poses CSV --view-rows FILE\n"
                 "                        --out PREFIX [--width W] [--height H] --fovy F --warmup W --repeats R\n"
                 "                        --order-seed S [--probs NAME=PATH]...\n"
                 "                        --arm NAME=allquery | --arm NAME=learned:PROBSNAME:TAULO:TAUHI  (one or more)\n"
                 "                        [--no-discrete] [--allow-battery]\n"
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

std::vector<std::string> Split(const std::string& s, char sep) {
    std::vector<std::string> parts;
    std::size_t start = 0;
    for (;;) {
        const std::size_t at = s.find(sep, start);
        parts.push_back(s.substr(start, at == std::string::npos ? std::string::npos : at - start));
        if (at == std::string::npos) break;
        start = at + 1;
    }
    return parts;
}

std::string Trim(const std::string& s) {
    const std::size_t b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) return {};
    const std::size_t e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
}

bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--mesh") { a.meshPath = v; return true; }
    if (flag == "--tree") { a.treePath = v; return true; }
    if (flag == "--poses") { a.posesPath = v; return true; }
    if (flag == "--view-rows") { a.viewRowsPath = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--probs") { a.probsSpecs.push_back(v); return true; }
    if (flag == "--arm") { a.armSpecs.push_back(v); return true; }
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
    if (flag == "--max-group") a.maxGroup = u;
    else if (flag == "--repeats") a.repeats = u;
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
        "--mesh", "--max-group", "--tree", "--poses", "--view-rows", "--out", "--width", "--height", "--fovy", "--warmup",
        "--repeats", "--order-seed", "--probs", "--arm"};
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
    bool ok = true;
    for (const char* f : {"--max-group", "--tree", "--poses", "--view-rows", "--out", "--fovy", "--warmup", "--repeats",
                          "--order-seed"}) {
        ok = Need(a, f) && ok;
    }
    if (a.armSpecs.empty()) {
        std::fprintf(stderr, "%s at least one --arm is required\n", kTag);
        ok = false;
    }
    return ok;
}

/// NAME is [A-Za-z0-9_.-]+.
bool NameIsValid(const std::string& name) {
    return !name.empty() && std::all_of(name.begin(), name.end(), [](char c) {
        return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' ||
               c == '.';
    });
}

// NAME=allquery | NAME=learned:PROBSNAME:TAULO:TAUHI, with 0 <= TAULO <= TAUHI <= 1 (the thresholds are probabilities).
bool ParseArmArg(const std::string& text, ArmArg& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) {
        err = "--arm needs NAME=allquery or NAME=learned:PROBSNAME:TAULO:TAUHI (NAME: [A-Za-z0-9_.-]+): " + text;
        return false;
    }
    spec = ArmArg{};
    spec.name = text.substr(0, eq);
    const std::vector<std::string> parts = Split(text.substr(eq + 1), ':');
    if (parts.size() == 1 && parts[0] == "allquery") {
        spec.kind = ArmArg::Kind::AllQuery;
        return true;
    }
    if (parts.size() == 4 && parts[0] == "learned") {
        float lo = 0.0f;
        float hi = 0.0f;
        if (!NameIsValid(parts[1])) {
            err = "--arm " + spec.name + ": the probability name must be [A-Za-z0-9_.-]+";
            return false;
        }
        if (!ParseFloat(parts[2], lo) || !ParseFloat(parts[3], hi) || lo < 0.0f || hi > 1.0f || lo > hi) {
            err = "--arm " + spec.name + ": thresholds need 0 <= TAULO <= TAUHI <= 1";
            return false;
        }
        spec.kind = ArmArg::Kind::Learned;
        spec.probsName = parts[1];
        spec.tauLo = lo;
        spec.tauHi = hi;
        return true;
    }
    err = "--arm " + spec.name + ": use NAME=allquery or NAME=learned:PROBSNAME:TAULO:TAUHI";
    return false;
}

// NAME=PATH, the path may hold a drive letter (the name has no colon).
bool ParseProbsSpec(const std::string& text, ProbsArg& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq)) || eq + 1 >= text.size()) {
        err = "--probs needs NAME=PATH (NAME: [A-Za-z0-9_.-]+): " + text;
        return false;
    }
    spec.name = text.substr(0, eq);
    spec.path = text.substr(eq + 1);
    return true;
}

// ---- files ---------------------------------------------------------------------------------------------

bool ReadFileBytes(const std::string& path, std::string& bytes, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    bytes.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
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

/// A raylib mesh of \p triangles non-indexed triangles, arrays allocated and not yet filled. Its arrays belong to the mesh
/// until UnloadMesh (or UploadMesh, which frees the CPU copy of a static mesh).
Mesh AllocMesh(std::size_t triangles) {
    const std::size_t vertices = triangles * 3;
    Mesh m{};
    m.triangleCount = static_cast<int>(triangles);
    m.vertexCount = static_cast<int>(vertices);
    m.vertices = static_cast<float*>(MemAlloc(static_cast<unsigned int>(vertices * 3 * sizeof(float))));
    m.normals = static_cast<float*>(MemAlloc(static_cast<unsigned int>(vertices * 3 * sizeof(float))));
    m.colors = static_cast<unsigned char*>(MemAlloc(static_cast<unsigned int>(vertices * 4)));
    return m;
}

/// Writes triangle \p t: its three corners, the face normal (unit, counter-clockwise front, as idea 79's winding), white.
void SetFace(Mesh& m, std::size_t t, const Vector3 p[3]) noexcept {
    const Vector3 n = Vector3Normalize(Vector3CrossProduct(Vector3Subtract(p[1], p[0]), Vector3Subtract(p[2], p[0])));
    for (std::size_t k = 0; k < 3; ++k) {
        const std::size_t v = 3 * t + k;
        m.vertices[3 * v + 0] = p[k].x;
        m.vertices[3 * v + 1] = p[k].y;
        m.vertices[3 * v + 2] = p[k].z;
        m.normals[3 * v + 0] = n.x;
        m.normals[3 * v + 1] = n.y;
        m.normals[3 * v + 2] = n.z;
        m.colors[4 * v + 0] = 255;
        m.colors[4 * v + 1] = 255;
        m.colors[4 * v + 2] = 255;
        m.colors[4 * v + 3] = 255;
    }
}

/// The triangles \p ids of \p tris as a CPU mesh, ready for UploadMesh.
Mesh BuildTriangleMesh(std::span<const Triangle> tris, std::span<const std::uint32_t> ids) {
    Mesh m = AllocMesh(ids.size());
    for (std::size_t k = 0; k < ids.size(); ++k) {
        const Triangle& tr = tris[ids[k]];
        const Vector3 p[3] = { tr.v0, tr.v1, tr.v2 };
        SetFace(m, k, p);
    }
    return m;
}

/// A unit cube centred on the origin (edges of length 1), outward counter-clockwise faces, 12 triangles.
Mesh BuildUnitBox() {
    constexpr Vector3 c[8] = { { -0.5f, -0.5f, -0.5f }, { 0.5f, -0.5f, -0.5f }, { 0.5f, 0.5f, -0.5f },
                               { -0.5f, 0.5f, -0.5f },  { -0.5f, -0.5f, 0.5f },  { 0.5f, -0.5f, 0.5f },
                               { 0.5f, 0.5f, 0.5f },    { -0.5f, 0.5f, 0.5f } };
    constexpr std::uint8_t kFaces[12][3] = { { 0, 2, 1 }, { 0, 3, 2 }, { 4, 5, 6 }, { 4, 6, 7 }, { 0, 1, 5 }, { 0, 5, 4 },
                                             { 2, 3, 7 }, { 2, 7, 6 }, { 1, 2, 6 }, { 1, 6, 5 }, { 0, 4, 7 }, { 0, 7, 3 } };
    Mesh m = AllocMesh(12);
    for (std::size_t t = 0; t < 12; ++t) {
        const Vector3 p[3] = { c[kFaces[t][0]], c[kFaces[t][1]], c[kFaces[t][2]] };
        SetFace(m, t, p);
    }
    return m;
}

/// The model matrix that maps the unit cube onto \p b, padded by kBoxPadRel. Scale first, then translate, the order
/// raylib's DrawModelEx composes its transforms in.
Matrix BoxTransform(const BoundingBox& b) noexcept {
    const Vector3 extent = Vector3Subtract(b.max, b.min);
    const float pad = kBoxPadRel * (1.0f + Vector3Length(extent));
    const Vector3 centre = Vector3Scale(Vector3Add(b.min, b.max), 0.5f);
    return MatrixMultiply(MatrixScale(extent.x + 2.0f * pad, extent.y + 2.0f * pad, extent.z + 2.0f * pad),
                          MatrixTranslate(centre.x, centre.y, centre.z));
}

// ---- raylib and GL owners (created after the parse, destroyed before CloseWindow) ----------------------

/// Hidden window with a current GL context. Its destructor is the last resource released.
class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x101_query_skip");
    }
    ~RaylibWindow() {
        if (IsWindowReady()) CloseWindow();
    }
    RaylibWindow(const RaylibWindow&) = delete;
    RaylibWindow& operator=(const RaylibWindow&) = delete;
};

/// Offscreen colour target of the passes (strict RAII: UnloadRenderTexture while the window is alive).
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

/// The GPU copy of one mesh (strict RAII: UnloadMesh while the window is alive).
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

// ---- the timed pass ------------------------------------------------------------------------------------

/// One arm: its settings, its uploaded groups, and the kept groups of its previous and last view.
struct ArmRun {
    std::string name;
    bool learned = false;
    std::size_t probsIndex = 0;
    float tauLo = 0.0f;
    float tauHi = 0.0f;
    std::vector<GpuMesh> groupMesh;      ///< one per group, uploaded before the rounds
    std::vector<std::uint32_t> prevList; ///< the groups kept on the previous view (the depth pre-pass); all on the first
    std::vector<std::uint32_t> lastList; ///< the groups kept by the last round of this view
    std::vector<std::uint8_t> keptBin;   ///< views x groups, 1 = kept on that view (PREFIX_kept_NAME.bin)
    std::uint32_t lastQueries = 0;
    std::uint64_t lastKeptTris = 0;

    ArmRun(std::string armName, std::size_t groups, std::size_t views)
        : name(std::move(armName)), groupMesh(groups), keptBin(groups * views, 0) {
        prevList.resize(groups);
        std::iota(prevList.begin(), prevList.end(), std::uint32_t{ 0 });
        prevList.reserve(groups);
        lastList.reserve(groups);
    }
};

/// The state every pass shares: the tree, its node boxes, the box mesh, the occlusion queries and the walk buffers.
struct Scene {
    const NodeTree* tree = nullptr;
    std::vector<BoundingBox> nodeBox; ///< per node: the bounds of every triangle under it
    GpuMesh cube;
    nosp::x101::OcclusionQueries occlusion;
    WalkBuffers walk;
};

struct PassResult {
    std::uint64_t cpuNs = 0;   ///< steady_clock around the timed work (CPU submission and the walk's reads)
    std::uint32_t queries = 0; ///< nodes tested by the walk
};

/// One timed pass of \p arm on \p camera, into the offscreen target. The clear is before the timer; the timer brackets the
/// pre-pass, the walk and the kept draws, and the batch is flushed before it ends.
PassResult RunPass(RenderTexture2D target, const Camera3D& camera, const Material& material, ArmRun& arm,
                   std::span<const float> keepProb, Scene& scene, nosp::x101::GpuDrawTimer& timer, std::size_t slot) {
    BeginTextureMode(target);
    ClearBackground(BLACK);
    BeginMode3D(camera);
    rlDrawRenderBatchActive();
    const auto c0 = std::chrono::steady_clock::now();
    timer.Begin(slot);

    // 1. Depth pre-pass: the groups kept on the previous view, colour writes off, depth writes on.
    rlColorMask(false, false, false, false);
    for (const std::uint32_t g : arm.prevList) {
        if (arm.groupMesh[g].Loaded()) DrawMesh(arm.groupMesh[g].Get(), material, MatrixIdentity());
    }
    rlDrawRenderBatchActive();
    rlColorMask(true, true, true, true);

    // 2. The walk. A tested level draws one node box per query, then reads the level back. The box draws are not
    //    written to colour or depth, and back-face culling is off, so a box is visible from inside as well.
    const auto levelQuery = [&scene, &material](std::span<const std::int32_t> nodes, std::span<std::uint8_t> visible) {
        rlDrawRenderBatchActive();
        rlColorMask(false, false, false, false);
        rlDisableDepthMask();
        rlDisableBackfaceCulling();
        for (std::size_t i = 0; i < nodes.size(); ++i) {
            scene.occlusion.Begin(i);
            DrawMesh(scene.cube.Get(), material, BoxTransform(scene.nodeBox[static_cast<std::size_t>(nodes[i])]));
            rlDrawRenderBatchActive();
            scene.occlusion.End();
        }
        for (std::size_t i = 0; i < nodes.size(); ++i) visible[i] = scene.occlusion.AnySamplesPassed(i) ? 1 : 0;
        rlEnableBackfaceCulling();
        rlEnableDepthMask();
        rlColorMask(true, true, true, true);
    };
    const std::uint32_t queries =
        nosp::x101::WalkTree(*scene.tree, keepProb, arm.learned, arm.tauLo, arm.tauHi, scene.walk, levelQuery);

    // 3. The kept groups, drawn as ordinary geometry.
    for (const std::uint32_t g : scene.walk.keptList) {
        if (arm.groupMesh[g].Loaded()) DrawMesh(arm.groupMesh[g].Get(), material, MatrixIdentity());
    }
    rlDrawRenderBatchActive();
    timer.End();
    const auto c1 = std::chrono::steady_clock::now();
    EndMode3D();
    EndTextureMode();

    PassResult result;
    result.cpuNs = static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(c1 - c0).count());
    result.queries = queries;
    return result;
}

/// Median and minimum of the timed samples, in nanoseconds. Allocates, so it runs outside the timed rounds.
void Summarise(const std::vector<std::uint64_t>& samples, double& median, double& minimum) {
    median = 0.0;
    minimum = 0.0;
    if (samples.empty()) return;
    std::vector<std::uint64_t> sorted = samples;
    std::sort(sorted.begin(), sorted.end());
    const std::size_t n = sorted.size();
    median = (n % 2 == 1) ? static_cast<double>(sorted[n / 2])
                          : (static_cast<double>(sorted[n / 2 - 1]) + static_cast<double>(sorted[n / 2])) / 2.0;
    minimum = static_cast<double>(sorted.front());
}

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates).
void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// The triangles of the kept groups, from the group sizes of idea 79's groups.
std::uint64_t KeptTriangles(const Groups& groups, const std::vector<std::uint32_t>& kept) {
    std::uint64_t total = 0;
    for (const std::uint32_t g : kept) total += groups.desc[g].triangles;
    return total;
}

struct QueryRow {
    std::uint32_t view = 0;
    std::string arm;
    std::uint32_t queries = 0;
    std::uint64_t keptTris = 0;
    double gpuMedian = 0.0; ///< ns per pass
    double gpuMin = 0.0;    ///< ns per pass
    double cpuMedian = 0.0; ///< ns per pass, steady_clock
};

// ---- the run -------------------------------------------------------------------------------------------

int Run(const Args& a, std::span<const Triangle> tris) {
    const std::size_t triCount = tris.size();
    const Topology topo = AnalyseTopology(tris);
    const Groups groups = BuildGroups(tris, topo, a.maxGroup);
    const std::size_t groupCount = groups.desc.size();

    // Per group: its triangles, and the bounds of them (a node box is the union of its groups' boxes).
    std::vector<std::vector<std::uint32_t>> groupTris(groupCount);
    std::vector<BoundingBox> triBox;
    nosp::spatial::ComputeTriangleBounds(tris, triBox);
    std::vector<BoundingBox> groupBox(groupCount);
    std::vector<std::uint8_t> boxed(groupCount, 0);
    for (std::size_t t = 0; t < triCount; ++t) {
        const std::uint32_t g = groups.groupOf[t];
        groupTris[g].push_back(static_cast<std::uint32_t>(t));
        if (boxed[g] == 0) {
            groupBox[g] = triBox[t];
            boxed[g] = 1;
        } else {
            groupBox[g] = nosp::x101::UnionBox(groupBox[g], triBox[t]);
        }
    }

    std::string err;
    std::string treeBytes;
    if (!ReadFileBytes(a.treePath, treeBytes, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    NodeTree tree;
    if (!nosp::x101::ParseTreeBytes(treeBytes, tree, err) || !nosp::x101::ValidateTreeGroups(tree, groupCount, err)) {
        std::fprintf(stderr, "%s tree %s: %s\n", kTag, a.treePath.c_str(), err.c_str());
        return 2;
    }
    const std::size_t nodeCount = tree.Nodes();
    std::vector<BoundingBox> nodeBox;
    nosp::x101::ComputeNodeBoxes(tree, groupBox, nodeBox);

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

    // Probability files: one (views, nodes) float32 table per name, row k for the k-th row of --view-rows.
    std::vector<ProbsArg> probsSpecs;
    std::vector<std::vector<float>> probs;
    for (const std::string& text : a.probsSpecs) {
        ProbsArg spec;
        if (!ParseProbsSpec(text, spec, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        for (const ProbsArg& other : probsSpecs) {
            if (other.name == spec.name) {
                std::fprintf(stderr, "%s duplicate probs name %s\n", kTag, spec.name.c_str());
                return 2;
            }
        }
        std::string bytes;
        std::vector<float> values;
        if (!ReadFileBytes(spec.path, bytes, err) ||
            !nosp::x101::ParseProbsBytes(bytes, rows.size(), nodeCount, values, err)) {
            std::fprintf(stderr, "%s probs %s: %s\n", kTag, spec.name.c_str(), err.c_str());
            return 2;
        }
        probsSpecs.push_back(spec);
        probs.push_back(std::move(values));
    }

    // Arms: parsed and resolved here; the GPU-owning ArmRun objects are made after the window.
    std::vector<ArmArg> armSpecs;
    for (const std::string& text : a.armSpecs) {
        ArmArg spec;
        if (!ParseArmArg(text, spec, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        for (const ArmArg& other : armSpecs) {
            if (other.name == spec.name) {
                std::fprintf(stderr, "%s duplicate arm name %s\n", kTag, spec.name.c_str());
                return 2;
            }
        }
        if (spec.kind == ArmArg::Kind::Learned) {
            const auto found = std::find_if(probsSpecs.begin(), probsSpecs.end(),
                                            [&spec](const ProbsArg& p) { return p.name == spec.probsName; });
            if (found == probsSpecs.end()) {
                std::fprintf(stderr, "%s --arm %s names probs %s, which has no --probs NAME=PATH\n", kTag,
                             spec.name.c_str(), spec.probsName.c_str());
                return 2;
            }
            spec.probsIndex = static_cast<std::size_t>(found - probsSpecs.begin());
        }
        armSpecs.push_back(spec);
    }
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu nodes, %zu views, %zu arms\n", kTag, triCount, groupCount,
                 nodeCount, rows.size(), armSpecs.size());

    // Power: a laptop on battery throttles about 3x, so the timing refuses to run unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }
    if (a.noDiscrete && kDiscreteExportsCompiled != 0) {
        std::fprintf(stderr, "%s note: --no-discrete only records the request; this exe still exports the discrete-GPU "
                             "hints (build with NOSP_X101_DISCRETE_EXPORTS=OFF for a binary without them)\n", kTag);
    }

    // The window, then everything that owns a GPU object (declared after it, so destroyed before CloseWindow).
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
    nosp::x101::GpuDrawTimer timer;
    if (!timer.Init(armSpecs.size(), err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::string renderer = nosp::x101::GlString(nosp::x101::kGlRenderer);
    const std::string vendor = nosp::x101::GlString(nosp::x101::kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    Scene scene;
    scene.tree = &tree;
    scene.nodeBox = std::move(nodeBox);
    scene.walk.Reserve(nodeCount, groupCount);
    if (!scene.occlusion.Init(nodeCount, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    Mesh box = BuildUnitBox();
    UploadMesh(&box, false);
    scene.cube.Set(box);

    const Material material = LoadMaterialDefault(); // raylib's default shader: owned by raylib, not unloaded here

    std::vector<ArmRun> arms;
    arms.reserve(armSpecs.size());
    for (const ArmArg& spec : armSpecs) {
        arms.emplace_back(spec.name, groupCount, rows.size());
        ArmRun& arm = arms.back();
        arm.learned = spec.kind == ArmArg::Kind::Learned;
        arm.probsIndex = spec.probsIndex;
        arm.tauLo = spec.tauLo;
        arm.tauHi = spec.tauHi;
        // Every arm uploads its own copy of every group (the A/A pair is two uploads, not one buffer read twice).
        for (std::size_t g = 0; g < groupCount; ++g) {
            if (groupTris[g].empty()) continue;
            Mesh m = BuildTriangleMesh(tris, groupTris[g]);
            UploadMesh(&m, false);
            arm.groupMesh[g].Set(m);
        }
    }

    std::mt19937 orderRng(a.orderSeed);
    std::size_t lastUnit = std::numeric_limits<std::size_t>::max(); // the arm timed last, across rounds and views
    std::uint64_t adjacent = 0;                                      // arms timed twice in a row (kept at 0)
    std::vector<QueryRow> queryRows;
    queryRows.reserve(rows.size() * arms.size());
    std::vector<std::size_t> keys(arms.size());
    std::iota(keys.begin(), keys.end(), std::size_t{ 0 });
    const std::uint32_t rounds = a.warmup + a.repeats;
    const auto clock0 = std::chrono::steady_clock::now();

    for (std::size_t r = 0; r < rows.size(); ++r) {
        const std::uint32_t row = rows[r];
        const Camera3D& camera = poses[row].camera;
        std::vector<std::vector<std::uint64_t>> samples(arms.size());
        std::vector<std::vector<std::uint64_t>> cpuSamples(arms.size());
        for (std::size_t i = 0; i < arms.size(); ++i) {
            samples[i].reserve(a.repeats);
            cpuSamples[i].reserve(a.repeats);
        }
        std::vector<std::uint64_t> cpuRound(arms.size(), 0);

        for (std::uint32_t rd = 0; rd < rounds; ++rd) {
            std::vector<std::size_t> order(arms.size());
            // Idea 80's rule: the first arm of a round never repeats the last of the previous round, across views too
            // (main session; a plain shuffle let one arm be timed twice in a row).
            ShuffleIndices(orderRng, order);
            for (int tries = 0; arms.size() > 1 && order[0] == lastUnit && tries < 1000; ++tries) {
                ShuffleIndices(orderRng, order);
            }
            if (order[0] == lastUnit) ++adjacent;
            lastUnit = order.back();
            for (std::size_t k = 0; k < order.size(); ++k) {
                const std::size_t u = order[k];
                ArmRun& arm = arms[u];
                std::span<const float> keepProb;
                if (arm.learned) {
                    keepProb = std::span<const float>(probs[arm.probsIndex]).subspan(r * nodeCount, nodeCount);
                }
                const PassResult res = RunPass(target.Get(), camera, material, arm, keepProb, scene, timer, k);
                cpuRound[u] = res.cpuNs;
                arm.lastQueries = res.queries;
                arm.lastList.assign(scene.walk.keptList.begin(), scene.walk.keptList.end());
                arm.lastKeptTris = KeptTriangles(groups, arm.lastList);
            }
            nosp::x101::GlFinish();
            if (rd >= a.warmup) {
                for (std::size_t k = 0; k < order.size(); ++k) samples[order[k]].push_back(timer.Elapsed(k));
                for (std::size_t u = 0; u < arms.size(); ++u) cpuSamples[u].push_back(cpuRound[u]);
            }
        }

        // Report this view, then keep its kept groups for the next view's pre-pass and for the kept file.
        for (std::size_t i = 0; i < arms.size(); ++i) {
            ArmRun& arm = arms[i];
            QueryRow q;
            q.view = row;
            q.arm = arm.name;
            q.queries = arm.lastQueries;
            q.keptTris = arm.lastKeptTris;
            double cpuMin = 0.0;
            Summarise(samples[i], q.gpuMedian, q.gpuMin);
            Summarise(cpuSamples[i], q.cpuMedian, cpuMin);
            queryRows.push_back(q);
            for (const std::uint32_t g : arm.lastList) arm.keptBin[r * groupCount + g] = 1;
            arm.prevList.assign(arm.lastList.begin(), arm.lastList.end());
        }
    }

    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string csv = "# nosp_x101_query_skip v1\n";
    char buf[512];
    csv += "# renderer=" + renderer + "\n# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# discrete_requested=%d discrete_exports_compiled=%d\n", a.noDiscrete ? 0 : 1,
                  kDiscreteExportsCompiled);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# adjacent_same_mesh=%llu\n", a.orderSeed,
                  static_cast<unsigned long long>(adjacent));
    csv += buf;
    std::snprintf(buf, sizeof buf, "# warmup=%u repeats=%u\n", a.warmup, a.repeats);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# width=%u height=%u fovy=%.9g\n", a.width, a.height, static_cast<double>(a.fovy));
    csv += buf;
    std::snprintf(buf, sizeof buf, "# triangles=%zu groups=%zu nodes=%zu views=%zu arms=%zu seconds=%.3f\n", triCount,
                  groupCount, nodeCount, rows.size(), arms.size(), seconds);
    csv += buf;
    csv += "view,arm,queries,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median\n";
    for (const QueryRow& q : queryRows) {
        std::snprintf(buf, sizeof buf, "%u,%s,%u,%llu,%.3f,%.3f,%.3f\n", q.view, q.arm.c_str(), q.queries,
                      static_cast<unsigned long long>(q.keptTris), q.gpuMedian, q.gpuMin, q.cpuMedian);
        csv += buf;
    }

    if (!WriteText(a.outPrefix + "_query.csv", csv)) return 1;
    for (const ArmRun& arm : arms) {
        if (!WriteRaw(a.outPrefix + "_kept_" + arm.name + ".bin", arm.keptBin.data(), arm.keptBin.size())) return 1;
    }
    std::fprintf(stderr, "%s done: %zu views, %zu query rows, renderer %s\n", kTag, rows.size(), queryRows.size(),
                 renderer.c_str());
    return 0;
}

// ---- self-check (no window, no GL) ---------------------------------------------------------------------

void AppendI32(std::string& s, std::int32_t v) {
    char b[4];
    std::memcpy(b, &v, 4);
    s.append(b, 4);
}

void AppendF32(std::string& s, float v) {
    char b[4];
    std::memcpy(b, &v, 4);
    s.append(b, 4);
}

/// The tree file bytes of \p t, every box (0,0,0)-(1,1,1).
std::string TreeBytes(const NodeTree& t) {
    std::string s;
    AppendI32(s, static_cast<std::int32_t>(t.Nodes()));
    for (const std::int32_t v : t.left) AppendI32(s, v);
    for (const std::int32_t v : t.right) AppendI32(s, v);
    for (const std::int32_t v : t.group) AppendI32(s, v);
    for (std::size_t k = 0; k < 2 * t.Nodes(); ++k) {
        for (int c = 0; c < 3; ++c) AppendF32(s, k < t.Nodes() ? 0.0f : 1.0f);
    }
    return s;
}

/// Seven nodes, breadth-first: root 0 with children 1 and 2; node 1 has leaves 3 and 4 (groups 0, 1); node 2 has leaves 5
/// and 6 (groups 2, 3).
NodeTree SmallTree() {
    NodeTree t;
    t.left = { 1, 3, 5, -1, -1, -1, -1 };
    t.right = { 2, 4, 6, -1, -1, -1, -1 };
    t.group = { -1, -1, -1, 0, 1, 2, 3 };
    return t;
}

/// True when some group under \p node is visible in \p vis (the visibility a node has in idea 100's labels).
bool AnyUnder(const NodeTree& t, std::size_t node, const std::array<bool, 4>& vis) {
    if (t.IsLeaf(node)) return vis[static_cast<std::size_t>(t.group[node])];
    return AnyUnder(t, static_cast<std::size_t>(t.left[node]), vis) || AnyUnder(t, static_cast<std::size_t>(t.right[node]), vis);
}

struct WalkOutcome {
    std::vector<std::uint32_t> kept; ///< sorted
    std::uint32_t tested = 0;
};

/// Runs the walk with the software oracle: a node is visible when AnyUnder says so.
WalkOutcome RunOracleWalk(const NodeTree& t, std::span<const float> probs, bool learned, float lo, float hi,
                          const std::array<bool, 4>& vis, WalkBuffers& buf) {
    WalkOutcome o;
    o.tested = nosp::x101::WalkTree(t, probs, learned, lo, hi, buf,
                                    [&t, &vis](std::span<const std::int32_t> nodes, std::span<std::uint8_t> visible) {
                                        for (std::size_t i = 0; i < nodes.size(); ++i) {
                                            visible[i] = AnyUnder(t, static_cast<std::size_t>(nodes[i]), vis) ? 1 : 0;
                                        }
                                    });
    o.kept.assign(buf.keptList.begin(), buf.keptList.end());
    std::sort(o.kept.begin(), o.kept.end());
    return o;
}

int RunToolSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };

    // Number parsers.
    std::uint32_t u = 0;
    float f = 0.0f;
    expect(ParseU32("12", u) && u == 12, "ParseU32 reads 12");
    expect(!ParseU32("-1", u) && !ParseU32("", u) && !ParseU32("1x", u), "ParseU32 rejects a sign, empty and trailing text");
    expect(ParseFloat("0.25", f) && f == 0.25f, "ParseFloat reads 0.25");
    expect(!ParseFloat("nan", f) && !ParseFloat("inf", f), "ParseFloat rejects non-finite text");

    // The arm parser: accepted forms, and the rejected ones.
    ArmArg spec;
    std::string err;
    expect(ParseArmArg("a=allquery", spec, err) && spec.name == "a" && spec.kind == ArmArg::Kind::AllQuery,
           "NAME=allquery is parsed");
    expect(ParseArmArg("b=learned:seed1337:0.1:0.9", spec, err) && spec.name == "b" && spec.kind == ArmArg::Kind::Learned &&
               spec.probsName == "seed1337" && spec.tauLo == 0.1f && spec.tauHi == 0.9f,
           "NAME=learned:PROBSNAME:TAULO:TAUHI is parsed");
    expect(ParseArmArg("c=learned:x:0.5:0.5", spec, err) && spec.tauLo == spec.tauHi, "equal thresholds are accepted");
    expect(!ParseArmArg("=allquery", spec, err), "an empty arm name is rejected");
    expect(!ParseArmArg("bad name=allquery", spec, err), "an arm name with a space is rejected");
    expect(!ParseArmArg("noequals", spec, err), "a missing = is rejected");
    expect(!ParseArmArg("d=other", spec, err), "an unknown kind is rejected");
    expect(!ParseArmArg("e=allquery:extra", spec, err), "allquery takes no arguments");
    expect(!ParseArmArg("f=learned:x:0.1", spec, err), "learned needs both thresholds");
    expect(!ParseArmArg("g=learned:x:0.9:0.1", spec, err), "tau_lo above tau_hi is rejected");
    expect(!ParseArmArg("h=learned::0.1:0.2", spec, err), "learned needs a probs name");
    expect(!ParseArmArg("i=learned:x:-0.1:0.2", spec, err), "a negative threshold is rejected");
    expect(!ParseArmArg("j=learned:x:0.2:1.5", spec, err), "a threshold above 1 is rejected");

    // The probs parser keeps a drive-letter path.
    ProbsArg probs;
    expect(ParseProbsSpec("s1=C:/tmp/p.bin", probs, err) && probs.name == "s1" && probs.path == "C:/tmp/p.bin",
           "NAME=PATH keeps a drive-letter path");
    expect(!ParseProbsSpec("=x", probs, err) && !ParseProbsSpec("bad name=x", probs, err) && !ParseProbsSpec("s2=", probs, err),
           "an empty name, a bad name and an empty path are rejected");

    // Classification: strict thresholds, NaN tested, allquery always tested.
    expect(nosp::x101::Classify(false, 0.99f, 0.1f, 0.9f) == NodeAction::Query, "allquery tests every node");
    expect(nosp::x101::Classify(true, 0.95f, 0.1f, 0.9f) == NodeAction::Keep, "a probability above tau_hi is kept");
    expect(nosp::x101::Classify(true, 0.05f, 0.1f, 0.9f) == NodeAction::Drop, "a probability below tau_lo is dropped");
    expect(nosp::x101::Classify(true, 0.5f, 0.1f, 0.9f) == NodeAction::Query, "a probability between is tested");
    expect(nosp::x101::Classify(true, 0.9f, 0.1f, 0.9f) == NodeAction::Query, "a probability equal to tau_hi is tested");
    expect(nosp::x101::Classify(true, 0.1f, 0.1f, 0.9f) == NodeAction::Query, "a probability equal to tau_lo is tested");
    expect(nosp::x101::Classify(true, std::numeric_limits<float>::quiet_NaN(), 0.1f, 0.9f) == NodeAction::Query,
           "a NaN probability is tested");

    // The tree file: a good file, then the rejected shapes.
    const NodeTree good = SmallTree();
    NodeTree parsed;
    expect(nosp::x101::ParseTreeBytes(TreeBytes(good), parsed, err) && parsed.Nodes() == 7, "a 7-node tree file is parsed");
    expect(nosp::x101::ValidateTreeGroups(parsed, 4, err), "the groups 0..3 each have one leaf");
    expect(!nosp::x101::ValidateTreeGroups(parsed, 3, err), "a leaf naming group 3 of 3 groups is rejected");
    expect(!nosp::x101::ValidateTreeGroups(parsed, 5, err), "a group without a leaf is rejected");
    std::string bytes = TreeBytes(good);
    expect(!nosp::x101::ParseTreeBytes(bytes.substr(0, bytes.size() - 1), parsed, err), "a short tree file is rejected");
    NodeTree bad = good;
    bad.left[0] = 0; // a child that is not after its parent
    expect(!nosp::x101::ParseTreeBytes(TreeBytes(bad), parsed, err), "a child id not after its parent is rejected");
    bad = good;
    bad.group[3] = -1; // a leaf without a group
    expect(!nosp::x101::ParseTreeBytes(TreeBytes(bad), parsed, err), "a leaf without a group is rejected");
    bad = good;
    bad.right[2] = 4; // node 4 with two parents
    expect(!nosp::x101::ParseTreeBytes(TreeBytes(bad), parsed, err), "a node with two parents is rejected");

    // The probability file: 2 views x 3 nodes.
    std::string pbytes;
    for (int i = 0; i < 6; ++i) AppendF32(pbytes, 0.25f * static_cast<float>(i));
    std::vector<float> values;
    expect(nosp::x101::ParseProbsBytes(pbytes, 2, 3, values, err) && values.size() == 6 && values[5] == 1.25f,
           "a 2 x 3 probability file is read row-major");
    expect(!nosp::x101::ParseProbsBytes(pbytes.substr(0, 20), 2, 3, values, err), "a short probability file is rejected");
    std::string nanBytes = pbytes;
    std::string nanWord;
    AppendF32(nanWord, std::numeric_limits<float>::quiet_NaN());
    nanBytes.replace(8, 4, nanWord);
    expect(!nosp::x101::ParseProbsBytes(nanBytes, 2, 3, values, err), "a NaN probability is rejected");

    // Node boxes: group g is the box (g, g, g) to (g + 1, g + 1, g + 1); node 1 unions groups 0 and 1.
    std::vector<BoundingBox> groupBox(4);
    for (std::size_t g = 0; g < 4; ++g) {
        const auto v = static_cast<float>(g);
        groupBox[g].min = Vector3{ v, v, v };
        groupBox[g].max = Vector3{ v + 1.0f, v + 1.0f, v + 1.0f };
    }
    std::vector<BoundingBox> nodeBoxes;
    nosp::x101::ComputeNodeBoxes(good, groupBox, nodeBoxes);
    expect(nodeBoxes.size() == 7 && nodeBoxes[0].min.x == 0.0f && nodeBoxes[0].max.x == 4.0f,
           "the root box covers every group");
    expect(nodeBoxes[1].min.x == 0.0f && nodeBoxes[1].max.x == 2.0f, "node 1 covers groups 0 and 1");
    expect(nodeBoxes[2].min.x == 2.0f && nodeBoxes[2].max.x == 4.0f, "node 2 covers groups 2 and 3");

    // The walk, with the oracle. Visible groups {1, 2}: the visible leaves are 1 and 2.
    WalkBuffers buf;
    buf.Reserve(7, 4);
    const std::array<bool, 4> v12{ false, true, true, false };
    const std::array<bool, 4> v2{ false, false, true, false };
    const std::array<bool, 4> none{ false, false, false, false };
    const std::vector<float> flat(7, 0.5f);
    const std::span<const float> flatSpan(flat);

    WalkOutcome o = RunOracleWalk(good, {}, false, 0.0f, 0.0f, v12, buf);
    expect(o.kept == std::vector<std::uint32_t>({ 1, 2 }) && o.tested == 7, "allquery keeps the visible groups, 7 tests");
    const WalkOutcome again = RunOracleWalk(good, {}, false, 0.0f, 0.0f, v12, buf);
    expect(again.kept == o.kept && again.tested == o.tested, "the walk is repeatable on the same buffers");
    o = RunOracleWalk(good, {}, false, 0.0f, 0.0f, none, buf);
    expect(o.kept.empty() && o.tested == 1, "allquery with nothing visible tests only the root");

    o = RunOracleWalk(good, flatSpan, true, 0.1f, 0.9f, v12, buf);
    expect(o.kept == std::vector<std::uint32_t>({ 1, 2 }) && o.tested == 7,
           "learned with every probability between the thresholds matches allquery");

    const std::vector<float> keepLeft{ 0.5f, 0.95f, 0.05f, 0.5f, 0.5f, 0.5f, 0.5f };
    o = RunOracleWalk(good, std::span<const float>(keepLeft), true, 0.1f, 0.9f, v2, buf);
    expect(o.kept == std::vector<std::uint32_t>({ 0, 1 }) && o.tested == 1,
           "a kept node keeps its subtree unqueried, a dropped node is not tested");

    const std::vector<float> allLow(7, 0.0f);
    o = RunOracleWalk(good, std::span<const float>(allLow), true, 0.1f, 0.9f, v12, buf);
    expect(o.kept.empty() && o.tested == 0, "a dropped root tests nothing and keeps nothing");

    const std::vector<float> nanNode{ 0.5f, std::numeric_limits<float>::quiet_NaN(), 0.05f, 0.95f, 0.95f, 0.5f, 0.5f };
    const std::array<bool, 4> v1{ false, true, false, false };
    o = RunOracleWalk(good, std::span<const float>(nanNode), true, 0.1f, 0.9f, v1, buf);
    expect(o.kept == std::vector<std::uint32_t>({ 0, 1 }) && o.tested == 2,
           "a NaN node is tested, and the kept leaves below it are not");

    // Summaries.
    double median = 0.0;
    double minimum = 0.0;
    Summarise({ 3, 1, 2 }, median, minimum);
    expect(median == 2.0 && minimum == 1.0, "the median and minimum of 3 samples");
    Summarise({ 4, 1, 2, 3 }, median, minimum);
    expect(median == 2.5 && minimum == 1.0, "the median of an even count is the mean of the middle two");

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
        return Run(args, std::span<const Triangle>{ mesh.mesh.triangles });
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
