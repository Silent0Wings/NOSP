// test_split_families_ext.cpp -- split families 2-4 (camera_frame,
// free_oriented, pca) behind ISplitFamily, scored by the ONE shared scorer.
//
//  U  camera basis orthonormal (incl. a pole view); the right and up planes
//     contain the view ray (n . forward = 0); candidate counts 75 / 525 / 75;
//     icosphere counts 9 / 21 / 81 (measured), no antipodal duplicates, world axes
//     present; diagnostics in [0, 90].
//  G  (a) an oriented axis-normal plane scores bit-identically to the
//     axis-aligned plane at the same offset (the free family cannot "beat" or
//     "miss" family 0 through representation); (b) camera-frame equivariance
//     measured under 5 random rigid rotations (see the note at the test).
//  N  degenerate camera / planar mesh -> degenerate candidates (+inf), no NaN.
//  D  two evaluations are bit-identical.
//  I  all three families evaluate on the bunny with finite best costs.
//  B  icosphere grids (hemisphere + full sphere, levels 0-3) are bit-identical
//     to the pre-consolidation generators, copied below as the reference.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/math/Icosphere.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <map>
#include <memory>
#include <random>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

float Dot(const Vector3& a, const Vector3& b) { return a.x * b.x + a.y * b.y + a.z * b.z; }

std::vector<FamilyResult> Evaluate(const std::vector<Triangle>& tris, const Camera3D& cam,
                                   const SplitFamilyRegistry& reg) {
    EvaluatorConfig cfg{};
    cfg.rayGridResolution = 16;
    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
    std::vector<RayHit> hits(rays.size());
    std::vector<std::uint32_t> idx(tris.size());
    BuildArena arena;
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    return OptimalSliceEvaluator::EvaluateFamilies(tris, cam, bounds, rays, hits, idx, arena, cfg,
                                                   reg, 1.0f);
}

void TestBasisAndCounts() {
    Camera3D cam{};
    cam.position = { 3.0f, 2.0f, 5.0f };
    cam.target = { 0.0f, 0.0f, 0.0f };
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    Camera3D pole = cam;
    pole.position = { 0.0f, 8.0f, 0.0f }; // looking straight down, up parallel to forward
    for (const Camera3D& c : { cam, pole }) {
        const CameraBasis b = ComputeCameraBasis(c);
        CHECK(b.valid);
        CHECK(std::fabs(Dot(b.forward, b.right)) < 1e-6f);
        CHECK(std::fabs(Dot(b.forward, b.up)) < 1e-6f);
        CHECK(std::fabs(Dot(b.right, b.up)) < 1e-6f);
        CHECK(std::fabs(Dot(b.right, b.right) - 1.0f) < 1e-5f);
        CHECK(std::fabs(Dot(b.up, b.up) - 1.0f) < 1e-5f);
        // The right and up planes contain the view ray: their normals are
        // orthogonal to forward, so every primary ray stays near one side.
    }
    Camera3D still = cam;
    still.target = still.position;
    CHECK(!ComputeCameraBasis(still).valid);

    CHECK(CameraFrameFamily().CandidateCount() == 75);
    CHECK(FreeOrientedFamily().CandidateCount() == 525); // 21 normals x 25
    CHECK(PcaFamily().CandidateCount() == 75);
    const std::size_t counts[3] = { IcosphereNormals(0).size(), IcosphereNormals(1).size(),
                                    IcosphereNormals(2).size() };
    // Measured: from level 1 on the world axes are already icosphere vertices,
    // so the plan's "21 + 3 axes = 24" is 21 (and 81 at level 2).
    CHECK(counts[0] == 9 && counts[1] == 21 && counts[2] == 81);
    for (std::uint32_t level = 0; level <= 2; ++level) {
        const auto ns = IcosphereNormals(level);
        int antipodal = 0;
        int axes = 0;
        for (std::size_t i = 0; i < ns.size(); ++i) {
            CHECK(std::fabs(Dot(ns[i], ns[i]) - 1.0f) < 1e-5f);
            for (std::size_t j = i + 1; j < ns.size(); ++j) {
                if (Dot(ns[i], ns[j]) < -0.999999f || Dot(ns[i], ns[j]) > 0.999999f) ++antipodal;
            }
            if ((ns[i].x == 1.0f && ns[i].y == 0.0f && ns[i].z == 0.0f) ||
                (ns[i].x == 0.0f && ns[i].y == 1.0f && ns[i].z == 0.0f) ||
                (ns[i].x == 0.0f && ns[i].y == 0.0f && ns[i].z == 1.0f)) {
                ++axes;
            }
        }
        CHECK(antipodal == 0);
        CHECK(axes == 3);
    }
    const auto diag = NormalAngleDiagnostics(Vector3{ 0.6f, 0.8f, 0.0f }, ComputeCameraBasis(cam), nullptr);
    for (const float a : diag) CHECK(a >= 0.0f && a <= 90.0f);
    std::printf("U: bases orthonormal (incl. pole view), counts 75/525/75, icosphere 9/21/81 with "
                "axes and no antipodes\n");
}

