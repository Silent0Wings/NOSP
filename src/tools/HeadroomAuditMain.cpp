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
#include "nosp/spatial/HeadroomAuditStats.hpp"
#ifdef NOSP_HEADROOM_AUDIT_WITH_MESH
#include "nosp/render/MeshAsset.hpp"
#endif

#include <cmath>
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
                 "                           [--group-by radius|radius-decade|file] [--datasets A,B,..]\n"
                 "                           [--ci] [--ci-samples B] [--ci-seed S] [--transfer-regret]\n"
                 "                           [--framing] [--mesh PATH.obj]\n"
                 "  writes PREFIX.md and PREFIX.csv (opt-in stats add PREFIX_groups.csv etc.)\n"
                 "  --group-by-radius  also break the audit down per camera-distance shell\n"
                 "                     (multi-distance-orbit-sampling.md); requires provenance\n"
                 "exit codes: 0 LEARNABLE, 5 NOTHING TO LEARN, 2 usage, 3 I/O\n";
}

std::string Fx(double v, int p) {
    std::ostringstream ss;
    ss << std::fixed << std::setprecision(p) << v;
    return ss.str();
}


std::vector<std::string> SplitCsv(const std::string& s) {
    std::vector<std::string> out;
    std::string cur;
    for (char c : s) {
        if (c == ',') { if (!cur.empty()) out.push_back(cur); cur.clear(); }
        else cur += c;
    }
    if (!cur.empty()) out.push_back(cur);
    return out;
}

