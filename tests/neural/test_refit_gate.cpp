// Tests for the refit gate and the two replay predictors added to nosp_runtime_replay:
//   plane-validity-radius-heatmap `path-test`  (neural/RefitGate, neural/RefitGateReplay)
//   cached-partition-buckets `heldout-and-paths` (neural/BucketReplay)
//
// Gate decisions (pure, on cameras alone):
//  every_frame_infers      every call infers
//  fixed_threshold         holds under 0.05 R / 2.5 deg of the LAST INFERRED pose, fires past either;
//                          the reference moves only when OnInferred is called (drift accumulates)
//  fixed_every_n           with N = 4: infers on frames 0, 4, 8 whatever the motion
//  radius_map_holds_inside holds inside the stored r* / beta* of the last inferred pose, fires past r* or beta*
//  radius_map_fallback     outside the sampled orbit band the fixed thresholds decide, counted as fallbacks
//  radius_map_conservative the k-nearest MIN radius is used (a tight neighbour shrinks the radius)
//  bad_config              radius-map without a map, non-positive thresholds -> invalid_argument
//  parse                   gate names round trip
// Replay predictors on a synthetic mesh (no bunny, no collection):
//  oracle_every_frame      infers every frame; the held plane is the frame's own winner: rho passes on every frame
//  oracle_fixed_fewer      the fixed gate infers fewer times on a slow orbit and its pass rate is still reported
//  oracle_radius_map       a .nospvrm generated here: huge radius -> 1 inference, zero radius -> every frame
//  oracle_refusals         missing map 2, garbage map 2, map of another mesh 4, radius-map without map 3, map with other gate 3
//  oracle_deterministic    two runs -> identical gate CSV
//  buckets_replay          zero inferences / rebuilds; a static path never flips; the active bucket matches the cube map
//  buckets_refusals        missing 2, corrupt 2, another mesh 4
//  buckets_deterministic   two runs -> identical CSV, and a re-run on the same setup is identical to the first
// The rho = 1 / hold-versus-fire expectations follow the plan: every-frame retention is 1 by construction.

#include "nosp/neural/BucketReplay.hpp"
#include "nosp/neural/RefitGate.hpp"
#include "nosp/neural/RefitGateReplay.hpp"
#include "nosp/neural/ValidityRadiusMap.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::neural;
namespace fs = std::filesystem;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

struct Lcg {
    std::uint32_t s;
    float Next() {
        s = s * 1664525u + 1013904223u;
        return float(s >> 8) / float(1u << 24);
    }
};

std::vector<spatial::Triangle> MakeMesh(std::uint32_t count, std::uint32_t seed) {
    Lcg rng{ seed };
    std::vector<spatial::Triangle> tris;
    for (std::uint32_t t = 0; t < count; ++t) {
        const Vector3 c{ rng.Next(), rng.Next(), rng.Next() };
        spatial::Triangle tri{};
        tri.v0 = Vector3{ c.x + 0.1f * rng.Next(), c.y + 0.1f * rng.Next(), c.z + 0.1f * rng.Next() };
        tri.v1 = Vector3{ c.x + 0.1f * rng.Next(), c.y + 0.1f * rng.Next(), c.z + 0.1f * rng.Next() };
        tri.v2 = Vector3{ c.x + 0.1f * rng.Next(), c.y + 0.1f * rng.Next(), c.z + 0.1f * rng.Next() };
        tris.push_back(tri);
    }
    return tris;
}

