// Inputs of the one-mesh feature (see MeshTable145Data.hpp). Read only; every failing input is an error.
#include "nosp/features/MeshTable145Data.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/scene/MeshGroups.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <algorithm>
#include <cmath>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <numeric>
#include <sstream>
#include <string_view>

namespace nosp::features {

namespace {

bool ReadWhole(const std::string& path, std::string& out, std::string& error) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        error = "cannot open " + path;
        return false;
    }
    std::ostringstream ss;
    ss << in.rdbuf();
    out = ss.str();
    return true;
}

/// Winner 132's view rows (the path's rows in the poses file), 108 of them; a session's file holds as many as its held-out far
/// views (expected 0 = any count above zero).
bool ReadViewRowsFrom(const std::string& rel, std::size_t expected, std::vector<std::uint32_t>& rows, std::string& error) {
    const std::string path = render::ResolveAssetPath(rel);
    std::string text;
    if (path.empty() || !ReadWhole(path, text, error)) {
        if (path.empty()) error = "missing input: " + rel;
        return false;
    }
    std::istringstream in(text);
    std::uint32_t r = 0;
    rows.clear();
    while (in >> r) rows.push_back(r);
    if (expected != 0 ? rows.size() != expected : rows.empty()) {
        error = rel + " has " + std::to_string(rows.size()) + " rows" +
                (expected != 0 ? ", expected " + std::to_string(expected) : std::string());
        return false;
    }
    return true;
}

bool ReadViewRows(std::vector<std::uint32_t>& rows, std::string& error) {
    return ReadViewRowsFrom(kViewRows145, kViewCount145, rows, error);
}

/// The poses of one mesh (idea 95's poses.csv: index, eye, target, up, fovy, ...), the cameras of \p rows.
bool ReadPathCamerasFrom(const std::string& rel, const std::vector<std::uint32_t>& rows, std::vector<Camera3D>& out,
                         std::string& error) {
    const std::string path = render::ResolveAssetPath(rel);
    std::string text;
    if (path.empty()) {
        error = "missing input: " + rel;
        return false;
    }
    if (!ReadWhole(path, text, error)) return false;
    std::vector<std::array<double, 11>> byIndex; // index -> px py pz tx ty tz ux uy uz fovy (unused slot 10)
    std::vector<bool> have;
    std::istringstream in(text);
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#' || line[0] == 'i') continue;
        std::array<double, 14> v{};
        std::size_t n = 0;
        std::string tok;
        std::istringstream ls(line);
        while (n < v.size() && std::getline(ls, tok, ',')) v[n++] = std::strtod(tok.c_str(), nullptr);
        if (n < 11) {
            error = "bad poses line in " + rel;
            return false;
        }
        const auto idx = static_cast<std::size_t>(v[0]);
        if (idx >= byIndex.size()) {
            byIndex.resize(idx + 1);
            have.resize(idx + 1, false);
        }
        byIndex[idx] = { v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8], v[9], v[10], 0.0 };
        have[idx] = true;
    }
    out.clear();
    out.reserve(rows.size());
    for (const std::uint32_t r : rows) {
        if (r >= have.size() || !have[r]) {
            error = "view row " + std::to_string(r) + " is not in " + rel;
            return false;
        }
        const auto& p = byIndex[r];
        Camera3D c{};
        c.position = Vector3{ static_cast<float>(p[0]), static_cast<float>(p[1]), static_cast<float>(p[2]) };
        c.target = Vector3{ static_cast<float>(p[3]), static_cast<float>(p[4]), static_cast<float>(p[5]) };
        c.up = Vector3{ static_cast<float>(p[6]), static_cast<float>(p[7]), static_cast<float>(p[8]) };
        c.fovy = static_cast<float>(p[9]);
        c.projection = CAMERA_PERSPECTIVE;
        out.push_back(c);
    }
    return true;
}

bool ReadPathCameras(const std::string& meshName, const std::vector<std::uint32_t>& rows, std::vector<Camera3D>& out,
                     std::string& error) {
    return ReadPathCamerasFrom(std::string(kPoseDir145) + "/" + meshName + "/poses.csv", rows, out, error);
}

