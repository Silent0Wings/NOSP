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
#include <cstring>
#include <fstream>
#include <iterator>
#include "nosp/spatial/PredictionEvaluator.hpp"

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

        // axis-grid-t-label-ulp: the label-plane check runs and is internally consistent.
        LabelPlaneReport lp;
        CHECK(CheckLabelPlaneParity(ds, mesh.mesh.triangles, lp, err) == DatasetVerifyStatus::Ok);
        CHECK(lp.records == 12 && lp.labelNotOnGrid == 0);
        CHECK(lp.classificationDiffers <= lp.planesDiffer);
        std::printf("L %s: label-plane check: %u records, %u label planes differ from the scored plane, %u change a "
                    "triangle's side\n", path, lp.records, lp.planesDiffer, lp.classificationDiffers);
        // --poses / poses_file (model2 off-trajectory probe prerequisite): the same poses
        // written with WritePosesCsv and collected through cfg.posesFile give a
        // byte-identical record file; the dataset verifies through the poses file;
        // an edited poses file is refused.
        if (std::string(path) == "scatter") {
            std::error_code ec;
            DatasetProvenance prov0;
            CHECK(ReadProvenance(ProvenancePathFor(ds), prov0, nullptr));
            std::vector<camera::OrbitPose> poses0;
            CHECK(RegenerateCollectorPoses(prov0, poses0, err));
            const fs::path pcsv = fs::temp_directory_path() / "nosp_verifier_poses.csv";
            CHECK(WritePosesCsv(pcsv, poses0, "verifier test", err));
            std::vector<camera::OrbitPose> back;
            CHECK(ReadPosesCsv(pcsv, back, err) && back.size() == poses0.size());
            const fs::path ds2 = fs::temp_directory_path() / "nosp_verifier_posesfile.nospds";
            for (const char* suf : { "", ".ckpt", ".provenance.json" }) fs::remove(ds2.string() + suf, ec);
            DatasetGenConfig c2 = cfg;
            c2.outputPath = ds2;
            c2.orbitPath = "poses_file";
            c2.posesFile = pcsv.string();
            CHECK(BatchDataCollector::Collect(c2, mesh.mesh.triangles).ok);
            // Byte identity: the same orbit collected directly (fresh, untampered) vs
            // through the poses file.
            const fs::path ds3 = fs::temp_directory_path() / "nosp_verifier_orbit_again.nospds";
            for (const char* suf : { "", ".ckpt", ".provenance.json" }) fs::remove(ds3.string() + suf, ec);
            DatasetGenConfig c3 = cfg;
            c3.outputPath = ds3;
            CHECK(BatchDataCollector::Collect(c3, mesh.mesh.triangles).ok);
            auto slurp = [](const fs::path& f) {
                std::ifstream in(f, std::ios::binary);
                return std::string((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
            };
            const std::string direct = slurp(ds3), viaFile = slurp(ds2);
            CHECK(!direct.empty() && direct == viaFile);
            DatasetHeader h2{};
            std::vector<DatasetRecord> r2;
            CHECK(DatasetFile::Read(ds2, h2, r2, &err));
            for (const char* suf : { "", ".ckpt", ".provenance.json" }) fs::remove(ds3.string() + suf, ec);
            DatasetVerifyReport rp;
            CHECK(VerifyDatasetAgainstFreshEvaluation(ds2, mesh.mesh.triangles, rp, err) == DatasetVerifyStatus::Ok);
            CHECK(rp.records == r2.size() && rp.mismatches.empty());
            {
                std::ofstream app(pcsv, std::ios::app);
                app << "\n";
            }
            DatasetVerifyReport rq;
            std::string eq;
            CHECK(VerifyDatasetAgainstFreshEvaluation(ds2, mesh.mesh.triangles, rq, eq) == DatasetVerifyStatus::IoError);
            CHECK(eq.find("changed since the collection") != std::string::npos);
            std::printf("P %s: poses_file collection byte-identical to the direct orbit (%zu bytes); verifies "
                        "%u/%zu MATCH; an edited poses file is refused\n", path, viaFile.size(), rp.matches, r2.size());
            for (const char* suf : { "", ".ckpt", ".provenance.json" }) fs::remove(ds2.string() + suf, ec);
            fs::remove(pcsv, ec);
        }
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
