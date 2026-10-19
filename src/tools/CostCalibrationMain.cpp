// nosp_cost_calibration -- fit the partitioner-gradient cost weights to measured
// kernel time (oracle-integrity `cost-weight-sensitivity-and-calibration`,
// calibration half).
//
// The labels price work with fixed weights: W_ray = Ct*nodeTests + Ci*triTests
// (Ct 1, Ci 1.2) and W_cull = Cn*nodeTests + Co*objectTests (Cn 1, Co 1). The
// whole-view verdict of idea 10 flips at Co/Cn >= 1.2 (findings 6.50), so the
// ratio has to be measured, not assumed.
//
// Method: the SAME bunny, bucket, poses and kernels as idea 10's collection.
// For each sampled (pose, slot) the non-counting kernel is timed (warmed, median
// of --repeats batches) and its node / leaf counts are taken from one counting
// run. Least squares then fits  ns = a*nodeTests + b*leafTests  (and, separately,
// with an intercept c for per-query fixed cost). The fitted ratio b/a is the
// measured Ci/Ct (ray) or Co/Cn (cull).
//
// Refuses to report on battery (exit 3) unless --allow-battery, which marks the
// output as not reportable.
//
//   nosp_cost_calibration --out DIR [--poses-per-level N] [--repeats R] [--rays M]
//                         [--allow-battery]

#include "PowerStatus.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/GradientCellLayout.hpp"
#include "nosp/spatial/PartitionerGradientLabeler.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

using nosp::spatial::CullStats;
using nosp::spatial::GradientConfig;
using nosp::spatial::GradientScratch;
using nosp::spatial::LayoutFrame;
using nosp::spatial::PartitionerGradientLabeler;
using nosp::spatial::TraversalStats;
using nosp::spatial::WholeViewLayout;

namespace {

struct Sample {
    double nodes = 0.0;
    double leaves = 0.0;
    double ns = 0.0;
    std::uint32_t slot = 0;  ///< Bucket slot (structure), for per-structure fits offline
    std::uint32_t level = 0; ///< Depth level of the pose
};

struct Fit {
    double a = 0.0, b = 0.0, c = 0.0; ///< ns = a*nodes + b*leaves (+ c)
    double r2 = 0.0;
    bool ok = false;
};

/// Solve the normal equations of least squares for 2 or 3 regressors.
Fit FitLinear(const std::vector<Sample>& s, bool intercept) {
    const int k = intercept ? 3 : 2;
    double m[3][4] = {};
    for (const Sample& x : s) {
        const double v[3] = { x.nodes, x.leaves, 1.0 };
        for (int i = 0; i < k; ++i) {
            for (int j = 0; j < k; ++j) m[i][j] += v[i] * v[j];
            m[i][k] += v[i] * x.ns;
        }
    }
    for (int col = 0; col < k; ++col) { // Gauss-Jordan with partial pivoting
        int piv = col;
        for (int r = col + 1; r < k; ++r) if (std::fabs(m[r][col]) > std::fabs(m[piv][col])) piv = r;
        if (std::fabs(m[piv][col]) < 1e-300) return {};
        for (int j = 0; j <= k; ++j) std::swap(m[col][j], m[piv][j]);
        for (int r = 0; r < k; ++r) {
            if (r == col) continue;
            const double f = m[r][col] / m[col][col];
            for (int j = col; j <= k; ++j) m[r][j] -= f * m[col][j];
        }
    }
    Fit fit;
    fit.a = m[0][k] / m[0][0];
    fit.b = m[1][k] / m[1][1];
    fit.c = intercept ? m[2][k] / m[2][2] : 0.0;
    double mean = 0.0;
    for (const Sample& x : s) mean += x.ns;
    mean /= static_cast<double>(s.size());
    double ssRes = 0.0, ssTot = 0.0;
    for (const Sample& x : s) {
        const double pred = fit.a * x.nodes + fit.b * x.leaves + fit.c;
        ssRes += (x.ns - pred) * (x.ns - pred);
        ssTot += (x.ns - mean) * (x.ns - mean);
    }
    fit.r2 = ssTot > 0.0 ? 1.0 - ssRes / ssTot : 0.0;
    fit.ok = fit.a > 0.0;
    return fit;
}

double Median(std::vector<double>& v) {
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    return (n % 2) ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

std::string FitJson(const Fit& f) {
    char buf[256];
    std::snprintf(buf, sizeof(buf), "{\"a_ns_per_node\": %.6g, \"b_ns_per_leaf\": %.6g, \"c_ns\": %.6g, "
                  "\"ratio_b_over_a\": %.6g, \"r2\": %.6f}", f.a, f.b, f.c, f.ok ? f.b / f.a : 0.0, f.r2);
    return buf;
}

} // namespace

int main(int argc, char** argv) {
    std::filesystem::path out;
    std::uint32_t posesPerLevel = 8, repeats = 25, rays = 64;
    bool allowBattery = false;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto value = [&](std::uint32_t& dst) {
            if (i + 1 >= argc) return false;
            dst = static_cast<std::uint32_t>(std::stoul(argv[++i]));
            return true;
        };
        if (a == "--out" && i + 1 < argc) out = argv[++i];
        else if (a == "--poses-per-level") { if (!value(posesPerLevel)) return 2; }
        else if (a == "--repeats") { if (!value(repeats)) return 2; }
        else if (a == "--rays") { if (!value(rays)) return 2; }
        else if (a == "--allow-battery") allowBattery = true;
        else if (a == "-h" || a == "--help") {
            std::cout << "nosp_cost_calibration --out DIR [--poses-per-level N (8)] [--repeats R (25)] "
                         "[--rays M (64)] [--allow-battery]\n"
                         "Fits ns = a*nodeTests + b*leafTests per workload on idea 10's bunny setup.\n"
                         "Exit 0 OK, 2 usage / input error, 3 on battery without --allow-battery.\n";
            return 0;
        } else {
            std::cerr << "unknown argument '" << a << "' (see --help)\n";
            return 2;
        }
    }
    if (out.empty() || posesPerLevel == 0 || repeats == 0 || rays == 0) {
        std::cerr << "--out is required; counts must be positive\n";
        return 2;
    }
    const int ac = nosp::tools::AcLineStatus();
    if (ac != 1 && !allowBattery) {
        std::cerr << "power: " << (ac == 0 ? "on battery" : "unknown")
                  << " -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n";
        return 3;
    }

