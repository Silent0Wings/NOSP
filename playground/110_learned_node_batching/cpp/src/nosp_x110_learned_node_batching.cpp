// nosp_x110_learned_node_batching - idea 110 (REDESIGNED 2026-11-13): the frame cost of the visible groups drawn in batches,
// one draw call per batch, for each arm of a view. Plan: .ignore/implementation/plan_learned_node_batching.md, sections 3.3,
// 3.4 and 5. Geometry (triangle groups, topology) is idea 79's sources, compiled by path; the GL timer is idea 97's, by path.
//
//   nosp_x110_learned_node_batching --self-check
//   nosp_x110_learned_node_batching [--mesh OBJ] --max-group N --poses CSV --view-rows FILE --out PREFIX
//       --width 1024 --height 1024 --fovy F --warmup W --repeats R --draws D --order-seed S --views V --groups G
//       --arm NAME=batches:PATH ... [--allow-battery]
//   The flags --target, --shell-distances, --directions and --margin are accepted (the common argument form of idea 92)
//   and not used: no bucket is built here.
//
// For each view and arm, the flow's draw lists give the draws of the view: each draw is a tree node (or leaf) and a material,
// and it draws every group under that node with that material, hidden ones too. The triangles of a view's draws are uploaded
// in draw order as one non-indexed mesh; each draw is one rlDrawVertexArray call on its range. A timed unit is one arm's whole
// set of draw calls, repeated --draws times inside ONE GL_TIME_ELAPSED query, so a pass is the query time over --draws.
// The CPU time to submit the same calls is measured on the same span (steady_clock), and both are reported per pass.
// The view column is the pose row (the flow's cap_far_rows), as idea 100 writes it.
//
// Writes PREFIX_draw.csv with columns view,arm,kept_triangles,draw_calls,median_ns,min_ns,cpu_ns_median (median_ns and min_ns
// are the GPU time of one pass; cpu_ns_median the CPU submission time of one pass). Exit codes: 0 ok, 1 write failure,
// 2 usage or input error, 3 not on AC power without --allow-battery.
//
// Order: idea 80's rule (no arm twice in a row, also across rounds), one std::mt19937 stream seeded by --order-seed.
// Uploads: every arm of a view is uploaded again, untimed, in a shuffled order, so no arm keeps a buffer placement across views.

#include "x79_contract.hpp"

#include "x110_batches.hpp"

#include "x97_gl_timer.hpp"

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
#include <map>
#include <numeric>
#include <random>
#include <span>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

using namespace nosp::x79;

// Hybrid-graphics hints, read by the NVIDIA and AMD drivers when the exe starts. Compiled in when CMake sets
// NOSP_X110_DISCRETE_EXPORTS to 1 (the default).
#if !defined(NOSP_X110_DISCRETE_EXPORTS)
#define NOSP_X110_DISCRETE_EXPORTS 0
#endif
#if NOSP_X110_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

using nosp::x110::Draw;
using nosp::x110::DrawLists;

constexpr const char* kTag = "[x110_learned_node_batching]";
constexpr int kNoUnit = -3;            // no draw was timed before this round
constexpr int kMaxOrderDraws = 10000;
constexpr std::uint32_t kMaxSide = 8192;
constexpr std::uint32_t kMinDraws = 64;  // plan 3.4: at least 64 draws per timer query

struct ArmArg {
    std::string name;
    std::string batchPath;
};

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::map<std::string, std::string> values;  ///< every value flag, as given
    std::vector<ArmArg> arms;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x110_learned_node_batching --self-check\n"
                 "       nosp_x110_learned_node_batching [--mesh OBJ] --max-group N --poses CSV --view-rows FILE --out PREFIX\n"
                 "                        [--width W] [--height H] --fovy F --warmup W --repeats R --draws D (>= 64)\n"
                 "                        --order-seed S --views V --groups G --arm NAME=batches:PATH ... [--allow-battery]\n"
                 "exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery\n");
}

