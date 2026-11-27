// nosp_x218_sine_field - idea 218 (the sine field of idea 204 inside winner 183's timed frame): the native tool, a copy of idea 179's tool with the sine arm.
// Plans: .ignore/implementation/plan_218_sine_field_timed.md (the sine arm) and
// .ignore/implementation/plan_179_curved_occlusion_large_meshes.md (everything copied). Ideas 27 and 179 are not edited.
//
// A mesh is cut into units (clusters of 64 triangles, idea 27's deploy unit, the engine's TriangleClusterSet). Per
// camera position a curved field scores every unit; a unit below the threshold is skipped. The gated arm:
//   1. host: zone test (2 degrees, winner 160's validity ball). Inside the zone the stored command list is drawn again.
//   2. on leaving the zone: host blends the weights of the 3 nearest anchor views and computes the 4 + 2 D coefficients
//      in closed form (no network call); they travel to the GPU as one uniform array (2 KB, one glUniform4fv).
//   3. GPU: one pass scores every unit from the FP16 cos/sin table and writes one indirect command per unit (count 0
//      when skipped): the vertex stage of a point draw (--score-pass vertex, the flow's setting) or a compute dispatch.
//      One glMultiDrawElementsIndirect. Nothing is read back.
// What a rescoring costs and why the path is this one: --mode profile (README, "Where the time goes").
// Fallbacks (the whole mesh is drawn, counted as it is): no model file, a model that fails its load-time self-check,
// a model made for other units, a camera outside the trained distance shells.
//
//   --mode selfcheck  [--shots PREFIX]      synthetic mesh and models, no file needed (seconds)
//   --mode info    --mesh OBJ
//   --mode labels  --mesh OBJ --poses CSV [--rows FILE] --out PREFIX
//   --mode check   --mesh OBJ --poses CSV [--rows FILE] --model FILE [--max-views N]
//   --mode shots   --mesh OBJ --poses CSV [--rows FILE] --arm NAME=KIND[:FILE]... --out PREFIX
//   --mode time    --mesh OBJ --poses CSV [--rows FILE] --arm NAME=KIND[:FILE]... --frames N --path-amp DEG
//                  --warmup W --repeats R --order-seed S --out PREFIX [--stats-stride K] [--allow-battery]
//   --mode profile --mesh OBJ --poses CSV [--rows FILE] --model FILE [--max-views 4] [--frames 64] [--path-amp 4]
//                  [--warmup 3] [--repeats 15]     stage costs of a rescoring, by difference (a measurement aid)
//   --mode sine_scores --mesh OBJ --poses CSV [--rows FILE] --model FILE.sine.x218 --out PREFIX [--max-views N]
//                  idea 218: the sine arm's per-unit scores of every given view, as the GPU computes them (never timed).
//                  Writes PREFIX_scores.bin (float32, views x units: f of sine_score.comp, NaN for a view outside the
//                  trained shells), PREFIX_drawn.bin (uint8, views x units: 1 when the TIMED program's command draws the
//                  unit) and PREFIX_views.txt (the view index of each row). Prints one SINE_SCORES line and one JSON line.
//   common: [--rig X,Y,Z --unit R] (the field's frame; default: the mesh bounds) [--cluster 64] [--max-group 64]
//           [--table-rig X,Y,Z --table-unit R] (the frame winner 145's table is keyed on; default: the field's frame)
//           [--width W --height H] [--zone-deg 2] [--shells-per-octave 2] [--score-pass compute|vertex]
//
// Arm kinds:
//   whole          the whole mesh, one draw, hardware back-face culling, unit order (the baseline; twice for the A/A pair)
//   whole_orig     the whole mesh in the OBJ's own triangle order (reported: does the unit order change the baseline?)
//   whole_mdi      the whole mesh through the field's submission path: one indirect command per unit, nothing skipped
//                  (reported: does the path itself cost anything against the one draw call?)
//   field          a model file (atlas, one_set or hyper: the file says which), zone cache on; the scoring pass is
//                  --score-pass (compute unless given)
//   field_vs       the same field, the scoring pass named as the vertex stage of a point draw with the rasterizer off
//                  (one vertex per unit): the frame stays in the graphics pipeline
//   field_compute  the same field, the scoring pass named as a compute dispatch
//   sine           idea 218: idea 204's sine network (a sine.x218 file from scripts/export_sine.py), the planar term
//                  included, scored by sine_score.comp in the vertex stage; zone cache on. The whole mesh is drawn when
//                  the file is missing, was made for other units or another frame, fails its load-time check (GPU scores
//                  against the CPU mirror), or the camera is outside the trained distance range
//   sine_nocache   the same, rescoring every frame (the cost of one pass)
//   field_lru      the same field keeping the command lists of the last 4 zones (least recently used replaced): a camera
//                  that comes back to a zone finds its list again (reported)
//   field_wide     the same field with a zone of twice --zone-deg: fewer rescorings, a staler list (reported; its wrong
//                  pixels are in the stats beside its time)
//   field_nocache  the same, rescoring every frame (shows the uncached cost openly)
//   field_cpu      the same field scored on the CPU with AVX2, the command list sent as a new buffer store on each
//                  rescoring (reported: the cost of doing GPU work on the CPU)
//   mask           the nearest-view stored mask (a .x179m file), zone cache on
//   table          winner 145's stored table (a .tbl file of scripts/table_export.py), idea 79's groups
// The hyper model's network runs on the GPU (three small dispatches and one for the coefficients), never on the CPU in
// a timed path; its coefficients stay in a GPU buffer (the buffer path of the scoring pass). Every scoring is a GPU
// pass; the CPU scorers are the untimed reference and the field_cpu arm.
//
// Outputs. labels: PREFIX_pixels.bin (u32 views x units), PREFIX_flags.bin (u8 views x units, bit 0 = a triangle of the
// unit faces the camera), PREFIX_units.bin (32 bytes per unit), PREFIX_meta.json. time: PREFIX_samples.csv (every
// timed round) and PREFIX_stats.csv (the untimed stats pass: triangles drawn, rescorings, wrongly hidden pixels).
// Host counting (idea 145's rule, the same for every arm): a frame's host work is its decision (zone test, nearest
// anchors, blend, coefficients: timed apart over kDecideReps repeats from the same saved state) and its submit (the GL
// calls, the uploads included, timed inside the GPU query's pass). Frame time = max(GPU, submit) + decide.
//
// Exit codes: 0 ok, 1 a check failed or a write failed, 2 usage, input or GL error, 3 not on AC power, 5 BLOCKED (GL
// below 4.3).

#include "x79_contract.hpp"

#include "x149_gl.hpp"
#include "x149_math.hpp"
#include "x179_field.hpp"
#include "x179_glx.hpp"
#include "x179_shaders.hpp"  // generated by CMake from shaders/
#include "x218_shaders.hpp"  // generated by CMake from shaders/sine_score.comp (idea 218's sine arm)
#include "x179_table.hpp"

#include "PowerStatus.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"

#include "raylib.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <functional>
#include <map>
#include <memory>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>

using namespace nosp::x149;
namespace x179 = nosp::x179;
using nosp::spatial::Triangle;

extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}

namespace {

constexpr const char* kTag = "[x218]";
constexpr int kExitBlocked = 5;
constexpr GLenum kRgba = 0x1908, kUnsignedByte = 0x1401, kDepthComponent = 0x1902;
constexpr float kScoreTolerance = 1.0e-3f;  // GPU scores against the CPU reference (the plan's tolerance)

// Idea 218: the sine arm's network (idea 204's sine network with two hidden layers of H units, H = 64 or 32; the first
// layer is split into its unit part and its camera part). The GPU copy is laid out in vec4 (sine_score.comp reads four
// numbers per load). The shader is built once per width (#define HIDDEN), so its loop counts are constants.
constexpr int kSineMaxHidden = 64;
constexpr int kSineWidths[2] = { 32, 64 };  // the widths the tool has a shader build for (index = SineWidthIndex)
constexpr int kSineInputs = 7;
constexpr double kSineRhoCentre = 1.791759469228055;  // ln 6, idea 204's centre of the log distance (sine_core.RHO_CENTRE)

/// Offsets (in vec4) of the network's parts in the GPU buffer for width H; the same formulas as sine_score.comp:
/// Wx: H vec4 (xyz = W0_j[0:3]); W1: H rows of H / 4 vec4 (row j = W1_j); b1: H / 4; W2: H / 4; b2: x of one vec4.
/// H = 64 gives 0, 64, 1088, 1104, 1120 (1121 vec4); H = 32 gives 0, 32, 288, 296, 304 (305 vec4).
struct SineLayout {
    std::size_t wx = 0, w1 = 0, b1 = 0, w2 = 0, b2 = 0, vec4s = 0, quads = 0;
};

constexpr SineLayout SineLayoutOf(int hidden) {
    SineLayout l;
    const std::size_t h = static_cast<std::size_t>(hidden);
    l.quads = h / 4;
    l.wx = 0;
    l.w1 = h;
    l.b1 = l.w1 + h * l.quads;
    l.w2 = l.b1 + l.quads;
    l.b2 = l.w2 + l.quads;
    l.vec4s = l.b2 + 1;
    return l;
}

static_assert(SineLayoutOf(64).b1 == 1088 && SineLayoutOf(64).w2 == 1104 && SineLayoutOf(64).vec4s == 1121, "sine layout, width 64");
static_assert(SineLayoutOf(32).b1 == 288 && SineLayoutOf(32).w2 == 296 && SineLayoutOf(32).vec4s == 305, "sine layout, width 32");

/// 0 for width 32, 1 for width 64, -1 for a width the tool has no shader build for.
constexpr int SineWidthIndex(std::uint32_t hidden) { return hidden == 32u ? 0 : (hidden == 64u ? 1 : -1); }

[[noreturn]] void Fail(const std::string& what) { throw std::runtime_error(what); }

// ---- files ----------------------------------------------------------------------------------------------

void WriteBytes(const std::string& path, const void* data, std::size_t size) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) Fail("cannot write " + path);
    const bool ok = std::fwrite(data, 1, size, f) == size;
    if (std::fclose(f) != 0 || !ok) Fail("failed writing " + path);
}

bool HasFile(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    return static_cast<bool>(in);
}

std::vector<char> ReadBytes(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) Fail("cannot open " + path);
    return std::vector<char>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

std::vector<std::string> Split(const std::string& s, char sep) {
    std::vector<std::string> out;
    std::string item;
    std::istringstream in(s);
    while (std::getline(in, item, sep)) out.push_back(item);
    return out;
}

/// poses.csv of the engine (or one written by the flow): index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,... keyed by index.
std::map<std::uint32_t, Cam> ReadPoses(const std::string& path) {
    std::ifstream in(path);
    if (!in) Fail("cannot open poses " + path);
    std::map<std::uint32_t, Cam> out;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#' || line[0] == 'i') continue;
        const auto c = Split(line, ',');
        if (c.size() < 11) Fail("bad pose line: " + line);
        Cam cam;
        float v[11];
        for (int k = 1; k < 11; ++k) v[k] = std::strtof(c[static_cast<std::size_t>(k)].c_str(), nullptr);
        cam.eye = { v[1], v[2], v[3] };
        cam.target = { v[4], v[5], v[6] };
        cam.up = { v[7], v[8], v[9] };
        cam.fovy = v[10];
        out[static_cast<std::uint32_t>(std::strtoul(c[0].c_str(), nullptr, 10))] = cam;
    }
    if (out.empty()) Fail("no poses in " + path);
    return out;
}

/// The views of a run, in order: the listed rows of the poses file, or every pose when no rows file is given.
std::vector<std::pair<std::uint32_t, Cam>> ReadViews(const std::string& poses, const std::string& rows) {
    const std::map<std::uint32_t, Cam> all = ReadPoses(poses);
    std::vector<std::pair<std::uint32_t, Cam>> out;
    if (rows.empty()) {
        for (const auto& kv : all) out.push_back(kv);
        return out;
    }
    std::ifstream in(rows);
    if (!in) Fail("cannot open rows " + rows);
    std::string line;
    while (std::getline(in, line)) {
        if (line.find_first_not_of(" \t\r\n") == std::string::npos) continue;
        const auto row = static_cast<std::uint32_t>(std::strtoul(line.c_str(), nullptr, 10));
        const auto it = all.find(row);
        if (it == all.end()) Fail("row " + line + " is not in the poses");
        out.emplace_back(row, it->second);
    }
    if (out.empty()) Fail("no rows in " + rows);
    return out;
}

// ---- the mesh on the CPU --------------------------------------------------------------------------------

struct UnitCpu {  // 32 bytes: the labels file's unit record (scripts/field_core.py UNIT_DTYPE)
    float centroid[3];
    float radius;
    std::uint32_t firstTri;
    std::uint32_t triCount;
    float area;
    std::uint32_t reserved;
};

struct UnitGpu {  // std430 layout of score.comp's Unit: 32 bytes
    float xn[4];
    std::uint32_t first, count, pad0, pad1;
};

struct MeshCpu {
    std::vector<float> positions;           // welded, 3 per vertex
    std::vector<std::uint32_t> idxUnits;    // triangles in unit order (the draw order of every field arm and of whole)
    std::vector<std::uint32_t> idxOrig;     // triangles in the OBJ's own order
    std::vector<std::uint32_t> idxGroups;   // triangles in idea 79's group order (the table arm); empty when unused
    std::vector<std::uint32_t> unitOfTri;   // per triangle in unit order
    std::vector<UnitCpu> units;
    std::vector<std::uint32_t> groupFirst, groupCount;  // index ranges of idea 79's groups in idxGroups
    V3 centre;
    float radius = 0;
};

struct KeyHash {
    std::size_t operator()(const std::array<std::uint32_t, 3>& k) const noexcept {
        return (k[0] * 73856093u) ^ (k[1] * 19349663u) ^ (k[2] * 83492791u);
    }
};

V3 ToV3(Vector3 v) { return { v.x, v.y, v.z }; }

/// Welds the vertices and orders the triangles by unit (the engine's 64-triangle clusters). With maxGroup > 0 it also
/// orders them by idea 79's groups, the parts winner 145's table is keyed on.
MeshCpu BuildMesh(const std::vector<Triangle>& tris, std::uint32_t perCluster, std::uint32_t maxGroup) {
    if (tris.empty()) Fail("the mesh has no triangles");
    MeshCpu m;
    std::unordered_map<std::array<std::uint32_t, 3>, std::uint32_t, KeyHash> ids;
    ids.reserve(tris.size());
    m.idxOrig.reserve(3 * tris.size());
    V3 lo{ 1e30f, 1e30f, 1e30f }, hi{ -1e30f, -1e30f, -1e30f };
    for (const Triangle& t : tris) {
        for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
            std::array<std::uint32_t, 3> key;
            std::memcpy(key.data(), &v, 12);
            auto it = ids.find(key);
            if (it == ids.end()) {
                it = ids.emplace(key, static_cast<std::uint32_t>(ids.size())).first;
                m.positions.insert(m.positions.end(), { v.x, v.y, v.z });
                lo = { std::min(lo.x, v.x), std::min(lo.y, v.y), std::min(lo.z, v.z) };
                hi = { std::max(hi.x, v.x), std::max(hi.y, v.y), std::max(hi.z, v.z) };
            }
            m.idxOrig.push_back(it->second);
        }
    }
    m.centre = (lo + hi) * 0.5f;
    for (std::size_t v = 0; v < m.positions.size(); v += 3) {
        m.radius = std::max(m.radius, Len(V3{ m.positions[v], m.positions[v + 1], m.positions[v + 2] } - m.centre));
    }

    const nosp::spatial::TriangleClusterSet set = nosp::spatial::TriangleClusterSet::Build(tris, { perCluster });
    const auto clusters = set.Clusters();
    const auto perm = set.TrianglePermutation();
    m.idxUnits.resize(3 * tris.size());
    m.unitOfTri.resize(tris.size());
    m.units.resize(clusters.size());
    for (std::size_t c = 0; c < clusters.size(); ++c) {
        const nosp::spatial::Cluster& cl = clusters[c];
        UnitCpu& u = m.units[c];
        u.centroid[0] = cl.centroid.x; u.centroid[1] = cl.centroid.y; u.centroid[2] = cl.centroid.z;
        u.radius = cl.radius;
        u.firstTri = cl.firstTri;
        u.triCount = cl.triCount;
        u.area = 0.0f;
        u.reserved = 0;
        for (std::uint32_t d = cl.firstTri; d < cl.firstTri + cl.triCount; ++d) {
            const std::uint32_t src = perm[d];
            for (int k = 0; k < 3; ++k) m.idxUnits[3 * std::size_t{ d } + static_cast<std::size_t>(k)] = m.idxOrig[3 * std::size_t{ src } + static_cast<std::size_t>(k)];
            m.unitOfTri[d] = static_cast<std::uint32_t>(c);
            const Triangle& t = tris[src];
            u.area += 0.5f * Len(Cross(ToV3(t.v1) - ToV3(t.v0), ToV3(t.v2) - ToV3(t.v0)));
        }
    }

    if (maxGroup > 0) {
        const nosp::x79::Topology topo = nosp::x79::AnalyseTopology(tris);
        const nosp::x79::Groups groups = nosp::x79::BuildGroups(tris, topo, maxGroup);
        const std::size_t G = groups.desc.size();
        std::vector<std::uint32_t> counts(G, 0), start(G, 0);
        for (const std::uint32_t g : groups.groupOf) ++counts[g];
        std::uint32_t run = 0;
        for (std::size_t g = 0; g < G; ++g) { start[g] = run; run += counts[g]; }
        std::vector<std::uint32_t> cursor = start;
        m.idxGroups.resize(3 * tris.size());
        for (std::size_t t = 0; t < tris.size(); ++t) {
            const std::uint32_t d = cursor[groups.groupOf[t]]++;
            for (std::size_t k = 0; k < 3; ++k) m.idxGroups[3 * std::size_t{ d } + k] = m.idxOrig[3 * t + k];
        }
        m.groupFirst.resize(G);
        m.groupCount.resize(G);
        for (std::size_t g = 0; g < G; ++g) { m.groupFirst[g] = 3 * start[g]; m.groupCount[g] = 3 * counts[g]; }
    }
    return m;
}

// ---- the scene on the GPU -------------------------------------------------------------------------------

GLuint MakeBuffer(GLenum target, std::size_t bytes, const void* data, GLenum usage = kDynamicCopy) {
    GLuint id = 0;
    gl.GenBuffers(1, &id);
    gl.BindBuffer(target, id);
    gl.BufferData(target, static_cast<GLsizeiptr>(std::max<std::size_t>(bytes, 4)), data, usage);
    return id;
}

GLuint MakeTexture(GLenum format, int w, int h) {
    GLuint id = 0;
    gl.GenTextures(1, &id);
    gl.BindTexture(kTexture2D, id);
    gl.TexStorage2D(kTexture2D, 1, format, w, h);
    gl.TexParameteri(kTexture2D, kMinFilter, static_cast<GLint>(kNearest));
    gl.TexParameteri(kTexture2D, kMagFilter, static_cast<GLint>(kNearest));
    gl.TexParameteri(kTexture2D, kWrapS, static_cast<GLint>(kClampToEdge));
    gl.TexParameteri(kTexture2D, kWrapT, static_cast<GLint>(kClampToEdge));
    return id;
}

GLuint MakeFbo(GLuint colour, GLuint depth) {
    GLuint id = 0;
    gl.GenFramebuffers(1, &id);
    gl.BindFramebuffer(kFramebuffer, id);
    gl.FramebufferTexture2D(kFramebuffer, kColorAttachment0, kTexture2D, colour, 0);
    gl.FramebufferTexture2D(kFramebuffer, kDepthAttachment, kTexture2D, depth, 0);
    if (gl.CheckFramebufferStatus(kFramebuffer) != kFramebufferComplete) Fail("framebuffer incomplete");
    return id;
}

/// One frame's camera.
struct CamState {
    Cam cam;
    M4 vp{};
};

struct Settings {
    int width = 1024, height = 1024;
    ZoneParams zone;
    V3 rig;             // the field's frame centre
    float unit = 1.0f;  // the field's frame radius
    int scorePass = 0;  // the scoring pass of the arms that do not name one: 0 compute dispatch, 1 vertex stage
    V3 tableRig;        // the rig centre and unit radius winner 145's table is keyed on (idea 101's record)
    float tableUnit = 1.0f;
};

struct ScoreProg {
    GLuint id = 0;
    bool vertex = false;  // the pass runs in the vertex stage of a point draw (no compute dispatch)
    bool thetaUniform = false;  // theta is a uniform array (one glUniform4fv), not a buffer
    GLint unitCount = -1, featureCount = -1, tau = -1, rowBase = -1, th = -1;
};

