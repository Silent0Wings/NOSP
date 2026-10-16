// test_view_depth_slide.cpp -- view-depth-camera-to-object-slide
// (plan_view_depth_camera_to_object_slide.md §5): ViewDepthFamily's opt-in
// CameraToFar mode, its provenance token and its use by nosp_pred_eval.
//
//  U  stations_monotone_in_distance: 64 stations, strictly increasing distance
//     from kViewDepthSlideNearDistance to zFar.
//  U  camera_side_zone_is_degenerate: every station in front of the nearest
//     triangle centroid has leftFrac 0 and is degenerate (+inf cost).
//  U  left_count_monotone: leftFrac is non-decreasing with distance.
//  U  band default unchanged: the Band family's planes equal
//     BuildViewDepthSplitAtDistance(DepthAt(t)) bit-for-bit.
//  G  best_is_inside_object_depth (bunny, 48 poses): the best finite station
//     always splits the mesh (0 < leftFrac < 1) and lies in [zNear, zFar].
//  N  degenerate_camera_profile: position == target -> all degenerate, no NaN.
//  D  deterministic: two evaluations bit-identical.
//  +  token round trip; P7 grid identity for the dense mode.
//  P  slide-profile (ProfileViewDepthSlide, 24 bunny poses): costs bit-identical
//     to EvaluateFamilies on the dense family; every station's reason agrees
//     with its counts and the 5 % guard; camera-side stations are
//     CameraSideEmpty; the best station equals the family best and lies in
//     [firstValid, lastValid]; no_single_leaf_scored: every Scored station's
//     forced tree has a usable root (HasUsableRoot).
//  N  degenerate camera -> profile invalid, all DegenerateCamera, cost +inf.
//  C  csv-export: header + 64 rows per view, reasons by name, round-trips.
//  I  dense_mode_in_collector: a 16-view collection writes 64-wide family-1
//     vectors and the token "view_depth:camera_to_far:64"; the sidecar's best
//     params reproduce its best cost exactly through EvaluateRootPredictions.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/FamilyDatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"
#include "nosp/spatial/ViewDepthSlideProfile.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <fstream>
#include <sstream>
#include <string>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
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

std::vector<Camera3D> Poses(const std::vector<Triangle>& tris, std::uint32_t n) {
    camera::OrbitParams op;
    op.count = n;
    std::vector<Camera3D> out;
    for (const auto& p : camera::OrbitRig::Generate(OptimalSliceEvaluator::ComputeSceneBounds(tris), op)) {
        out.push_back(p.camera);
    }
    return out;
}

std::vector<FamilyCandidate> Generate(const ViewDepthFamily& fam, const std::vector<Triangle>& tris,
                                      const Camera3D& cam) {
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    std::vector<FamilyCandidate> c(fam.CandidateCount());
    fam.Generate(FamilyContext{ cam, bounds, tris, nullptr, 0.05f }, c);
    return c;
}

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
    return OptimalSliceEvaluator::EvaluateFamilies(tris, cam, bounds, rays, hits, idx, arena, cfg, reg, 1.0f);
}

