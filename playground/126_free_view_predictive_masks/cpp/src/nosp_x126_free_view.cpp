// nosp_x126_free_view - idea 126 (free-view predictive cell masks with a bucket fallback): the tree, labels and timing tool.
// Plan: .ignore/implementation/plan_free_view_predictive_masks.md, sections 3 and 4. Standalone project: cpp/CMakeLists.txt.
//
//   nosp_x126_free_view --self-check
//   nosp_x126_free_view --mode tree --groups groups.csv --tree tree.csv --out PREFIX [--max-group 64] [mesh args]
//   nosp_x126_free_view --mode labels --groups groups.csv --tree tree.csv --tri-order PREFIX_tri_order.bin --poses poses.csv
//         --out PREFIX --width W --height H --fovy F [mesh args]
//   nosp_x126_free_view --mode time --groups groups.csv --tree tree.csv --tri-order TRI.bin --buckets buckets.bin
//         --bucket-ranges bucket_ranges.bin --bucket-centres bucket_centres.csv --constant constant.bin --paths paths.csv
//         --arms LIST [--net seedS=weights.bin:TAU]... --draws N --compute-reps C --warmup W --repeats R --order-seed S
//         --horizon H --tol-pos P --tol-deg D --target x,y,z --unit-radius U --width W --height H --fovy F --out PREFIX
//         [--no-discrete] [--allow-battery] [mesh args]
//   nosp_x126_free_view --mode netcheck --weights weights.bin [--onnx net.onnx] --poses poses.csv --tau TAU
//         --target x,y,z --unit-radius U --out PREFIX [--max-diff 1e-4]
//
// Where the network runs. In time mode the mask network of a predictive arm is evaluated ON THE GPU (compute shaders, the
// weights in a storage buffer: x126_gpu.hpp); its thresholded mask stays in a GPU buffer and the draw reads GPU-built
// indirect commands. Nothing of the timed frame reads a buffer back. Each frame the network is run for the pose predicted
// `horizon` frames ahead and its mask goes into that target frame's slot; the frame draws its own slot's mask when the pose
// predicted for it is within the tolerance of the real pose, else the nearest bucket's ranges. The GPU time of a predictive
// frame is its compute passes (the inference every frame, plus the draw-list pass on a hit) plus its draw.
// netcheck mode compares the GPU network with a plain CPU forward pass and, with --onnx, with ONNX Runtime on the CPU
// (untimed, never drawn): PREFIX_netcheck.txt (key=value) and PREFIX_gpu_probs.bin (float32, poses x cells, group order).
// Mesh args: --mesh OBJ (default: the canonical bunny, SHA-checked, as idea 79's tool).
//
// Cells. A cell is an idea 79 group in tree order: position p in the tree's depth-first leaf order (x79 BuildGroups with
// --max-group, default 64, as idea 79's config). groups.csv is checked against the rebuilt groups (count, triangles,
// removable). tree.csv: header left,right,group; one row per node, breadth-first; a leaf has left < 0.
// Masks and labels from the flow are in group order (bytes per group); the tool maps them to tree positions.
//
// Input formats (x126_core.hpp states the binary ones):
//   paths.csv         frame,path,x,y,z,dx,dy,dz (frames 0..n-1 in order inside each path)
//   poses.csv         pose,x,y,z,dx,dy,dz (pose ids 0..n-1 in order)
//   bucket_centres.csv bucket,x,y,z,dx,dy,dz,poses,cells_drawn (x..z in the bucket space; the nearest lookup reads them)
//   constant.bin      one byte per group (group order), 1 = draw
//   buckets.bin       K x groups bytes (group order); checked for its size only
//   tri_order.bin     uint32 per triangle, the triangles in tree order (written by --mode tree)
//   --arms            comma list of: backface, backface_b, bucket_only, predictive_<seed>, constant, oracle.
//   weights.bin       the flow's weights file of one network (x126_net.hpp states the layout)
//
// Outputs: tree mode PREFIX_tri_order.bin; labels mode PREFIX_labels.bin (uint8 per pose and group, row-major) and
// PREFIX_labels_header.txt; time mode PREFIX_frames.csv and PREFIX_phases.csv, both with '#' header lines.
//
// Exit codes: 0 ok, 1 write failure, failed self-check or failed netcheck, 2 usage or input error, 3 not on AC power
// without --allow-battery.
//
// --no-discrete only records the request: the NvOptimusEnablement and AmdPowerXpressRequestHighPerformance exports are read by
// the driver when the exe starts, so they are compiled in (NOSP_X126_DISCRETE_EXPORTS, set by CMake) and cannot be dropped here.

#include "x79_contract.hpp"

#include "x126_core.hpp"
#include "x126_gl.hpp"
#include "x126_gpu.hpp"
#include "x126_net.hpp"

#include "PowerStatus.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include "raylib.h"

#if defined(_WIN32)
#include <intrin.h>
#endif

#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iterator>
#include <limits>
#include <map>
#include <memory>
#include <random>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

// Hybrid-graphics hints, as idea 121: read by the NVIDIA and AMD drivers when the exe starts.
#if !defined(NOSP_X126_DISCRETE_EXPORTS)
#define NOSP_X126_DISCRETE_EXPORTS 0
#endif
#if NOSP_X126_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

using nosp::x79::Triangle;

namespace nosp::x126 {
namespace {

constexpr const char* kTag = "[x126_free_view]";
constexpr const char* kTool = "nosp_x126_free_view";
constexpr int kNoUnit = -1;
constexpr std::uint8_t kSourceExact = 0;
constexpr std::uint8_t kSourceBucket = 1;
constexpr std::uint8_t kSourceConstant = 2;
constexpr std::uint8_t kSourceBackface = 3;
constexpr std::uint8_t kSourceOracle = 4;
constexpr std::size_t kEvents = 3; // 0 all, 1 hit (exact mask used), 2 fallback (bucket after a miss)
constexpr std::uint32_t kDefaultMaxGroup = 64;

// ---- arguments -------------------------------------------------------------------------------------------------

struct NetSpec {
    std::string seed;
    std::string path;
    float tau = 0.0f;
};

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::string mode;
    std::string mesh;
    std::string groups;
    std::string tree;
    std::string triOrder;
    std::string poses;
    std::string paths;
    std::string buckets;
    std::string bucketRanges;
    std::string bucketCentres;
    std::string constantPath;
    std::string armsList;
    std::string out;
    std::string weights;   ///< netcheck
    std::string onnx;      ///< netcheck (optional)
    std::vector<NetSpec> nets;
    std::uint32_t computeReps = 16;
    float tau = 0.5f;      ///< netcheck
    float maxDiff = 1e-4f; ///< netcheck: the largest allowed probability difference
    std::uint32_t width = 1024;
    std::uint32_t height = 1024;
    std::uint32_t draws = 512;
    std::uint32_t warmup = 5;
    std::uint32_t repeats = 20;
    std::uint32_t orderSeed = 20261126;
    std::uint32_t horizon = 4;
    std::uint32_t maxGroup = kDefaultMaxGroup;
    float fovy = 60.0f;
    float tolPos = 0.05f;
    float tolDeg = 3.0f;
    float unitRadius = 1.0f;
    V3 target{};
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x126_free_view --self-check\n"
                 "       nosp_x126_free_view --mode tree --groups CSV --tree CSV --out PREFIX [--max-group N] [--mesh OBJ]\n"
                 "       nosp_x126_free_view --mode labels --groups CSV --tree CSV --tri-order BIN --poses CSV --out PREFIX\n"
                 "                           --width W --height H --fovy F [--mesh OBJ]\n"
                 "       nosp_x126_free_view --mode time --groups CSV --tree CSV --tri-order BIN --buckets BIN\n"
                 "                           --bucket-ranges BIN --bucket-centres CSV --constant BIN --paths CSV --arms LIST\n"
                 "                           [--net seedS=weights.bin:TAU]... --draws N --compute-reps C --warmup W\n"
                 "                           --repeats R --order-seed S --horizon H --tol-pos P --tol-deg D --target x,y,z\n"
                 "                           --unit-radius U --width W --height H --fovy F --out PREFIX [--no-discrete]\n"
                 "                           [--allow-battery]\n"
                 "       nosp_x126_free_view --mode netcheck --weights BIN [--onnx ONNX] --poses CSV --tau TAU --target x,y,z\n"
                 "                           --unit-radius U --out PREFIX [--max-diff D]\n"
                 "exit codes: 0 ok, 1 write failure or failed self-check, 2 usage or input error, 3 not on AC power\n");
}

bool ParseU32(const std::string& s, std::uint32_t& out) {
    if (s.empty() || s[0] == '-' || s[0] == '+') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseF32(const std::string& s, float& out) {
    char* end = nullptr;
    const float v = std::strtof(s.c_str(), &end);
    if (end == s.c_str() || *end != '\0' || !std::isfinite(v)) return false;
    out = v;
    return true;
}

bool ParseNet(const std::string& text, NetSpec& out) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || eq == 0) return false;
    out.seed = text.substr(0, eq);
    const std::string rest = text.substr(eq + 1);
    const std::size_t colon = rest.rfind(':'); // the path may contain a drive colon
    if (colon == std::string::npos || colon == 0) return false;
    out.path = rest.substr(0, colon);
    return ParseF32(rest.substr(colon + 1), out.tau);
}

bool ParseVec3(const std::string& s, V3& out) {
    float v[3] = {};
    std::size_t at = 0;
    for (int k = 0; k < 3; ++k) {
        const std::size_t comma = s.find(',', at);
        if (!ParseF32(s.substr(at, comma == std::string::npos ? std::string::npos : comma - at), v[k])) return false;
        if (comma == std::string::npos && k < 2) return false;
        at = comma == std::string::npos ? s.size() : comma + 1;
    }
    out = { v[0], v[1], v[2] };
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    static const std::set<std::string> kValueFlags = {
        "--mode",     "--mesh",         "--groups",    "--tree",        "--tri-order",   "--poses",     "--paths",
        "--buckets",  "--bucket-ranges", "--bucket-centres", "--constant", "--arms",    "--out",       "--width",
        "--height",   "--fovy",         "--draws",     "--warmup",      "--repeats",     "--order-seed", "--horizon",
        "--tol-pos",  "--tol-deg",      "--unit-radius", "--target",    "--max-group",   "--net",       "--weights",
        "--onnx",     "--tau",          "--compute-reps", "--max-diff"};
    std::map<std::string, std::string> values;
    for (int i = 1; i < argc; ++i) {
        const std::string flag = argv[i];
        if (flag == "--self-check") {
            a.selfCheck = true;
            continue;
        }
        if (flag == "--no-discrete") {
            a.noDiscrete = true;
            continue;
        }
        if (flag == "--allow-battery") {
            a.allowBattery = true;
            continue;
        }
        if (kValueFlags.count(flag) == 0 || i + 1 >= argc) {
            std::fprintf(stderr, "%s unknown or incomplete flag: %s\n", kTag, flag.c_str());
            return false;
        }
        const std::string v = argv[++i];
        if (flag == "--net") {
            NetSpec n;
            if (!ParseNet(v, n)) {
                std::fprintf(stderr, "%s --net needs seedS=PATH:TAU, got %s\n", kTag, v.c_str());
                return false;
            }
            a.nets.push_back(n);
            continue;
        }
        values[flag] = v;
    }

    auto str = [&](const char* k, std::string& dst) {
        const auto it = values.find(k);
        if (it != values.end()) dst = it->second;
    };
    auto u32 = [&](const char* k, std::uint32_t& dst) -> bool {
        const auto it = values.find(k);
        if (it == values.end()) return true;
        if (ParseU32(it->second, dst)) return true;
        std::fprintf(stderr, "%s %s needs an unsigned integer\n", kTag, k);
        return false;
    };
    auto f32 = [&](const char* k, float& dst) -> bool {
        const auto it = values.find(k);
        if (it == values.end()) return true;
        if (ParseF32(it->second, dst)) return true;
        std::fprintf(stderr, "%s %s needs a number\n", kTag, k);
        return false;
    };
    str("--mode", a.mode);
    str("--mesh", a.mesh);
    str("--groups", a.groups);
    str("--tree", a.tree);
    str("--tri-order", a.triOrder);
    str("--poses", a.poses);
    str("--paths", a.paths);
    str("--buckets", a.buckets);
    str("--bucket-ranges", a.bucketRanges);
    str("--bucket-centres", a.bucketCentres);
    str("--constant", a.constantPath);
    str("--arms", a.armsList);
    str("--out", a.out);
    str("--weights", a.weights);
    str("--onnx", a.onnx);
    if (values.count("--target") && !ParseVec3(values["--target"], a.target)) {
        std::fprintf(stderr, "%s --target needs x,y,z\n", kTag);
        return false;
    }
    return u32("--width", a.width) && u32("--height", a.height) && u32("--draws", a.draws) && u32("--warmup", a.warmup) &&
           u32("--repeats", a.repeats) && u32("--order-seed", a.orderSeed) && u32("--horizon", a.horizon) &&
           u32("--max-group", a.maxGroup) && f32("--fovy", a.fovy) && f32("--tol-pos", a.tolPos) &&
           f32("--tol-deg", a.tolDeg) && f32("--unit-radius", a.unitRadius) && u32("--compute-reps", a.computeReps) &&
           f32("--tau", a.tau) && f32("--max-diff", a.maxDiff);
}