/// One mesh: the OBJ (idea 95's merged mesh, or a session's mesh.obj when rel is its path), its groups at max 64 and the
/// winners' draw layout, and its bin layout.
bool LoadMeshAt145(const std::string& rel, const std::string& meshName, scene::SceneMesh& sm, BinLayout147& bins,
                   std::uint64_t& triangles, std::string& error) {
    const std::string path = render::ResolveAssetPath(rel);
    if (path.empty()) {
        error = "missing input: " + rel + " (idea 95's merged meshes, untracked; regenerate them with idea 95's flow)";
        return false;
    }
    std::string bytes;
    if (!ReadWhole(path, bytes, error)) return false;
    render::MeshData mesh = render::ParseObjMesh(bytes);
    bytes.clear();
    bytes.shrink_to_fit();
    if (mesh.Empty()) {
        error = "mesh has no usable triangles: " + path;
        return false;
    }
    const scene::Topology topo = scene::AnalyseTopology(mesh.triangles);
    const scene::Groups groups = scene::BuildGroups(mesh.triangles, topo, scene::kWinnerMaxGroup);
    sm.path = rel;
    sm.groupCount = groups.desc.size();
    sm.grouped = scene::BuildGroupedMesh(mesh.triangles, groups.groupOf, groups.desc.size());
    triangles = mesh.triangles.size();

    // Group order: the triangles stable-sorted by group (the grouped index buffer's order). For the bins: the triangles in
    // that order, their closed flags, and each group's span.
    std::vector<std::uint32_t> perm(mesh.triangles.size());
    std::iota(perm.begin(), perm.end(), 0u);
    std::stable_sort(perm.begin(), perm.end(),
                     [&groups](std::uint32_t a, std::uint32_t b) { return groups.groupOf[a] < groups.groupOf[b]; });
    std::vector<spatial::Triangle> tris(perm.size());
    std::vector<std::uint8_t> closed(perm.size());
    for (std::size_t p = 0; p < perm.size(); ++p) {
        tris[p] = mesh.triangles[perm[p]];
        closed[p] = topo.closedTriangle[perm[p]];
    }
    std::vector<GroupSpan147> spans(sm.groupCount);
    std::uint32_t first = 0;
    for (std::size_t g = 0; g < sm.groupCount; ++g) {
        const std::uint32_t count = sm.grouped.groupCount[g] / 3;
        if (sm.grouped.groupFirst[g] != 3 * first) {
            error = "the groups of " + meshName + " are not in triangle order";
            return false;
        }
        spans[g] = GroupSpan147{ first, count };
        first += count;
    }
    bins = BuildBinLayout147(tris, closed, spans, kBins147, true);
    return true;
}

bool LoadMesh145(const std::string& meshName, scene::SceneMesh& sm, BinLayout147& bins, std::uint64_t& triangles,
                 std::string& error) {
    return LoadMeshAt145(std::string(kMeshDir145) + "/" + meshName, meshName, sm, bins, triangles, error);
}

/// The CPU bytes and the most runs of any row, once the set's tables are read (both ways in).
void Finish145(MeshTableSet145& out) {
    for (std::size_t k = 0; k < out.meshes.size(); ++k) {
        const StoredMesh168& m = out.tables.meshes[k];
        std::uint32_t most = 0;
        for (std::uint32_t key = 0; key < m.table.keys; ++key) {
            most = std::max<std::uint32_t>(most, m.rowRunBegin[key + 1] - m.rowRunBegin[key]);
        }
        out.meshes[k].maxRuns = most;
        out.bytes += m.table.rows.capacity() + m.table.constant.capacity() + m.rowRunBegin.capacity() * sizeof(std::uint32_t) +
                     m.runs.capacity() * sizeof(StoredRun168) + m.rowGroups.capacity() * sizeof(std::uint32_t) +
                     m.rowTriangles.capacity() * sizeof(std::uint64_t);
        out.bytes += out.meshes[k].bins.bytes + out.meshes[k].views.capacity() * sizeof(Camera3D);
    }
}

