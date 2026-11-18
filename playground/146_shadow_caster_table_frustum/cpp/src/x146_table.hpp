#pragma once

// Idea 146 (idea 109's fixed variant): the per-frame decision code, header-only and free of GL, so the tool's draw mode and
// its --self-check run the very same functions. Plan: .ignore/implementation/plan_shadow_caster_table_frustum.md, section 3.
//
//   Frustum, MakeFrustum, BoxMeetsFrustum   idea 109's light frustum and its reference box test, copied unchanged
//   Planes, MakePlanes, BoxInside           the same six planes computed once per frame, then one test per box
//   Table, ParseTable, CellOf               the pose table (file layout below) and its lookup: a few float operations
//   PickFrustum                           the baseline's whole decision: planes, every group's box, merged buffer ranges
//   PickTable                             ours: planes, lookup, the boxes of the groups the cell keeps, merged ranges;
//                                           on a miss (pose outside the shells, or an empty cell) exactly PickFrustum
//   PickMask                              a precomputed row of bytes (the oracle arm) merged into ranges
//   RangesToMask                            the ranges back to one byte per group (the record of what was drawn)
//
// Table file (little endian), written by scripts/shadow_table_core.py:
//   char[8]  "X146TBL1"
//   uint32   groups, dirBins, shellBins, reserved (0)
//   float32  rig[3], radius
//   float32  shellEdges[shellBins + 1]      ascending ratios |light - rig| / radius
//   uint32   posesInCell[cells]             cells = shellBins * dirBins * dirBins; 0 = an empty cell (a miss)
//   uint32   offsets[cells + 1]
//   uint32   indices[offsets[cells]]        per cell ascending group indices: the union of the groups visible from the
//                                           training poses of the cell
// Cell of a light position: the shell bin of |d| / radius (d = light - rig), then the octahedral map of d onto a
// dirBins x dirBins grid; cell = (shell * dirBins + iv) * dirBins + iu.

#include <cmath>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