/// Emits two planes at the same world offset: AxisAligned(axis 0) and
/// Oriented((1,0,0), d). They must score bit-identically.
class AxisVsOrientedProbe final : public ISplitFamily {
public:
    [[nodiscard]] std::uint16_t Id() const noexcept override { return 90; }
    [[nodiscard]] const char* Name() const noexcept override { return "probe"; }
    [[nodiscard]] std::uint32_t CandidateCount() const noexcept override { return 2; }
    void Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const override {
        const SplitPlane a = SplitPlane::AxisAligned(0, ctx.sceneBounds, 0.37f);
        out[0].plane = a;
        out[0].degenerate = false;
        out[1].plane = SplitPlane::Oriented(Vector3{ 1.0f, 0.0f, 0.0f }, a.d);
        out[1].degenerate = false;
    }
};

std::vector<Triangle> Bunny() {
    render::MeshLoadResult m = render::LoadBunnyMesh();
    CHECK(m.ok);
    return m.ok ? m.mesh.triangles : std::vector<Triangle>{};
}

Camera3D BunnyCamera(const std::vector<Triangle>& tris, int index) {
    camera::OrbitParams op;
    op.count = 8;
    const auto poses = camera::OrbitRig::Generate(OptimalSliceEvaluator::ComputeSceneBounds(tris), op);
    return poses[std::size_t(index)].camera;
}

void TestAxisOrientedParity(const std::vector<Triangle>& tris) {
    SplitFamilyRegistry reg;
    reg.Register(std::make_shared<AxisVsOrientedProbe>());
    const auto r = Evaluate(tris, BunnyCamera(tris, 3), reg);
    CHECK(r.size() == 1 && r[0].costs.size() == 2);
    if (r.size() == 1 && r[0].costs.size() == 2) {
        CHECK(std::memcmp(&r[0].costs[0], &r[0].costs[1], sizeof(float)) == 0);
        std::printf("G(a): axis-aligned vs oriented axis plane at the same offset: %.6f vs %.6f "
                    "(bit-identical)\n", double(r[0].costs[0]), double(r[0].costs[1]));
    }
}