/// Idea 218: one build of sine_score.comp (the timed one, or the one that also writes the scores) and its uniforms.
struct SineProg {
    GLuint id = 0;
    GLint cv = -1, om = -1, pb = -1, w0 = -1, tau = -1, unitCount = -1;
};

struct Scene {
    Settings s;
    MeshCpu mesh;
    std::uint32_t unitCount = 0, triCount = 0;
    std::vector<float> xn;  // units x 3: the normalised centroids of the frame
    GLuint posBuf = 0, vaoUnits = 0, vaoOrig = 0, vaoGroups = 0;
    GLuint unitsBuf = 0, unitOfTriBuf = 0, countsBuf = 0, scoresBuf = 0;
    GLuint fbo = 0, colourTex = 0, depthTex = 0, idFbo = 0, idTex = 0, idDepthTex = 0;
    GLuint progDraw = 0, progShade = 0, progId = 0, progCount = 0, progDense = 0, progCoef = 0;
    GLint drawMvp = -1, shadeMvp = -1, shadeEye = -1, idMvp = -1;
    GLint denseIn = -1, denseInN = -1, denseOut = -1, denseOutN = -1, denseW = -1, denseB = -1, denseRelu = -1;
    GLint coefW = -1, coefD = -1, coefOmega = -1, coefRho = -1;
    ScoreProg score, scoreOut, maskProg, scoreVs, maskVs;
    ScoreProg scoreU, scoreUOut, scoreUVs;  // theta as a uniform array: compute, compute with scores out, vertex stage
    // Idea 218: the sine network's vertex-stage pass, one build per width (kSineWidths); sineOut also writes f (checks).
    SineProg sine[2], sineOut[2];
    GLuint cmdAllBuf = 0;                   // one command per unit, every unit drawn (the reported arm whole_mdi)
    GLuint emptyVao = 0;
    bool vertexPassOk = false;  // the driver lets a vertex shader write storage buffers (else: the compute pass)
    bool shade = false;  // screenshots: the lit program instead of flat white (never in a timed pass)

    GLuint MakeVao(const std::vector<std::uint32_t>& indices) const {
        GLuint vao = 0;
        gl.GenVertexArrays(1, &vao);
        gl.BindVertexArray(vao);
        gl.BindBuffer(kArrayBuffer, posBuf);
        gl.VertexAttribPointer(0, 3, kFloat, 0, 12, nullptr);
        gl.EnableVertexAttribArray(0);
        MakeBuffer(kElementBuffer, indices.size() * 4, indices.data(), kStaticDraw);
        gl.BindVertexArray(0);
        return vao;
    }

    static ScoreProg MakeScore(const std::string& defines, bool vertex = false) {
        std::string err;
        ScoreProg p;
        p.vertex = vertex;
        p.thetaUniform = defines.find("THETA_UNIFORM") != std::string::npos;
        if (vertex) {
            p.id = MakeProgram({ { kVertexShader, WithDefines(nosp::x179::kScoreShaderSource, defines + "#define VERTEX_PASS\n") },
                                 { kFragmentShader, WithDefines(nosp::x179::kMiscShaderSource, "#define DRAW_FRAG\n") } }, err);
        } else {
            p.id = MakeProgram({ { kComputeShader, WithDefines(nosp::x179::kScoreShaderSource, defines) } }, err);
        }
        if (p.id == 0) Fail(err + " (score.comp, defines: " + defines + ")");
        p.unitCount = gl.GetUniformLocation(p.id, "unitCount");
        p.featureCount = gl.GetUniformLocation(p.id, "featureCount");
        p.tau = gl.GetUniformLocation(p.id, "tau");
        p.rowBase = gl.GetUniformLocation(p.id, "rowBase");
        p.th = gl.GetUniformLocation(p.id, "th");
        return p;
    }

    void Create(MeshCpu&& m, const Settings& settings) {
        s = settings;
        mesh = std::move(m);
        unitCount = static_cast<std::uint32_t>(mesh.units.size());
        triCount = static_cast<std::uint32_t>(mesh.idxUnits.size() / 3);
        posBuf = MakeBuffer(kArrayBuffer, mesh.positions.size() * 4, mesh.positions.data(), kStaticDraw);
        vaoUnits = MakeVao(mesh.idxUnits);
        vaoOrig = MakeVao(mesh.idxOrig);
        if (!mesh.idxGroups.empty()) vaoGroups = MakeVao(mesh.idxGroups);

        std::vector<UnitGpu> gpuUnits(unitCount);
        xn.resize(3 * std::size_t{ unitCount });
        for (std::uint32_t i = 0; i < unitCount; ++i) {
            const UnitCpu& u = mesh.units[i];
            const float x[3] = { (u.centroid[0] - s.rig.x) / s.unit, (u.centroid[1] - s.rig.y) / s.unit,
                                 (u.centroid[2] - s.rig.z) / s.unit };
            std::memcpy(xn.data() + 3 * std::size_t{ i }, x, 12);
            gpuUnits[i] = { { x[0], x[1], x[2], 0.0f }, 3 * u.firstTri, 3 * u.triCount, 0, 0 };
        }
        unitsBuf = MakeBuffer(kStorageBuffer, gpuUnits.size() * sizeof(UnitGpu), gpuUnits.data(), kStaticDraw);
        unitOfTriBuf = MakeBuffer(kStorageBuffer, mesh.unitOfTri.size() * 4, mesh.unitOfTri.data(), kStaticDraw);
        countsBuf = MakeBuffer(kStorageBuffer, std::size_t{ unitCount } * 4, nullptr);
        scoresBuf = MakeBuffer(kStorageBuffer, std::size_t{ unitCount } * 4, nullptr);

        colourTex = MakeTexture(kRGBA8, s.width, s.height);
        depthTex = MakeTexture(kDepth32F, s.width, s.height);
        fbo = MakeFbo(colourTex, depthTex);
        idTex = MakeTexture(kR32UI, s.width, s.height);
        idDepthTex = MakeTexture(kDepth32F, s.width, s.height);
        idFbo = MakeFbo(idTex, idDepthTex);

        std::string err;
        const auto prog = [&err](std::initializer_list<std::pair<GLenum, std::string>> stages) {
            const GLuint id = MakeProgram(stages, err);
            if (id == 0) Fail(err);
            return id;
        };
        const char* misc = nosp::x179::kMiscShaderSource;
        progDraw = prog({ { kVertexShader, WithDefines(misc, "#define DRAW_VERT\n") },
                          { kFragmentShader, WithDefines(misc, "#define DRAW_FRAG\n") } });
        progShade = prog({ { kVertexShader, WithDefines(misc, "#define DRAW_VERT\n#define SHADE\n") },
                           { kFragmentShader, WithDefines(misc, "#define DRAW_FRAG\n#define SHADE\n") } });
        progId = prog({ { kVertexShader, WithDefines(misc, "#define DRAW_VERT\n") },
                        { kFragmentShader, WithDefines(misc, "#define DRAW_FRAG\n#define ID_OUT\n") } });
        progCount = prog({ { kComputeShader, WithDefines(misc, "#define COUNT_COMP\n") } });
        progDense = prog({ { kComputeShader, WithDefines(misc, "#define DENSE_COMP\n") } });
        progCoef = prog({ { kComputeShader, WithDefines(misc, "#define COEF_COMP\n") } });
        drawMvp = gl.GetUniformLocation(progDraw, "mvp");
        shadeMvp = gl.GetUniformLocation(progShade, "mvp");
        shadeEye = gl.GetUniformLocation(progShade, "eye");
        idMvp = gl.GetUniformLocation(progId, "mvp");
        gl.UseProgram(progCount);
        gl.Uniform1i(gl.GetUniformLocation(progCount, "ids"), 1);
        denseIn = gl.GetUniformLocation(progDense, "inOff");
        denseInN = gl.GetUniformLocation(progDense, "inN");
        denseOut = gl.GetUniformLocation(progDense, "outOff");
        denseOutN = gl.GetUniformLocation(progDense, "outN");
        denseW = gl.GetUniformLocation(progDense, "wOff");
        denseB = gl.GetUniformLocation(progDense, "bOff");
        denseRelu = gl.GetUniformLocation(progDense, "relu");
        coefW = gl.GetUniformLocation(progCoef, "wOff");
        coefD = gl.GetUniformLocation(progCoef, "featureCount");
        coefOmega = gl.GetUniformLocation(progCoef, "omega");
        coefRho = gl.GetUniformLocation(progCoef, "rho");
        score = MakeScore("");
        scoreOut = MakeScore("#define OUT_SCORES\n");
        maskProg = MakeScore("#define MASK_ROW\n");
        GLint vsBlocks = 0;
        gl.GetIntegerv(0x90D6, &vsBlocks);  // GL_MAX_VERTEX_SHADER_STORAGE_BLOCKS
        vertexPassOk = vsBlocks >= 4;
        gl.GenVertexArrays(1, &emptyVao);
        if (vertexPassOk) {
            scoreVs = MakeScore("", true);
            maskVs = MakeScore("#define MASK_ROW\n", true);
            scoreUVs = MakeScore("#define THETA_UNIFORM\n", true);
            // Idea 218: the sine pass exists in the vertex-stage form only (the form winner 183 was timed with).
            const auto makeSine = [&prog, misc, this](const std::string& defines) {
                SineProg p;
                p.id = prog({ { kVertexShader, WithDefines(nosp::x218::kSineShaderSource, defines) },
                              { kFragmentShader, WithDefines(misc, "#define DRAW_FRAG\n") } });
                p.cv = gl.GetUniformLocation(p.id, "cv");
                p.om = gl.GetUniformLocation(p.id, "om4");
                p.pb = gl.GetUniformLocation(p.id, "pb");
                p.w0 = gl.GetUniformLocation(p.id, "w0");
                p.tau = gl.GetUniformLocation(p.id, "tau");
                p.unitCount = gl.GetUniformLocation(p.id, "unitCount");
                gl.UseProgram(p.id);
                gl.Uniform1ui(p.unitCount, unitCount);
                return p;
            };
            for (int wi = 0; wi < 2; ++wi) {
                const std::string width = "#define HIDDEN " + std::to_string(kSineWidths[wi]) + "\n";
                sine[wi] = makeSine(width);
                sineOut[wi] = makeSine(width + "#define OUT_SCORES\n");
            }
        }
        scoreU = MakeScore("#define THETA_UNIFORM\n");
        scoreUOut = MakeScore("#define THETA_UNIFORM\n#define OUT_SCORES\n");
        for (const ScoreProg* p : { &score, &scoreOut, &maskProg, &scoreVs, &maskVs, &scoreU, &scoreUOut, &scoreUVs }) {
            if (p->id == 0) continue;
            gl.UseProgram(p->id);
            gl.Uniform1ui(p->unitCount, unitCount);
        }
        std::vector<std::uint32_t> all(5 * std::size_t{ unitCount });
        for (std::uint32_t i = 0; i < unitCount; ++i) {
            std::uint32_t* o = all.data() + 5 * std::size_t{ i };
            o[0] = 3 * mesh.units[i].triCount; o[1] = 1u; o[2] = 3 * mesh.units[i].firstTri; o[3] = 0u; o[4] = 0u;
        }
        cmdAllBuf = MakeBuffer(kIndirectBuffer, all.size() * 4, all.data(), kStaticDraw);

        gl.Disable(0x0BE2);  // blend (raylib turns it on)
        gl.Enable(kDepthTest);
        gl.DepthFunc(kLess);
        gl.DepthMask(1);
        gl.Enable(kCullFaceCap);
        gl.CullFace(kBack);
        gl.FrontFace(kCcw);
        gl.ClearColor(0, 0, 0, 1);
    }

    [[nodiscard]] CamState MakeCam(Cam cam) const {
        const float dc = Len(cam.eye - mesh.centre);
        cam.nearZ = std::max(0.02f * mesh.radius, (dc - mesh.radius) * 0.95f);
        cam.farZ = (dc + mesh.radius) * 1.05f;
        CamState c;
        c.cam = cam;
        c.vp = Mul(ProjMatrix(cam, static_cast<float>(s.width) / static_cast<float>(s.height)), ViewMatrix(cam));
        return c;
    }

    /// The draw program, the camera and the main target; the caller binds a vertex array and draws.
    void BeginDraw(const CamState& c) const {
        if (shade) {
            gl.UseProgram(progShade);
            gl.UniformMatrix4fv(shadeMvp, 1, 0, c.vp.data());
            gl.Uniform3f(shadeEye, c.cam.eye.x, c.cam.eye.y, c.cam.eye.z);
        } else {
            gl.UseProgram(progDraw);
            gl.UniformMatrix4fv(drawMvp, 1, 0, c.vp.data());
        }
        gl.BindFramebuffer(kFramebuffer, fbo);
        gl.Viewport(0, 0, s.width, s.height);
        gl.Clear(kColorBit | kDepthBit);
    }

    /// The whole mesh, one draw call.
    void DrawWhole(const CamState& c, GLuint vao) const {
        BeginDraw(c);
        gl.BindVertexArray(vao);
        gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * triCount), kUnsignedInt, nullptr);
    }

    /// One indirect multi-draw of \p count commands starting at command \p first of \p cmdBuf.
    void DrawCommands(const CamState& c, GLuint vao, GLuint cmdBuf, std::uint32_t first, std::uint32_t count) const {
        BeginDraw(c);
        gl.BindVertexArray(vao);
        gl.BindBuffer(kIndirectBuffer, cmdBuf);
        gl.MultiDrawElementsIndirect(kTriangles, kUnsignedInt, reinterpret_cast<const void*>(std::size_t{ 20 } * first),
                                     static_cast<GLsizei>(count), 0);
    }

    /// Exact visibility of one pose: pixels per unit of the whole mesh drawn with unit ids (untimed, read back).
    void ExactCounts(const CamState& c, std::uint32_t* out) const {
        gl.UseProgram(progId);
        gl.UniformMatrix4fv(idMvp, 1, 0, c.vp.data());
        gl.BindFramebuffer(kFramebuffer, idFbo);
        gl.Viewport(0, 0, s.width, s.height);
        const GLuint zero[4] = { 0, 0, 0, 0 };
        gl.ClearBufferuiv(kColor, 0, zero);
        gl.Clear(kDepthBit);
        gl.BindBufferBase(kStorageBuffer, 0, unitOfTriBuf);
        gl.BindVertexArray(vaoUnits);
        gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * triCount), kUnsignedInt, nullptr);
        gl.BindBuffer(kStorageBuffer, countsBuf);
        gl.ClearBufferData(kStorageBuffer, kR32UI, kRedInteger, kUnsignedInt, nullptr);
        gl.BindBufferBase(kStorageBuffer, 0, countsBuf);
        gl.UseProgram(progCount);
        gl.ActiveTexture(kTexture0 + 1);
        gl.BindTexture(kTexture2D, idTex);
        gl.MemoryBarrier(kFramebufferBarrier | kFetchBarrier);
        gl.DispatchCompute(static_cast<GLuint>(s.width + 15) / 16, static_cast<GLuint>(s.height + 15) / 16, 1);
        gl.MemoryBarrier(kStorageBarrier | 0x200);
        gl.BindBuffer(kStorageBuffer, countsBuf);
        gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(unitCount) * 4, out);
        gl.ActiveTexture(kTexture0);
    }

    /// The depth of the main target (untimed): what the last draw really put on screen.
    void ReadDepth(std::vector<float>& out) const {
        out.resize(static_cast<std::size_t>(s.width) * static_cast<std::size_t>(s.height));
        gl.Finish();
        gl.ActiveTexture(kTexture0);
        gl.BindTexture(kTexture2D, depthTex);
        gl.GetTexImage(kTexture2D, 0, kDepthComponent, kFloat, out.data());
    }

    void ReadColour(std::vector<unsigned char>& out) const {
        out.resize(static_cast<std::size_t>(s.width) * static_cast<std::size_t>(s.height) * 4);
        gl.Finish();
        gl.ActiveTexture(kTexture0);
        gl.BindTexture(kTexture2D, colourTex);
        gl.GetTexImage(kTexture2D, 0, kRgba, kUnsignedByte, out.data());
    }
};

// ---- models, masks and tables on the GPU ----------------------------------------------------------------

struct ModelGpu {
    x179::FieldModel m;
    std::string path, whyNot;
    bool usable = false;
    std::vector<float> decoded;   // the half table as float32, interleaved (the CPU reference and the field_cpu arm)
    GLuint tableBuf = 0, netBuf = 0, actBuf = 0, rffBuf = 0;
    std::uint32_t wOff[3] = { 0, 0, 0 }, bOff[3] = { 0, 0, 0 }, actOff[4] = { 0, 0, 0, 0 };
    float loadCheckErr = 0.0f;
    // The sine arm (idea 218; a sine model only): the network buffer, its scalars and the host copies of the first
    // layer's camera part (c_j = W0_j[3:7] . [omega, rho - ln 6] + b0_j is computed on the host at each rescoring).
    GLuint sineNet = 0;
    float sineW0 = 0.0f, sineTau = 0.0f, sineA = 0.0f, sineB = 0.0f, sineRhoMin = 0.0f, sineRhoMax = 0.0f;
    std::vector<float> hostW0, hostB0;
    std::vector<float> hostNet;   // the GPU network's floats (SineLayoutOf(sineHidden)): the CPU mirror reads the same numbers
    int sineHidden = 0;           // the network's width, 32 or 64 (the file says which)
};

struct MaskGpu {
    x179::MaskFile m;
    GLuint bitsBuf = 0;
    bool usable = false;
    std::string whyNot;
};

struct TableGpu {
    x179::StoredTable t;
    GLuint cmdBuf = 0;
    std::vector<std::uint32_t> rowBase, rowCount;
    std::vector<std::uint64_t> rowTris;
};

/// Uploads a model's table and, for a hyper model, its network. A model for other units or another frame is unusable.
void UploadModel(const Scene& sc, ModelGpu& mg) {
    const x179::FieldModel& m = mg.m;
    if (m.U != sc.unitCount) { mg.whyNot = "made for " + std::to_string(m.U) + " units, the mesh has " + std::to_string(sc.unitCount); return; }
    std::vector<float> centroids(3 * std::size_t{ sc.unitCount });
    for (std::uint32_t i = 0; i < sc.unitCount; ++i) std::memcpy(centroids.data() + 3 * std::size_t{ i }, sc.mesh.units[i].centroid, 12);
    if (m.unitsCrc != x179::Crc32(centroids.data(), centroids.size() * 4)) { mg.whyNot = "made for other units (centroid hash)"; return; }
    const float tol = 1.0e-5f * std::max(1.0f, sc.s.unit);
    if (std::fabs(m.centre[0] - sc.s.rig.x) > tol || std::fabs(m.centre[1] - sc.s.rig.y) > tol ||
        std::fabs(m.centre[2] - sc.s.rig.z) > tol || std::fabs(m.radius - sc.s.unit) > tol) {
        mg.whyNot = "made for another frame (centre or radius)";
        return;
    }
    const std::vector<std::uint32_t> half = x179::BuildHalfTable(m, sc.xn);
    mg.decoded = x179::DecodeHalfTable(half);
    mg.tableBuf = MakeBuffer(kStorageBuffer, half.size() * 4, half.data(), kStaticDraw);
    if (m.kind == x179::kKindHyper) {
        std::vector<float> params;
        for (int l = 0; l < 3; ++l) {
            mg.wOff[l] = static_cast<std::uint32_t>(params.size());
            params.insert(params.end(), m.netW[l].begin(), m.netW[l].end());
            mg.bOff[l] = static_cast<std::uint32_t>(params.size());
            params.insert(params.end(), m.netB[l].begin(), m.netB[l].end());
        }
        std::uint32_t at = 0;
        for (int l = 0; l < 4; ++l) { mg.actOff[l] = at; at += m.sizes[l]; }
        mg.netBuf = MakeBuffer(kStorageBuffer, params.size() * 4, params.data(), kStaticDraw);
        mg.actBuf = MakeBuffer(kStorageBuffer, std::size_t{ at } * 4, nullptr);
        std::vector<float> rff(8 * std::size_t{ m.D }, 0.0f);
        for (std::uint32_t k = 0; k < m.D; ++k) {
            rff[8 * k] = m.H[3 * k]; rff[8 * k + 1] = m.H[3 * k + 1]; rff[8 * k + 2] = m.H[3 * k + 2];
            rff[8 * k + 3] = m.S[k];
            rff[8 * k + 4] = m.Phi[k];
        }
        mg.rffBuf = MakeBuffer(kStorageBuffer, rff.size() * 4, rff.data(), kStaticDraw);
    }
    mg.usable = true;
}

