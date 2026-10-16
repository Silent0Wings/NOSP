// nosp_family_compare -- which split family is best, per view and overall, at
// full and equal candidate budget (family-comparison-report).
//
//   nosp_family_compare --dataset PATH.nospds [--out REPORT.md] [--tie-rel X] [--mesh MESH.obj]
//
// Reads the axis costs from PATH.nospds and every other family from
// PATH.nospds.nospfam (collect with `nosp_datagen --families ...`).
// --mesh appends the free-oriented best-normal angle histograms
// (FamilyAngleReport.hpp); the mesh must be the one the provenance names
// (SHA-256 checked when the provenance records one).
// Exit codes: 0 ok, 2 input missing/unreadable or mesh mismatch, 3 usage error.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/FamilyAngleReport.hpp"
#include "nosp/spatial/FamilyCompare.hpp"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <string>

int main(int argc, char** argv) {
    std::string dataset;
    std::string outPath;
    std::string meshPath;
    double tieRel = 0.001;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--dataset" && i + 1 < argc) {
            dataset = argv[++i];
        } else if (a == "--out" && i + 1 < argc) {
            outPath = argv[++i];
        } else if (a == "--mesh" && i + 1 < argc) {
            meshPath = argv[++i];
        } else if (a == "--tie-rel" && i + 1 < argc) {
            char* end = nullptr;
            tieRel = std::strtod(argv[++i], &end);
            if (end == nullptr || *end != '\0' || !(tieRel >= 0.0 && tieRel < 1.0)) {
                std::fprintf(stderr, "nosp_family_compare: --tie-rel must be in [0, 1)\n");
                return 3;
            }
        } else {
            std::fprintf(stderr, "usage: nosp_family_compare --dataset PATH.nospds [--out REPORT.md] [--tie-rel X] [--mesh MESH.obj]\n");
            return 3;
        }
    }
    if (dataset.empty()) {
        std::fprintf(stderr, "usage: nosp_family_compare --dataset PATH.nospds [--out REPORT.md] [--tie-rel X] [--mesh MESH.obj]\n");
        return 3;
    }
    nosp::spatial::FamilyCompareInput in;
    std::string err;
    if (!nosp::spatial::LoadFamilyCompareInput(dataset, in, err)) {
        std::fprintf(stderr, "nosp_family_compare: %s\n", err.c_str());
        return 2;
    }
    const auto report = nosp::spatial::CompareFamilies(in, tieRel);
    std::string md = nosp::spatial::FormatFamilyCompareMarkdown(report, dataset);
    if (!meshPath.empty()) {
        nosp::spatial::DatasetProvenance prov;
        if (!nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(dataset), prov, &err)) {
            std::fprintf(stderr, "nosp_family_compare: %s\n", err.c_str());
            return 2;
        }
        if (!prov.meshSha256.empty()) {
            std::string sha;
            if (!nosp::spatial::ComputeFileSha256Hex(meshPath, sha, &err) || sha != prov.meshSha256) {
                std::fprintf(stderr, "nosp_family_compare: --mesh %s is not the mesh the dataset was collected on "
                                     "(sha256 %s, provenance %s)\n",
                             meshPath.c_str(), sha.c_str(), prov.meshSha256.c_str());
                return 2;
            }
        }
        const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
        if (!mesh.ok) {
            std::fprintf(stderr, "nosp_family_compare: cannot load mesh %s\n", meshPath.c_str());
            return 2;
        }
        nosp::spatial::FamilyAngleStats angles;
        if (!nosp::spatial::ComputeFreeOrientedAngleStats(dataset, mesh.mesh.triangles, angles, err)) {
            std::fprintf(stderr, "nosp_family_compare: %s\n", err.c_str());
            return 2;
        }
        md += "\n" + nosp::spatial::FormatFamilyAngleMarkdown(angles);
    }
    std::fputs(md.c_str(), stdout);
    if (!outPath.empty()) {
        std::ofstream o(outPath, std::ios::binary);
        o << md;
        if (!o) {
            std::fprintf(stderr, "nosp_family_compare: cannot write %s\n", outPath.c_str());
            return 2;
        }
    }
    return 0;
}
