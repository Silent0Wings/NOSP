#pragma once

// Anisotropic validity-radius map ("Onion" operational layer, backlog entry
// onion-operational-inference-layer; sub-tasks anisotropic-radius-map and
// workload-fingerprint).
//
// Per anchor: 16 direction bins (4x4 octahedral texels over S^2), one log-quantized
// uint8 radius per bin (28 bytes/anchor with the position). All coordinates are
// OBJECT-space positions already divided by the model bounding radius R0, so
// instanced objects share one map.
//
// Contract summary
//  - Radii are conservative by construction: quantization rounds DOWN, the conformal
//    step takes a lower quantile, and interpolation subtracts L * distance.
//  - Radius code 0 means "radius 0 = always infer".
//  - A map whose workload fingerprint mismatched the caller's expectation loads in
//    "fallback" mode (fallbackActive() == true): RadiusAt() returns 0 everywhere, so
//    every gate built on it infers every time (documented graceful fallback).
//  - A map whose MESH hash mismatches is refused outright (LoadStatus::StaleMesh).
//  - RadiusAt() is noexcept and allocation free.
//
// On-disk layout (.nospanr, little-endian, CRC-32 over everything before the trailer):
//   u32 magic 'NSAR' | u32 version | u64 meshHash | u64 rayHash | f32 lipschitz |
//   f32 alpha | f32 rMin | f32 rMax | f32 coverage | u32 anchorCount |
//   anchorCount x { f32 pos[3]; u8 q[16] } | u32 crc32

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>
#include <string>
#include <vector>

namespace nosp::neural {

inline constexpr int kAnisoDirBins = 16;
inline constexpr std::uint32_t kAnisoMagic = 0x5241534Eu; // bytes 'N','S','A','R'
inline constexpr std::uint32_t kAnisoVersion = 1u;
inline constexpr int kAnisoMaxK = 8; ///< Upper bound for the k-nearest-anchor window.

using Vec3f = std::array<float, 3>;

// ---------------------------------------------------------------- octahedral

/// Continuous octahedral encode of a (not necessarily unit) direction to [0,1]^2.
[[nodiscard]] std::array<float, 2> OctEncode(const Vec3f& dir) noexcept;
/// Inverse of OctEncode; returns a unit vector.
[[nodiscard]] Vec3f OctDecode(float u, float v) noexcept;
/// 4x4 texel index in [0,16): ix + 4*iy.
[[nodiscard]] int OctBin(const Vec3f& dir) noexcept;
/// Unit direction at the centre of a bin's texel.
[[nodiscard]] Vec3f OctBinCenter(int bin) noexcept;

// ------------------------------------------------------------ log quantizer

struct LogQuantizer {
    float rMin = 1.0e-3f; ///< Radius of code 1 (object-space, units of R0).
    float rMax = 1.0f;    ///< Radius of code 255.
    /// Code 0 -> radius 0. Otherwise rMin * (rMax/rMin)^((q-1)/254).
    [[nodiscard]] float Decode(std::uint8_t q) const noexcept;
    /// Rounds DOWN (decoded value never exceeds r). r < rMin (or NaN) -> 0.
    [[nodiscard]] std::uint8_t Encode(float r) const noexcept;
    /// Worst-case relative step between adjacent codes: (rMax/rMin)^(1/254) - 1.
    [[nodiscard]] float RelativeStep() const noexcept;
};

// ------------------------------------------------------------------ conformal

struct ConformalResult {
    float bound = 0.0f;   ///< Lower bound; new radii are >= bound with prob >= 1-alpha.
    bool ok = false;      ///< False when n is too small (rank k > n): bound is 0.
    std::size_t n = 0;
    std::size_t k = 0;    ///< ceil((n+1)(1-alpha)).
    double level = 0.0;   ///< k / n, the finite-sample-corrected quantile level.
};

/// Split-conformal lower bound over calibration radii. Nonconformity score
/// s_i = -r_i; the (1-alpha) quantile uses level ceil((n+1)(1-alpha))/n, i.e. the
/// k-th smallest score = the (n-k+1)-th smallest radius. Needs n >= 19 for alpha 0.05.
[[nodiscard]] ConformalResult ConformalLowerBound(std::span<const float> radii, double alpha);
/// Fraction of `radii` that are >= bound (empirical coverage).
[[nodiscard]] double EmpiricalCoverage(std::span<const float> radii, float bound) noexcept;

/// One measured sample: at `anchor`, moving along `dir`, the largest radius that
/// kept rho >= threshold was `radius` (object-space units of R0).
struct RadiusSample {
    std::uint32_t anchor = 0;
    Vec3f dir{0.0f, 0.0f, 1.0f};
    float radius = 0.0f;
};

struct CalibrationReport {
    std::size_t cells = 0;             ///< anchors * 16
    std::size_t cellsCalibrated = 0;   ///< cells with enough samples
    std::size_t cellsUncalibrated = 0; ///< radius forced to 0 (always infer)
    double holdoutCoverage = 1.0;      ///< Over the optional holdout set; 1 if none.
    std::size_t holdoutSamples = 0;
};

// ------------------------------------------------------------------ workload

struct WorkloadFingerprint {
    std::uint64_t meshHash = 0; ///< 64-bit hash of the mesh (e.g. HashBytes of vertex+index data).
    std::uint64_t rayHash = 0;  ///< 64-bit hash of the ray distribution (primary/secondary settings).
};

/// FNV-1a 64 over raw bytes, seedable so several buffers can be chained.
[[nodiscard]] std::uint64_t HashBytes(const void* data, std::size_t size,
                                      std::uint64_t seed = 0xcbf29ce484222325ull) noexcept;

enum class LoadStatus {
    Ok,           ///< Loaded and usable (possibly in fallback mode, see fallbackActive()).
    FileError,
    Truncated,
    BadMagic,
    BadVersion,
    CrcMismatch,
    StaleMesh,    ///< Mesh hash differs from the expected one: refused.
};
[[nodiscard]] const char* ToString(LoadStatus s) noexcept;

// ------------------------------------------------------------------------ map

struct AnisoAnchor {
    Vec3f pos{0, 0, 0};
    std::array<std::uint8_t, kAnisoDirBins> q{};
};

class AnisotropicRadiusMap {
public:
    AnisotropicRadiusMap() = default;

