// nosp_headroom_audit -- measure what is learnable in a dataset BEFORE training
// (backlog headroom-ceiling-precheck, plan_headroom_ceiling_precheck.md).
//
//   nosp_headroom_audit --dataset PATH.nospds --out PREFIX
//                       [--min-headroom-pct F] [--seed S]
//
// Writes PREFIX.md (verdict + baseline tables) and PREFIX.csv (one row per
// baseline, then one "cell" row per fixed (axis, t) cell = the cost surface). Reads PATH.provenance.json when present to report the scene
// identity and to compute the spatial-median row from the scene bounds.
//
// Exit codes: 0 LEARNABLE, 5 NOTHING TO LEARN, 2 usage error, 3 I/O failure.
// The pipeline orchestrator stops before training on exit 5 unless the
// override is given AND recorded.

#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/DepthPlaneAudit.hpp"
#include "nosp/spatial/DepthPlaneDatasetFile.hpp"
#include "nosp/spatial/HeadroomAudit.hpp"

#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

using namespace nosp::spatial;

namespace {

constexpr int kExitLearnable = 0;
constexpr int kExitUsage = 2;
constexpr int kExitIo = 3;
constexpr int kExitNothingToLearn = 5;

void PrintUsage() {
    std::cerr << "usage: nosp_headroom_audit --dataset PATH.nospds --out PREFIX\n"
                 "                           [--min-headroom-pct F] [--seed S]\n"
                 "                           [--group-by-radius]\n"
                 "  writes PREFIX.md and PREFIX.csv\n"
                 "  --group-by-radius  also break the audit down per camera-distance shell\n"
                 "                     (multi-distance-orbit-sampling.md); requires provenance\n"
                 "exit codes: 0 LEARNABLE, 5 NOTHING TO LEARN, 2 usage, 3 I/O\n";
}

std::string Fx(double v, int p) {
    std::ostringstream ss;
    ss << std::fixed << std::setprecision(p) << v;
    return ss.str();
}

/// `nosp_headroom_audit --depthplane` -- the depth-BUDGET audit for a `.nospdp`
/// dataset (idea 08, Model 3). See DepthPlaneAudit.hpp for what it measures and,
/// importantly, for the row it deliberately does NOT report.
///
/// Same exit-code contract as the flat audit so the pipeline orchestrator needs
/// no special case: 0 LEARNABLE, 5 NOTHING TO LEARN, 2 usage, 3 I/O.
/// Writes PREFIX.md (human) and PREFIX.json (machine, so the flow reads the gate
/// verdict instead of regex-scraping markdown).
int RunDepthPlaneAudit(int argc, char** argv) {
    std::string dataset, out;
    AuditConfig cfg;
    bool groupByRadius = false;

    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&]() -> const char* { return (i + 1 < argc) ? argv[++i] : nullptr; };
        if (a == "--depthplane") { continue; }
        else if (a == "--dataset") { const char* v = next(); if (!v) { PrintUsage(); return kExitUsage; } dataset = v; }
        else if (a == "--out") { const char* v = next(); if (!v) { PrintUsage(); return kExitUsage; } out = v; }
        else if (a == "--group-by-radius") { groupByRadius = true; }
        else if (a == "--min-headroom-pct") {
            const char* v = next();
            char* end = nullptr;
            const double d = v ? std::strtod(v, &end) : 0.0;
            if (!v || end == v || *end != '\0' || !(d >= 0.0)) { PrintUsage(); return kExitUsage; }
            cfg.minHeadroomPct = float(d);
        } else if (a == "--seed") {
            const char* v = next();
            char* end = nullptr;
            const unsigned long long s = v ? std::strtoull(v, &end, 10) : 0ull;
            if (!v || end == v || *end != '\0') { PrintUsage(); return kExitUsage; }
            cfg.randomSeed = s;
        } else {
            std::cerr << "nosp_headroom_audit --depthplane: unknown argument " << a << "\n";
            PrintUsage();
            return kExitUsage;
        }
    }
    if (dataset.empty() || out.empty()) {
        std::cerr << "nosp_headroom_audit --depthplane: --dataset and --out are required\n";
        PrintUsage();
        return kExitUsage;
    }

    DepthPlaneHeader header{};
    std::vector<DepthPlaneRecord> records;
    std::string readError;
    if (!DepthPlaneDatasetFile::Read(dataset, header, records, &readError)) {
        std::cerr << "nosp_headroom_audit --depthplane: dataset refused: " << readError << "\n"
                  << "nosp_headroom_audit --depthplane: file: " << dataset << "\n";
        return kExitIo;
    }

    const DepthPlaneAuditReport rep = AuditDepthPlanes(records, cfg, groupByRadius);

    const std::string md = FormatDepthPlaneAuditMarkdown(rep);
    std::ofstream mdOut(out + ".md", std::ios::trunc);
    if (!mdOut.is_open()) {
        std::cerr << "nosp_headroom_audit --depthplane: cannot write " << out << ".md\n";
        return kExitIo;
    }
    mdOut << md;
    mdOut.close();

    std::ofstream jsonOut(out + ".json", std::ios::trunc);
    if (!jsonOut.is_open()) {
        std::cerr << "nosp_headroom_audit --depthplane: cannot write " << out << ".json\n";
        return kExitIo;
    }
    jsonOut << FormatDepthPlaneAuditJson(rep);
    jsonOut.close();

    std::cout << md;
    std::cout << "\nnosp_headroom_audit --depthplane: " << (rep.gatePassed ? "LEARNABLE" : "NOTHING TO LEARN")
              << " -> " << out << ".md / " << out << ".json\n";
    return rep.gatePassed ? kExitLearnable : kExitNothingToLearn;
}

} // namespace

