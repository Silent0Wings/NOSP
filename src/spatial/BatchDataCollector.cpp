#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/camera/CameraQuaternion.hpp"
#include "nosp/camera/OrbitTrajectory.hpp"
#include "nosp/spatial/FamilyDatasetSchema.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <mutex>
#include <stdexcept>
#include <thread>

namespace nosp::spatial {

namespace {

using Clock = std::chrono::steady_clock;

/// Camera pose record for view `id`, using the frozen datagen convention
/// (plan_batch_data_collector §3): dir = normalize(target - position),
/// yaw = atan2(dir.z, dir.x), pitch = asin(dir.y), quaternion
/// q = Ry(yaw) * Rx(pitch), canonicalized to qw >= 0. Pure double math;
/// deterministic across platforms and thread counts.
CameraPoseRecord MakePoseRecord(const Camera3D& cam, std::uint32_t id) {
    return camera::MakePoseRecordWith(cam, id, camera::PoseQuatConvention::DirectionYawPitch);
}



/// Write the final 64-byte header (count, CRC, grid descriptor) at offset 0.
[[nodiscard]] bool PatchHeader(const std::filesystem::path& path,
                               std::uint32_t recordCount,
                               std::uint32_t payloadCrc32) {
    DatasetHeader hdr{};
    hdr.recordCount = recordCount;
    hdr.recordSize = static_cast<std::uint32_t>(sizeof(DatasetRecord));
    hdr.payloadCrc32 = payloadCrc32;

    std::fstream fh(path, std::ios::in | std::ios::out | std::ios::binary);
    if (!fh) return false;
    fh.seekp(0);
    fh.write(reinterpret_cast<const char*>(&hdr), sizeof(hdr));
    fh.flush();
    return fh.good();
}

/// Write the checkpoint sidecar (truncating any previous one).
[[nodiscard]] bool WriteSidecar(const std::filesystem::path& path,
                                std::uint32_t lastViewId,
                                std::uint64_t recordsWritten,
                                std::uint32_t crc32) {
    CheckpointSidecar ck{};
    ck.magic = BatchDataCollector::kCheckpointMagic;
    ck.lastViewId = lastViewId;
    ck.recordsWritten = recordsWritten;
    ck.crc32 = crc32;
    ck.reserved = 0;

    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) return false;
    out.write(reinterpret_cast<const char*>(&ck), sizeof(ck));
    return out.good();
}

/// CRC32 over the first `recordCount` record bytes of the file (chunked).
[[nodiscard]] bool CrcFileRecords(const std::filesystem::path& path,
                                  std::uint64_t recordCount,
                                  std::uint32_t& outCrc) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    in.seekg(static_cast<std::streamoff>(sizeof(DatasetHeader)));

    std::vector<char> buf(64 * 1024);
    std::uint64_t remaining = recordCount * sizeof(DatasetRecord);
    std::uint32_t crc = 0;
    while (remaining > 0) {
        const std::size_t chunk = static_cast<std::size_t>(
            std::min<std::uint64_t>(remaining, buf.size()));
        in.read(buf.data(), static_cast<std::streamsize>(chunk));
        if (in.gcount() != static_cast<std::streamsize>(chunk)) return false;
        crc = ComputeCRC32(buf.data(), chunk, crc);
        remaining -= chunk;
    }
    outCrc = crc;
    return true;
}

} // namespace