    // ---- configuration --------------------------------------------------------
    LogQuantizer quantizer;          ///< Persisted (rMin, rMax).
    float lipschitz = 0.5f;          ///< L. Persisted. Uncalibrated default; Calibrate() sets it from EstimateLipschitz().
    float alpha = 0.05f;             ///< Calibration miscoverage. Persisted.
    float calibratedCoverage = 0.0f; ///< Holdout coverage recorded at calibration. Persisted.
    int kNearest = kAnisoMaxK;       ///< 0 = min over ALL anchors; otherwise window (<= kAnisoMaxK). Not persisted.
    WorkloadFingerprint fingerprint; ///< Persisted.

    // ---- building -------------------------------------------------------------
    void SetAnchors(std::vector<AnisoAnchor> anchors);
    [[nodiscard]] const std::vector<AnisoAnchor>& anchors() const noexcept { return anchors_; }
    /// Additive mutator for online self-healing (OnlineVerifier): in-place edit of
    /// existing anchor codes only; callers must not resize.
    [[nodiscard]] std::vector<AnisoAnchor>& mutableAnchors() noexcept { return anchors_; }

    /// Builds the map from calibration samples (one conformal bound per
    /// (anchor, direction bin) cell; cells with too few samples get radius 0).
    /// `holdout` (optional) is scored against the calibrated cell bounds.
    /// The Lipschitz constant is set from EstimateLipschitz().
    [[nodiscard]] static AnisotropicRadiusMap Calibrate(std::span<const Vec3f> anchorPositions,
                                                        std::span<const RadiusSample> calibration,
                                                        double alpha, const LogQuantizer& quant,
                                                        const WorkloadFingerprint& fp,
                                                        std::span<const RadiusSample> holdout = {},
                                                        CalibrationReport* report = nullptr);

    /// L = percentile of |r_i - r_j| / ||a_i - a_j|| over each anchor's `k`
    /// nearest neighbours, per bin, using decoded radii. Offline (allocates).
    [[nodiscard]] float EstimateLipschitz(int k = 4, double percentile = 0.95) const;

    // ---- queries (noexcept, allocation free) ------------------------------------
    /// Radius stored at anchor `i` for direction `dir` (decoded).
    [[nodiscard]] float AnchorRadius(std::size_t i, const Vec3f& dir) const noexcept;
    /// Conservative Lipschitz lower envelope
    ///   r*(x) = max(0, min_{i in window} ( r_i[bin(x - a_i)] - L * ||x - a_i|| )).
    /// At x == a_i the minimum over that anchor's bins is used. Returns 0 when the map
    /// is empty or in fallback mode.
    [[nodiscard]] float RadiusAt(const Vec3f& x) const noexcept;

    /// True when the workload fingerprint did not match at load time: RadiusAt() == 0.
    [[nodiscard]] bool fallbackActive() const noexcept { return fallback_; }
    void SetFallback(bool on) noexcept { fallback_ = on; }

    // ---- persistence ------------------------------------------------------------
    [[nodiscard]] std::vector<std::uint8_t> Serialize() const;
    [[nodiscard]] bool Save(const std::string& path) const;

    struct LoadResult {
        LoadStatus status = LoadStatus::FileError;
        bool workloadMatched = true; ///< False => map is in fallback mode.
    };
    /// `expectedMeshHash` mismatch -> StaleMesh (`out` untouched). `expectedRayHash`
    /// mismatch -> Ok with workloadMatched=false and fallbackActive()==true.
    /// std::nullopt skips the corresponding check.
    [[nodiscard]] static LoadResult Deserialize(std::span<const std::uint8_t> bytes,
                                                std::optional<std::uint64_t> expectedMeshHash,
                                                std::optional<std::uint64_t> expectedRayHash,
                                                AnisotropicRadiusMap& out);
    [[nodiscard]] static LoadResult Load(const std::string& path,
                                         std::optional<std::uint64_t> expectedMeshHash,
                                         std::optional<std::uint64_t> expectedRayHash,
                                         AnisotropicRadiusMap& out);

private:
    std::vector<AnisoAnchor> anchors_;
    bool fallback_ = false;
};

} // namespace nosp::neural
