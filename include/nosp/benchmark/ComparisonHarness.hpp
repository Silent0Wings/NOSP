#pragma once

// ComparisonHarness — headless side-by-side benchmark runner across every
// SpatialIndex backend (todo `comparison-harness` in
// .ignore/todo/todo_benchmarking.md, plan
// .ignore/implementation/plan_comparison_harness.md stages 1-2, architecture
// .ignore/architectural_solution.md §3.4).
//
// What it does, in one sentence: build every registered backend once over the
// same object span, replay a fixed list of camera views through each backend
// with byte-identical Frustum inputs, assert every backend's visible SET equals
// the BruteForceIndex oracle's for every view, and aggregate build and query
// timings plus memory usage. No window, no GPU: Raylib DATA TYPES only.
//
// Fairness contract (plan §2 + AGENTS.md "Fairness & Oracle Validation"):
//   * one Frustum per view is built once (nosp::render::MakeFrustumFromCamera)
//     and fed unchanged to the oracle and EVERY backend;
//   * every backend receives the same object span, built once, before timing;
//   * PrepareBackendForView (SetView for view-dependent backends) runs OUTSIDE
//     the timed Query window;
//   * the output vector is reserved to the object count up front, and the
//     timing-sample vector to views * repetitions, so the per-frame path
//     performs no allocation (AGENTS.md "Zero-Allocation in Query & Render Loops");
//   * the backend order is shuffled per repetition (ShuffledBackendOrder), and
//     a configurable number of warm-up frames runs before each backend's timed
//     frames in every repetition (see HarnessConfig).
//
// Update phase (HarnessConfig::updateCount > 0, see RunComparison): each
// repetition runs in two phases. Phase 1 is the query pass above, against the
// scene as it stands. Phase 2 moves updateCount instances by a seeded offset,
// applies the identical moves to the oracle and to every backend (timed
// Update() calls), and re-checks every backend's visible sets against the
// updated oracle. Moves accumulate across repetitions.
//
// Oracle convention: the parity reference is a BruteForceIndex that the runner
// builds itself, so the oracle never depends on which factories were passed in.
// A factory whose backend is a BruteForceIndex is reported with isOracle = true
// and is still parity-checked (a cheap sanity check of the oracle itself).
//
// Default backends (RegisterDefaultBackends, in report order): BruteForce,
// UniformGrid, Octree, BVH, PCAOriented, NOSPNeural (view-dependent), and the
// three Indexicon adapters IndexiconKDTree, IndexiconQuadtree, IndexiconRTreeMBR.
// Any other backend can be supplied as a BackendFactory; the registry is a
// plain vector, so callers choose the set.
//
// Determinism: scene generation, the shuffle and the update moves use
// fixed-seed std::mt19937 with hand-written draws over raw engine output (the
// shuffle is a Fisher-Yates; update offsets are a unit fraction of one 32-bit
// draw), so their results are identical across standard libraries. Parity
// results, visible counts, repetition orders and the final scene checksum are a
// pure function of the inputs; timing is wall-clock and varies run to run.

#include "nosp/spatial/NOSPNeuralIndex.hpp" // IViewDependent
#include "nosp/spatial/SpatialIndex.hpp"

#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {
struct InstanceLabelSet; // InstanceCullingLabeler.hpp (MakeNOSPOracleFactory takes it by shared_ptr)
} // namespace nosp::spatial
namespace nosp::neural {
struct GradientReplaySetup; // GradientReplay.hpp (MakeGradientSwitchFactory takes it by shared_ptr)
} // namespace nosp::neural

namespace nosp::benchmark {

/// Configuration. Fields are plain values so a run is fully determined by this
/// struct plus the backend factories and the instance/view spans. The spans are
/// authoritative for the object and view counts; sceneSeed and the orbit fields
/// are for callers that generate those spans and are not read by RunComparison.
struct HarnessConfig {
    // Scene and orbit parameters (not read by RunComparison).
    unsigned    sceneSeed   = 0xA5A5u;   ///< Deterministic scene RNG seed
    float       fovyDeg        = 45.0f;  ///< Vertical field of view, degrees
    float       elevMinDeg     = -90.0f; ///< Lower orbit elevation clamp
    float       elevMaxDeg     = 90.0f;  ///< Upper orbit elevation clamp
    float       orbitRadius    = 0.0f;   ///< Orbit radius; 0 = auto-fit from bounds
    float       aspect         = 16.0f / 9.0f; ///< Frustum width/height (used by RunComparison)
    float       nearDist       = 0.01f;  ///< Frustum near plane distance (RunComparison)
    float       farDist        = 100.0f; ///< Frustum far plane distance (RunComparison)

    // Update phase (RunComparison). Per repetition, updateCount instances are
    // moved by a seeded offset; the same moves reach every backend and the
    // oracle. 0 disables the phase, so an update-free run is the default.
    std::size_t updateCount   = 0;       ///< Instances moved per repetition (0 = no update phase)
    unsigned    updateSeed    = 0xC3C3u; ///< Repetition r draws its moves from mt19937(updateSeed + r)

