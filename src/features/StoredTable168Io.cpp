// Winner 168's stored tables, read only, and the decision of its table arm (see StoredTable168Io.hpp).
// Ported from winning_ideas/168_scene_stored_tables/cpp/src/nosp_x168_scene_stored_tables.cpp (read only):
// the reader and the key (TableCell, TableShellOfRatio, TableKey, EyeKey), the row runs (BuildTableRows), the eye in
// the object's frame (ObjectCamOf, DecideTableFrame). The frustum test is the plain pipeline's (KeepObjects).
#include "nosp/features/StoredTable168Io.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <array>
#include <cfloat>
#include <cmath>
#include <cstring>
#include <fstream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <utility>

namespace nosp::features {

namespace {

constexpr std::int32_t kTableMagic = 0x38363154; // "T168" as little-endian int32
constexpr int kBandOfShell[kStoredShells168] = { 0, 1, 2, 2, 2, 2 };
constexpr double kShellScale[kStoredShells168] = { 0.4, 0.6, 1.0, 2.0, 4.0, 8.0 };

std::string Basename(const std::string& path) {
    const std::size_t cut = path.find_last_of("/\\");
    return cut == std::string::npos ? path : path.substr(cut + 1);
}

bool ReadFileBytes(const std::string& relativePath, std::vector<char>& out, std::string& error) {
    const std::string path = render::ResolveAssetPath(relativePath);
    if (path.empty()) {
        error = "missing input: " + relativePath;
        return false;
    }
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) {
        error = "cannot read " + path;
        return false;
    }
    const std::streamsize size = in.tellg();
    in.seekg(0);
    out.resize(static_cast<std::size_t>(size));
    if (size > 0 && !in.read(out.data(), size)) {
        error = "cannot read " + path;
        return false;
    }
    return true;
}

} // namespace

bool ReadStoredTable168(const std::string& relativePath, StoredTable168& out, std::string& error) {
    std::vector<char> raw;
    if (!ReadFileBytes(relativePath, raw, error)) return false;
    if (raw.size() < 12) {
        error = "stored table too short: " + relativePath;
        return false;
    }
    std::int32_t head[3] = { 0, 0, 0 };
    std::memcpy(head, raw.data(), 12);
    if (head[0] != kTableMagic) {
        error = "not a stored table (bad magic): " + relativePath;
        return false;
    }
    if (head[1] != static_cast<std::int32_t>(kStoredKeys168) || head[2] < 1) {
        error = "stored table must have 288 keys and at least one group: " + relativePath;
        return false;
    }
    StoredTable168 t;
    t.keys = static_cast<std::uint32_t>(head[1]);
    t.groups = static_cast<std::uint32_t>(head[2]);
    const std::size_t rowBytes = std::size_t{ t.keys } * t.groups;
    if (raw.size() != 12 + rowBytes + t.groups) {
        error = "stored table size does not match its header: " + relativePath;
        return false;
    }
    t.rows.resize(rowBytes);
    t.constant.resize(t.groups);
    std::memcpy(t.rows.data(), raw.data() + 12, rowBytes);
    std::memcpy(t.constant.data(), raw.data() + 12 + rowBytes, t.groups);
    for (const std::uint8_t v : t.rows) {
        if (v > 1) {
            error = "stored table rows must be 0 or 1: " + relativePath;
            return false;
        }
    }
    for (const std::uint8_t v : t.constant) {
        if (v > 1) {
            error = "stored table constant must be 0 or 1: " + relativePath;
            return false;
        }
    }
    out = std::move(t);
    return true;
}

