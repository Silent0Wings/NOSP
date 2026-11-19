// nosp_x162_shadow_table - idea 162 (idea 109's fixed variant: a pose table AND the light frustum). One exe, four modes.
// Plan: .ignore/implementation/plan_shadow_caster_table_tuned_baseline.md, section 3.
//
//   nosp_x162_shadow_table --self-check
//   nosp_x162_shadow_table --mode cells  --lights CSV --rig x,y,z --radius R --dir-bins N --shell-edges a,b,... --out FILE
//   nosp_x162_shadow_table --mode labels --mesh OBJ --group-of FILE --lights CSV --rig x,y,z --fovy F --map N
//                          --near F --far F --out PREFIX
//   nosp_x162_shadow_table --mode trees  --mesh OBJ --group-of FILE --lights CSV --rig x,y,z --fovy F --map N
//                          --near F --far F --out PREFIX
//   nosp_x162_shadow_table --mode draw   --mesh OBJ --group-of FILE --lights CSV --rig x,y,z --fovy F --map N
//                          --near F --far F --draws D --warmup W --repeats R --order-seed S
//                          --arm NAME=full|frustum_tuned|frustum_tuned_b|frustum|frustum_tree|table:PATH|mask:PATH [--arm ...]
//                          --out PREFIX [--allow-battery]
//
// Cells (no window): the table cell of every light row (CellOf of x162_table.hpp, the function the draw's lookup uses),
// written as int32 per row, -1 = outside the table. The flow builds the table from these cells, so the table and the lookup
// can never disagree on a cell.
//
// Labels: idea 109's definition, unchanged: per light row a depth prepass of the whole mesh, then one GL_SAMPLES_PASSED
// query per group with depth writes off. A group is visible when one of its fragments passes against the prepass depth
// (it owns a texel of the shadow map). Writes PREFIX_visible.bin (uint8, poses x groups, 1 = visible).
//
// Draw: the mesh lives in ONE resident vertex buffer in group order (a second upload serves frustum_tuned_b, the A/A control). Per
// light row and arm, one timed slot is two phases, D frames each:
//   pick    D runs of the arm's whole per-frame decision on the CPU (steady_clock): frustum planes, table lookup, box
//           tests, merging the kept groups into vertex ranges. full picks nothing (one fixed range). frustum_tuned and
//           table_tuned run the tuned kernel (AVX2, x162_tuned.hpp); frustum is idea 146's scalar loop, frustum_tree its box tree.
//           frustum_tree walks a box hierarchy built once at setup (BoxTree); it must keep exactly frustum's ranges, and
//           the draw mode checks that on every pose it draws.
//   draw    D depth-only passes of the ranges, each ONE glMultiDrawArrays, inside one GL_TIME_ELAPSED query (GPU time);
//           the CPU time of the D calls is the hand-off (submit) time.
// The phases are separate so that the GPU query never contains an arm's decision time. The shadow map is cleared and the
// light matrices and the shader are set before the slot; colour writes off, depth test and depth writes on, back-face
// culling on (raylib's default state, as idea 109 drew). Arms are timed in rounds: the A/A control pair (frustum_tuned, frustum_tuned_b)
// side by side, its order alternating from round to round, the other arms shuffled around it (idea 148's paired order);
// no arm twice in a row, also across rounds. Output counts control_pair_split_rounds (0 when the pair is adjacent).
// Writes PREFIX_shadow.csv: '#' header lines (key=value), then
//   pose,arm,casters,kept_triangles,ranges,hit,cell,gpu_ns_median,gpu_ns_min,pick_ns_median,pick_ns_p95,submit_ns_median
// with every *_ns value PER FRAME (one shadow pass): the slot's time divided by D. And PREFIX_keep_NAME.bin per frustum,
// frustum_tree, table and mask arm: uint8, poses x groups, 1 = the group was drawn (read back from the ranges that were drawn).
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power at the start (unless --allow-battery).

#include "x162_gl.hpp"
#include "x162_table.hpp"
#include "x162_tuned.hpp"

#include "PowerStatus.hpp"           // the repository's AC-line check (src/tools/PowerStatusWin.cpp, compiled by path)
#include "nosp/render/MeshAsset.hpp" // the engine's OBJ loader: the triangle order idea 79 grouped and idea 109 read

#include "raylib.h"
#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <map>
#include <memory>
#include <array>
#include <limits>
#include <random>
#include <sstream>
#include <string>
#include <vector>

namespace {

using namespace nosp::x162;

constexpr const char* kTag = "[x162_shadow]";
constexpr int kExitOk = 0;
constexpr int kExitWrite = 1;
constexpr int kExitUsage = 2;
constexpr int kExitPower = 3;

// Hybrid-graphics hints, as idea 109's tool: the NVIDIA and AMD drivers read these when the exe starts.
#if defined(NOSP_X162_DISCRETE_EXPORTS) && NOSP_X162_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

#if defined(_MSC_VER)
#define NOSP_X162_NOINLINE __declspec(noinline)
#else
#define NOSP_X162_NOINLINE __attribute__((noinline))
#endif

using Clock = std::chrono::steady_clock;
using Args = std::map<std::string, std::vector<std::string>>;

struct Light {
    int pose = 0;
    int direction = 0;
    float eye[3] = {0.0f, 0.0f, 0.0f};
};

// ---- inputs -------------------------------------------------------------------------------------------------------------

bool ParseVec3(const std::string& text, float* out) {
    std::istringstream in(text);
    std::string part;
    for (int i = 0; i < 3; ++i) {
        if (!std::getline(in, part, ',')) return false;
        char* end = nullptr;
        out[i] = std::strtof(part.c_str(), &end);
        if (end == part.c_str()) return false;
    }
    return true;
}

bool ParseFloats(const std::string& text, std::vector<float>& out) {
    out.clear();
    std::istringstream in(text);
    std::string part;
    while (std::getline(in, part, ',')) {
        char* end = nullptr;
        const float v = std::strtof(part.c_str(), &end);
        if (end == part.c_str()) return false;
        out.push_back(v);
    }
    return !out.empty();
}

// Idea 109's light rows: pose,split,shell,direction_id,x,y,z with poses 0, 1, 2 ... in order.
std::vector<Light> ReadLights(const std::string& path, std::string& error) {
    std::vector<Light> lights;
    std::ifstream in(path);
    if (!in) {
        error = "cannot open " + path;
        return lights;
    }
    std::string line;
    std::getline(in, line); // the column line
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        std::vector<std::string> f;
        std::istringstream row(line);
        std::string cell;
        while (std::getline(row, cell, ',')) f.push_back(cell);
        if (f.size() != 7) {
            error = "a light row has " + std::to_string(f.size()) + " fields, expected 7";
            return {};
        }
        Light l;
        l.pose = std::atoi(f[0].c_str());
        l.direction = std::atoi(f[3].c_str());
        l.eye[0] = std::strtof(f[4].c_str(), nullptr);
        l.eye[1] = std::strtof(f[5].c_str(), nullptr);
        l.eye[2] = std::strtof(f[6].c_str(), nullptr);
        if (l.pose != static_cast<int>(lights.size())) {
            error = "light poses must be 0, 1, 2 ... in order";
            return {};
        }
        lights.push_back(l);
    }
    return lights;
}

bool ReadBytes(const std::string& path, std::vector<std::uint8_t>& out) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    out.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

bool WriteBytes(const std::string& path, const void* data, std::size_t size) {
    std::ofstream out(path, std::ios::binary);
    if (!out) return false;
    out.write(static_cast<const char*>(data), static_cast<std::streamsize>(size));
    return static_cast<bool>(out);
}

// The mesh as the draw sees it: the vertices of every triangle (9 floats) sorted by group (stable, so the triangles of a
// group keep the loader's order), the vertex range of each group, and each group's box (six floats: lo, hi), computed as
// idea 109's tool does (min and max over the group's corners).
struct MeshGroups {
    std::vector<float> vertices;
    std::vector<int> groupFirst;
    std::vector<int> groupCount;
    std::vector<float> boxes;
    int groups = 0;
    int triangles = 0;

    [[nodiscard]] Scene AsScene(const float* rig, float fovy, float nearD, float farD) const {
        Scene s;
        s.groups = groups;
        s.boxes = boxes.data();
        s.groupFirst = groupFirst.data();
        s.groupCount = groupCount.data();
        for (int i = 0; i < 3; ++i) s.rig[i] = rig[i];
        s.fovyDeg = fovy;
        s.nearD = nearD;
        s.farD = farD;
        return s;
    }
};

// Sorts `corners` (9 floats per triangle) by `groupOf` into `out`. False for a negative group index.
bool BuildMeshGroups(const std::vector<float>& corners, const std::vector<std::int32_t>& groupOf, MeshGroups& out,
                     std::string& error) {
    const std::size_t tris = groupOf.size();
    int groups = 0;
    for (std::int32_t g : groupOf) {
        if (g < 0) {
            error = "the group map holds a negative group index";
            return false;
        }
        groups = std::max(groups, static_cast<int>(g) + 1);
    }
    out.groups = groups;
    out.triangles = static_cast<int>(tris);
    out.groupFirst.assign(static_cast<std::size_t>(groups), 0);
    out.groupCount.assign(static_cast<std::size_t>(groups), 0);
    for (std::int32_t g : groupOf) out.groupCount[static_cast<std::size_t>(g)] += 3;
    int at = 0;
    for (int g = 0; g < groups; ++g) {
        out.groupFirst[static_cast<std::size_t>(g)] = at;
        at += out.groupCount[static_cast<std::size_t>(g)];
    }
    out.vertices.assign(tris * 9, 0.0f);
    out.boxes.assign(static_cast<std::size_t>(groups) * 6, 0.0f);
    for (int g = 0; g < groups; ++g) {
        for (int k = 0; k < 3; ++k) {
            out.boxes[6 * static_cast<std::size_t>(g) + k] = 1e30f;
            out.boxes[6 * static_cast<std::size_t>(g) + 3 + k] = -1e30f;
        }
    }
    std::vector<int> cursor(out.groupFirst);
    for (std::size_t t = 0; t < tris; ++t) {
        const std::size_t g = static_cast<std::size_t>(groupOf[t]);
        const float* src = corners.data() + 9 * t;
        std::copy(src, src + 9, out.vertices.begin() + 3 * static_cast<std::ptrdiff_t>(cursor[g]));
        cursor[g] += 3;
        for (int c = 0; c < 3; ++c) {
            for (int k = 0; k < 3; ++k) {
                const float v = src[3 * c + k];
                out.boxes[6 * g + k] = std::min(out.boxes[6 * g + k], v);
                out.boxes[6 * g + 3 + k] = std::max(out.boxes[6 * g + 3 + k], v);
            }
        }
    }
    return true;
}

