// Playground idea 119 (learned reflection probe choice per region from the camera position): the GPU tool, as a STANDALONE
// project. It draws one mesh with a reflective shader that fetches one or two probe tiles per fragment, the tiles and the
// choice per view coming from CSV files. A ground-truth shader traces each fragment's reflection to the environment sphere from
// the fragment's own position, so the image error of each arm is measured against the truth, not against another arm.
// Plan: .ignore/implementation/plan_reflection_probe_choice.md, sections 3.4, 3.6 and 4.
//
// Modes.
//   draw (default): per round and per view, every arm's draws are timed in one query each, in a seeded order (idea 80's rule);
//                   the CSV holds the median and minimum per draw, per view and arm, and the probes each arm samples.
//   labels:         per training view, the image error of each single-probe frame against the truth; the flow takes the argmin.
//   quality:        per held-out view, the image error of each arm's frame against the truth (mean absolute RGB byte difference).
// Timing is idea 97's GL_TIME_ELAPSED (compiled by path). The AC power check is src/tools/PowerStatusWin.cpp, compiled by path.
// The mesh is loaded with raylib's LoadModel; when the file has no normals, face-averaged normals are computed here.
// It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin (cpp/build_tool.bat).

#include "raylib.h"
#include "rlgl.h"
#include "PowerStatus.hpp"   // nosp::tools::AcLineStatus, from src/tools
#include "x97_gl_timer.hpp"  // idea 97's timer, compiled by path (playground/97_occlusion_pick_cost/cpp/src)

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <numeric>
#include <random>
#include <string>
#include <vector>

#if defined(_WIN32) && defined(NOSP_X119_DISCRETE_EXPORTS) && NOSP_X119_DISCRETE_EXPORTS
// The hybrid-graphics hints the driver reads when the exe starts (as idea 97's tool does).
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 0x00000001UL;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
#endif

namespace nosp::x119 {
namespace {

constexpr int kExitOk = 0;
constexpr int kExitError = 1;
constexpr int kExitUsage = 2;
constexpr int kExitNoAcPower = 3;
constexpr const char* kToolName = "nosp_x119_reflection_probe_choice";
constexpr int kNormalAttrib = 2;     // raylib's RL_DEFAULT_SHADER_ATTRIB_LOCATION_NORMAL
constexpr int kMaxOrderDraws = 10000;
constexpr int kEnvWaves = 9;         // ENV_WAVES in reflection_probe_core.py

// Vertex stage: raylib's default attribute and uniform names (vertexPosition, vertexNormal, mvp, matModel).
constexpr const char* kVertexShader = R"GLSL(#version 330
in vec3 vertexPosition;
in vec3 vertexNormal;
uniform mat4 mvp;
uniform mat4 matModel;
out vec3 fragWorldPos;
out vec3 fragNormal;
void main()
{
    vec4 world = matModel * vec4(vertexPosition, 1.0);
    fragWorldPos = world.xyz;
    fragNormal = mat3(matModel) * vertexNormal;
    gl_Position = mvp * vec4(vertexPosition, 1.0);
}
)GLSL";

// Fragment stage. Probe path: the reflected direction maps to (u, v) in one probe tile of the atlas; one sample when samples is
// 1, two blended by weight0 when samples is 2. Truth path (truthMode 1): the reflection is traced from the fragment's own
// position to the environment sphere (centre rigCentre, radius envRadius) and the environment is read at that point's direction
// from the rig. envColour is the GLSL twin of reflection_probe_core.env_colour; the coefficients are the same numbers.
constexpr const char* kFragmentShader = R"GLSL(#version 330
in vec3 fragWorldPos;
in vec3 fragNormal;
uniform sampler2D texture0;
uniform vec3 eyePos;
uniform float probes;
uniform int samples;
uniform int probe0;
uniform int probe1;
uniform float weight0;
uniform int truthMode;
uniform vec3 rigCentre;
uniform float envRadius;
uniform vec3 waveK[9];
uniform float wavePhase[9];
uniform vec3 waveAmp[9];
out vec4 finalColor;

vec3 tileColour(int p, vec2 uv)
{
    float u = (float(p) + clamp(uv.x, 0.0, 1.0)) / probes;
    return texture(texture0, vec2(u, uv.y)).rgb;
}

vec3 envColour(vec3 w)
{
    vec3 s = vec3(0.0);
    for (int i = 0; i < 9; ++i) s += waveAmp[i] * cos(dot(waveK[i], w) + wavePhase[i]);
    return clamp(vec3(0.5) + s / 6.0, vec3(0.0), vec3(1.0));
}

void main()
{
    float len = length(fragNormal);
    vec3 n = len > 1e-12 ? fragNormal / len : vec3(0.0, 1.0, 0.0);
    vec3 v = normalize(fragWorldPos - eyePos);
    vec3 r = reflect(v, n);
    if (truthMode != 0) {
        vec3 oc = fragWorldPos - rigCentre;
        float b = dot(oc, r);
        float c = dot(oc, oc) - envRadius * envRadius;     // the fragment is inside the sphere: one positive root
        float t = -b + sqrt(max(b * b - c, 0.0));
        finalColor = vec4(envColour(normalize(fragWorldPos + r * t - rigCentre)), 1.0);
        return;
    }
    vec2 uv = vec2(atan(r.z, r.x) / (2.0 * 3.14159265) + 0.5, acos(clamp(r.y, -1.0, 1.0)) / 3.14159265);
    vec3 c = tileColour(probe0, uv);
    if (samples >= 2) c = weight0 * c + (1.0 - weight0) * tileColour(probe1, uv);
    finalColor = vec4(c, 1.0);
}
)GLSL";

