// nosp_x112_state_sort_order - idea 112 (a material and state sort learned together with the draw order). Two modes.
// Plan: .ignore/implementation/plan_state_sort_order.md, sections 3.5, 3.6 and 4 (reduced design, section 3, REDESIGNED).
// Geometry (groups, back-face and ball veto, the closed-component topology, the kept tree): idea 79's sources, compiled by
// path. The GL timer is idea 97's x97_gl_timer, compiled by path. The draws go through raylib's rlgl API (shaders, textures,
// vertex and element buffers), so the state switches are real driver binds.
//
//   nosp_x112_state_sort_order --self-check
//   nosp_x112_state_sort_order --mode time --mesh OBJ --state BIN --poses CSV --view-rows FILE --max-group N
//       --fovy F --width W --height H --warmup W --repeats R --draws N --order-seed S
//       --arm NAME=statesort --arm NAME=statesort2 --arm NAME=learned:KEYS.bin ... --out PREFIX
//       [--allow-battery] [--no-discrete]
//   nosp_x112_state_sort_order --mode depth --mesh OBJ --poses CSV --view-rows FILE --rays R --max-group N --out PREFIX
//
// Time mode (plan 3.5). Per row of --view-rows: the draw set S(v) is the groups that keep at least one triangle after
// exact back-face culling at the camera position with the ball veto at radius 0 (idea 92's exact arm, radius 0). Every
// kept triangle of S(v) is uploaded ONCE in group index order (vertex buffer A); the statesort2 arm (the A/A control)
// uploads the same vertices a second time (vertex buffer B). Each arm has its own index buffer, built before the timed
// block: the arm's order, group by group, as vertex indices. Consecutive groups of one (shader, texture) form ONE run, and
// one run is ONE indexed draw call whatever the vertex positions, so the draw count is the number of state runs. A state
// change rebinds the shader program and the texture. One GPU timer query times --draws passes over an arm's runs, and the
// depth is cleared before every pass (plan 3.5). Output PREFIX_order.csv (plan 3.5 columns, one '# key=value' line each).
//
// Depth mode (plan 3.3). Per row of --view-rows: R x R primary rays through the pose's camera (aimed at the mesh's bounding
// disc, as idea 100's labels), the closest hit distance per group. Writes PREFIX_depth.bin (float32, rows x G, inf where no
// ray hits), PREFIX_groups.bin (float32, G x 3, the group centroids, so the flow can check the group order) and
// PREFIX_rows.txt.
//
// Exit codes as idea 92: 0 ok, 1 write or GPU failure, 2 usage or input error, 3 not on AC power without --allow-battery.

#include "x79_contract.hpp"

#include "x97_gl_timer.hpp"  // idea 97's GL timer, compiled by path (nosp::x97)
#include "x112_order.hpp"

#include "PowerStatus.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/StructureExporters.hpp"  // ComputeTriangleBounds

#include "raylib.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <fstream>
#include <limits>
#include <memory>
#include <numeric>
#include <random>
#include <span>
#include <stdexcept>
#include <string>
#include <vector>

using namespace nosp::x79;
namespace x97 = nosp::x97;
namespace x112 = nosp::x112;

// Hybrid-graphics hints, as idea 92's: compiled in when CMake sets NOSP_X112_DISCRETE_EXPORTS to 1.
#if !defined(NOSP_X112_DISCRETE_EXPORTS)
#define NOSP_X112_DISCRETE_EXPORTS 0
#endif
#if NOSP_X112_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

// glDrawElements is GL 1.1, exported by opengl32 (as glFinish is, idea 97). rlDrawVertexArrayElements is not used: raylib
// issues it as GL_UNSIGNED_SHORT, while the index buffer holds 32-bit indices (owner re-audit, second S0-1).
#if defined(_WIN32)
#define NOSP_X112_GLAPI __stdcall
#else
#define NOSP_X112_GLAPI
#endif
#if defined(_WIN32)
extern "C" __declspec(dllimport) void NOSP_X112_GLAPI glDrawElements(unsigned int mode, int count, unsigned int type, const void* indices);
#else
extern "C" void NOSP_X112_GLAPI glDrawElements(unsigned int mode, int count, unsigned int type, const void* indices);
#endif
constexpr unsigned int kGlTriangles = 0x0004;
constexpr unsigned int kGlUnsignedInt = 0x1405;

namespace {

constexpr const char* kTag = "nosp_x112:";
constexpr int kShaderCount = 6;     // distinct programs (plan 3.2); each fragment shader differs by a colour constant
constexpr int kTextureCount = 4;    // distinct 16 x 16 textures: 6 shaders x 4 textures = 24 states (plan 3.2)
constexpr int kTextureSide = 16;
constexpr int kTapCount = 256;      // texture taps per fragment: one overdraw layer costs more than the extra binds
constexpr int kMaxOrderDraws = 100000;

struct Args {
    std::string mode = "time";
    std::string meshPath;
    std::string statePath;
    std::string posesPath;
    std::string viewRowsPath;
    std::string outPrefix;
    std::uint32_t width = 1280;
    std::uint32_t height = 720;
    float fovy = 45.0f;
    std::uint32_t warmup = 2;
    std::uint32_t repeats = 10;
    std::uint32_t orderSeed = 0;
    std::uint32_t draws = 64;
    std::uint32_t rays = 64;
    std::uint32_t maxGroup = 0;
    std::uint32_t buckets = 3;  ///< depth buckets of the learned, distance and constant orders (plan 3.1)
    std::vector<x112::ArmSpec> arms;
    bool selfCheck = false;
    bool allowBattery = false;
    bool noDiscrete = false;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x112_state_sort_order --self-check\n"
                 "       nosp_x112_state_sort_order --mode time --mesh OBJ --state BIN --poses CSV --view-rows FILE\n"
                 "           --max-group N --fovy F --width W --height H --warmup W --repeats R --draws N --order-seed S\n"
                 "           --arm NAME=statesort --arm NAME=statesort2 --arm NAME=learned:KEYS.bin ... --out PREFIX\n"
                 "           [--allow-battery] [--no-discrete]\n"
                 "       nosp_x112_state_sort_order --mode depth --mesh OBJ --poses CSV --view-rows FILE --rays R\n"
                 "           --max-group N --out PREFIX\n");
}

