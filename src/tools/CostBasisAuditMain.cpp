// nosp_cost_basis_audit -- proxy cost vs wall-clock traversal per split family
// (headroom-cost-basis-audit `wall-clock-correlation`; plan_headroom_cost_basis_audit.md).
//
//   nosp_cost_basis_audit --dataset PATH.nospds --out PREFIX
//       [--pairs N (200 per family)] [--repeats R (50)] [--warmup W (20)] [--seed S (1337)]
//       [--families a,b,...] [--allow-battery]
//   nosp_cost_basis_audit --smoke-views V --out PREFIX [...]   small check, never reportable
//   nosp_cost_basis_audit --dataset PATH.nospds --reprice OUT.nospds --ci-over-ct R
//       [--reprice-records K (all)]    re-price the dataset under fitted weights for
//                                      `verdict-sensitivity` (153 builds per record)
//
// Writes PREFIX.csv (one row per pair) and PREFIX.md (correlations, fitted Ci/Ct, pairs
// per headroom band). The .md's first line says whether it may be cited.
//
// Exit codes: 0 OK; 2 usage or input error; 3 on battery without --allow-battery.

#include "CostBasisAudit.hpp"
#include "PowerStatus.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetVerifier.hpp"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <span>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

int Usage() {
    std::cerr << "usage: nosp_cost_basis_audit (--dataset PATH.nospds | --smoke-views V) --out PREFIX\n"
                 "         [--pairs N (200 per family)] [--repeats R (50)] [--warmup W (20)] [--seed S (1337)]\n"
                 "         [--rays M (64, smoke only; a dataset uses its own)] [--families a,b,...] [--allow-battery]\n"
                 "       nosp_cost_basis_audit --dataset PATH.nospds --reprice OUT.nospds --ci-over-ct R\n"
                 "         [--reprice-records K (all)]\n"
                 "exit codes: 0 OK, 2 usage or input error, 3 on battery without --allow-battery\n";
    return 2;
}

bool WriteText(const std::filesystem::path& path, const std::string& text) {
    std::error_code ec;
    if (path.has_parent_path()) std::filesystem::create_directories(path.parent_path(), ec);
    std::ofstream o(path, std::ios::binary);
    o << text;
    return static_cast<bool>(o);
}

} // namespace

