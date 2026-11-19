// Tests for nosp::spatial::fcn (playground idea 52): the overhead charging against the kernel of
// ideas 12 and 25 (PartitionerGradientLabeler) on a fixture, parity with a loop over all triangles
// and with BruteForceIndex, the depth ladder, the whole-view baseline, and that the cells' cost
// never depends on the rung. The fixture is a small deterministic triangle soup and one camera.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/DepthLadder.hpp" // CountedTreesIdentical
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/fcn/CellDepth.hpp"

#include <cstdint>
#include <cstdio>
#include <random>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

std::vector<Triangle> Soup(std::uint32_t count) {
    std::mt19937 rng(52u);
    std::uniform_real_distribution<float> at(-1.0f, 1.0f);
    std::uniform_real_distribution<float> size(-0.05f, 0.05f);
    std::vector<Triangle> out(count);
    for (Triangle& tri : out) {
        const Vector3 c{ at(rng), at(rng), at(rng) };
        tri.v0 = { c.x + size(rng), c.y + size(rng), c.z + size(rng) };
        tri.v1 = { c.x + size(rng), c.y + size(rng), c.z + size(rng) };
        tri.v2 = { c.x + size(rng), c.y + size(rng), c.z + size(rng) };
    }
    return out;
}

Camera3D TestCamera() {
    Camera3D camera{};
    camera.position = { 3.0f, 1.0f, 2.0f };
    camera.target = { 0.0f, 0.0f, 0.0f };
    camera.up = { 0.0f, 1.0f, 0.0f };
    camera.fovy = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;
    return camera;
}

GradientConfig SmallGradient(GradientConfig::SliceRange range) {
    GradientConfig cfg;
    cfg.rays = 16;
    cfg.sliceRange = range;
    return cfg;
}

/// Axis tree on the top three levels, midpoints, all of them splittable on the soup.
x39::DeepNodes MidpointTree() {
    x39::DeepNodes nodes{};
    for (std::uint32_t heap = 0; heap < 7u; ++heap) {
        const float axis = static_cast<float>(heap % 3u);
        nodes[heap] = FamilyTreeNode{ true, kFamilyIdAxis, { axis, 0.5f, 0.0f, 0.0f } };
    }
    return nodes;
}

fcn::TreeLadder Ladder(const std::vector<Triangle>& tris, const Camera3D& camera, BuildArena& arena) {
    const x39::DeepNodes nodes = MidpointTree();
    return fcn::BuildTreeLadder(tris, camera, x39::DeepSpan(nodes), 3u, MeshSplitter::kDefaultMinTriangleRatio, BuildConfig{}, arena);
}

/// The fixture the plan names: same trees, same rays, same frame as the labeler of ideas 12 and 25.
void TestChargingMatchesTheKernelOfIdea12() {
    const std::vector<Triangle> tris = Soup(600);
    for (const auto range : { GradientConfig::SliceRange::Sphere, GradientConfig::SliceRange::Exact }) {
        for (const auto spacing : { SliceSpacing::Uniform, SliceSpacing::Log }) {
            const FrustumCellLayout layout(FrustumCellConfig{ 2u, 3u, spacing });
            const std::vector<BucketSlotSpec> specs = {
                { static_cast<std::uint16_t>(EntrantId::FlatBvhSah), 4, "leaf4" },
                { static_cast<std::uint16_t>(EntrantId::FlatBvhSah), 16, "leaf16" },
            };
            const PartitionerGradientLabeler labeler(tris, layout, PartitionConfig{}, specs, SmallGradient(range));
            LayoutFrame frame;
            labeler.MakeFrame(TestCamera(), frame);

            GradientScratch labelerScratch;
            labeler.ReserveScratch(labelerScratch);
            GradientPoseRecord record;
            labeler.ResizeRecord(record);
            labeler.LabelPose(frame, 0, 0, 0, 0, record, labelerScratch);

            fcn::SweepScratch scratch;
            fcn::ReserveSweepScratch(scratch, labeler.Bucket().Trees(), labeler.Bucket().ObjectBoxes().size(), layout.CellCount());
            fcn::ViewSweep sweep;
            fcn::SweepCellDepth(layout, frame, labeler.Bucket().Trees(), tris, labeler.Bucket().ObjectBoxes(), labelerScratch.rays, scratch, sweep);

            CHECK(sweep.counts.size() == record.counts.size());
            bool same = sweep.counts.size() == record.counts.size();
            for (std::size_t i = 0; same && i < sweep.counts.size(); ++i) {
                same = sweep.counts[i].rayNodeTests == record.counts[i].rayNodeTests && sweep.counts[i].rayTriTests == record.counts[i].rayTriTests &&
                       sweep.counts[i].cullNodeTests == record.counts[i].cullNodeTests && sweep.counts[i].cullObjectTests == record.counts[i].cullObjectTests;
            }
            CHECK(same);
            bool sameOverhead = sweep.overhead.size() == record.overhead.size();
            for (std::size_t i = 0; sameOverhead && i < sweep.overhead.size(); ++i) {
                sameOverhead = sweep.overhead[i].rayNodeTests == record.overhead[i].rayNodeTests &&
                               sweep.overhead[i].cullNodeTests == record.overhead[i].cullNodeTests &&
                               sweep.overhead[i].cullObjectTests == record.overhead[i].cullObjectTests;
            }
            CHECK(sameOverhead);
            CHECK(sweep.rayRestarts == record.rayRestarts);
            CHECK(sweep.cullRestarts == record.cullRestarts);
            CHECK(sweep.duplicateVisible == record.duplicateVisible);
            CHECK(sweep.unionMissing == record.unionMissing);
            CHECK(sweep.unionExtra == record.unionExtra);
            CHECK(sweep.rayRestarts > 0u); // the fixture must really charge something
            CHECK(sweep.duplicateVisible > 0u);
        }
    }
}

