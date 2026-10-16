#pragma once

// DatasetProvenance — the `PATH.provenance.json` sidecar that identifies what a
// `.nospds` dataset was collected from (backlog `bunny-ground-truth-dataset`,
// plan_bunny_ground_truth_dataset.md).
//
// WHY IT EXISTS: the M1 gate requires a dataset "for the Stanford Bunny", yet
// every dataset ever produced came from a synthetic scene, and nothing in the
// file said so. The frozen 64-byte DatasetHeader has no room for geometry
// identity, so identity lives here instead:
//   * scene_geometry_sha256 -- SHA-256 over the exact Triangle bytes the
//     collector scored. Always present, whatever the scene's source, so a
//     synthetic or unidentified scene is always detectable downstream.
//   * mesh_sha256 -- SHA-256 of the mesh FILE when the scene came from one.
//
// FORMAT: one flat JSON object, fixed key order, one key per line, floats as
// %.9g. Deliberately carries NO timestamp and NO thread count, so the sidecar
// is byte-identical across reruns and thread counts (the determinism contract
// of BatchDataCollector extends to it).

#include "nosp/camera/OrbitRig.hpp" // OrbitPose (ReadPosesCsv)
#include "nosp/Core.hpp"

#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

/// SHA-256 (FIPS 180-4) of \p data as 64 lowercase hex characters.
[[nodiscard]] std::string ComputeSha256Hex(std::span<const std::uint8_t> data);

/// SHA-256 of a file's bytes. Returns false (and sets \p err) when the file
/// cannot be read; never throws for I/O reasons.
[[nodiscard]] bool ComputeFileSha256Hex(const std::filesystem::path& path,
                                        std::string& outHex, std::string* err = nullptr);

/// Everything recorded about one dataset collection. Field names mirror the
/// JSON keys (snake_case there).
struct DatasetProvenance {
    /// Format version this build WRITES. v2 adds the radius_* fields below
    /// (multi-distance-orbit-sampling.md §1.2's "Provenance v2"); v1 sidecars
    /// (no radius_* keys) still READ, with radius_mode defaulting to "fixed".
    /// v3 (provenance-v3-key-set, 2026-10-15) adds the camera-convention keys
    /// below; v1/v2 sidecars read with their defaults, which are exactly what
    /// every pre-v3 dataset used (direction_yaw_pitch quaternions, scatter
    /// orbit, no roll, centre target, world up).
    static constexpr int kFormatVersion = 3;
    static constexpr int kMinSupportedFormatVersion = 1;

    bool complete = false;            ///< false while the collection is still running

    std::string tool;                 ///< producing tool, e.g. "nosp_datagen"
    std::string buildGitCommit;       ///< configure-time `git rev-parse HEAD`, or "unknown"

    // --- scene identity ---------------------------------------------------
    std::string sceneSource;          ///< "file" or "in-memory"
    std::string meshPath;             ///< path the mesh was read from ("" for in-memory)
    std::string meshSha256;           ///< SHA-256 of the mesh file ("" for in-memory)
    std::string sceneGeometrySha256;  ///< SHA-256 over the scored Triangle bytes
    std::uint32_t triangleCount = 0;
    BoundingBox sceneBounds{};

    // --- orbit (effective values) -----------------------------------------
    std::uint32_t orbitViewCount = 0;
    float orbitRadiusRequested = 0.0f; ///< 0 = auto-fit
    float orbitRadiusEffective = 0.0f; ///< radius actually used
    float orbitFovyDeg = 0.0f;
    int orbitRelaxSteps = 0;
    std::uint64_t orbitRelaxSeed = 0;
    float orbitElevMinDeg = 0.0f;
    float orbitElevMaxDeg = 0.0f;
    std::uint64_t seed = 0;

    // --- distance sampling (format v2; absent in v1 => "fixed") -------------
    std::string radiusMode = "fixed";    ///< "fixed" | "shells" | "log_uniform"
    bool radiusAbsolute = false;         ///< true: radius_scales/min/max are world units
    std::string radiusScalesCsv;         ///< "shells" mode: comma-joined scale list ("" otherwise)
    float radiusMin = 0.0f;              ///< "log_uniform" mode: lower bound ("" modes: 0)
    float radiusMax = 0.0f;              ///< "log_uniform" mode: upper bound
    std::uint64_t radiusSeedValue = 0;   ///< "log_uniform" mode: stratified-jitter seed

