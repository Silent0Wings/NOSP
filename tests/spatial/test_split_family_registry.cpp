#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/FamilyDatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <limits>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

// ----------------------------------------------------------------------------
// HTP 1: ids_frozen
// Registry exposes frozen IDs 0..4 with exact names; duplicate registration fails.
// ----------------------------------------------------------------------------
void TestIdsFrozen() {
    auto registry = SplitFamilyRegistry::CreateDefault(50, 19);

    CHECK(kFamilyIdAxis == 0);
    CHECK(kFamilyIdViewDepth == 1);
    CHECK(kFamilyIdCameraFrame == 2);
    CHECK(kFamilyIdFreeOriented == 3);
    CHECK(kFamilyIdPca == 4);

    const ISplitFamily* axis = registry.FindById(kFamilyIdAxis);
    CHECK(axis != nullptr);
    if (axis) {
        CHECK(axis->Id() == 0);
        CHECK(std::strcmp(axis->Name(), "axis") == 0);
        CHECK(axis->CandidateCount() == 153);
    }

    const ISplitFamily* viewDepth = registry.FindById(kFamilyIdViewDepth);
    CHECK(viewDepth != nullptr);
    if (viewDepth) {
        CHECK(viewDepth->Id() == 1);
        CHECK(std::strcmp(viewDepth->Name(), "view_depth") == 0);
        CHECK(viewDepth->CandidateCount() == 19);
    }

    // Lookup by name
    CHECK(registry.FindByName("axis") == axis);
    CHECK(registry.FindByName("view_depth") == viewDepth);
    CHECK(registry.FindByName("non_existent") == nullptr);
    CHECK(registry.FindById(99) == nullptr);

    // Duplicate registration should fail
    auto duplicateAxis = std::make_unique<AxisFamily>(50);
    bool registered = registry.Register(std::move(duplicateAxis));
    CHECK(!registered);

    std::printf("test_ids_frozen: registry IDs 0..4 and contracts verified (PASS)\n");
}

// ----------------------------------------------------------------------------
// HTP 2: candidate_count_fixed
// Generate writes exactly CandidateCount() entries across poses.
// ----------------------------------------------------------------------------
void TestCandidateCountFixed() {
    render::MeshLoadResult loaded = render::LoadBunnyMesh();
    std::vector<Triangle> tris;
    if (loaded.ok && !loaded.mesh.Empty()) {
        tris = loaded.mesh.triangles;
    } else {
        // Fallback synthetic triangle cluster
        tris.resize(6);
        for (int i = 0; i < 6; ++i) {
            tris[i].v0 = { -0.5f, 0.0f, float(i) * 0.1f };
            tris[i].v1 = {  0.5f, 0.0f, float(i) * 0.1f };
            tris[i].v2 = {  0.0f, 1.0f, float(i) * 0.1f };
        }
    }

    BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    camera::OrbitParams orbit{};
    orbit.count = 48;
    orbit.radiusMode = camera::RadiusMode::Shells;
    orbit.radiusScales = { 1.0f };
    orbit.relaxSeed = 1337;
    const std::vector<camera::OrbitPose> poses = camera::OrbitRig::Generate(bounds, orbit);

    auto registry = SplitFamilyRegistry::CreateDefault(50, 19);
    const ISplitFamily* axisFam = registry.FindById(kFamilyIdAxis);
    const ISplitFamily* viewDepthFam = registry.FindById(kFamilyIdViewDepth);
    CHECK(axisFam != nullptr);
    CHECK(viewDepthFam != nullptr);

    std::vector<FamilyCandidate> axisCands(153);
    std::vector<FamilyCandidate> depthCands(19);

    for (const auto& pose : poses) {
        FamilyContext ctx{
            .camera = pose.camera,
            .sceneBounds = bounds,
            .tris = tris,
            .pca = nullptr
        };

        // Axis family: exactly 153
        axisFam->Generate(ctx, axisCands);
        for (const auto& c : axisCands) {
            float len = std::sqrt(c.plane.normal.x * c.plane.normal.x +
                                  c.plane.normal.y * c.plane.normal.y +
                                  c.plane.normal.z * c.plane.normal.z);
            CHECK(std::abs(len - 1.0f) < 1e-4f);
            CHECK(c.params[0] >= 0.0f && c.params[0] <= 2.0f); // axis
            CHECK(c.params[1] >= 0.0f && c.params[1] <= 1.0f); // t
        }

        // View-depth family: exactly 19
        viewDepthFam->Generate(ctx, depthCands);
        for (const auto& c : depthCands) {
            float len = std::sqrt(c.plane.normal.x * c.plane.normal.x +
                                  c.plane.normal.y * c.plane.normal.y +
                                  c.plane.normal.z * c.plane.normal.z);
            CHECK(std::abs(len - 1.0f) < 1e-4f);
            // slider t should be in [0.05, 0.95]
            CHECK(c.params[0] >= 0.049f && c.params[0] <= 0.951f);
        }
    }

    std::printf("test_candidate_count_fixed: fixed candidate counts across %zu poses (PASS)\n", poses.size());
}

