// Cache-vs-live parity gate (backlog cache-vs-live-parity-gate).
//
// Usage: nosp_inference_cache_parity_tests [dynamic_model.onnx]
//
// Store checks (no model needed) run in every build: byte-identical round trip,
// stale-fingerprint refusal, magic / version / CRC refusal, populate-from-store,
// zero-allocation lookup, heat-map renders.
//
// Model checks need ONNX Runtime. Without NOSP_ENABLE_ONNXRUNTIME the binary
// prints NOT APPLICABLE and exits 0 (after the store checks). With it:
//   - the cache is baked in-process from the Model 2 LUT (PopulatePoseGrid) and
//     written to a store, then read back and loaded into a PopulatedInferenceCache;
//   - G (asserted): every grid pose that the bake accepted is a Hit whose split
//     equals the populated answer exactly; rejected poses are not Hits;
//   - S (asserted): a stale fingerprint is refused for the real store;
//   - Z (asserted): every Lookup is allocation-free (NOSP_EXPECT_NO_ALLOC);
//   - D (asserted): a second populate run serializes to the same bytes;
//   - H (report only): held-out poses (not grid poses) compared against live
//     single-pose inference: coverage, agreement on hits, Spearman rho of offsets.
//     No held-out agreement threshold is asserted; the backlog entry names the
//     0.90 / 0.97 gates but does not define them for this metric.
//
// Model argument: argv[1] is the dynamic-batch dummy export (CTest
// model2_dynamic_fixture); it is baked with chunk 7 so the chunk remainder runs.
// Without argv[1] the shipped assets/neural/nosp_model2_lut.onnx is used with
// chunk 1 (static batch-1 graph).

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/neural/BatchPrecompute.hpp"
#include "nosp/neural/InferenceCache.hpp"
#include "nosp/neural/InferenceCacheStore.hpp"
#include "nosp/neural/OnnxRuntimeBridge.hpp"
#include "nosp/neural/PoseTensorEncoder.hpp"
#include "nosp/spatial/DatasetProvenance.hpp" // ComputeSha256Hex (dataset digest of a text label)
#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
#include <numeric>
#include <span>
#include <string>
#include <string_view>
#include <vector>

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

using nosp::SpatialSplit;
using nosp::neural::BoundingSphere;
using nosp::neural::CellHeatOf;
using nosp::neural::DigestFromHex;
using nosp::neural::DigestToHex;
using nosp::neural::InferenceCacheEntry;
using nosp::neural::InferenceCacheFingerprint;
using nosp::neural::InferenceCacheStore;
using nosp::neural::LookupStatus;
using nosp::neural::ModelFingerprintKey;
using nosp::neural::PoseTensorEncoder;
using nosp::neural::ParseInferenceCacheStore;
using nosp::neural::PopulatedInferenceCache;
using nosp::neural::PopulateCacheFromStore;
using nosp::neural::PopulateReport;
using nosp::neural::QuantizationConfig;
using nosp::neural::ReadInferenceCacheStore;
using nosp::neural::RenderHeatmapCsv;
using nosp::neural::RenderHeatmapPpm;
using nosp::neural::Sha256Digest;
using nosp::neural::SerializeInferenceCacheStore;
using nosp::neural::SplitPrediction;
using nosp::neural::WriteHeatmapCsv;
using nosp::neural::WriteHeatmapPpm;
using nosp::neural::WriteInferenceCacheStore;

std::filesystem::path TempDir() {
    const std::filesystem::path dir = std::filesystem::temp_directory_path() / "nosp_inference_cache_parity";
    std::error_code ec;
    std::filesystem::create_directories(dir, ec);
    return dir;
}

Sha256Digest DigestOfText(std::string_view text) {
    std::vector<std::uint8_t> bytes;
    bytes.reserve(text.size());
    for (const char c : text) bytes.push_back(static_cast<std::uint8_t>(c));
    Sha256Digest digest{};
    CHECK(DigestFromHex(nosp::spatial::ComputeSha256Hex(bytes), digest));
    return digest;
}

Camera3D CameraAt(const Vector3& position, const Vector3& target) {
    Camera3D camera{};
    camera.position = position;
    camera.target = target;
    camera.up = Vector3{ 0.0f, 1.0f, 0.0f };
    camera.fovy = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;
    return camera;
}