bool ParseU32(const std::string& s, std::uint32_t& out) {
    char* end = nullptr;
    const unsigned long v = std::strtoul(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v > 0xFFFFFFFFul) return false;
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

bool ParseArgs(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        const std::string flag = argv[i];
        if (flag == "--self-check") { a.selfCheck = true; continue; }
        if (flag == "--allow-battery") { a.allowBattery = true; continue; }
        if (flag == "--no-discrete") { a.noDiscrete = true; continue; }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "%s %s needs a value\n", kTag, flag.c_str());
            return false;
        }
        const std::string v = argv[++i];
        bool ok = true;
        std::string err;
        if (flag == "--mode") { a.mode = v; }
        else if (flag == "--mesh") { a.meshPath = v; }
        else if (flag == "--state") { a.statePath = v; }
        else if (flag == "--poses") { a.posesPath = v; }
        else if (flag == "--view-rows") { a.viewRowsPath = v; }
        else if (flag == "--out") { a.outPrefix = v; }
        else if (flag == "--fovy") { ok = ParseFloat(v, a.fovy); }
        else if (flag == "--width") { ok = ParseU32(v, a.width); }
        else if (flag == "--height") { ok = ParseU32(v, a.height); }
        else if (flag == "--warmup") { ok = ParseU32(v, a.warmup); }
        else if (flag == "--repeats") { ok = ParseU32(v, a.repeats); }
        else if (flag == "--order-seed") { ok = ParseU32(v, a.orderSeed); }
        else if (flag == "--draws") { ok = ParseU32(v, a.draws); }
        else if (flag == "--rays") { ok = ParseU32(v, a.rays); }
        else if (flag == "--max-group") { ok = ParseU32(v, a.maxGroup); }
        else if (flag == "--buckets") { ok = ParseU32(v, a.buckets); }
        else if (flag == "--arm") {
            x112::ArmSpec spec;
            ok = x112::ParseArmSpec(v, spec, err);
            if (ok) {
                for (const x112::ArmSpec& other : a.arms) {
                    if (other.name == spec.name) {
                        std::fprintf(stderr, "%s duplicate arm name %s\n", kTag, spec.name.c_str());
                        return false;
                    }
                }
                a.arms.push_back(spec);
            }
        } else {
            std::fprintf(stderr, "%s unknown flag %s\n", kTag, flag.c_str());
            return false;
        }
        if (!ok) {
            std::fprintf(stderr, "%s bad value for %s%s%s\n", kTag, flag.c_str(), err.empty() ? "" : ": ", err.c_str());
            return false;
        }
    }
    return true;
}

bool ValidateArgs(const Args& a) {
    if (a.mode != "time" && a.mode != "depth") {
        std::fprintf(stderr, "%s --mode must be time or depth\n", kTag);
        return false;
    }
    if (a.meshPath.empty() || a.posesPath.empty() || a.viewRowsPath.empty() || a.outPrefix.empty() || a.maxGroup == 0) {
        std::fprintf(stderr, "%s --mesh, --poses, --view-rows, --max-group and --out are required\n", kTag);
        return false;
    }
    if (a.mode == "time") {
        if (a.statePath.empty() || a.arms.empty()) {
            std::fprintf(stderr, "%s --mode time needs --state and at least one --arm\n", kTag);
            return false;
        }
        if (a.draws == 0 || a.repeats == 0 || a.width == 0 || a.height == 0 || a.buckets == 0) {
            std::fprintf(stderr, "%s --draws, --repeats, --width and --height must be at least 1\n", kTag);
            return false;
        }
    } else if (a.rays == 0) {
        std::fprintf(stderr, "%s --rays must be at least 1\n", kTag);
        return false;
    }
    return true;
}

bool WriteText(const std::string& path, const std::string& text) {
    std::ofstream out(path, std::ios::binary);
    if (!out) return false;
    out.write(text.data(), static_cast<std::streamsize>(text.size()));
    return static_cast<bool>(out);
}

bool WriteRaw(const std::string& path, const void* data, std::size_t size) {
    std::ofstream out(path, std::ios::binary);
    if (!out) return false;
    out.write(static_cast<const char*>(data), static_cast<std::streamsize>(size));
    return static_cast<bool>(out);
}

/// The --view-rows file: one pose row number per line, each below the pose count. False with \p err otherwise.
bool ReadViewRows(const std::string& path, std::size_t poseCount, std::vector<std::uint32_t>& rows, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open view rows " + path;
        return false;
    }
    rows.clear();
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty()) continue;
        std::uint32_t v = 0;
        if (!ParseU32(line, v) || v >= poseCount) {
            err = "view row '" + line + "' is not a pose row below " + std::to_string(poseCount);
            return false;
        }
        rows.push_back(v);
    }
    if (rows.empty()) {
        err = "no view rows in " + path;
        return false;
    }
    return true;
}

bool LoadMesh(const std::string& meshPath, nosp::render::MeshLoadResult& out) {
    out = nosp::render::LoadObjMesh(meshPath);
    if (!out.ok || out.mesh.Empty()) {
        std::fprintf(stderr, "%s mesh has no usable triangles: %s\n", kTag, meshPath.c_str());
        return false;
    }
    return true;
}

