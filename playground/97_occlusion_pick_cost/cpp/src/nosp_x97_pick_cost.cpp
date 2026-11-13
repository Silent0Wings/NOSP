// nosp_x97_pick_cost - idea 97 (occlusion pick cost): CPU time of the per-view pick of idea 79's buckets, single thread.
// Plan: .ignore/implementation/plan_occlusion_pick_cost.md. Idea 92's tool, copied, with the GPU timer query replaced by a
// CPU timing of the pick. Geometry (buckets, groups, back-face and group removal, ball veto): idea 79's sources, compiled
// by path, never copied.
//
//   nosp_x97_pick_cost --self-check
//   nosp_x97_pick_cost [--mesh OBJ] --target x,y,z --shell-distances a,b,c --directions N --max-group N --margin X
//                        --poses CSV --view-rows FILE --out PREFIX --width 1024 --height 1024 --fovy F
//                        --warmup W --repeats R --picks N --order-seed S --arm NAME=backface --arm NAME=net:MASKPATH
//                        [--no-discrete] [--allow-battery]
//
// Writes PREFIX_pick.csv (columns view,entry,arm,kept_triangles,median_ns,min_ns) and PREFIX_upload.csv (columns
// entry,arm,kept_triangles,upload_ns). median_ns and min_ns are PER PICK: the steady_clock time of the N = --picks
// consecutive picks, divided by N. Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power
// without --allow-battery.
//
// A pick finds the view's bucket entry from the camera position, then binds the kept mesh of one unit. The units are full
// and full_b (two separate uploads of the full mesh: the A/A control), then each --arm. Each unit is timed once per round.
// Round order: idea 80's rule, one std::mt19937 stream seeded by --order-seed, redrawn until no unit is timed twice in a
// row, including across rounds.
//
// --no-discrete only records the request in the header. The discrete-GPU exports are compiled in (NOSP_X97_DISCRETE_EXPORTS,
// set by CMake), and the driver reads them when the exe starts, so this binary cannot drop them at run time. The renderer
// line of the header is the record of which GPU drew.

#include "x79_contract.hpp"

#include "x97_gl_timer.hpp" // GlString, GlFinish and the GL enums only; no query timer is used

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

// Hybrid-graphics hints. NvOptimusEnablement and AmdPowerXpressRequestHighPerformance are read by the NVIDIA and AMD
// drivers when the exe starts (the same exports as NeuralIndexDemo's NOSP_PREFER_DISCRETE_GPU build). They are compiled in
// only when CMake sets NOSP_X97_DISCRETE_EXPORTS to 1, which is the default.
#if !defined(NOSP_X97_DISCRETE_EXPORTS)
#define NOSP_X97_DISCRETE_EXPORTS 0
#endif
#if NOSP_X97_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

constexpr const char* kTag = "[x97_pick_cost]";
constexpr int kNoUnit = -3;          // no unit was timed before this round
constexpr int kMaxOrderDraws = 10000;
constexpr std::size_t kFullArm = std::numeric_limits<std::size_t>::max(); // armColumn of the two full units
constexpr std::uint32_t kMaxSide = 8192;

// ---- arguments -----------------------------------------------------------------------------------------

struct ArmArg {
    enum class Kind { Backface, Net };
    std::string name;
    Kind kind = Kind::Backface;
    std::string maskPath;                  ///< Net only
    std::vector<std::uint8_t> removeGroup; ///< Net only: entries x groups, row-major, 1 = remove the group
};

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string meshPath;
    Vector3 target{};
    std::vector<float> shells;
    std::uint32_t directions = 0;
    std::uint32_t maxGroup = 0;
    float margin = 0.0f;
    std::string posesPath;
    std::string viewRowsPath;
    std::string outPrefix;
    std::uint32_t width = 1024;
    std::uint32_t height = 1024;
    float fovy = 0.0f;
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t picks = 0; ///< N consecutive picks timed as one sample (required, >= 1)
    std::uint32_t orderSeed = 0;
    std::vector<std::string> armSpecs;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x97_pick_cost --self-check\n"
                 "       nosp_x97_pick_cost [--mesh OBJ] --target x,y,z --shell-distances a,b,c --directions N\n"
                 "                        --max-group N --margin X --poses CSV --view-rows FILE --out PREFIX\n"
                 "                        [--width W] [--height H] --fovy F --warmup W --repeats R --picks N --order-seed S\n"
                 "                        [--arm NAME=backface | --arm NAME=net:MASKPATH]... [--no-discrete]\n"
                 "                        [--allow-battery]\n"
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

