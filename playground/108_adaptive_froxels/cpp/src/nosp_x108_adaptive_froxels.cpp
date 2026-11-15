// Playground idea 108 (adaptive froxel resolution per region from the camera position): the tool, as a STANDALONE project.
// Plan: .ignore/implementation/plan_adaptive_froxels.md, sections 3.2 to 3.5 (REDESIGNED 2026-11-13).
//
// What it does. The froxel fog pass runs over a 10 x 5 screen tile grid. Each tile is drawn at its own level (0, 1 or 2:
// 80 x 45, 160 x 90 or 320 x 180 cells in x and y, 64 depth slices). The slices are RGBA32F textures in one atlas of 560 x
// 180 texels (level blocks side by side, x108_levels.hpp). For each slice one draw of the tiles (a static VAO built before
// the timed loop) is made; a
// fragment reads the previous slice (transmittance and in-scatter so far), adds its light and fog and writes the next one.
// A timing query brackets N = 64 whole passes (GL_TIME_ELAPSED, idea 97's timer); every arm issues the same GL calls per
// slice, so the arms differ only in what the GPU fills.
//
// Modes.
//   --mode timing  per pose row of --view-rows, per arm: warm-up rounds, then timed rounds (one query per arm per round, in
//                  idea 80's order: a random order per round, no arm twice in a row, also across rounds). Writes
//                  PREFIX_timing.csv: '# key=value' header lines, then one row per (view, arm) with the columns of the
//                  Python core's TIMING_COLUMNS. gpu_ns_* and cpu_ns_* are per pass (query time / N).
//   --mode labels  per pose row, one full untimed pass per level (all tiles at 0, all at 1, all at 2 = the reference). Writes
//                  PREFIX_tile_error.bin: float32 (rows, 50 tiles, 3 levels), the mean absolute transmittance error of each
//                  level on each tile against the reference, and PREFIX_labels_header.txt.
//   --self-check   the level table and the atlas layout (no GL).
//
// Arms: NAME=fixed (every tile at level 1), NAME=reference (every tile at level 2), NAME=map:PATH (a uint8 (views, 50) file,
// row k for row k of --view-rows, level 0..2 per tile). Image error: mean absolute difference of the transmittance channel
// against the reference grid, per tile, from the last slice of one untimed pass.
//
// Exit codes (as idea 92): 0 PASS, 1 ERROR, 2 usage or a missing input, 3 not on AC power without --allow-battery.

#include "x108_levels.hpp"

#include "PowerStatus.hpp"
#include "raylib.h"
#include "rlgl.h"
#include "x97_gl_timer.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <numeric>
#include <random>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>

// Main session fix 2026-11-14: ask the hybrid laptop's drivers for the discrete GPU (the gate requires the RTX 3080 renderer;
// without these exports the quick run of idea 106 drew on the integrated AMD GPU).
#if defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
#endif