bool ParseU32(const std::string& s, std::uint32_t& out) {
    if (s.empty() || s[0] == '-' || s[0] == '+') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    static const char* const kValueFlags[] = {
        "--mesh", "--target", "--shell-distances", "--directions", "--max-group", "--margin", "--poses", "--view-rows",
        "--out", "--width", "--height", "--fovy", "--warmup", "--repeats", "--draws", "--order-seed", "--views", "--groups",
        "--arm"};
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
        if (arg == "--arm") {
            const std::size_t eq = v.find('=');
            const std::string kind = "batches:";
            if (eq == std::string::npos || v.compare(eq + 1, kind.size(), kind) != 0) {
                std::fprintf(stderr, "%s --arm needs NAME=batches:PATH, got %s\n", kTag, v.c_str());
                return false;
            }
            a.arms.push_back(ArmArg{v.substr(0, eq), v.substr(eq + 1 + kind.size())});
            continue;
        }
        if (arg == "--views" || arg == "--groups" || arg == "--directions" || arg == "--max-group" || arg == "--repeats" ||
            arg == "--width" || arg == "--height" || arg == "--draws") {
            std::uint32_t u = 0;
            if (!ParseU32(v, u) || u == 0 || (arg.find("width") != std::string::npos && u > kMaxSide) ||
                (arg.find("height") != std::string::npos && u > kMaxSide)) {
                std::fprintf(stderr, "%s %s needs a positive integer\n", kTag, arg.c_str());
                return false;
            }
        }
        a.values[arg] = v;
    }
    return true;
}

std::uint32_t U32(const Args& a, const char* flag) {
    std::uint32_t out = 0;
    ParseU32(a.values.at(flag), out);
    return out;
}

// Self-check: two views. View 0: draws {0,1} and {2}; view 1: one draw {0,2,3}. Malformed streams are refused.
int SelfCheck() {
    const std::int32_t stream[] = {2, 2, 0, 1, 1, 2,   // view 0
                                   1, 3, 0, 2, 3};      // view 1
    DrawLists lists;
    std::string error;
    if (!lists.Assign(2, 4, stream, error)) {
        std::fprintf(stderr, "%s self-check: %s\n", kTag, error.c_str());
        return 1;
    }
    const auto d0 = lists.Draws(0);
    const auto m0 = lists.Members(0);
    const bool ok0 = d0.size() == 2 && d0[0].count == 2 && d0[1].count == 1 && m0.size() == 3 && m0[2] == 2 &&
                     d0[1].offset == 2;
    const auto d1 = lists.Draws(1);
    const bool ok1 = d1.size() == 1 && d1[0].count == 3 && lists.Members(1)[2] == 3;
    const bool outside = lists.Draws(9).empty() && lists.Members(9).empty();
    const std::int32_t bad[] = {1, 1, 7};  // group 7 with G = 4
    DrawLists refuse;
    const bool refused = !refuse.Assign(1, 4, bad, error);
    const std::int32_t short_stream[] = {1, 2, 0};  // count 2 with one member left
    const bool short_refused = !refuse.Assign(1, 4, short_stream, error);
    if (!(ok0 && ok1 && outside && refused && short_refused)) {
        std::fprintf(stderr, "%s self-check: FAILED (view0 %d, view1 %d, outside %d, refused %d, short %d)\n", kTag, ok0,
                     ok1, outside, refused, short_refused);
        return 1;
    }
    std::printf("%s self-check: ok (2 views, draws and members as expected, malformed streams refused)\n", kTag);
    return 0;
}

// ---- mesh and view rows (idea 92's readers, copied) ------------------------------------------------------------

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

std::string Trim(const std::string& s) {
    const std::size_t b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) return "";
    const std::size_t e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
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

bool WriteText(const std::string& path, const std::string& text) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, path.c_str());
        return false;
    }
    const bool wrote = std::fwrite(text.data(), 1, text.size(), f) == text.size();
    const bool closed = std::fclose(f) == 0;
    if (!(wrote && closed)) {
        std::fprintf(stderr, "%s failed writing %s\n", kTag, path.c_str());
        return false;
    }
    return true;
}

// ---- the draws of one view and arm ------------------------------------------------------------------------------

/// One draw call: the vertex range of its members in the view's uploaded mesh (triangles in draw order, three vertices each).
struct Span {
    int first = 0;
    int count = 0;
};

/// One arm of one view: its uploaded triangles (in draw order) and one span per draw call.
struct ArmView {
    std::vector<std::uint32_t> triangles;
    std::vector<Span> spans;
    std::size_t kept = 0;
};

