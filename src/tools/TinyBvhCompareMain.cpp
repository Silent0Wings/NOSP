// nosp_tinybvh_compare -- tinybvh-backend `sbvh-ray-cost-baseline`: the vendored
// jbikker/tinybvh (binned SAH and SBVH) against the project's binned-SAH builder
// on the canonical bunny, all traced by the SAME TraversalKernel and scored
// with the same composite cost Ct*boxTests + Ci*triTests (Ct 1, Ci 1.2).
//
//   nosp_tinybvh_compare [--mesh OBJ] [--views N] [--rays M] [--out REPORT.md]
//
// Per view: 64^2 (default) rays from ViewpointMetricProfiler::GenerateRayGrid on
// OrbitRig poses (seed 1337). Every tree must agree with the project's SAH tree
// on hit/miss for every ray (a correctness guard, reported). Exit 0 on success,
// 1 if a tree disagrees on any ray or fails to build, 2 on bad arguments.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/FlatBvhValidate.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TinyBVHFlat.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string>
#include <utility>
#include <vector>

using namespace nosp::spatial;

#ifdef NOSP_BUILDER_DIAG
// project-sah-weak-on-hdc: leaf-reason counters of the instrumented builder
// (only in a -DNOSP_BUILDER_DIAG build; see SplitConstrainedBuilder.cpp).
extern "C" const void* NospBuilderDiagReasons();
extern "C" void NospBuilderDiagReset();
struct DiagReasons {
    unsigned long long sizeLeaf[8], depthCap[8], degenerateBox[8], noCandidate[8], unprofitable[8], split[8];
};
#endif

namespace {

struct Totals {
    double box = 0.0, tri = 0.0, composite = 0.0;
    std::uint64_t hitMissDisagreements = 0;
};

void Trace(const FlatBVH& bvh, std::span<const Triangle> tris, std::span<const Ray> rays, const EvaluatorConfig& cfg,
           std::vector<RayHit>& hits, Totals& t) {
    TraversalStats st;
    for (std::size_t i = 0; i < rays.size(); ++i) hits[i] = TraverseRay<true>(bvh, tris, rays[i], &st);
    t.box += double(st.boxTests);
    t.tri += double(st.triTests);
    t.composite += double(cfg.ct) * double(st.boxTests) + double(cfg.ci) * double(st.triTests);
}

/// project-sah-weak-on-hdc diagnostic: the same tree with every internal node's
/// children swapped so the lower-centroid child (on the node's axis hint, recomputed
/// as the axis of largest centre separation) is first -- the rule BuildTinyFlatBVH
/// applies to tinybvh trees. Separates child ordering from split quality.
FlatBVH ReorderLowFirst(const FlatBVH& in) {
    FlatBVH out = in;
    for (BvhNode& n : out.nodes) {
        if (n.count != 0) continue;
        BvhNode& l = out.nodes[n.leftOrFirst];
        BvhNode& r = out.nodes[n.leftOrFirst + 1];
        const float d[3] = { std::fabs((l.box.min.x + l.box.max.x) - (r.box.min.x + r.box.max.x)),
                             std::fabs((l.box.min.y + l.box.max.y) - (r.box.min.y + r.box.max.y)),
                             std::fabs((l.box.min.z + l.box.max.z) - (r.box.min.z + r.box.max.z)) };
        const std::uint8_t axis = (d[0] >= d[1] && d[0] >= d[2]) ? 0 : (d[1] >= d[2] ? 1 : 2);
        const float lc = axis == 0 ? l.box.min.x + l.box.max.x : axis == 1 ? l.box.min.y + l.box.max.y : l.box.min.z + l.box.max.z;
        const float rc = axis == 0 ? r.box.min.x + r.box.max.x : axis == 1 ? r.box.min.y + r.box.max.y : r.box.min.z + r.box.max.z;
        n.axis = axis;
        if (lc > rc) std::swap(l, r); // children are leaves or point at their own subtrees: swapping the slots is safe
    }
    return out;
}

} // namespace