/// Idea 04 V3 (plan_fake_data_idea_04.md): the world-axis members of family 3
/// at offset k (t = 0.02 + 0.04 k = (2k + 1) / 50) against family 0 at offset
/// 2k + 1 (t = (2k + 1) / 50), on several bunny views.
/// MEASURED 2026-10-15: they are NOT the same planes. The sweep families take t
/// over the triangle-CENTROID projection range (ProjectionRange), family 0 over
/// the vertex AABB, so d differs on every pair (worst |dd| 4.1e-4 on view 3) and
/// only some costs coincide. The plan's "exact" premise does not hold; G(a)
/// above is the real invariant (same d -> bit-identical cost). Pinned: d differs
/// on all 75 view-3 pairs, and no pair is degenerate on one side only.
void TestFreeOrientedAxisMembersMatchAxisFamily(const std::vector<Triangle>& tris) {
    SplitFamilyRegistry reg;
    reg.Register(std::make_shared<AxisFamily>());
    reg.Register(std::make_shared<FreeOrientedFamily>());
    const std::vector<Vector3> ns = IcosphereNormals(1);
    int pairs = 0;
    int identical = 0;
    double worstRel = 0.0;
    for (int pose : { 0, 3, 6 }) {
        const auto r = Evaluate(tris, BunnyCamera(tris, pose), reg);
        CHECK(r.size() == 2);
        if (r.size() != 2) return;
        for (std::size_t ni = 0; ni < ns.size(); ++ni) {
            int axis = -1;
            if (ns[ni].x == 1.0f && ns[ni].y == 0.0f && ns[ni].z == 0.0f) axis = 0;
            if (ns[ni].x == 0.0f && ns[ni].y == 1.0f && ns[ni].z == 0.0f) axis = 1;
            if (ns[ni].x == 0.0f && ns[ni].y == 0.0f && ns[ni].z == 1.0f) axis = 2;
            if (axis < 0) continue;
            for (std::size_t k = 0; k < 25; ++k) {
                const float cf = r[1].costs[ni * 25 + k];
                const float ca = r[0].costs[std::size_t(axis) * 51 + 2 * k + 1];
                if (!std::isfinite(cf) && !std::isfinite(ca)) continue;
                ++pairs;
                if (std::memcmp(&cf, &ca, sizeof(float)) == 0) ++identical;
                else worstRel = std::max(worstRel, std::fabs(double(cf) - double(ca)) / std::max(1e-12, double(ca)));
            }
        }
    }
    // Plane-level comparison on one view: same normal; is d the same?
    int dSame = 0, dDiff = 0, degenOne = 0;
    double worstD = 0.0;
    {
        const Camera3D cam = BunnyCamera(tris, 3);
        const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
        FamilyContext ctx{ cam, bounds, tris, nullptr, 0.05f };
        const AxisFamily af;
        const FreeOrientedFamily ff;
        std::vector<FamilyCandidate> ca(af.CandidateCount()), cf(ff.CandidateCount());
        af.Generate(ctx, ca);
        ff.Generate(ctx, cf);
        for (std::size_t ni = 0; ni < ns.size(); ++ni) {
            int axis = -1;
            if (ns[ni].x == 1.0f && ns[ni].y == 0.0f && ns[ni].z == 0.0f) axis = 0;
            if (ns[ni].x == 0.0f && ns[ni].y == 1.0f && ns[ni].z == 0.0f) axis = 1;
            if (ns[ni].x == 0.0f && ns[ni].y == 0.0f && ns[ni].z == 1.0f) axis = 2;
            if (axis < 0) continue;
            for (std::size_t k = 0; k < 25; ++k) {
                const auto& f = cf[ni * 25 + k];
                const auto& a = ca[std::size_t(axis) * 51 + 2 * k + 1];
                if (f.degenerate != a.degenerate) { ++degenOne; continue; }
                if (f.plane.d == a.plane.d) ++dSame;
                else { ++dDiff; worstD = std::max(worstD, std::fabs(double(f.plane.d) - double(a.plane.d))); }
            }
        }
    }
    CHECK(dDiff == 75 && dSame == 0);
    CHECK(degenOne == 0);
    std::printf("V3(04): world-axis members of free_oriented vs axis family at t = (2k+1)/50 over 3 views: "
                "%d/%d bit-identical cost pairs (both-degenerate pairs skipped), worst rel diff %.3e; "
                "planes on view 3: d equal %d, d differs %d (worst |dd| %.3e), degenerate on one side %d\n",
                identical, pairs, worstRel, dSame, dDiff, worstD, degenOne);
}

Vector3 Rot(const float m[9], const Vector3& v) {
    return Vector3{ m[0] * v.x + m[1] * v.y + m[2] * v.z, m[3] * v.x + m[4] * v.y + m[5] * v.z,
                    m[6] * v.x + m[7] * v.y + m[8] * v.z };
}

