// test_family_angle_report.cpp -- free-oriented-split-family `angle-diagnostics`
// (ComputeFreeOrientedAngleStats / FormatFamilyAngleMarkdown).
//
//  I  a 12-view bunny collection with --families free_oriented,pca: every view
//     with a finite free-oriented best is counted once in each histogram.
//  G  independent recomputation: for every view the angles equal
//     NormalAngleDiagnostics of the best normal found by a FRESH
//     EvaluateFamilies at the regenerated pose (so the stats use the cameras
//     the collector scored with), bit-for-bit; a best normal that is a world
//     axis has a world-axis angle of exactly 0.
//  N  wrong mesh (triangle count) and a sidecar without free_oriented refuse
//     with a message; angles are in [0, 90], never NaN.
//  D  the same dataset gives byte-identical Markdown.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/FamilyAngleReport.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;
namespace fs = std::filesystem;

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

void Remove(const fs::path& ds) {
    std::error_code ec;
    for (const char* suf : { "", ".ckpt", ".provenance.json", ".nospfam" }) fs::remove(ds.string() + suf, ec);
}

bool Collect(const render::MeshLoadResult& mesh, const fs::path& ds, std::vector<std::string> families) {
    Remove(ds);
    DatasetGenConfig cfg;
    cfg.outputPath = ds;
    cfg.viewCount = 12;
    cfg.rayGrid = 16;
    cfg.meshPath = mesh.path;
    if (!ComputeFileSha256Hex(mesh.path, cfg.meshSha256, nullptr)) return false;
    cfg.extraFamilies = std::move(families);
    return BatchDataCollector::Collect(cfg, mesh.mesh.triangles).ok;
}

void TestStats(const render::MeshLoadResult& mesh) {
    const std::vector<Triangle>& tris = mesh.mesh.triangles;
    const fs::path ds = fs::temp_directory_path() / "nosp_angle_report.nospds";
    CHECK(Collect(mesh, ds, { "free_oriented", "pca" }));

    FamilyAngleStats st;
    std::string err;
    CHECK(ComputeFreeOrientedAngleStats(ds, tris, st, err));
    if (!err.empty()) std::fprintf(stderr, "  err: %s\n", err.c_str());
    CHECK(st.views == 12);
    CHECK(st.normals == 21);
    CHECK(st.validViews > 0);
    CHECK(st.pcaValid);
    for (std::size_t k = 0; k < 4; ++k) {
        std::uint32_t total = 0;
        for (std::uint32_t b : st.histogram[k]) total += b;
        CHECK(total == st.validViews);
        CHECK(st.meanDeg[k] >= 0.0 && st.meanDeg[k] <= 90.0);
    }

    // G: recompute every view's angles from a fresh evaluation at the regenerated pose.
    DatasetProvenance prov;
    CHECK(ReadProvenance(ProvenancePathFor(ds), prov, nullptr));
    std::vector<camera::OrbitPose> poses;
    CHECK(RegenerateCollectorPoses(prov, poses, err));
    SplitFamilyRegistry reg;
    reg.Register(std::make_shared<FreeOrientedFamily>());
    const FreeOrientedFamily fam;
    const PcaFrame pca = ComputePcaFrame(tris);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    EvaluatorConfig cfg{};
    cfg.rayGridResolution = prov.rayGrid;
    cfg.aspectRatio = prov.aspectRatio;
    cfg.minTriangleRatio = prov.minTriangleRatio;
    cfg.stepCount = prov.gridSteps;
    cfg.ct = prov.ct;
    cfg.ci = prov.ci;
    FamilyAngleStats again{};
    again.views = st.views;
    int axisBest = 0, axisNonZero = 0;
    std::array<double, 4> sum{};
    for (std::size_t v = 0; v < poses.size(); ++v) {
        std::vector<Ray> rays;
        camera::ViewpointMetricProfiler::GenerateRayGrid(poses[v].camera, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
        std::vector<RayHit> hits(rays.size());
        std::vector<std::uint32_t> idx(tris.size());
        BuildArena arena;
        const auto r = OptimalSliceEvaluator::EvaluateFamilies(tris, poses[v].camera, bounds, rays, hits, idx, arena,
                                                               cfg, reg, 1.0f);
        if (r.size() != 1 || !r[0].valid) continue;
        const Vector3 n = fam.Normals()[r[0].bestIndex / 25];
        const auto a = NormalAngleDiagnostics(n, ComputeCameraBasis(poses[v].camera), &pca);
        ++again.validViews;
        for (std::size_t k = 0; k < 4; ++k) {
            CHECK(!std::isnan(a[k]) && a[k] >= 0.0f && a[k] <= 90.0f);
            ++again.histogram[k][std::min<std::uint32_t>(kAngleBins - 1, std::uint32_t(a[k] / 10.0f))];
            sum[k] += double(a[k]);
        }
        const bool isAxis = (std::fabs(n.x) == 1.0f || std::fabs(n.y) == 1.0f || std::fabs(n.z) == 1.0f);
        if (isAxis) {
            ++axisBest;
            if (a[0] != 0.0f) ++axisNonZero;
        }
    }
    CHECK(again.validViews == st.validViews);
    CHECK(again.histogram == st.histogram);
    for (std::size_t k = 0; k < 4; ++k) CHECK(sum[k] / double(std::max(1u, again.validViews)) == st.meanDeg[k]);
    CHECK(axisNonZero == 0);

    // D
    FamilyAngleStats st2;
    CHECK(ComputeFreeOrientedAngleStats(ds, tris, st2, err));
    CHECK(FormatFamilyAngleMarkdown(st) == FormatFamilyAngleMarkdown(st2));
    const std::string md = FormatFamilyAngleMarkdown(st);
    CHECK(md.find("## Free-oriented best-normal angles") != std::string::npos);
    CHECK(md.find("| 80-90 |") != std::string::npos);

    // N: wrong mesh.
    const std::vector<Triangle> fewer(tris.begin(), tris.end() - 1);
    FamilyAngleStats bad;
    std::string e1;
    CHECK(!ComputeFreeOrientedAngleStats(ds, fewer, bad, e1));
    CHECK(e1.find("triangles") != std::string::npos);
    std::printf("I/G: 12-view bunny collection: %u/%u views with a finite best; histograms == a fresh "
                "EvaluateFamilies at the regenerated poses (bit-for-bit means); %d world-axis bests, all at 0 deg; "
                "mean angles axis %.2f / forward %.2f / right-up %.2f / PCA %.2f; D byte-identical; N wrong mesh refused\n",
                st.validViews, st.views, axisBest, st.meanDeg[0], st.meanDeg[1], st.meanDeg[2], st.meanDeg[3]);
    Remove(ds);

    // N: a sidecar without free_oriented.
    const fs::path ds2 = fs::temp_directory_path() / "nosp_angle_report_pca.nospds";
    CHECK(Collect(mesh, ds2, { "pca" }));
    std::string e2;
    CHECK(!ComputeFreeOrientedAngleStats(ds2, tris, bad, e2));
    CHECK(e2.find("no free_oriented") != std::string::npos);
    std::string e3;
    CHECK(!ComputeFreeOrientedAngleStats(fs::temp_directory_path() / "nosp_no_such.nospds", tris, bad, e3));
    CHECK(!e3.empty());
    std::printf("N: sidecar without free_oriented refused (%s); missing dataset refused\n", e2.c_str());
    Remove(ds2);
}

} // namespace

int main() {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    CHECK(mesh.ok);
    if (!mesh.ok) return 1;
    TestStats(mesh);
    std::printf("family_angle_report: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
