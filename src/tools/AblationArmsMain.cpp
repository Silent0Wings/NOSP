// nosp_ablation_arms -- the model-free geometry arms of `ablation-study-matrix`.
//
//   nosp_ablation_arms ray-grid     --out PREFIX [--grids 16,32,64] [--path all|...] [--frames N=60] [--stride S=10]
//                                   [--mesh OBJ] [--resamples R=2000]
//   nosp_ablation_arms orientation  --out PREFIX [--rays M=32] [--path ...] [--frames N] [--stride S] [--mesh OBJ]
//   nosp_ablation_arms stabilizer   --out PREFIX [--rays M=32] [--path ...] [--frames N=300] [--hz 60]
//                                   [--stab-k K] [--stab-margin X] [--stab-alpha A] [--stab-deadband D]
//                                   [--max-rebuilds R/s] [--mesh OBJ]
//
// Writes PREFIX.md (the report) and PREFIX.csv (per pose / frame, deterministic). See
// include/nosp/neural/AblationArms.hpp for what each arm does and does not measure.
// Exit codes: 0 ok, 3 usage / mesh / I/O.

#include "nosp/neural/AblationArms.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <cstdio>
#include <cstdlib>
#include <exception>
#include <fstream>
#include <string>
#include <vector>

namespace {
void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_ablation_arms ray-grid|orientation|stabilizer --out PREFIX [--path all|static|slow_orbit|"
                 "fast_orbit|jitter|revisit|teleport]\n"
                 "       [--frames N] [--stride S] [--mesh OBJ] [--resamples R]\n"
                 "       ray-grid:    [--grids 16,32,64]\n"
                 "       orientation: [--rays M]\n"
                 "       stabilizer:  [--rays M] [--hz HZ] [--stab-k K] [--stab-margin X] [--stab-alpha A] [--stab-deadband D] "
                 "[--max-rebuilds N]\n");
}

bool WriteText(const std::string& path, const std::string& text) {
    std::ofstream o(path, std::ios::binary);
    o << text;
    return bool(o);
}

bool ParseGrids(const std::string& s, std::vector<std::uint32_t>& out) {
    out.clear();
    std::size_t pos = 0;
    while (pos <= s.size()) {
        const std::size_t comma = s.find(',', pos);
        const std::string tok = s.substr(pos, comma == std::string::npos ? std::string::npos : comma - pos);
        char* end = nullptr;
        const unsigned long v = std::strtoul(tok.c_str(), &end, 10);
        if (tok.empty() || *end != '\0' || v == 0 || v > 256) return false;
        if (!out.empty() && v <= out.back()) return false; // strictly ascending; the last is the reference
        out.push_back(std::uint32_t(v));
        if (comma == std::string::npos) break;
        pos = comma + 1;
    }
    return !out.empty();
}
} // namespace