struct ChoiceSpec {
    std::string name;
    std::string path;
};

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::string mode = "draw";
    std::string meshPath;
    std::string posesPath;
    std::string viewRowsPath;
    std::string atlasPath;
    std::string envPath;
    std::string rigText;
    std::string outPrefix;
    std::vector<ChoiceSpec> arms;
    unsigned int probes = 0;
    unsigned int atlasSize = 0;
    unsigned int width = 0;
    unsigned int height = 0;
    unsigned int warmup = 0;
    unsigned int repeats = 0;
    unsigned int draws = 0;
    unsigned long long orderSeed = 0;
    float fovy = 0.0f;
    float envRadius = 0.0f;
};

// One view's probe choice: samples is 1 or 2; probe0 and probe1 index the atlas tiles; weight0 blends them.
struct Choice {
    unsigned int samples = 1;
    unsigned int probe0 = 0;
    unsigned int probe1 = 0;
    float weight0 = 1.0f;
};

struct Pose {
    Vector3 eye{};
    Vector3 target{};
    Vector3 up{};
};

// The ground-truth environment's coefficients (reflection_probe_core.write_env): kEnvWaves waves, k, phase and RGB amplitude.
struct Env {
    float k[kEnvWaves * 3] = {};
    float phase[kEnvWaves] = {};
    float amp[kEnvWaves * 3] = {};
};

void Usage() {
    std::fprintf(stderr,
                 "usage: %s --self-check | [--mode draw|labels|quality] --mesh OBJ --poses CSV --view-rows FILE --atlas PATH\n"
                 "       --probes P --atlas-size S --out PREFIX --width W --height H --fovy F\n"
                 "       --env CSV --rig x,y,z --env-radius R\n"
                 "       draw and quality: --arm NAME=choice:PATH (repeatable); draw also --warmup W --repeats R --draws N\n"
                 "       --order-seed S\n"
                 "       [--no-discrete] [--allow-battery]\n",
                 kToolName);
}

bool ParseUnsigned(const std::string& text, unsigned long long& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    out = std::strtoull(text.c_str(), &end, 10);
    return end != nullptr && *end == '\0';
}

bool ParseFloat(const std::string& text, float& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    out = std::strtof(text.c_str(), &end);
    return end != nullptr && *end == '\0' && out == out;
}

// NAME=choice:PATH, with NAME made of letters, digits and underscores.
bool ParseChoiceSpec(const std::string& text, ChoiceSpec& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || eq == 0) {
        err = "expected NAME=choice:PATH, got '" + text + "'";
        return false;
    }
    spec.name = text.substr(0, eq);
    for (char c : spec.name) {
        if (!(std::isalnum(static_cast<unsigned char>(c)) || c == '_')) {
            err = "arm name '" + spec.name + "' has a character outside letters, digits and '_'";
            return false;
        }
    }
    const std::string rest = text.substr(eq + 1);
    const std::string prefix = "choice:";
    if (rest.compare(0, prefix.size(), prefix) != 0 || rest.size() == prefix.size()) {
        err = "expected choice:PATH after '=' in '" + text + "'";
        return false;
    }
    spec.path = rest.substr(prefix.size());
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a, std::string& err) {
    for (int i = 1; i < argc; ++i) {
        const std::string flag = argv[i];
        if (flag == "--self-check") { a.selfCheck = true; continue; }
        if (flag == "--no-discrete") { a.noDiscrete = true; continue; }
        if (flag == "--allow-battery") { a.allowBattery = true; continue; }
        if (i + 1 >= argc) { err = flag + " needs a value"; return false; }
        const std::string value = argv[++i];
        unsigned long long u = 0;
        if (flag == "--mode") { a.mode = value; }
        else if (flag == "--mesh") { a.meshPath = value; }
        else if (flag == "--poses") { a.posesPath = value; }
        else if (flag == "--view-rows") { a.viewRowsPath = value; }
        else if (flag == "--atlas") { a.atlasPath = value; }
        else if (flag == "--env") { a.envPath = value; }
        else if (flag == "--rig") { a.rigText = value; }
        else if (flag == "--out") { a.outPrefix = value; }
        else if (flag == "--arm") {
            ChoiceSpec spec;
            if (!ParseChoiceSpec(value, spec, err)) return false;
            a.arms.push_back(spec);
        }
        else if (flag == "--fovy") { if (!ParseFloat(value, a.fovy) || a.fovy <= 0.0f) { err = "--fovy must be positive"; return false; } }
        else if (flag == "--env-radius") { if (!ParseFloat(value, a.envRadius) || a.envRadius <= 0.0f) { err = "--env-radius must be positive"; return false; } }
        else if (flag == "--order-seed") { if (!ParseUnsigned(value, a.orderSeed)) { err = "--order-seed must be an integer"; return false; } }
        else {
            if (!ParseUnsigned(value, u)) { err = flag + " must be a non-negative integer"; return false; }
            const auto n = static_cast<unsigned int>(u);
            if (flag == "--probes") a.probes = n;
            else if (flag == "--atlas-size") a.atlasSize = n;
            else if (flag == "--width") a.width = n;
            else if (flag == "--height") a.height = n;
            else if (flag == "--warmup") a.warmup = n;
            else if (flag == "--repeats") a.repeats = n;
            else if (flag == "--draws") a.draws = n;
            else { err = "unknown flag " + flag; return false; }
        }
    }
    if (a.selfCheck) return true;
    if (a.mode != "draw" && a.mode != "labels" && a.mode != "quality") { err = "--mode is draw, labels or quality"; return false; }
    if (a.meshPath.empty() || a.posesPath.empty() || a.viewRowsPath.empty() || a.atlasPath.empty() || a.outPrefix.empty() ||
        a.envPath.empty() || a.rigText.empty()) {
        err = "--mesh, --poses, --view-rows, --atlas, --env, --rig and --out are required";
        return false;
    }
    if (a.probes < 1 || a.atlasSize < 2 || a.width < 1 || a.height < 1 || a.fovy <= 0.0f || a.envRadius <= 0.0f) {
        err = "--probes, --atlas-size, --width, --height, --fovy and --env-radius are required and must be positive";
        return false;
    }
    if (a.mode == "draw") {
        if (a.repeats < 1 || a.draws < 1) { err = "--repeats and --draws must be at least 1"; return false; }
        if (a.arms.empty()) { err = "draw mode needs at least one --arm"; return false; }
    }
    if (a.mode == "quality" && a.arms.empty()) { err = "quality mode needs at least one --arm"; return false; }
    return true;
}