/// The hyper network on the GPU: the camera's 4 inputs, three layers, then theta into \p thetaBuf. Four dispatches.
void RunHyper(const Scene& sc, const ModelGpu& mg, const x179::ViewTerms& t, GLuint thetaBuf) {
    const x179::FieldModel& m = mg.m;
    const float in[4] = { static_cast<float>(t.omega[0]), static_cast<float>(t.omega[1]), static_cast<float>(t.omega[2]),
                          static_cast<float>(t.rho) };
    gl.BindBuffer(kStorageBuffer, mg.actBuf);
    gl.BufferSubData(kStorageBuffer, 0, 16, in);
    gl.BindBufferBase(kStorageBuffer, 5, mg.netBuf);
    gl.BindBufferBase(kStorageBuffer, 6, mg.actBuf);
    gl.UseProgram(sc.progDense);
    for (int l = 0; l < 3; ++l) {
        gl.Uniform1ui(sc.denseIn, mg.actOff[l]);
        gl.Uniform1ui(sc.denseInN, m.sizes[l]);
        gl.Uniform1ui(sc.denseOut, mg.actOff[l + 1]);
        gl.Uniform1ui(sc.denseOutN, m.sizes[l + 1]);
        gl.Uniform1ui(sc.denseW, mg.wOff[l]);
        gl.Uniform1ui(sc.denseB, mg.bOff[l]);
        gl.Uniform1i(sc.denseRelu, l < 2 ? 1 : 0);
        gl.DispatchCompute((m.sizes[l + 1] + 31) / 32, 1, 1);
        gl.MemoryBarrier(kStorageBarrier);
    }
    gl.BindBufferBase(kStorageBuffer, 7, mg.rffBuf);
    gl.BindBufferBase(kStorageBuffer, 3, thetaBuf);
    gl.UseProgram(sc.progCoef);
    gl.Uniform1ui(sc.coefW, mg.actOff[3]);
    gl.Uniform1ui(sc.coefD, m.D);
    gl.Uniform3f(sc.coefOmega, in[0], in[1], in[2]);
    gl.Uniform1f(sc.coefRho, in[3]);
    gl.DispatchCompute((m.D + 63) / 64, 1, 1);
    gl.MemoryBarrier(kStorageBarrier);
}

/// The scoring pass of one camera: theta in \p thetaBuf, commands into \p cmdBuf. One dispatch, one barrier.
/// Runs a scoring program over every unit: a compute dispatch, or (vertex pass) a point draw with the rasterizer off,
/// one vertex per unit, so the frame never leaves the graphics pipeline. Then the barrier before the draw reads the list.
void RunUnits(const Scene& sc, const ScoreProg& p) {
    if (p.vertex) {
        gl.Enable(0x8C89);  // GL_RASTERIZER_DISCARD
        gl.BindVertexArray(sc.emptyVao);
        gl.DrawArrays(0x0000, 0, static_cast<GLsizei>(sc.unitCount));  // GL_POINTS
        gl.Disable(0x8C89);
    } else {
        gl.DispatchCompute((sc.unitCount + 63) / 64, 1, 1);
    }
    gl.MemoryBarrier(kStorageBarrier | kCommandBarrier);
}

/// True when a model's coefficients can travel as the uniform array of score.comp THETA_UNIFORM.
bool UniformTheta(const x179::FieldModel& m) { return m.D % 4 == 0 && m.D <= 256; }

/// The scoring pass of one camera into \p cmdBuf. \p theta: the host's coefficients, or null when \p thetaBuf already
/// holds them (the hyper model's GPU pass). With host coefficients the path is one glUniform4fv and four features per
/// table load: no buffer upload (that cost about 21 microseconds of GPU time per rescoring, see --mode profile). A model
/// whose D does not fit the uniform array, or \p allowUniform false (the checks' reference), takes the buffer path.
void RunScore(const Scene& sc, const ModelGpu& mg, GLuint thetaBuf, const float* theta, GLuint cmdBuf, bool outScores,
              bool vertexPass = false, bool allowUniform = true) {
    const bool uni = theta != nullptr && allowUniform && UniformTheta(mg.m);
    const bool vs = vertexPass && sc.vertexPassOk;
    const ScoreProg& p = uni ? (outScores ? sc.scoreUOut : (vs ? sc.scoreUVs : sc.scoreU))
                             : (outScores ? sc.scoreOut : (vs ? sc.scoreVs : sc.score));
    if (!uni) {
        if (theta != nullptr) {
            gl.BindBuffer(kStorageBuffer, thetaBuf);
            gl.BufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(mg.m.ThetaSize() * 4), theta);
        }
        gl.BindBufferBase(kStorageBuffer, 3, thetaBuf);
    }
    gl.BindBufferBase(kStorageBuffer, 0, sc.unitsBuf);
    gl.BindBufferBase(kStorageBuffer, 1, cmdBuf);
    gl.BindBufferBase(kStorageBuffer, 2, mg.tableBuf);
    if (outScores) gl.BindBufferBase(kStorageBuffer, 4, sc.scoresBuf);
    gl.UseProgram(p.id);
    gl.Uniform1ui(p.featureCount, mg.m.D);
    gl.Uniform1f(p.tau, mg.m.tau);
    if (uni) gl.Uniform4fv(p.th, static_cast<GLsizei>(1 + mg.m.D / 2), theta);
    RunUnits(sc, p);
}

/// The first layer's camera part of idea 204's network for one camera (host, closed form, one number per hidden unit):
/// c_j = W0_j[3:7] . [omega, rho - ln 6] + b0_j. Written into c (mg.sineHidden floats; c holds kSineMaxHidden). No allocation.
void SineCoefficients(const ModelGpu& mg, const x179::ViewTerms& t, float* c) {
    const double feat[4] = { t.omega[0], t.omega[1], t.omega[2], t.rho - kSineRhoCentre };
    const float* w0 = mg.hostW0.data();
    const float* b0 = mg.hostB0.data();
    for (int j = 0; j < mg.sineHidden; ++j) {
        const float* w = w0 + kSineInputs * j;
        double acc = static_cast<double>(b0[j]);
        for (int i = 0; i < 4; ++i) acc += static_cast<double>(w[3 + i]) * feat[i];
        c[j] = static_cast<float>(acc);
    }
}

/// The vertex-stage pass of the sine network (sine_score.comp) into \p cmdBuf: one vertex per unit, rasterizer off.
/// \p c: SineCoefficients of this camera; \p omega: the camera direction. \p outScores: the build that also writes f
/// per unit into the scene's score buffer (the checks and --mode sine_scores; never a timed pass).
void RunSine(const Scene& sc, const ModelGpu& mg, const float* c, const double* omega, GLuint cmdBuf, bool outScores = false) {
    const int wi = mg.sineHidden == 32 ? 0 : 1;  // LoadSine admits the two widths only
    const SineProg& sp = outScores ? sc.sineOut[wi] : sc.sine[wi];
    gl.BindBufferBase(kStorageBuffer, 0, sc.unitsBuf);
    gl.BindBufferBase(kStorageBuffer, 1, cmdBuf);
    gl.BindBufferBase(kStorageBuffer, 2, mg.sineNet);
    if (outScores) gl.BindBufferBase(kStorageBuffer, 4, sc.scoresBuf);
    gl.UseProgram(sp.id);
    gl.Uniform4fv(sp.cv, mg.sineHidden / 4, c);
    gl.Uniform4f(sp.om, static_cast<GLfloat>(omega[0]), static_cast<GLfloat>(omega[1]),
                 static_cast<GLfloat>(omega[2]), mg.sineA);
    gl.Uniform1f(sp.pb, mg.sineB);
    gl.Uniform1f(sp.w0, mg.sineW0);
    gl.Uniform1f(sp.tau, mg.sineTau);
    ScoreProg p;
    p.id = sp.id;
    p.vertex = true;
    RunUnits(sc, p);
}

/// The CPU mirror of sine_score.comp in float32, in the shader's own order of operations (the check's reference; never
/// in a timed path). \p c: SineCoefficients of the camera; \p xn: units x 3; \p out: f per unit.
void SineScoreCpu(const ModelGpu& mg, const float* c, const double* omega, const float* xn, std::uint32_t U, float* out) {
    const float* net = mg.hostNet.data();
    const float om[3] = { static_cast<float>(omega[0]), static_cast<float>(omega[1]), static_cast<float>(omega[2]) };
    const int H = mg.sineHidden;
    const SineLayout L = SineLayoutOf(H);
    const int quads = H / 4;
    float h1[kSineMaxHidden];
    for (std::uint32_t u = 0; u < U; ++u) {
        const float* x = xn + 3 * std::size_t{ u };
        for (int j = 0; j < H; ++j) {
            const float* w = net + 4 * (L.wx + static_cast<std::size_t>(j));
            h1[j] = std::sin(mg.sineW0 * ((w[0] * x[0] + w[1] * x[1] + w[2] * x[2]) + c[j]));
        }
        float o = net[4 * L.b2];
        for (int j = 0; j < H; ++j) {
            const float* row = net + 4 * (L.w1 + L.quads * static_cast<std::size_t>(j));
            float z = net[4 * L.b1 + static_cast<std::size_t>(j)];
            for (int q = 0; q < quads; ++q) {
                const float* r4 = row + 4 * q;
                const float* h4 = h1 + 4 * q;
                z += r4[0] * h4[0] + r4[1] * h4[1] + r4[2] * h4[2] + r4[3] * h4[3];
            }
            o += net[4 * L.w2 + static_cast<std::size_t>(j)] * std::sin(mg.sineW0 * z);
        }
        out[u] = mg.sineA * (om[0] * x[0] + om[1] * x[1] + om[2] * x[2]) + mg.sineB - o;
    }
}

void RunMask(const Scene& sc, const MaskGpu& mk, std::uint32_t row, GLuint cmdBuf, bool vertexPass = false) {
    const ScoreProg& p = vertexPass && sc.vertexPassOk ? sc.maskVs : sc.maskProg;
    gl.BindBufferBase(kStorageBuffer, 0, sc.unitsBuf);
    gl.BindBufferBase(kStorageBuffer, 1, cmdBuf);
    gl.BindBufferBase(kStorageBuffer, 2, mk.bitsBuf);
    gl.UseProgram(p.id);
    gl.Uniform1ui(p.rowBase, row * mk.m.words);
    RunUnits(sc, p);
}

/// The command list of every table row: one command per run of consecutive kept groups (idea 174's BuildTableRows).
void BuildTableRows(const Scene& sc, TableGpu& tg) {
    const std::size_t G = sc.mesh.groupFirst.size();
    if (G == 0) Fail("a table arm needs --max-group (idea 79's groups)");
    if (tg.t.groups != G) Fail("the stored table has " + std::to_string(tg.t.groups) + " groups, the mesh has " + std::to_string(G));
    std::vector<std::uint32_t> cmds;
    tg.rowBase.assign(tg.t.keys, 0);
    tg.rowCount.assign(tg.t.keys, 0);
    tg.rowTris.assign(tg.t.keys, 0);
    for (std::uint32_t k = 0; k < tg.t.keys; ++k) {
        const std::uint8_t* row = tg.t.rows.data() + std::size_t{ k } * tg.t.groups;
        tg.rowBase[k] = static_cast<std::uint32_t>(cmds.size() / 5);
        std::size_t g = 0;
        std::uint64_t indices = 0;
        while (g < G) {
            if (row[g] == 0) { ++g; continue; }
            const std::size_t first = g;
            std::uint32_t count = 0;
            while (g < G && row[g] != 0) { count += sc.mesh.groupCount[g]; ++g; }
            cmds.insert(cmds.end(), { count, 1u, sc.mesh.groupFirst[first], 0u, 0u });
            ++tg.rowCount[k];
            indices += count;
        }
        tg.rowTris[k] = indices / 3;
    }
    tg.cmdBuf = MakeBuffer(kIndirectBuffer, cmds.size() * 4, cmds.data(), kStaticDraw);
}

// ---- the arms -------------------------------------------------------------------------------------------

enum class Kind { Whole, WholeOrig, WholeMdi, Field, Mask, Table, Sine };

constexpr int kMaxSlots = 4;  // command lists one arm can keep (the reported arm field_lru)

/// The host state of an arm's zone cache: per slot, the camera its command list was scored for. One slot is winner
/// 160's cache (the gated arm). With more slots the lists of the zones left behind are kept, so a camera that comes
/// back finds its list again; the least recently used slot is the one replaced.
struct ZoneState {
    bool valid[kMaxSlots] = { false, false, false, false };
    V3 eye[kMaxSlots];
    std::uint64_t used[kMaxSlots] = { 0, 0, 0, 0 };
    int current = 0;
    std::uint64_t rescorings = 0, fallbacks = 0, frames = 0;
};

struct Arm {
    std::string name, kindText, file;
    Kind kind = Kind::Whole;
    bool cache = true, cpuScore = false;
    int pass = -1;  // the scoring pass: -1 the run's default (--score-pass), 0 compute dispatch, 1 vertex stage
    int slots = 1;            // zone-cache slots: 1 (the gated arm) or kMaxSlots (field_lru)
    float zoneScale = 1.0f;   // the zone's angle against --zone-deg (field_wide: 2)
    int model = -1, mask = -1, table = -1;
    GLuint cmdBuf[kMaxSlots] = { 0, 0, 0, 0 }, thetaBuf = 0;
    ZoneState z;
};

/// What the host decided for one frame; the submit only reads it.
struct Decision {
    bool rescoring = false, fallback = false;
    int slot = 0;                       // the command list this frame draws (and, on a rescoring, writes)
    std::uint32_t row = 0, key = 0;
    x179::ViewTerms terms;
    std::vector<float> theta;           // host-computed coefficients (atlas and one_set models)
    std::vector<std::uint32_t> counts;  // field_cpu: the index count of every unit (0 = skipped)
};

struct Runner {
    Scene& sc;
    std::vector<ModelGpu>& models;
    std::vector<MaskGpu>& masks;
    std::vector<TableGpu>& tables;
    std::vector<float> weights, scores;       // scratch of the host decisions
    std::vector<std::uint32_t> cmdScratch;    // field_cpu: the command list uploaded on a rescoring
    bool avx2 = x179::CpuHasAvx2Fma();

    using Saved = ZoneState;
    static Saved Save(const Arm& a) { return a.z; }
    static void Restore(Arm& a, const Saved& s) { a.z = s; }

    void Setup(Arm& arm) {
        if (arm.kind == Kind::Field || arm.kind == Kind::Mask || arm.kind == Kind::Sine) {
            for (int s = 0; s < arm.slots; ++s) {
                arm.cmdBuf[s] = MakeBuffer(kStorageBuffer, std::size_t{ sc.unitCount } * 20, nullptr,
                                           arm.cpuScore ? x179::kStreamDraw : kDynamicCopy);
            }
        }
        if (arm.kind == Kind::Field && arm.model >= 0) {
            const ModelGpu& mg = models[static_cast<std::size_t>(arm.model)];
            arm.thetaBuf = MakeBuffer(kStorageBuffer, mg.m.ThetaSize() * 4, nullptr);
            weights.resize(std::max(weights.size(), mg.m.SetSize()));
        }
        scores.resize(sc.unitCount);
        cmdScratch.resize(5 * std::size_t{ sc.unitCount });
    }

    /// Sizes a decision's buffers for an arm, outside every timed region.
    void Prepare(const Arm& arm, Decision& d) const {
        if (arm.kind == Kind::Sine) { d.theta.resize(kSineMaxHidden); return; }
        if (arm.kind != Kind::Field || arm.model < 0) return;
        const ModelGpu& mg = models[static_cast<std::size_t>(arm.model)];
        d.theta.resize(mg.m.ThetaSize());
        if (arm.cpuScore) d.counts.resize(sc.unitCount);
    }

    static void Init(Arm& arm) { arm.z = ZoneState{}; }

    /// The slot whose stored list is valid for this camera, or -1. The slot in use is tried first: one test per frame
    /// inside a zone, as with one slot.
    [[nodiscard]] int FindSlot(const Arm& arm, V3 eye) const {
        if (!arm.cache) return -1;
        ZoneParams zone = sc.s.zone;
        zone.zoneDeg *= arm.zoneScale;
        const ZoneState& z = arm.z;
        if (z.valid[z.current] && InsideBall(eye, z.eye[z.current], sc.s.rig, zone)) return z.current;
        for (int s = 0; s < arm.slots; ++s)
            if (s != z.current && z.valid[s] && InsideBall(eye, z.eye[s], sc.s.rig, zone)) return s;
        return -1;
    }

    static void Hit(Arm& arm, Decision& d, int slot) {
        arm.z.current = slot;
        arm.z.used[slot] = arm.z.frames;
        d.slot = slot;
    }

    /// A rescoring takes the only slot, a free one, else the least recently used.
    static void Rescore(Arm& arm, Decision& d, V3 eye) {
        ZoneState& z = arm.z;
        int slot = 0;
        for (int s = 0; s < arm.slots; ++s) {
            if (!z.valid[s]) { slot = s; break; }
            if (z.used[s] < z.used[slot]) slot = s;
        }
        z.valid[slot] = true;
        z.eye[slot] = eye;
        z.used[slot] = z.frames;
        z.current = slot;
        ++z.rescorings;
        d.slot = slot;
        d.rescoring = true;
    }

    /// The host work of one frame: the zone test and, on leaving the zone, the nearest anchors, the blend and the
    /// coefficients (the network of a hyper model is left to the GPU). No GL call.
    void Decide(Arm& arm, const CamState& c, Decision& d) {
        ++arm.z.frames;
        d.rescoring = false;
        d.fallback = false;
        d.slot = arm.z.current;
        const V3 eye = c.cam.eye;
        if (arm.kind == Kind::Whole || arm.kind == Kind::WholeOrig || arm.kind == Kind::WholeMdi) return;
        if (arm.kind == Kind::Table) {
            const V3 rel = eye - sc.s.tableRig;
            d.key = x179::TableKeyOfEye(rel.x, rel.y, rel.z, sc.s.tableUnit);
            return;
        }
        const float centre[3] = { sc.s.rig.x, sc.s.rig.y, sc.s.rig.z };
        if (arm.kind == Kind::Mask) {
            const MaskGpu& mk = masks[static_cast<std::size_t>(arm.mask)];
            if (!mk.usable) { d.fallback = true; ++arm.z.fallbacks; return; }
            if (const int hit = FindSlot(arm, eye); hit >= 0) { Hit(arm, d, hit); return; }
            d.terms = x179::TermsOf(centre, sc.s.unit, eye.x, eye.y, eye.z);
            d.row = x179::NearestMaskRow(mk.m, d.terms);
            Rescore(arm, d, eye);
            return;
        }
        if (arm.model < 0) { d.fallback = true; ++arm.z.fallbacks; return; }
        const ModelGpu& mg = models[static_cast<std::size_t>(arm.model)];
        if (!mg.usable) { d.fallback = true; ++arm.z.fallbacks; return; }
        if (arm.kind == Kind::Sine) {
            // Idea 218: outside the trained log-distance range (the margin of 179's shells) the whole mesh is drawn.
            if (const int hit = FindSlot(arm, eye); hit >= 0) { Hit(arm, d, hit); return; }
            d.terms = x179::TermsOf(centre, sc.s.unit, eye.x, eye.y, eye.z);
            if (d.terms.rho < double(mg.sineRhoMin) - double(x179::kShellMargin) ||
                d.terms.rho > double(mg.sineRhoMax) + double(x179::kShellMargin)) {
                d.fallback = true;
                arm.z.valid[arm.z.current] = false;
                ++arm.z.fallbacks;
                return;
            }
            d.theta.resize(kSineMaxHidden);
            SineCoefficients(mg, d.terms, d.theta.data());
            Rescore(arm, d, eye);
            return;
        }
        if (const int hit = FindSlot(arm, eye); hit >= 0) { Hit(arm, d, hit); return; }
        d.terms = x179::TermsOf(centre, sc.s.unit, eye.x, eye.y, eye.z);
        if (!x179::InsideShells(mg.m, d.terms.rho)) {
            // Outside the trained distance shells: the whole mesh. The zone cache holds nothing for this camera.
            d.fallback = true;
            arm.z.valid[arm.z.current] = false;
            ++arm.z.fallbacks;
            return;
        }
        if (mg.m.kind != x179::kKindHyper || arm.cpuScore) {
            x179::WeightsFor(mg.m, d.terms, weights.data());
            x179::Coefficients(mg.m, weights.data(), d.terms, d.theta.data());
        }
        if (arm.cpuScore) {
            if (avx2) x179::ScoreUnitsAvx2(mg.decoded.data(), sc.xn.data(), sc.unitCount, mg.m.D, d.theta.data(), scores.data());
            else x179::ScoreUnitsScalar(mg.decoded.data(), sc.xn.data(), sc.unitCount, mg.m.D, d.theta.data(), scores.data());
            for (std::uint32_t i = 0; i < sc.unitCount; ++i) {
                d.counts[i] = scores[i] >= mg.m.tau ? 3 * sc.mesh.units[i].triCount : 0u;
            }
        }
        Rescore(arm, d, eye);
    }

