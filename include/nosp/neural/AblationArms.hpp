#pragma once

// Geometry ablation arms of `ablation-study-matrix` (plan_ablation_study_matrix.md), model-free:
//   ray-grid-sensitivity   relabel the SAME poses at several ray-grid resolutions M (16/32/64) with
//                          OptimalSliceEvaluator (called, not modified) and report label agreement and
//                          cost regret against the finest grid;
//   orientation-ablation   axis-aligned vs PCA-median vs view-depth (oriented) root splits over the same
//                          poses, all traced by PlaneRetentionProbe on the same ray grid;
//   stabilizer-ablation    the oracle axis winner replayed along a camera path through SplitStabilizer
//                          (on) and straight to a rebuild on every change (off): cost and rebuild counts.
// Every function is deterministic for a fixed mesh, pose list and options (no timing columns).
//
// HONEST SCOPE (read before quoting numbers):
//  * "neural-oriented" here is the LABELER CEILING of the oriented family (the oracle view-depth winner), not
//    a trained model's prediction; a trained model can only be worse. The arm is named `depth_oracle`.
//  * The stabilizer arm feeds the stabilizer the oracle axis winner at confidence 1.0 (what
//    DynamicPartitionController passes), so it measures the filter on a noisy-but-ideal predictor. A real
//    model adds its own error; `nosp_runtime_replay --model ... [--no-stabilizer]` is that measurement.
//  * Confidence intervals are percentile bootstraps over poses / frames. Frames of one path are
//    autocorrelated, so a frame-level CI is optimistic; the poses of the other two arms are the unit of
//    resampling.

#include "nosp/Core.hpp"
#include "nosp/neural/RuntimeReplay.hpp"
#include "nosp/neural/SplitStabilizer.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/PlaneRetentionProbe.hpp"

#include <cstdint>
#include <limits>
#include <span>
#include <string>
#include <vector>

