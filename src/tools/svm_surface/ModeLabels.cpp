// nosp_svm_surface labels — U0 / Stage 2 Item 1 of plan_svm_curved_occlusion_split.md.
//
// For each Fibonacci + repulsion orbit pose: render the z-buffered triangle-ID
// buffer of the winding-repaired mesh, gather per-triangle pixels, frustum and
// front-facing flags, aggregate them to 64-triangle clusters, and write
//   <out>/labels_tri.nospvis       (unit = triangle)
//   <out>/labels_cluster.nospvis   (unit = cluster)
//   <out>/labels_*.nospvis.provenance.json   (DatasetProvenance v3 sidecars)
//   <out>/labels_summary.json      (winding report, counts, run time)
//
//   --mesh PATH        OBJ mesh (default: the canonical bunny)
//   --out-dir DIR      output directory (required)
//   --views N          orbit poses (default 2048; --smoke: 32)
//   --resolution R     ID-buffer resolution (default 512)
//   --cluster K        triangles per cluster (default 64)
//   --seed S           orbit relaxation seed (default 1337)
//   --relax N          repulsion steps (default 50)
//   --fovy DEG         vertical FOV (default 45)
//   --threads T        worker threads (default: hardware; results are independent of T)
//   --smoke            32 views unless --views is given

#include "Common.hpp"
#include "Modes.hpp"

#include "nosp/camera/CameraQuaternion.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/MeshWindingCheck.hpp"
#include "nosp/spatial/NearFarSplitScore.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"
#include "nosp/spatial/VisibilityIdBuffer.hpp"
#include "nosp/spatial/VisibilityLabelFile.hpp"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <thread>