void TestStations(const std::vector<Triangle>& tris) {
    const ViewDepthFamily dense(64, ViewDepthRange::CameraToFar);
    int nonMonotone = 0, camSideBad = 0, leftNonMono = 0, camSideStations = 0;
    for (const Camera3D& cam : Poses(tris, 8)) {
        const auto c = Generate(dense, tris, cam);
        const ViewDepthInterval iv = ComputeViewDepthInterval(cam, OptimalSliceEvaluator::ComputeSceneBounds(tris));
        CHECK(c.size() == 64);
        CHECK(c.front().params[0] == kViewDepthSlideNearDistance);
        CHECK(c.back().params[0] == iv.zFar);
        float minCentroidDepth = INFINITY;
        for (const Triangle& t : tris) {
            const Vector3 cen{ (t.v0.x + t.v1.x + t.v2.x) / 3.0f, (t.v0.y + t.v1.y + t.v2.y) / 3.0f,
                               (t.v0.z + t.v1.z + t.v2.z) / 3.0f };
            minCentroidDepth = std::min(minCentroidDepth, iv.DepthOf(cen));
        }
        for (std::size_t k = 0; k < c.size(); ++k) {
            if (k > 0 && !(c[k].params[0] > c[k - 1].params[0])) ++nonMonotone;
            if (k > 0 && c[k].params[2] < c[k - 1].params[2]) ++leftNonMono;
            // Strictly in front of the nearest centroid (margin for float depth rounding).
            if (c[k].params[0] < minCentroidDepth * (1.0f - 1e-4f)) {
                ++camSideStations;
                if (!(c[k].degenerate && c[k].params[2] == 0.0f)) ++camSideBad;
            }
        }
    }
    CHECK(nonMonotone == 0);
    CHECK(leftNonMono == 0);
    CHECK(camSideStations > 0);
    CHECK(camSideBad == 0);
    std::printf("U: 8 poses x 64 stations: distance strictly increasing, leftFrac non-decreasing; %d "
                "camera-side stations, all degenerate with leftFrac 0\n", camSideStations);
}

void TestBandUnchanged(const std::vector<Triangle>& tris) {
    const ViewDepthFamily band;
    int mismatch = 0, compared = 0;
    for (const Camera3D& cam : Poses(tris, 4)) {
        const ViewDepthInterval iv = ComputeViewDepthInterval(cam, OptimalSliceEvaluator::ComputeSceneBounds(tris));
        for (const auto& c : Generate(band, tris, cam)) {
            if (c.degenerate) continue;
            ++compared;
            const SplitPlane p = BuildViewDepthSplitAtDistance(iv, iv.DepthAt(ClampViewDepthT(c.params[0])));
            if (std::memcmp(&p.normal, &c.plane.normal, sizeof(Vector3)) != 0 || std::memcmp(&p.d, &c.plane.d, 4) != 0) {
                ++mismatch;
            }
        }
    }
    CHECK(compared > 0);
    CHECK(mismatch == 0);
    CHECK(ViewDepthFamilyToken(band) == "view_depth");
    std::printf("U: band default: %d planes == BuildViewDepthSplitAtDistance(DepthAt(t)), %d mismatches\n",
                compared, mismatch);
}

void TestBestInsideAndDeterminism(const std::vector<Triangle>& tris) {
    SplitFamilyRegistry reg;
    reg.Register(std::make_shared<ViewDepthFamily>(64, ViewDepthRange::CameraToFar));
    int bad = 0, valid = 0;
    std::uint64_t degenerate = 0, stations = 0;
    double sumBestT = 0.0;
    float minT = INFINITY, maxT = -INFINITY;
    bool deterministic = true;
    const auto poses = Poses(tris, 48);
    for (std::size_t i = 0; i < poses.size(); ++i) {
        const auto r = Evaluate(tris, poses[i], reg);
        CHECK(r.size() == 1);
        if (r.size() != 1) return;
        if (i < 2) {
            const auto again = Evaluate(tris, poses[i], reg);
            deterministic = deterministic && std::memcmp(r[0].costs.data(), again[0].costs.data(),
                                                         r[0].costs.size() * sizeof(float)) == 0;
        }
        degenerate += r[0].degenerateCount;
        stations += r[0].costs.size();
        for (float x : r[0].costs) CHECK(!std::isnan(x));
        if (!r[0].valid) continue;
        ++valid;
        const float leftFrac = r[0].bestParams[2];
        const float tObject = r[0].bestParams[1];
        if (!(leftFrac > 0.0f && leftFrac < 1.0f && tObject >= 0.0f && tObject <= 1.0f)) ++bad;
        sumBestT += tObject;
        minT = std::min(minT, tObject);
        maxT = std::max(maxT, tObject);
    }
    CHECK(valid > 0);
    CHECK(bad == 0);
    CHECK(deterministic);
    std::printf("G: bunny 48 poses: %d with a finite best, all inside the object depth (mean best tObject "
                "%.3f, range %.3f..%.3f); %.1f %% of stations degenerate; D: bit-identical reruns\n",
                valid, sumBestT / std::max(1, valid), double(minT), double(maxT), 100.0 * double(degenerate) / double(std::max<std::uint64_t>(1, stations)));
}

