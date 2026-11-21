// Winner 174's bin test tables and CPU part (plan_app_runnable_winners.md, step 7). The winning arm t147_gpu of
// winning_ideas/174_scene_table_gpu_bins_pass/cpp/src/nosp_x174_scene_table_gpu_bins_pass.cpp, ported:
//   BuildBinLayout / MakeCone / UnitNormal / BinOf (147's bins, k = 6) at lines ~1408-1690, the table entries of
//   BuildGpuBinStore (~2128), the record of DecideGpuBinFrame (~2190), and the host bin test BuildBinRanges (~1640)
//   as the check's reference. The GPU side (the pass and the draws) is in Feature174GpuBins.cpp.
// Operation order as the winner's (double sums for the cones, float32 for the side test), so the cones are the same.
#include "nosp/features/GpuBins174.hpp"

#include "nosp/features/PlainPipeline.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/scene/MeshGroups.hpp"
#include "raymath.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <sstream>

namespace nosp::features {

namespace {

using scene::Triangle;

constexpr double kConePadRad = 1.0e-3;    ///< every cone half-angle grows by this (0.057 degrees)
constexpr double kConeMinCos = 0.02;      ///< a padded cone wider than about 88.85 degrees can never be all-back
constexpr double kSpherePadRel = 1.0e-5;  ///< every sphere radius grows by this share
constexpr float kSideMarginRel = 1.0e-5f; ///< a side test must clear zero by this share of |x| + y + r
constexpr std::uint8_t kSideBack = 0;     ///< every triangle of the cone is back-facing for the eye
constexpr std::uint8_t kSideFront = 1;    ///< every triangle of the cone is front-facing for the eye
constexpr std::uint8_t kSideMixed = 2;    ///< not proven either way
constexpr std::uint32_t kBins = 6;        ///< idea 147's normal bins (k = 6: the dominant axis and its sign)

/// A normal cone on a bounding sphere (147's BinCone). The default cone can never be all-back or all-front.
struct BinCone {
    float cx = 0.0f, cy = 0.0f, cz = 0.0f;
    float ax = 0.0f, ay = 0.0f, az = 1.0f;
    float cosT = 0.0f, sinT = 1.0f;
    float r = std::numeric_limits<float>::infinity();
};

/// The side of the eye for every triangle of a cone (147's ConeSide; the shader's coneSide, the same operations).
std::uint8_t ConeSide(const BinCone& c, float ex, float ey, float ez) noexcept {
    const float dx = ex - c.cx;
    const float dy = ey - c.cy;
    const float dz = ez - c.cz;
    const float x = (c.ax * dx + c.ay * dy) + c.az * dz;
    const float px = dx - x * c.ax;
    const float py = dy - x * c.ay;
    const float pz = dz - x * c.az;
    const float y = std::sqrt((px * px + py * py) + pz * pz);
    const float xc = x * c.cosT;
    const float ys = y * c.sinT;
    const float m = kSideMarginRel * ((std::fabs(x) + y) + c.r);
    if ((xc + ys) + c.r < -m) return kSideBack;
    if ((xc - ys) - c.r > m) return kSideFront;
    return kSideMixed;
}

/// The unit normal of a triangle in double, cross(v1 - v0, v2 - v0). False for a degenerate triangle.
bool UnitNormal(const Triangle& t, double& nx, double& ny, double& nz) noexcept {
    const double e1x = static_cast<double>(t.v1.x) - t.v0.x;
    const double e1y = static_cast<double>(t.v1.y) - t.v0.y;
    const double e1z = static_cast<double>(t.v1.z) - t.v0.z;
    const double e2x = static_cast<double>(t.v2.x) - t.v0.x;
    const double e2y = static_cast<double>(t.v2.y) - t.v0.y;
    const double e2z = static_cast<double>(t.v2.z) - t.v0.z;
    const double cx = e1y * e2z - e1z * e2y;
    const double cy = e1z * e2x - e1x * e2z;
    const double cz = e1x * e2y - e1y * e2x;
    const double len = std::sqrt(cx * cx + cy * cy + cz * cz);
    if (!(len > 0.0) || !std::isfinite(len)) return false;
    nx = cx / len;
    ny = cy / len;
    nz = cz / len;
    return true;
}

/// The normal bin of a unit normal for the six bins: the dominant axis and its sign (ties to the lower axis).
std::uint32_t BinOf6(double nx, double ny, double nz) noexcept {
    const double ax = std::fabs(nx);
    const double ay = std::fabs(ny);
    const double az = std::fabs(nz);
    if (ax >= ay && ax >= az) return nx < 0.0 ? 1u : 0u;
    if (ay >= az) return ny < 0.0 ? 3u : 2u;
    return nz < 0.0 ? 5u : 4u;
}

/// The padded cone and sphere of the triangles ids (147's MakeCone). The default (never) cone when no usable axis or
/// the padded cone is wider than kConeMinCos allows.
BinCone MakeCone(std::span<const Triangle> tris, std::span<const std::uint32_t> ids) {
    const BinCone never;
    if (ids.empty()) return never;
    double sx = 0.0, sy = 0.0, sz = 0.0;
    double lo[3] = { std::numeric_limits<double>::max(), std::numeric_limits<double>::max(), std::numeric_limits<double>::max() };
    double hi[3] = { -lo[0], -lo[1], -lo[2] };
    for (const std::uint32_t t : ids) {
        double nx = 0.0, ny = 0.0, nz = 0.0;
        if (!UnitNormal(tris[t], nx, ny, nz)) return never;
        sx += nx;
        sy += ny;
        sz += nz;
        for (const Vector3& v : { tris[t].v0, tris[t].v1, tris[t].v2 }) {
            const double q[3] = { v.x, v.y, v.z };
            for (int k = 0; k < 3; ++k) {
                lo[k] = std::min(lo[k], q[k]);
                hi[k] = std::max(hi[k], q[k]);
            }
        }
    }
    const double len = std::sqrt(sx * sx + sy * sy + sz * sz);
    if (!(len > 1.0e-9)) return never;
    BinCone c;
    c.ax = static_cast<float>(sx / len);
    c.ay = static_cast<float>(sy / len);
    c.az = static_cast<float>(sz / len);
    const double fx = c.ax, fy = c.ay, fz = c.az;
    const double flen = std::sqrt(fx * fx + fy * fy + fz * fz);
    if (!(flen > 0.5)) return never;
    double minDot = 1.0;
    for (const std::uint32_t t : ids) {
        double nx = 0.0, ny = 0.0, nz = 0.0;
        if (!UnitNormal(tris[t], nx, ny, nz)) return never;
        minDot = std::min(minDot, (fx * nx + fy * ny + fz * nz) / flen);
    }
    minDot = std::min(1.0, minDot);
    const double sinMin = std::sqrt(std::max(0.0, 1.0 - minDot * minDot));
    const double cosT = minDot * std::cos(kConePadRad) - sinMin * std::sin(kConePadRad);
    if (!(cosT >= kConeMinCos)) return never;
    c.cosT = static_cast<float>(cosT);
    c.sinT = static_cast<float>(std::sqrt(std::max(0.0, 1.0 - cosT * cosT)));
    c.cx = static_cast<float>(0.5 * (lo[0] + hi[0]));
    c.cy = static_cast<float>(0.5 * (lo[1] + hi[1]));
    c.cz = static_cast<float>(0.5 * (lo[2] + hi[2]));
    double far2 = 0.0;
    for (const std::uint32_t t : ids) {
        for (const Vector3& v : { tris[t].v0, tris[t].v1, tris[t].v2 }) {
            const double qx = static_cast<double>(v.x) - c.cx;
            const double qy = static_cast<double>(v.y) - c.cy;
            const double qz = static_cast<double>(v.z) - c.cz;
            far2 = std::max(far2, qx * qx + qy * qy + qz * qz);
        }
    }
    c.r = std::nextafter(static_cast<float>(std::sqrt(far2) * (1.0 + kSpherePadRel)), std::numeric_limits<float>::infinity());
    return c;
}

void PushCone(std::vector<float>& out, const BinCone& c) {
    out.insert(out.end(), { c.cx, c.cy, c.cz, c.r, c.ax, c.ay, c.az, c.cosT, c.sinT, 0.0f, 0.0f, 0.0f });
}

/// The cone at index i of the 12-float table (the layout PushCone writes).
BinCone ConeAt(const std::vector<float>& cones, std::uint32_t i) {
    const float* c = cones.data() + std::size_t{ i } * 12;
    BinCone b;
    b.cx = c[0];
    b.cy = c[1];
    b.cz = c[2];
    b.r = c[3];
    b.ax = c[4];
    b.ay = c[5];
    b.az = c[6];
    b.cosT = c[7];
    b.sinT = c[8];
    return b;
}

/// One bin of a group in the mesh's binned order: its cone, and its range in the mesh's binned index buffer (local units).
struct LocalBin {
    BinCone cone;
    std::uint32_t first = 0;
    std::uint32_t count = 0;
};

/// One group of a mesh in the binned order: its bins [binBegin, binEnd) and its always-drawn tail.
struct LocalGroup {
    std::uint32_t binBegin = 0, binEnd = 0;
    std::uint32_t tailFirst = 0, tailCount = 0;
    BinCone cone; ///< the group's cone over its cullable triangles
};

/// Winner 147's BuildBinLayout for one mesh (k = 6, openAlways = true), in the grouped triangle order: a group's
/// triangles are contiguous in the grouped index buffer and ascending by id, as the winner's members[] are.
void LayoutMeshBins(const scene::GroupedMesh& g, std::uint32_t groups, const std::vector<Triangle>& tris,
                    const std::vector<std::uint8_t>& closedTriangle, std::vector<LocalGroup>& walk,
                    std::vector<LocalBin>& bins, std::vector<std::uint32_t>& order) {
    std::vector<std::vector<std::uint32_t>> bucket(kBins + 1);
    std::vector<std::uint32_t> groupIds;
    for (std::uint32_t gi = 0; gi < groups; ++gi) {
        for (auto& b : bucket) b.clear();
        const std::uint32_t first = g.groupFirst[gi] / 3;
        const std::uint32_t n = g.groupCount[gi] / 3;
        for (std::uint32_t t = first; t < first + n; ++t) {
            double nx = 0.0, ny = 0.0, nz = 0.0;
            const bool usable = UnitNormal(tris[t], nx, ny, nz);
            const bool always = !usable || closedTriangle[t] == 0;
            bucket[always ? kBins : BinOf6(nx, ny, nz)].push_back(t);
        }
        LocalGroup w;
        w.binBegin = static_cast<std::uint32_t>(bins.size());
        groupIds.clear();
        for (std::uint32_t b = 0; b < kBins; ++b) {
            if (bucket[b].empty()) continue;
            groupIds.insert(groupIds.end(), bucket[b].begin(), bucket[b].end());
            LocalBin e;
            e.cone = MakeCone(tris, bucket[b]);
            e.first = 3 * static_cast<std::uint32_t>(order.size());
            e.count = 3 * static_cast<std::uint32_t>(bucket[b].size());
            bins.push_back(e);
            order.insert(order.end(), bucket[b].begin(), bucket[b].end());
        }
        w.binEnd = static_cast<std::uint32_t>(bins.size());
        w.tailFirst = 3 * static_cast<std::uint32_t>(order.size());
        w.tailCount = 3 * static_cast<std::uint32_t>(bucket[kBins].size());
        order.insert(order.end(), bucket[kBins].begin(), bucket[kBins].end());
        w.cone = MakeCone(tris, groupIds);
        walk.push_back(w);
    }
}

/// The table rows of the key of an eye in the object's frame: winner 168's rule (StoredTable168Io.hpp), the same
/// arithmetic as the 168 feature (R^T (eye - t) with the model's rotation and translation).
std::uint32_t KeyOfObjectEye(const scene::SceneObject& o, Vector3 eye, const GpuBinMesh174& m, bool& beyond,
                             Vector3& eyeObject) {
    const float16 mf = MatrixToFloatV(o.model);
    const float* mm = mf.v;
    const float dx = eye.x - mm[12], dy = eye.y - mm[13], dz = eye.z - mm[14];
    eyeObject = Vector3{ mm[0] * dx + mm[1] * dy + mm[2] * dz, mm[4] * dx + mm[5] * dy + mm[6] * dz,
                         mm[8] * dx + mm[9] * dy + mm[10] * dz };
    const double rel[3] = { double(eyeObject.x) - double(m.rig.x), double(eyeObject.y) - double(m.rig.y),
                            double(eyeObject.z) - double(m.rig.z) };
    return StoredKeyOfEye168(rel, m.unit, beyond);
}

} // namespace

std::size_t GpuBinTables174::WorstCommands(std::span<const scene::SceneObject> objects) const noexcept {
    std::size_t total = 0;
    for (const scene::SceneObject& o : objects) total += meshes[o.mesh].maxRowCount;
    return total;
}

bool BuildGpuBinTables174(const scene::WinnerScene& scene, const StoredTableSet168& set, GpuBinTables174& out,
                          std::string& error) {
    out = GpuBinTables174{};
    if (set.meshes.size() != scene.meshes.size()) {
        error = "the stored tables do not match the scene's meshes";
        return false;
    }
    std::vector<std::uint32_t> ids;
    for (std::size_t k = 0; k < scene.meshes.size(); ++k) {
        const scene::SceneMesh& sm = scene.meshes[k];
        const StoredMesh168& sr = set.meshes[k];
        const scene::GroupedMesh& g = sm.grouped;
        const std::uint32_t groups = static_cast<std::uint32_t>(sm.groupCount);
        if (g.TriangleCount() == 0 || groups == 0) {
            error = "mesh " + sr.spec.meshName + " has no triangles or no groups";
            return false;
        }
        // The triangles in grouped order (the same welding as the winners' BuildMesh: topology and normals are the same).
        std::vector<Triangle> tris(g.TriangleCount());
        for (std::size_t t = 0; t < tris.size(); ++t) {
            Vector3* v[3] = { &tris[t].v0, &tris[t].v1, &tris[t].v2 };
            for (int c = 0; c < 3; ++c) {
                const std::size_t p = 3 * std::size_t{ g.indices[3 * t + c] };
                *v[c] = Vector3{ g.positions[p], g.positions[p + 1], g.positions[p + 2] };
            }
        }
        const scene::Topology topo = scene::AnalyseTopology(tris);

        GpuBinMesh174 m;
        m.coneBase = static_cast<std::uint32_t>(out.cones.size() / 12);
        m.groups = groups;
        m.rig = sr.spec.rig;
        m.unit = sr.spec.unit;

        std::vector<LocalGroup> walk;
        std::vector<LocalBin> bins;
        std::vector<std::uint32_t> order;
        LayoutMeshBins(g, groups, tris, topo.closedTriangle, walk, bins, order);

        // The mesh's binned index buffer: its triangles in binned order, with absolute vertex ids (the shared buffers).
        const std::uint32_t binBase = static_cast<std::uint32_t>(out.binIndices.size());
        m.binFirst = binBase;
        m.binCount = static_cast<std::uint32_t>(order.size() * 3);
        for (const std::uint32_t t : order) {
            for (int c = 0; c < 3; ++c) {
                out.binIndices.push_back(g.indices[3 * std::size_t{ t } + c] + static_cast<std::uint32_t>(sr.baseVertex));
            }
        }
        // Cones: the groups' cones, then the bins' (a row entry names both relative to the mesh's block).
        for (const LocalGroup& w : walk) PushCone(out.cones, w.cone);
        for (const LocalBin& b : bins) PushCone(out.cones, b.cone);
        out.bins += bins.size();

        // Each row: one entry per bin and one tail per kept group (t147's draw order: group by group, bins, then the tail).
        const std::uint32_t keys = sr.table.keys;
        m.rowBase.assign(keys, 0);
        m.rowCount.assign(keys, 0);
        m.rowGroups.assign(keys, 0);
        m.rowTriangles.assign(keys, 0);
        for (std::uint32_t key = 0; key < keys; ++key) {
            const std::uint8_t* row = sr.table.Row(key);
            const std::size_t first = out.entries.size();
            m.rowBase[key] = static_cast<std::uint32_t>(first);
            for (std::uint32_t gi = 0; gi < groups; ++gi) {
                if (row[gi] == 0) continue;
                const LocalGroup& w = walk[gi];
                const std::uint32_t nb = w.binEnd - w.binBegin;
                for (std::uint32_t b = w.binBegin; b < w.binEnd; ++b) {
                    out.entries.push_back(GpuBinEntry174{ binBase + bins[b].first, bins[b].count, groups + b, gi, nb == 1 ? 2u : 0u });
                }
                if (w.tailCount != 0) out.entries.push_back(GpuBinEntry174{ binBase + w.tailFirst, w.tailCount, 0u, gi, 1u });
                ++m.rowGroups[key];
                m.rowTriangles[key] += g.groupCount[gi] / 3;
            }
            m.rowCount[key] = static_cast<std::uint32_t>(out.entries.size() - first);
            m.maxRowCount = std::max(m.maxRowCount, m.rowCount[key]);
        }
        out.meshes.push_back(std::move(m));
    }
    if (out.entries.size() > std::size_t{ 0xffffffffu }) {
        error = "the bin tables have too many row entries";
        return false;
    }
    return true;
}

void DecideGpuBins174(const GpuBinTables174& t, std::span<const scene::SceneObject> objects, const math::Frustum& frustum,
                      Vector3 eye, GpuBinDecision174& out) {
    out.groupsListed = 0;
    out.trianglesListed = 0;
    out.beyondLastBand = 0;
    out.records.clear();
    out.items = 0;
    PlainPipeline::KeepObjects(objects, frustum, out.kept);
    out.keys.resize(objects.size());
    out.outBase.assign(objects.size(), 0u);
    out.count.assign(objects.size(), 0u);
    for (const std::uint32_t id : out.kept) {
        const scene::SceneObject& o = objects[id];
        const GpuBinMesh174& m = t.meshes[o.mesh];
        bool beyond = false;
        Vector3 eyeObject{};
        const std::uint32_t key = KeyOfObjectEye(o, eye, m, beyond, eyeObject);
        if (beyond) ++out.beyondLastBand;
        out.keys[id] = key;
        out.groupsListed += m.rowGroups[key];
        out.trianglesListed += m.rowTriangles[key];
        const std::uint32_t n = m.rowCount[key];
        if (n == 0) continue;
        GpuBinRecord174 r;
        r.eye[0] = eyeObject.x;
        r.eye[1] = eyeObject.y;
        r.eye[2] = eyeObject.z;
        r.tBase = m.rowBase[key];
        r.count = n;
        r.outBase = out.items;
        r.coneBase = m.coneBase;
        out.records.push_back(r);
        out.outBase[id] = out.items;
        out.count[id] = n;
        out.items += n;
    }
}

void DebugVisibleRanges174(const GpuBinTables174& t, const scene::SceneObject& o, Vector3 eye, std::vector<StoredRun168>& visible) {
    visible.clear();
    const GpuBinMesh174& m = t.meshes[o.mesh];
    bool beyond = false;
    Vector3 eyeObject{};
    const std::uint32_t key = KeyOfObjectEye(o, eye, m, beyond, eyeObject);
    const GpuBinEntry174* ent = t.entries.data() + m.rowBase[key];
    for (std::uint32_t e = 0; e < m.rowCount[key]; ++e) {
        // The pass's test (misc.glsl BINS_COMP): a tail is always drawn; a group back-facing for the eye is not; a mixed
        // group's bin is not when it is back-facing (a single-bin group has no bin test).
        const GpuBinEntry174& en = ent[e];
        bool shown = true;
        if ((en.flags & 1u) == 0u) {
            const std::uint8_t gcls = ConeSide(ConeAt(t.cones, m.coneBase + en.group), eyeObject.x, eyeObject.y, eyeObject.z);
            if (gcls == kSideBack) {
                shown = false;
            } else if (gcls == kSideMixed && (en.flags & 2u) == 0u &&
                       ConeSide(ConeAt(t.cones, m.coneBase + en.bin), eyeObject.x, eyeObject.y, eyeObject.z) == kSideBack) {
                shown = false;
            }
        }
        if (shown) visible.push_back(StoredRun168{ en.first, en.count });
    }
    std::sort(visible.begin(), visible.end(),
              [](const StoredRun168& a, const StoredRun168& b) { return a.firstIndex < b.firstIndex; });
}

bool CheckGpuBinAnswers174(const scene::WinnerScene& scene, const StoredTableSet168& set, const GpuBinTables174& t,
                           const std::vector<scene::PathFrame>& path, std::span<const std::size_t> frames,
                           std::string& report) {
    const float aspect = 1.0f;
    std::ostringstream out;
    bool ok = true;
    GpuBinDecision174 decision;
    for (const std::size_t f : frames) {
        if (f >= path.size()) {
            report = "frame " + std::to_string(f) + " is past the path";
            return false;
        }
        const Camera3D cam = PlainPipeline::PathCamera(path[f]);
        const Matrix vp = PlainPipeline::ViewProjection(cam, aspect);
        DecideGpuBins174(t, scene.file.objects, render::FrustumFromViewProjection(vp), cam.position, decision);

        // Reference kept set: the six planes from the matrix rows, the box test (positive vertex), as the 168 check.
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
        for (std::uint32_t id = 0; id < scene.file.objects.size(); ++id) {
            const BoundingBox& b = scene.file.objects[id].world;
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
        std::uint64_t keptDiffer = decision.kept == keptRef ? 0 : 1;
        std::uint64_t keyDiffer = 0, entryDiffer = 0, groupDiffer = 0;
        std::uint64_t groupsDrawn = 0, groupsRef = 0, trianglesDrawn = 0, trianglesRef = 0, commands = 0;
        std::uint64_t entriesRead = 0;
        for (const std::uint32_t id : keptRef) {
            const scene::SceneObject& o = scene.file.objects[id];
            const GpuBinMesh174& gm = t.meshes[o.mesh];
            const scene::SceneMesh& mesh = scene.meshes[o.mesh];
            const StoredMesh168& sm = set.meshes[o.mesh];
            // The eye through the inverse of the model matrix (independent of the decision's arithmetic).
            const Vector3 eyeRef = Vector3Transform(cam.position, MatrixInvert(o.model));
            const double rel[3] = { double(eyeRef.x) - double(sm.spec.rig.x), double(eyeRef.y) - double(sm.spec.rig.y),
                                    double(eyeRef.z) - double(sm.spec.rig.z) };
            bool beyond = false;
            const std::uint32_t key = StoredKeyOfEye168(rel, sm.spec.unit, beyond);
            if (decision.keys[id] != key) ++keyDiffer;
            const std::uint32_t groups = gm.groups;
            const std::uint32_t n = gm.rowCount[key];
            const GpuBinEntry174* ent = t.entries.data() + gm.rowBase[key];

            // Winner 147's host bin test (BuildBinRanges), per group: a front group whole, a back group its tail, a mixed
            // group each bin that is not back-facing (a single-bin group none is tested) plus its tail.
            std::vector<std::vector<std::uint32_t>> binsOf(groups); // indices into ent of the group's bins
            std::vector<std::int64_t> tailOf(groups, -1);
            for (std::uint32_t e = 0; e < n; ++e) {
                if (ent[e].flags & 1u) tailOf[ent[e].group] = e;
                else binsOf[ent[e].group].push_back(e);
            }
            std::vector<std::uint64_t> refDrawn(groups, 0), passDrawn(groups, 0);
            for (std::uint32_t gi = 0; gi < groups; ++gi) {
                if (binsOf[gi].empty() && tailOf[gi] < 0) continue;
                const std::uint8_t cls = ConeSide(ConeAt(t.cones, gm.coneBase + gi), static_cast<float>(eyeRef.x),
                                                  static_cast<float>(eyeRef.y), static_cast<float>(eyeRef.z));
                if (cls == kSideFront) {
                    refDrawn[gi] = mesh.grouped.groupCount[gi];
                } else if (cls == kSideMixed) {
                    for (const std::uint32_t e : binsOf[gi]) {
                        const bool single = (ent[e].flags & 2u) != 0;
                        if (single || ConeSide(ConeAt(t.cones, gm.coneBase + ent[e].bin), static_cast<float>(eyeRef.x),
                                               static_cast<float>(eyeRef.y), static_cast<float>(eyeRef.z)) != kSideBack) {
                            refDrawn[gi] += ent[e].count;
                        }
                    }
                }
                if (tailOf[gi] >= 0) refDrawn[gi] += ent[tailOf[gi]].count;
            }
            // The pass's rule per entry, with the decision's own eye (the record the GPU reads).
            if (decision.count[id] != n) ++entryDiffer;
            if (decision.count[id] != 0) {
                const GpuBinRecord174* rec = nullptr;
                for (const GpuBinRecord174& r : decision.records) {
                    if (r.tBase == gm.rowBase[key] && r.outBase == decision.outBase[id]) {
                        rec = &r;
                        break;
                    }
                }
                if (rec == nullptr) ++entryDiffer;
                else {
                    const float* ee = rec->eye;
                    const std::uint32_t coneBase = rec->coneBase;
                    for (std::uint32_t e = 0; e < rec->count; ++e) {
                        const GpuBinEntry174& en = ent[e];
                        ++entriesRead;
                        bool vis = true;
                        if ((en.flags & 1u) == 0u) {
                            const std::uint8_t gcls = ConeSide(ConeAt(t.cones, coneBase + en.group), ee[0], ee[1], ee[2]);
                            if (gcls == kSideBack) vis = false;
                            else if (gcls == kSideMixed && (en.flags & 2u) == 0u &&
                                     ConeSide(ConeAt(t.cones, coneBase + en.bin), ee[0], ee[1], ee[2]) == kSideBack) {
                                vis = false;
                            }
                        }
                        if (vis) {
                            passDrawn[en.group] += en.count;
                            ++commands;
                        }
                    }
                }
            }
            for (std::uint32_t gi = 0; gi < groups; ++gi) {
                if (refDrawn[gi] != passDrawn[gi]) ++groupDiffer;
                if (refDrawn[gi] != 0) {
                    ++groupsRef;
                    trianglesRef += refDrawn[gi] / 3;
                }
                if (passDrawn[gi] != 0) {
                    ++groupsDrawn;
                    trianglesDrawn += passDrawn[gi] / 3;
                }
            }
        }
        if (decision.items != 0) {
            // The items the pass writes are the entries of the kept rows (one command per entry).
            std::uint64_t items = 0;
            for (const std::uint32_t id : keptRef) items += decision.count[id];
            if (items != decision.items) ++entryDiffer;
        }
        const bool frameOk = keptDiffer == 0 && keyDiffer == 0 && entryDiffer == 0 && groupDiffer == 0;
        ok = ok && frameOk;
        out << "frame " << f << ": kept " << decision.kept.size() << " (reference " << keptRef.size()
            << (keptDiffer == 0 ? "" : ", DIFFERENT") << "), keys differing " << keyDiffer << ", entries " << decision.items
            << " (differing " << entryDiffer << "; read " << entriesRead << "), groups drawn " << groupsDrawn
            << " (reference " << groupsRef << ", differing " << groupDiffer << "), triangles drawn " << trianglesDrawn
            << " (reference " << trianglesRef << "), commands non-zero " << commands << ", groups the table lists "
            << decision.groupsListed << (frameOk ? ", same" : ", DIFFERENT") << "\n";
    }
    report = out.str();
    return ok;
}

} // namespace nosp::features
