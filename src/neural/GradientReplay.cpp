#include "nosp/neural/GradientReplay.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/GradientSwitchIndex.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <memory>
#include <sstream>
#include <utility>

namespace nosp::neural {
namespace {

constexpr float kFovyDeg = 45.0f;
constexpr float kFitMargin = 1.15f; // OrbitParams default: the margin the records' shells were laid out with

GradientReplaySetup Refuse(GradientReplaySetup s, int code, std::string msg) {
    s.exitCode = code;
    s.error = std::move(msg);
    return s;
}

} // namespace

std::uint64_t RecordsMeshHash(std::span<const nosp::spatial::Triangle> tris) noexcept {
    const auto* bytes = reinterpret_cast<const unsigned char*>(tris.data());
    const std::size_t size = tris.size() * sizeof(nosp::spatial::Triangle);
    std::uint64_t hash = 1469598103934665603ull;
    for (std::size_t i = 0; i < size; ++i) {
        hash ^= bytes[i];
        hash *= 1099511628211ull;
    }
    return hash;
}

GradientReplaySetup PrepareGradientReplay(std::span<const nosp::spatial::Triangle> tris,
                                          const std::filesystem::path& recordsFile,
                                          spatial::GradientWorkload workload) {
    GradientReplaySetup s;
    s.workload = workload;

    LabelTable table(1, 1, 1, Vector3{ 0.0f, 0.0f, 0.0f });
    std::string err;
    if (!LoadLabelTableFromRecords(recordsFile, workload, table, s.info, err)) {
        return Refuse(std::move(s), 2, "records not usable: " + err);
    }
    if (s.info.cellCount != 1) {
        return Refuse(std::move(s), 4,
                      "records have " + std::to_string(s.info.cellCount) +
                          " cells; the gradient replay drives GradientSwitchIndex, which is whole-view (1 cell) only");
    }
    if (RecordsMeshHash(tris) != s.info.meshHash) {
        return Refuse(std::move(s), 4,
                      "records were labelled on a different mesh (mesh hash differs from the replay mesh); "
                      "pass the same --mesh the collection used");
    }

    s.bucket = spatial::PartitionerBucket::Build(tris, spatial::PartitionerBucket::DefaultSpecs(),
                                                 spatial::PartitionConfig{});
    const auto labels = s.bucket.Labels();
    const auto ids = s.bucket.EntrantIds();
    if (s.bucket.Size() == 0) {
        return Refuse(std::move(s), 4, "the default bucket has no exportable slot on this mesh");
    }
    bool match = labels.size() == s.info.slotLabels.size();
    for (std::size_t i = 0; match && i < labels.size(); ++i) {
        match = labels[i] == s.info.slotLabels[i] && ids[i] == s.info.slotEntrantIds[i];
    }
    if (!match) {
        std::string got, want;
        for (std::size_t i = 0; i < labels.size(); ++i) {
            got += (i ? "," : "") + labels[i] + "#" + std::to_string(ids[i]);
        }
        for (std::size_t i = 0; i < s.info.slotLabels.size(); ++i) {
            want += (i ? "," : "") + s.info.slotLabels[i] + "#" + std::to_string(s.info.slotEntrantIds[i]);
        }
        return Refuse(std::move(s), 4,
                      "slot-table mismatch: the default bucket is [" + got + "] but the records were labelled over [" +
                          want + "]; labels index into the slot table, refusing to route frames with it");
    }

    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const float autoR = camera::OrbitRig::AutoRadius(bounds, kFovyDeg, kFitMargin);
    for (const float scale : s.info.radiusScales) s.shellRadii.push_back(autoR * scale);

    s.referenceSlot = 0;
    for (std::uint16_t i = 0; i < labels.size(); ++i) {
        if (labels[i] == "flatbvh-sah-leaf8") {
            s.referenceSlot = i;
            break;
        }
    }
    s.table = std::move(table);
    std::ostringstream os;
    os << labels.size() << " slots: ";
    for (std::size_t i = 0; i < labels.size(); ++i) os << (i ? ", " : "") << labels[i];
    s.slotSummary = os.str();
    return s;
}

GradientReplayRun RunGradientReplay(std::span<const nosp::spatial::Triangle> tris, const ReplayConfig& cfg,
                                    const GradientReplaySetup& setup, const SwitchConfig& sw) {
    GradientReplayRun run;
    run.rows.reserve(cfg.frames);
    run.extra.reserve(cfg.frames);
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const Vector3 centre{ (bounds.min.x + bounds.max.x) * 0.5f, (bounds.min.y + bounds.max.y) * 0.5f,
                          (bounds.min.z + bounds.max.z) * 0.5f };

    spatial::GradientSwitchIndex index(setup.bucket, std::make_unique<LookupStructurePredictor>(setup.table), sw);
    const spatial::PartitionerBucket& bucket = index.Bucket();
    const bool ray = setup.workload == spatial::GradientWorkload::RayTraversal;

    std::vector<spatial::CountedScratch> rayScratch(bucket.Trees().size());
    std::vector<spatial::CullScratch> cullScratch(bucket.Trees().size());
    for (std::size_t s = 0; s < bucket.Trees().size(); ++s) {
        rayScratch[s].Reserve(bucket.Trees()[s]);
        cullScratch[s].Reserve(bucket.Trees()[s], bucket.ObjectBoxes().size());
    }
    std::vector<std::uint32_t> visible(bucket.ObjectBoxes().size(), 0u);
    std::vector<std::size_t> queried;
    std::vector<Ray> rays;
    std::vector<char> seen(bucket.Size(), 0);

    auto cost = [&](std::uint16_t slot, const Camera3D& cam) -> float {
        const spatial::CountedTree& tree = bucket.Trees()[slot];
        if (ray) {
            spatial::TraversalStats st{};
            for (const Ray& r : rays) {
                (void)spatial::TraverseCountedTree<true>(tree, tris, r, rayScratch[slot], &st);
            }
            return float(spatial::CompositeTraversalCost(st, setup.info.ct, setup.info.ci));
        }
        spatial::CullStats st{};
        std::uint32_t n = 0;
        const auto fr = render::MakeFrustumFromCamera(cam, 1.0f, 1e-3f, 1e3f);
        spatial::QueryCountedTree<true>(tree, bucket.ObjectBoxes(), fr, cullScratch[slot], visible, n, &st);
        return float(spatial::CompositeCullCost(st, setup.info.cn, setup.info.co));
    };

    for (std::uint32_t i = 0; i < cfg.frames; ++i) {
        ReplayRow row;
        row.frame = i;
        GradientReplayRow ex;
        const Camera3D cam = ReplayCamera(bounds, cfg, i, &row.azimuthDeg, &row.elevationDeg);
        const float dx = cam.position.x - centre.x, dy = cam.position.y - centre.y, dz = cam.position.z - centre.z;
        ex.depthLevel = DepthLevelForDistance(std::sqrt(dx * dx + dy * dy + dz * dz), setup.shellRadii, &ex.outOfBand);

        const std::uint64_t infBefore = index.Controller().Telemetry().inferences;
        const auto t0 = std::chrono::steady_clock::now();
        ex.switched = index.SetView(cam, ex.depthLevel);
        const auto t1 = std::chrono::steady_clock::now();
        row.inferenceRan = index.Controller().Telemetry().inferences != infBefore;
        row.gate = row.inferenceRan; // the lookup runs every frame; there is no refit gate
        row.inferenceMs = float(std::chrono::duration<double, std::milli>(t1 - t0).count());
        ex.activeSlot = index.ActiveSlot();
        if (ex.activeSlot < seen.size()) seen[ex.activeSlot] = 1;

        if (ray) {
            rays.clear();
            camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGrid, 1.0f, rays, 0);
        }
        row.costTree = cost(ex.activeSlot, cam);
        row.costSah = cost(setup.referenceSlot, cam);
        if (!ray) {
            // The index's own (uncounted) query must agree with the counted one on the active slot.
            const auto fr = render::MakeFrustumFromCamera(cam, 1.0f, 1e-3f, 1e3f);
            index.Query(fr, queried);
            spatial::CullStats st{};
            std::uint32_t n = 0;
            spatial::QueryCountedTree<true>(bucket.Trees()[ex.activeSlot], bucket.ObjectBoxes(), fr,
                                            cullScratch[ex.activeSlot], visible, n, &st);
            ex.queryMismatch = queried.size() != n;
        }
        run.rows.push_back(row);
        run.extra.push_back(ex);
    }
    run.telemetry = index.Controller().Telemetry();
    for (const char s : seen) run.slotsUsed += s ? 1u : 0u;
    return run;
}