    // Fair-run protocol (RunComparison).
    std::size_t warmupFrames  = 8;       ///< Untimed Query() calls per backend per repetition
    std::size_t repetitions   = 3;       ///< Full passes over the views (0 is treated as 1)
    unsigned    shuffleSeed   = 0x5EEDu; ///< Repetition r shuffles backend order with mt19937(shuffleSeed + r)
    bool        pinThread     = false;   ///< Pin the calling thread to pinCpu (Windows only)
    std::size_t pinCpu        = 0;       ///< Logical CPU index used when pinThread is set

    // Parity reporting.
    std::size_t maxParityFailures = 16;  ///< Max ParityFailure records stored (all are counted)
};

/// Per-backend result of one harness run. Timing values are wall-clock
/// microseconds. queryTimesUs holds one sample per (repetition, view) pair,
/// warm-up excluded; update-phase work is never in queryTimesUs.
struct BackendBenchmark {
    std::string name;                    ///< Backend Name() (update-semantics tag included)
    bool        isOracle = false;        ///< true when the backend is a BruteForceIndex

    double      buildTimeUs  = 0.0;      ///< One Build(instances) wall time
    double      updateTimeUs = 0.0;      ///< Wall time of the Update() calls, summed over repetitions (0 with no update phase)
    std::size_t updateCalls  = 0;        ///< Update() calls that returned normally, over all repetitions
    bool        updateSupported = true;  ///< false when an Update() call threw; the backend then gets no further updates

    std::vector<double> queryTimesUs;    ///< One sample per (repetition, view), warm-up excluded

    double      meanQueryUs   = 0.0;     ///< Arithmetic mean of queryTimesUs
    double      medianQueryUs = 0.0;     ///< Median of queryTimesUs
    double      p95QueryUs    = 0.0;     ///< 95th percentile (linear interpolation)
    double      stdDevQueryUs = 0.0;     ///< Population standard deviation

    std::size_t memoryUsageBytes = 0;    ///< MemoryUsage() after Build (initial scene)

    bool        parityPassed    = true;  ///< false when any frame mismatched the oracle
    std::size_t parityMismatches = 0;    ///< Frames whose set differed from the oracle: timed query frames plus post-update re-checks
    std::size_t postUpdateParityMismatches = 0; ///< Subset of parityMismatches found by the post-update re-check
    std::size_t totalVisible    = 0;     ///< Sum of visible counts over every timed frame
};

/// One frame whose visible set differed from the oracle's.
struct ParityFailure {
    std::string backend;                 ///< BackendBenchmark::name of the failing backend
    std::size_t repetition = 0;          ///< Repetition index in which the frame failed
    std::size_t viewIndex  = 0;          ///< Index into the views span
    Vector3     position{};              ///< Camera position of that view
    Vector3     target{};                ///< Camera target of that view
    std::vector<std::size_t> onlyInBackend; ///< Ascending ids the backend returned but the oracle did not
    std::vector<std::size_t> onlyInOracle;  ///< Ascending ids the oracle returned but the backend did not
    bool        afterUpdate = false;     ///< true: found by the post-update re-check; false: a timed query frame
};

/// Whether the calling thread was pinned for the run.
enum class AffinityStatus {
    NotRequested, ///< HarnessConfig::pinThread was false
    Pinned,       ///< SetThreadAffinityMask succeeded (Windows)
    Failed,       ///< Pinning was requested but the OS call failed or pinCpu is out of range
    Unsupported,  ///< Pinning was requested on a platform without the implementation
};

/// Aggregate result of one harness run. backends[i] corresponds to the i-th
/// factory passed to RunComparison, in that order (the shuffle affects only the
/// execution order, recorded in repetitionOrders).
struct HarnessReport {
    std::size_t objectCount    = 0;      ///< instances.size() used for the run
    std::size_t viewpointCount = 0;      ///< views.size() replayed
    std::size_t backendCount   = 0;      ///< Factories passed in
    std::size_t updateCount    = 0;      ///< Moves scheduled per backend: config.updateCount * repetitions (0: no update phase)

    std::size_t repetitions    = 0;      ///< Effective repetitions (>= 1)
    std::size_t warmupFrames   = 0;      ///< Copied from HarnessConfig
    unsigned    shuffleSeed    = 0;      ///< Copied from HarnessConfig

    AffinityStatus affinityStatus = AffinityStatus::NotRequested; ///< Thread pinning outcome

    bool        parityPassed   = true;   ///< false if ANY backend mismatched the oracle
    std::size_t parityFailureCount = 0;  ///< Every mismatching frame across all backends (query and post-update)
    std::vector<ParityFailure> parityFailures; ///< First maxParityFailures of them, in execution order

