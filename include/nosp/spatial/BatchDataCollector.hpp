#pragma once

#include "nosp/Core.hpp"
#include "nosp/camera/OrbitRig.hpp" // RadiusMode
#include "nosp/spatial/DatasetSchema.hpp"        // DatasetRecord
#include "nosp/spatial/OptimalSliceEvaluator.hpp" // EvaluatorConfig, BuildArena
#include "nosp/spatial/TraversalKernel.hpp" // Triangle

#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

/// How fovy interacts with the orbit radius (orbit-target-fov-roll-sweeps §1.4.4).
/// Refit (default, today's behaviour): the auto-fit radius is recomputed from
/// the configured fovy (constant framing, protocol "refit_radius"). FixedRadius:
/// the radius stays the one AutoRadius(45 deg) gives, whatever fovy is, so the
/// object's apparent size changes with fovy (protocol "fixed_radius").
enum class FitMode : int { Refit = 0, FixedRadius = 1 };

/// Everything one collection run needs (plan_batch_data_collector.md §3).
/// CLI flags map 1:1 onto these fields; no JSON config in this milestone
/// (run-config-and-determinism is a later task).
struct DatasetGenConfig {
    // Scene & orbit
    std::uint32_t viewCount       = 64;    ///< direction count (multi-distance-orbit-sampling.md
                                            ///< §1.2): OrbitRig pose count in Fixed/LogUniform
                                            ///< mode; directions PER SHELL in Shells mode (the
                                            ///< dataset then holds viewCount * radiusScales.size()
                                            ///< records -- see CollectStats.recordsWritten)
    std::uint32_t gridSteps       = 50;    ///< candidates = 3*(gridSteps+1) = 153 (schema v2: MUST be 50)
    float         orbitRadius     = 0.0f;  ///< Fixed mode only: 0 = OrbitRig auto-fit
    float         fovyDeg         = 45.0f;
    // Camera-dimension sweeps (orbit-target-fov-roll-sweeps); defaults leave
    // every existing dataset byte-identical. Scatter orbit only. See OrbitParams.
    float         rollDeg           = 0.0f;  ///< roll about the view axis; != 0 records "basis" quaternions
    float         targetOffsetFrac  = 0.0f;  ///< pan offset of the target, bounding-sphere radii
    float         targetBearingDeg  = 0.0f;  ///< pan direction in the image plane
    FitMode       fitMode           = FitMode::Refit;
    /// Camera-distance sampling mode; see nosp::camera::RadiusMode. Default
    /// Fixed keeps every existing single-radius dataset bit-identical.
    camera::RadiusMode radiusMode = camera::RadiusMode::Fixed;
    std::vector<float> radiusScales;        ///< Shells mode: see OrbitParams::radiusScales
    float         radiusMin       = 0.0f;   ///< LogUniform mode: see OrbitParams::radiusMin
    float         radiusMax       = 0.0f;   ///< LogUniform mode: see OrbitParams::radiusMax
    bool          radiusAbsolute  = false;  ///< see OrbitParams::radiusAbsolute
    std::uint64_t radiusSeed      = 2027;   ///< LogUniform mode: see OrbitParams::radiusSeed
    /// Pose layout (orbit-generator-reconciliation `stage3-trajectory-mode`):
    /// "scatter" (OrbitRig, default) or an ordered OrbitTrajectory path,
    /// "great_circle" / "helix", whose record order IS the path order. Paths
    /// use the Fixed radius only (viewCount poses at orbitRadius / auto-fit).
    std::string   orbitPath       = "scatter";
    /// orbitPath == "poses_file": the exact pose list to collect, in the CSV
    /// `nosp_datagen --dump-poses` writes (ReadPosesCsv). Its path and sha256
    /// are recorded in the provenance so RegenerateCollectorPoses can rebuild
    /// the same poses (and refuses a changed file).
    std::string   posesFile;
    float         pathInclinationDeg = 0.0f;  ///< great_circle: plane tilt about +X
    float         pathPhaseDeg    = 0.0f;     ///< great_circle / helix: start angle
    float         pathTurns       = 4.0f;     ///< helix: azimuth revolutions
    float         pathBandDeg     = 80.0f;    ///< helix: elevation runs -band..+band
    /// Extra split families scored per view and written to PATH.nospfam
    /// (families-register-and-cli): any of "view_depth" (its per-candidate
    /// costs; the main record keeps only its best), "camera_frame",
    /// "free_oriented", "pca". The axis costs always live in the main dataset. Empty =
    /// no sidecar (default; every existing dataset). Not combinable with
    /// resume (the sidecar is written once, at the end).
    std::vector<std::string> extraFamilies;
    /// The sidecar "view_depth" family's mode (view-depth-camera-to-object-slide):
    /// range "band" (default) or "camera_to_far"; steps 0 = the mode's default
    /// (19 for band, 64 for camera_to_far). Only valid with "view_depth" in
    /// extraFamilies; the main record's 19-step view-depth label is unaffected.
    std::string   extraViewDepthRange = "band";
    std::uint32_t extraViewDepthSteps = 0;
    // Evaluation
    float         aspectRatio     = 1.0f;
    std::uint32_t rayGrid         = 64;    ///< M x M rays per view (profiler clamps [16,128])
    // Execution
    std::uint32_t threadCount     = 0;     ///< 0 = hardware_concurrency (min 1)
    std::uint32_t checkpointEvery = 16;    ///< contiguous views per checkpoint flush
    // Output
    std::filesystem::path outputPath = "out/dataset.nospds";
    bool          resume          = false; ///< skip viewIds already checkpointed
    std::uint64_t seed            = 1337; ///< scene/orbit determinism seed
    // Provenance (PATH.provenance.json; see DatasetProvenance.hpp). The
    // collector always writes the sidecar and always hashes the scored
    // geometry itself; these fields only add what it cannot know.
    std::string   meshPath;               ///< file the scene was loaded from ("" = in-memory scene)
    std::string   meshSha256;             ///< SHA-256 of that file ("" = in-memory scene)
    std::string   tool            = "BatchDataCollector"; ///< producing tool name
    std::string   buildGitCommit  = "unknown";            ///< configure-time commit of the producing build
    // Hierarchical sidecar (hierarchical-collector-integration, --hier). When
    // true, every view is also labelled by HierarchicalLabeler on the SAME
    // cached ray grid and PATH.hier (NOSPHIE v1) is written in pose order,
    // with its own journal (PATH.hier.journal) and checkpoint (PATH.hier.ckpt)
    // honouring resume. Off (default): nothing hierarchical is computed or
    // written, and every .nospds / .ckpt / provenance byte is unchanged.
    bool          hierarchical    = false;
    /// Deepest label tree per view, in [1, 3] (--hier-max-depth). The labeler's
    /// footprint bands pick the applied depth per view up to this clamp.
    std::uint32_t hierMaxDepth    = 3;
};