void TestLevelMask() {
    CHECK(fcn::LevelMask(0) == 0u);
    CHECK(fcn::LevelMask(1) == 1u);
    CHECK(fcn::LevelMask(2) == 7u);
    CHECK(fcn::LevelMask(3) == 127u);
    CHECK(fcn::LevelMask(4) == 32767u);
    CHECK(fcn::LevelMask(9) == 32767u); // the table holds no fifth level
}

/// Depth 0 is the SAH tree, the top rung forces what the table says, and no rung is out of reach.
void TestLadder() {
    const std::vector<Triangle> tris = Soup(600);
    const Camera3D camera = TestCamera();
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    const fcn::TreeLadder ladder = Ladder(tris, camera, arena);
    CHECK(ladder.trees.size() == 4u && ladder.bvhNodes.size() == 4u);
    CHECK(ladder.forcedNodes == 7u);
    CHECK(ladder.refusedNodes == 0u);

    const x39::PlaneTable none{};
    const FlatBVH sah = SplitConstrainedBuilder::BuildWithSplitTree(tris, none, BuildConfig{}, arena);
    CountedTree sahCounted;
    CHECK(ExportFlatBvh(sah, sahCounted).ok());
    CHECK(CountedTreesIdentical(ladder.trees[0], sahCounted));
    bool anyDiffers = false;
    for (std::size_t d = 1; d < ladder.trees.size(); ++d) anyDiffers = anyDiffers || !CountedTreesIdentical(ladder.trees[d], sahCounted);
    CHECK(anyDiffers);

    // No rows: every rung is the SAH tree, and nothing is forced.
    const x39::DeepNodes noRows{};
    const fcn::TreeLadder empty = fcn::BuildTreeLadder(tris, camera, x39::DeepSpan(noRows), 2u, MeshSplitter::kDefaultMinTriangleRatio, BuildConfig{}, arena);
    CHECK(empty.forcedNodes == 0u);
    CHECK(CountedTreesIdentical(empty.trees[2], sahCounted));
}

void TestParity() {
    const std::vector<Triangle> tris = Soup(600);
    const Camera3D camera = TestCamera();
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    const fcn::TreeLadder ladder = Ladder(tris, camera, arena);
    std::vector<BoundingBox> boxes;
    ComputeTriangleBounds(tris, boxes);
    const FrustumCellLayout layout(FrustumCellConfig{ 4u, 3u, SliceSpacing::Log });
    const PartitionerGradientLabeler framer(tris, layout, PartitionConfig{},
                                            std::vector<BucketSlotSpec>{ { static_cast<std::uint16_t>(EntrantId::FlatBvhSah), 8, "frame" } },
                                            SmallGradient(GradientConfig::SliceRange::Sphere));
    LayoutFrame frame;
    framer.MakeFrame(camera, frame);
    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, 32u, 1.0f, rays, 0);
    fcn::SweepScratch scratch;
    fcn::ReserveSweepScratch(scratch, ladder.trees, boxes.size(), layout.CellCount());
    fcn::LadderParity total;
    for (const CountedTree& tree : ladder.trees) {
        const fcn::LadderParity one = fcn::CheckLadderTree(tree, layout, frame, tris, boxes, rays, 3u, scratch);
        total.rays += one.rays;
        total.hits += one.hits;
        total.rayMismatches += one.rayMismatches;
        total.segmentMismatches += one.segmentMismatches;
        total.cullQueries += one.cullQueries;
        total.cullMismatches += one.cullMismatches;
    }
    CHECK(total.rays > 0u);
    CHECK(total.hits > 0u); // a parity sample that hits nothing checks nothing
    CHECK(total.rayMismatches == 0u);
    CHECK(total.segmentMismatches == 0u);
    CHECK(total.cullQueries == 4u);
    CHECK(total.cullMismatches == 0u);

    // The check itself must be able to fail: a tree missing a primitive is caught.
    CountedTree broken = ladder.trees[0];
    for (CountedNode& node : broken.nodes) {
        if (node.childCount == 0u) node.primCount = 0u;
    }
    const fcn::LadderParity bad = fcn::CheckLadderTree(broken, layout, frame, tris, boxes, rays, 3u, scratch);
    CHECK(bad.rayMismatches > 0u);
    CHECK(bad.cullMismatches > 0u);
}