/// Camera-frame equivariance, MEASURED (not asserted on costs): rotating the
/// mesh and the camera together leaves the root split's left/right triangle
/// counts unchanged (the plane rotates with the mesh), but the shared scorer
/// builds the children with world-axis binned SAH, which is not rotation-
/// equivariant, so full costs can differ. The test pins the count equivariance
/// and reports the cost deviation.
void TestCameraFrameEquivariance(const std::vector<Triangle>& tris) {
    std::mt19937 rng(20261015u);
    std::uniform_real_distribution<float> u(-1.0f, 1.0f);
    const Camera3D cam = BunnyCamera(tris, 5);
    CameraFrameFamily fam;
    FamilyContext ctx0{ cam, OptimalSliceEvaluator::ComputeSceneBounds(tris), tris, nullptr, 0.05f };
    std::vector<FamilyCandidate> c0(fam.CandidateCount());
    fam.Generate(ctx0, c0);
    SplitFamilyRegistry reg;
    reg.Register(std::make_shared<CameraFrameFamily>());
    const auto base = Evaluate(tris, cam, reg);
    double worstRel = 0.0;
    int countMismatch = 0;
    for (int r = 0; r < 5; ++r) {
        // Random rotation from a normalised quaternion.
        float q[4] = { u(rng), u(rng), u(rng), u(rng) };
        const float qn = std::sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
        for (float& x : q) x /= qn;
        const float w = q[0], x = q[1], y = q[2], z = q[3];
        const float m[9] = { 1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
                             2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
                             2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y) };
        std::vector<Triangle> rt = tris;
        for (Triangle& t : rt) { t.v0 = Rot(m, t.v0); t.v1 = Rot(m, t.v1); t.v2 = Rot(m, t.v2); }
        Camera3D rc = cam;
        rc.position = Rot(m, cam.position);
        rc.target = Rot(m, cam.target);
        rc.up = Rot(m, cam.up);
        FamilyContext ctx{ rc, OptimalSliceEvaluator::ComputeSceneBounds(rt), rt, nullptr, 0.05f };
        std::vector<FamilyCandidate> cr(fam.CandidateCount());
        fam.Generate(ctx, cr);
        for (std::size_t i = 0; i < cr.size(); ++i) {
            std::uint32_t l0 = 0, lr = 0;
            for (std::size_t k = 0; k < tris.size(); ++k) {
                const auto& a = tris[k];
                const auto& b = rt[k];
                const Vector3 ca{ (a.v0.x + a.v1.x + a.v2.x) / 3, (a.v0.y + a.v1.y + a.v2.y) / 3, (a.v0.z + a.v1.z + a.v2.z) / 3 };
                const Vector3 cb{ (b.v0.x + b.v1.x + b.v2.x) / 3, (b.v0.y + b.v1.y + b.v2.y) / 3, (b.v0.z + b.v1.z + b.v2.z) / 3 };
                if (c0[i].plane.SignedDistance(ca) >= 0.0f) ++l0;
                if (cr[i].plane.SignedDistance(cb) >= 0.0f) ++lr;
            }
            // float rotation moves a centroid lying within ~1e-6 of a plane
            if (l0 > lr + 2 || lr > l0 + 2) ++countMismatch;
        }
        const auto rot = Evaluate(rt, rc, reg);
        for (std::size_t i = 0; i < base[0].costs.size(); ++i) {
            const double a = base[0].costs[i];
            const double b = rot[0].costs[i];
            if (std::isfinite(a) && std::isfinite(b) && a > 0.0) worstRel = std::max(worstRel, std::fabs(a - b) / a);
        }
    }
    CHECK(countMismatch == 0);
    std::printf("G(b): camera-frame equivariance over 5 random rotations: root-split counts "
                "equal on all %u candidates (+-2 for float rounding at the plane); full-cost "
                "worst relative deviation %.3e (children use world-axis SAH: not expected to be 0)\n",
                fam.CandidateCount(), worstRel);
}