bool ParseVec3(const std::string& s, Vector3& out) {
    const std::vector<std::string> parts = Split(s, ',');
    if (parts.size() != 3) return false;
    float c[3] = {};
    for (std::size_t i = 0; i < 3; ++i) {
        if (!ParseFloat(parts[i], c[i])) return false;
    }
    out.x = c[0];
    out.y = c[1];
    out.z = c[2];
    return true;
}

bool ParseShells(const std::string& s, std::vector<float>& out) {
    out.clear();
    for (const std::string& part : Split(s, ',')) {
        float d = 0.0f;
        if (!ParseFloat(part, d) || !(d > 0.0f)) return false;
        out.push_back(d);
    }
    return !out.empty();
}

bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--mesh") { a.meshPath = v; return true; }
    if (flag == "--poses") { a.posesPath = v; return true; }
    if (flag == "--view-rows") { a.viewRowsPath = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--arm") { a.armSpecs.push_back(v); return true; }
    if (flag == "--target") return ParseVec3(v, a.target) || Bad(flag, "x,y,z with three finite values");
    if (flag == "--shell-distances") return ParseShells(v, a.shells) || Bad(flag, "a,b,c positive distances");
    if (flag == "--margin") {
        float f = 0.0f;
        if (!ParseFloat(v, f) || f < 0.0f) return Bad(flag, "a finite value >= 0");
        a.margin = f;
        return true;
    }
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
    if (flag == "--directions") a.directions = u;
    else if (flag == "--max-group") a.maxGroup = u;
    else if (flag == "--repeats") a.repeats = u;
    else if (flag == "--picks") a.picks = u;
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
        "--mesh", "--target", "--shell-distances", "--directions", "--max-group", "--margin", "--poses", "--view-rows",
        "--out", "--width", "--height", "--fovy", "--warmup", "--repeats", "--picks", "--order-seed", "--arm"};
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
    for (const char* f : {"--target", "--shell-distances", "--directions", "--max-group", "--margin", "--poses",
                          "--view-rows", "--out", "--fovy", "--warmup", "--repeats", "--picks", "--order-seed"}) {
        ok = Need(a, f) && ok;
    }
    return ok;
}

// NAME=backface | NAME=net:MASKPATH. NAME is [A-Za-z0-9_.-]+ and not one of the two reserved arms (full, full_b).
bool NameIsValid(const std::string& name) {
    return !name.empty() && name != "full" && name != "full_b" &&
           std::all_of(name.begin(), name.end(), [](char c) {
               return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' ||
                      c == '-' || c == '.';
           });
}

bool ParseArmArg(const std::string& text, ArmArg& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) {
        err = "--arm needs NAME=backface or NAME=net:MASKPATH (NAME: [A-Za-z0-9_.-]+, not full or full_b): " + text;
        return false;
    }
    spec = ArmArg{};
    spec.name = text.substr(0, eq);
    const std::string kind = text.substr(eq + 1);
    if (kind == "backface") {
        spec.kind = ArmArg::Kind::Backface;
        return true;
    }
    if (kind.rfind("net:", 0) == 0) {
        spec.maskPath = kind.substr(std::string("net:").size());
        if (spec.maskPath.empty()) {
            err = "--arm " + spec.name + " net needs a mask path";
            return false;
        }
        spec.kind = ArmArg::Kind::Net;
        return true;
    }
    err = "--arm " + spec.name + ": unknown kind (use backface or net:MASKPATH)";
    return false;
}