bool LoadMeshGroups(const std::string& meshPath, const std::string& groupPath, MeshGroups& out, std::string& error) {
    nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(meshPath);
    if (!loaded.ok || loaded.mesh.Empty()) {
        error = "no usable triangles in " + meshPath;
        return false;
    }
    std::vector<float> corners;
    corners.reserve(loaded.mesh.triangles.size() * 9);
    for (const auto& t : loaded.mesh.triangles) {
        const float v[9] = {t.v0.x, t.v0.y, t.v0.z, t.v1.x, t.v1.y, t.v1.z, t.v2.x, t.v2.y, t.v2.z};
        corners.insert(corners.end(), v, v + 9);
    }
    std::vector<std::uint8_t> raw;
    if (!ReadBytes(groupPath, raw) || raw.size() % 4 != 0) {
        error = "cannot read int32 group map " + groupPath;
        return false;
    }
    std::vector<std::int32_t> groupOf(raw.size() / 4);
    std::memcpy(groupOf.data(), raw.data(), raw.size());
    if (groupOf.size() * 9 != corners.size()) {
        error = "the group map has " + std::to_string(groupOf.size()) + " entries, the mesh " +
                std::to_string(corners.size() / 9) + " triangles";
        return false;
    }
    return BuildMeshGroups(corners, groupOf, out, error);
}

// ---- GL state of the shadow pass ----------------------------------------------------------------------------------------

struct ShaderRefs {
    unsigned int program = 0;
    int mvpLoc = -1;
    int colorLoc = -1;
};

// Depth only, as idea 109's pass: the shadow map is cleared and the light's view and projection set (the basis MakeFrustum
// used, aspect 1), colour writes off, depth test and depth writes on, back-face culling on; then raylib's default shader
// with the light's matrix. Everything here is outside every timed region.
void BeginShadowPass(RenderTexture2D& shadow, const Frustum& f, float fovyDeg, const ShaderRefs& sh) {
    BeginTextureMode(shadow);
    rlClearScreenBuffers();
    const Vector3 eye{f.eye[0], f.eye[1], f.eye[2]};
    const Vector3 target{f.target[0], f.target[1], f.target[2]};
    const Vector3 up{f.worldUp[0], f.worldUp[1], f.worldUp[2]};
    rlSetMatrixProjection(MatrixPerspective(fovyDeg * DEG2RAD, 1.0, f.nearD, f.farD));
    rlSetMatrixModelview(MatrixLookAt(eye, target, up));
    rlEnableDepthTest();
    rlEnableDepthMask();
    rlEnableBackfaceCulling();
    rlColorMask(false, false, false, false);
    rlDrawRenderBatchActive();
    rlEnableShader(sh.program);
    rlSetUniformMatrix(sh.mvpLoc, MatrixMultiply(rlGetMatrixModelview(), rlGetMatrixProjection()));
    if (sh.colorLoc >= 0) {
        const float white[4] = {1.0f, 1.0f, 1.0f, 1.0f};
        rlSetUniform(sh.colorLoc, white, RL_SHADER_UNIFORM_VEC4, 1);
    }
}

void EndShadowPass() {
    rlDisableShader();
    rlColorMask(true, true, true, true);
    EndTextureMode();
}

bool LoadShader162(ShaderRefs& sh, std::string& error) {
    sh.program = rlGetShaderIdDefault();
    sh.mvpLoc = rlGetLocationUniform(sh.program, "mvp");
    sh.colorLoc = rlGetLocationUniform(sh.program, "colDiffuse");
    if (sh.mvpLoc < 0) {
        error = "the default shader has no mvp uniform";
        return false;
    }
    return true;
}

// ---- small numeric helpers ----------------------------------------------------------------------------------------------

double Median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    return n % 2 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

// The nearest-rank 95th percentile (the largest value for fewer than 20 samples).
double Percentile95(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const std::size_t rank = static_cast<std::size_t>(std::ceil(0.95 * static_cast<double>(v.size())));
    return v[std::min(v.size() - 1, rank == 0 ? 0 : rank - 1)];
}

// Idea 80's order rule: a fresh shuffle until no arm is timed twice in a row, including across rounds.
bool OrderRound(std::mt19937& rng, std::vector<int>& order, int& last) {
    for (int attempt = 0; attempt < 10000; ++attempt) {
        std::shuffle(order.begin(), order.end(), rng);
        bool ok = order.front() != last;
        for (std::size_t i = 1; ok && i < order.size(); ++i) ok = order[i] != order[i - 1];
        if (ok) {
            last = order.back();
            return true;
        }
    }
    return false;
}

// Idea 148's paired order for the A/A control: the two control arms pa and pb form one block, pa first when paFirst
// (their order alternates from round to round), and the other arms are shuffled around the block. No arm twice in a
// row, `last` included (as OrderRound).
bool PairedRoundOrder(std::mt19937& rng, std::vector<int>& order, int pa, int pb, bool paFirst, int& last) {
    const int n = static_cast<int>(order.size());
    constexpr int kBlock = -1;  // the sentinel for the control block in the unit list
    for (int attempt = 0; attempt < 10000; ++attempt) {
        std::vector<int> units;
        for (int e = 0; e < n; ++e) {
            if (e != pa && e != pb) units.push_back(e);
        }
        units.push_back(kBlock);
        std::shuffle(units.begin(), units.end(), rng);
        std::vector<int> next;
        next.reserve(order.size());
        for (const int u : units) {
            if (u != kBlock) {
                next.push_back(u);
            } else {
                next.push_back(paFirst ? pa : pb);
                next.push_back(paFirst ? pb : pa);
            }
        }
        if (next.front() == last) continue;
        order = next;
        last = order.back();
        return true;
    }
    return false;
}

bool Need(const Args& args, const char* key, std::string& out) {
    auto it = args.find(key);
    if (it == args.end() || it->second.empty()) {
        std::fprintf(stderr, "%s missing %s\n", kTag, key);
        return false;
    }
    out = it->second.back();
    return true;
}

// ---- the arms -------------------------------------------------------------------------------------------------------------

// Full: the whole mesh (one fixed range). FrustumTuned / FrustumTunedB: idea 162's tuned flat test, the same code on two
// uploads (the A/A control). Frustum / FrustumTree: idea 146's scalar flat loop and box tree (reported). TableTuned: the
// pose table with the tuned test on its listed groups. Mask: the oracle's precomputed row (reported).
enum class ArmKind { Full, FrustumTuned, FrustumTunedB, Frustum, FrustumTree, TableTuned, Mask };

struct Arm {
    std::string name;
    ArmKind kind = ArmKind::Full;
    Table table;                    // TableTuned
    TunedScratch scratch;           // FrustumTuned, FrustumTunedB, TableTuned
    std::vector<std::uint8_t> mask; // Mask: poses x groups, non-zero = drawn
    BoxTree tree;                   // FrustumTree: built once, before the timed rounds
    std::vector<int> treeStack, treeKept; // FrustumTree scratch
    std::vector<int> first, count;  // the ranges of the current pose
    int ranges = 0;
    int cell = -1;
    bool hit = false;
    std::vector<std::uint8_t> keep; // poses x groups, what was drawn (decided arms only)
};

bool Decides(ArmKind k) {
    return k != ArmKind::Full;
}

// One whole per-frame decision of an arm at one light position: the ranges into arm.first / arm.count. Never inlined, and
// the timed loop feeds the eye through a volatile, so the D decisions of a slot are D real runs.
NOSP_X162_NOINLINE int RunPick(Arm& arm, const Scene& scene, const BoxSoA& soa, const float* eye, int pose) {
    switch (arm.kind) {
    case ArmKind::Frustum:
        arm.cell = -1;
        arm.hit = false;
        return PickFrustum(scene, eye, arm.first.data(), arm.count.data());
    case ArmKind::FrustumTree:
        arm.cell = -1;
        arm.hit = false;
        return PickTree(scene, arm.tree, eye, arm.first.data(), arm.count.data(), arm.treeStack, arm.treeKept);
    case ArmKind::FrustumTuned:
    case ArmKind::FrustumTunedB:
        arm.cell = -1;
        arm.hit = false;
        return PickFrustumTuned(scene, soa, arm.scratch, Kernel::Avx2, eye, arm.first.data(), arm.count.data());
    case ArmKind::TableTuned:
        return PickTableTuned(scene, arm.table, soa, arm.scratch, Kernel::Avx2, eye, arm.first.data(), arm.count.data(), arm.cell,
                              arm.hit);
    case ArmKind::Mask:
        arm.cell = -1;
        arm.hit = false;
        return PickMask(scene, arm.mask.data() + static_cast<std::size_t>(pose) * static_cast<std::size_t>(scene.groups),
                        arm.first.data(), arm.count.data());
    default:
        return 1; // full: one fixed range, set once
    }
}

// The scalar reference of a tuned arm's decision, into the given ranges (the same arm, the same scratch, scalar kernel).
int RunPickTunedScalar(Arm& arm, const Scene& scene, const BoxSoA& soa, const float* eye, int* first, int* count) {
    if (arm.kind == ArmKind::TableTuned) {
        return PickTableTuned(scene, arm.table, soa, arm.scratch, Kernel::Scalar, eye, first, count, arm.cell, arm.hit);
    }
    arm.cell = -1;
    arm.hit = false;
    return PickFrustumTuned(scene, soa, arm.scratch, Kernel::Scalar, eye, first, count);
}

// ---- self-check (no window) ---------------------------------------------------------------------------------------------

template <typename T> void Put(std::vector<std::uint8_t>& out, const T* data, std::size_t n) {
    const auto* p = reinterpret_cast<const std::uint8_t*>(data);
    out.insert(out.end(), p, p + n * sizeof(T));
}

// The table file layout of x162_table.hpp, for the self-check's round trip.
std::vector<std::uint8_t> SerialiseTable(std::uint32_t groups, std::uint32_t dirBins, std::uint32_t shellBins, const float* rig,
                                         float radius, const std::vector<float>& edges,
                                         const std::vector<std::uint32_t>& poses, const std::vector<std::uint32_t>& offsets,
                                         const std::vector<std::uint32_t>& indices) {
    std::vector<std::uint8_t> out;
    Put(out, kTableMagic, 8);
    const std::uint32_t head[4] = {groups, dirBins, shellBins, 0u};
    Put(out, head, 4);
    Put(out, rig, 3);
    Put(out, &radius, 1);
    Put(out, edges.data(), edges.size());
    Put(out, poses.data(), poses.size());
    Put(out, offsets.data(), offsets.size());
    Put(out, indices.data(), indices.size());
    return out;
}

