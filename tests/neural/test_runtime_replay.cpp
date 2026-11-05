// test_runtime_replay.cpp -- runtime-inference-replay-runner HTP
// (plan_runtime_inference_replay_runner.md §5), with a deterministic fake
// predictor so the gating logic is tested without a model file.
//
//  U static_path_zero_inferences   static: 1 inference (frame 0), 0 afterwards
//  U jitter_below_threshold        jitter (0.1 deg): 1 inference
//  U revisit_hits_cache            return leg: cache hit rate >= 0.9, inferences
//                                  <= 10 % of the outbound leg's
//  U stabilizer_rate_cap           fast orbit: rebuilds/s <= 15
//  U gating_order                  per frame: no work without the gate; a cache hit
//                                  runs no predictor; a suppressed rebuild keeps the tree
//  G benefit_measured_on_same_rays every row has cost_tree and cost_sah; a SAH-only
//                                  controller gives cost_tree == cost_sah exactly
//  G no_stub_symbols               the runner sources name no StubPredictor
//  D csv_deterministic             two runs -> identical CSV
//  + hooks off                     no cache / stabilizer: every open gate infers and rebuilds

#include "nosp/neural/DynamicPartitionController.hpp"
#include "nosp/neural/RuntimeReplay.hpp"
#include "nosp/camera/CameraQuaternion.hpp"
#include "nosp/neural/PoseTensorEncoder.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::neural;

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

/// Deterministic, pose-dependent predictor: axis and offset from the features.
class FakePredictor final : public SplitPredictor {
public:
    int calls = 0;
    bool Predict(std::span<const float> f, SplitPrediction& out) override {
        ++calls;
        const float s = f.empty() ? 0.0f : f[0] + 2.0f * f[2];
        out.axis = int(std::fabs(s) * 7.0f) % 3;
        out.offset = 0.35f + 0.3f * (0.5f + 0.5f * std::sin(3.0f * s));
        out.valid = true;
        return true;
    }
    const char* Name() const noexcept override { return "fake"; }
};

DynamicPartitionController::Config ConfigFor(const std::vector<spatial::Triangle>& tris) {
    const BoundingBox b = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    DynamicPartitionController::Config cc;
    const Vector3 c{ (b.min.x + b.max.x) * 0.5f, (b.min.y + b.max.y) * 0.5f, (b.min.z + b.max.z) * 0.5f };
    const float dx = b.max.x - c.x, dy = b.max.y - c.y, dz = b.max.z - c.z;
    cc.bounds = BoundingSphere{ c, std::sqrt(dx * dx + dy * dy + dz * dz) };
    return cc;
}

std::vector<ReplayRow> Run(const std::vector<spatial::Triangle>& tris, ReplayPath p, bool cache = true,
                           bool stab = true, std::uint32_t frames = 300, int* calls = nullptr) {
    DynamicPartitionController ctl(ConfigFor(tris));
    FakePredictor fake;
    ctl.SetPredictor(&fake);
    ReplayConfig cfg;
    cfg.path = p;
    cfg.frames = frames;
    cfg.rayGrid = 16;
    cfg.useCache = cache;
    cfg.useStabilizer = stab;
    auto rows = RunReplay(tris, cfg, ctl);
    if (calls) *calls = fake.calls;
    return rows;
}