// ---- scene (mesh, cells, tree order) -----------------------------------------------------------------------------

struct Scene {
    std::vector<Triangle> tris;             ///< mesh order
    std::size_t triangles = 0;
    std::vector<std::uint32_t> order;       ///< tree position -> group id
    std::vector<std::uint32_t> treePos;     ///< group id -> tree position
    std::vector<std::uint32_t> triOrder;    ///< draw position -> mesh triangle
    std::vector<std::uint8_t> closedDraw;   ///< draw position -> 1 when its component is closed
    std::vector<V3> normalDraw;             ///< unit normal per draw position (zero when degenerate)
    std::vector<V3> pointDraw;              ///< first vertex per draw position
    std::vector<V3> vertsDraw;              ///< three vertices per draw position
    std::vector<Cell> cells;                ///< per tree position
    std::vector<float> timedVerts;          ///< welded, 4 floats per vertex (x, y, z, 0)
    std::vector<std::uint32_t> weldedIndices; ///< three per draw position
    std::vector<float> labelVerts;          ///< unwelded, 4 floats per vertex (x, y, z, cell position), three per draw position
    std::vector<std::uint32_t> labelIndices;
};

V3 ToV3(const Vector3& v) { return { v.x, v.y, v.z }; }

/// Loads the mesh, rebuilds the groups, reads the tree and the tree-order triangles. With \p buildTriOrder the triangle order is
/// built here (tree mode); otherwise it is read from the flow's tri_order file.
bool LoadScene(const Args& a, Scene& s, std::string& err, bool buildTriOrder) {
    std::string meshPath = a.mesh;
    if (meshPath.empty()) {
        meshPath = nosp::render::ResolveBunnyAssetPath();
        if (meshPath.empty()) {
            err = "canonical mesh not found: " + std::string(nosp::render::kBunnyAssetRelativePath);
            return false;
        }
        std::string sha;
        std::string shaErr;
        if (!nosp::spatial::ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
            err = "refusing an unverified canonical bunny at " + meshPath;
            return false;
        }
    }
    nosp::render::MeshLoadResult res = nosp::render::LoadObjMesh(meshPath);
    if (!res.ok || res.mesh.Empty()) {
        err = "mesh has no usable triangles: " + meshPath;
        return false;
    }
    s.tris = res.mesh.triangles;
    const std::size_t T = s.tris.size();
    s.triangles = T;
    const nosp::x79::Topology topo = nosp::x79::AnalyseTopology(s.tris);
    const nosp::x79::Groups groups = nosp::x79::BuildGroups(s.tris, topo, a.maxGroup);
    const std::size_t G = groups.desc.size();

    // groups.csv must be the groups this tool rebuilt (count, order, triangles, removable).
    std::vector<double> gv;
    std::size_t rows = 0;
    if (!ReadCsvColumns(a.groups, { "group", "removable", "triangles" }, gv, rows, err)) return false;
    if (rows != G) {
        err = a.groups + ": " + std::to_string(rows) + " groups, the rebuilt groups are " + std::to_string(G);
        return false;
    }
    for (std::size_t r = 0; r < G; ++r) {
        const bool removable = (gv[3 * r + 1] != 0.0);
        if (static_cast<std::size_t>(gv[3 * r]) != r || static_cast<std::size_t>(gv[3 * r + 2]) != groups.desc[r].triangles ||
            removable != (groups.desc[r].removable != 0)) {
            err = a.groups + ": row " + std::to_string(r) + " does not match the rebuilt group (use the same --max-group)";
            return false;
        }
    }

    // Tree: depth-first, left first, leaves in order (the same order as the flow's leaf_order).
    std::vector<double> tv;
    std::size_t nodes = 0;
    if (!ReadCsvColumns(a.tree, { "left", "right", "group" }, tv, nodes, err)) return false;
    s.order.clear();
    std::vector<std::size_t> stack{ 0 };
    while (!stack.empty()) {
        const std::size_t k = stack.back();
        stack.pop_back();
        if (k >= nodes) {
            err = a.tree + ": node index outside the table";
            return false;
        }
        if (tv[3 * k] < 0.0) {
            s.order.push_back(static_cast<std::uint32_t>(tv[3 * k + 2]));
        } else {
            stack.push_back(static_cast<std::size_t>(tv[3 * k + 1]));
            stack.push_back(static_cast<std::size_t>(tv[3 * k]));
        }
    }
    if (s.order.size() != G) {
        err = a.tree + ": " + std::to_string(s.order.size()) + " leaves for " + std::to_string(G) + " groups";
        return false;
    }
    s.treePos.assign(G, 0);
    std::vector<std::uint8_t> leafSeen(G, 0);
    for (std::size_t p = 0; p < G; ++p) {
        const std::uint32_t g = s.order[p];
        if (g >= G || leafSeen[g] != 0) {
            err = a.tree + ": the leaves are not each group exactly once";
            return false;
        }
        leafSeen[g] = 1;
        s.treePos[g] = static_cast<std::uint32_t>(p);
    }

    // Triangles in tree order: each group one run, ascending triangle id inside a group.
    if (buildTriOrder) {
        std::vector<std::vector<std::uint32_t>> members(G);
        for (std::size_t t = 0; t < T; ++t) members[groups.groupOf[t]].push_back(static_cast<std::uint32_t>(t));
        s.triOrder.clear();
        s.triOrder.reserve(T);
        for (std::size_t p = 0; p < G; ++p) {
            const auto& m = members[s.order[p]];
            s.triOrder.insert(s.triOrder.end(), m.begin(), m.end());
        }
    } else if (!ReadUint32Array(a.triOrder, T, s.triOrder, err)) {
        return false;
    }
    std::vector<std::uint8_t> seen(T, 0);
    for (std::uint32_t t : s.triOrder) {
        if (t >= T || seen[t] != 0) {
            err = "tri order is not a permutation of the triangles";
            return false;
        }
        seen[t] = 1;
    }

    // Cells in tree positions: contiguous runs of the triangle order, with the counts of the groups in tree order.
    std::vector<std::uint32_t> cellOfDraw(T);
    std::vector<std::size_t> perCell(G, 0);
    for (std::size_t p = 0; p < T; ++p) {
        cellOfDraw[p] = s.treePos[groups.groupOf[s.triOrder[p]]];
        if (p > 0 && cellOfDraw[p] < cellOfDraw[p - 1]) {
            err = "tri order is not in tree order at draw position " + std::to_string(p);
            return false;
        }
        ++perCell[cellOfDraw[p]];
    }
    for (std::size_t q = 0; q < G; ++q) {
        if (perCell[q] != groups.desc[s.order[q]].triangles) {
            err = "tri order: cell " + std::to_string(q) + " holds " + std::to_string(perCell[q]) + " triangles, expected " +
                  std::to_string(groups.desc[s.order[q]].triangles);
            return false;
        }
    }

    s.closedDraw.resize(T);
    s.normalDraw.resize(T);
    s.pointDraw.resize(T);
    s.vertsDraw.resize(3 * T);
    for (std::size_t p = 0; p < T; ++p) {
        const std::uint32_t t = s.triOrder[p];
        const Triangle& tri = s.tris[t];
        const V3 v0 = ToV3(tri.v0);
        const V3 v1 = ToV3(tri.v1);
        const V3 v2 = ToV3(tri.v2);
        s.vertsDraw[3 * p] = v0;
        s.vertsDraw[3 * p + 1] = v1;
        s.vertsDraw[3 * p + 2] = v2;
        s.pointDraw[p] = v0;
        const V3 cr = Cross(v1 - v0, v2 - v0);
        const float len = Length(cr);
        s.normalDraw[p] = len > 1e-20f ? cr * (1.0f / len) : V3{};
        s.closedDraw[p] = topo.closedTriangle[t];
    }

    // Cell records: sphere and normal cone from the triangles; removable as idea 79's groups.csv says.
    s.cells.assign(G, Cell{});
    std::uint32_t first = 0;
    for (std::size_t q = 0; q < G; ++q) {
        const std::uint32_t count = static_cast<std::uint32_t>(perCell[q]);
        Cell& c = s.cells[q];
        c.firstTriangle = first;
        c.triangles = count;
        c.firstIndex = 3 * first;
        c.indexCount = 3 * count;
        FitCell(c, std::span<const V3>(s.normalDraw.data() + first, count),
                std::span<const V3>(s.vertsDraw.data() + 3 * first, 3 * count), groups.desc[s.order[q]].removable != 0);
        first += count;
    }

    // Welded vertices for the timed arms (exact float bits, as idea 121), unwelded for the labels pass.
    std::map<std::array<std::uint32_t, 3>, std::uint32_t> ids;
    s.weldedIndices.resize(3 * T);
    for (std::size_t p = 0; p < T; ++p) {
        for (int k = 0; k < 3; ++k) {
            const V3& v = s.vertsDraw[3 * p + k];
            const std::array<std::uint32_t, 3> key = { std::bit_cast<std::uint32_t>(v.x), std::bit_cast<std::uint32_t>(v.y),
                                                       std::bit_cast<std::uint32_t>(v.z) };
            auto it = ids.find(key);
            if (it == ids.end()) {
                it = ids.emplace(key, static_cast<std::uint32_t>(ids.size())).first;
                s.timedVerts.push_back(v.x);
                s.timedVerts.push_back(v.y);
                s.timedVerts.push_back(v.z);
                s.timedVerts.push_back(0.0f);
            }
            s.weldedIndices[3 * p + k] = it->second;
        }
    }
    s.labelVerts.reserve(12 * T);
    for (std::size_t p = 0; p < T; ++p) {
        for (int k = 0; k < 3; ++k) {
            const V3& v = s.vertsDraw[3 * p + k];
            s.labelVerts.push_back(v.x);
            s.labelVerts.push_back(v.y);
            s.labelVerts.push_back(v.z);
            s.labelVerts.push_back(static_cast<float>(cellOfDraw[p]));
        }
    }
    s.labelIndices.resize(3 * T);
    for (std::size_t i = 0; i < 3 * T; ++i) s.labelIndices[i] = static_cast<std::uint32_t>(i);
    return true;
}

// ---- poses, paths -----------------------------------------------------------------------------------------------

Pose PoseFromRow(const double* r) {
    Pose p;
    p.pos = { static_cast<float>(r[0]), static_cast<float>(r[1]), static_cast<float>(r[2]) };
    p.fwd = Normalized({ static_cast<float>(r[3]), static_cast<float>(r[4]), static_cast<float>(r[5]) });
    p.up = UpFromForward(p.fwd);
    return p;
}

