// k-means Bucket Gate (idea 35), Stage 2 Item 7: KbgBucketRuntime serves the static tree for T0 faces.
// Hysteresis, telemetry and the zero-alloc property are idea 34's, checked against a bare DsbBucketRuntime.
#include "NoAllocTestHarness.hpp"
#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/dsb/DirectionalTreeBuilder.hpp"
#include "nosp/dsb/DsbBucketRuntime.hpp"
#include "nosp/kbg/KbgBucketRuntime.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/StructureExporters.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <span>
#include <string>
#include <utility>
#include <vector>

namespace dsb = nosp::dsb;
namespace kbg = nosp::kbg;
namespace spatial = nosp::spatial;
using spatial::FlatBVH;

namespace {

int g_checks = 0, g_fail = 0;
#define CHECK(c)                                                                                \
    do {                                                                                        \
        ++g_checks;                                                                             \
        if (!(c)) { ++g_fail; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } \
    } while (0)

// Faces 1 and 3 are T0: their trees are empty and they are served the static tree.
// Other faces hold f+1 primitive indices (1, 3, 5, 6), the static tree holds 100, as in idea 34's runtime test.
constexpr std::array<bool, dsb::kFaceCount> kUsesStatic{false, true, false, true, false, false};

std::array<FlatBVH, dsb::kFaceCount> MakeTrees() {
    std::array<FlatBVH, dsb::kFaceCount> trees;
    for (std::size_t f = 0; f < dsb::kFaceCount; ++f) {
        if (kUsesStatic[f]) continue;
        trees[f].primIndices.assign(f + 1, 0u);
    }
    return trees;
}

FlatBVH MakeStatic() {
    FlatBVH st;
    st.primIndices.assign(100, 0u);
    return st;
}

nosp::Camera3D CamAt(float x, float y, float z) {
    nosp::Camera3D c{};
    c.position = nosp::Vector3{x, y, z};
    return c;
}

// Barely dominant (margin 0.01, below 1/32): X over Y, then Y over X.
nosp::Camera3D NearX() { return CamAt(10.0f, 9.9f, 0.0f); }   // face 0
nosp::Camera3D NearY() { return CamAt(9.9f, 10.0f, 0.0f); }   // face 2

// Deterministic scene, same generators as idea 34's tree builder test.
struct Lcg {
    std::uint64_t s;
    float next() {
        s = s * 6364136223846793005ull + 1442695040888963407ull;
        return float((s >> 40) & 0xFFFFFF) / float(0x1000000);
    }
};

std::vector<spatial::Triangle> MakeMesh(std::size_t n, std::uint64_t seed) {
    Lcg r{seed};
    std::vector<spatial::Triangle> t;
    for (std::size_t i = 0; i < n; ++i) {
        const nosp::Vector3 c{r.next() * 10.f - 5.f, r.next() * 10.f - 5.f, r.next() * 10.f - 5.f};
        auto o = [&] { return nosp::Vector3{(r.next() - .5f) * .6f, (r.next() - .5f) * .6f, (r.next() - .5f) * .6f}; };
        const nosp::Vector3 a = o(), b = o(), d = o();
        t.push_back({{c.x + a.x, c.y + a.y, c.z + a.z}, {c.x + b.x, c.y + b.y, c.z + b.z},
                     {c.x + d.x, c.y + d.y, c.z + d.z}});
    }
    return t;
}

std::vector<nosp::Ray> MakeRays(std::size_t n, std::uint64_t seed) {
    Lcg r{seed};
    std::vector<nosp::Ray> rays;
    for (std::size_t i = 0; i < n; ++i) {
        nosp::Ray ray{};
        ray.position = {-12.f, (r.next() - .5f) * 10.f, (r.next() - .5f) * 10.f};
        nosp::Vector3 d{1.f, (r.next() - .5f) * .5f, (r.next() - .5f) * .5f};
        const float l = std::sqrt(d.x * d.x + d.y * d.y + d.z * d.z);
        ray.direction = {d.x / l, d.y / l, d.z / l};
        rays.push_back(ray);
    }
    return rays;
}

std::vector<nosp::Camera3D> OracleCams() {
    std::vector<nosp::Camera3D> cams;
    for (int k = 0; k < 6; ++k) {
        nosp::Camera3D cam{};
        const float ang = 0.5f * static_cast<float>(k);
        cam.position = nosp::Vector3{18.f * std::cos(ang), 3.f * static_cast<float>(k % 4) - 4.f, 18.f * std::sin(ang)};
        cam.target = nosp::Vector3{0.f, 0.f, 0.f};
        cam.up = nosp::Vector3{0.f, 1.f, 0.f};
        cam.fovy = 50.f;
        cam.projection = CAMERA_PERSPECTIVE;
        cams.push_back(cam);
    }
    return cams;
}

// Closest hit vs a brute force over every triangle; culled set vs BruteForceIndex (idea 34's parity rules).
void CheckOracle(const FlatBVH& t, const std::vector<spatial::Triangle>& tris, const std::vector<nosp::Ray>& rays,
                 const std::vector<nosp::BoundingBox>& boxes, spatial::BruteForceIndex& bf,
                 const std::vector<nosp::Camera3D>& cams) {
    for (std::size_t i = 0; i < rays.size(); i += 3) {
        const spatial::RayHit h = spatial::TraverseRay<false>(t, tris, rays[i], nullptr);
        float best = -1.f;
        for (const auto& tr : tris) {
            const float v = spatial::detail::TriIntersect(tr, rays[i]);
            if (v >= 0.f && (best < 0.f || v < best)) best = v;
        }
        CHECK(h.t == best);
    }

    spatial::CountedTree ct;
    CHECK(spatial::ExportFlatBvh(t, ct).ok());
    spatial::CullScratch cs;
    cs.Reserve(ct, boxes.size());
    std::vector<std::uint32_t> vis(boxes.size());
    for (const nosp::Camera3D& cam : cams) {
        const nosp::math::Frustum f = nosp::render::MakeFrustumFromCamera(cam, 1.0f, 0.1f, 60.f);
        std::uint32_t n = 0;
        spatial::QueryCountedTree<true>(ct, boxes, f, cs, vis, n);
        std::vector<std::size_t> want;
        bf.Query(f, want);
        std::sort(want.begin(), want.end());
        CHECK(want.size() == n);
        for (std::size_t i = 0; i < want.size() && i < n; ++i) CHECK(want[i] == vis[i]);
    }
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();

    // T0 faces are served the static tree, the others their own tree
    {
        kbg::KbgBucketRuntime kb(MakeTrees(), kUsesStatic, MakeStatic(), nosp::Vector3{0, 0, 0});
        CHECK(kb.StaticTree().primIndices.size() == 100);
        for (std::size_t fi = 0; fi < dsb::kFaceCount; ++fi) {
            const auto f = static_cast<std::uint8_t>(fi);
            CHECK(kb.UsesStatic(f) == kUsesStatic[fi]);
            if (kUsesStatic[fi]) {
                CHECK(&kb.ServedTree(f) == &kb.StaticTree());
            } else {
                CHECK(kb.ServedTree(f).primIndices.size() == fi + 1);
            }
        }
        // out-of-range face falls back to face 0, as DsbBucketRuntime::Tree does
        CHECK(&kb.ServedTree(7) == &kb.ServedTree(0));
        CHECK(kb.UsesStatic(7) == kUsesStatic[0]);

        // Update path: -X is face 1 (T0) -> static; then +X (face 0) -> own tree after priming
        const FlatBVH& t1 = kb.Update(CamAt(-5, 1, 1));
        CHECK(kb.ActiveFace() == 1);
        CHECK(&t1 == &kb.StaticTree());
        const FlatBVH& t0 = kb.Update(NearX());
        CHECK(kb.ActiveFace() == 1);   // hysteresis: a new face needs 3 frames
        CHECK(&t0 == &kb.StaticTree());
        (void)kb.Update(NearX());
        (void)kb.Update(NearX());
        const FlatBVH& t2 = kb.Update(NearX());
        CHECK(kb.ActiveFace() == 0);
        CHECK(&t2 == &kb.ServedTree(0));
        CHECK(t2.primIndices.size() == 1);
    }

    // identical ActiveFace, served tree and telemetry to a bare DsbBucketRuntime over a camera sequence
    {
        dsb::DsbBucketRuntime bare(MakeTrees(), MakeStatic(), nosp::Vector3{0, 0, 0});
        kbg::KbgBucketRuntime kb(MakeTrees(), kUsesStatic, MakeStatic(), nosp::Vector3{0, 0, 0});
        std::uint64_t s = 99;
        auto rnd = [&s]() {
            s = s * 6364136223846793005ull + 1442695040888963407ull;
            return float((s >> 40) & 0xFFFFFF) / float(0x1000000);
        };
        bool sameActive = true, sameServed = true;
        for (int i = 0; i < 400; ++i) {
            const nosp::Camera3D cam = CamAt(rnd() * 20.f - 10.f, rnd() * 20.f - 10.f, rnd() * 20.f - 10.f);
            const FlatBVH& served = kb.Update(cam);
            (void)bare.Update(cam);
            const std::uint8_t f = kb.ActiveFace();
            if (f != bare.ActiveFace()) sameActive = false;
            if (&served != &kb.ServedTree(f)) sameServed = false;
            const FlatBVH& want = kb.UsesStatic(f) ? bare.StaticTree() : bare.Tree(f);
            if (served.primIndices.size() != want.primIndices.size()) sameServed = false;
        }
        CHECK(sameActive);
        CHECK(sameServed);
        CHECK(kb.Telemetry().frames == bare.Telemetry().frames);
        CHECK(kb.Telemetry().flips == bare.Telemetry().flips);
        CHECK(kb.Telemetry().heldFrames == bare.Telemetry().heldFrames);
        CHECK(kb.Telemetry().marginFlips == bare.Telemetry().marginFlips);
        CHECK(kb.Telemetry().flips > 0);
    }

    // MemoryBytes: static (100) + non-T0 trees (1 + 3 + 5 + 6); the two empty T0 trees count 0 bytes
    {
        kbg::KbgBucketRuntime kb(MakeTrees(), kUsesStatic, MakeStatic(), nosp::Vector3{0, 0, 0});
        CHECK(kb.MemoryBytes() == (100 + 1 + 3 + 5 + 6) * sizeof(std::uint32_t));
        (void)kb.Update(NearX());
        (void)kb.Update(NearY());
        CHECK(kb.MemoryBytes() == (100 + 1 + 3 + 5 + 6) * sizeof(std::uint32_t));
    }

    // ResetRuntimeState: telemetry, active face and priming restart
    {
        kbg::KbgBucketRuntime kb(MakeTrees(), kUsesStatic, MakeStatic(), nosp::Vector3{0, 0, 0});
        (void)kb.Update(CamAt(10, 1, 0));
        (void)kb.Update(CamAt(1, 10, 0));   // margin flip to face 2
        CHECK(kb.ActiveFace() == 2);
        kb.ResetRuntimeState();
        CHECK(kb.Telemetry().frames == 0 && kb.Telemetry().flips == 0 && kb.Telemetry().marginFlips == 0);
        CHECK(kb.ActiveFace() == 0);
        const FlatBVH& t = kb.Update(CamAt(0, 0, -5));   // re-primes without a flip
        CHECK(kb.ActiveFace() == 5);
        CHECK(kb.Telemetry().flips == 0);
        CHECK(&t == &kb.ServedTree(5));
    }

    // zero allocation over 10,000 Update calls
    {
        kbg::KbgBucketRuntime kb(MakeTrees(), kUsesStatic, MakeStatic(), nosp::Vector3{0, 0, 0});
        const std::array<nosp::Camera3D, 4> cams = {NearX(), NearY(), CamAt(-5, 1, 1), CamAt(1, 10, 0)};
        (void)kb.Update(cams[0]);
        nosp::test::ResetAllocCounters();
        NOSP_EXPECT_NO_ALLOC({
            for (int i = 0; i < 10000; ++i) (void)kb.Update(cams[static_cast<std::size_t>(i) % cams.size()]);
        });
        CHECK(nosp::test::GetFailureCount() == 0);
        CHECK(kb.Telemetry().frames == 10001);
    }

    // oracle parity on a real scene: one T0 face (served the static tree) and one built face
    {
        const auto tris = MakeMesh(800, 9);
        const auto rays = MakeRays(100, 10);
        std::vector<nosp::BoundingBox> boxes;
        spatial::ComputeTriangleBounds(tris, boxes);
        spatial::BruteForceIndex bf;
        bf.Build(boxes);

        spatial::BuildArena arena;
        std::string err;
        const dsb::DirectionalBuildParams pSah{dsb::RootMode::Sah, 0.5f, 0, 1};   // the static baseline
        const dsb::DirectionalBuildParams pZ{dsb::RootMode::ForceZ, 0.5f, 2, 1};  // same params as idea 34's culled-set test
        FlatBVH staticTree, builtTree;
        CHECK(dsb::DirectionalTreeBuilder::Build(tris, rays, pSah, spatial::BuildConfig{}, arena, staticTree, err));
        CHECK(dsb::DirectionalTreeBuilder::Build(tris, rays, pZ, spatial::BuildConfig{}, arena, builtTree, err));

        std::array<FlatBVH, dsb::kFaceCount> trees;
        for (std::size_t f = 0; f < dsb::kFaceCount; ++f) {
            if (!kUsesStatic[f]) trees[f] = builtTree;
        }
        kbg::KbgBucketRuntime kb(std::move(trees), kUsesStatic, std::move(staticTree), nosp::Vector3{0, 0, 0});

        const std::vector<nosp::Camera3D> cams = OracleCams();
        CHECK(&kb.ServedTree(1) == &kb.StaticTree());
        CheckOracle(kb.ServedTree(1), tris, rays, boxes, bf, cams);   // T0 face: static tree
        CheckOracle(kb.ServedTree(2), tris, rays, boxes, bf, cams);   // built face
    }

    std::printf("test_kbg_bucket_runtime: %d checks, %d failures\n", g_checks, g_fail);
    return (g_fail == 0 && nosp::test::GetFailureCount() == 0) ? 0 : 1;
}