/// Shader and texture id per group, read from the --state file (int32, G x 2, row-major). False with \p err on a size
/// that is not 2 G, an id outside its range, or a file that cannot be read.
bool LoadState(const std::string& path, std::size_t groups, std::vector<std::int32_t>& shader,
               std::vector<std::int32_t>& texture, std::string& err) {
    std::vector<std::int32_t> flat;
    if (!x112::ReadBinary<std::int32_t>(path, groups * 2, flat, err)) return false;
    shader.resize(groups);
    texture.resize(groups);
    for (std::size_t g = 0; g < groups; ++g) {
        shader[g] = flat[2 * g];
        texture[g] = flat[2 * g + 1];
        if (shader[g] < 0 || shader[g] >= kShaderCount || texture[g] < 0 || texture[g] >= kTextureCount) {
            err = "state of group " + std::to_string(g) + " is outside the shader or texture range";
            return false;
        }
    }
    return true;
}

// ---- the draw set (CPU only, per view) ----------------------------------------------------------------------

/// The draw set of one view: the kept groups in ascending index order, their kept triangles as one vertex array (three
/// vertices per triangle, group by group), and each group's first vertex and vertex count in that array.
struct ViewDraw {
    std::vector<std::uint32_t> drawSet;      ///< S(v), ascending group index
    std::vector<std::uint32_t> firstVertex;  ///< per group (only drawn groups are read)
    std::vector<std::uint32_t> vertexCount;  ///< per group
    std::vector<float> vertices;             ///< x, y, z per vertex
    std::size_t keptTriangles = 0;
};

/// Builds S(v) for the camera at \p eye: exact back-face culling at the eye (radius 0) and the ball veto, as idea 92's exact
/// arm. \p trisOfGroup lists each group's triangle ids, built once per mesh.
void BuildViewDraw(std::span<const Triangle> tris, const Topology& topo, const std::vector<std::vector<std::uint32_t>>& trisOfGroup,
                   Vector3 eye, ViewDraw& out, std::vector<std::uint8_t>& mask) {
    mask.assign(tris.size(), 0);
    MarkBackfaceRemoval(tris, topo.closedTriangle, eye, 0.0f, mask);
    ApplyBallVeto(topo, eye, 0.0f, mask);
    out.drawSet.clear();
    out.vertices.clear();
    out.keptTriangles = 0;
    out.firstVertex.assign(trisOfGroup.size(), 0);
    out.vertexCount.assign(trisOfGroup.size(), 0);
    for (std::size_t g = 0; g < trisOfGroup.size(); ++g) {
        const std::size_t firstVertex = out.vertices.size() / 3;
        for (const std::uint32_t t : trisOfGroup[g]) {
            if (mask[t] != 0) continue;
            const Vector3 p[3] = { tris[t].v0, tris[t].v1, tris[t].v2 };
            for (const Vector3& v : p) {
                out.vertices.push_back(v.x);
                out.vertices.push_back(v.y);
                out.vertices.push_back(v.z);
            }
            ++out.keptTriangles;
        }
        const std::size_t count = out.vertices.size() / 3 - firstVertex;
        if (count == 0) continue;
        out.drawSet.push_back(static_cast<std::uint32_t>(g));
        out.firstVertex[g] = static_cast<std::uint32_t>(firstVertex);
        out.vertexCount[g] = static_cast<std::uint32_t>(count);
    }
}

/// One draw call of an arm: a run of indices (\p first, \p count) that share one (shader, texture).
struct Run {
    std::uint32_t first = 0;  ///< offset into the arm's index buffer
    std::uint32_t count = 0;  ///< number of indices
    std::int32_t shader = 0;
    std::int32_t texture = 0;
};

/// The index buffer and the runs of one arm's order. Consecutive groups of one state merge into one run whatever their
/// vertex positions: the indices of each group are appended in order, so the run is one contiguous index range. Built
/// before the timed block; the vectors keep their capacity.
void BuildArm(std::span<const std::uint32_t> order, const ViewDraw& view, std::span<const std::int32_t> shader,
              std::span<const std::int32_t> texture, std::vector<std::uint32_t>& indices, std::vector<Run>& runs) {
    indices.clear();
    runs.clear();
    for (const std::uint32_t g : order) {
        const std::uint32_t n = view.vertexCount[g];
        const std::uint32_t v0 = view.firstVertex[g];
        if (runs.empty() || runs.back().shader != shader[g] || runs.back().texture != texture[g]) {
            runs.push_back(Run{ static_cast<std::uint32_t>(indices.size()), 0, shader[g], texture[g] });
        }
        for (std::uint32_t k = 0; k < n; ++k) indices.push_back(v0 + k);
        runs.back().count += n;
    }
}

// ---- rlgl programs and textures (created after the window) ---------------------------------------------------

constexpr const char* kVertexSource =
    "#version 330\n"
    "layout(location = 0) in vec3 vertexPosition;\n"
    "uniform mat4 mvp;\n"
    "void main() { gl_Position = mvp * vec4(vertexPosition, 1.0); }\n";

/// The fragment source of program \p index: the colour constant differs per program, so each is its own shader program.
/// The body takes kTapCount texture taps per fragment, so a pixel shaded twice costs twice (overdraw is measurable).
std::string FragmentSource(int index) {
    char buf[1024];
    std::snprintf(buf, sizeof buf,
                  "#version 330\n"
                  "uniform sampler2D texture0;\n"
                  "out vec4 finalColor;\n"
                  "void main() {\n"
                  "    vec4 acc = vec4(0.0);\n"
                  "    for (int k = 0; k < %d; ++k) {\n"
                  "        acc += texture(texture0, (gl_FragCoord.xy + float(k) * vec2(3.0, 7.0)) / %d.0);\n"
                  "    }\n"
                  "    finalColor = acc * vec4(%.3f, %.3f, %.3f, 1.0) / %d.0;\n"
                  "}\n",
                  kTapCount, kTextureSide, 0.20 + 0.10 * index, 0.90 - 0.11 * index, 0.40 + 0.07 * index, kTapCount);
    return buf;
}