    [[nodiscard]] bool VertexPass(const Arm& arm) const { return (arm.pass < 0 ? sc.s.scorePass : arm.pass) == 1; }

    /// The GL work of one frame: on a rescoring the upload and the scoring pass, then the draw.
    void Submit(const Arm& arm, const CamState& c, const Decision& d) {
        switch (arm.kind) {
        case Kind::Whole: sc.DrawWhole(c, sc.vaoUnits); return;
        case Kind::WholeOrig: sc.DrawWhole(c, sc.vaoOrig); return;
        case Kind::WholeMdi: sc.DrawCommands(c, sc.vaoUnits, sc.cmdAllBuf, 0, sc.unitCount); return;
        case Kind::Table: {
            const TableGpu& tg = tables[static_cast<std::size_t>(arm.table)];
            const std::uint32_t key = std::min<std::uint32_t>(d.key, tg.t.keys - 1);
            sc.DrawCommands(c, sc.vaoGroups, tg.cmdBuf, tg.rowBase[key], tg.rowCount[key]);
            return;
        }
        case Kind::Mask:
            if (d.fallback) { sc.DrawWhole(c, sc.vaoUnits); return; }
            if (d.rescoring) RunMask(sc, masks[static_cast<std::size_t>(arm.mask)], d.row, arm.cmdBuf[d.slot], VertexPass(arm));
            sc.DrawCommands(c, sc.vaoUnits, arm.cmdBuf[d.slot], 0, sc.unitCount);
            return;
        case Kind::Sine: {
            if (d.fallback) { sc.DrawWhole(c, sc.vaoUnits); return; }
            if (d.rescoring) {
                const ModelGpu& mg = models[static_cast<std::size_t>(arm.model)];
                RunSine(sc, mg, d.theta.data(), d.terms.omega, arm.cmdBuf[d.slot]);
            }
            sc.DrawCommands(c, sc.vaoUnits, arm.cmdBuf[d.slot], 0, sc.unitCount);
            return;
        }
        case Kind::Field: {
            if (d.fallback) { sc.DrawWhole(c, sc.vaoUnits); return; }
            if (d.rescoring) {
                const ModelGpu& mg = models[static_cast<std::size_t>(arm.model)];
                if (arm.cpuScore) {
                    for (std::uint32_t i = 0; i < sc.unitCount; ++i) {
                        std::uint32_t* o = cmdScratch.data() + 5 * std::size_t{ i };
                        o[0] = d.counts[i]; o[1] = 1u; o[2] = 3 * sc.mesh.units[i].firstTri; o[3] = 0u; o[4] = 0u;
                    }
                    // A new store each time (glBufferData), not an update in place: the driver need not wait for the
                    // draws still reading the old list (--mode profile: about 11 against 25 microseconds).
                    gl.BindBuffer(kIndirectBuffer, arm.cmdBuf[d.slot]);
                    gl.BufferData(kIndirectBuffer, static_cast<GLsizeiptr>(cmdScratch.size() * 4), cmdScratch.data(), x179::kStreamDraw);
                } else if (mg.m.kind == x179::kKindHyper) {
                    RunHyper(sc, mg, d.terms, arm.thetaBuf);
                    RunScore(sc, mg, arm.thetaBuf, nullptr, arm.cmdBuf[d.slot], false, VertexPass(arm));
                } else {
                    RunScore(sc, mg, arm.thetaBuf, d.theta.data(), arm.cmdBuf[d.slot], false, VertexPass(arm));
                }
            }
            sc.DrawCommands(c, sc.vaoUnits, arm.cmdBuf[d.slot], 0, sc.unitCount);
            return;
        }
        }
    }

    /// One whole frame (untimed paths: start-up, stats, screenshots, checks).
    void Frame(Arm& arm, const CamState& c, Decision& d) {
        Decide(arm, c, d);
        Submit(arm, c, d);
    }

    /// Triangles the last frame of an arm submitted (untimed, reads the command list back).
    std::uint64_t TrianglesDrawn(const Arm& arm, const Decision& d, std::vector<std::uint32_t>& scratch) const {
        if (arm.kind == Kind::Whole || arm.kind == Kind::WholeOrig || arm.kind == Kind::WholeMdi || d.fallback) return sc.triCount;
        if (arm.kind == Kind::Table) {
            const TableGpu& tg = tables[static_cast<std::size_t>(arm.table)];
            return tg.rowTris[std::min<std::uint32_t>(d.key, tg.t.keys - 1)];
        }
        scratch.resize(5 * std::size_t{ sc.unitCount });
        gl.Finish();
        gl.BindBuffer(kStorageBuffer, arm.cmdBuf[d.slot]);
        gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(scratch.size() * 4), scratch.data());
        std::uint64_t indices = 0;
        for (std::uint32_t i = 0; i < sc.unitCount; ++i) indices += scratch[5 * std::size_t{ i }];
        return indices / 3;
    }
};

/// The camera path of one view: the pose turned about its own up axis through the target, out to \p ampDeg and back
/// (idea 149's path, the one winner 160 was timed on).
std::vector<CamState> MakePath(const Scene& sc, const Cam& pose, int frames, float ampDeg) {
    V3 r, u, f;
    Axes(pose, r, u, f);
    std::vector<CamState> out;
    for (int k = 0; k < frames; ++k) {
        Cam cam = pose;
        cam.eye = RotateAbout(pose.eye, pose.target, u, PathOffsetDeg(k, frames, ampDeg));
        out.push_back(sc.MakeCam(cam));
    }
    return out;
}

// ---- arguments ------------------------------------------------------------------------------------------

struct Args {
    std::map<std::string, std::string> kv;
    std::vector<std::string> armSpecs;
    bool allowBattery = false;
    [[nodiscard]] bool Has(const std::string& k) const { return kv.count(k) != 0; }
    [[nodiscard]] std::string Str(const std::string& k) const {
        const auto it = kv.find(k);
        if (it == kv.end()) Fail("--" + k + " is required");
        return it->second;
    }
    [[nodiscard]] std::string Opt(const std::string& k) const {
        const auto it = kv.find(k);
        return it == kv.end() ? std::string() : it->second;
    }
    [[nodiscard]] double Num(const std::string& k, double fallback) const {
        const auto it = kv.find(k);
        if (it == kv.end()) return fallback;
        char* end = nullptr;
        const double v = std::strtod(it->second.c_str(), &end);
        if (end == it->second.c_str() || *end != '\0') Fail("--" + k + " needs a number");
        return v;
    }
    [[nodiscard]] double Need(const std::string& k) const {
        if (!Has(k)) Fail("--" + k + " is required");
        return Num(k, 0);
    }
};

Args ParseArgs(int argc, char** argv) {
    static const std::set<std::string> known = {
        "mode", "mesh", "poses", "rows", "rig", "unit", "out", "model", "frames", "path-amp", "warmup", "repeats",
        "order-seed", "zone-deg", "shells-per-octave", "width", "height", "cluster", "max-group", "stats-stride",
        "max-views", "shots", "table-rig", "table-unit", "score-pass" };
    Args a;
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        if (arg.rfind("--", 0) != 0 || i + 1 >= argc) Fail("bad argument " + arg);
        const std::string key = arg.substr(2), value = argv[++i];
        if (key == "arm") { a.armSpecs.push_back(value); continue; }
        if (known.count(key) == 0) Fail("unknown argument " + arg);
        a.kv[key] = value;
    }
    return a;
}

Arm ParseArm(const std::string& spec) {
    const std::size_t eq = spec.find('=');
    if (eq == std::string::npos || eq == 0) Fail("--arm needs NAME=KIND[:FILE]: " + spec);
    Arm a;
    a.name = spec.substr(0, eq);
    const std::size_t colon = spec.find(':', eq);
    a.kindText = spec.substr(eq + 1, colon == std::string::npos ? std::string::npos : colon - eq - 1);
    if (colon != std::string::npos) a.file = spec.substr(colon + 1);
    const std::string& k = a.kindText;
    bool needsFile = true;
    if (k == "whole") { a.kind = Kind::Whole; needsFile = false; }
    else if (k == "whole_orig") { a.kind = Kind::WholeOrig; needsFile = false; }
    else if (k == "whole_mdi") { a.kind = Kind::WholeMdi; needsFile = false; }
    else if (k == "field") a.kind = Kind::Field;
    else if (k == "field_nocache") { a.kind = Kind::Field; a.cache = false; }
    else if (k == "field_cpu") { a.kind = Kind::Field; a.cpuScore = true; }
    else if (k == "field_compute") { a.kind = Kind::Field; a.pass = 0; }
    else if (k == "field_vs") { a.kind = Kind::Field; a.pass = 1; }
    else if (k == "field_lru") { a.kind = Kind::Field; a.slots = kMaxSlots; }
    else if (k == "field_wide") { a.kind = Kind::Field; a.zoneScale = 2.0f; }
    else if (k == "mask") a.kind = Kind::Mask;
    else if (k == "table") a.kind = Kind::Table;
    else if (k == "sine") a.kind = Kind::Sine;                       // idea 218: the sine network, zone cache on
    else if (k == "sine_nocache") { a.kind = Kind::Sine; a.cache = false; }  // rescoring every frame (cost per pass)
    else Fail("unknown arm kind " + k);
    if (needsFile && a.file.empty()) Fail("arm " + a.name + " needs NAME=" + k + ":FILE");
    return a;
}

V3 ParseV3(const std::string& s) {
    const auto p = Split(s, ',');
    if (p.size() != 3) Fail("expected X,Y,Z: " + s);
    return { std::strtof(p[0].c_str(), nullptr), std::strtof(p[1].c_str(), nullptr), std::strtof(p[2].c_str(), nullptr) };
}

// ---- window ---------------------------------------------------------------------------------------------

struct Window {
    std::string renderer, version;
    bool blocked = false;
    Window(int w, int h) {
        SetTraceLogLevel(LOG_WARNING);
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(w, h, "nosp_x218_sine_field");
        if (!IsWindowReady()) Fail("cannot open the hidden window");
        std::string err;
        if (!LoadGl(err)) Fail(err);
        renderer = reinterpret_cast<const char*>(gl.GetString(kRenderer));
        GLint major = 0, minor = 0;
        gl.GetIntegerv(kMajor, &major);
        gl.GetIntegerv(kMinor, &minor);
        version = std::to_string(major) + "." + std::to_string(minor);
        blocked = major < 4 || (major == 4 && minor < 3);
    }
    ~Window() {
        if (IsWindowReady()) CloseWindow();
    }
    Window(const Window&) = delete;
    Window& operator=(const Window&) = delete;
};

Settings ReadSettings(const Args& a) {
    Settings s;
    s.width = static_cast<int>(a.Num("width", 1024));
    s.height = static_cast<int>(a.Num("height", 1024));
    s.zone.zoneDeg = static_cast<float>(a.Num("zone-deg", 2.0));
    s.zone.shellsPerOctave = static_cast<float>(a.Num("shells-per-octave", 2.0));
    const std::string pass = a.Has("score-pass") ? a.Str("score-pass") : std::string("compute");
    if (pass != "vertex" && pass != "compute") Fail("--score-pass is vertex or compute");
    s.scorePass = pass == "vertex" ? 1 : 0;
    if (s.width < 16 || s.height < 16 || s.width > 8192 || s.height > 8192) Fail("bad --width or --height");
    if (!(s.zone.zoneDeg > 0.0f) || !(s.zone.shellsPerOctave > 0.0f)) Fail("bad zone settings");
    return s;
}

/// Builds the scene of a triangle list. The field's frame is --rig and --unit, or the mesh bounds when not given.
void CreateScene(Scene& sc, const std::vector<Triangle>& tris, const Args& a, Settings s) {
    const auto perCluster = static_cast<std::uint32_t>(a.Num("cluster", 64));
    const auto maxGroup = static_cast<std::uint32_t>(a.Num("max-group", 0));
    if (perCluster < 1) Fail("bad --cluster");
    MeshCpu m = BuildMesh(tris, perCluster, maxGroup);
    if (a.Has("rig") != a.Has("unit")) Fail("--rig and --unit go together");
    s.rig = a.Has("rig") ? ParseV3(a.Str("rig")) : m.centre;
    s.unit = a.Has("unit") ? static_cast<float>(a.Need("unit")) : m.radius;
    if (!(s.unit > 0.0f)) Fail("bad --unit");
    if (a.Has("table-rig") != a.Has("table-unit")) Fail("--table-rig and --table-unit go together");
    s.tableRig = a.Has("table-rig") ? ParseV3(a.Str("table-rig")) : s.rig;
    s.tableUnit = a.Has("table-unit") ? static_cast<float>(a.Need("table-unit")) : s.unit;
    if (!(s.tableUnit > 0.0f)) Fail("bad --table-unit");
    sc.Create(std::move(m), s);
}

void LoadScene(Scene& sc, const Args& a, const Settings& s) {
    const std::string path = a.Str("mesh");
    const nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(path);
    if (!loaded.ok || loaded.mesh.Empty()) Fail("mesh has no usable triangles: " + path);
    CreateScene(sc, loaded.mesh.triangles, a, s);
}

// ---- the model check (GPU scores against the CPU reference) ---------------------------------------------

struct CheckResult {
    std::size_t views = 0, fallbackViews = 0;
    float maxAbsErr = 0.0f;          // GPU score against the CPU mirror on the same FP16 table
    float halfVsExact = 0.0f;        // CPU mirror on the FP16 table against the exact double evaluation
    float avx2Max = 0.0f;            // AVX2 scorer against the scalar one
    float thetaMax = 0.0f;           // hyper: GPU theta against the CPU network
    std::uint64_t differingUnits = 0, boundaryUnits = 0, units = 0;
    std::uint64_t vertexPassDiffering = 0;  // units the vertex-stage pass and the compute pass decide differently
    bool vertexPass = false;         // the vertex-stage pass was available and compared
    bool uniformPath = false;        // the uniform-coefficient path (the timed one) was compared too
    float uniformMaxErr = 0.0f;      // its GPU scores against the same CPU reference
    std::uint64_t uniformDiffering = 0;  // units its passes (compute and vertex stage) decide differently from the CPU
    bool teeth = false;              // a wrong coefficient is detected by the same comparison
    [[nodiscard]] bool Ok() const {
        return maxAbsErr <= kScoreTolerance && uniformMaxErr <= kScoreTolerance && differingUnits == 0 && teeth &&
               thetaMax <= kScoreTolerance;
    }
};

/// Scores every unit on the GPU and on the CPU for each eye and compares. A unit within the tolerance of the
/// threshold may fall on either side (counted as a boundary unit, never as a difference).
CheckResult CheckModel(const Scene& sc, const ModelGpu& mg, const std::vector<V3>& eyes) {
    CheckResult r;
    const x179::FieldModel& m = mg.m;
    const std::uint32_t U = sc.unitCount;
    const GLuint thetaBuf = MakeBuffer(kStorageBuffer, m.ThetaSize() * 4, nullptr);
    const GLuint cmdBuf = MakeBuffer(kStorageBuffer, std::size_t{ U } * 20, nullptr);
    const GLuint cmdBufVs = MakeBuffer(kStorageBuffer, std::size_t{ U } * 20, nullptr);
    std::vector<std::uint32_t> cmdsVs(5 * std::size_t{ U }), cmdsU(5 * std::size_t{ U }), cmdsUVs(5 * std::size_t{ U });
    std::vector<float> gpuU(U);
    r.vertexPass = sc.vertexPassOk;
    // The timed path of a host-coefficient model (uniform array, four features per load): checked beside the buffer path.
    r.uniformPath = m.kind != x179::kKindHyper && UniformTheta(m);
    std::vector<float> w(m.SetSize()), theta(m.ThetaSize()), thetaGpu(m.ThetaSize()), cpu(U), gpu(U), fast(U), bad(U);
    std::vector<std::uint32_t> cmds(5 * std::size_t{ U });
    const float centre[3] = { sc.s.rig.x, sc.s.rig.y, sc.s.rig.z };
    const bool avx2 = x179::CpuHasAvx2Fma();
    for (const V3& eye : eyes) {
        const x179::ViewTerms t = x179::TermsOf(centre, sc.s.unit, eye.x, eye.y, eye.z);
        if (!x179::InsideShells(m, t.rho)) { ++r.fallbackViews; continue; }
        ++r.views;
        x179::WeightsFor(m, t, w.data());
        x179::Coefficients(m, w.data(), t, theta.data());
        if (m.kind == x179::kKindHyper) {
            RunHyper(sc, mg, t, thetaBuf);
            gl.BindBuffer(kStorageBuffer, thetaBuf);
            gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(thetaGpu.size() * 4), thetaGpu.data());
            for (std::size_t i = 0; i < theta.size(); ++i) r.thetaMax = std::max(r.thetaMax, std::fabs(thetaGpu[i] - theta[i]));
        } else {
            gl.BindBuffer(kStorageBuffer, thetaBuf);
            gl.BufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(theta.size() * 4), theta.data());
        }
        const auto readList = [&](GLuint buf, std::vector<std::uint32_t>& out) {
            gl.BindBuffer(kStorageBuffer, buf);
            gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(out.size() * 4), out.data());
        };
        RunScore(sc, mg, thetaBuf, nullptr, cmdBuf, true);
        gl.BindBuffer(kStorageBuffer, sc.scoresBuf);
        gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(U) * 4, gpu.data());
        readList(cmdBuf, cmds);
        if (sc.vertexPassOk) {
            RunScore(sc, mg, thetaBuf, nullptr, cmdBufVs, false, true);
            readList(cmdBufVs, cmdsVs);
        }
        if (r.uniformPath) {
            RunScore(sc, mg, thetaBuf, theta.data(), cmdBufVs, true);
            gl.BindBuffer(kStorageBuffer, sc.scoresBuf);
            gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(U) * 4, gpuU.data());
            RunScore(sc, mg, thetaBuf, theta.data(), cmdBufVs, false, false);
            readList(cmdBufVs, cmdsU);
            cmdsUVs = cmdsU;
            if (sc.vertexPassOk) {
                RunScore(sc, mg, thetaBuf, theta.data(), cmdBufVs, false, true);
                readList(cmdBufVs, cmdsUVs);
            }
        }
        // For a hyper model the GPU pass scored with the GPU's own theta: mirror it with that theta.
        const float* th = m.kind == x179::kKindHyper ? thetaGpu.data() : theta.data();
        x179::ScoreUnitsScalar(mg.decoded.data(), sc.xn.data(), U, m.D, th, cpu.data());
        if (avx2) {
            x179::ScoreUnitsAvx2(mg.decoded.data(), sc.xn.data(), U, m.D, th, fast.data());
            for (std::uint32_t i = 0; i < U; ++i) r.avx2Max = std::max(r.avx2Max, std::fabs(fast[i] - cpu[i]));
        }
        for (std::uint32_t i = 0; i < U; ++i) {
            ++r.units;
            r.maxAbsErr = std::max(r.maxAbsErr, std::fabs(gpu[i] - cpu[i]));
            const double exact = x179::EvalDirect(m, w.data(), t, sc.xn.data() + 3 * std::size_t{ i });
            r.halfVsExact = std::max(r.halfVsExact, static_cast<float>(std::fabs(double(cpu[i]) - exact)));
            const bool drawnGpu = cmds[5 * std::size_t{ i }] != 0, drawnCpu = cpu[i] >= m.tau;
            if (std::fabs(cpu[i] - m.tau) <= kScoreTolerance) ++r.boundaryUnits;
            else if (drawnGpu != drawnCpu) ++r.differingUnits;
            if (drawnGpu && cmds[5 * std::size_t{ i }] != 3 * sc.mesh.units[i].triCount) ++r.differingUnits;
            if (sc.vertexPassOk && std::fabs(cpu[i] - m.tau) > kScoreTolerance &&
                (cmdsVs[5 * std::size_t{ i }] != cmds[5 * std::size_t{ i }] || cmdsVs[5 * std::size_t{ i } + 2] != cmds[5 * std::size_t{ i } + 2])) {
                ++r.vertexPassDiffering;
                ++r.differingUnits;
            }
            if (cmds[5 * std::size_t{ i } + 2] != 3 * sc.mesh.units[i].firstTri) ++r.differingUnits;
            if (r.uniformPath) {
                r.uniformMaxErr = std::max(r.uniformMaxErr, std::fabs(gpuU[i] - cpu[i]));
                const std::uint32_t want = drawnCpu ? 3 * sc.mesh.units[i].triCount : 0u;
                const bool away = std::fabs(cpu[i] - m.tau) > kScoreTolerance;
                for (const std::vector<std::uint32_t>* list : { &cmdsU, &cmdsUVs }) {
                    const std::uint32_t* c5 = list->data() + 5 * std::size_t{ i };
                    const bool wrongCmd = (away && c5[0] != want) || (c5[0] != 0 && c5[0] != 3 * sc.mesh.units[i].triCount) ||
                                     c5[1] != 1u || c5[2] != 3 * sc.mesh.units[i].firstTri || c5[3] != 0u || c5[4] != 0u;
                    if (wrongCmd) { ++r.uniformDiffering; ++r.differingUnits; }
                }
            }
        }
        if (!r.teeth) {
            // Teeth: one wrong coefficient on the CPU side must show up as a difference above the tolerance.
            std::vector<float> wrong(th, th + m.ThetaSize());
            wrong[4] += 0.5f;
            x179::ScoreUnitsScalar(mg.decoded.data(), sc.xn.data(), U, m.D, wrong.data(), bad.data());
            float worst = 0.0f;
            for (std::uint32_t i = 0; i < U; ++i) worst = std::max(worst, std::fabs(gpu[i] - bad[i]));
            r.teeth = worst > kScoreTolerance;
        }
    }
    gl.DeleteBuffers(1, &thetaBuf);
    gl.DeleteBuffers(1, &cmdBuf);
    gl.DeleteBuffers(1, &cmdBufVs);
    return r;
}