bool EvaluatePoseForDataset(std::span<const Triangle> scene, const camera::OrbitPose& pose, std::uint32_t idx,
                            const BoundingBox& bounds, std::uint32_t rayGrid, float aspectRatio,
                            const EvaluatorConfig& evalCfg, PoseEvalScratch& scratch, DatasetRecord& rec,
                            float& sahCost, std::string& err) {
    std::vector<Ray>& rays = scratch.rays;
    std::vector<RayHit>& hits = scratch.hits;
    if (scratch.indices.size() != scene.size()) scratch.indices.resize(scene.size());
    rays.clear();
    // Single unjittered grid policy (jitterSeed = 0): fixed seed 0 guarantees bit-identical
    // datasets. Measured on the bunny (.ignore/benchmark_results/jitter_label_stability.md,
    // 2026-10-14): the argmin label flips on 52-68 % of jitter seeds (almost all near-ties),
    // while the seed-0 winner's cost regret is p95 1.05-2.39 %, max 4.33 %. The frozen
    // decision thresholds did NOT support this policy (undecidable / failed); kept for
    // reproducibility pending the plan's mitigation-evaluation step.
    camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, rayGrid, aspectRatio, rays, 0);
    hits.assign(rays.size(), RayHit{});

    const EvaluationResult result = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
        scene, pose.camera, bounds, rays, hits, scratch.indices, scratch.arena, evalCfg);

    if (result.costVector.size() != kCandidateCount) {
        err = "candidate cost vector size " + std::to_string(result.costVector.size()) + " != " +
              std::to_string(kCandidateCount);
        return false;
    }

    rec = DatasetRecord{};
    rec.pose = MakePoseRecord(pose.camera, idx);
    rec.bestAxis = static_cast<std::uint32_t>(result.bestSplit.axis);
    rec.bestT = result.bestSplit.offset;
    rec.bestCost = result.bestSplit.cost;
    rec.sahCost = result.sahCost;
    rec.headroomPct = result.headroomPct;
    rec.nearTie = result.nearTie ? 1u : 0u;
    std::memcpy(rec.costVector, result.costVector.data(), kCandidateCount * sizeof(float));

    // View-aligned depth label (schema v2). Left at the record defaults when the
    // sweep found no valid candidate -- e.g. a pose whose scene depth interval is
    // degenerate, or one where every candidate split failed the balance guard.
    // Writing a default-distance label in that case would teach the network that
    // "split at 0.5 / distance 0" was measured, so the unlabelled state is kept
    // distinguishable instead.
    if (result.viewDepthValid) {
        rec.viewDepthBestT = result.viewDepthBestT;
        rec.viewDepthBestDistance = result.viewDepthBestDistance;
        rec.viewDepthHeadroomPct = result.viewDepthHeadroomPct;
    }
    sahCost = result.sahCost;
    return true;
}

std::vector<Triangle> BatchDataCollector::GenerateSyntheticScene(std::uint64_t seed,
                                                                 std::uint32_t triangleCount) {
    std::vector<Triangle> tris;
    if (triangleCount == 0) return tris;
    tris.reserve(triangleCount);

    // splitmix64: platform-identical integer arithmetic (no libm, no UB).
    std::uint64_t s = (seed == 0) ? 0x9E3779B97F4A7C15ull : seed;
    auto nextUnit = [&s]() {
        s += 0x9E3779B97F4A7C15ull;
        std::uint64_t z = s;
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
        z = z ^ (z >> 31);
        return double(z >> 11) * (1.0 / 9007199254740992.0); // [0,1), 2^53
    };

    // Two clusters around x = -1.5 / +1.5 so axis-0 splits at t ~ 0.5 are
    // non-degenerate and the SAH headroom is measurable.
    for (std::uint32_t i = 0; i < triangleCount; ++i) {
        const bool rightSide = (i % 2) != 0;
        const float cx = rightSide ? 1.5f : -1.5f;
        const float x = cx + float(nextUnit() - 0.5) * 0.8f;
        const float y = float(nextUnit() - 0.5) * 2.0f;
        const float z = float(nextUnit() - 0.5) * 2.0f;
        const float sz = 0.08f + 0.04f * float(nextUnit());

        Triangle t{};
        t.v0 = { x, y, z };
        t.v1 = { x + sz, y, z };
        t.v2 = { x + sz * 0.5f, y + sz, z + sz * 0.3f };
        tris.push_back(t);
    }
    return tris;
}

namespace {

/// The scatter-orbit parameters of a collection config (shared by GeneratePoses
/// and the provenance Collect records).
camera::OrbitParams OrbitParamsFor(const DatasetGenConfig& config) {
    camera::OrbitParams params{};
    params.count = static_cast<int>(config.viewCount);
    params.radius = config.orbitRadius;
    params.fovyDeg = config.fovyDeg;
    params.radiusMode = config.radiusMode;
    params.radiusScales = config.radiusScales;
    params.radiusMin = config.radiusMin;
    params.radiusMax = config.radiusMax;
    params.radiusAbsolute = config.radiusAbsolute;
    params.radiusSeed = config.radiusSeed;
    return params;
}

} // namespace

