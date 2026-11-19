// GatedSceneStart (idea 35): the gated scene start against idea 34's E2 (dsb::RunSceneStart) on the committed tiny
// Model D fixture (playground/34_directional_scene_buckets/cpp/tests/fixtures/dsb_model_tiny.onnx, read in place, not
// copied). The binary exits 77 (CTest SKIP_RETURN_CODE) ONLY when that fixture file is missing.
// Gates are hand-made KbgModel values (one cluster, one tier) or the decisions are supplied directly.
#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/dsb/DirectionalTreeBuilder.hpp"
#include "nosp/dsb/DsbSceneStart.hpp"
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/kbg/BucketGate.hpp"
#include "nosp/kbg/ClusterLabels.hpp"
#include "nosp/kbg/GateFeatures.hpp"
#include "nosp/kbg/GatedSceneStart.hpp"
#include "nosp/kbg/KbgBucketRuntime.hpp"
#include "nosp/kbg/KbgFile.hpp"
#include "nosp/neural/OnnxRuntimeBridge.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <exception>
#include <filesystem>
#include <memory>
#include <optional>
#include <string>
#include <utility>
#include <vector>

namespace {
int g_checks = 0, g_fail = 0;
#define CHECK(c)                                                                                \
    do {                                                                                        \
        ++g_checks;                                                                             \
        if (!(c)) { ++g_fail; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } \
    } while (0)

namespace dsb = nosp::dsb;
namespace kbg = nosp::kbg;
namespace spatial = nosp::spatial;
namespace neural = nosp::neural;
namespace fs = std::filesystem;

using Decisions = std::array<kbg::GateDecision, dsb::kFaceCount>;

bool Near(float a, float b) { return std::fabs(a - b) < 1e-5f; }

fs::path FixtureOnnx() {
    const fs::path rel = "playground/34_directional_scene_buckets/cpp/tests/fixtures/dsb_model_tiny.onnx";
    if (fs::exists(rel)) return rel;
    // __FILE__ = <repo>/playground/35_kmeans_bucket_gate/cpp/tests/<this file>; four parents up is <repo>/playground.
    return fs::path(__FILE__).parent_path().parent_path().parent_path().parent_path() /
           "34_directional_scene_buckets/cpp/tests/fixtures/dsb_model_tiny.onnx";
}

// Deterministic hand-built scene: 600 small triangles in [-5,5]^3 (same generator as test_dsb_scene_start.cpp).
dsb::DsbScene MakeScene() {
    dsb::DsbScene s;
    std::uint64_t st = 12345;
    auto next = [&] {
        st = st * 6364136223846793005ull + 1442695040888963407ull;
        return float((st >> 40) & 0xFFFFFF) / float(0x1000000);
    };
    for (int i = 0; i < 600; ++i) {
        const Vector3 c{next() * 10.f - 5.f, next() * 10.f - 5.f, next() * 10.f - 5.f};
        auto o = [&] { return Vector3{(next() - .5f) * .6f, (next() - .5f) * .6f, (next() - .5f) * .6f}; };
        const Vector3 a = o(), b = o(), d = o();
        s.tris.push_back({{c.x + a.x, c.y + a.y, c.z + a.z}, {c.x + b.x, c.y + b.y, c.z + b.z},
                          {c.x + d.x, c.y + d.y, c.z + d.z}});
        s.triInstance.push_back(0);
    }
    Vector3 lo{1e9f, 1e9f, 1e9f}, hi{-1e9f, -1e9f, -1e9f};
    for (const auto& t : s.tris)
        for (const Vector3& v : {t.v0, t.v1, t.v2}) {
            lo = {std::fmin(lo.x, v.x), std::fmin(lo.y, v.y), std::fmin(lo.z, v.z)};
            hi = {std::fmax(hi.x, v.x), std::fmax(hi.y, v.y), std::fmax(hi.z, v.z)};
        }
    s.bounds = BoundingBox{lo, hi};
    return s;
}

dsb::PoseSetConfig SmallPoses() {
    dsb::PoseSetConfig c;
    c.directions = 64;
    c.gridM = 16;
    return c;
}

bool SameParams(const dsb::DirectionalBuildParams& a, const dsb::DirectionalBuildParams& b) {
    return a.rootMode == b.rootMode && a.alphaIdx == b.alphaIdx && a.leafIdx == b.leafIdx && Near(a.rootT, b.rootT);
}

bool SameVec(const Vector3& a, const Vector3& b) { return a.x == b.x && a.y == b.y && a.z == b.z; }

// Field by field over every BvhNode (box, leftOrFirst, count, axis, pad) and the primitive index array.
bool SameTree(const spatial::FlatBVH& a, const spatial::FlatBVH& b) {
    if (a.nodes.size() != b.nodes.size() || a.primIndices != b.primIndices) return false;
    for (std::size_t i = 0; i < a.nodes.size(); ++i) {
        const spatial::BvhNode& x = a.nodes[i];
        const spatial::BvhNode& y = b.nodes[i];
        if (!SameVec(x.box.min, y.box.min) || !SameVec(x.box.max, y.box.max) || x.leftOrFirst != y.leftOrFirst ||
            x.count != y.count || x.axis != y.axis || x.pad != y.pad) {
            return false;
        }
    }
    return true;
}

kbg::GateDecision Dec(kbg::Tier tier, dsb::DirectionalBuildParams p = {}) {
    kbg::GateDecision d;
    d.tier = tier;
    d.params = p;
    return d;
}

Decisions Uniform(kbg::Tier tier, dsb::DirectionalBuildParams p = {}) {
    Decisions d;
    for (auto& x : d) x = Dec(tier, p);
    return d;
}

// One cluster, every descriptor inside its radius, so every bucket gets this tier.
kbg::BucketGate MakeGate(kbg::Tier tier, std::uint32_t candidateId) {
    kbg::KbgModel m;
    m.scaler.invStd.fill(1.0);
    m.centroids.push_back(kbg::GateFeatures{});
    kbg::ClusterRecord c;
    c.rows = 12;
    c.bases = 2;
    c.radius = 1e9;
    c.tier = tier;
    c.candidateId = candidateId;
    m.clusters.push_back(c);
    return kbg::BucketGate(std::move(m));
}

int Finish() {
    std::printf("test_gated_scene_start: %d checks, %d failures\n", g_checks, g_fail);
    return g_fail != 0 ? 1 : 0;
}
} // namespace