void PrintCheck(const char* label, const ModelGpu& mg, const CheckResult& r) {
    std::printf("FIELD_CHECK model=%s kind=%u D=%u K=%u views=%zu fallback_views=%zu units=%llu max_abs_err=%.3g "
                "differing_units=%llu boundary_units=%llu half_vs_exact_max=%.3g avx2_max=%.3g theta_max=%.3g vertex_pass=%d "
                "vertex_pass_differing=%llu uniform_path=%d uniform_max_abs_err=%.3g uniform_differing=%llu teeth=%d ok=%d\n",
                label, mg.m.kind, mg.m.D, mg.m.K, r.views, r.fallbackViews, static_cast<unsigned long long>(r.units),
                static_cast<double>(r.maxAbsErr), static_cast<unsigned long long>(r.differingUnits),
                static_cast<unsigned long long>(r.boundaryUnits), static_cast<double>(r.halfVsExact),
                static_cast<double>(r.avx2Max), static_cast<double>(r.thetaMax), r.vertexPass ? 1 : 0,
                static_cast<unsigned long long>(r.vertexPassDiffering), r.uniformPath ? 1 : 0,
                static_cast<double>(r.uniformMaxErr), static_cast<unsigned long long>(r.uniformDiffering), r.teeth ? 1 : 0,
                r.Ok() ? 1 : 0);
}

/// Loads a model file for the scene. A missing or unusable file is not an error here: the arm then draws the whole
/// mesh (the fallback), and the reason is printed. A usable model must also pass a one-view check on the GPU.
ModelGpu LoadModel(const Scene& sc, const std::string& path, V3 probeEye) {
    ModelGpu mg;
    mg.path = path;
    if (!HasFile(path)) { mg.whyNot = "no model file"; return mg; }
    try {
        mg.m = x179::ParseField(ReadBytes(path), path);
    } catch (const std::exception& e) {
        mg.whyNot = e.what();
        return mg;
    }
    UploadModel(sc, mg);
    if (!mg.usable) return mg;
    // The probe: the first view of the run, moved onto the model's first trained shell so it is always scored.
    const V3 dir = Norm(probeEye - sc.s.rig);
    const float dist = sc.s.unit * std::exp(0.5f * (mg.m.rhoMin + mg.m.rhoMax));
    const CheckResult r = CheckModel(sc, mg, { sc.s.rig + dir * dist });
    mg.loadCheckErr = r.maxAbsErr;
    if (!r.Ok()) {
        mg.usable = false;
        mg.whyNot = "failed its load-time self-check (GPU scores against the CPU reference)";
    }
    return mg;
}

// ---- idea 218: the sine model (file, GPU copy, check against the CPU mirror) ---------------------------------

struct SineCheck {
    std::size_t views = 0, fallbackViews = 0;
    std::uint64_t units = 0, boundaryUnits = 0, differingUnits = 0;
    float maxAbsErr = 0.0f;   // GPU f (the build that writes scores) against the CPU mirror
    bool teeth = false;       // a wrong coefficient shows up in the same comparison
    [[nodiscard]] bool Ok() const { return views > 0 && maxAbsErr <= kScoreTolerance && differingUnits == 0 && teeth; }
};

/// True when a camera's log distance lies in the model's trained range (the margin of idea 179's shells).
bool SineInside(const ModelGpu& mg, double rho) {
    return rho >= double(mg.sineRhoMin) - double(x179::kShellMargin) && rho <= double(mg.sineRhoMax) + double(x179::kShellMargin);
}

/// Scores every unit with the sine pass on the GPU for each eye and compares with the CPU mirror. The command list of
/// the TIMED build is compared too: a unit away from the threshold must be drawn exactly when the mirror says so.
/// \p scoresOut / \p drawnOut (optional): rows of views x units for --mode sine_scores (NaN / 1 for a fallback view).
SineCheck CheckSine(const Scene& sc, const ModelGpu& mg, const std::vector<V3>& eyes, std::vector<float>* scoresOut = nullptr,
                    std::vector<std::uint8_t>* drawnOut = nullptr) {
    SineCheck r;
    const std::uint32_t U = sc.unitCount;
    const GLuint cmdBuf = MakeBuffer(kStorageBuffer, std::size_t{ U } * 20, nullptr);
    std::vector<float> c(kSineMaxHidden, 0.0f), bad(kSineMaxHidden, 0.0f), gpu(U), cpu(U), wrong(U);
    std::vector<std::uint32_t> cmds(5 * std::size_t{ U });
    const float centre[3] = { sc.s.rig.x, sc.s.rig.y, sc.s.rig.z };
    if (scoresOut != nullptr) scoresOut->assign(eyes.size() * std::size_t{ U }, std::nanf(""));
    if (drawnOut != nullptr) drawnOut->assign(eyes.size() * std::size_t{ U }, std::uint8_t{ 1 });
    for (std::size_t v = 0; v < eyes.size(); ++v) {
        const V3& eye = eyes[v];
        const x179::ViewTerms t = x179::TermsOf(centre, sc.s.unit, eye.x, eye.y, eye.z);
        if (!SineInside(mg, t.rho)) { ++r.fallbackViews; continue; }
        ++r.views;
        SineCoefficients(mg, t, c.data());
        RunSine(sc, mg, c.data(), t.omega, cmdBuf, true);
        gl.BindBuffer(kStorageBuffer, sc.scoresBuf);
        gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(U) * 4, gpu.data());
        RunSine(sc, mg, c.data(), t.omega, cmdBuf, false);  // the timed build: its commands are the ones compared
        gl.BindBuffer(kStorageBuffer, cmdBuf);
        gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(cmds.size() * 4), cmds.data());
        SineScoreCpu(mg, c.data(), t.omega, sc.xn.data(), U, cpu.data());
        for (std::uint32_t i = 0; i < U; ++i) {
            ++r.units;
            const std::uint32_t* c5 = cmds.data() + 5 * std::size_t{ i };
            r.maxAbsErr = std::max(r.maxAbsErr, std::fabs(gpu[i] - cpu[i]));
            const bool drawnGpu = c5[0] != 0, drawnCpu = cpu[i] >= mg.sineTau;
            if (std::fabs(cpu[i] - mg.sineTau) <= kScoreTolerance) ++r.boundaryUnits;
            else if (drawnGpu != drawnCpu) ++r.differingUnits;
            if ((drawnGpu && c5[0] != 3 * sc.mesh.units[i].triCount) || c5[1] != 1u || c5[2] != 3 * sc.mesh.units[i].firstTri ||
                c5[3] != 0u || c5[4] != 0u) ++r.differingUnits;
            if (scoresOut != nullptr) (*scoresOut)[v * std::size_t{ U } + i] = gpu[i];
            if (drawnOut != nullptr) (*drawnOut)[v * std::size_t{ U } + i] = drawnGpu ? std::uint8_t{ 1 } : std::uint8_t{ 0 };
        }
        if (!r.teeth) {
            // Teeth: one wrong first-layer coefficient on the CPU side must show up above the tolerance.
            bad = c;
            bad[4] += 0.5f;
            SineScoreCpu(mg, bad.data(), t.omega, sc.xn.data(), U, wrong.data());
            float worst = 0.0f;
            for (std::uint32_t i = 0; i < U; ++i) worst = std::max(worst, std::fabs(gpu[i] - wrong[i]));
            r.teeth = worst > kScoreTolerance;
        }
    }
    gl.DeleteBuffers(1, &cmdBuf);
    return r;
}

/// Idea 218's sine model (scripts/export_sine.py writes it; version 2). Little endian. Header, 68 bytes: the magic
/// "X218SIN2"; five uint32 (version 2, hidden H = 64 or 32, inputs 7, units, crc32 of the unit centroids as float32);
/// ten float32 (w0, tau, a, b0, rho_min, rho_max, centre x y z, radius). Then float32 arrays in this order: W0 (H x 7,
/// row major, out x in), b0 (H), W1 (H x H), b1 (H), W2 (H), b2 (1). The GPU copy (sineNet) is laid out for
/// sine_score.comp (SineLayoutOf(H)). A missing file, another size or width, other units, another frame or a failed
/// load-time check make the model unusable: its arms then draw the whole mesh, and the reason is printed.
ModelGpu LoadSine(const Scene& sc, const std::string& path, V3 probeEye) {
    ModelGpu mg;
    mg.path = path;
    if (!HasFile(path)) { mg.whyNot = "no sine model file"; return mg; }
    const std::vector<char> raw = ReadBytes(path);
    constexpr std::size_t kHeader = 8 + 5 * 4 + 10 * 4;
    if (raw.size() < kHeader) { mg.whyNot = "sine model file has the wrong size"; return mg; }
    if (std::memcmp(raw.data(), "X218SIN2", 8) != 0) { mg.whyNot = "sine model file has the wrong magic"; return mg; }
    std::uint32_t head[5];
    std::memcpy(head, raw.data() + 8, sizeof(head));
    float hdr[10];
    std::memcpy(hdr, raw.data() + 28, sizeof(hdr));
    if (head[0] != 2u || SineWidthIndex(head[1]) < 0 || head[2] != static_cast<std::uint32_t>(kSineInputs)) {
        mg.whyNot = "sine model is not a 7-input network with two hidden layers of 32 or 64 (file version 2)";
        return mg;
    }
    mg.sineHidden = static_cast<int>(head[1]);
    const std::size_t kH = static_cast<std::size_t>(mg.sineHidden), kIn = static_cast<std::size_t>(kSineInputs);
    const std::size_t kFloats = kH * kIn + kH + kH * kH + kH + kH + 1;
    const SineLayout L = SineLayoutOf(mg.sineHidden);
    if (raw.size() != kHeader + 4 * kFloats) { mg.whyNot = "sine model file has the wrong size"; return mg; }
    std::vector<float> all(kFloats);
    std::memcpy(all.data(), raw.data() + kHeader, 4 * kFloats);
    for (const float v : all) {
        if (!std::isfinite(v)) { mg.whyNot = "sine model holds a non-finite value"; return mg; }
    }
    for (const float v : hdr) {
        if (!std::isfinite(v)) { mg.whyNot = "sine model header holds a non-finite value"; return mg; }
    }
    mg.sineW0 = hdr[0];
    mg.sineTau = hdr[1];
    mg.sineA = hdr[2];
    mg.sineB = hdr[3];
    mg.sineRhoMin = hdr[4];
    mg.sineRhoMax = hdr[5];
    // The same guards as the atlas (UploadModel): the units and the frame the model was trained for.
    if (head[3] != sc.unitCount) {
        mg.whyNot = "made for " + std::to_string(head[3]) + " units, the mesh has " + std::to_string(sc.unitCount);
        return mg;
    }
    std::vector<float> centroids(3 * std::size_t{ sc.unitCount });
    for (std::uint32_t i = 0; i < sc.unitCount; ++i) std::memcpy(centroids.data() + 3 * std::size_t{ i }, sc.mesh.units[i].centroid, 12);
    if (head[4] != x179::Crc32(centroids.data(), centroids.size() * 4)) { mg.whyNot = "made for other units (centroid hash)"; return mg; }
    const float tol = 1.0e-5f * std::max(1.0f, sc.s.unit);
    if (std::fabs(hdr[6] - sc.s.rig.x) > tol || std::fabs(hdr[7] - sc.s.rig.y) > tol || std::fabs(hdr[8] - sc.s.rig.z) > tol ||
        std::fabs(hdr[9] - sc.s.unit) > tol) {
        mg.whyNot = "made for another frame (centre or radius)";
        return mg;
    }
    if (!(mg.sineRhoMax >= mg.sineRhoMin)) { mg.whyNot = "sine model has an empty distance range"; return mg; }
    const float* W0 = all.data();
    const float* B0 = W0 + kH * kIn;
    const float* W1 = B0 + kH;
    const float* B1 = W1 + kH * kH;
    const float* W2 = B1 + kH;
    const float* B2 = W2 + kH;
    std::vector<float> net(4 * L.vec4s, 0.0f);
    for (std::size_t j = 0; j < kH; ++j)
        for (std::size_t i = 0; i < 3; ++i) net[4 * (L.wx + j) + i] = W0[kIn * j + i];
    std::memcpy(net.data() + 4 * L.w1, W1, sizeof(float) * kH * kH);  // row j = H / 4 vec4 at L.w1 + (H / 4) j
    std::memcpy(net.data() + 4 * L.b1, B1, sizeof(float) * kH);
    std::memcpy(net.data() + 4 * L.w2, W2, sizeof(float) * kH);
    net[4 * L.b2] = B2[0];
    mg.hostW0.assign(W0, W0 + kH * kIn);
    mg.hostB0.assign(B0, B0 + kH);
    mg.hostNet = net;
    if (!sc.vertexPassOk) { mg.whyNot = "the driver lets no vertex shader write storage buffers"; return mg; }
    mg.sineNet = MakeBuffer(kStorageBuffer, net.size() * sizeof(float), net.data(), kStaticDraw);
    // The probe: the first view of the run, moved to the middle of the trained distance range so it is always scored.
    const V3 dir = Norm(probeEye - sc.s.rig);
    const float dist = sc.s.unit * std::exp(0.5f * (mg.sineRhoMin + mg.sineRhoMax));
    const SineCheck r = CheckSine(sc, mg, { sc.s.rig + dir * dist });
    mg.loadCheckErr = r.maxAbsErr;
    if (!r.Ok()) {
        mg.whyNot = "failed its load-time check (GPU scores against the CPU mirror)";
        return mg;
    }
    mg.usable = true;
    return mg;
}

/// --mode sine_scores: the GPU's scores of the sine arm for every given view, written for the flow's parity check
/// against the numpy forward pass of the exported model. Never timed. Exit 1 when the model is unusable or a write fails.
int RunSineScores(const Args& a, const Scene& sc, const Window& win) {
    auto views = ReadViews(a.Str("poses"), a.Opt("rows"));
    const auto maxViews = static_cast<std::size_t>(a.Num("max-views", 0));
    if (maxViews > 0 && views.size() > maxViews) {
        std::vector<std::pair<std::uint32_t, Cam>> pick;
        for (std::size_t i = 0; i < maxViews; ++i) pick.push_back(views[i * (views.size() - 1) / std::max<std::size_t>(maxViews - 1, 1)]);
        views.swap(pick);
    }
    if (views.empty()) Fail("no views");
    const std::string out = a.Str("out"), path = a.Str("model");
    const ModelGpu mg = LoadSine(sc, path, views[0].second.eye);
    if (!mg.usable) {
        std::printf("SINE_SCORES model=%s ok=0 why=\"%s\"\n", path.c_str(), mg.whyNot.c_str());
        std::printf("{\"mode\": \"sine_scores\", \"ok\": false, \"why\": \"%s\"}\n", mg.whyNot.c_str());
        return 1;
    }
    std::vector<V3> eyes;
    std::string rowsText;
    for (const auto& v : views) {
        eyes.push_back(v.second.eye);
        rowsText += std::to_string(v.first) + "\n";
    }
    std::vector<float> scores;
    std::vector<std::uint8_t> drawn;
    const SineCheck r = CheckSine(sc, mg, eyes, &scores, &drawn);
    WriteBytes(out + "_scores.bin", scores.data(), scores.size() * 4);
    WriteBytes(out + "_drawn.bin", drawn.data(), drawn.size());
    WriteBytes(out + "_views.txt", rowsText.data(), rowsText.size());
    std::printf("SINE_SCORES model=%s views=%zu fallback_views=%zu units=%llu max_abs_err_gpu_vs_cpu=%.3g differing_units=%llu "
                "boundary_units=%llu teeth=%d ok=%d\n",
                path.c_str(), r.views, r.fallbackViews, static_cast<unsigned long long>(r.units), static_cast<double>(r.maxAbsErr),
                static_cast<unsigned long long>(r.differingUnits), static_cast<unsigned long long>(r.boundaryUnits),
                r.teeth ? 1 : 0, r.Ok() ? 1 : 0);
    std::printf("{\"mode\": \"sine_scores\", \"ok\": %s, \"renderer\": \"%s\", \"views\": %zu, \"scored_views\": %zu, "
                "\"fallback_views\": %zu, \"units\": %u, \"hidden\": %d, \"w0\": %.9g, \"tau\": %.9g, \"a\": %.9g, \"b0\": %.9g, "
                "\"rho_min\": %.9g, \"rho_max\": %.9g, \"max_abs_err_gpu_vs_cpu\": %.9g, \"differing_units\": %llu, "
                "\"boundary_units\": %llu, \"tolerance\": %.9g}\n",
                r.Ok() ? "true" : "false", win.renderer.c_str(), eyes.size(), r.views, r.fallbackViews, sc.unitCount,
                mg.sineHidden,
                static_cast<double>(mg.sineW0), static_cast<double>(mg.sineTau), static_cast<double>(mg.sineA),
                static_cast<double>(mg.sineB), static_cast<double>(mg.sineRhoMin), static_cast<double>(mg.sineRhoMax),
                static_cast<double>(r.maxAbsErr), static_cast<unsigned long long>(r.differingUnits),
                static_cast<unsigned long long>(r.boundaryUnits), static_cast<double>(kScoreTolerance));
    return r.Ok() ? 0 : 1;
}

// ---- pictures -------------------------------------------------------------------------------------------

/// Writes the main target as a PNG, halved in size (a 2 x 2 box filter), top row first.
void SavePicture(const Scene& sc, const std::string& path) {
    std::vector<unsigned char> rgba;
    sc.ReadColour(rgba);
    const int w = sc.s.width / 2, h = sc.s.height / 2;
    std::vector<unsigned char> small(static_cast<std::size_t>(w) * static_cast<std::size_t>(h) * 4);
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            for (int ch = 0; ch < 4; ++ch) {
                unsigned sum = 0;
                for (int dy = 0; dy < 2; ++dy)
                    for (int dx = 0; dx < 2; ++dx)
                        sum += rgba[(static_cast<std::size_t>(2 * y + dy) * static_cast<std::size_t>(sc.s.width) + static_cast<std::size_t>(2 * x + dx)) * 4 + static_cast<std::size_t>(ch)];
                small[(static_cast<std::size_t>(h - 1 - y) * static_cast<std::size_t>(w) + static_cast<std::size_t>(x)) * 4 + static_cast<std::size_t>(ch)] =
                    static_cast<unsigned char>(ch == 3 ? 255u : sum / 4);
            }
        }
    }
    Image img{};
    img.data = small.data();
    img.width = w;
    img.height = h;
    img.mipmaps = 1;
    img.format = PIXELFORMAT_UNCOMPRESSED_R8G8B8A8;
    if (!ExportImage(img, path.c_str())) Fail("cannot write picture " + path);
}

/// Pixels of the arm's picture that differ from the whole mesh's: where the depth is not the same.
void ComparePixels(const std::vector<float>& whole, const std::vector<float>& arm, std::uint64_t& covered, std::uint64_t& wrong) {
    for (std::size_t i = 0; i < whole.size(); ++i) {
        if (whole[i] < 1.0f) {
            ++covered;
            if (arm[i] != whole[i]) ++wrong;
        }
    }
}

// ---- the arms of a run ----------------------------------------------------------------------------------

struct ArmSet {
    std::vector<Arm> arms;
    std::vector<ModelGpu> models;
    std::vector<MaskGpu> masks;
    std::vector<TableGpu> tables;
};