/// The whole-view baseline is the bare kernels and agrees with what nosp_pred_eval measures.
void TestWholeViewAgreesWithScoreTree() {
    const std::vector<Triangle> tris = Soup(600);
    const Camera3D camera = TestCamera();
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    const x39::DeepNodes nodes = MidpointTree();
    const x39::ResolvedDeepTree resolved = x39::ResolveDeepTree(tris, camera, x39::DeepSpan(nodes), MeshSplitter::kDefaultMinTriangleRatio);
    EvaluatorConfig eval;
    const fcn::TreeLadder ladder = fcn::BuildTreeLadder(tris, camera, x39::DeepSpan(nodes), 3u, eval.minTriangleRatio, eval.buildConfig, arena);
    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, 32u, 1.0f, rays, 0);
    std::vector<BoundingBox> boxes;
    ComputeTriangleBounds(tris, boxes);
    std::vector<RayHit> hits(rays.size());
    eval.rayGridResolution = 32u;
    const float measured = OptimalSliceEvaluator::ScoreTree(tris, resolved.builder, rays, hits, arena, eval);

    const FrustumCellLayout layout(FrustumCellConfig{ 2u, 2u, SliceSpacing::Uniform });
    const PartitionerGradientLabeler framer(tris, layout, PartitionConfig{},
                                            std::vector<BucketSlotSpec>{ { static_cast<std::uint16_t>(EntrantId::FlatBvhSah), 8, "frame" } },
                                            SmallGradient(GradientConfig::SliceRange::Sphere));
    LayoutFrame frame;
    framer.MakeFrame(camera, frame);
    fcn::SweepScratch scratch;
    fcn::ReserveSweepScratch(scratch, ladder.trees, boxes.size(), layout.CellCount());
    const CellCounts whole = fcn::CountWholeView(ladder.trees[3], tris, boxes, frame.full, rays, scratch);
    const double cost = fcn::RayCost(whole, fcn::CostWeights{});
    CHECK(static_cast<float>(cost) == measured);
    CHECK(whole.cullObjectTests > 0u);
}

/// Depth is a real per-cell choice: rows have the right shape, and a segmented ray sums its rung's
/// counts, so the oracle over the rows is at most any single rung's sum.
void TestRowsAndOracle() {
    const std::vector<Triangle> tris = Soup(600);
    const Camera3D camera = TestCamera();
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    const fcn::TreeLadder ladder = Ladder(tris, camera, arena);
    std::vector<BoundingBox> boxes;
    ComputeTriangleBounds(tris, boxes);
    const FrustumCellLayout layout(FrustumCellConfig{ 2u, 2u, SliceSpacing::Uniform });
    const PartitionerGradientLabeler framer(tris, layout, PartitionConfig{},
                                            std::vector<BucketSlotSpec>{ { static_cast<std::uint16_t>(EntrantId::FlatBvhSah), 8, "frame" } },
                                            SmallGradient(GradientConfig::SliceRange::Sphere));
    LayoutFrame frame;
    framer.MakeFrame(camera, frame);
    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, 32u, 1.0f, rays, 0);
    fcn::SweepScratch scratch;
    fcn::ReserveSweepScratch(scratch, ladder.trees, boxes.size(), layout.CellCount());
    fcn::ViewSweep sweep;
    fcn::SweepCellDepth(layout, frame, ladder.trees, tris, boxes, rays, scratch, sweep);
    CHECK(sweep.rayHitMismatches == 0u);
    CHECK(sweep.unionMissing == 0u);

    const fcn::CostWeights weights;
    const std::vector<fcn::CellDepthRow> rows = fcn::SweepRows(7u, sweep, weights);
    CHECK(rows.size() == std::size_t(layout.CellCount()) * 4u);
    CHECK(rows[0].view == 7u && rows[0].cell == 0u && rows[0].depth == 0u);
    CHECK(rows[5].cell == 1u && rows[5].depth == 1u);

    double oracle = 0.0;
    std::vector<double> perDepth(4u, 0.0);
    for (std::uint32_t c = 0; c < layout.CellCount(); ++c) {
        double best = -1.0;
        for (std::uint32_t d = 0; d < 4u; ++d) {
            const double cost = fcn::RayCost(sweep.At(c, d), weights);
            perDepth[d] += cost;
            if (best < 0.0 || cost < best) best = cost;
        }
        oracle += best;
    }
    for (const double sum : perDepth) CHECK(oracle <= sum);

    // A rung's segmented traversal charged its restarts as overhead: gross + overhead is what
    // the kernels really tested, and it is at least the whole ray's work up to the ray's stop.
    double overhead = 0.0;
    for (const CellCounts& o : sweep.overhead) overhead += fcn::RayCost(o, weights);
    CHECK(overhead == static_cast<double>(sweep.rayRestarts));
}

} // namespace

int main() {
    TestLevelMask();
    TestChargingMatchesTheKernelOfIdea12();
    TestLadder();
    TestParity();
    TestWholeViewAgreesWithScoreTree();
    TestRowsAndOracle();
    std::printf("fcn_cell_depth_sweep: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
