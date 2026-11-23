// Winner 14's counted core (see include/nosp/features/StructureChoice14.hpp). Ported from
// winning_ideas/14_per_view_structure_selection/cpp (read only; src/tools/StructSelectMain.cpp is the winner's per-view
// loop): the same PartitionConfig (bucket 8, depth 12, bins 16, Ct 1.0, Ci 1.2), the same ray grid (square, jitter 0), the
// same builders (BuildCountedEntrantWithVendored + the counted uniform grid), the same Evaluate.
#include "nosp/features/StructureChoice14.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/features/DataRoot.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include <cstdio>

namespace nosp::features {

bool LoadBunnyTriangles14(std::vector<spatial::Triangle>& tris, std::string& error) {
    if (dataroot::ActiveFor("14")) {
        // An interactive session: its own mesh, checked against the hash the runner recorded.
        const dataroot::Session& ses = dataroot::ActiveSession();
        std::string sha;
        std::string shaError;
        if (!ses.meshSha256.empty() && (!spatial::ComputeFileSha256Hex(ses.meshPath, sha, &shaError) || sha != ses.meshSha256)) {
            error = "your session's mesh changed since it was trained (SHA-256 differs): " + ses.meshPath;
            return false;
        }
        const render::MeshLoadResult mesh = render::LoadObjMesh(ses.meshPath);
        if (!mesh.ok || mesh.mesh.Empty()) {
            error = "your session's mesh is missing or empty: " + ses.meshPath;
            return false;
        }
        tris = mesh.mesh.triangles;
        return true;
    }
    const std::string path = render::ResolveBunnyAssetPath();
    if (path.empty()) {
        error = std::string("the bunny is not found: ") + render::kBunnyAssetRelativePath;
        return false;
    }
    std::string sha;
    std::string shaError;
    if (!spatial::ComputeFileSha256Hex(path, sha, &shaError) || sha != render::kBunnyAssetSha256) {
        error = "the bunny file is not the verified canonical bunny (SHA-256 differs): " + path;
        return false;
    }
    const render::MeshLoadResult mesh = render::LoadObjMesh(path);
    if (!mesh.ok || mesh.mesh.Empty()) {
        error = "the bunny has no usable triangles: " + path;
        return false;
    }
    tris = mesh.mesh.triangles;
    return true;
}

bool LoadRecordedPoses14(std::vector<camera::OrbitPose>& poses, std::string& error) {
    const std::string wanted = dataroot::ResolveIdeaPath("14", "01_poses/poses.csv", kPosesPath14);
    const std::string path = render::ResolveAssetPath(wanted);
    if (path.empty()) {
        error = std::string(dataroot::ActiveFor("14") ? "your session's poses are missing: " : "winner 14's recorded poses are missing: ") + wanted;
        return false;
    }
    std::string why;
    if (!spatial::ReadPosesCsv(path, poses, why) || poses.empty()) {
        error = "winner 14's poses cannot be read: " + why;
        return false;
    }
    return true;
}

bool StructureChoice14::Build(const std::vector<spatial::Triangle>& tris, std::string& error) {
    if (tris.empty()) {
        error = "the bunny has no triangles";
        return false;
    }
    // The winner's nosp_structsel flags, as its defaults.
    spatial::PartitionConfig cfg{};
    cfg.bucketSize = 8;
    cfg.maxDepth = 12;
    cfg.binCount = 16;
    cfg.traversalCost = 1.0f;
    cfg.intersectionCost = 1.2f;

    spatial::StructureSelectorOptions options{};
    options.entrantBuilder = &spatial::BuildCountedEntrantWithVendored;
    options.includeUniformGrid = true;
    selector_.BuildViewIndependent(tris, cfg, options);

    if (selector_.Size() == 0) {
        error = "no structure could be built over the bunny";
        return false;
    }
    for (std::uint16_t id = 0; id < static_cast<std::uint16_t>(spatial::kEntrantCount); ++id) {
        const spatial::ExportResult& r = selector_.ExportResults()[id];
        if (r.ok()) continue;
        std::printf("[NOSP] 14 structure %s not counted: %s\n", std::string(spatial::EntrantName(id)).c_str(),
                    r.reason.c_str());
    }
    rays_.reserve(static_cast<std::size_t>(rayCount_) * rayCount_);
    return true;
}

void StructureChoice14::Evaluate(const Camera3D& camera) noexcept {
    rays_.clear();
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, rayCount_, 1.0f, rays_, 0);
    if (rays_.empty()) {
        result_ = spatial::StructureViewResult{};
        return;
    }
    result_ = selector_.Evaluate(rays_, scratch_);
}

std::size_t StructureChoice14::MemoryUsage() const noexcept {
    std::size_t bytes = selector_.MemoryUsage();
    const spatial::CountedGrid& grid = selector_.Grid();
    bytes += grid.cellStart.capacity() * sizeof(std::uint32_t) + grid.cellPrims.capacity() * sizeof(std::uint32_t);
    bytes += rays_.capacity() * sizeof(Ray);
    return bytes;
}

} // namespace nosp::features
