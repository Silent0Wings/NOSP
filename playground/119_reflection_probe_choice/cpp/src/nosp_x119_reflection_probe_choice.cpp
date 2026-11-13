// Playground idea 119 (learned reflection probe choice per region from the camera position): the GPU tool, as a STANDALONE
// project. It draws one mesh with a reflective shader that fetches one or two probe tiles per fragment, the tiles and the
// choice per view coming from CSV files, and times each arm's draws with idea 97's GL_TIME_ELAPSED timer (compiled by path).
// Plan: .ignore/implementation/plan_reflection_probe_choice.md, sections 3.6 and 4.
//
// Modes. draw (default): per round and per view, every arm's draws are timed in a seeded order; the CSV holds the median and
// minimum per view and arm. labels: per training view, the error of each single-probe frame against the reference frame
// (the baseline choice), as mean absolute byte difference; the flow takes the argmin as the label (plan 3.4).
//
// It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
// cpp/build_tool.bat into build-variants/x119, and links raylib in place. Engine code is not copied.
//
// TODO(main session): the mesh loader is raylib's LoadModel, not idea 92's loader; confirm the meshes and normals match idea 92.
// TODO(main session): the pose CSV layout and the arm order rule are this tool's own (plan 3.6); confirm against idea 92.
// TODO(main session): the AC power check here reads GetSystemPowerStatus; idea 97 uses src/tools/PowerStatusWin.cpp. Align.

#include "raylib.h"
#include "x97_gl_timer.hpp"  // idea 97's timer, compiled by path (playground/97_occlusion_pick_cost/cpp/src)

#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <numeric>
#include <random>
#include <string>
#include <vector>

#if defined(_WIN32)
#include <windows.h>
#endif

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

// Fragment stage: the reflected direction maps to (u, v) in one probe tile of the atlas (plan 3.6). One sample per fragment
// when samples is 1; two samples blended by weight0 when samples is 2. raylib binds the material's diffuse map to texture0.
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
out vec4 finalColor;

vec3 tileColour(int p, vec2 uv)
{
    float u = (float(p) + clamp(uv.x, 0.0, 1.0)) / probes;
    return texture(texture0, vec2(u, uv.y)).rgb;
}

void main()
{
    float len = length(fragNormal);
    vec3 n = len > 1e-12 ? fragNormal / len : vec3(0.0, 1.0, 0.0);
    vec3 v = normalize(fragWorldPos - eyePos);
    vec3 r = reflect(v, n);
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
    std::string outPrefix;
    std::vector<ChoiceSpec> arms;
    std::vector<ChoiceSpec> references;
    unsigned int probes = 0;
    unsigned int atlasSize = 0;
    unsigned int width = 0;
    unsigned int height = 0;
    unsigned int warmup = 0;
    unsigned int repeats = 0;
    unsigned int draws = 0;
    unsigned long long orderSeed = 0;
    float fovy = 0.0f;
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
};