// Splits one CSV line on commas (no quoting: the flow writes plain numbers and names).
std::vector<std::string> SplitCsv(const std::string& line) {
    std::vector<std::string> out;
    std::size_t start = 0;
    while (true) {
        const std::size_t comma = line.find(',', start);
        out.push_back(line.substr(start, comma == std::string::npos ? std::string::npos : comma - start));
        if (comma == std::string::npos) break;
        start = comma + 1;
    }
    return out;
}

// Reads the pose CSV (header eye_x,eye_y,eye_z,target_x,target_y,target_z,up_x,up_y,up_z; one pose per row, index = row).
bool ReadPoses(const std::string& path, std::vector<Pose>& out, std::string& err) {
    std::ifstream in(path);
    if (!in) { err = "cannot open " + path; return false; }
    std::string line;
    if (!std::getline(in, line) || line != "eye_x,eye_y,eye_z,target_x,target_y,target_z,up_x,up_y,up_z") {
        err = path + ": header must be eye_x,eye_y,eye_z,target_x,target_y,target_z,up_x,up_y,up_z";
        return false;
    }
    while (std::getline(in, line)) {
        if (line.empty()) continue;
        const std::vector<std::string> field = SplitCsv(line);
        if (field.size() != 9) { err = path + ": a pose row has " + std::to_string(field.size()) + " fields, expected 9"; return false; }
        float v[9] = {};
        for (std::size_t k = 0; k < 9; ++k) {
            if (!ParseFloat(field[k], v[k])) { err = path + ": bad number '" + field[k] + "'"; return false; }
        }
        out.push_back(Pose{Vector3{v[0], v[1], v[2]}, Vector3{v[3], v[4], v[5]}, Vector3{v[6], v[7], v[8]}});
    }
    if (out.empty()) { err = path + ": no poses"; return false; }
    return true;
}

// Reads the view rows: one pose index per line, each below the pose count.
bool ReadViewRows(const std::string& path, std::size_t poseCount, std::vector<std::uint32_t>& out, std::string& err) {
    std::ifstream in(path);
    if (!in) { err = "cannot open " + path; return false; }
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty()) continue;
        unsigned long long u = 0;
        if (!ParseUnsigned(line, u) || u >= poseCount) { err = path + ": bad pose index '" + line + "'"; return false; }
        out.push_back(static_cast<std::uint32_t>(u));
    }
    if (out.empty()) { err = path + ": no view rows"; return false; }
    return true;
}

// Reads a choice CSV (header view,samples,probe0,probe1,weight0; row k is view row k). False with err on any problem.
bool ReadChoices(const std::string& path, std::size_t views, unsigned int probes, std::vector<Choice>& out, std::string& err) {
    std::ifstream in(path);
    if (!in) { err = "cannot open " + path; return false; }
    std::string line;
    if (!std::getline(in, line) || line != "view,samples,probe0,probe1,weight0") {
        err = path + ": header must be view,samples,probe0,probe1,weight0";
        return false;
    }
    out.clear();
    while (std::getline(in, line)) {
        if (line.empty()) continue;
        const std::vector<std::string> field = SplitCsv(line);
        if (field.size() != 5) { err = path + ": bad row '" + line + "'"; return false; }
        unsigned long long view = 0, samples = 0, p0 = 0, p1 = 0;
        float weight = 0.0f;
        if (!ParseUnsigned(field[0], view) || view != out.size() || !ParseUnsigned(field[1], samples) ||
            !ParseUnsigned(field[2], p0) || !ParseUnsigned(field[3], p1) || !ParseFloat(field[4], weight)) {
            err = path + ": bad row '" + line + "'";
            return false;
        }
        if ((samples != 1 && samples != 2) || p0 >= probes || p1 >= probes || weight < 0.0f || weight > 1.0f) {
            err = path + ": row " + field[0] + " has samples, probe or weight out of range";
            return false;
        }
        out.push_back(Choice{static_cast<unsigned int>(samples), static_cast<unsigned int>(p0),
                             static_cast<unsigned int>(p1), weight});
    }
    if (out.size() != views) {
        err = path + ": " + std::to_string(out.size()) + " rows, expected " + std::to_string(views) + " view rows";
        return false;
    }
    return true;
}