int main(int argc, char** argv) {
    std::string dataset, out, repriceOut;
    std::uint32_t smokeViews = 0;
    std::uint64_t repriceRecords = 0;
    float ciOverCt = 0.0f;
    bool allowBattery = false;
    nosp::tools::AuditOptions opts;
    try {
        for (int i = 1; i < argc; ++i) {
            const std::string a = argv[i];
            const auto next = [&]() -> std::string {
                if (i + 1 >= argc) throw std::invalid_argument(a);
                return argv[++i];
            };
            if (a == "--dataset") dataset = next();
            else if (a == "--out") out = next();
            else if (a == "--reprice") repriceOut = next();
            else if (a == "--smoke-views") smokeViews = static_cast<std::uint32_t>(std::stoul(next()));
            else if (a == "--pairs") opts.pairsPerFamily = static_cast<std::uint32_t>(std::stoul(next()));
            else if (a == "--repeats") opts.repeats = static_cast<std::uint32_t>(std::stoul(next()));
            else if (a == "--warmup") opts.warmup = static_cast<std::uint32_t>(std::stoul(next()));
            else if (a == "--seed") opts.seed = std::stoull(next());
            else if (a == "--rays") opts.rayGrid = static_cast<std::uint32_t>(std::stoul(next()));
            else if (a == "--ci-over-ct") ciOverCt = std::stof(next());
            else if (a == "--reprice-records") repriceRecords = std::stoull(next());
            else if (a == "--allow-battery") allowBattery = true;
            else if (a == "--families") {
                opts.families.clear();
                std::stringstream list(next());
                for (std::string name; std::getline(list, name, ',');) opts.families.push_back(name);
            } else {
                std::cerr << "unknown argument '" << a << "'\n";
                return Usage();
            }
        }
    } catch (const std::exception&) {
        return Usage();
    }

    const bool reprice = !repriceOut.empty();
    if (reprice ? dataset.empty() : (dataset.empty() == (smokeViews == 0) || out.empty())) return Usage();
    if (!reprice && opts.repeats == 0) {
        std::cerr << "--repeats must be at least 1: no correlation without timing\n";
        return 2;
    }
    if (!reprice && opts.pairsPerFamily == 0) {
        std::cerr << "--pairs must be at least 1\n";
        return 2;
    }
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadBunnyMesh();
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::cerr << "cannot load the canonical bunny; run from inside the repository\n";
        return 2;
    }
    const std::vector<nosp::spatial::Triangle>& tris = mesh.mesh.triangles;

    // --- views --------------------------------------------------------------------
    nosp::spatial::LoadedDataset loaded;
    std::vector<nosp::tools::AuditView> views;
    if (!dataset.empty()) {
        std::string err;
        if (nosp::spatial::LoadDatasetForReplay(dataset, tris, loaded, err) != nosp::spatial::DatasetVerifyStatus::Ok) {
            std::cerr << dataset << ": " << err << "\n";
            return 2;
        }
        opts.evalCfg = loaded.evalCfg;
        opts.rayGrid = loaded.provenance.rayGrid;
        opts.aspectRatio = loaded.provenance.aspectRatio;
        views.reserve(loaded.records.size());
        for (std::uint32_t i = 0; i < loaded.records.size(); ++i) {
            nosp::tools::AuditView view;
            view.camera = loaded.poses[i].camera;
            view.headroomPct = loaded.records[i].headroomPct;
            view.band = nosp::tools::HeadroomBand(view.headroomPct);
            view.recordIndex = i;
            view.storedAxisCosts = loaded.records[i].costVector;
            views.push_back(view);
        }
    } else {
        nosp::camera::OrbitParams orbit;
        orbit.count = static_cast<int>(smokeViews);
        for (const nosp::camera::OrbitPose& pose : nosp::camera::OrbitRig::Generate(mesh.mesh.bounds, orbit)) {
            nosp::tools::AuditView view;
            view.camera = pose.camera;
            view.headroomPct = std::numeric_limits<float>::quiet_NaN();
            view.recordIndex = static_cast<std::uint32_t>(views.size());
            views.push_back(view);
        }
    }

    // --- verdict-sensitivity input ------------------------------------------------
    if (reprice) {
        const std::size_t count = repriceRecords == 0 ? views.size()
                                                      : std::min<std::size_t>(views.size(), repriceRecords);
        std::vector<nosp::spatial::DatasetRecord> repriced;
        std::string err;
        if (!nosp::tools::RepriceRecords(tris, std::span<const nosp::tools::AuditView>(views).first(count),
                                         std::span<const nosp::spatial::DatasetRecord>(loaded.records).first(count),
                                         opts, ciOverCt, repriced, err)) {
            std::cerr << err << "\n";
            return 2;
        }
        if (!nosp::spatial::DatasetFile::Write(repriceOut, repriced, 1.0f, ciOverCt)) {
            std::cerr << "cannot write " << repriceOut << "\n";
            return 2;
        }
        std::printf("repriced %zu records as Ct = 1, Ci = %.4f -> %s\n", repriced.size(), double(ciOverCt),
                    repriceOut.c_str());
        return 0;
    }

    // --- the timing run -----------------------------------------------------------
    nosp::tools::ReportContext ctx;
    ctx.fromDataset = !dataset.empty();
    ctx.source = ctx.fromDataset ? dataset : "--smoke-views " + std::to_string(smokeViews);
    ctx.powerAtStart = nosp::tools::AcLineStatus();
    if (ctx.powerAtStart != 1 && !allowBattery) {
        std::cerr << "power: " << (ctx.powerAtStart == 0 ? "on battery" : "unknown")
                  << " -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n";
        return 3;
    }
    const auto t0 = std::chrono::steady_clock::now();
    const nosp::tools::AuditRun run = nosp::tools::RunCostBasisAudit(tris, views, opts);
    ctx.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    ctx.powerAtEnd = nosp::tools::AcLineStatus();

    if (!WriteText(out + ".csv", nosp::tools::AuditCsv(run)) ||
        !WriteText(out + ".md", nosp::tools::AuditMarkdown(run, opts, ctx))) {
        std::cerr << "cannot write " << out << ".csv / .md\n";
        return 2;
    }
    const std::vector<std::string> reasons = nosp::tools::NotReportableReasons(run, opts, ctx);
    std::printf("nosp_cost_basis_audit: %zu pairs, %.1f s, %s -> %s.md\n", run.samples.size(), ctx.seconds,
                reasons.empty() ? "reportable" : "NOT REPORTABLE", out.c_str());
    return 0;
}