std::string Pct(double v) { return Fx(v, 3) + " %"; }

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
    // Opt-in statistics (all off by default: default md/csv/stdout are unchanged).
    std::string groupKey;                 // "" | "radius-decade" | "file"
    std::vector<std::string> extraDatasets;
    bool wantCi = false, wantRegret = false, wantFraming = false;
    BootstrapConfig boot;                 // B = 2000, seed 1337
    std::string meshOverride;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&]() -> const char* { return (i + 1 < argc) ? argv[++i] : nullptr; };
        if (a == "--group-by") {
            const char* v = next();
            const std::string k = v ? v : "";
            if (k == "radius") groupByRadius = true;
            else if (k == "radius-decade" || k == "file") groupKey = k;
            else { PrintUsage(); return kExitUsage; }
        }
        else if (a == "--datasets") { const char* v = next(); if (!v) { PrintUsage(); return kExitUsage; } extraDatasets = SplitCsv(v); }
        else if (a == "--ci") { wantCi = true; }
        else if (a == "--transfer-regret") { wantRegret = true; }
        else if (a == "--framing") { wantFraming = true; }
        else if (a == "--mesh") { const char* v = next(); if (!v) { PrintUsage(); return kExitUsage; } meshOverride = v; }
        else if (a == "--ci-samples") {
            const char* v = next(); char* end = nullptr;
            const unsigned long long b = v ? std::strtoull(v, &end, 10) : 0ull;
            if (!v || end == v || *end != '\0' || b == 0) { PrintUsage(); return kExitUsage; }
            boot.samples = std::size_t(b); wantCi = true;
        }
        else if (a == "--ci-seed") {
            const char* v = next(); char* end = nullptr;
            if (!v || *v == '-') { PrintUsage(); return kExitUsage; }
            boot.seed = std::strtoull(v, &end, 10);
            if (end == v || *end != '\0') { PrintUsage(); return kExitUsage; }
            wantCi = true;
        }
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
            if (!v || *v == '-') { PrintUsage(); return kExitUsage; }
            cfg.randomSeed = std::strtoull(v, &end, 10);
            if (end == v || *end != '\0') { PrintUsage(); return kExitUsage; }
        } else { PrintUsage(); return kExitUsage; }
    }
    if (dataset.empty() && !extraDatasets.empty()) dataset = extraDatasets.front();
    if (dataset.empty() || out.empty()) { PrintUsage(); return kExitUsage; }
    if (groupKey == "file" && extraDatasets.empty()) {
        std::cerr << "nosp_headroom_audit: --group-by file requires --datasets A,B,...\n";
        return kExitUsage;
    }
    const bool wantStats = !groupKey.empty() || wantCi || wantRegret || wantFraming;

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
       << (groupByRadius ? " --group-by-radius" : "");
    if (!groupKey.empty()) md << " --group-by " << groupKey;
    if (!extraDatasets.empty()) { md << " --datasets "; for (size_t i = 0; i < extraDatasets.size(); ++i) md << (i ? "," : "") << extraDatasets[i]; }
    if (wantCi) md << " --ci --ci-samples " << boot.samples << " --ci-seed " << boot.seed;
    if (wantRegret) md << " --transfer-regret";
    if (wantFraming) md << " --framing";
    if (!meshOverride.empty()) md << " --mesh " << meshOverride;
    md << "` |\n\n";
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


    // ---- Opt-in statistics (nothing below runs without a flag) ----------------
    std::string groupsCsv, regretCsv, framingCsv;
    if (wantStats) {
        const BoundingBox* bounds = haveProv ? &prov.sceneBounds : nullptr;
        Vector3 center = { 0.0f, 0.0f, 0.0f };
        if (haveProv) {
            center = { (prov.sceneBounds.min.x + prov.sceneBounds.max.x) * 0.5f,
                       (prov.sceneBounds.min.y + prov.sceneBounds.max.y) * 0.5f,
                       (prov.sceneBounds.min.z + prov.sceneBounds.max.z) * 0.5f };
        }
        std::vector<RecordGroup> groups;
        std::string groupNote;
        // Framing camera per group. FramingPerView models a roll-0, pan-0 orbit
        // aimed at the scene centre, so a group whose provenance has roll or pan
        // gets no phi (and says why) instead of a phi for a camera it never used;
        // fovy and aspect come from each file's OWN provenance under --group-by file.
        struct FramingCam { double fovy = 45.0; double aspect = 1.0; std::string skip; };
        const auto camFrom = [](bool have, const DatasetProvenance& p) {
            FramingCam c;
            if (!have) { c.skip = "no provenance sidecar"; return c; }
            if (p.orbitFovyDeg > 0.0f) c.fovy = double(p.orbitFovyDeg);
            if (p.aspectRatio > 0.0f) c.aspect = double(p.aspectRatio);
            if (p.orbitTargetOffsetFrac != 0.0f || p.orbitRollDeg != 0.0f)
                c.skip = "roll / pan dataset (phi models a roll-0, pan-0 orbit only)";
            return c;
        };
        const FramingCam primaryCam = camFrom(haveProv, prov);
        std::vector<FramingCam> groupCams;
        if (groupKey == "file") {
            for (const std::string& path : extraDatasets) {
                DatasetHeader h2{};
                RecordGroup g;
                std::string e2;
                if (!DatasetFile::Read(path, h2, g.records, &e2)) {
                    std::cerr << "nosp_headroom_audit: dataset refused: " << path << ": " << e2 << "\n";
                    return kExitIo;
                }
                g.label = path;
                g.key = double(groups.size());
                groups.push_back(std::move(g));
                DatasetProvenance p2;
                std::string pe2;
                const bool have2 = ReadProvenance(ProvenancePathFor(path), p2, &pe2);
                groupCams.push_back(camFrom(have2, p2));
            }
        } else if (groupKey == "radius-decade") {
            if (!haveProv) groupNote = "--group-by radius-decade requires the provenance sidecar (scene centre); skipped";
            else groups = PartitionByRadiusDecade(records, center,
                                                  prov.orbitRadiusEffective > 0.0f ? double(prov.orbitRadiusEffective) : 1.0);
        } else if (groupByRadius || wantRegret) {
            if (!haveProv) groupNote = "radius grouping requires the provenance sidecar (scene centre); skipped";
            else groups = PartitionByRadius(records, center);
        }
        if (!groupNote.empty()) std::cerr << "nosp_headroom_audit: " << groupNote << "\n";

        // Framing: triangle centroids from the mesh (needs MeshAsset in the target).
        std::vector<Vector3> centroids;
        std::string framingNote;
        if (wantFraming) {
#ifdef NOSP_HEADROOM_AUDIT_WITH_MESH
            const std::string meshPath = !meshOverride.empty() ? meshOverride : (haveProv ? prov.meshPath : std::string());
            if (!haveProv) framingNote = "--framing requires the provenance sidecar (scene centre, fovy, aspect)";
            else if (meshPath.empty()) framingNote = "--framing: no mesh path (in-memory scene); pass --mesh PATH.obj";
            else {
                const auto mesh = nosp::render::LoadObjMesh(meshPath);
                if (!mesh.ok) framingNote = "--framing: cannot load mesh " + meshPath;
                else for (const auto& t : mesh.mesh.triangles)
                    centroids.push_back({ (t.v0.x + t.v1.x + t.v2.x) / 3.0f, (t.v0.y + t.v1.y + t.v2.y) / 3.0f,
                                          (t.v0.z + t.v1.z + t.v2.z) / 3.0f });
            }
#else
            framingNote = "--framing: this build has no mesh loader (compile with NOSP_HEADROOM_AUDIT_WITH_MESH and src/render/MeshAsset.cpp)";
#endif
            if (!framingNote.empty()) std::cerr << "nosp_headroom_audit: " << framingNote << "\n";
        }
        const bool framingOk = wantFraming && framingNote.empty() && !centroids.empty();

        md << "\n## Opt-in statistics\n\n";
        if (!groupNote.empty()) md << "**" << groupNote << "**\n\n";
        if (wantFraming && !framingNote.empty()) md << "**" << framingNote << "**\n\n";

        struct Row { std::string label; double key; AuditReport rep; GainCI ci; FramingStats fs; bool haveFs; };
        std::vector<Row> rows;
        std::string framingSkips;
        auto makeRow = [&](const std::string& label, double key, const std::vector<DatasetRecord>& recs,
                           const FramingCam& cam) {
            Row r{ label, key, AuditHeadroom(recs, cfg, bounds), GainCI{}, FramingStats{}, false };
            if (wantCi) r.ci = BootstrapGainCI(recs, cfg, boot);
            if (framingOk && !cam.skip.empty()) framingSkips += "- " + label + ": " + cam.skip + "\n";
            if (framingOk && cam.skip.empty()) {
                const auto phi = FramingPerView(recs, centroids, center, cam.fovy, cam.aspect);
                r.fs = SummarizeFraming(phi);
                r.haveFs = true;
                for (size_t v = 0; v < phi.size(); ++v)
                    framingCsv += "\"" + label + "\"," + std::to_string(recs[v].pose.viewpointId) + "," + Fx(phi[v], 6) + "\n";
            }
            rows.push_back(std::move(r));
        };
        if (groupKey != "file") makeRow("pooled", 0.0, records, primaryCam);
        for (size_t gi = 0; gi < groups.size(); ++gi)
            makeRow(groups[gi].label, groups[gi].key, groups[gi].records,
                    gi < groupCams.size() ? groupCams[gi] : primaryCam);

        md << "Grouping: " << (groupKey.empty() ? (groups.empty() ? "none (pooled only)" : "radius") : groupKey)
           << "; verdict columns: `point` = AuditHeadroom's rule, `CI verdict` = bootstrap lower bound >= threshold"
           << (wantCi ? " (B=" + std::to_string(boot.samples) + ", seed " + std::to_string(boot.seed) +
                        "; best constant re-selected per resample; gain = oracle vs best constant, % of C_SAH)" : "")
           << ".\n\n";
        md << "| group | views | oracle x SAH | gain vs best const | CI 95 % | point | CI verdict | phi mean | phi P10 | phi min |\n"
              "|---|---:|---:|---:|---|---|---|---:|---:|---:|\n";
        groupsCsv = "group,key,views,oracle_mean,gain_vs_sah_pct,gain_vs_const_pct,ci_low_pct,ci_high_pct,"
                    "learnable_point,learnable_ci,phi_mean,phi_p10,phi_min\n";
        for (const Row& r : rows) {
            md << "| " << r.label << " | " << r.rep.views << " | " << Fx(r.rep.oracle.mean, 5) << " | "
               << Pct(r.rep.oracleGainVsConstPct) << " | "
               << (r.ci.valid ? "[" + Fx(r.ci.ciLowPct, 3) + ", " + Fx(r.ci.ciHighPct, 3) + "] %" : std::string("-")) << " | "
               << (r.rep.learnable ? "LEARNABLE" : "nothing") << " | "
               << (r.ci.valid ? (r.ci.learnableByCi ? "LEARNABLE" : "not shown") : "-") << " | "
               << (r.haveFs ? Fx(r.fs.mean, 4) : std::string("-")) << " | "
               << (r.haveFs ? Fx(r.fs.p10, 4) : std::string("-")) << " | "
               << (r.haveFs ? Fx(r.fs.min, 4) : std::string("-")) << " |\n";
            groupsCsv += "\"" + r.label + "\"," + Fx(r.key, 6) + "," + std::to_string(r.rep.views) + "," +
                         Fx(r.rep.oracle.mean, 6) + "," + Fx(r.rep.oracleGainVsSahPct, 4) + "," +
                         Fx(r.rep.oracleGainVsConstPct, 4) + "," +
                         (r.ci.valid ? Fx(r.ci.ciLowPct, 4) : std::string()) + "," +
                         (r.ci.valid ? Fx(r.ci.ciHighPct, 4) : std::string()) + "," +
                         (r.rep.learnable ? "1" : "0") + "," +
                         (r.ci.valid ? (r.ci.learnableByCi ? "1" : "0") : "") + "," +
                         (r.haveFs ? Fx(r.fs.mean, 6) : std::string()) + "," +
                         (r.haveFs ? Fx(r.fs.p10, 6) : std::string()) + "," +
                         (r.haveFs ? Fx(r.fs.min, 6) : std::string()) + "\n";
        }
        md << "\n";
        if (framingOk) {
            md << "phi = share of triangle centroids inside the view frustum (eye = pose, aim = scene centre, world-up; "
                  "fovy and aspect from each group's own provenance); no occlusion, no near/far.\n\n";
            if (!framingSkips.empty()) md << "phi not computed for:\n" << framingSkips << "\n";
        }

        if (wantRegret) {
            if (groups.size() < 2) {
                md << "**transfer regret skipped**: needs >= 2 groups (use --group-by radius|radius-decade|file).\n\n";
            } else {
                const TransferRegret tr = ComputeTransferRegret(groups);
                const size_t G = groups.size();
                md << "### Transfer regret rho_AB = mean_v[C(cell*_A(v)|B,v) / C(cell*_B(v)|B,v)] - 1\n\n"
                      "Row A = whose per-view best cell is applied, column B = whose view/costs it is applied to. "
                      "0 means the choice transfers. Views paired by viewpointId rank (equal group sizes required; "
                      "NaN = not pairable). Best-cell agreement % is tie-sensitive and is not an information measure.\n\n| A \\ B |";
                for (size_t b = 0; b < G; ++b) md << " " << b << " |";
                md << "\n|---|";
                for (size_t b = 0; b < G; ++b) md << "---:|";
                md << "\n";
                regretCsv = "a,b,rho,n,dropped\n";
                for (size_t a = 0; a < G; ++a) {
                    md << "| " << a << " (" << groups[a].label << ") |";
                    for (size_t b = 0; b < G; ++b) {
                        const double v = tr.matrix[a * G + b];
                        md << " " << (std::isnan(v) ? std::string("NaN") : Fx(v, 5)) << " |";
                        regretCsv += std::to_string(a) + "," + std::to_string(b) + "," +
                                     (std::isnan(v) ? std::string("nan") : Fx(v, 8)) + "," +
                                     std::to_string(tr.n[a * G + b]) + "," + std::to_string(tr.dropped[a * G + b]) + "\n";
                    }
                    md << "\n";
                }
                md << "\n";
            }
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

    if (wantStats) {
        auto dump = [&](const char* suffix, const std::string& body) {
            if (body.empty()) return true;
            std::ofstream f(out + suffix, std::ios::trunc);
            if (!f) { std::cerr << "nosp_headroom_audit: cannot write " << out << suffix << "\n"; return false; }
            f << body;
            return true;
        };
        if (!dump("_groups.csv", groupsCsv)) return kExitIo;
        if (!dump("_regret.csv", regretCsv)) return kExitIo;
        if (!framingCsv.empty() && !dump("_framing.csv", "group,viewpoint_id,phi\n" + framingCsv)) return kExitIo;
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
