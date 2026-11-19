// `nosp_svm_surface occluders` — U3 of svm-curved-occlusion-split (gate G-U3, CPU
// counts) and `nosp_svm_surface bench_twopass` — the U3 GPU two-pass timing,
// whose body lives in src/benchmark/TwoPassOcclusionBench.cpp.
// Contract owner: plan_svm_curved_occlusion_split.md §4.7, Stage 2 Items 9-10.
//
//   nosp_svm_surface occluders --out-dir DIR [--mesh bunny|dragon_res4|PATH]
//        [--labels labels_cluster.nospvis] [--field FILE.nospfield]
//        [--resolution R] [--cold N] [--ring-frames N] [--jump-every N]
//        [--jump-deg D] [--ring-elev DEG] [--val N] [--knn-k K] [--smoke]
//
// SCENE. The mesh is winding-repaired and clustered (64 triangles) exactly as
// `labels` does, and the cameras use the same OrbitRig auto-fit radius, FOV and
// per-pose near / far rule, so cluster ids, cameras and labels line up. With
// --labels, the unit count and unit points must match this clustering, or the
// mode refuses (exit 2).
//
// HELD-OUT REGION. Every evaluated pose lies in the `cap_holdout` region (unit
// direction from the mesh centre with y > 0.7, plan §Stage 2 Item 4):
//   W_cold  N Fibonacci + repulsion poses restricted to the cap, no previous frame;
//   W_ring  a ring at elevation `ring-elev` (default 60 deg), 1 deg steps;
//   W_jump  the same ring with an extra `jump-deg` (15) jump every `jump-every` (30) frames.
// Temporal occluders = the previous frame's visible set (from its full render).
//
// TUNING (no peeking). DepthHeuristic q, Planar t, Curved tau and the kNN vote
// threshold are tuned to the best median E on `val` views from the TRAINING
// region (y <= 0.7): every 8th training view of --labels, or fresh orbit poses
// (seed 9201) outside the cap without labels. kNN neighbours are training-region
// label views only, so no evaluated pose has its own label in the pool.
//
// ARMS. (a) none, (b) temporal, (c) depth heuristic, (d) planar, (e) curved,
// (f) kNN lookup, (g) oracle, (h) hybrid temporal + curved. Curved / hybrid need
// --field (the TRAINED cap_holdout field, rule 9); kNN needs --labels. A missing
// input marks that arm `not_reached`: there is no synthetic substitute.
//
// LOSSLESSNESS. Every frame of every arm is diffed against the full render; a
// single lost pixel is an internal error (exit 1), never a statistic.
//
// OUTPUTS: <out>/occluders_frames.csv, <out>/occluders_summary.json. Exit 0 when
// the measurement ran (the playground stage decides G-U3), 1 on an internal
// error or a lossy frame, 2 on bad usage or missing input.

#include "Common.hpp"
#include "Modes.hpp"
#include "../PowerStatus.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/ConditionalSurfaceField.hpp"
#include "nosp/spatial/MeshWindingCheck.hpp"
#include "nosp/spatial/OccluderSelection.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"
#include "nosp/spatial/VisibilityIdBuffer.hpp"
#include "nosp/spatial/VisibilityLabelFile.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <memory>
#include <numbers>
#include <optional>
#include <string>
#include <vector>

namespace nosp::benchmark {
/// Defined in src/benchmark/TwoPassOcclusionBench.cpp (no main() there: the file
/// is part of the core glob, so it is dispatched as a mode of this tool).
int RunTwoPassOcclusionBench(int argc, char** argv, int acLineStatus);
} // namespace nosp::benchmark

