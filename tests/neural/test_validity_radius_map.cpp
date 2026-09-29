// Tests for nosp::neural::ValidityRadiusMap and RadiusMapGate (plan
// plane-validity-radius-heatmap, Stage 3 rows U/N/D). Self-contained harness.

#include "nosp/neural/ValidityRadiusMap.hpp"

#include "../NoAllocTestHarness.hpp"

#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::neural;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

#define CHECK_NEAR(a, b, tol)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        const double _va = (a), _vb = (b);                                           \
        if (std::abs(_va - _vb) > (tol)) {                                           \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s (=%g) !~ %s (=%g)\n",               \
                         __FILE__, __LINE__, #a, _va, #b, _vb);                      \
        }                                                                            \
    } while (0)

Camera3D MakeCamera(Vector3 position, Vector3 target) {
    Camera3D cam{};
    cam.position = position;
    cam.target = target;
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

RadiusMapEntry Entry(Vector3 dir, float orbit, float r, float beta) {
    RadiusMapEntry e;
    e.dir = dir;
    e.orbitRadius = orbit;
    e.validRadius = r;
    e.lookToleranceDeg = beta;
    e.flags = kRadiusMapNoiseLimited;
    return e;
}

std::filesystem::path TempPath(const char* name) {
    return std::filesystem::temp_directory_path() / name;
}

// -----------------------------------------------------------------------------
// U: save/load round trip; a flipped byte is detected by the CRC.
// -----------------------------------------------------------------------------
void TestRoundtripAndCrc() {
    const std::vector<RadiusMapEntry> entries{
        Entry({ 0.0f, 0.0f, 1.0f }, 3.0f, 0.2f, 5.0f),
        Entry({ 1.0f, 0.0f, 0.0f }, 3.0f, 0.05f, 2.0f),
        Entry({ 0.0f, 1.0f, 0.0f }, 3.5f, 0.1f, 4.0f),
    };
    const ValidityRadiusMap map({ 0.0f, 0.0f, 0.0f }, 1.0f, 0xABCDu, 0x1234u, entries);
    const auto path = TempPath("nosp_vrm_roundtrip.nospvrm");
    map.Save(path);

    const ValidityRadiusMap back = ValidityRadiusMap::Load(path, 0xABCDu);
    CHECK(back.MeshHash() == 0xABCDu);
    CHECK(back.ProvenanceHash() == 0x1234u);
    CHECK(back.Entries().size() == entries.size());
    for (std::size_t i = 0; i < entries.size() && i < back.Entries().size(); ++i) {
        const RadiusMapEntry& a = entries[i];
        const RadiusMapEntry& b = back.Entries()[i];
        CHECK(a.dir.x == b.dir.x && a.dir.y == b.dir.y && a.dir.z == b.dir.z);
        CHECK(a.orbitRadius == b.orbitRadius);
        CHECK(a.validRadius == b.validRadius);
        CHECK(a.lookToleranceDeg == b.lookToleranceDeg);
        CHECK(a.flags == b.flags);
    }
    CHECK_NEAR(back.SampledDeltaR(), map.SampledDeltaR(), 1e-6);

    // Flip one payload byte: the CRC must reject the file.
    std::vector<unsigned char> bytes;
    {
        std::ifstream in(path, std::ios::binary);
        bytes.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    }
    bytes[bytes.size() / 2] ^= 0x5Au;
    {
        std::ofstream out(path, std::ios::binary | std::ios::trunc);
        out.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    }
    bool threw = false;
    try {
        (void)ValidityRadiusMap::Load(path);
    } catch (const std::runtime_error& e) {
        threw = std::string(e.what()).find("CRC") != std::string::npos;
    }
    CHECK(threw);
    std::filesystem::remove(path);
}

// -----------------------------------------------------------------------------
// N: a map built for another mesh is refused, and the message gives both hashes.
// -----------------------------------------------------------------------------
void TestMeshMismatchRefused() {
    const ValidityRadiusMap map({ 0.0f, 0.0f, 0.0f }, 1.0f, 0xAAAAu, 0u,
                                { Entry({ 0.0f, 0.0f, 1.0f }, 3.0f, 0.2f, 5.0f) });
    const auto path = TempPath("nosp_vrm_mismatch.nospvrm");
    map.Save(path);

    bool threw = false;
    std::string message;
    try {
        (void)ValidityRadiusMap::Load(path, 0xBBBBu);
    } catch (const std::runtime_error& e) {
        threw = true;
        message = e.what();
    }
    CHECK(threw);
    CHECK(message.find("0x000000000000aaaa") != std::string::npos);
    CHECK(message.find("0x000000000000bbbb") != std::string::npos);
    std::filesystem::remove(path);
}

// -----------------------------------------------------------------------------
// U: lookup takes the minimum over the k nearest entries, not over all entries.
// -----------------------------------------------------------------------------
void TestGateMinOfKNearest() {
    const ValidityRadiusMap map({ 0.0f, 0.0f, 0.0f }, 1.0f, 0u, 0u, {
        Entry({ 1.0f, 0.0f, 0.0f }, 3.0f, 0.1f, 5.0f),
        Entry({ 0.0f, 1.0f, 0.0f }, 3.0f, 0.02f, 2.0f),
        Entry({ 0.7071f, 0.7071f, 0.0f }, 3.0f, 0.1f, 5.0f),
        Entry({ 0.0f, 0.0f, -1.0f }, 3.0f, 0.001f, 0.5f),  // far from the query: not among the 3 nearest
    });
    const Vector3 query{ 0.6f, 0.8f, 0.0f };
    CHECK_NEAR(map.RadiusAt(query, 3), 0.02, 1e-6);
    CHECK_NEAR(map.LookToleranceAt(query, 3), 2.0, 1e-6);
    // With k = 1 only the nearest entry counts.
    CHECK_NEAR(map.RadiusAt({ 0.0f, 1.0f, 0.0f }, 1), 0.02, 1e-6);
}

// Camera at the orbit radius 3.0 along +z, looking at the center. The map's band is
// [2.5, 3.5], so the pose is covered and the map rule applies.
ValidityRadiusMap GateMap() {
    return ValidityRadiusMap({ 0.0f, 0.0f, 0.0f }, 1.0f, 0u, 0u, {
        Entry({ 0.0f, 0.0f, 1.0f }, 2.5f, 0.2f, 5.0f),
        Entry({ 0.0f, 0.0f, 1.0f }, 3.5f, 0.2f, 5.0f),
    });
}

// -----------------------------------------------------------------------------
// U: skip inside the radius, infer outside it, and infer on look rotation past β*.
// -----------------------------------------------------------------------------
void TestGateSkipsInsideRadius() {
    const ValidityRadiusMap map = GateMap();
    const Camera3D ref = MakeCamera({ 0.0f, 0.0f, 3.0f }, { 0.0f, 0.0f, 0.0f });

    {
        RadiusMapGate gate(map);
        CHECK(gate.ShouldInfer(ref));  // first call always infers
        gate.OnInferred(ref);

        // Move 0.5·r* = 0.1 sideways: inside the radius, skip.
        CHECK(!gate.ShouldInfer(MakeCamera({ 0.1f, 0.0f, 3.0f }, { 0.0f, 0.0f, 0.0f })));
        // Move 1.5·r* = 0.3 sideways: outside the radius, infer.
        CHECK(gate.ShouldInfer(MakeCamera({ 0.3f, 0.0f, 3.0f }, { 0.0f, 0.0f, 0.0f })));
        CHECK(gate.Telemetry().inferences == 2u);
        CHECK(gate.Telemetry().skips == 1u);
        CHECK(gate.Telemetry().fallbacks == 0u);
    }
    {
        // Look rotation: β* = 5°. A 4° tilt skips, a 6° tilt infers.
        RadiusMapGate gate(map);
        gate.OnInferred(ref);
        // Target is absolute: position (0,0,3) plus a forward vector tilted by `deg`.
        const auto tilted = [](double deg) {
            const double r = deg * 3.14159265358979323846 / 180.0;
            return MakeCamera({ 0.0f, 0.0f, 3.0f },
                              { static_cast<float>(std::sin(r)), 0.0f, static_cast<float>(3.0 - std::cos(r)) });
        };
        CHECK(!gate.ShouldInfer(tilted(4.0)));
        CHECK(gate.ShouldInfer(tilted(6.0)));
    }
}

// -----------------------------------------------------------------------------
// U: a pose outside the sampled band uses the fixed thresholds and counts a fallback.
// -----------------------------------------------------------------------------
void TestGateFallbackOutsideBand() {
    const ValidityRadiusMap map = GateMap();
    RadiusMapGate gate(map);

    const Camera3D far = MakeCamera({ 0.0f, 0.0f, 10.0f }, { 0.0f, 0.0f, 0.0f });  // orbit 10 > 3.5
    CHECK(gate.ShouldInfer(far));
    gate.OnInferred(far);

    // Fixed threshold 0.05·R: a 0.04 move skips, a 0.06 move infers.
    CHECK(!gate.ShouldInfer(MakeCamera({ 0.04f, 0.0f, 10.0f }, { 0.0f, 0.0f, 0.0f })));
    CHECK(gate.ShouldInfer(MakeCamera({ 0.06f, 0.0f, 10.0f }, { 0.0f, 0.0f, 0.0f })));
    CHECK(gate.Telemetry().fallbacks >= 2u);
}

// -----------------------------------------------------------------------------
// W5 / B1: single-orbit-radius map expands band by sampledDeltaR so radial moves stay on map path.
// -----------------------------------------------------------------------------
void TestGateSingleRadiusMap() {
    // Map with all anchors at single radius 3.0f, validRadius 0.2f, sampledDeltaR 0.4f
    const ValidityRadiusMap map({ 0.0f, 0.0f, 0.0f }, 1.0f, 0u, 0u, {
        Entry({ 0.0f, 0.0f, 1.0f }, 3.0f, 0.2f, 5.0f),
    }, 0.4f);

    RadiusMapGate gate(map);
    const Camera3D ref = MakeCamera({ 0.0f, 0.0f, 3.0f }, { 0.0f, 0.0f, 0.0f });
    CHECK(gate.ShouldInfer(ref));
    gate.OnInferred(ref);
    CHECK(gate.Telemetry().fallbacks == 0u);

    // Radial move by 0.1·R (distance 3.1f): inside validRadius (0.1 < 0.2) and inside band (3.1 <= 3.0 + 0.4).
    // Must NOT fall back to fixed thresholds! Must skip inference!
    CHECK(!gate.ShouldInfer(MakeCamera({ 0.0f, 0.0f, 3.1f }, { 0.0f, 0.0f, 0.0f })));
    CHECK(gate.Telemetry().fallbacks == 0u);

    // Tangential move by 0.1·R inside validRadius: must skip inference with no fallback.
    CHECK(!gate.ShouldInfer(MakeCamera({ 0.1f, 0.0f, 3.0f }, { 0.0f, 0.0f, 0.0f })));
    CHECK(gate.Telemetry().fallbacks == 0u);

    // Radial move by 0.25·R (distance 3.25f): outside validRadius (0.25 > 0.2) but inside band (3.25 <= 3.4).
    // Must infer via map path, still 0 fallbacks!
    CHECK(gate.ShouldInfer(MakeCamera({ 0.0f, 0.0f, 3.25f }, { 0.0f, 0.0f, 0.0f })));
    CHECK(gate.Telemetry().fallbacks == 0u);

    // Move outside band: distance 3.5f > 3.0 + 0.4.
    // Must fall back to fixed thresholds and record fallback!
    CHECK(gate.ShouldInfer(MakeCamera({ 0.0f, 0.0f, 3.5f }, { 0.0f, 0.0f, 0.0f })));
    CHECK(gate.Telemetry().fallbacks > 0u);
}

// -----------------------------------------------------------------------------
// U (allocation guard): ShouldInfer does not allocate in steady state.
// -----------------------------------------------------------------------------
void TestGateNoAlloc() {
    const ValidityRadiusMap map = GateMap();
    RadiusMapGate gate(map);
    const Camera3D ref = MakeCamera({ 0.0f, 0.0f, 3.0f }, { 0.0f, 0.0f, 0.0f });
    gate.OnInferred(ref);
    (void)gate.ShouldInfer(ref);  // warm up

    NOSP_EXPECT_NO_ALLOC({
        for (int i = 0; i < 10000; ++i) {
            const float x = 0.001f * static_cast<float>(i % 400);
            (void)gate.ShouldInfer(MakeCamera({ x, 0.0f, 3.0f }, { 0.0f, 0.0f, 0.0f }));
        }
    });
}

// -----------------------------------------------------------------------------
// D: the mesh hash is a pure function of the geometry.
// -----------------------------------------------------------------------------
void TestMeshHashDeterministic() {
    spatial::Triangle t{};
    t.v0 = { 0.0f, 0.0f, 0.0f };
    t.v1 = { 1.0f, 0.0f, 0.0f };
    t.v2 = { 0.0f, 1.0f, 0.0f };
    const std::vector<spatial::Triangle> a{ t };
    const std::vector<spatial::Triangle> b{ t };
    CHECK(ComputeMeshHash(a) == ComputeMeshHash(b));
    spatial::Triangle u = t;
    u.v2.y = 1.0001f;
    CHECK(ComputeMeshHash(std::vector<spatial::Triangle>{ u }) != ComputeMeshHash(a));
}

// -----------------------------------------------------------------------------
// U: a pose inside the radial band but far from every sampled direction is out of
// coverage (fixed thresholds), while a pose on a sampled direction uses the map rule.
// -----------------------------------------------------------------------------
void TestGateFallbackOutsideAngularCoverage() {
    const ValidityRadiusMap map = GateMap();  // anchors on +z only

    // Orbit 3.0 (inside the band) but along +x: 90° from every anchor.
    {
        RadiusMapGate gate(map);
        const Camera3D offAxis = MakeCamera({ 3.0f, 0.0f, 0.0f }, { 0.0f, 0.0f, 0.0f });
        gate.OnInferred(offAxis);
        CHECK(gate.Telemetry().fallbacks == 0u);
        // Fixed thresholds: a 0.04 move skips, a 0.06 move infers.
        CHECK(!gate.ShouldInfer(MakeCamera({ 3.0f, 0.0f, 0.04f }, { 0.0f, 0.0f, 0.0f })));
        CHECK(gate.ShouldInfer(MakeCamera({ 3.0f, 0.0f, 0.06f }, { 0.0f, 0.0f, 0.0f })));
        CHECK(gate.Telemetry().fallbacks >= 2u);
    }
    // Same radius on a sampled direction: map rule, so a 0.1 move (< r* = 0.2) skips.
    {
        RadiusMapGate gate(map);
        const Camera3D onAxis = MakeCamera({ 0.0f, 0.0f, 3.0f }, { 0.0f, 0.0f, 0.0f });
        gate.OnInferred(onAxis);
        CHECK(!gate.ShouldInfer(MakeCamera({ 0.1f, 0.0f, 3.0f }, { 0.0f, 0.0f, 0.0f })));
        CHECK(gate.Telemetry().fallbacks == 0u);
    }
    // NearestDirectionCos: exact match is 1; an orthogonal direction is 0.
    CHECK_NEAR(map.NearestDirectionCos({ 0.0f, 0.0f, 1.0f }), 1.0, 1e-6);
    CHECK_NEAR(map.NearestDirectionCos({ 1.0f, 0.0f, 0.0f }), 0.0, 1e-6);
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    TestRoundtripAndCrc();
    TestMeshMismatchRefused();
    TestGateMinOfKNearest();
    TestGateSkipsInsideRadius();
    TestGateFallbackOutsideBand();
    TestGateFallbackOutsideAngularCoverage();
    TestGateSingleRadiusMap();
    TestGateNoAlloc();
    TestMeshHashDeterministic();

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    const int allocFailures = nosp::test::GetFailureCount();
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
