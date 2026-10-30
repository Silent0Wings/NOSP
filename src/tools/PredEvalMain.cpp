// nosp_pred_eval -- score a model's OWN predictions with the real rebuild + ray
// trace (playground-fake-data-purge `measured-prediction-evaluator`; contract in
// plan_playground_fake_data_purge.md Stage 1 Item 6). ROOT mode.
//
//   nosp_pred_eval --labels P.nospds --predictions PRED.csv --out PREFIX
//                  [--mesh OBJ] [--required-eta 0.85] [--min-headroom-pct 1.0]
//                  [--split-name S] [--allow-unbound-forensics] [--hier PATH.hier]
//
// Side-budget mode (CSV `# mode=side_budget`, rows viewId,dNear,dFar) needs nothing
// extra: each (dNear, dFar) structure is rebuilt (labeler per-side budgets ->
// SidedSplitBuilder) and the oracle is the best of the 16 pairs, measured alike.
//
// Tree mode (CSV `# mode=tree`) also needs --hier: the .hier label trees of the
// same views (nosp_hier_datagen); C_opt is then the label tree's whole-tree cost.
//
// Writes PREFIX.md, PREFIX.json (the gate reads only this), PREFIX_views.csv.
// Fingerprints: the CSV's eval_dataset_sha256 must be the SHA-256 of --labels,
// and train_dataset_sha256 must equal it (the playground flows train and hold
// out within one dataset); otherwise exit 4, or exit 6 with the report written
// when --allow-unbound-forensics is given.
// Exit codes (nosp_eval's): 0 gate pass, 1 gate fail, 2 usage or malformed
// predictions (a tree node under an absent parent), 3 I/O / parity
// refusal / mode unavailable, 4 fingerprint mismatch, 6 forensic run.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"

#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <string>

namespace {
void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_pred_eval --labels P.nospds --predictions PRED.csv --out PREFIX [--mesh OBJ]\n"
                 "       [--required-eta X] [--min-headroom-pct X] [--split-name S] [--allow-unbound-forensics]\n"
                 "       [--hier PATH.hier]   (tree-mode predictions: the label trees of the same views)\n");
}

bool WriteText(const std::string& path, const std::string& text) {
    std::ofstream o(path, std::ios::binary);
    o << text;
    return bool(o);
}
} // namespace

int main(int argc, char** argv) {
    std::string labels, predPath, outPrefix, meshArg, splitName, hierPath;
    bool forensics = false;
    nosp::spatial::PredEvalOptions opts;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto num = [&](float& dst) {
            if (i + 1 >= argc) return false;
            char* end = nullptr;
            dst = std::strtof(argv[++i], &end);
            return end != nullptr && *end == '\0';
        };
        if (a == "--labels" && i + 1 < argc) labels = argv[++i];
        else if (a == "--predictions" && i + 1 < argc) predPath = argv[++i];
        else if (a == "--out" && i + 1 < argc) outPrefix = argv[++i];
        else if (a == "--mesh" && i + 1 < argc) meshArg = argv[++i];
        else if (a == "--split-name" && i + 1 < argc) splitName = argv[++i];
        else if (a == "--hier" && i + 1 < argc) hierPath = argv[++i];
        else if (a == "--required-eta") { if (!num(opts.requiredEta)) { Usage(); return 2; } }
        else if (a == "--min-headroom-pct") { if (!num(opts.minHeadroomPct)) { Usage(); return 2; } }
        else if (a == "--allow-unbound-forensics") forensics = true;
        else { Usage(); return 2; }
    }
    if (labels.empty() || predPath.empty() || outPrefix.empty()) { Usage(); return 2; }

    nosp::spatial::PredictionsCsv csv;
    std::string err;
    if (!nosp::spatial::ReadPredictionsCsvV1(predPath, csv, err)) {
        std::fprintf(stderr, "nosp_pred_eval: %s\n", err.c_str());
        return 3;
    }
    std::string labelsSha;
    if (!nosp::spatial::ComputeFileSha256Hex(labels, labelsSha, &err)) {
        std::fprintf(stderr, "nosp_pred_eval: %s\n", err.c_str());
        return 3;
    }
    bool unbound = false;
    if (csv.evalDatasetSha256 != labelsSha || csv.trainDatasetSha256 != labelsSha) {
        std::fprintf(stderr,
                     "nosp_pred_eval: fingerprint mismatch: labels sha256 %s, CSV eval %s, train %s\n",
                     labelsSha.c_str(), csv.evalDatasetSha256.c_str(), csv.trainDatasetSha256.c_str());
        if (!forensics) return 4;
        unbound = true;
    }

    nosp::spatial::DatasetProvenance prov;
    if (!nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(labels), prov, &err)) {
        std::fprintf(stderr, "nosp_pred_eval: provenance: %s\n", err.c_str());
        return 3;
    }
    const std::string meshPath = meshArg.empty() ? prov.meshPath : meshArg;
    std::string meshSha;
    if (meshPath.empty() || !nosp::spatial::ComputeFileSha256Hex(meshPath, meshSha, &err) || meshSha != prov.meshSha256) {
        std::fprintf(stderr, "nosp_pred_eval: mesh '%s' missing or not the collected bytes (sha %s vs %s)\n",
                     meshPath.c_str(), meshSha.c_str(), prov.meshSha256.c_str());
        return 3;
    }
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
    if (!mesh.ok) {
        std::fprintf(stderr, "nosp_pred_eval: cannot load %s\n", meshPath.c_str());
        return 3;
    }

    std::vector<nosp::spatial::ViewScore> per;
    nosp::spatial::PredEvalReport report;
    if (csv.mode == nosp::spatial::PredictionMode::Tree && hierPath.empty()) {
        std::fprintf(stderr, "nosp_pred_eval: tree-mode predictions need --hier PATH.hier (the label trees)\n");
        return 3;
    }
    const auto status = csv.mode == nosp::spatial::PredictionMode::Tree
        ? nosp::spatial::EvaluateTreePredictions(labels, hierPath, mesh.mesh.triangles, csv, opts, per, report, err)
        : csv.mode == nosp::spatial::PredictionMode::SideBudget
        ? nosp::spatial::EvaluateSideBudgetPredictions(labels, mesh.mesh.triangles, csv, opts, per, report, err)
        : nosp::spatial::EvaluateRootPredictions(labels, mesh.mesh.triangles, csv, opts, per, report, err);
    if (status != nosp::spatial::PredEvalStatus::Ok) {
        std::fprintf(stderr, "nosp_pred_eval: %s\n", err.c_str());
        return status == nosp::spatial::PredEvalStatus::BadPredictions ? 2 : 3;
    }
    if (!WriteText(outPrefix + ".json", nosp::spatial::PredEvalJson(report)) ||
        !WriteText(outPrefix + ".md", nosp::spatial::PredEvalMarkdown(report, splitName)) ||
        !WriteText(outPrefix + "_views.csv", nosp::spatial::PredEvalViewsCsv(per))) {
        std::fprintf(stderr, "nosp_pred_eval: cannot write %s.{json,md,_views.csv}\n", outPrefix.c_str());
        return 3;
    }
    std::printf("nosp_pred_eval: %u views, etaPooled %.6f, costRatio %.6f, %s%s\n", report.views,
                report.etaPooled, report.costRatio, report.gatePassed ? "PASS" : "FAIL",
                unbound ? " (UNBOUND: forensic run, not a verdict)" : "");
    if (unbound) return 6;
    return report.gatePassed ? 0 : 1;
}