// Reads the environment file (header k_x,k_y,k_z,phase,amp_r,amp_g,amp_b; kEnvWaves rows).
bool ReadEnv(const std::string& path, Env& env, std::string& err) {
    std::ifstream in(path);
    if (!in) { err = "cannot open " + path; return false; }
    std::string line;
    if (!std::getline(in, line) || line != "k_x,k_y,k_z,phase,amp_r,amp_g,amp_b") {
        err = path + ": header must be k_x,k_y,k_z,phase,amp_r,amp_g,amp_b";
        return false;
    }
    for (int w = 0; w < kEnvWaves; ++w) {
        if (!std::getline(in, line)) { err = path + ": expected " + std::to_string(kEnvWaves) + " wave rows"; return false; }
        const std::vector<std::string> field = SplitCsv(line);
        float v[7] = {};
        if (field.size() != 7) { err = path + ": a wave row has " + std::to_string(field.size()) + " fields"; return false; }
        for (std::size_t k = 0; k < 7; ++k) {
            if (!ParseFloat(field[k], v[k])) { err = path + ": bad number '" + field[k] + "'"; return false; }
        }
        for (int c = 0; c < 3; ++c) { env.k[3 * w + c] = v[c]; env.amp[3 * w + c] = v[4 + c]; }
        env.phase[w] = v[3];
    }
    return true;
}

// Reads "x,y,z" into a Vector3.
bool ParseRig(const std::string& text, Vector3& out, std::string& err) {
    const std::vector<std::string> field = SplitCsv(text);
    float v[3] = {};
    if (field.size() != 3 || !ParseFloat(field[0], v[0]) || !ParseFloat(field[1], v[1]) || !ParseFloat(field[2], v[2])) {
        err = "--rig must be x,y,z";
        return false;
    }
    out = Vector3{v[0], v[1], v[2]};
    return true;
}

Vector3 Sub(Vector3 a, Vector3 b) { return Vector3{a.x - b.x, a.y - b.y, a.z - b.z}; }

