#pragma once

// ComparisonHarness — side-by-side benchmark runner across every SpatialIndex
// backend (todo `comparison-harness` in
// .ignore/todo/todo_benchmarking.md, plan
// .ignore/implementation/plan_comparison_harness.md stages 1-2, architecture
// .ignore/architectural_solution.md §3.4).
//
// What it does, in one sentence: register all SpatialIndex backends, replay a
// deterministic orbit camera trajectory through each with byte-identical
// Frustum inputs, assert every backend's visible set equals the BruteForceIndex
// oracle's for every viewpoint, and aggregate build/update/query timings plus
// memory usage.
//
// Fairness contract (plan §2 + AGENTS.md "Fairness & Oracle Validation"):
//   * one Frustum per viewpoint is built once and fed unchanged to EVERY
//     backend — parity is only meaningful when the oracle and the backends see
//     identical planes (the shared Frustum::Intersects lives in SpatialIndex.hpp);
//   * every backend receives the same candidate object span and the same
//     Update() op sequence (identical order, identical boxes);
//   * the query output vector is reserved to the object count up front, so a
//     backend's allocation-free Query contract is not penalized (AGENTS.md
//     "Zero-Allocation in Query & Render Loops").
//
// Oracle convention: the FIRST registered backend is the oracle. The default
// backends are registered by RegisterDefaultBackends() in this order:
// BruteForceIndex (oracle), UniformGridIndex, OctreeIndex, BVHIndex,
// PCAOrientedIndex. (The architecture §3.4 names a future NOSPNeuralIndex as
// the fifth backend; until that lands, PCAOrientedIndex is the fifth
// non-axis-aligned baseline — it is the only other SpatialIndex implemented
// today.) Any backend can be added afterwards via AddBackend(); it is then
// parity-checked against backends[0].
//
// Determinism: GenerateScene/updates use fixed-seed std::mt19937 and the orbit
// uses OrbitRig's Fibonacci spiral (no RNG), so objectCount/viewpointCount/
// parity/visible-counts are identical run-to-run for a fixed HarnessConfig.
// Timing is wall-clock and therefore varies; only the counts are pinned.

#include "nosp/spatial/SpatialIndex.hpp"

#include <cstddef>
#include <memory>
#include <string>
#include <vector>

namespace nosp::benchmark {

/// Configuration controlling scene generation, orbit playback, and the update
/// phase. All fields are plain values so a run is fully determined by this
/// struct (plus the registered backends).
struct HarnessConfig {
    std::size_t objectCount = 1024;      ///< Scene size produced by GenerateScene()
    unsigned    sceneSeed   = 0xA5A5u;   ///< Deterministic scene RNG seed

    std::size_t viewpointCount = 1000;   ///< Orbit pose count (acceptance: 1,000)
    float       fovyDeg        = 45.0f;  ///< Vertical field of view, degrees
    float       elevMinDeg     = -90.0f; ///< Lower orbit elevation clamp
    float       elevMaxDeg     = 90.0f;  ///< Upper orbit elevation clamp
    float       orbitRadius    = 0.0f;   ///< Orbit radius; 0 = auto-fit from bounds
    float       aspect         = 16.0f / 9.0f; ///< Frustum width/height

    std::size_t updateCount   = 100;     ///< Update() calls applied per backend
    unsigned    updateSeed    = 0xC3C3u; ///< Deterministic update RNG seed
};

/// Per-backend result of one Run(). Timing values are wall-clock microseconds;
/// queryTimesUs holds one sample per viewpoint.
struct BackendBenchmark {
    std::string name;                    ///< Backend Name() (update-semantics tag included)
    bool        isOracle = false;        ///< true for the parity reference (backends[0])

    double      buildTimeUs  = 0.0;      ///< One Build(scene) wall time
    double      updateTimeUs = 0.0;      ///< Total across updateCount Update() calls

    std::vector<double> queryTimesUs;    ///< One sample per viewpoint

    double      meanQueryUs   = 0.0;     ///< Arithmetic mean of queryTimesUs
    double      medianQueryUs = 0.0;     ///< Median of queryTimesUs
    double      p95QueryUs    = 0.0;     ///< 95th percentile (linear interpolation)
    double      stdDevQueryUs = 0.0;     ///< Population standard deviation

    std::size_t memoryUsageBytes = 0;    ///< MemoryUsage() after Build

    bool        parityPassed    = true;  ///< false when any viewpoint mismatched
    std::size_t parityMismatches = 0;    ///< Viewpoints whose set differed from the oracle
    std::size_t totalVisible    = 0;     ///< Sum of visible counts across viewpoints
};

/// Aggregate result of one Run(). backends[0] is the oracle; parityPassed is
/// the AND of every backend's parityPassed (the oracle is trivially true).
struct HarnessReport {
    std::size_t objectCount    = 0;      ///< Scene size used for the run
    std::size_t viewpointCount = 0;      ///< Frusta actually replayed (0 for empty scene)
    std::size_t backendCount   = 0;      ///< Registered backends
    std::size_t updateCount    = 0;      ///< Update() calls applied per backend

    bool        parityPassed   = true;   ///< false if ANY backend mismatched the oracle
    std::vector<BackendBenchmark> backends;

    std::size_t nonEmptyViewpoints = 0;  ///< Viewpoints where the oracle saw >= 1 object
    std::size_t emptyViewpoints    = 0;  ///< Viewpoints where the oracle saw nothing
};

/// Side-by-side benchmark runner (see file-header contract).
class ComparisonHarness {
public:
    /// Construct with configuration (defaults: 1024-object scene, 1,000
    /// viewpoints, 100 updates/backend).
    explicit ComparisonHarness(HarnessConfig config = {});

    void SetConfig(const HarnessConfig& config);
    [[nodiscard]] const HarnessConfig& GetConfig() const;

    /// Register the five built-in backends, oracle first:
    /// BruteForceIndex, UniformGridIndex, OctreeIndex, BVHIndex, PCAOrientedIndex.
    void RegisterDefaultBackends();

    /// Register an additional backend (parity-checked against backends[0]).
    /// The first backend added to an empty harness becomes the oracle.
    void AddBackend(std::unique_ptr<spatial::SpatialIndex> backend);

    /// Remove every registered backend.
    void ClearBackends();

    /// Number of registered backends.
    [[nodiscard]] std::size_t BackendCount() const;

    /// Generate the deterministic scene for `config` (fixed-seed mt19937).
    [[nodiscard]] static std::vector<BoundingBox> GenerateScene(const HarnessConfig& config);

    /// Run with an internally generated scene (see GenerateScene).
    [[nodiscard]] HarnessReport Run();

    /// Run against an explicit scene. The scene is not copied into the report;
    /// only its size is recorded. An empty scene yields a valid report with
    /// viewpointCount == 0 and parity trivially passed (no queries).
    [[nodiscard]] HarnessReport Run(std::span<const BoundingBox> scene);

private:
    HarnessConfig config_;
    std::vector<std::unique_ptr<spatial::SpatialIndex>> backends_;
};

/// Human-readable single/multi-line summary of `report` (used by tests and any
/// future headless `compare` CLI). Never throws; empty report -> one line.
[[nodiscard]] std::string FormatReportSummary(const HarnessReport& report);

} // namespace nosp::benchmark