// ---- idea 162: the tuned kernels against each other and the table's meaning (no window) ---------------------------------

// The AVX2 kernel and the scalar kernel keep the same boxes on random frusta, every tail size, and a table; the table arm
// keeps exactly (the cell's listed groups AND the tuned frustum). Idea 146's scalar flat test is compared too, reported only:
// the tuned test works on centre and half extent, so a box exactly on a plane may differ by a rounding step.
void TunedSelfCheck(int& failed) {
    auto check = [&](bool ok, const char* what) {
        if (!ok) {
            std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
            ++failed;
        }
    };
#if defined(__AVX2__)
    const bool built = true;
#else
    const bool built = false;
#endif
    check(built, "the tool is built with the AVX2 kernel (/arch:AVX2)");
    check(Avx2Usable(), "this processor and OS run AVX2");
    if (!built || !Avx2Usable()) return;

    std::mt19937 rng(162162u);
    constexpr int kGroups = 3001; // not a multiple of 8: the tail path runs
    std::vector<float> boxes(6 * static_cast<std::size_t>(kGroups));
    std::uniform_real_distribution<float> place(-4.0f, 4.0f), extent(0.01f, 0.9f), unit(0.0f, 1.0f);
    for (int g = 0; g < kGroups; ++g) {
        for (int k = 0; k < 3; ++k) {
            boxes[6 * g + k] = place(rng);
            boxes[6 * g + 3 + k] = boxes[6 * g + k] + extent(rng);
        }
        if (g % 97 == 0) boxes[6 * g + 3] = boxes[6 * g] - 1.0f; // inverted (no triangles): never inside
    }
    std::vector<int> groupFirst(kGroups), groupCount(kGroups);
    for (int g = 0; g < kGroups; ++g) {
        groupFirst[g] = 6 * g;
        groupCount[g] = 6;
    }
    Scene scene;
    scene.groups = kGroups;
    scene.boxes = boxes.data();
    scene.groupFirst = groupFirst.data();
    scene.groupCount = groupCount.data();
    scene.fovyDeg = 30.0f;
    scene.nearD = 0.05f;
    scene.farD = 40.0f;
    BoxSoA soa;
    BuildBoxSoA(boxes.data(), kGroups, soa);
    TunedScratch sc;
    SizeScratch(sc, kGroups);

    auto randomEye = [&](float scale) {
        float e[3] = {place(rng), place(rng), place(rng)};
        const float len = std::sqrt(Dot3(e, e));
        for (int k = 0; k < 3; ++k) e[k] = e[k] / (len > 0.0f ? len : 1.0f) * scale;
        return std::array<float, 3>{e[0], e[1], e[2]};
    };

    // 1. Kernels on the planes of random frusta, the whole mesh: keep bytes and ranges equal.
    int kernelDiff = 0, rangeDiff = 0, frusta = 0, differsFrom146 = 0, totalKept = 0;
    std::vector<int> fa(kGroups), ca(kGroups), fb(kGroups), cb(kGroups), f146(kGroups), c146(kGroups);
    std::vector<std::uint8_t> mt(kGroups), m146(kGroups);
    for (int e = 0; e < 200; ++e) {
        const std::array<float, 3> eye = randomEye(0.5f + 3.0f * unit(rng));
        Frustum f;
        if (!MakeFrustum(eye.data(), scene.rig, scene.fovyDeg, scene.nearD, scene.farD, f)) continue;
        ++frusta;
        Planes p;
        MakePlanes(f, p);
        std::vector<std::uint8_t> ka(static_cast<std::size_t>(soa.padded / 8)), kb(ka.size());
        TestPlanesAvx2(p, soa.cx.data(), soa.cy.data(), soa.cz.data(), soa.hx.data(), soa.hy.data(), soa.hz.data(), soa.count,
                       ka.data());
        TestPlanesScalar(p, soa.cx.data(), soa.cy.data(), soa.cz.data(), soa.hx.data(), soa.hy.data(), soa.hz.data(), soa.count,
                         kb.data());
        if (ka != kb) ++kernelDiff;
        const int na = PickFrustumTuned(scene, soa, sc, Kernel::Avx2, eye.data(), fa.data(), ca.data());
        const int nb = PickFrustumTuned(scene, soa, sc, Kernel::Scalar, eye.data(), fb.data(), cb.data());
        if (!(na == nb && std::equal(fa.begin(), fa.begin() + na, fb.begin()) && std::equal(ca.begin(), ca.begin() + na, cb.begin()))) {
            ++rangeDiff;
        }
        if (!RangesToMask(scene, fa.data(), ca.data(), na, mt.data())) ++rangeDiff; // ranges sit on group boundaries
        const int n146 = PickFrustum(scene, eye.data(), f146.data(), c146.data());
        RangesToMask(scene, f146.data(), c146.data(), n146, m146.data());
        differsFrom146 += m146 != mt ? 1 : 0;
        for (int g = 0; g < kGroups; ++g) totalKept += mt[g];
    }
    check(frusta >= 100, "the random frusta are usable");
    check(kernelDiff == 0, "AVX2 and scalar keep the same boxes on every random frustum (tails and NaN box included)");
    check(rangeDiff == 0, "the tuned flat test emits the same ranges with AVX2 and with the scalar kernel");
    check(totalKept > 0, "the random frusta keep some boxes");
    std::printf("%s tuned flat test: %d frusta, AVX2 vs scalar differ on %d; idea 146's scalar test differs on %d (reported)\n",
                kTag, frusta, kernelDiff + rangeDiff, differsFrom146);

    // 2a. A NaN box: the two kernels agree (the tuned test keeps a NaN box on both; the reference compare is not made here).
    {
        std::vector<float> nb(6 * 17, 0.0f);
        for (int g = 0; g < 17; ++g) {
            for (int k = 0; k < 6; ++k) nb[6 * g + k] = boxes[6 * g + k];
        }
        nb[6 * 5 + 4] = std::numeric_limits<float>::quiet_NaN();
        BoxSoA nsoa;
        BuildBoxSoA(nb.data(), 17, nsoa);
        int nanDiff = 0;
        for (int e = 0; e < 200; ++e) {
            const std::array<float, 3> eye = randomEye(0.5f + 3.0f * unit(rng));
            Frustum f;
            if (!MakeFrustum(eye.data(), scene.rig, scene.fovyDeg, scene.nearD, scene.farD, f)) continue;
            Planes p;
            MakePlanes(f, p);
            std::vector<std::uint8_t> ka(3, 0u), kb(3, 0u);
            TestPlanesAvx2(p, nsoa.cx.data(), nsoa.cy.data(), nsoa.cz.data(), nsoa.hx.data(), nsoa.hy.data(), nsoa.hz.data(), 17,
                           ka.data());
            TestPlanesScalar(p, nsoa.cx.data(), nsoa.cy.data(), nsoa.cz.data(), nsoa.hx.data(), nsoa.hy.data(), nsoa.hz.data(), 17,
                             kb.data());
            if (!std::equal(ka.begin(), ka.begin() + 3, kb.begin())) ++nanDiff;
        }
        check(nanDiff == 0, "AVX2 and scalar agree with a NaN box in the set");
    }

    // 2. Tiny counts: the tail bits of the last byte.
    int tailDiff = 0;
    for (int n : {0, 1, 7, 8, 9, 15, 16, 17}) {
        BoxSoA small;
        BuildBoxSoA(boxes.data(), n, small);
        for (int e = 0; e < 20; ++e) {
            const std::array<float, 3> eye = randomEye(0.5f + 3.0f * unit(rng));
            Frustum f;
            if (!MakeFrustum(eye.data(), scene.rig, scene.fovyDeg, scene.nearD, scene.farD, f)) continue;
            Planes p;
            MakePlanes(f, p);
            std::vector<std::uint8_t> ka(static_cast<std::size_t>(small.padded / 8) + 1, 0xAAu), kb(ka.size(), 0x55u);
            TestPlanesAvx2(p, small.cx.data(), small.cy.data(), small.cz.data(), small.hx.data(), small.hy.data(),
                           small.hz.data(), n, ka.data());
            TestPlanesScalar(p, small.cx.data(), small.cy.data(), small.cz.data(), small.hx.data(), small.hy.data(),
                             small.hz.data(), n, kb.data());
            const auto used = static_cast<std::size_t>((n + 7) / 8);
            if (!std::equal(ka.begin(), ka.begin() + static_cast<std::ptrdiff_t>(used), kb.begin())) ++tailDiff;
        }
    }
    check(tailDiff == 0, "AVX2 and scalar agree for 0, 1, 7, 8, 9, 15, 16 and 17 boxes (the tail bits are masked)");

    // 3. The table arm: a table with random cell lists (one cell empty). AVX2 against scalar, and the answer is exactly the
    //    cell's listed groups AND the tuned frustum (a miss keeps the frustum's groups).
    Table table;
    table.groups = kGroups;
    table.dirBins = 4;
    table.shellBins = 2;
    table.rig[0] = table.rig[1] = table.rig[2] = 0.0f;
    table.radius = 1.0f;
    table.edges = {1.0f, 1.5f, 2.0f};
    const std::size_t cells = table.Cells();
    table.poses.assign(cells, 1u);
    table.poses[3] = 0u; // an empty cell: a miss
    table.offsets.assign(cells + 1, 0u);
    for (std::size_t c = 0; c < cells; ++c) {
        for (int g = 0; g < kGroups; ++g) {
            if (unit(rng) < 0.3f) table.indices.push_back(static_cast<std::uint32_t>(g));
        }
        table.offsets[c + 1] = static_cast<std::uint32_t>(table.indices.size());
    }
    int tableDiff = 0, tableAnd = 0, hits = 0, misses = 0;
    std::vector<std::uint8_t> expected(kGroups);
    for (int e = 0; e < 300; ++e) {
        const std::array<float, 3> eye = randomEye(0.9f + 1.4f * unit(rng));
        Frustum f;
        if (!MakeFrustum(eye.data(), scene.rig, scene.fovyDeg, scene.nearD, scene.farD, f)) continue;
        int cellA = -1, cellB = -1;
        bool hitA = false, hitB = false;
        const int na = PickTableTuned(scene, table, soa, sc, Kernel::Avx2, eye.data(), fa.data(), ca.data(), cellA, hitA);
        const int nb = PickTableTuned(scene, table, soa, sc, Kernel::Scalar, eye.data(), fb.data(), cb.data(), cellB, hitB);
        if (!(na == nb && cellA == cellB && hitA == hitB && std::equal(fa.begin(), fa.begin() + na, fb.begin()) &&
              std::equal(ca.begin(), ca.begin() + na, cb.begin()))) {
            ++tableDiff;
        }
        const int nf = PickFrustumTuned(scene, soa, sc, Kernel::Scalar, eye.data(), f146.data(), c146.data());
        RangesToMask(scene, f146.data(), c146.data(), nf, m146.data()); // the tuned frustum's groups
        RangesToMask(scene, fa.data(), ca.data(), na, mt.data());       // the table arm's groups
        if (hitA) {
            ++hits;
            std::fill(expected.begin(), expected.end(), std::uint8_t{0});
            for (std::uint32_t i = table.offsets[static_cast<std::size_t>(cellA)];
                 i < table.offsets[static_cast<std::size_t>(cellA) + 1]; ++i) {
                expected[table.indices[i]] = 1;
            }
            for (int g = 0; g < kGroups; ++g) expected[g] = (expected[g] != 0 && m146[g] != 0) ? 1 : 0;
        } else {
            ++misses;
            expected = m146;
        }
        tableAnd += mt != expected ? 1 : 0;
    }
    check(hits > 0 && misses > 0, "the table check has hits and misses");
    check(tableDiff == 0, "the table arm: AVX2 and scalar agree on the ranges, the cell and the hit");
    check(tableAnd == 0, "the table arm keeps exactly (the cell's listed groups AND the tuned frustum); a miss keeps the frustum");
    std::printf("%s tuned table arm: %d hits, %d misses; AVX2 vs scalar differ on %d; table differs from (list AND frustum) on %d\n",
                kTag, hits, misses, tableDiff, tableAnd);
}