/// The shader programs and textures of the draw path (strict RAII: released while the window is alive).
class DrawResources {
public:
    DrawResources() = default;
    ~DrawResources() { Release(); }
    DrawResources(const DrawResources&) = delete;
    DrawResources& operator=(const DrawResources&) = delete;

    bool Create(std::string& err) {
        for (int i = 0; i < kShaderCount; ++i) {
            const std::string fragment = FragmentSource(i);
            const unsigned int id = rlLoadShaderProgram(kVertexSource, fragment.c_str());
            // rlgl returns the default shader on a failed link (audit S1-2): reject it, and require six distinct programs.
            if (id == 0 || id == rlGetShaderIdDefault() || std::find(programs_.begin(), programs_.end(), id) != programs_.end()) {
                err = "shader program " + std::to_string(i) + " did not compile or link to a distinct program";
                return false;
            }
            programs_.push_back(id);
            mvpLocation_.push_back(rlGetLocationUniform(id, "mvp"));
        }
        std::vector<unsigned char> pixels(static_cast<std::size_t>(kTextureSide) * kTextureSide * 4);
        for (int t = 0; t < kTextureCount; ++t) {
            const unsigned int r = static_cast<unsigned int>((t * 37) % 256);
            const unsigned int g = static_cast<unsigned int>((t * 91 + 40) % 256);
            const unsigned int b = static_cast<unsigned int>((t * 53 + 90) % 256);
            for (int y = 0; y < kTextureSide; ++y) {
                for (int x = 0; x < kTextureSide; ++x) {
                    const bool light = (((x / 4) + (y / 4) + t) & 1) != 0;
                    const std::size_t p = 4 * (static_cast<std::size_t>(y) * kTextureSide + x);
                    const unsigned int k = light ? 255u : 128u;
                    pixels[p + 0] = static_cast<unsigned char>(r * k / 255u);
                    pixels[p + 1] = static_cast<unsigned char>(g * k / 255u);
                    pixels[p + 2] = static_cast<unsigned char>(b * k / 255u);
                    pixels[p + 3] = 255;
                }
            }
            const unsigned int id = rlLoadTexture(pixels.data(), kTextureSide, kTextureSide, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8, 1);
            if (id == 0) {
                err = "texture " + std::to_string(t) + " could not be uploaded";
                return false;
            }
            textures_.push_back(id);
        }
        return true;
    }

    /// Sets the model-view-projection uniform of every program for the camera of the current BeginMode3D. The uniform
    /// value stays with each program object, so this runs once per view.
    void SetMatrices() {
        const Matrix mvp = MatrixMultiply(rlGetMatrixModelview(), rlGetMatrixProjection());
        for (std::size_t i = 0; i < programs_.size(); ++i) {
            rlEnableShader(programs_[i]);
            rlSetUniformMatrix(mvpLocation_[i], mvp);
        }
        rlDisableShader();
    }

    [[nodiscard]] const std::vector<unsigned int>& Programs() const noexcept { return programs_; }
    [[nodiscard]] const std::vector<unsigned int>& Textures() const noexcept { return textures_; }

private:
    void Release() noexcept {
        if (!IsWindowReady()) return;
        for (const unsigned int id : textures_) rlUnloadTexture(id);
        for (const unsigned int id : programs_) rlUnloadShaderProgram(id);
        textures_.clear();
        programs_.clear();
    }
    std::vector<unsigned int> programs_;
    std::vector<int> mvpLocation_;
    std::vector<unsigned int> textures_;
};

/// One upload of a view's kept vertices (three floats per vertex, attribute 0). Released while the window is alive.
class VertexBuffer {
public:
    VertexBuffer() = default;
    ~VertexBuffer() { Release(); }
    VertexBuffer(const VertexBuffer&) = delete;
    VertexBuffer& operator=(const VertexBuffer&) = delete;

    bool Create(const std::vector<float>& vertices) {
        Release();
        id_ = rlLoadVertexBuffer(vertices.data(), static_cast<int>(vertices.size() * sizeof(float)), false);
        return id_ != 0;
    }
    [[nodiscard]] unsigned int Id() const noexcept { return id_; }

private:
    void Release() noexcept {
        if (id_ != 0 && IsWindowReady()) rlUnloadVertexBuffer(id_);
        id_ = 0;
    }
    unsigned int id_ = 0;
};

/// One arm's vertex array: attribute 0 bound to a vertex buffer, and its own element (index) buffer, so the arm's order is
/// one indexed draw per run. Released while the window is alive.
class ArmBuffer {
public:
    ArmBuffer() = default;
    ~ArmBuffer() { Release(); }
    ArmBuffer(const ArmBuffer&) = delete;
    ArmBuffer& operator=(const ArmBuffer&) = delete;

    bool Create(unsigned int vertexBuffer, const std::vector<std::uint32_t>& indices) {
        Release();
        vao_ = rlLoadVertexArray();
        if (vao_ == 0) return false;
        rlEnableVertexArray(vao_);
        rlEnableVertexBuffer(vertexBuffer);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 0, 0);
        rlEnableVertexAttribute(0);
        ibo_ = rlLoadVertexBufferElement(indices.data(), static_cast<int>(indices.size() * sizeof(std::uint32_t)), false);
        if (ibo_ == 0) return false;
        rlEnableVertexBufferElement(ibo_);  // the element binding is kept by the vertex array object
        rlDisableVertexArray();
        return true;
    }
    [[nodiscard]] unsigned int Vao() const noexcept { return vao_; }

private:
    void Release() noexcept {
        if (vao_ != 0 && IsWindowReady()) {
            rlDisableVertexArray();
            rlUnloadVertexArray(vao_);
            rlUnloadVertexBuffer(ibo_);
        }
        vao_ = 0;
        ibo_ = 0;
    }
    unsigned int vao_ = 0;
    unsigned int ibo_ = 0;
};