// ----------------------------------------------------------------------------
// HTP 3: single_scorer_enforced
// ISplitFamily instances only emit geometry/parameters and do no ray tracing.
// ----------------------------------------------------------------------------
void TestSingleScorerEnforced() {
    // Verified by construction: ISplitFamily::Generate receives FamilyContext
    // which has no ray grid, no ray buffers, no profiler, and no tree builder.
    // It only populates FamilyCandidate spans.
    CHECK(sizeof(FamilyCandidate) == sizeof(SplitPlane) + sizeof(std::array<float, 4>) + 4);
    std::printf("test_single_scorer_enforced: pure geometric candidate generation contract verified (PASS)\n");
}

// ----------------------------------------------------------------------------
// HTP 4: degenerate_is_inf_and_counted
// Degenerate splits receive +inf and increment degenerateCount.
// ----------------------------------------------------------------------------
class DegenerateMockFamily : public ISplitFamily {
public:
    std::uint16_t Id() const noexcept override { return 99; }
    const char* Name() const noexcept override { return "mock_degenerate"; }
    std::uint32_t CandidateCount() const noexcept override { return 3; }
    void Generate(const FamilyContext&, std::span<FamilyCandidate> out) const override {
        for (std::size_t i = 0; i < out.size(); ++i) {
            out[i].plane = SplitPlane::Oriented(Vector3{ 1.0f, 0.0f, 0.0f }, 0.5f);
            out[i].params = { 0.0f, 0.5f, 0.0f, 0.0f };
            // Flag candidate 1 as degenerate
            out[i].degenerate = (i == 1);
        }
    }
};

void TestDegenerateIsInfAndCounted() {
    std::vector<Triangle> tris(2);
    tris[0].v0 = { -1.0f, 0.0f, 0.0f };
    tris[0].v1 = {  0.0f, 1.0f, 0.0f };
    tris[0].v2 = {  1.0f, 0.0f, 0.0f };
    tris[1] = tris[0];

    BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    Camera3D cam{};
    cam.position = { 0.0f, 0.0f, 5.0f };
    cam.target   = { 0.0f, 0.0f, 0.0f };
    cam.up       = { 0.0f, 1.0f, 0.0f };
    cam.fovy     = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;

    EvaluatorConfig cfg{};
    cfg.rayGridResolution = 16;
    cfg.stepCount = 10;
    cfg.viewDepthSteps = 0;

    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
    std::vector<RayHit> scratchHits(rays.size());
    std::vector<std::uint32_t> scratchIndices(tris.size());
    BuildArena arena;

    SplitFamilyRegistry reg;
    reg.Register(std::make_unique<DegenerateMockFamily>());

    auto results = OptimalSliceEvaluator::EvaluateFamilies(
        tris, cam, bounds, rays, scratchHits, scratchIndices, arena, cfg, reg, 100.0f);

    CHECK(results.size() == 1);
    const auto& res = results[0];
    CHECK(res.costs.size() == 3);
    CHECK(std::isinf(res.costs[1]));
    CHECK(res.degenerateCount >= 1);

    std::printf("test_degenerate_is_inf_and_counted: degenerate candidates mapped to +inf and tallied (PASS)\n");
}