/// Aggregate result of one Collect() run.
struct CollectStats {
    bool          ok            = true;  ///< false = run failed (see errorMessage)
    std::string   errorMessage;          ///< populated only when ok == false
    std::uint32_t viewsCompleted = 0;    ///< records written THIS run
    std::uint32_t viewsSkipped   = 0;    ///< resume skips
    std::uint64_t recordsWritten = 0;    ///< total records in the output file
    double        elapsedMs      = 0.0;
    std::uint32_t crc32          = 0;    ///< CRC32 (IEEE 802.3) of the full record stream
    // Hierarchical sidecar (hierarchical runs only; all zero otherwise).
    std::uint64_t hierNodesWritten = 0;  ///< node records in PATH.hier
    std::uint32_t hierCrc32      = 0;    ///< payloadCrc32 of PATH.hier, as read back after the write
    std::uint32_t hierRootDemoted = 0;   ///< views (labelled THIS run) whose tree root the labeler demoted to a leaf
};

/// Checkpoint sidecar (PATH.ckpt), fixed 24-byte packed layout.
/// Written every `checkpointEvery` contiguous records and at final close;
/// `--resume` validates it against the dataset file before continuing.
#pragma pack(push, 1)
struct CheckpointSidecar {
    std::uint32_t magic;          ///< kCheckpointMagic
    std::uint32_t lastViewId;     ///< highest contiguous viewId in the file
    std::uint64_t recordsWritten; ///< records present in the file ( == lastViewId + 1 )
    std::uint32_t crc32;          ///< CRC32 over exactly those record bytes
    std::uint32_t reserved;       ///< zero
};
#pragma pack(pop)
static_assert(sizeof(CheckpointSidecar) == 24, "CheckpointSidecar must be 24 bytes.");

