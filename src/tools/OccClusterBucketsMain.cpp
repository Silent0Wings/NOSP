// nosp_occ_buckets -- fidelity of the 162-bin presorted cluster prefix (OccClusterBuckets)
// against the exact per-triangle depth cut, over seeded orbit views.
// Plan: .ignore/implementation/plan_occlusion_aware_near_far_split.md, Stage 3 / Phase III
// (`occ-cluster-buckets`). A separate tool so nosp_occ_split (audit / curve) is untouched.
//
// usage: nosp_occ_buckets [--mesh bunny|dragon_res4|PATH] [--resolution N] [--budget B]
//                         [--views N] [--seed N] [--fov DEG] [--out-dir DIR]
// Writes occ_buckets_fidelity.csv (per view) under --out-dir and prints medians / p95.
// Exit: 0 ok, 2 input error, 3 usage. No timings in the file (byte-identical reruns).

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/MeshWindingCheck.hpp"
#include "nosp/spatial/OccClusterBuckets.hpp"
#include "nosp/spatial/VisibilityIdBuffer.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <map>
#include <string>
#include <vector>

using namespace nosp::spatial;

namespace {

double Percentile(std::vector<double> v, double q) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    return v[std::size_t(q * double(v.size() - 1) + 0.5)];
}

int Usage(const char* why) {
    if (why && *why) std::fprintf(stderr, "nosp_occ_buckets: %s\n", why);
    std::fprintf(stderr,
                 "usage: nosp_occ_buckets [--mesh bunny|dragon_res4|PATH] [--resolution N] [--budget B]\n"
                 "                        [--views N] [--seed N] [--fov DEG] [--out-dir DIR]\n");
    return 3;
}

} // namespace

