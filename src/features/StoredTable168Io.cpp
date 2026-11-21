// Winner 168's stored tables, read only, and the decision of its table arm (see StoredTable168Io.hpp).
// Ported from winning_ideas/168_scene_stored_tables/cpp/src/nosp_x168_scene_stored_tables.cpp (read only):
// the reader and the key (TableCell, TableShellOfRatio, TableKey, EyeKey), the row runs (BuildTableRows), the eye in
// the object's frame (ObjectCamOf, DecideTableFrame). The frustum test is the plain pipeline's (KeepObjects).
#include "nosp/features/StoredTable168Io.hpp"

#include "nosp/features/PlainPipeline.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "raymath.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <fstream>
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
        m.tableFile = std::string(kStoredTableDir168) + "/" + Basename(tablePath);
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

} // namespace nosp::features