void TestDegenerateAndDeterminism(const std::vector<Triangle>& tris) {
    SplitFamilyRegistry reg;
    reg.Register(std::make_shared<CameraFrameFamily>());
    reg.Register(std::make_shared<FreeOrientedFamily>());
    reg.Register(std::make_shared<PcaFamily>());

    // Planar mesh: the normal across the plane has an empty projection range.
    std::vector<Triangle> planar(40);
    for (std::size_t i = 0; i < planar.size(); ++i) {
        const float f = float(i);
        planar[i].v0 = { f, 0.0f, 0.0f };
        planar[i].v1 = { f + 1.0f, 0.0f, 1.0f };
        planar[i].v2 = { f, 0.0f, 2.0f };
    }
    Camera3D cam{};
    cam.position = { 20.0f, 30.0f, 1.0f };
    cam.target = { 20.0f, 0.0f, 1.0f };
    cam.up = { 0.0f, 0.0f, -1.0f };
    cam.fovy = 60.0f;
    const auto pr = Evaluate(planar, cam, reg);
    bool anyNan = false;
    std::uint32_t degenerate = 0;
    for (const auto& f : pr) {
        degenerate += f.degenerateCount;
        for (const float c : f.costs) anyNan = anyNan || std::isnan(c);
    }
    CHECK(!anyNan);
    CHECK(degenerate > 0);

    const Camera3D bc = BunnyCamera(tris, 2);
    const auto a = Evaluate(tris, bc, reg);
    const auto b = Evaluate(tris, bc, reg);
    bool same = a.size() == b.size();
    for (std::size_t i = 0; same && i < a.size(); ++i) {
        same = a[i].costs.size() == b[i].costs.size() &&
               std::memcmp(a[i].costs.data(), b[i].costs.data(), a[i].costs.size() * sizeof(float)) == 0;
    }
    CHECK(same);
    for (const auto& f : a) {
        CHECK(std::isfinite(f.bestCost));
        std::printf("I: %-13s %3zu candidates, best cost %.6f at %u, %u degenerate\n",
                    f.familyName.c_str(), f.costs.size(), double(f.bestCost), f.bestIndex,
                    f.degenerateCount);
    }
    std::printf("N/D: planar mesh -> %u degenerate candidates, no NaN; two evaluations bit-identical\n",
                degenerate);
}

/// P7 plane_from_params_grid_identity (measured-prediction-evaluator): for every
/// family and every non-degenerate grid candidate, PlaneFromParams(params)
/// reproduces the generated plane bit-for-bit, so a model predicting a grid
/// point is scored on exactly the plane the labels were measured on.
void TestPlaneFromParamsGridIdentity(const std::vector<Triangle>& tris) {
    const PcaFrame pca = ComputePcaFrame(tris);
    std::vector<std::shared_ptr<ISplitFamily>> fams = {
        std::make_shared<AxisFamily>(), std::make_shared<ViewDepthFamily>(),
        std::make_shared<CameraFrameFamily>(), std::make_shared<FreeOrientedFamily>(),
        std::make_shared<PcaFamily>() };
    int checked = 0;
    int mismatches = 0;
    for (int pose : { 1, 6 }) {
        const Camera3D cam = BunnyCamera(tris, pose);
        const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
        FamilyContext ctx{ cam, bounds, tris, &pca, 0.05f };
        for (const auto& f : fams) {
            std::vector<FamilyCandidate> cand(f->CandidateCount());
            f->Generate(ctx, cand);
            for (const auto& c : cand) {
                if (c.degenerate) continue;
                SplitPlane p{};
                const bool ok = f->PlaneFromParams(ctx, std::span<const float, 4>(c.params.data(), 4), p);
                ++checked;
                if (!ok || std::memcmp(&p.normal, &c.plane.normal, sizeof(Vector3)) != 0 ||
                    std::memcmp(&p.d, &c.plane.d, sizeof(float)) != 0) {
                    ++mismatches;
                }
            }
        }
    }
    CHECK(checked > 0);
    CHECK(mismatches == 0);
    std::printf("P7: PlaneFromParams grid identity over 5 families x 2 bunny views: %d candidates, %d "
                "mismatches\n", checked, mismatches);
}