/// Multi-threaded dataset collector (todo L379-L382):
///  - std::jthread pool; views claimed via atomic index; each worker owns
///    its own arenas (BuildArena, ray buffer, scratch) — reused per view;
///  - a single ordered writer emits records strictly by ascending viewId, so
///    the output file is byte-identical REGARDLESS OF THREAD COUNT;
///  - periodic CRC32 checkpoint sidecar (PATH.ckpt) enables --resume;
///  - provenance sidecar (PATH.provenance.json) written at start
///    (complete=false) and at final close: identifies the scored geometry by
///    SHA-256, plus every effective orbit/evaluator parameter. --resume is
///    refused unless the current run's provenance matches it.
///
/// Determinism contract: same config + same seed -> byte-identical output
/// file for any threadCount (CollectStats.crc32 equal across runs).
///
/// Error contract: never throws for environmental failures (missing/corrupt
/// resume state, I/O errors); returns ok=false + errorMessage instead.
/// Per-pose scratch reused across poses by one worker (collection-flow-viewer
/// `shared-eval-path`).
struct PoseEvalScratch {
    std::vector<Ray> rays;
    std::vector<RayHit> hits;
    std::vector<std::uint32_t> indices;
    BuildArena arena;
};

/// The collector's exact per-pose evaluation: the unjittered rayGrid x rayGrid
/// grid, EvaluateViewpointWithCachedRays, and the DatasetRecord it writes (pose
/// record id = idx). Shared by BatchDataCollector and the dataset verifier, so a
/// re-evaluated record can be compared byte for byte with the stored one.
/// `sahCost` receives the SAH baseline (for the families pass). False + err on a
/// wrong-sized cost vector.
[[nodiscard]] bool EvaluatePoseForDataset(std::span<const Triangle> scene, const camera::OrbitPose& pose,
                                          std::uint32_t idx, const BoundingBox& bounds, std::uint32_t rayGrid,
                                          float aspectRatio, const EvaluatorConfig& evalCfg,
                                          PoseEvalScratch& scratch, DatasetRecord& rec, float& sahCost,
                                          std::string& err);

/// The collector's pose list for a config (scatter / shells / log-uniform,
/// great_circle, helix) plus the orbit spacing telemetry it records in the
/// provenance. Produced by BatchDataCollector::GeneratePoses, the ONE pose
/// generator Collect uses (nosp_datagen --dump-poses prints the same list).
// ReadPosesCsv (the --dump-poses / --poses CSV reader) lives in DatasetProvenance.hpp.

struct CollectorPoses {
    std::vector<camera::OrbitPose> poses;
    std::string pathParams;   ///< ordered paths only, as recorded in the provenance
    double minNnRaw = 0.0;    ///< scatter: min nearest-neighbour spacing before relaxation (deg)
    double minNnRelaxed = 0.0;///< after relaxation; 0 = not applicable (ordered path)
};

class BatchDataCollector {
public:
    /// Generate the poses Collect would use for `config` on a scene with
    /// `bounds`. Returns false (with `err`) on an invalid orbit config or a
    /// relaxation that decreased the minimum spacing (Collect refuses both).
    [[nodiscard]] static bool GeneratePoses(const DatasetGenConfig& config, const BoundingBox& bounds,
                                            CollectorPoses& out, std::string& err);

    static constexpr std::uint32_t kCheckpointMagic = 0x544B5043u; // 'CPKT'

    /// Runs the full pipeline headless. progress may be nullptr; otherwise
    /// it is invoked from the WRITER thread only, monotonically
    /// (done = 1..total), exactly once per view.
    [[nodiscard]] static CollectStats Collect(
        const DatasetGenConfig& config,
        std::span<const Triangle> scene,
        void (*progress)(std::uint32_t done, std::uint32_t total) = nullptr);
};

} // namespace nosp::spatial
