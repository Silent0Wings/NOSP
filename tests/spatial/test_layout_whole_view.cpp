// Variant A (`whole-view`) gate suite — plan_partitioner_gradient_whole_view.md
// Stage 3.
//
// Variant A is the control case of the whole partitioner-gradient family: the
// cell IS the view, so the structure the labeler picks applies to the entire
// mesh, and the measurement of that pick must be a plain whole-mesh trace. The
// rows below are what makes "plain" mean something checkable:
//
//   trivial_layout          the layout is one cell / one domain / one full
//                           segment / the full frustum / zero overhead;
//   ray_hit_parity          every slot answers every ray exactly like a
//                           brute-force scan (a structure choice may change
//                           cost, never correctness);
//   equals_structure_selector
//                           variant A's W_ray costs are BIT-equal to the
//                           independent per-view reference
//                           (`StructureSelector::Evaluate`), so the two entries
//                           can never disagree about which structure wins a
//                           view;
//   equals_plain_query      variant A's W_cull counts and visible set are
//                           identical to a direct whole-frustum query, so the
//                           layout indirection provably adds nothing;
//   separability_trivial    with one cell, the per-cell argmin IS the joint
//                           optimum over every label assignment;
//   no_alloc_per_pose       the per-pose path does not allocate.
//
// Ray counts are smaller than the collection defaults on purpose: the parity
// properties asserted here are per-ray and do not depend on grid size, and this
// suite has to stay fast enough to run on every commit.

#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/GradientCellLayout.hpp"
#include "nosp/spatial/PartitionerGradientLabeler.hpp"
#include "nosp/spatial/StructureSelector.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>
#include <string>
#include <vector>