// A mask is one byte per entry x group, row-major, each 0 or 1 (1 = remove the group), as idea 79 writes it.
bool ParseMaskBytes(const std::string& bytes, std::size_t expected, std::vector<std::uint8_t>& out, std::string& err) {
    if (bytes.size() != expected) {
        err = "mask has " + std::to_string(bytes.size()) + " bytes, expected " + std::to_string(expected);
        return false;
    }
    out.assign(bytes.size(), 0);
    for (std::size_t i = 0; i < bytes.size(); ++i) {
        const auto v = static_cast<std::uint8_t>(bytes[i]);
        if (v > 1) {
            err = "mask byte " + std::to_string(i) + " is not 0 or 1";
            return false;
        }
        out[i] = v;
    }
    return true;
}

bool ReadMaskFile(const std::string& path, std::size_t expected, std::vector<std::uint8_t>& out, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open mask " + path;
        return false;
    }
    const std::string bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (!ParseMaskBytes(bytes, expected, out, err)) {
        err = "mask " + path + ": " + err;
        return false;
    }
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

// ---- the removal plan (CPU only, before any window) ----------------------------------------------------

/// One kept mesh that can be uploaded: the full mesh (slots 0 and 1) or one arm's kept triangles of one entry.
struct Slot {
    std::string label;                 ///< the arm that first asked for this mesh
    std::int32_t entry = -1;           ///< bucket entry, -1 for the two full meshes
    std::size_t kept = 0;              ///< triangles drawn
    std::vector<std::uint8_t> removed; ///< per triangle, 1 = removed; empty for the full meshes
};

struct Plan {
    std::vector<Slot> slots;                       ///< slot 0 = full, slot 1 = full_b
    std::vector<std::vector<std::size_t>> armSlot; ///< per entry, per user arm: the slot it draws
};

/// Per entry and arm: MarkBackfaceRemoval, then for a net arm AddGroupRemoval with that entry's mask row, then
/// ApplyBallVeto, as idea 79's BuildEntries. An entry that removes nothing or everything draws the full mesh (slot 0).
/// Identical masks within one entry share one slot.
void BuildPlan(std::span<const Triangle> tris, const Topology& topo, const Groups& groups, const Bucket& bucket,
               const std::vector<ArmArg>& arms, Plan& plan) {
    const std::size_t triCount = tris.size();
    const std::size_t entryCount = bucket.entries.size();
    const std::size_t groupCount = groups.desc.size();

    plan.slots.clear();
    plan.slots.push_back(Slot{ "full", -1, triCount, {} });
    plan.slots.push_back(Slot{ "full_b", -1, triCount, {} });
    plan.armSlot.assign(entryCount, std::vector<std::size_t>(arms.size(), 0));

    std::vector<std::vector<std::uint8_t>> masks(arms.size());
    for (std::size_t e = 0; e < entryCount; ++e) {
        const BucketEntry& be = bucket.entries[e];
        for (std::size_t a = 0; a < arms.size(); ++a) {
            const ArmArg& arm = arms[a];
            std::vector<std::uint8_t>& mask = masks[a];
            mask.assign(triCount, 0);
            MarkBackfaceRemoval(tris, topo.closedTriangle, be.centre, be.radius, mask);
            if (arm.kind == ArmArg::Kind::Net) {
                AddGroupRemoval(groups, std::span<const std::uint8_t>(arm.removeGroup).subspan(e * groupCount, groupCount),
                                mask);
            }
            ApplyBallVeto(topo, be.centre, be.radius, mask);
            const auto removed = static_cast<std::size_t>(std::count(mask.begin(), mask.end(), std::uint8_t{ 1 }));
            if (removed == 0 || removed == triCount) {
                plan.armSlot[e][a] = 0; // the full mesh, as idea 79's fallback
                continue;
            }
            std::size_t slot = 0;
            for (std::size_t b = 0; b < a && slot == 0; ++b) {
                if (plan.armSlot[e][b] != 0 && masks[b] == mask) slot = plan.armSlot[e][b];
            }
            if (slot == 0) {
                slot = plan.slots.size();
                plan.slots.push_back(Slot{ arm.name, static_cast<std::int32_t>(e), triCount - removed, mask });
            }
            plan.armSlot[e][a] = slot;
        }
    }
}