namespace nosp::tools::svm_surface {

namespace {

using namespace nosp::spatial;

int RunLabels(int argc, char** argv) {
    const Args args(argc, argv);
    const std::string outDir = args.Str("out-dir");
    if (outDir.empty()) {
        std::fprintf(stderr, "labels: --out-dir is required\n");
        return kExitUsage;
    }
    const bool smoke = args.Has("smoke");
    const auto views = static_cast<int>(args.Int("views", smoke ? 32 : 2048));
    const auto resolution = static_cast<std::uint32_t>(args.Int("resolution", 512));
    const auto perCluster = static_cast<std::uint32_t>(args.Int("cluster", 64));
    const auto seed = static_cast<std::uint64_t>(args.Int("seed", 1337));
    const auto relax = static_cast<int>(args.Int("relax", 50));
    const auto fovy = static_cast<float>(args.Num("fovy", 45.0));
    unsigned threads = static_cast<unsigned>(args.Int("threads", 0));
    if (threads == 0) threads = std::max(1u, std::thread::hardware_concurrency());
    const std::string meshArg = args.Str("mesh");
    for (const auto& k : args.Unused()) std::fprintf(stderr, "labels: unknown argument --%s\n", k.c_str());

    const auto t0 = std::chrono::steady_clock::now();
    render::MeshLoadResult load = meshArg.empty() ? render::LoadBunnyMesh() : render::LoadObjMesh(meshArg);
    if (!load.ok || load.mesh.Empty()) {
        std::fprintf(stderr, "labels: cannot load mesh '%s'\n", meshArg.c_str());
        return kExitUsage;
    }
    const render::MeshData& mesh = load.mesh;
    const Vector3 center = mesh.Center();
    const float radius = mesh.BoundingRadius();

    std::vector<Triangle> tris;
    const WindingReport wind = MeshWindingCheck::CheckAndRepair(mesh.triangles, tris);
    const TriangleClusterSet clusters = TriangleClusterSet::Build(tris, { perCluster });
    const std::size_t T = tris.size();
    const std::size_t C = clusters.Clusters().size();

    camera::OrbitParams op;
    op.count = views;
    op.fovyDeg = fovy;
    op.relaxSteps = relax;
    op.relaxSeed = seed;
    const std::vector<camera::OrbitPose> poses = camera::OrbitRig::Generate(mesh.bounds, op);
    if (poses.empty()) {
        std::fprintf(stderr, "labels: orbit generation failed\n");
        return kExitError;
    }
    const std::size_t V = poses.size();

    VisLabelData triData, cluData;
    triData.header.unitKind = VisUnitKind::Triangle;
    triData.header.unitCount = static_cast<std::uint32_t>(T);
    cluData.header.unitKind = VisUnitKind::Cluster;
    cluData.header.unitCount = static_cast<std::uint32_t>(C);
    cluData.header.trianglesPerCluster = perCluster;
    std::string meshSha;
    if (!ComputeFileSha256Hex(load.path, meshSha)) meshSha.clear();
    for (VisLabelData* d : { &triData, &cluData }) {
        VisLabelHeader& h = d->header;
        h.viewCount = static_cast<std::uint32_t>(V);
        h.resolution = resolution;
        h.meshTriangleCount = static_cast<std::uint32_t>(T);
        h.frameCenter = center;
        h.frameRadius = radius;
        h.fovyDeg = fovy;
        h.seed = seed;
        h.meshSha256 = meshSha;
        d->views.resize(V);
    }
    triData.unitPoints.resize(T);
    triData.unitAreas.resize(T);
    for (std::size_t t = 0; t < T; ++t) {
        const Triangle& tr = tris[t];
        triData.unitPoints[t] = { (tr.v0.x + tr.v1.x + tr.v2.x) / 3.0f, (tr.v0.y + tr.v1.y + tr.v2.y) / 3.0f,
                                  (tr.v0.z + tr.v1.z + tr.v2.z) / 3.0f };
        triData.unitAreas[t] = 0.5f * Vector3Length(Vector3CrossProduct(Vector3Subtract(tr.v1, tr.v0),
                                                                        Vector3Subtract(tr.v2, tr.v0)));
    }
    cluData.unitPoints = clusters.Centroids();
    cluData.unitAreas.assign(C, 0.0f);
    const auto clusterOf = clusters.ClusterOfTriangle();
    for (std::size_t t = 0; t < T; ++t) cluData.unitAreas[clusterOf[t]] += triData.unitAreas[t];

    // near / far per pose: the whole bounding sphere fits between them.
    std::vector<float> nearD(V), farD(V);
    for (std::size_t v = 0; v < V; ++v) {
        const float dist = Vector3Distance(poses[v].position, center);
        nearD[v] = std::max(1e-3f * dist, 0.5f * (dist - radius));
        farD[v] = dist + 2.0f * radius;
    }
    triData.header.nearDist = cluData.header.nearDist = nearD[0];
    triData.header.farDist = cluData.header.farDist = farD[0];

    std::vector<std::thread> pool;
    for (unsigned w = 0; w < threads; ++w) {
        pool.emplace_back([&, w] {
            const IdBufferConfig cfg{ resolution };
            std::vector<std::uint32_t> ids(VisibilityIdBuffer::RequiredPixels(cfg));
            std::vector<float> depth(ids.size());
            std::vector<TriangleViewStats> stats(T);
            for (std::size_t v = w; v < V; v += threads) {
                const camera::OrbitPose& p = poses[v];
                const ViewFrame frame = VisibilityIdBuffer::MakeFrame(p.position, p.target, p.up, fovy,
                                                                      nearD[v], farD[v]);
                Camera3D cam = p.camera;
                cam.fovy = fovy;
                const Frustum frustum = render::MakeFrustumFromCamera(cam, 1.0f, nearD[v], farD[v]);
                IdBufferView buf{ ids, depth, resolution };
                if (!VisibilityIdBuffer::Render(tris, frame, cfg, buf)) continue;
                NearFarSplitScore::Gather(tris, buf, frustum, frame, stats);

                const camera::QuatWXYZ q = camera::DirectionYawPitchQuat(p.position, p.target);
                const std::array<float, 7> pose{ p.position.x, p.position.y, p.position.z,
                                                 q[0], q[1], q[2], q[3] };
                VisLabelView& tv = triData.views[v];
                VisLabelView& cv = cluData.views[v];
                for (VisLabelView* lv : { &tv, &cv }) {
                    lv->pose = pose;
                    lv->forward = frame.forward;
                    lv->viewIndex = static_cast<std::uint32_t>(v);
                    lv->coveredPixels = 0;
                }
                tv.pixels.assign(T, 0);
                tv.flags.assign(T, 0);
                cv.pixels.assign(C, 0);
                cv.flags.assign(C, 0);
                for (std::size_t t = 0; t < T; ++t) {
                    const std::uint8_t f = static_cast<std::uint8_t>(
                        (stats[t].frustumSurvivor ? kVisFlagFrustum : 0) |
                        (stats[t].frontFacing ? kVisFlagFrontFacing : 0));
                    tv.pixels[t] = stats[t].pixels;
                    tv.flags[t] = f;
                    tv.coveredPixels += stats[t].pixels;
                    cv.pixels[clusterOf[t]] += stats[t].pixels;
                    cv.flags[clusterOf[t]] |= f;
                }
                cv.coveredPixels = tv.coveredPixels;
            }
        });
    }
    for (auto& th : pool) th.join();
    for (std::size_t v = 0; v < V; ++v) {
        if (triData.views[v].pixels.size() != T) {
            std::fprintf(stderr, "labels: view %zu failed to render (invalid frame)\n", v);
            return kExitError;
        }
    }

    std::error_code ec;
    std::filesystem::create_directories(outDir, ec);
    const std::filesystem::path dir(outDir);
    std::string err;
    std::string geomSha = ComputeSha256Hex(std::span<const std::uint8_t>(
        reinterpret_cast<const std::uint8_t*>(tris.data()), tris.size() * sizeof(Triangle)));
    const auto writeOne = [&](const VisLabelData& d, const char* name) -> bool {
        const auto path = dir / name;
        if (!VisibilityLabelFile::Write(path, d, &err)) {
            std::fprintf(stderr, "labels: %s\n", err.c_str());
            return false;
        }
        VisLabelData back;
        if (!VisibilityLabelFile::Read(path, back, &err)) {
            std::fprintf(stderr, "labels: re-read failed: %s\n", err.c_str());
            return false;
        }
        DatasetProvenance prov;
        prov.complete = true;
        prov.tool = "nosp_svm_surface labels";
        prov.buildGitCommit = "unknown";
        prov.sceneSource = "file";
        prov.meshPath = load.path;
        prov.meshSha256 = meshSha;
        prov.sceneGeometrySha256 = geomSha;
        prov.triangleCount = static_cast<std::uint32_t>(T);
        prov.sceneBounds = mesh.bounds;
        prov.orbitViewCount = static_cast<std::uint32_t>(V);
        prov.orbitRadiusEffective = poses[0].radius;
        prov.orbitFovyDeg = fovy;
        prov.orbitRelaxSteps = relax;
        prov.orbitRelaxSeed = seed;
        prov.orbitElevMinDeg = op.elevMinDeg;
        prov.orbitElevMaxDeg = op.elevMaxDeg;
        prov.seed = seed;
        prov.splitFamilies = "vis_labels";
        prov.rayGrid = resolution;
        prov.aspectRatio = 1.0f;
        prov.schemaVersion = VisLabelHeader::kVersion;
        prov.recordSize = static_cast<std::uint32_t>(VisLabelHeader::kRecordFixedBytes + 5 * d.header.unitCount);
        prov.recordCount = static_cast<std::uint32_t>(V);
        prov.payloadCrc32 = back.header.payloadCrc32;
        if (!WriteProvenance(ProvenancePathFor(path), prov, &err)) {
            std::fprintf(stderr, "labels: provenance: %s\n", err.c_str());
            return false;
        }
        return true;
    };
    if (!writeOne(triData, "labels_tri.nospvis") || !writeOne(cluData, "labels_cluster.nospvis")) {
        return kExitError;
    }

    double ffFrac = 0.0, zeroFrac = 0.0, covered = 0.0;
    for (const VisLabelView& v : triData.views) {
        std::size_t ff = 0, zero = 0;
        for (std::size_t t = 0; t < T; ++t) {
            if (v.flags[t] & kVisFlagFrontFacing) {
                ++ff;
                if (v.pixels[t] == 0) ++zero;
            }
        }
        ffFrac += double(ff) / double(T);
        zeroFrac += ff ? double(zero) / double(ff) : 0.0;
        covered += double(v.coveredPixels);
    }
    const double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    JsonObject w;
    w.Bool("consistent", wind.consistent).Bool("outward", wind.outward).Int("flipped", wind.flippedCount)
        .Int("boundaryEdges", wind.boundaryEdges).Int("nonManifoldEdges", wind.nonManifoldEdges)
        .Int("components", wind.components).Int("degenerateFaces", wind.degenerateFaces)
        .Num("signedVolume", wind.signedVolume);
    JsonObject s;
    s.Str("tool", "nosp_svm_surface labels").Str("mesh", load.path).Str("meshSha256", meshSha)
        .Int("triangles", static_cast<long long>(T)).Int("clusters", static_cast<long long>(C))
        .Int("views", static_cast<long long>(V)).Int("resolution", resolution).Int("seed", static_cast<long long>(seed))
        .Num("frameRadius", radius).Num("meanFrontFacingFraction", ffFrac / double(V))
        .Num("meanZeroPixelFrontFacingFraction", zeroFrac / double(V))
        .Num("meanCoveredPixels", covered / double(V)).Int("threads", threads).Num("seconds", secs)
        .Bool("smoke", smoke).Raw("winding", w.Dump(4));
    if (!WriteText(dir / "labels_summary.json", s.Dump() + "\n")) return kExitError;
    std::printf("labels: %zu views, %zu triangles, %zu clusters, R=%u, winding %s (flipped %u, boundary %u), %.2f s\n",
                V, T, C, resolution, wind.consistent ? "consistent" : "repaired", wind.flippedCount,
                wind.boundaryEdges, secs);
    return kExitOk;
}

} // namespace

NOSP_SVM_SURFACE_MODE(labels, "U0 render ID buffers and write .nospvis labels (triangle + cluster)", RunLabels);

} // namespace nosp::tools::svm_surface