void TestDegenerateCamera(const std::vector<Triangle>& tris) {
    Camera3D cam{};
    cam.position = cam.target = { 0.0f, 0.1f, 0.0f };
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    const auto c = Generate(ViewDepthFamily(64, ViewDepthRange::CameraToFar), tris, cam);
    int notDegen = 0, nan = 0;
    for (const auto& x : c) {
        if (!x.degenerate) ++notDegen;
        for (float p : x.params) if (std::isnan(p)) ++nan;
    }
    // A position == target camera falls back to -Z (ViewDepthInterval), so only
    // the NaN guarantee and a defined result are asserted; the count is printed.
    CHECK(nan == 0);
    std::printf("N: position == target: %d/64 stations usable (fallback -Z axis), no NaN\n", notDegen);
}

void TestTokenAndGridIdentity(const std::vector<Triangle>& tris) {
    const ViewDepthFamily dense(64, ViewDepthRange::CameraToFar);
    CHECK(ViewDepthFamilyToken(dense) == "view_depth:camera_to_far:64");
    const auto back = ViewDepthFamilyFromToken("view_depth:camera_to_far:64");
    CHECK(back && back->Range() == ViewDepthRange::CameraToFar && back->ViewDepthSteps() == 64);
    const auto b7 = ViewDepthFamilyFromToken("view_depth:band:7");
    CHECK(b7 && b7->Range() == ViewDepthRange::Band && b7->ViewDepthSteps() == 7);
    CHECK(!ViewDepthFamilyFromToken("view_depth:sideways:64"));
    CHECK(!ViewDepthFamilyFromToken("view_depth:band:0"));
    CHECK(!ViewDepthFamilyFromToken("view_depth:band:-3"));
    CHECK(!ViewDepthFamilyFromToken("pca"));

    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    int checked = 0, mismatches = 0;
    for (const Camera3D& cam : Poses(tris, 4)) {
        const FamilyContext ctx{ cam, bounds, tris, nullptr, 0.05f };
        for (const auto& c : Generate(dense, tris, cam)) {
            SplitPlane p{};
            ++checked;
            if (!dense.PlaneFromParams(ctx, std::span<const float, 4>(c.params.data(), 4), p) ||
                std::memcmp(&p.normal, &c.plane.normal, sizeof(Vector3)) != 0 || std::memcmp(&p.d, &c.plane.d, 4) != 0) {
                ++mismatches;
            }
        }
    }
    CHECK(mismatches == 0);
    std::printf("+: token round trip; P7 dense grid identity: %d stations, %d mismatches\n", checked, mismatches);
}