bool ReadStoredMeshTable168(const std::string& relativePath, std::vector<StoredMeshSpec168>& out, std::string& error) {
    std::vector<char> raw;
    if (!ReadFileBytes(relativePath, raw, error)) return false;
    std::istringstream all(std::string(raw.begin(), raw.end()));
    std::vector<StoredMeshSpec168> specs;
    std::string line;
    while (std::getline(all, line)) {
        std::istringstream ss(line);
        std::size_t index = 0;
        if (!(ss >> index)) continue; // blank or comment
        std::string meshPath, tablePath;
        StoredMeshSpec168 m;
        float rx = 0.0f, ry = 0.0f, rz = 0.0f;
        if (!(ss >> meshPath >> m.maxGroup >> rx >> ry >> rz >> m.unit >> tablePath)) {
            error = "bad mesh table line in " + relativePath + ": " + line;
            return false;
        }
        if (index != specs.size()) {
            error = "mesh table indices must be 0, 1, 2 ... in order: " + relativePath;
            return false;
        }
        m.meshName = Basename(meshPath);
        m.rig = { rx, ry, rz };
        // A scene session's mesh table names the table relative to the session folder; the recorded table sits in 168's folder.
        m.tableFile = dataroot::SceneSessionActive() ? dataroot::SceneSessionRoot() + "/" + tablePath
                                                     : std::string(kStoredTableDir168) + "/" + Basename(tablePath);
        specs.push_back(std::move(m));
    }
    if (specs.empty()) {
        error = "mesh table has no meshes: " + relativePath;
        return false;
    }
    out = std::move(specs);
    return true;
}

int StoredCell168(double x, double y, double z) noexcept {
    const double c[3] = { x, y, z };
    int axis = 0;
    for (int i = 1; i < 3; ++i) {
        if (std::fabs(c[i]) > std::fabs(c[axis])) axis = i; // the first of equal maxima
    }
    const int negative = c[axis] < 0.0 ? 1 : 0;
    const double dominant = std::fabs(c[axis]);
    const auto side = [&](int k) {
        const int v = static_cast<int>(std::floor((c[k] / dominant + 1.0) * 0.5 * kStoredCellsPerSide168));
        return std::clamp(v, 0, kStoredCellsPerSide168 - 1);
    };
    const int u = side((axis + 1) % 3), v = side((axis + 2) % 3);
    return (axis * 2 + negative) * kStoredCellsPerSide168 * kStoredCellsPerSide168 + u * kStoredCellsPerSide168 + v;
}

int StoredShellOfRatio168(double ratio) {
    if (!(ratio >= 0.0) || !std::isfinite(ratio)) throw std::invalid_argument("distance ratio must be finite and >= 0");
    int best = 0;
    double bestGap = std::fabs(ratio - kShellScale[0]);
    for (int s = 1; s < kStoredShells168; ++s) {
        const double gap = std::fabs(ratio - kShellScale[s]);
        if (gap < bestGap) {
            best = s;
            bestGap = gap;
        }
    }
    return best;
}

std::uint32_t StoredKeyOfShell168(double x, double y, double z, int shell) noexcept {
    return static_cast<std::uint32_t>(StoredCell168(x, y, z) * kStoredBands168 + kBandOfShell[shell]);
}

std::uint32_t StoredKeyOfEye168(const double rel[3], double unit, bool& beyondLastBand) {
    const double dist = std::sqrt(rel[0] * rel[0] + rel[1] * rel[1] + rel[2] * rel[2]);
    const double ratio = dist / unit;
    beyondLastBand = ratio > kShellScale[kStoredShells168 - 1];
    return StoredKeyOfShell168(rel[0], rel[1], rel[2], StoredShellOfRatio168(ratio));
}

bool LoadStoredTableSet168(const scene::WinnerScene& scene, const std::string& meshTableFile, StoredTableSet168& out,
                           std::string& error) {
    std::vector<StoredMeshSpec168> specs;
    if (!ReadStoredMeshTable168(meshTableFile, specs, error)) return false;
    return LoadStoredTableSetOf168(scene, specs, out, error);
}

