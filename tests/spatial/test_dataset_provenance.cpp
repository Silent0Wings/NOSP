// Unit tests for nosp::spatial::DatasetProvenance + SHA-256
// (backlog bunny-ground-truth-dataset; plan_bunny_ground_truth_dataset.md §5,
// HTP rows U: sha256_fips_vectors, json_roundtrip, plus the closed-format and
// run-identity contracts the collector's resume guard relies on).
//
// Self-contained CHECK harness (house pattern). Exits nonzero on any failure.

#include "nosp/spatial/DatasetProvenance.hpp"

#include <cstdio>
#include <cstring>
#include <filesystem>
#include <string>
#include <vector>

using namespace nosp::spatial;
namespace fs = std::filesystem;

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

std::string ShaOf(const std::string& s) {
    return ComputeSha256Hex(std::span<const std::uint8_t>(
        reinterpret_cast<const std::uint8_t*>(s.data()), s.size()));
}

void TestSha256FipsVectors() {
    // FIPS 180-4 / NIST CSRC example vectors.
    CHECK(ShaOf("") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    CHECK(ShaOf("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    CHECK(ShaOf("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq") ==
          "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
    // One million 'a': exercises many blocks and the 64-bit length field.
    CHECK(ShaOf(std::string(1000000, 'a')) ==
          "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0");
    // Boundary lengths around the 55/56/64-byte padding edges must differ.
    CHECK(ShaOf(std::string(55, 'x')) != ShaOf(std::string(56, 'x')));
    CHECK(ShaOf(std::string(63, 'x')).size() == 64);
}

void TestFileSha256() {
    const fs::path p = fs::temp_directory_path() / "nosp_prov_sha.bin";
    {
        std::FILE* f = std::fopen(p.string().c_str(), "wb");
        CHECK(f != nullptr);
        if (f) {
            std::fwrite("abc", 1, 3, f);
            std::fclose(f);
        }
    }
    std::string hex, err;
    CHECK(ComputeFileSha256Hex(p, hex, &err));
    CHECK(hex == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    std::error_code ec;
    fs::remove(p, ec);

    std::string hex2, err2;
    CHECK(!ComputeFileSha256Hex(fs::temp_directory_path() / "nosp_prov_missing.bin", hex2, &err2));
    CHECK(!err2.empty());
}

DatasetProvenance Sample() {
    DatasetProvenance p;
    p.complete = true;
    p.tool = "nosp_datagen";
    p.buildGitCommit = "0123456789abcdef";
    p.sceneSource = "file";
    p.meshPath = "C:\\Users\\x\\external\\3d\\bunny \"quoted\".obj.txt"; // backslashes + quotes
    p.meshSha256 = "e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c";
    p.sceneGeometrySha256 = std::string(64, 'a');
    p.triangleCount = 4968;
    p.sceneBounds = BoundingBox{ { -0.0946739f, 0.0333099f, -0.0618793f },
                                 { 0.0610675f, 0.187034f, 0.0587108f } };
    p.orbitViewCount = 5000;
    p.orbitRadiusRequested = 0.0f;
    p.orbitRadiusEffective = 0.37591234f;
    p.orbitFovyDeg = 45.0f;
    p.orbitRelaxSteps = 50;
    p.orbitRelaxSeed = 18446744073709551615ull; // max u64 survives the round trip
    p.orbitElevMinDeg = -90.0f;
    p.orbitElevMaxDeg = 90.0f;
    p.seed = 1337;
    p.gridSteps = 50;
    p.rayGrid = 64;
    p.aspectRatio = 1.0f;
    p.viewDepthSteps = 19;
    p.minTriangleRatio = 0.05f;
    p.ct = 1.0f;
    p.ci = 1.2f;
    p.schemaVersion = 2;
    p.recordSize = 684;
    p.recordCount = 5000;
    p.payloadCrc32 = 0xA184FB77u;
    return p;
}

bool BitEqual(float a, float b) { return std::memcmp(&a, &b, sizeof(float)) == 0; }

void TestJsonRoundtrip() {
    const DatasetProvenance a = Sample();
    const std::string json = ProvenanceToJson(a);
    DatasetProvenance b;
    std::string err;
    CHECK(ProvenanceFromJson(json, b, &err));
    if (!err.empty()) std::fprintf(stderr, "parse error: %s\n", err.c_str());

    CHECK(b.complete == a.complete);
    CHECK(b.tool == a.tool);
    CHECK(b.buildGitCommit == a.buildGitCommit);
    CHECK(b.sceneSource == a.sceneSource);
    CHECK(b.meshPath == a.meshPath);
    CHECK(b.meshSha256 == a.meshSha256);
    CHECK(b.sceneGeometrySha256 == a.sceneGeometrySha256);
    CHECK(b.triangleCount == a.triangleCount);
    CHECK(BitEqual(b.sceneBounds.min.x, a.sceneBounds.min.x));
    CHECK(BitEqual(b.sceneBounds.max.y, a.sceneBounds.max.y));
    CHECK(BitEqual(b.orbitRadiusEffective, a.orbitRadiusEffective)); // %.9g is float-exact
    CHECK(BitEqual(b.minTriangleRatio, a.minTriangleRatio));
    CHECK(BitEqual(b.ci, a.ci));
    CHECK(b.orbitRelaxSeed == a.orbitRelaxSeed);
    CHECK(b.orbitRelaxSteps == a.orbitRelaxSteps);
    CHECK(b.payloadCrc32 == a.payloadCrc32);
    CHECK(b.recordCount == a.recordCount);

    // Serialization is a pure function: identical text on re-serialization.
    CHECK(ProvenanceToJson(b) == json);
    // No timestamp and no thread count in the format (determinism contract).
    CHECK(json.find("utc") == std::string::npos);
    CHECK(json.find("thread") == std::string::npos);
}

void TestFileRoundtrip() {
    const fs::path p = fs::temp_directory_path() / "nosp_prov_rt.nospds.provenance.json";
    std::string err;
    CHECK(WriteProvenance(p, Sample(), &err));
    DatasetProvenance back;
    CHECK(ReadProvenance(p, back, &err));
    CHECK(back.meshPath == Sample().meshPath);
    CHECK(!fs::exists(fs::path(p.string() + ".tmp"))); // write-then-rename leaves no temp
    std::error_code ec;
    fs::remove(p, ec);
    CHECK(ProvenancePathFor("a/b.nospds").string() == fs::path("a/b.nospds.provenance.json").string());
}

void TestClosedFormat() {
    const std::string good = ProvenanceToJson(Sample());
    DatasetProvenance out;
    std::string err;

    // Unknown key -> rejected (the format is closed).
    std::string extra = good;
    extra.insert(extra.rfind('}'), ",\n  \"surprise\": 1\n");
    CHECK(!ProvenanceFromJson(extra, out, &err));
    CHECK(err.find("unknown key") != std::string::npos);

    // Missing key -> rejected and named.
    std::string missing = good;
    const auto pos = missing.find("  \"mesh_sha256\"");
    const auto end = missing.find('\n', pos);
    missing.erase(pos, end - pos + 1);
    err.clear();
    CHECK(!ProvenanceFromJson(missing, out, &err));
    CHECK(err.find("mesh_sha256") != std::string::npos);

    // Wrong format marker -> rejected.
    std::string wrongFmt = good;
    wrongFmt.replace(wrongFmt.find("nosp-dataset-provenance"), 23, "something-else-entirely");
    err.clear();
    CHECK(!ProvenanceFromJson(wrongFmt, out, &err));

    // Unsupported version -> rejected. (This build writes v3.)
    std::string wrongVer = good;
    const auto fvPos = wrongVer.find("\"format_version\": 3");
    CHECK(fvPos != std::string::npos);
    wrongVer.replace(fvPos, 19, "\"format_version\": 9");
    err.clear();
    CHECK(!ProvenanceFromJson(wrongVer, out, &err));
    CHECK(err.find("format_version") != std::string::npos);

    // Garbage / truncated text -> rejected, never crashes.
    CHECK(!ProvenanceFromJson("", out, &err));
    CHECK(!ProvenanceFromJson(good.substr(0, good.size() / 2), out, &err));
    CHECK(!ProvenanceFromJson("{\"format\": }", out, &err));

    // Negative value for an unsigned field -> rejected.
    std::string neg = good;
    neg.replace(neg.find("\"triangle_count\": 4968"), 22, "\"triangle_count\": -496");
    err.clear();
    CHECK(!ProvenanceFromJson(neg, out, &err));
}

void TestV1StillReadsAsFixed() {
    // multi-distance-orbit-sampling.md §1.2: a v1 sidecar (no radius_* keys)
    // must still load, with radius_mode defaulting to "fixed".
    std::string v1 = ProvenanceToJson(Sample());
    const auto verPos = v1.find("\"format_version\": 3");
    CHECK(verPos != std::string::npos);
    v1.replace(verPos, 19, "\"format_version\": 1");
    for (const char* key : { "radius_mode", "radius_absolute", "radius_scales_csv",
                             "radius_min", "radius_max", "radius_seed",
                             "pose_quat_convention", "orbit_path_kind", "orbit_path_params",
                             "orbit_roll_deg", "orbit_target_offset_frac",
                             "orbit_target_bearing_deg", "orbit_up_mode", "fovy_protocol",
                             "orbit_min_nn_deg_raw", "orbit_min_nn_deg_relaxed",
                             "split_families" }) {
        const std::string needle = std::string("  \"") + key + "\"";
        const auto pos = v1.find(needle);
        CHECK(pos != std::string::npos);
        if (pos == std::string::npos) continue;
        const auto lineEnd = v1.find('\n', pos);
        v1.erase(pos, lineEnd - pos + 1);
    }

    DatasetProvenance out;
    std::string err;
    CHECK(ProvenanceFromJson(v1, out, &err));
    if (!err.empty()) std::fprintf(stderr, "v1 parse error: %s\n", err.c_str());
    CHECK(out.radiusMode == "fixed");
    CHECK(out.radiusAbsolute == false);
    CHECK(out.radiusScalesCsv.empty());
    CHECK(out.radiusMin == 0.0f);
    CHECK(out.radiusMax == 0.0f);
    CHECK(out.radiusSeedValue == 0);

    // A v1 file carrying a v2-only key is NOT v1 -- rejected as unknown (the
    // version discriminates the expected key set; no partial mixing).
    std::string v1WithV2Key = v1;
    const auto insertAt = v1WithV2Key.find("\n}\n");
    CHECK(insertAt != std::string::npos);
    v1WithV2Key.insert(insertAt, ",\n  \"radius_mode\": \"fixed\"");
    err.clear();
    CHECK(!ProvenanceFromJson(v1WithV2Key, out, &err));
    CHECK(err.find("unknown key") != std::string::npos);
}

// provenance-v3-key-set (2026-10-15): a v2 sidecar (no camera-convention keys)
// reads with the v3 defaults -- exactly what every pre-v3 dataset used -- and a
// v2 file carrying a v3-only key is rejected. A v3 file round-trips the keys.
void TestV2ReadsWithV3DefaultsAndV3RoundTrips() {
    const char* v3Keys[] = { "pose_quat_convention", "orbit_path_kind", "orbit_path_params",
                             "orbit_roll_deg", "orbit_target_offset_frac",
                             "orbit_target_bearing_deg", "orbit_up_mode", "fovy_protocol",
                             "orbit_min_nn_deg_raw", "orbit_min_nn_deg_relaxed",
                             "split_families" };
    std::string v2 = ProvenanceToJson(Sample());
    const auto verPos = v2.find("\"format_version\": 3");
    CHECK(verPos != std::string::npos);
    v2.replace(verPos, 19, "\"format_version\": 2");
    for (const char* key : v3Keys) {
        const std::string needle = std::string("  \"") + key + "\"";
        const auto pos = v2.find(needle);
        CHECK(pos != std::string::npos);
        if (pos == std::string::npos) continue;
        v2.erase(pos, v2.find('\n', pos) - pos + 1);
    }
    DatasetProvenance out;
    std::string err;
    CHECK(ProvenanceFromJson(v2, out, &err));
    if (!err.empty()) std::fprintf(stderr, "v2 parse error: %s\n", err.c_str());
    CHECK(out.poseQuatConvention == "direction_yaw_pitch");
    CHECK(out.orbitPathKind == "scatter");
    CHECK(out.orbitPathParams.empty());
    CHECK(out.orbitRollDeg == 0.0f);
    CHECK(out.orbitUpMode == "world_pole_safe");
    CHECK(out.fovyProtocol == "refit_radius");

    std::string v2WithV3Key = v2;
    v2WithV3Key.insert(v2WithV3Key.find("\n}\n"), ",\n  \"orbit_roll_deg\": 0");
    err.clear();
    CHECK(!ProvenanceFromJson(v2WithV3Key, out, &err));
    CHECK(err.find("unknown key") != std::string::npos);

    DatasetProvenance a = Sample();
    a.poseQuatConvention = "basis";
    a.orbitPathKind = "helix";
    a.orbitPathParams = "turns=4;band=75";
    a.orbitRollDeg = 90.0f;
    a.orbitTargetOffsetFrac = 0.25f;
    a.orbitTargetBearingDeg = 45.0f;
    a.fovyProtocol = "fixed_radius";
    a.orbitMinNnDegRaw = 3.25f;
    a.orbitMinNnDegRelaxed = 4.5f;
    DatasetProvenance b;
    err.clear();
    CHECK(ProvenanceFromJson(ProvenanceToJson(a), b, &err));
    CHECK(b.poseQuatConvention == "basis");
    CHECK(b.orbitPathKind == "helix");
    CHECK(b.orbitPathParams == "turns=4;band=75");
    CHECK(b.orbitRollDeg == 90.0f);
    CHECK(b.orbitTargetOffsetFrac == 0.25f);
    CHECK(b.orbitTargetBearingDeg == 45.0f);
    CHECK(b.fovyProtocol == "fixed_radius");
    CHECK(b.orbitMinNnDegRaw == 3.25f);
    CHECK(b.orbitMinNnDegRelaxed == 4.5f);
    // Two runs differing only in quaternion convention are NOT the same run.
    std::string why;
    DatasetProvenance c = Sample();
    CHECK(!SameCollectionRun(a, c, &why));
}

void TestSameCollectionRun() {
    DatasetProvenance a = Sample();
    DatasetProvenance b = Sample();

    // Progress and build fields are not identity.
    b.complete = false;
    b.recordCount = 17;
    b.payloadCrc32 = 1;
    b.buildGitCommit = "different";
    std::string why;
    CHECK(SameCollectionRun(a, b, &why));

    // Geometry differs -> different run, and the field is named.
    b.sceneGeometrySha256 = std::string(64, 'b');
    why.clear();
    CHECK(!SameCollectionRun(a, b, &why));
    CHECK(why.find("scene_geometry_sha256") != std::string::npos);

    // A content-affecting parameter differs -> different run.
    DatasetProvenance c = Sample();
    c.rayGrid = 32;
    why.clear();
    CHECK(!SameCollectionRun(a, c, &why));
    CHECK(why.find("ray_grid") != std::string::npos);
}

} // namespace

int main() {
    TestSha256FipsVectors();
    TestFileSha256();
    TestJsonRoundtrip();
    TestFileRoundtrip();
    TestClosedFormat();
    TestV1StillReadsAsFixed();
    TestV2ReadsWithV3DefaultsAndV3RoundTrips();
    TestSameCollectionRun();
    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