/// Interactive mode (item 260): the session's one mesh, its table and its held-out far views (tools/sessions/ideas/x145.py).
bool LoadSessionSet145(MeshTableSet145& out, std::string& error, const ProgressFn& progress) {
    const dataroot::Session& ses = dataroot::ActiveSession();
    const std::string name = ses.meshName;
    const std::string folder = "/" + name;
    std::string sha, shaErr;
    const std::string want = dataroot::ExpectedMeshSha256("145", "");
    if (!spatial::ComputeFileSha256Hex(ses.meshPath, sha, &shaErr) || (!want.empty() && sha != want)) {
        error = "your session's mesh does not match its session.json hash: " + ses.meshPath;
        return false;
    }
    const std::string metaPath = dataroot::ResolveIdeaPath("145", "05_table" + folder + "/table_meta.txt");
    const std::string tablePath = dataroot::ResolveIdeaPath("145", "05_table" + folder + "/table_seed1337.tbl");
    const std::string rowsPath = dataroot::ResolveIdeaPath("145", "05_table" + folder + "/view_rows.txt");
    const std::string posesPath = dataroot::ResolveIdeaPath("145", "05_costs" + folder + "/poses.csv");
    std::string metaText;
    if (!ReadWhole(metaPath, metaText, error)) return false;
    StoredMeshSpec168 spec;
    double rx = 0, ry = 0, rz = 0, unit = 0;
    unsigned maxGroup = 0;
    if (std::sscanf(metaText.c_str(), "%lf %lf %lf %lf %u", &rx, &ry, &rz, &unit, &maxGroup) != 5 || !(unit > 0.0)) {
        error = metaPath + " must hold: rig x y z, unit radius, max group";
        return false;
    }
    spec.meshName = "mesh.obj";
    spec.maxGroup = maxGroup;
    spec.rig = Vector3{ static_cast<float>(rx), static_cast<float>(ry), static_cast<float>(rz) };
    spec.unit = static_cast<float>(unit);
    spec.tableFile = tablePath;

    std::vector<std::uint32_t> rows;
    if (!ReadViewRowsFrom(rowsPath, 0, rows, error)) return false;

    out.scene.name = "one mesh (145), your session";
    out.scene.file.meshPaths.assign(1, ses.meshPath);
    out.scene.meshes.resize(1);
    out.meshes.resize(1);
    if (progress) progress("your session: " + name, 0.1f);
    std::uint64_t triangles = 0;
    BinLayout147 bins;
    if (!LoadMeshAt145(ses.meshPath, "mesh.obj", out.scene.meshes[0], bins, triangles, error)) return false;
    MeshCase145& mc = out.meshes[0];
    mc.name = name;
    mc.tier = "session";
    mc.bins = std::move(bins);
    mc.groups = out.scene.meshes[0].groupCount;
    mc.triangles = triangles;
    if (!ReadPathCamerasFrom(posesPath, rows, mc.views, error)) return false;

    if (progress) progress("your session: the table", 0.7f);
    if (!LoadStoredTableSetOf168(out.scene, std::vector<StoredMeshSpec168>{ spec }, out.tables, error)) return false;
    Finish145(out);
    if (progress) progress("your session: ready", 1.0f);
    return true;
}

/// Winner 145's per-view table answer for one mesh (views x groups, 1 = draw the group), seed 1337.
bool ReadWinnerRows(const std::string& meshName, std::size_t groups, std::vector<std::uint8_t>& rows, std::string& error) {
    const std::string rel = std::string(kWinnerMasks145) + "/" + meshName + "/table_seed1337.bin";
    const std::string path = render::ResolveAssetPath(rel);
    if (path.empty()) {
        error = "missing input: " + rel;
        return false;
    }
    std::string text;
    if (!ReadWhole(path, text, error)) return false;
    if (text.size() != kViewCount145 * groups) {
        error = rel + " has " + std::to_string(text.size()) + " bytes, expected " + std::to_string(kViewCount145 * groups);
        return false;
    }
    rows.assign(text.begin(), text.end());
    return true;
}

} // namespace

