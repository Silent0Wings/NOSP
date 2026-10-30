// DsbSceneStart: pure decode / snap / fallback logic (no model needed) plus the real end-to-end RunSceneStart on a
// committed tiny Model D fixture (tests/fixtures/dsb_model_tiny.onnx, see make_dsb_model_tiny.py there).
// The binary exits 77 (CTest SKIP_RETURN_CODE) ONLY when that fixture file is missing.
// The helpers live in nosp::dsb::detail (DsbSceneStart.cpp) and are re-declared here on purpose.
#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/dsb/DirectionalTreeBuilder.hpp"
#include "nosp/dsb/DsbSceneStart.hpp"
#include "nosp/dsb/SceneDescriptor.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <functional>
#include <limits>
#include <memory>
#include <vector>

namespace nosp::dsb::detail {
float SnapRootT(float t) noexcept;
bool ArgmaxFinite(const float* v, std::size_t n, std::uint8_t& idx) noexcept;
bool DecodeFaceParams(const float* modeLogits4, float rootT, const float* alphaLogits5, const float* leafLogits3,
                      DirectionalBuildParams& out) noexcept;
DirectionalBuildParams StaticParams() noexcept;
bool ApplyGuardFallback(DirectionalBuildParams& p) noexcept;
bool ValidateOutputShapes(const nosp::neural::InferenceResult& res, std::string& err);
using BuildFn = std::function<bool(const DirectionalBuildParams&, DirectionalBuildStats&, std::string&)>;
bool BuildWithGuardFallback(const BuildFn& build, DirectionalBuildParams& p, std::uint32_t& guardFallbacks,
                            std::string& err);
} // namespace nosp::dsb::detail

using namespace nosp;
using namespace nosp::dsb;