struct PathInfo {
    std::uint32_t id = 0;
    std::size_t start = 0; ///< flat index of its first frame
    std::uint32_t frames = 0;
};

bool ReadPaths(const std::string& file, std::vector<Pose>& poses, std::vector<PathInfo>& paths, std::string& err) {
    std::vector<double> v;
    std::size_t rows = 0;
    if (!ReadCsvColumns(file, { "frame", "path", "x", "y", "z", "dx", "dy", "dz" }, v, rows, err)) return false;
    poses.clear();
    paths.clear();
    for (std::size_t r = 0; r < rows; ++r) {
        const double* row = v.data() + 8 * r;
        const std::uint32_t frame = static_cast<std::uint32_t>(row[0]);
        const std::uint32_t id = static_cast<std::uint32_t>(row[1]);
        if (paths.empty() || paths.back().id != id) paths.push_back(PathInfo{ id, poses.size(), 0 });
        if (frame != paths.back().frames) {
            err = file + ": frames of path " + std::to_string(id) + " are not 0..n-1 in order";
            return false;
        }
        ++paths.back().frames;
        poses.push_back(PoseFromRow(row + 2));
    }
    if (paths.empty()) {
        err = file + ": no frames";
        return false;
    }
    return true;
}

bool ReadPosesOnly(const std::string& file, std::vector<Pose>& poses, std::string& err) {
    std::vector<double> v;
    std::size_t rows = 0;
    if (!ReadCsvColumns(file, { "x", "y", "z", "dx", "dy", "dz" }, v, rows, err)) return false;
    poses.clear();
    poses.reserve(rows);
    for (std::size_t r = 0; r < rows; ++r) {
        const double* row = v.data() + 6 * r;
        poses.push_back(PoseFromRow(row));
    }
    return !poses.empty();
}