bool LoadStoredTableSetOf168(const scene::WinnerScene& scene, const std::vector<StoredMeshSpec168>& specs, StoredTableSet168& out,
                             std::string& error) {
    if (specs.size() != scene.meshes.size() || specs.size() != scene.file.meshPaths.size()) {
        error = "the mesh table names " + std::to_string(specs.size()) + " meshes, the scene has " +
                std::to_string(scene.meshes.size());
        return false;
    }
    StoredTableSet168 set;
    set.meshes.resize(specs.size());
    std::size_t indexFirst = 0, vertexFirst = 0;
    for (std::size_t k = 0; k < specs.size(); ++k) {
        const StoredMeshSpec168& sp = specs[k];
        const scene::SceneMesh& sm = scene.meshes[k];
        if (Basename(scene.file.meshPaths[k]) != sp.meshName) {
            error = "mesh " + std::to_string(k) + " of the scene is " + scene.file.meshPaths[k] + ", the mesh table says " +
                    sp.meshName;
            return false;
        }
        if (sp.maxGroup != scene::kWinnerMaxGroup) {
            error = "the mesh table's max group is not " + std::to_string(scene::kWinnerMaxGroup) + " for " + sp.meshName;
            return false;
        }
        StoredMesh168& m = set.meshes[k];
        m.spec = sp;
        if (!ReadStoredTable168(sp.tableFile, m.table, error)) return false;
        const scene::GroupedMesh& g = sm.grouped;
        if (m.table.groups != sm.groupCount || g.groupFirst.size() != sm.groupCount || g.groupCount.size() != sm.groupCount) {
            error = "stored table of " + sp.meshName + " has " + std::to_string(m.table.groups) +
                    " groups, the mesh has " + std::to_string(sm.groupCount);
            return false;
        }
        for (std::size_t q = 0; q + 1 < sm.groupCount; ++q) {
            if (g.groupFirst[q + 1] != g.groupFirst[q] + g.groupCount[q]) {
                error = "the groups of " + sp.meshName + " are not contiguous in its index buffer";
                return false;
            }
        }
        // Each row as runs of consecutive kept groups: one run per maximal stretch of 1s (the winner's BuildTableRows).
        m.indexFirst = static_cast<std::uint32_t>(indexFirst);
        m.baseVertex = static_cast<std::int32_t>(vertexFirst);
        m.rowRunBegin.assign(m.table.keys + 1, 0);
        m.rowGroups.assign(m.table.keys, 0);
        m.rowTriangles.assign(m.table.keys, 0);
        for (std::uint32_t key = 0; key < m.table.keys; ++key) {
            m.rowRunBegin[key] = static_cast<std::uint32_t>(m.runs.size());
            const std::uint8_t* row = m.table.Row(key);
            std::uint64_t indices = 0;
            std::uint32_t groups = 0;
            std::size_t q = 0;
            while (q < sm.groupCount) {
                if (row[q] == 0) {
                    ++q;
                    continue;
                }
                const std::size_t first = q;
                std::uint32_t count = 0;
                while (q < sm.groupCount && row[q] != 0) {
                    count += g.groupCount[q];
                    ++groups;
                    ++q;
                }
                m.runs.push_back(StoredRun168{ g.groupFirst[first], count });
                indices += count;
            }
            m.rowGroups[key] = groups;
            m.rowTriangles[key] = indices / 3;
        }
        m.rowRunBegin[m.table.keys] = static_cast<std::uint32_t>(m.runs.size());
        indexFirst += g.indices.size();
        vertexFirst += g.VertexCount();
    }
    set.indexCount = indexFirst;
    set.vertexCount = vertexFirst;
    out = std::move(set);
    return true;
}

void DecideStored168(const StoredTableSet168& set, std::span<const scene::SceneObject> objects, const math::Frustum& frustum,
                     Vector3 eye, StoredDecision168& out) {
    out.groups = 0;
    out.triangles = 0;
    out.beyondLastBand = 0;
    out.draws.clear();
    PlainPipeline::KeepObjects(objects, frustum, out.kept);
    if (out.keys.size() != objects.size()) out.keys.assign(objects.size(), 0u);
    for (const std::uint32_t id : out.kept) {
        const scene::SceneObject& o = objects[id];
        const StoredMesh168& m = set.meshes[o.mesh];
        // The eye in the object's frame: R^T (eye - t), with R the rotation of the model (column-major storage).
        const float16 mf = MatrixToFloatV(o.model);
        const float* mm = mf.v;
        const float dx = eye.x - mm[12], dy = eye.y - mm[13], dz = eye.z - mm[14];
        const Vector3 eyeObject{ mm[0] * dx + mm[1] * dy + mm[2] * dz,
                                 mm[4] * dx + mm[5] * dy + mm[6] * dz,
                                 mm[8] * dx + mm[9] * dy + mm[10] * dz };
        const double rel[3] = { double(eyeObject.x) - double(m.spec.rig.x), double(eyeObject.y) - double(m.spec.rig.y),
                                double(eyeObject.z) - double(m.spec.rig.z) };
        bool beyond = false;
        const std::uint32_t key = StoredKeyOfEye168(rel, m.spec.unit, beyond);
        if (beyond) ++out.beyondLastBand;
        out.keys[id] = key;
        for (std::uint32_t r = m.rowRunBegin[key]; r < m.rowRunBegin[key + 1]; ++r) {
            const StoredRun168& run = m.runs[r];
            out.draws.push_back(StoredDraw168{ run.count, 1u, m.indexFirst + run.firstIndex, m.baseVertex, id });
        }
        out.groups += m.rowGroups[key];
        out.triangles += m.rowTriangles[key];
    }
}