Vector3 Cross(Vector3 a, Vector3 b) {
    return Vector3{a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}

// Face-averaged (area-weighted) vertex normals, written into the mesh's normal buffer and uploaded to its VBO. Used only when
// the file has no normals: raylib zero-fills them, and a zero normal would take the fragment stage's fallback everywhere.
void ComputeSmoothNormals(Mesh& mesh) {
    const std::size_t n = static_cast<std::size_t>(mesh.vertexCount);
    std::vector<Vector3> acc(n, Vector3{0.0f, 0.0f, 0.0f});
    const std::size_t corners = mesh.indices != nullptr ? static_cast<std::size_t>(mesh.triangleCount) * 3 : n;
    const auto vertexOf = [&mesh](std::size_t corner) -> std::size_t {
        return mesh.indices != nullptr ? static_cast<std::size_t>(mesh.indices[corner]) : corner;
    };
    const auto position = [&mesh](std::size_t v) {
        return Vector3{mesh.vertices[3 * v], mesh.vertices[3 * v + 1], mesh.vertices[3 * v + 2]};
    };
    for (std::size_t t = 0; t + 2 < corners; t += 3) {
        const std::size_t i0 = vertexOf(t), i1 = vertexOf(t + 1), i2 = vertexOf(t + 2);
        const Vector3 c = Cross(Sub(position(i1), position(i0)), Sub(position(i2), position(i0)));  // 2 x area, unnormalised
        acc[i0].x += c.x; acc[i0].y += c.y; acc[i0].z += c.z;
        acc[i1].x += c.x; acc[i1].y += c.y; acc[i1].z += c.z;
        acc[i2].x += c.x; acc[i2].y += c.y; acc[i2].z += c.z;
    }
    for (std::size_t v = 0; v < n; ++v) {
        const float len = std::sqrt(acc[v].x * acc[v].x + acc[v].y * acc[v].y + acc[v].z * acc[v].z);
        const Vector3 nrm = len > 1e-20f ? Vector3{acc[v].x / len, acc[v].y / len, acc[v].z / len} : Vector3{0.0f, 1.0f, 0.0f};
        mesh.normals[3 * v] = nrm.x;
        mesh.normals[3 * v + 1] = nrm.y;
        mesh.normals[3 * v + 2] = nrm.z;
    }
    UpdateMeshBuffer(mesh, kNormalAttrib, mesh.normals, static_cast<int>(n * 3 * sizeof(float)), 0);
}

// True for a path ending in .obj (any case).
bool IsObjPath(const std::string& path) {
    if (path.size() < 4) return false;
    std::string ext = path.substr(path.size() - 4);
    for (char& c : ext) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return ext == ".obj";
}

// The mesh, the shader and the atlas, released by the destructor. UnloadModel frees the material arrays only, so the shader
// and the atlas are unloaded here, once each.
class GpuScene {
public:
    GpuScene() = default;
    GpuScene(const GpuScene&) = delete;
    GpuScene& operator=(const GpuScene&) = delete;
    ~GpuScene() {
        if (atlasLoaded_) UnloadTexture(atlas);
        if (shaderLoaded_) UnloadShader(shader);
        if (modelLoaded_) UnloadModel(model);
    }

    bool Load(const Args& a, const Vector3& rig, const Env& env, std::string& err) {
        model = LoadModel(a.meshPath.c_str());
        modelLoaded_ = model.meshCount == 1 && model.meshes[0].vertexCount > 0;
        if (!modelLoaded_) { err = "cannot load exactly one mesh with vertices from " + a.meshPath; return false; }
        Mesh& mesh = model.meshes[0];
        if (mesh.normals == nullptr || mesh.vertices == nullptr) { err = "the mesh has no vertex or normal buffer"; return false; }
        // raylib fills the normals of an OBJ without vn lines with (0, 1, 0) (rmodels.c), so for an OBJ they are always
        // computed here: face-averaged normals (flat on an unindexed mesh, where each face owns its vertices). A file that
        // is not an OBJ keeps its own normals when it has any.
        bool anyNormal = false;
        for (int i = 0; i < 3 * mesh.vertexCount && !anyNormal; ++i) anyNormal = mesh.normals[i] != 0.0f;
        if (IsObjPath(a.meshPath) || !anyNormal) ComputeSmoothNormals(mesh);
        shader = LoadShaderFromMemory(kVertexShader, kFragmentShader);
        shaderLoaded_ = IsShaderValid(shader);
        if (!shaderLoaded_) { err = "the reflection shader did not compile"; return false; }
        const Image raw = LoadImageRaw(a.atlasPath.c_str(), static_cast<int>(a.probes * a.atlasSize),
                                       static_cast<int>(a.atlasSize), PIXELFORMAT_UNCOMPRESSED_R8G8B8A8, 0);
        if (raw.data == nullptr) { err = "cannot read the atlas " + a.atlasPath; return false; }
        atlas = LoadTextureFromImage(raw);
        UnloadImage(raw);
        atlasLoaded_ = IsTextureValid(atlas);
        if (!atlasLoaded_) { err = "cannot upload the atlas"; return false; }
        model.materials[0].shader = shader;
        SetMaterialTexture(&model.materials[0], MATERIAL_MAP_DIFFUSE, atlas);
        locEye = GetShaderLocation(shader, "eyePos");
        locProbes = GetShaderLocation(shader, "probes");
        locSamples = GetShaderLocation(shader, "samples");
        locProbe0 = GetShaderLocation(shader, "probe0");
        locProbe1 = GetShaderLocation(shader, "probe1");
        locWeight0 = GetShaderLocation(shader, "weight0");
        locTruth = GetShaderLocation(shader, "truthMode");
        const float probes = static_cast<float>(a.probes);
        SetShaderValue(shader, GetShaderLocation(shader, "probes"), &probes, SHADER_UNIFORM_FLOAT);
        const float rigValue[3] = {rig.x, rig.y, rig.z};
        SetShaderValue(shader, GetShaderLocation(shader, "rigCentre"), rigValue, SHADER_UNIFORM_VEC3);
        SetShaderValue(shader, GetShaderLocation(shader, "envRadius"), &a.envRadius, SHADER_UNIFORM_FLOAT);
        SetShaderValueV(shader, GetShaderLocation(shader, "waveK"), env.k, SHADER_UNIFORM_VEC3, kEnvWaves);
        SetShaderValueV(shader, GetShaderLocation(shader, "wavePhase"), env.phase, SHADER_UNIFORM_FLOAT, kEnvWaves);
        SetShaderValueV(shader, GetShaderLocation(shader, "waveAmp"), env.amp, SHADER_UNIFORM_VEC3, kEnvWaves);
        return true;
    }

    // Sets the per-view uniforms of one choice and the eye position (probe path). Called outside the timed region.
    void ApplyChoice(const Choice& c, Vector3 eye) {
        const int truth = 0;
        const int samples = static_cast<int>(c.samples);
        const int p0 = static_cast<int>(c.probe0);
        const int p1 = static_cast<int>(c.probe1);
        const float eyeValue[3] = {eye.x, eye.y, eye.z};
        SetShaderValue(shader, locTruth, &truth, SHADER_UNIFORM_INT);
        SetShaderValue(shader, locEye, eyeValue, SHADER_UNIFORM_VEC3);
        SetShaderValue(shader, locSamples, &samples, SHADER_UNIFORM_INT);
        SetShaderValue(shader, locProbe0, &p0, SHADER_UNIFORM_INT);
        SetShaderValue(shader, locProbe1, &p1, SHADER_UNIFORM_INT);
        SetShaderValue(shader, locWeight0, &c.weight0, SHADER_UNIFORM_FLOAT);
    }

    // Selects the ground-truth path for the next frames: the reflection of each fragment is traced from its position to the
    // environment sphere, so the eye is set here too (view k's truth uses view k's eye, not the previous view's).
    void ApplyTruth(Vector3 eye) {
        const int truth = 1;
        const float eyeValue[3] = {eye.x, eye.y, eye.z};
        SetShaderValue(shader, locEye, eyeValue, SHADER_UNIFORM_VEC3);
        SetShaderValue(shader, locTruth, &truth, SHADER_UNIFORM_INT);
    }

    Model model{};
    Shader shader{};
    Texture2D atlas{};

private:
    bool modelLoaded_ = false;
    bool shaderLoaded_ = false;
    bool atlasLoaded_ = false;
    int locEye = -1;
    int locProbes = -1;
    int locSamples = -1;
    int locProbe0 = -1;
    int locProbe1 = -1;
    int locWeight0 = -1;
    int locTruth = -1;
};

Camera3D MakeCamera(const Pose& pose, float fovy) {
    Camera3D cam{};
    cam.position = pose.eye;
    cam.target = pose.target;
    cam.up = pose.up;
    cam.fovy = fovy;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

// Median and minimum of the timed samples of one arm and view, in nanoseconds PER DRAW. Allocates: outside the timed rounds.
void Stats(std::vector<std::uint64_t> samples, unsigned int draws, double& median, double& minimum) {
    std::sort(samples.begin(), samples.end());
    const std::size_t n = samples.size();
    median = n % 2 == 1 ? static_cast<double>(samples[n / 2])
                        : 0.5 * (static_cast<double>(samples[n / 2 - 1]) + static_cast<double>(samples[n / 2]));
    minimum = static_cast<double>(samples.front());
    median /= static_cast<double>(draws);
    minimum /= static_cast<double>(draws);
}

// One round's order for one view: a shuffle of the arms, redrawn (idea 80's rule) until its first arm is not the arm timed
// last before it, so no arm runs twice in a row across views or rounds. One arm needs no rule.
std::vector<std::size_t> DrawOrder(std::mt19937_64& rng, std::size_t armCount, long long previous) {
    std::vector<std::size_t> order(armCount);
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        std::iota(order.begin(), order.end(), std::size_t{0});
        std::shuffle(order.begin(), order.end(), rng);
        if (armCount < 2 || static_cast<long long>(order[0]) != previous) return order;
    }
    // Unreachable in practice: each attempt meets the rule with probability (armCount - 1) / armCount.
    return order;
}

// Draw mode: per round (warmup, then repeats), per view, every arm's draws are timed in one query each; one GlFinish per view
// after its queries, as idea 92's round. The arm order is seeded and carried across views and rounds.
int RunDraw(const Args& a, GpuScene& scene, const std::vector<Pose>& poses, const std::vector<std::uint32_t>& rows,
            const std::vector<std::vector<Choice>>& armChoices, nosp::x97::GpuDrawTimer& timer,
            const RenderTexture2D& target, const std::string& renderer, int powerStart) {
    const std::size_t armCount = a.arms.size();
    std::vector<std::vector<std::vector<std::uint64_t>>> ns(armCount, std::vector<std::vector<std::uint64_t>>(rows.size()));
    for (auto& perArm : ns) {
        for (auto& perView : perArm) perView.reserve(a.repeats);  // reserved here, never grown inside the timed loop
    }
    std::mt19937_64 rng(a.orderSeed);
    std::vector<std::size_t> order;
    long long previous = -1;
    const unsigned int rounds = a.warmup + a.repeats;
    for (unsigned int round = 0; round < rounds; ++round) {
        for (std::size_t k = 0; k < rows.size(); ++k) {
            order = DrawOrder(rng, armCount, previous);
            previous = static_cast<long long>(order.back());
            const Pose& pose = poses[rows[k]];
            const Camera3D cam = MakeCamera(pose, a.fovy);
            for (std::size_t slot = 0; slot < armCount; ++slot) {
                const std::size_t arm = order[slot];
                scene.ApplyChoice(armChoices[arm][k], pose.eye);
                BeginTextureMode(target);
                ClearBackground(BLACK);
                BeginMode3D(cam);
                rlDrawRenderBatchActive();
                timer.Begin(slot);
                for (unsigned int d = 0; d < a.draws; ++d) DrawMesh(scene.model.meshes[0], scene.model.materials[0], scene.model.transform);
                rlDrawRenderBatchActive();
                timer.End();
                EndMode3D();
                EndTextureMode();
            }
            nosp::x97::GlFinish();
            if (round >= a.warmup) {
                for (std::size_t slot = 0; slot < armCount; ++slot) ns[order[slot]][k].push_back(timer.Elapsed(slot));
            }
        }
    }
    // The power state at the end of the run: the timings are not reported when the machine went to battery (idea 97's rule).
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s: power ended %s; the timings are not reported\n", kToolName, powerEnd == 0 ? "on battery" : "unknown");
        return kExitNoAcPower;
    }
    const std::string path = a.outPrefix + "_draw.csv";
    std::ofstream out(path);
    if (!out) { std::fprintf(stderr, "cannot write %s\n", path.c_str()); return kExitError; }
    out << std::fixed << std::setprecision(3);  // the times are per draw, in nanoseconds
    out << "# tool=" << kToolName << "\n";
    out << "# mode=draw\n";
    out << "# renderer=" << renderer << "\n";
    out << "# power_start=" << (powerStart == 1 ? 1 : 0) << "\n";
    out << "# power_end=" << (powerEnd == 1 ? 1 : 0) << "\n";
    out << "# allow_battery=" << (a.allowBattery ? 1 : 0) << "\n";
    out << "# order_seed=" << a.orderSeed << "\n";
    out << "# warmup=" << a.warmup << "\n# repeats=" << a.repeats << "\n# draws=" << a.draws << "\n";
    out << "# probes=" << a.probes << "\n# width=" << a.width << "\n# height=" << a.height << "\n";
    out << "view,arm,probes_sampled,draws,gpu_ns_median,gpu_ns_min\n";
    for (std::size_t arm = 0; arm < armCount; ++arm) {
        for (std::size_t k = 0; k < rows.size(); ++k) {
            double median = 0.0;
            double minimum = 0.0;
            Stats(ns[arm][k], a.draws, median, minimum);
            out << k << ',' << a.arms[arm].name << ',' << armChoices[arm][k].samples << ',' << a.draws << ','
                << median << ',' << minimum << '\n';
        }
    }
    if (!out) { std::fprintf(stderr, "cannot write %s\n", path.c_str()); return kExitError; }
    std::printf("%s: wrote %s (%zu arms, %zu views, %u timed rounds)\n", kToolName, path.c_str(), armCount, rows.size(),
                a.repeats);
    return kExitOk;
}