std::string GradientReplayCsv(const GradientReplayRun& run) {
    std::ostringstream os;
    os << "frame,depth_level,active_slot,switched,out_of_band\n";
    for (std::size_t i = 0; i < run.extra.size(); ++i) {
        const GradientReplayRow& e = run.extra[i];
        os << run.rows[i].frame << ',' << unsigned(e.depthLevel) << ',' << e.activeSlot << ',' << int(e.switched)
           << ',' << int(e.outOfBand) << '\n';
    }
    return os.str();
}

std::string GradientReplayMarkdown(const GradientReplaySetup& setup, std::span<const ReplaySummary> summaries,
                                   std::span<const GradientReplayRun> runs, const std::string& recordsFile) {
    std::ostringstream os;
    os << "\n## Gradient switch\n\nrecords: `" << recordsFile << "`  \nworkload: "
       << (setup.workload == spatial::GradientWorkload::RayTraversal ? "ray (Ct*box + Ci*tri)"
                                                                      : "cull (Cn*node + Co*object)")
       << "  \nbucket: " << setup.slotSummary << "  \nreference column (cost_sah): slot " << setup.referenceSlot
       << " (" << setup.bucket.Labels()[setup.referenceSlot] << ")  \n"
       << "cost_tree = the ACTIVE slot on the frame's rays/frustum; no rebuild ever runs.\n\n"
       << "| path | frames | switches | held frames | margin holds | distinct slots used | out-of-band frames | "
          "mean C/C_ref |\n"
       << "|---|---:|---:|---:|---:|---:|---:|---:|\n";
    char buf[256];
    for (std::size_t i = 0; i < runs.size() && i < summaries.size(); ++i) {
        std::uint32_t oob = 0;
        for (const GradientReplayRow& e : runs[i].extra) oob += e.outOfBand;
        std::snprintf(buf, sizeof(buf), "| %s | %u | %llu | %llu | %llu | %u | %u | %.5f |\n",
                      summaries[i].path.c_str(), summaries[i].frames,
                      static_cast<unsigned long long>(runs[i].telemetry.switches),
                      static_cast<unsigned long long>(runs[i].telemetry.heldFrames),
                      static_cast<unsigned long long>(runs[i].telemetry.marginHolds), runs[i].slotsUsed, oob,
                      summaries[i].meanCostRatio);
        os << buf;
    }
    return os.str();
}

} // namespace nosp::neural