int main(int argc, char** argv) {
    // `--depthplane` selects the depth-BUDGET audit (idea 08, Model 3) and is
    // handled before any of the flat path's state is touched, so the flat audit's
    // behaviour is bit-identical with or without this branch present.
    for (int i = 1; i < argc; ++i) {
        if (std::string(argv[i]) == "--depthplane") return RunDepthPlaneAudit(argc, argv);
    }

    std::string dataset, out;
    AuditConfig cfg;
    bool groupByRadius = false;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&]() -> const char* { return (i + 1 < argc) ? argv[++i] : nullptr; };
        if (a == "--dataset") { const char* v = next(); if (!v) { PrintUsage(); return kExitUsage; } dataset = v; }
        else if (a == "--out") { const char* v = next(); if (!v) { PrintUsage(); return kExitUsage; } out = v; }
        else if (a == "--group-by-radius") { groupByRadius = true; }
        else if (a == "--min-headroom-pct") {
            const char* v = next();
            char* end = nullptr;
            const double d = v ? std::strtod(v, &end) : 0.0;
            if (!v || end == v || *end != '\0' || !(d >= 0.0)) { PrintUsage(); return kExitUsage; }
            cfg.minHeadroomPct = float(d);
        } else if (a == "--seed") {
            const char* v = next();
            char* end = nullptr;
            if (!v || *v == '-') { PrintUsage(); return kExitUsage; }
            cfg.randomSeed = std::strtoull(v, &end, 10);
            if (end == v || *end != '\0') { PrintUsage(); return kExitUsage; }
        } else { PrintUsage(); return kExitUsage; }
    }
    if (dataset.empty() || out.empty()) { PrintUsage(); return kExitUsage; }

    DatasetHeader header{};
    std::vector<DatasetRecord> records;
    std::string err;
    if (!DatasetFile::Read(dataset, header, records, &err)) {
        std::cerr << "nosp_headroom_audit: dataset refused: " << err << "\n";
        return kExitIo;
    }

    DatasetProvenance prov;
    std::string perr;
    const bool haveProv = ReadProvenance(ProvenancePathFor(dataset), prov, &perr);
    std::string datasetSha;
    (void)ComputeFileSha256Hex(dataset, datasetSha, nullptr);

    const AuditReport rep = AuditHeadroom(records, cfg, haveProv ? &prov.sceneBounds : nullptr);

    std::ostringstream md;
    md << "# Headroom Audit\n\n";
    md << "**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)\n\n";
    md << "| Input | Value |\n|---|---|\n";
    md << "| dataset | `" << dataset << "` |\n";
    md << "| dataset SHA-256 | `" << datasetSha << "` |\n";
    md << "| records | " << records.size() << " (schema v" << header.version << ", CRC32 0x"
       << std::hex << std::uppercase << std::setw(8) << std::setfill('0') << header.payloadCrc32
       << std::dec << std::nouppercase << std::setfill(' ') << ") |\n";
    if (haveProv) {
        md << "| scene source | " << prov.sceneSource << " |\n";
        md << "| mesh SHA-256 | `" << (prov.meshSha256.empty() ? "(in-memory scene)" : prov.meshSha256) << "` |\n";
        md << "| triangles | " << prov.triangleCount << " |\n";
    } else {
        md << "| provenance | **absent** (" << perr << "): scene identity unknown, spatial-median row omitted |\n";
    }
    md << "| command | `nosp_headroom_audit --dataset " << dataset << " --out " << out
       << " --min-headroom-pct " << Fx(cfg.minHeadroomPct, 3) << " --seed " << cfg.randomSeed
       << (groupByRadius ? " --group-by-radius" : "") << "` |\n\n";
    md << FormatAuditMarkdown(rep);

    if (groupByRadius) {
        if (!haveProv) {
            md << "## Per-distance breakdown\n\n**skipped**: --group-by-radius requires the "
                  "provenance sidecar (for scene bounds / center), which is absent (" << perr << ").\n\n";
            std::cerr << "nosp_headroom_audit: --group-by-radius requires provenance; skipping breakdown\n";
        } else {
            const Vector3 center = {
                (prov.sceneBounds.min.x + prov.sceneBounds.max.x) * 0.5f,
                (prov.sceneBounds.min.y + prov.sceneBounds.max.y) * 0.5f,
                (prov.sceneBounds.min.z + prov.sceneBounds.max.z) * 0.5f
            };
            const auto groups = GroupByRadius(records, center, cfg, &prov.sceneBounds);
            md << FormatRadiusGroupsMarkdown(groups, rep);
        }
    }

    {
        std::ofstream f(out + ".md", std::ios::trunc);
        if (!f) { std::cerr << "nosp_headroom_audit: cannot write " << out << ".md\n"; return kExitIo; }
        f << md.str();
    }
    {
        std::ofstream f(out + ".csv", std::ios::trunc);
        if (!f) { std::cerr << "nosp_headroom_audit: cannot write " << out << ".csv\n"; return kExitIo; }
        f << "row,axis,t,n,non_finite,mean,median,p10,p90,beats_sah_pct,beats_sah_by1_pct\n";
        auto line = [&](const std::string& name, int axis, double t, const RatioStats& s) {
            f << name << "," << axis << "," << Fx(t, 2) << "," << s.n << "," << s.nonFinite << ","
              << Fx(s.mean, 6) << "," << Fx(s.median, 6) << "," << Fx(s.p10, 6) << ","
              << Fx(s.p90, 6) << "," << Fx(s.beatsSahPct, 3) << "," << Fx(s.beatsSahBy1PctPct, 3) << "\n";
        };
        line("oracle", -1, -1.0, rep.oracle);
        if (rep.bestConstant.valid) line("best_constant", rep.bestConstant.axis, rep.bestConstant.t, rep.bestConstant.stats);
        if (rep.spatialMedian.valid) line("spatial_median", rep.spatialMedian.axis, 0.5, rep.spatialMedian.stats);
        line("random", -1, -1.0, rep.random);
        // Fixed-cell cost surface (M2 re-scope cost-surface table): one row per cell.
        for (const CellRow& c : FixedCellProfile(records)) line("cell", c.axis, c.t, c.stats);
    }

    std::cout << "nosp_headroom_audit: " << records.size() << " views, oracle " << Fx(rep.oracle.mean, 5)
              << " x SAH, best constant "
              << (rep.bestConstant.valid ? Fx(rep.bestConstant.stats.mean, 5) : std::string("n/a"))
              << " x SAH, random " << Fx(rep.random.mean, 5) << " x SAH\n"
              << "VERDICT: " << (rep.learnable ? "LEARNABLE" : "NOTHING TO LEARN") << " -- "
              << rep.verdictReason << "\n"
              << "report: " << out << ".md / " << out << ".csv\n";
    return rep.learnable ? kExitLearnable : kExitNothingToLearn;
}
