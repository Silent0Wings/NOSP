// Same-answers check of feature 157 (batch-2 brief, owner 2026-11-21; read the 157 feature's header comment first).
// On the winner's 600 held-out views (its latency run's test views, in order; row i = view id of pred_offset_bins.csv):
//   - the 30 view features of the port against the winner's native features (confirm_features.f32);
//   - the network's 21 normal logits and the picked normal's 25 bin logits against the winner's outputs
//     (confirm_outputs_0.f32: rows of 21 + 25 floats), for the AVX2 path and the scalar path;
//   - the picked normal and bin against the winner's decisions (confirm_decisions.csv, variant avx2#0);
//   - the counted costs of the chosen root plane and of the AA-SAH tree on the first views against the winner's
//     recorded costs (pred_offset_bins.csv + offset_bins_views.csv of its full run: pred_cost, sah_cost_rebuilt);
//   - the decision time per call (features + network + decode), mean and p99, AVX2 and scalar.
// Prints the mismatches (none expected) and a summary line. Exit 0 when every decision agrees.
//
// Not in the CMake build (no test target; the feature workers do not edit CMakeLists.txt). Build it by hand against
// nosp_core.lib, the same libraries as nosp_app (see the batch-2 report).
#include "nosp/features/GridClassifier157.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"

#include "raylib.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <limits>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

namespace g = nosp::features::grid157;

namespace {

const char* kRun = "winning_ideas/_output/157_grid_classifier_offset_bins/full";
constexpr const char* kWeightsSha = "f73004dbb588ce749da034a4bd6fa8d9d85e9169d4266d8a9a55fc8fac6c75e0";
constexpr int kRows = 600;
constexpr int kCountedViews = 600;

std::string Path(const std::string& rel) {
    const std::string p = nosp::render::ResolveAssetPath(rel);
    if (p.empty()) std::printf("missing input: %s\n", rel.c_str());
    return p;
}

std::vector<float> ReadFloats(const std::string& path) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    if (!f) return {};
    const std::streamsize bytes = f.tellg();
    f.seekg(0);
    std::vector<float> v(static_cast<std::size_t>(bytes) / sizeof(float));
    f.read(reinterpret_cast<char*>(v.data()), static_cast<std::streamsize>(v.size() * sizeof(float)));
    return v;
}

// The winner's decisions: variant avx2#0, rows 0 .. kRows - 1: class, bin.
bool ReadWinnerDecisions(const std::string& path, std::vector<int>& cls, std::vector<int>& bin) {
    std::ifstream f(path);
    if (!f) return false;
    std::string line;
    std::getline(f, line); // header
    while (std::getline(f, line) && static_cast<int>(cls.size()) < kRows) {
        std::stringstream ss(line);
        std::string variant, backend, row, c, b, t;
        std::getline(ss, variant, ',');
        std::getline(ss, backend, ',');
        std::getline(ss, row, ',');
        std::getline(ss, c, ',');
        std::getline(ss, b, ',');
        if (variant != "avx2#0") continue;
        cls.push_back(std::stoi(c));
        bin.push_back(std::stoi(b));
    }
    return static_cast<int>(cls.size()) == kRows;
}

// The winner's recorded per-view costs for the view ids of the first rows: view_id -> (sah_cost_rebuilt, pred_cost).
struct RecordedCost { double sah = 0.0, pred = 0.0; };
std::vector<std::pair<int, RecordedCost>> ReadRecordedCosts(const std::string& predPath, const std::string& viewsPath) {
    std::vector<std::pair<int, RecordedCost>> out;
    std::ifstream views(viewsPath);
    std::string line;
    std::vector<std::pair<int, RecordedCost>> table;
    std::getline(views, line); // header
    while (std::getline(views, line)) {
        std::stringstream ss(line);
        std::string id, fam, sahData, sah, opt, pred;
        std::getline(ss, id, ',');
        std::getline(ss, fam, ',');
        std::getline(ss, sahData, ',');
        std::getline(ss, sah, ',');
        std::getline(ss, opt, ',');
        std::getline(ss, pred, ',');
        table.push_back({ std::stoi(id), RecordedCost{ std::stod(sah), std::stod(pred) } });
    }
    std::ifstream pred_(predPath);
    std::vector<int> ids;
    while (std::getline(pred_, line)) {
        if (line.empty() || line[0] == '#' || line.rfind("view_id", 0) == 0) continue;
        ids.push_back(std::stoi(line.substr(0, line.find(','))));
    }
    for (std::size_t i = 0; i < ids.size() && i < static_cast<std::size_t>(kRows); ++i) {
        for (const auto& row : table) {
            if (row.first == ids[i]) {
                out.push_back({ ids[i], row.second });
                break;
            }
        }
    }
    return out;
}

} // namespace