void BuildArms(const Scene& sc, const std::vector<std::string>& specs, V3 probeEye, ArmSet& set) {
    if (specs.empty()) Fail("no --arm given");
    std::map<std::string, int> modelIndex, maskIndex, tableIndex;
    std::set<std::string> names;
    for (const std::string& spec : specs) {
        Arm arm = ParseArm(spec);
        if (!names.insert(arm.name).second) Fail("two arms are named " + arm.name);
        if (arm.kind == Kind::Field) {
            if (modelIndex.count(arm.file) == 0) {
                modelIndex[arm.file] = static_cast<int>(set.models.size());
                set.models.push_back(LoadModel(sc, arm.file, probeEye));
                const ModelGpu& mg = set.models.back();
                if (!mg.usable) std::fprintf(stderr, "%s model %s is not usable (%s): its arms draw the whole mesh\n", kTag, arm.file.c_str(), mg.whyNot.c_str());
            }
            arm.model = modelIndex[arm.file];
        } else if (arm.kind == Kind::Sine) {
            if (modelIndex.count(arm.file) == 0) {
                modelIndex[arm.file] = static_cast<int>(set.models.size());
                set.models.push_back(LoadSine(sc, arm.file, probeEye));
                const ModelGpu& mg = set.models.back();
                if (!mg.usable) std::fprintf(stderr, "%s sine model %s is not usable (%s): its arms draw the whole mesh\n", kTag, arm.file.c_str(), mg.whyNot.c_str());
            }
            arm.model = modelIndex[arm.file];
        } else if (arm.kind == Kind::Mask) {
            if (maskIndex.count(arm.file) == 0) {
                maskIndex[arm.file] = static_cast<int>(set.masks.size());
                MaskGpu mk;
                if (!HasFile(arm.file)) {
                    mk.whyNot = "no mask file";
                } else {
                    mk.m = x179::ParseMask(ReadBytes(arm.file), arm.file);
                    if (mk.m.U != sc.unitCount) {
                        mk.whyNot = "made for other units";
                    } else {
                        mk.bitsBuf = MakeBuffer(kStorageBuffer, mk.m.bits.size() * 4, mk.m.bits.data(), kStaticDraw);
                        mk.usable = true;
                    }
                }
                if (!mk.usable) std::fprintf(stderr, "%s mask %s is not usable (%s): its arm draws the whole mesh\n", kTag, arm.file.c_str(), mk.whyNot.c_str());
                set.masks.push_back(std::move(mk));
            }
            arm.mask = maskIndex[arm.file];
        } else if (arm.kind == Kind::Table) {
            if (tableIndex.count(arm.file) == 0) {
                tableIndex[arm.file] = static_cast<int>(set.tables.size());
                TableGpu tg;
                tg.t = x179::ParseStoredTable(ReadBytes(arm.file), arm.file);
                BuildTableRows(sc, tg);
                set.tables.push_back(std::move(tg));
            }
            arm.table = tableIndex[arm.file];
        }
        set.arms.push_back(std::move(arm));
    }
}

std::string ArmMeta(const ArmSet& set, const Arm& arm) {
    std::ostringstream o;
    o << "# arm " << arm.name << " kind=" << arm.kindText;
    if (arm.kind == Kind::Field) {
        const ModelGpu& mg = set.models[static_cast<std::size_t>(arm.model)];
        o << " usable=" << (mg.usable ? 1 : 0) << " model_kind=" << mg.m.kind << " D=" << mg.m.D << " K=" << mg.m.K
          << " tau=" << mg.m.tau << " load_check_err=" << mg.loadCheckErr;
        if (!mg.usable) o << " why=\"" << mg.whyNot << "\"";
    } else if (arm.kind == Kind::Sine) {
        const ModelGpu& mg = set.models[static_cast<std::size_t>(arm.model)];
        o << " usable=" << (mg.usable ? 1 : 0) << " hidden=" << mg.sineHidden << " w0=" << mg.sineW0 << " tau=" << mg.sineTau << " a=" << mg.sineA
          << " b0=" << mg.sineB << " rho_min=" << mg.sineRhoMin << " rho_max=" << mg.sineRhoMax
          << " load_check_err=" << mg.loadCheckErr;
        if (!mg.usable) o << " why=\"" << mg.whyNot << "\"";
    } else if (arm.kind == Kind::Mask) {
        const MaskGpu& mk = set.masks[static_cast<std::size_t>(arm.mask)];
        o << " usable=" << (mk.usable ? 1 : 0) << " K=" << mk.m.K;
    } else if (arm.kind == Kind::Table) {
        const TableGpu& tg = set.tables[static_cast<std::size_t>(arm.table)];
        o << " usable=1 keys=" << tg.t.keys << " groups=" << tg.t.groups;
    } else {
        o << " usable=1";
    }
    o << "\n";
    return o.str();
}

// ---- info and labels ------------------------------------------------------------------------------------

int RunInfo(const Scene& sc, const Window& win) {
    std::printf("{\"mode\": \"info\", \"renderer\": \"%s\", \"gl_version\": \"%s\", \"triangles\": %u, \"units\": %u, "
                "\"groups\": %zu, \"centre\": [%.9g, %.9g, %.9g], \"radius\": %.9g, \"rig\": [%.9g, %.9g, %.9g], \"unit\": %.9g}\n",
                win.renderer.c_str(), win.version.c_str(), sc.triCount, sc.unitCount, sc.mesh.groupFirst.size(),
                static_cast<double>(sc.mesh.centre.x), static_cast<double>(sc.mesh.centre.y), static_cast<double>(sc.mesh.centre.z),
                static_cast<double>(sc.mesh.radius), static_cast<double>(sc.s.rig.x), static_cast<double>(sc.s.rig.y),
                static_cast<double>(sc.s.rig.z), static_cast<double>(sc.s.unit));
    return 0;
}

/// Exact labels: per view the pixels of every unit (the unit-id picture of the whole mesh, counted on the GPU) and
/// whether a triangle of the unit faces the camera (CPU, the same rule as the engine's labels tool).
int RunLabels(const Args& a, const Scene& sc, const Window& win) {
    const auto views = ReadViews(a.Str("poses"), a.Opt("rows"));
    const std::string out = a.Str("out");
    const std::uint32_t U = sc.unitCount;
    const std::size_t V = views.size();
    std::vector<std::uint32_t> pixels(V * U);
    std::vector<std::uint8_t> flags(V * U, 0);
    const auto t0 = std::chrono::steady_clock::now();
    // Per triangle in unit order: a vertex and the (unnormalised) normal.
    const std::size_t T = sc.triCount;
    std::vector<float> triP(3 * T), triN(3 * T);
    for (std::size_t t = 0; t < T; ++t) {
        const float* p0 = sc.mesh.positions.data() + 3 * std::size_t{ sc.mesh.idxUnits[3 * t] };
        const float* p1 = sc.mesh.positions.data() + 3 * std::size_t{ sc.mesh.idxUnits[3 * t + 1] };
        const float* p2 = sc.mesh.positions.data() + 3 * std::size_t{ sc.mesh.idxUnits[3 * t + 2] };
        const V3 v0{ p0[0], p0[1], p0[2] }, v1{ p1[0], p1[1], p1[2] }, v2{ p2[0], p2[1], p2[2] };
        const V3 n = Cross(v1 - v0, v2 - v0);
        triP[3 * t] = v0.x; triP[3 * t + 1] = v0.y; triP[3 * t + 2] = v0.z;
        triN[3 * t] = n.x; triN[3 * t + 1] = n.y; triN[3 * t + 2] = n.z;
    }
    std::uint64_t covered = 0;
    for (std::size_t v = 0; v < V; ++v) {
        const CamState c = sc.MakeCam(views[v].second);
        sc.ExactCounts(c, pixels.data() + v * U);
        const V3 e = c.cam.eye;
        std::uint8_t* f = flags.data() + v * U;
        for (std::size_t t = 0; t < T; ++t) {
            const float d = triN[3 * t] * (e.x - triP[3 * t]) + triN[3 * t + 1] * (e.y - triP[3 * t + 1]) +
                            triN[3 * t + 2] * (e.z - triP[3 * t + 2]);
            if (d > 0.0f) f[sc.mesh.unitOfTri[t]] = 1;
        }
        for (std::uint32_t i = 0; i < U; ++i) covered += pixels[v * U + i];
    }
    gl.Finish();
    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    WriteBytes(out + "_pixels.bin", pixels.data(), pixels.size() * 4);
    WriteBytes(out + "_flags.bin", flags.data(), flags.size());
    WriteBytes(out + "_units.bin", sc.mesh.units.data(), sc.mesh.units.size() * sizeof(UnitCpu));
    char meta[1024];
    std::snprintf(meta, sizeof meta,
                  "{\"mode\": \"labels\", \"device\": \"gpu\", \"renderer\": \"%s\", \"views\": %zu, \"units\": %u, "
                  "\"triangles\": %u, \"width\": %d, \"height\": %d, \"mean_covered_pixels\": %.3f, \"centre\": [%.9g, %.9g, %.9g], "
                  "\"radius\": %.9g, \"rig\": [%.9g, %.9g, %.9g], \"unit\": %.9g, \"seconds\": %.3f}\n",
                  win.renderer.c_str(), V, U, sc.triCount, sc.s.width, sc.s.height,
                  static_cast<double>(covered) / static_cast<double>(std::max<std::size_t>(V, 1)),
                  static_cast<double>(sc.mesh.centre.x), static_cast<double>(sc.mesh.centre.y), static_cast<double>(sc.mesh.centre.z),
                  static_cast<double>(sc.mesh.radius), static_cast<double>(sc.s.rig.x), static_cast<double>(sc.s.rig.y),
                  static_cast<double>(sc.s.rig.z), static_cast<double>(sc.s.unit), seconds);
    const std::string text = meta;
    WriteBytes(out + "_meta.json", text.data(), text.size());
    std::fputs(meta, stdout);
    return 0;
}

// ---- check and shots ------------------------------------------------------------------------------------

int RunCheck(const Args& a, const Scene& sc) {
    auto views = ReadViews(a.Str("poses"), a.Opt("rows"));
    const auto maxViews = static_cast<std::size_t>(a.Num("max-views", 16));
    if (views.size() > maxViews && maxViews > 0) {
        std::vector<std::pair<std::uint32_t, Cam>> pick;
        for (std::size_t i = 0; i < maxViews; ++i) pick.push_back(views[i * (views.size() - 1) / std::max<std::size_t>(maxViews - 1, 1)]);
        views.swap(pick);
    }
    ModelGpu mg;
    mg.path = a.Str("model");
    mg.m = x179::ParseField(ReadBytes(mg.path), mg.path);
    UploadModel(sc, mg);
    if (!mg.usable) {
        std::printf("FIELD_CHECK model=%s ok=0 why=\"%s\"\n", mg.path.c_str(), mg.whyNot.c_str());
        return 1;
    }
    std::vector<V3> eyes;
    for (const auto& v : views) eyes.push_back(v.second.eye);
    const CheckResult r = CheckModel(sc, mg, eyes);
    PrintCheck(mg.path.c_str(), mg, r);
    return r.Ok() ? 0 : 1;
}

/// Pictures of every arm at three fixed views (first, middle and last of the list), lit, never timed. Each line says
/// how many pixels of the arm's picture differ from the whole mesh's.
int RunShots(const Args& a, Scene& sc) {
    const auto views = ReadViews(a.Str("poses"), a.Opt("rows"));
    const std::string out = a.Str("out");
    ArmSet set;
    BuildArms(sc, a.armSpecs, views[0].second.eye, set);
    Runner run{ sc, set.models, set.masks, set.tables, {}, {}, {} };
    for (Arm& arm : set.arms) run.Setup(arm);
    const std::size_t picks[3] = { 0, views.size() / 2, views.size() - 1 };
    std::vector<float> wholeDepth, armDepth;
    std::vector<std::uint32_t> scratch;
    for (int p = 0; p < 3; ++p) {
        const CamState c = sc.MakeCam(views[picks[p]].second);
        sc.shade = true;  // the reference with the same program as the arms: the same vertex maths, the same depth
        sc.DrawWhole(c, sc.vaoUnits);
        sc.ReadDepth(wholeDepth);
        for (Arm& arm : set.arms) {
            Decision d;
            run.Prepare(arm, d);
            Runner::Init(arm);
            sc.shade = true;
            run.Frame(arm, c, d);
            sc.ReadDepth(armDepth);
            std::uint64_t covered = 0, wrong = 0;
            ComparePixels(wholeDepth, armDepth, covered, wrong);
            const std::string file = out + "_" + arm.name + "_v" + std::to_string(p) + ".png";
            SavePicture(sc, file);
            std::printf("SHOT arm=%s view=%u pick=%d covered_px=%llu differing_px=%llu triangles=%llu fallback=%d file=%s\n",
                        arm.name.c_str(), views[picks[p]].first, p, static_cast<unsigned long long>(covered),
                        static_cast<unsigned long long>(wrong),
                        static_cast<unsigned long long>(run.TrianglesDrawn(arm, d, scratch)), d.fallback ? 1 : 0, file.c_str());
        }
    }
    sc.shade = false;
    return 0;
}

// ---- time -----------------------------------------------------------------------------------------------

/// Repeats of a pass's decisions that are timed. Each repeat starts from the same saved host state.
constexpr int kDecideReps = 16;

struct PassHost {
    double decideNs = 0.0, submitNs = 0.0;
};

/// Times one pass of an arm over a path inside one GPU timer query (idea 149's TimedPass). The host decisions are
/// made first and timed on their own; then the real decisions are made, untimed, and only the GL submits (uploads,
/// dispatches, draws) run inside the query.
PassHost TimedPass(Runner& run, Arm& arm, const std::vector<CamState>& path, GLuint query, std::vector<Decision>& dec) {
    const std::size_t n = path.size();
    const auto decideAll = [&]() {
        for (std::size_t i = 0; i < n; ++i) run.Decide(arm, path[i], dec[i]);
    };
    const Runner::Saved saved = Runner::Save(arm);
    PassHost host;
    double decideSum = 0.0;
    for (int rep = 0; rep < kDecideReps; ++rep) {
        Runner::Restore(arm, saved);
        const auto t0 = std::chrono::steady_clock::now();
        decideAll();
        decideSum += std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now() - t0).count();
    }
    host.decideNs = decideSum / kDecideReps;
    Runner::Restore(arm, saved);
    decideAll();  // untimed: the real decisions
    const auto t0 = std::chrono::steady_clock::now();
    gl.BeginQuery(kTimeElapsed, query);
    for (std::size_t i = 0; i < n; ++i) run.Submit(arm, path[i], dec[i]);
    gl.EndQuery(kTimeElapsed);
    host.submitNs = std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now() - t0).count();
    return host;
}

/// The arm order of one timing round: shuffled, the A/A pair (whole, whole_b) kept adjacent in a random order.
std::vector<std::size_t> RoundOrder(const std::vector<Arm>& arms, std::mt19937& rng) {
    const std::size_t none = arms.size();
    std::size_t a0 = none, a1 = none;
    for (std::size_t i = 0; i < arms.size(); ++i) {
        if (arms[i].name == "whole") a0 = i;
        if (arms[i].name == "whole_b") a1 = i;
    }
    std::vector<std::size_t> order;
    for (std::size_t i = 0; i < arms.size(); ++i)
        if (i != a0 && i != a1) order.push_back(i);
    std::shuffle(order.begin(), order.end(), rng);
    if (a0 == none || a1 == none) {
        if (a0 != none) order.push_back(a0);
        if (a1 != none) order.push_back(a1);
        std::shuffle(order.begin(), order.end(), rng);
        return order;
    }
    const std::size_t at = std::uniform_int_distribution<std::size_t>(0, order.size())(rng);
    const bool flip = std::uniform_int_distribution<int>(0, 1)(rng) == 1;
    order.insert(order.begin() + static_cast<std::ptrdiff_t>(at), { flip ? a1 : a0, flip ? a0 : a1 });
    return order;
}

double ClockTickNs() {
    double tick = 1.0e18;
    auto prev = std::chrono::steady_clock::now();
    for (int got = 0; got < 200;) {
        const auto t = std::chrono::steady_clock::now();
        if (t == prev) continue;
        tick = std::min(tick, std::chrono::duration<double, std::nano>(t - prev).count());
        prev = t;
        ++got;
    }
    return tick;
}

int RunTime(const Args& a, Scene& sc, const Window& win) {
    const auto tStart = std::chrono::steady_clock::now();
    const auto views = ReadViews(a.Str("poses"), a.Opt("rows"));
    const std::string out = a.Str("out");
    const int frames = static_cast<int>(a.Need("frames"));
    const float amp = static_cast<float>(a.Need("path-amp"));
    const int warmup = static_cast<int>(a.Need("warmup")), repeats = static_cast<int>(a.Need("repeats"));
    const auto orderSeed = static_cast<std::uint32_t>(a.Need("order-seed"));
    const int stride = static_cast<int>(a.Num("stats-stride", 16));
    if (frames < 1 || repeats < 1 || warmup < 0) Fail("bad --frames, --repeats or --warmup");

    const int power = nosp::tools::AcLineStatus();
    if (power != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s not on AC power; plug in or pass --allow-battery\n", kTag);
        return 3;
    }

    ArmSet set;
    BuildArms(sc, a.armSpecs, views[0].second.eye, set);
    Runner run{ sc, set.models, set.masks, set.tables, {}, {}, {} };
    std::vector<Arm>& arms = set.arms;
    const std::size_t A = arms.size();
    for (Arm& arm : arms) run.Setup(arm);
    std::vector<GLuint> queries(A);
    gl.GenQueries(static_cast<GLsizei>(queries.size()), queries.data());
    std::vector<std::vector<Decision>> dec(A, std::vector<Decision>(static_cast<std::size_t>(frames)));
    for (std::size_t i = 0; i < A; ++i)
        for (Decision& d : dec[i]) run.Prepare(arms[i], d);

    // Start-up: every program and buffer is used once outside the timed passes.
    const std::vector<CamState> first = MakePath(sc, views[0].second, frames, amp);
    for (std::size_t i = 0; i < A; ++i) {
        Runner::Init(arms[i]);
        for (int k = 0; k < std::min(frames, 4); ++k) run.Frame(arms[i], first[static_cast<std::size_t>(k)], dec[i][static_cast<std::size_t>(k)]);
    }
    gl.Finish();

    std::ostringstream samples, stats;
    samples << "# tool=nosp_x218_sine_field\n# renderer=" << win.renderer << "\n# gl_version=" << win.version << "\n# power="
            << (power == 1 ? "ac" : "battery") << "\n# score_device=gpu_compute_shader\n# table_precision=fp16\n# units="
            << sc.unitCount << "\n# triangles=" << sc.triCount << "\n# width=" << sc.s.width << "\n# height=" << sc.s.height
            << "\n# frames=" << frames << "\n# path_amp_deg=" << amp << "\n# warmup=" << warmup << "\n# repeats=" << repeats
            << "\n# order_seed=" << orderSeed << "\n# zone_deg=" << sc.s.zone.zoneDeg << "\n# shells_per_octave="
            << sc.s.zone.shellsPerOctave << "\n# host_decide_reps=" << kDecideReps << "\n# clock_tick_ns=" << ClockTickNs()
            << "\n# avx2=" << (run.avx2 ? 1 : 0) << "\n# score_pass=" << (sc.s.scorePass == 1 && sc.vertexPassOk ? "vertex" : "compute")
            << "\n# vertex_pass_available=" << (sc.vertexPassOk ? 1 : 0)
            << "\n# theta_path=uniform_array_when_D_fits_else_buffer\n# views=" << views.size() << "\n";
    for (const Arm& arm : arms) samples << ArmMeta(set, arm);
    samples << "view,arm,round,position,gpu_ns,submit_ns,decide_ns,frame_ns\n";
    stats << "view,arm,frames,rescorings,fallback_frames,sampled_frames,triangles_drawn,covered_px,wrong_px\n";

    const auto tRounds = std::chrono::steady_clock::now();
    double statsMs = 0.0;
    std::vector<float> wholeDepth, armDepth;
    std::vector<std::uint32_t> scratch;
    for (std::size_t v = 0; v < views.size(); ++v) {
        const std::vector<CamState> path = MakePath(sc, views[v].second, frames, amp);
        std::mt19937 rng(orderSeed + 7919u * static_cast<std::uint32_t>(v));
        std::vector<std::size_t> position(A);
        std::vector<PassHost> host(A);
        for (int round = 0; round < warmup + repeats; ++round) {
            const std::vector<std::size_t> order = RoundOrder(arms, rng);
            for (std::size_t p = 0; p < A; ++p) position[order[p]] = p;
            for (const std::size_t i : order) {
                Runner::Init(arms[i]);
                gl.Finish();
                host[i] = TimedPass(run, arms[i], path, queries[i], dec[i]);
            }
            for (std::size_t i = 0; i < A; ++i) {
                std::uint64_t ns = 0;
                gl.GetQueryObjectui64v(queries[i], kQueryResult, &ns);
                if (round < warmup) continue;
                const double n = static_cast<double>(frames);
                const double gpuNs = static_cast<double>(ns) / n, submitNs = host[i].submitNs / n, decideNs = host[i].decideNs / n;
                samples << views[v].first << ',' << arms[i].name << ',' << (round - warmup) << ',' << position[i] << ','
                        << gpuNs << ',' << submitNs << ',' << decideNs << ',' << (std::max(gpuNs, submitNs) + decideNs) << '\n';
            }
        }

        // The stats pass, untimed: what each arm draws along the path, and its wrongly hidden pixels at sampled frames.
        const auto ts = std::chrono::steady_clock::now();
        std::vector<int> picked;
        if (stride > 0)
            for (int k = 0; k < frames; k += stride) picked.push_back(k);
        std::vector<std::vector<float>> wholeAt(picked.size());
        for (std::size_t j = 0; j < picked.size(); ++j) {
            sc.DrawWhole(path[static_cast<std::size_t>(picked[j])], sc.vaoUnits);
            sc.ReadDepth(wholeAt[j]);
        }
        for (std::size_t i = 0; i < A; ++i) {
            Arm& arm = arms[i];
            Runner::Init(arm);
            std::uint64_t tris = 0, covered = 0, wrong = 0, sampled = 0;
            for (int k = 0; k < frames; ++k) {
                Decision& d = dec[i][static_cast<std::size_t>(k)];
                run.Frame(arm, path[static_cast<std::size_t>(k)], d);
                if (stride <= 0 || k % stride != 0) continue;
                ++sampled;
                tris += run.TrianglesDrawn(arm, d, scratch);
                sc.ReadDepth(armDepth);
                ComparePixels(wholeAt[static_cast<std::size_t>(k / stride)], armDepth, covered, wrong);
            }
            stats << views[v].first << ',' << arm.name << ',' << arm.z.frames << ',' << arm.z.rescorings << ',' << arm.z.fallbacks
                  << ',' << sampled << ',' << tris << ',' << covered << ',' << wrong << '\n';
        }
        statsMs += std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - ts).count();
        std::fprintf(stderr, "%s view %zu/%zu done\n", kTag, v + 1, views.size());
    }
    const auto tEnd = std::chrono::steady_clock::now();
    const std::string sampleText = samples.str(), statsText = stats.str();
    WriteBytes(out + "_samples.csv", sampleText.data(), sampleText.size());
    WriteBytes(out + "_stats.csv", statsText.data(), statsText.size());
    std::printf("TIME_MS setup=%.1f rounds=%.1f stats=%.1f\n",
                std::chrono::duration<double, std::milli>(tRounds - tStart).count(),
                std::chrono::duration<double, std::milli>(tEnd - tRounds).count() - statsMs, statsMs);
    return 0;
}