bool CheckStoredTablesAgainstWinner168(const StoredTableSet168& set, std::string& report) {
    std::uint64_t views = 0, keysDiffer = 0, rowsDiffer = 0;
    for (const StoredMesh168& m : set.meshes) {
        std::string name = m.spec.meshName;
        if (name.size() > 4 && name.substr(name.size() - 4) == ".obj") name.resize(name.size() - 4);
        const std::string base = std::string(kStoredCheckDir168) + "/" + name + "_seed1337";
        std::string error;
        std::vector<char> viewsRaw, keysRaw, rowsRaw;
        if (!ReadFileBytes(base + "_views.csv", viewsRaw, error) || !ReadFileBytes(base + "_check_keys.txt", keysRaw, error) ||
            !ReadFileBytes(base + "_check_rows.bin", rowsRaw, error)) {
            report = error;
            return false;
        }
        std::istringstream vin(std::string(viewsRaw.begin(), viewsRaw.end()));
        std::istringstream kin(std::string(keysRaw.begin(), keysRaw.end()));
        std::string line;
        std::size_t n = 0;
        while (std::getline(vin, line)) {
            std::istringstream ss(line);
            double x = 0, y = 0, z = 0;
            int shell = 0;
            if (!(ss >> x >> y >> z >> shell)) continue;
            std::uint64_t winnerKey = 0;
            if (!(kin >> winnerKey)) {
                report = "winner's key list is short for " + name;
                return false;
            }
            const std::uint32_t key = StoredKeyOfShell168(x, y, z, shell);
            if (key != winnerKey) ++keysDiffer;
            const std::size_t rowAt = n * m.table.groups;
            if (rowAt + m.table.groups > rowsRaw.size() ||
                std::memcmp(m.table.Row(key), rowsRaw.data() + rowAt, m.table.groups) != 0) {
                ++rowsDiffer;
            }
            ++n;
            ++views;
        }
    }
    report = "table check against winner 168 (seed 1337, 9 meshes): views " + std::to_string(views) +
             ", keys differing " + std::to_string(keysDiffer) + ", rows differing " + std::to_string(rowsDiffer);
    return keysDiffer == 0 && rowsDiffer == 0;
}