namespace nosp::x146 {

inline constexpr float kDegToRad = 0.017453292519943295f;

// ---- idea 109's frustum (copied unchanged: the reference the planes are checked against) -----------------------------

struct Frustum {
    float eye[3]{};
    float target[3]{};
    float worldUp[3]{};
    float right[3]{};
    float up[3]{};
    float fwd[3]{};
    float t = 1.0f; // tan(fovy / 2), aspect 1
    float nearD = 0.1f;
    float farD = 100.0f;
};

inline float Dot3(const float* a, const float* b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

inline void Cross3(const float* a, const float* b, float* out) {
    out[0] = a[1] * b[2] - a[2] * b[1];
    out[1] = a[2] * b[0] - a[0] * b[2];
    out[2] = a[0] * b[1] - a[1] * b[0];
}

inline bool Normalise3(float* v) {
    const float len = std::sqrt(Dot3(v, v));
    if (!(len > 0.0f)) return false;
    v[0] /= len;
    v[1] /= len;
    v[2] /= len;
    return true;
}

// The frustum of a light at `eye` aimed at `target`. The reference up is world y, unless the aim is (nearly) vertical, then
// world z. False for a zero-length aim.
inline bool MakeFrustum(const float* eye, const float* target, float fovyDeg, float nearD, float farD, Frustum& out) {
    float fwd[3] = {target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]};
    if (!Normalise3(fwd)) return false;
    float ref[3] = {0.0f, 1.0f, 0.0f};
    if (std::fabs(fwd[1]) > 0.99f) {
        ref[0] = 0.0f;
        ref[1] = 0.0f;
        ref[2] = 1.0f;
    }
    float right[3];
    Cross3(fwd, ref, right);
    if (!Normalise3(right)) return false;
    float up[3];
    Cross3(right, fwd, up);
    for (int i = 0; i < 3; ++i) {
        out.eye[i] = eye[i];
        out.target[i] = target[i];
        out.worldUp[i] = ref[i];
        out.fwd[i] = fwd[i];
        out.right[i] = right[i];
        out.up[i] = up[i];
    }
    out.t = std::tan(0.5f * fovyDeg * kDegToRad);
    out.nearD = nearD;
    out.farD = farD;
    return true;
}

// Idea 109's test, unchanged: the box [lo, hi] meets the frustum when its positive vertex is inside each of the six planes.
inline bool BoxMeetsFrustum(const Frustum& f, const float* lo, const float* hi) {
    const float planes[6][4] = {
        {1.0f, 0.0f, f.t, 0.0f},  {-1.0f, 0.0f, f.t, 0.0f},     {0.0f, 1.0f, f.t, 0.0f},
        {0.0f, -1.0f, f.t, 0.0f}, {0.0f, 0.0f, 1.0f, -f.nearD}, {0.0f, 0.0f, -1.0f, f.farD},
    };
    for (const auto& p : planes) {
        float n[3];
        for (int i = 0; i < 3; ++i) n[i] = p[0] * f.right[i] + p[1] * f.up[i] + p[2] * f.fwd[i];
        const float d = p[3] - Dot3(n, f.eye);
        float pv[3];
        for (int i = 0; i < 3; ++i) pv[i] = n[i] >= 0.0f ? hi[i] : lo[i];
        if (Dot3(n, pv) + d < 0.0f) return false;
    }
    return true;
}

// ---- the same planes, computed once per frame -----------------------------------------------------------------------

struct Planes {
    float n[6][3]{};
    float d[6]{};
    std::uint8_t sel[6][3]{}; // index into a box's six floats (lo x y z, hi x y z) of the positive vertex, per axis
};

// The six world planes of a frustum, with the same float operations as BoxMeetsFrustum, so BoxInside agrees with it bit for bit.
inline void MakePlanes(const Frustum& f, Planes& out) {
    const float planes[6][4] = {
        {1.0f, 0.0f, f.t, 0.0f},  {-1.0f, 0.0f, f.t, 0.0f},     {0.0f, 1.0f, f.t, 0.0f},
        {0.0f, -1.0f, f.t, 0.0f}, {0.0f, 0.0f, 1.0f, -f.nearD}, {0.0f, 0.0f, -1.0f, f.farD},
    };
    for (int k = 0; k < 6; ++k) {
        const float* p = planes[k];
        for (int i = 0; i < 3; ++i) {
            out.n[k][i] = p[0] * f.right[i] + p[1] * f.up[i] + p[2] * f.fwd[i];
            out.sel[k][i] = static_cast<std::uint8_t>(out.n[k][i] >= 0.0f ? 3 + i : i);
        }
        out.d[k] = p[3] - Dot3(out.n[k], f.eye);
    }
}

// `box` is six floats: lo x y z, hi x y z.
inline bool BoxInside(const Planes& p, const float* box) {
    for (int k = 0; k < 6; ++k) {
        const float pv[3] = {box[p.sel[k][0]], box[p.sel[k][1]], box[p.sel[k][2]]};
        if (Dot3(p.n[k], pv) + p.d[k] < 0.0f) return false;
    }
    return true;
}

// ---- the scene one decision reads -------------------------------------------------------------------------------------

// The mesh as the draw sees it: one resident vertex buffer in group order, so group g is the vertex range
// [groupFirst[g], groupFirst[g] + groupCount[g]). `boxes` holds six floats per group.
struct Scene {
    int groups = 0;
    const float* boxes = nullptr;
    const int* groupFirst = nullptr;
    const int* groupCount = nullptr;
    float rig[3]{};
    float fovyDeg = 30.0f;
    float nearD = 0.1f;
    float farD = 100.0f;
};

// Appends group g to the range list, extending the last range when g follows the previous kept group.
inline void EmitGroup(const Scene& s, int g, int& prev, int* first, int* count, int& n) {
    if (n > 0 && g == prev + 1) {
        count[n - 1] += s.groupCount[g];
    } else {
        first[n] = s.groupFirst[g];
        count[n] = s.groupCount[g];
        ++n;
    }
    prev = g;
}

// The baseline's whole decision at one light position: the frustum, its planes, every group's box, the merged ranges.
// Returns the number of ranges (first/count need room for `groups` entries); 0 for a degenerate aim.
inline int PickFrustum(const Scene& s, const float* eye, int* first, int* count) {
    Frustum f;
    if (!MakeFrustum(eye, s.rig, s.fovyDeg, s.nearD, s.farD, f)) return 0;
    Planes p;
    MakePlanes(f, p);
    int n = 0, prev = -2;
    for (int g = 0; g < s.groups; ++g) {
        if (BoxInside(p, s.boxes + 6 * g)) EmitGroup(s, g, prev, first, count, n);
    }
    return n;
}

// ---- the pose table -----------------------------------------------------------------------------------------------------

struct Table {
    std::uint32_t groups = 0;
    std::uint32_t dirBins = 0;
    std::uint32_t shellBins = 0;
    float rig[3]{};
    float radius = 0.0f;
    std::vector<float> edges;
    std::vector<std::uint32_t> poses;
    std::vector<std::uint32_t> offsets;
    std::vector<std::uint32_t> indices;