/// Reads one byte per group (group order) and returns it in tree positions.
bool ReadGroupMaskInTreeOrder(const std::string& path, const Scene& s, std::vector<std::uint8_t>& out, std::string& err) {
    const std::size_t G = s.order.size();
    std::ifstream f(path, std::ios::binary);
    if (!f) {
        err = "cannot open " + path;
        return false;
    }
    std::vector<std::uint8_t> bytes((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    if (bytes.size() != G) {
        err = path + ": " + std::to_string(bytes.size()) + " bytes, expected " + std::to_string(G);
        return false;
    }
    out.assign(G, 0);
    for (std::size_t p = 0; p < G; ++p) out[p] = bytes[s.order[p]] != 0 ? 1 : 0;
    return true;
}

// ---- GL owners (declared after the window, destroyed before CloseWindow) -----------------------------------------

class RaylibWindow {
public:
    explicit RaylibWindow(const char* title) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(64, 64, title);
    }
    ~RaylibWindow() {
        if (IsWindowReady()) CloseWindow();
    }
    RaylibWindow(const RaylibWindow&) = delete;
    RaylibWindow& operator=(const RaylibWindow&) = delete;
};

/// Label pass of one pose: each cell drawn with its id as colour, back faces culled; marks the cells with a visible pixel.
/// \p visible is per tree position.
void RenderVisible(const GlApi& gl, const ViewRenderer& view, const MeshBuffers& labels, const Pose& pose, float fovy,
                   float zNear, float zFar, std::size_t triangles, std::size_t cells, std::vector<std::uint8_t>& rgba,
                   std::uint8_t* visible) {
    float mvp[16];
    const float aspect = static_cast<float>(view.Width()) / static_cast<float>(view.Height());
    BuildViewProj(pose, fovy, aspect, zNear, zFar, mvp);
    view.BeginPass(true);
    view.SetViewProj(mvp);
    view.Clear();
    gl.glBindVertexArray(labels.Vao(0));
    view.DrawElements(static_cast<GLsizei>(3 * triangles));
    view.ReadColor(rgba);
    view.EndPass();
    std::fill(visible, visible + cells, std::uint8_t{ 0 });
    const std::size_t n = static_cast<std::size_t>(view.Width()) * static_cast<std::size_t>(view.Height());
    for (std::size_t i = 0; i < n; ++i) {
        const std::uint32_t code = static_cast<std::uint32_t>(rgba[4 * i]) + 256u * rgba[4 * i + 1] + 65536u * rgba[4 * i + 2];
        if (code == 0) continue;
        const std::size_t id = code - 1u;
        if (id < cells) visible[id] = 1;
    }
}

std::string BaseName(const std::string& p) { return std::filesystem::path(p).filename().string(); }

std::string Hdr(const char* key, const std::string& value) { return std::string("# ") + key + "=" + value + "\n"; }

/// The CPU brand string (Windows: CPUID leaves 0x80000002-4), "unknown" elsewhere or on failure.
std::string CpuBrand() {
#if defined(_WIN32)
    int regs[4] = { 0, 0, 0, 0 };
    __cpuid(regs, 0x80000000);
    if (static_cast<unsigned int>(regs[0]) < 0x80000004u) return "unknown";
    char brand[49] = {};
    for (int i = 0; i < 3; ++i) {
        __cpuid(regs, static_cast<int>(0x80000002u + static_cast<unsigned int>(i)));
        std::memcpy(brand + 16 * i, regs, 16);
    }
    std::string s(brand);
    const std::size_t b = s.find_first_not_of(' ');
    if (b == std::string::npos) return "unknown";
    return s.substr(b, s.find_last_not_of(' ') - b + 1);
#else
    return "unknown";
#endif
}

// ---- tree mode -----------------------------------------------------------------------------------------------------

int RunTree(const Args& a) {
    if (a.groups.empty() || a.tree.empty() || a.out.empty()) {
        std::fprintf(stderr, "%s tree needs --groups, --tree and --out\n", kTag);
        return 2;
    }
    Scene s;
    std::string err;
    if (!LoadScene(a, s, err, true)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    std::vector<std::uint8_t> bytes(4 * s.triOrder.size());
    for (std::size_t i = 0; i < s.triOrder.size(); ++i) {
        const std::uint32_t v = s.triOrder[i];
        std::memcpy(bytes.data() + 4 * i, &v, 4); // little-endian hosts (x86)
    }
    const std::string path = a.out + "_tri_order.bin";
    std::ofstream f(path, std::ios::binary);
    f.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    if (!f) {
        std::fprintf(stderr, "%s could not write %s\n", kTag, path.c_str());
        return 1;
    }
    std::fprintf(stderr, "%s tree: %zu groups, %zu triangles, order written to %s\n", kTag, s.order.size(), s.triangles,
                 path.c_str());
    return 0;
}

// ---- labels mode -------------------------------------------------------------------------------------------------

int RunLabels(const Args& a) {
    if (a.groups.empty() || a.tree.empty() || a.triOrder.empty() || a.poses.empty() || a.out.empty()) {
        std::fprintf(stderr, "%s labels needs --groups, --tree, --tri-order, --poses and --out\n", kTag);
        return 2;
    }
    Scene scene;
    std::string err;
    if (!LoadScene(a, scene, err, false)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    std::vector<Pose> poses;
    if (!ReadPosesOnly(a.poses, poses, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::size_t cells = scene.cells.size();
    const float zNear = 0.01f * a.unitRadius;
    const float zFar = 100.0f * a.unitRadius;

    RaylibWindow window(kTool);
    GlApi gl;
    if (!LoadGlApi(gl, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    ViewRenderer view;
    if (!view.Init(gl, static_cast<int>(a.width), static_cast<int>(a.height), err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    MeshBuffers labels;
    if (!labels.Create(gl, scene.labelVerts, scene.labelIndices, 0, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::string renderer = GlString(0x1F01);

    // Output in group order (the flow's labels are per group); the render is per tree position.
    std::vector<std::uint8_t> bits(poses.size() * cells, 0);
    std::vector<std::uint8_t> rgba;
    std::vector<std::uint8_t> visible(cells, 0);
    for (std::size_t i = 0; i < poses.size(); ++i) {
        RenderVisible(gl, view, labels, poses[i], a.fovy, zNear, zFar, scene.triangles, cells, rgba, visible.data());
        for (std::size_t g = 0; g < cells; ++g) bits[i * cells + g] = visible[scene.treePos[g]];
    }
    labels.Release();
    view.EndPass();

    bool ok = true;
    {
        std::ofstream f(a.out + "_labels.bin", std::ios::binary);
        f.write(reinterpret_cast<const char*>(bits.data()), static_cast<std::streamsize>(bits.size()));
        ok = ok && static_cast<bool>(f);
    }
    {
        std::ofstream h(a.out + "_labels_header.txt");
        h << "# tool=" << kTool << "\n# mode=labels\n# renderer=" << renderer << "\n# cpu=" << CpuBrand() << "\n"
          << "poses=" << poses.size() << "\ncells=" << cells << "\nwidth=" << a.width << "\nheight=" << a.height
          << "\nrenderer=" << renderer << "\ncpu=" << CpuBrand() << "\nmesh=" << BaseName(a.mesh) << "\n";
        ok = ok && static_cast<bool>(h);
    }
    std::fprintf(stderr, "%s labels: %zu poses, %zu cells, renderer %s\n", kTag, poses.size(), cells, renderer.c_str());
    return ok ? 0 : 1;
}

// ---- time mode: arms, frame step, rounds --------------------------------------------------------------------------

enum class ArmKind { Backface, Bucket, Predictive, Constant, Oracle };

struct ArmSpec {
    std::string name;
    ArmKind kind = ArmKind::Backface;
    std::size_t net = 0; ///< predictive only: index into the net list
};

struct PhaseSums {
    std::uint64_t n = 0;
    std::uint64_t lookup = 0;
    std::uint64_t traverse = 0;
    std::uint64_t features = 0;
    std::uint64_t infer = 0;
    std::uint64_t decide = 0;
    std::uint64_t upload = 0;
    std::uint64_t sync = 0;
    std::uint64_t submit = 0;
    std::uint64_t gpuDraw = 0;
    std::uint64_t gpuCompute = 0;
    std::uint64_t cpuTotal = 0;
    std::uint64_t gpuTotal = 0;
    std::uint64_t draws = 0;
    std::uint64_t bytes = 0;

    void Add(const PhaseSums& o) noexcept {
        n += o.n;
        lookup += o.lookup;
        traverse += o.traverse;
        features += o.features;
        infer += o.infer;
        decide += o.decide;
        upload += o.upload;
        sync += o.sync;
        submit += o.submit;
        gpuDraw += o.gpuDraw;
        gpuCompute += o.gpuCompute;
        cpuTotal += o.cpuTotal;
        gpuTotal += o.gpuTotal;
        draws += o.draws;
        bytes += o.bytes;
    }
};

/// Laps of one timed region, active only in the profile pass (off, every call is free, in the gated rounds).
class Clock {
public:
    void Start(bool on) noexcept {
        on_ = on;
        if (on_) last_ = NowNs();
    }
    [[nodiscard]] std::uint64_t Lap() noexcept {
        if (!on_) return 0;
        const std::uint64_t now = NowNs();
        const std::uint64_t d = now - last_;
        last_ = now;
        return d;
    }

private:
    bool on_ = false;
    std::uint64_t last_ = 0;
};

struct FrameMeta {
    std::uint32_t ranges = 0;
    std::uint32_t cellsDrawn = 0;
    std::uint32_t triangles = 0;
    std::uint32_t holes = 0;
    std::int32_t predAge = 0;
    std::uint8_t predHit = 0;
    std::uint8_t source = 0;
};

/// The pose a predictive arm predicted for one target frame (CPU side: the mask itself stays on the GPU).
struct PredEntry {
    std::uint32_t epoch = 0;
    std::uint32_t targetFrame = 0;
    Pose predicted{};
};

/// Everything one arm owns: its GPU network (predictive), its ranges, its back-face staging, and its per-frame results.
struct ArmRun {
    ArmSpec spec;
    std::string seed = "-";
    std::unique_ptr<GpuMaskNet> net;   ///< predictive: the network, its mask slots and its draw list, all on the GPU
    std::vector<PredEntry> ring;       ///< predictive: one entry per mask slot (horizon + 1)
    std::vector<std::uint32_t> flagsRead; ///< predictive: the untimed read-back of the drawn cells of a hit frame
    std::vector<std::uint8_t> drawn;   ///< per cell (tree position), the cells this frame draws
    RangeList ranges;                  ///< bucket and predictive arms: this frame's list
    std::vector<std::uint32_t> stage;  ///< back-face arm: kept indices of this frame
    std::vector<std::uint8_t> flags;   ///< back-face arm: per draw position, 1 when kept
    std::size_t kept = 0;              ///< back-face arm: kept triangles of this frame
    std::vector<FrameMeta> meta;       ///< per flat frame (last collected round)
    std::vector<std::uint64_t> cpu;    ///< per flat frame x collected round
    std::vector<std::uint64_t> gpu;    ///< per flat frame x collected round, GPU ns per draw
    PhaseSums sums[kEvents];
    std::uint64_t residentBytes = 0;
};

/// Read-only data shared by every arm and frame.
struct Ctx {
    const GlApi* gl = nullptr;
    const ViewRenderer* view = nullptr;
    MeshBuffers* timed = nullptr;
    GpuTimer* timer = nullptr;
    GpuTimer* computeTimer = nullptr;
    const Scene* scene = nullptr;
    const std::vector<Pose>* poses = nullptr;
    const std::vector<PathInfo>* paths = nullptr;
    const std::vector<std::uint8_t>* truth = nullptr;  ///< flat frame x cell (tree position), 1 = visible in the label pass
    const std::vector<RangeList>* oracle = nullptr;    ///< per flat frame
    const std::vector<std::uint32_t>* oracleKept = nullptr;
    const BucketTable* buckets = nullptr;
    const RangeList* constRanges = nullptr;
    const std::vector<std::uint8_t>* constDrawn = nullptr;
    std::uint32_t constKept = 0;
    std::size_t cells = 0;
    std::uint32_t horizon = 4;
    float tolPos = 0.05f;
    float tolDeg = 3.0f;
    float unitRadius = 1.0f;
    V3 rig{};
    float fovy = 60.0f;
    float aspect = 1.0f;
    float zNear = 0.01f;
    float zFar = 100.0f;
    std::uint32_t draws = 512;
    std::uint32_t computeReps = 16;
    std::size_t repeats = 1;
};

/// What one frame's decision produced (the timed part: CPU ns and the phase laps).
struct StepOut {
    std::uint64_t cpuNs = 0;
    PhaseSums ph;
    std::uint32_t kept = 0;
    std::uint8_t event = 0;
    std::uint8_t source = 0;
    std::uint8_t predHit = 0;
    std::int32_t predAge = 0;
    float feat[kNetInputs] = {}; ///< predictive: the features of this frame's inference (the GPU block repeats it)
};

const RangeList* ListFor(const Ctx& c, const ArmRun& arm, std::size_t flat) {
    switch (arm.spec.kind) {
        case ArmKind::Bucket:
        case ArmKind::Predictive: return &arm.ranges;
        case ArmKind::Constant: return c.constRanges;
        case ArmKind::Oracle: return &(*c.oracle)[flat];
        case ArmKind::Backface: return nullptr;
    }
    return nullptr;
}

/// The timed part of one frame: the decision and the submission of its draw. Nothing here waits for the GPU.
void StepFrame(const Ctx& c, ArmRun& arm, std::size_t flat, std::uint32_t frameIdx, std::uint32_t epoch, bool profile,
               StepOut& o) {
    const Pose& pose = (*c.poses)[flat];
    const Pose& older = (*c.poses)[frameIdx >= 2 ? flat - 2 : flat];
    const V3 eye = pose.pos;
    const Scene& s = *c.scene;
    Clock clk;
    clk.Start(profile);
    const std::uint64_t t0 = NowNs();
    const RangeList* list = nullptr;

    switch (arm.spec.kind) {
        case ArmKind::Backface: {
            const std::size_t slot = frameIdx & 1u;
            c.timed->FenceWait(slot);
            o.ph.sync += clk.Lap();
            // Per-frame back-face cull, timed: closed triangles whose plane faces away from the eye are dropped.
            std::uint32_t* stage = arm.stage.data();
            std::size_t kept = 0;
            const std::size_t T = s.triangles;
            for (std::size_t p = 0; p < T; ++p) {
                const bool culled = s.closedDraw[p] != 0 && Dot(s.normalDraw[p], eye - s.pointDraw[p]) <= 0.0f;
                arm.flags[p] = culled ? 0 : 1;
                if (!culled) {
                    stage[3 * kept] = s.weldedIndices[3 * p];
                    stage[3 * kept + 1] = s.weldedIndices[3 * p + 1];
                    stage[3 * kept + 2] = s.weldedIndices[3 * p + 2];
                    ++kept;
                }
            }
            o.ph.traverse += clk.Lap();
            c.timed->UploadRing(slot, stage, 3 * kept);
            o.ph.upload += clk.Lap();
            o.ph.bytes = 12 * kept;
            arm.kept = kept;
            o.kept = static_cast<std::uint32_t>(kept);
            o.source = kSourceBackface;
            if (kept > 0) {
                c.gl->glBindVertexArray(c.timed->Vao(1 + slot));
                c.view->DrawElements(static_cast<GLsizei>(3 * kept));
                o.ph.draws = 1;
            }
            break;
        }
        case ArmKind::Bucket: {
            const std::size_t k = NearestBucket(*c.buckets, pose, c.rig, c.unitRadius);
            o.ph.lookup += clk.Lap();
            o.kept = static_cast<std::uint32_t>(
                BuildFromSpans(c.buckets->spans[k], s.cells, eye, true, arm.drawn, arm.ranges));
            o.ph.traverse += clk.Lap();
            o.source = kSourceBucket;
            list = &arm.ranges;
            break;
        }
        case ArmKind::Predictive: {
            // The network runs on the GPU for the pose predicted `horizon` frames ahead; its mask goes into that frame's slot.
            const Pose predicted = Extrapolate(pose, older, static_cast<float>(c.horizon));
            PoseFeatures(predicted, c.rig, c.unitRadius, o.feat);
            o.ph.features += clk.Lap();
            const std::uint32_t slots = c.horizon + 1;
            const std::uint32_t target = frameIdx + c.horizon;
            arm.net->Infer(o.feat, target % slots);
            PredEntry& made = arm.ring[target % slots];
            made.epoch = epoch;
            made.targetFrame = target;
            made.predicted = predicted;
            o.ph.infer += clk.Lap(); // CPU side of the inference: uniforms, binds, one dispatch
            // This frame's own slot: usable when a pose was predicted for it and that pose is close to the real one.
            const PredEntry& mine = arm.ring[frameIdx % slots];
            const bool predictedForMe = mine.epoch == epoch && mine.targetFrame == frameIdx;
            const bool hit = predictedForMe && WithinTolerance(mine.predicted, pose, c.tolPos, c.unitRadius, c.tolDeg);
            o.predAge = predictedForMe ? static_cast<std::int32_t>(c.horizon) : 0;
            o.ph.decide += clk.Lap();
            if (hit) {
                arm.net->BuildDrawList(frameIdx % slots, eye); // GPU: mask and cone test into merged indirect commands
                o.ph.traverse += clk.Lap();
                o.source = kSourceExact;
                o.event = 1;
                o.predHit = 1;
                c.view->UseProgram();
                c.gl->glBindVertexArray(c.timed->Vao(0));
                arm.net->Draw();
                o.ph.draws = 1;
            } else {
                const std::size_t k = NearestBucket(*c.buckets, pose, c.rig, c.unitRadius);
                o.ph.lookup += clk.Lap();
                o.kept = static_cast<std::uint32_t>(
                    BuildFromSpans(c.buckets->spans[k], s.cells, eye, true, arm.drawn, arm.ranges));
                o.ph.traverse += clk.Lap();
                o.source = kSourceBucket;
                o.event = 2;
                c.view->UseProgram(); // the compute pass selected its own program
                list = &arm.ranges;
            }
            break;
        }
        case ArmKind::Constant:
            o.kept = c.constKept;
            o.source = kSourceConstant;
            list = c.constRanges;
            break;
        case ArmKind::Oracle:
            o.kept = (*c.oracleKept)[flat];
            o.source = kSourceOracle;
            list = &(*c.oracle)[flat];
            break;
    }

    if (arm.spec.kind != ArmKind::Backface && list != nullptr && !list->counts.empty()) {
        c.gl->glBindVertexArray(c.timed->Vao(0)); // the static index buffer (the last arm may have left a ring slot bound)
        c.view->DrawRanges(list->counts.data(), list->offsets.data(), static_cast<int>(list->counts.size()));
        o.ph.draws = 1;
    }
    o.ph.submit += clk.Lap(); // the draw submission (every arm)
    o.cpuNs = NowNs() - t0;
}

/// The draw used by the GPU block (one repetition of the frame's draw).
void DrawOnce(const Ctx& c, const ArmRun& arm, const RangeList* list, std::size_t kept, bool gpuList) {
    if (gpuList) {
        arm.net->Draw();
    } else if (arm.spec.kind == ArmKind::Backface) {
        if (kept > 0) c.view->DrawElements(static_cast<GLsizei>(3 * kept));
    } else if (list != nullptr && !list->counts.empty()) {
        c.view->DrawRanges(list->counts.data(), list->offsets.data(), static_cast<int>(list->counts.size()));
    }
}

/// Untimed after the frame: the drawn cells, the holes against the label pass, and the frame's row.
void PostFrame(const Ctx& c, ArmRun& arm, std::size_t flat, const StepOut& o) {
    const Scene& s = *c.scene;
    const std::size_t C = c.cells;
    std::uint32_t hitKept = 0;
    std::uint32_t hitRanges = 0;
    switch (arm.spec.kind) {
        case ArmKind::Backface:
            for (std::size_t q = 0; q < C; ++q) {
                const Cell& cell = s.cells[q];
                std::uint8_t any = 0;
                for (std::uint32_t t = cell.firstTriangle; t < cell.firstTriangle + cell.triangles && any == 0; ++t) {
                    any = arm.flags[t];
                }
                arm.drawn[q] = any;
            }
            break;
        case ArmKind::Constant:
            std::copy(c.constDrawn->begin(), c.constDrawn->end(), arm.drawn.begin());
            break;
        case ArmKind::Oracle:
            std::copy(c.truth->begin() + static_cast<std::ptrdiff_t>(flat * C),
                      c.truth->begin() + static_cast<std::ptrdiff_t>((flat + 1) * C), arm.drawn.begin());
            break;
        case ArmKind::Predictive:
            if (o.predHit != 0) {
                // Untimed read-back (after the frame's glFinish): the cells the GPU list drew, for the holes and the row.
                arm.net->ReadFlags(arm.flagsRead);
                hitRanges = arm.net->ReadRunCount();
                for (std::size_t q = 0; q < C; ++q) {
                    arm.drawn[q] = arm.flagsRead[q] != 0 ? 1 : 0;
                    if (arm.drawn[q] != 0) hitKept += s.cells[q].triangles;
                }
            }
            break; // on a fallback frame the range builder already set the drawn cells
        case ArmKind::Bucket:
            break; // the range builder already set the drawn cells
    }
    std::uint32_t cellsDrawn = 0;
    std::uint32_t holes = 0;
    const std::uint8_t* truthRow = c.truth->data() + flat * C;
    for (std::size_t q = 0; q < C; ++q) {
        cellsDrawn += arm.drawn[q];
        if (truthRow[q] != 0 && arm.drawn[q] == 0) ++holes;
    }
    const RangeList* list = ListFor(c, arm, flat);
    FrameMeta& m = arm.meta[flat];
    if (arm.spec.kind == ArmKind::Backface) {
        m.ranges = o.kept > 0 ? 1u : 0u; // one glDrawElements of the kept indices
    } else {
        m.ranges = list != nullptr ? static_cast<std::uint32_t>(list->counts.size()) : 0u;
    }
    m.cellsDrawn = cellsDrawn;
    m.triangles = o.kept;
    if (o.predHit != 0) {
        m.ranges = hitRanges;
        m.triangles = hitKept;
    }
    m.holes = holes;
    m.predAge = o.predAge;
    m.predHit = o.predHit;
    m.source = o.source;
}

void AddPhases(ArmRun& arm, const StepOut& o, std::uint64_t gpuPerDraw, std::uint64_t gpuCompute, std::uint64_t gpuTotal) {
    PhaseSums p = o.ph;
    p.n = 1;
    p.cpuTotal = o.cpuNs;
    p.gpuDraw = gpuPerDraw;
    p.gpuCompute = gpuCompute;
    p.gpuTotal = gpuTotal;
    arm.sums[0].Add(p);
    if (o.event != 0) arm.sums[o.event].Add(p);
}

/// One arm over all paths for one round (collect: keep the gated samples; profile: keep the phase sums).
void RunArm(const Ctx& c, ArmRun& arm, bool collect, std::size_t round, bool profile, std::uint32_t& epochCounter) {
    for (const PathInfo& path : *c.paths) {
        const std::uint32_t epoch = ++epochCounter;
        for (std::uint32_t f = 0; f < path.frames; ++f) {
            const std::size_t flat = path.start + f;
            const Pose& pose = (*c.poses)[flat];
            float mvp[16];
            BuildViewProj(pose, c.fovy, c.aspect, c.zNear, c.zFar, mvp);
            c.view->SetViewProj(mvp);

            StepOut o;
            StepFrame(c, arm, flat, f, epoch, profile, o);

            // GPU block, outside the timed frame. A predictive arm first repeats its compute passes `computeReps` times
            // inside one query (the inference of this frame, and the draw-list pass on a hit: the same inputs, so the
            // buffers end as the frame left them). Then every arm repeats its draw `draws` times inside one query. The
            // frame's GPU time is compute per repeat + draw per repeat.
            const bool gpuList = o.predHit != 0;
            if (arm.net) {
                const std::uint32_t slots = c.horizon + 1;
                c.computeTimer->Begin();
                for (std::uint32_t r = 0; r < c.computeReps; ++r) {
                    arm.net->Infer(o.feat, (f + c.horizon) % slots);
                    if (gpuList) arm.net->BuildDrawList(f % slots, pose.pos);
                }
                c.computeTimer->End();
                c.view->UseProgram();
            }
            c.view->Clear();
            if (arm.spec.kind == ArmKind::Backface) {
                c.gl->glBindVertexArray(c.timed->Vao(1 + (f & 1u)));
            } else {
                c.gl->glBindVertexArray(c.timed->Vao(0));
            }
            const RangeList* list = ListFor(c, arm, flat);
            c.timer->Begin();
            for (std::uint32_t d = 0; d < c.draws; ++d) DrawOnce(c, arm, list, arm.kept, gpuList);
            c.timer->End();
            GlFinish();
            const std::uint64_t drawTotal = c.timer->Elapsed();
            const std::uint64_t computeTotal = arm.net ? c.computeTimer->Elapsed() : 0;
            const std::uint64_t gpuPerDraw = c.draws > 0 ? drawTotal / c.draws : 0;
            const std::uint64_t gpuCompute = c.computeReps > 0 ? computeTotal / c.computeReps : 0;
            if (arm.spec.kind == ArmKind::Backface) c.timed->FenceSet(f & 1u);

            PostFrame(c, arm, flat, o);
            if (collect) {
                arm.cpu[flat * c.repeats + round] = o.cpuNs;
                arm.gpu[flat * c.repeats + round] = gpuPerDraw + gpuCompute; // the inference is inside the gated GPU time
            }
            if (profile) AddPhases(arm, o, gpuPerDraw, gpuCompute, drawTotal + computeTotal);
        }
    }
}

/// Round order: one shuffle of the arms, redrawn until its first arm is not the last arm of the previous round. Each arm is one
/// unit per round, so no arm repeats inside a round.
std::vector<std::size_t> RoundOrder(std::mt19937& rng, std::size_t arms, int previous) {
    std::vector<std::size_t> order(arms);
    for (int attempt = 0; attempt < 10000; ++attempt) {
        for (std::size_t i = 0; i < arms; ++i) order[i] = i;
        for (std::size_t i = arms; i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
        if (arms <= 1 || static_cast<int>(order[0]) != previous) return order;
    }
    throw std::runtime_error("no round order avoids the previous arm");
}

std::uint64_t MedianOf(std::vector<std::uint64_t>& v) {
    if (v.empty()) return 0;
    std::nth_element(v.begin(), v.begin() + static_cast<std::ptrdiff_t>(v.size() / 2), v.end());
    return v[v.size() / 2];
}

const char* SourceName(std::uint8_t s) {
    switch (s) {
        case kSourceExact: return "exact";
        case kSourceBucket: return "bucket";
        case kSourceConstant: return "constant";
        case kSourceBackface: return "backface";
        case kSourceOracle: return "oracle";
        default: return "unknown";
    }
}

bool WriteFrames(const std::string& path, const std::vector<ArmRun>& arms, const std::vector<PathInfo>& paths,
                 const std::string& header, std::size_t repeats) {
    std::ofstream f(path);
    if (!f) return false;
    f << header;
    f << "frame,path,arm,source,cells_drawn,triangles_drawn,ranges,pred_age,pred_hit,cpu_frame_ns,gpu_ns_median,gpu_ns_min,"
         "holes_cells,resident_bytes\n";
    const std::size_t R = repeats;
    for (const ArmRun& arm : arms) {
        for (const PathInfo& p : paths) {
            for (std::uint32_t fr = 0; fr < p.frames; ++fr) {
                const std::size_t flat = p.start + fr;
                std::vector<std::uint64_t> cpuV(arm.cpu.begin() + static_cast<std::ptrdiff_t>(flat * R),
                                                arm.cpu.begin() + static_cast<std::ptrdiff_t>((flat + 1) * R));
                std::vector<std::uint64_t> gpuV(arm.gpu.begin() + static_cast<std::ptrdiff_t>(flat * R),
                                                arm.gpu.begin() + static_cast<std::ptrdiff_t>((flat + 1) * R));
                const std::uint64_t gpuMin = gpuV.empty() ? 0 : *std::min_element(gpuV.begin(), gpuV.end());
                const std::uint64_t cpuMed = MedianOf(cpuV);
                const std::uint64_t gpuMed = MedianOf(gpuV);
                const FrameMeta& m = arm.meta[flat];
                f << fr << ',' << p.id << ',' << arm.spec.name << ',' << SourceName(m.source) << ',' << m.cellsDrawn << ','
                  << m.triangles << ',' << m.ranges << ',' << m.predAge << ',' << static_cast<int>(m.predHit) << ','
                  << cpuMed << ',' << gpuMed << ',' << gpuMin << ',' << m.holes << ',' << arm.residentBytes << '\n';
            }
        }
    }
    return static_cast<bool>(f);
}

bool WritePhases(const std::string& path, const std::vector<ArmRun>& arms, const std::string& mesh,
                 const std::string& header) {
    std::ofstream f(path);
    if (!f) return false;
    f << header;
    // Every time column is a mean per frame of the profile pass (ns). The eight CPU phases (lookup .. submit) add up to
    // cpu_total_ns less the clock reads. gpu_compute_ns: the compute passes of one frame (the inference, plus the draw-list
    // pass on a hit); gpu_draw_ns: one draw; gpu_total_ns: both query totals (compute_reps and draws repeats).
    f << "mesh,seed,arm,event,n_events,lookup_ns,traverse_ns,features_ns,infer_ns,decide_ns,upload_ns,sync_ns,submit_ns,"
         "gpu_draw_ns,gpu_compute_ns,cpu_total_ns,gpu_total_ns,n_infer_calls,n_draw_calls,bytes_uploaded,alloc_count\n";
    static const char* kEventNames[kEvents] = { "all", "hit", "fallback" };
    for (const ArmRun& arm : arms) {
        const bool predictive = arm.spec.kind == ArmKind::Predictive;
        for (std::size_t ev = 0; ev < kEvents; ++ev) {
            if (ev > 0 && !predictive) continue;
            const PhaseSums& s = arm.sums[ev];
            if (s.n == 0 && ev > 0) continue;
            const double n = s.n > 0 ? static_cast<double>(s.n) : 1.0;
            char buf[512];
            std::snprintf(buf, sizeof buf,
                          "%s,%s,%s,%s,%llu,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.3f,%.3f,%.1f,0\n",
                          BaseName(mesh).c_str(), arm.seed.c_str(), arm.spec.name.c_str(), kEventNames[ev],
                          static_cast<unsigned long long>(s.n), s.lookup / n, s.traverse / n, s.features / n, s.infer / n,
                          s.decide / n, s.upload / n, s.sync / n, s.submit / n, s.gpuDraw / n, s.gpuCompute / n,
                          s.cpuTotal / n, s.gpuTotal / n, predictive ? 1.0 : 0.0, s.draws / n, s.bytes / n);
            f << buf;
        }
    }
    return static_cast<bool>(f);
}

int RunTime(const Args& a) {
    if (a.groups.empty() || a.tree.empty() || a.triOrder.empty() || a.buckets.empty() || a.bucketRanges.empty() ||
        a.bucketCentres.empty() || a.constantPath.empty() || a.paths.empty() || a.armsList.empty() || a.out.empty()) {
        std::fprintf(stderr, "%s time needs --groups, --tree, --tri-order, --buckets, --bucket-ranges, --bucket-centres,\n"
                             "  --constant, --paths, --arms and --out\n",
                     kTag);
        return 2;
    }
    if (a.repeats == 0 || a.draws == 0 || a.computeReps == 0) {
        std::fprintf(stderr, "%s --repeats, --draws and --compute-reps must be at least 1\n", kTag);
        return 2;
    }
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s not on AC power (%s); pass --allow-battery to run anyway\n", kTag,
                     powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }
    const std::uint64_t wallStart = NowNs();

    std::string err;
    Scene scene;
    if (!LoadScene(a, scene, err, false)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::size_t cells = scene.cells.size();
    const std::size_t T = scene.triangles;

    std::vector<Pose> poses;
    std::vector<PathInfo> paths;
    if (!ReadPaths(a.paths, poses, paths, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    BucketTable buckets;
    buckets.cells = cells;
    if (!ReadBucketCentres(a.bucketCentres, buckets, err) ||
        !CheckBucketMaskFile(a.buckets, buckets.centres.size(), cells, err) ||
        !ReadSpanTable(a.bucketRanges, cells, buckets.spans, err) || buckets.spans.size() != buckets.centres.size()) {
        if (err.empty()) err = a.bucketRanges + ": bucket count differs from the centres";
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    std::vector<std::uint8_t> constTree;
    if (!ReadGroupMaskInTreeOrder(a.constantPath, scene, constTree, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    RangeList constRanges;
    std::vector<std::uint8_t> constDrawn(cells, 0);
    constRanges.Reserve(cells);
    const std::uint32_t constKept = static_cast<std::uint32_t>(
        BuildFromMask(constTree, scene.cells, V3{}, false, constDrawn, constRanges));
    std::uint64_t bucketBytes = 0;
    for (const auto& sp : buckets.spans) bucketBytes += 8ull * sp.size();
    bucketBytes += 24ull * buckets.centres.size();

    // Arms: names, and the nets they need.
    std::vector<ArmSpec> specs;
    {
        const std::string list = a.armsList;
        std::size_t at = 0;
        while (at <= list.size()) {
            const std::size_t comma = list.find(',', at);
            const std::string name = list.substr(at, comma == std::string::npos ? std::string::npos : comma - at);
            at = comma == std::string::npos ? list.size() + 1 : comma + 1;
            if (name.empty()) continue;
            ArmSpec s;
            s.name = name;
            if (name == "backface" || name == "backface_b") {
                s.kind = ArmKind::Backface;
            } else if (name == "bucket_only") {
                s.kind = ArmKind::Bucket;
            } else if (name == "constant") {
                s.kind = ArmKind::Constant;
            } else if (name == "oracle") {
                s.kind = ArmKind::Oracle;
            } else if (name.rfind("predictive_", 0) == 0) {
                const std::string seed = name.substr(std::string("predictive_").size());
                std::size_t found = a.nets.size();
                for (std::size_t n = 0; n < a.nets.size(); ++n) {
                    if (a.nets[n].seed == seed) found = n;
                }
                if (found == a.nets.size()) {
                    std::fprintf(stderr, "%s arm %s needs --net %s=PATH:TAU\n", kTag, name.c_str(), seed.c_str());
                    return 2;
                }
                s.kind = ArmKind::Predictive;
                s.net = found;
            } else {
                std::fprintf(stderr, "%s unknown arm %s\n", kTag, name.c_str());
                return 2;
            }
            specs.push_back(s);
        }
    }
    if (specs.empty()) {
        std::fprintf(stderr, "%s no arm to run\n", kTag);
        return 2;
    }

    // Window, GL, buffers, label pass, timer.
    RaylibWindow window(kTool);
    GlApi gl;
    if (!LoadGlApi(gl, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const float zNear = 0.01f * a.unitRadius;
    const float zFar = 100.0f * a.unitRadius;
    ViewRenderer view;
    if (!view.Init(gl, static_cast<int>(a.width), static_cast<int>(a.height), err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    MeshBuffers timed;
    MeshBuffers labels;
    GpuTimer timer;
    GpuTimer computeTimer;
    if (!timed.Create(gl, scene.timedVerts, scene.weldedIndices, 3 * T, err) ||
        !labels.Create(gl, scene.labelVerts, scene.labelIndices, 0, err) || !timer.Create(gl, err) ||
        !computeTimer.Create(gl, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::string renderer = GlString(0x1F01);
    const std::string glVersion = GlString(0x1F02);
    const std::string cpu = CpuBrand();
    const double loadSeconds = static_cast<double>(NowNs() - wallStart) * 1e-9;
    const std::uint64_t labelStart = NowNs();

    // Label pass for every timed frame (untimed): the visible cells, the holes reference and the oracle mask.
    const std::size_t flatCount = poses.size();
    std::vector<std::uint8_t> truth(flatCount * cells, 0);
    std::vector<std::uint8_t> rgba;
    for (std::size_t i = 0; i < flatCount; ++i) {
        RenderVisible(gl, view, labels, poses[i], a.fovy, zNear, zFar, T, cells, rgba, truth.data() + i * cells);
    }
    std::vector<RangeList> oracle(flatCount);
    std::vector<std::uint32_t> oracleKept(flatCount, 0);
    {
        std::vector<std::uint8_t> scratch(cells, 0);
        for (std::size_t i = 0; i < flatCount; ++i) {
            oracle[i].Reserve(cells);
            const std::span<const std::uint8_t> row(truth.data() + i * cells, cells);
            oracleKept[i] = static_cast<std::uint32_t>(BuildFromMask(row, scene.cells, V3{}, false, scratch, oracle[i]));
        }
    }
    view.BeginPass(false);
    const double labelSeconds = static_cast<double>(NowNs() - labelStart) * 1e-9;

    // The networks (one per predictive arm) go to the GPU before any timing: weights, mask slots, draw list.
    bool indirectCount = true;
    std::vector<ArmRun> arms;
    arms.reserve(specs.size());
    const std::uint64_t vertexBytes = 4ull * sizeof(float) * (scene.timedVerts.size() / 4);
    const std::uint64_t indexBytes = 4ull * scene.weldedIndices.size();
    for (const ArmSpec& s : specs) {
        ArmRun arm;
        arm.spec = s;
        arm.drawn.assign(cells, 0);
        arm.ranges.Reserve(cells);
        arm.meta.assign(flatCount, FrameMeta{});
        arm.cpu.assign(flatCount * a.repeats, 0);
        arm.gpu.assign(flatCount * a.repeats, 0);
        arm.residentBytes = vertexBytes + indexBytes;
        if (s.kind == ArmKind::Backface) {
            arm.stage.assign(3 * T, 0);
            arm.flags.assign(T, 0);
            arm.residentBytes += 2ull * indexBytes; // the two ring slots
        }
        if (s.kind == ArmKind::Bucket || s.kind == ArmKind::Predictive) arm.residentBytes += bucketBytes;
        if (s.kind == ArmKind::Constant) arm.residentBytes += cells;
        if (s.kind == ArmKind::Predictive) {
            const NetSpec& n = a.nets[s.net];
            arm.seed = n.seed;
            NetWeights weights;
            arm.net = std::make_unique<GpuMaskNet>();
            if (!ReadNetWeights(n.path, weights, err) ||
                !arm.net->Create(gl, weights, scene.order, scene.cells, n.tau, a.horizon + 1, err)) {
                std::fprintf(stderr, "%s network %s: %s\n", kTag, n.seed.c_str(), err.c_str());
                return 2;
            }
            arm.ring.assign(a.horizon + 1, PredEntry{});
            arm.flagsRead.assign(cells, 0);
            arm.residentBytes += arm.net->ResidentBytes();
            indirectCount = indirectCount && arm.net->IndirectCount();
        }
        if (s.kind == ArmKind::Constant) arm.drawn = constDrawn;
        arms.push_back(std::move(arm));
    }

    view.UseProgram(); // creating the compute programs changed the current program

    Ctx c;
    c.gl = &gl;
    c.view = &view;
    c.timed = &timed;
    c.timer = &timer;
    c.computeTimer = &computeTimer;
    c.computeReps = a.computeReps;
    c.scene = &scene;
    c.poses = &poses;
    c.paths = &paths;
    c.truth = &truth;
    c.oracle = &oracle;
    c.oracleKept = &oracleKept;
    c.buckets = &buckets;
    c.constRanges = &constRanges;
    c.constDrawn = &constDrawn;
    c.constKept = constKept;
    c.cells = cells;
    c.horizon = a.horizon;
    c.tolPos = a.tolPos;
    c.tolDeg = a.tolDeg;
    c.unitRadius = a.unitRadius;
    c.rig = a.target;
    c.fovy = a.fovy;
    c.aspect = static_cast<float>(a.width) / static_cast<float>(a.height);
    c.zNear = zNear;
    c.zFar = zFar;
    c.draws = a.draws;
    c.repeats = a.repeats;

    // Gated rounds: warmup rounds are not kept. One unit per arm per round, in a shuffled order.
    const std::uint64_t loopStart = NowNs();
    std::mt19937 rng(a.orderSeed);
    std::uint32_t epochCounter = 0;
    int previous = kNoUnit;
    const std::uint32_t totalRounds = a.warmup + a.repeats;
    for (std::uint32_t r = 0; r < totalRounds; ++r) {
        const std::vector<std::size_t> order = RoundOrder(rng, arms.size(), previous);
        previous = static_cast<int>(order.back());
        for (std::size_t idx : order) {
            RunArm(c, arms[idx], r >= a.warmup, r >= a.warmup ? r - a.warmup : 0, false, epochCounter);
        }
    }
    // Profile pass after the gated rounds: phase sums per arm, one pass each.
    for (ArmRun& arm : arms) RunArm(c, arm, false, 0, true, epochCounter);
    const double loopSeconds = static_cast<double>(NowNs() - loopStart) * 1e-9;
    view.EndPass();
    timed.Release();
    labels.Release();
    const int powerEnd = nosp::tools::AcLineStatus();
    const double seconds = static_cast<double>(NowNs() - wallStart) * 1e-9;

    std::string header;
    header += Hdr("tool", kTool);
    header += Hdr("mode", "time");
    header += Hdr("renderer", renderer);
    header += Hdr("cpu", cpu);
    header += Hdr("power_start", std::to_string(powerStart));
    header += Hdr("power_end", std::to_string(powerEnd));
    header += Hdr("order_seed", std::to_string(a.orderSeed));
    header += Hdr("warmup", std::to_string(a.warmup));
    header += Hdr("repeats", std::to_string(a.repeats));
    header += Hdr("draws", std::to_string(a.draws));
    header += Hdr("compute_reps", std::to_string(a.computeReps));
    header += Hdr("inference", "gpu_compute");
    header += Hdr("draw_list", indirectCount ? "indirect_count" : "zero_count");
    header += Hdr("gl_version", glVersion);
    header += Hdr("rounds_run", std::to_string(a.warmup + a.repeats + 1)); // warmup, kept, and the profile pass
    header += Hdr("load_seconds", std::to_string(loadSeconds));
    header += Hdr("label_seconds", std::to_string(labelSeconds));
    header += Hdr("loop_seconds", std::to_string(loopSeconds));
    header += Hdr("horizon", std::to_string(a.horizon));
    header += Hdr("tol_pos", std::to_string(a.tolPos));
    header += Hdr("tol_deg", std::to_string(a.tolDeg));
    header += Hdr("triangles", std::to_string(T));
    header += Hdr("cells", std::to_string(cells));
    header += Hdr("seconds", std::to_string(seconds));
    header += Hdr("buffers", timed.Persistent() ? "persistent" : "subdata_fenced");
    header += Hdr("discrete_exports", std::to_string(kDiscreteExportsCompiled));
    header += Hdr("allow_battery", a.allowBattery ? "1" : "0");
    std::fprintf(stderr, "%s time: %zu arms, %zu paths, %zu frames, %u rounds kept\n", kTag, arms.size(), paths.size(),
                 flatCount, a.repeats);

    const std::string framesPath = a.out + "_frames.csv";
    const std::string phasesPath = a.out + "_phases.csv";
    bool ok = WriteFrames(framesPath, arms, paths, header, a.repeats);
    ok = ok && WritePhases(phasesPath, arms, a.mesh.empty() ? std::string("bunny") : a.mesh, header);
    if (!ok) {
        std::fprintf(stderr, "%s could not write %s or %s\n", kTag, framesPath.c_str(), phasesPath.c_str());
        return 1;
    }
    return 0;
}

// ---- netcheck mode and the GPU checks -------------------------------------------------------------------------------

constexpr std::uint32_t kTimingReps = 256;

/// GPU nanoseconds of one inference (one compute pass), from one query over kTimingReps repeats; \p cpuNs gets the CPU
/// nanoseconds to submit one. Untimed helper of netcheck and the self-check.
std::uint64_t TimeInference(const GpuMaskNet& net, const GpuTimer& timer, const float* feat, std::uint64_t& cpuNs) {
    for (std::uint32_t r = 0; r < 16; ++r) net.Infer(feat, 0); // warm
    GlFinish();
    timer.Begin();
    const std::uint64_t t0 = NowNs();
    for (std::uint32_t r = 0; r < kTimingReps; ++r) net.Infer(feat, 0);
    cpuNs = (NowNs() - t0) / kTimingReps;
    timer.End();
    GlFinish();
    return timer.Elapsed() / kTimingReps;
}

/// Placeholder cells for a network checked without a mesh: all removable, one triangle each.
std::vector<Cell> PlainCells(std::size_t n) {
    std::vector<Cell> cells(n);
    for (std::size_t i = 0; i < n; ++i) {
        cells[i].firstTriangle = static_cast<std::uint32_t>(i);
        cells[i].triangles = 1;
        cells[i].firstIndex = static_cast<std::uint32_t>(3 * i);
        cells[i].indexCount = 3;
        cells[i].removable = 1;
    }
    return cells;
}

int RunNetCheck(const Args& a) {
    if (a.weights.empty() || a.poses.empty() || a.out.empty()) {
        std::fprintf(stderr, "%s netcheck needs --weights, --poses and --out\n", kTag);
        return 2;
    }
    std::string err;
    NetWeights w;
    std::vector<Pose> poses;
    if (!ReadNetWeights(a.weights, w, err) || !ReadPosesOnly(a.poses, poses, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.empty() ? "no poses" : err.c_str());
        return 2;
    }
    const std::size_t cells = w.cells;
    RaylibWindow window(kTool);
    GlApi gl;
    if (!LoadGlApi(gl, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::vector<Cell> plain = PlainCells(cells);
    GpuMaskNet net;
    GpuTimer timer;
    if (!net.Create(gl, w, {}, plain, a.tau, 1, err) || !timer.Create(gl, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    std::unique_ptr<Ort::Env> env;
    std::unique_ptr<NetRunner> onnx;
    if (!a.onnx.empty()) {
        try {
            env = std::make_unique<Ort::Env>(ORT_LOGGING_LEVEL_WARNING, "nosp_x126_free_view");
            onnx = std::make_unique<NetRunner>(*env, a.onnx, cells);
        } catch (const std::exception& e) {
            std::fprintf(stderr, "%s %s\n", kTag, e.what());
            return 2;
        }
    }

    std::vector<float> gpu(cells);
    std::vector<float> ref(cells);
    std::vector<std::uint32_t> mask(cells);
    std::vector<float> all(poses.size() * cells);
    double maxRef = 0.0;
    double maxOnnx = 0.0;
    std::uint64_t maskRef = 0;
    std::uint64_t maskOnnx = 0;
    float feat[kNetInputs] = {};
    for (std::size_t i = 0; i < poses.size(); ++i) {
        PoseFeatures(poses[i], a.target, a.unitRadius, feat);
        net.Infer(feat, 0);
        GlFinish();
        net.ReadProbs(gpu);
        net.ReadMask(0, mask);
        CpuForward(w, feat, ref);
        if (onnx) onnx->Infer(feat);
        for (std::size_t c = 0; c < cells; ++c) {
            all[i * cells + c] = gpu[c];
            maxRef = std::max(maxRef, static_cast<double>(std::fabs(gpu[c] - ref[c])));
            if ((mask[c] != 0) != (ref[c] >= a.tau)) ++maskRef;
            if (onnx) {
                const float o = onnx->Probs()[c];
                maxOnnx = std::max(maxOnnx, static_cast<double>(std::fabs(gpu[c] - o)));
                if ((mask[c] != 0) != (o >= a.tau)) ++maskOnnx;
            }
        }
    }
    std::uint64_t cpuNs = 0;
    const std::uint64_t gpuNs = TimeInference(net, timer, feat, cpuNs);
    const std::string renderer = GlString(0x1F01);
    const std::string glVersion = GlString(0x1F02);

    bool ok = true;
    {
        std::ofstream f(a.out + "_gpu_probs.bin", std::ios::binary);
        f.write(reinterpret_cast<const char*>(all.data()), static_cast<std::streamsize>(all.size() * sizeof(float)));
        ok = ok && static_cast<bool>(f);
    }
    {
        std::ofstream f(a.out + "_netcheck.txt");
        char buf[1024];
        std::snprintf(buf, sizeof buf,
                      "tool=%s\nmode=netcheck\nrenderer=%s\ngl_version=%s\nposes=%zu\ncells=%zu\ntau=%.9g\ntolerance=%.9g\n"
                      "max_abs_diff_cpu_ref=%.9g\nmask_cells_differ_cpu_ref=%llu\nonnx=%d\nmax_abs_diff_onnx=%.9g\n"
                      "mask_cells_differ_onnx=%llu\nmask_cells_total=%llu\ngpu_infer_ns=%llu\ncpu_submit_ns=%llu\n"
                      "timing_reps=%u\n",
                      kTool, renderer.c_str(), glVersion.c_str(), poses.size(), cells, static_cast<double>(a.tau),
                      static_cast<double>(a.maxDiff), maxRef, static_cast<unsigned long long>(maskRef), onnx ? 1 : 0, maxOnnx,
                      static_cast<unsigned long long>(maskOnnx), static_cast<unsigned long long>(poses.size() * cells),
                      static_cast<unsigned long long>(gpuNs), static_cast<unsigned long long>(cpuNs), kTimingReps);
        f << buf;
        ok = ok && static_cast<bool>(f);
    }
    std::fprintf(stderr,
                 "%s netcheck: %zu poses x %zu cells; GPU against the CPU pass: largest difference %.3g, %llu mask cells differ; "
                 "against ONNX: %s%.3g, %llu mask cells differ; GPU inference %llu ns, CPU submit %llu ns\n",
                 kTag, poses.size(), cells, maxRef, static_cast<unsigned long long>(maskRef), onnx ? "" : "(no --onnx) ", maxOnnx,
                 static_cast<unsigned long long>(maskOnnx), static_cast<unsigned long long>(gpuNs),
                 static_cast<unsigned long long>(cpuNs));
    if (!ok) {
        std::fprintf(stderr, "%s could not write %s_netcheck.txt or %s_gpu_probs.bin\n", kTag, a.out.c_str(), a.out.c_str());
        return 1;
    }
    return (maxRef <= a.maxDiff && maxOnnx <= a.maxDiff) ? 0 : 1;
}

/// A network with fixed pseudo-random weights (a small LCG; no file): the self-check's GPU test subject.
NetWeights SyntheticNet(std::uint32_t h, std::uint32_t cells) {
    NetWeights w;
    w.inputs = static_cast<std::uint32_t>(kNetInputs);
    w.h1 = h;
    w.h2 = h;
    w.cells = cells;
    std::uint32_t state = 126u;
    auto fill = [&](std::vector<float>& v, std::size_t n, float scale) {
        v.resize(n);
        for (float& x : v) {
            state = state * 1664525u + 1013904223u;
            x = (static_cast<float>(state >> 8) / 16777216.0f - 0.5f) * 2.0f * scale;
        }
    };
    fill(w.w1, static_cast<std::size_t>(h) * kNetInputs, 0.5f);
    fill(w.b1, h, 0.1f);
    fill(w.w2, static_cast<std::size_t>(h) * h, 0.15f);
    fill(w.b2, h, 0.1f);
    fill(w.w3, static_cast<std::size_t>(cells) * h, 0.15f);
    fill(w.b3, cells, 0.5f);
    return w;
}

/// The GPU part of the self-check: the compute network against the plain CPU pass, the mask against the threshold, the draw
/// list against the CPU range rule, the indirect draw against what it must put on screen, and the inference time.
void SelfCheckGpu(const std::function<void(bool, const char*)>& expect) {
    RaylibWindow window(kTool);
    GlApi gl;
    std::string err;
    const bool loaded = LoadGlApi(gl, err);
    expect(loaded, "gpu: the GL entry points load");
    if (!loaded) return;
    expect(GlVersionAtLeast(gl, 4, 3), "gpu: the context is OpenGL 4.3 or newer");
    if (!GlVersionAtLeast(gl, 4, 3)) return;
    GpuTimer timer;
    if (!timer.Create(gl, err)) {
        expect(false, "gpu: a timer query is created");
        return;
    }
    const float tol = 1e-4f;
    const float tau = 0.3f;
    const float poseFeat[4][kNetInputs] = {
        { 0.5f, 1.2f, -2.0f, 0.0f, 0.0f, 1.0f, 0.0f, 1.0f, 0.0f },
        { -1.5f, 0.4f, 0.8f, 0.6f, 0.0f, -0.8f, 0.0f, 1.0f, 0.0f },
        { 2.5f, 2.0f, 2.5f, -0.577f, -0.577f, -0.577f, -0.408f, 0.816f, -0.408f },
        { 0.0f, 3.0f, 0.1f, 0.0f, -1.0f, 0.0f, 0.0f, 0.0f, 1.0f },
    };

    // 1. Network outputs. Cells on a sphere with outward normal cones; the tree order is the reverse of the group order.
    for (const std::uint32_t n : { 1372u, 8192u }) {
        const NetWeights w = SyntheticNet(128, n);
        std::vector<Cell> cells = PlainCells(n);
        std::vector<std::uint32_t> order(n);
        for (std::uint32_t p = 0; p < n; ++p) {
            order[p] = n - 1 - p;
            const float u = (static_cast<float>(p) + 0.5f) / static_cast<float>(n);
            const float th = std::acos(1.0f - 2.0f * u);
            const float ph = 2.399963f * static_cast<float>(p);
            const V3 d{ std::sin(th) * std::cos(ph), std::cos(th), std::sin(th) * std::sin(ph) };
            cells[p].center = d;
            cells[p].radius = 0.05f;
            cells[p].axis = d;
            cells[p].cosCone = std::cos(0.35f);
            cells[p].sinCone = std::sin(0.35f);
            cells[p].removable = (p % 7u) != 0u ? 1 : 0;
        }
        GpuMaskNet net;
        if (!net.Create(gl, w, order, cells, tau, 5, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            expect(false, "gpu: the network is created");
            return;
        }
        std::vector<float> gpu(n);
        std::vector<float> ref(n);
        std::vector<std::uint32_t> mask(n);
        std::vector<std::uint32_t> flags(n);
        std::vector<std::uint8_t> keep(n);
        std::vector<std::uint8_t> drawn(n);
        RangeList list;
        list.Reserve(n);
        double maxDiff = 0.0;
        std::size_t maskOwn = 0;
        std::size_t maskRef = 0;
        std::size_t flagDiff = 0;
        std::size_t runDiff = 0;
        std::size_t keptSome = 0;
        for (std::uint32_t k = 0; k < 4; ++k) {
            const std::uint32_t slot = k + 1;
            net.Infer(poseFeat[k], slot);
            const V3 eye{ 3.0f * poseFeat[k][3] + 0.2f, 3.0f * poseFeat[k][4], 3.0f * poseFeat[k][5] - 0.1f };
            net.BuildDrawList(slot, eye);
            GlFinish();
            net.ReadProbs(gpu);
            net.ReadMask(slot, mask);
            net.ReadFlags(flags);
            CpuForward(w, poseFeat[k], ref);
            for (std::uint32_t p = 0; p < n; ++p) {
                const float r = ref[order[p]];
                maxDiff = std::max(maxDiff, static_cast<double>(std::fabs(gpu[p] - r)));
                const bool own = gpu[p] >= tau || cells[p].removable == 0;
                if ((mask[p] != 0) != own) ++maskOwn;
                if ((mask[p] != 0) != (r >= tau || cells[p].removable == 0)) ++maskRef;
                keep[p] = mask[p] != 0 ? 1 : 0;
                keptSome += keep[p];
            }
            // The draw list against the CPU rule on the same mask: same cells, and the runs split as the shader splits them.
            BuildFromMask(keep, cells, eye, true, drawn, list);
            std::uint32_t runs = 0;
            for (std::uint32_t p = 0; p < n; ++p) {
                if ((flags[p] != 0) != (drawn[p] != 0)) ++flagDiff;
                if (flags[p] != 0 && (p == 0 || p % kRunCap == 0 || flags[p - 1] == 0)) ++runs;
            }
            if (runs != net.ReadRunCount()) ++runDiff;
        }
        std::uint64_t cpuNs = 0;
        const std::uint64_t gpuNs = TimeInference(net, timer, poseFeat[0], cpuNs);
        std::fprintf(stderr,
                     "%s self-check gpu: %u cells, hidden 128: largest |GPU - CPU pass| %.3g (tolerance %.3g); mask against its "
                     "own probabilities %zu differ, against the CPU pass %zu of %u differ; draw list %zu cells differ; GPU "
                     "inference %llu ns per frame, CPU submit %llu ns; draw count on the GPU: %s\n",
                     kTag, n, maxDiff, static_cast<double>(tol), maskOwn, maskRef, 4 * n, flagDiff,
                     static_cast<unsigned long long>(gpuNs), static_cast<unsigned long long>(cpuNs),
                     net.IndirectCount() ? "yes" : "no (zero-count commands)");
        expect(maxDiff <= tol, "gpu: the compute network equals the CPU pass within 1e-4");
        expect(maskOwn == 0, "gpu: the mask is the threshold of the GPU's own probabilities");
        expect(maskRef <= 4u * n / 1000u, "gpu: at most 0.1 % of the mask cells differ from the CPU pass");
        expect(keptSome > 0 && keptSome < 4u * n, "gpu: the test network keeps some cells and drops some");
        expect(flagDiff <= 4u * n / 1000u, "gpu: the draw list keeps the cells of the CPU rule (mask and cone)");
        expect(runDiff == 0, "gpu: the run count is the number of run starts");
        expect(gpuNs > 0, "gpu: the inference takes GPU time");
    }

    // 2. The indirect draw, end to end: a 16 x 16 grid of quads, one cell each, drawn through the GPU list with cell-id
    // colours; a cell is on screen exactly when its flag is set.
    {
        const std::uint32_t side = 16;
        const std::uint32_t n = side * side;
        const NetWeights w = SyntheticNet(32, n);
        std::vector<Cell> cells(n);
        std::vector<float> verts;
        std::vector<std::uint32_t> indices;
        for (std::uint32_t q = 0; q < n; ++q) {
            const float x0 = -1.0f + 2.0f * static_cast<float>(q % side) / static_cast<float>(side);
            const float y0 = -1.0f + 2.0f * static_cast<float>(q / side) / static_cast<float>(side);
            const float x1 = x0 + 2.0f / static_cast<float>(side);
            const float y1 = y0 + 2.0f / static_cast<float>(side);
            const float quad[6][2] = { { x0, y0 }, { x1, y0 }, { x1, y1 }, { x0, y0 }, { x1, y1 }, { x0, y1 } };
            for (const auto& v : quad) {
                verts.insert(verts.end(), { v[0], v[1], 0.0f, static_cast<float>(q) });
                indices.push_back(static_cast<std::uint32_t>(indices.size()));
            }
            cells[q].firstTriangle = 2 * q;
            cells[q].triangles = 2;
            cells[q].firstIndex = 6 * q;
            cells[q].indexCount = 6;
            cells[q].center = { 0.5f * (x0 + x1), 0.5f * (y0 + y1), 0.0f };
            cells[q].radius = 0.2f;
            cells[q].axis = { 0.0f, 0.0f, 1.0f };
            cells[q].removable = (q % 5u) != 0u ? 1 : 0;
        }
        ViewRenderer view;
        MeshBuffers mesh;
        GpuMaskNet net;
        if (!view.Init(gl, 64, 64, err) || !mesh.Create(gl, verts, indices, 0, err) ||
            !net.Create(gl, w, {}, cells, 0.5f, 1, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            expect(false, "gpu: the draw test is set up");
            return;
        }
        Pose pose;
        pose.pos = { 0.0f, 0.0f, 5.0f };
        pose.fwd = { 0.0f, 0.0f, -1.0f };
        pose.up = { 0.0f, 1.0f, 0.0f };
        float mvp[16];
        BuildViewProj(pose, 2.0f * std::atan(0.2f) * 180.0f / kPi, 1.0f, 0.1f, 100.0f, mvp);
        net.Infer(poseFeat[1], 0);
        net.BuildDrawList(0, pose.pos);
        view.BeginPass(true);
        view.SetViewProj(mvp);
        view.Clear();
        gl.glBindVertexArray(mesh.Vao(0));
        net.Draw();
        GlFinish();
        std::vector<std::uint8_t> rgba;
        view.ReadColor(rgba);
        view.EndPass();
        std::vector<std::uint32_t> flags(n);
        net.ReadFlags(flags);
        std::vector<std::uint8_t> seen(n, 0);
        for (std::size_t i = 0; i < rgba.size() / 4; ++i) {
            const std::uint32_t code = static_cast<std::uint32_t>(rgba[4 * i]) + 256u * rgba[4 * i + 1] + 65536u * rgba[4 * i + 2];
            if (code != 0 && code - 1u < n) seen[code - 1u] = 1;
        }
        std::size_t wrong = 0;
        std::size_t on = 0;
        for (std::uint32_t q = 0; q < n; ++q) {
            on += flags[q] != 0 ? 1 : 0;
            if ((flags[q] != 0) != (seen[q] != 0)) ++wrong;
        }
        std::fprintf(stderr, "%s self-check gpu: indirect draw of %zu of %u cells, %zu cells wrong on screen\n", kTag, on, n,
                     wrong);
        expect(on > 0 && on < n, "gpu: the draw test keeps some cells and drops some");
        expect(wrong == 0, "gpu: the indirect draw puts exactly the kept cells on screen");
        mesh.Release();
    }
}

// ---- self-check --------------------------------------------------------------------------------------------------

bool SelfCheck() {
    int failures = 0;
    int checks = 0;
    auto expect = [&](bool cond, const char* what) {
        ++checks;
        if (!cond) {
            ++failures;
            std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
        }
    };

    // Cone: one closed triangle facing +z. An eye behind it (z < 0) sees its back: culled. An eye in front: kept.
    {
        const std::array<V3, 3> verts = { V3{ -1, -1, 0 }, V3{ 1, -1, 0 }, V3{ 0, 1, 0 } };
        const std::array<V3, 1> normals = { V3{ 0, 0, 1 } };
        Cell c;
        c.triangles = 1;
        FitCell(c, normals, verts, true);
        expect(ConeCulled(c, V3{ 0, 0, -5 }), "cone: eye behind a closed plane is culled");
        expect(!ConeCulled(c, V3{ 0, 0, 5 }), "cone: eye in front is kept");
        Cell open = c;
        open.removable = 0;
        expect(!ConeCulled(open, V3{ 0, 0, -5 }), "cone: an open cell is never culled");
        expect(!ConeCulled(c, V3{ 0, 0, 0.1f }), "cone: an eye inside the sphere is kept");
    }

    // Range builder: adjacent kept cells merge, a gap splits.
    {
        std::vector<Cell> cells(4);
        for (std::size_t i = 0; i < 4; ++i) {
            cells[i].firstTriangle = static_cast<std::uint32_t>(i);
            cells[i].triangles = 1;
            cells[i].firstIndex = static_cast<std::uint32_t>(3 * i);
            cells[i].indexCount = 3;
        }
        const std::vector<std::uint8_t> keep = { 1, 1, 0, 1 };
        std::vector<std::uint8_t> drawn(4, 0);
        RangeList list;
        list.Reserve(4);
        const std::size_t kept = BuildFromMask(keep, cells, V3{}, false, drawn, list);
        expect(kept == 3, "ranges: three triangles kept");
        expect(list.counts.size() == 2, "ranges: two ranges (cells 0-1 merged, cell 3 alone)");
        expect(list.counts.size() == 2 && list.counts[0] == 6 && list.counts[1] == 3, "ranges: counts 6 and 3");
        expect(list.offsets.size() == 2 && list.offsets[1] == reinterpret_cast<const void*>(std::uintptr_t{ 36 }),
               "ranges: second offset is byte 36");
        expect(drawn[2] == 0 && drawn[3] == 1, "ranges: drawn flags follow the kept cells");
    }

    // Buckets: nearest in the bucket space (position in unit radii plus the view angle).
    {
        BucketTable t;
        t.centres.resize(2);
        t.centres[0].rel = { 0, 0, 0 };
        t.centres[1].rel = { 5, 0, 0 };
        Pose q;
        q.pos = { 4, 0, 0 };
        q.fwd = { 0, 0, 1 };
        expect(NearestBucket(t, q, V3{}, 1.0f) == 1, "buckets: nearest position is bucket 1");
        t.centres[0].rel = { 4, 0, 0 };
        t.centres[1].rel = { 4, 0, 0 };
        t.centres[0].dir = { 0, 0, 1 };
        t.centres[1].dir = { 0, 0, -1 };
        expect(NearestBucket(t, q, V3{}, 1.0f) == 0, "buckets: same position, the matching view wins");
    }

    // Up vector: the flow's rule (world up off the view; z for a vertical view).
    {
        const V3 up = UpFromForward(Normalized({ 0.0f, 0.0f, -1.0f }));
        expect(std::fabs(up.y - 1.0f) < 1e-5f, "up: a horizontal view has up = +y");
        const V3 upDown = UpFromForward(Normalized({ 0.0f, -1.0f, 0.0f }));
        expect(std::fabs(upDown.z - 1.0f) < 1e-5f || std::fabs(upDown.z) < 1e-5f, "up: a vertical view gives a unit vector");
    }

    // Motion: linear extrapolation of position and forward direction; tolerance on both.
    {
        Pose now;
        now.pos = { 1, 0, 0 };
        Pose older;
        older.pos = { 0, 0, 0 };
        const Pose pred = Extrapolate(now, older, 4.0f);
        expect(std::fabs(pred.pos.x - 3.0f) < 1e-5f, "motion: 4 frames at 1 per frame gives x = 3 after the last 2 frames");
        Pose actual = pred;
        actual.pos.x += 0.04f;
        expect(WithinTolerance(pred, actual, 0.05f, 1.0f, 3.0f), "tolerance: 0.04 is within 0.05");
        actual.pos.x = pred.pos.x + 0.1f;
        expect(!WithinTolerance(pred, actual, 0.05f, 1.0f, 3.0f), "tolerance: 0.1 is outside 0.05");
        actual = pred;
        actual.fwd = Normalized({ 0.2f, 0.0f, 1.0f });
        expect(!WithinTolerance(pred, actual, 0.05f, 1.0f, 3.0f), "tolerance: an 11 degree turn is outside 3 degrees");
    }

    // View-projection: a point on the optical axis projects to the centre of the image with w > 0.
    {
        Pose p;
        p.pos = { 1, 2, 3 };
        p.fwd = { 0, 0, -1 };
        p.up = { 0, 1, 0 };
        float m[16];
        BuildViewProj(p, 60.0f, 1.0f, 0.01f, 100.0f, m);
        const float x = 1.0f;
        const float y = 2.0f;
        const float z = 1.0f;
        const float cx = m[0] * x + m[4] * y + m[8] * z + m[12];
        const float cy = m[1] * x + m[5] * y + m[9] * z + m[13];
        const float cw = m[3] * x + m[7] * y + m[11] * z + m[15];
        expect(std::fabs(cx) < 1e-4f && std::fabs(cy) < 1e-4f && cw > 0.0f, "view: the point on the axis projects to the centre");
    }

    // Weights file: the reader refuses a wrong magic and a wrong size (no file is written here: the flow's test covers a
    // real file); the features are the flow's nine numbers.
    {
        Pose p;
        p.pos = { 3.0f, 1.0f, 1.0f };
        p.fwd = { 0.0f, 0.0f, -1.0f };
        float feat[kNetInputs];
        PoseFeatures(p, V3{ 1.0f, 1.0f, 1.0f }, 2.0f, feat);
        expect(std::fabs(feat[0] - 1.0f) < 1e-6f && std::fabs(feat[5] + 1.0f) < 1e-6f && std::fabs(feat[7] - 1.0f) < 1e-6f,
               "features: (position - rig) / unit radius, forward, up");
    }

    SelfCheckGpu(expect);

    std::fprintf(stderr, "%s self-check: %d of %d checks passed\n", kTag, checks - failures, checks);
    return failures == 0;
}

} // namespace
} // namespace nosp::x126

int main(int argc, char** argv) {
    using namespace nosp::x126;
    Args a;
    if (!ParseArgs(argc, argv, a)) {
        Usage();
        return 2;
    }
    if (a.noDiscrete) std::fprintf(stderr, "%s --no-discrete recorded; exports compiled in: %d\n", kTag, kDiscreteExportsCompiled);
    if (a.selfCheck) return SelfCheck() ? 0 : 1;
    if (a.mode == "tree") return RunTree(a);
    if (a.mode == "labels") return RunLabels(a);
    if (a.mode == "time") return RunTime(a);
    if (a.mode == "netcheck") return RunNetCheck(a);
    Usage();
    return 2;
}