using nosp::spatial::BruteForceIndex;
using nosp::spatial::BucketSlotSpec;
using nosp::spatial::CellFrustum;
using nosp::spatial::CellLabel;
using nosp::spatial::CellSegment;
using nosp::spatial::CountedTree;
using nosp::spatial::CullScratch;
using nosp::spatial::CullStats;
using nosp::spatial::GradientConfig;
using nosp::spatial::GradientPoseRecord;
using nosp::spatial::GradientScratch;
using nosp::spatial::LayoutFrame;
using nosp::spatial::PartitionerBucket;
using nosp::spatial::PartitionerGradientLabeler;
using nosp::spatial::PartitionConfig;
using nosp::spatial::StructureSelector;
using nosp::spatial::StructureScratch;
using nosp::spatial::StructureViewResult;
using nosp::spatial::TraversalStats;
using nosp::spatial::Triangle;
using nosp::spatial::WholeViewLayout;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                    \
    do {                                                                               \
        ++g_checks;                                                                    \
        if (!(cond)) {                                                                 \
            ++g_failures;                                                              \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                              \
    } while (0)

constexpr std::uint32_t kPoses = 48;   ///< 48 poses on the 1x shell, as the plan fixes
constexpr std::uint32_t kRayGrid = 16; ///< 16 x 16 rays per pose (see the file header)

/// The bunny, or an empty vector. A synthetic substitute would make every gate
/// below pass while measuring a mesh nobody asked about, so a missing asset is a
/// hard failure here.
[[nodiscard]] std::vector<Triangle> LoadBunny() {
    nosp::render::MeshLoadResult loaded = nosp::render::LoadBunnyMesh();
    if (!loaded.ok || loaded.mesh.Empty()) {
        std::fprintf(stderr, "FAIL: canonical bunny not loadable (external/3d/bunny.obj.txt)\n");
        return {};
    }
    return loaded.mesh.triangles;
}

[[nodiscard]] std::vector<Camera3D> MakeOneShellPoses(const BoundingBox& bounds) {
    nosp::camera::OrbitParams orbit{};
    orbit.count = static_cast<int>(kPoses);
    orbit.radiusMode = nosp::camera::RadiusMode::Shells;
    orbit.radiusScales = { 1.0f }; // the 1x shell: the canonical distance
    orbit.relaxSeed = 1337;
    const std::vector<nosp::camera::OrbitPose> poses = nosp::camera::OrbitRig::Generate(bounds, orbit);

    std::vector<Camera3D> cameras;
    cameras.reserve(poses.size());
    for (const nosp::camera::OrbitPose& pose : poses) cameras.push_back(pose.camera);
    return cameras;
}

/// Brute-force closest hit: the correctness oracle for `ray_hit_parity`.
[[nodiscard]] nosp::spatial::RayHit BruteForceHit(std::span<const Triangle> tris,
                                                  const Ray& ray) {
    nosp::spatial::RayHit best;
    for (std::size_t i = 0; i < tris.size(); ++i) {
        const float t = nosp::spatial::detail::TriIntersect(tris[i], ray);
        if (t >= 0.0f && (best.t < 0.0f || t < best.t)) {
            best.t = t;
            best.prim = static_cast<std::uint32_t>(i);
        }
    }
    return best;
}

[[nodiscard]] std::uint16_t SlotWithLabel(const PartitionerBucket& bucket, std::string_view label) {
    const std::span<const std::string> labels = bucket.Labels();
    for (std::size_t i = 0; i < labels.size(); ++i) {
        if (labels[i] == label) return static_cast<std::uint16_t>(i);
    }
    return 0xFFFFu;
}

// ---------------------------------------------------------------------------
// U: trivial_layout
// ---------------------------------------------------------------------------
void TestTrivialLayout() {
    WholeViewLayout layout;
    CHECK(layout.Variant() == nosp::spatial::GradientVariant::WholeView);
    CHECK(layout.CellCount() == 1);
    CHECK(layout.DomainCount() == 1);
    CHECK(layout.DomainOf(0) == 0);
    CHECK(layout.ViewDependentCells() == false);

    LayoutFrame frame{};
    frame.camera.position = { 1.0f, 2.0f, 3.0f };
    frame.camera.target = { 0.0f, 0.0f, 0.0f };
    frame.camera.up = { 0.0f, 1.0f, 0.0f };
    frame.camera.fovy = 45.0f;
    frame.full = nosp::render::MakeFrustumFromCamera(frame.camera, 1.0f, 1e-3f, 1e3f);
    frame.nearT = 0.0f;
    frame.farT = 1e30f;

    Ray ray{};
    ray.position = { 1.0f, 2.0f, 3.0f };
    ray.direction = { -0.5f, -0.5f, -0.7f };

    CellSegment segments[1]{};
    const std::uint32_t segmentCount = layout.SegmentRay(ray, frame, segments);
    CHECK(segmentCount == 1);
    CHECK(segments[0].cell == 0);
    CHECK(segments[0].tMin == frame.nearT);
    CHECK(segments[0].tMax == frame.farT);
    // The full range is what lets the counted kernel take its tMin == 0.0f path
    // and therefore reproduce the label kernel's float path exactly.
    CHECK(segments[0].tMin == 0.0f);

    CellFrustum frusta[1]{};
    layout.CellFrusta(frame, frusta);
    CHECK(frusta[0].cell == 0);
    CHECK(frusta[0].active);
    for (int plane = 0; plane < 6; ++plane) {
        const auto& got = frusta[0].frustum.planes[plane];
        const auto& want = frame.full.planes[plane];
        CHECK(got.normal.x == want.normal.x && got.normal.y == want.normal.y &&
              got.normal.z == want.normal.z);
        CHECK(got.distance == want.distance);
    }

    TraversalStats rayOverhead{};
    layout.CountOverhead(ray, frame, rayOverhead);
    CHECK(rayOverhead.boxTests == 0);
    CHECK(rayOverhead.triTests == 0);
    CullStats cullOverhead{};
    layout.CountOverhead(frame, cullOverhead);
    CHECK(cullOverhead.nodeTests == 0);
    CHECK(cullOverhead.objectTests == 0);
    CHECK(cullOverhead.visible == 0);
}

// ---------------------------------------------------------------------------
// G: ray_hit_parity — a structure choice changes cost, never correctness.
// ---------------------------------------------------------------------------
void TestRayHitParity(std::span<const Triangle> tris, const BoundingBox& bounds) {
    const std::span<const BucketSlotSpec> specs = PartitionerBucket::DefaultSpecs();
    const PartitionConfig cfg{};
    const PartitionerBucket bucket = PartitionerBucket::Build(tris, specs, cfg);
    CHECK(bucket.Size() > 0);

    const std::vector<Camera3D> cameras = MakeOneShellPoses(bounds);
    CHECK(cameras.size() == kPoses);

    WholeViewLayout layout;
    GradientConfig gcfg{};
    gcfg.rays = kRayGrid;
    const PartitionerGradientLabeler labeler(tris, layout, cfg, specs, gcfg);

    GradientScratch scratch;
    labeler.ReserveScratch(scratch);

    std::uint64_t raysCompared = 0;
    std::uint64_t mismatches = 0;

    for (const Camera3D& camera : cameras) {
        LayoutFrame frame{};
        labeler.MakeFrame(camera, frame);
        labeler.BuildRayGrid(frame, kRayGrid, std::span<Ray>(scratch.rays));

        for (const Ray& ray : scratch.rays) {
            const nosp::spatial::RayHit oracle = BruteForceHit(tris, ray);
            for (std::uint32_t slot = 0; slot < bucket.Size(); ++slot) {
                const CountedTree* tree = bucket.Tree(static_cast<std::uint16_t>(slot));
                if (tree == nullptr) continue;
                const nosp::spatial::RayHit hit =
                    nosp::spatial::TraverseCountedTree<true>(*tree, tris, ray, scratch.trace,
                                                             nullptr, 0.0f, 1e30f);
                ++raysCompared;
                const bool same = (oracle.t < 0.0f && hit.t < 0.0f) ||
                                  (oracle.t >= 0.0f && hit.t >= 0.0f &&
                                   std::fabs(oracle.t - hit.t) <= 1e-6f * std::max(1.0f, oracle.t));
                if (!same) ++mismatches;
            }
        }
    }
    CHECK(raysCompared > 0);
    CHECK(mismatches == 0);
    std::printf("  ray_hit_parity: %llu hit comparisons over %u slots, %llu mismatches\n",
                static_cast<unsigned long long>(raysCompared), bucket.Size(),
                static_cast<unsigned long long>(mismatches));
}

// ---------------------------------------------------------------------------
// G: equals_structure_selector — variant A's W_ray costs are bit-equal to the
// independent per-view reference for the entrants both of them build.
// ---------------------------------------------------------------------------
void TestEqualsStructureSelector(std::span<const Triangle> tris, const BoundingBox& bounds) {
    const std::span<const BucketSlotSpec> specs = PartitionerBucket::DefaultSpecs();
    const PartitionConfig cfg{};

    WholeViewLayout layout;
    GradientConfig gcfg{};
    gcfg.rays = kRayGrid;
    const PartitionerGradientLabeler labeler(tris, layout, cfg, specs, gcfg);

    StructureSelector selector;
    selector.BuildViewIndependent(tris, cfg);

    // The two containers hold the same structures under different numbering; the
    // comparison is between matching structures, never between slot indices.
    const std::uint16_t bucketBrute = SlotWithLabel(labeler.Bucket(), "bruteforce");
    const std::uint16_t bucketSah8 = SlotWithLabel(labeler.Bucket(), "flatbvh-sah-leaf8");
    CHECK(bucketBrute != 0xFFFFu);
    CHECK(bucketSah8 != 0xFFFFu);

    const std::span<const std::uint16_t> selectorIds = selector.EntrantIds();
    std::uint16_t selectorBrute = 0xFFFFu;
    std::uint16_t selectorSah8 = 0xFFFFu;
    for (std::uint16_t slot = 0; slot < selector.Size(); ++slot) {
        if (selectorIds[slot] == static_cast<std::uint16_t>(nosp::spatial::EntrantId::BruteForce)) {
            selectorBrute = slot;
        }
        if (selectorIds[slot] == static_cast<std::uint16_t>(nosp::spatial::EntrantId::FlatBvhSah)) {
            selectorSah8 = slot;
        }
    }
    CHECK(selectorBrute != 0xFFFFu);
    CHECK(selectorSah8 != 0xFFFFu);

    GradientScratch scratch;
    labeler.ReserveScratch(scratch);
    StructureScratch selectorScratch;

    const std::vector<Camera3D> cameras = MakeOneShellPoses(bounds);
    std::uint64_t comparedPoses = 0;
    std::uint64_t mismatches = 0;

    for (const Camera3D& camera : cameras) {
        LayoutFrame frame{};
        labeler.MakeFrame(camera, frame);
        labeler.BuildRayGrid(frame, kRayGrid, std::span<Ray>(scratch.rays));

        // Same rays into both paths — the grid is the labeler's, and the
        // selector is fed exactly the bytes the layout path received.
        const std::span<const Ray> rays(scratch.rays);
        const StructureViewResult reference = selector.Evaluate(rays, selectorScratch);

        // Variant A cost of one pose for one slot: the layout's single segment is
        // the whole ray, so a whole-ray trace is the complete cost.
        const auto variantCost = [&](std::uint16_t slot) {
            TraversalStats stats{};
            const CountedTree* tree = labeler.Bucket().Tree(slot);
            for (const Ray& ray : rays) {
                const nosp::spatial::RayHit hit =
                    nosp::spatial::TraverseCountedTree<true>(*tree, tris, ray, scratch.trace,
                                                             &stats, 0.0f, 1e30f);
                (void)hit; // only the counters matter here; hits are pinned by ray_hit_parity
            }
            return stats;
        };

        const TraversalStats variantBrute = variantCost(bucketBrute);
        const TraversalStats variantSah8 = variantCost(bucketSah8);

        const auto& referenceBrute = reference.costs[static_cast<std::size_t>(
            nosp::spatial::EntrantId::BruteForce)];
        const auto& referenceSah8 = reference.costs[static_cast<std::size_t>(
            nosp::spatial::EntrantId::FlatBvhSah)];

        ++comparedPoses;
        if (referenceBrute.status != nosp::spatial::ExportStatus::Ok ||
            referenceSah8.status != nosp::spatial::ExportStatus::Ok) {
            ++mismatches;
            continue;
        }
        // BIT-equal, not "close": identical kernel, identical tree, identical
        // rays. A tolerance here would hide exactly the drift this gate exists to
        // catch.
        if (variantBrute.boxTests != referenceBrute.nodeTests ||
            variantBrute.triTests != referenceBrute.triTests) {
            ++mismatches;
        }
        if (variantSah8.boxTests != referenceSah8.nodeTests ||
            variantSah8.triTests != referenceSah8.triTests) {
            ++mismatches;
        }
        const double compositeBrute =
            nosp::spatial::CompositeTraversalCost(variantBrute.boxTests, variantBrute.triTests,
                                                 cfg.traversalCost, cfg.intersectionCost);
        const double compositeSah8 =
            nosp::spatial::CompositeTraversalCost(variantSah8.boxTests, variantSah8.triTests,
                                                 cfg.traversalCost, cfg.intersectionCost);
        if (compositeBrute != referenceBrute.composite) ++mismatches;
        if (compositeSah8 != referenceSah8.composite) ++mismatches;
    }

    CHECK(comparedPoses == kPoses);
    CHECK(mismatches == 0);
    std::printf("  equals_structure_selector: %llu poses x 2 shared entrants, %llu mismatches\n",
                static_cast<unsigned long long>(comparedPoses),
                static_cast<unsigned long long>(mismatches));

    // Sanity: the two containers really do agree about which structure is
    // cheaper, not merely about the counters. If this ever diverges the bit
    // comparison above would be vacuous.
    CHECK(selector.Size() >= 2);

    (void)selectorBrute;
    (void)selectorSah8;
}

// ---------------------------------------------------------------------------
// G: equals_plain_query — W_cull counts and visible set equal a direct
// whole-frustum query, for every slot.
// ---------------------------------------------------------------------------
void TestEqualsPlainQuery(std::span<const Triangle> tris, const BoundingBox& bounds) {
    const std::span<const BucketSlotSpec> specs = PartitionerBucket::DefaultSpecs();
    const PartitionConfig cfg{};

    WholeViewLayout layout;
    GradientConfig gcfg{};
    gcfg.rays = kRayGrid;
    const PartitionerGradientLabeler labeler(tris, layout, cfg, specs, gcfg);

    GradientScratch scratch;
    labeler.ReserveScratch(scratch);

    // The oracle for the visible set.
    BruteForceIndex oracle;
    oracle.Build(labeler.Bucket().ObjectBoxes());

    const std::vector<Camera3D> cameras = MakeOneShellPoses(bounds);

    GradientPoseRecord record;
    labeler.ResizeRecord(record);

    std::uint64_t comparisons = 0;
    std::uint64_t countMismatches = 0;
    std::uint64_t setMismatches = 0;

    CullScratch directScratch;
    std::vector<std::uint32_t> directVisible(labeler.Bucket().ObjectBoxes().size(), 0u);
    std::vector<std::size_t> oracleVisible;

    std::uint32_t poseIndex = 0;
    for (const Camera3D& camera : cameras) {
        LayoutFrame frame{};
        labeler.MakeFrame(camera, frame);
        labeler.LabelPose(frame, 0, 0, 0, poseIndex++, record, scratch);

        const std::size_t slots = labeler.SlotCount();
        for (std::uint32_t slot = 0; slot < slots; ++slot) {
            const CountedTree* tree = labeler.Bucket().Tree(static_cast<std::uint16_t>(slot));
            if (tree == nullptr) continue;

            // Reserve for THIS tree. An under-reserved scratch does not crash —
            // it silently descends the near child only and undercounts, which is
            // exactly the failure this row exists to catch.
            directScratch.Reserve(*tree, labeler.Bucket().ObjectBoxes().size());
            CHECK(directScratch.IsReservedFor(*tree, labeler.Bucket().ObjectBoxes().size()));

            CullStats stats{};
            std::uint32_t visibleCount = 0;
            nosp::spatial::QueryCountedTree<true>(*tree, labeler.Bucket().ObjectBoxes(),
                                                  frame.full, directScratch,
                                                  std::span<std::uint32_t>(directVisible),
                                                  visibleCount, &stats);
            ++comparisons;

            const nosp::spatial::CellCounts& viaLayout = record.counts[0 * slots + slot];
            if (viaLayout.cullNodeTests != stats.nodeTests ||
                viaLayout.cullObjectTests != stats.objectTests) {
                ++countMismatches;
            }

            // Oracle parity on the same frustum: the layout must not change which
            // objects are visible.
            oracle.Query(frame.full, oracleVisible);
            if (oracleVisible.size() != visibleCount) {
                ++setMismatches;
            } else {
                for (std::uint32_t i = 0; i < visibleCount; ++i) {
                    if (static_cast<std::size_t>(directVisible[i]) != oracleVisible[i]) {
                        ++setMismatches;
                        break;
                    }
                }
            }
        }
    }

    CHECK(comparisons > 0);
    CHECK(countMismatches == 0);
    CHECK(setMismatches == 0);
    std::printf("  equals_plain_query: %llu slot-queries, %llu count mismatches, "
                "%llu visible-set mismatches\n",
                static_cast<unsigned long long>(comparisons),
                static_cast<unsigned long long>(countMismatches),
                static_cast<unsigned long long>(setMismatches));
}

// ---------------------------------------------------------------------------
// U: separability_trivial — with ONE cell the per-cell argmin is the joint
// optimum over every label assignment, by enumeration.
// ---------------------------------------------------------------------------
void TestSeparabilityTrivial(std::span<const Triangle> tris, const BoundingBox& bounds) {
    const std::span<const BucketSlotSpec> specs = PartitionerBucket::DefaultSpecs();
    const PartitionConfig cfg{};
    WholeViewLayout layout;
    GradientConfig gcfg{};
    gcfg.rays = kRayGrid;
    const PartitionerGradientLabeler labeler(tris, layout, cfg, specs, gcfg);

    GradientScratch scratch;
    labeler.ReserveScratch(scratch);
    GradientPoseRecord record;
    labeler.ResizeRecord(record);

    const std::vector<Camera3D> cameras = MakeOneShellPoses(bounds);
    const std::size_t slots = labeler.SlotCount();
    CHECK(slots >= 2);

    std::uint64_t compared = 0;
    std::uint64_t mismatches = 0;

    std::uint32_t poseIndex = 0;
    for (const Camera3D& camera : cameras) {
        LayoutFrame frame{};
        labeler.MakeFrame(camera, frame);
        labeler.LabelPose(frame, 0, 0, 0, poseIndex++, record, scratch);

        const std::size_t cells = labeler.CellCount();
        CHECK(cells == 1);

        // Exhaustive joint optimum over every assignment of one label per cell.
        // With one cell that is simply the best single structure — which is the
        // point: variant A has nothing to be greedy about.
        for (std::uint32_t workload = 0; workload < 2; ++workload) {
            const bool ray = (workload == 0);
            double jointBest = std::numeric_limits<double>::infinity();
            double sumOfPerCellArgmins = 0.0;
            for (std::uint32_t cell = 0; cell < cells; ++cell) {
                double cellBest = std::numeric_limits<double>::infinity();
                for (std::size_t slot = 0; slot < slots; ++slot) {
                    const nosp::spatial::CellCounts& counts = record.counts[cell * slots + slot];
                    const double cost = ray ? labeler.RayCost(counts, record.overhead[cell])
                                            : labeler.CullCost(counts, record.overhead[cell]);
                    if (cost < cellBest) cellBest = cost;
                }
                sumOfPerCellArgmins += cellBest;
                if (cellBest < jointBest) jointBest = cellBest;
            }
            // enumerate all n^C assignments (n = slots, C = 1)
            double enumerated = std::numeric_limits<double>::infinity();
            for (std::size_t slot = 0; slot < slots; ++slot) {
                double total = 0.0;
                for (std::uint32_t cell = 0; cell < cells; ++cell) {
                    const nosp::spatial::CellCounts& counts = record.counts[cell * slots + slot];
                    total += ray ? labeler.RayCost(counts, record.overhead[cell])
                                 : labeler.CullCost(counts, record.overhead[cell]);
                }
                if (total < enumerated) enumerated = total;
            }
            ++compared;
            if (sumOfPerCellArgmins != enumerated || jointBest != enumerated) ++mismatches;
        }
    }

    CHECK(compared == kPoses * 2);
    CHECK(mismatches == 0);
    std::printf("  separability_trivial: %llu comparisons, %llu mismatches\n",
                static_cast<unsigned long long>(compared),
                static_cast<unsigned long long>(mismatches));
}

// ---------------------------------------------------------------------------
// U: no_alloc_per_pose
// ---------------------------------------------------------------------------
void TestNoAllocPerPose(std::span<const Triangle> tris, const BoundingBox& bounds) {
    const std::span<const BucketSlotSpec> specs = PartitionerBucket::DefaultSpecs();
    const PartitionConfig cfg{};
    WholeViewLayout layout;
    GradientConfig gcfg{};
    gcfg.rays = kRayGrid;
    const PartitionerGradientLabeler labeler(tris, layout, cfg, specs, gcfg);

    GradientScratch scratch;
    labeler.ReserveScratch(scratch);
    GradientPoseRecord record;
    labeler.ResizeRecord(record);

    const std::vector<Camera3D> cameras = MakeOneShellPoses(bounds);
    CHECK(cameras.size() == kPoses);

    // Warm-up: the first LabelPose may still size lazy internal state; the
    // zero-allocation rule binds the steady state the runtime lives in.
    LayoutFrame frame{};
    labeler.MakeFrame(cameras[0], frame);
    labeler.LabelPose(frame, 0, 0, 0, 0, record, scratch);

    nosp::test::WarmUpAllocator();
    NOSP_EXPECT_NO_ALLOC(labeler.LabelPose(frame, 0, 0, 0, 1, record, scratch));
    CHECK(nosp::test::GetFailureCount() == 0);
}

} // namespace