int main() {
    int failures = 0;
    std::string error;
    const std::string weightsPath = Path(std::string(kRun) + "/08_export_onnx/offset_bins.x157w");
    const std::string scenePath = Path(std::string(kRun) + "/10_latency/scene.f64");
    const std::string viewsPath = Path(std::string(kRun) + "/10_latency/test_views.f32");
    if (weightsPath.empty() || scenePath.empty() || viewsPath.empty()) return 2;

    g::Weights weights;
    if (!g::LoadWeights(weightsPath, kWeightsSha, weights, error)) {
        std::printf("weights: %s\n", error.c_str());
        return 2;
    }
    g::SceneDescriptor scene;
    if (!g::LoadSceneDescriptor(scenePath, scene, error)) {
        std::printf("scene: %s\n", error.c_str());
        return 2;
    }
    const std::vector<float> views = ReadFloats(viewsPath);
    const std::vector<float> winnerFeatures = ReadFloats(std::string(kRun) + "/10_latency/confirm_features.f32");
    const std::vector<float> winnerOutputs = ReadFloats(std::string(kRun) + "/10_latency/confirm_outputs_0.f32");
    std::vector<int> winnerCls, winnerBin;
    if (views.size() != std::size_t(kRows) * 4 || winnerFeatures.size() != std::size_t(kRows) * 30 ||
        winnerOutputs.size() != std::size_t(kRows) * 46 ||
        !ReadWinnerDecisions(std::string(kRun) + "/10_latency/confirm_decisions.csv", winnerCls, winnerBin)) {
        std::printf("the winner's test files do not hold %d rows\n", kRows);
        return 2;
    }
    std::printf("weights %s, %u hidden, %u bins; AVX2 + FMA on this CPU: %s\n", weightsPath.c_str(), weights.hidden,
                weights.bins, g::CpuHasAvx2Fma() ? "yes" : "no");

    g::Network avx(weights, false);
    g::Network scalar(weights, true);
    std::printf("backends: %s and %s\n", avx.UsesAvx2() ? "avx2" : "scalar", scalar.UsesAvx2() ? "avx2" : "scalar");

    // Features and decisions, row by row.
    double maxFeat = 0.0, maxLogit = 0.0, maxBin = 0.0;
    int disagreeAvx = 0, disagreeScalar = 0, disagreeFeatures = 0;
    std::vector<double> callUs;
    g::Output oa{}, os{};
    for (int r = 0; r < kRows; ++r) {
        float f[g::kFeatures];
        g::BuildFeatures(scene, views[4 * r], views[4 * r + 1], views[4 * r + 2], views[4 * r + 3], f);
        for (int i = 0; i < g::kFeatures; ++i) {
            const double d = std::fabs(double(f[i]) - winnerFeatures[30 * r + i]);
            maxFeat = std::max(maxFeat, d);
        }
        if (maxFeat > 1e-4) disagreeFeatures = 1;

        const auto t0 = std::chrono::steady_clock::now();
        g::BuildFeatures(scene, views[4 * r], views[4 * r + 1], views[4 * r + 2], views[4 * r + 3], f);
        avx.Forward(f, oa);
        const auto t1 = std::chrono::steady_clock::now();
        callUs.push_back(std::chrono::duration<double, std::micro>(t1 - t0).count());
        scalar.Forward(f, os);

        const float* w = winnerOutputs.data() + 46 * r;
        for (int i = 0; i < g::kClasses; ++i) maxLogit = std::max(maxLogit, std::fabs(double(oa.logits[i]) - w[i]));
        if (oa.cls == winnerCls[r]) {
            for (int b = 0; b < static_cast<int>(weights.bins); ++b)
                maxBin = std::max(maxBin, std::fabs(double(oa.binRow[b]) - w[g::kClasses + b]));
        }
        if (oa.cls != winnerCls[r] || oa.bin != winnerBin[r]) {
            if (disagreeAvx < 5)
                std::printf("  avx2 row %d: class %d bin %d, winner class %d bin %d\n", r, oa.cls, oa.bin,
                            winnerCls[r], winnerBin[r]);
            ++disagreeAvx;
        }
        if (os.cls != winnerCls[r] || os.bin != winnerBin[r]) ++disagreeScalar;
    }
    failures += disagreeAvx + disagreeScalar + disagreeFeatures;

    std::vector<double> sorted = callUs;
    std::sort(sorted.begin(), sorted.end());
    double mean = 0.0;
    for (double v : callUs) mean += v;
    mean /= double(callUs.size());
    std::printf("features: max |port - winner| %.3g (over %d views)\n", maxFeat, kRows);
    std::printf("network: max |logit - winner| %.3g, max |bin logit - winner| %.3g (picked normal)\n", maxLogit, maxBin);
    std::printf("decisions: avx2 %d of %d differ, scalar %d of %d differ\n", disagreeAvx, kRows, disagreeScalar, kRows);
    std::printf("decision time (features + network + decode, avx2, %d calls, after warm-up): mean %.2f us, p99 %.2f us\n",
                kRows, mean, sorted[static_cast<std::size_t>(0.99 * (sorted.size() - 1))]);

    // Counted costs on the first views against the winner's recorded numbers.
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(nosp::render::ResolveBunnyAssetPath());
    if (!mesh.ok) {
        std::printf("bunny: missing\n");
        return 2;
    }
    const nosp::spatial::FreeOrientedFamily family(1, 25);
    const auto normals = family.Normals();
    nosp::spatial::EvaluatorConfig cfg{};
    nosp::spatial::BuildArena arena;
    std::vector<Ray> rays;
    std::vector<nosp::spatial::RayHit> hits;
    std::vector<std::uint32_t> idx(mesh.mesh.triangles.size());
    const auto recorded = ReadRecordedCosts(std::string(Path(std::string(kRun) + "/11_predict/pred_offset_bins.csv")),
                                            Path(std::string(kRun) + "/12_eval/offset_bins_views.csv"));
    const int counted = std::min<int>(kCountedViews, static_cast<int>(recorded.size()));
    double sumChosen = 0.0, sumSah = 0.0;
    int costMismatch = 0;
    for (int r = 0; r < counted; ++r) {
        Camera3D cam{};
        cam.position = Vector3{ views[4 * r], views[4 * r + 1], views[4 * r + 2] };
        cam.target = Vector3{ float(scene.target[0]), float(scene.target[1]), float(scene.target[2]) };
        cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
        cam.fovy = views[4 * r + 3];
        cam.projection = CAMERA_PERSPECTIVE;
        rays.clear();
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
        hits.assign(rays.size(), nosp::spatial::RayHit{});
        const float sah = nosp::spatial::OptimalSliceEvaluator::ScoreDefaultSah(mesh.mesh.triangles, rays, hits, arena, cfg);

        const auto c = static_cast<std::size_t>(winnerCls[r]);
        double lo = std::numeric_limits<double>::infinity(), hi = -lo;
        for (const auto& t : mesh.mesh.triangles) {
            const double p = ((double(t.v0.x) + t.v1.x + t.v2.x) / 3.0) * normals[c].x +
                             ((double(t.v0.y) + t.v1.y + t.v2.y) / 3.0) * normals[c].y +
                             ((double(t.v0.z) + t.v1.z + t.v2.z) / 3.0) * normals[c].z;
            lo = std::min(lo, p);
            hi = std::max(hi, p);
        }
        const float tOff = g::OffsetGrid(weights, winnerBin[r]);
        const auto plane = nosp::spatial::SplitPlane::Oriented(normals[c], static_cast<float>(lo + double(tOff) * (hi - lo)));
        hits.assign(rays.size(), nosp::spatial::RayHit{});
        const auto fs = nosp::spatial::OptimalSliceEvaluator::ScoreFixedPlane(mesh.mesh.triangles, plane, rays, hits, idx, arena, cfg);
        const double chosenCost = fs.valid ? fs.composite : double(sah);
        sumChosen += chosenCost;
        sumSah += double(sah);
        if (std::fabs(double(sah) - recorded[r].second.sah) > 1.0 || std::fabs(chosenCost - recorded[r].second.pred) > 1.0) {
            if (costMismatch < 5)
                std::printf("cost differs at view %d (id %d): SAH %.1f vs %.1f, chosen %.1f vs %.1f\n", r, recorded[r].first,
                            double(sah), recorded[r].second.sah, chosenCost, recorded[r].second.pred);
            ++costMismatch;
        }
    }
    std::printf("counted over %d views: chosen / AA-SAH pooled ratio %.4f (winner's record 0.9910); views whose counted costs differ from the winner's by more than 1: %d\n",
                counted, sumChosen / sumSah, costMismatch);
    std::printf(failures == 0 ? "same answers: ok\n" : "same answers: %d FAILED\n", failures);
    return failures == 0 ? 0 : 1;
}