bool CheckStoredAnswers168(const scene::WinnerScene& scene, const StoredTableSet168& set,
                           const std::vector<scene::PathFrame>& path, std::span<const std::size_t> frames,
                           std::string& report) {
    const float aspect = 1.0f;
    std::ostringstream out;
    bool ok = true;
    StoredDecision168 decision;
    for (const std::size_t f : frames) {
        if (f >= path.size()) {
            report = "frame " + std::to_string(f) + " is past the path";
            return false;
        }
        const Camera3D cam = PlainPipeline::PathCamera(path[f]);
        const Matrix vp = PlainPipeline::ViewProjection(cam, aspect);
        DecideStored168(set, scene.file.objects, render::FrustumFromViewProjection(vp), cam.position, decision);

        // Reference, written apart from the port: the six planes from the matrix rows (the box test of winner 168's
        // BoxMeetsFrustum, positive vertex), each eye through the inverse of the object's model matrix.
        const float16 mf = MatrixToFloatV(vp);
        const float* m = mf.v;
        const auto row = [&](int r) { return std::array<float, 4>{ m[r], m[4 + r], m[8 + r], m[12 + r] }; };
        const std::array<float, 4> r0 = row(0), r1 = row(1), r2 = row(2), r3 = row(3);
        const std::array<std::array<float, 4>, 6> planes = {
            std::array<float, 4>{ r3[0] + r0[0], r3[1] + r0[1], r3[2] + r0[2], r3[3] + r0[3] },
            std::array<float, 4>{ r3[0] - r0[0], r3[1] - r0[1], r3[2] - r0[2], r3[3] - r0[3] },
            std::array<float, 4>{ r3[0] + r1[0], r3[1] + r1[1], r3[2] + r1[2], r3[3] + r1[3] },
            std::array<float, 4>{ r3[0] - r1[0], r3[1] - r1[1], r3[2] - r1[2], r3[3] - r1[3] },
            std::array<float, 4>{ r3[0] + r2[0], r3[1] + r2[1], r3[2] + r2[2], r3[3] + r2[3] },
            std::array<float, 4>{ r3[0] - r2[0], r3[1] - r2[1], r3[2] - r2[2], r3[3] - r2[3] },
        };
        std::vector<std::uint32_t> keptRef;
        std::uint64_t keyDiffer = 0, keptDiffer = 0, indexDiffer = 0;
        std::uint64_t groupsRef = 0, trianglesRef = 0;
        for (std::uint32_t id = 0; id < scene.file.objects.size(); ++id) {
            const scene::SceneObject& o = scene.file.objects[id];
            const BoundingBox& b = o.world;
            bool meets = true;
            for (const auto& p : planes) {
                const float x = p[0] >= 0 ? b.max.x : b.min.x;
                const float y = p[1] >= 0 ? b.max.y : b.min.y;
                const float z = p[2] >= 0 ? b.max.z : b.min.z;
                if (p[0] * x + p[1] * y + p[2] * z + p[3] < 0.0f) {
                    meets = false;
                    break;
                }
            }
            if (meets) keptRef.push_back(id);
        }
        // Compare the kept sets (both ascending).
        {
            std::size_t a = 0, b2 = 0;
            while (a < keptRef.size() || b2 < decision.kept.size()) {
                if (b2 >= decision.kept.size() || (a < keptRef.size() && keptRef[a] < decision.kept[b2])) {
                    ++keptDiffer;
                    ++a;
                } else if (a >= keptRef.size() || decision.kept[b2] < keptRef[a]) {
                    ++keptDiffer;
                    ++b2;
                } else {
                    ++a;
                    ++b2;
                }
            }
        }
        std::uint64_t drawnIndices = 0;
        for (const std::uint32_t id : keptRef) {
            const scene::SceneObject& o = scene.file.objects[id];
            const StoredMesh168& sm = set.meshes[o.mesh];
            const scene::SceneMesh& mesh = scene.meshes[o.mesh];
            const Matrix inv = MatrixInvert(o.model);
            const Vector3 eyeObject = Vector3Transform(cam.position, inv);
            const double rel[3] = { double(eyeObject.x) - double(sm.spec.rig.x), double(eyeObject.y) - double(sm.spec.rig.y),
                                    double(eyeObject.z) - double(sm.spec.rig.z) };
            bool beyond = false;
            const std::uint32_t key = StoredKeyOfEye168(rel, sm.spec.unit, beyond);
            if (decision.keys[id] != key) ++keyDiffer;
            // Groups and indices the row selects, straight from the table bits and the mesh's group ranges.
            const std::uint8_t* bits = sm.table.Row(key);
            std::uint64_t indices = 0;
            for (std::uint32_t g = 0; g < sm.table.groups; ++g) {
                if (bits[g] != 0) {
                    ++groupsRef;
                    indices += mesh.grouped.groupCount[g];
                }
            }
            trianglesRef += indices / 3;
            drawnIndices += indices;
        }
        std::uint64_t drawnIndicesEngine = 0;
        for (const StoredDraw168& d : decision.draws) drawnIndicesEngine += d.count;
        indexDiffer = drawnIndicesEngine > drawnIndices ? drawnIndicesEngine - drawnIndices : drawnIndices - drawnIndicesEngine;
        const bool frameOk = keptDiffer == 0 && keyDiffer == 0 && indexDiffer == 0 && groupsRef == decision.groups &&
                             trianglesRef == decision.triangles;
        ok = ok && frameOk;
        out << "frame " << f << ": kept " << decision.kept.size() << " (reference " << keptRef.size() << ", differing "
            << keptDiffer << "), keys differing " << keyDiffer << ", groups drawn " << decision.groups << " (reference "
            << groupsRef << "), triangles " << decision.triangles << " (reference " << trianglesRef << "), index counts differing "
            << indexDiffer << ", beyond 8 R " << decision.beyondLastBand << (frameOk ? ", same" : ", DIFFERENT") << "\n";
    }
    report = out.str();
    return ok;
}

