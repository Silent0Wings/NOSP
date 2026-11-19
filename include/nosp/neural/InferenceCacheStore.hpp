#pragma once

/**
 * @file InferenceCacheStore.hpp
 * @brief Binary store for a populated pose-keyed inference cache
 *        (backlog cache-heatmap-store), plus the per-cell heat-map renders.
 *
 * The store is the offline artifact of PopulatePoseGrid: one entry per OrbitRig
 * grid pose, in grid order (index = shell * directions + direction, the same
 * order BuildPoseGrid produces). Loading it replays the entries through
 * PopulatedInferenceCache::Populate, so a loaded cache and an in-process populate
 * hold the same answers.
 *
 * File layout. Integers are little-endian; floats are stored as their IEEE-754
 * bit patterns, little-endian. No padding.
 *
 *   offset        size   field
 *   0             8      magic "NOSPCACH"
 *   8             4      formatVersion (kInferenceCacheFormatVersion = 1)
 *   12            4      directions (orbit.count, >= 1)
 *   16            4      shellCount S (= radiusScales.size(), >= 1)
 *   20            4*S    radiusScales[S] (f32)
 *   .             24     orbitBounds: min.xyz, max.xyz (6 x f32)
 *   .             16     encoderBounds: center.xyz, radius (4 x f32)
 *   .             32     datasetSha256 (raw digest bytes)
 *   .             32     modelSha256 (raw digest bytes)
 *   .             4      entryCount N (= directions * shellCount)
 *   .             43*N   entries, grid order:
 *                          position.xyz (3 f32), target.xyz (3 f32),
 *                          valid (u8), axis (u8), axisLogitCount (u8; 0 or 3),
 *                          offset (f32), axisLogits[3] (3 f32, zeros when absent)
 *   end - 4       4      CRC-32 (nosp::math::Crc32) over every byte before it
 *
 * Load order (Parse): magic, version, CRC, then the caller's expected
 * fingerprint (dataset, then model), then structure. A wrong magic, version or
 * CRC, or a fingerprint that differs from the expected one, is REFUSED with a
 * static error string; nothing is returned in that case.
 *
 * Serialization is deterministic: the same store serializes to the same bytes
 * on every run and every platform.
 */

#include "nosp/Core.hpp"
#include "nosp/neural/BatchPrecompute.hpp" // BatchPopulateConfig, BatchPopulateResult
#include "nosp/neural/InferenceCache.hpp" // PopulatedInferenceCache
#include "nosp/neural/PoseTensorEncoder.hpp" // BoundingSphere