int SelfCheck() {
    int failed = 0;
    auto check = [&](bool ok, const char* what) {
        if (!ok) {
            std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
            ++failed;
        }
    };

    // 1. Idea 109's frustum cases: a box in front is kept; behind, to the side and beyond the far plane are not.
    Frustum f;
    const float eye[3] = {0.0f, 0.0f, 5.0f}, origin[3] = {0.0f, 0.0f, 0.0f};
    check(MakeFrustum(eye, origin, 60.0f, 0.1f, 100.0f, f), "frustum of a plain aim");
    const float inLo[3] = {-0.5f, -0.5f, -0.5f}, inHi[3] = {0.5f, 0.5f, 0.5f};
    const float behindLo[3] = {-0.5f, -0.5f, 9.5f}, behindHi[3] = {0.5f, 0.5f, 10.5f};
    const float sideLo[3] = {49.5f, -0.5f, -0.5f}, sideHi[3] = {50.5f, 0.5f, 0.5f};
    const float farLo[3] = {-0.5f, -0.5f, -199.0f}, farHi[3] = {0.5f, 0.5f, -198.0f};
    check(BoxMeetsFrustum(f, inLo, inHi) && !BoxMeetsFrustum(f, behindLo, behindHi) && !BoxMeetsFrustum(f, sideLo, sideHi) &&
              !BoxMeetsFrustum(f, farLo, farHi),
          "idea 109's four frustum boxes");
    Frustum down;
    const float top[3] = {0.0f, 5.0f, 0.0f};
    check(MakeFrustum(top, origin, 30.0f, 0.1f, 50.0f, down) && down.worldUp[2] == 1.0f &&
              std::fabs(Dot3(down.right, down.up)) < 1e-5f && std::fabs(Dot3(down.right, down.fwd)) < 1e-5f,
          "a vertical aim takes the z reference and stays orthonormal");
    check(!MakeFrustum(origin, origin, 30.0f, 0.1f, 50.0f, down), "a zero-length aim is refused");

    // 2. The per-frame planes agree with idea 109's reference test on random boxes and eyes.
    std::mt19937 rng(162u);
    std::uniform_real_distribution<float> pos(-3.0f, 3.0f), size(0.01f, 0.8f);
    int disagreements = 0, inside = 0;
    for (int e = 0; e < 24; ++e) {
        const float re[3] = {pos(rng) * 1.5f, pos(rng) * 1.5f, pos(rng) * 1.5f};
        Frustum rf;
        if (!MakeFrustum(re, origin, 30.0f, 0.05f, 40.0f, rf)) continue;
        Planes planes;
        MakePlanes(rf, planes);
        for (int b = 0; b < 2000; ++b) {
            float box[6];
            for (int k = 0; k < 3; ++k) {
                box[k] = pos(rng);
                box[3 + k] = box[k] + size(rng);
            }
            const bool ref = BoxMeetsFrustum(rf, box, box + 3);
            if (ref != BoxInside(planes, box)) ++disagreements;
            inside += ref ? 1 : 0;
        }
    }
    check(disagreements == 0, "BoxInside agrees with BoxMeetsFrustum on 48000 random boxes");
    check(inside > 500 && inside < 47000, "the random boxes fall on both sides of the frustum");

    // 3. A small scene: 12 groups on a ring around the origin, 2 triangles each (6 vertices).
    constexpr int kGroups = 12;
    std::vector<float> boxes(6 * kGroups);
    std::vector<int> first(kGroups), count(kGroups);
    for (int g = 0; g < kGroups; ++g) {
        const float a = 6.2831853f * static_cast<float>(g) / static_cast<float>(kGroups);
        const float c[3] = {std::cos(a), 0.2f * static_cast<float>(g % 3) - 0.2f, std::sin(a)};
        for (int k = 0; k < 3; ++k) {
            boxes[6 * g + k] = c[k] - 0.1f;
            boxes[6 * g + 3 + k] = c[k] + 0.1f;
        }
        first[g] = 6 * g;
        count[g] = 6;
    }
    Scene scene;
    scene.groups = kGroups;
    scene.boxes = boxes.data();
    scene.groupFirst = first.data();
    scene.groupCount = count.data();
    scene.fovyDeg = 30.0f;
    scene.nearD = 0.05f;
    scene.farD = 40.0f;

    // 4. The table file: round trip, and the refusals.
    const float rig[3] = {0.0f, 0.0f, 0.0f};
    const std::vector<float> edges = {1.0f, 1.5f, 2.0f};
    const std::uint32_t dirBins = 4, shellBins = 2, cells = shellBins * dirBins * dirBins;
    std::vector<std::uint32_t> poses(cells, 0u), offsets(cells + 1, 0u), indices;
    // Cell 11 (shell 0, +x): groups 0, 5, 6, 11 seen by 3 training poses; every other cell empty.
    const std::vector<std::uint32_t> cell11 = {0u, 5u, 6u, 11u};
    for (std::uint32_t c = 0; c < cells; ++c) {
        offsets[c] = static_cast<std::uint32_t>(indices.size());
        if (c == 11u) {
            poses[c] = 3u;
            indices.insert(indices.end(), cell11.begin(), cell11.end());
        }
    }
    offsets[cells] = static_cast<std::uint32_t>(indices.size());
    Table table;
    std::string error;
    auto bytes = SerialiseTable(kGroups, dirBins, shellBins, rig, 1.0f, edges, poses, offsets, indices);
    check(ParseTable(bytes, table, error) && table.groups == kGroups && table.Cells() == cells && table.indices == indices,
          "the table file round trip");
    {
        Table bad;
        auto b = bytes;
        b[0] = 'Y';
        check(!ParseTable(b, bad, error), "a bad magic is refused");
        b = bytes;
        b.pop_back();
        check(!ParseTable(b, bad, error), "a short file is refused");
        b = SerialiseTable(kGroups, dirBins, shellBins, rig, 1.0f, edges, poses, offsets, {0u, 6u, 5u, 11u});
        check(!ParseTable(b, bad, error), "descending indices are refused");
        b = SerialiseTable(kGroups, dirBins, shellBins, rig, 1.0f, edges, poses, offsets, {0u, 5u, 6u, 12u});
        check(!ParseTable(b, bad, error), "an index beyond the group count is refused");
        b = SerialiseTable(kGroups, dirBins, shellBins, rig, 1.0f, {1.0f, 0.9f, 2.0f}, poses, offsets, indices);
        check(!ParseTable(b, bad, error), "falling shell edges are refused");
    }

    // 5. The lookup: known cells (the values tests/test_shadow_table.py asserts for the numpy mirror).
    const float px[3] = {1.25f, 0.0f, 0.0f}, nz[3] = {0.0f, 0.0f, -1.75f}, outside[3] = {2.5f, 0.0f, 0.0f};
    const float inner[3] = {0.5f, 0.0f, 0.0f}, diag[3] = {-0.7f, 0.9f, 0.6f};
    check(CellOf(table, px) == 11, "the cell of +x at 1.25 R is 11");
    check(CellOf(table, nz) == 31, "the cell of -z at 1.75 R is 31");
    check(CellOf(table, outside) == -1 && CellOf(table, inner) == -1 && CellOf(table, origin) == -1,
          "poses outside the shells, inside them and at the rig centre are misses");
    check(CellOf(table, diag) == 9, "the cell of (-0.7, 0.9, 0.6) is 9");

    // 6. The decisions. Hit: the kept groups are exactly (the cell's list AND the frustum). Miss: exactly the frustum's.
    std::vector<int> fa(kGroups), ca(kGroups), fb(kGroups), cb(kGroups);
    std::vector<std::uint8_t> keepA(kGroups), keepB(kGroups);
    int cell = -2;
    bool hit = false;
    const int nFr = PickFrustum(scene, px, fa.data(), ca.data());
    check(RangesToMask(scene, fa.data(), ca.data(), nFr, keepA.data()), "frustum ranges sit on group boundaries");
    Frustum pf;
    MakeFrustum(px, origin, 30.0f, 0.05f, 40.0f, pf);
    bool frustumExact = true;
    int frustumKept = 0;
    for (int g = 0; g < kGroups; ++g) {
        const bool ref = BoxMeetsFrustum(pf, &boxes[6 * g], &boxes[6 * g + 3]);
        frustumExact = frustumExact && (keepA[g] != 0) == ref;
        frustumKept += ref ? 1 : 0;
    }
    check(frustumExact, "PickFrustum keeps exactly idea 109's frustum groups");
    check(frustumKept > 0 && frustumKept < kGroups, "the frustum of the check scene keeps some groups and drops some");
    const int nTb = PickTable(scene, table, px, fb.data(), cb.data(), cell, hit);
    check(hit && cell == 11 && nTb > 0, "PickTable reports the hit, its cell and some kept group");
    check(RangesToMask(scene, fb.data(), cb.data(), nTb, keepB.data()), "table ranges sit on group boundaries");
    bool andExact = true;
    for (int g = 0; g < kGroups; ++g) {
        const bool listed = std::find(cell11.begin(), cell11.end(), static_cast<std::uint32_t>(g)) != cell11.end();
        andExact = andExact && (keepB[g] != 0) == (listed && keepA[g] != 0);
    }
    check(andExact, "a hit keeps exactly (the cell's groups AND the frustum's groups)");
    const int nMiss = PickTable(scene, table, nz, fb.data(), cb.data(), cell, hit);
    const int nMissFr = PickFrustum(scene, nz, fa.data(), ca.data());
    check(!hit && cell == 31 && nMiss == nMissFr && std::equal(fa.begin(), fa.begin() + nMissFr, fb.begin()) &&
              std::equal(ca.begin(), ca.begin() + nMissFr, cb.begin()),
          "an empty cell runs exactly the frustum decision");
    const int nOut = PickTable(scene, table, outside, fb.data(), cb.data(), cell, hit);
    const int nOutFr = PickFrustum(scene, outside, fa.data(), ca.data());
    check(!hit && cell == -1 && nOut == nOutFr, "a pose outside the table runs exactly the frustum decision");

    // 7. Ranges: adjacent kept groups merge (1 1 0 1 1 0 ...), and the mask comes back.
    std::vector<std::uint8_t> row = {1, 1, 0, 1, 1, 0, 0, 0, 1, 0, 0, 1};
    const int nMask = PickMask(scene, row.data(), fa.data(), ca.data());
    check(nMask == 4 && fa[0] == 0 && ca[0] == 12 && fa[1] == 18 && ca[1] == 12 && fa[2] == 48 && ca[2] == 6 && fa[3] == 66,
          "adjacent kept groups merge into one range");
    check(RangesToMask(scene, fa.data(), ca.data(), nMask, keepA.data()) && keepA == row, "ranges back to the mask");

    // 8. The mesh sort: triangles land in group order, each group's box is its corners' box.
    std::vector<float> corners;
    const std::vector<std::int32_t> groupOf = {1, 0, 1, 2};
    for (int t = 0; t < 4; ++t) {
        for (int v = 0; v < 9; ++v) corners.push_back(static_cast<float>(10 * t + v));
    }
    MeshGroups mg;
    check(BuildMeshGroups(corners, groupOf, mg, error) && mg.groups == 3 && mg.triangles == 4 && mg.groupFirst[0] == 0 &&
              mg.groupCount[0] == 3 && mg.groupFirst[1] == 3 && mg.groupCount[1] == 6 && mg.groupFirst[2] == 9 &&
              mg.vertices[0] == 10.0f && mg.vertices[9] == 0.0f && mg.vertices[18] == 20.0f && mg.vertices[27] == 30.0f &&
              mg.boxes[6] == 0.0f && mg.boxes[6 + 3] == 26.0f + 0.0f,
          "the mesh is sorted by group and boxed");
    check(!BuildMeshGroups(corners, {0, -1, 0, 0}, mg, error), "a negative group index is refused");

    // 9. Parsing and the statistics.
    float v3[3];
    std::vector<float> list;
    check(ParseVec3("1.5,-2,3", v3) && v3[0] == 1.5f && v3[1] == -2.0f && v3[2] == 3.0f && !ParseVec3("1,2", v3),
          "x,y,z parsing");
    check(ParseFloats("1,1.5,2", list) && list.size() == 3 && list[1] == 1.5f && !ParseFloats("", list), "edge list parsing");
    check(Median({3.0, 1.0, 2.0}) == 2.0 && Median({4.0, 1.0, 2.0, 3.0}) == 2.5, "median");
    std::vector<double> hundred;
    for (int i = 1; i <= 100; ++i) hundred.push_back(static_cast<double>(i));
    check(Percentile95(hundred) == 95.0 && Percentile95({5.0, 9.0, 1.0}) == 9.0, "nearest-rank 95th percentile");
    std::mt19937 orderRng(7u);
    std::vector<int> order = {0, 1, 2, 3};
    int last = -1, adjacent = 0;
    for (int r = 0; r < 200; ++r) {
        const int before = last;
        if (!OrderRound(orderRng, order, last)) ++adjacent;
        if (order.front() == before) ++adjacent;
        for (std::size_t i = 1; i < order.size(); ++i) adjacent += order[i] == order[i - 1] ? 1 : 0;
    }
    check(adjacent == 0, "the order rule never times an arm twice in a row");
    // The paired order: the control arms 1 and 2 side by side in every round, pa first on alternate rounds.
    std::mt19937 pairRng(11u);
    std::vector<int> pairOrder = {0, 1, 2, 3, 4};
    int pairLast = -1, apart = 0, firstCount = 0, pairRepeats = 0;
    for (int r = 0; r < 200; ++r) {
        const int before = pairLast;
        for (int i = 0; i < 5; ++i) pairOrder[static_cast<std::size_t>(i)] = i;
        if (!PairedRoundOrder(pairRng, pairOrder, 1, 2, (r & 1) == 0, pairLast)) ++apart;
        if (pairOrder.front() == before) ++pairRepeats;
        int at1 = -1, at2 = -1;
        for (int i = 0; i < 5; ++i) {
            if (pairOrder[static_cast<std::size_t>(i)] == 1) at1 = i;
            if (pairOrder[static_cast<std::size_t>(i)] == 2) at2 = i;
        }
        if (std::abs(at1 - at2) != 1) ++apart;
        if ((r & 1) == 0 ? at1 > at2 : at1 < at2) ++firstCount;
    }
    check(apart == 0 && pairRepeats == 0 && firstCount == 0, "the paired order keeps the control pair adjacent and alternating");

    // 10. The box tree walk equals the flat loop: the same ranges on the 12-group scene from several eyes, and on random
    // scenes (valid boxes plus inverted ones, which the walk tests alone) from random frusta.
    auto same = [](int na, const int* fa2, const int* ca2, int nb, const int* fb2, const int* cb2) {
        if (na != nb) return false;
        for (int r = 0; r < na; ++r) {
            if (fa2[r] != fb2[r] || ca2[r] != cb2[r]) return false;
        }
        return true;
    };
    BoxTree tree;
    BuildBoxTree(boxes.data(), kGroups, tree);
    std::vector<int> stackScratch, keptScratch;
    bool sceneSame = true;
    const float* eyes[4] = {px, nz, outside, diag};
    for (const float* e : eyes) {
        const int nf = PickFrustum(scene, e, fa.data(), ca.data());
        const int nt = PickTree(scene, tree, e, fb.data(), cb.data(), stackScratch, keptScratch);
        sceneSame = sceneSame && same(nf, fa.data(), ca.data(), nt, fb.data(), cb.data());
    }
    check(sceneSame, "PickTree gives PickFrustum's ranges on the 12-group scene");
    {
        constexpr int kRandGroups = 3000;
        std::vector<float> rb(6 * kRandGroups);
        std::vector<int> rf(kRandGroups), rc(kRandGroups), tf(kRandGroups), tc(kRandGroups), ff(kRandGroups), fc(kRandGroups);
        std::uniform_real_distribution<float> place(-4.0f, 4.0f), extent(0.01f, 0.9f);
        for (int g = 0; g < kRandGroups; ++g) {
            for (int k = 0; k < 3; ++k) {
                rb[6 * g + k] = place(rng);
                rb[6 * g + 3 + k] = rb[6 * g + k] + extent(rng);
            }
            if (g % 97 == 0) { // an inverted box (an index with no triangles): the flat test keeps none of them
                rb[6 * g + 3] = rb[6 * g] - 1.0f;
            }
            rf[g] = 6 * g;
            rc[g] = 6;
        }
        Scene rs;
        rs.groups = kRandGroups;
        rs.boxes = rb.data();
        rs.groupFirst = rf.data();
        rs.groupCount = rc.data();
        rs.fovyDeg = 30.0f;
        rs.nearD = 0.05f;
        rs.farD = 40.0f;
        BoxTree rt;
        BuildBoxTree(rb.data(), kRandGroups, rt);
        int mismatches = 0, frusta = 0, prunedFrusta = 0;
        for (int e = 0; e < 120; ++e) {
            const float re[3] = {place(rng) * 1.5f, place(rng) * 1.5f, place(rng) * 1.5f};
            if (!(re[0] * re[0] + re[1] * re[1] + re[2] * re[2] > 0.5f)) continue;
            ++frusta;
            const int nf = PickFrustum(rs, re, ff.data(), fc.data()); // outputs apart from the scene's own arrays
            const int nt = PickTree(rs, rt, re, tf.data(), tc.data(), stackScratch, keptScratch);
            if (!same(nf, ff.data(), fc.data(), nt, tf.data(), tc.data())) ++mismatches;
            prunedFrusta += nt < kRandGroups / 2 ? 1 : 0;
        }
        check(frusta >= 100, "the random frusta are usable");
        check(mismatches == 0, "PickTree gives PickFrustum's ranges on 3000 random boxes from random frusta");
        check(prunedFrusta > 0 && rt.nodes.size() > 1, "the random frusta prune some of the box tree");
    }
    TunedSelfCheck(failed);
    if (failed) return kExitUsage;
    std::printf("%s self-check ok\n", kTag);
    return kExitOk;
}