// ---- debug view (key G): CPU helpers and the lines of the overlay -------------------------------------------------

/// The debug panel covers the top of the window (about the upper half on the owner's screens): the label and the glyph's
/// object are kept below this fraction of the target's height.
constexpr float kLabelBelowPanel168 = 0.62f;

const std::vector<Vector3>& StoredCellCentres168() {
    static const std::vector<Vector3> centres = [] {
        constexpr int kSamples = 40000;
        constexpr std::size_t kCells = kStoredKeys168 / kStoredBands168;
        std::vector<double> sum(kCells * 3, 0.0);
        std::vector<int> count(kCells, 0);
        const double golden = 3.14159265358979323846 * (3.0 - std::sqrt(5.0)); // golden angle (radians)
        for (int i = 0; i < kSamples; ++i) { // a Fibonacci sphere: near-even sample directions
            const double z = 1.0 - 2.0 * (i + 0.5) / kSamples;
            const double r = std::sqrt(std::max(0.0, 1.0 - z * z));
            const double phi = golden * i;
            const double d[3] = { r * std::cos(phi), r * std::sin(phi), z };
            const int cell = StoredCell168(d[0], d[1], d[2]);
            for (int c = 0; c < 3; ++c) sum[3 * static_cast<std::size_t>(cell) + c] += d[c];
            ++count[static_cast<std::size_t>(cell)];
        }
        std::vector<Vector3> out(kCells, Vector3{ 0.0f, 0.0f, 0.0f });
        for (std::size_t cell = 0; cell < kCells; ++cell) {
            const double x = sum[3 * cell], y = sum[3 * cell + 1], z = sum[3 * cell + 2];
            const double len = std::sqrt(x * x + y * y + z * z);
            if (count[cell] > 0 && len > 0.0) {
                out[cell] = Vector3{ static_cast<float>(x / len), static_cast<float>(y / len), static_cast<float>(z / len) };
            }
        }
        return out;
    }();
    return centres;
}

void ComplementRanges168(std::uint32_t total, std::span<const StoredRun168> drawn, std::vector<StoredRun168>& gaps) {
    gaps.clear();
    std::uint32_t at = 0;
    for (const StoredRun168& r : drawn) {
        const std::uint32_t start = std::min(r.firstIndex, total);
        if (start > at) gaps.push_back(StoredRun168{ at, start - at });
        at = std::max(at, r.firstIndex + r.count);
    }
    if (at < total) gaps.push_back(StoredRun168{ at, total - at });
}