// One frame of the scene into dst (RGBA bytes of the target), offscreen and not timed.
void RenderFrame(const Args& a, GpuScene& scene, const RenderTexture2D& target, const Pose& pose, std::vector<Color>& dst) {
    BeginTextureMode(target);
    ClearBackground(BLACK);
    BeginMode3D(MakeCamera(pose, a.fovy));
    DrawMesh(scene.model.meshes[0], scene.model.materials[0], scene.model.transform);
    EndMode3D();
    EndTextureMode();
    Image img = LoadImageFromTexture(target.texture);
    Color* colors = LoadImageColors(img);
    std::copy(colors, colors + dst.size(), dst.begin());
    UnloadImageColors(colors);
    UnloadImage(img);
}

// Mean absolute difference of the RGB bytes of two frames, per pixel and channel (0 to 255).
double MeanAbsDiff(const std::vector<Color>& ref, const std::vector<Color>& cur) {
    double sum = 0.0;
    for (std::size_t i = 0; i < ref.size(); ++i) {
        sum += std::abs(static_cast<int>(ref[i].r) - static_cast<int>(cur[i].r)) +
               std::abs(static_cast<int>(ref[i].g) - static_cast<int>(cur[i].g)) +
               std::abs(static_cast<int>(ref[i].b) - static_cast<int>(cur[i].b));
    }
    return sum / (3.0 * static_cast<double>(ref.size()));
}