// ---- cells (no window) ----------------------------------------------------------------------------------------------------

int RunCells(const Args& args) {
    std::string lightsPath, rigText, radiusText, binsText, edgesText, outPath;
    if (!Need(args, "--lights", lightsPath) || !Need(args, "--rig", rigText) || !Need(args, "--radius", radiusText) ||
        !Need(args, "--dir-bins", binsText) || !Need(args, "--shell-edges", edgesText) || !Need(args, "--out", outPath)) {
        return kExitUsage;
    }
    Table t;
    if (!ParseVec3(rigText, t.rig) || !ParseFloats(edgesText, t.edges) || t.edges.size() < 2) {
        std::fprintf(stderr, "%s --rig must be x,y,z and --shell-edges at least two ascending ratios\n", kTag);
        return kExitUsage;
    }
    t.radius = std::strtof(radiusText.c_str(), nullptr);
    const int bins = std::atoi(binsText.c_str());
    bool ascending = t.edges.front() > 0.0f;
    for (std::size_t i = 0; i + 1 < t.edges.size(); ++i) ascending = ascending && t.edges[i + 1] > t.edges[i];
    if (!(t.radius > 0.0f) || bins <= 0 || bins > 4096 || !ascending) {
        std::fprintf(stderr, "%s bad --radius, --dir-bins or --shell-edges\n", kTag);
        return kExitUsage;
    }
    t.dirBins = static_cast<std::uint32_t>(bins);
    t.shellBins = static_cast<std::uint32_t>(t.edges.size() - 1);
    std::string error;
    const std::vector<Light> lights = ReadLights(lightsPath, error);
    if (lights.empty()) {
        std::fprintf(stderr, "%s %s\n", kTag, error.empty() ? "no light poses" : error.c_str());
        return kExitUsage;
    }
    std::vector<std::int32_t> cells(lights.size());
    std::size_t misses = 0;
    for (std::size_t i = 0; i < lights.size(); ++i) {
        cells[i] = static_cast<std::int32_t>(CellOf(t, lights[i].eye));
        misses += cells[i] < 0 ? 1u : 0u;
    }
    if (!WriteBytes(outPath, cells.data(), cells.size() * sizeof(std::int32_t))) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, outPath.c_str());
        return kExitWrite;
    }
    std::printf("%s cells: %zu poses, %zu outside the table, %zu cells\n", kTag, lights.size(), misses, t.Cells());
    return kExitOk;
}