namespace nosp::tools::svm_surface {
namespace {

namespace fs = std::filesystem;
using namespace nosp::spatial;

constexpr float kCapY = 0.7f; // cap_holdout: unit direction y > 0.7

constexpr std::array<OccluderSource, kOccluderSourceCount> kArms = {
    OccluderSource::None, OccluderSource::Temporal, OccluderSource::DepthHeuristic, OccluderSource::Planar,
    OccluderSource::Curved, OccluderSource::KnnLookup, OccluderSource::Oracle, OccluderSource::HybridTemporalCurved,
};

render::MeshLoadResult LoadMesh(const std::string& name) {
    if (name.empty() || name == "bunny") return render::LoadBunnyMesh();
    if (name.find('/') == std::string::npos && name.find('\\') == std::string::npos) {
        const std::string path = render::ResolveAssetPath("external/3d/" + name + ".obj.txt");
        if (path.empty()) return {};
        return render::LoadObjMesh(path);
    }
    return render::LoadObjMesh(name);
}

/// One camera, built with the `labels` rules (MakeFrame + near/far per pose).
struct View {
    Vector3 eye{};
    ViewFrame frame{};
    Frustum frustum{};
    bool cold = false; ///< no previous frame (W_cold, or the first frame of a sequence)
};

struct Scene {
    std::vector<Triangle> tris;
    std::unique_ptr<TriangleClusterSet> set;
    std::vector<BoundingBox> boxes;
    Vector3 center{};
    float radius = 1.0f;
    float fovy = 45.0f;
    float orbitDist = 1.0f;
};

View MakeView(const Scene& s, Vector3 eye) {
    View v;
    v.eye = eye;
    const float dist = Vector3Distance(eye, s.center);
    const float nearD = std::max(1e-3f * dist, 0.5f * (dist - s.radius));
    const float farD = dist + 2.0f * s.radius;
    const Vector3 dir = Vector3Normalize(Vector3Subtract(s.center, eye));
    const Vector3 up = std::fabs(dir.y) > 0.999f ? Vector3{ 0, 0, 1 } : Vector3{ 0, 1, 0 };
    v.frame = VisibilityIdBuffer::MakeFrame(eye, s.center, up, s.fovy, nearD, farD);
    Camera3D cam{};
    cam.position = eye;
    cam.target = s.center;
    cam.up = up;
    cam.fovy = s.fovy;
    cam.projection = CAMERA_PERSPECTIVE;
    v.frustum = render::MakeFrustumFromCamera(cam, 1.0f, nearD, farD);
    return v;
}

float DirY(const Scene& s, Vector3 eye) {
    return Vector3Normalize(Vector3Subtract(eye, s.center)).y;
}

std::vector<View> RingViews(const Scene& s, float elevDeg, std::uint32_t frames, std::uint32_t jumpEvery,
                            float jumpDeg) {
    std::vector<View> out;
    const double el = elevDeg * std::numbers::pi / 180.0;
    for (std::uint32_t i = 0; i < frames; ++i) {
        const double jumps = jumpEvery == 0 ? 0.0 : std::floor(double(i) / jumpEvery);
        const double az = (double(i) + jumps * jumpDeg) * std::numbers::pi / 180.0;
        const Vector3 eye{ s.center.x + float(s.orbitDist * std::cos(el) * std::cos(az)),
                           s.center.y + float(s.orbitDist * std::sin(el)),
                           s.center.z + float(s.orbitDist * std::cos(el) * std::sin(az)) };
        View v = MakeView(s, eye);
        v.cold = (i == 0);
        out.push_back(v);
    }
    return out;
}

/// Per-frame inputs shared by every arm.
struct FrameState {
    std::vector<std::uint32_t> fullIds;
    std::vector<float> fullDepth;
    std::vector<std::uint8_t> cand, oracle, prev, vote;
    std::vector<float> depth, key, theta;
    std::vector<std::uint32_t> rank, occ;
    std::vector<std::uint32_t> knnVotes;
    TwoPassScratch scratch;
};

struct KnnPool {
    std::vector<Vector3> dir;                 ///< training-region view directions
    std::vector<const VisLabelView*> views;   ///< their label records
};

struct Tuned {
    float depthFraction = 0.3f;
    float planarT = 0.5f;
    float curvedTau = 0.0f;
    std::uint32_t knnThreshold = 0; ///< votes needed (0 = majority)
    bool tuned = false;
};

class Runner {
public:
    Runner(const Scene& s, std::uint32_t resolution, const ConditionalSurfaceField* field, const KnnPool* knn,
           std::uint32_t knnK)
        : s_(s), cfg_{ resolution }, field_(field), knn_(knn), knnK_(knnK) {
        const std::size_t nc = s.boxes.size();
        st_.fullIds.resize(VisibilityIdBuffer::RequiredPixels(cfg_));
        st_.fullDepth.resize(st_.fullIds.size());
        st_.cand.resize(nc);
        st_.oracle.resize(nc);
        st_.prev.resize(nc);
        st_.vote.resize(nc);
        st_.depth.resize(nc);
        st_.key.resize(nc);
        st_.rank.resize(nc);
        st_.occ.resize(nc);
        st_.knnVotes.resize(nc);
        if (field_ != nullptr) st_.theta.resize(field_->CoeffCount());
        st_.scratch.Allocate(s.tris.size(), nc, resolution);
    }