int main(int argc, char** argv) {
    int views = 64, rays = 64;
    std::string out;
    std::string meshArg;
    int leafArg = 0, binsArg = 0;
    float buildCtArg = 0.0f, buildCiArg = 0.0f;
    for (int i = 1; i < argc; ++i) {
        const std::string k = argv[i];
        if (k == "--views" && i + 1 < argc) views = std::atoi(argv[++i]);
        else if (k == "--rays" && i + 1 < argc) rays = std::atoi(argv[++i]);
        else if (k == "--out" && i + 1 < argc) out = argv[++i];
        else if (k == "--mesh" && i + 1 < argc) meshArg = argv[++i];
        else if (k == "--leaf" && i + 1 < argc) leafArg = std::atoi(argv[++i]);
        else if (k == "--bins" && i + 1 < argc) binsArg = std::atoi(argv[++i]);
        else if (k == "--build-ct" && i + 1 < argc) buildCtArg = static_cast<float>(std::atof(argv[++i]));
        else if (k == "--build-ci" && i + 1 < argc) buildCiArg = static_cast<float>(std::atof(argv[++i]));
        else { std::fprintf(stderr, "usage: nosp_tinybvh_compare [--mesh OBJ] [--leaf N] [--bins B] [--views N] [--rays M] [--out REPORT.md]\n"); return 2; }
    }
    const nosp::render::MeshLoadResult mesh =
        meshArg.empty() ? nosp::render::LoadBunnyMesh() : nosp::render::LoadObjMesh(meshArg);
    if (!mesh.ok) { std::fprintf(stderr, "nosp_tinybvh_compare: cannot load the mesh\n"); return 2; }
    const auto& tris = mesh.mesh.triangles;
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    EvaluatorConfig cfg;
    cfg.rayGridResolution = static_cast<std::uint32_t>(rays);
    // project-sah-weak-on-hdc: optional overrides of the project builder's config
    // (defaults leafSize 4, binCount 16) to find what the tinybvh gap comes from.
    if (leafArg > 0) cfg.buildConfig.leafSize = static_cast<std::uint16_t>(leafArg);
    if (binsArg > 0) cfg.buildConfig.binCount = static_cast<std::uint16_t>(binsArg);
    // Build-time SAH constants only; the SCORE always uses cfg.ct / cfg.ci (1.0 / 1.2).
    if (buildCtArg > 0.0f) cfg.buildConfig.traversalCost = buildCtArg;
    if (buildCiArg > 0.0f) cfg.buildConfig.intersectionCost = buildCiArg;

    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
#ifdef NOSP_BUILDER_DIAG
    NospBuilderDiagReset();
#endif
    const FlatBVH sah = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg.buildConfig, arena);
#ifdef NOSP_BUILDER_DIAG
    {
        const auto* r = static_cast<const DiagReasons*>(NospBuilderDiagReasons());
        std::printf("leaf reasons of the project SAH build (node size 0..6, 7 = >= 7):\n");
        const char* names[6] = { "split", "sizeLeaf", "depthCap", "degenerateBox", "noCandidate", "unprofitable" };
        const unsigned long long* rows[6] = { r->split, r->sizeLeaf, r->depthCap, r->degenerateBox, r->noCandidate,
                                              r->unprofitable };
        for (int k = 0; k < 6; ++k) {
            std::printf("  %-14s", names[k]);
            for (int s = 0; s < 8; ++s) std::printf(" %6llu", rows[k][s]);
            std::printf("\n");
        }
    }