// ---- the shared flags of labels and draw ----------------------------------------------------------------------------------

struct PassArgs {
    std::string meshPath, groupPath, lightsPath, outPrefix;
    float rig[3] = {0.0f, 0.0f, 0.0f};
    float fovy = 30.0f;
    float nearD = 0.1f;
    float farD = 100.0f;
    int map = 1024;
};

bool ReadPassArgs(const Args& args, PassArgs& p) {
    std::string rigText, fovyText, mapText, nearText, farText;
    if (!Need(args, "--mesh", p.meshPath) || !Need(args, "--group-of", p.groupPath) || !Need(args, "--lights", p.lightsPath) ||
        !Need(args, "--rig", rigText) || !Need(args, "--fovy", fovyText) || !Need(args, "--map", mapText) ||
        !Need(args, "--near", nearText) || !Need(args, "--far", farText) || !Need(args, "--out", p.outPrefix)) {
        return false;
    }
    if (!ParseVec3(rigText, p.rig)) {
        std::fprintf(stderr, "%s --rig must be x,y,z\n", kTag);
        return false;
    }
    p.fovy = std::strtof(fovyText.c_str(), nullptr);
    p.map = std::atoi(mapText.c_str());
    p.nearD = std::strtof(nearText.c_str(), nullptr);
    p.farD = std::strtof(farText.c_str(), nullptr);
    if (p.map <= 0 || !(p.fovy > 0.0f) || !(p.nearD > 0.0f) || !(p.farD > p.nearD)) {
        std::fprintf(stderr, "%s bad --map, --fovy, --near or --far\n", kTag);
        return false;
    }
    return true;
}

// ---- labels ---------------------------------------------------------------------------------------------------------------

int RunLabels(const Args& args) {
    PassArgs p;
    if (!ReadPassArgs(args, p)) return kExitUsage;
    std::string error;
    const std::vector<Light> lights = ReadLights(p.lightsPath, error);
    if (lights.empty()) {
        std::fprintf(stderr, "%s %s\n", kTag, error.empty() ? "no light poses" : error.c_str());
        return kExitUsage;
    }
    MeshGroups mesh;
    if (!LoadMeshGroups(p.meshPath, p.groupPath, mesh, error)) {
        std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
        return kExitUsage;
    }
    const int groups = mesh.groups;
    const std::string outPath = p.outPrefix + "_visible.bin";
    std::ofstream out(outPath, std::ios::binary);
    if (!out) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, outPath.c_str());
        return kExitWrite;
    }

    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    SetTraceLogLevel(LOG_WARNING);
    InitWindow(p.map, p.map, "nosp_x162_labels");
    int status = kExitOk;
    double loopSeconds = 0.0;
    {
        GlQueryApi queries;
        GlBufferApi buffers;
        ShaderRefs sh;
        GpuRangeBuffer buffer;
        if (!LoadGlQueryApi(queries, error) || !LoadGlBufferApi(buffers, error) || !LoadShader162(sh, error) ||
            !buffer.Create(buffers, mesh.vertices.data(), mesh.vertices.size(), error)) {
            std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
            status = kExitUsage;
        } else {
            std::vector<unsigned int> ids(static_cast<std::size_t>(groups), 0u);
            queries.genQueries(groups, ids.data());
            RenderTexture2D shadow = LoadRenderTexture(p.map, p.map);
            const int wholeFirst = 0, wholeCount = 3 * mesh.triangles;
            std::vector<std::uint8_t> row(static_cast<std::size_t>(groups), 0);
            const auto loopStart = Clock::now();
            for (const Light& light : lights) {
                Frustum f;
                if (!MakeFrustum(light.eye, p.rig, p.fovy, p.nearD, p.farD, f)) {
                    std::fprintf(stderr, "%s pose %d: degenerate aim\n", kTag, light.pose);
                    status = kExitUsage;
                    break;
                }
                BeginShadowPass(shadow, f, p.fovy, sh);
                buffer.Bind();
                buffer.MultiDrawBound(&wholeFirst, &wholeCount, 1); // the depth prepass: every group
                rlDisableDepthMask();
                for (int g = 0; g < groups; ++g) {
                    if (mesh.groupCount[static_cast<std::size_t>(g)] == 0) continue;
                    queries.beginQuery(kGlSamplesPassed, ids[static_cast<std::size_t>(g)]);
                    buffer.MultiDrawBound(&mesh.groupFirst[static_cast<std::size_t>(g)],
                                          &mesh.groupCount[static_cast<std::size_t>(g)], 1);
                    queries.endQuery(kGlSamplesPassed);
                }
                rlEnableDepthMask();
                buffer.Unbind();
                EndShadowPass();
                GlFinish();
                for (int g = 0; g < groups; ++g) {
                    std::uint64_t samples = 0;
                    if (mesh.groupCount[static_cast<std::size_t>(g)] != 0) {
                        queries.getQueryObjectui64v(ids[static_cast<std::size_t>(g)], kGlQueryResult, &samples);
                    }
                    row[static_cast<std::size_t>(g)] = samples > 0 ? 1 : 0;
                }
                out.write(reinterpret_cast<const char*>(row.data()), static_cast<std::streamsize>(row.size()));
                if (!out) {
                    status = kExitWrite;
                    break;
                }
            }
            loopSeconds = std::chrono::duration<double>(Clock::now() - loopStart).count();
            queries.deleteQueries(groups, ids.data());
            UnloadRenderTexture(shadow);
        }
    } // the buffer is released while the window (and its context) is still open
    CloseWindow();
    out.close();
    if (status == kExitOk) {
        std::printf("%s wrote %s (%zu poses, %d groups)\n", kTag, outPath.c_str(), lights.size(), groups);
        std::printf("%s labels loop_seconds=%.6f poses=%zu groups=%d pairs=%zu\n", kTag, loopSeconds, lights.size(), groups,
                    lights.size() * static_cast<std::size_t>(groups));
    }
    return status;
}

// ---- trees (no window, not timed) -------------------------------------------------------------------------------------------

// The box tree walk against the flat loop on every light pose of one mesh: the same ranges, or the pose is named.
int RunTrees(const Args& args) {
    PassArgs p;
    if (!ReadPassArgs(args, p)) return kExitUsage;
    std::string error;
    const std::vector<Light> lights = ReadLights(p.lightsPath, error);
    if (lights.empty()) {
        std::fprintf(stderr, "%s %s\n", kTag, error.empty() ? "no light poses" : error.c_str());
        return kExitUsage;
    }
    MeshGroups mesh;
    if (!LoadMeshGroups(p.meshPath, p.groupPath, mesh, error)) {
        std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
        return kExitUsage;
    }
    const Scene scene = mesh.AsScene(p.rig, p.fovy, p.nearD, p.farD);
    const std::size_t n = static_cast<std::size_t>(std::max(mesh.groups, 1));
    BoxTree tree;
    BuildBoxTree(scene.boxes, scene.groups, tree);
    std::vector<int> ff(n), fc(n), tf(n), tc(n), stack, kept;
    stack.reserve(tree.nodes.size() + 2);
    kept.reserve(n);
    long long same = 0, differ = 0, flatRanges = 0;
    for (const Light& light : lights) {
        const int nf = PickFrustum(scene, light.eye, ff.data(), fc.data());
        const int nt = PickTree(scene, tree, light.eye, tf.data(), tc.data(), stack, kept);
        flatRanges += nf;
        const bool eq = nf == nt && std::equal(ff.begin(), ff.begin() + nf, tf.begin()) &&
                        std::equal(fc.begin(), fc.begin() + nf, tc.begin());
        if (eq) {
            ++same;
        } else {
            ++differ;
            std::fprintf(stderr, "%s pose %d: the box tree keeps other ranges (flat %d, tree %d)\n", kTag, light.pose, nf, nt);
        }
    }
    std::printf("%s trees: %zu poses, the box tree equals the flat loop on %lld poses, differs on %lld; %zu tree nodes, %zu loose "
                "groups, %.1f flat ranges per pose\n",
                kTag, lights.size(), same, differ, tree.nodes.size(), tree.loose.size(),
                static_cast<double>(flatRanges) / static_cast<double>(lights.size()));
    return differ == 0 ? kExitOk : kExitUsage;
}

// ---- draw -------------------------------------------------------------------------------------------------------------------

