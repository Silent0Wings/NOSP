// nosp_dataset_verify -- prove a .nospds equals a fresh evaluation
// (collection-flow-viewer `replay-and-verify-all`).
//
//   nosp_dataset_verify --dataset P.nospds [--mesh OBJ] [--max N] [--label-plane-check]
//
// Regenerates every pose from the provenance, re-evaluates it through the
// collector's own per-pose path and compares each record byte for byte.
// --label-plane-check (axis-grid-t-label-ulp): instead of re-evaluating, compare each
// record's bestT label plane with the AxisFamily plane its cost was scored at and
// count the records where any triangle changes side (informational, exit 0).
// Exit codes: 0 every record MATCH, 1 any MISMATCH (each printed with its first
// differing field), 2 mesh missing or not the collected bytes, 3 usage / I/O /
// unsupported provenance.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetVerifier.hpp"

#include <cstdio>
#include <cstdlib>
#include <string>

int main(int argc, char** argv) {
    std::string dataset, meshArg;
    std::uint32_t maxRecords = 0;
    bool labelPlaneCheck = false;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--dataset" && i + 1 < argc) dataset = argv[++i];
        else if (a == "--mesh" && i + 1 < argc) meshArg = argv[++i];
        else if (a == "--max" && i + 1 < argc) maxRecords = std::uint32_t(std::strtoul(argv[++i], nullptr, 10));
        else if (a == "--label-plane-check") labelPlaneCheck = true;
        else {
            std::fprintf(stderr, "usage: nosp_dataset_verify --dataset P.nospds [--mesh OBJ] [--max N] [--label-plane-check]\n");
            return 3;
        }
    }
    if (dataset.empty()) {
        std::fprintf(stderr, "usage: nosp_dataset_verify --dataset P.nospds [--mesh OBJ] [--max N] [--label-plane-check]\n");
        return 3;
    }
    nosp::spatial::DatasetProvenance prov;
    std::string err;
    if (!nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(dataset), prov, &err)) {
        std::fprintf(stderr, "nosp_dataset_verify: provenance: %s\n", err.c_str());
        return 3;
    }
    const std::string meshPath = meshArg.empty() ? prov.meshPath : meshArg;
    std::string meshSha;
    if (meshPath.empty() || !nosp::spatial::ComputeFileSha256Hex(meshPath, meshSha, &err) || meshSha != prov.meshSha256) {
        std::fprintf(stderr, "nosp_dataset_verify: mesh '%s' missing or not the collected bytes\n", meshPath.c_str());
        return 2;
    }
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
    if (!mesh.ok) {
        std::fprintf(stderr, "nosp_dataset_verify: cannot load %s\n", meshPath.c_str());
        return 2;
    }
    if (labelPlaneCheck) {
        nosp::spatial::LabelPlaneReport lp;
        if (nosp::spatial::CheckLabelPlaneParity(dataset, mesh.mesh.triangles, lp, err) !=
            nosp::spatial::DatasetVerifyStatus::Ok) {
            std::fprintf(stderr, "nosp_dataset_verify: %s\n", err.c_str());
            return 3;
        }
        std::printf("label-plane-check: %u records; label not on the grid %u; label plane != scored plane %u; "
                    "records with a triangle changing side %u (%llu triangles)\n",
                    lp.records, lp.labelNotOnGrid, lp.planesDiffer, lp.classificationDiffers,
                    static_cast<unsigned long long>(lp.trianglesChangingSide));
        for (std::uint32_t r : lp.classificationDiffRecords) std::printf("  record %u\n", r);
        return 0;
    }
    nosp::spatial::DatasetVerifyReport report;
    const auto status = nosp::spatial::VerifyDatasetAgainstFreshEvaluation(dataset, mesh.mesh.triangles, report, err,
                                                                         maxRecords);
    if (status != nosp::spatial::DatasetVerifyStatus::Ok) {
        std::fprintf(stderr, "nosp_dataset_verify: %s\n", err.c_str());
        return 3;
    }
    for (const auto& m : report.mismatches) {
        std::printf("MISMATCH record %u: %s\n", m.record, m.field.c_str());
    }
    std::printf("nosp_dataset_verify: %u records, %u MATCH, %zu MISMATCH\n", report.records, report.matches,
                report.mismatches.size());
    return report.mismatches.empty() ? 0 : 1;
}
