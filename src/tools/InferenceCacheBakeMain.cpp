// nosp_cache_bake: offline bake of the Model 2 LUT pose-keyed inference cache
// (backlog offline-bake-tool). Headless: no window, no render context.
//
//   nosp_cache_bake --model M.onnx --out cache.nospcache
//       [--dataset-sha HEX64] [--directions N] [--scales a,b,c]
//       [--chunk K] [--heatmap out.ppm | out.csv]
//
// The populate path is PopulatePoseGrid (the same code the runtime uses), so a
// baked file loads and matches an in-process populate bit-for-bit.
//
// Exit codes: 0 ok, 2 failure (model, populate, write, read-back, heat map),
//             3 usage (bad or missing arguments).

#include "nosp/neural/BatchPrecompute.hpp"
#include "nosp/neural/InferenceCache.hpp"
#include "nosp/neural/InferenceCacheStore.hpp"
#include "nosp/neural/OnnxRuntimeBridge.hpp"

#include <cerrno>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <string_view>
#include <vector>

namespace {

constexpr int kExitOk = 0;
constexpr int kExitFailure = 2;
constexpr int kExitUsage = 3;

constexpr int kDefaultDirections = 64;
constexpr int kDefaultChunk = 64;
constexpr int kMaxDirections = 1000000;

// Used only by the ONNX Runtime branch of main, hence [[maybe_unused]].
[[maybe_unused]] constexpr int kHeatmapCellPixels = 8;

// Scene bounds and encoder sphere: the unit box and unit sphere used by the
// batch-precompute tests. A production bake for another scene needs these
// as flags (open item, see the report).
[[maybe_unused]] const BoundingBox kSceneBounds{ Vector3{ -1.0f, -1.0f, -1.0f }, Vector3{ 1.0f, 1.0f, 1.0f } };
[[maybe_unused]] const nosp::neural::BoundingSphere kEncoderBounds{ Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f };

struct Options {
    std::string model;
    std::string out;
    std::string heatmap;
    std::string datasetSha;
    int directions = kDefaultDirections;
    std::vector<float> scales{ 1.0f, 1.5f };
    int chunk = kDefaultChunk;
};

enum class ParseResult { Ok, Help, Usage };

void PrintUsage(std::FILE* f) {
    std::fprintf(f,
                 "usage: nosp_cache_bake --model M.onnx --out cache.nospcache\n"
                 "         [--dataset-sha HEX64] [--directions N] [--scales a,b,c]\n"
                 "         [--chunk K] [--heatmap out.ppm|out.csv]\n"
                 "exit: 0 ok, 2 failure, 3 usage\n");
}

bool ParsePositiveInt(const char* text, int maxValue, int& out) {
    char* end = nullptr;
    errno = 0;
    const long v = std::strtol(text, &end, 10);
    if (end == text || *end != '\0' || errno != 0 || v < 1 || v > maxValue) return false;
    out = static_cast<int>(v);
    return true;
}

bool ParseScales(const char* text, std::vector<float>& out) {
    out.clear();
    std::string_view rest(text);
    while (true) {
        const std::size_t comma = rest.find(',');
        const std::string token(rest.substr(0, comma));
        char* end = nullptr;
        const float v = std::strtof(token.c_str(), &end);
        if (token.empty() || end != token.c_str() + token.size() || !std::isfinite(v) || v <= 0.0f) {
            return false;
        }
        out.push_back(v);
        if (comma == std::string_view::npos) break;
        rest.remove_prefix(comma + 1);
        if (rest.empty()) return false; // trailing comma
    }
    return !out.empty();
}

ParseResult ParseArgs(int argc, char** argv, Options& o) {
    for (int i = 1; i < argc; ++i) {
        const std::string_view arg(argv[i]);
        if (arg == "--help" || arg == "-h") return ParseResult::Help;

        // Every option takes one value.
        if (i + 1 >= argc) return ParseResult::Usage;
        const char* value = argv[++i];

        if (arg == "--model") {
            o.model = value;
        } else if (arg == "--out") {
            o.out = value;
        } else if (arg == "--heatmap") {
            o.heatmap = value;
        } else if (arg == "--dataset-sha") {
            o.datasetSha = value;
        } else if (arg == "--directions") {
            if (!ParsePositiveInt(value, kMaxDirections, o.directions)) return ParseResult::Usage;
        } else if (arg == "--scales") {
            if (!ParseScales(value, o.scales)) return ParseResult::Usage;
        } else if (arg == "--chunk") {
            if (!ParsePositiveInt(value, kMaxDirections, o.chunk)) return ParseResult::Usage;
        } else {
            return ParseResult::Usage;
        }
    }
    if (o.model.empty() || o.out.empty()) return ParseResult::Usage;
    return ParseResult::Ok;
}

} // namespace