    [[nodiscard]] bool HasArm(OccluderSource a) const {
        if (a == OccluderSource::Curved || a == OccluderSource::HybridTemporalCurved) return field_ != nullptr;
        if (a == OccluderSource::KnnLookup) return knn_ != nullptr && !knn_->views.empty();
        return true;
    }

    /// Full render + every per-frame input. Returns false on a raster failure.
    bool Prepare(const View& v, bool havePrev, std::span<const std::uint8_t> prevVisible) {
        if (!VisibilityIdBuffer::Render(s_.tris, v.frame, cfg_,
                                        IdBufferView{ st_.fullIds, st_.fullDepth, cfg_.resolution })) {
            return false;
        }
        FrustumCandidates(v.frustum, s_.boxes, st_.cand);
        NormalizedClusterDepth(v.frame, s_.boxes, st_.cand, st_.depth);
        ClusterVisibilityFromIds(st_.fullIds, s_.set->ClusterOfTriangle(), st_.oracle);
        havePrev_ = havePrev && !prevVisible.empty();
        if (havePrev_) std::copy(prevVisible.begin(), prevVisible.end(), st_.prev.begin());
        if (field_ != nullptr) {
            field_->Coefficients(v.eye, st_.theta);
            field_->EvaluateUnits(st_.theta, v.eye, st_.key);
        }
        if (knn_ != nullptr && !knn_->views.empty()) KnnCounts(v.eye);
        return true;
    }

    /// kNN vote counts per cluster from the k nearest training-region views.
    void KnnCounts(Vector3 eye) {
        const Vector3 d = Vector3Normalize(Vector3Subtract(eye, s_.center));
        std::array<std::pair<float, std::size_t>, 64> best{};
        const std::size_t k = std::min<std::size_t>({ knnK_, best.size(), knn_->views.size() });
        std::size_t filled = 0;
        for (std::size_t i = 0; i < knn_->dir.size(); ++i) {
            const float dist = Vector3DistanceSqr(d, knn_->dir[i]);
            if (filled < k) {
                best[filled++] = { dist, i };
                std::push_heap(best.begin(), best.begin() + filled);
            } else if (dist < best[0].first) {
                std::pop_heap(best.begin(), best.begin() + filled);
                best[filled - 1] = { dist, i };
                std::push_heap(best.begin(), best.begin() + filled);
            }
        }
        std::fill(st_.knnVotes.begin(), st_.knnVotes.end(), 0u);
        for (std::size_t j = 0; j < filled; ++j) {
            const VisLabelView& lv = *knn_->views[best[j].second];
            for (std::size_t c = 0; c < st_.knnVotes.size(); ++c) st_.knnVotes[c] += lv.pixels[c] > 0 ? 1u : 0u;
        }
        knnUsed_ = static_cast<std::uint32_t>(filled);
    }

