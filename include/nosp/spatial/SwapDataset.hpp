#pragma once

// Swap-scheduler training / evaluation dataset `.nospsws` and the Model 5
// feature layout v1 (plan_path_segment_swap_scheduler.md Stage 2 Item 5).
// tools/training/nosp_train/model5_swap_scheduler.py reads the same bytes.
//
// Feature layout v1, F_in = 18 + K floats (K = 5 -> 23):
//   [0..2]   (camera position - mesh center) / meshRadius
//   [3..5]   unit view direction (target - position)
//   [6..8]   (position - position at the previous segment's start) / meshRadius
//            (zeros at segment 0)
//   [9]      arc position u of the segment start, [0, 1]
//   [10..15] sin(2 pi u), cos(2 pi u), sin(4 pi u), cos(4 pi u), sin(8 pi u), cos(8 pi u)
//   [16..16+K) active tree one-hot
//   [16+K]   min(segments since the last swap, H) / H
//   [17+K]   in-flight flag (always 0 in dataset rows: rows are slot-free states)
//
// Rows: one per (segment s, active tree k), the regret row of RegretTable for
// (s, k). Label = argmin over the (H + 1) x K entries, strict <, scanning the
// "no swap" block d = H FIRST, then d = 0..H-1 (each k_to ascending): exact ties
// prefer doing nothing, like the oracle; then the lower d, then the lower k_to.
// valid = 1 when the row has a finite minimum. sinceSwap follows the oracle
// schedule when k equals the oracle's active tree at s, else H (feature 1.0).
//
// .nospsws layout (little-endian):
//   0    char[8] magic "NOSPSWS\0"
//   8    u32 version = 1
//   12   u32 featureLayout = 1
//   16   u32 K, u32 N, u32 H, u32 F_in, u32 runCount, u32 reserved = 0
//   40   f64 lambda, f64 frameMs, f64 loadMs[K]
//   ...  u8[144] SwapProvenance
//   per run:
//     u32 regime (SwapRegime), u32 seed, u32 frames F, u32 reserved = 0
//     f64 oracleJ, f64 bestSingleJ, f64 wholePathJ, f64 greedyJ, f64 lookupJ
//     u32 bestSingleTree, u32 oracleStallFrames, u32 greedyStallFrames, u32 lookupStallFrames
//     u32 framesPerSegment[N]
//     f64 segmentCost[(K+1) * N]   (row K = whole-path tree)
//     f64 frameCost[(K+1) * F]     (per-frame, row K = whole-path tree)
//     N * K rows of: f32 features[F_in], u8 labelDelta, u8 labelTo, u8 active, u8 valid,
//                    f32 regret[(H+1) * K]   (+infinity for infeasible)
//   end  u32 CRC32 (FlatBvhCrc32) over every byte above

#include "nosp/spatial/SwapProvenance.hpp"

#include "nosp/Core.hpp"

#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

inline constexpr std::uint32_t kSwapFeatureLayout = 1;

[[nodiscard]] constexpr std::uint32_t SwapFeatureCount(std::uint32_t k) noexcept { return 18u + k; }

enum class SwapRegime : std::uint32_t {
    R1NominalTrain = 0,  ///< The nominal frames (training)
    R1HalfFrameTest = 1, ///< Half-frame poses (held out)
    R2Train = 2,         ///< Perturbed runs, training seeds
    R2Val = 3,           ///< Perturbed runs, validation seeds
    R2Test = 4,          ///< Perturbed runs, held-out seeds
};

struct SwapFeatureInput {
    Vector3 position{}, target{}, previousSegmentPosition{};
    bool hasPrevious = false;
    Vector3 meshCenter{};
    float meshRadius = 1.0f;
    float arc01 = 0.0f;
    std::uint32_t activeTree = 0;
    std::uint32_t k = 5;
    std::uint32_t segmentsSinceSwap = 0;
    std::uint32_t horizon = 8;
    bool inFlight = false;
};

/// Writes SwapFeatureCount(in.k) floats; out must be at least that long.
/// noexcept and allocation-free (runtime uses it on the worker thread).
void EncodeSwapFeaturesV1(const SwapFeatureInput& in, std::span<float> out) noexcept;

struct SwapRow {
    std::vector<float> features;  ///< F_in
    std::uint8_t labelDelta = 0;  ///< 0..H (H = no swap within the horizon)
    std::uint8_t labelTo = 0;
    std::uint8_t active = 0;
    std::uint8_t valid = 0;
    std::vector<float> regret;    ///< (H + 1) * K
};

struct SwapRun {
    SwapRegime regime = SwapRegime::R1NominalTrain;
    std::uint32_t seed = 0;
    std::uint32_t frames = 0;
    double oracleJ = 0, bestSingleJ = 0, wholePathJ = 0, greedyJ = 0, lookupJ = 0;
    std::uint32_t bestSingleTree = 0, oracleStallFrames = 0, greedyStallFrames = 0, lookupStallFrames = 0;
    std::vector<std::uint32_t> framesPerSegment;  ///< N
    std::vector<double> segmentCost;              ///< (K + 1) * N
    std::vector<double> frameCost;                ///< (K + 1) * F
    std::vector<SwapRow> rows;                    ///< N * K, row index s * K + k
};

struct SwapDataset {
    std::uint32_t k = 5, n = 0, horizon = 8;
    double lambda = 0.0, frameMs = 1000.0 / 60.0;
    std::vector<double> loadMs;  ///< K
    SwapProvenance prov{};
    std::vector<SwapRun> runs;

    [[nodiscard]] bool Save(const std::filesystem::path& file, std::string& err) const;
    /// Validates magic, version, layout, every size and the CRC.
    [[nodiscard]] static bool Load(const std::filesystem::path& file, SwapDataset& out, std::string& err);
};

/// Label of one regret row (argmin; d = H block first, then d-major, k_to ascending). Returns
/// false when every entry is non-finite.
[[nodiscard]] bool LabelFromRegret(std::span<const float> regret, std::uint32_t k, std::uint32_t horizon,
                                   std::uint8_t& delta, std::uint8_t& to) noexcept;

} // namespace nosp::spatial