int main(int argc, char** argv) {
    using namespace nosp::neural;

    Options opt;
    switch (ParseArgs(argc, argv, opt)) {
        case ParseResult::Help:
            PrintUsage(stdout);
            return kExitOk;
        case ParseResult::Usage:
            PrintUsage(stderr);
            return kExitUsage;
        case ParseResult::Ok:
            break;
    }

    const std::size_t gridSize = static_cast<std::size_t>(opt.directions) * opt.scales.size();
    if (gridSize > PopulatedInferenceCache::kCapacity) {
        std::fprintf(stderr, "nosp_cache_bake: grid of %zu poses exceeds the cache capacity (%zu); "
                             "a store that large would not load\n",
                     gridSize, PopulatedInferenceCache::kCapacity);
        return kExitUsage;
    }

    InferenceCacheFingerprint fingerprint;
    if (!opt.datasetSha.empty()) {
        if (!DigestFromHex(opt.datasetSha, fingerprint.dataset)) {
            std::fprintf(stderr, "nosp_cache_bake: --dataset-sha must be 64 hex characters\n");
            return kExitUsage;
        }
    } else {
        std::fprintf(stderr, "nosp_cache_bake: note: no --dataset-sha given; the dataset digest is all zero\n");
    }

    std::string error;
    if (!ComputeModelDigest(opt.model, fingerprint.model, error)) {
        std::fprintf(stderr, "nosp_cache_bake: %s\n", error.c_str());
        return kExitFailure;
    }

#ifndef NOSP_ENABLE_ONNXRUNTIME
    std::fprintf(stderr, "nosp_cache_bake: ONNX Runtime support is not compiled in "
                         "(NOSP_ENABLE_ONNXRUNTIME undefined); nothing can be baked\n");
    return kExitFailure;
#else
    auto model2 = OnnxRuntimeBridge::CreateModel2LUTBridge(opt.model);
    if (!model2) {
        std::fprintf(stderr, "nosp_cache_bake: cannot load %s as the Model 2 LUT "
                             "(session or signature check failed)\n", opt.model.c_str());
        return kExitFailure;
    }

    BatchPopulateConfig config;
    config.orbit.count = opt.directions;
    config.orbit.radiusMode = nosp::camera::RadiusMode::Shells;
    config.orbit.radiusScales = opt.scales;
    config.orbitBounds = kSceneBounds;
    config.encoderBounds = kEncoderBounds;
    config.chunkSize = static_cast<std::size_t>(opt.chunk);

    const BatchPopulateResult result = PopulatePoseGrid(*model2, config);
    if (!result.ok) {
        std::fprintf(stderr, "nosp_cache_bake: populate failed: %s\n", result.error.c_str());
        return kExitFailure;
    }

    InferenceCacheStore store;
    if (!MakeInferenceCacheStore(config, result, fingerprint, store, error)) {
        std::fprintf(stderr, "nosp_cache_bake: %s\n", error.c_str());
        return kExitFailure;
    }
    if (!WriteInferenceCacheStore(opt.out, store, error)) {
        std::fprintf(stderr, "nosp_cache_bake: %s\n", error.c_str());
        return kExitFailure;
    }

    // Read the file back under the same fingerprint: the written file must load
    // and re-serialize to the same bytes.
    InferenceCacheStore readBack;
    if (!ReadInferenceCacheStore(opt.out, fingerprint, readBack, error)) {
        std::fprintf(stderr, "nosp_cache_bake: read-back failed: %s\n", error.c_str());
        return kExitFailure;
    }
    if (SerializeInferenceCacheStore(readBack) != SerializeInferenceCacheStore(store)) {
        std::fprintf(stderr, "nosp_cache_bake: read-back does not re-serialize to the written bytes\n");
        return kExitFailure;
    }

    if (!opt.heatmap.empty()) {
        const bool asCsv = std::filesystem::path(opt.heatmap).extension() == ".csv";
        const bool wrote = asCsv ? WriteHeatmapCsv(store, opt.heatmap, error)
                                 : WriteHeatmapPpm(store, opt.heatmap, kHeatmapCellPixels, error);
        if (!wrote) {
            std::fprintf(stderr, "nosp_cache_bake: %s\n", error.c_str());
            return kExitFailure;
        }
    }

    std::size_t valid = 0;
    for (const InferenceCacheEntry& e : store.entries) {
        if (e.valid) ++valid;
    }
    std::printf("nosp_cache_bake: wrote %s\n", opt.out.c_str());
    std::printf("  grid: %d directions x %zu shells = %zu poses (chunk %d)\n", opt.directions,
                opt.scales.size(), gridSize, opt.chunk);
    std::printf("  stored: %zu valid, %zu rejected, %zu offsets clamped\n", valid, result.rejected,
                result.clamped);
    std::printf("  model sha256:   %s\n", DigestToHex(fingerprint.model).c_str());
    std::printf("  dataset sha256: %s\n", DigestToHex(fingerprint.dataset).c_str());
    std::printf("  populate: %.3f ms total, %.3f us per pose (report only)\n", result.timing.totalMs,
                result.timing.perPoseUs);
    if (!opt.heatmap.empty()) std::printf("  heat map: %s\n", opt.heatmap.c_str());
    return kExitOk;
#endif
}