void AppendCellGlyph168(std::vector<DebugLine168>& lines, const Matrix& model, Vector3 rig, float unit, std::uint32_t key) {
    const std::vector<Vector3>& centres = StoredCellCentres168();
    const std::uint32_t litCell = key / kStoredBands168;
    const std::uint32_t litBand = key % kStoredBands168;
    // Radii in units of R, in the bands' order (band 0 innermost): the bands' scales 0.4, 0.6 and 1, drawn at 0.45 of R so
    // the glyph stays small around the object (its size is for reading, not a scale).
    constexpr float kShell[kStoredBands168] = { 0.18f, 0.27f, 0.45f };
    constexpr float kPi = 3.14159265f;
    constexpr int kSegments = 36;
    const Color faint{ 150, 160, 176, 90 };
    const Color faintRing{ 150, 160, 176, 70 };
    const Color litColour{ 255, 220, 40, 255 };
    const Color litRing{ 255, 220, 40, 150 };
    const auto add = [&](Vector3 a, Vector3 b, Color c) {
        lines.push_back(DebugLine168{ Vector3Transform(a, model), Vector3Transform(b, model), c });
    };
    const auto offset = [&](Vector3 dir, float radius) {
        return Vector3{ rig.x + dir.x * radius, rig.y + dir.y * radius, rig.z + dir.z * radius };
    };
    // The shells: three great circles per band (the lit band's brighter).
    for (std::uint32_t b = 0; b < kStoredBands168; ++b) {
        const float radius = kShell[b] * unit;
        const Color ring = b == litBand ? litRing : faintRing;
        for (int plane = 0; plane < 3; ++plane) {
            const auto point = [&](int s) {
                const float t = 2.0f * kPi * static_cast<float>(s) / static_cast<float>(kSegments);
                const float c = std::cos(t) * radius, d = std::sin(t) * radius;
                const Vector3 p = plane == 0 ? Vector3{ c, d, 0.0f } : plane == 1 ? Vector3{ 0.0f, c, d } : Vector3{ d, 0.0f, c };
                return Vector3{ rig.x + p.x, rig.y + p.y, rig.z + p.z };
            };
            for (int s = 0; s < kSegments; ++s) add(point(s), point(s + 1), ring);
        }
    }
    // The cells: a small cross per cell and band (the lit one larger, in yellow), and a line from the rig to it.
    const float arm = 0.03f * unit;
    const float litArm = 0.08f * unit;
    Vector3 litPoint = rig;
    for (std::uint32_t cell = 0; cell < centres.size(); ++cell) {
        for (std::uint32_t b = 0; b < kStoredBands168; ++b) {
            const bool lit = cell == litCell && b == litBand;
            const Vector3 p = offset(centres[cell], kShell[b] * unit);
            const float a = lit ? litArm : arm;
            const Color c = lit ? litColour : faint;
            add(Vector3{ p.x - a, p.y, p.z }, Vector3{ p.x + a, p.y, p.z }, c);
            add(Vector3{ p.x, p.y - a, p.z }, Vector3{ p.x, p.y + a, p.z }, c);
            add(Vector3{ p.x, p.y, p.z - a }, Vector3{ p.x, p.y, p.z + a }, c);
            if (lit) {
                litPoint = p;
                for (int s = 0; s < 16; ++s) { // a small yellow ring round the lit cell
                    const float t0 = 2.0f * kPi * static_cast<float>(s) / 16.0f, t1 = 2.0f * kPi * static_cast<float>(s + 1) / 16.0f;
                    add(Vector3{ p.x + a * std::cos(t0), p.y + a * std::sin(t0), p.z }, Vector3{ p.x + a * std::cos(t1), p.y + a * std::sin(t1), p.z }, litColour);
                }
            }
        }
    }
    add(rig, litPoint, litColour);
}

/// The bound target's viewport (GL_VIEWPORT: x, y, width, height); the window's size when GL cannot say.
void BoundViewport168(int view[4]) {
    using GetIntegervFn = void (*)(unsigned int, int*);
    static const auto getIntegerv = reinterpret_cast<GetIntegervFn>(rlGetProcAddress("glGetIntegerv"));
    view[0] = 0;
    view[1] = 0;
    view[2] = GetScreenWidth();
    view[3] = GetScreenHeight();
    if (getIntegerv != nullptr) getIntegerv(0x0BA2, view);
}

bool ScreenOfWorld168(const Matrix& vp, Vector3 p, Vector2& out) noexcept {
    // The shaders compute uVp * w with the matrix as uploaded (column-major: the Matrix fields m0..m15 in order).
    const float cw = vp.m3 * p.x + vp.m7 * p.y + vp.m11 * p.z + vp.m15;
    if (!(cw > 1e-6f)) return false;
    const float cx = vp.m0 * p.x + vp.m4 * p.y + vp.m8 * p.z + vp.m12;
    const float cy = vp.m1 * p.x + vp.m5 * p.y + vp.m9 * p.z + vp.m13;
    int view[4] = { 0, 0, 0, 0 };
    BoundViewport168(view);
    const float ndcX = cx / cw;
    const float ndcY = cy / cw;
    out = Vector2{ (ndcX * 0.5f + 0.5f) * static_cast<float>(view[2]), (1.0f - (ndcY * 0.5f + 0.5f)) * static_cast<float>(view[3]) };
    return true;
}