namespace {

namespace x108 = nosp::x108;

constexpr int kExitPass = 0;
constexpr int kExitError = 1;
constexpr int kExitUsage = 2;
constexpr int kExitPower = 3;
constexpr int kPassesPerQuery = 64;
constexpr int kMaxLights = 8;
constexpr int kMaxFog = 4;
constexpr float kAspect = 16.0f / 9.0f;  // 320 x 180

enum class Mode { None, Timing, Labels };

struct Arm {
    std::string name;
    int fixedLevel = -1;   // >= 0: every tile at this level
    std::string mapPath;   // else: a uint8 (views, tiles) file
};

struct Options {
    Mode mode = Mode::None;
    bool selfCheck = false;
    bool allowBattery = false;
    bool noDiscrete = false;
    std::string scene;
    std::string poses;
    std::string viewRows;
    std::string out;
    int warmup = 5;
    int repeats = 20;
    unsigned long long orderSeed = 0;
    std::vector<Arm> arms;
};

struct Vec3 {
    float x = 0, y = 0, z = 0;
};

Vec3 operator-(Vec3 a, Vec3 b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
Vec3 operator*(Vec3 a, float s) { return {a.x * s, a.y * s, a.z * s}; }
Vec3 operator+(Vec3 a, Vec3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
float Dot(Vec3 a, Vec3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
Vec3 Cross(Vec3 a, Vec3 b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
Vec3 Normalise(Vec3 a) {
    const float n = std::sqrt(Dot(a, a));
    return n > 0.0f ? a * (1.0f / n) : a;
}

struct Pose {
    Vec3 eye, target, up;
    float fovyDeg = 0.0f;
};

struct Scene {
    float nearD = 0.0f;
    float farD = 0.0f;
    std::vector<std::array<float, 7>> lights;  // position, colour, range
    std::vector<std::array<float, 7>> fog;     // centre, half extent, density
};

struct Vtx {
    float px, py;  // clip space, the atlas rectangle
    float u, v;    // the froxel's NDC in its level grid, interpolated across the cells
};

// ---- command line and inputs ----------------------------------------------------------------------------------------

void PrintUsage() {
    std::fputs(
        "usage: nosp_x108_adaptive_froxels --self-check\n"
        "       nosp_x108_adaptive_froxels --mode timing|labels --scene TXT --poses CSV --view-rows TXT --out PREFIX\n"
        "           [--warmup N] [--repeats N] [--order-seed S] --arm NAME=fixed|reference|map:PATH ...\n"
        "           [--allow-battery] [--no-discrete]\n",
        stderr);
}

bool ParseArm(std::string_view text, Arm& arm, std::string& error) {
    const std::size_t eq = text.find('=');
    if (eq == std::string_view::npos || eq == 0) {
        error = "an arm must be NAME=KIND, got '" + std::string(text) + "'";
        return false;
    }
    arm.name = std::string(text.substr(0, eq));
    const std::string_view kind = text.substr(eq + 1);
    if (kind == "fixed") {
        arm.fixedLevel = x108::kFixedLevel;
    } else if (kind == "reference") {
        arm.fixedLevel = x108::kReferenceLevel;
    } else if (kind.starts_with("map:") && kind.size() > 4) {
        arm.mapPath = std::string(kind.substr(4));  // the rest, drive letters and colons included
    } else {
        error = "unknown arm kind '" + std::string(kind) + "' (fixed, reference or map:PATH)";
        return false;
    }
    return true;
}

bool ParseArgs(int argc, char** argv, Options& o, std::string& error) {
    auto value = [&](int& i, std::string& dst) -> bool {
        if (i + 1 >= argc) {
            error = std::string("missing value for ") + argv[i];
            return false;
        }
        dst = argv[++i];
        return true;
    };
    auto integer = [&](int& i, auto& dst) -> bool {
        std::string text;
        if (!value(i, text)) return false;
        const char* first = text.data();
        const char* last = text.data() + text.size();
        const auto [ptr, ec] = std::from_chars(first, last, dst);
        if (ec != std::errc{} || ptr != last) {
            error = std::string("not a number for ") + argv[i - 1] + ": " + text;
            return false;
        }
        return true;
    };
    for (int i = 1; i < argc; ++i) {
        const std::string_view a = argv[i];
        bool ok = true;
        if (a == "--self-check") {
            o.selfCheck = true;
        } else if (a == "--allow-battery") {
            o.allowBattery = true;
        } else if (a == "--no-discrete") {
            o.noDiscrete = true;
        } else if (a == "--mode") {
            std::string m;
            ok = value(i, m);
            if (ok && m == "timing") o.mode = Mode::Timing;
            else if (ok && m == "labels") o.mode = Mode::Labels;
            else if (ok) { error = "mode must be timing or labels"; ok = false; }
        } else if (a == "--scene") ok = value(i, o.scene);
        else if (a == "--poses") ok = value(i, o.poses);
        else if (a == "--view-rows") ok = value(i, o.viewRows);
        else if (a == "--out") ok = value(i, o.out);
        else if (a == "--warmup") ok = integer(i, o.warmup);
        else if (a == "--repeats") ok = integer(i, o.repeats);
        else if (a == "--order-seed") ok = integer(i, o.orderSeed);
        else if (a == "--arm") {
            std::string text;
            ok = value(i, text);
            Arm arm;
            if (ok && ParseArm(text, arm, error)) o.arms.push_back(std::move(arm));
            else ok = false;
        } else {
            error = "unknown argument " + std::string(a);
            return false;
        }
        if (!ok) return false;
    }
    return true;
}

bool FileExists(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    return f.good();
}

std::vector<unsigned char> ReadBytes(const std::string& path, std::string& error) {
    std::ifstream f(path, std::ios::binary);
    if (!f) {
        error = "cannot open " + path;
        return {};
    }
    return std::vector<unsigned char>(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
}

bool ReadViewRows(const std::string& path, std::vector<int>& rows, std::string& error) {
    std::ifstream f(path);
    if (!f) {
        error = "cannot open " + path;
        return false;
    }
    std::string line;
    while (std::getline(f, line)) {
        if (line.empty() || line.front() == '#') continue;
        int v = 0;
        const auto [ptr, ec] = std::from_chars(line.data(), line.data() + line.size(), v);
        if (ec != std::errc{} || v < 0) {
            error = "a view row is not a non-negative integer: " + line;
            return false;
        }
        rows.push_back(v);
    }
    if (rows.empty()) {
        error = "no view rows in " + path;
        return false;
    }
    return true;
}

// The scene text the flow writes: 'near X', 'far X', 'light x y z r g b range' lines and 'fog cx cy cz hx hy hz density'.
bool ReadScene(const std::string& path, Scene& scene, std::string& error) {
    std::ifstream f(path);
    if (!f) {
        error = "cannot open " + path;
        return false;
    }
    std::string line;
    while (std::getline(f, line)) {
        if (line.empty() || line.front() == '#') continue;
        std::istringstream in(line);
        std::string key;
        in >> key;
        if (key == "near") {
            in >> scene.nearD;
        } else if (key == "far") {
            in >> scene.farD;
        } else if (key == "light" || key == "fog") {
            std::array<float, 7> v{};
            for (float& x : v) in >> x;
            if (!in) {
                error = "a " + key + " line has fewer than 7 numbers in " + path;
                return false;
            }
            (key == "light" ? scene.lights : scene.fog).push_back(v);
        } else {
            error = "unknown scene key '" + key + "' in " + path;
            return false;
        }
    }
    if (!(scene.nearD > 0.0f && scene.farD > scene.nearD)) {
        error = "the scene needs 0 < near < far";
        return false;
    }
    if (scene.lights.empty() || scene.lights.size() > kMaxLights || scene.fog.size() > kMaxFog) {
        error = "the scene needs 1 to 8 lights and at most 4 fog volumes";
        return false;
    }
    return true;
}

// The pose file of idea 79 (comment lines skipped): columns px,py,pz,tx,ty,tz,ux,uy,uz,fovy and index. Returns the poses
// indexed by `index`; a missing index is left as a zero pose and never read (the view rows name only present indices).
bool ReadPoses(const std::string& path, std::vector<Pose>& poses, std::string& error) {
    std::ifstream f(path);
    if (!f) {
        error = "cannot open " + path;
        return false;
    }
    std::vector<std::string> names;
    std::string line;
    std::vector<std::vector<std::string>> body;
    while (std::getline(f, line)) {
        if (line.empty() || line.front() == '#') continue;
        std::vector<std::string> cells;
        std::string cell;
        std::istringstream in(line);
        while (std::getline(in, cell, ',')) cells.push_back(cell);
        if (names.empty()) names = cells;
        else body.push_back(cells);
    }
    auto col = [&](const char* name) -> int {
        for (std::size_t i = 0; i < names.size(); ++i) {
            if (names[i] == name) return static_cast<int>(i);
        }
        return -1;
    };
    const int ci = col("index"), cpx = col("px"), cpy = col("py"), cpz = col("pz"), ctx = col("tx"), cty = col("ty"),
              ctz = col("tz"), cux = col("ux"), cuy = col("uy"), cuz = col("uz"), cfov = col("fovy");
    if (ci < 0 || cpx < 0 || cpy < 0 || cpz < 0 || ctx < 0 || cty < 0 || ctz < 0 || cux < 0 || cuy < 0 || cuz < 0 ||
        cfov < 0) {
        error = path + ": a pose column is missing (index, px..pz, tx..tz, ux..uz, fovy)";
        return false;
    }
    int max_index = -1;
    for (const auto& r : body) {
        if (static_cast<int>(r.size()) <= cfov) {
            error = path + ": a pose row is short";
            return false;
        }
        max_index = std::max(max_index, std::stoi(r[ci]));
    }
    poses.assign(static_cast<std::size_t>(max_index + 1), Pose{});
    for (const auto& r : body) {
        Pose p;
        p.eye = {std::stof(r[cpx]), std::stof(r[cpy]), std::stof(r[cpz])};
        p.target = {std::stof(r[ctx]), std::stof(r[cty]), std::stof(r[ctz])};
        p.up = {std::stof(r[cux]), std::stof(r[cuy]), std::stof(r[cuz])};
        p.fovyDeg = std::stof(r[cfov]);
        poses[static_cast<std::size_t>(std::stoi(r[ci]))] = p;
    }
    return true;
}

// The map file: uint8 (views, tiles), row k for view-row k, every value 0..2.
bool ReadMap(const std::string& path, std::size_t views, std::vector<unsigned char>& levels, std::string& error) {
    levels = ReadBytes(path, error);
    if (!error.empty()) return false;
    const std::size_t want = views * static_cast<std::size_t>(x108::kTileCount);
    if (levels.size() != want) {
        error = path + ": " + std::to_string(levels.size()) + " bytes, expected " + std::to_string(want) + " (views x tiles)";
        return false;
    }
    for (unsigned char l : levels) {
        if (l >= x108::kLevels) {
            error = path + ": a tile level is not 0, 1 or 2";
            return false;
        }
    }
    return true;
}

// ---- tiles, quads and the order rule ----------------------------------------------------------------------------------

// The level of every tile of one view (50 entries) for an arm.
std::array<unsigned char, x108::kTileCount> ArmLevels(const Arm& arm, const std::vector<unsigned char>& map, std::size_t row) {
    std::array<unsigned char, x108::kTileCount> out{};
    for (int t = 0; t < x108::kTileCount; ++t) {
        out[static_cast<std::size_t>(t)] = arm.fixedLevel >= 0 ? static_cast<unsigned char>(arm.fixedLevel)
                                                                : map[row * x108::kTileCount + static_cast<std::size_t>(t)];
    }
    return out;
}

std::string Fnv1aHex(const std::array<unsigned char, x108::kTileCount>& levels) {
    std::uint64_t h = 1469598103934665603ULL;
    for (unsigned char b : levels) {
        h ^= b;
        h *= 1099511628211ULL;
    }
    char buf[32];
    std::snprintf(buf, sizeof buf, "%016llx", static_cast<unsigned long long>(h));
    return buf;
}

// The quads of one view's levels: 4 vertices per tile, at its own cells of the atlas block of its level.
std::vector<Vtx> BuildQuads(const std::array<unsigned char, x108::kTileCount>& levels) {
    std::vector<Vtx> out;
    out.reserve(static_cast<std::size_t>(x108::kTileCount) * 4);
    for (int t = 0; t < x108::kTileCount; ++t) {
        const int lvl = levels[static_cast<std::size_t>(t)];
        const x108::FroxelDims d = x108::FroxelDimsOf(lvl);
        const int cw = d.x / x108::kTilesX, ch = d.y / x108::kTilesY;
        const int tx = t % x108::kTilesX, ty = t / x108::kTilesX;
        const int x0 = tx * cw, x1 = x0 + cw, y0 = ty * ch, y1 = y0 + ch;
        const int off = x108::AtlasOffsetOf(lvl);
        auto clipX = [](float ax) { return -1.0f + 2.0f * ax / static_cast<float>(x108::kAtlasWidth); };
        auto clipY = [](float ay) { return 1.0f - 2.0f * ay / static_cast<float>(x108::kAtlasHeight); };
        auto ndcX = [&](int x) { return -1.0f + 2.0f * static_cast<float>(x) / static_cast<float>(d.x); };
        auto ndcY = [&](int y) { return 1.0f - 2.0f * static_cast<float>(y) / static_cast<float>(d.y); };
        const int corners[4][2] = {{x0, y0}, {x1, y0}, {x1, y1}, {x0, y1}};
        for (const auto& c : corners) {
            out.push_back(Vtx{clipX(static_cast<float>(off + c[0])), clipY(static_cast<float>(c[1])), ndcX(c[0]), ndcY(c[1])});
        }
    }
    return out;
}

// Order rule (idea 80): each round a random permutation of the arms; a round never starts with the arm the last one ended on.
class OrderRule {
public:
    OrderRule(std::size_t arms, unsigned long long seed) : rng_(seed), perm_(arms) {
        std::iota(perm_.begin(), perm_.end(), 0);
    }
    std::vector<std::size_t> Next() {
        for (int attempt = 0; attempt < 10000; ++attempt) {
            std::shuffle(perm_.begin(), perm_.end(), rng_);
            if (perm_.size() < 2 || perm_.front() != last_) break;
        }
        last_ = perm_.back();
        return perm_;
    }

private:
    std::mt19937_64 rng_;
    std::vector<std::size_t> perm_;
    std::size_t last_ = static_cast<std::size_t>(-1);
};

// ---- GL: the atlas, the shader and one pass ------------------------------------------------------------------------------

const char* kVertexShader = R"GLSL(#version 330 core
in vec3 vertexPosition;
in vec2 vertexTexCoord;
out vec2 vNdc;
void main() {
    vNdc = vertexTexCoord;
    gl_Position = vec4(vertexPosition, 1.0);
}
)GLSL";

const char* kFragmentShader = R"GLSL(#version 330 core
in vec2 vNdc;
out vec4 fragColor;
const int kSubSteps = 8;     // depth sub-steps per froxel (the per-froxel work of the timed pass)
uniform sampler2D prevTex;   // the previous slice, explicitly on texture unit 0
uniform int hasPrev;
uniform int slice;
uniform float nearD;
uniform float farD;
uniform vec3 eye;
uniform vec3 camRight;
uniform vec3 camUp;
uniform vec3 camFwd;
uniform float tanY;
uniform float aspect;
uniform int lightCount;
uniform vec4 lightPos[8];    // xyz position, w range
uniform vec4 lightCol[8];    // rgb colour
uniform int fogCount;
uniform vec4 fogCentre[4];   // xyz centre, w density (per world unit)
uniform vec4 fogHalf[4];     // xyz half extent
void main() {
    vec3 dir = normalize(camFwd + vNdc.x * aspect * tanY * camRight + vNdc.y * tanY * camUp);
    float cosA = dot(dir, camFwd);
    float ratio = farD / nearD;
    float z0 = nearD * pow(ratio, float(slice) / 64.0);
    float z1 = nearD * pow(ratio, float(slice + 1) / 64.0);
    float t0 = z0 / cosA;
    float t1 = z1 / cosA;
    vec4 prev = (hasPrev != 0) ? texelFetch(prevTex, ivec2(gl_FragCoord.xy), 0) : vec4(0.0, 0.0, 0.0, 1.0);
    vec3 S = prev.rgb;
    float T = prev.a;
    float dt = (t1 - t0) / float(kSubSteps);
    for (int s = 0; s < kSubSteps; ++s) {
        float t = t0 + (float(s) + 0.5) * dt;
        vec3 p = eye + dir * t;
        float sigma = 0.0;
        for (int i = 0; i < fogCount; ++i) {
            if (all(lessThanEqual(abs(p - fogCentre[i].xyz), fogHalf[i].xyz))) sigma += fogCentre[i].w;
        }
        vec3 lightSum = vec3(0.0);
        for (int i = 0; i < lightCount; ++i) {
            float att = clamp(1.0 - length(p - lightPos[i].xyz) / max(lightPos[i].w, 1e-6), 0.0, 1.0);
            lightSum += lightCol[i].rgb * (att * att);
        }
        S += T * sigma * lightSum * dt;
        T *= exp(-sigma * dt);
    }
    fragColor = vec4(S, T);
}
)GLSL";

struct Locations {
    int slice = -1, hasPrev = -1, prevTex = -1, nearD = -1, farD = -1, eye = -1, camRight = -1, camUp = -1, camFwd = -1,
        tanY = -1, aspect = -1, lightCount = -1, lightPos = -1, lightCol = -1, fogCount = -1, fogCentre = -1, fogHalf = -1;
};

// One view-and-arm's tiles as a static vertex buffer: two triangles per tile, 4 floats per vertex (position xy, texcoord uv).
struct StaticQuads {
    unsigned int vao = 0;
    unsigned int vbo = 0;
    int count = 0;  // vertices
};

class FroxelGl {
public:
    FroxelGl() = default;
    FroxelGl(const FroxelGl&) = delete;
    FroxelGl& operator=(const FroxelGl&) = delete;
    ~FroxelGl() { Release(); }

    bool Init(std::string& error) {
        program_ = rlLoadShaderProgram(kVertexShader, kFragmentShader);
        if (program_ == 0) {
            error = "the froxel shader did not compile or link";
            return false;
        }
        loc_.slice = rlGetLocationUniform(program_, "slice");
        loc_.hasPrev = rlGetLocationUniform(program_, "hasPrev");
        loc_.prevTex = rlGetLocationUniform(program_, "prevTex");
        loc_.nearD = rlGetLocationUniform(program_, "nearD");
        loc_.farD = rlGetLocationUniform(program_, "farD");
        loc_.eye = rlGetLocationUniform(program_, "eye");
        loc_.camRight = rlGetLocationUniform(program_, "camRight");
        loc_.camUp = rlGetLocationUniform(program_, "camUp");
        loc_.camFwd = rlGetLocationUniform(program_, "camFwd");
        loc_.tanY = rlGetLocationUniform(program_, "tanY");
        loc_.aspect = rlGetLocationUniform(program_, "aspect");
        loc_.lightCount = rlGetLocationUniform(program_, "lightCount");
        loc_.lightPos = rlGetLocationUniform(program_, "lightPos");
        loc_.lightCol = rlGetLocationUniform(program_, "lightCol");
        loc_.fogCount = rlGetLocationUniform(program_, "fogCount");
        loc_.fogCentre = rlGetLocationUniform(program_, "fogCentre");
        loc_.fogHalf = rlGetLocationUniform(program_, "fogHalf");
        for (int& l : locs_) l = -1;
        locs_[RL_SHADER_LOC_VERTEX_POSITION] = rlGetLocationAttrib(program_, "vertexPosition");
        locs_[RL_SHADER_LOC_VERTEX_TEXCOORD01] = rlGetLocationAttrib(program_, "vertexTexCoord");
        if (locs_[RL_SHADER_LOC_VERTEX_POSITION] < 0 || locs_[RL_SHADER_LOC_VERTEX_TEXCOORD01] < 0) {
            error = "the froxel shader lacks vertexPosition or vertexTexCoord";
            return false;
        }
        // vertexColor and the matrices are not used: their locations stay -1.
        rlSetShader(program_, locs_);
        rlDisableColorBlend();       // the transmittance is written, not blended over the previous pass
        rlDisableBackfaceCulling();  // rlgl enables CULL_FACE; the tile triangles are not wound for it
        for (int s = 0; s < x108::kDepthSlices; ++s) {
            tex_[s] = rlLoadTexture(nullptr, x108::kAtlasWidth, x108::kAtlasHeight, RL_PIXELFORMAT_UNCOMPRESSED_R32G32B32A32, 1);
            fbo_[s] = rlLoadFramebuffer();
            if (tex_[s] == 0 || fbo_[s] == 0) {
                error = "could not create the atlas texture or framebuffer of slice " + std::to_string(s);
                return false;
            }
            rlFramebufferAttach(fbo_[s], tex_[s], RL_ATTACHMENT_COLOR_CHANNEL0, RL_ATTACHMENT_TEXTURE2D, 0);
            if (!rlFramebufferComplete(fbo_[s])) {
                error = "framebuffer of slice " + std::to_string(s) + " is incomplete";
                return false;
            }
        }
        return true;
    }

    // Camera, lights and fog of one view (set once per view; the program keeps them for every arm).
    void SetView(const Pose& pose, const Scene& scene) {
        const Vec3 fwd = Normalise(pose.target - pose.eye);
        const Vec3 right = Normalise(Cross(fwd, pose.up));
        const Vec3 up = Cross(right, fwd);
        const float tanY = std::tan(pose.fovyDeg * 3.14159265358979f / 360.0f);
        rlSetShader(program_, locs_);
        rlEnableShader(program_);
        const int unit0 = 0;
        rlSetUniform(loc_.prevTex, &unit0, RL_SHADER_UNIFORM_INT, 1);
        SetVec3(loc_.eye, pose.eye);
        SetVec3(loc_.camRight, right);
        SetVec3(loc_.camUp, up);
        SetVec3(loc_.camFwd, fwd);
        SetFloat(loc_.tanY, tanY);
        SetFloat(loc_.aspect, kAspect);
        SetFloat(loc_.nearD, scene.nearD);
        SetFloat(loc_.farD, scene.farD);
        std::array<float, 4 * kMaxLights> lp{}, lc{};
        for (std::size_t i = 0; i < scene.lights.size(); ++i) {
            const auto& l = scene.lights[i];
            for (int k = 0; k < 3; ++k) {
                lp[4 * i + static_cast<std::size_t>(k)] = l[static_cast<std::size_t>(k)];
                lc[4 * i + static_cast<std::size_t>(k)] = l[static_cast<std::size_t>(3 + k)];
            }
            lp[4 * i + 3] = l[6];
        }
        std::array<float, 4 * kMaxFog> fc{}, fh{};
        for (std::size_t i = 0; i < scene.fog.size(); ++i) {
            const auto& f = scene.fog[i];
            for (int k = 0; k < 3; ++k) {
                fc[4 * i + static_cast<std::size_t>(k)] = f[static_cast<std::size_t>(k)];
                fh[4 * i + static_cast<std::size_t>(k)] = f[static_cast<std::size_t>(3 + k)];
            }
            fc[4 * i + 3] = f[6];
        }
        const int nl = static_cast<int>(scene.lights.size()), nf = static_cast<int>(scene.fog.size());
        rlSetUniform(loc_.lightCount, &nl, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(loc_.lightPos, lp.data(), RL_SHADER_UNIFORM_VEC4, kMaxLights);
        rlSetUniform(loc_.lightCol, lc.data(), RL_SHADER_UNIFORM_VEC4, kMaxLights);
        rlSetUniform(loc_.fogCount, &nf, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(loc_.fogCentre, fc.data(), RL_SHADER_UNIFORM_VEC4, kMaxFog);
        rlSetUniform(loc_.fogHalf, fh.data(), RL_SHADER_UNIFORM_VEC4, kMaxFog);
    }

    // The tiles of one arm as a static vertex buffer and VAO, uploaded before the timed loop (no per-slice upload).
    StaticQuads Upload(const std::vector<Vtx>& quads) {
        std::vector<float> data;
        data.reserve(quads.size() / 4 * 6 * 4);
        const int order[6] = {0, 1, 2, 0, 2, 3};
        for (std::size_t q = 0; q + 3 < quads.size(); q += 4) {
            for (int i : order) {
                const Vtx& v = quads[q + static_cast<std::size_t>(i)];
                data.push_back(v.px);
                data.push_back(v.py);
                data.push_back(v.u);
                data.push_back(v.v);
            }
        }
        StaticQuads s;
        s.count = static_cast<int>(data.size() / 4);
        s.vao = rlLoadVertexArray();
        s.vbo = rlLoadVertexBuffer(data.data(), static_cast<int>(data.size() * sizeof(float)), false);
        rlEnableVertexArray(s.vao);
        rlEnableVertexBuffer(s.vbo);
        const unsigned int pos = static_cast<unsigned int>(locs_[RL_SHADER_LOC_VERTEX_POSITION]);
        const unsigned int tex = static_cast<unsigned int>(locs_[RL_SHADER_LOC_VERTEX_TEXCOORD01]);
        rlSetVertexAttribute(pos, 2, RL_FLOAT, false, 4 * sizeof(float), 0);
        rlEnableVertexAttribute(pos);
        rlSetVertexAttribute(tex, 2, RL_FLOAT, false, 4 * sizeof(float), 2 * sizeof(float));
        rlEnableVertexAttribute(tex);
        rlDisableVertexArray();
        rlDisableVertexBuffer();
        return s;
    }

    void Free(StaticQuads& s) {
        if (s.vao != 0) rlUnloadVertexArray(s.vao);
        if (s.vbo != 0) rlUnloadVertexBuffer(s.vbo);
        s = StaticQuads{};
    }

    // One full pass: 64 slices, each a draw of the static tiles into its own slice texture.
    void Pass(const StaticQuads& s) {
        rlSetShader(program_, locs_);
        for (int k = 0; k < x108::kDepthSlices; ++k) {
            rlDrawRenderBatchActive();  // flushes nothing on the VAO path; keeps the batch state clean
            rlEnableFramebuffer(fbo_[k]);
            rlViewport(0, 0, x108::kAtlasWidth, x108::kAtlasHeight);
            // The sampler is the previous slice on unit 0; slice 0 samples slice 1 (never attached while slice 0 is drawn).
            rlActiveTextureSlot(0);
            rlEnableTexture(tex_[k > 0 ? k - 1 : 1]);
            rlEnableShader(program_);
            const int has = k > 0 ? 1 : 0;
            rlSetUniform(loc_.slice, &k, RL_SHADER_UNIFORM_INT, 1);
            rlSetUniform(loc_.hasPrev, &has, RL_SHADER_UNIFORM_INT, 1);
            rlEnableVertexArray(s.vao);
            rlDrawVertexArray(0, s.count);
            rlDisableVertexArray();
        }
        rlDisableFramebuffer();
    }

    // The last slice as RGBA32F texels, kAtlasWidth x kAtlasHeight, in GL row order (row 0 is the BOTTOM row). Call after a pass.
    std::vector<float> ReadLastSlice() {
        rlDisableFramebuffer();
        void* raw = rlReadTexturePixels(tex_[x108::kDepthSlices - 1], x108::kAtlasWidth, x108::kAtlasHeight,
                                        RL_PIXELFORMAT_UNCOMPRESSED_R32G32B32A32);
        std::vector<float> out;
        if (raw != nullptr) {
            const float* f = static_cast<const float*>(raw);
            out.assign(f, f + static_cast<std::size_t>(x108::kAtlasWidth) * x108::kAtlasHeight * 4);
            std::free(raw);
        }
        return out;
    }

private:
    void SetVec3(int loc, Vec3 v) {
        const float a[3] = {v.x, v.y, v.z};
        rlSetUniform(loc, a, RL_SHADER_UNIFORM_VEC3, 1);
    }
    void SetFloat(int loc, float v) { rlSetUniform(loc, &v, RL_SHADER_UNIFORM_FLOAT, 1); }

    void Release() {
        if (program_ != 0) rlSetShader(rlGetShaderIdDefault(), rlGetShaderLocsDefault());  // the default shader again
        for (int s = 0; s < x108::kDepthSlices; ++s) {
            if (fbo_[s] != 0) rlUnloadFramebuffer(fbo_[s]);
            if (tex_[s] != 0) rlUnloadTexture(tex_[s]);
            fbo_[s] = 0;
            tex_[s] = 0;
        }
        if (program_ != 0) rlUnloadShaderProgram(program_);
        program_ = 0;
    }

    unsigned int program_ = 0;
    int locs_[RL_MAX_SHADER_LOCATIONS] = {};
    std::array<unsigned int, x108::kDepthSlices> tex_{};
    std::array<unsigned int, x108::kDepthSlices> fbo_{};
    Locations loc_{};
};

// Image error per tile: mean |T_arm - T_ref| over the tile's 32 x 36 reference pixels. The arm's cell of a reference pixel
// (x, y) at level l is (x * W_l / 320, y * H_l / 180) in its level block.
std::array<double, x108::kTileCount> TileErrors(const std::vector<float>& arm, const std::array<unsigned char, x108::kTileCount>& levels,
                                                const std::vector<float>& ref) {
    std::array<double, x108::kTileCount> out{};
    const int refW = x108::FroxelDimsOf(x108::kReferenceLevel).x, refH = x108::FroxelDimsOf(x108::kReferenceLevel).y;
    const int tw = refW / x108::kTilesX, th = refH / x108::kTilesY;
    for (int t = 0; t < x108::kTileCount; ++t) {
        const int lvl = levels[static_cast<std::size_t>(t)];
        const x108::FroxelDims d = x108::FroxelDimsOf(lvl);
        const int off = x108::AtlasOffsetOf(lvl), roff = x108::AtlasOffsetOf(x108::kReferenceLevel);
        const int tx = t % x108::kTilesX, ty = t / x108::kTilesX;
        double sum = 0.0;
        for (int y = ty * th; y < (ty + 1) * th; ++y) {
            for (int x = tx * tw; x < (tx + 1) * tw; ++x) {
                const int xl = x * d.x / refW, yl = y * d.y / refH;
                // glGetTexImage returns row 0 at the bottom; the atlas rows count from the top (clipY), so flip them.
                const std::size_t a = (static_cast<std::size_t>(x108::kAtlasHeight - 1 - yl) * x108::kAtlasWidth + static_cast<std::size_t>(off + xl)) * 4 + 3;
                const std::size_t r = (static_cast<std::size_t>(x108::kAtlasHeight - 1 - y) * x108::kAtlasWidth + static_cast<std::size_t>(roff + x)) * 4 + 3;
                sum += std::fabs(static_cast<double>(arm[a]) - static_cast<double>(ref[r]));
            }
        }
        out[static_cast<std::size_t>(t)] = sum / (static_cast<double>(tw) * th);
    }
    return out;
}

// ---- self-check, timing and labels ---------------------------------------------------------------------------------------

int SelfCheck() {
    const x108::FroxelDims d0 = x108::FroxelDimsOf(0), d1 = x108::FroxelDimsOf(1), d2 = x108::FroxelDimsOf(2);
    const bool ok = d0.x == 80 && d0.y == 45 && d0.z == 64 && d1.x == 160 && d1.y == 90 && d1.z == 64 && d2.x == 320 &&
                    d2.y == 180 && d2.z == 64 && x108::kFixedLevel == 1 && x108::kReferenceLevel == 2 &&
                    x108::TileFroxelsOf(1) * x108::kTileCount == x108::FroxelCountOf(1) &&
                    x108::AtlasOffsetOf(1) == 80 && x108::AtlasOffsetOf(2) == 240;
    if (!ok) {
        std::fputs("self-check FAILED: the froxel levels or the atlas layout differ from plan 3.2\n", stderr);
        return kExitError;
    }
    std::printf("self-check ok: levels 0, 1, 2 = 80x45x64, 160x90x64, 320x180x64; 10 x 5 tiles; atlas 560 x 180\n");
    return kExitPass;
}

// maps[a] is arm a's uint8 (views, tiles) map; empty for a fixed arm.
int RunTiming(const Options& o, const Scene& scene, const std::vector<int>& views, const std::vector<Pose>& poses,
              const std::vector<std::vector<unsigned char>>& maps, std::string& error) {
    // Power is read before any timing; a laptop on battery throttles, so the run refuses unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !o.allowBattery) {
        std::fprintf(stderr, "nosp_x108: power %s; refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     powerStart == 0 ? "on battery" : "unknown");
        return kExitPower;
    }
    FroxelGl gl;
    if (!gl.Init(error)) return kExitError;
    nosp::x97::GpuDrawTimer timer;
    if (!timer.Init(1, error)) return kExitError;
    const std::string renderer = nosp::x97::GlString(nosp::x97::kGlRenderer);
    const std::string vendor = nosp::x97::GlString(nosp::x97::kGlVendor);

    // The arms, in the order of the header and of the rows.
    const std::size_t nArms = o.arms.size();
    OrderRule rule(nArms, o.orderSeed);
    std::size_t adjacentSame = 0;
    std::FILE* csv = std::fopen((o.out + "_timing.csv").c_str(), "wb");
    if (csv == nullptr) {
        error = "cannot write " + o.out + "_timing.csv";
        return kExitError;
    }
    std::vector<std::string> rowLines;

    std::size_t lastArm = static_cast<std::size_t>(-1);
    for (std::size_t vi = 0; vi < views.size(); ++vi) {
        const int view = views[vi];
        if (static_cast<std::size_t>(view) >= poses.size()) {
            error = "view row " + std::to_string(view) + " has no pose";
            std::fclose(csv);
            return kExitError;
        }
        gl.SetView(poses[static_cast<std::size_t>(view)], scene);

        // Quads and map facts of every arm for this view, built before any timing.
        std::vector<StaticQuads> quads(nArms);
        std::vector<std::array<unsigned char, x108::kTileCount>> levels(nArms);
        std::vector<std::string> hashes(nArms);
        for (std::size_t a = 0; a < nArms; ++a) {
            levels[a] = ArmLevels(o.arms[a], maps[a], vi);
            quads[a] = gl.Upload(BuildQuads(levels[a]));
            hashes[a] = Fnv1aHex(levels[a]);
        }
        StaticQuads refQuads = gl.Upload(BuildQuads(ArmLevels(Arm{"reference", x108::kReferenceLevel, ""}, {}, vi)));

        // Warm-up rounds (not recorded), then timed rounds. A query brackets N = 64 whole passes of one arm.
        auto runArm = [&](std::size_t a, double& gpuPerPass, double& cpuPerPass) {
            rlDrawRenderBatchActive();
            timer.Begin(0);
            const auto t0 = std::chrono::steady_clock::now();
            for (int p = 0; p < kPassesPerQuery; ++p) gl.Pass(quads[a]);
            const auto t1 = std::chrono::steady_clock::now();
            rlDrawRenderBatchActive();
            timer.End();
            nosp::x97::GlFinish();
            gpuPerPass = static_cast<double>(timer.Elapsed(0)) / kPassesPerQuery;
            cpuPerPass = std::chrono::duration<double, std::nano>(t1 - t0).count() / kPassesPerQuery;
        };
        for (int w = 0; w < o.warmup; ++w) {
            for (std::size_t a : rule.Next()) {
                double g = 0.0, c = 0.0;
                runArm(a, g, c);
                if (a == lastArm) ++adjacentSame;
                lastArm = a;
            }
        }
        std::vector<std::vector<double>> gpu(nArms), cpu(nArms);
        for (int r = 0; r < o.repeats; ++r) {
            for (std::size_t a : rule.Next()) {
                double g = 0.0, c = 0.0;
                runArm(a, g, c);
                gpu[a].push_back(g);
                cpu[a].push_back(c);
                if (a == lastArm) ++adjacentSame;
                lastArm = a;
            }
        }

        // Untimed quality pass: the reference, then each arm's last slice against it.
        gl.Pass(refQuads);
        const std::vector<float> ref = gl.ReadLastSlice();
        for (std::size_t a = 0; a < nArms; ++a) {
            gl.Pass(quads[a]);
            const std::vector<float> img = gl.ReadLastSlice();
            const auto perTile = TileErrors(img, levels[a], ref);
            double imageErr = 0.0;
            for (double e : perTile) imageErr += e;
            imageErr /= x108::kTileCount;

            std::array<long long, x108::kLevels> counts{};
            long long froxels = 0, differ = 0;
            for (unsigned char l : levels[a]) {
                ++counts[l];
                froxels += x108::TileFroxelsOf(l);
                if (l != x108::kFixedLevel) ++differ;
            }
            auto median = [](std::vector<double> v) {
                std::sort(v.begin(), v.end());
                const std::size_t n = v.size();
                return n % 2 == 1 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
            };
            char line[512];
            std::snprintf(line, sizeof line, "%d,%s,%lld,%lld,%lld,%lld,%lld,%s,%.3f,%.3f,%.3f,%.9f\n", view,
                          o.arms[a].name.c_str(), froxels, counts[0], counts[1], counts[2], differ, hashes[a].c_str(),
                          median(gpu[a]), *std::min_element(gpu[a].begin(), gpu[a].end()), median(cpu[a]), imageErr);
            rowLines.emplace_back(line);
        }
        for (StaticQuads& q : quads) gl.Free(q);
        gl.Free(refQuads);
        std::fprintf(stderr, "nosp_x108: view %d done (%zu of %zu)\n", view, vi + 1, views.size());
    }

    const int powerEnd = nosp::tools::AcLineStatus();
    std::fprintf(csv, "# renderer=%s\n# vendor=%s\n", renderer.c_str(), vendor.c_str());
    std::fprintf(csv, "# order_seed=%llu\n# warmup=%d\n# repeats=%d\n# passes_per_query=%d\n", o.orderSeed, o.warmup,
                 o.repeats, kPassesPerQuery);
    std::fprintf(csv, "# power_start=%d\n# power_end=%d\n# allow_battery=%d\n# no_discrete=%d\n", powerStart, powerEnd,
                 o.allowBattery ? 1 : 0, o.noDiscrete ? 1 : 0);
    std::fprintf(csv, "# adjacent_same_arm=%zu\n# views=%zu\n# arms=", adjacentSame, views.size());
    for (std::size_t a = 0; a < nArms; ++a) std::fprintf(csv, "%s%s", a ? "," : "", o.arms[a].name.c_str());
    std::fprintf(csv, "\nview,arm,froxels,tiles_level0,tiles_level1,tiles_level2,tiles_differ_from_fixed,map_hash,"
                      "gpu_ns_median,gpu_ns_min,cpu_ns_median,image_error_mean\n");
    for (const std::string& l : rowLines) std::fputs(l.c_str(), csv);
    std::fclose(csv);
    return kExitPass;
}

// Labels: per pose row, the reference pass and one pass per level (all tiles at that level). Error per tile and level.
int RunLabels(const Options& o, const Scene& scene, const std::vector<int>& views, const std::vector<Pose>& poses,
              std::string& error) {
    FroxelGl gl;
    if (!gl.Init(error)) return kExitError;
    const std::string renderer = nosp::x97::GlString(nosp::x97::kGlRenderer);
    std::vector<float> out;
    out.reserve(views.size() * x108::kTileCount * 3);
    for (int view : views) {
        if (static_cast<std::size_t>(view) >= poses.size()) {
            error = "view row " + std::to_string(view) + " has no pose";
            return kExitError;
        }
        gl.SetView(poses[static_cast<std::size_t>(view)], scene);
        const auto all2 = ArmLevels(Arm{"reference", x108::kReferenceLevel, ""}, {}, 0);
        StaticQuads refQ = gl.Upload(BuildQuads(all2));
        gl.Pass(refQ);
        gl.Free(refQ);
        const std::vector<float> ref = gl.ReadLastSlice();
        std::array<std::array<double, x108::kTileCount>, x108::kLevels> err{};
        for (int l = 0; l < x108::kLevels; ++l) {
            const auto lv = ArmLevels(Arm{"level", l, ""}, {}, 0);
            StaticQuads lq = gl.Upload(BuildQuads(lv));
            gl.Pass(lq);
            gl.Free(lq);
            err[static_cast<std::size_t>(l)] = TileErrors(gl.ReadLastSlice(), lv, ref);
        }
        for (int t = 0; t < x108::kTileCount; ++t) {
            for (int l = 0; l < x108::kLevels; ++l) out.push_back(static_cast<float>(err[static_cast<std::size_t>(l)][static_cast<std::size_t>(t)]));
        }
    }
    const std::string path = o.out + "_tile_error.bin";
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) {
        error = "cannot write " + path;
        return kExitError;
    }
    const bool wrote = std::fwrite(out.data(), sizeof(float), out.size(), f) == out.size();
    std::fclose(f);
    if (!wrote) {
        error = "short write to " + path;
        return kExitError;
    }
    std::FILE* h = std::fopen((o.out + "_labels_header.txt").c_str(), "wb");
    if (h != nullptr) {
        std::fprintf(h, "renderer=%s\nrows=%zu\ntiles=%d\nlevels=3\nlayout=float32 (rows, tiles, levels), little endian\n",
                     renderer.c_str(), views.size(), x108::kTileCount);
        std::fclose(h);
    }
    return kExitPass;
}

}  // namespace

int main(int argc, char** argv) {
    Options o;
    if (argc < 2) {
        PrintUsage();
        return kExitUsage;
    }
    std::string error;
    if (!ParseArgs(argc, argv, o, error)) {
        std::fprintf(stderr, "nosp_x108: %s\n", error.c_str());
        PrintUsage();
        return kExitUsage;
    }
    if (o.selfCheck) return SelfCheck();
    if (o.mode == Mode::None) {
        PrintUsage();
        return kExitUsage;
    }
    if (o.scene.empty() || o.poses.empty() || o.viewRows.empty() || o.out.empty()) {
        std::fputs("nosp_x108: --scene, --poses, --view-rows and --out are required\n", stderr);
        return kExitUsage;
    }
    for (const std::string* path : {&o.scene, &o.poses, &o.viewRows}) {
        if (!FileExists(*path)) {
            std::fprintf(stderr, "nosp_x108: missing input %s\n", path->c_str());
            return kExitUsage;
        }
    }
    if (o.mode == Mode::Timing) {
        if (o.arms.empty()) {
            std::fputs("nosp_x108: timing needs at least one --arm\n", stderr);
            return kExitUsage;
        }
        for (const Arm& arm : o.arms) {
            if (arm.fixedLevel < 0 && !FileExists(arm.mapPath)) {
                std::fprintf(stderr, "nosp_x108: arm %s: missing map file %s\n", arm.name.c_str(), arm.mapPath.c_str());
                return kExitUsage;
            }
        }
        if (o.warmup < 0 || o.repeats < 1) {
            std::fputs("nosp_x108: warmup must be 0 or more and repeats 1 or more\n", stderr);
            return kExitUsage;
        }
    }

    Scene scene;
    if (!ReadScene(o.scene, scene, error)) {
        std::fprintf(stderr, "nosp_x108: %s\n", error.c_str());
        return kExitError;
    }
    std::vector<Pose> poses;
    if (!ReadPoses(o.poses, poses, error)) {
        std::fprintf(stderr, "nosp_x108: %s\n", error.c_str());
        return kExitError;
    }
    std::vector<int> views;
    if (!ReadViewRows(o.viewRows, views, error)) {
        std::fprintf(stderr, "nosp_x108: %s\n", error.c_str());
        return kExitError;
    }

    // One map per arm (empty for a fixed arm), in the order of --arm.
    std::vector<std::vector<unsigned char>> maps(o.arms.size());
    if (o.mode == Mode::Timing) {
        for (std::size_t a = 0; a < o.arms.size(); ++a) {
            if (o.arms[a].fixedLevel >= 0) continue;
            if (!ReadMap(o.arms[a].mapPath, views.size(), maps[a], error)) {
                std::fprintf(stderr, "nosp_x108: arm %s: %s\n", o.arms[a].name.c_str(), error.c_str());
                return kExitError;
            }
        }
    }

    // A window (hidden) owns the GL context; it is closed last.
    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(16, 16, "nosp_x108_adaptive_froxels");
    if (!IsWindowReady()) {
        std::fputs("nosp_x108: cannot open the hidden window\n", stderr);
        return kExitError;
    }
    int status = kExitError;
    if (o.mode == Mode::Labels) {
        status = RunLabels(o, scene, views, poses, error);
    } else {
        status = RunTiming(o, scene, views, poses, maps, error);
    }
    if (status != kExitPass && !error.empty()) std::fprintf(stderr, "nosp_x108: %s\n", error.c_str());
    CloseWindow();
    return status;
}