    std::vector<std::vector<std::size_t>> repetitionOrders; ///< Per repetition: backend indices in execution order
    std::vector<BackendBenchmark> backends;

    std::size_t nonEmptyViewpoints = 0;  ///< Views where the oracle saw >= 1 object (initial scene)
    std::size_t emptyViewpoints    = 0;  ///< Views where the oracle saw nothing (initial scene)

    std::uint64_t sceneChecksum = 0;     ///< FNV-1a over the final box bits (after all updates); equal runs moved equal boxes
};

/// Factory for one backend. `make` builds a fresh, unbuilt index every call.
struct BackendFactory {
    std::string name;                    ///< Registry key (the report uses the backend's Name())
    std::function<std::unique_ptr<nosp::spatial::SpatialIndex>()> make;
};

/// The default backend list, in report order (see the file comment). Each entry
/// uses the default constructor, which is what CompareBackendsModel uses.
[[nodiscard]] std::vector<BackendFactory> RegisterDefaultBackends();

/// "NOSPOracle": NOSPNeuralIndex driven by an OracleSplitPredictor over the
/// given labels (spatial/InstanceCullingLabeler.hpp). It is NOT in
/// RegisterDefaultBackends because it needs a labelled .nospinst: the caller reads
/// one with nosp::spatial::ReadInstanceLabels and passes the result here. Each
/// make() shares the labels; the index's Build() refuses an instance set that the
/// labels were not made from.
[[nodiscard]] BackendFactory MakeNOSPOracleFactory(std::shared_ptr<const nosp::spatial::InstanceLabelSet> labels);

/// "GradientSwitch": GradientSwitchIndex (partitioner-gradient) behind the harness's
/// view hook. NOT in RegisterDefaultBackends: it needs triangles plus a labelled
/// records.bin, which the harness does not own, so the caller runs
/// neural::PrepareGradientReplay (which refuses a records/bucket mismatch) and passes
/// the result. Constraints, all enforced rather than documented away:
///   * the instance set given to RunComparison must be the bucket's own object boxes
///     (the triangle AABBs, in mesh order); Build() throws std::invalid_argument for any
///     other set, because the structures were built over triangles and cannot be rebuilt;
///   * Update() throws (static bucket), so the harness records updateSupported = false;
///     run it with updateCount = 0 for a clean comparison;
///   * SetView(camera) derives the depth level from the camera's distance to the bucket
///     centre against the records' shell radii and drives the K-frame hysteresis
///     (hysteresisK, marginThreshold), so repeated views in a repetition share one
///     controller state, exactly like a live camera.
/// make() copies the bucket and label table, so each call is an independent index.
[[nodiscard]] BackendFactory MakeGradientSwitchFactory(std::shared_ptr<const nosp::neural::GradientReplaySetup> setup,
                                                       std::uint32_t hysteresisK = 3,
                                                       float marginThreshold = 0.0f);

/// Backend execution order for one repetition: a permutation of
/// [0, backendCount) produced by Fisher-Yates over mt19937(shuffleSeed + repetition).
[[nodiscard]] std::vector<std::size_t> ShuffledBackendOrder(std::size_t backendCount,
                                                            unsigned shuffleSeed,
                                                            std::size_t repetition);

/// Replays `views` through every backend in `backends` under `config`.
/// Builds each backend once over `instances`, then for each repetition:
///   1. query pass: for each backend (in that repetition's shuffled order), warm-up
///      frames, then timed frames, each parity-checked against the oracle;
///   2. update phase (when config.updateCount > 0 and instances is non-empty):
///      updateCount moves are drawn from mt19937(updateSeed + repetition) and
///      applied to the oracle and to every backend (same moves, same order,
///      timed per backend); the oracle's visible sets are recomputed, and each
///      backend is re-checked on every view. A backend whose Update() throws is
///      recorded (updateSupported = false) and gets no further updates or re-checks.
/// The oracle is a BruteForceIndex built internally over `instances`.
[[nodiscard]] HarnessReport RunComparison(const HarnessConfig& config,
                                          std::span<const BackendFactory> backends,
                                          std::span<const BoundingBox> instances,
                                          std::span<const Camera3D> views);

/// Per-viewpoint backend preparation. Every backend must see the same camera
/// before its Query(): view-dependent backends (IViewDependent, e.g.
/// NOSPNeuralIndex) repartition in SetView(), static backends are left alone.
/// RunComparison calls this OUTSIDE the timed Query window, so the repartition
/// cost is not folded into query time; it is available separately via
/// NOSPNeuralIndex::GetLastRepartitionUs(). Only the dynamic_cast runs here; no
/// allocation.
inline void PrepareBackendForView(nosp::spatial::SpatialIndex& index, const Camera3D& camera) {
    if (auto* viewDependent = dynamic_cast<nosp::spatial::IViewDependent*>(&index)) {
        viewDependent->SetView(camera);
    }
}

} // namespace nosp::benchmark