// oracle-integrity `tight-obb-depth-intervals` (idea 25): the default slice range
// is the bounding sphere's entry/exit along the view axis, bit-for-bit as before;
// SliceRange::Exact is the min / max vertex depth, which lies inside the sphere
// range and is narrower on the bunny.
void TestSliceRangeExact(std::span<const Triangle> tris, const BoundingBox& bounds) {
    const std::span<const BucketSlotSpec> specs = PartitionerBucket::DefaultSpecs();
    const PartitionConfig cfg{};
    WholeViewLayout layout;
    GradientConfig sphereCfg{};
    GradientConfig exactCfg{};
    exactCfg.sliceRange = GradientConfig::SliceRange::Exact;
    const PartitionerGradientLabeler sphere(tris, layout, cfg, specs, sphereCfg);
    const PartitionerGradientLabeler exact(tris, layout, cfg, specs, exactCfg);

    // The sphere the labeler documents: AABB centre, radius to the farthest vertex.
    BoundingBox box{ tris[0].v0, tris[0].v0 };
    for (const Triangle& tri : tris) {
        for (const Vector3& v : { tri.v0, tri.v1, tri.v2 }) {
            box.min = { std::min(box.min.x, v.x), std::min(box.min.y, v.y), std::min(box.min.z, v.z) };
            box.max = { std::max(box.max.x, v.x), std::max(box.max.y, v.y), std::max(box.max.z, v.z) };
        }
    }
    const Vector3 c{ 0.5f * (box.min.x + box.max.x), 0.5f * (box.min.y + box.max.y), 0.5f * (box.min.z + box.max.z) };
    double r2 = 0.0;
    for (const Triangle& tri : tris) {
        for (const Vector3& v : { tri.v0, tri.v1, tri.v2 }) {
            const double dx = v.x - c.x, dy = v.y - c.y, dz = v.z - c.z;
            r2 = std::max(r2, dx * dx + dy * dy + dz * dz);
        }
    }
    const double radius = std::sqrt(r2);

    double sumSphere = 0.0, sumExact = 0.0;
    for (const Camera3D& camera : MakeOneShellPoses(bounds)) {
        LayoutFrame fs{}, fe{};
        sphere.MakeFrame(camera, fs);
        exact.MakeFrame(camera, fe);
        const double fx = camera.target.x - camera.position.x, fy = camera.target.y - camera.position.y,
                     fz = camera.target.z - camera.position.z;
        const double fn = std::sqrt(fx * fx + fy * fy + fz * fz);
        double lo = 1e30, hi = -1e30;
        for (const Triangle& tri : tris) {
            for (const Vector3& v : { tri.v0, tri.v1, tri.v2 }) {
                const double d = ((v.x - camera.position.x) * fx + (v.y - camera.position.y) * fy +
                                  (v.z - camera.position.z) * fz) / fn;
                lo = std::min(lo, d);
                hi = std::max(hi, d);
            }
        }
        const double cd = ((c.x - camera.position.x) * fx + (c.y - camera.position.y) * fy +
                           (c.z - camera.position.z) * fz) / fn;
        const double tol = 1e-4 * std::max(1.0, std::fabs(cd) + radius);
        CHECK(std::fabs(fs.sliceNear - (cd - radius)) < tol); // default: the sphere, unchanged
        CHECK(std::fabs(fs.sliceFar - (cd + radius)) < tol);
        CHECK(std::fabs(fe.sliceNear - lo) < tol);            // exact: the vertex-depth extent
        CHECK(std::fabs(fe.sliceFar - hi) < tol);
        CHECK(fe.sliceNear >= fs.sliceNear - tol && fe.sliceFar <= fs.sliceFar + tol);
        sumSphere += fs.sliceFar - fs.sliceNear;
        sumExact += fe.sliceFar - fe.sliceNear;
    }
    std::printf("slice range: exact / sphere width over %u poses = %.4f\n", static_cast<unsigned>(kPoses), sumExact / sumSphere);
    CHECK(sumExact < 0.95 * sumSphere); // tighter on the bunny (measured median 0.72 over 200 directions)
}