int main(int argc, char** argv) {
    if (argc < 2) { Usage(); return 3; }
    const std::string mode = argv[1];
    if (mode != "ray-grid" && mode != "orientation" && mode != "stabilizer") { Usage(); return 3; }

    std::string out, pathArg = "all", meshArg, gridsArg = "16,32,64";
    std::uint32_t frames = 0, stride = 0, rays = 32, resamples = 2000;
    float hz = 60.0f;
    nosp::neural::StabilizerAblationOptions sopt;
    for (int i = 2; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&]() -> const char* { return i + 1 < argc ? argv[++i] : nullptr; };
        const char* v = nullptr;
        if (a == "--out") { if (!(v = next())) { Usage(); return 3; } out = v; }
        else if (a == "--path") { if (!(v = next())) { Usage(); return 3; } pathArg = v; }
        else if (a == "--mesh") { if (!(v = next())) { Usage(); return 3; } meshArg = v; }
        else if (a == "--grids") { if (!(v = next())) { Usage(); return 3; } gridsArg = v; }
        else if (a == "--frames") { if (!(v = next())) { Usage(); return 3; } frames = std::uint32_t(std::strtoul(v, nullptr, 10)); }
        else if (a == "--stride") { if (!(v = next())) { Usage(); return 3; } stride = std::uint32_t(std::strtoul(v, nullptr, 10)); }
        else if (a == "--rays") { if (!(v = next())) { Usage(); return 3; } rays = std::uint32_t(std::strtoul(v, nullptr, 10)); }
        else if (a == "--resamples") { if (!(v = next())) { Usage(); return 3; } resamples = std::uint32_t(std::strtoul(v, nullptr, 10)); }
        else if (a == "--hz") { if (!(v = next())) { Usage(); return 3; } hz = std::strtof(v, nullptr); }
        else if (a == "--stab-k") { if (!(v = next())) { Usage(); return 3; } sopt.stabilizer.consecutiveFrameThreshold = std::uint32_t(std::strtoul(v, nullptr, 10)); }
        else if (a == "--stab-margin") { if (!(v = next())) { Usage(); return 3; } sopt.stabilizer.minConfidenceMargin = std::strtof(v, nullptr); }
        else if (a == "--stab-alpha") { if (!(v = next())) { Usage(); return 3; } sopt.stabilizer.offsetEmaAlpha = std::strtof(v, nullptr); }
        else if (a == "--stab-deadband") { if (!(v = next())) { Usage(); return 3; } sopt.stabilizer.offsetDeadband = std::strtof(v, nullptr); }
        else if (a == "--max-rebuilds") { if (!(v = next())) { Usage(); return 3; } sopt.stabilizer.maxRebuildsPerSec = std::uint32_t(std::strtoul(v, nullptr, 10)); }
        else { Usage(); return 3; }
    }
    sopt.resamples = resamples;
    const bool stabilizer = mode == "stabilizer";
    if (frames == 0) frames = stabilizer ? 300 : 60;
    if (stride == 0) stride = stabilizer ? 1 : 10;
    if (out.empty() || rays == 0 || !(hz > 0.0f) || (stabilizer && stride != 1)) { Usage(); return 3; }

    std::vector<nosp::neural::ReplayPath> paths;
    if (pathArg == "all") {
        paths.assign(std::begin(nosp::neural::kAllReplayPaths), std::end(nosp::neural::kAllReplayPaths));
    } else {
        nosp::neural::ReplayPath p{};
        if (!nosp::neural::ParseReplayPath(pathArg, p)) { Usage(); return 3; }
        paths.push_back(p);
    }
    nosp::neural::RayGridOptions gopt;
    if (!ParseGrids(gridsArg, gopt.grids)) { Usage(); return 3; }
    gopt.resamples = resamples;

    const nosp::render::MeshLoadResult mesh =
        meshArg.empty() ? nosp::render::LoadBunnyMesh() : nosp::render::LoadObjMesh(meshArg);
    if (!mesh.ok || mesh.mesh.triangles.empty()) {
        std::fprintf(stderr, "nosp_ablation_arms: cannot load the mesh\n");
        return 3;
    }
    const std::string meshLabel = (meshArg.empty() ? mesh.path : meshArg) + " (" +
                                  std::to_string(mesh.mesh.triangles.size()) + " triangles)";
    const BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(mesh.mesh.triangles);

    std::string md, csv;
    try {
        if (mode == "ray-grid") {
            const auto poses = nosp::neural::AblationPoses(bounds, paths, frames, stride);
            const auto run = nosp::neural::RunRayGridSensitivity(mesh.mesh.triangles, poses, gopt);
            md = nosp::neural::RayGridMarkdown(run, meshLabel);
            csv = nosp::neural::RayGridCsv(run);
            for (const auto& s : run.stats) {
                std::printf("grid %-3u poses %zu  exact %.4f  axis %.4f  regret mean %.5f max %.5f\n", s.grid, s.poses,
                            s.poses ? double(s.exactAgree) / double(s.poses) : 0.0,
                            s.poses ? double(s.axisAgree) / double(s.poses) : 0.0, s.regret.mean, s.regretMax);
            }
        } else {
            nosp::spatial::ProbeConfig pc;
            pc.rayGridResolution = rays;
            const nosp::spatial::PlaneRetentionProbe probe(mesh.mesh.triangles, pc);
            if (mode == "orientation") {
                const auto poses = nosp::neural::AblationPoses(bounds, paths, frames, stride);
                const auto run = nosp::neural::RunOrientationAblation(probe, mesh.mesh.triangles, poses, resamples);
                md = nosp::neural::OrientationMarkdown(run, meshLabel, rays, poses.size());
                csv = nosp::neural::OrientationCsv(run);
                for (const auto& a : run.arms) {
                    std::printf("%-13s poses %zu  cost/C_SAH %.5f  delta vs axis %.5f  wins %zu\n", a.name.c_str(), a.poses,
                                a.costRatio.mean, a.deltaVsAxis.mean, a.wins);
                }
            } else {
                std::vector<nosp::neural::StabilizerAblationRun> runs;
                for (const nosp::neural::ReplayPath p : paths) {
                    nosp::neural::ReplayConfig cfg;
                    cfg.path = p;
                    cfg.frames = frames;
                    cfg.hz = hz;
                    cfg.rayGrid = rays;
                    runs.push_back(nosp::neural::RunStabilizerAblation(probe, bounds, cfg, sopt));
                    const auto& r = runs.back();
                    std::printf("%-10s rebuilds on %u (%.2f/s) off %u (%.2f/s)  cost/C_SAH on %.5f off %.5f\n", r.path.c_str(),
                                r.on.rebuilds, r.on.rebuildsPerSec, r.off.rebuilds, r.off.rebuildsPerSec, r.on.costRatio.mean,
                                r.off.costRatio.mean);
                    const std::string stem = out + "_" + r.path;
                    if (!WriteText(stem + ".csv", nosp::neural::StabilizerAblationCsv(r))) {
                        std::fprintf(stderr, "nosp_ablation_arms: cannot write %s.csv\n", stem.c_str());
                        return 3;
                    }
                }
                md = nosp::neural::StabilizerAblationMarkdown(runs, sopt, meshLabel, rays);
            }
        }
    } catch (const std::exception& e) {
        std::fprintf(stderr, "nosp_ablation_arms: %s\n", e.what());
        return 3;
    }
    if (!WriteText(out + ".md", md) || (!csv.empty() && !WriteText(out + ".csv", csv))) {
        std::fprintf(stderr, "nosp_ablation_arms: cannot write %s.*\n", out.c_str());
        return 3;
    }
    return 0;
}