std::string ReadFile(const char* path) {
    std::ifstream in(path, std::ios::binary);
    return std::string((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

} // namespace

int main() {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    CHECK(mesh.ok);
    if (!mesh.ok) return 1;
    const auto& tris = mesh.mesh.triangles;

    // static / jitter
    for (ReplayPath p : { ReplayPath::Static, ReplayPath::Jitter }) {
        int calls = 0;
        const auto rows = Run(tris, p, true, true, 300, &calls);
        ReplayConfig cfg;
        cfg.path = p;
        const ReplaySummary s = Summarize(cfg, rows);
        CHECK(s.inferences == 1);
        // 1 counted inference + 1 untimed warm-up Predict before frame 0
        // (RunReplay -> WarmUpPredictor, gate-p99-cold-start 2026-10-17).
        CHECK(calls == 2);
        CHECK(rows[0].inferenceRan && rows[0].rebuildRan);
        // Supply box / tri test counts to the gate: the counts are the costs' own
        // inputs, Ct = 1 and Ci = 1.2 as the profiler defaults, one row per frame.
        for (const ReplayRow& r : rows) {
            CHECK(r.boxTestsTree > 0 && r.boxTestsSah > 0);
            CHECK(r.costTree == float(double(r.boxTestsTree) + 1.2 * double(r.triTestsTree)));
            CHECK(r.costSah == float(double(r.boxTestsSah) + 1.2 * double(r.triTestsSah)));
        }
        const std::string countsCsv = ReplayCountsCsv(rows);
        CHECK(countsCsv.rfind("frame,box_tests_tree,tri_tests_tree,box_tests_sah,tri_tests_sah\n", 0) == 0);
        CHECK(std::size_t(std::count(countsCsv.begin(), countsCsv.end(), '\n')) == rows.size() + 1);
        std::printf("U %s: %u inference(s), %u rebuild(s) over %u frames\n", s.path.c_str(), s.inferences,
                    s.rebuilds, s.frames);
    }

    // revisit: outbound vs return leg
    {
        const auto rows = Run(tris, ReplayPath::Revisit);
        std::uint32_t outInf = 0, retInf = 0, retHits = 0;
        for (const auto& r : rows) {
            if (r.frame < 150) outInf += r.inferenceRan;
            else { retInf += r.inferenceRan; retHits += r.cacheHit; }
        }
        const double hitRate = (retHits + retInf) ? double(retHits) / double(retHits + retInf) : 0.0;
        CHECK(hitRate >= 0.9);
        CHECK(retInf * 10 <= outInf);
        std::printf("U revisit: outbound %u inferences; return leg %u inferences, %u cache hits (hit rate %.3f)\n",
                    outInf, retInf, retHits, hitRate);
    }

    // fast orbit: stabilizer rate cap
    {
        const auto rows = Run(tris, ReplayPath::FastOrbit);
        ReplayConfig cfg;
        cfg.path = ReplayPath::FastOrbit;
        const ReplaySummary s = Summarize(cfg, rows);
        CHECK(s.rebuildsPerSec <= 15.0);
        std::printf("U fast_orbit: %u gate opens, %u inferences, %u cache hits, %u rebuilds (%.2f/s), %u suppressed\n",
                    s.gateOpen, s.inferences, s.cacheHits, s.rebuilds, s.rebuildsPerSec, s.suppressed);
    }

    // gating order + same rays, every path
    for (ReplayPath p : kAllReplayPaths) {
        const auto rows = Run(tris, p);
        int bad = 0;
        for (const auto& r : rows) {
            if (!r.gate && (r.cacheHit || r.inferenceRan || r.rebuildRan)) ++bad;
            if (r.cacheHit && r.inferenceRan) ++bad;
            if (!r.stabilizerAccepted && r.rebuildRan) ++bad;
            if (!(r.costTree > 0.0f) || !(r.costSah > 0.0f)) ++bad;
        }
        CHECK(bad == 0);
    }

    // same rays: a SAH-only controller reproduces the SAH column exactly
    {
        DynamicPartitionController ctl(ConfigFor(tris));
        ctl.SetModelSource(ModelSource::BaselineSAH);
        ReplayConfig cfg;
        cfg.path = ReplayPath::Teleport;
        cfg.frames = 120;
        cfg.rayGrid = 16;
        const auto rows = RunReplay(tris, cfg, ctl);
        int differ = 0;
        for (const auto& r : rows) differ += !(r.costTree == r.costSah);
        CHECK(differ == 0);
        std::printf("G same rays: SAH-only replay, %zu frames, cost_tree == cost_sah on all\n", rows.size());
    }

    // hooks off: every open gate infers and rebuilds
    {
        const auto rows = Run(tris, ReplayPath::Teleport, false, false, 120);
        int bad = 0, gates = 0;
        for (const auto& r : rows) {
            if (r.gate) {
                ++gates;
                if (!r.inferenceRan || !r.rebuildRan || r.cacheHit || !r.stabilizerAccepted) ++bad;
            }
        }
        CHECK(gates > 1);
        CHECK(bad == 0);
    }

    // determinism
    {
        const auto a = Run(tris, ReplayPath::Revisit);
        const auto b = Run(tris, ReplayPath::Revisit);
        CHECK(ReplayCsv(a) == ReplayCsv(b));
    }

    // Pose7 (runtime-encoder-parity): EncodePose7(camera) equals
    // dataset_preprocessor.normalize_poses applied to the collector's own record
    // of that camera (center = mean position, radius = max |p - c|, as
    // compute_norm_stats), bit for bit, and the camera reproduces the record.
    {
        const std::filesystem::path ds = std::filesystem::temp_directory_path() / "nosp_pose7.nospds";
        std::error_code ec;
        for (const char* suf : { "", ".ckpt", ".provenance.json" }) std::filesystem::remove(ds.string() + suf, ec);
        spatial::DatasetGenConfig gc;
        gc.outputPath = ds;
        gc.viewCount = 12;
        gc.rayGrid = 16;
        gc.meshPath = mesh.path;
        CHECK(spatial::ComputeFileSha256Hex(mesh.path, gc.meshSha256, nullptr));
        CHECK(spatial::BatchDataCollector::Collect(gc, tris).ok);
        spatial::DatasetHeader hdr{};
        std::vector<spatial::DatasetRecord> recs;
        CHECK(spatial::DatasetFile::Read(ds, hdr, recs, nullptr));
        spatial::DatasetProvenance prov;
        CHECK(spatial::ReadProvenance(spatial::ProvenancePathFor(ds), prov, nullptr));
        std::vector<camera::OrbitPose> poses;
        std::string err;
        CHECK(spatial::RegenerateCollectorPoses(prov, poses, err));
        std::array<double, 3> c{ 0.0, 0.0, 0.0 };
        for (const auto& r : recs) { c[0] += r.pose.posX; c[1] += r.pose.posY; c[2] += r.pose.posZ; }
        for (double& v : c) v /= double(recs.size());
        double radius = 0.0;
        for (const auto& r : recs) {
            const double dx = r.pose.posX - c[0], dy = r.pose.posY - c[1], dz = r.pose.posZ - c[2];
            radius = std::max(radius, std::sqrt(dx * dx + dy * dy + dz * dz));
        }
        int recordMismatch = 0, featureMismatch = 0;
        for (std::size_t i = 0; i < recs.size() && i < poses.size(); ++i) {
            const auto& rec = recs[i].pose;
            const CameraPoseRecord again = camera::MakePoseRecordWith(poses[i].camera, rec.viewpointId,
                                                                      camera::PoseQuatConvention::DirectionYawPitch);
            if (std::memcmp(&again, &rec, sizeof(CameraPoseRecord)) != 0) ++recordMismatch;
            // normalize_poses: p_hat in float64, q / |q| with qw >= 0 in float64, cast to float32.
            float expect[7];
            expect[0] = float((double(rec.posX) - c[0]) / radius);
            expect[1] = float((double(rec.posY) - c[1]) / radius);
            expect[2] = float((double(rec.posZ) - c[2]) / radius);
            double q[4] = { rec.rotW, rec.rotX, rec.rotY, rec.rotZ };
            const double n = std::sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
            const double sgn = (q[0] / n < 0.0) ? -1.0 : 1.0;
            for (int k = 0; k < 4; ++k) expect[3 + k] = float(sgn * q[k] / n);
            float got[7];
            PoseTensorEncoder::EncodePose7(poses[i].camera, c, radius, std::span<float>(got, 7));
            if (std::memcmp(got, expect, sizeof(got)) != 0) ++featureMismatch;
        }
        CHECK(recordMismatch == 0);
        CHECK(featureMismatch == 0);
        std::printf("Pose7: %zu collector poses -> record bit-equal, features bit-equal to normalize_poses' formula\n",
                    recs.size());
        for (const char* suf : { "", ".ckpt", ".provenance.json" }) std::filesystem::remove(ds.string() + suf, ec);
    }

    // no stub in the runner sources (run with the repo root as the working directory)
    for (const char* src : { "src/neural/RuntimeReplay.cpp", "src/tools/RuntimeReplayMain.cpp", "src/neural/NeuralRuntimeDemo.cpp" }) {
        const std::string text = ReadFile(src);
        CHECK(!text.empty());
        CHECK(text.find("StubPredictor") == std::string::npos);
    }

    std::printf("runtime_replay: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