int RunDraw(const Args& args) {
    PassArgs p;
    std::string drawsText, warmupText, repeatsText, orderText;
    if (!ReadPassArgs(args, p) || !Need(args, "--draws", drawsText) || !Need(args, "--warmup", warmupText) ||
        !Need(args, "--repeats", repeatsText) || !Need(args, "--order-seed", orderText)) {
        return kExitUsage;
    }
    const int draws = std::atoi(drawsText.c_str());
    const int warmup = std::atoi(warmupText.c_str());
    const int repeats = std::atoi(repeatsText.c_str());
    const unsigned orderSeed = static_cast<unsigned>(std::strtoul(orderText.c_str(), nullptr, 10));
    const bool allowBattery = args.count("--allow-battery") > 0;
    if (draws <= 0 || repeats <= 0 || warmup < 0) {
        std::fprintf(stderr, "%s bad --draws, --repeats or --warmup\n", kTag);
        return kExitUsage;
    }

    // Power first: a laptop on battery throttles, so nothing is timed (and no window opened) unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time; plug in or pass --allow-battery\n", kTag,
                     powerStart == 0 ? "on battery" : "unknown");
        return kExitPower;
    }

    std::string error;
    const std::vector<Light> lights = ReadLights(p.lightsPath, error);
    if (lights.empty()) {
        std::fprintf(stderr, "%s %s\n", kTag, error.empty() ? "no light poses" : error.c_str());
        return kExitUsage;
    }
    MeshGroups mesh;
    if (!LoadMeshGroups(p.meshPath, p.groupPath, mesh, error)) {
        std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
        return kExitUsage;
    }
    const int groups = mesh.groups;
    const Scene scene = mesh.AsScene(p.rig, p.fovy, p.nearD, p.farD);

    std::vector<Arm> arms;
    const auto armSpecs = args.count("--arm") ? args.at("--arm") : std::vector<std::string>{};
    for (const std::string& spec : armSpecs) {
        const std::size_t eq = spec.find('=');
        if (eq == std::string::npos || eq == 0) {
            std::fprintf(stderr, "%s --arm must be NAME=KIND, got %s\n", kTag, spec.c_str());
            return kExitUsage;
        }
        Arm a;
        a.name = spec.substr(0, eq);
        const std::string kind = spec.substr(eq + 1);
        for (const Arm& other : arms) {
            if (other.name == a.name) {
                std::fprintf(stderr, "%s arm %s is named twice\n", kTag, a.name.c_str());
                return kExitUsage;
            }
        }
        if (kind == "full") {
            a.kind = ArmKind::Full;
        } else if (kind == "frustum_tuned") {
            a.kind = ArmKind::FrustumTuned;
        } else if (kind == "frustum_tuned_b") {
            a.kind = ArmKind::FrustumTunedB;
        } else if (kind == "frustum") {
            a.kind = ArmKind::Frustum;
        } else if (kind == "frustum_tree") {
            a.kind = ArmKind::FrustumTree;
        } else if (kind.rfind("table:", 0) == 0) { // the path is the rest of the spec (it may hold a colon on Windows)
            a.kind = ArmKind::TableTuned;
            std::vector<std::uint8_t> bytes;
            if (!ReadBytes(kind.substr(6), bytes) || !ParseTable(bytes, a.table, error)) {
                std::fprintf(stderr, "%s arm %s: cannot read table %s (%s)\n", kTag, a.name.c_str(), kind.substr(6).c_str(),
                             error.c_str());
                return kExitUsage;
            }
            if (a.table.groups != static_cast<std::uint32_t>(groups)) {
                std::fprintf(stderr, "%s arm %s: the table has %u groups, the mesh %d\n", kTag, a.name.c_str(), a.table.groups,
                             groups);
                return kExitUsage;
            }
        } else if (kind.rfind("mask:", 0) == 0) {
            a.kind = ArmKind::Mask;
            if (!ReadBytes(kind.substr(5), a.mask) || a.mask.size() != lights.size() * static_cast<std::size_t>(groups)) {
                std::fprintf(stderr, "%s arm %s: mask %s is not %zu poses x %d groups\n", kTag, a.name.c_str(),
                             kind.substr(5).c_str(), lights.size(), groups);
                return kExitUsage;
            }
        } else {
            std::fprintf(stderr, "%s unknown arm kind %s\n", kTag, kind.c_str());
            return kExitUsage;
        }
        a.first.assign(static_cast<std::size_t>(std::max(groups, 1)), 0);
        a.count.assign(static_cast<std::size_t>(std::max(groups, 1)), 0);
        if (Decides(a.kind)) a.keep.assign(lights.size() * static_cast<std::size_t>(groups), 0);
        arms.push_back(std::move(a));
    }
    if (arms.size() < 2) {
        std::fprintf(stderr, "%s at least two --arm are needed (the order rule keeps one arm's slots apart)\n", kTag);
        return kExitUsage;
    }
    bool tunedArms = false;
    for (Arm& a : arms) {
        if (a.kind == ArmKind::FrustumTree) {
            BuildBoxTree(scene.boxes, groups, a.tree); // once per mesh, outside every timed region
            a.treeKept.reserve(static_cast<std::size_t>(std::max(groups, 1)));
            a.treeStack.reserve(a.tree.nodes.size() + 2);
        }
        if (a.kind == ArmKind::FrustumTuned || a.kind == ArmKind::FrustumTunedB || a.kind == ArmKind::TableTuned) {
            tunedArms = true;
            SizeScratch(a.scratch, groups);
        }
    }
    if (tunedArms && !Avx2Usable()) {
        std::fprintf(stderr, "%s the tuned arms need AVX2, which this processor or OS does not run\n", kTag);
        return kExitUsage;
    }
    BoxSoA soa; // the tuned kernels' boxes: centre and half extent, once per mesh
    BuildBoxSoA(scene.boxes, groups, soa);
    const int armCount = static_cast<int>(arms.size());
    const std::string outPath = p.outPrefix + "_shadow.csv";
    {
        std::ofstream probe(outPath, std::ios::app);
        if (!probe) {
            std::fprintf(stderr, "%s cannot write %s\n", kTag, outPath.c_str());
            return kExitWrite;
        }
    }

    struct Row {
        int pose;
        int arm;
        int casters;
        int keptTriangles;
        int ranges;
        int hit;
        int cell;
        double gpuMedian, gpuMin, pickMedian, pickP95, submitMedian;
    };
    std::vector<Row> rows;
    rows.reserve(lights.size() * arms.size());
    std::string renderer = "unknown", vendor = "unknown";
    long long adjacent = 0;
    // The A/A control pair (frustum_tuned, frustum_tuned_b), side by side in every round; pairSplit counts the rounds where
    // they are not.
    int controlA = -1, controlB = -1;
    for (int a = 0; a < armCount; ++a) {
        if (arms[static_cast<std::size_t>(a)].kind == ArmKind::FrustumTuned) controlA = a;
        if (arms[static_cast<std::size_t>(a)].kind == ArmKind::FrustumTunedB) controlB = a;
    }
    long long tunedChecked = 0;
    long long pairSplit = 0;
    long long treeChecked = 0;
    double drawLoopSeconds = 0.0;
    long long pickChecksum = 0;
    int status = kExitOk;

    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    SetTraceLogLevel(LOG_WARNING);
    InitWindow(p.map, p.map, "nosp_x162_shadow_table");
    {
        renderer = GlString(kGlRenderer);
        vendor = GlString(kGlVendor);
        GlBufferApi buffers;
        ShaderRefs sh;
        GpuDrawTimer timer;
        GpuRangeBuffer bufferA, bufferB; // A: every arm but frustum_tuned_b; B: frustum_tuned_b's own upload (the A/A control)
        const std::size_t slots = static_cast<std::size_t>(repeats) * arms.size();
        if (!LoadGlBufferApi(buffers, error) || !LoadShader162(sh, error) || !timer.Init(slots, error) ||
            !bufferA.Create(buffers, mesh.vertices.data(), mesh.vertices.size(), error) ||
            !bufferB.Create(buffers, mesh.vertices.data(), mesh.vertices.size(), error)) {
            std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
            status = kExitUsage;
        } else {
            RenderTexture2D shadow = LoadRenderTexture(p.map, p.map);
            std::mt19937 rng(orderSeed);
            std::vector<double> pickNs(slots, 0.0), submitNs(slots, 0.0);
            std::vector<int> scalarFirst(static_cast<std::size_t>(std::max(groups, 1)), 0);
            std::vector<int> scalarCount(static_cast<std::size_t>(std::max(groups, 1)), 0);
            std::vector<int> order(arms.size());
            std::vector<std::uint8_t> keepRow(static_cast<std::size_t>(std::max(groups, 1)), 0);
            int last = -1;
            const auto loopStart = Clock::now();
            for (const Light& light : lights) {
                Frustum frustum;
                if (!MakeFrustum(light.eye, p.rig, p.fovy, p.nearD, p.farD, frustum)) {
                    std::fprintf(stderr, "%s pose %d: degenerate aim\n", kTag, light.pose);
                    status = kExitUsage;
                    break;
                }
                // The record of this pose (outside every timed region): what each arm draws.
                std::vector<int> casters(arms.size(), groups), keptTris(arms.size(), mesh.triangles);
                for (int a = 0; a < armCount; ++a) {
                    Arm& arm = arms[static_cast<std::size_t>(a)];
                    if (!Decides(arm.kind)) {
                        arm.first[0] = 0;
                        arm.count[0] = 3 * mesh.triangles;
                        arm.ranges = 1;
                        continue;
                    }
                    arm.ranges = RunPick(arm, scene, soa, light.eye, light.pose);
                    if (!RangesToMask(scene, arm.first.data(), arm.count.data(), arm.ranges, keepRow.data())) {
                        std::fprintf(stderr, "%s pose %d arm %s: ranges off the group boundaries\n", kTag, light.pose,
                                     arm.name.c_str());
                        status = kExitUsage;
                        break;
                    }
                    int kept = 0, vertices = 0;
                    for (int g = 0; g < groups; ++g) kept += keepRow[static_cast<std::size_t>(g)] ? 1 : 0;
                    for (int r = 0; r < arm.ranges; ++r) vertices += arm.count[static_cast<std::size_t>(r)];
                    casters[static_cast<std::size_t>(a)] = kept;
                    keptTris[static_cast<std::size_t>(a)] = vertices / 3;
                    std::copy(keepRow.begin(), keepRow.begin() + groups,
                              arm.keep.begin() + static_cast<std::ptrdiff_t>(light.pose) * groups);
                }
                if (status != kExitOk) break;
                {
                    // The box tree must keep exactly the flat loop's ranges on this pose (the same ranges, not only the set).
                    int flat = -1, tree = -1;
                    for (int a = 0; a < armCount; ++a) {
                        if (arms[static_cast<std::size_t>(a)].kind == ArmKind::Frustum && flat < 0) flat = a;
                        if (arms[static_cast<std::size_t>(a)].kind == ArmKind::FrustumTree && tree < 0) tree = a;
                    }
                    if (flat >= 0 && tree >= 0) {
                        const Arm& A = arms[static_cast<std::size_t>(flat)];
                        const Arm& B = arms[static_cast<std::size_t>(tree)];
                        const bool same = A.ranges == B.ranges &&
                                          std::equal(A.first.begin(), A.first.begin() + A.ranges, B.first.begin()) &&
                                          std::equal(A.count.begin(), A.count.begin() + A.ranges, B.count.begin());
                        if (!same) {
                            std::fprintf(stderr, "%s pose %d: the box tree keeps other ranges than the flat loop\n", kTag,
                                         light.pose);
                            status = kExitUsage;
                            break;
                        }
                        ++treeChecked;
                    }
                }
                if (status != kExitOk) break;
                {
                    // The tuned kernels must keep the same boxes: each tuned arm's AVX2 ranges against its scalar ranges.
                    for (int a = 0; a < armCount && status == kExitOk; ++a) {
                        Arm& arm = arms[static_cast<std::size_t>(a)];
                        if (arm.kind != ArmKind::FrustumTuned && arm.kind != ArmKind::FrustumTunedB && arm.kind != ArmKind::TableTuned) {
                            continue;
                        }
                        const int nScalar = RunPickTunedScalar(arm, scene, soa, light.eye, scalarFirst.data(), scalarCount.data());
                        const bool same = nScalar == arm.ranges &&
                                          std::equal(scalarFirst.begin(), scalarFirst.begin() + nScalar, arm.first.begin()) &&
                                          std::equal(scalarCount.begin(), scalarCount.begin() + nScalar, arm.count.begin());
                        if (!same) {
                            std::fprintf(stderr, "%s pose %d arm %s: the AVX2 kernel keeps other ranges than the scalar one\n",
                                         kTag, light.pose, arm.name.c_str());
                            status = kExitUsage;
                            break;
                        }
                        ++tunedChecked;
                    }
                }
                if (status != kExitOk) break;

                volatile float eyeFeed[3] = {light.eye[0], light.eye[1], light.eye[2]};
                for (int r = 0; r < warmup + repeats; ++r) {
                    for (int i = 0; i < armCount; ++i) order[static_cast<std::size_t>(i)] = i;
                    const int before = last;
                    const bool paired = controlA >= 0 && controlB >= 0;
                    const bool drawn = paired ? PairedRoundOrder(rng, order, controlA, controlB, (r & 1) == 0, last)
                                              : OrderRound(rng, order, last);
                    if (!drawn) {
                        std::fprintf(stderr, "%s order rule: no order without a repeat in 10000 shuffles\n", kTag);
                        status = kExitUsage;
                        break;
                    }
                    if (order.front() == before) ++adjacent;
                    for (std::size_t i = 1; i < order.size(); ++i) adjacent += order[i] == order[i - 1] ? 1 : 0;
                    if (paired) {
                        // the control pair must be side by side: a split round is counted, never timed differently
                        int at1 = -1, at2 = -1;
                        for (int i = 0; i < armCount; ++i) {
                            if (order[static_cast<std::size_t>(i)] == controlA) at1 = i;
                            if (order[static_cast<std::size_t>(i)] == controlB) at2 = i;
                        }
                        if (std::abs(at1 - at2) != 1) ++pairSplit;
                    }
                    for (int a : order) {
                        Arm& arm = arms[static_cast<std::size_t>(a)];
                        const bool timed = r >= warmup;
                        const std::size_t slot = static_cast<std::size_t>(r - warmup) * arms.size() + static_cast<std::size_t>(a);
                                        const GpuRangeBuffer& buffer = arm.kind == ArmKind::FrustumTunedB ? bufferB : bufferA;
                        BeginShadowPass(shadow, frustum, p.fovy, sh); // clear, matrices, shader: outside the timed phases
                        buffer.Bind();
                        // Phase 1, the decisions: D whole per-frame decisions on the CPU.
                        int n = arm.ranges;
                        double pick = 0.0;
                        if (Decides(arm.kind)) {
                            const auto t0 = Clock::now();
                            for (int d = 0; d < draws; ++d) {
                                const float eye[3] = {eyeFeed[0], eyeFeed[1], eyeFeed[2]};
                                n = RunPick(arm, scene, soa, eye, light.pose);
                                pickChecksum += n;
                            }
                            const auto t1 = Clock::now();
                            pick = std::chrono::duration<double, std::nano>(t1 - t0).count();
                        }
                        // Phase 2, the passes: D multi-draws of the ranges inside one GPU query; the CPU side is the hand-off.
                        if (timed) timer.Begin(slot);
                        const auto c0 = Clock::now();
                        if (n > 0) {
                            for (int d = 0; d < draws; ++d) buffer.MultiDrawBound(arm.first.data(), arm.count.data(), n);
                        }
                        const auto c1 = Clock::now();
                        if (timed) {
                            timer.End();
                            pickNs[slot] = pick;
                            submitNs[slot] = std::chrono::duration<double, std::nano>(c1 - c0).count();
                        }
                        buffer.Unbind();
                        EndShadowPass();
                    }
                }
                if (status != kExitOk) break;
                GlFinish();

                const double perFrame = 1.0 / static_cast<double>(draws);
                for (int a = 0; a < armCount; ++a) {
                    std::vector<double> gpu, pick, submit;
                    for (int round = 0; round < repeats; ++round) {
                        const std::size_t slot = static_cast<std::size_t>(round) * arms.size() + static_cast<std::size_t>(a);
                        gpu.push_back(static_cast<double>(timer.Elapsed(slot)) * perFrame);
                        pick.push_back(pickNs[slot] * perFrame);
                        submit.push_back(submitNs[slot] * perFrame);
                    }
                    const Arm& arm = arms[static_cast<std::size_t>(a)];
                    rows.push_back(Row{light.pose, a, casters[static_cast<std::size_t>(a)], keptTris[static_cast<std::size_t>(a)],
                                       arm.ranges, arm.kind == ArmKind::TableTuned && arm.hit ? 1 : 0,
                                       arm.kind == ArmKind::TableTuned ? arm.cell : -1, Median(gpu),
                                       *std::min_element(gpu.begin(), gpu.end()), Median(pick), Percentile95(pick),
                                       Median(submit)});
                }
            }
            drawLoopSeconds = std::chrono::duration<double>(Clock::now() - loopStart).count();
            UnloadRenderTexture(shadow);
        }
    } // the timer and the buffers are released while the window (and its context) is still open
    const int powerEnd = nosp::tools::AcLineStatus();
    CloseWindow();
    if (status != kExitOk) return status;

    for (const Arm& arm : arms) {
        if (!Decides(arm.kind)) continue;
        const std::string keepPath = p.outPrefix + "_keep_" + arm.name + ".bin";
        if (!WriteBytes(keepPath, arm.keep.data(), arm.keep.size())) {
            std::fprintf(stderr, "%s cannot write %s\n", kTag, keepPath.c_str());
            return kExitWrite;
        }
    }
    std::ofstream out(outPath);
    if (!out) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, outPath.c_str());
        return kExitWrite;
    }
    out << "# tool=nosp_x162_shadow_table\n";
    out << "# renderer=" << renderer << "\n";
    out << "# vendor=" << vendor << "\n";
    out << "# power_start=" << powerStart << "\n";
    out << "# power_end=" << powerEnd << "\n";
    out << "# allow_battery=" << (allowBattery ? 1 : 0) << "\n";
    out << "# adjacent_same_mesh=" << adjacent << "\n";
    out << "# control_pair_split_rounds=" << pairSplit << "\n";
    out << "# order_seed=" << orderSeed << "\n";
    out << "# warmup=" << warmup << "\n";
    out << "# repeats=" << repeats << "\n";
    out << "# draws=" << draws << "\n";
    out << "# ns_per=frame\n";
    out << "# map=" << p.map << "\n";
    out << "# fovy=" << p.fovy << "\n";
    out << "# near=" << p.nearD << "\n";
    out << "# far=" << p.farD << "\n";
    out << "# poses=" << lights.size() << "\n";
    out << "# groups=" << groups << "\n";
    out << "# triangles=" << mesh.triangles << "\n";
    out << "# pick_checksum=" << pickChecksum << "\n";
    out << "# discrete_exports=" << kDiscreteExportsCompiled << "\n";
    out << "# timed_kernel=" << (tunedArms ? "avx2" : "none") << "\n";
    out << "# tuned_scalar_checked=" << tunedChecked << "\n";
    out << "# tuned_scalar_differs=0\n";
    out << "pose,arm,casters,kept_triangles,ranges,hit,cell,gpu_ns_median,gpu_ns_min,pick_ns_median,pick_ns_p95,"
           "submit_ns_median\n";
    out.precision(9);
    for (const Row& r : rows) {
        out << r.pose << ',' << arms[static_cast<std::size_t>(r.arm)].name << ',' << r.casters << ',' << r.keptTriangles << ','
            << r.ranges << ',' << r.hit << ',' << r.cell << ',' << r.gpuMedian << ',' << r.gpuMin << ',' << r.pickMedian << ','
            << r.pickP95 << ',' << r.submitMedian << '\n';
    }
    out.close();
    if (!out) return kExitWrite;
    std::printf("%s wrote %s (%zu poses, %d arms, renderer %s)\n", kTag, outPath.c_str(), lights.size(), armCount,
                renderer.c_str());
    std::printf("%s box tree equals the flat loop on %lld poses, differs on 0\n", kTag, treeChecked);
    std::printf("%s tuned AVX2 equals the tuned scalar kernel on %lld arm-poses, differs on 0\n", kTag, tunedChecked);
    std::printf("%s draw loop_seconds=%.6f poses=%zu arms=%d triangles=%d draws=%d warmup=%d repeats=%d\n", kTag,
                drawLoopSeconds, lights.size(), armCount, mesh.triangles, draws, warmup, repeats);
    return kExitOk;
}

} // namespace

int main(int argc, char** argv) {
    Args args;
    for (int i = 1; i < argc; ++i) {
        const std::string key = argv[i];
        if (key == "--self-check" || key == "--allow-battery") {
            args[key] = {"1"};
            continue;
        }
        if (key.rfind("--", 0) != 0 || i + 1 >= argc) {
            std::fprintf(stderr, "%s usage: %s\n", kTag, key.c_str());
            return kExitUsage;
        }
        args[key].push_back(argv[++i]);
    }
    if (args.count("--self-check")) return SelfCheck();
    const std::string mode = args.count("--mode") ? args["--mode"].back() : std::string("draw");
    if (mode == "cells") return RunCells(args);
    if (mode == "labels") return RunLabels(args);
    if (mode == "trees") return RunTrees(args);
    if (mode == "draw") return RunDraw(args);
    std::fprintf(stderr, "%s unknown --mode %s\n", kTag, mode.c_str());
    return kExitUsage;
}