bool BatchDataCollector::GeneratePoses(const DatasetGenConfig& config, const BoundingBox& bounds,
                                       CollectorPoses& out, std::string& err) {
    const camera::OrbitParams params = OrbitParamsFor(config);
    const bool isPath = config.orbitPath != "scatter";
    if (isPath && config.radiusMode != camera::RadiusMode::Fixed) {
        err = "an ordered --path uses the Fixed radius only (not --radius-scales / "
              "--radius-range)";
        return false;
    }
    if (isPath && config.orbitPath != "great_circle" && config.orbitPath != "helix" &&
        config.orbitPath != "poses_file") {
        err = "unknown orbit path '" + config.orbitPath + "'";
        return false;
    }
    std::vector<camera::OrbitPose>& poses = out.poses;
    std::string& pathParams = out.pathParams;
    poses.clear();
    pathParams.clear();
    if (config.orbitPath == "poses_file") {
        if (!ReadPosesCsv(config.posesFile, poses, err)) return false;
        std::string sha;
        if (!ComputeFileSha256Hex(config.posesFile, sha, &err)) return false;
        pathParams = "sha256=" + sha + ";path=" + std::filesystem::absolute(config.posesFile).generic_string();
    } else if (config.orbitPath == "great_circle") {
        camera::GreatCircleParams g;
        g.count = static_cast<int>(config.viewCount);
        g.inclinationDeg = config.pathInclinationDeg;
        g.phaseDeg = config.pathPhaseDeg;
        g.radius = config.orbitRadius;
        g.fovyDeg = config.fovyDeg;
        poses = camera::OrbitTrajectory::GreatCircle(bounds, g);
        char buf[96];
        std::snprintf(buf, sizeof(buf), "inclination_deg=%.9g;phase_deg=%.9g",
                      double(g.inclinationDeg), double(g.phaseDeg));
        pathParams = buf;
    } else if (config.orbitPath == "helix") {
        camera::HelixParams h;
        h.count = static_cast<int>(config.viewCount);
        h.turns = config.pathTurns;
        h.bandDeg = config.pathBandDeg;
        h.phaseDeg = config.pathPhaseDeg;
        h.radius = config.orbitRadius;
        h.fovyDeg = config.fovyDeg;
        poses = camera::OrbitTrajectory::Helix(bounds, h);
        char buf[96];
        std::snprintf(buf, sizeof(buf), "turns=%.9g;band_deg=%.9g;phase_deg=%.9g",
                      double(h.turns), double(h.bandDeg), double(h.phaseDeg));
        pathParams = buf;
    } else {
        poses = camera::OrbitRig::Generate(bounds, params);
    }
    if (poses.empty()) {
        err = "orbit generation produced 0 poses (invalid orbit/radius configuration; "
              "see stderr for the specific rejection)";
        return false;
    }

    // Spacing telemetry is a property of the SCATTER layout; an ordered path is
    // equally spaced along itself by construction (test_orbit_trajectory).
    if (isPath) {
        std::printf("[datagen] orbit path %s (%s): %zu poses, record order = path order\n",
                    config.orbitPath.c_str(), pathParams.c_str(), poses.size());
    }
    // Spacing telemetry (orbit-repulsion-relaxation, `spacing-telemetry-per-run`;
    // design_intent §2: "log min NN before and after; it must not decrease").
    // Measured on the shared DIRECTION set (the same params in Fixed mode), since
    // Shells mode repeats every direction once per shell and would report a min
    // spacing of 0 (`sampling-stats-shells-footgun`). Skipped for ordered paths
    // (no scatter to relax); provenance then records 0 = "not applicable".
    double& minNnRaw = out.minNnRaw;
    double& minNnRelaxed = out.minNnRelaxed;
    minNnRaw = minNnRelaxed = 0.0;
    if (!isPath) {
        camera::OrbitParams dirParams = params;
        dirParams.radiusMode = camera::RadiusMode::Fixed;
        camera::OrbitParams rawParams = dirParams;
        rawParams.relaxSteps = 0;
        const auto relaxedDirs = camera::OrbitRig::Generate(bounds, dirParams);
        const auto rawDirs = camera::OrbitRig::Generate(bounds, rawParams);
        const camera::SamplingStats relaxed = camera::OrbitRig::ComputeSamplingStats(relaxedDirs);
        const camera::SamplingStats raw = camera::OrbitRig::ComputeSamplingStats(rawDirs);
        std::printf("[datagen] orbit spacing (%zu directions, relax %d steps): min NN %.4f -> %.4f deg, "
                    "mean NN %.4f -> %.4f deg, min/mean %.4f -> %.4f\n",
                    relaxedDirs.size(), dirParams.relaxSteps,
                    raw.minAngularSpacingDeg, relaxed.minAngularSpacingDeg,
                    raw.meanNearestNeighbourDeg, relaxed.meanNearestNeighbourDeg,
                    raw.meanNearestNeighbourDeg > 0.0 ? raw.minAngularSpacingDeg / raw.meanNearestNeighbourDeg : 0.0,
                    relaxed.meanNearestNeighbourDeg > 0.0
                        ? relaxed.minAngularSpacingDeg / relaxed.meanNearestNeighbourDeg : 0.0);
        minNnRaw = raw.minAngularSpacingDeg;
        minNnRelaxed = relaxed.minAngularSpacingDeg;
        if (dirParams.relaxSteps > 0 && relaxed.minAngularSpacingDeg < raw.minAngularSpacingDeg) {
            char msg[256];
            std::snprintf(msg, sizeof(msg),
                          "orbit relaxation DECREASED the minimum nearest-neighbour spacing "
                          "(%.6f -> %.6f deg); refusing to collect (design_intent §2)",
                          raw.minAngularSpacingDeg, relaxed.minAngularSpacingDeg);
            err = msg;
            return false;
        }
    }
    return true;
}