    nosp::render::MeshLoadResult loaded = nosp::render::LoadBunnyMesh();
    if (!loaded.ok || loaded.mesh.Empty()) {
        std::cerr << "failed to load the canonical bunny; run from inside the repository\n";
        return 2;
    }
    const std::span<const nosp::spatial::Triangle> tris(loaded.mesh.triangles);

    // Idea 10's collection setup (manifest of whole-view_both).
    GradientConfig gcfg{};
    gcfg.rays = rays;
    const WholeViewLayout layout;
    const PartitionerGradientLabeler labeler(tris, layout, nosp::spatial::PartitionConfig{},
                                             nosp::spatial::PartitionerBucket::DefaultSpecs(), gcfg);
    const auto& bucket = labeler.Bucket();
    const std::uint32_t slots = bucket.Size();
    if (slots == 0) {
        std::cerr << "empty bucket\n";
        return 2;
    }

    nosp::camera::OrbitParams orbit{};
    orbit.count = static_cast<int>(gcfg.directions);
    orbit.fovyDeg = 45.0f;
    orbit.radiusMode = nosp::camera::RadiusMode::Shells;
    orbit.radiusScales = gcfg.radiusScales;
    orbit.relaxSeed = gcfg.seed;
    const std::vector<nosp::camera::OrbitPose> poses = nosp::camera::OrbitRig::Generate(loaded.mesh.bounds, orbit);
    const std::size_t levels = gcfg.radiusScales.size();
    const std::size_t perLevel = poses.size() / levels;
    if (perLevel == 0) {
        std::cerr << "OrbitRig produced no poses\n";
        return 2;
    }

    GradientScratch gs;
    labeler.ReserveScratch(gs);
    std::vector<Ray> grid(static_cast<std::size_t>(rays) * rays);
    std::vector<std::uint32_t> visible(bucket.ObjectBoxes().size());

    using Clock = std::chrono::steady_clock;
    std::vector<Sample> raySamples, cullSamples;
    std::vector<double> times(repeats);
    volatile float sink = 0.0f;
    const auto t0 = Clock::now();