/// The kept triangles of \p slot as a raylib mesh: non-indexed, three vertices per triangle, normals per face, white.
/// Built in CPU memory only; the caller uploads it. Its arrays belong to the mesh until UnloadMesh.
Mesh BuildKeptMesh(std::span<const Triangle> tris, const Slot& slot) {
    const std::size_t vertexCount = slot.kept * 3;
    Mesh m{};
    m.triangleCount = static_cast<int>(slot.kept);
    m.vertexCount = static_cast<int>(vertexCount);
    m.vertices = static_cast<float*>(MemAlloc(static_cast<unsigned>(vertexCount * 3 * sizeof(float))));
    m.normals = static_cast<float*>(MemAlloc(static_cast<unsigned>(vertexCount * 3 * sizeof(float))));
    m.colors = static_cast<unsigned char*>(MemAlloc(static_cast<unsigned>(vertexCount * 4)));

    std::size_t v = 0;
    for (std::size_t t = 0; t < tris.size(); ++t) {
        if (!slot.removed.empty() && slot.removed[t] != 0) continue;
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

// ---- raylib and GL owners (created after the plan, destroyed before CloseWindow) -----------------------

/// Hidden window with a current GL context. Its destructor is the last resource released.
class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x97_pick_cost");
    }
    ~RaylibWindow() {
        if (IsWindowReady()) CloseWindow();
    }
    RaylibWindow(const RaylibWindow&) = delete;
    RaylibWindow& operator=(const RaylibWindow&) = delete;
};

/// The GPU copy of one kept mesh (strict RAII: UnloadMesh while the window is alive). Lazily loaded by the caller.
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

// ---- order (idea 80's rule, copied) --------------------------------------------------------------------

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates).
void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's draw order: a shuffle, redrawn until no two draws of one key are adjacent, counting the unit timed last
/// before the round. \p keys holds each unit's key (its index); \p previous is that last key, or kNoUnit when there is none.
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

// ---- the timed pick ------------------------------------------------------------------------------------

/// One timed unit of a view: the full mesh (armColumn kFullArm, fixedSlot 0 or 1), or one user arm (armColumn = its index).
struct Unit {
    std::size_t armColumn = kFullArm;
    std::size_t fixedSlot = 0; ///< the full mesh drawn by this unit (kFullArm only)
    std::size_t slot = 0;      ///< the slot this unit binds for the view (upload and report)
    std::string name;
};

/// CPU time of \p picks consecutive picks of one unit: each pick reads the camera position through a volatile pointer,
/// calls FindEntry, resolves the unit's slot for that entry, binds its vertex array and unbinds it. Returns total ns.
std::uint64_t PickUnit(const Bucket& bucket, const volatile Vector3* eye, const Plan& plan, std::size_t armColumn,
                       std::size_t fixedSlot, const std::vector<GpuMesh>& gpu, std::uint32_t picks, volatile std::int32_t& sink) {
    const auto t0 = std::chrono::steady_clock::now();
    for (std::uint32_t i = 0; i < picks; ++i) {
        const Vector3 p{ eye->x, eye->y, eye->z };
        const std::int32_t e = FindEntry(bucket, p);
        std::size_t s = fixedSlot;
        if (armColumn != kFullArm) s = (e >= 0) ? plan.armSlot[static_cast<std::size_t>(e)][armColumn] : 0;
        (void)rlEnableVertexArray(gpu[s].Get().vaoId);
        rlDisableVertexArray();
        sink = sink ^ e;
    }
    const auto t1 = std::chrono::steady_clock::now();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
}

/// Median and minimum of the timed samples of one unit, in nanoseconds PER PICK: each sample is the total time of \p count
/// picks, so both statistics are divided by \p count. Allocates, so it runs outside the timed rounds.
void Stats(const std::vector<std::uint64_t>& samples, std::uint32_t count, double& median, double& minimum) {
    median = 0.0;
    minimum = 0.0;
    if (samples.empty()) return;
    std::vector<std::uint64_t> sorted = samples;
    std::sort(sorted.begin(), sorted.end());
    const std::size_t n = sorted.size();
    median = (n % 2 == 1) ? static_cast<double>(sorted[n / 2])
                          : (static_cast<double>(sorted[n / 2 - 1]) + static_cast<double>(sorted[n / 2])) / 2.0;
    minimum = static_cast<double>(sorted.front());
    const auto per = static_cast<double>(count);
    median /= per;
    minimum /= per;
}