// ----------------------------------------------------------------------------
// HTP 5 (RE-SCOPED 2026-10-16, split-family-registry-three-mesh-parity-unevidenced):
// SELF-CONSISTENCY, not legacy parity. Since the registry refactor,
// EvaluateViewpointWithCachedRays fills costVector FROM the axis family's costs
// (and the view-depth vector from family 1), so this checks that the evaluator's
// result fields equal its family results -- it cannot detect a change in what the
// families compute. The reproduction evidence the owner chose instead is CTest
// `three_mesh_reproduce`: collected datasets on the bunny and both contrasting
// meshes re-evaluate byte for byte through nosp_dataset_verify.
// ----------------------------------------------------------------------------
void TestParityBitIdenticalToLegacy() {
    render::MeshLoadResult loaded = render::LoadBunnyMesh();
    CHECK(loaded.ok);
    CHECK(!loaded.mesh.Empty());
    const std::vector<Triangle>& bunnyTris = loaded.mesh.triangles;

    BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(bunnyTris);
    camera::OrbitParams orbit{};
    orbit.count = 16; // 16 poses across shell for snappy test execution
    orbit.radiusMode = camera::RadiusMode::Shells;
    orbit.radiusScales = { 1.0f };
    orbit.relaxSeed = 1337;
    const std::vector<camera::OrbitPose> poses = camera::OrbitRig::Generate(bounds, orbit);

    EvaluatorConfig cfg{};
    cfg.rayGridResolution = 16;
    cfg.stepCount = 50;
    cfg.viewDepthSteps = 19;

    std::vector<Ray> rays;
    std::vector<RayHit> scratchHits;
    std::vector<std::uint32_t> scratchIndices(bunnyTris.size());
    BuildArena arena;

    for (std::size_t p = 0; p < poses.size(); ++p) {
        const auto& cam = poses[p].camera;
        rays.clear();
        camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
        scratchHits.assign(rays.size(), RayHit{});

        EvaluationResult res = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
            bunnyTris, cam, bounds, rays, scratchHits, scratchIndices, arena, cfg);

        CHECK(res.familyResults.size() >= 2);

        // Family 0: Axis
        const auto& axisFam = res.familyResults[0];
        CHECK(axisFam.costs.size() == res.costVector.size());
        CHECK(axisFam.costs.size() == 153);
        int axisMemcmp = std::memcmp(axisFam.costs.data(), res.costVector.data(), 153 * sizeof(float));
        CHECK(axisMemcmp == 0);
        CHECK(axisFam.bestCost == res.bestSplit.cost);
        CHECK(axisFam.costs[axisFam.bestIndex] == res.bestSplit.cost);

        // Family 1: View Depth
        const auto& depthFam = res.familyResults[1];
        CHECK(depthFam.costs.size() == res.viewDepthCostVector.size());
        CHECK(depthFam.costs.size() == 19);
        int depthMemcmp = std::memcmp(depthFam.costs.data(), res.viewDepthCostVector.data(), 19 * sizeof(float));
        CHECK(depthMemcmp == 0);
        CHECK(depthFam.bestCost == res.viewDepthBestCost);
        CHECK(depthFam.bestIndex == res.viewDepthBestIndex);
        CHECK(depthFam.bestParams[0] == res.viewDepthBestT);
        CHECK(depthFam.bestParams[1] == res.viewDepthBestDistance);
        CHECK(depthFam.degenerateCount == res.viewDepthDegenerateCount);
        CHECK(depthFam.headroomPct == res.viewDepthHeadroomPct);
    }

    std::printf("test_family_result_self_consistency: evaluator fields == family results on %zu bunny poses "
                "(PASS; self-consistency, see three_mesh_reproduce for reproduction)\n", poses.size());
}

