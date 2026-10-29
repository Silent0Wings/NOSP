#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/camera/CameraQuaternion.hpp"
#include "nosp/camera/OrbitTrajectory.hpp"
#include "nosp/spatial/FamilyDatasetSchema.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"

#include <algorithm>
#include <array>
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


/// Record for an orbit pose. A rolled pose (rollDeg != 0) is written with the
/// basis quaternion, because the direction yaw/pitch form ignores `camera.up`
/// and would alias different rolls onto identical 7D features (plan
/// orbit-target-fov-roll-sweeps 1.4.1; provenance pose_quat_convention "basis").
/// Every unrolled pose keeps the frozen direction_yaw_pitch bytes.
CameraPoseRecord MakePoseRecordFor(const camera::OrbitPose& pose, std::uint32_t id) {
    return camera::MakePoseRecordWith(pose.camera, id,
                                      pose.rollDeg != 0.0f ? camera::PoseQuatConvention::Basis
                                                           : camera::PoseQuatConvention::DirectionYawPitch);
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

// --- Hierarchical sidecar (hierarchical-collector-integration, --hier) -------
// PATH.hier.journal is the resume state of PATH.hier: one block per view, appended
// by the ordered writer in ascending viewId, so a resumed run never re-labels a
// checkpointed view. Block = HierJournalViewHeader, then nodeCount x
// (HierJournalNode followed by costCount floats). Finalize decodes the journal into
// HierarchicalExportView and hands the whole list to HierarchicalDatasetFile::Write,
// the one NOSPHIE serializer, so PATH.hier holds the exporter's own bytes.
// PATH.hier.ckpt (32 bytes) is written at the flat checkpoint cadence, right AFTER
// the flat PATH.ckpt, so it never runs ahead of the flat checkpoint.
// Memory: a view's block lives from labelling until the writer appends it; finalize
// holds the decoded views (about 65 MB for a 6,144-view bunny orbit).

constexpr std::uint32_t kHierCheckpointMagic = 0x504B4348u; // 'HCKP'

#pragma pack(push, 1)
/// PATH.hier.ckpt: 32 bytes.
struct HierCheckpointSidecar {
    std::uint32_t magic;        ///< kHierCheckpointMagic
    std::uint32_t lastViewId;   ///< highest viewId whose journal block is checkpointed
    std::uint32_t viewsWritten; ///< == lastViewId + 1
    std::uint32_t nodesWritten; ///< node records in the journal up to journalBytes
    std::uint64_t journalBytes; ///< exact journal length at this checkpoint
    std::uint32_t crc32;        ///< CRC32 over exactly journalBytes
    std::uint32_t maxDepth;     ///< --hier-max-depth of the run (a change is refused)
};
/// Journal block header, one per view (52 bytes).
struct HierJournalViewHeader {
    std::uint32_t viewId;
    std::uint32_t nodeCount;
    std::uint32_t appliedDepth;
    float footprint;
    CameraPoseRecord pose;
};
/// Journal node: the LabelNode fields NOSPHIE v1 serializes, plus the cost count.
struct HierJournalNode {
    float boxMin[3];
    float boxMax[3];
    std::uint32_t depth;
    std::uint32_t parent;
    std::uint32_t child[2];
    std::int32_t axis;
    float t;
    float cost;
    float sahCost;
    float headroomPct;
    std::uint8_t nearTie;
    std::uint8_t isLeaf;
    std::uint16_t reserved16;
    std::uint32_t triCount;
    std::uint32_t rayCount;
    std::uint32_t costCount;    ///< 0 (no split scored here) or kCandidateCount
};
#pragma pack(pop)
static_assert(sizeof(HierCheckpointSidecar) == 32, "HierCheckpointSidecar must be 32 bytes.");
static_assert(sizeof(HierJournalViewHeader) == 52, "HierJournalViewHeader must be 52 bytes.");

/// One view's journal block as its worker encoded it, awaiting the ordered writer.
struct HierSlot {
    std::vector<char> block;
    std::uint32_t nodeCount = 0;
};

/// Encodes one view's label as its journal block (worker thread; pure).
[[nodiscard]] std::vector<char> EncodeHierBlock(std::uint32_t viewId, const CameraPoseRecord& pose,
                                                const HierarchicalLabel& label) {
    HierJournalViewHeader vh{};
    vh.viewId = viewId;
    vh.nodeCount = static_cast<std::uint32_t>(label.nodes.size());
    vh.appliedDepth = label.appliedDepth;
    vh.footprint = label.footprint;
    vh.pose = pose;

    std::size_t bytes = sizeof(vh);
    for (const LabelNode& node : label.nodes) {
        bytes += sizeof(HierJournalNode) + node.costVector.size() * sizeof(float);
    }
    std::vector<char> out(bytes);
    char* dst = out.data();
    std::memcpy(dst, &vh, sizeof(vh));
    dst += sizeof(vh);
    for (const LabelNode& node : label.nodes) {
        HierJournalNode jn{};
        jn.boxMin[0] = node.bounds.min.x;
        jn.boxMin[1] = node.bounds.min.y;
        jn.boxMin[2] = node.bounds.min.z;
        jn.boxMax[0] = node.bounds.max.x;
        jn.boxMax[1] = node.bounds.max.y;
        jn.boxMax[2] = node.bounds.max.z;
        jn.depth = node.depth;
        jn.parent = node.parent;
        jn.child[0] = node.child[0];
        jn.child[1] = node.child[1];
        jn.axis = node.axis;
        jn.t = node.t;
        jn.cost = node.cost;
        jn.sahCost = node.sahCost;
        jn.headroomPct = node.headroomPct;
        jn.nearTie = static_cast<std::uint8_t>(node.nearTie ? 1u : 0u);
        jn.isLeaf = static_cast<std::uint8_t>(node.isLeaf ? 1u : 0u);
        jn.triCount = node.triCount;
        jn.rayCount = node.rayCount;
        jn.costCount = static_cast<std::uint32_t>(node.costVector.size());
        std::memcpy(dst, &jn, sizeof(jn));
        dst += sizeof(jn);
        if (!node.costVector.empty()) {
            std::memcpy(dst, node.costVector.data(), node.costVector.size() * sizeof(float));
            dst += node.costVector.size() * sizeof(float);
        }
    }
    return out;
}

/// Decodes a whole journal (exactly `expectedViews` blocks, ascending viewId,
/// `expectedNodes` node records in total) into export views. False + err on any
/// structural problem.
[[nodiscard]] bool DecodeHierJournal(const std::vector<char>& bytes, std::uint32_t expectedViews,
                                     std::uint64_t expectedNodes, std::vector<HierarchicalExportView>& out,
                                     std::string& err) {
    out.clear();
    out.reserve(expectedViews);
    std::size_t pos = 0;
    std::uint64_t nodesSeen = 0;
    const auto left = [&]() { return bytes.size() - pos; };
    for (std::uint32_t v = 0; v < expectedViews; ++v) {
        if (left() < sizeof(HierJournalViewHeader)) {
            err = "hierarchical journal ends inside the header of view " + std::to_string(v);
            return false;
        }
        HierJournalViewHeader vh{};
        std::memcpy(&vh, bytes.data() + pos, sizeof(vh));
        pos += sizeof(vh);
        if (vh.viewId != v) {
            err = "hierarchical journal out of order: expected view " + std::to_string(v) + ", found " +
                  std::to_string(vh.viewId);
            return false;
        }
        if (vh.nodeCount > left() / sizeof(HierJournalNode)) {
            err = "hierarchical journal is truncated inside view " + std::to_string(v);
            return false;
        }
        HierarchicalExportView view{};
        view.pose = vh.pose;
        view.label.valid = true;
        view.label.appliedDepth = vh.appliedDepth;
        view.label.footprint = vh.footprint;
        view.label.nodes.reserve(vh.nodeCount);
        for (std::uint32_t k = 0; k < vh.nodeCount; ++k) {
            if (left() < sizeof(HierJournalNode)) {
                err = "hierarchical journal is truncated inside view " + std::to_string(v);
                return false;
            }
            HierJournalNode jn{};
            std::memcpy(&jn, bytes.data() + pos, sizeof(jn));
            pos += sizeof(jn);
            if (jn.costCount != 0 && jn.costCount != kCandidateCount) {
                err = "hierarchical journal node has " + std::to_string(jn.costCount) + " costs at view " +
                      std::to_string(v) + " (expected 0 or " + std::to_string(kCandidateCount) + ")";
                return false;
            }
            const std::size_t costBytes = std::size_t(jn.costCount) * sizeof(float);
            if (left() < costBytes) {
                err = "hierarchical journal is truncated inside view " + std::to_string(v);
                return false;
            }
            LabelNode node{};
            node.bounds = { { jn.boxMin[0], jn.boxMin[1], jn.boxMin[2] },
                            { jn.boxMax[0], jn.boxMax[1], jn.boxMax[2] } };
            node.depth = jn.depth;
            node.parent = jn.parent;
            node.child[0] = jn.child[0];
            node.child[1] = jn.child[1];
            node.axis = jn.axis;
            node.t = jn.t;
            node.cost = jn.cost;
            node.sahCost = jn.sahCost;
            node.headroomPct = jn.headroomPct;
            node.nearTie = jn.nearTie != 0;
            node.isLeaf = jn.isLeaf != 0;
            node.triCount = jn.triCount;
            node.rayCount = jn.rayCount;
            node.costVector.resize(jn.costCount);
            if (costBytes > 0) std::memcpy(node.costVector.data(), bytes.data() + pos, costBytes);
            pos += costBytes;
            view.label.nodes.push_back(std::move(node));
            ++nodesSeen;
        }
        out.push_back(std::move(view));
    }
    if (pos != bytes.size()) {
        err = "hierarchical journal has trailing bytes after view " + std::to_string(expectedViews - 1);
        return false;
    }
    if (nodesSeen != expectedNodes) {
        err = "hierarchical journal holds " + std::to_string(nodesSeen) + " nodes; the run expects " +
              std::to_string(expectedNodes);
        return false;
    }
    return true;
}

/// Atomic-enough checkpoint replace: write PATH.tmp, then rename over PATH.
[[nodiscard]] bool WriteHierCheckpoint(const std::filesystem::path& path, const HierCheckpointSidecar& ck) {
    const std::filesystem::path tmp(path.string() + ".tmp");
    {
        std::ofstream out(tmp, std::ios::binary | std::ios::trunc);
        if (!out) return false;
        out.write(reinterpret_cast<const char*>(&ck), sizeof(ck));
        out.flush();
        if (!out.good()) return false;
    }
    std::error_code ec;
    std::filesystem::rename(tmp, path, ec); // replaces the previous checkpoint
    return !ec;
}

/// CRC32 over the first `byteCount` bytes of a file (chunked).
[[nodiscard]] bool CrcFilePrefix(const std::filesystem::path& path, std::uint64_t byteCount,
                                 std::uint32_t& outCrc) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    std::vector<char> buf(64 * 1024);
    std::uint64_t remaining = byteCount;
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

[[nodiscard]] bool SameBits(float a, float b) {
    return std::memcmp(&a, &b, sizeof(float)) == 0;
}

/// Root parity gate (Stage 3 item 3): the tree root is scored on the same rays,
/// camera and evaluator config as the flat record, so it must agree with it bit for
/// bit. nullptr when it does, else the first field that differs.
[[nodiscard]] const char* RootParityMismatch(const LabelNode& root, const DatasetRecord& rec) {
    if (static_cast<std::uint32_t>(root.axis) != rec.bestAxis) return "bestAxis";
    if (!SameBits(root.t, rec.bestT)) return "bestT";
    if (!SameBits(root.cost, rec.bestCost)) return "bestCost";
    if (!SameBits(root.sahCost, rec.sahCost)) return "sahCost";
    if ((root.nearTie ? 1u : 0u) != rec.nearTie) return "nearTie";
    if (root.costVector.size() != kCandidateCount ||
        std::memcmp(root.costVector.data(), rec.costVector, kCandidateCount * sizeof(float)) != 0) {
        return "costVector";
    }
    return nullptr;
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
    rec.pose = MakePoseRecordFor(pose, idx);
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

namespace {

/// The scatter-orbit parameters of a collection config (shared by GeneratePoses
/// and the provenance Collect records).
camera::OrbitParams OrbitParamsFor(const DatasetGenConfig& config, const BoundingBox& bounds) {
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
    params.rollDeg = config.rollDeg;
    params.targetOffsetFrac = config.targetOffsetFrac;
    params.targetBearingDeg = config.targetBearingDeg;
    // fovy protocol P1 ("fixed_radius"): keep the radius AutoRadius(45 deg) gives,
    // whatever fovy is. Resolved to absolute world units here so OrbitRig (which
    // would refit to params.fovyDeg) sees the same radii. A no-op at fovy = 45
    // and for Refit (the default), so existing datasets are untouched.
    if (config.fitMode == FitMode::FixedRadius && config.fovyDeg != 45.0f && !params.radiusAbsolute) {
        const float r45 = camera::OrbitRig::AutoRadius(bounds, 45.0f, params.fitMargin);
        switch (params.radiusMode) {
            case camera::RadiusMode::Fixed:
                if (params.radius <= 0.0f) params.radius = r45;
                break;
            case camera::RadiusMode::Shells:
                for (float& sc : params.radiusScales) sc *= r45;
                params.radiusAbsolute = true;
                break;
            case camera::RadiusMode::LogUniform:
                params.radiusMin *= r45;
                params.radiusMax *= r45;
                params.radiusAbsolute = true;
                break;
        }
    }
    return params;
}

/// Refuses a pan/roll configuration whose frustum contains NO triangle centroid
/// on more than 5 % of the poses (orbit-target-fov-roll-sweeps 2.1: the
/// framing fraction phi = 0). The full phi (fraction of centroids inside) is an
/// audit-side quantity; phi == 0 is cheap here because the scan exits at the
/// first centroid found inside, so a healthy pose costs a handful of tests.
bool CheckFramingNotLost(std::span<const Triangle> scene, const std::vector<camera::OrbitPose>& poses,
                         const DatasetGenConfig& config, std::string& err) {
    using V3 = std::array<double, 3>;
    if (poses.empty() || scene.empty()) return true;
    constexpr double kDegToRad = 3.14159265358979323846 / 180.0;
    const double tanHalf = std::tan(double(config.fovyDeg) * kDegToRad * 0.5);
    const double tanHalfX = tanHalf * double(config.aspectRatio);
    auto norm = [](V3 v) {
        const double l = std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
        return l > 0.0 ? V3{ v[0] / l, v[1] / l, v[2] / l } : v;
    };
    auto cross = [](const V3& a, const V3& b) {
        return V3{ a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0] };
    };
    std::size_t lost = 0;
    for (const camera::OrbitPose& pose : poses) {
        const Camera3D& cam = pose.camera;
        const V3 f = norm(V3{ double(cam.target.x) - cam.position.x, double(cam.target.y) - cam.position.y,
                              double(cam.target.z) - cam.position.z });
        const V3 r = norm(cross(f, V3{ double(cam.up.x), double(cam.up.y), double(cam.up.z) }));
        const V3 u = cross(r, f);
        bool anyInside = false;
        for (const Triangle& t : scene) {
            const double cx = (double(t.v0.x) + t.v1.x + t.v2.x) / 3.0 - cam.position.x;
            const double cy = (double(t.v0.y) + t.v1.y + t.v2.y) / 3.0 - cam.position.y;
            const double cz = (double(t.v0.z) + t.v1.z + t.v2.z) / 3.0 - cam.position.z;
            const double depth = cx * f[0] + cy * f[1] + cz * f[2];
            if (depth <= 0.0) continue;
            const double x = cx * r[0] + cy * r[1] + cz * r[2];
            const double y = cx * u[0] + cy * u[1] + cz * u[2];
            if (std::abs(x) <= depth * tanHalfX && std::abs(y) <= depth * tanHalf) { anyInside = true; break; }
        }
        if (!anyInside) ++lost;
    }
    const double frac = double(lost) / double(poses.size());
    if (frac > 0.05) {
        char buf[256];
        std::snprintf(buf, sizeof(buf),
                      "target offset delta=%.6g (bearing %.6g deg) leaves no triangle in the frustum on "
                      "%.1f %% of the poses (limit 5 %%); refusing, never clamping",
                      double(config.targetOffsetFrac), double(config.targetBearingDeg), 100.0 * frac);
        err = buf;
        return false;
    }
    return true;
}

} // namespace

bool BatchDataCollector::GeneratePoses(const DatasetGenConfig& config, const BoundingBox& bounds,
                                       CollectorPoses& out, std::string& err) {
    const camera::OrbitParams params = OrbitParamsFor(config, bounds);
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
    if (isPath && (config.rollDeg != 0.0f || config.targetOffsetFrac != 0.0f)) {
        err = "--roll-deg / --target-offset apply to the scatter orbit only, not to --path / --poses";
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
        // Spacing is a property of the direction set: measure it on the unpanned,
        // unrolled poses (a pan moves `target` and would skew position - target).
        dirParams.rollDeg = 0.0f;
        dirParams.targetOffsetFrac = 0.0f;
        dirParams.targetBearingDeg = 0.0f;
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
    if (config.hierarchical && (config.hierMaxDepth < 1 || config.hierMaxDepth > 3)) {
        return fail("hier-max-depth must be in [1, 3]; got " + std::to_string(config.hierMaxDepth));
    }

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
    const camera::OrbitParams params = OrbitParamsFor(config, bounds);
    CollectorPoses generated;
    {
        std::string poseErr;
        if (!GeneratePoses(config, bounds, generated, poseErr)) return fail(poseErr);
        if (config.targetOffsetFrac != 0.0f || config.rollDeg != 0.0f) {
            std::string frameErr;
            if (!CheckFramingNotLost(scene, generated.poses, config, frameErr)) return fail(frameErr);
        }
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

    // --- Hierarchical sidecar resume state (hierarchical-collector-integration) --
    // The hier checkpoint may lag the flat one by one cadence (a crash between the
    // two sidecars), so the hier writer starts at hierStart <= startView. Views in
    // [hierStart, startView) are re-labelled hier-only: their flat records are on
    // disk already and are not rewritten. Resume trusts only the journal prefix that
    // the hier checkpoint's CRC covers.
    const std::filesystem::path hierPath(outPath.string() + ".hier");
    const std::filesystem::path hierCkPath(outPath.string() + ".hier.ckpt");
    const std::filesystem::path hierJournalPath(outPath.string() + ".hier.journal");
    const bool hierResumed = config.hierarchical && config.resume && startView > 0;
    std::uint32_t hierStart = 0;
    std::uint32_t hierCrcResume = 0;
    std::uint64_t hierBytesResume = 0;
    std::uint64_t hierNodesResume = 0;
    if (!config.hierarchical) {
        // A non-hier resume would extend PATH but leave PATH.hier describing the old prefix.
        if (config.resume && std::filesystem::exists(hierCkPath)) {
            return fail("resume: PATH.hier.ckpt exists but --hier is not given; resuming without it would "
                        "leave the hierarchical sidecar stale: pass --hier, or delete PATH.hier*");
        }
        if (!config.resume) {
            // A fresh flat run replaces PATH: a PATH.hier* left by an earlier --hier run
            // now describes another dataset (a later --hier --resume would accept it).
            std::error_code ec;
            std::filesystem::remove(hierPath, ec);
            std::filesystem::remove(hierCkPath, ec);
            std::filesystem::remove(hierJournalPath, ec);
        }
    } else if (hierResumed) {
        HierCheckpointSidecar hk{};
        {
            std::ifstream hkIn(hierCkPath, std::ios::binary);
            if (!hkIn) return fail("resume: hierarchical sidecar missing - rerun without --hier or start fresh");
            hkIn.read(reinterpret_cast<char*>(&hk), sizeof(hk));
            if (!hkIn.good() || hk.magic != kHierCheckpointMagic) {
                return fail("resume: corrupt or incompatible hierarchical checkpoint (PATH.hier.ckpt)");
            }
        }
        if (hk.viewsWritten != hk.lastViewId + 1u) {
            return fail("resume: hierarchical checkpoint record count inconsistent");
        }
        if (hk.maxDepth != config.hierMaxDepth) {
            return fail("resume: --hier-max-depth " + std::to_string(config.hierMaxDepth) +
                        " differs from the checkpointed run (" + std::to_string(hk.maxDepth) + ")");
        }
        if (hk.lastViewId >= startView) {
            return fail("resume: hierarchical checkpoint is ahead of the flat checkpoint; PATH.hier does not "
                        "belong to this dataset");
        }
        std::error_code ec;
        const bool journalPresent = std::filesystem::exists(hierJournalPath, ec);
        if (!journalPresent && startView >= totalViews && hk.viewsWritten == totalViews) {
            // Resume of a FINISHED run: finalize deleted the journal after writing
            // PATH.hier; the finalize-only fast path below re-validates PATH.hier.
            hierStart = totalViews;
            hierCrcResume = hk.crc32;
            hierBytesResume = hk.journalBytes;
            hierNodesResume = hk.nodesWritten;
        } else {
        const std::uintmax_t jsize = std::filesystem::file_size(hierJournalPath, ec);
        if (ec) return fail("resume: hierarchical sidecar missing - rerun without --hier or start fresh");
        if (jsize < hk.journalBytes) {
            return fail("resume: hierarchical journal truncated below its checkpoint");
        }
        if (jsize > hk.journalBytes) {
            // Uncheckpointed tail from an interrupted run: discard it.
            std::filesystem::resize_file(hierJournalPath, hk.journalBytes, ec);
            if (ec) return fail("resume: cannot trim the hierarchical journal tail: " + ec.message());
        }
        std::uint32_t jcrc = 0;
        if (!CrcFilePrefix(hierJournalPath, hk.journalBytes, jcrc)) {
            return fail("resume: failed to read the hierarchical journal");
        }
        if (jcrc != hk.crc32) {
            return fail("resume: CRC32 mismatch in the hierarchical journal (corrupt PATH.hier.journal)");
        }
        hierStart = hk.lastViewId + 1;
        hierCrcResume = hk.crc32;
        hierBytesResume = hk.journalBytes;
        hierNodesResume = hk.nodesWritten;
        }
    } else {
        // Fresh collection: discard hierarchical state left by an earlier run.
        std::error_code ec;
        std::filesystem::remove(hierCkPath, ec);
        std::filesystem::remove(hierJournalPath, ec);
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

    // The labeler's configuration, derived ONCE from the flat evaluator config
    // (plan Stage 1 item 3): same stepCount, ray grid resolution, aspect and ct/ci as
    // the flat record, which is what makes the root parity gate provable. Footprint
    // bands and minLeafTriangles stay at the header defaults.
    HierarchicalLabelerConfig hierCfg{};
    hierCfg.maxDepth = config.hierMaxDepth;
    hierCfg.evaluator = evalCfg;
    // The labeler overrides the evaluator ratio with its own (HierarchicalLabeler.cpp);
    // keep them equal so the root parity gate stays provable if the flat ratio changes.
    hierCfg.minTriangleRatio = evalCfg.minTriangleRatio;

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
    prov.orbitRadiusRequested = params.radius; // == config.orbitRadius unless fit_mode fixed_radius resolved it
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
    prov.poseQuatConvention = camera::PoseQuatConventionName(
        config.rollDeg != 0.0f ? camera::PoseQuatConvention::Basis
                               : camera::PoseQuatConvention::DirectionYawPitch);
    prov.orbitPathKind = config.orbitPath;
    prov.orbitPathParams = pathParams;
    prov.orbitMinNnDegRaw = static_cast<float>(minNnRaw);
    prov.orbitMinNnDegRelaxed = static_cast<float>(minNnRelaxed);
    prov.splitFamilies = "axis,view_depth";
    for (const std::string& name : config.extraFamilies) {
        prov.splitFamilies += "," + (name == "view_depth" ? viewDepthToken : name);
    }
    prov.orbitRollDeg = config.rollDeg;
    prov.orbitTargetOffsetFrac = config.targetOffsetFrac;
    prov.orbitTargetBearingDeg = config.targetBearingDeg;
    prov.orbitUpMode = "world_pole_safe";
    prov.fovyProtocol = (config.orbitRadius > 0.0f || config.fitMode == FitMode::FixedRadius)
                            ? "fixed_radius" : "refit_radius";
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

    // --- Hierarchical journal and finalize (opt-in) ------------------------
    std::ofstream hierJournal;
    std::uint32_t hierCrc = hierCrcResume;        // running CRC32 over the journal
    std::uint64_t hierJournalBytes = hierBytesResume;
    std::uint64_t hierNodes = hierNodesResume;
    // A finished run resumed (hierStart == totalViews) has no journal to extend:
    // opening one would recreate an empty file that finalize then rejects.
    if (config.hierarchical && hierStart < totalViews) {
        hierJournal.open(hierJournalPath, std::ios::binary | (hierResumed ? std::ios::app : std::ios::trunc));
        if (!hierJournal) return fail("cannot open hierarchical journal for writing: " + hierJournalPath.string());
    }
    // Hier-only views (resume between the checkpoints) start the claim; otherwise
    // the claim starts where the flat file ends, exactly as before.
    const std::uint32_t claimStart = config.hierarchical ? hierStart : startView;

    // Decodes the journal (or validates an already-finalized PATH.hier), writes
    // PATH.hier through HierarchicalDatasetFile::Write, reads it back with full
    // validation, then writes the final hier checkpoint and removes the journal.
    auto finalizeHier = [&](std::string& herr) -> bool {
        hierJournal.close();
        std::error_code ec;
        if (std::filesystem::exists(hierJournalPath, ec)) {
            std::vector<char> journal;
            {
                std::ifstream in(hierJournalPath, std::ios::binary | std::ios::ate);
                if (!in) {
                    herr = "cannot read the hierarchical journal: " + hierJournalPath.string();
                    return false;
                }
                const std::streamoff size = in.tellg();
                journal.resize(static_cast<std::size_t>(size));
                in.seekg(0);
                in.read(journal.data(), size);
                if (in.gcount() != size) {
                    herr = "short read of the hierarchical journal";
                    return false;
                }
            }
            if (static_cast<std::uint64_t>(journal.size()) != hierJournalBytes ||
                ComputeCRC32(journal.data(), journal.size()) != hierCrc) {
                herr = "hierarchical journal does not match its checkpoint (length or CRC32)";
                return false;
            }
            std::vector<HierarchicalExportView> views;
            if (!DecodeHierJournal(journal, totalViews, hierNodes, views, herr)) return false;
            journal.clear();
            journal.shrink_to_fit();
            std::string werr;
            if (!HierarchicalDatasetFile::Write(hierPath, views, evalCfg.ct, evalCfg.ci, &werr)) {
                herr = "cannot write " + hierPath.string() + ": " + werr;
                return false;
            }
        } else if (!std::filesystem::exists(hierPath, ec)) {
            herr = "hierarchical output and its journal are both missing (PATH.hier)";
            return false;
        }

        HierarchicalDatasetHeader hdr{};
        std::vector<HierarchicalExportView> back;
        std::string rerr;
        if (!HierarchicalDatasetFile::Read(hierPath, hdr, back, &rerr)) {
            herr = "PATH.hier failed read-back validation: " + rerr;
            return false;
        }
        back.clear();
        back.shrink_to_fit();
        if (hdr.viewCount != totalViews || hdr.nodeCount != hierNodes) {
            herr = "PATH.hier holds " + std::to_string(hdr.viewCount) + " views and " +
                   std::to_string(hdr.nodeCount) + " nodes; the run expects " + std::to_string(totalViews) +
                   " and " + std::to_string(hierNodes);
            return false;
        }
        stats.hierNodesWritten = hdr.nodeCount;
        stats.hierCrc32 = hdr.payloadCrc32;

        HierCheckpointSidecar hk{};
        hk.magic = kHierCheckpointMagic;
        hk.lastViewId = totalViews - 1;
        hk.viewsWritten = totalViews;
        hk.nodesWritten = hdr.nodeCount;
        hk.journalBytes = hierJournalBytes;
        hk.crc32 = hierCrc;
        hk.maxDepth = config.hierMaxDepth;
        if (!WriteHierCheckpoint(hierCkPath, hk)) {
            herr = "cannot write the final hierarchical checkpoint";
            return false;
        }
        std::filesystem::remove(hierJournalPath, ec);
        return true;
    };

    // --- Finalize-only fast path (resume of a completed run) ---------------
    if (claimStart >= totalViews) {
        out.close();
        if (config.hierarchical) {
            std::string herr;
            if (!finalizeHier(herr)) return fail(herr);
        }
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
    const std::uint32_t remaining = totalViews - claimStart;
    std::uint32_t threadCount = config.threadCount;
    if (threadCount == 0) threadCount = std::thread::hardware_concurrency();
    if (threadCount == 0) threadCount = 1;
    if (threadCount > remaining) threadCount = remaining;

    std::vector<DatasetRecord> slots(totalViews);
    std::vector<HierSlot> hierSlots(config.hierarchical ? totalViews : 0);
    std::atomic<std::uint32_t> hierRootDemoted{0};
    std::vector<std::atomic<std::uint8_t>> states(totalViews);
    for (auto& st : states) st.store(0, std::memory_order_relaxed);

    std::atomic<std::uint32_t> claim{claimStart};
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
                // Views in [claimStart, startView) are hier-only (resume between the two
                // checkpoints): their flat records are on disk, so only the cached ray grid
                // is rebuilt for the labeler.
                const bool flatHere = idx >= startView;

                DatasetRecord rec{};
                float sahCost = 0.0f;
                if (flatHere) {
                    std::string evalErr;
                    if (!EvaluatePoseForDataset(scene, pose, idx, bounds, config.rayGrid, config.aspectRatio,
                                                evalCfg, scratch, rec, sahCost, evalErr)) {
                        throw std::runtime_error(evalErr);
                    }
                } else {
                    rays.clear();
                    camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, config.rayGrid,
                                                                     config.aspectRatio, rays, 0);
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

                if (flatHere) slots[idx] = rec;

                if (config.hierarchical) {
                    // Same cached rays the flat record was scored on (the evaluator leaves
                    // `rays` unchanged), same camera, labeler config derived from evalCfg.
                    const HierarchicalLabel label =
                        HierarchicalLabeler::LabelViewpointWithCachedRays(scene, pose.camera, bounds, rays, hierCfg);
                    if (!label.valid || label.nodes.empty()) {
                        throw std::runtime_error("hierarchical labeler returned no tree for view " +
                                                 std::to_string(idx));
                    }
                    for (const LabelNode& node : label.nodes) {
                        if (!node.costVector.empty() && node.costVector.size() != kCandidateCount) {
                            throw std::runtime_error("hierarchical node cost vector has " +
                                                     std::to_string(node.costVector.size()) +
                                                     " entries at view " + std::to_string(idx));
                        }
                    }
                    const LabelNode& root = label.nodes.front();
                    if (root.axis < 0) {
                        // Degenerate-split guard demoted the root: counted and reported, not hidden.
                        hierRootDemoted.fetch_add(1, std::memory_order_relaxed);
                    } else if (flatHere) {
                        if (const char* field = RootParityMismatch(root, rec)) {
                            throw std::runtime_error("hierarchical root parity: view " + std::to_string(idx) +
                                                     " field " + field + " differs from the flat record");
                        }
                    }
                    hierSlots[idx].block = EncodeHierBlock(idx, MakePoseRecordFor(pose, idx), label);
                    hierSlots[idx].nodeCount = static_cast<std::uint32_t>(label.nodes.size());
                }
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
    std::uint32_t written = claimStart;
    std::uint32_t writtenThisRun = 0;
    const std::uint32_t totalThisRun = totalViews - startView; // flat records this run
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

        // Flat record (views >= startView), then this view's journal block. A hier-only
        // view (resume between the checkpoints) appends its block and nothing else.
        const bool flatHere = written >= startView;
        if (flatHere) {
            const DatasetRecord& rec = slots[written];
            out.write(reinterpret_cast<const char*>(&rec), sizeof(rec));
            if (!out.good()) {
                aborted.store(true, std::memory_order_release); // unblock workers
                out.close();
                return fail("I/O error writing record " + std::to_string(written));
            }
            crc = ComputeCRC32(&rec, sizeof(rec), crc);
            headroomSum += double(rec.headroomPct);
        }
        if (config.hierarchical) {
            HierSlot& hs = hierSlots[written];
            hierJournal.write(hs.block.data(), static_cast<std::streamsize>(hs.block.size()));
            if (!hierJournal.good()) {
                aborted.store(true, std::memory_order_release);
                out.close();
                return fail("I/O error writing the hierarchical journal at view " + std::to_string(written));
            }
            hierCrc = ComputeCRC32(hs.block.data(), hs.block.size(), hierCrc);
            hierJournalBytes += hs.block.size();
            hierNodes += hs.nodeCount;
            std::vector<char>().swap(hs.block); // the journal holds it now
        }

        ++written;
        if (flatHere) ++writtenThisRun;

        // Checkpoint every `checkpointEvery` flat records (plan §4.3). The hier checkpoint
        // is written right after the flat one, so it never runs ahead of PATH.ckpt.
        if (flatHere && config.checkpointEvery > 0 && (writtenThisRun % config.checkpointEvery == 0)) {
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
            if (config.hierarchical) {
                hierJournal.flush();
                if (!hierJournal.good()) {
                    aborted.store(true, std::memory_order_release);
                    out.close();
                    return fail("I/O error flushing the hierarchical journal at view " + std::to_string(written));
                }
                HierCheckpointSidecar hk{};
                hk.magic = kHierCheckpointMagic;
                hk.lastViewId = written - 1;
                hk.viewsWritten = written;
                hk.nodesWritten = static_cast<std::uint32_t>(hierNodes);
                hk.journalBytes = hierJournalBytes;
                hk.crc32 = hierCrc;
                hk.maxDepth = config.hierMaxDepth;
                if (!WriteHierCheckpoint(hierCkPath, hk)) {
                    aborted.store(true, std::memory_order_release);
                    out.close();
                    return fail("cannot write hierarchical checkpoint at view " + std::to_string(written));
                }
            }
        }

        if (flatHere && progress) progress(writtenThisRun, totalThisRun);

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
    if (config.hierarchical) {
        std::string herr;
        if (!finalizeHier(herr)) return fail("hierarchical sidecar: " + herr);
        stats.hierRootDemoted = hierRootDemoted.load(std::memory_order_relaxed);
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