// ---- profile: where the time of a rescoring goes --------------------------------------------------------

double MedianOf(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    return n % 2 == 1 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

/// Stage costs of the field's frame, by difference. OpenGL allows one elapsed-time query at a time, so a stage cannot
/// be timed inside a frame; instead every variant below is a whole pass over the same path that adds ONE piece to the
/// same draw, with a rescoring on EVERY frame (so a rescoring's cost is read per frame, undiluted by the zone cache).
/// The cost of a piece = its variant minus the variant without it. Three clocks per pass: the GPU's elapsed-time query,
/// the host's time inside the GL calls (submit), and the wall time to glFinish (the driver's own thread included).
/// A measurement aid: never a result, never the gate.
int RunProfile(const Args& a, Scene& sc, const Window& win) {
    auto views = ReadViews(a.Str("poses"), a.Opt("rows"));
    const auto maxViews = static_cast<std::size_t>(a.Num("max-views", 4));
    if (views.size() > maxViews && maxViews > 0) {
        std::vector<std::pair<std::uint32_t, Cam>> pick;
        for (std::size_t i = 0; i < maxViews; ++i) pick.push_back(views[i * (views.size() - 1) / std::max<std::size_t>(maxViews - 1, 1)]);
        views.swap(pick);
    }
    const int frames = static_cast<int>(a.Num("frames", 64));
    const float amp = static_cast<float>(a.Num("path-amp", 4.0));
    const int warmup = static_cast<int>(a.Num("warmup", 3)), repeats = static_cast<int>(a.Num("repeats", 15));
    if (frames < 1 || repeats < 1 || warmup < 0) Fail("bad --frames, --repeats or --warmup");
    ModelGpu mg = LoadModel(sc, a.Str("model"), views[0].second.eye);
    if (!mg.usable) Fail("the model is not usable: " + mg.whyNot);
    const x179::FieldModel& m = mg.m;
    if (m.kind == x179::kKindHyper) Fail("--mode profile needs an atlas or a one_set model");
    const std::uint32_t U = sc.unitCount;
    const bool uni = m.D % 4 == 0 && m.D <= 256;
    const GLsizei thVec4 = static_cast<GLsizei>(1 + m.D / 2);

    const GLuint thetaBuf = MakeBuffer(kStorageBuffer, m.ThetaSize() * 4, nullptr);
    const GLuint cmdA = MakeBuffer(kStorageBuffer, std::size_t{ U } * 20, nullptr);
    const GLuint cmdB = MakeBuffer(kStorageBuffer, std::size_t{ U } * 20, nullptr);
    std::vector<std::uint32_t> all(5 * std::size_t{ U });
    for (std::uint32_t i = 0; i < U; ++i) {
        std::uint32_t* o = all.data() + 5 * std::size_t{ i };
        o[0] = 3 * sc.mesh.units[i].triCount; o[1] = 1u; o[2] = 3 * sc.mesh.units[i].firstTri; o[3] = 0u; o[4] = 0u;
    }
    const std::uint32_t one[5] = { 3 * sc.triCount, 1u, 0u, 0u, 0u };
    const GLuint cmdOne = MakeBuffer(kIndirectBuffer, sizeof one, one, kStaticDraw);

    std::vector<std::vector<float>> theta(static_cast<std::size_t>(frames), std::vector<float>(m.ThetaSize()));
    std::vector<float> w(m.SetSize());
    const float centre[3] = { sc.s.rig.x, sc.s.rig.y, sc.s.rig.z };

    const auto upload = [&](std::size_t k) {
        gl.BindBuffer(kStorageBuffer, thetaBuf);
        gl.BufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(theta[k].size() * 4), theta[k].data());
    };
    const auto bind = [&](const ScoreProg& p, GLuint cmd, std::size_t k) {
        gl.BindBufferBase(kStorageBuffer, 0, sc.unitsBuf);
        gl.BindBufferBase(kStorageBuffer, 1, cmd);
        gl.BindBufferBase(kStorageBuffer, 2, mg.tableBuf);
        if (!p.thetaUniform) gl.BindBufferBase(kStorageBuffer, 3, thetaBuf);
        gl.UseProgram(p.id);
        gl.Uniform1ui(p.featureCount, m.D);
        gl.Uniform1f(p.tau, m.tau);
        if (p.thetaUniform) gl.Uniform4fv(p.th, thVec4, theta[k].data());
    };
    const auto pass = [&](const ScoreProg& p) {
        if (p.vertex) {
            gl.Enable(x179::kRasterizerDiscard);
            gl.BindVertexArray(sc.emptyVao);
            gl.DrawArrays(x179::kPoints, 0, static_cast<GLsizei>(U));
            gl.Disable(x179::kRasterizerDiscard);
        } else {
            gl.DispatchCompute((U + 63) / 64, 1, 1);
        }
    };
    const GLbitfield both = kStorageBarrier | kCommandBarrier;
    const auto draw = [&](const CamState& c, GLuint cmd) { sc.DrawCommands(c, sc.vaoUnits, cmd, 0, U); };

    struct Variant {
        std::string name, what;
        std::function<void(std::size_t, const CamState&)> fn;
    };
    std::vector<Variant> vs;
    // The draw alone, and the fairness of the submission path.
    vs.push_back({ "whole", "the whole mesh, one glDrawElements (the gate's baseline)",
                   [&](std::size_t, const CamState& c) { sc.DrawWhole(c, sc.vaoUnits); } });
    vs.push_back({ "whole_mdi_one", "the whole mesh, one indirect command",
                   [&](std::size_t, const CamState& c) { sc.DrawCommands(c, sc.vaoUnits, cmdOne, 0, 1); } });
    vs.push_back({ "whole_mdi_units", "the whole mesh, one indirect command per unit (the field's submission path, nothing skipped)",
                   [&](std::size_t, const CamState& c) { draw(c, sc.cmdAllBuf); } });
    vs.push_back({ "draw_only", "the field's command list, drawn again (a zone-cache hit)",
                   [&](std::size_t, const CamState& c) { draw(c, cmdA); } });
    // The coefficient upload.
    vs.push_back({ "upload_buffer", "draw_only + the 2 KB coefficient upload into a buffer (glBufferSubData)",
                   [&](std::size_t k, const CamState& c) { upload(k); draw(c, cmdA); } });
    if (uni) vs.push_back({ "upload_uniform", "draw_only + the coefficients as a uniform array (glUniform4fv)",
                            [&](std::size_t k, const CamState& c) { bind(sc.scoreU, cmdB, k); draw(c, cmdA); } });
    // The scoring pass alone (it writes ANOTHER buffer, so the draw does not wait for it), with D and with 2 features
    // (scores are wrong then; only the time is read: the fixed cost of a pass against its arithmetic).
    vs.push_back({ "compute_side", "draw_only + a compute pass into another buffer, no barrier",
                   [&](std::size_t k, const CamState& c) { bind(sc.score, cmdB, k); pass(sc.score); draw(c, cmdA); } });
    vs.push_back({ "compute_side_d2", "compute_side with 2 features: the fixed cost of a compute pass",
                   [&](std::size_t k, const CamState& c) { bind(sc.score, cmdB, k); gl.Uniform1ui(sc.score.featureCount, 2u); pass(sc.score); draw(c, cmdA); } });
    vs.push_back({ "compute_side_barrier", "compute_side + glMemoryBarrier: the barrier after a compute pass",
                   [&](std::size_t k, const CamState& c) { bind(sc.score, cmdB, k); pass(sc.score); gl.MemoryBarrier(both); draw(c, cmdA); } });
    if (uni) vs.push_back({ "uniform_compute_side", "uniform coefficients, four features per load + compute pass into another buffer, no barrier",
                            [&](std::size_t k, const CamState& c) { bind(sc.scoreU, cmdB, k); pass(sc.scoreU); draw(c, cmdA); } });
    if (sc.vertexPassOk) {
        vs.push_back({ "vertex_side", "draw_only + a vertex-stage pass into another buffer, no barrier",
                       [&](std::size_t k, const CamState& c) { bind(sc.scoreVs, cmdB, k); pass(sc.scoreVs); draw(c, cmdA); } });
        vs.push_back({ "vertex_side_d2", "vertex_side with 2 features: the fixed cost of a vertex-stage pass",
                       [&](std::size_t k, const CamState& c) { bind(sc.scoreVs, cmdB, k); gl.Uniform1ui(sc.scoreVs.featureCount, 2u); pass(sc.scoreVs); draw(c, cmdA); } });
        vs.push_back({ "vertex_side_barrier", "vertex_side + glMemoryBarrier: the barrier after a vertex-stage pass",
                       [&](std::size_t k, const CamState& c) { bind(sc.scoreVs, cmdB, k); pass(sc.scoreVs); gl.MemoryBarrier(both); draw(c, cmdA); } });
        if (uni) vs.push_back({ "uniform_vertex_side", "uniform coefficients, four features per load + vertex-stage pass into another buffer, no barrier",
                                [&](std::size_t k, const CamState& c) { bind(sc.scoreUVs, cmdB, k); pass(sc.scoreUVs); draw(c, cmdA); } });
    }
    // Whole rescorings: the pass writes the list the draw reads.
    vs.push_back({ "old_compute", "the path before 2026-11-25: buffer upload + compute pass + barrier + draw",
                   [&](std::size_t k, const CamState& c) { upload(k); bind(sc.score, cmdA, k); pass(sc.score); gl.MemoryBarrier(both); draw(c, cmdA); } });
    if (sc.vertexPassOk) {
        vs.push_back({ "old_vertex", "the old field_vs: buffer upload + vertex-stage pass + barrier + draw",
                       [&](std::size_t k, const CamState& c) { upload(k); bind(sc.scoreVs, cmdA, k); pass(sc.scoreVs); gl.MemoryBarrier(both); draw(c, cmdA); } });
    }
    if (uni) {
        vs.push_back({ "uniform_compute", "uniform coefficients + compute pass + barrier + draw (field_compute)",
                       [&](std::size_t k, const CamState& c) { bind(sc.scoreU, cmdA, k); pass(sc.scoreU); gl.MemoryBarrier(both); draw(c, cmdA); } });
        if (sc.vertexPassOk) {
            vs.push_back({ "uniform_vertex", "uniform coefficients + vertex-stage pass + barrier + draw (the gated arm's rescoring since 2026-11-25)",
                           [&](std::size_t k, const CamState& c) { bind(sc.scoreUVs, cmdA, k); pass(sc.scoreUVs); gl.MemoryBarrier(both); draw(c, cmdA); } });
        }
    }
    // A command list sent from the host (the GPU side of field_cpu): updated in place, and as a new store.
    const GLuint cmdHost = MakeBuffer(kIndirectBuffer, all.size() * 4, all.data(), x179::kStreamDraw);
    vs.push_back({ "list_subdata", "a host command list sent with glBufferSubData, then drawn (field_cpu before 2026-11-25)",
                   [&](std::size_t, const CamState& c) {
                       gl.BindBuffer(kIndirectBuffer, cmdHost);
                       gl.BufferSubData(kIndirectBuffer, 0, static_cast<GLsizeiptr>(all.size() * 4), all.data());
                       draw(c, cmdHost);
                   } });
    vs.push_back({ "list_new_store", "a host command list sent with glBufferData (a new store each time: no wait for the draws in flight), then drawn",
                   [&](std::size_t, const CamState& c) {
                       gl.BindBuffer(kIndirectBuffer, cmdHost);
                       gl.BufferData(kIndirectBuffer, static_cast<GLsizeiptr>(all.size() * 4), all.data(), x179::kStreamDraw);
                       draw(c, cmdHost);
                   } });

    const std::size_t V = vs.size();
    std::vector<GLuint> queries(V);
    gl.GenQueries(static_cast<GLsizei>(V), queries.data());
    std::vector<std::vector<double>> gpu(V), submit(V), wall(V);
    std::vector<double> hostNs;
    std::uint64_t keptIdx = 0, keptViews = 0;
    std::vector<std::uint32_t> back(5 * std::size_t{ U });
    std::mt19937 rng(20261794u);
    for (std::size_t v = 0; v < views.size(); ++v) {
        const std::vector<CamState> path = MakePath(sc, views[v].second, frames, amp);
        // Host: the blend and the coefficients of every frame (what a rescoring decides), timed apart.
        const auto h0 = std::chrono::steady_clock::now();
        for (int rep = 0; rep < kDecideReps; ++rep) {
            for (std::size_t k = 0; k < path.size(); ++k) {
                const V3 eye = path[k].cam.eye;
                const x179::ViewTerms t = x179::TermsOf(centre, sc.s.unit, eye.x, eye.y, eye.z);
                x179::WeightsFor(m, t, w.data());
                x179::Coefficients(m, w.data(), t, theta[k].data());
            }
        }
        hostNs.push_back(std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now() - h0).count() /
                         (kDecideReps * static_cast<double>(path.size())));
        // Prime: both lists hold the scoring of the path's first camera; every program has run once.
        upload(0);
        for (const GLuint cmd : { cmdA, cmdB }) { bind(sc.score, cmd, 0); pass(sc.score); gl.MemoryBarrier(both); }
        for (const Variant& x : vs) x.fn(0, path[0]);
        bind(sc.score, cmdA, 0); pass(sc.score); gl.MemoryBarrier(both);
        gl.Finish();
        gl.BindBuffer(kStorageBuffer, cmdA);
        gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(back.size() * 4), back.data());
        for (std::uint32_t i = 0; i < U; ++i) keptIdx += back[5 * std::size_t{ i }];
        ++keptViews;
        std::vector<std::size_t> order(V);
        for (std::size_t i = 0; i < V; ++i) order[i] = i;
        std::vector<double> sub(V), wal(V);
        for (int round = 0; round < warmup + repeats; ++round) {
            std::shuffle(order.begin(), order.end(), rng);
            for (const std::size_t i : order) {
                gl.Finish();
                const auto t0 = std::chrono::steady_clock::now();
                gl.BeginQuery(kTimeElapsed, queries[i]);
                for (std::size_t k = 0; k < path.size(); ++k) vs[i].fn(k, path[k]);
                gl.EndQuery(kTimeElapsed);
                const auto t1 = std::chrono::steady_clock::now();
                gl.Finish();
                const auto t2 = std::chrono::steady_clock::now();
                sub[i] = std::chrono::duration<double, std::nano>(t1 - t0).count();
                wal[i] = std::chrono::duration<double, std::nano>(t2 - t0).count();
            }
            for (std::size_t i = 0; i < V; ++i) {
                std::uint64_t ns = 0;
                gl.GetQueryObjectui64v(queries[i], kQueryResult, &ns);
                if (round < warmup) continue;
                const double n = static_cast<double>(path.size());
                gpu[i].push_back(static_cast<double>(ns) / n);
                submit[i].push_back(sub[i] / n);
                wall[i].push_back(wal[i] / n);
            }
        }
        std::fprintf(stderr, "%s profile view %zu/%zu done\n", kTag, v + 1, views.size());
    }
    std::size_t base = 0;
    for (std::size_t i = 0; i < V; ++i)
        if (vs[i].name == "draw_only") base = i;
    const double baseGpu = MedianOf(gpu[base]), baseWall = MedianOf(wall[base]);
    std::printf("PROFILE_META renderer=\"%s\" units=%u triangles=%u D=%u K=%u views=%zu frames=%d repeats=%d width=%d height=%d "
                "kept_triangle_share=%.4f host_blend_coefficients_us=%.3f table_mb=%.2f\n",
                win.renderer.c_str(), U, sc.triCount, m.D, m.K, views.size(), frames, repeats, sc.s.width, sc.s.height,
                static_cast<double>(keptIdx) / 3.0 / static_cast<double>(keptViews) / static_cast<double>(sc.triCount),
                MedianOf(hostNs) / 1000.0, static_cast<double>(U) * m.D * 4.0 / 1048576.0);
    for (std::size_t i = 0; i < V; ++i) {
        const double g = MedianOf(gpu[i]), wl = MedianOf(wall[i]);
        std::printf("PROFILE name=%s gpu_us=%.2f wall_us=%.2f submit_us=%.2f gpu_minus_draw_us=%.2f wall_minus_draw_us=%.2f what=\"%s\"\n",
                    vs[i].name.c_str(), g / 1000.0, wl / 1000.0, MedianOf(submit[i]) / 1000.0, (g - baseGpu) / 1000.0,
                    (wl - baseWall) / 1000.0, vs[i].what.c_str());
    }
    return 0;
}

// ---- self-check (synthetic, no file) --------------------------------------------------------------------

/// A deterministic generator for the synthetic models (never a measurement, never a label).
struct Lcg {
    std::uint32_t s;
    float Next() {  // in [-1, 1)
        s = s * 1664525u + 1013904223u;
        return static_cast<float>(s >> 8) / 8388608.0f - 1.0f;
    }
};

void AddSphere(std::vector<Triangle>& tris, float radius, int slices, int stacks) {
    const float pi = 3.14159265358979f;
    const auto at = [&](int i, int j) {
        const float th = pi * static_cast<float>(j) / static_cast<float>(stacks);
        const float ph = 2.0f * pi * static_cast<float>(i) / static_cast<float>(slices);
        return Vector3{ radius * std::sin(th) * std::cos(ph), radius * std::cos(th), radius * std::sin(th) * std::sin(ph) };
    };
    for (int j = 0; j < stacks; ++j) {
        for (int i = 0; i < slices; ++i) {
            const Vector3 p00 = at(i, j), p10 = at(i + 1, j), p01 = at(i, j + 1), p11 = at(i + 1, j + 1);
            if (j != 0) tris.push_back({ p00, p10, p11 });           // outward winding (counter-clockwise from outside)
            if (j != stacks - 1) tris.push_back({ p00, p11, p01 });
        }
    }
}