/// Idea 05 (plan_fake_data_idea_05.md V4 + `frame-stability-flag`): the PCA
/// family's planes are a property of the mesh, so two different poses give
/// bit-identical candidates; and the bunny's frame stability equals the value
/// idea 05's audit recomputes in Python from the OBJ (0.1751, printed to 4 places).
void TestPcaMeshFixedAndStability(const std::vector<Triangle>& tris) {
    const PcaFrame pca = ComputePcaFrame(tris);
    CHECK(pca.valid);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const PcaFamily fam;
    std::vector<FamilyCandidate> a(fam.CandidateCount());
    std::vector<FamilyCandidate> b(fam.CandidateCount());
    fam.Generate(FamilyContext{ BunnyCamera(tris, 1), bounds, tris, &pca, 0.05f }, a);
    fam.Generate(FamilyContext{ BunnyCamera(tris, 6), bounds, tris, &pca, 0.05f }, b);
    int differ = 0;
    for (std::size_t i = 0; i < a.size(); ++i) {
        if (a[i].degenerate != b[i].degenerate ||
            std::memcmp(&a[i].plane.normal, &b[i].plane.normal, sizeof(Vector3)) != 0 ||
            std::memcmp(&a[i].plane.d, &b[i].plane.d, sizeof(float)) != 0) {
            ++differ;
        }
    }
    CHECK(differ == 0);
    const float stability = PcaFrameStability(pca);
    CHECK(std::fabs(stability - 0.1751f) < 5e-4f);
    std::printf("PCA: %zu candidates identical across two poses (%d differ); bunny frame stability %.6f "
                "(eigenvalues %.6g %.6g %.6g)\n", a.size(), differ, double(stability),
                double(pca.eigenvalues[0]), double(pca.eigenvalues[1]), double(pca.eigenvalues[2]));
}

/// Idea 03 (plan_fake_data_idea_03.md V4): camera-frame planes follow the pose,
/// so the SAME params under two different poses give a different plane (the
/// evaluator really rebuilds the camera basis from each view's pose).
void TestCameraFramePoseDependent(const std::vector<Triangle>& tris) {
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const CameraFrameFamily fam;
    const FamilyContext c1{ BunnyCamera(tris, 1), bounds, tris, nullptr, 0.05f };
    const FamilyContext c6{ BunnyCamera(tris, 6), bounds, tris, nullptr, 0.05f };
    int same = 0;
    int compared = 0;
    for (float axis : { 0.0f, 1.0f, 2.0f }) {
        for (float t : { 0.02f, 0.5f, 0.98f }) {
            const float params[4] = { axis, t, 0.0f, 0.0f };
            SplitPlane p1{}, p6{};
            if (!fam.PlaneFromParams(c1, std::span<const float, 4>(params, 4), p1) ||
                !fam.PlaneFromParams(c6, std::span<const float, 4>(params, 4), p6)) {
                continue;
            }
            ++compared;
            if (std::memcmp(&p1.normal, &p6.normal, sizeof(Vector3)) == 0 && p1.d == p6.d) ++same;
        }
    }
    CHECK(compared == 9);
    CHECK(same == 0);
    std::printf("camera_frame: same params under poses 1 and 6 -> %d/%d planes differ\n", compared - same,
                compared);
}