int main(int argc, char** argv) {
    std::map<std::string, std::string> kv = { { "mesh", "bunny" },   { "resolution", "128" }, { "budget", "0.0025" },
                                              { "views", "16" },     { "seed", "1337" },      { "fov", "45" },
                                              { "out-dir", "occ_buckets_out" } };
    for (int i = 1; i < argc; ++i) {
        std::string s = argv[i];
        if (s.rfind("--", 0) != 0 || i + 1 >= argc) return Usage("bad argument");
        s = s.substr(2);
        if (!kv.count(s)) return Usage(("unknown option --" + s).c_str());
        kv[s] = argv[++i];
    }
    const std::uint32_t R = std::uint32_t(std::strtoul(kv["resolution"].c_str(), nullptr, 10));
    const float B = std::strtof(kv["budget"].c_str(), nullptr);
    const int viewCount = std::atoi(kv["views"].c_str());
    const float fovy = std::strtof(kv["fov"].c_str(), nullptr);
    if (R < 16 || R > 4096 || B < 0.0f || B >= 1.0f || viewCount < 1 || fovy <= 1.0f || fovy >= 170.0f) {
        return Usage("bad numeric option");
    }

    const std::string spec = kv["mesh"];
    std::string rel = spec == "bunny" ? "external/3d/bunny.obj.txt"
                      : spec == "dragon_res4" ? "external/3d/dragon_res4.obj.txt" : spec;
    const std::string path = nosp::render::ResolveAssetPath(rel);
    if (path.empty()) { std::fprintf(stderr, "mesh not found: %s\n", rel.c_str()); return 2; }
    auto load = nosp::render::LoadObjMesh(path);
    if (!load.ok || load.mesh.Empty()) { std::fprintf(stderr, "cannot load mesh: %s\n", path.c_str()); return 2; }
    std::vector<Triangle> tris;
    (void)MeshWindingCheck::CheckAndRepair(load.mesh.triangles, tris);
    const Vector3 center = load.mesh.Center();
    const float radius = load.mesh.BoundingRadius();

    const TriangleClusterSet cs = TriangleClusterSet::Build(tris);
    const OccClusterBuckets bk = OccClusterBuckets::Build(cs);

    nosp::camera::OrbitParams op;
    op.count = viewCount;
    op.fovyDeg = fovy;
    op.relaxSeed = std::strtoull(kv["seed"].c_str(), nullptr, 10);

    std::vector<std::uint32_t> ids(std::size_t(R) * R), sortScratch(tris.size());
    std::vector<float> depth(std::size_t(R) * R), keys(tris.size());
    std::vector<TriangleViewStats> stats(tris.size());
    std::vector<std::uint8_t> triNear(tris.size()), clusterNear(cs.Clusters().size());
    const OccBucketFidelityScratch sc{ keys, sortScratch, triNear, clusterNear };

    std::filesystem::create_directories(kv["out-dir"]);
    const std::filesystem::path csvPath = std::filesystem::path(kv["out-dir"]) / "occ_buckets_fidelity.csv";
    std::ofstream csv(csvPath, std::ios::binary);
    if (!csv) { std::fprintf(stderr, "cannot write under %s\n", kv["out-dir"].c_str()); return 2; }
    csv << "view,bin,exact_S,exact_P,cut_count,cut_S,cut_P,dS_cut,dP_cut,budget_count,budget_S,budget_P,dS_budget,dP_budget\n";

    std::vector<double> dS, dP, dSb, dPb;
    std::size_t degenerate = 0, view = 0;
    for (const auto& p : nosp::camera::OrbitRig::Generate(load.mesh.bounds, op)) {
        const float dist = Vector3Distance(p.position, center);
        const float nearD = std::max(1e-3f * dist, 0.5f * (dist - radius));
        const float farD = dist + 2.0f * radius;
        const ViewFrame frame = VisibilityIdBuffer::MakeFrame(p.position, p.target, p.up, fovy, nearD, farD);
        Camera3D cam = p.camera;
        cam.fovy = fovy;
        const Frustum fr = nosp::render::MakeFrustumFromCamera(cam, 1.0f, nearD, farD);
        IdBufferView buf{ ids, depth, R };
        if (!VisibilityIdBuffer::Render(tris, frame, { R }, buf)) { ++degenerate; ++view; continue; }
        NearFarSplitScore::Gather(tris, buf, fr, frame, stats);
        const OccBucketFidelity f = OccBucketFidelityCheck::Compare(bk, cs, stats, frame, B, sc);
        if (f.degenerate) { ++degenerate; ++view; continue; }
        char line[512];
        std::snprintf(line, sizeof line, "%zu,%u,%.6f,%.6f,%u,%.6f,%.6f,%.6f,%.6f,%u,%.6f,%.6f,%.6f,%.6f\n", view,
                      f.atBudget.bin, f.exact.score.skipped, f.exact.score.pixelLoss, f.atExactCut.count,
                      f.clusterAtExactCut.skipped, f.clusterAtExactCut.pixelLoss, f.dSAtExactCut, f.dPAtExactCut,
                      f.atBudget.count, f.clusterAtBudget.skipped, f.clusterAtBudget.pixelLoss, f.dSAtBudget,
                      f.dPAtBudget);
        csv << line;
        dS.push_back(f.dSAtExactCut); dP.push_back(f.dPAtExactCut);
        dSb.push_back(f.dSAtBudget); dPb.push_back(f.dPAtBudget);
        ++view;
    }
    std::printf("occ_buckets: mesh=%s clusters=%zu bins=%u views=%zu evaluated=%zu degenerate=%zu R=%u B=%g\n",
                spec.c_str(), cs.Clusters().size(), bk.BinCount(), view, dS.size(), degenerate, R, double(B));
    std::printf("  at exact depth : median dS=%+.4f  median dP=%+.4f  p95 dP=%+.4f\n", Percentile(dS, 0.5),
                Percentile(dP, 0.5), Percentile(dP, 0.95));
    std::printf("  at budget P<=B : median dS=%+.4f  p95 |dS|=%.4f  max dP=%+.4f (P_cluster <= B always)\n",
                Percentile(dSb, 0.5),
                [&] { std::vector<double> a; for (double x : dSb) a.push_back(std::fabs(x)); return Percentile(a, 0.95); }(),
                dPb.empty() ? 0.0 : *std::max_element(dPb.begin(), dPb.end()));
    return 0;
}