/// Fills \p out for one view: the triangles of every draw's members, in draw order, and the span of each draw. A draw
/// includes hidden members of its node (the wasted triangles of a coarse batch), as the flow's lists say.
void BuildArmView(const DrawLists& lists, std::uint32_t view, const std::vector<std::vector<std::uint32_t>>& groupTris,
                  ArmView& out) {
    out.triangles.clear();
    out.spans.clear();
    const auto members = lists.Members(view);
    for (const Draw& d : lists.Draws(view)) {
        const auto first = out.triangles.size();
        for (std::uint32_t k = 0; k < d.count; ++k) {
            const std::vector<std::uint32_t>& t = groupTris[members[d.offset + k]];
            out.triangles.insert(out.triangles.end(), t.begin(), t.end());
        }
        const auto count = out.triangles.size() - first;
        if (count > 0) out.spans.push_back(Span{ static_cast<int>(first * 3), static_cast<int>(count * 3) });
    }
    out.kept = out.triangles.size();
}

// ---- raylib and GL owners (created after the inputs, destroyed before CloseWindow) ----------------------------

/// Hidden window with a current GL context. Its destructor is the last resource released.
class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x110_learned_node_batching");
    }
    ~RaylibWindow() {
        if (IsWindowReady()) CloseWindow();
    }
    RaylibWindow(const RaylibWindow&) = delete;
    RaylibWindow& operator=(const RaylibWindow&) = delete;
};

/// Offscreen colour target of the draws (strict RAII: UnloadRenderTexture while the window is alive).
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

/// The GPU copy of one arm's mesh (strict RAII: UnloadMesh while the window is alive).
class GpuMesh {
public:
    GpuMesh() = default;
    ~GpuMesh() { Release(); }
    GpuMesh(const GpuMesh&) = delete;
    GpuMesh& operator=(const GpuMesh&) = delete;

    /// Takes ownership of an uploaded mesh, releasing the previous one.
    void Set(const Mesh& uploaded) {
        Release();
        mesh_ = uploaded;
        loaded_ = true;
    }
    void Release() noexcept {
        if (loaded_ && IsWindowReady()) UnloadMesh(mesh_);
        loaded_ = false;
    }
    [[nodiscard]] unsigned int Vao() const noexcept { return mesh_.vaoId; }

private:
    Mesh mesh_{};
    bool loaded_ = false;
};