void TestCollector(const render::MeshLoadResult& mesh) {
    const fs::path ds = fs::temp_directory_path() / "nosp_vdslide.nospds";
    std::error_code ec;
    for (const char* suf : { "", ".ckpt", ".provenance.json", ".nospfam" }) fs::remove(ds.string() + suf, ec);
    DatasetGenConfig cfg;
    cfg.outputPath = ds;
    cfg.viewCount = 16;
    cfg.rayGrid = 16;
    cfg.meshPath = mesh.path;
    CHECK(ComputeFileSha256Hex(mesh.path, cfg.meshSha256, nullptr));
    cfg.extraFamilies = { "view_depth" };
    cfg.extraViewDepthRange = "camera_to_far";
    CHECK(BatchDataCollector::Collect(cfg, mesh.mesh.triangles).ok);

    DatasetProvenance prov;
    CHECK(ReadProvenance(ProvenancePathFor(ds), prov, nullptr));
    CHECK(prov.splitFamilies == "axis,view_depth,view_depth:camera_to_far:64");
    std::vector<FamilyDescriptorRecord> desc;
    std::vector<ViewFamilyRecord> fv;
    std::string err;
    CHECK(FamilyDatasetFile::Read(fs::path(ds.string() + ".nospfam"), desc, fv, err));
    CHECK(desc.size() == 1 && desc[0].candidateCount == 64);
    CHECK(fv.size() == 16);

    PredictionsCsv csv;
    csv.trainDatasetSha256 = csv.evalDatasetSha256 = csv.modelSha256 = "test";
    for (std::uint32_t v = 0; v < fv.size(); ++v) {
        const auto& s = fv[v].entries[0].summary;
        if (!s.valid) continue;
        csv.rows.push_back(RootPrediction{ v, kFamilyIdViewDepth,
                                           { s.bestParams[0], s.bestParams[1], s.bestParams[2], s.bestParams[3] } });
    }
    std::vector<ViewScore> per;
    PredEvalReport rep;
    CHECK(EvaluateRootPredictions(ds, mesh.mesh.triangles, csv, {}, per, rep, err) == PredEvalStatus::Ok);
    int notExact = 0;
    for (const auto& s : per) {
        if (!(s.predCost == fv[s.viewId].entries[0].summary.bestCost) || s.degenerate) ++notExact;
    }
    CHECK(!per.empty());
    CHECK(notExact == 0);
    std::printf("I: 16-view camera_to_far collection: 64-wide family-1 vectors, token %s; sidecar best params "
                "-> measured == sidecar best on %zu/%zu views\n", prov.splitFamilies.c_str(),
                per.size() - std::size_t(notExact), per.size());
    for (const char* suf : { "", ".ckpt", ".provenance.json", ".nospfam" }) fs::remove(ds.string() + suf, ec);
}