x179::FieldModel SyntheticModel(const Scene& sc, std::uint32_t kind, std::uint32_t D, std::uint32_t K, std::uint32_t seed) {
    Lcg g{ seed };
    x179::FieldModel m;
    m.kind = kind;
    m.D = D;
    m.K = kind == x179::kKindAtlas ? K : (kind == x179::kKindOneSet ? 1u : 0u);
    m.U = sc.unitCount;
    m.layers = kind == x179::kKindHyper ? 3u : 0u;
    m.tau = 0.05f;
    m.sigmaX = 0.5f; m.sigmaOmega = 0.5f; m.sigmaRho = 0.5f; m.rhoWeight = 0.25f;
    m.rhoMin = std::log(2.5f); m.rhoMax = std::log(3.5f);
    m.centre[0] = sc.s.rig.x; m.centre[1] = sc.s.rig.y; m.centre[2] = sc.s.rig.z;
    m.radius = sc.s.unit;
    std::vector<float> centroids(3 * std::size_t{ sc.unitCount });
    for (std::uint32_t i = 0; i < sc.unitCount; ++i) std::memcpy(centroids.data() + 3 * std::size_t{ i }, sc.mesh.units[i].centroid, 12);
    m.unitsCrc = x179::Crc32(centroids.data(), centroids.size() * 4);
    m.G.resize(3 * std::size_t{ D }); m.H.resize(3 * std::size_t{ D }); m.S.resize(D); m.Phi.resize(D);
    for (float& v : m.G) v = 2.0f * g.Next();
    for (float& v : m.H) v = 2.0f * g.Next();
    for (float& v : m.S) v = 2.0f * g.Next();
    for (float& v : m.Phi) v = 3.14159265f * (g.Next() + 1.0f);
    if (kind == x179::kKindHyper) {
        m.sizes[0] = 4; m.sizes[1] = 8; m.sizes[2] = 8; m.sizes[3] = D + 2;
        for (int l = 0; l < 3; ++l) {
            m.netW[l].resize(std::size_t{ m.sizes[l] } * m.sizes[l + 1]);
            m.netB[l].resize(m.sizes[l + 1]);
            for (float& v : m.netW[l]) v = 0.4f * g.Next();
            for (float& v : m.netB[l]) v = 0.2f * g.Next();
        }
    } else {
        m.anchors.resize(3 * std::size_t{ m.K });
        m.weights.resize(std::size_t{ m.K } * m.SetSize());
        for (std::uint32_t k = 0; k < m.K; ++k) {
            const V3 dir = Norm(V3{ g.Next(), g.Next(), g.Next() });
            const V3 eye = sc.s.rig + dir * (3.0f * sc.s.unit);
            m.anchors[3 * k] = eye.x; m.anchors[3 * k + 1] = eye.y; m.anchors[3 * k + 2] = eye.z;
            float* w = m.weights.data() + std::size_t{ k } * m.SetSize();
            w[0] = 1.0f + 0.2f * g.Next();
            w[1] = 0.1f * g.Next();
            for (std::uint32_t j = 0; j < D; ++j) w[2 + j] = 0.3f * g.Next();
        }
        x179::DeriveAnchors(m);
    }
    return m;
}

int RunSelfCheck(const Args& a, const Window& win) {
    int failures = 0;
    const auto report = [&failures](const char* name, bool ok, double value) {
        std::printf("SELFCHECK name=%s ok=%d value=%.6g\n", name, ok ? 1 : 0, value);
        if (!ok) ++failures;
    };
    std::printf("SELFCHECK renderer=\"%s\" gl_version=%s avx2=%d\n", win.renderer.c_str(), win.version.c_str(),
                x179::CpuHasAvx2Fma() ? 1 : 0);

    // 1. Half floats: the round trip of the table's value range.
    float worstHalf = 0.0f;
    for (int i = -2000; i <= 2000; ++i) {
        const float v = static_cast<float>(i) / 2000.0f;
        worstHalf = std::max(worstHalf, std::fabs(x179::HalfToFloat(x179::FloatToHalf(v)) - v));
    }
    report("half_round_trip", worstHalf <= 1.0f / 2048.0f && x179::HalfToFloat(x179::FloatToHalf(1.0f)) == 1.0f &&
                                  x179::HalfToFloat(x179::FloatToHalf(-0.5f)) == -0.5f, worstHalf);

    // 2. crc32 against the known value of "123456789" (zlib: 0xCBF43926).
    report("crc32", x179::Crc32("123456789", 9) == 0xCBF43926u, 0.0);

    // The synthetic scene: a sphere around a smaller one (the inner one is hidden from outside), 16 triangles per unit.
    std::vector<Triangle> tris;
    AddSphere(tris, 1.0f, 32, 16);
    AddSphere(tris, 0.5f, 16, 8);
    Args sa = a;
    sa.kv["cluster"] = "16";
    sa.kv["max-group"] = "16";
    Settings s = ReadSettings(a);
    s.width = 256;
    s.height = 256;
    Scene sc;
    CreateScene(sc, tris, sa, s);
    report("units", sc.unitCount > 16 && sc.triCount == tris.size(), static_cast<double>(sc.unitCount));

    std::vector<V3> eyes;
    {
        Lcg g{ 99u };
        for (int i = 0; i < 24; ++i) eyes.push_back(sc.s.rig + Norm(V3{ g.Next(), g.Next(), g.Next() }) * (3.0f * sc.s.unit));
    }

    // 3. The three model kinds: GPU scores against the CPU reference, drawn sets, the AVX2 scorer, teeth.
    ModelGpu atlas, oneSet, hyper;
    atlas.m = SyntheticModel(sc, x179::kKindAtlas, 32, 12, 7u);
    oneSet.m = SyntheticModel(sc, x179::kKindOneSet, 32, 1, 8u);
    hyper.m = SyntheticModel(sc, x179::kKindHyper, 32, 0, 9u);
    for (ModelGpu* mg : { &atlas, &oneSet, &hyper }) UploadModel(sc, *mg);
    const std::pair<const char*, ModelGpu*> kinds[] = { { "atlas", &atlas }, { "one_set", &oneSet }, { "hyper", &hyper } };
    for (const auto& kv : kinds) {
        if (!kv.second->usable) { report(kv.first, false, 0.0); continue; }
        const CheckResult r = CheckModel(sc, *kv.second, eyes);
        PrintCheck(kv.first, *kv.second, r);
        report((std::string("gpu_vs_cpu_") + kv.first).c_str(), r.Ok() && r.views == eyes.size(), static_cast<double>(r.maxAbsErr));
        // FP16 costs accuracy against the exact evaluation; with 32 features and weights of 0.3 it must stay small.
        report((std::string("half_vs_exact_") + kv.first).c_str(), r.halfVsExact < 0.02f, static_cast<double>(r.halfVsExact));
        report((std::string("avx2_vs_scalar_") + kv.first).c_str(), r.avx2Max < 1.0e-4f, static_cast<double>(r.avx2Max));
    }

    // 4. The blend: at an anchor's own eye the weights are that anchor's; the shares sum to 1.
    {
        const x179::FieldModel& m = atlas.m;
        const x179::ViewTerms t = x179::TermsOf(m.centre, m.radius, m.anchors[3 * 5], m.anchors[3 * 5 + 1], m.anchors[3 * 5 + 2]);
        std::uint32_t idx[x179::kBlendAnchors];
        double lam[x179::kBlendAnchors];
        const int n = x179::NearestAnchors(m.ax, m.ay, m.az, m.arho, m.dist, m.rhoWeight, t, idx, lam);
        std::vector<float> w(m.SetSize());
        x179::WeightsFor(m, t, w.data());
        float worst = 0.0f;
        for (std::size_t i = 0; i < m.SetSize(); ++i) worst = std::max(worst, std::fabs(w[i] - m.weights[5 * m.SetSize() + i]));
        report("blend_at_anchor", n == 3 && idx[0] == 5 && lam[0] > 0.999999 && worst < 1.0e-5f, static_cast<double>(worst));
        report("blend_shares_sum", std::fabs(lam[0] + lam[1] + lam[2] - 1.0) < 1.0e-12, lam[0] + lam[1] + lam[2]);
    }

    constexpr int kArms = 7;
    // 5. Arms on a 64-frame path: the zone cache rescoring less often than every frame and drawing the same list as the
    //    uncached arm on a rescoring frame; the CPU arm drawing the same list; the fallback outside the shells.
    {
        ArmSet set;
        set.models.push_back(std::move(atlas));
        const char* names[kArms] = { "field", "field_nocache", "field_cpu", "field_compute", "field_vs", "field_lru", "field_wide" };
        for (int i = 0; i < kArms; ++i) {
            Arm arm;
            arm.name = names[i];
            arm.kindText = names[i];
            arm.kind = Kind::Field;
            arm.cache = i != 1;
            arm.cpuScore = i == 2;
            arm.pass = i == 3 ? 0 : (i == 4 ? 1 : -1);
            arm.slots = i == 5 ? kMaxSlots : 1;
            arm.zoneScale = i == 6 ? 2.0f : 1.0f;
            arm.model = 0;
            set.arms.push_back(arm);
        }
        Runner run{ sc, set.models, set.masks, set.tables, {}, {}, {} };
        for (Arm& arm : set.arms) run.Setup(arm);
        Cam pose;
        pose.eye = sc.s.rig + Norm(V3{ 0.3f, 0.4f, 0.8f }) * (3.0f * sc.s.unit);
        pose.target = sc.s.rig;
        pose.up = { 0, 1, 0 };
        const std::vector<CamState> path = MakePath(sc, pose, 64, 4.0f);
        std::vector<std::uint32_t> lists[kArms];
        std::uint64_t differing = 0, compared = 0;
        std::vector<float> wholeDepth, armDepth;
        std::uint64_t wrongPx = 0, coveredPx = 0, hiddenUnits = 0;
        Decision d[kArms];
        for (int i = 0; i < kArms; ++i) { run.Prepare(set.arms[static_cast<std::size_t>(i)], d[i]); Runner::Init(set.arms[static_cast<std::size_t>(i)]); }
        for (std::size_t k = 0; k < path.size(); ++k) {
            for (int i = 0; i < kArms; ++i) {
                run.Frame(set.arms[static_cast<std::size_t>(i)], path[k], d[i]);
                lists[i].resize(5 * std::size_t{ sc.unitCount });
                gl.Finish();
                gl.BindBuffer(kStorageBuffer, set.arms[static_cast<std::size_t>(i)].cmdBuf[d[i].slot]);
                gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(lists[i].size() * 4), lists[i].data());
            }
            if (d[0].rescoring) {  // the cached arm rescoring at this very camera: all three lists must agree
                ++compared;
                const float* th = d[0].theta.data();
                x179::ScoreUnitsScalar(set.models[0].decoded.data(), sc.xn.data(), sc.unitCount, set.models[0].m.D, th, run.scores.data());
                for (std::uint32_t u = 0; u < sc.unitCount; ++u) {
                    if (std::fabs(run.scores[u] - set.models[0].m.tau) <= kScoreTolerance) continue;  // a boundary unit
                    const std::uint32_t c0 = lists[0][5 * std::size_t{ u }];
                    for (int i = 1; i < 5; ++i)
                        if (c0 != lists[i][5 * std::size_t{ u }]) ++differing;
                    // The many-slot arm rescoring at this very camera too: the same list. (When it found a kept list
                    // instead, that list is another camera's of the same zone; the wide arm has its own zones.)
                    if (d[5].rescoring && c0 != lists[5][5 * std::size_t{ u }]) ++differing;
                    if (c0 == 0) ++hiddenUnits;
                }
            }
        }
        report("zone_cache_rescorings", set.arms[0].z.rescorings >= 1 && set.arms[0].z.rescorings < 64 && set.arms[1].z.rescorings == 64,
               static_cast<double>(set.arms[0].z.rescorings));
        // The path goes out and comes back: kept lists are found again, so fewer rescorings; a wider zone, fewer too.
        report("lru_cache_fewer_rescorings", set.arms[5].z.rescorings >= 1 && set.arms[5].z.rescorings < set.arms[0].z.rescorings,
               static_cast<double>(set.arms[5].z.rescorings));
        report("wide_zone_fewer_rescorings", set.arms[6].z.rescorings >= 1 && set.arms[6].z.rescorings < set.arms[0].z.rescorings,
               static_cast<double>(set.arms[6].z.rescorings));
        {  // the picture of the field arm against the whole mesh: counted, shown, never judged here
            sc.DrawWhole(path[0], sc.vaoUnits);
            sc.ReadDepth(wholeDepth);
            Decision dd;
            run.Prepare(set.arms[1], dd);
            run.Frame(set.arms[1], path[0], dd);
            sc.ReadDepth(armDepth);
            ComparePixels(wholeDepth, armDepth, coveredPx, wrongPx);
            if (a.Has("shots")) {
                sc.shade = true;
                sc.DrawWhole(path[0], sc.vaoUnits);
                SavePicture(sc, a.Str("shots") + "_whole.png");
                run.Frame(set.arms[1], path[0], dd);
                SavePicture(sc, a.Str("shots") + "_field.png");
                sc.shade = false;
            }
        }
        report("cached_nocache_cpu_compute_vertex_lists_equal", compared >= 1 && differing == 0, static_cast<double>(differing));
        report("vertex_pass_available", sc.vertexPassOk, sc.vertexPassOk ? 1.0 : 0.0);
        {  // the reported arm whole_mdi (one command per unit, nothing skipped) draws the whole mesh, pixel for pixel
            Arm mdi;
            mdi.name = "whole_mdi";
            mdi.kind = Kind::WholeMdi;
            Decision dm;
            std::uint64_t cov = 0, wrong = 0;
            sc.DrawWhole(path[0], sc.vaoUnits);
            sc.ReadDepth(wholeDepth);
            run.Frame(mdi, path[0], dm);
            sc.ReadDepth(armDepth);
            ComparePixels(wholeDepth, armDepth, cov, wrong);
            report("whole_mdi_equals_whole", wrong == 0 && cov > 1000, static_cast<double>(wrong));
        }
        report("field_hides_some_units", hiddenUnits > 0, static_cast<double>(hiddenUnits));
        report("whole_covers_pixels", coveredPx > 1000, static_cast<double>(coveredPx));
        std::printf("SELFCHECK_NOTE field_wrong_px=%llu of covered_px=%llu (a synthetic model with random weights: shown, not judged)\n",
                    static_cast<unsigned long long>(wrongPx), static_cast<unsigned long long>(coveredPx));

        // The fallback: a camera outside the trained shells draws the whole mesh, pixel for pixel.
        Cam farPose = pose;
        farPose.eye = sc.s.rig + Norm(V3{ 0.3f, 0.4f, 0.8f }) * (40.0f * sc.s.unit);
        const CamState fc = sc.MakeCam(farPose);
        Runner::Init(set.arms[0]);
        sc.DrawWhole(fc, sc.vaoUnits);
        sc.ReadDepth(wholeDepth);
        run.Frame(set.arms[0], fc, d[0]);
        sc.ReadDepth(armDepth);
        std::uint64_t cov = 0, wrong = 0;
        ComparePixels(wholeDepth, armDepth, cov, wrong);
        report("fallback_outside_shells", d[0].fallback && set.arms[0].z.fallbacks == 1 && wrong == 0 && cov > 0, static_cast<double>(wrong));

        // The fallback of a missing or foreign model: the arm draws the whole mesh.
        ModelGpu missing = LoadModel(sc, "this_model_file_does_not_exist.x179f", pose.eye);
        set.models.push_back(std::move(missing));
        Arm lost;
        lost.name = "lost";
        lost.kind = Kind::Field;
        lost.model = 1;
        run.Setup(lost);
        Decision dl;
        run.Prepare(lost, dl);
        const CamState nc = path[0];
        sc.DrawWhole(nc, sc.vaoUnits);
        sc.ReadDepth(wholeDepth);
        run.Frame(lost, nc, dl);
        sc.ReadDepth(armDepth);
        cov = wrong = 0;
        ComparePixels(wholeDepth, armDepth, cov, wrong);
        report("fallback_no_model", dl.fallback && wrong == 0 && cov > 0, static_cast<double>(wrong));
    }

    // 6. The stored mask: the commands of the pass equal the bits of the nearest row.
    {
        MaskGpu mk;
        Lcg g{ 5u };
        mk.m.K = 6;
        mk.m.U = sc.unitCount;
        mk.m.words = (sc.unitCount + 31) / 32;
        mk.m.centre[0] = sc.s.rig.x; mk.m.centre[1] = sc.s.rig.y; mk.m.centre[2] = sc.s.rig.z;
        mk.m.radius = sc.s.unit;
        mk.m.rhoWeight = 0.25f;
        mk.m.anchors.resize(18);
        for (std::uint32_t k = 0; k < 6; ++k) {
            const V3 eye = sc.s.rig + Norm(V3{ g.Next(), g.Next(), g.Next() }) * (3.0f * sc.s.unit);
            mk.m.anchors[3 * k] = eye.x; mk.m.anchors[3 * k + 1] = eye.y; mk.m.anchors[3 * k + 2] = eye.z;
        }
        mk.m.bits.resize(std::size_t{ 6 } * mk.m.words);
        for (std::uint32_t& wbits : mk.m.bits) wbits = g.s = g.s * 1664525u + 1013904223u;
        x179::DeriveMaskAnchors(mk.m);
        mk.bitsBuf = MakeBuffer(kStorageBuffer, mk.m.bits.size() * 4, mk.m.bits.data(), kStaticDraw);
        mk.usable = true;
        const GLuint cmdBuf = MakeBuffer(kStorageBuffer, std::size_t{ sc.unitCount } * 20, nullptr);
        std::vector<std::uint32_t> cmds(5 * std::size_t{ sc.unitCount });
        std::uint64_t differing = 0;
        for (const V3& eye : eyes) {
            const x179::ViewTerms t = x179::TermsOf(mk.m.centre, mk.m.radius, eye.x, eye.y, eye.z);
            const std::uint32_t row = x179::NearestMaskRow(mk.m, t);
            RunMask(sc, mk, row, cmdBuf);
            gl.BindBuffer(kStorageBuffer, cmdBuf);
            gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(cmds.size() * 4), cmds.data());
            for (std::uint32_t u = 0; u < sc.unitCount; ++u) {
                const bool bit = ((mk.m.bits[std::size_t{ row } * mk.m.words + (u >> 5)] >> (u & 31u)) & 1u) != 0;
                if ((cmds[5 * std::size_t{ u }] != 0) != bit) ++differing;
            }
        }
        report("mask_pass_equals_bits", differing == 0, static_cast<double>(differing));
    }

    // 7. The table arm: a table that keeps every group draws the whole mesh; the key rule against known values.
    {
        TableGpu tg;
        tg.t.keys = 288;
        tg.t.groups = static_cast<std::uint32_t>(sc.mesh.groupFirst.size());
        tg.t.rows.assign(std::size_t{ 288 } * tg.t.groups, 1);
        tg.t.constant.assign(tg.t.groups, 1);
        BuildTableRows(sc, tg);
        std::uint64_t trisAll = 0;
        for (std::uint32_t k = 0; k < 288; ++k) trisAll += tg.rowTris[k] == sc.triCount ? 1u : 0u;
        report("table_all_rows_draw_all", trisAll == 288 && tg.rowCount[0] == 1, static_cast<double>(trisAll));
        // +x axis at 2 R: face 0, cell (2, 2) -> 10, shell 3 -> band 2: key 32. -y at 0.4 R: face 3, band 0.
        report("table_key_rule", x179::TableKeyOfEye(2.0, 0.0, 0.0, 1.0) == 32u && x179::TableKeyOfEye(0.0, -0.4, 0.0, 1.0) == (3u * 16u + 10u) * 3u &&
                                     x179::TableShellOfRatio(100.0) == 5 && x179::TableShellOfRatio(0.45) == 0, 0.0);
    }

    std::printf("SELFCHECK_RESULT failures=%d\n", failures);
    return failures == 0 ? 0 : 1;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const Args a = ParseArgs(argc, argv);
        const std::string mode = a.Str("mode");
        const Settings s = ReadSettings(a);
        const bool selfcheck = mode == "selfcheck";
        Window win(64, 64);
        if (win.blocked) {
            std::fprintf(stderr, "%s BLOCKED: OpenGL %s (%s); the tool needs 4.3\n", kTag, win.version.c_str(), win.renderer.c_str());
            return kExitBlocked;
        }
        if (selfcheck) return RunSelfCheck(a, win);
        static const std::set<std::string> modes = { "info", "labels", "check", "shots", "time", "profile", "sine_scores" };
        if (modes.count(mode) == 0) Fail("unknown --mode " + mode);
        Scene sc;
        LoadScene(sc, a, s);
        std::fprintf(stderr, "%s renderer=%s gl=%s units=%u triangles=%u\n", kTag, win.renderer.c_str(), win.version.c_str(),
                     sc.unitCount, sc.triCount);
        if (mode == "info") return RunInfo(sc, win);
        if (mode == "labels") return RunLabels(a, sc, win);
        if (mode == "check") return RunCheck(a, sc);
        if (mode == "shots") return RunShots(a, sc);
        if (mode == "profile") return RunProfile(a, sc, win);
        if (mode == "sine_scores") return RunSineScores(a, sc, win);
        return RunTime(a, sc, win);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s error: %s\n", kTag, e.what());
        return 2;
    }
}