// Labels mode (plan 3.4): per training view, the truth frame, then one single-probe frame per probe; the error of each is the
// mean absolute byte difference against the truth. The flow takes the argmin as the label. Offline: not timed.
int RunLabels(const Args& a, GpuScene& scene, const std::vector<Pose>& poses, const std::vector<std::uint32_t>& rows,
              const RenderTexture2D& target) {
    const std::size_t pixels = static_cast<std::size_t>(a.width) * static_cast<std::size_t>(a.height);
    std::vector<Color> truth(pixels);
    std::vector<Color> cur(pixels);
    const std::string path = a.outPrefix + "_labels.csv";
    std::ofstream out(path);
    if (!out) { std::fprintf(stderr, "cannot write %s\n", path.c_str()); return kExitError; }
    out << "view,probe,error\n";
    for (std::size_t k = 0; k < rows.size(); ++k) {
        const Pose& pose = poses[rows[k]];
        scene.ApplyTruth(pose.eye);
        RenderFrame(a, scene, target, pose, truth);
        for (unsigned int p = 0; p < a.probes; ++p) {
            scene.ApplyChoice(Choice{1, p, p, 1.0f}, pose.eye);
            RenderFrame(a, scene, target, pose, cur);
            out << k << ',' << p << ',' << MeanAbsDiff(truth, cur) << '\n';
        }
    }
    if (!out) { std::fprintf(stderr, "cannot write %s\n", path.c_str()); return kExitError; }
    std::printf("%s: wrote %s (%zu views x %u probes)\n", kToolName, path.c_str(), rows.size(), a.probes);
    return kExitOk;
}