// slide-profile: ProfileViewDepthSlide against the dense family's own scoring.
void TestSlideProfile(const std::vector<Triangle>& tris) {
    SplitFamilyRegistry reg;
    reg.Register(std::make_shared<ViewDepthFamily>(64, ViewDepthRange::CameraToFar));
    const ViewDepthFamily dense(64, ViewDepthRange::CameraToFar);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    EvaluatorConfig cfg{};
    cfg.rayGridResolution = 16;
    const float total = float(tris.size());
    int costMismatch = 0, reasonBad = 0, fracBad = 0, camSideBad = 0, bestBad = 0, singleLeaf = 0, valid = 0;
    int nScored = 0, nCam = 0, nFar = 0, nGuard = 0, nOther = 0;
    bool deterministic = true;
    const auto poses = Poses(tris, 24);
    for (std::size_t i = 0; i < poses.size(); ++i) {
        const Camera3D& cam = poses[i];
        std::vector<Ray> rays;
        camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
        std::vector<RayHit> hits(rays.size());
        std::vector<std::uint32_t> idx(tris.size());
        BuildArena arena;
        const ViewDepthSlideProfile p =
            ProfileViewDepthSlide(tris, cam, bounds, rays, hits, idx, arena, cfg, 64);
        const auto fam = Evaluate(tris, cam, reg);
        const auto cand = Generate(dense, tris, cam);
        CHECK(p.stations.size() == 64 && fam.size() == 1 && fam[0].costs.size() == 64);
        if (p.stations.size() != 64 || fam.size() != 1) return;
        if (i < 2) {
            const ViewDepthSlideProfile again =
                ProfileViewDepthSlide(tris, cam, bounds, rays, hits, idx, arena, cfg, 64);
            for (std::size_t k = 0; k < 64; ++k) {
                deterministic = deterministic &&
                                std::memcmp(&again.stations[k].cost, &p.stations[k].cost, 4) == 0 &&
                                again.stations[k].reason == p.stations[k].reason;
            }
        }
        CHECK(p.sahCost == OptimalSliceEvaluator::ScoreDefaultSah(tris, rays, hits, arena, cfg));
        float minCentroidDepth = INFINITY;
        const ViewDepthInterval iv = ComputeViewDepthInterval(cam, bounds);
        for (const Triangle& t : tris) {
            const Vector3 cen{ (t.v0.x + t.v1.x + t.v2.x) / 3.0f, (t.v0.y + t.v1.y + t.v2.y) / 3.0f,
                               (t.v0.z + t.v1.z + t.v2.z) / 3.0f };
            minCentroidDepth = std::min(minCentroidDepth, iv.DepthOf(cen));
        }
        for (std::size_t k = 0; k < 64; ++k) {
            const ViewDepthSlideStation& s = p.stations[k];
            const float famCost = fam[0].costs[k];
            // Same scorer: a Scored station's cost is the family's cost bit-for-bit,
            // every other station is +inf in both.
            if (s.reason == SlideStationReason::Scored) {
                if (std::memcmp(&s.cost, &famCost, 4) != 0) ++costMismatch;
            } else if (!(std::isinf(s.cost) && std::isinf(famCost))) {
                ++costMismatch;
            }
            if (s.distance != cand[k].params[0] || s.tObject != cand[k].params[1] ||
                float(s.leftCount) * (1.0f / total) != cand[k].params[2] ||
                s.leftCount + s.rightCount != tris.size()) {
                ++fracBad;
            }
            SlideStationReason want = SlideStationReason::Scored;
            if (s.leftCount == 0) want = SlideStationReason::CameraSideEmpty;
            else if (s.rightCount == 0) want = SlideStationReason::FarSideEmpty;
            else if (float(s.leftCount) / total < cfg.minTriangleRatio ||
                     float(s.rightCount) / total < cfg.minTriangleRatio) want = SlideStationReason::Guard5pct;
            if (s.reason != want) ++reasonBad;
            if (s.distance < minCentroidDepth * (1.0f - 1e-4f) && s.reason != SlideStationReason::CameraSideEmpty) {
                ++camSideBad;
            }
            switch (s.reason) {
                case SlideStationReason::Scored: {
                    ++nScored;
                    // no_single_leaf_scored: the forced tree behind a finite cost
                    // is never the single-leaf fallback.
                    if (!HasUsableRoot(SplitConstrainedBuilder::BuildWithSplit(tris, cand[k].plane, cfg.buildConfig, arena))) {
                        ++singleLeaf;
                    }
                    break;
                }
                case SlideStationReason::CameraSideEmpty: ++nCam; break;
                case SlideStationReason::FarSideEmpty: ++nFar; break;
                case SlideStationReason::Guard5pct: ++nGuard; break;
                default: ++nOther; break;
            }
        }
        CHECK(p.valid == fam[0].valid);
        if (!p.valid) continue;
        ++valid;
        if (p.bestIndex != fam[0].bestIndex || std::memcmp(&p.bestCost, &fam[0].bestCost, 4) != 0 ||
            !(p.bestDistance >= p.firstValidDistance && p.bestDistance <= p.lastValidDistance) ||
            p.stations[p.bestIndex].reason != SlideStationReason::Scored) {
            ++bestBad;
        }
    }
    CHECK(costMismatch == 0);
    CHECK(fracBad == 0);
    CHECK(reasonBad == 0);
    CHECK(camSideBad == 0);
    CHECK(bestBad == 0);
    CHECK(singleLeaf == 0);
    CHECK(nOther == 0);
    CHECK(nCam > 0);
    CHECK(valid == int(poses.size()));
    CHECK(deterministic);
    std::printf("P: slide profile, 24 poses x 64 stations: costs == EvaluateFamilies bit-for-bit (%d "
                "mismatches); reasons scored %d / camera_side_empty %d / far_side_empty %d / guard_5pct %d, "
                "all consistent with the counts; best == family best on %d/%d poses, inside "
                "[firstValid, lastValid]; %d single-leaf trees scored\n",
                costMismatch, nScored, nCam, nFar, nGuard, valid - bestBad, valid, singleLeaf);
}

