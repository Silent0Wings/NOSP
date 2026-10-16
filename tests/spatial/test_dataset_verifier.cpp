// test_dataset_verifier.cpp -- collection-flow-viewer `shared-eval-path` +
// `replay-and-verify-all` (plan_collection_flow_viewer.md HTP).
//
//  I  a fresh 12-view bunny collection (scatter and great circle) verifies
//     12/12 MATCH against a fresh evaluation.
//  N  a tampered cost (file rewritten with a valid CRC) -> MISMATCH at exactly
//     that record, naming costVector[k]; a tampered pose -> "pose".
//  N  wrong triangle count -> IoError; non-default provenance ct -> Unsupported.
//  D  two verifications give identical reports.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/DatasetVerifier.hpp"

#include <cstdio>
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

void RemoveSet(const fs::path& p) {
    std::error_code ec;
    for (const char* suf : { "", ".ckpt", ".provenance.json", ".nospfam" }) fs::remove(p.string() + suf, ec);
}

} // namespace

int main() {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    CHECK(mesh.ok);
    if (!mesh.ok) return 1;
    for (const char* path : { "scatter", "great_circle" }) {
        const fs::path ds = fs::temp_directory_path() / (std::string("nosp_verify_") + path + ".nospds");
        RemoveSet(ds);
        DatasetGenConfig cfg;
        cfg.outputPath = ds;
        cfg.viewCount = 12;
        cfg.rayGrid = 16;
        cfg.meshPath = mesh.path;
        cfg.orbitPath = path;
        cfg.pathInclinationDeg = 25.0f;
        CHECK(ComputeFileSha256Hex(mesh.path, cfg.meshSha256, nullptr));
        CHECK(BatchDataCollector::Collect(cfg, mesh.mesh.triangles).ok);

        DatasetVerifyReport rep, rep2;
        std::string err;
        CHECK(VerifyDatasetAgainstFreshEvaluation(ds, mesh.mesh.triangles, rep, err) == DatasetVerifyStatus::Ok);
        CHECK(rep.records == 12 && rep.matches == 12 && rep.mismatches.empty());
        CHECK(VerifyDatasetAgainstFreshEvaluation(ds, mesh.mesh.triangles, rep2, err) == DatasetVerifyStatus::Ok);
        CHECK(rep2.matches == rep.matches && rep2.mismatches.size() == rep.mismatches.size());
        std::printf("I %s: %u records, %u MATCH, %zu MISMATCH\n", path, rep.records, rep.matches, rep.mismatches.size());

        // Tamper: one cost and one pose, file rewritten with a valid CRC.
        DatasetHeader hdr{};
        std::vector<DatasetRecord> recs;
        CHECK(DatasetFile::Read(ds, hdr, recs, &err));
        recs[5].costVector[17] += 1.0f;
        recs[9].pose.posX += 1e-3f;
        CHECK(DatasetFile::Write(ds, recs, hdr.ct, hdr.ci));
        CHECK(VerifyDatasetAgainstFreshEvaluation(ds, mesh.mesh.triangles, rep, err) == DatasetVerifyStatus::Ok);
        CHECK(rep.mismatches.size() == 2);
        if (rep.mismatches.size() == 2) {
            CHECK(rep.mismatches[0].record == 5 && rep.mismatches[0].field == "costVector[17]");
            CHECK(rep.mismatches[1].record == 9 && rep.mismatches[1].field == "pose");
        }
        std::printf("N %s: tampered records -> %zu MISMATCH (%u: %s, %u: %s)\n", path, rep.mismatches.size(),
                    rep.mismatches.empty() ? 0u : rep.mismatches[0].record,
                    rep.mismatches.empty() ? "" : rep.mismatches[0].field.c_str(),
                    rep.mismatches.size() < 2 ? 0u : rep.mismatches[1].record,
                    rep.mismatches.size() < 2 ? "" : rep.mismatches[1].field.c_str());

        std::vector<Triangle> fewer(mesh.mesh.triangles.begin(), mesh.mesh.triangles.end() - 1);
        CHECK(VerifyDatasetAgainstFreshEvaluation(ds, fewer, rep, err) == DatasetVerifyStatus::IoError);

        DatasetProvenance prov;
        CHECK(ReadProvenance(ProvenancePathFor(ds), prov, &err));
        prov.ct = 2.0f;
        CHECK(WriteProvenance(ProvenancePathFor(ds), prov, &err));
        CHECK(VerifyDatasetAgainstFreshEvaluation(ds, mesh.mesh.triangles, rep, err) == DatasetVerifyStatus::Unsupported);
        RemoveSet(ds);
    }
    std::printf("dataset_verifier: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