#include <array>
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::neural {

inline constexpr std::uint32_t kInferenceCacheFormatVersion = 1;
inline constexpr std::size_t kInferenceCacheDigestBytes = 32;
inline constexpr std::size_t kInferenceCacheEntryBytes = 43;

/// Raw SHA-256 digest (32 bytes).
using Sha256Digest = std::array<std::uint8_t, kInferenceCacheDigestBytes>;

/// The identity of what a store was built from. A store is valid only for the
/// dataset and the model it names; anything else is stale.
struct InferenceCacheFingerprint {
    Sha256Digest dataset{}; ///< SHA-256 of the dataset (all zero = "no dataset named")
    Sha256Digest model{};   ///< SHA-256 of the model file's bytes
};

/// The grid the store was populated over.
struct InferenceCacheGridParams {
    std::uint32_t directions = 0;     ///< OrbitParams::count
    std::vector<float> radiusScales;  ///< OrbitParams::radiusScales (Shells mode)
    BoundingBox orbitBounds{};        ///< OrbitRig bounds (the scene box)
    BoundingSphere encoderBounds{};   ///< PoseTensorEncoder bounds (the controller's Config::bounds)
};

/// One grid pose and its populated answer. position and target are the cache
/// key (PopulatedInferenceCache quantises only those two).
struct InferenceCacheEntry {
    Vector3 position{};
    Vector3 target{};
    bool valid = false;               ///< false = the pose was rejected at populate time
    int axis = 0;                     ///< 0..2 when valid; 0 otherwise
    float offset = 0.0f;              ///< Clamped offset when valid; 0 otherwise
    std::array<float, 3> axisLogits{}; ///< Decoder payload; valid entries carry 3 when axisLogitCount == 3
    std::uint8_t axisLogitCount = 0;   ///< 0 or 3
};

struct InferenceCacheStore {
    InferenceCacheGridParams grid{};
    InferenceCacheFingerprint fingerprint{};
    std::vector<InferenceCacheEntry> entries; ///< directions * shellCount entries, grid order
};

// ---------------------------------------------------------------------------
// Binary format
// ---------------------------------------------------------------------------

/// Deterministic binary serialization (layout above).
[[nodiscard]] std::vector<std::uint8_t> SerializeInferenceCacheStore(const InferenceCacheStore& store);

/// Parses and validates \p bytes. Refuses (returns false, sets \p error, leaves
/// \p out untouched) on: wrong magic, wrong version, CRC mismatch, a
/// fingerprint that differs from \p expected (stale store), or malformed
/// structure.
[[nodiscard]] bool ParseInferenceCacheStore(std::span<const std::uint8_t> bytes,
                                            const InferenceCacheFingerprint& expected,
                                            InferenceCacheStore& out,
                                            std::string& error);

/// Writes SerializeInferenceCacheStore(store) to \p path (creates the parent directory).
[[nodiscard]] bool WriteInferenceCacheStore(const std::filesystem::path& path,
                                            const InferenceCacheStore& store,
                                            std::string& error);

/// Reads \p path and runs ParseInferenceCacheStore with \p expected.
[[nodiscard]] bool ReadInferenceCacheStore(const std::filesystem::path& path,
                                           const InferenceCacheFingerprint& expected,
                                           InferenceCacheStore& out,
                                           std::string& error);

// ---------------------------------------------------------------------------
// Bridge to the in-memory cache
// ---------------------------------------------------------------------------

/// Builds a store from a successful PopulatePoseGrid result. Refuses a result
/// that is not ok, or whose pose and prediction counts do not match the grid.
[[nodiscard]] bool MakeInferenceCacheStore(const BatchPopulateConfig& config,
                                           const BatchPopulateResult& result,
                                           const InferenceCacheFingerprint& fingerprint,
                                           InferenceCacheStore& out,
                                           std::string& error);

/// Populates \p cache from \p store through PopulatedInferenceCache::Populate
/// (the same code path as an in-process populate). The caller constructs the
/// cache with the store's encoder bounds: `PopulatedInferenceCache cache(
/// QuantizationConfig{}, store.grid.encoderBounds)`. Refuses (returns false)
/// when the cache refuses, or when any valid entry collides in the cache.
[[nodiscard]] bool PopulateCacheFromStore(const InferenceCacheStore& store,
                                          PopulatedInferenceCache& cache,
                                          std::string& error);

/// The non-zero uint64 that PopulatedInferenceCache::Populate takes as its
/// model fingerprint: the first 8 bytes of the model digest (little-endian),
/// or 1 if those are all zero.
[[nodiscard]] std::uint64_t ModelFingerprintKey(const InferenceCacheFingerprint& fingerprint) noexcept;

/// Parses 64 hex characters (either case) into a digest.
[[nodiscard]] bool DigestFromHex(std::string_view hex, Sha256Digest& out);

/// 64 lowercase hex characters.
[[nodiscard]] std::string DigestToHex(const Sha256Digest& digest);

/// SHA-256 of a file's bytes (nosp::spatial::ComputeFileSha256Hex).
[[nodiscard]] bool ComputeModelDigest(const std::filesystem::path& modelPath,
                                      Sha256Digest& out,
                                      std::string& error);

// ---------------------------------------------------------------------------
// Heat map (per cell: best axis and softmax margin)
// ---------------------------------------------------------------------------

/// Heat-map value of one cell.
struct CellHeat {
    bool valid = false;
    int axis = -1;       ///< Best axis, -1 when the cell is invalid
    float margin = -1.0f; ///< Softmax top1 - top2 over the axis logits, in [0, 1]; -1 when not computable
};

[[nodiscard]] CellHeat CellHeatOf(const InferenceCacheEntry& entry) noexcept;

/// CSV: header `shell,direction,index,valid,axis,offset,margin`, one row per
/// grid cell in grid order. Invalid cells have an empty offset field.
[[nodiscard]] std::string RenderHeatmapCsv(const InferenceCacheStore& store);

/// Binary PPM (P6). Columns = directions, rows = shells, each cell drawn as a
/// cellPixels x cellPixels square. Colour = best axis (X red, Y green, Z blue),
/// blended toward grey by the margin; invalid cells are black. cellPixels in [1, 64].
[[nodiscard]] bool RenderHeatmapPpm(const InferenceCacheStore& store,
                                    int cellPixels,
                                    std::vector<std::uint8_t>& outPpm,
                                    std::string& error);

[[nodiscard]] bool WriteHeatmapCsv(const InferenceCacheStore& store,
                                   const std::filesystem::path& path,
                                   std::string& error);

[[nodiscard]] bool WriteHeatmapPpm(const InferenceCacheStore& store,
                                   const std::filesystem::path& path,
                                   int cellPixels,
                                   std::string& error);

} // namespace nosp::neural