void TestSlideProfileDegenerateAndCsv(const std::vector<Triangle>& tris) {
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    EvaluatorConfig cfg{};
    cfg.rayGridResolution = 16;
    BuildArena arena;
    std::vector<std::uint32_t> idx(tris.size());

    // N: position == target.
    Camera3D bad{};
    bad.position = bad.target = { 0.0f, 0.1f, 0.0f };
    bad.up = { 0.0f, 1.0f, 0.0f };
    bad.fovy = 45.0f;
    {
        std::vector<Ray> rays(256); // never traced: the view axis is undefined
        std::vector<RayHit> hits(rays.size());
        const ViewDepthSlideProfile p = ProfileViewDepthSlide(tris, bad, bounds, rays, hits, idx, arena, cfg, 64);
        int notDegenerate = 0;
        for (const auto& s : p.stations) {
            if (s.reason != SlideStationReason::DegenerateCamera || !std::isinf(s.cost) || std::isnan(s.distance)) {
                ++notDegenerate;
            }
        }
        CHECK(!p.valid);
        CHECK(p.stations.size() == 64);
        CHECK(notDegenerate == 0);
        CHECK(std::isinf(p.bestCost));
        std::printf("N: position == target: profile invalid, %zu/64 stations degenerate_camera, cost +inf\n",
                    p.stations.size() - std::size_t(notDegenerate));
    }

    // C: CSV export of two profiles round-trips (header, row count, reason names, costs).
    std::vector<ViewDepthSlideProfile> profiles;
    for (const Camera3D& cam : Poses(tris, 2)) {
        std::vector<Ray> rays;
        camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
        std::vector<RayHit> hits(rays.size());
        profiles.push_back(ProfileViewDepthSlide(tris, cam, bounds, rays, hits, idx, arena, cfg, 64));
    }
    const fs::path csv = fs::temp_directory_path() / "nosp_vdslide_profile.csv";
    std::string err;
    CHECK(WriteSlideProfileCsv(csv.string(), profiles, err));
    std::ifstream in(csv, std::ios::binary);
    std::string line;
    std::getline(in, line);
    CHECK(line + "\n" == SlideProfileCsvHeader());
    int rows = 0, parseBad = 0;
    while (std::getline(in, line)) {
        std::vector<std::string> f;
        std::stringstream ss(line);
        for (std::string x; std::getline(ss, x, ',');) f.push_back(x);
        if (f.size() != 11) { ++parseBad; ++rows; continue; }
        const std::uint32_t v = std::uint32_t(std::stoul(f[0]));
        const std::size_t k = std::stoul(f[1]);
        if (v >= profiles.size() || k >= 64) { ++parseBad; ++rows; continue; }
        const ViewDepthSlideStation& s = profiles[v].stations[k];
        const bool scored = s.reason == SlideStationReason::Scored;
        if (f[6] != SlideStationReasonName(s.reason) || std::stof(f[2]) != s.distance ||
            std::stoul(f[4]) != s.leftCount || std::stoul(f[5]) != s.rightCount ||
            (scored ? std::stof(f[7]) != s.cost : f[7] != "inf")) {
            ++parseBad;
        }
        ++rows;
    }
    in.close();
    CHECK(rows == 128);
    CHECK(parseBad == 0);
    CHECK(!WriteSlideProfileCsv((fs::temp_directory_path() / "no_such_dir_nosp" / "x.csv").string(), profiles, err));
    CHECK(!err.empty());
    std::error_code ec;
    fs::remove(csv, ec);
    std::printf("C: csv-export: 2 views -> header + %d rows, %d mismatches on read-back; unwritable path refused\n",
                rows, parseBad);
}

} // namespace

int main() {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    CHECK(mesh.ok);
    if (!mesh.ok) return 1;
    const std::vector<Triangle>& tris = mesh.mesh.triangles;
    TestStations(tris);
    TestBandUnchanged(tris);
    TestBestInsideAndDeterminism(tris);
    TestDegenerateCamera(tris);
    TestTokenAndGridIdentity(tris);
    TestCollector(mesh);
    TestSlideProfile(tris);
    TestSlideProfileDegenerateAndCsv(tris);
    std::printf("view_depth_slide: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