    // --- camera conventions (format v3; absent in v1/v2 => these defaults) ----
    /// Meaning of the record quaternions (CameraQuaternion.hpp):
    /// "direction_yaw_pitch" (default, owner decision 2026-10-15) or "basis"
    /// (written automatically for roll-swept collections).
    std::string poseQuatConvention = "direction_yaw_pitch";
    std::string orbitPathKind = "scatter"; ///< "scatter" (OrbitRig) | "great_circle" | "helix"
    std::string orbitPathParams;           ///< path parameters, "" for scatter
    float orbitRollDeg = 0.0f;             ///< camera roll about the view axis
    float orbitTargetOffsetFrac = 0.0f;    ///< pan offset of the target, in bounding-sphere radii
    float orbitTargetBearingDeg = 0.0f;    ///< direction of that pan in the image plane
    std::string orbitUpMode = "world_pole_safe"; ///< OrbitRig::PoleSafeUp
    /// "refit_radius" when the radius is auto-fit from fovy (orbit radius 0),
    /// "fixed_radius" when an explicit radius was requested.
    std::string fovyProtocol = "refit_radius";
    /// Scatter spacing telemetry (spacing-telemetry-per-run): minimum
    /// nearest-neighbour angle of the raw Fibonacci seed and of the relaxed
    /// layout. 0 = not recorded (pre-v3 files) or not applicable (ordered path).
    float orbitMinNnDegRaw = 0.0f;
    float orbitMinNnDegRelaxed = 0.0f;
    /// Split families scored for this dataset, comma-joined: the main file
    /// always has "axis,view_depth"; extra families (PATH.nospfam) follow.
    std::string splitFamilies = "axis,view_depth";

    // --- evaluator ----------------------------------------------------------
    std::uint32_t gridSteps = 0;
    std::uint32_t rayGrid = 0;
    float aspectRatio = 0.0f;
    std::uint32_t viewDepthSteps = 0;
    float minTriangleRatio = 0.0f;
    float ct = 0.0f;
    float ci = 0.0f;

    // --- output -------------------------------------------------------------
    std::uint32_t schemaVersion = 0;
    std::uint32_t recordSize = 0;
    std::uint32_t recordCount = 0;
    std::uint32_t payloadCrc32 = 0;
};

/// The sidecar path for a dataset: "<dataset>.provenance.json".
[[nodiscard]] std::filesystem::path ProvenancePathFor(const std::filesystem::path& datasetPath);

/// Serialize to the fixed-order JSON text (no timestamp; deterministic).
[[nodiscard]] std::string ProvenanceToJson(const DatasetProvenance& p);

/// Parse JSON produced by ProvenanceToJson. Unknown keys are an error (the
/// format is closed); a missing key is an error. Sets \p err on failure.
[[nodiscard]] bool ProvenanceFromJson(const std::string& text, DatasetProvenance& out,
                                      std::string* err = nullptr);

/// Write / read the sidecar file. Never throw for I/O reasons.
[[nodiscard]] bool WriteProvenance(const std::filesystem::path& path, const DatasetProvenance& p,
                                   std::string* err = nullptr);
[[nodiscard]] bool ReadProvenance(const std::filesystem::path& path, DatasetProvenance& out,
                                  std::string* err = nullptr);

/// True when \p a and \p b describe the SAME collection run: identical scene
/// identity and every content-affecting parameter. Ignores progress fields
/// (complete, recordCount, payloadCrc32) and buildGitCommit. On mismatch,
/// \p why names the first differing field.
[[nodiscard]] bool SameCollectionRun(const DatasetProvenance& a, const DatasetProvenance& b,
                                     std::string* why = nullptr);

/// Read a pose list in the `nosp_datagen --dump-poses` CSV format (a `# ...`
/// comment line, the header `index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,
/// elevation_deg,radius`, then one row per pose). Each row becomes an OrbitPose
/// whose Camera3D is (position, target, up, fovy, perspective). False with `err`
/// on a malformed file.
/// Write `poses` in that CSV format (the inverse of ReadPosesCsv; every float
/// with 9 significant digits, so a float32 round-trips exactly). `comment` is
/// written as the leading `# ` line. False with `err` when the file cannot be written.
[[nodiscard]] bool WritePosesCsv(const std::filesystem::path& path, const std::vector<camera::OrbitPose>& poses,
                                 const std::string& comment, std::string& err);

[[nodiscard]] bool ReadPosesCsv(const std::filesystem::path& path, std::vector<camera::OrbitPose>& out,
                                std::string& err);

} // namespace nosp::spatial