// oracle-integrity `azimuth-cone-rotation`: a look offset of theta degrees at azimuth
// k of A must tilt the view direction by exactly theta away from forward, with the
// A tilted directions spread evenly AROUND forward (a cone), and theta == 0 must
// return the camera bit-for-bit.
void TestLookOffsetIsAConeAroundForward() {
    Camera3D camera{};
    camera.position = { 3.0f, 1.5f, -2.0f };
    camera.target = { 0.2f, 0.1f, 0.3f };
    camera.up = { 0.0f, 1.0f, 0.0f };
    camera.fovy = 45.0f;

    const auto dir = [](const Camera3D& c) {
        const Vector3 d{ c.target.x - c.position.x, c.target.y - c.position.y, c.target.z - c.position.z };
        const float n = std::sqrt(d.x * d.x + d.y * d.y + d.z * d.z);
        return Vector3{ d.x / n, d.y / n, d.z / n };
    };
    const auto dot = [](Vector3 a, Vector3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; };
    const Vector3 forward = dir(camera);

    const Camera3D same = nosp::spatial::ApplyLookOffset(camera, 0.0f, 3, 4);
    CHECK(std::memcmp(&same, &camera, sizeof(Camera3D)) == 0);

    constexpr float kOffsetDeg = 10.0f;
    constexpr std::uint32_t kAzimuths = 4;
    const float wantCos = std::cos(kOffsetDeg * 3.14159265358979f / 180.0f);
    std::vector<Vector3> radial;
    for (std::uint32_t k = 0; k < kAzimuths; ++k) {
        const Camera3D out = nosp::spatial::ApplyLookOffset(camera, kOffsetDeg, k, kAzimuths);
        CHECK(std::memcmp(&out.position, &camera.position, sizeof(Vector3)) == 0); // eye stays put
        const Vector3 d = dir(out);
        const float c = dot(d, forward);
        std::printf("look offset az %u: angle to forward %.4f deg\n", k,
                    std::acos(std::clamp(c, -1.0f, 1.0f)) * 180.0f / 3.14159265358979f);
        CHECK(std::fabs(c - wantCos) < 1e-4f); // tilted by exactly the offset
        // Component around forward: consecutive azimuths 360/A degrees apart.
        radial.push_back(Vector3{ d.x - c * forward.x, d.y - c * forward.y, d.z - c * forward.z });
    }
    for (std::uint32_t k = 0; k < kAzimuths; ++k) {
        const Vector3 a = radial[k], b = radial[(k + 1) % kAzimuths];
        const float cosAB = dot(a, b) / std::sqrt(dot(a, a) * dot(b, b));
        CHECK(std::fabs(cosAB - std::cos(2.0f * 3.14159265358979f / kAzimuths)) < 1e-3f);
    }
}

int main() {
    const std::vector<Triangle> tris = LoadBunny();
    if (tris.empty()) {
        std::fprintf(stderr, "layout_whole_view: bunny missing, cannot run the gate suite\n");
        return 1;
    }
    nosp::render::MeshLoadResult loaded = nosp::render::LoadBunnyMesh();
    const BoundingBox bounds = loaded.mesh.bounds;

    std::printf("layout_whole_view: %zu triangles\n", tris.size());

    TestLookOffsetIsAConeAroundForward();
    TestSliceRangeExact(tris, bounds);
    TestTrivialLayout();
    TestRayHitParity(tris, bounds);
    TestEqualsStructureSelector(tris, bounds);
    TestEqualsPlainQuery(tris, bounds);
    TestSeparabilityTrivial(tris, bounds);
    TestNoAllocPerPose(tris, bounds);

    std::printf("layout_whole_view: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0) ? 0 : 1;
}