namespace {
int g_checks = 0, g_fail = 0;
#define CHECK(c)                                                                                \
    do {                                                                                        \
        ++g_checks;                                                                             \
        if (!(c)) { ++g_fail; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } \
    } while (0)
bool Near(float a, float b) { return std::fabs(a - b) < 1e-5f; }

namespace fs = std::filesystem;

fs::path FixtureDir() {
    const fs::path rel = "playground/34_directional_scene_buckets/cpp/tests/fixtures";
    if (fs::exists(rel)) return rel;
    return fs::path(__FILE__).parent_path() / "fixtures";
}

// Deterministic hand-built scene: 600 small triangles in [-5,5]^3.
DsbScene MakeScene() {
    DsbScene s;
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

PoseSetConfig SmallPoses() {
    PoseSetConfig c;
    c.directions = 64;
    c.gridM = 16;
    return c;
}

// Same descriptor stage as RunSceneStart (static SAH tree -> 6 descriptors).
bool Descriptors(const DsbScene& scene, std::vector<float>& out) {
    spatial::BuildArena arena;
    spatial::FlatBVH tree = spatial::SplitConstrainedBuilder::BuildDefaultSAH(scene.tris, spatial::BuildConfig{}, arena);
    out.assign(6 * kDescriptorV1Dims, 0.f);
    for (std::uint32_t f = 0; f < 6; ++f) {
        SceneDescriptor d{};
        std::string e;
        if (!ComputeSceneDescriptor(scene, tree, static_cast<std::uint8_t>(f), d, e)) return false;
        std::copy(d.begin(), d.end(), out.begin() + std::ptrdiff_t(f * kDescriptorV1Dims));
    }
    return true;
}
} // namespace

int main() {
    // snap: all 19 steps are fixed points; between-step values go to the nearest; out of range clamps
    for (std::uint32_t s = 0; s < kRootTSteps; ++s) {
        const float t = 0.1f + 0.8f * static_cast<float>(s) / 18.0f;
        CHECK(Near(detail::SnapRootT(t), t));
        CHECK(Near(detail::SnapRootT(t + 0.4f * 0.8f / 18.0f), t));
    }
    CHECK(Near(detail::SnapRootT(-1.0f), 0.1f));
    CHECK(Near(detail::SnapRootT(2.0f), 0.9f));
    CHECK(Near(detail::SnapRootT(0.5f), 0.5f));   // step 9
    CHECK(Near(detail::SnapRootT(std::numeric_limits<float>::quiet_NaN()), 0.5f));

    // decode: argmax per head, ties -> lowest
    {
        const float mode[4] = {0.f, 0.f, 3.f, 1.f}, alpha[5] = {0.f, 0.f, 0.f, 0.f, 9.f}, leaf[3] = {5.f, 5.f, 1.f};
        DirectionalBuildParams p;
        CHECK(detail::DecodeFaceParams(mode, 0.43f, alpha, leaf, p));
        CHECK(p.rootMode == RootMode::ForceY && p.alphaIdx == 4 && p.leafIdx == 0);
        CHECK(Near(p.rootT, detail::SnapRootT(0.43f)));
        const float tie[4] = {1.f, 1.f, 1.f, 1.f};
        CHECK(detail::DecodeFaceParams(tie, 0.5f, alpha, leaf, p) && p.rootMode == RootMode::Sah);
    }
    // non-finite rows are refused and leave params untouched
    {
        const float mode[4] = {0.f, std::numeric_limits<float>::infinity(), 0.f, 0.f}, alpha[5] = {1, 0, 0, 0, 0},
                    leaf[3] = {0, 1, 0};
        DirectionalBuildParams p;
        p.alphaIdx = 3;
        CHECK(!detail::DecodeFaceParams(mode, 0.5f, alpha, leaf, p));
        CHECK(p.alphaIdx == 3);
        const float okMode[4] = {1, 0, 0, 0};
        CHECK(!detail::DecodeFaceParams(okMode, std::numeric_limits<float>::quiet_NaN(), alpha, leaf, p));
    }
    // static params are the baseline id
    {
        const DirectionalBuildParams sp = detail::StaticParams();
        CHECK(sp.rootMode == RootMode::Sah && sp.alphaIdx == 0 && sp.leafIdx == 1);
    }
    // guard fallback keeps alpha / leaf, turns the forced root into Sah, only once
    {
        DirectionalBuildParams p;
        p.rootMode = RootMode::ForceZ;
        p.rootT = 0.9f;
        p.alphaIdx = 2;
        p.leafIdx = 2;
        CHECK(detail::ApplyGuardFallback(p));
        CHECK(p.rootMode == RootMode::Sah && p.alphaIdx == 2 && p.leafIdx == 2);
        CHECK(!detail::ApplyGuardFallback(p));
    }

    std::printf("test_dsb_scene_start: %d checks, %d failures\n", g_checks, g_fail);
    if (g_fail != 0) return 1;

    // ---- output shape validation: rank-2 {6, width} per head; a transposed head is refused ----
    {
        neural::InferenceResult ok;
        ok.outputs = {std::vector<float>(24), std::vector<float>(6), std::vector<float>(30), std::vector<float>(18)};
        ok.outputShapes = {{6, 4}, {6, 1}, {6, 5}, {6, 3}};
        std::string e;
        CHECK(detail::ValidateOutputShapes(ok, e));
        neural::InferenceResult tr = ok;
        tr.outputShapes[0] = {4, 6};                       // same element count, transposed
        CHECK(!detail::ValidateOutputShapes(tr, e) && e.find("root_mode_logits") != std::string::npos);
        neural::InferenceResult r1 = ok;
        r1.outputShapes[1] = {6};                          // wrong rank
        CHECK(!detail::ValidateOutputShapes(r1, e));
        neural::InferenceResult r3 = ok;
        r3.outputShapes[2] = {1, 5};                       // wrong batch
        CHECK(!detail::ValidateOutputShapes(r3, e));
        neural::InferenceResult r4 = ok;
        r4.outputs[3].pop_back();                          // short buffer
        CHECK(!detail::ValidateOutputShapes(r4, e));
        neural::InferenceResult r5 = ok;
        r5.outputShapes.pop_back();                        // missing shape
        CHECK(!detail::ValidateOutputShapes(r5, e));
        neural::InferenceResult r6 = ok;
        r6.outputs.pop_back();
        CHECK(!detail::ValidateOutputShapes(r6, e));
    }

    // ---- guard fallback fires ONLY on stats.forcedRootRefused (stubbed builder) ----
    {
        std::string e;
        std::uint32_t guard = 0;
        int calls = 0;
        // guard refusal on a forced root -> Sah, alpha / leaf kept, counted, retried once
        DirectionalBuildParams p{RootMode::ForceY, 0.9f, 3, 2};
        DirectionalBuildParams seen[2]{};
        detail::BuildFn refuseOnce = [&](const DirectionalBuildParams& bp, DirectionalBuildStats& st, std::string& er) {
            seen[calls < 2 ? calls : 1] = bp;
            if (calls++ == 0) { st.forcedRootRefused = true; er = "forced root refused by the 5% guard"; return false; }
            return true;
        };
        CHECK(detail::BuildWithGuardFallback(refuseOnce, p, guard, e));
        CHECK(calls == 2 && guard == 1);
        CHECK(seen[0].rootMode == RootMode::ForceY && seen[1].rootMode == RootMode::Sah);
        CHECK(p.rootMode == RootMode::Sah && p.alphaIdx == 3 && p.leafIdx == 2);

        // any other failure (forcedRootRefused false) is NOT a fallback: false + the original error, no retry
        guard = 0; calls = 0;
        p = DirectionalBuildParams{RootMode::ForceZ, 0.4f, 1, 0};
        detail::BuildFn hardFail = [&](const DirectionalBuildParams&, DirectionalBuildStats&, std::string& er) {
            ++calls; er = "arena exhausted"; return false;
        };
        CHECK(!detail::BuildWithGuardFallback(hardFail, p, guard, e));
        CHECK(e == "arena exhausted" && calls == 1 && guard == 0 && p.rootMode == RootMode::ForceZ);

        // a successful build never falls back
        guard = 0; calls = 0;
        detail::BuildFn fine = [&](const DirectionalBuildParams&, DirectionalBuildStats&, std::string&) { ++calls; return true; };
        CHECK(detail::BuildWithGuardFallback(fine, p, guard, e) && calls == 1 && guard == 0);

        // failure of the Sah retry itself is reported with the retry's error
        guard = 0; calls = 0;
        p = DirectionalBuildParams{RootMode::ForceX, 0.1f, 0, 1};
        detail::BuildFn retryFails = [&](const DirectionalBuildParams&, DirectionalBuildStats& st, std::string& er) {
            if (calls++ == 0) { st.forcedRootRefused = true; er = "guard"; } else er = "sah failed";
            return false;
        };
        CHECK(!detail::BuildWithGuardFallback(retryFails, p, guard, e) && e == "sah failed" && guard == 1);

        // a guard flag on an already-Sah build cannot be fixed by a fallback: error, no retry, not counted
        guard = 0; calls = 0;
        p = DirectionalBuildParams{};
        detail::BuildFn sahRefused = [&](const DirectionalBuildParams&, DirectionalBuildStats& st, std::string& er) {
            ++calls; st.forcedRootRefused = true; er = "weird"; return false;
        };
        CHECK(!detail::BuildWithGuardFallback(sahRefused, p, guard, e) && calls == 1 && guard == 0);
    }

    std::printf("test_dsb_scene_start: %d checks, %d failures\n", g_checks, g_fail);
    if (g_fail != 0) return 1;

    // ---- end-to-end RunSceneStart on the committed tiny Model D ----
    const fs::path dir = FixtureDir();
    const fs::path onnx = dir / "dsb_model_tiny.onnx";
    if (!fs::exists(onnx)) {
        std::printf("SKIP: RunSceneStart end-to-end (fixture missing: %s)\n", onnx.string().c_str());
        return 77;
    }
    const DsbScene scene = MakeScene();
    std::vector<float> desc;
    CHECK(Descriptors(scene, desc));
    if (const char* dump = std::getenv("NOSP_DSB_DUMP_DESCRIPTORS")) {   // fixture regeneration step (see make_dsb_model_tiny.py)
        std::ofstream f(dump, std::ios::binary | std::ios::trunc);
        f.write(reinterpret_cast<const char*>(desc.data()), std::streamsize(desc.size() * sizeof(float)));
        std::printf("wrote descriptors to %s\n", dump);
    }
    // The committed descriptors pin the scene -> descriptor stage: drift = regenerate the fixtures.
    {
        std::ifstream f(dir / "dsb_tiny_scene_descriptors.bin", std::ios::binary);
        std::vector<float> want(desc.size());
        f.read(reinterpret_cast<char*>(want.data()), std::streamsize(want.size() * sizeof(float)));
        CHECK(f.gcount() == std::streamsize(want.size() * sizeof(float)));
        double worst = 0;
        for (std::size_t i = 0; i < want.size() && i < desc.size(); ++i)
            worst = std::fmax(worst, std::fabs(double(want[i]) - double(desc[i])) / (1.0 + std::fabs(double(want[i]))));
        if (worst > 1e-4) std::fprintf(stderr, "descriptor drift %.3g: regenerate fixtures (make_dsb_model_tiny.py)\n", worst);
        CHECK(worst <= 1e-4);
    }

    struct Exp { int face, mode; float t; int alpha, leaf; };
    std::vector<Exp> expected;
    {
        std::ifstream f(dir / "dsb_model_tiny_expected.txt");
        Exp x{};
        while (f >> x.face >> x.mode >> x.t >> x.alpha >> x.leaf) expected.push_back(x);
    }
    CHECK(expected.size() == 6);

    std::unique_ptr<neural::OnnxRuntimeBridge> bridge;
    try {
        bridge = std::make_unique<neural::OnnxRuntimeBridge>(onnx.string());
    } catch (const std::exception& ex) {
        std::fprintf(stderr, "cannot load fixture: %s\n", ex.what());
    }
    CHECK(bridge && bridge->IsInitialized());
    if (bridge && expected.size() == 6) {
        std::optional<DsbBucketRuntime> rt;
        SceneStartReport rep;
        std::string err;
        CHECK(RunSceneStart(scene, *bridge, SmallPoses(), rt, rep, err));
        if (!err.empty()) std::fprintf(stderr, "err=%s\n", err.c_str());
        CHECK(rt.has_value());
        CHECK(rep.params.size() == 6);
        CHECK(rep.nonFiniteFallbacks == 0);
        CHECK(rep.fallbacks == rep.guardFallbacks + rep.nonFiniteFallbacks);
        std::uint32_t guardFaces = 0;
        for (std::uint32_t f = 0; f < 6; ++f) {
            const DirectionalBuildParams& p = rep.params[f];
            const Exp& x = expected[f];
            CHECK(p.alphaIdx == x.alpha && p.leafIdx == x.leaf);
            const bool same = int(p.rootMode) == x.mode && (x.mode == 0 || Near(p.rootT, x.t));
            // the only allowed difference to the Python decode is a guard fallback: Sah, same alpha / leaf
            if (!same) {
                ++guardFaces;
                CHECK(x.mode != 0 && p.rootMode == RootMode::Sah);
            }
        }
        CHECK(guardFaces == rep.guardFallbacks);
        std::printf("RunSceneStart e2e: params [");
        for (const auto& p : rep.params) std::printf(" (%d %.4f %d %d)", int(p.rootMode), p.rootT, p.alphaIdx, p.leafIdx);
        std::printf(" ] guardFallbacks=%u nonFinite=%u\n", rep.guardFallbacks, rep.nonFiniteFallbacks);

        // a non-guard failure returns false: too few directions leave a face empty, refused with an error
        PoseSetConfig tiny;
        tiny.directions = 1;
        std::optional<DsbBucketRuntime> rt2;
        SceneStartReport rep2;
        std::string err2;
        CHECK(!RunSceneStart(scene, *bridge, tiny, rt2, rep2, err2));
        CHECK(!rt2.has_value() && !err2.empty());
        DsbScene none;   // empty scene refused
        CHECK(!RunSceneStart(none, *bridge, SmallPoses(), rt2, rep2, err2) && !rt2.has_value());

        // Guard refusal through the real model + real builder: 600 triangles packed in a corner plus three far
        // outliers stretch the bounds, so every forced root (t in [0.1, 0.9]) leaves < 5 % on one side -> refused ->
        // Sah keeping alpha / leaf, counted in guardFallbacks. (The model's params on this scene are not pinned.)
        {
            DsbScene packed = scene;
            for (auto& t : packed.tris)
                for (Vector3* v : {&t.v0, &t.v1, &t.v2}) *v = {(v->x + 5.f) * 0.05f, (v->y + 5.f) * 0.05f, (v->z + 5.f) * 0.05f};
            const float far = 100.f;
            packed.tris.push_back({{far, far, far}, {far + 1, far, far}, {far, far + 1, far}});
            packed.tris.push_back({{far, far, far + 2}, {far + 1, far, far + 2}, {far, far + 1, far + 2}});
            packed.tris.push_back({{far, far + 2, far}, {far + 1, far + 2, far}, {far, far + 3, far}});
            packed.triInstance.assign(packed.tris.size(), 0);
            Vector3 lo{1e9f, 1e9f, 1e9f}, hi{-1e9f, -1e9f, -1e9f};
            for (const auto& t : packed.tris)
                for (const Vector3& v : {t.v0, t.v1, t.v2}) {
                    lo = {std::fmin(lo.x, v.x), std::fmin(lo.y, v.y), std::fmin(lo.z, v.z)};
                    hi = {std::fmax(hi.x, v.x), std::fmax(hi.y, v.y), std::fmax(hi.z, v.z)};
                }
            packed.bounds = BoundingBox{lo, hi};
            std::optional<DsbBucketRuntime> rt3;
            SceneStartReport rep3;
            std::string err3;
            const bool ok3 = RunSceneStart(packed, *bridge, SmallPoses(), rt3, rep3, err3);
            if (!ok3) std::fprintf(stderr, "packed err=%s\n", err3.c_str());
            std::printf("packed scene: ok=%d guardFallbacks=%u nonFinite=%u\n", int(ok3), rep3.guardFallbacks, rep3.nonFiniteFallbacks);
            CHECK(ok3 && rt3.has_value());
            CHECK(rep3.guardFallbacks >= 1);
            CHECK(rep3.fallbacks == rep3.guardFallbacks + rep3.nonFiniteFallbacks);
        }
    }

    std::printf("test_dsb_scene_start e2e: %d checks, %d failures\n", g_checks, g_fail);
    return g_fail != 0 ? 1 : 0;
}