#endif
    const TinyFlatResult binned = BuildTinyFlatBVH(tris, TinyBuildMode::BinnedSah);
    const FlatBVH sahReordered = ReorderLowFirst(sah);
    const TinyFlatResult sbvh = BuildTinyFlatBVH(tris, TinyBuildMode::Sbvh);
    if (!binned.ok || !sbvh.ok) { std::fprintf(stderr, "nosp_tinybvh_compare: tinybvh build failed\n"); return 1; }
    const auto n = static_cast<std::uint32_t>(tris.size());
    const FlatBvhLayoutError eSah = CheckFlatBVHLayout(sah, n);
    const FlatBvhLayoutError eBin = CheckFlatBVHLayout(binned.bvh, n);
    const FlatBvhLayoutError eHq = CheckFlatBVHLayout(sbvh.bvh, n);

    nosp::camera::OrbitParams op;
    op.count = views;
    const auto poses = nosp::camera::OrbitRig::Generate(bounds, op);
    std::vector<Ray> grid;
    std::vector<RayHit> hSah, hBin, hHq, hRe;
    Totals tSah, tBin, tHq, tRe;
    for (const auto& pose : poses) {
        grid.clear();
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, cfg.rayGridResolution, cfg.aspectRatio,
                                                                grid, 0);
        hSah.assign(grid.size(), RayHit{});
        hBin.assign(grid.size(), RayHit{});
        hHq.assign(grid.size(), RayHit{});
        hRe.assign(grid.size(), RayHit{});
        Trace(sah, tris, grid, cfg, hSah, tSah);
        Trace(binned.bvh, tris, grid, cfg, hBin, tBin);
        Trace(sbvh.bvh, tris, grid, cfg, hHq, tHq);
        Trace(sahReordered, tris, grid, cfg, hRe, tRe);
        for (std::size_t i = 0; i < grid.size(); ++i) {
            const bool s = hSah[i].t >= 0.0f;
            if ((hBin[i].t >= 0.0f) != s) ++tBin.hitMissDisagreements;
            if ((hHq[i].t >= 0.0f) != s) ++tHq.hitMissDisagreements;
            if ((hRe[i].t >= 0.0f) != s) ++tRe.hitMissDisagreements;
        }
    }
    const double v = double(poses.size());
    auto row = [&](const char* name, const FlatBVH& b, std::uint32_t refs, FlatBvhLayoutError e, const Totals& t) {
        char buf[512];
        std::snprintf(buf, sizeof(buf), "| %s | %zu | %u | %s | %.1f | %.1f | %.1f | %.4f | %llu |\n", name, b.nodes.size(),
                      refs, FlatBvhLayoutErrorName(e), t.box / v, t.tri / v, t.composite / v,
                      t.composite / tSah.composite, static_cast<unsigned long long>(t.hitMissDisagreements));
        return std::string(buf);
    };
    const std::string meshName = meshArg.empty() ? std::string("bunny") : std::filesystem::path(meshArg).filename().string();
    std::string md = "# tinybvh vs the project's SAH builder (" + meshName + ")\n\n";
    md += meshName + " (" + std::to_string(tris.size()) + " triangles), " + std::to_string(poses.size()) +
          " OrbitRig views, " + std::to_string(rays) + "^2 rays per view (GenerateRayGrid), every tree traced by the "
          "project's TraversalKernel; composite = Ct*boxTests + Ci*triTests (Ct 1, Ci 1.2), mean per view. "
          "tinybvh: jbikker/tinybvh 1.9.0 (external/tinybvh/VENDOR.md), converted by BuildTinyFlatBVH "
          "(children ordered low side first, as the kernel assumes). Hit/miss disagreements are counted "
          "against the project's SAH tree.\n\n";
    md += "| tree | nodes | prim refs | FlatBVH layout | box tests | tri tests | composite | vs project SAH | hit/miss disagreements |\n";
    md += "|---|---:|---:|---|---:|---:|---:|---:|---:|\n";
    md += row("project SAH (SplitConstrainedBuilder::BuildDefaultSAH)", sah, std::uint32_t(sah.primIndices.size()), eSah, tSah);
    md += row("tinybvh binned SAH (Build)", binned.bvh, binned.primReferences, eBin, tBin);
    md += row("tinybvh SBVH (BuildHQ)", sbvh.bvh, sbvh.primReferences, eHq, tHq);
    md += row("project SAH, children re-ordered low-first (diagnostic)", sahReordered, std::uint32_t(sahReordered.primIndices.size()), CheckFlatBVHLayout(sahReordered, n), tRe);
    md += "\nSBVH duplicates triangle references across leaves (prim refs > triangles), so it cannot satisfy the "
          "FlatBVH leaf-partition clause; the kernel traces it correctly regardless (see the disagreement column).\n";
    std::fputs(md.c_str(), stdout);
    if (!out.empty()) std::ofstream(out, std::ios::binary | std::ios::trunc) << md;
    const bool ok = tBin.hitMissDisagreements == 0 && tHq.hitMissDisagreements == 0 && eBin == FlatBvhLayoutError::None;
    return ok ? 0 : 1;
}