void DrawDebugLines168(std::span<const DebugLine168> lines, const Matrix& viewProj) {
    if (lines.empty()) return;
    rlDrawRenderBatchActive(); // whatever raylib batched before is drawn with its own state
    const Matrix savedProjection = rlGetMatrixProjection();
    const Matrix savedModelview = rlGetMatrixModelview();
    rlSetMatrixProjection(viewProj); // with an identity modelview, the batch's MVP is the view-projection
    rlSetMatrixModelview(MatrixIdentity());
    rlDisableDepthTest();
    rlEnableColorBlend();
    rlSetBlendMode(RL_BLEND_ALPHA);
    rlBegin(RL_LINES);
    for (const DebugLine168& l : lines) {
        rlColor4ub(l.color.r, l.color.g, l.color.b, l.color.a);
        rlVertex3f(l.a.x, l.a.y, l.a.z);
        rlColor4ub(l.color.r, l.color.g, l.color.b, l.color.a);
        rlVertex3f(l.b.x, l.b.y, l.b.z);
    }
    rlEnd();
    rlDrawRenderBatchActive();
    rlSetMatrixProjection(savedProjection);
    rlSetMatrixModelview(savedModelview);
}

void DrawGhostPasses168(unsigned int program, int colorLoc, const std::function<void()>& draw) {
    constexpr float kFill[4] = { 1.0f, 0.35f, 0.85f, 0.30f };  // translucent magenta
    constexpr float kEdge[4] = { 0.45f, 0.92f, 1.0f, 0.95f };  // light blue edges
    rlDrawRenderBatchActive();
    rlEnableColorBlend();
    rlSetBlendMode(RL_BLEND_ALPHA);
    rlEnableDepthTest();
    rlDisableDepthMask();
    rlDisableBackfaceCulling();
    rlEnableShader(program);
    rlSetUniform(colorLoc, kFill, RL_SHADER_UNIFORM_VEC4, 1);
    draw();
    rlDrawRenderBatchActive();
    rlEnableWireMode();
    rlSetUniform(colorLoc, kEdge, RL_SHADER_UNIFORM_VEC4, 1);
    draw();
    rlDrawRenderBatchActive();
    rlDisableWireMode();
    rlDisableShader();
    rlEnableBackfaceCulling();
    rlEnableDepthMask();
}

bool NearestToCentre168(const Matrix& viewProj, std::span<const Vector3> points, std::size_t& index) noexcept {
    int view[4] = { 0, 0, 0, 0 };
    BoundViewport168(view);
    const float centreX = static_cast<float>(view[2]) * 0.5f;
    const float centreY = static_cast<float>(view[3]) * 0.5f;
    const float belowPanel = static_cast<float>(view[3]) * kLabelBelowPanel168;
    bool found = false, foundBelow = false;
    float best = std::numeric_limits<float>::infinity();
    for (std::size_t i = 0; i < points.size(); ++i) {
        Vector2 s{};
        if (!ScreenOfWorld168(viewProj, points[i], s)) continue; // behind the eye
        const bool below = s.y >= belowPanel;
        if (foundBelow && !below) continue; // a point below the panel band wins over one under it
        const float dx = s.x - centreX, dy = s.y - centreY;
        const float d2 = dx * dx + dy * dy;
        if ((below && !foundBelow) || d2 < best) {
            if (below) foundBelow = true;
            best = d2;
            index = i;
            found = true;
        }
    }
    return found;
}

void DrawDebugLabel168(Vector2 at, const std::string& text) {
    constexpr int kSize = 18;
    int view[4] = { 0, 0, 0, 0 };
    BoundViewport168(view);
    const int width = MeasureText(text.c_str(), kSize);
    // Beside the object, kept inside the target, and never in the panel's band at the top (a label there moves below it).
    int x = static_cast<int>(at.x) + 14;
    int y = static_cast<int>(at.y) + 12;
    if (x + width + 8 > view[2]) x = static_cast<int>(at.x) - width - 22;
    x = std::clamp(x, 4, std::max(4, view[2] - width - 12));
    y = std::clamp(y, static_cast<int>(static_cast<float>(view[3]) * kLabelBelowPanel168), std::max(4, view[3] - kSize - 14));
    rlDisableDepthTest();
    rlEnableColorBlend();
    rlSetBlendMode(RL_BLEND_ALPHA);
    DrawRectangle(x - 4, y - 3, width + 8, kSize + 8, Color{ 0, 0, 0, 185 });
    DrawText(text.c_str(), x, y, kSize, Color{ 255, 220, 40, 255 });
    rlDrawRenderBatchActive(); // flushed while the depth test is still off
    rlEnableDepthTest();
}

} // namespace nosp::features