    TwoPassCounts RunArm(const View& v, OccluderSource arm, const Tuned& t, SelectResult* sel = nullptr) {
        const std::uint32_t thr = t.knnThreshold == 0 ? (knnUsed_ / 2 + 1) : t.knnThreshold;
        for (std::size_t c = 0; c < st_.vote.size(); ++c) st_.vote[c] = st_.knnVotes[c] >= thr ? 1 : 0;
        OccluderInputs in;
        in.candidate = st_.cand;
        in.normalizedDepth = st_.depth;
        if (field_ != nullptr) in.curvedKey = st_.key;
        if (havePrev_) in.prevVisible = st_.prev;
        in.knnVote = st_.vote;
        in.oracleVisible = st_.oracle;
        OccluderParams p;
        p.depthFraction = t.depthFraction;
        p.planarT = t.planarT;
        p.curvedTau = t.curvedTau;
        const SelectResult r = OccluderSelection::Select(arm, in, p, st_.rank, st_.occ);
        if (sel != nullptr) *sel = r;
        const ClusterView cv{ s_.set->ClusterOfTriangle(), s_.boxes };
        return RunTwoPass(s_.tris, cv, v.frame, cfg_, std::span<const std::uint32_t>(st_.occ.data(), r.count),
                          st_.cand, st_.fullIds, st_.scratch);
    }