    for (std::size_t level = 0; level < levels; ++level) {
        for (std::uint32_t k = 0; k < posesPerLevel; ++k) {
            // Shells are generated level by level; spread the sample over each level.
            const std::size_t p = level * perLevel + (static_cast<std::size_t>(k) * perLevel) / posesPerLevel;
            LayoutFrame frame{};
            labeler.MakeFrame(poses[p].camera, frame);
            labeler.BuildRayGrid(frame, rays, grid);
            for (std::uint32_t slot = 0; slot < slots; ++slot) {
                const nosp::spatial::CountedTree& tree = *bucket.Tree(static_cast<std::uint16_t>(slot));

                // ---- W_ray: one whole M x M grid per timed batch ----
                TraversalStats total{};
                for (const Ray& r : grid) {
                    TraversalStats st{};
                    (void)nosp::spatial::TraverseCountedTree<true>(tree, tris, r, gs.trace, &st);
                    total.boxTests += st.boxTests;
                    total.triTests += st.triTests;
                }
                for (const Ray& r : grid) sink = sink + nosp::spatial::TraverseCountedTree<false>(tree, tris, r, gs.trace).t;
                for (std::uint32_t rep = 0; rep < repeats; ++rep) {
                    const auto a = Clock::now();
                    for (const Ray& r : grid) sink = sink + nosp::spatial::TraverseCountedTree<false>(tree, tris, r, gs.trace).t;
                    times[rep] = std::chrono::duration<double, std::nano>(Clock::now() - a).count();
                }
                raySamples.push_back({ double(total.boxTests), double(total.triTests), Median(times), slot,
                                       static_cast<std::uint32_t>(level) });

                // ---- W_cull: the full-frustum query, batched for clock resolution ----
                constexpr int kInner = 16;
                CullStats cs{};
                std::uint32_t count = 0;
                nosp::spatial::QueryCountedTree<true>(tree, bucket.ObjectBoxes(), frame.full, gs.cull,
                                                      visible, count, &cs);
                for (int w = 0; w < kInner; ++w) {
                    nosp::spatial::QueryCountedTree<false>(tree, bucket.ObjectBoxes(), frame.full, gs.cull,
                                                           visible, count);
                }
                for (std::uint32_t rep = 0; rep < repeats; ++rep) {
                    const auto a = Clock::now();
                    for (int w = 0; w < kInner; ++w) {
                        nosp::spatial::QueryCountedTree<false>(tree, bucket.ObjectBoxes(), frame.full, gs.cull,
                                                               visible, count);
                    }
                    times[rep] = std::chrono::duration<double, std::nano>(Clock::now() - a).count() / kInner;
                    sink = sink + static_cast<float>(count);
                }
                cullSamples.push_back({ double(cs.nodeTests), double(cs.objectTests), Median(times), slot,
                                        static_cast<std::uint32_t>(level) });
            }
        }
    }
    const double seconds = std::chrono::duration<double>(Clock::now() - t0).count();

    const Fit rayFit = FitLinear(raySamples, false), rayFitC = FitLinear(raySamples, true);
    const Fit cullFit = FitLinear(cullSamples, false), cullFitC = FitLinear(cullSamples, true);
    const int acEnd = nosp::tools::AcLineStatus();
    const bool reportable = (ac == 1 && acEnd == 1);

    std::filesystem::create_directories(out);
    // Every sample, so per-structure fits and outliers can be checked offline.
    std::ofstream csv(out / "samples.csv", std::ios::trunc);
    csv << "workload,level,slot,label,nodeTests,leafTests,medianNs\n";
    const auto labels = bucket.Labels();
    auto writeRows = [&](const char* workload, const std::vector<Sample>& rows) {
        for (const Sample& x : rows) {
            csv << workload << "," << x.level << "," << x.slot << ","
                << (x.slot < labels.size() ? labels[x.slot] : std::string("?")) << ","
                << static_cast<std::uint64_t>(x.nodes) << "," << static_cast<std::uint64_t>(x.leaves) << ","
                << x.ns << "\n";
        }
    };
    writeRows("W_ray", raySamples);
    writeRows("W_cull", cullSamples);

    std::ofstream json(out / "calibration.json", std::ios::trunc);
    json << "{\n  \"tool\": \"nosp_cost_calibration\",\n"
         << "  \"power\": {\"start\": " << ac << ", \"end\": " << acEnd << ", \"reportable\": "
         << (reportable ? "true" : "false") << "},\n"
         << "  \"setup\": {\"mesh\": \"bunny\", \"slots\": " << slots << ", \"levels\": " << levels
         << ", \"posesPerLevel\": " << posesPerLevel << ", \"rays\": " << rays << ", \"repeats\": " << repeats
         << ", \"samplesPerWorkload\": " << raySamples.size() << "},\n"
         << "  \"seconds\": " << seconds << ",\n"
         << "  \"W_ray\": {\"origin\": " << FitJson(rayFit) << ", \"intercept\": " << FitJson(rayFitC) << "},\n"
         << "  \"W_cull\": {\"origin\": " << FitJson(cullFit) << ", \"intercept\": " << FitJson(cullFitC) << "}\n}\n";

    std::printf("nosp_cost_calibration: %zu samples per workload, %.1f s, power start %d end %d%s\n",
                raySamples.size(), seconds, ac, acEnd, reportable ? "" : " (NOT REPORTABLE: not on AC)");
    std::printf("  W_ray : Ci/Ct = %.3f (origin fit, R2 %.4f) | %.3f (with intercept %.0f ns, R2 %.4f)\n",
                rayFit.ok ? rayFit.b / rayFit.a : 0.0, rayFit.r2, rayFitC.ok ? rayFitC.b / rayFitC.a : 0.0,
                rayFitC.c, rayFitC.r2);
    std::printf("  W_cull: Co/Cn = %.3f (origin fit, R2 %.4f) | %.3f (with intercept %.0f ns, R2 %.4f)\n",
                cullFit.ok ? cullFit.b / cullFit.a : 0.0, cullFit.r2,
                cullFitC.ok ? cullFitC.b / cullFitC.a : 0.0, cullFitC.c, cullFitC.r2);
    return sink == 12345.678f ? 1 : 0; // keeps the timed work observable
}