/// The arm's triangles as a raylib mesh: non-indexed, three vertices per triangle, face normals, white. CPU memory only;
/// the caller uploads it.
Mesh BuildMesh(std::span<const Triangle> tris, const std::vector<std::uint32_t>& list) {
    const std::size_t vertexCount = list.size() * 3;
    Mesh m{};
    m.triangleCount = static_cast<int>(list.size());
    m.vertexCount = static_cast<int>(vertexCount);
    m.vertices = static_cast<float*>(MemAlloc(static_cast<unsigned>(vertexCount * 3 * sizeof(float))));
    m.normals = static_cast<float*>(MemAlloc(static_cast<unsigned>(vertexCount * 3 * sizeof(float))));
    m.colors = static_cast<unsigned char*>(MemAlloc(static_cast<unsigned>(vertexCount * 4)));
    std::size_t v = 0;
    for (const std::uint32_t t : list) {
        const Vector3 p[3] = { tris[t].v0, tris[t].v1, tris[t].v2 };
        const Vector3 n = Vector3Normalize(Vector3CrossProduct(Vector3Subtract(p[1], p[0]), Vector3Subtract(p[2], p[0])));
        for (int k = 0; k < 3; ++k, ++v) {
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
    return m;
}

// ---- order (idea 80's rule, copied from idea 92) ------------------------------------------------------------------

void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's unit order: a shuffle, redrawn until no two units of one arm are adjacent, counting the unit timed last.
std::vector<std::size_t> DrawOrder(std::mt19937& rng, std::span<const int> keys, int previous) {
    const std::size_t n = keys.size();
    std::vector<std::size_t> order(n);
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        ShuffleIndices(rng, order);
        bool ok = keys[order[0]] != previous;
        for (std::size_t k = 1; ok && k < n; ++k) ok = keys[order[k]] != keys[order[k - 1]];
        if (ok) return order;
    }
    throw std::runtime_error("no unit order keeps the arms apart");
}

// ---- the timed pass ---------------------------------------------------------------------------------------------

/// The spans of one arm, \p draws times, inside ONE timer query into the offscreen target. The default shader is bound and
/// its model-view-projection set after the batch is flushed, because the flush unbinds the program (audit S0-2). The batch
/// is flushed before the query begins and after the last draw, so the query brackets the draw calls alone.
/// Returns the CPU time spent submitting the calls (steady_clock from the query's begin to its end), reported only.
std::uint64_t DrawPass(RenderTexture2D target, const Camera3D& camera, unsigned int vao, const std::vector<Span>& spans,
                       nosp::x97::GpuDrawTimer& timer, std::size_t slot, std::uint32_t draws) {
    BeginTextureMode(target);
    ClearBackground(BLACK);
    BeginMode3D(camera);
    rlDrawRenderBatchActive();
    const unsigned int shader = rlGetShaderIdDefault();
    const int mvpLocation = rlGetLocationUniform(shader, "mvp");
    const Matrix mvp = MatrixMultiply(rlGetMatrixModelview(), rlGetMatrixProjection());
    rlEnableShader(shader);
    rlSetUniformMatrix(mvpLocation, mvp);
    // raylib's default shader multiplies the vertex colour by colDiffuse; set it to white so the offscreen colours are defined
    // (the image is discarded; the timing does not depend on it).
    const int colLocation = rlGetLocationUniform(shader, "colDiffuse");
    if (colLocation >= 0) {
        const float white[4] = {1.0f, 1.0f, 1.0f, 1.0f};
        rlSetUniform(colLocation, white, RL_SHADER_UNIFORM_VEC4, 1);
    }
    const auto c0 = std::chrono::steady_clock::now();
    timer.Begin(slot);
    for (std::uint32_t d = 0; d < draws; ++d) {
        for (const Span& s : spans) {
            rlEnableVertexArray(vao);
            rlDrawVertexArray(s.first, s.count);
        }
    }
    rlDrawRenderBatchActive();
    timer.End();
    const auto c1 = std::chrono::steady_clock::now();
    rlDisableShader();
    EndMode3D();
    EndTextureMode();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(c1 - c0).count());
}

/// Median and minimum of the timed samples of one arm, in nanoseconds PER PASS (each sample is the query of \p draws passes).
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

struct DrawRow {
    std::uint32_t view = 0;
    std::string arm;
    std::size_t kept = 0;
    std::size_t calls = 0;
    double median = 0.0;     ///< GPU ns per pass
    double minimum = 0.0;    ///< GPU ns per pass
    double cpuMedian = 0.0;  ///< CPU submission ns per pass
};

// ---- the run ---------------------------------------------------------------------------------------------------

