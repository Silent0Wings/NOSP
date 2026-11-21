#pragma once

// Winners 146 and 162 (batch 2): the shadow-caster table and its decisions, as the app runs them. The code is the winners'
// own (winning_ideas/146_*/cpp/src/x146_table.hpp, winning_ideas/162_*/cpp/src/x162_tuned.hpp), ported and cut down to what
// the feature draws: the scalar light-frustum test (146's baseline), the tuned structure-of-arrays test (162's baseline and
// 162's table arm), and 146's table arm (the chosen method, scalar). The box tree of 146's gate is not ported.
//
// Table file: "X146TBL1" (see the winner's x146_table.hpp for the layout). One table per mesh and seed; the feature reads
// seed 4242 of every tier mesh.

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::features::caster146 {

inline constexpr float kDegToRad = 0.017453292519943295f;

/// The light's frustum as idea 109 defines it (eye, aim, reference up, basis, tan(fovy/2) with aspect 1).
struct Frustum {
    float eye[3]{};
    float target[3]{};
    float worldUp[3]{};
    float right[3]{};
    float up[3]{};
    float fwd[3]{};
    float t = 1.0f;
    float nearD = 0.1f;
    float farD = 100.0f;
};

/// The six world planes of a frustum, computed once per decision.
struct Planes {
    float n[6][3]{};
    float d[6]{};
    std::uint8_t sel[6][3]{}; // index of the positive vertex per axis in a box (lo x y z, hi x y z)
};

/// The mesh as the draw sees it: its triangles sorted by group (one resident vertex buffer), the vertex range of each group,
/// and each group's box (six floats, lo then hi).
struct CasterMesh {
    std::vector<float> vertices; // 9 floats per triangle, group order
    std::vector<int> groupFirst; // first vertex of each group
    std::vector<int> groupCount; // vertices of each group
    std::vector<float> boxes;    // six floats per group
    int groups = 0;
    int triangles = 0;
};

/// The table of one mesh and seed.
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
};

/// Idea 162's structure-of-arrays boxes (centre and half extent), padded to a multiple of 8.
struct BoxSoA {
    int count = 0;
    int padded = 0;
    std::vector<float> cx, cy, cz, hx, hy, hz;
};

/// Scratch of the tuned decisions, sized once per mesh.
struct TunedScratch {
    BoxSoA list;
    std::vector<int> ids;
    std::vector<std::uint8_t> keep;
};

enum class Kernel { Scalar, Avx2 };

/// What a decision needs of the mesh and the camera rig: the groups, their boxes and ranges, the rig centre and the lens.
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

/// Builds the mesh's group-sorted triangles and boxes from its corners (9 floats per triangle) and the int32 group of each
/// triangle (the winners' group map). False with \p error on a negative group index or a size mismatch.
[[nodiscard]] bool BuildCasterMesh(const std::vector<float>& corners, const std::vector<std::int32_t>& groupOf, CasterMesh& out,
                                   std::string& error);

[[nodiscard]] bool MakeFrustum(const float* eye, const float* target, float fovyDeg, float nearD, float farD, Frustum& out);
void MakePlanes(const Frustum& f, Planes& out);

/// The six-float box inside every plane: the positive vertex passes each one (the winners' test, bit for bit).
[[nodiscard]] inline bool BoxInside(const Planes& p, const float* box) {
    for (int k = 0; k < 6; ++k) {
        const float pv[3] = {box[p.sel[k][0]], box[p.sel[k][1]], box[p.sel[k][2]]};
        const float dot = p.n[k][0] * pv[0] + p.n[k][1] * pv[1] + p.n[k][2] * pv[2];
        if (dot + p.d[k] < 0.0f) return false;
    }
    return true;
}

/// Parses an X146TBL1 table. False with \p error on a bad magic, a short file or a broken layout.
[[nodiscard]] bool ParseTable(const std::vector<std::uint8_t>& bytes, Table& t, std::string& error);
/// The cell of a light position, or -1 (a miss: at the rig centre or outside the shells).
[[nodiscard]] int CellOf(const Table& t, const float* eye);

/// The scalar baseline: planes, every group's box, merged ranges. Returns the number of ranges.
[[nodiscard]] int PickFrustum(const Scene& s, const float* eye, int* first, int* count);
/// The tuned baseline: the same planes, the structure-of-arrays test over every group.
[[nodiscard]] int PickFrustumTuned(const Scene& s, const BoxSoA& soa, TunedScratch& sc, Kernel kernel, const float* eye,
                                   int* first, int* count);
/// The chosen method (146's table arm, scalar): the cell's groups tested against the planes; a miss runs PickFrustum.
[[nodiscard]] int PickTable(const Scene& s, const Table& t, const float* eye, int* first, int* count, int& cell, bool& hit);
/// 162's table arm (tuned): the cell's groups gathered into the SoA scratch and tested with the tuned kernel.
[[nodiscard]] int PickTableTuned(const Scene& s, const Table& t, const BoxSoA& soa, TunedScratch& sc, Kernel kernel,
                                 const float* eye, int* first, int* count, int& cell, bool& hit);

/// The ranges as one byte per group (1 = drawn). False when a range does not start and end on group boundaries.
[[nodiscard]] bool RangesToMask(const Scene& s, const int* first, const int* count, int n, std::uint8_t* keep);

[[nodiscard]] BoxSoA MakeBoxSoA(const float* boxes, int count);
[[nodiscard]] bool Avx2Usable();
void ResizeScratch(TunedScratch& sc, int n);

/// The held-out light eyes of a light file (idea 109's heldout_lights.csv: pose,split,shell,direction_id,x,y,z), three floats
/// per pose, poses in file order. False with \p error when the file is missing or a row is malformed.
[[nodiscard]] bool ReadHeldoutEyes(const std::string& path, std::vector<float>& eyes, std::string& error);

/// One mesh of the same-answers check: the feature's own mesh, table, box copy and held-out eyes, and the folder of the
/// winner's recorded draw (its run_keep_<arm>.bin rows, one byte per group per pose).
struct CheckMesh {
    std::string name;
    const CasterMesh* mesh = nullptr;
    const Table* table = nullptr;
    const BoxSoA* soa = nullptr;
    const std::vector<float>* eyes = nullptr;
    std::string keepDir;
};

/// The same-answers check: for every mesh and every held-out pose, the scalar and the tuned baselines against the winner's
/// recorded flat-frustum rows, and the table arms (scalar and tuned) against the recorded table rows (seed 4242). Prints one
/// line per mesh and arm. Returns the number of differing (pose, group) entries over all of them (0 = the same answers).
[[nodiscard]] long long SameAnswersCheck146(const std::vector<CheckMesh>& meshes, Kernel kernel);

} // namespace nosp::features::caster146