bool LoadMeshTableSet145(MeshTableSet145& out, std::string& error, const ProgressFn& progress) {
    out = MeshTableSet145{};
    if (dataroot::ActiveFor("145")) return LoadSessionSet145(out, error, progress);
    std::vector<StoredMeshSpec168> specs;
    if (!ReadStoredMeshTable168(kStoredMeshTable168, specs, error)) return false;
    if (specs.size() != kMeshCount145) {
        error = "the mesh table names " + std::to_string(specs.size()) + " meshes, expected 9";
        return false;
    }
    std::vector<std::uint32_t> rows;
    if (!ReadViewRows(rows, error)) return false;

    out.scene.name = "one mesh (145)";
    out.scene.file.meshPaths.resize(specs.size());
    out.scene.meshes.resize(specs.size());
    out.meshes.resize(specs.size());
    for (std::size_t k = 0; k < specs.size(); ++k) {
        const std::string& name = specs[k].meshName;
        if (progress) progress(("mesh " + std::to_string(k + 1) + " of 9: " + name).c_str(), 0.6f * static_cast<float>(k) / 9.0f);
        std::uint64_t triangles = 0;
        BinLayout147 bins;
        if (!LoadMesh145(name, out.scene.meshes[k], bins, triangles, error)) return false;
        out.scene.file.meshPaths[k] = std::string(kMeshDir145) + "/" + name;
        MeshCase145& mc = out.meshes[k];
        mc.name = name.substr(0, name.size() - (name.size() > 4 && name.substr(name.size() - 4) == ".obj" ? 4 : 0));
        mc.tier = mc.name.substr(0, mc.name.find('_'));
        mc.bins = std::move(bins);
        mc.groups = out.scene.meshes[k].groupCount;
        mc.triangles = triangles;
        if (!ReadPathCameras(mc.name, rows, mc.views, error)) return false;
    }

    if (progress) progress("stored tables: reading the seed 1337 tables", 0.7f);
    if (!LoadStoredTableSet168(out.scene, kStoredMeshTable168, out.tables, error)) return false;
    Finish145(out);
    if (progress) progress("meshes and tables: ready", 1.0f);
    return true;
}

std::uint32_t KeyOfEye145(const StoredMesh168& m, Vector3 eye, bool& beyond) {
    // Winner 132's export (export_masks.py, _nearest): the shell is the nearest of the mesh's own host distances, in
    // absolute units. The host draws at 2, 4 and 8 unit radii (96's state: distances = 2, 4, 8 x unit_radius), so the
    // shell is 0, 1 or 2 and its band is the same index (kBandOfShell). Nearest with ties low.
    const double rel[3] = { static_cast<double>(eye.x) - static_cast<double>(m.spec.rig.x),
                            static_cast<double>(eye.y) - static_cast<double>(m.spec.rig.y),
                            static_cast<double>(eye.z) - static_cast<double>(m.spec.rig.z) };
    const double unit = static_cast<double>(m.spec.unit);
    const double dist = std::sqrt(rel[0] * rel[0] + rel[1] * rel[1] + rel[2] * rel[2]);
    static constexpr double kHostScale[3] = { 2.0, 4.0, 8.0 };
    int shell = 0;
    double best = std::fabs(dist - kHostScale[0] * unit);
    for (int s = 1; s < 3; ++s) {
        const double gap = std::fabs(dist - kHostScale[s] * unit);
        if (gap < best) {
            best = gap;
            shell = s;
        }
    }
    beyond = dist / unit > kHostScale[2];
    return StoredKeyOfShell168(rel[0], rel[1], rel[2], shell);
}