struct PickRow {
    std::uint32_t view = 0;
    std::int32_t entry = -1;
    std::string arm;
    std::size_t kept = 0;
    double median = 0.0;  ///< ns per pick
    double minimum = 0.0; ///< ns per pick
};

struct UploadRow {
    std::int32_t entry = -1;
    std::string arm;
    std::size_t kept = 0;
    std::uint64_t uploadNs = 0;
};

/// Builds the kept mesh of \p slotIndex, then times its upload (UploadMesh plus glFinish, the CPU fill excluded).
UploadRow UploadSlot(std::span<const Triangle> tris, const Plan& plan, std::size_t slotIndex, GpuMesh& gpu) {
    const Slot& slot = plan.slots[slotIndex];
    Mesh m = BuildKeptMesh(tris, slot);
    nosp::x97::GlFinish();
    const auto t0 = std::chrono::steady_clock::now();
    UploadMesh(&m, false);
    nosp::x97::GlFinish();
    const auto t1 = std::chrono::steady_clock::now();
    gpu.Set(m);
    UploadRow row;
    row.entry = slot.entry;
    row.arm = slot.label;
    row.kept = slot.kept;
    row.uploadNs = static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
    return row;
}

// ---- the run -------------------------------------------------------------------------------------------

int Run(const Args& a, std::span<const Triangle> tris) {
    const std::size_t triCount = tris.size();
    const Topology topo = AnalyseTopology(tris);
    const Groups groups = BuildGroups(tris, topo, a.maxGroup);
    const Bucket bucket = BuildBucket(a.target, a.shells, a.directions, a.margin);
    const std::size_t entryCount = bucket.entries.size();
    const std::size_t groupCount = groups.desc.size();

    std::vector<ArmArg> arms;
    for (const std::string& text : a.armSpecs) {
        ArmArg spec;
        std::string err;
        if (!ParseArmArg(text, spec, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        for (const ArmArg& other : arms) {
            if (other.name == spec.name) {
                std::fprintf(stderr, "%s duplicate arm name %s\n", kTag, spec.name.c_str());
                return 2;
            }
        }
        if (spec.kind == ArmArg::Kind::Net && !ReadMaskFile(spec.maskPath, entryCount * groupCount, spec.removeGroup, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        arms.push_back(std::move(spec));
    }

    std::vector<nosp::camera::OrbitPose> poses;
    std::string err;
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

    Plan plan;
    BuildPlan(tris, topo, groups, bucket, arms, plan);
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu entries, %zu arms, %zu meshes to upload at most\n", kTag,
                 triCount, groupCount, entryCount, arms.size(), plan.slots.size());

    // Power: a laptop on battery throttles about 3x, so the timing refuses to run unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }
    if (a.noDiscrete && kDiscreteExportsCompiled != 0) {
        std::fprintf(stderr, "%s note: --no-discrete only records the request; this exe still exports the discrete-GPU "
                             "hints (build with NOSP_X97_DISCRETE_EXPORTS=OFF for a binary without them)\n", kTag);
    }

    RaylibWindow window(static_cast<int>(a.width), static_cast<int>(a.height));
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s cannot open the hidden window\n", kTag);
        return 2;
    }
    const std::string renderer = nosp::x97::GlString(nosp::x97::kGlRenderer);
    const std::string vendor = nosp::x97::GlString(nosp::x97::kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    std::vector<GpuMesh> gpu(plan.slots.size());
    std::vector<PickRow> pickRows;
    std::vector<UploadRow> uploadRows;
    pickRows.reserve(rows.size() * (arms.size() + 2));

    std::mt19937 orderRng(a.orderSeed);
    std::uint64_t adjacent = 0;
    volatile std::int32_t sink = 0; // written by every pick, so the lookups cannot be optimised away
    // The order rule carries across views (audit S2): the first unit of a view never repeats the last of the previous.
    int previous = kNoUnit;
    const auto clock0 = std::chrono::steady_clock::now();

    for (const std::uint32_t row : rows) {
        const Camera3D& camera = poses[row].camera;
        const std::int32_t e = FindEntry(bucket, camera.position);
        // A view in no ball binds the full mesh for every arm (slot 0), as idea 79's fallback.
        std::vector<std::size_t> armSlot(arms.size(), 0);
        if (e >= 0) armSlot = plan.armSlot[static_cast<std::size_t>(e)];

        // Units: full, full_b, then one per user arm. Each slot is uploaded once, the first time a view needs it.
        std::vector<Unit> units;
        units.push_back(Unit{ kFullArm, 0, 0, "full" });
        units.push_back(Unit{ kFullArm, 1, 1, "full_b" });
        for (std::size_t ai = 0; ai < arms.size(); ++ai) units.push_back(Unit{ ai, 0, armSlot[ai], arms[ai].name });
        for (const Unit& u : units) {
            if (gpu[u.slot].Loaded()) continue;
            uploadRows.push_back(UploadSlot(tris, plan, u.slot, gpu[u.slot]));
        }

        // The pick reads the camera position from here, so its address is the only input the timed loop sees.
        volatile Vector3 eye;
        eye.x = camera.position.x;
        eye.y = camera.position.y;
        eye.z = camera.position.z;

        std::vector<int> keys(units.size());
        for (std::size_t i = 0; i < units.size(); ++i) keys[i] = static_cast<int>(i);
        std::vector<std::vector<std::uint64_t>> samples(units.size());
        for (auto& s : samples) s.reserve(a.repeats);

        const std::uint32_t rounds = a.warmup + a.repeats;
        for (std::uint32_t r = 0; r < rounds; ++r) {
            const std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
            std::vector<std::uint64_t> round(units.size(), 0);
            for (std::size_t k = 0; k < units.size(); ++k) {
                const std::size_t u = order[k];
                if (keys[u] == previous) ++adjacent; // DrawOrder keeps this at 0
                previous = keys[u];
                round[u] = PickUnit(bucket, &eye, plan, units[u].armColumn, units[u].fixedSlot, gpu, a.picks, sink);
            }
            if (r >= a.warmup) {
                for (std::size_t u = 0; u < units.size(); ++u) samples[u].push_back(round[u]);
            }
        }

        // Report: one row per unit. A full unit, or a user arm that binds the full mesh (slot 0), reports entry -1.
        for (std::size_t u = 0; u < units.size(); ++u) {
            PickRow d;
            d.view = row;
            d.entry = (units[u].armColumn == kFullArm || units[u].slot == 0) ? -1 : e;
            d.arm = units[u].name;
            d.kept = plan.slots[units[u].slot].kept;
            Stats(samples[u], a.picks, d.median, d.minimum);
            pickRows.push_back(std::move(d));
        }
    }

    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string pickCsv = "# nosp_x97_pick_cost v1\n";
    char buf[512];
    pickCsv += "# renderer=" + renderer + "\n# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# discrete_requested=%d discrete_exports_compiled=%d\n", a.noDiscrete ? 0 : 1,
                  kDiscreteExportsCompiled);
    pickCsv += buf;
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    pickCsv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# adjacent_same_mesh=%llu\n", a.orderSeed,
                  static_cast<unsigned long long>(adjacent));
    pickCsv += buf;
    std::snprintf(buf, sizeof buf, "# warmup=%u repeats=%u picks=%u\n", a.warmup, a.repeats, a.picks);
    pickCsv += buf;
    std::snprintf(buf, sizeof buf, "# width=%u height=%u fovy=%.9g\n", a.width, a.height, static_cast<double>(a.fovy));
    pickCsv += buf;
    std::snprintf(buf, sizeof buf, "# triangles=%zu entries=%zu groups=%zu arms=%zu views=%zu seconds=%.3f\n",
                  triCount, entryCount, groupCount, arms.size(), rows.size(), seconds);
    pickCsv += buf;
    const std::int32_t sinkValue = sink;
    std::snprintf(buf, sizeof buf, "# sink=%d\n", static_cast<int>(sinkValue));
    pickCsv += buf;
    pickCsv += "view,entry,arm,kept_triangles,median_ns,min_ns\n";
    for (const PickRow& d : pickRows) {
        std::snprintf(buf, sizeof buf, "%u,%d,%s,%zu,%.3f,%.3f\n", d.view, d.entry, d.arm.c_str(), d.kept, d.median,
                      d.minimum);
        pickCsv += buf;
    }

    std::string uploadCsv = "entry,arm,kept_triangles,upload_ns\n";
    for (const UploadRow& u : uploadRows) {
        std::snprintf(buf, sizeof buf, "%d,%s,%zu,%llu\n", u.entry, u.arm.c_str(), u.kept,
                      static_cast<unsigned long long>(u.uploadNs));
        uploadCsv += buf;
    }

    if (!WriteText(a.outPrefix + "_pick.csv", pickCsv)) return 1;
    if (!WriteText(a.outPrefix + "_upload.csv", uploadCsv)) return 1;
    std::fprintf(stderr, "%s done: %zu views, %zu pick rows, %zu uploads, renderer %s, adjacent %llu\n", kTag,
                 rows.size(), pickRows.size(), uploadRows.size(), renderer.c_str(),
                 static_cast<unsigned long long>(adjacent));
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

    // The arm parser: accepted forms, and the rejected ones, including a drive-letter mask path.
    ArmArg spec;
    std::string err;
    expect(ParseArmArg("a=backface", spec, err) && spec.name == "a" && spec.kind == ArmArg::Kind::Backface,
           "NAME=backface is parsed");
    expect(ParseArmArg("b=net:C:/tmp/x.mask", spec, err) && spec.name == "b" && spec.kind == ArmArg::Kind::Net &&
               spec.maskPath == "C:/tmp/x.mask",
           "NAME=net:MASKPATH keeps a drive-letter path");
    expect(!ParseArmArg("=backface", spec, err), "an empty name is rejected");
    expect(!ParseArmArg("c=net:", spec, err), "a net arm without a path is rejected");
    expect(!ParseArmArg("d=other", spec, err), "an unknown kind is rejected");
    expect(!ParseArmArg("full=backface", spec, err), "the reserved name full is rejected");
    expect(!ParseArmArg("full_b=backface", spec, err), "the reserved name full_b is rejected");
    expect(!ParseArmArg("bad name=backface", spec, err), "a name with a space is rejected");
    expect(!ParseArmArg("noequals", spec, err), "a missing = is rejected");

    // Mask reading on a tiny in-memory case: 2 entries x 2 groups.
    std::vector<std::uint8_t> out;
    expect(ParseMaskBytes(std::string("\x01\x00\x01\x00", 4), 4, out, err) &&
               out == std::vector<std::uint8_t>({ 1, 0, 1, 0 }),
           "a 2 x 2 mask is read row-major");
    expect(!ParseMaskBytes(std::string("\x01\x00\x01", 3), 4, out, err), "a short mask is rejected");
    expect(!ParseMaskBytes(std::string("\x01\x02\x01\x00", 4), 4, out, err), "a mask byte other than 0 or 1 is rejected");

    // Stats: samples are total ns of count picks, so median and minimum are per pick.
    double median = 0.0;
    double minimum = 0.0;
    Stats(std::vector<std::uint64_t>{ 300, 100, 200 }, 100, median, minimum);
    expect(median == 2.0 && minimum == 1.0, "Stats on {300,100,200} with count 100 gives median 2.0 and minimum 1.0");

    // The order rule over many rounds, for distinct and repeated keys: each round is a permutation, no two draws of one
    // mesh are adjacent, including across rounds, and the first draw of a round never repeats the last of the previous.
    std::mt19937 rng(20261118u);
    for (const std::vector<int>& keys : { std::vector<int>{ 0, 1 }, std::vector<int>{ 0, 1, 2 },
                                          std::vector<int>{ 0, 1, 2, 3, 4 }, std::vector<int>{ 7, 7, 8, 9 } }) {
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
        return Run(args, std::span<const Triangle>{ mesh.mesh.triangles });
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