namespace nosp::neural {

/// Mean with a percentile-bootstrap 95% interval. NaN fields when n == 0.
struct MeanCi {
    double mean = std::numeric_limits<double>::quiet_NaN();
    double lo = std::numeric_limits<double>::quiet_NaN();
    double hi = std::numeric_limits<double>::quiet_NaN();
    std::size_t n = 0;
};

/// Deterministic (splitmix64 stream seeded by `seed`). Non-finite samples are dropped.
[[nodiscard]] MeanCi BootstrapMeanCi(std::span<const double> v, std::uint32_t resamples = 2000,
                                     std::uint64_t seed = 1337);

/// Camera poses of `paths` (ReplayCamera, `frames` frames each), keeping every `stride`-th frame.
[[nodiscard]] std::vector<Camera3D> AblationPoses(const BoundingBox& bounds, std::span<const ReplayPath> paths,
                                                  std::uint32_t frames, std::uint32_t stride, std::uint64_t seed = 1337);

// ---------------------------------------------------------------------------------------------
// ray-grid-sensitivity
// ---------------------------------------------------------------------------------------------
struct RayGridOptions {
    std::vector<std::uint32_t> grids{ 16, 32, 64 }; ///< ascending; the LAST one is the reference
    std::uint32_t stepCount = 50;                   ///< offsets per axis = stepCount + 1 (153 candidates)
    std::uint32_t resamples = 2000;
};

/// Axis-family argmin of one pose at one grid.
struct RayGridLabel {
    bool valid = false;          ///< the evaluator produced a finite best candidate
    int axis = -1;
    float offset = 0.0f;
    std::uint32_t candidate = 0; ///< axis * (stepCount + 1) + round(offset * stepCount)
    bool nearTie = false;        ///< second best within 1% of the best (evaluator's own flag)
    float cost = 0.0f;           ///< best cost at THIS grid
};

struct RayGridPoseRow {
    std::uint32_t pose = 0;
    std::vector<RayGridLabel> labels;  ///< one per grid, in options.grids order
    std::vector<double> regret;        ///< per grid: (refCost[cand_g] - refCost[cand_ref]) / refCost[cand_ref]; NaN when unavailable
};

/// One grid compared with the reference (the last grid).
struct RayGridGridStat {
    std::uint32_t grid = 0;
    std::size_t poses = 0;         ///< poses where both labels exist
    std::size_t exactAgree = 0;    ///< same candidate (axis and offset)
    std::size_t axisAgree = 0;     ///< same axis
    std::size_t nearTiePoses = 0;  ///< reference label is a near tie (disagreement there is expected)
    std::size_t exactAgreeNonTie = 0, nonTiePoses = 0;
    double meanAbsOffsetDelta = 0.0;
    MeanCi regret;                 ///< relative cost regret under the reference grid's cost vector
    double regretP95 = 0.0, regretMax = 0.0;
    std::size_t refRejected = 0;   ///< picks the reference grid scores as +inf (degenerate): excluded from regret
};

struct RayGridRun {
    RayGridOptions options;
    std::vector<RayGridPoseRow> rows;
    std::vector<RayGridGridStat> stats;                    ///< one per grid (the reference row is trivially 100%)
    std::vector<std::vector<double>> pairExactAgreement;   ///< [i][j] fraction of poses with the same candidate
};

[[nodiscard]] RayGridRun RunRayGridSensitivity(std::span<const nosp::spatial::Triangle> tris,
                                               std::span<const Camera3D> poses, const RayGridOptions& options);
/// pose,grid,valid,axis,offset,candidate,near_tie,cost,regret_vs_ref
[[nodiscard]] std::string RayGridCsv(const RayGridRun& run);
[[nodiscard]] std::string RayGridMarkdown(const RayGridRun& run, const std::string& meshLabel);

// ---------------------------------------------------------------------------------------------
// orientation-ablation
// ---------------------------------------------------------------------------------------------
/// PCA-median root plane: normal = principal axis of the triangle-centroid covariance (cyclic Jacobi),
/// d = median of dot(normal, centroid). Pose independent. Returns false for fewer than 2 triangles.
[[nodiscard]] bool PcaMedianPlane(std::span<const nosp::spatial::Triangle> tris, nosp::spatial::SplitPlane& out);

struct OrientationRow {
    std::uint32_t pose = 0;
    double cSah = 0.0;
    double cAxis = std::numeric_limits<double>::quiet_NaN();   ///< oracle best axis-aligned split (NaN: none valid)
    double cPca = std::numeric_limits<double>::quiet_NaN();    ///< PCA-median plane held tree (NaN: rejected as degenerate)
    double cDepth = std::numeric_limits<double>::quiet_NaN();  ///< oracle best view-depth (oriented) split
};

struct OrientationArmStat {
    std::string name;
    std::size_t poses = 0;          ///< poses with a finite cost for this arm
    MeanCi costRatio;               ///< cost / C_SAH
    MeanCi deltaVsAxis;             ///< paired mean of (cost - cAxis) / C_SAH (negative = better than axis-aligned)
    std::size_t wins = 0;           ///< poses where this arm is strictly cheapest among the finite arms
};

struct OrientationRun {
    bool pcaBuilt = false;
    Vector3 pcaNormal{ 0.0f, 0.0f, 0.0f };
    float pcaD = 0.0f;
    std::vector<OrientationRow> rows;
    std::vector<OrientationArmStat> arms;  ///< sah, axis, pca, depth_oracle
};

/// `tris` must be the span the probe was built over.
[[nodiscard]] OrientationRun RunOrientationAblation(const nosp::spatial::PlaneRetentionProbe& probe,
                                                    std::span<const nosp::spatial::Triangle> tris,
                                                    std::span<const Camera3D> poses, std::uint32_t resamples = 2000);
/// pose,c_sah,c_axis,c_pca,c_depth_oracle
[[nodiscard]] std::string OrientationCsv(const OrientationRun& run);
[[nodiscard]] std::string OrientationMarkdown(const OrientationRun& run, const std::string& meshLabel,
                                              std::uint32_t rayGrid, std::size_t posesCount);

// ---------------------------------------------------------------------------------------------
// stabilizer-ablation
// ---------------------------------------------------------------------------------------------
struct StabilizerAblationOptions {
    SplitStabilizerConfig stabilizer{};
    std::uint32_t resamples = 2000;
};

struct StabilizerArmStat {
    std::uint32_t frames = 0, rebuilds = 0, suppressed = 0, axisSwitches = 0;
    double rebuildsPerSec = 0.0;
    MeanCi costRatio;        ///< held-tree cost / C_SAH on the frame's rays
    MeanCi regretVsOracle;   ///< held-tree cost / oracle axis-winner cost - 1
};

struct StabilizerAblationRun {
    std::string path;
    float hz = 60.0f;
    StabilizerArmStat on, off;
    MeanCi deltaOnMinusOff;  ///< paired mean of (cost_on - cost_off) / C_SAH per frame (positive = stabilizer costs quality)
    std::vector<ReplayRow> rowsOn, rowsOff;
};

[[nodiscard]] StabilizerAblationRun RunStabilizerAblation(const nosp::spatial::PlaneRetentionProbe& probe,
                                                          const BoundingBox& bounds, const ReplayConfig& cfg,
                                                          const StabilizerAblationOptions& options);
/// arm,frame,rebuild_ran,axis,offset,cost_tree,cost_sah (deterministic)
[[nodiscard]] std::string StabilizerAblationCsv(const StabilizerAblationRun& run);
[[nodiscard]] std::string StabilizerAblationMarkdown(std::span<const StabilizerAblationRun> runs,
                                                     const StabilizerAblationOptions& options,
                                                     const std::string& meshLabel, std::uint32_t rayGrid);

} // namespace nosp::neural