int main() {
    const fs::path onnx = FixtureOnnx();
    if (!fs::exists(onnx)) {
        std::printf("SKIP: gated scene start (fixture missing: %s)\n", onnx.string().c_str());
        return 77;
    }

    std::unique_ptr<neural::OnnxRuntimeBridge> holder;
    try {
        holder = std::make_unique<neural::OnnxRuntimeBridge>(onnx.string());
    } catch (const std::exception& ex) {
        std::fprintf(stderr, "cannot load fixture: %s\n", ex.what());
    }
    CHECK(holder && holder->IsInitialized());
    if (!holder) return Finish();
    // The move constructor hands the session to `model` and leaves `holder` uninitialised: a real uninitialised bridge.
    neural::OnnxRuntimeBridge model(std::move(*holder));
    neural::OnnxRuntimeBridge& uninit = *holder;
    CHECK(model.IsInitialized());
    CHECK(!uninit.IsInitialized());

    const dsb::DsbScene scene = MakeScene();
    const dsb::PoseSetConfig poses = SmallPoses();
    std::string err;

    // E2 reference: idea 34's always-run-model start.
    std::optional<dsb::DsbBucketRuntime> e2;
    dsb::SceneStartReport e2rep;
    CHECK(dsb::RunSceneStart(scene, model, poses, e2, e2rep, err));
    if (!e2) return Finish();

    const Decisions t2all = Uniform(kbg::Tier::RunModel);
    const kbg::BucketGate gateT2 = MakeGate(kbg::Tier::RunModel, 1);
    const kbg::BucketGate gateT0 = MakeGate(kbg::Tier::ReuseStatic, 1);
    const dsb::DirectionalBuildParams p1{dsb::RootMode::Sah, 0.5f, 2, 0};
    const dsb::DirectionalBuildParams p4{dsb::RootMode::Sah, 0.5f, 4, 2};

    // (1) all-T2 decisions == E2: params and tree bytes, every face and the static tree.
    std::optional<kbg::KbgBucketRuntime> allT2;
    kbg::GatedStartReport r1;
    CHECK(kbg::RunSceneStartWithDecisions(scene, t2all, model, poses, allT2, r1, err));
    if (!allT2) return Finish();
    CHECK(r1.t2 == 6 && r1.t0 == 0 && r1.t1 == 0);
    CHECK(r1.onnxCalls == 1 && r1.treesBuilt == 6);
    CHECK(r1.guardFallbacks == e2rep.guardFallbacks);
    CHECK(r1.nonFiniteFallbacks == e2rep.nonFiniteFallbacks && r1.fallbacks == e2rep.fallbacks);
    CHECK(SameTree(allT2->StaticTree(), e2->StaticTree()));
    for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
        const auto fu = static_cast<std::uint8_t>(f);
        CHECK(SameParams(r1.params[f], e2rep.params[f]));
        CHECK(!allT2->UsesStatic(fu));
        CHECK(allT2->ServedTree(fu).nodes.size() > 1);
        CHECK(SameTree(allT2->ServedTree(fu), e2->Tree(fu)));
    }

    // (1b) the same through RunGatedSceneStart with a hand-made gate that decides RunModel for every bucket.
    std::optional<kbg::KbgBucketRuntime> gt2;
    kbg::GatedStartReport rg;
    CHECK(kbg::RunGatedSceneStart(scene, gateT2, model, poses, gt2, rg, err));
    if (!gt2) return Finish();
    CHECK(rg.t2 == 6 && rg.onnxCalls == 1 && rg.treesBuilt == 6);
    for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
        const auto fu = static_cast<std::uint8_t>(f);
        CHECK(rg.decisions[f].tier == kbg::Tier::RunModel);
        CHECK(SameParams(rg.params[f], e2rep.params[f]));
        CHECK(SameTree(gt2->ServedTree(fu), e2->Tree(fu)));
    }

    // (2) a sub-batch [3, 35] (T2 on faces 0, 2, 5) decodes to the same params as those rows of the full [6, 35] batch.
    Decisions sub = Uniform(kbg::Tier::ReuseStatic);
    sub[0].tier = kbg::Tier::RunModel;
    sub[2].tier = kbg::Tier::RunModel;
    sub[5].tier = kbg::Tier::RunModel;
    std::optional<kbg::KbgBucketRuntime> subRt;
    kbg::GatedStartReport r2;
    CHECK(kbg::RunSceneStartWithDecisions(scene, sub, model, poses, subRt, r2, err));
    if (!subRt) return Finish();
    CHECK(r2.t2 == 3 && r2.t0 == 3 && r2.onnxCalls == 1 && r2.treesBuilt == 3);
    const std::array<std::uint32_t, 3> t2Faces{0, 2, 5};
    for (std::uint32_t f : t2Faces) {
        const auto fu = static_cast<std::uint8_t>(f);
        CHECK(SameParams(r2.params[f], e2rep.params[f]));
        CHECK(SameTree(subRt->ServedTree(fu), e2->Tree(fu)));
    }
    for (std::uint32_t f : {1u, 3u, 4u}) CHECK(subRt->UsesStatic(static_cast<std::uint8_t>(f)));

    // (3) all-T0: no inference, no build, no workload, every face served by the static tree; uninitialised model.
    std::optional<kbg::KbgBucketRuntime> rt0;
    kbg::GatedStartReport r3;
    CHECK(kbg::RunSceneStartWithDecisions(scene, Uniform(kbg::Tier::ReuseStatic), uninit, poses, rt0, r3, err));
    if (!rt0) return Finish();
    CHECK(r3.onnxCalls == 0 && r3.treesBuilt == 0 && r3.t0 == 6);
    CHECK(r3.workloadMs == 0.0 && r3.inferenceMs == 0.0);
    CHECK(rt0->StaticTree().nodes.size() > 1);
    CHECK(SameTree(rt0->StaticTree(), e2->StaticTree()));
    for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
        const auto fu = static_cast<std::uint8_t>(f);
        CHECK(rt0->UsesStatic(fu));
        CHECK(SameTree(rt0->ServedTree(fu), rt0->StaticTree()));
        CHECK(SameParams(r3.params[f], dsb::DirectionalBuildParams{}));
    }
    // the same through RunGatedSceneStart with an all-T0 gate and an uninitialised model
    std::optional<kbg::KbgBucketRuntime> gt0;
    kbg::GatedStartReport rg0;
    CHECK(kbg::RunGatedSceneStart(scene, gateT0, uninit, poses, gt0, rg0, err));
    CHECK(gt0.has_value() && rg0.t0 == 6 && rg0.onnxCalls == 0 && rg0.treesBuilt == 0 && rg0.workloadMs == 0.0);

    // (4) mixed tiers: T0 {0, 3}, T1 {1, 4}, T2 {2, 5}; counts, one call, four trees; less memory than all-T2.
    Decisions mixed = Uniform(kbg::Tier::ReuseStatic);
    mixed[1] = Dec(kbg::Tier::CentroidParams, p1);
    mixed[4] = Dec(kbg::Tier::CentroidParams, p4);
    mixed[2] = Dec(kbg::Tier::RunModel);
    mixed[5] = Dec(kbg::Tier::RunModel);
    std::optional<kbg::KbgBucketRuntime> mx;
    kbg::GatedStartReport r4;
    CHECK(kbg::RunSceneStartWithDecisions(scene, mixed, model, poses, mx, r4, err));
    if (!mx) return Finish();
    CHECK(r4.t0 == 2 && r4.t1 == 2 && r4.t2 == 2);
    CHECK(r4.onnxCalls == 1 && r4.treesBuilt == 4);
    CHECK(mx->UsesStatic(0) && mx->UsesStatic(3));
    CHECK(!mx->UsesStatic(1) && !mx->UsesStatic(2) && !mx->UsesStatic(4) && !mx->UsesStatic(5));
    CHECK(SameParams(r4.params[1], p1) && SameParams(r4.params[4], p4));
    CHECK(SameTree(mx->ServedTree(2), e2->Tree(2)));
    CHECK(SameTree(mx->ServedTree(0), mx->StaticTree()));
    CHECK(mx->MemoryBytes() < allT2->MemoryBytes());

    // (5) T2 with an uninitialised model is an error (no tree output); T1-only needs no model (checked in (6)).
    std::optional<kbg::KbgBucketRuntime> bad;
    kbg::GatedStartReport r5;
    Decisions oneT2 = Uniform(kbg::Tier::ReuseStatic);
    oneT2[3] = Dec(kbg::Tier::RunModel);
    CHECK(!kbg::RunSceneStartWithDecisions(scene, oneT2, uninit, poses, bad, r5, err));
    CHECK(!bad.has_value() && !err.empty());
    CHECK(r5.t2 == 1 && r5.onnxCalls == 0);
    CHECK(!kbg::RunSceneStartWithDecisions(scene, t2all, uninit, poses, bad, r5, err) && !bad.has_value());
    CHECK(!kbg::RunGatedSceneStart(scene, gateT2, uninit, poses, bad, r5, err) && !bad.has_value());

    // (6) T1 decisions with an uninitialised model: no call, six trees, each identical to DirectionalTreeBuilder::Build
    // with those params on the same face rays.
    std::optional<kbg::KbgBucketRuntime> t1rt;
    kbg::GatedStartReport r6;
    CHECK(kbg::RunSceneStartWithDecisions(scene, Uniform(kbg::Tier::CentroidParams, p1), uninit, poses, t1rt, r6, err));
    if (!t1rt) return Finish();
    CHECK(r6.t1 == 6 && r6.onnxCalls == 0 && r6.treesBuilt == 6);
    std::array<dsb::FaceWorkload, dsb::kFaceCount> wl;
    CHECK(dsb::BuildFaceWorkloads(scene, poses, wl, err));
    for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
        const auto fu = static_cast<std::uint8_t>(f);
        spatial::BuildArena refArena;
        spatial::FlatBVH ref;
        std::string e;
        CHECK(dsb::DirectionalTreeBuilder::Build(scene.tris, wl[f].rays, p1, spatial::BuildConfig{}, refArena, ref, e));
        CHECK(ref.nodes.size() > 1);
        CHECK(!t1rt->UsesStatic(fu));
        CHECK(SameTree(t1rt->ServedTree(fu), ref));
    }

    // (7) empty scene refused, for both entry points, with an error and no runtime.
    dsb::DsbScene none;
    std::optional<kbg::KbgBucketRuntime> nrt;
    kbg::GatedStartReport r7;
    CHECK(!kbg::RunSceneStartWithDecisions(none, t2all, model, poses, nrt, r7, err));
    CHECK(!nrt.has_value() && err.find("empty") != std::string::npos);
    CHECK(!kbg::RunGatedSceneStart(none, gateT0, uninit, poses, nrt, r7, err) && !nrt.has_value());

    return Finish();
}