    [[nodiscard]] std::span<const std::uint8_t> Oracle() const { return st_.oracle; }
    [[nodiscard]] std::span<const float> Keys() const { return st_.key; }
    [[nodiscard]] std::span<const std::uint8_t> Candidates() const { return st_.cand; }
    [[nodiscard]] std::uint32_t KnnUsed() const { return knnUsed_; }

private:
    const Scene& s_;
    IdBufferConfig cfg_;
    const ConditionalSurfaceField* field_;
    const KnnPool* knn_;
    std::uint32_t knnK_;
    FrameState st_;
    bool havePrev_ = false;
    std::uint32_t knnUsed_ = 0;
};

/// Grid-search the arm parameters to the best median E on cold val views.
Tuned Tune(Runner& run, const std::vector<View>& val) {
    Tuned t;
    if (val.empty()) return t;
    const std::array<float, 9> grid = { 0.1f, 0.2f, 0.3f, 0.4f, 0.5f, 0.6f, 0.7f, 0.8f, 0.9f };
    std::vector<std::vector<double>> eDepth(grid.size()), ePlanar(grid.size()), eCurved(grid.size());
    std::vector<std::vector<double>> eKnn(64);
    // tau grid: quantiles of the val candidates' field values.
    std::vector<float> fValues;
    for (const View& v : val) {
        if (!run.Prepare(v, false, {})) continue;
        for (std::size_t c = 0; c < run.Candidates().size(); ++c) {
            if (run.Candidates()[c] != 0 && !run.Keys().empty() && !std::isnan(run.Keys()[c])) {
                fValues.push_back(run.Keys()[c]);
            }
        }
    }
    std::sort(fValues.begin(), fValues.end());
    std::array<float, 9> tauGrid{};
    for (std::size_t i = 0; i < grid.size(); ++i) {
        tauGrid[i] = fValues.empty() ? 0.0f : fValues[std::min(fValues.size() - 1, std::size_t(grid[i] * fValues.size()))];
    }
    const bool curved = run.HasArm(OccluderSource::Curved) && !fValues.empty();
    const bool knn = run.HasArm(OccluderSource::KnnLookup);
    for (const View& v : val) {
        if (!run.Prepare(v, false, {})) continue;
        for (std::size_t i = 0; i < grid.size(); ++i) {
            Tuned x;
            x.depthFraction = grid[i];
            eDepth[i].push_back(run.RunArm(v, OccluderSource::DepthHeuristic, x).efficiency);
            x.planarT = grid[i];
            ePlanar[i].push_back(run.RunArm(v, OccluderSource::Planar, x).efficiency);
            if (curved) {
                x.curvedTau = tauGrid[i];
                eCurved[i].push_back(run.RunArm(v, OccluderSource::Curved, x).efficiency);
            }
        }
        if (knn) {
            for (std::uint32_t m = 1; m <= run.KnnUsed() && m < eKnn.size(); ++m) {
                Tuned x;
                x.knnThreshold = m;
                eKnn[m].push_back(run.RunArm(v, OccluderSource::KnnLookup, x).efficiency);
            }
        }
    }
    auto argmax = [](const std::vector<std::vector<double>>& e) {
        std::size_t best = 0;
        double bestMed = -1.0;
        for (std::size_t i = 0; i < e.size(); ++i) {
            if (e[i].empty()) continue;
            const double m = Median(e[i]);
            if (m > bestMed) { bestMed = m; best = i; }
        }
        return best;
    };
    t.depthFraction = grid[argmax(eDepth)];
    t.planarT = grid[argmax(ePlanar)];
    if (curved) t.curvedTau = tauGrid[argmax(eCurved)];
    if (knn) t.knnThreshold = static_cast<std::uint32_t>(std::max<std::size_t>(1, argmax(eKnn)));
    t.tuned = true;
    return t;
}

struct ArmStats {
    std::vector<double> e;
    std::uint64_t frames = 0, lossless = 0, fellBack = 0, drawn = 0, w1 = 0;
};

int RunOccluders(int argc, char** argv) {
    const Args args(argc, argv);
    const std::string outDir = args.Str("out-dir");
    if (outDir.empty()) {
        std::fprintf(stderr, "occluders: --out-dir is required\n");
        return kExitUsage;
    }
    const bool smoke = args.Has("smoke");
    const std::string meshArg = args.Str("mesh", "bunny");
    const std::string labelsPath = args.Str("labels");
    const std::string fieldPath = args.Str("field");
    auto resolution = static_cast<std::uint32_t>(args.Int("resolution", smoke ? 64 : 256));
    const auto cold = static_cast<std::uint32_t>(args.Int("cold", smoke ? 8 : 256));
    const auto ringFrames = static_cast<std::uint32_t>(args.Int("ring-frames", smoke ? 24 : 360));
    const auto jumpEvery = static_cast<std::uint32_t>(args.Int("jump-every", smoke ? 6 : 30));
    const auto jumpDeg = static_cast<float>(args.Num("jump-deg", 15.0));
    const auto ringElev = static_cast<float>(args.Num("ring-elev", 60.0));
    const auto valCount = static_cast<std::uint32_t>(args.Int("val", smoke ? 8 : 64));
    const auto knnK = static_cast<std::uint32_t>(args.Int("knn-k", 8));
    const auto perCluster = static_cast<std::uint32_t>(args.Int("cluster", 64));
    const auto fovy = static_cast<float>(args.Num("fovy", 45.0));
    for (const auto& k : args.Unused()) {
        std::fprintf(stderr, "occluders: unknown argument --%s\n", k.c_str());
        return kExitUsage;
    }
    const auto t0 = std::chrono::steady_clock::now();

    render::MeshLoadResult load = LoadMesh(meshArg);
    if (!load.ok || load.mesh.Empty()) {
        std::fprintf(stderr, "occluders: cannot load mesh '%s'\n", meshArg.c_str());
        return kExitUsage;
    }
    Scene s;
    s.center = load.mesh.Center();
    s.radius = load.mesh.BoundingRadius();
    s.fovy = fovy;
    (void)MeshWindingCheck::CheckAndRepair(load.mesh.triangles, s.tris);
    s.set = std::make_unique<TriangleClusterSet>(TriangleClusterSet::Build(s.tris, { perCluster }));
    s.boxes = ClusterBoxes(*s.set);
    const std::size_t nc = s.boxes.size();

    camera::OrbitParams op;
    op.count = 64;
    op.fovyDeg = fovy;
    const auto ref = camera::OrbitRig::Generate(load.mesh.bounds, op);
    if (ref.empty()) {
        std::fprintf(stderr, "occluders: orbit generation failed\n");
        return kExitError;
    }
    s.orbitDist = Vector3Distance(ref[0].position, s.center);

    // Optional labels: kNN pool + val views (training region only).
    VisLabelData labels;
    KnnPool pool;
    std::vector<View> val;
    if (!labelsPath.empty()) {
        std::string err;
        if (!VisibilityLabelFile::Read(labelsPath, labels, &err)) {
            std::fprintf(stderr, "occluders: cannot read labels '%s': %s\n", labelsPath.c_str(), err.c_str());
            return kExitUsage;
        }
        const auto centroids = s.set->Centroids();
        bool match = labels.header.unitKind == VisUnitKind::Cluster && labels.header.unitCount == nc &&
                     labels.unitPoints.size() == nc;
        for (std::size_t c = 0; match && c < nc; ++c) {
            match = Vector3Distance(labels.unitPoints[c], centroids[c]) <= 1e-5f * std::max(1.0f, s.radius);
        }
        if (!match) {
            std::fprintf(stderr, "occluders: labels do not match this mesh's clustering (unit count %u vs %zu)\n",
                         labels.header.unitCount, nc);
            return kExitUsage;
        }
        if (labels.header.resolution != 0 && !args.Has("resolution")) resolution = labels.header.resolution;
        std::size_t trainSeen = 0;
        for (std::size_t v = 0; v < labels.views.size(); ++v) {
            const Vector3 eye = labels.Eye(v);
            if (DirY(s, eye) > kCapY) continue; // held-out cap: never a neighbour, never val
            if ((trainSeen++ % 8) == 0 && val.size() < valCount) {
                View vv = MakeView(s, eye);
                vv.cold = true;
                val.push_back(vv);
                continue; // a val view is not its own neighbour
            }
            pool.dir.push_back(Vector3Normalize(Vector3Subtract(eye, s.center)));
            pool.views.push_back(&labels.views[v]);
        }
    } else {
        camera::OrbitParams vp = op;
        vp.count = static_cast<int>(valCount) * 4;
        vp.relaxSeed = 9201;
        for (const auto& p : camera::OrbitRig::Generate(load.mesh.bounds, vp)) {
            if (DirY(s, p.position) > kCapY || val.size() >= valCount) continue;
            View vv = MakeView(s, p.position);
            vv.cold = true;
            val.push_back(vv);
        }
    }

    // Optional trained field over the cluster centroids.
    std::optional<ConditionalSurfaceField> field;
    if (!fieldPath.empty()) {
        FieldParams fp;
        std::string err;
        if (!LoadFieldFile(fieldPath, fp, &err)) {
            std::fprintf(stderr, "occluders: cannot read field '%s': %s\n", fieldPath.c_str(), err.c_str());
            return kExitUsage;
        }
        field.emplace(fp, s.set->Centroids());
    }

    // Workloads in the held-out cap.
    std::vector<View> wCold;
    {
        camera::OrbitParams cp = op;
        cp.count = static_cast<int>(cold) * 8 + 64;
        cp.relaxSeed = 9301;
        for (const auto& p : camera::OrbitRig::Generate(load.mesh.bounds, cp)) {
            if (DirY(s, p.position) <= kCapY || wCold.size() >= cold) continue;
            View v = MakeView(s, p.position);
            v.cold = true;
            wCold.push_back(v);
        }
    }
    const std::vector<View> wRing = RingViews(s, ringElev, ringFrames, 0, 0.0f);
    const std::vector<View> wJump = RingViews(s, ringElev, ringFrames, jumpEvery, jumpDeg);
    if (DirY(s, wRing.front().eye) <= kCapY) {
        std::fprintf(stderr, "occluders: --ring-elev %.1f is outside the held-out cap (y > %.2f)\n", ringElev, kCapY);
        return kExitUsage;
    }

    Runner run(s, resolution, field ? &*field : nullptr, pool.views.empty() ? nullptr : &pool, knnK);
    const Tuned tuned = Tune(run, val);

    fs::create_directories(outDir);
    FILE* csv = std::fopen((fs::path(outDir) / "occluders_frames.csv").string().c_str(), "w");
    if (csv == nullptr) return kExitError;
    std::fprintf(csv, "workload,frame,arm,eye_x,eye_y,eye_z,candidates,n1,w1,n2_tested,n2_drawn,visible,drawn,"
                      "efficiency,lost_pixels,covered_pixels,lossless,fell_back\n");

    struct Workload { const char* name; const std::vector<View>* views; };
    const std::array<Workload, 3> workloads = { Workload{ "W_cold", &wCold }, Workload{ "W_jump", &wJump },
                                                Workload{ "W_ring", &wRing } };
    std::array<std::array<ArmStats, kOccluderSourceCount>, 3> stats{};
    std::vector<std::uint8_t> prev(nc);
    std::uint64_t lossyFrames = 0, rasterFailures = 0;

    for (std::size_t w = 0; w < workloads.size(); ++w) {
        bool havePrev = false;
        const auto& views = *workloads[w].views;
        for (std::size_t f = 0; f < views.size(); ++f) {
            const View& v = views[f];
            const bool usePrev = havePrev && !v.cold && w != 0;
            if (!run.Prepare(v, usePrev, usePrev ? std::span<const std::uint8_t>(prev) : std::span<const std::uint8_t>{})) {
                ++rasterFailures;
                continue;
            }
            for (std::size_t a = 0; a < kArms.size(); ++a) {
                if (!run.HasArm(kArms[a])) continue;
                SelectResult sel;
                const TwoPassCounts c = run.RunArm(v, kArms[a], tuned, &sel);
                ArmStats& st = stats[w][a];
                ++st.frames;
                st.e.push_back(c.efficiency);
                st.lossless += c.lossless ? 1u : 0u;
                st.fellBack += sel.fellBack ? 1u : 0u;
                st.drawn += c.drawn;
                st.w1 += c.w1;
                if (!c.rasterOk) ++rasterFailures;
                if (!c.lossless) ++lossyFrames;
                std::fprintf(csv, "%s,%zu,%s,%.6g,%.6g,%.6g,%u,%u,%u,%u,%u,%u,%u,%.6f,%llu,%llu,%d,%d\n",
                             workloads[w].name, f, OccluderSourceName(kArms[a]), v.eye.x, v.eye.y, v.eye.z,
                             c.candidates, c.n1, c.w1, c.n2Tested, c.n2Drawn, c.visible, c.drawn, c.efficiency,
                             (unsigned long long)c.lostPixels, (unsigned long long)c.coveredPixels, c.lossless ? 1 : 0,
                             sel.fellBack ? 1 : 0);
            }
            std::copy(run.Oracle().begin(), run.Oracle().end(), prev.begin());
            havePrev = true;
        }
    }
    std::fclose(csv);

    // NOTE (decision A3, 2026-10-16, PROPOSED): the 5 pp margin rule below is RETIRED as a
    // flow gate. stage_occluders.py gates on oracle capture instead: curved margin / oracle
    // margin >= 0.5 on W_cold and W_jump, NOT_REACHED when the oracle margin is <= 0. The key
    // gate_g_u3_counts is kept only as tool_gate_legacy_5pp in the stage rows; it is never a verdict.
    //
    // Summary + the count part of G-U3 (plan Stage 0: on W_cold and W_jump the
    // curved arm beats max(depth heuristic, planar) by >= 5 pp of median E; on
    // W_ring the hybrid arm is within 1 pp of temporal; P = 0 on every frame).
    auto med = [&](std::size_t w, OccluderSource a) {
        const ArmStats& st = stats[w][static_cast<std::size_t>(a)];
        return st.e.empty() ? std::nan("") : Median(st.e);
    };
    const bool curvedReached = run.HasArm(OccluderSource::Curved);
    bool countsPass = lossyFrames == 0 && rasterFailures == 0 && curvedReached;
    std::string gateWhy;
    if (curvedReached) {
        for (std::size_t w : { std::size_t(0), std::size_t(1) }) {
            const double margin = med(w, OccluderSource::Curved) -
                                  std::max(med(w, OccluderSource::DepthHeuristic), med(w, OccluderSource::Planar));
            if (!(margin >= 0.05)) {
                countsPass = false;
                gateWhy += std::string(workloads[w].name) + ": curved margin " + std::to_string(margin) + " < 0.05; ";
            }
        }
        const double ringGap = med(2, OccluderSource::HybridTemporalCurved) - med(2, OccluderSource::Temporal);
        if (!(ringGap >= -0.01)) {
            countsPass = false;
            gateWhy += "W_ring: hybrid - temporal " + std::to_string(ringGap) + " < -0.01; ";
        }
    } else {
        gateWhy = "curved arm not reached (no --field)";
    }
    std::string gateStatus;
    if (smoke) gateStatus = "not_reached_smoke";
    else if (!curvedReached) gateStatus = "not_reached";
    else gateStatus = countsPass ? "counts_pass" : "counts_fail";

    std::string arms = "{";
    for (std::size_t w = 0; w < workloads.size(); ++w) {
        JsonObject wj;
        for (std::size_t a = 0; a < kArms.size(); ++a) {
            const ArmStats& st = stats[w][a];
            JsonObject aj;
            if (st.frames == 0) {
                aj.Str("status", "not_reached");
            } else {
                aj.Str("status", "measured").Int("frames", (long long)st.frames).Int("lossless_frames", (long long)st.lossless)
                    .Num("median_E", Median(st.e)).Num("p05_E", Percentile(st.e, 0.05))
                    .Num("mean_drawn", double(st.drawn) / double(st.frames)).Num("mean_W1", double(st.w1) / double(st.frames))
                    .Int("fell_back_frames", (long long)st.fellBack);
            }
            wj.Raw(OccluderSourceName(kArms[a]), aj.Dump(0));
        }
        arms += std::string(w ? ", " : "") + "\"" + workloads[w].name + "\": " + wj.Dump(0);
    }
    arms += "}";
    JsonObject tj;
    tj.Bool("tuned_on_val", tuned.tuned).Int("val_views", (long long)val.size()).Num("depth_fraction", tuned.depthFraction)
        .Num("planar_t", tuned.planarT).Num("curved_tau", tuned.curvedTau).Int("knn_threshold", (long long)tuned.knnThreshold)
        .Int("knn_k", (long long)knnK).Int("knn_pool_views", (long long)pool.views.size());
    const double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    JsonObject root;
    root.Str("tool", "nosp_svm_surface occluders").Bool("smoke", smoke).Str("mesh", load.path)
        .Int("triangles", (long long)s.tris.size()).Int("clusters", (long long)nc).Int("resolution", resolution)
        .Str("labels", labelsPath).Str("field", fieldPath).Str("power", PowerStatusLine())
        .Int("cold_views", (long long)wCold.size()).Int("ring_frames", (long long)wRing.size())
        .Int("jump_every", jumpEvery).Num("jump_deg", jumpDeg).Num("ring_elev_deg", ringElev)
        .Int("lossy_frames", (long long)lossyFrames).Int("raster_failures", (long long)rasterFailures)
        .Raw("tuning", tj.Dump(0)).Raw("arms", arms)
        .Str("gate_g_u3_counts", gateStatus).Str("gate_detail", gateWhy).Num("seconds", secs);
    if (!WriteText(fs::path(outDir) / "occluders_summary.json", root.Dump())) return kExitError;

    std::printf("occluders: %s, %zu clusters, R=%u, %zu cold / %zu ring / %zu jump frames, %.1f s\n", load.path.c_str(),
                nc, resolution, wCold.size(), wRing.size(), wJump.size(), secs);
    for (std::size_t w = 0; w < workloads.size(); ++w) {
        std::printf("  %-7s", workloads[w].name);
        for (std::size_t a = 0; a < kArms.size(); ++a) {
            if (stats[w][a].frames == 0) std::printf(" %s=n/a", OccluderSourceName(kArms[a]));
            else std::printf(" %s=%.3f", OccluderSourceName(kArms[a]), Median(stats[w][a].e));
        }
        std::printf("\n");
    }
    std::printf("  lossy frames %llu, raster failures %llu, G-U3 counts: %s %s\n", (unsigned long long)lossyFrames,
                (unsigned long long)rasterFailures, gateStatus.c_str(), gateWhy.c_str());
    return (lossyFrames == 0 && rasterFailures == 0) ? kExitOk : kExitError;
}

int RunBenchTwoPass(int argc, char** argv) {
    return nosp::benchmark::RunTwoPassOcclusionBench(argc, argv, AcLineStatus());
}

} // namespace

NOSP_SVM_SURFACE_MODE(occluders, "U3 lossless two-pass occluder counts, 8 sources (G-U3 counts)", RunOccluders);
NOSP_SVM_SURFACE_MODE(bench_twopass, "U3 GPU two-pass occlusion timing (G-U3 GPU part, AC power only)",
                      RunBenchTwoPass);

} // namespace nosp::tools::svm_surface