    [[nodiscard]] std::size_t Cells() const { return static_cast<std::size_t>(shellBins) * dirBins * dirBins; }
};

inline constexpr char kTableMagic[8] = {'X', '1', '4', '6', 'T', 'B', 'L', '1'};

// Reads the file layout above. False with `error` on a short file, a bad magic, non-ascending edges, offsets that do not
// rise to the index count, or an index that is not an ascending group index below `groups`.
inline bool ParseTable(const std::vector<std::uint8_t>& bytes, Table& t, std::string& error) {
    std::size_t at = 0;
    auto take = [&](void* out, std::size_t size) {
        if (at + size > bytes.size()) return false;
        std::memcpy(out, bytes.data() + at, size);
        at += size;
        return true;
    };
    char magic[8];
    std::uint32_t head[4];
    if (!take(magic, 8) || std::memcmp(magic, kTableMagic, 8) != 0) {
        error = "not an X146TBL1 table";
        return false;
    }
    if (!take(head, sizeof head) || !take(t.rig, sizeof t.rig) || !take(&t.radius, sizeof t.radius)) {
        error = "the table header is cut short";
        return false;
    }
    t.groups = head[0];
    t.dirBins = head[1];
    t.shellBins = head[2];
    if (t.groups == 0 || t.dirBins == 0 || t.shellBins == 0 || t.dirBins > 4096 || t.shellBins > 4096 || !(t.radius > 0.0f)) {
        error = "the table header holds a zero or absurd size or radius";
        return false;
    }
    const std::size_t cells = t.Cells();
    t.edges.assign(t.shellBins + 1, 0.0f);
    t.poses.assign(cells, 0u);
    t.offsets.assign(cells + 1, 0u);
    if (!take(t.edges.data(), t.edges.size() * 4) || !take(t.poses.data(), cells * 4) ||
        !take(t.offsets.data(), (cells + 1) * 4)) {
        error = "the table arrays are cut short";
        return false;
    }
    for (std::size_t i = 0; i + 1 < t.edges.size(); ++i) {
        if (!(t.edges[i] > 0.0f) || !(t.edges[i + 1] > t.edges[i])) {
            error = "the shell edges are not positive and ascending";
            return false;
        }
    }
    if (t.offsets[0] != 0) {
        error = "the first offset is not 0";
        return false;
    }
    for (std::size_t c = 0; c < cells; ++c) {
        if (t.offsets[c + 1] < t.offsets[c]) {
            error = "the offsets fall";
            return false;
        }
    }
    t.indices.assign(t.offsets[cells], 0u);
    if (!take(t.indices.data(), t.indices.size() * 4) || at != bytes.size()) {
        error = "the index array does not fill the rest of the file";
        return false;
    }
    for (std::size_t c = 0; c < cells; ++c) {
        for (std::uint32_t i = t.offsets[c]; i < t.offsets[c + 1]; ++i) {
            if (t.indices[i] >= t.groups || (i > t.offsets[c] && t.indices[i] <= t.indices[i - 1])) {
                error = "a cell's indices are not ascending group indices";
                return false;
            }
        }
    }
    return true;
}

// The cell of a light position, or -1 when the light sits at the rig centre or outside every shell bin. The float
// operations are mirrored one for one by scripts/shadow_table_core.py cell_of (float32), so both sides pick the same cell.
inline int CellOf(const Table& t, const float* eye) {
    const float dx = eye[0] - t.rig[0], dy = eye[1] - t.rig[1], dz = eye[2] - t.rig[2];
    const float r = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (!(r > 0.0f)) return -1;
    const float ratio = r / t.radius;
    if (!(ratio >= t.edges.front()) || !(ratio < t.edges.back())) return -1;
    std::uint32_t shell = 0;
    while (shell + 1 < t.shellBins && ratio >= t.edges[shell + 1]) ++shell;
    const float inv = 1.0f / (std::fabs(dx) + std::fabs(dy) + std::fabs(dz));
    float px = dx * inv, py = dy * inv;
    if (dz < 0.0f) {
        const float qx = (1.0f - std::fabs(py)) * (px >= 0.0f ? 1.0f : -1.0f);
        const float qy = (1.0f - std::fabs(px)) * (py >= 0.0f ? 1.0f : -1.0f);
        px = qx;
        py = qy;
    }
    const int n = static_cast<int>(t.dirBins);
    int iu = static_cast<int>((px * 0.5f + 0.5f) * static_cast<float>(n));
    int iv = static_cast<int>((py * 0.5f + 0.5f) * static_cast<float>(n));
    iu = iu < 0 ? 0 : (iu >= n ? n - 1 : iu);
    iv = iv < 0 ? 0 : (iv >= n ? n - 1 : iv);
    return (static_cast<int>(shell) * n + iv) * n + iu;
}

// Ours, the whole decision at one light position: the frustum and its planes, the lookup, then only the boxes of the
// groups the cell keeps (the final list is table AND frustum), merged into ranges. A miss (cell -1 or an empty cell) runs
// the baseline's loop over every group instead. `cell` and `hit` report what happened.
inline int PickTable(const Scene& s, const Table& t, const float* eye, int* first, int* count, int& cell, bool& hit) {
    Frustum f;
    cell = -1;
    hit = false;
    if (!MakeFrustum(eye, s.rig, s.fovyDeg, s.nearD, s.farD, f)) return 0;
    Planes p;
    MakePlanes(f, p);
    cell = CellOf(t, eye);
    int n = 0, prev = -2;
    if (cell >= 0 && t.poses[static_cast<std::size_t>(cell)] != 0) {
        hit = true;
        const std::uint32_t* it = t.indices.data() + t.offsets[static_cast<std::size_t>(cell)];
        const std::uint32_t* end = t.indices.data() + t.offsets[static_cast<std::size_t>(cell) + 1];
        for (; it != end; ++it) {
            const int g = static_cast<int>(*it);
            if (BoxInside(p, s.boxes + 6 * g)) EmitGroup(s, g, prev, first, count, n);
        }
        return n;
    }
    for (int g = 0; g < s.groups; ++g) {
        if (BoxInside(p, s.boxes + 6 * g)) EmitGroup(s, g, prev, first, count, n);
    }
    return n;
}

// A precomputed row (one byte per group, non-zero = draw) merged into ranges: the oracle arm, no test of any kind.
inline int PickMask(const Scene& s, const std::uint8_t* row, int* first, int* count) {
    int n = 0, prev = -2;
    for (int g = 0; g < s.groups; ++g) {
        if (row[g]) EmitGroup(s, g, prev, first, count, n);
    }
    return n;
}

// The ranges back to one byte per group. False when a range does not start and end on group boundaries.
inline bool RangesToMask(const Scene& s, const int* first, const int* count, int n, std::uint8_t* keep) {
    for (int g = 0; g < s.groups; ++g) keep[g] = 0;
    int g = 0;
    for (int r = 0; r < n; ++r) {
        while (g < s.groups && s.groupFirst[g] != first[r]) ++g;
        int left = count[r];
        while (left > 0 && g < s.groups) {
            keep[g] = 1;
            left -= s.groupCount[g];
            ++g;
        }
        if (left != 0) return false;
    }
    return true;
}

} // namespace nosp::x146