CollectStats BatchDataCollector::Collect(const DatasetGenConfig& config,
                                         std::span<const Triangle> scene,
                                         void (*progress)(std::uint32_t, std::uint32_t)) {
    CollectStats stats;
    const auto fail = [&stats](std::string msg) {
        stats.ok = false;
        stats.errorMessage = std::move(msg);
        return stats;
    };

    // --- Validation (plan §3: no silent coercion of impossible configs) ----
    if (scene.empty()) return fail("scene is empty");
    if (config.viewCount < 1) return fail("viewCount must be >= 1");
    if (config.gridSteps != 50) {
        return fail("schema v2 requires gridSteps = 50 (153 axis-aligned candidates); got " +
                    std::to_string(config.gridSteps));
    }
    if (config.rayGrid < 1) return fail("rayGrid must be >= 1");

    const auto t0 = Clock::now();

    const std::filesystem::path outPath = config.outputPath;
    const std::filesystem::path ckPath(outPath.string() + ".ckpt");
    if (outPath.has_parent_path()) {
        std::error_code ec;
        std::filesystem::create_directories(outPath.parent_path(), ec);
        // Non-fatal: the open below reports the real failure if this didn't help.
    }

    // --- Deterministic scene + orbit (shared read-only) --------------------
    // Generated up front (not after the resume check below) so totalViews --
    // which differs from config.viewCount in Shells mode (viewCount directions
    // PER SHELL, totalViews = viewCount * radiusScales.size()) -- is known
    // before any size validation against a checkpoint.
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(scene);
    const camera::OrbitParams params = OrbitParamsFor(config);
    CollectorPoses generated;
    {
        std::string poseErr;
        if (!GeneratePoses(config, bounds, generated, poseErr)) return fail(poseErr);
    }
    const std::vector<camera::OrbitPose>& poses = generated.poses;
    const std::string& pathParams = generated.pathParams;
    const double minNnRaw = generated.minNnRaw;
    const double minNnRelaxed = generated.minNnRelaxed;
    const std::uint32_t totalViews = static_cast<std::uint32_t>(poses.size());

    // --- Resume state machine (plan §4.3) ---------------------------------
    std::uint32_t startView = 0;
    std::uint32_t resumeCrc = 0;
    const bool fileExists = std::filesystem::exists(outPath);
    const bool ckExists = std::filesystem::exists(ckPath);

    if (config.resume) {
        if (fileExists && ckExists) {
            CheckpointSidecar ck{};
            {
                std::ifstream ckIn(ckPath, std::ios::binary);
                ckIn.read(reinterpret_cast<char*>(&ck), sizeof(ck));
                if (!ckIn.good() || ck.magic != kCheckpointMagic) {
                    return fail("resume: corrupt or incompatible checkpoint sidecar");
                }
            }
            if (ck.recordsWritten != static_cast<std::uint64_t>(ck.lastViewId) + 1) {
                return fail("resume: checkpoint sidecar record count inconsistent");
            }
            if (ck.recordsWritten > totalViews) {
                return fail("resume: checkpoint holds more records than requested viewCount");
            }

            // Header sanity: the sidecar is authoritative for counts.
            DatasetHeader hdr{};
            {
                std::ifstream in(outPath, std::ios::binary);
                in.read(reinterpret_cast<char*>(&hdr), sizeof(hdr));
                if (!in.good()) return fail("resume: dataset file smaller than header");
                const char expectedMagic[8] = { 'N','O','S','P','D','S','\0','\0' };
                if (std::memcmp(hdr.magic, expectedMagic, 8) != 0) {
                    return fail("resume: dataset file has invalid magic identifier");
                }
                if (hdr.recordSize != sizeof(DatasetRecord)) {
                    return fail("resume: dataset record size incompatible with this build");
                }
            }

            const auto fileSize = std::filesystem::file_size(outPath);
            const std::uint64_t expected =
                sizeof(DatasetHeader) + ck.recordsWritten * sizeof(DatasetRecord);
            if (fileSize < expected) {
                return fail("resume: dataset file truncated below the checkpoint");
            }
            if (fileSize > expected) {
                // Uncheckpointed tail from an interrupted run: discard it.
                std::error_code ec;
                std::filesystem::resize_file(outPath, expected, ec);
                if (ec) return fail("resume: cannot trim uncheckpointed tail: " + ec.message());
            }

            std::uint32_t crc = 0;
            if (!CrcFileRecords(outPath, ck.recordsWritten, crc)) {
                return fail("resume: failed to read checkpointed records");
            }
            if (crc != ck.crc32) {
                return fail("resume: CRC32 checksum mismatch (corrupt dataset file)");
            }

            startView = ck.lastViewId + 1;
            resumeCrc = ck.crc32;
        } else if (!fileExists) {
            // Plan §4.3: refuse missing sidecar UNLESS the dataset file is
            // absent — then this is a fresh start. A stale sidecar left over
            // from a deleted/cleaned dataset must not block a fresh run.
            std::error_code ec;
            std::filesystem::remove(ckPath, ec);
        } else {
            return fail("resume: dataset file exists but checkpoint sidecar is missing");
        }
    } else if (ckExists) {
        std::error_code ec;
        std::filesystem::remove(ckPath, ec); // stale sidecar from a prior run
    }

    // --- Extra split families (families-register-and-cli) -------------------
    SplitFamilyRegistry extraReg;
    const bool denseRange = config.extraViewDepthRange == "camera_to_far";
    if (!denseRange && config.extraViewDepthRange != "band") {
        return fail("unknown view-depth range '" + config.extraViewDepthRange + "' (expected band, camera_to_far)");
    }
    const bool hasViewDepth = std::find(config.extraFamilies.begin(), config.extraFamilies.end(), "view_depth") !=
                              config.extraFamilies.end();
    if ((denseRange || config.extraViewDepthSteps != 0) && !hasViewDepth) {
        return fail("--view-depth-steps / --view-depth-range need \"view_depth\" in the extra families");
    }
    if (config.extraViewDepthSteps > 1024) return fail("view-depth steps must be in [1, 1024]");
    std::string viewDepthToken = "view_depth";
    for (const std::string& name : config.extraFamilies) {
        std::shared_ptr<ISplitFamily> fam;
        if (name == "view_depth") {
            // Band default: the same step count the main evaluation uses.
            const std::uint32_t steps = config.extraViewDepthSteps != 0 ? config.extraViewDepthSteps
                                        : denseRange                    ? 64u
                                                                        : EvaluatorConfig{}.viewDepthSteps;
            auto vd = std::make_shared<ViewDepthFamily>(
                steps, denseRange ? ViewDepthRange::CameraToFar : ViewDepthRange::Band);
            viewDepthToken = ViewDepthFamilyToken(*vd);
            fam = vd;
        }
        else if (name == "camera_frame") fam = std::make_shared<CameraFrameFamily>();
        else if (name == "free_oriented") fam = std::make_shared<FreeOrientedFamily>();
        else if (name == "pca") fam = std::make_shared<PcaFamily>();
        else return fail("unknown split family '" + name + "' (expected view_depth, camera_frame, free_oriented, pca)");
        if (!extraReg.Register(fam)) return fail("split family '" + name + "' given twice");
    }
    if (extraReg.Count() > 0 && config.resume) {
        return fail("extra split families cannot be combined with --resume (PATH.nospfam is "
                    "written once, at the end of a full run)");
    }
    const bool withFamilies = extraReg.Count() > 0;

    EvaluatorConfig evalCfg{};
    evalCfg.stepCount = config.gridSteps;
    evalCfg.rayGridResolution = config.rayGrid;
    evalCfg.aspectRatio = config.aspectRatio;

    // --- Provenance sidecar (bunny-ground-truth-dataset) --------------------
    // Identity of the scored geometry + every effective parameter. Written
    // now with complete=false (so a crashed run still says what it was) and
    // again at final close. A resumed run must describe the SAME collection.
    const std::filesystem::path provPath = ProvenancePathFor(outPath);
    DatasetProvenance prov;
    prov.tool = config.tool;
    prov.buildGitCommit = config.buildGitCommit;
    prov.sceneSource = config.meshPath.empty() ? "in-memory" : "file";
    prov.meshPath = config.meshPath;
    prov.meshSha256 = config.meshSha256;
    prov.sceneGeometrySha256 = ComputeSha256Hex(std::span<const std::uint8_t>(
        reinterpret_cast<const std::uint8_t*>(scene.data()), scene.size_bytes()));
    prov.triangleCount = static_cast<std::uint32_t>(scene.size());
    prov.sceneBounds = bounds;
    prov.orbitViewCount = config.orbitPath == "poses_file" ? totalViews : config.viewCount;
    prov.orbitRadiusRequested = config.orbitRadius;
    // Fixed mode: every pose shares one radius, recorded as-is. Multi-distance
    // modes have no single "effective radius" -- 0 here signals "see radius_*
    // fields below" (radius_mode discriminates; never silently misleading).
    prov.orbitRadiusEffective = (params.radiusMode == camera::RadiusMode::Fixed)
                                    ? poses.front().radius
                                    : 0.0f;
    prov.orbitFovyDeg = params.fovyDeg;
    prov.orbitRelaxSteps = params.relaxSteps;
    prov.orbitRelaxSeed = params.relaxSeed;
    prov.orbitElevMinDeg = params.elevMinDeg;
    prov.orbitElevMaxDeg = params.elevMaxDeg;
    prov.seed = config.seed;
    switch (params.radiusMode) {
        case camera::RadiusMode::Fixed: prov.radiusMode = "fixed"; break;
        case camera::RadiusMode::Shells: prov.radiusMode = "shells"; break;
        case camera::RadiusMode::LogUniform: prov.radiusMode = "log_uniform"; break;
    }
    prov.radiusAbsolute = params.radiusAbsolute;
    // v3 camera conventions: the facts of this collector today (owner decision
    // 2026-10-15: direction_yaw_pitch unless roll != 0; no roll exists yet).
    prov.poseQuatConvention =
        camera::PoseQuatConventionName(camera::PoseQuatConvention::DirectionYawPitch);
    prov.orbitPathKind = config.orbitPath;
    prov.orbitPathParams = pathParams;
    prov.orbitMinNnDegRaw = static_cast<float>(minNnRaw);
    prov.orbitMinNnDegRelaxed = static_cast<float>(minNnRelaxed);
    prov.splitFamilies = "axis,view_depth";
    for (const std::string& name : config.extraFamilies) {
        prov.splitFamilies += "," + (name == "view_depth" ? viewDepthToken : name);
    }
    prov.orbitRollDeg = 0.0f;
    prov.orbitTargetOffsetFrac = 0.0f;
    prov.orbitTargetBearingDeg = 0.0f;
    prov.orbitUpMode = "world_pole_safe";
    prov.fovyProtocol = (config.orbitRadius > 0.0f) ? "fixed_radius" : "refit_radius";
    {
        std::string csv;
        for (std::size_t i = 0; i < params.radiusScales.size(); ++i) {
            if (i) csv += ",";
            char buf[32];
            std::snprintf(buf, sizeof(buf), "%.9g", double(params.radiusScales[i]));
            csv += buf;
        }
        prov.radiusScalesCsv = csv;
    }
    prov.radiusMin = params.radiusMin;
    prov.radiusMax = params.radiusMax;
    prov.radiusSeedValue = params.radiusSeed;
    prov.gridSteps = config.gridSteps;
    prov.rayGrid = config.rayGrid;
    prov.aspectRatio = config.aspectRatio;
    prov.viewDepthSteps = evalCfg.viewDepthSteps;
    prov.minTriangleRatio = evalCfg.minTriangleRatio;
    prov.ct = evalCfg.ct;
    prov.ci = evalCfg.ci;
    prov.schemaVersion = kDatasetSchemaVersion;
    prov.recordSize = static_cast<std::uint32_t>(sizeof(DatasetRecord));

    if (startView > 0) {
        DatasetProvenance prior;
        std::string perr;
        if (!ReadProvenance(provPath, prior, &perr)) {
            return fail("resume: provenance sidecar missing or unreadable (" + perr +
                        "); cannot prove the checkpointed records came from this scene");
        }
        std::string why;
        if (!SameCollectionRun(prior, prov, &why)) {
            return fail("resume: mesh or config differs from the checkpointed run: " + why);
        }
    } else {
        std::string perr;
        if (!WriteProvenance(provPath, prov, &perr)) {
            return fail("cannot write provenance sidecar: " + perr);
        }
    }
    auto finalizeProvenance = [&](std::uint32_t count, std::uint32_t crc) -> bool {
        prov.complete = true;
        prov.recordCount = count;
        prov.payloadCrc32 = crc;
        return WriteProvenance(provPath, prov, nullptr);
    };

    // --- Output stream: append (resume) or create (fresh) ------------------
    std::ofstream out;
    if (startView == 0) {
        out.open(outPath, std::ios::binary | std::ios::trunc);
        if (!out) return fail("cannot open output file for writing: " + outPath.string());
        // Placeholder header so a mid-run crash still leaves a magic-valid file.
        DatasetHeader hdr{};
        hdr.recordCount = 0;
        hdr.recordSize = static_cast<std::uint32_t>(sizeof(DatasetRecord));
        hdr.payloadCrc32 = 0;
        out.write(reinterpret_cast<const char*>(&hdr), sizeof(hdr));
        if (!out.good()) return fail("cannot write dataset header");
    } else {
        out.open(outPath, std::ios::binary | std::ios::app);
        if (!out) return fail("cannot reopen output file for appending: " + outPath.string());
    }

    // --- Finalize-only fast path (resume of a completed run) ---------------
    if (startView >= totalViews) {
        out.close();
        if (!PatchHeader(outPath, totalViews, resumeCrc)) {
            return fail("failed to finalize dataset header");
        }
        if (!WriteSidecar(ckPath, totalViews - 1, totalViews, resumeCrc)) {
            return fail("failed to write final checkpoint sidecar");
        }
        if (!finalizeProvenance(totalViews, resumeCrc)) {
            return fail("failed to finalize provenance sidecar");
        }
        stats.recordsWritten = totalViews;
        stats.viewsSkipped = startView;
        stats.crc32 = resumeCrc;
        stats.elapsedMs =
            std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
        return stats;
    }

    // --- Worker pool (plan §4.1): atomic claim, per-worker arenas ---------
    const std::uint32_t remaining = totalViews - startView;
    std::uint32_t threadCount = config.threadCount;
    if (threadCount == 0) threadCount = std::thread::hardware_concurrency();
    if (threadCount == 0) threadCount = 1;
    if (threadCount > remaining) threadCount = remaining;

    std::vector<DatasetRecord> slots(totalViews);
    std::vector<std::atomic<std::uint8_t>> states(totalViews);
    for (auto& st : states) st.store(0, std::memory_order_relaxed);

    std::atomic<std::uint32_t> claim{startView};
    std::atomic<bool> aborted{false};
    std::mutex errMutex;
    std::string workerError;

    std::vector<ViewFamilyRecord> familyViews(withFamilies ? totalViews : 0);

    auto worker = [&]() {
        // Per-worker scratch: allocated ONCE, reused for every claimed view
        // (zero-alloc-per-view pattern, profiler rules L1-L4).
        PoseEvalScratch scratch;
        scratch.rays.reserve(128 * 128);
        scratch.indices.resize(scene.size());
        scratch.arena.Reserve(static_cast<std::uint32_t>(scene.size()));
        std::vector<Ray>& rays = scratch.rays;
        std::vector<RayHit>& hits = scratch.hits;
        std::vector<std::uint32_t>& indices = scratch.indices;
        BuildArena& arena = scratch.arena;

        try {
            while (!aborted.load(std::memory_order_relaxed)) {
                const std::uint32_t idx = claim.fetch_add(1, std::memory_order_relaxed);
                if (idx >= totalViews) break;

                const camera::OrbitPose& pose = poses[idx];

                DatasetRecord rec{};
                float sahCost = 0.0f;
                std::string evalErr;
                if (!EvaluatePoseForDataset(scene, pose, idx, bounds, config.rayGrid, config.aspectRatio, evalCfg,
                                            scratch, rec, sahCost, evalErr)) {
                    throw std::runtime_error(evalErr);
                }

                if (withFamilies) {
                    // Same cached rays, same scorer, same SAH baseline as the
                    // main record; each view slot is written by one worker only.
                    hits.assign(rays.size(), RayHit{});
                    const std::vector<FamilyResult> fams = OptimalSliceEvaluator::EvaluateFamilies(
                        scene, pose.camera, bounds, rays, hits, indices, arena, evalCfg, extraReg,
                        sahCost);
                    ViewFamilyRecord& vf = familyViews[idx];
                    vf.viewId = idx;
                    vf.entries.reserve(fams.size());
                    for (const FamilyResult& fr : fams) {
                        ViewFamilyRecord::Entry e;
                        e.familyId = fr.familyId;
                        e.costs = fr.costs;
                        for (int k = 0; k < 4; ++k) e.summary.bestParams[k] = fr.bestParams[std::size_t(k)];
                        e.summary.bestIndex = fr.bestIndex;
                        e.summary.bestCost = fr.bestCost;
                        e.summary.headroomPct = fr.headroomPct;
                        e.summary.degenerateCount = fr.degenerateCount;
                        e.summary.valid = fr.valid ? 1u : 0u;
                        vf.entries.push_back(std::move(e));
                    }
                }

                slots[idx] = rec;
                states[idx].store(1, std::memory_order_release);
            }
        } catch (const std::exception& e) {
            {
                std::lock_guard<std::mutex> lock(errMutex);
                if (workerError.empty()) workerError = e.what();
            }
            aborted.store(true, std::memory_order_release);
        } catch (...) {
            {
                std::lock_guard<std::mutex> lock(errMutex);
                if (workerError.empty()) workerError = "unknown worker exception";
            }
            aborted.store(true, std::memory_order_release);
        }
    };

    std::vector<std::jthread> pool;
    pool.reserve(threadCount);
    for (std::uint32_t i = 0; i < threadCount; ++i) pool.emplace_back(worker);

    // --- Ordered writer (plan §4.2): ascending viewId, state-array spin ---
    std::uint32_t crc = startView > 0 ? resumeCrc : 0;
    std::uint32_t written = startView;
    std::uint32_t writtenThisRun = 0;
    const std::uint32_t totalThisRun = remaining;
    double headroomSum = 0.0;
    const auto writerStart = Clock::now();

    while (written < totalViews) {
        if (aborted.load(std::memory_order_acquire)) {
            out.close();
            std::string msg;
            {
                std::lock_guard<std::mutex> lock(errMutex);
                msg = workerError;
            }
            if (msg.empty()) msg = "evaluation worker aborted";
            return fail("worker failed at view " + std::to_string(written) + ": " + msg);
        }

        const std::uint8_t st = states[written].load(std::memory_order_acquire);
        if (st == 0) {
            std::this_thread::sleep_for(std::chrono::microseconds(100));
            continue;
        }
        if (st == 2) { // belt & braces; worker stores its message first
            out.close();
            std::string msg;
            {
                std::lock_guard<std::mutex> lock(errMutex);
                msg = workerError;
            }
            if (msg.empty()) msg = "evaluation failed";
            return fail("worker failed at view " + std::to_string(written) + ": " + msg);
        }

        const DatasetRecord& rec = slots[written];
        out.write(reinterpret_cast<const char*>(&rec), sizeof(rec));
        if (!out.good()) {
            aborted.store(true, std::memory_order_release); // unblock workers
            out.close();
            return fail("I/O error writing record " + std::to_string(written));
        }
        crc = ComputeCRC32(&rec, sizeof(rec), crc);
        headroomSum += double(rec.headroomPct);

        ++written;
        ++writtenThisRun;

        // Checkpoint every `checkpointEvery` contiguous records (plan §4.3).
        if (config.checkpointEvery > 0 && (writtenThisRun % config.checkpointEvery == 0)) {
            out.flush();
            if (!out.good()) {
                aborted.store(true, std::memory_order_release);
                out.close();
                return fail("I/O error flushing checkpoint at view " + std::to_string(written));
            }
            if (!WriteSidecar(ckPath, written - 1, written, crc)) {
                aborted.store(true, std::memory_order_release);
                out.close();
                return fail("cannot write checkpoint sidecar at view " + std::to_string(written));
            }
        }

        if (progress) progress(writtenThisRun, totalThisRun);

        // Telemetry every 16 views and at completion (plan §4.4, writer-only).
        if ((writtenThisRun % 16 == 0) || (written == totalViews)) {
            const double elapsedSec = std::chrono::duration<double>(Clock::now() - writerStart).count();
            const double rate = (elapsedSec > 1e-9) ? double(writtenThisRun) / elapsedSec : 0.0;
            const double remain = double(totalViews - written);
            const double eta = (rate > 1e-9) ? remain / rate : 0.0;
            const double meanHeadroom =
                (writtenThisRun > 0) ? headroomSum / double(writtenThisRun) : 0.0;
            std::fprintf(stderr,
                         "[datagen] %u/%u views, %.1f views/s, ETA %.0fs, mean headroom %.1f%%\n",
                         written, totalViews, rate, eta, meanHeadroom);
        }
    }

    out.close();

    // --- Finalize: header patch + sidecar (plan §4.3 final close) ----------
    if (!PatchHeader(outPath, totalViews, crc)) {
        return fail("failed to finalize dataset header");
    }
    if (!WriteSidecar(ckPath, totalViews - 1, totalViews, crc)) {
        return fail("failed to write final checkpoint sidecar");
    }
    if (!finalizeProvenance(totalViews, crc)) {
        return fail("failed to finalize provenance sidecar");
    }
    if (withFamilies) {
        // PATH.nospfam: one descriptor per extra family, one record per view in
        // viewId order (= dataset record order). The free-oriented angle
        // diagnostics are not stored: they are a pure function of the best
        // normal index (bestParams[0]) and the record's camera pose.
        std::vector<FamilyDescriptorRecord> descriptors;
        for (const auto& fam : extraReg.Families()) {
            FamilyDescriptorRecord d{};
            d.familyId = fam->Id();
            std::strncpy(d.name, fam->Name(), sizeof(d.name) - 1);
            d.candidateCount = fam->CandidateCount();
            descriptors.push_back(d);
        }
        std::string ferr;
        if (!FamilyDatasetFile::Write(std::filesystem::path(outPath.string() + ".nospfam"), descriptors,
                                      familyViews, ferr)) {
            return fail("failed to write split-family sidecar: " + ferr);
        }
    }

    stats.ok = true;
    stats.viewsCompleted = writtenThisRun;
    stats.viewsSkipped = startView;
    stats.recordsWritten = totalViews;
    stats.crc32 = crc;
    stats.elapsedMs =
        std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
    return stats;
}

} // namespace nosp::spatial