// Quality mode (plan 3.4, 4): per held-out view, the truth frame, then each arm's frame; the error of each arm is the mean
// absolute byte difference against the truth. Offline: not timed. One row per (view, arm).
int RunQuality(const Args& a, GpuScene& scene, const std::vector<Pose>& poses, const std::vector<std::uint32_t>& rows,
               const std::vector<std::vector<Choice>>& armChoices, const RenderTexture2D& target) {
    const std::size_t pixels = static_cast<std::size_t>(a.width) * static_cast<std::size_t>(a.height);
    std::vector<Color> truth(pixels);
    std::vector<Color> cur(pixels);
    const std::string path = a.outPrefix + "_quality.csv";
    std::ofstream out(path);
    if (!out) { std::fprintf(stderr, "cannot write %s\n", path.c_str()); return kExitError; }
    out << "view,arm,error\n";
    for (std::size_t k = 0; k < rows.size(); ++k) {
        const Pose& pose = poses[rows[k]];
        scene.ApplyTruth(pose.eye);
        RenderFrame(a, scene, target, pose, truth);
        for (std::size_t arm = 0; arm < a.arms.size(); ++arm) {
            scene.ApplyChoice(armChoices[arm][k], pose.eye);
            RenderFrame(a, scene, target, pose, cur);
            out << k << ',' << a.arms[arm].name << ',' << MeanAbsDiff(truth, cur) << '\n';
        }
    }
    if (!out) { std::fprintf(stderr, "cannot write %s\n", path.c_str()); return kExitError; }
    std::printf("%s: wrote %s (%zu views x %zu arms)\n", kToolName, path.c_str(), rows.size(), a.arms.size());
    return kExitOk;
}

int RunSelfCheck() {
    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(64, 64, kToolName);
    if (!IsWindowReady()) { std::fprintf(stderr, "self-check: no window\n"); return kExitError; }
    const Shader shader = LoadShaderFromMemory(kVertexShader, kFragmentShader);
    const bool shaderOk = IsShaderValid(shader);
    if (shaderOk) UnloadShader(shader);
    nosp::x97::GpuDrawTimer timer;
    std::string err;
    const bool timerOk = timer.Init(1, err);
    const std::string renderer = nosp::x97::GlString(nosp::x97::kGlRenderer);
    CloseWindow();
    if (!shaderOk) { std::fprintf(stderr, "self-check: the reflection shader did not compile\n"); return kExitError; }
    if (!timerOk) { std::fprintf(stderr, "self-check: timer: %s\n", err.c_str()); return kExitError; }
    std::printf("%s: self-check OK (renderer %s)\n", kToolName, renderer.c_str());
    return kExitOk;
}

}  // namespace
}  // namespace nosp::x119

int main(int argc, char** argv) {
    using namespace nosp::x119;
    Args a;
    std::string err;
    if (!ParseArgs(argc, argv, a, err)) {
        std::fprintf(stderr, "%s: %s\n", kToolName, err.c_str());
        Usage();
        return kExitUsage;
    }
    if (a.selfCheck) return RunSelfCheck();
#if defined(_WIN32) && defined(NOSP_X119_DISCRETE_EXPORTS) && NOSP_X119_DISCRETE_EXPORTS
    (void)a.noDiscrete;  // the exports are compiled in; the flag only records the request, as idea 97's tool does
#endif
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s: %s; plug in or pass --allow-battery\n", kToolName,
                     powerStart == 0 ? "the machine runs on battery" : "the power state is unknown");
        return kExitNoAcPower;
    }
    Vector3 rig{};
    Env env;
    std::vector<Pose> poses;
    std::vector<std::uint32_t> rows;
    if (!ParseRig(a.rigText, rig, err) || !ReadEnv(a.envPath, env, err) || !ReadPoses(a.posesPath, poses, err) ||
        !ReadViewRows(a.viewRowsPath, poses.size(), rows, err)) {
        std::fprintf(stderr, "%s: %s\n", kToolName, err.c_str());
        return kExitError;
    }
    std::vector<std::vector<Choice>> armChoices;
    for (const ChoiceSpec& spec : a.arms) {
        armChoices.emplace_back();
        if (!ReadChoices(spec.path, rows.size(), a.probes, armChoices.back(), err)) {
            std::fprintf(stderr, "%s: arm %s: %s\n", kToolName, spec.name.c_str(), err.c_str());
            return kExitError;
        }
    }

    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(static_cast<int>(a.width), static_cast<int>(a.height), kToolName);
    if (!IsWindowReady()) { std::fprintf(stderr, "%s: no window\n", kToolName); return kExitError; }
    const std::string renderer = nosp::x97::GlString(nosp::x97::kGlRenderer);
    int code = kExitError;
    {
        GpuScene scene;
        const RenderTexture2D target = LoadRenderTexture(static_cast<int>(a.width), static_cast<int>(a.height));
        if (!scene.Load(a, rig, env, err)) {
            std::fprintf(stderr, "%s: %s\n", kToolName, err.c_str());
        } else if (!IsRenderTextureValid(target)) {
            std::fprintf(stderr, "%s: cannot create the render target\n", kToolName);
        } else if (a.mode == "labels") {
            code = RunLabels(a, scene, poses, rows, target);
        } else if (a.mode == "quality") {
            code = RunQuality(a, scene, poses, rows, armChoices, target);
        } else {
            nosp::x97::GpuDrawTimer timer;
            if (!timer.Init(a.arms.size(), err)) {
                std::fprintf(stderr, "%s: timer: %s\n", kToolName, err.c_str());
            } else {
                code = RunDraw(a, scene, poses, rows, armChoices, timer, target, renderer, powerStart);
            }
        }
        UnloadRenderTexture(target);
    }
    CloseWindow();
    return code;
}