bool CheckMeshTable145Answers(const MeshTableSet145& set, std::string& report) {
    char line[320];
    std::string text;
    std::uint64_t viewsDiffer = 0, groupsDiffer = 0, viewsChecked = 0;
    std::uint64_t binViews = 0, frontKept = 0, frontNotSent = 0, sentTriangles = 0, keptTriangles = 0;
    report.clear();
    for (std::size_t k = 0; k < set.meshes.size(); ++k) {
        const MeshCase145& mc = set.meshes[k];
        const StoredMesh168& sm = set.tables.meshes[k];
        const scene::GroupedMesh& g = set.scene.meshes[k].grouped;
        const std::size_t G = mc.groups;
        std::vector<std::uint8_t> winner;
        std::string error;
        if (!ReadWinnerRows(mc.name, G, winner, error)) {
            report = error;
            return false;
        }
        // The table answer per view (the same rows as the winner's per-view answers).
        std::uint64_t meshViewsDiffer = 0;
        for (std::size_t v = 0; v < kViewCount145; ++v) {
            bool beyond = false;
            const std::uint32_t key = KeyOfEye145(sm, mc.views[v].position, beyond);
            const std::uint8_t* row = sm.table.Row(key);
            const std::uint8_t* want = winner.data() + v * G;
            std::uint64_t diff = 0;
            for (std::size_t q = 0; q < G; ++q) diff += (row[q] != want[q]);
            ++viewsChecked;
            if (diff != 0) {
                ++meshViewsDiffer;
                ++viewsDiffer;
                groupsDiffer += diff;
            }
        }
        // 147's bins on four views: every triangle of a kept group that faces the eye must be among the ranges sent.
        const std::size_t binFrames[4] = { 0, 27, 54, 81 };
        std::vector<StoredRun168> ranges;
        ranges.reserve(mc.bins.MaxRanges());
        std::vector<std::uint8_t> side(mc.bins.groupCone.Padded());
        std::vector<std::uint32_t> inverse(mc.bins.order.size());
        for (std::size_t q = 0; q < mc.bins.order.size(); ++q) inverse[mc.bins.order[q]] = static_cast<std::uint32_t>(q);
        std::vector<std::uint8_t> sent(mc.bins.order.size());
        for (const std::size_t v : binFrames) {
            bool beyond = false;
            const std::uint32_t key = KeyOfEye145(sm, mc.views[v].position, beyond);
            const std::uint8_t* keep = sm.table.Row(key);
            const Vector3 eye = mc.views[v].position;
            BuildBinRanges147(mc.bins, keep, eye, side.data(), ranges);
            std::fill(sent.begin(), sent.end(), 0);
            for (const StoredRun168& r : ranges) {
                for (std::uint32_t e = r.firstIndex; e < r.firstIndex + r.count; e += 3) sent[e / 3] = 1;
            }
            for (std::size_t gi = 0; gi < G; ++gi) {
                if (keep[gi] == 0) continue;
                const std::uint32_t first = g.groupFirst[gi] / 3;
                const std::uint32_t count = g.groupCount[gi] / 3;
                for (std::uint32_t p = first; p < first + count; ++p) {
                    const std::uint32_t* idx = &g.indices[3 * static_cast<std::size_t>(p)];
                    const Vector3 a = { g.positions[3 * idx[0]], g.positions[3 * idx[0] + 1], g.positions[3 * idx[0] + 2] };
                    const Vector3 b = { g.positions[3 * idx[1]], g.positions[3 * idx[1] + 1], g.positions[3 * idx[1] + 2] };
                    const Vector3 c = { g.positions[3 * idx[2]], g.positions[3 * idx[2] + 1], g.positions[3 * idx[2] + 2] };
                    const double e1[3] = { double(b.x) - a.x, double(b.y) - a.y, double(b.z) - a.z };
                    const double e2[3] = { double(c.x) - a.x, double(c.y) - a.y, double(c.z) - a.z };
                    const double nrm[3] = { e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0] };
                    const double facing = nrm[0] * (double(eye.x) - a.x) + nrm[1] * (double(eye.y) - a.y) + nrm[2] * (double(eye.z) - a.z);
                    const bool isSent = sent[inverse[p]] != 0;
                    ++keptTriangles;
                    if (isSent) ++sentTriangles;
                    if (facing > 0.0) {
                        ++frontKept;
                        if (!isSent) ++frontNotSent;
                    }
                }
            }
            ++binViews;
        }
        std::snprintf(line, sizeof line, "%s: %zu groups, table views differing %llu of %zu, bins views %d\n", mc.name.c_str(), G,
                      static_cast<unsigned long long>(meshViewsDiffer), kViewCount145, 4);
        report += line;
    }
    std::snprintf(line, sizeof line,
                  "same answers 145: %llu views of 9 meshes checked, %llu differ (groups differing %llu); "
                  "147 bins: %llu views, kept-group triangles %llu, front-facing among them %llu, front-facing not sent %llu, "
                  "triangles sent %llu\n",
                  static_cast<unsigned long long>(viewsChecked), static_cast<unsigned long long>(viewsDiffer),
                  static_cast<unsigned long long>(groupsDiffer), static_cast<unsigned long long>(binViews),
                  static_cast<unsigned long long>(keptTriangles), static_cast<unsigned long long>(frontKept),
                  static_cast<unsigned long long>(frontNotSent), static_cast<unsigned long long>(sentTriangles));
    report += line;
    return viewsDiffer == 0 && frontNotSent == 0;
}

} // namespace nosp::features
