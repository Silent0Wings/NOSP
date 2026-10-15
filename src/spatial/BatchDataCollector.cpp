#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/camera/CameraQuaternion.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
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
    const auto poses = camera::OrbitRig::Generate(bounds, params);
    if (poses.empty()) {
        return fail("OrbitRig::Generate produced 0 poses (invalid orbit/radius configuration; "
                    "see stderr for the specific rejection)");
    }
    const std::uint32_t totalViews = static_cast<std::uint32_t>(poses.size());

    // Spacing telemetry (orbit-repulsion-relaxation, `spacing-telemetry-per-run`;
    // design_intent §2: "log min NN before and after; it must not decrease").
    // Measured on the shared DIRECTION set (the same params in Fixed mode), since
    // Shells mode repeats every direction once per shell and would report a min
    // spacing of 0 (`sampling-stats-shells-footgun`).
    {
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
        if (dirParams.relaxSteps > 0 && relaxed.minAngularSpacingDeg < raw.minAngularSpacingDeg) {
            char msg[256];
            std::snprintf(msg, sizeof(msg),
                          "orbit relaxation DECREASED the minimum nearest-neighbour spacing "
                          "(%.6f -> %.6f deg); refusing to collect (design_intent §2)",
                          raw.minAngularSpacingDeg, relaxed.minAngularSpacingDeg);
            return fail(msg);
        }
    }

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
    prov.orbitViewCount = config.viewCount;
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

    auto worker = [&]() {
        // Per-worker scratch: allocated ONCE, reused for every claimed view
        // (zero-alloc-per-view pattern, profiler rules L1-L4).
        std::vector<Ray> rays;
        rays.reserve(128 * 128);
        std::vector<RayHit> hits;
        std::vector<std::uint32_t> indices(scene.size());
        BuildArena arena;
        arena.Reserve(static_cast<std::uint32_t>(scene.size()));

        try {
            while (!aborted.load(std::memory_order_relaxed)) {
                const std::uint32_t idx = claim.fetch_add(1, std::memory_order_relaxed);
                if (idx >= totalViews) break;

                const camera::OrbitPose& pose = poses[idx];

                rays.clear();
                // Single unjittered grid policy (jitterSeed = 0): fixed seed 0 guarantees bit-identical
                // datasets. Measured on the bunny (.ignore/benchmark_results/jitter_label_stability.md,
                // 2026-10-14): the argmin label flips on 52-68 % of jitter seeds (almost all near-ties),
                // while the seed-0 winner's cost regret is p95 1.05-2.39 %, max 4.33 %. The frozen
                // decision thresholds did NOT support this policy (undecidable / failed); kept for
                // reproducibility pending the plan's mitigation-evaluation step.
                camera::ViewpointMetricProfiler::GenerateRayGrid(
                    pose.camera, config.rayGrid, config.aspectRatio, rays, 0);
                hits.assign(rays.size(), RayHit{});

                const EvaluationResult result = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
                    scene, pose.camera, bounds, rays, hits, indices, arena, evalCfg);

                if (result.costVector.size() != kCandidateCount) {
                    throw std::runtime_error("candidate cost vector size " +
                                             std::to_string(result.costVector.size()) +
                                             " != " + std::to_string(kCandidateCount));
                }

                DatasetRecord rec{};
                rec.pose = MakePoseRecord(pose.camera, idx);
                rec.bestAxis = static_cast<std::uint32_t>(result.bestSplit.axis);
                rec.bestT = result.bestSplit.offset;
                rec.bestCost = result.bestSplit.cost;
                rec.sahCost = result.sahCost;
                rec.headroomPct = result.headroomPct;
                rec.nearTie = result.nearTie ? 1u : 0u;
                std::memcpy(rec.costVector, result.costVector.data(),
                            kCandidateCount * sizeof(float));

                // View-aligned depth label (schema v2). Left at the record
                // defaults when the sweep found no valid candidate -- e.g. a
                // pose whose scene depth interval is degenerate, or one where
                // every candidate split failed the balance guard. Writing a
                // default-distance label in that case would teach the network
                // that "split at 0.5 / distance 0" was measured, so the
                // unlabelled state is kept distinguishable instead.
                if (result.viewDepthValid) {
                    rec.viewDepthBestT = result.viewDepthBestT;
                    rec.viewDepthBestDistance = result.viewDepthBestDistance;
                    rec.viewDepthHeadroomPct = result.viewDepthHeadroomPct;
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