/// Hidden window with a current GL context. Its destructor is the last resource released.
class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x112_state_sort_order");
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

// ---- order (idea 80's rule, copied) ---------------------------------------------------------------------

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates).
void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's arm order: a shuffle, redrawn until no arm is timed twice in a row, including across rounds (the arms have
/// distinct keys, so the rule is "no arm twice in a row"). \p previous is the arm timed last, or -1.
std::vector<std::size_t> RoundOrder(std::mt19937& rng, std::size_t arms, int previous) {
    std::vector<std::size_t> order(arms);
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        ShuffleIndices(rng, order);
        if (static_cast<int>(order[0]) != previous) return order;
    }
    throw std::runtime_error("no round order keeps the arms apart");
}

// ---- the timed draw -----------------------------------------------------------------------------------------

/// One pass over an arm's runs, with the shader and texture bound at each state change. Called inside a timer query.
void DrawPass(const std::vector<Run>& runs, const DrawResources& res) {
    std::int32_t curShader = -1;
    std::int32_t curTexture = -1;
    for (const Run& run : runs) {
        if (run.shader != curShader) {
            rlEnableShader(res.Programs()[static_cast<std::size_t>(run.shader)]);
            curShader = run.shader;
        }
        if (run.texture != curTexture) {
            rlEnableTexture(res.Textures()[static_cast<std::size_t>(run.texture)]);
            curTexture = run.texture;
        }
        // The byte offset of the run's first index in the bound element buffer (32-bit indices).
        glDrawElements(kGlTriangles, static_cast<int>(run.count), kGlUnsignedInt,
                       reinterpret_cast<const void*>(static_cast<std::uintptr_t>(run.first) * sizeof(std::uint32_t)));
    }
}

/// \p draws passes over \p runs inside ONE timer query. The depth buffer is cleared before every pass, so each pass shows
/// the same depth test (plan 3.5). The query brackets the passes alone; the batch is flushed before and after.
/// Returns the CPU time of the submission (steady_clock from the query's begin to its end), reported only.
std::uint64_t TimedArm(const std::vector<Run>& runs, unsigned int vao, const DrawResources& res, x97::GpuDrawTimer& timer,
                       std::size_t slot, std::uint32_t draws) {
    rlDrawRenderBatchActive();
    rlEnableVertexArray(vao);
    const auto c0 = std::chrono::steady_clock::now();
    timer.Begin(slot);
    for (std::uint32_t d = 0; d < draws; ++d) {
        rlClearScreenBuffers();
        DrawPass(runs, res);
    }
    rlDrawRenderBatchActive();
    timer.End();
    const auto c1 = std::chrono::steady_clock::now();
    rlDisableVertexArray();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(c1 - c0).count());
}

/// Median and minimum of the timed samples of one arm, in nanoseconds PER DRAW (each sample is one query of \p draws
/// passes). Allocates, so it runs outside the timed rounds.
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

/// The pixels of a rendered target, as bytes (RGBA8), read back after one untimed pass.
std::vector<unsigned char> ReadTarget(RenderTexture2D target) {
    Image img = LoadImageFromTexture(target.texture);
    const std::size_t bytes = static_cast<std::size_t>(img.width) * static_cast<std::size_t>(img.height) * 4;
    std::vector<unsigned char> out(bytes, 0);
    if (img.data != nullptr) std::copy_n(static_cast<const unsigned char*>(img.data), std::min(bytes, out.size()), out.begin());
    UnloadImage(img);
    return out;
}

/// Pixels that differ between two RGBA8 frames of one size (a pixel differs when any channel does).
std::uint64_t CountDiffPixels(const std::vector<unsigned char>& a, const std::vector<unsigned char>& b) {
    std::uint64_t n = 0;
    const std::size_t pixels = std::min(a.size(), b.size()) / 4;
    for (std::size_t p = 0; p < pixels; ++p) {
        if (std::memcmp(&a[4 * p], &b[4 * p], 4) != 0) ++n;
    }
    return n;
}

struct OrderRow {
    std::uint32_t view = 0;
    std::string arm;
    std::uint32_t draws = 0;
    std::uint32_t stateSwitches = 0;
    std::size_t kept = 0;
    std::size_t drawCalls = 0;
    double gpuMedian = 0.0;
    double gpuMinimum = 0.0;
    double cpuMedian = 0.0;
    std::uint64_t diffPixels = 0;
};

// ---- the run (time mode) ---------------------------------------------------------------------------------