std::vector<std::uint8_t> ReadFileBytes(const std::filesystem::path& path) {
    std::ifstream in(path, std::ios::binary);
    return std::vector<std::uint8_t>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

// ---------------------------------------------------------------------------
// Store checks (every build)
// ---------------------------------------------------------------------------

InferenceCacheStore SyntheticStore() {
    InferenceCacheStore store;
    store.grid.directions = 4;
    store.grid.radiusScales = { 1.0f, 1.5f };
    store.grid.orbitBounds = BoundingBox{ Vector3{ -1.0f, -1.0f, -1.0f }, Vector3{ 1.0f, 1.0f, 1.0f } };
    store.grid.encoderBounds = BoundingSphere{ Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f };
    store.fingerprint.dataset = DigestOfText("synthetic-dataset");
    store.fingerprint.model = DigestOfText("synthetic-model");
    for (std::size_t i = 0; i < 8; ++i) {
        InferenceCacheEntry e;
        const float angle = 0.7f * static_cast<float>(i);
        const float r = i < 4 ? 1.0f : 1.5f;
        e.position = Vector3{ r * std::cos(angle), 0.3f * static_cast<float>(i) - 1.0f, r * std::sin(angle) };
        e.target = Vector3{ 0.0f, 0.0f, 0.0f };
        e.valid = (i != 3); // one rejected cell
        if (e.valid) {
            e.axis = static_cast<int>(i % 3);
            e.offset = 0.2f + 0.05f * static_cast<float>(i);
            if (i % 2 == 0) { // odd cells carry no logits (margin not computable)
                e.axisLogits = { 0.5f * static_cast<float>(i), 0.1f, -0.2f };
                e.axisLogitCount = 3;
            }
        }
        store.entries.push_back(e);
    }
    return store;
}

void RunStoreChecks() {
    std::printf("-- store checks (no model needed) --\n");
    const InferenceCacheStore store = SyntheticStore();
    const InferenceCacheFingerprint fp = store.fingerprint;
    const std::vector<std::uint8_t> bytes = SerializeInferenceCacheStore(store);
    std::string err;

    // Round trip through bytes is byte-identical.
    InferenceCacheStore parsed;
    CHECK(ParseInferenceCacheStore(bytes, fp, parsed, err));
    CHECK(SerializeInferenceCacheStore(parsed) == bytes);
    CHECK(parsed.entries.size() == store.entries.size());

    // Round trip through a file is byte-identical, and the file is the serialized bytes.
    const std::filesystem::path file = TempDir() / "synthetic.nospcache";
    CHECK(WriteInferenceCacheStore(file, store, err));
    CHECK(ReadFileBytes(file) == bytes);
    InferenceCacheStore fromFile;
    CHECK(ReadInferenceCacheStore(file, fp, fromFile, err));
    CHECK(SerializeInferenceCacheStore(fromFile) == bytes);

    // Stale fingerprints are refused, and nothing is returned.
    InferenceCacheFingerprint staleModel = fp;
    staleModel.model[0] ^= 0xFFu;
    InferenceCacheStore refused;
    CHECK(!ParseInferenceCacheStore(bytes, staleModel, refused, err));
    CHECK(err.find("stale") != std::string::npos && err.find("model") != std::string::npos);
    CHECK(refused.entries.empty());

    InferenceCacheFingerprint staleDataset = fp;
    staleDataset.dataset[31] ^= 0x01u;
    CHECK(!ParseInferenceCacheStore(bytes, staleDataset, refused, err));
    CHECK(err.find("stale") != std::string::npos && err.find("dataset") != std::string::npos);

    // Wrong magic, wrong version, CRC mismatch, truncation: all refused.
    std::vector<std::uint8_t> bad = bytes;
    bad[0] ^= 0x01u;
    CHECK(!ParseInferenceCacheStore(bad, fp, refused, err));
    CHECK(err.find("magic") != std::string::npos);

    bad = bytes;
    bad[8] = 2; // version 2
    CHECK(!ParseInferenceCacheStore(bad, fp, refused, err));
    CHECK(err.find("version") != std::string::npos);

    bad = bytes;
    bad[bad.size() - 6] ^= 0x10u; // a byte inside the last entry
    CHECK(!ParseInferenceCacheStore(bad, fp, refused, err));
    CHECK(err.find("CRC") != std::string::npos);

    bad = bytes;
    bad.resize(bad.size() - 10);
    CHECK(!ParseInferenceCacheStore(bad, fp, refused, err));

    // Populate from the store; lookups are hits with the stored answers and allocation-free.
    PopulatedInferenceCache cache(QuantizationConfig{}, parsed.grid.encoderBounds);
    CHECK(PopulateCacheFromStore(parsed, cache, err));
    CHECK(cache.Bound());
    CHECK(cache.ModelFingerprint() == ModelFingerprintKey(fp));
    std::size_t validCount = 0;
    for (const InferenceCacheEntry& e : parsed.entries) {
        if (e.valid) ++validCount;
    }
    CHECK(cache.Size() == validCount);
    for (const InferenceCacheEntry& e : parsed.entries) {
        const Camera3D camera = CameraAt(e.position, e.target);
        SpatialSplit split{};
        LookupStatus status = LookupStatus::NotApplicable;
        NOSP_EXPECT_NO_ALLOC({ status = cache.Lookup(camera, split); });
        if (e.valid) {
            CHECK(status == LookupStatus::Hit);
            CHECK(split.axis == e.axis && split.offset == e.offset);
        } else {
            CHECK(status != LookupStatus::Hit);
        }
    }

    // Heat map: margin math, CSV shape, PPM size, refusal of a bad cell size.
    InferenceCacheEntry flat;
    flat.valid = true;
    flat.axis = 1;
    flat.axisLogits = { 0.0f, 0.0f, 0.0f };
    flat.axisLogitCount = 3;
    CHECK(std::fabs(CellHeatOf(flat).margin) < 1e-6f);
    flat.axisLogits = { 10.0f, 0.0f, 0.0f };
    CHECK(CellHeatOf(flat).margin > 0.99f);
    CHECK(CellHeatOf(flat).axis == 1);

    const std::string csv = RenderHeatmapCsv(store);
    CHECK(static_cast<std::size_t>(std::count(csv.begin(), csv.end(), '\n')) == store.entries.size() + 1);

    std::vector<std::uint8_t> ppm;
    CHECK(RenderHeatmapPpm(store, 8, ppm, err));
    const std::string ppmHeader = "P6\n32 16\n255\n"; // 4 directions x 2 shells, 8 px cells
    CHECK(ppm.size() == ppmHeader.size() + 32 * 16 * 3);
    CHECK(std::equal(ppmHeader.begin(), ppmHeader.end(), ppm.begin()));
    CHECK(!RenderHeatmapPpm(store, 0, ppm, err));

    CHECK(WriteHeatmapCsv(store, TempDir() / "synthetic_heat.csv", err));
    CHECK(WriteHeatmapPpm(store, TempDir() / "synthetic_heat.ppm", 8, err));

    std::error_code ec;
    std::filesystem::remove(file, ec);
}

// ---------------------------------------------------------------------------
// Model checks (ONNX Runtime builds only)
// ---------------------------------------------------------------------------

#ifdef NOSP_ENABLE_ONNXRUNTIME

constexpr int kGridDirections = 16;     // grid: 16 directions x shells {1.0, 1.5}
constexpr int kHeldOutDirections = 13;  // held out: 13 directions at shell 1.25 (no grid pose)
constexpr float kHeldOutScale = 1.25f;
constexpr std::size_t kDynamicChunk = 7; // exercises the chunk remainder on the dynamic graph

BoundingBox SceneBounds() {
    return BoundingBox{ Vector3{ -1.0f, -1.0f, -1.0f }, Vector3{ 1.0f, 1.0f, 1.0f } };
}

BoundingSphere EncoderBounds() {
    return BoundingSphere{ Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f };
}

std::filesystem::path FindFallbackModel() {
    std::filesystem::path dir = std::filesystem::current_path();
    for (int up = 0; up < 6; ++up) {
        const std::filesystem::path candidate = dir / "assets" / "neural" / "nosp_model2_lut.onnx";
        if (std::filesystem::exists(candidate)) return candidate;
        if (!dir.has_parent_path() || dir.parent_path() == dir) break;
        dir = dir.parent_path();
    }
    return {};
}

// Live single-pose inference, decoded like the controller's Model 2 predictor
// (argmax over the three axis logits, ties to the lowest index; offset is
// component 3), then sanitised with the shared rules.
bool LiveSplit(const nosp::neural::OnnxRuntimeBridge& model2, const Camera3D& camera, SplitPrediction& out) {
    out = SplitPrediction{};
    std::array<float, PoseTensorEncoder::kFourierFeatureDim> row{};
    PoseTensorEncoder::Encode(camera, EncoderBounds(), std::span<float>(row.data(), row.size()), true);
    float ax = 0.0f;
    float ay = 0.0f;
    float az = 0.0f;
    float offset = 0.0f;
    float viewDepth = 0.0f;
    if (!model2.RunModel2Inference(row.data(), std::vector<std::int64_t>{ 1, 28 }, ax, ay, az, offset,
                                   viewDepth)) {
        return false;
    }
    const std::array<float, 3> logits{ ax, ay, az };
    int best = 0;
    for (int i = 1; i < 3; ++i) {
        if (logits[static_cast<std::size_t>(i)] > logits[static_cast<std::size_t>(best)]) best = i;
    }
    out.axis = best;
    out.offset = offset;
    out.viewDepthDistance = viewDepth;
    out.axisLogits = logits;
    out.axisLogitCount = 3;
    out.valid = true;
    bool clamped = false;
    return nosp::neural::SanitizeSplitPrediction(out, true, clamped) ==
           nosp::neural::SplitPredictionCheck::Accepted;
}

bool SameSplit(const SpatialSplit& a, const SplitPrediction& b) {
    return a.axis == b.axis && a.offset == b.offset;
}

bool IsGridPose(const Camera3D& camera, const std::vector<nosp::camera::OrbitPose>& grid) {
    return std::any_of(grid.begin(), grid.end(), [&](const nosp::camera::OrbitPose& g) {
        return g.camera.position.x == camera.position.x && g.camera.position.y == camera.position.y &&
               g.camera.position.z == camera.position.z && g.camera.target.x == camera.target.x &&
               g.camera.target.y == camera.target.y && g.camera.target.z == camera.target.z;
    });
}

// Spearman rho = Pearson correlation of average ranks (ties share the mean rank).
std::vector<double> AverageRanks(const std::vector<double>& values) {
    const std::size_t n = values.size();
    std::vector<std::size_t> order(n);
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    std::stable_sort(order.begin(), order.end(),
                     [&](std::size_t a, std::size_t b) { return values[a] < values[b]; });
    std::vector<double> ranks(n);
    std::size_t i = 0;
    while (i < n) {
        std::size_t j = i;
        while (j + 1 < n && values[order[j + 1]] == values[order[i]]) ++j;
        const double average = (static_cast<double>(i) + static_cast<double>(j)) / 2.0 + 1.0;
        for (std::size_t k = i; k <= j; ++k) ranks[order[k]] = average;
        i = j + 1;
    }
    return ranks;
}

double Pearson(const std::vector<double>& a, const std::vector<double>& b) {
    const double n = static_cast<double>(a.size());
    const double ma = std::accumulate(a.begin(), a.end(), 0.0) / n;
    const double mb = std::accumulate(b.begin(), b.end(), 0.0) / n;
    double sab = 0.0;
    double saa = 0.0;
    double sbb = 0.0;
    for (std::size_t i = 0; i < a.size(); ++i) {
        sab += (a[i] - ma) * (b[i] - mb);
        saa += (a[i] - ma) * (a[i] - ma);
        sbb += (b[i] - mb) * (b[i] - mb);
    }
    if (saa <= 0.0 || sbb <= 0.0) return std::numeric_limits<double>::quiet_NaN();
    return sab / std::sqrt(saa * sbb);
}

void RunParityGate(const std::filesystem::path& modelPath, std::size_t chunk) {
    std::printf("model: %s (chunk %zu)\n", modelPath.string().c_str(), chunk);
    CHECK(!modelPath.empty() && std::filesystem::exists(modelPath));
    if (modelPath.empty() || !std::filesystem::exists(modelPath)) return;

    auto model2 = nosp::neural::OnnxRuntimeBridge::CreateModel2LUTBridge(modelPath.string());
    CHECK(model2 != nullptr);
    if (model2 == nullptr) return;

    nosp::neural::BatchPopulateConfig config;
    config.orbit.count = kGridDirections;
    config.orbit.radiusMode = nosp::camera::RadiusMode::Shells;
    config.orbit.radiusScales = { 1.0f, 1.5f };
    config.orbitBounds = SceneBounds();
    config.encoderBounds = EncoderBounds();
    config.chunkSize = chunk;

    // Bake in-process, then store.
    const nosp::neural::BatchPopulateResult result = nosp::neural::PopulatePoseGrid(*model2, config);
    CHECK(result.ok);
    if (!result.ok) return;
    CHECK(result.predictions.size() == static_cast<std::size_t>(kGridDirections) * 2);

    std::string err;
    InferenceCacheFingerprint fp;
    fp.dataset = DigestOfText("parity-gate: no dataset named");
    CHECK(nosp::neural::ComputeModelDigest(modelPath, fp.model, err));

    InferenceCacheStore store;
    CHECK(nosp::neural::MakeInferenceCacheStore(config, result, fp, store, err));
    const std::vector<std::uint8_t> bytes = SerializeInferenceCacheStore(store);

    // D: a second populate run serializes to the same bytes.
    const nosp::neural::BatchPopulateResult again = nosp::neural::PopulatePoseGrid(*model2, config);
    InferenceCacheStore storeAgain;
    CHECK(again.ok && nosp::neural::MakeInferenceCacheStore(config, again, fp, storeAgain, err));
    CHECK(SerializeInferenceCacheStore(storeAgain) == bytes);

    // Store round trip through a file: byte-identical, and the file is the bytes.
    const std::filesystem::path file = TempDir() / "parity_gate.nospcache";
    CHECK(WriteInferenceCacheStore(file, store, err));
    CHECK(ReadFileBytes(file) == bytes);
    InferenceCacheStore loaded;
    CHECK(ReadInferenceCacheStore(file, fp, loaded, err));
    CHECK(SerializeInferenceCacheStore(loaded) == bytes);

    // S: the same file under a stale model fingerprint is refused.
    InferenceCacheFingerprint stale = fp;
    stale.model[0] ^= 0x5Au;
    InferenceCacheStore staleLoaded;
    CHECK(!ReadInferenceCacheStore(file, stale, staleLoaded, err));
    CHECK(err.find("stale") != std::string::npos);
    CHECK(staleLoaded.entries.empty());

    // Load into the cache the controller will consult.
    PopulatedInferenceCache cache(QuantizationConfig{}, loaded.grid.encoderBounds);
    CHECK(PopulateCacheFromStore(loaded, cache, err));
    CHECK(cache.Bound());

    // G: grid poses. Every accepted pose is a Hit with the exact populated split;
    // rejected poses are not Hits. Lookups are allocation-free (Z).
    std::size_t gridValid = 0;
    std::size_t gridExact = 0;
    for (std::size_t i = 0; i < result.poses.size(); ++i) {
        const Camera3D& camera = result.poses[i].camera;
        const SplitPrediction& pred = result.predictions[i];
        SpatialSplit split{};
        LookupStatus status = LookupStatus::NotApplicable;
        NOSP_EXPECT_NO_ALLOC({ status = cache.Lookup(camera, split); });
        if (pred.valid) {
            ++gridValid;
            CHECK(status == LookupStatus::Hit);
            const bool exact = SameSplit(split, pred);
            CHECK(exact);
            if (exact) ++gridExact;
        } else {
            CHECK(status != LookupStatus::Hit);
        }
    }
    std::printf("grid: %zu poses, %zu accepted, %zu exact cache answers\n", result.poses.size(), gridValid,
                gridExact);

    // Grid, live vs cached (report only): ORT batched and single-pose numerics can differ.
    std::size_t gridLiveValid = 0;
    std::size_t gridLiveAgree = 0;
    double gridMaxOffsetDiff = 0.0;
    for (std::size_t i = 0; i < result.poses.size(); ++i) {
        if (!result.predictions[i].valid) continue;
        SplitPrediction live;
        if (!LiveSplit(*model2, result.poses[i].camera, live)) continue;
        ++gridLiveValid;
        if (live.axis == result.predictions[i].axis) ++gridLiveAgree;
        gridMaxOffsetDiff = std::max(gridMaxOffsetDiff,
                                     static_cast<double>(std::fabs(live.offset - result.predictions[i].offset)));
    }
    std::printf("grid live vs cache (report only): axis agreement %zu / %zu, max |offset diff| %.3g\n",
                gridLiveAgree, gridLiveValid, gridMaxOffsetDiff);

    // H: held-out poses (not grid poses). Coverage, agreement on hits, Spearman rho of offsets.
    nosp::camera::OrbitParams heldParams;
    heldParams.count = kHeldOutDirections;
    heldParams.radiusMode = nosp::camera::RadiusMode::Shells;
    heldParams.radiusScales = { kHeldOutScale };
    std::vector<nosp::camera::OrbitPose> held;
    CHECK(nosp::neural::BuildPoseGrid(heldParams, SceneBounds(), held, err));

    std::size_t heldTotal = 0;
    std::size_t heldLiveValid = 0;
    std::size_t hits = 0;
    std::size_t misses = 0;
    std::size_t outOfBand = 0;
    std::size_t hitAgree = 0;
    std::vector<double> cachedOffsets;
    std::vector<double> liveOffsets;
    for (const nosp::camera::OrbitPose& p : held) {
        if (IsGridPose(p.camera, result.poses)) continue;
        ++heldTotal;
        SpatialSplit split{};
        LookupStatus status = LookupStatus::NotApplicable;
        NOSP_EXPECT_NO_ALLOC({ status = cache.Lookup(p.camera, split); });
        switch (status) {
            case LookupStatus::Hit: ++hits; break;
            case LookupStatus::Miss: ++misses; break;
            case LookupStatus::OutOfBand: ++outOfBand; break;
            case LookupStatus::NotApplicable: break;
        }
        SplitPrediction live;
        if (!LiveSplit(*model2, p.camera, live)) continue;
        ++heldLiveValid;
        if (status == LookupStatus::Hit) {
            if (split.axis == live.axis) ++hitAgree;
            cachedOffsets.push_back(static_cast<double>(split.offset));
            liveOffsets.push_back(static_cast<double>(live.offset));
        }
    }
    std::printf("held-out (report only): %zu poses (live-valid %zu); cache hit %zu, miss %zu, out-of-band %zu\n",
                heldTotal, heldLiveValid, hits, misses, outOfBand);
    std::printf("held-out agreement on hits (report only): %zu / %zu\n", hitAgree, hits);
    if (cachedOffsets.size() >= 3) {
        std::printf("held-out Spearman rho of offsets on hits (report only): %.4f\n",
                    Pearson(AverageRanks(cachedOffsets), AverageRanks(liveOffsets)));
    } else {
        std::printf("held-out Spearman rho of offsets (report only): n/a (%zu hits, need 3)\n",
                    cachedOffsets.size());
    }

    // U: a pose outside the populated radius band is OutOfBand, never a Hit.
    const float autoRadius =
        nosp::camera::OrbitRig::AutoRadius(SceneBounds(), config.orbit.fovyDeg, config.orbit.fitMargin);
    const Camera3D outsideCamera =
        CameraAt(Vector3{ 0.0f, 0.0f, -3.0f * autoRadius }, Vector3{ 0.0f, 0.0f, 0.0f });
    SpatialSplit outsideSplit{};
    LookupStatus outsideStatus = LookupStatus::NotApplicable;
    NOSP_EXPECT_NO_ALLOC({ outsideStatus = cache.Lookup(outsideCamera, outsideSplit); });
    CHECK(outsideStatus == LookupStatus::OutOfBand);

    // Heat-map renders of the loaded store (no window).
    CHECK(WriteHeatmapPpm(loaded, TempDir() / "parity_gate_heat.ppm", 8, err));
    CHECK(WriteHeatmapCsv(loaded, TempDir() / "parity_gate_heat.csv", err));

    std::error_code ec;
    std::filesystem::remove(file, ec);
}

#endif // NOSP_ENABLE_ONNXRUNTIME

} // namespace

int main(int argc, char** argv) {
    std::printf("=== Inference Cache Parity Gate ===\n");
    RunStoreChecks();

#ifdef NOSP_ENABLE_ONNXRUNTIME
    const std::filesystem::path model = argc > 1 ? std::filesystem::path(argv[1]) : FindFallbackModel();
    const std::size_t chunk = argc > 1 ? kDynamicChunk : 1;
    RunParityGate(model, chunk);
#else
    (void)argc;
    (void)argv;
    std::printf("NOT APPLICABLE: ONNX Runtime support is not compiled in (NOSP_ENABLE_ONNXRUNTIME undefined); "
                "no live model to compare the cache against. Store checks above ran.\n");
#endif

    CHECK(nosp::test::GetFailureCount() == 0); // zero-allocation violations from NOSP_EXPECT_NO_ALLOC
    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
#ifdef NOSP_ENABLE_ONNXRUNTIME
    std::printf("GATE: %s\n", g_failures == 0
                                  ? "PASS (grid exact, store round trip, stale refusal, zero-allocation lookup; held-out reported only)"
                                  : "FAIL");
#else
    std::printf("GATE: NOT APPLICABLE\n");
#endif
    return g_failures == 0 ? 0 : 1;
}