// Pre-consolidation icosphere generators, verbatim in arithmetic (the reference
// for the bit-identity check). Hemisphere: former SplitFamily.cpp IcosphereNormals.
std::vector<Vector3> LegacyHemisphereNormals(std::uint32_t level) {
    const double phi = (1.0 + std::sqrt(5.0)) / 2.0;
    std::vector<std::array<double, 3>> v = {
        { -1, phi, 0 }, { 1, phi, 0 }, { -1, -phi, 0 }, { 1, -phi, 0 },
        { 0, -1, phi }, { 0, 1, phi }, { 0, -1, -phi }, { 0, 1, -phi },
        { phi, 0, -1 }, { phi, 0, 1 }, { -phi, 0, -1 }, { -phi, 0, 1 },
    };
    std::vector<std::array<int, 3>> f = {
        { 0, 11, 5 }, { 0, 5, 1 }, { 0, 1, 7 }, { 0, 7, 10 }, { 0, 10, 11 },
        { 1, 5, 9 }, { 5, 11, 4 }, { 11, 10, 2 }, { 10, 7, 6 }, { 7, 1, 8 },
        { 3, 9, 4 }, { 3, 4, 2 }, { 3, 2, 6 }, { 3, 6, 8 }, { 3, 8, 9 },
        { 4, 9, 5 }, { 2, 4, 11 }, { 6, 2, 10 }, { 8, 6, 7 }, { 9, 8, 1 },
    };
    auto norm = [](std::array<double, 3> p) {
        const double l = std::sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2]);
        return std::array<double, 3>{ p[0] / l, p[1] / l, p[2] / l };
    };
    for (auto& p : v) p = norm(p);
    for (std::uint32_t s = 0; s < level; ++s) {
        std::vector<std::array<int, 3>> nf;
        std::vector<std::pair<std::pair<int, int>, int>> mids;
        auto mid = [&](int a, int b) {
            const auto key = std::make_pair(std::min(a, b), std::max(a, b));
            for (const auto& m : mids) if (m.first == key) return m.second;
            const auto& pa = v[std::size_t(a)];
            const auto& pb = v[std::size_t(b)];
            v.push_back(norm({ (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2, (pa[2] + pb[2]) / 2 }));
            mids.push_back({ key, int(v.size()) - 1 });
            return int(v.size()) - 1;
        };
        for (const auto& t : f) {
            const int a = mid(t[0], t[1]), b = mid(t[1], t[2]), c = mid(t[2], t[0]);
            nf.push_back({ t[0], a, c });
            nf.push_back({ t[1], b, a });
            nf.push_back({ t[2], c, b });
            nf.push_back({ a, b, c });
        }
        f = std::move(nf);
    }
    std::vector<std::array<double, 3>> out;
    auto canon = [](std::array<double, 3> p) {
        for (int k = 0; k < 3; ++k) {
            if (std::fabs(p[std::size_t(k)]) > 1e-9) {
                if (p[std::size_t(k)] < 0) { p[0] = -p[0]; p[1] = -p[1]; p[2] = -p[2]; }
                break;
            }
        }
        return p;
    };
    auto addUnique = [&](std::array<double, 3> p) {
        p = canon(p);
        for (const auto& q : out) {
            if (std::fabs(q[0] - p[0]) < 1e-9 && std::fabs(q[1] - p[1]) < 1e-9 && std::fabs(q[2] - p[2]) < 1e-9) return;
        }
        out.push_back(p);
    };
    for (const auto& p : v) addUnique(p);
    addUnique({ 1, 0, 0 });
    addUnique({ 0, 1, 0 });
    addUnique({ 0, 0, 1 });
    std::sort(out.begin(), out.end());
    std::vector<Vector3> result;
    result.reserve(out.size());
    for (const auto& p : out) result.push_back(Vector3{ float(p[0]), float(p[1]), float(p[2]) });
    return result;
}