int RunTime(const Args& a, std::span<const Triangle> tris, const Topology& topo, const Groups& groups) {
    const std::size_t groupCount = groups.desc.size();
    std::vector<std::vector<std::uint32_t>> trisOfGroup(groupCount);
    for (std::size_t t = 0; t < tris.size(); ++t) trisOfGroup[groups.groupOf[t]].push_back(static_cast<std::uint32_t>(t));

    std::string err;
    std::vector<std::int32_t> shader;
    std::vector<std::int32_t> texture;
    if (!LoadState(a.statePath, groupCount, shader, texture, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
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
    for (const std::uint32_t row : rows) {
        if (std::fabs(poses[row].camera.fovy - a.fovy) > 1.0e-3f * a.fovy) {
            std::fprintf(stderr, "%s --fovy %.6g differs from the pose %u camera fovy %.6g\n", kTag,
                         static_cast<double>(a.fovy), row, static_cast<double>(poses[row].camera.fovy));
            return 2;
        }
    }
    // The learned arms: float32 keys, rows x G, finite, read once.
    std::vector<std::vector<float>> keyRows(a.arms.size());
    for (std::size_t i = 0; i < a.arms.size(); ++i) {
        if (!a.arms[i].learned) continue;
        if (!x112::ReadBinary<float>(a.arms[i].keysPath, rows.size() * groupCount, keyRows[i], err)) {
            std::fprintf(stderr, "%s arm %s: %s\n", kTag, a.arms[i].name.c_str(), err.c_str());
            return 2;
        }
        if (!x112::AllFinite(keyRows[i])) {
            std::fprintf(stderr, "%s arm %s holds a key that is not finite\n", kTag, a.arms[i].name.c_str());
            return 2;
        }
    }

    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, powerStart == 0 ? "on battery" : "unknown");
        return 3;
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
    x97::GpuDrawTimer timer;
    if (!timer.Init(a.arms.size(), err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    DrawResources res;
    if (!res.Create(err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::string renderer = x97::GlString(x97::kGlRenderer);
    const std::string vendor = x97::GlString(x97::kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    std::vector<OrderRow> out;
    out.reserve(rows.size() * a.arms.size());
    std::mt19937 orderRng(a.orderSeed);
    std::uint64_t adjacent = 0;
    int previous = -1;
    const auto clock0 = std::chrono::steady_clock::now();

    ViewDraw view;
    std::vector<std::uint8_t> mask(tris.size(), 0);
    std::vector<float> distance(groupCount, 0.0f);
    std::vector<std::vector<std::uint32_t>> orders(a.arms.size());
    std::vector<std::vector<std::uint32_t>> indices(a.arms.size());
    std::vector<std::vector<Run>> runs(a.arms.size());
    for (auto& o : orders) o.reserve(groupCount);
    for (auto& r : runs) r.reserve(groupCount);

    for (std::size_t r = 0; r < rows.size(); ++r) {
        const Camera3D& camera = poses[rows[r]].camera;
        BuildViewDraw(tris, topo, trisOfGroup, camera.position, view, mask);
        if (view.drawSet.empty()) {
            std::fprintf(stderr, "%s view %u draws no group\n", kTag, rows[r]);
            return 1;
        }
        for (std::size_t g = 0; g < groupCount; ++g) {
            distance[g] = Vector3Distance(groups.desc[g].centroid, camera.position);
        }
        // Every arm's order, index buffer and runs, built before the view's timed rounds (untimed).
        for (std::size_t i = 0; i < a.arms.size(); ++i) {
            if (a.arms[i].learned) {
                const std::span<const float> keys(keyRows[i].data() + r * groupCount, groupCount);
                x112::BucketedOrder(view.drawSet, keys, shader, texture, a.buckets, orders[i]);
            } else {
                x112::StateSortOrder(view.drawSet, shader, texture, distance, orders[i]);
            }
            BuildArm(orders[i], view, shader, texture, indices[i], runs[i]);
        }
        // Vertex buffers: A (shared by every arm but the A/A control) and B; then one vertex array per arm (untimed).
        VertexBuffer bufferA;
        VertexBuffer bufferB;
        if (!bufferA.Create(view.vertices) || !bufferB.Create(view.vertices)) {
            std::fprintf(stderr, "%s view %u: the vertex upload failed\n", kTag, rows[r]);
            return 1;
        }
        std::vector<std::unique_ptr<ArmBuffer>> arms;
        for (std::size_t i = 0; i < a.arms.size(); ++i) {
            auto buf = std::make_unique<ArmBuffer>();
            const unsigned int vbo = a.arms[i].upload == 0 ? bufferA.Id() : bufferB.Id();
            if (!buf->Create(vbo, indices[i])) {
                std::fprintf(stderr, "%s view %u arm %s: the index upload failed\n", kTag, rows[r], a.arms[i].name.c_str());
                return 1;
            }
            arms.push_back(std::move(buf));
        }
        x97::GlFinish();

        BeginTextureMode(target.Get());
        ClearBackground(BLACK);
        BeginMode3D(camera);
        res.SetMatrices();

        std::vector<std::vector<std::uint64_t>> gpuSamples(a.arms.size());
        std::vector<std::vector<std::uint64_t>> cpuSamples(a.arms.size());
        for (auto& s : gpuSamples) s.reserve(a.repeats);
        for (auto& s : cpuSamples) s.reserve(a.repeats);
        const std::uint32_t rounds = a.warmup + a.repeats;
        for (std::uint32_t round = 0; round < rounds; ++round) {
            const std::vector<std::size_t> order = RoundOrder(orderRng, a.arms.size(), previous);
            for (const std::size_t i : order) {
                if (static_cast<int>(i) == previous) ++adjacent;  // RoundOrder keeps this at 0
                previous = static_cast<int>(i);
                const std::uint64_t cpu = TimedArm(runs[i], arms[i]->Vao(), res, timer, i, a.draws);
                x97::GlFinish();
                if (round >= a.warmup) {
                    gpuSamples[i].push_back(timer.Elapsed(i));
                    cpuSamples[i].push_back(cpu);
                }
            }
        }

        // The frames for the pixel count: one untimed pass per arm, depth cleared first, read back after the pass.
        std::vector<std::vector<unsigned char>> frames(a.arms.size());
        for (std::size_t i = 0; i < a.arms.size(); ++i) {
            rlClearScreenBuffers();
            rlEnableVertexArray(arms[i]->Vao());
            DrawPass(runs[i], res);
            rlDrawRenderBatchActive();
            rlDisableVertexArray();
            frames[i] = ReadTarget(target.Get());
        }
        std::size_t refArm = 0;
        for (std::size_t i = 0; i < a.arms.size(); ++i) {
            if (a.arms[i].name == "statesort") {
                refArm = i;
                break;
            }
        }
        for (std::size_t i = 0; i < a.arms.size(); ++i) {
            OrderRow row;
            row.view = rows[r];
            row.arm = a.arms[i].name;
            row.draws = a.draws;
            row.stateSwitches = x112::CountSwitches(orders[i], shader, texture);
            row.kept = view.keptTriangles;
            row.drawCalls = runs[i].size();
            row.diffPixels = CountDiffPixels(frames[i], frames[refArm]);
            Stats(gpuSamples[i], a.draws, row.gpuMedian, row.gpuMinimum);
            double cpuMin = 0.0;
            Stats(cpuSamples[i], a.draws, row.cpuMedian, cpuMin);
            out.push_back(std::move(row));
        }
        EndMode3D();
        EndTextureMode();
        rlDisableShader();
        x97::GlFinish();
        std::fprintf(stderr, "%s view %u: %zu drawn groups, %zu kept triangles\n", kTag, rows[r], view.drawSet.size(),
                     view.keptTriangles);
    }

    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string text = "# nosp_x112_state_sort_order v1\n";
    char buf[512];
    text += "# renderer=" + renderer + "\n# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# discrete_requested=%d\n# discrete_exports_compiled=%d\n", a.noDiscrete ? 0 : 1,
                  kDiscreteExportsCompiled);
    text += buf;
    std::snprintf(buf, sizeof buf, "# power_start=%d\n# power_end=%d\n# allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    text += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# adjacent_same_arm=%llu\n", a.orderSeed,
                  static_cast<unsigned long long>(adjacent));
    text += buf;
    std::snprintf(buf, sizeof buf, "# warmup=%u\n# repeats=%u\n# draws=%u\n", a.warmup, a.repeats, a.draws);
    text += buf;
    std::snprintf(buf, sizeof buf, "# width=%u\n# height=%u\n# fovy=%.9g\n", a.width, a.height, static_cast<double>(a.fovy));
    text += buf;
    std::snprintf(buf, sizeof buf, "# triangles=%zu\n# groups=%zu\n# arms=%zu\n# views=%zu\n# seconds=%.3f\n", tris.size(),
                  groupCount, a.arms.size(), rows.size(), seconds);
    text += buf;
    text += "view,arm,draws,state_switches,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median,diff_pixels_vs_statesort,"
            "draw_calls\n";
    for (const OrderRow& o : out) {
        std::snprintf(buf, sizeof buf, "%u,%s,%u,%u,%zu,%.3f,%.3f,%.3f,%llu,%zu\n", o.view, o.arm.c_str(), o.draws,
                      o.stateSwitches, o.kept, o.gpuMedian, o.gpuMinimum, o.cpuMedian,
                      static_cast<unsigned long long>(o.diffPixels), o.drawCalls);
        text += buf;
    }
    if (!WriteText(a.outPrefix + "_order.csv", text)) return 1;
    std::fprintf(stderr, "%s done: %zu views, %zu rows, renderer %s, adjacent %llu\n", kTag, rows.size(), out.size(),
                 renderer.c_str(), static_cast<unsigned long long>(adjacent));
    return 0;
}

// ---- the run (depth mode, plan 3.3) ----------------------------------------------------------------------

/// For each row of --view-rows: R x R primary rays through the pose's camera, aimed at the mesh's bounding disc (idea 100's
/// labels), the closest hit of each ray, and the hit group's distance kept as the group's minimum for that row.
int RunDepth(const Args& a, std::span<const Triangle> tris, const Groups& groups) {
    const std::size_t triCount = tris.size();
    const std::size_t groupCount = groups.desc.size();

    std::vector<BoundingBox> boxes;
    nosp::spatial::ComputeTriangleBounds(tris, boxes);
    const std::vector<std::uint8_t> keepAll(triCount, std::uint8_t{ 0 });
    CountedTree full;
    std::string why;
    if (!BuildKeptTree(boxes, tris, keepAll, TreeParams{}, full, why)) {
        std::fprintf(stderr, "%s full tree failed: %s\n", kTag, why.c_str());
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
    nosp::spatial::CountedScratch scratch;
    scratch.Reserve(full);
    if (!scratch.IsReservedFor(full)) {
        std::fprintf(stderr, "%s traversal scratch is not reserved for the full tree\n", kTag);
        return 2;
    }
    std::vector<Ray> rayGrid;
    rayGrid.reserve(static_cast<std::size_t>(a.rays) * a.rays);
    const float inf = std::numeric_limits<float>::infinity();
    std::vector<float> depth(rows.size() * groupCount, inf);  // rows x G, row-major

    for (std::size_t r = 0; r < rows.size(); ++r) {
        Camera3D camera = poses[rows[r]].camera;
        camera.fovy = TightFovy(camera.position, camera.target, MeshRadiusAround(tris, camera.target), camera.fovy);
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera, a.rays, 1.0f, rayGrid, 0u);
        for (const Ray& ray : rayGrid) {
            const nosp::spatial::RayHit hit = nosp::spatial::TraverseCountedTree<false>(full, tris, ray, scratch);
            if (hit.t < 0.0f) continue;
            if (static_cast<std::size_t>(hit.prim) >= triCount) throw std::runtime_error("depth: hit primitive out of range");
            float& d = depth[r * groupCount + groups.groupOf[hit.prim]];
            d = std::min(d, hit.t);
        }
    }

    std::vector<float> centroids(groupCount * 3);
    for (std::size_t g = 0; g < groupCount; ++g) {
        centroids[3 * g + 0] = groups.desc[g].centroid.x;
        centroids[3 * g + 1] = groups.desc[g].centroid.y;
        centroids[3 * g + 2] = groups.desc[g].centroid.z;
    }
    std::string rowsText;
    char buf[32];
    for (const std::uint32_t row : rows) {
        std::snprintf(buf, sizeof buf, "%u\n", row);
        rowsText += buf;
    }
    if (!WriteRaw(a.outPrefix + "_depth.bin", depth.data(), depth.size() * sizeof(float))) return 1;
    if (!WriteRaw(a.outPrefix + "_groups.bin", centroids.data(), centroids.size() * sizeof(float))) return 1;
    if (!WriteText(a.outPrefix + "_rows.txt", rowsText)) return 1;
    const auto seen = static_cast<std::size_t>(std::count_if(depth.begin(), depth.end(), [](float d) { return std::isfinite(d); }));
    std::fprintf(stderr, "%s depth: %zu groups, %zu rows, %zu rays per row, %zu finite group depths\n", kTag, groupCount,
                 rows.size(), static_cast<std::size_t>(a.rays) * a.rays, seen);
    return 0;
}

// ---- self-check (no window, no GL) -------------------------------------------------------------------------

int RunX112SelfCheck() {  // renamed 2026-11-15 (main session): x79::RunSelfCheck made the call ambiguous
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };

    // The arm parser: the three kinds, and the rejected ones.
    x112::ArmSpec spec;
    std::string err;
    expect(x112::ParseArmSpec("a=statesort", spec, err) && spec.name == "a" && !spec.learned && spec.upload == 0,
           "NAME=statesort is parsed on upload A");
    expect(x112::ParseArmSpec("b=statesort2", spec, err) && spec.name == "b" && !spec.learned && spec.upload == 1,
           "NAME=statesort2 is parsed on upload B");
    expect(x112::ParseArmSpec("c=learned:C:/tmp/keys.bin", spec, err) && spec.learned && spec.keysPath == "C:/tmp/keys.bin",
           "NAME=learned:PATH keeps a drive-letter path");
    expect(!x112::ParseArmSpec("=statesort", spec, err), "an empty name is rejected");
    expect(!x112::ParseArmSpec("d=other", spec, err), "an unknown kind is rejected");
    expect(!x112::ParseArmSpec("e=learned:", spec, err), "a learned arm without a path is rejected");
    expect(!x112::ParseArmSpec("noequals", spec, err), "a missing = is rejected");

    // The orders on a hand case: shader, texture, distance.
    const std::vector<std::uint32_t> drawSet{ 0, 1, 2, 3 };
    const std::vector<std::int32_t> shader{ 1, 0, 1, 0 };
    const std::vector<std::int32_t> texture{ 0, 0, 1, 0 };
    const std::vector<float> distance{ 0.5f, 0.2f, 0.1f, 0.9f };
    std::vector<std::uint32_t> order;
    x112::StateSortOrder(drawSet, shader, texture, distance, order);
    expect(order == std::vector<std::uint32_t>({ 1, 3, 0, 2 }), "state sort order is wrong");
    expect(x112::CountSwitches(order, shader, texture) == 2, "state switches of the state sort should be 2");
    const std::vector<float> keys{ 0.9f, 0.1f, 0.5f, 0.1f };
    // Bucketed: ranked by key (ties by index) 1, 3, 2, 0; two buckets of two; each state-sorted: {1, 3} then {0, 2}.
    x112::BucketedOrder(drawSet, keys, shader, texture, 2, order);
    expect(order == std::vector<std::uint32_t>({ 1, 3, 0, 2 }), "bucketed order is wrong");
    expect(x112::AllFinite(keys), "finite keys pass");
    const std::vector<float> bad{ 0.1f, std::numeric_limits<float>::quiet_NaN() };
    expect(!x112::AllFinite(bad), "a NaN key is rejected");

    // Arm build: a run is one state, whatever the vertex positions. Groups 0..3 have 3 vertices each.
    ViewDraw view;
    view.firstVertex = { 0, 3, 6, 9 };
    view.vertexCount = { 3, 3, 3, 3 };
    std::vector<std::uint32_t> indices;
    std::vector<Run> runs;
    BuildArm(std::vector<std::uint32_t>{ 0, 1, 2, 3 }, view, std::vector<std::int32_t>{ 0, 0, 1, 1 },
             std::vector<std::int32_t>{ 0, 0, 0, 0 }, indices, runs);
    expect(runs.size() == 2 && runs[0].count == 6 && runs[1].first == 6 && runs[1].count == 6 && indices.size() == 12,
           "contiguous groups of two states make two runs");
    // Non-contiguous groups of one state merge into ONE run (the index buffer makes them contiguous).
    BuildArm(std::vector<std::uint32_t>{ 0, 2 }, view, std::vector<std::int32_t>{ 0, 0, 0, 0 },
             std::vector<std::int32_t>{ 0, 0, 0, 0 }, indices, runs);
    expect(runs.size() == 1 && runs[0].count == 6 && indices == std::vector<std::uint32_t>({ 0, 1, 2, 6, 7, 8 }),
           "non-contiguous groups of one state merge into one run");
    // A state change between them makes two runs.
    BuildArm(std::vector<std::uint32_t>{ 0, 2 }, view, std::vector<std::int32_t>{ 0, 0, 1, 0 },
             std::vector<std::int32_t>{ 0, 0, 0, 0 }, indices, runs);
    expect(runs.size() == 2, "a state change starts a new run");

    if (failures == 0) std::fprintf(stderr, "%s self-check ok\n", kTag);
    return failures == 0 ? 0 : 2;
}

}  // namespace

int main(int argc, char** argv) {
    Args a;
    if (!ParseArgs(argc, argv, a) || (!a.selfCheck && !ValidateArgs(a))) {
        Usage();
        return 2;
    }
    try {
        if (a.selfCheck) return RunX112SelfCheck();
        nosp::render::MeshLoadResult mesh;
        if (!LoadMesh(a.meshPath, mesh)) return 2;
        const std::span<const Triangle> tris{ mesh.mesh.triangles };
        const Topology topo = AnalyseTopology(tris);
        const Groups groups = BuildGroups(tris, topo, a.maxGroup);
        return a.mode == "depth" ? RunDepth(a, tris, groups) : RunTime(a, tris, topo, groups);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