int RunTimed(const Args& a) {
    const std::uint32_t views = U32(a, "--views");
    const std::uint32_t groupsWanted = U32(a, "--groups");
    const std::uint32_t draws = U32(a, "--draws");
    const std::uint32_t repeats = U32(a, "--repeats");
    const std::uint32_t warmup = U32(a, "--warmup");
    const std::uint32_t orderSeed = U32(a, "--order-seed");
    const std::uint32_t maxGroup = U32(a, "--max-group");
    const std::uint32_t width = a.values.count("--width") ? U32(a, "--width") : 1024;
    const std::uint32_t height = a.values.count("--height") ? U32(a, "--height") : 1024;
    const float fovy = std::strtof(a.values.at("--fovy").c_str(), nullptr);
    if (draws < kMinDraws) {
        std::fprintf(stderr, "%s --draws %u is below %u (plan 3.4)\n", kTag, draws, kMinDraws);
        return 2;
    }

    // Mesh, groups and their triangles (idea 79's grouping, the same rule the flow's groups.csv came from).
    nosp::render::MeshLoadResult mesh;
    if (!LoadMesh(a.values.count("--mesh") ? a.values.at("--mesh") : std::string(), mesh)) return 2;
    const std::span<const Triangle> tris{ mesh.mesh.triangles };
    const Topology topo = AnalyseTopology(tris);
    const Groups groups = BuildGroups(tris, topo, maxGroup);
    if (groups.desc.size() != groupsWanted) {
        std::fprintf(stderr, "%s the mesh has %zu groups, --groups %u\n", kTag, groups.desc.size(), groupsWanted);
        return 2;
    }
    std::vector<std::vector<std::uint32_t>> groupTris(groupsWanted);
    for (std::uint32_t t = 0; t < tris.size(); ++t) groupTris[groups.groupOf[t]].push_back(t);

    // Poses and the view rows (the draw camera is the pose's own camera, as idea 92's tool).
    std::vector<nosp::camera::OrbitPose> poses;
    std::string err;
    if (!nosp::spatial::ReadPosesCsv(a.values.at("--poses"), poses, err) || poses.empty()) {
        std::fprintf(stderr, "%s cannot read poses %s: %s\n", kTag, a.values.at("--poses").c_str(), err.c_str());
        return 2;
    }
    std::vector<std::uint32_t> rows;
    if (!ReadViewRows(a.values.at("--view-rows"), poses.size(), rows, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    if (rows.size() != views) {
        std::fprintf(stderr, "%s --views %u but %zu view rows\n", kTag, views, rows.size());
        return 2;
    }
    for (const std::uint32_t row : rows) {
        if (std::fabs(poses[row].camera.fovy - fovy) > 1.0e-3f * fovy) {
            std::fprintf(stderr, "%s --fovy %.6g differs from the pose %u camera fovy %.6g\n", kTag,
                         static_cast<double>(fovy), row, static_cast<double>(poses[row].camera.fovy));
            return 2;
        }
    }

    // The batch tables, one per arm, checked against --views and --groups.
    std::vector<DrawLists> tables(a.arms.size());
    for (std::size_t i = 0; i < a.arms.size(); ++i) {
        if (!tables[i].Load(a.arms[i].batchPath, views, groupsWanted, err)) {
            std::fprintf(stderr, "%s arm %s: %s\n", kTag, a.arms[i].name.c_str(), err.c_str());
            return 2;
        }
    }

    // Power: a laptop on battery throttles about 3x, so the timing refuses to run unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }
    if (a.noDiscrete && kDiscreteExportsCompiled != 0) {
        std::fprintf(stderr, "%s note: --no-discrete only records the request; this exe still exports the discrete-GPU hints\n",
                     kTag);
    }

    RaylibWindow window(static_cast<int>(width), static_cast<int>(height));
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s cannot open the hidden window\n", kTag);
        return 2;
    }
    OffscreenTarget target(static_cast<int>(width), static_cast<int>(height));
    if (!target.Valid()) {
        std::fprintf(stderr, "%s cannot create the %u x %u render target\n", kTag, width, height);
        return 2;
    }
    nosp::x97::GpuDrawTimer timer;
    if (!timer.Init(a.arms.size(), err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::string renderer = nosp::x97::GlString(nosp::x97::kGlRenderer);
    const std::string vendor = nosp::x97::GlString(nosp::x97::kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    std::vector<GpuMesh> gpu(a.arms.size());
    std::vector<ArmView> armViews(a.arms.size());
    std::vector<DrawRow> drawRows;
    drawRows.reserve(static_cast<std::size_t>(views) * a.arms.size());

    std::mt19937 orderRng(orderSeed);
    std::mt19937 uploadRng(orderSeed ^ 0x9E3779B9u);  // the per-view upload order, apart from the draw order
    std::uint64_t adjacent = 0;
    std::uint64_t triangleSum = 0;
    const auto clock0 = std::chrono::steady_clock::now();

    for (std::uint32_t v = 0; v < views; ++v) {
        const Camera3D& camera = poses[rows[v]].camera;

        // Per arm: its draws and a fresh upload, untimed, in a shuffled order.
        for (std::size_t i = 0; i < a.arms.size(); ++i) BuildArmView(tables[i], v, groupTris, armViews[i]);
        std::vector<std::size_t> uploadOrder(a.arms.size());
        ShuffleIndices(uploadRng, uploadOrder);
        for (const std::size_t i : uploadOrder) {
            Mesh m = BuildMesh(tris, armViews[i].triangles);
            UploadMesh(&m, false);
            nosp::x97::GlFinish();
            gpu[i].Set(m);
        }

        std::vector<int> keys(a.arms.size());
        for (std::size_t i = 0; i < keys.size(); ++i) keys[i] = static_cast<int>(i);
        std::vector<std::vector<std::uint64_t>> samples(a.arms.size());
        std::vector<std::vector<std::uint64_t>> cpuSamples(a.arms.size());
        for (auto& s : samples) s.reserve(repeats);
        for (auto& s : cpuSamples) s.reserve(repeats);
        std::vector<std::uint64_t> cpuRound(a.arms.size(), 0);

        int previous = kNoUnit;
        const std::uint32_t rounds = warmup + repeats;
        for (std::uint32_t r = 0; r < rounds; ++r) {
            const std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
            for (std::size_t k = 0; k < order.size(); ++k) {
                const std::size_t u = order[k];
                if (keys[u] == previous) ++adjacent;  // DrawOrder keeps this at 0
                previous = keys[u];
                cpuRound[u] = DrawPass(target.Get(), camera, gpu[u].Vao(), armViews[u].spans, timer, k, draws);
            }
            nosp::x97::GlFinish();
            if (r >= warmup) {
                for (std::size_t k = 0; k < order.size(); ++k) samples[order[k]].push_back(timer.Elapsed(k));
                for (std::size_t u = 0; u < a.arms.size(); ++u) cpuSamples[u].push_back(cpuRound[u]);
            }
        }

        for (std::size_t i = 0; i < a.arms.size(); ++i) {
            DrawRow d;
            d.view = rows[v];  // the pose row, as the flow's view list names it (audit S1-3)
            d.arm = a.arms[i].name;
            d.kept = armViews[i].kept;
            d.calls = armViews[i].spans.size();  // one draw call per span
            Stats(samples[i], draws, d.median, d.minimum);
            double cpuMin = 0.0;
            Stats(cpuSamples[i], draws, d.cpuMedian, cpuMin);
            triangleSum += d.kept;
            drawRows.push_back(std::move(d));
        }
    }

    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string text = "# nosp_x110_learned_node_batching v2 (redesigned 2026-11-13)\n";
    char buf[512];
    text += "# renderer=" + renderer + "\n# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# discrete_requested=%d discrete_exports_compiled=%d\n", a.noDiscrete ? 0 : 1,
                  kDiscreteExportsCompiled);
    text += buf;
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    text += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# adjacent_same_mesh=%llu\n", orderSeed,
                  static_cast<unsigned long long>(adjacent));
    text += buf;
    std::snprintf(buf, sizeof buf, "# warmup=%u repeats=%u draws=%u\n", warmup, repeats, draws);
    text += buf;
    std::snprintf(buf, sizeof buf, "# width=%u height=%u fovy=%.9g\n", width, height, static_cast<double>(fovy));
    text += buf;
    std::snprintf(buf, sizeof buf, "# triangles=%zu groups=%u arms=%zu views=%u seconds=%.3f kept_triangle_sum=%llu\n",
                  tris.size(), groupsWanted, a.arms.size(), views, seconds,
                  static_cast<unsigned long long>(triangleSum));
    text += buf;
    text += "view,arm,kept_triangles,draw_calls,median_ns,min_ns,cpu_ns_median\n";
    for (const DrawRow& d : drawRows) {
        std::snprintf(buf, sizeof buf, "%u,%s,%zu,%zu,%.3f,%.3f,%.3f\n", d.view, d.arm.c_str(), d.kept, d.calls, d.median,
                      d.minimum, d.cpuMedian);
        text += buf;
    }
    if (!WriteText(a.values.at("--out") + "_draw.csv", text)) return 1;
    std::fprintf(stderr, "%s done: %u views, %zu rows, renderer %s, adjacent %llu\n", kTag, views, drawRows.size(),
                 renderer.c_str(), static_cast<unsigned long long>(adjacent));
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    Args a;
    if (!ParseArgs(argc, argv, a)) {
        Usage();
        return 2;
    }
    if (a.selfCheck) return SelfCheck();
    for (const char* required : {"--views", "--groups", "--out", "--poses", "--view-rows", "--warmup", "--repeats", "--draws",
                                 "--order-seed", "--fovy", "--max-group"}) {
        if (a.values.find(required) == a.values.end()) {
            std::fprintf(stderr, "%s %s is required\n", kTag, required);
            Usage();
            return 2;
        }
    }
    if (a.arms.empty()) {
        std::fprintf(stderr, "%s at least one --arm NAME=batches:PATH is required\n", kTag);
        return 2;
    }
    try {
        return RunTimed(a);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