// Full sphere: former DirectionalVisibilityEnvelope.cpp IcosphereDirections
// (the 162 U2b bins were the same algorithm at level 2).
std::vector<Vector3> LegacyFullSphereDirections(std::uint32_t level) {
    const double t = (1.0 + std::sqrt(5.0)) / 2.0;
    std::vector<std::array<double, 3>> v = {
        { -1, t, 0 }, { 1, t, 0 }, { -1, -t, 0 }, { 1, -t, 0 },
        { 0, -1, t }, { 0, 1, t }, { 0, -1, -t }, { 0, 1, -t },
        { t, 0, -1 }, { t, 0, 1 }, { -t, 0, -1 }, { -t, 0, 1 },
    };
    for (auto& p : v) {
        const double l = std::sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2]);
        for (double& c : p) c /= l;
    }
    std::vector<std::array<std::uint32_t, 3>> f = {
        { 0, 11, 5 }, { 0, 5, 1 }, { 0, 1, 7 }, { 0, 7, 10 }, { 0, 10, 11 },
        { 1, 5, 9 }, { 5, 11, 4 }, { 11, 10, 2 }, { 10, 7, 6 }, { 7, 1, 8 },
        { 3, 9, 4 }, { 3, 4, 2 }, { 3, 2, 6 }, { 3, 6, 8 }, { 3, 8, 9 },
        { 4, 9, 5 }, { 2, 4, 11 }, { 6, 2, 10 }, { 8, 6, 7 }, { 9, 8, 1 },
    };
    for (std::uint32_t l = 0; l < level; ++l) {
        std::map<std::pair<std::uint32_t, std::uint32_t>, std::uint32_t> mid;
        const auto midpoint = [&](std::uint32_t a, std::uint32_t b) {
            const auto key = std::minmax(a, b);
            const auto it = mid.find(key);
            if (it != mid.end()) return it->second;
            std::array<double, 3> m{ v[a][0] + v[b][0], v[a][1] + v[b][1], v[a][2] + v[b][2] };
            const double len = std::sqrt(m[0] * m[0] + m[1] * m[1] + m[2] * m[2]);
            for (double& c : m) c /= len;
            v.push_back(m);
            const auto idx = static_cast<std::uint32_t>(v.size() - 1);
            mid.emplace(key, idx);
            return idx;
        };
        std::vector<std::array<std::uint32_t, 3>> next;
        next.reserve(f.size() * 4);
        for (const auto& tri : f) {
            const std::uint32_t a = midpoint(tri[0], tri[1]);
            const std::uint32_t b = midpoint(tri[1], tri[2]);
            const std::uint32_t c = midpoint(tri[2], tri[0]);
            next.push_back({ tri[0], a, c });
            next.push_back({ tri[1], b, a });
            next.push_back({ tri[2], c, b });
            next.push_back({ a, b, c });
        }
        f = std::move(next);
    }
    std::vector<Vector3> out;
    out.reserve(v.size());
    for (const auto& p : v) {
        out.push_back({ static_cast<float>(p[0]), static_cast<float>(p[1]), static_cast<float>(p[2]) });
    }
    return out;
}

bool SameBits(const std::vector<Vector3>& a, const std::vector<Vector3>& b) {
    return a.size() == b.size() &&
           (a.empty() || std::memcmp(a.data(), b.data(), a.size() * sizeof(Vector3)) == 0);
}

void TestIcosphereBitIdenticalToLegacy() {
    for (std::uint32_t level = 0; level <= 3; ++level) {
        const std::vector<Vector3> hemiOld = LegacyHemisphereNormals(level);
        CHECK(SameBits(hemiOld, IcosphereNormals(level)));
        CHECK(SameBits(hemiOld, nosp::math::IcosphereHemisphere(level)));
        const std::vector<Vector3> fullOld = LegacyFullSphereDirections(level);
        CHECK(SameBits(fullOld, nosp::math::IcosphereFullSphere(level)));
        CHECK(fullOld.size() == 10 * (std::size_t(1) << (2 * level)) + 2);
    }
    CHECK(nosp::math::IcosphereFullSphere(2).size() == 162);
}

} // namespace

int main() {
    TestBasisAndCounts();
    TestIcosphereBitIdenticalToLegacy();
    const std::vector<Triangle> bunny = Bunny();
    if (!bunny.empty()) {
        TestAxisOrientedParity(bunny);
        TestFreeOrientedAxisMembersMatchAxisFamily(bunny);
        TestCameraFrameEquivariance(bunny);
        TestDegenerateAndDeterminism(bunny);
        TestPlaneFromParamsGridIdentity(bunny);
        TestPcaMeshFixedAndStability(bunny);
        TestCameraFramePoseDependent(bunny);
    }
    std::printf("split_families_ext: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