void Usage() {
    std::fprintf(stderr,
                 "usage: %s --self-check | [--mode draw|labels] --mesh OBJ --poses CSV --view-rows FILE --atlas PATH\n"
                 "       --probes P --atlas-size S --out PREFIX --width W --height H --fovy F --warmup W --repeats R\n"
                 "       --draws N --order-seed S [--arm NAME=choice:PATH]... [--reference NAME=choice:PATH]...\n"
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
        else if (flag == "--out") { a.outPrefix = value; }
        else if (flag == "--arm" || flag == "--reference") {
            ChoiceSpec spec;
            if (!ParseChoiceSpec(value, spec, err)) return false;
            (flag == "--arm" ? a.arms : a.references).push_back(spec);
        }
        else if (flag == "--fovy") { if (!ParseFloat(value, a.fovy) || a.fovy <= 0.0f) { err = "--fovy must be positive"; return false; } }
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
    if (a.mode != "draw" && a.mode != "labels") { err = "--mode is draw or labels"; return false; }
    if (a.meshPath.empty() || a.posesPath.empty() || a.viewRowsPath.empty() || a.atlasPath.empty() || a.outPrefix.empty()) {
        err = "--mesh, --poses, --view-rows, --atlas and --out are required";
        return false;
    }
    if (a.probes < 1 || a.atlasSize < 2 || a.width < 1 || a.height < 1 || a.fovy <= 0.0f) {
        err = "--probes, --atlas-size, --width, --height and --fovy are required and must be positive";
        return false;
    }
    if (a.repeats < 1 || a.draws < 1) { err = "--repeats and --draws must be at least 1"; return false; }
    if (a.mode == "draw" && a.arms.empty()) { err = "draw mode needs at least one --arm"; return false; }
    if (a.mode == "labels" && a.references.size() != 1) { err = "labels mode needs exactly one --reference"; return false; }
    return true;
}

// Reads the pose CSV (header eye_x,eye_y,eye_z,target_x,target_y,target_z; one pose per row). False with err on any problem.
bool ReadPoses(const std::string& path, std::vector<Pose>& out, std::string& err) {
    std::ifstream in(path);
    if (!in) { err = "cannot open " + path; return false; }
    std::string line;
    if (!std::getline(in, line) || line != "eye_x,eye_y,eye_z,target_x,target_y,target_z") {
        err = path + ": header must be eye_x,eye_y,eye_z,target_x,target_y,target_z";
        return false;
    }
    while (std::getline(in, line)) {
        if (line.empty()) continue;
        float v[6] = {};
        std::size_t start = 0;
        for (int k = 0; k < 6; ++k) {
            const std::size_t comma = line.find(',', start);
            const std::string field = line.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
            if (!ParseFloat(field, v[k])) { err = path + ": bad number '" + field + "'"; return false; }
            start = comma == std::string::npos ? line.size() : comma + 1;
        }
        out.push_back(Pose{Vector3{v[0], v[1], v[2]}, Vector3{v[3], v[4], v[5]}});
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
        std::string field[5];
        std::size_t start = 0;
        for (int k = 0; k < 5; ++k) {
            const std::size_t comma = line.find(',', start);
            field[k] = line.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
            start = comma == std::string::npos ? line.size() : comma + 1;
        }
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

// The mesh, the shader and the atlas, released by the destructor (RAII, invariant 3).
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

    bool Load(const Args& a, std::string& err) {
        model = LoadModel(a.meshPath.c_str());
        modelLoaded_ = model.meshCount > 0 && model.meshes[0].vertexCount > 0;
        if (!modelLoaded_) { err = "cannot load a mesh from " + a.meshPath; return false; }
        if (model.meshes[0].normals == nullptr) {
            err = "the mesh has no normals (TODO(main session): generate them or pick a mesh with normals)";
            return false;
        }
        shader = LoadShaderFromMemory(kVertexShader, kFragmentShader);
        shaderLoaded_ = IsShaderReady(shader);
        if (!shaderLoaded_) { err = "the reflection shader did not compile"; return false; }
        const Image raw = LoadImageRaw(a.atlasPath.c_str(), static_cast<int>(a.probes * a.atlasSize),
                                       static_cast<int>(a.atlasSize), PIXELFORMAT_UNCOMPRESSED_R8G8B8A8, 0);
        if (raw.data == nullptr) { err = "cannot read the atlas " + a.atlasPath; return false; }
        atlas = LoadTextureFromImage(raw);
        UnloadImage(raw);
        atlasLoaded_ = IsTextureReady(atlas);
        if (!atlasLoaded_) { err = "cannot upload the atlas"; return false; }
        model.materials[0].shader = shader;
        SetMaterialTexture(&model.materials[0], MATERIAL_MAP_DIFFUSE, atlas);
        locEye = GetShaderLocation(shader, "eyePos");
        locProbes = GetShaderLocation(shader, "probes");
        locSamples = GetShaderLocation(shader, "samples");
        locProbe0 = GetShaderLocation(shader, "probe0");
        locProbe1 = GetShaderLocation(shader, "probe1");
        locWeight0 = GetShaderLocation(shader, "weight0");
        const float probes = static_cast<float>(a.probes);
        SetShaderValue(shader, locProbes, &probes, SHADER_UNIFORM_FLOAT);
        return true;
    }

    // Sets the per-view uniforms of one choice and the eye position. Called outside the timed region.
    void ApplyChoice(const Choice& c, Vector3 eye) {
        const int samples = static_cast<int>(c.samples);
        const int p0 = static_cast<int>(c.probe0);
        const int p1 = static_cast<int>(c.probe1);
        const float eyeValue[3] = {eye.x, eye.y, eye.z};
        SetShaderValue(shader, locEye, eyeValue, SHADER_UNIFORM_VEC3);
        SetShaderValue(shader, locSamples, &samples, SHADER_UNIFORM_INT);
        SetShaderValue(shader, locProbe0, &p0, SHADER_UNIFORM_INT);
        SetShaderValue(shader, locProbe1, &p1, SHADER_UNIFORM_INT);
        SetShaderValue(shader, locWeight0, &c.weight0, SHADER_UNIFORM_FLOAT);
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
};

Camera3D MakeCamera(const Pose& pose, float fovy) {
    Camera3D cam{};
    cam.position = pose.eye;
    cam.target = pose.target;
    cam.up = Vector3{0.0f, 1.0f, 0.0f};
    cam.fovy = fovy;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

// One timed query: `draws` DrawMesh calls between Begin and End, then GlFinish. Caller holds the render pass open.
std::uint64_t TimeDraws(nosp::x97::GpuDrawTimer& timer, const GpuScene& scene, unsigned int draws) {
    timer.Begin(0);
    for (unsigned int i = 0; i < draws; ++i) DrawMesh(scene.model.meshes[0], scene.model.materials[0], scene.model.transform);
    timer.End();
    nosp::x97::GlFinish();
    return timer.Elapsed(0);
}

void Stats(std::vector<std::uint64_t> samples, double& median, std::uint64_t& minimum) {
    std::sort(samples.begin(), samples.end());
    const std::size_t n = samples.size();
    median = n % 2 == 1 ? static_cast<double>(samples[n / 2])
                        : 0.5 * (static_cast<double>(samples[n / 2 - 1]) + static_cast<double>(samples[n / 2]));
    minimum = samples.front();
}

bool WriteHeader(std::ofstream& out, const Args& a, const std::string& renderer, bool acPowerOk) {
    out << "# tool=" << kToolName << "\n";
    out << "# mode=" << a.mode << "\n";
    out << "# renderer=" << renderer << "\n";
    out << "# ac_power=" << (acPowerOk ? "ok" : "battery") << "\n";
    out << "# order_seed=" << a.orderSeed << "\n";
    out << "# warmup=" << a.warmup << "\n";
    out << "# repeats=" << a.repeats << "\n";
    out << "# draws=" << a.draws << "\n";
    out << "# probes=" << a.probes << "\n";
    out << "# width=" << a.width << "\n# height=" << a.height << "\n";
    return static_cast<bool>(out);
}

// Draw mode: arms timed per view, rounds of warmup then repeats, the arm order seeded per (round, view).
int RunDraw(const Args& a, GpuScene& scene, const std::vector<Pose>& poses, const std::vector<std::uint32_t>& rows,
            const std::vector<std::vector<Choice>>& armChoices, nosp::x97::GpuDrawTimer& timer, const std::string& renderer,
            bool acPowerOk) {
    const std::size_t armCount = a.arms.size();
    std::vector<std::vector<std::vector<std::uint64_t>>> ns(armCount, std::vector<std::vector<std::uint64_t>>(rows.size()));
    for (auto& perArm : ns) {
        for (auto& perView : perArm) perView.reserve(a.repeats);  // reserved here, never grown inside the timed loop
    }
    std::vector<std::size_t> order(armCount);
    for (unsigned int round = 0; round < a.warmup + a.repeats; ++round) {
        for (std::size_t k = 0; k < rows.size(); ++k) {
            std::iota(order.begin(), order.end(), std::size_t{0});
            std::mt19937_64 rng(a.orderSeed ^ (static_cast<std::uint64_t>(round) << 32) ^ static_cast<std::uint64_t>(k));
            std::shuffle(order.begin(), order.end(), rng);
            const Pose& pose = poses[rows[k]];
            const Camera3D cam = MakeCamera(pose, a.fovy);
            for (std::size_t arm : order) {
                scene.ApplyChoice(armChoices[arm][k], pose.eye);
                BeginDrawing();
                ClearBackground(BLACK);
                BeginMode3D(cam);
                const std::uint64_t elapsed = TimeDraws(timer, scene, a.draws);
                EndMode3D();
                EndDrawing();
                if (round >= a.warmup) ns[arm][k].push_back(elapsed);
            }
        }
    }
    const std::string path = a.outPrefix + "_draw.csv";
    std::ofstream out(path);
    if (!out || !WriteHeader(out, a, renderer, acPowerOk)) { std::fprintf(stderr, "cannot write %s\n", path.c_str()); return kExitError; }
    out << "view,arm,probes_sampled,draws,gpu_ns_median,gpu_ns_min\n";
    for (std::size_t arm = 0; arm < armCount; ++arm) {
        for (std::size_t k = 0; k < rows.size(); ++k) {
            double median = 0.0;
            std::uint64_t minimum = 0;
            Stats(ns[arm][k], median, minimum);
            out << k << ',' << a.arms[arm].name << ',' << armChoices[arm][k].samples << ',' << a.draws << ','
                << static_cast<std::uint64_t>(median) << ',' << minimum << '\n';
        }
    }
    std::printf("%s: wrote %s (%zu arms, %zu views, %u timed rounds)\n", kToolName, path.c_str(), armCount, rows.size(),
                a.repeats);
    return kExitOk;
}

// Labels mode (plan 3.4): per view, the reference frame is the baseline choice; each single-probe frame is compared with it
// as the mean absolute difference of the RGB bytes. Offline: not timed.
int RunLabels(const Args& a, GpuScene& scene, const std::vector<Pose>& poses, const std::vector<std::uint32_t>& rows,
              const std::vector<Choice>& reference) {
    const RenderTexture2D target = LoadRenderTexture(static_cast<int>(a.width), static_cast<int>(a.height));
    if (!IsRenderTextureReady(target)) { std::fprintf(stderr, "cannot create the render target\n"); return kExitError; }
    const std::size_t pixels = static_cast<std::size_t>(a.width) * static_cast<std::size_t>(a.height);
    std::vector<Color> ref(pixels);
    std::vector<Color> cur(pixels);
    const std::string path = a.outPrefix + "_labels.csv";
    std::ofstream out(path);
    if (!out) { UnloadRenderTexture(target); std::fprintf(stderr, "cannot write %s\n", path.c_str()); return kExitError; }
    out << "view,probe,error\n";
    const auto frame = [&](const Choice& c, Pose pose, std::vector<Color>& dst) {
        scene.ApplyChoice(c, pose.eye);
        BeginTextureMode(target);
        ClearBackground(BLACK);
        BeginMode3D(MakeCamera(pose, a.fovy));
        DrawMesh(scene.model.meshes[0], scene.model.materials[0], scene.model.transform);
        EndMode3D();
        EndTextureMode();
        Image img = LoadImageFromTexture(target.texture);
        Color* colors = LoadImageColors(img);
        std::copy(colors, colors + pixels, dst.begin());
        UnloadImageColors(colors);
        UnloadImage(img);
    };
    for (std::size_t k = 0; k < rows.size(); ++k) {
        const Pose& pose = poses[rows[k]];
        frame(reference[k], pose, ref);
        for (unsigned int p = 0; p < a.probes; ++p) {
            frame(Choice{1, p, p, 1.0f}, pose, cur);
            double sum = 0.0;
            for (std::size_t i = 0; i < pixels; ++i) {
                sum += std::abs(static_cast<int>(ref[i].r) - static_cast<int>(cur[i].r)) +
                       std::abs(static_cast<int>(ref[i].g) - static_cast<int>(cur[i].g)) +
                       std::abs(static_cast<int>(ref[i].b) - static_cast<int>(cur[i].b));
            }
            out << k << ',' << p << ',' << (sum / (3.0 * static_cast<double>(pixels))) << '\n';
        }
    }
    UnloadRenderTexture(target);
    std::printf("%s: wrote %s (%zu views x %u probes)\n", kToolName, path.c_str(), rows.size(), a.probes);
    return kExitOk;
}

// Power state of the machine: 0 battery, 1 AC, anything else unknown (treated as AC, as idea 97 does not block on it).
bool AcPowerOk() {
#if defined(_WIN32)
    SYSTEM_POWER_STATUS status{};
    if (!GetSystemPowerStatus(&status)) return true;
    return status.ACLineStatus != 0;
#else
    return true;
#endif
}

int RunSelfCheck() {
    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(64, 64, kToolName);
    if (!IsWindowReady()) { std::fprintf(stderr, "self-check: no window\n"); return kExitError; }
    const Shader shader = LoadShaderFromMemory(kVertexShader, kFragmentShader);
    const bool shaderOk = IsShaderReady(shader);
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
    const bool acOk = AcPowerOk();
    if (!acOk && !a.allowBattery) {
        std::fprintf(stderr, "%s: the machine runs on battery; plug in or pass --allow-battery\n", kToolName);
        return kExitNoAcPower;
    }
    std::vector<Pose> poses;
    std::vector<std::uint32_t> rows;
    if (!ReadPoses(a.posesPath, poses, err) || !ReadViewRows(a.viewRowsPath, poses.size(), rows, err)) {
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
    std::vector<Choice> reference;
    if (a.mode == "labels" && !ReadChoices(a.references[0].path, rows.size(), a.probes, reference, err)) {
        std::fprintf(stderr, "%s: reference: %s\n", kToolName, err.c_str());
        return kExitError;
    }

    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(static_cast<int>(a.width), static_cast<int>(a.height), kToolName);
    if (!IsWindowReady()) { std::fprintf(stderr, "%s: no window\n", kToolName); return kExitError; }
    const std::string renderer = nosp::x97::GlString(nosp::x97::kGlRenderer);
    int code = kExitError;
    {
        GpuScene scene;
        if (!scene.Load(a, err)) {
            std::fprintf(stderr, "%s: %s\n", kToolName, err.c_str());
        } else if (a.mode == "labels") {
            code = RunLabels(a, scene, poses, rows, reference);
        } else {
            nosp::x97::GpuDrawTimer timer;
            if (!timer.Init(1, err)) {
                std::fprintf(stderr, "%s: timer: %s\n", kToolName, err.c_str());
            } else {
                code = RunDraw(a, scene, poses, rows, armChoices, timer, renderer, acOk);
            }
        }
    }
    CloseWindow();
    return code;
}