std::string ReadText(const fs::path& p) {
    std::ifstream in(p, std::ios::binary);
    return std::string((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

Camera3D CameraOnSphere(float azDeg, float elDeg, float dist) {
    const float az = azDeg * 3.14159265f / 180.0f, el = elDeg * 3.14159265f / 180.0f;
    Camera3D cam{};
    cam.position = Vector3{ dist * std::cos(el) * std::cos(az), dist * std::sin(el), dist * std::cos(el) * std::sin(az) };
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    return cam;
}

// ---------------------------------------------------------------------------
// Gate decisions
// ---------------------------------------------------------------------------
void TestEveryFrame() {
    RefitGate g(RefitGateConfig{});
    const Camera3D cam = CameraOnSphere(10, 20, 3.0f);
    for (std::uint32_t i = 0; i < 20; ++i) {
        CHECK(g.ShouldInfer(cam, i));
        g.OnInferred(cam, i);
    }
    CHECK(g.Inferences() == 20 && g.Skips() == 0);
}

void TestFixedThreshold() {
    RefitGateConfig c;
    c.kind = RefitGateKind::Fixed;
    c.sceneRadius = 1.0f;
    RefitGate g(c);
    const Camera3D a = CameraOnSphere(0, 0, 3.0f);
    CHECK(g.ShouldInfer(a, 0)); // first call always infers
    g.OnInferred(a, 0);
    // 0.5 deg of azimuth at distance 3 = 0.026 R, 0.5 deg of look: under both thresholds -> hold
    CHECK(!g.ShouldInfer(CameraOnSphere(0.5f, 0, 3.0f), 1));
    // 2 deg at distance 3 = 0.105 R > 0.05 R -> fire (position threshold)
    CHECK(g.ShouldInfer(CameraOnSphere(2.0f, 0, 3.0f), 2));
    g.OnInferred(CameraOnSphere(2.0f, 0, 3.0f), 2);
    // the reference moved to the 2 deg pose: 2.5 deg is only 0.5 deg away -> hold
    CHECK(!g.ShouldInfer(CameraOnSphere(2.5f, 0, 3.0f), 3));
    // look threshold alone: same position, target rotated 4 deg
    Camera3D look = CameraOnSphere(2.0f, 0, 3.0f);
    look.target = Vector3{ 0.0f, 3.0f * std::tan(4.0f * 3.14159265f / 180.0f), 0.0f };
    CHECK(g.ShouldInfer(look, 4));
    // drift accumulates against the reference, not the previous frame: many tiny steps eventually fire
    RefitGate d(c);
    int fired = 0;
    CHECK(d.ShouldInfer(CameraOnSphere(0, 0, 3.0f), 0));
    d.OnInferred(CameraOnSphere(0, 0, 3.0f), 0);
    for (int i = 1; i <= 30; ++i) {
        const Camera3D cam = CameraOnSphere(0.2f * float(i), 0, 3.0f);
        if (d.ShouldInfer(cam, std::uint32_t(i))) {
            ++fired;
            d.OnInferred(cam, std::uint32_t(i));
        }
    }
    // 0.2 deg per step = 0.0105 R per step at distance 3: 0.05 R is crossed at 5 steps (1.0 deg), so the gate
    // fires on steps 5, 10, ..., 30.
    CHECK(fired == 6);
    CHECK(d.Inferences() == 7 && d.Skips() == 24);
}

void TestFixedEveryN() {
    RefitGateConfig c;
    c.kind = RefitGateKind::Fixed;
    c.fixedEveryFrames = 4;
    RefitGate g(c);
    std::vector<std::uint32_t> fired;
    for (std::uint32_t i = 0; i < 12; ++i) {
        const Camera3D cam = CameraOnSphere(40.0f * float(i), 0, 3.0f); // violent motion is ignored by the stride
        if (g.ShouldInfer(cam, i)) {
            fired.push_back(i);
            g.OnInferred(cam, i);
        }
    }
    CHECK((fired == std::vector<std::uint32_t>{ 0, 4, 8 }));
}

ValidityRadiusMap MakeMap(float orbit, float r, float beta, std::vector<float> perEntryR = {}) {
    std::vector<RadiusMapEntry> e;
    const Vector3 dirs[] = { { 1, 0, 0 }, { 0, 1, 0 }, { 0, 0, 1 }, { -1, 0, 0 }, { 0, -1, 0 }, { 0, 0, -1 } };
    for (std::size_t i = 0; i < 6; ++i) {
        RadiusMapEntry en;
        en.dir = dirs[i];
        en.orbitRadius = orbit;
        en.validRadius = perEntryR.empty() ? r : perEntryR[i];
        en.lookToleranceDeg = beta;
        e.push_back(en);
    }
    return ValidityRadiusMap(Vector3{ 0, 0, 0 }, 1.0f, 0x1234u, 0u, std::move(e), 0.4f);
}

Camera3D OnAxisX(float dist, float tangentialY = 0.0f) {
    Camera3D cam{};
    cam.position = Vector3{ dist, tangentialY, 0.0f };
    cam.target = Vector3{ 0, 0, 0 };
    cam.up = Vector3{ 0, 1, 0 };
    cam.fovy = 45.0f;
    return cam;
}

void TestRadiusMapHoldsAndFires() {
    const ValidityRadiusMap map = MakeMap(3.0f, 0.2f, 6.0f);
    RefitGateConfig c;
    c.kind = RefitGateKind::RadiusMap;
    c.map = &map;
    RefitGate g(c);
    const Camera3D a = OnAxisX(3.0f);
    CHECK(g.ShouldInfer(a, 0));
    g.OnInferred(a, 0);
    // 0.1 R sideways (inside r* = 0.2, and a look turn of ~1.9 deg < beta* = 6) -> hold; the fixed 0.05 R rule would fire
    CHECK(!g.ShouldInfer(OnAxisX(3.0f, 0.1f), 1));
    CHECK(g.Fallbacks() == 0);
    // 0.3 R sideways (> r* = 0.2) -> fire (the reference stays at the first pose: no OnInferred here)
    CHECK(g.ShouldInfer(OnAxisX(3.0f, 0.3f), 2));
    // look tolerance: same position as the reference, target turned 10 deg > beta* -> fire
    Camera3D look = OnAxisX(3.0f);
    look.target = Vector3{ 0.0f, 3.0f * std::tan(10.0f * 3.14159265f / 180.0f), 0.0f };
    CHECK(g.ShouldInfer(look, 3));
    // and a small turn (2 deg < beta* = 6) holds
    Camera3D small = OnAxisX(3.0f);
    small.target = Vector3{ 0.0f, 3.0f * std::tan(2.0f * 3.14159265f / 180.0f), 0.0f };
    CHECK(!g.ShouldInfer(small, 4));
    CHECK(g.Inferences() == 3 && g.Skips() == 2);
}

void TestRadiusMapFallbackAndConservative() {
    const ValidityRadiusMap map = MakeMap(3.0f, 0.2f, 6.0f);
    RefitGateConfig c;
    c.kind = RefitGateKind::RadiusMap;
    c.map = &map;
    {
        // Orbit 9 R is far outside the band [2.6, 3.4] R: the fixed 0.05 R rule decides and is counted.
        RefitGate g(c);
        const Camera3D a = OnAxisX(9.0f);
        CHECK(g.ShouldInfer(a, 0));
        g.OnInferred(a, 0);
        CHECK(!g.ShouldInfer(OnAxisX(9.0f, 0.02f), 1)); // 0.02 R < 0.05 R
        CHECK(g.ShouldInfer(OnAxisX(9.0f, 0.1f), 2));   // 0.1 R > 0.05 R although r* = 0.2 would hold
        CHECK(g.Fallbacks() == 2);
    }
    {
        // Entry 0 (+x) is tight (0.02): the min over the 3 nearest entries shrinks the radius at +x.
        const ValidityRadiusMap tight = MakeMap(3.0f, 0.5f, 6.0f, { 0.02f, 0.5f, 0.5f, 0.5f, 0.5f, 0.5f });
        RefitGateConfig ct = c;
        ct.map = &tight;
        RefitGate g(ct);
        const Camera3D a = OnAxisX(3.0f);
        CHECK(g.ShouldInfer(a, 0));
        g.OnInferred(a, 0);
        CHECK(g.ShouldInfer(OnAxisX(3.0f, 0.1f), 1)); // 0.1 R > 0.02 R although 0.5 R elsewhere
    }
}

void TestBadConfigAndParse() {
    RefitGateConfig c;
    c.kind = RefitGateKind::RadiusMap;
    bool threw = false;
    try { RefitGate g(c); } catch (const std::invalid_argument&) { threw = true; }
    CHECK(threw);
    RefitGateConfig f;
    f.kind = RefitGateKind::Fixed;
    f.fixedPositionR = 0.0f;
    threw = false;
    try { RefitGate g(f); } catch (const std::invalid_argument&) { threw = true; }
    CHECK(threw);
    f.fixedEveryFrames = 3; // the stride does not use the thresholds
    threw = false;
    try { RefitGate g(f); } catch (const std::invalid_argument&) { threw = true; }
    CHECK(!threw);
    RefitGateKind k{};
    CHECK(ParseRefitGateKind("every-frame", k) && k == RefitGateKind::EveryFrame);
    CHECK(ParseRefitGateKind("fixed", k) && k == RefitGateKind::Fixed);
    CHECK(ParseRefitGateKind("radius-map", k) && k == RefitGateKind::RadiusMap);
    CHECK(!ParseRefitGateKind("nonsense", k));
    CHECK(RefitGateName(RefitGateKind::RadiusMap) == "radius-map");
}

// ---------------------------------------------------------------------------
// Oracle replay
// ---------------------------------------------------------------------------
ReplayConfig SmallConfig(ReplayPath p, std::uint32_t frames) {
    ReplayConfig c;
    c.path = p;
    c.frames = frames;
    c.rayGrid = 8;
    return c;
}

void TestOracleReplay(const fs::path& dir) {
    const std::vector<spatial::Triangle> tris = MakeMesh(160, 11);

    // every-frame
    RefitGateReplayOptions every;
    every.gate = RefitGateKind::EveryFrame;
    const RefitGateReplaySetup se = PrepareRefitGateReplay(tris, every, 8);
    CHECK(se.exitCode == 0);
    if (se.exitCode != 0) { std::fprintf(stderr, "%s\n", se.error.c_str()); return; }
    const ReplayConfig slow = SmallConfig(ReplayPath::SlowOrbit, 40);
    const RefitGateReplayRun re = RunRefitGateReplay(tris, slow, se);
    CHECK(re.rows.size() == 40 && re.extra.size() == 40);
    CHECK(re.inferences == 40 && re.gateInferences == 40 && re.gateSkips == 0);
    CHECK(re.passFrames == 40); // the held plane is the frame's own oracle winner
    for (const RefitGateReplayRow& e : re.extra) {
        CHECK(e.inferred && e.pass);
        CHECK(e.flat || e.rho >= 0.97f);
    }

    // fixed thresholds: a slow orbit (0.2 deg/frame, ~0.007 R at distance ~2 R) fires rarely
    RefitGateReplayOptions fixed;
    fixed.gate = RefitGateKind::Fixed;
    const RefitGateReplaySetup sf = PrepareRefitGateReplay(tris, fixed, 8);
    CHECK(sf.exitCode == 0);
    const RefitGateReplayRun rf = RunRefitGateReplay(tris, slow, sf);
    CHECK(rf.inferences < re.inferences);
    CHECK(rf.inferences >= 1);
    CHECK(rf.rows[0].inferenceRan && rf.rows[0].rebuildRan); // the first frame always infers and builds
    CHECK(rf.passRate >= 0.0 && rf.passRate <= 1.0);
    CHECK(rf.passFrames <= 40u);
    // never inferring in between means no plane switch on a hold frame
    for (std::size_t i = 0; i < rf.extra.size(); ++i) CHECK(!rf.extra[i].switched || rf.extra[i].inferred);

    // fixed stride
    RefitGateReplayOptions stride;
    stride.gate = RefitGateKind::Fixed;
    stride.fixedEveryFrames = 10;
    const RefitGateReplaySetup ss = PrepareRefitGateReplay(tris, stride, 8);
    const RefitGateReplayRun rs = RunRefitGateReplay(tris, slow, ss);
    CHECK(rs.inferences == 4); // frames 0, 10, 20, 30

    // radius map built here for THIS mesh: a huge radius holds for the whole slow orbit, a zero radius never holds
    const BoundingBox b = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const Vector3 ctr{ 0.5f * (b.min.x + b.max.x), 0.5f * (b.min.y + b.max.y), 0.5f * (b.min.z + b.max.z) };
    const float dx = b.max.x - b.min.x, dy = b.max.y - b.min.y, dz = b.max.z - b.min.z;
    const float R = 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
    const std::uint64_t meshHash = ComputeMeshHash(tris);
    auto writeMap = [&](const char* name, float radius, float beta) {
        std::vector<RadiusMapEntry> e;
        // The replay orbits at the elevation/azimuth sweep; entries on a fibonacci-ish spread cover it.
        for (int i = 0; i < 200; ++i) {
            const float z = 1.0f - 2.0f * (float(i) + 0.5f) / 200.0f;
            const float rr = std::sqrt(1.0f - z * z);
            const float phi = 2.399963f * float(i);
            RadiusMapEntry en;
            en.dir = Vector3{ rr * std::cos(phi), z, rr * std::sin(phi) };
            en.orbitRadius = 2.5f; // wide band: [2.1, 2.9] covers the auto radius within sampledDeltaR
            en.validRadius = radius;
            en.lookToleranceDeg = beta;
            e.push_back(en);
        }
        const ValidityRadiusMap m(ctr, R, meshHash, 7u, std::move(e), 10.0f); // band wide enough to always cover
        const fs::path p = dir / name;
        m.Save(p);
        return p;
    };
    RefitGateReplayOptions rm;
    rm.gate = RefitGateKind::RadiusMap;
    rm.mapPath = writeMap("big.nospvrm", 100.0f, 170.0f);
    const RefitGateReplaySetup sbig = PrepareRefitGateReplay(tris, rm, 8);
    CHECK(sbig.exitCode == 0);
    if (sbig.exitCode == 0) {
        const RefitGateReplayRun rbig = RunRefitGateReplay(tris, slow, sbig);
        CHECK(rbig.inferences == 1);
        CHECK(rbig.gateFallbacks == 0);
    }
    rm.mapPath = writeMap("zero.nospvrm", 0.0f, 0.0f);
    const RefitGateReplaySetup szero = PrepareRefitGateReplay(tris, rm, 8);
    CHECK(szero.exitCode == 0);
    if (szero.exitCode == 0) {
        const RefitGateReplayRun rzero = RunRefitGateReplay(tris, slow, szero);
        CHECK(rzero.inferences == 40); // any motion beats a zero radius
        CHECK(rzero.passFrames == 40);
    }

    // determinism
    const RefitGateReplayRun again = RunRefitGateReplay(tris, slow, sf);
    CHECK(RefitGateReplayCsv(again) == RefitGateReplayCsv(rf));
    CHECK(ReplayCsv(again.rows) == ReplayCsv(rf.rows));

    // refusals
    {
        RefitGateReplayOptions o = rm;
        o.mapPath = dir / "missing.nospvrm";
        CHECK(PrepareRefitGateReplay(tris, o, 8).exitCode == 2);
        const fs::path garbage = dir / "garbage.nospvrm";
        std::ofstream(garbage, std::ios::binary) << "not a map, but long enough to pass the size check .....................";
        o.mapPath = garbage;
        CHECK(PrepareRefitGateReplay(tris, o, 8).exitCode == 2);
        // a map of another mesh
        const std::vector<spatial::Triangle> other = MakeMesh(160, 99);
        o.mapPath = dir / "big.nospvrm";
        CHECK(PrepareRefitGateReplay(other, o, 8).exitCode == 4);
        // radius-map without a map, and a map with another gate
        RefitGateReplayOptions nomap;
        nomap.gate = RefitGateKind::RadiusMap;
        CHECK(PrepareRefitGateReplay(tris, nomap, 8).exitCode == 3);
        RefitGateReplayOptions stray;
        stray.gate = RefitGateKind::EveryFrame;
        stray.mapPath = dir / "big.nospvrm";
        CHECK(PrepareRefitGateReplay(tris, stray, 8).exitCode == 3);
        RefitGateReplayOptions strayFixed;
        strayFixed.gate = RefitGateKind::EveryFrame;
        strayFixed.fixedEveryFrames = 5;
        CHECK(PrepareRefitGateReplay(tris, strayFixed, 8).exitCode == 3);
    }
}

// ---------------------------------------------------------------------------
// Bucket replay
// ---------------------------------------------------------------------------
void TestBucketReplay(const fs::path& dir) {
    const std::vector<spatial::Triangle> tris = MakeMesh(160, 11);
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const Vector3 ctr{ 0.5f * (bounds.min.x + bounds.max.x), 0.5f * (bounds.min.y + bounds.max.y),
                       0.5f * (bounds.min.z + bounds.max.z) };
    // Two buckets split by azimuth half: labels on the replay orbit (elevation 20 deg).
    const std::vector<spatial::SplitPlane> planes = { spatial::SplitPlane::AxisAligned(0, bounds, 0.5f),
                                             spatial::SplitPlane::AxisAligned(1, bounds, 0.5f) };
    std::vector<Vector3> pos;
    std::vector<std::uint8_t> bucket;
    for (int az = 0; az < 360; az += 15) {
        const float a = float(az) * 3.14159265f / 180.0f, e = 20.0f * 3.14159265f / 180.0f;
        pos.push_back(Vector3{ ctr.x + 3.0f * std::cos(e) * std::cos(a), ctr.y + 3.0f * std::sin(e),
                               ctr.z + 3.0f * std::cos(e) * std::sin(a) });
        bucket.push_back(az < 180 ? 0 : 1);
    }
    const spatial::BucketPartitionCache built = spatial::BucketPartitionCache::Build(tris, planes, pos, bucket, ctr);
    const fs::path file = dir / "replay.nospbkt";
    built.Save(file, ComputeMeshHash(tris), 3u);

    const BucketReplaySetup setup = PrepareBucketReplay(tris, file);
    CHECK(setup.exitCode == 0);
    if (setup.exitCode != 0) { std::fprintf(stderr, "%s\n", setup.error.c_str()); return; }

    // static: one pose, never flips, zero inferences and rebuilds by construction
    const BucketReplayRun rs = RunBucketReplay(tris, SmallConfig(ReplayPath::Static, 20), setup);
    CHECK(rs.rows.size() == 20 && rs.flips == 0 && rs.distinctBuckets == 1);
    for (const ReplayRow& r : rs.rows) CHECK(!r.inferenceRan && !r.rebuildRan && r.gate && r.cacheHit);
    // the live bucket is the cube map's bucket under the first camera
    const Camera3D first = ReplayCamera(bounds, SmallConfig(ReplayPath::Static, 20), 0);
    CHECK(rs.extra[0].lookup == built.Lookup(first) && rs.extra[0].active == rs.extra[0].lookup);

    // fast orbit (3 deg/frame, 120 frames = 360 deg): crosses both regions, so it flips; still no inference
    const ReplayConfig fast = SmallConfig(ReplayPath::FastOrbit, 120);
    const BucketReplayRun rf = RunBucketReplay(tris, fast, setup);
    CHECK(rf.distinctBuckets == 2);
    CHECK(rf.flips >= 2 && rf.flips <= 6);
    CHECK(rf.flipsPerSec > 0.0);
    std::uint32_t flippedRows = 0;
    for (std::size_t i = 0; i < rf.rows.size(); ++i) {
        CHECK(!rf.rows[i].inferenceRan && !rf.rows[i].rebuildRan);
        flippedRows += rf.extra[i].flipped;
    }
    CHECK(flippedRows == rf.flips);
    const ReplaySummary sum = Summarize(fast, rf.rows);
    CHECK(sum.inferences == 0 && sum.rebuilds == 0 && sum.cacheHits == 120);

    // deterministic, and a re-run on the same setup resets the hysteresis state
    const BucketReplayRun rf2 = RunBucketReplay(tris, fast, setup);
    CHECK(BucketReplayCsv(rf2) == BucketReplayCsv(rf));
    CHECK(ReplayCsv(rf2.rows) == ReplayCsv(rf.rows));
    CHECK(rf2.flips == rf.flips);

    // refusals
    CHECK(PrepareBucketReplay(tris, dir / "missing.nospbkt").exitCode == 2);
    const fs::path garbage = dir / "garbage.nospbkt";
    std::ofstream(garbage, std::ios::binary) << "this is not a bucket file, but it is long enough to pass the size check";
    CHECK(PrepareBucketReplay(tris, garbage).exitCode == 2);
    std::string bytes = ReadText(file);
    bytes[bytes.size() / 2] ^= 0x20;
    const fs::path corrupt = dir / "corrupt.nospbkt";
    std::ofstream(corrupt, std::ios::binary).write(bytes.data(), std::streamsize(bytes.size()));
    CHECK(PrepareBucketReplay(tris, corrupt).exitCode == 2);
    const std::vector<spatial::Triangle> other = MakeMesh(160, 99);
    CHECK(PrepareBucketReplay(other, file).exitCode == 4);
}

} // namespace

int main() {
    const fs::path dir = fs::temp_directory_path() / "nosp_refit_gate_test";
    fs::create_directories(dir);
    TestEveryFrame();
    TestFixedThreshold();
    TestFixedEveryN();
    TestRadiusMapHoldsAndFires();
    TestRadiusMapFallbackAndConservative();
    TestBadConfigAndParse();
    TestOracleReplay(dir);
    TestBucketReplay(dir);
    std::error_code ec;
    fs::remove_all(dir, ec);
    std::printf("refit_gate: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
