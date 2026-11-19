// nosp_pca_baseline_row: scores the PCA-median split on a dataset's own views, next to
// the audit's spatial-median and random rows (backlog `baseline-rows`; see
// pca_baseline_core.hpp for why this needs a build and a trace).
//
//   nosp_pca_baseline_row --dataset PATH.nospds --out-md PATH.md [--mesh OBJ] [--threads T]
//
// The tree is view-independent, so it is built once and traced per view over the
// collector's regenerated poses and ray grid. Every view's rebuilt SAH cost is held to
// the stored one, so the row is known to be priced like the dataset's other rows.
// Exit codes: 0 = success, 3 = usage error, 2 = mesh or dataset error, 1 = SAH parity
// or I/O failure.

#include "pca_baseline_core.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/PredictionEvaluatorDetail.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <string>
#include <thread>
#include <vector>

using namespace nosp::spatial;

namespace {

constexpr double kSahParityRelTol = 1e-4;

void Row(std::FILE* md, const char* name, const RatioStats& s) {
    std::fprintf(md, "| %s | %zu | %zu | %.5f | %.5f | %.5f | %.5f | %.2f %% | %.2f %% |\n", name, s.n, s.nonFinite,
                 s.mean, s.median, s.p10, s.p90, s.beatsSahPct, s.beatsSahBy1PctPct);
}

} // namespace

int main(int argc, char** argv) {
    std::string dataset;
    std::string outMd;
    std::string meshPath;
    unsigned threads = 0u;
    for (int i = 1; i + 1 < argc; i += 2) {
        const std::string k = argv[i];
        if (k == "--dataset") dataset = argv[i + 1];
        else if (k == "--out-md") outMd = argv[i + 1];
        else if (k == "--mesh") meshPath = argv[i + 1];
        else if (k == "--threads") threads = static_cast<unsigned>(std::atoi(argv[i + 1]));
        else {
            std::fprintf(stderr, "unknown argument %s\n", k.c_str());
            return 3;
        }
    }
    if (dataset.empty() || outMd.empty() || (argc % 2) == 0) {
        std::fprintf(stderr, "usage: nosp_pca_baseline_row --dataset PATH.nospds --out-md PATH.md [--mesh OBJ] [--threads T]\n");
        return 3;
    }
    if (meshPath.empty()) meshPath = nosp::render::ResolveBunnyAssetPath();
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::fprintf(stderr, "[pca_row] mesh has no usable triangles: %s\n", meshPath.c_str());
        return 2;
    }
    const std::span<const Triangle> tris{ mesh.mesh.triangles };

    detail::LabelContext lc;
    std::string err;
    if (detail::LoadLabelContext(dataset, tris, lc, err) != PredEvalStatus::Ok) {
        std::fprintf(stderr, "[pca_row] %s\n", err.c_str());
        return 2;
    }
    std::string sha;
    if (!ComputeFileSha256Hex(meshPath, sha, &err) || sha != lc.prov.meshSha256) {
        std::fprintf(stderr, "[pca_row] mesh sha256 does not match the dataset's provenance\n");
        return 2;
    }

    SplitPlane plane{};
    if (!nosp::bench::PcaMedianPlane(tris, plane)) {
        std::fprintf(stderr, "[pca_row] the mesh has no valid PCA frame\n");
        return 2;
    }
    BuildConfig build = lc.cfg.buildConfig;
    build.minTriangleRatio = lc.cfg.minTriangleRatio;
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    const FlatBVH sahTree = SplitConstrainedBuilder::BuildDefaultSAH(tris, build, arena);
    const FlatBVH pcaTree = SplitConstrainedBuilder::BuildWithSplit(tris, plane, build, arena);

    nosp::camera::ViewpointProfilerConfig prof;
    prof.gridResolution = lc.cfg.rayGridResolution;
    prof.aspectRatio = lc.cfg.aspectRatio;
    prof.ct = lc.cfg.ct;
    prof.ci = lc.cfg.ci;

    std::vector<double> ratios(lc.recs.size(), std::numeric_limits<double>::infinity());
    std::vector<double> sahRelErr(lc.recs.size(), 0.0);
    std::atomic<std::size_t> next{ 0u };
    const auto worker = [&]() {
        std::vector<Ray> rays;
        std::vector<RayHit> hits;
        for (std::size_t i = next.fetch_add(1u); i < lc.recs.size(); i = next.fetch_add(1u)) {
            nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(lc.poses[i].camera, lc.cfg.rayGridResolution,
                                                                   lc.cfg.aspectRatio, rays, 0u);
            hits.assign(rays.size(), RayHit{});
            const double stored = static_cast<double>(lc.recs[i].sahCost);
            const double sah = nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(sahTree, tris, rays, hits, prof).primaryCost;
            const double pca = nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(pcaTree, tris, rays, hits, prof).primaryCost;
            if (stored > 0.0) {
                sahRelErr[i] = std::fabs(sah - stored) / stored;
                ratios[i] = pca / stored;
            }
        }
    };
    const unsigned workers = threads > 0u ? threads : std::max(1u, std::thread::hardware_concurrency());
    std::vector<std::thread> pool;
    for (unsigned t = 0u; t < workers; ++t) pool.emplace_back(worker);
    for (std::thread& t : pool) t.join();

    const double maxRelErr = *std::max_element(sahRelErr.begin(), sahRelErr.end());
    if (maxRelErr > kSahParityRelTol) {
        std::fprintf(stderr, "[pca_row] SAH parity refused: rebuilt SAH differs from the stored one by %.3e\n", maxRelErr);
        return 1;
    }

    const RatioStats pcaStats = nosp::bench::SummarizeRatios(ratios);
    const BoundingBox bounds = lc.prov.sceneBounds;
    const AuditReport audit = AuditHeadroom(lc.recs, AuditConfig{}, &bounds);

    std::FILE* md = std::fopen(outMd.c_str(), "wb");
    if (md == nullptr) {
        std::fprintf(stderr, "[pca_row] cannot write %s\n", outMd.c_str());
        return 1;
    }
    std::fprintf(md, "# Baseline rows with PCA\n\nWritten by `nosp_pca_baseline_row`.\n\n");
    std::fprintf(md, "- Dataset: %s (%zu views, %u triangles)\n", dataset.c_str(), lc.recs.size(), lc.prov.triangleCount);
    std::fprintf(md, "- PCA plane: normal (%.5f, %.5f, %.5f), d %.6f, through the median centroid\n",
                 static_cast<double>(plane.normal.x), static_cast<double>(plane.normal.y),
                 static_cast<double>(plane.normal.z), static_cast<double>(plane.d));
    std::fprintf(md, "- SAH parity, rebuilt against stored, worst relative error: %.3e (limit %.1e)\n\n", maxRelErr, kSahParityRelTol);
    std::fprintf(md, "C / C_SAH per view; 1.00000 = SAH; lower is better.\n\n");
    std::fprintf(md, "| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |\n");
    std::fprintf(md, "|---|---|---|---|---|---|---|---|---|\n");
    Row(md, "PCA median (one plane for all views)", pcaStats);
    if (audit.spatialMedian.valid) Row(md, "spatial median (audit)", audit.spatialMedian.stats);
    Row(md, "random finite cell (audit)", audit.random);
    Row(md, "oracle (audit)", audit.oracle);
    std::fclose(md);

    std::printf("[pca_row] PCA mean %.5f, median %.5f over %zu views; SAH parity %.3e\n", pcaStats.mean, pcaStats.median,
                pcaStats.n, maxRelErr);
    return 0;
}