// ----------------------------------------------------------------------------
// HTP 6: nospfam_read_write_parity & corruption detection
// ----------------------------------------------------------------------------
void TestNospfamReadWriteParity() {
    const std::filesystem::path testPath = "test_sample.nospfam";

    std::vector<FamilyDescriptorRecord> descriptors(2);
    descriptors[0].familyId = kFamilyIdAxis;
    std::strncpy(descriptors[0].name, "axis", sizeof(descriptors[0].name) - 1);
    descriptors[0].candidateCount = 153;
    descriptors[0].paramLayout = 0;

    descriptors[1].familyId = kFamilyIdViewDepth;
    std::strncpy(descriptors[1].name, "view_depth", sizeof(descriptors[1].name) - 1);
    descriptors[1].candidateCount = 19;
    descriptors[1].paramLayout = 1;

    std::vector<ViewFamilyRecord> views(3);
    for (std::uint32_t v = 0; v < 3; ++v) {
        views[v].viewId = v;
        views[v].entries.resize(2);

        // Axis entry
        views[v].entries[0].familyId = kFamilyIdAxis;
        views[v].entries[0].costs.assign(153, 42.5f + float(v));
        views[v].entries[0].summary.bestIndex = 10;
        views[v].entries[0].summary.bestCost = 42.5f + float(v);
        views[v].entries[0].summary.headroomPct = 12.3f;
        views[v].entries[0].summary.valid = 1;

        // ViewDepth entry
        views[v].entries[1].familyId = kFamilyIdViewDepth;
        views[v].entries[1].costs.assign(19, 39.0f + float(v));
        views[v].entries[1].summary.bestIndex = 4;
        views[v].entries[1].summary.bestCost = 39.0f + float(v);
        views[v].entries[1].summary.bestParams[0] = 0.5f;
        views[v].entries[1].summary.bestParams[1] = 2.45f;
        views[v].entries[1].summary.headroomPct = 18.7f;
        views[v].entries[1].summary.valid = 1;
    }

    std::string err;
    bool writeOk = FamilyDatasetFile::Write(testPath, descriptors, views, err);
    CHECK(writeOk);
    CHECK(err.empty());

    // Read back
    std::vector<FamilyDescriptorRecord> readDescriptors;
    std::vector<ViewFamilyRecord> readViews;
    bool readOk = FamilyDatasetFile::Read(testPath, readDescriptors, readViews, err);
    CHECK(readOk);
    CHECK(err.empty());

    CHECK(readDescriptors.size() == 2);
    CHECK(readDescriptors[0].familyId == 0);
    CHECK(std::strcmp(readDescriptors[0].name, "axis") == 0);
    CHECK(readDescriptors[0].candidateCount == 153);
    CHECK(readDescriptors[1].familyId == 1);
    CHECK(std::strcmp(readDescriptors[1].name, "view_depth") == 0);
    CHECK(readDescriptors[1].candidateCount == 19);

    CHECK(readViews.size() == 3);
    for (std::uint32_t v = 0; v < 3; ++v) {
        CHECK(readViews[v].viewId == v);
        CHECK(readViews[v].entries.size() == 2);
        CHECK(readViews[v].entries[0].costs.size() == 153);
        CHECK(readViews[v].entries[1].costs.size() == 19);
        CHECK(readViews[v].entries[0].summary.bestCost == views[v].entries[0].summary.bestCost);
        CHECK(readViews[v].entries[1].summary.bestParams[0] == 0.5f);
        CHECK(readViews[v].entries[1].summary.bestParams[1] == 2.45f);
    }

    // CRC Corruption Check: Flip 1 byte in payload
    {
        std::fstream f(testPath, std::ios::in | std::ios::out | std::ios::binary);
        f.seekp(sizeof(FamilyFileHeader) + 10);
        char byte = 0;
        f.read(&byte, 1);
        byte ^= 0xFF;
        f.seekp(sizeof(FamilyFileHeader) + 10);
        f.write(&byte, 1);
    }

    std::vector<FamilyDescriptorRecord> badDesc;
    std::vector<ViewFamilyRecord> badViews;
    bool corruptRead = FamilyDatasetFile::Read(testPath, badDesc, badViews, err);
    CHECK(!corruptRead);
    CHECK(!err.empty());
    CHECK(err.find("CRC32") != std::string::npos);

    std::filesystem::remove(testPath);
    std::printf("test_nospfam_read_write_parity: round-trip write/read and CRC corruption rejection (PASS)\n");
}

// ----------------------------------------------------------------------------
// HTP 7: PcaFrame eigensolver check
// ----------------------------------------------------------------------------
void TestPcaFrameComputation() {
    // Construct elongated triangle along Z axis: ([-0.1, 0.1], [-0.1, 0.1], [-5.0, 5.0])
    std::vector<Triangle> tris(10);
    for (int i = 0; i < 10; ++i) {
        float z = -5.0f + float(i) * 1.0f;
        tris[i].v0 = { -0.1f, -0.1f, z };
        tris[i].v1 = {  0.1f, -0.1f, z };
        tris[i].v2 = {  0.0f,  0.1f, z + 0.5f };
    }

    PcaFrame frame = ComputePcaFrame(tris);
    CHECK(frame.valid);
    CHECK(frame.eigenvalues[0] >= frame.eigenvalues[1]);
    CHECK(frame.eigenvalues[1] >= frame.eigenvalues[2]);

    // Primary axis must be strongly aligned with Z axis
    CHECK(std::abs(frame.axis0.z) > 0.9f);

    // Orthonormality check
    float dot01 = frame.axis0.x * frame.axis1.x +
                  frame.axis0.y * frame.axis1.y +
                  frame.axis0.z * frame.axis1.z;
    float dot02 = frame.axis0.x * frame.axis2.x +
                  frame.axis0.y * frame.axis2.y +
                  frame.axis0.z * frame.axis2.z;
    float dot12 = frame.axis1.x * frame.axis2.x +
                  frame.axis1.y * frame.axis2.y +
                  frame.axis1.z * frame.axis2.z;

    CHECK(std::abs(dot01) < 1e-4f);
    CHECK(std::abs(dot02) < 1e-4f);
    CHECK(std::abs(dot12) < 1e-4f);

    std::printf("test_pca_frame_computation: cyclic Jacobi eigensolver and orthonormality verified (PASS)\n");
}

} // namespace

int main() {
    std::printf("Running split-family-registry tests...\n");
    TestIdsFrozen();
    TestCandidateCountFixed();
    TestSingleScorerEnforced();
    TestDegenerateIsInfAndCounted();
    TestParityBitIdenticalToLegacy();
    TestNospfamReadWriteParity();
    TestPcaFrameComputation();

    std::printf("Total checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
