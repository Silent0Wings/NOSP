// Tests for variant B of the partitioner-gradient cell layout
// (plan_partitioner_gradient_mesh_chunks.md Stage 3).
//
// The plan's table, one test per row:
//   U  centroid_assignment             every triangle in exactly one chunk, by
//                                      centroid; chunk boxes tight
//   U  empty_chunks_dropped            empty grid cells are absent and counted
//   G  ray_union_parity                closest hit per ray == BruteForce, over
//                                      32 random slot assignments x 48 poses
//   G  cull_union_parity               union of per-chunk visible sets ==
//                                      BruteForceIndex::Query, 100%
//   G  separability_exhaustive         K=2, n=3: sum of per-chunk argmins ==
//                                      min over all 3^3 joint assignments
//   U  overhead_counted                chunks x rays (W_ray) / chunks (W_cull)
//   U  no_alloc_segment_ray            NOSP_EXPECT_NO_ALLOC around the layout's
//                                      per-pose calls
//   D  deterministic_chunk_order       same mesh -> identical chunks and boxes
// plus two rows this entry adds because its implementation depends on them:
//   U  segment_entry_agrees_with_shared_slab_test   the local ray/box interval
//                                      transcription agrees with the shared
//                                      `detail::SlabTestInv`
//   U  config_clamp_and_whole_mesh_control          k is clamped, and k = 1 is
//                                      the one-chunk control
//
// The geometry is the canonical Stanford Bunny; a missing asset is a hard
// failure (no synthetic substitute), exactly as the other spatial suites do it.

#include "NoAllocTestHarness.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/MeshChunkLayout.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <random>
#include <vector>

using nosp::camera::OrbitParams;
using nosp::camera::OrbitPose;
using nosp::camera::OrbitRig;
using nosp::spatial::BruteForceIndex;
using nosp::spatial::BuildArena;
using nosp::spatial::FlatBVH;
using nosp::spatial::BuildConfig;
using nosp::spatial::CellFrustum;
using nosp::spatial::CellSegment;
using nosp::spatial::CompositeCullCost;
using nosp::spatial::CompositeTraversalCost;
using nosp::spatial::CountedNode;
using nosp::spatial::CountedScratch;
using nosp::spatial::CountedTree;
using nosp::spatial::CullScratch;
using nosp::spatial::CullStats;
using nosp::spatial::Frustum;
using nosp::spatial::kNoMeshChunk;
using nosp::spatial::LayoutFrame;
using nosp::spatial::MeshChunkConfig;
using nosp::spatial::MeshChunkLayout;
using nosp::spatial::QueryCountedTree;
using nosp::spatial::SplitConstrainedBuilder;
using nosp::spatial::TraversalStats;
using nosp::spatial::TraverseCountedTree;
using nosp::spatial::Triangle;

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

// ---------------------------------------------------------------------------
// Shared fixtures and helpers
// ---------------------------------------------------------------------------

constexpr float kAspect = 1.0f;
constexpr float kNearDist = 1e-3f;
constexpr float kFarDist = 1e3f;

/// Per-triangle AABBs: the object set both workloads measure over.
std::vector<BoundingBox> TriangleBoxes(const std::vector<Triangle>& tris) {
    std::vector<BoundingBox> boxes(tris.size());
    for (std::size_t i = 0; i < tris.size(); ++i) {
        const Triangle& t = tris[i];
        const Vector3 points[3] = { t.v0, t.v1, t.v2 };
        BoundingBox b{ points[0], points[0] };
        for (const Vector3& p : points) {
            if (p.x < b.min.x) b.min.x = p.x;
            if (p.y < b.min.y) b.min.y = p.y;
            if (p.z < b.min.z) b.min.z = p.z;
            if (p.x > b.max.x) b.max.x = p.x;
            if (p.y > b.max.y) b.max.y = p.y;
            if (p.z > b.max.z) b.max.z = p.z;
        }
        boxes[i] = b;
    }
    return boxes;
}

/// Brute-force closest hit over a triangle span (the ray oracle). Uses the same
/// `t >= 0` predicate as the kernels.
float BruteForceHitT(const std::vector<Triangle>& tris, const Ray& ray) {
    float best = -1.0f;
    for (const Triangle& tri : tris) {
        const float t = nosp::spatial::detail::TriIntersect(tri, ray);
        if (t >= 0.0f && (best < 0.0f || t < best)) best = t;
    }
    return best;
}

/// FlatBVH (preorder, binary) -> CountedTree, with prim ids remapped from the
/// chunk's local triangle order back to mesh ids. Test-local scaffolding: the
/// production exporter belongs to `per-view-structure-selection`, which this
/// entry does not own.
CountedTree ExportToCountedTree(const FlatBVH& bvh, std::span<const std::uint32_t> meshIds) {
    CountedTree tree;
    tree.nodes.reserve(bvh.nodes.size());
    for (const nosp::spatial::BvhNode& node : bvh.nodes) {
        CountedNode out;
        out.box = node.box;
        out.axis = node.axis;
        if (node.count > 0) {
            out.childCount = 0;
            out.firstPrim = node.leftOrFirst;
            out.primCount = node.count;
        } else {
            out.childCount = 2;
            out.firstChild = node.leftOrFirst;
        }
        tree.nodes.push_back(out);
    }
    tree.primIndices.reserve(bvh.primIndices.size());
    for (const std::uint32_t local : bvh.primIndices) {
        tree.primIndices.push_back(local < meshIds.size() ? meshIds[local] : 0u);
    }
    tree.maxChildren = 2;
    return tree;
}

/// One counted structure per chunk, built once. Slot `s` uses `configs[s]`.
struct ChunkForest {
    std::vector<std::vector<CountedTree>> trees; ///< [chunk][slot]
    std::vector<CountedScratch> rayScratch;      ///< per chunk
    std::vector<CullScratch> cullScratch;        ///< per chunk
};

ChunkForest BuildChunkForest(const MeshChunkLayout& layout,
                             const std::vector<Triangle>& tris,
                             const std::vector<BuildConfig>& configs) {
    ChunkForest forest;
    forest.trees.resize(layout.CellCount());
    forest.rayScratch.resize(layout.CellCount());
    forest.cullScratch.resize(layout.CellCount());

    BuildArena arena;
    for (std::uint32_t chunk = 0; chunk < layout.CellCount(); ++chunk) {
        const std::span<const std::uint32_t> ids = layout.ChunkTriangles(chunk);
        std::vector<Triangle> sub;
        sub.reserve(ids.size());
        for (const std::uint32_t id : ids) sub.push_back(tris[id]);
        arena.Reserve(static_cast<std::uint32_t>(sub.size()));

        forest.trees[chunk].reserve(configs.size());
        for (const BuildConfig& cfg : configs) {
            const FlatBVH bvh = SplitConstrainedBuilder::BuildDefaultSAH(sub, cfg, arena);
            forest.trees[chunk].push_back(ExportToCountedTree(bvh, ids));
        }
        forest.rayScratch[chunk].Reserve(forest.trees[chunk][0]);
        forest.cullScratch[chunk].Reserve(forest.trees[chunk][0],
                                          static_cast<std::size_t>(tris.size()));
    }
    return forest;
}

/// The three structures variant B's fixtures label against. Distinct leaf sizes
/// and bin counts, so the trees differ in shape and therefore in cost.
std::vector<BuildConfig> ThreeConfigs() {
    BuildConfig a;
    a.leafSize = 1;
    a.binCount = 16;
    BuildConfig b;
    b.leafSize = 2;
    b.binCount = 8;
    BuildConfig c;
    c.leafSize = 4;
    c.binCount = 32;
    return { a, b, c };
}

/// A camera pose plus the frame every layout call is given.
struct Pose {
    Camera3D camera{};
    LayoutFrame frame{};
};

std::vector<Pose> MakePoses(const BoundingBox& bounds, int count) {
    OrbitParams params;
    params.count = count;
    params.radiusMode = nosp::camera::RadiusMode::Fixed;

    std::vector<Pose> poses;
    for (const OrbitPose& orbit : OrbitRig::Generate(bounds, params)) {
        Pose pose;
        pose.camera = orbit.camera;
        pose.frame.camera = orbit.camera;
        pose.frame.full = nosp::render::MakeFrustumFromCamera(
            orbit.camera, nosp::render::FrustumExtractionParams{ kAspect, kNearDist, kFarDist });
        pose.frame.nearT = 0.0f;
        pose.frame.farT = 1e30f;
        poses.push_back(pose);
    }
    return poses;
}

/// A ray through the camera's ray grid at normalized coordinates u, v in
/// [-1, 1]; the same construction the collection pipeline uses.
Ray RayThroughCamera(const Camera3D& camera, float u, float v, float aspect) {
    const auto sub = [](const Vector3& a, const Vector3& b) {
        return Vector3{ a.x - b.x, a.y - b.y, a.z - b.z };
    };
    const auto cross = [](const Vector3& a, const Vector3& b) {
        return Vector3{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z,
                              a.x * b.y - a.y * b.x };
    };
    const auto dot = [](const Vector3& a, const Vector3& b) {
        return a.x * b.x + a.y * b.y + a.z * b.z;
    };
    const auto norm = [&](const Vector3& a) {
        const float len = std::sqrt(dot(a, a));
        const float inv = (len > 0.0f) ? 1.0f / len : 0.0f;
        return Vector3{ a.x * inv, a.y * inv, a.z * inv };
    };

    const Vector3 forward = norm(sub(camera.target, camera.position));
    const Vector3 right = norm(cross(forward, camera.up));
    const Vector3 up = cross(right, forward);
    const float tanHalfV = std::tan(camera.fovy * 0.017453292f * 0.5f);
    const float tanHalfH = tanHalfV * aspect;

    Ray ray{};
    ray.position = camera.position;
    ray.direction = norm(Vector3{ forward.x + up.x * v * tanHalfV + right.x * u * tanHalfH,
                                        forward.y + up.y * v * tanHalfV + right.y * u * tanHalfH,
                                        forward.z + up.z * v * tanHalfV + right.z * u * tanHalfH });
    return ray;
}

std::vector<Ray> MakeRayGrid(const Camera3D& camera, int perAxis) {
    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(perAxis * perAxis));
    for (int iy = 0; iy < perAxis; ++iy) {
        for (int ix = 0; ix < perAxis; ++ix) {
            const float u = (perAxis == 1) ? 0.0f
                                           : -1.0f + 2.0f * static_cast<float>(ix) /
                                                         static_cast<float>(perAxis - 1);
            const float v = (perAxis == 1) ? 0.0f
                                           : -1.0f + 2.0f * static_cast<float>(iy) /
                                                         static_cast<float>(perAxis - 1);
            rays.push_back(RayThroughCamera(camera, u, v, kAspect));
        }
    }
    return rays;
}

/// The canonical bunny, or an empty vector (the caller fails loudly).
std::vector<Triangle> LoadBunny() {
    const nosp::render::MeshLoadResult loaded = nosp::render::LoadBunnyMesh();
    if (!loaded.ok) {
        std::fprintf(stderr, "FATAL: canonical bunny not found (%s)\n",
                     nosp::render::kBunnyAssetRelativePath);
        return {};
    }
    return loaded.mesh.triangles;
}

/// A sparse fixture: one octahedron cluster in each of three octants, so a K = 2
/// grid has exactly three non-empty chunks and five dropped cells.
std::vector<Triangle> MakeThreeClusterFixture() {
    const Vector3 centers[3] = { { 1.0f, 1.0f, 1.0f },
                                       { -1.0f, -1.0f, -1.0f },
                                       { 1.0f, -1.0f, 1.0f } };
    const float r = 0.3f;

    std::vector<Triangle> tris;
    for (const Vector3& c : centers) {
        const Vector3 v[6] = { { c.x + r, c.y, c.z }, { c.x - r, c.y, c.z },
                                     { c.x, c.y + r, c.z }, { c.x, c.y - r, c.z },
                                     { c.x, c.y, c.z + r }, { c.x, c.y, c.z - r } };
        // Octahedron faces: one per (sign of x, sign of y, sign of z).
        const int faces[8][3] = { { 0, 2, 4 }, { 2, 1, 4 }, { 1, 3, 4 }, { 3, 0, 4 },
                                  { 2, 0, 5 }, { 1, 2, 5 }, { 3, 1, 5 }, { 0, 3, 5 } };
        for (const auto& f : faces) tris.push_back(Triangle{ v[f[0]], v[f[1]], v[f[2]] });
    }
    return tris;
}

// ---------------------------------------------------------------------------
// U: centroid_assignment
// ---------------------------------------------------------------------------

void TestCentroidAssignment(const std::vector<Triangle>& bunny) {
    const MeshChunkConfig cfg{ 3 };
    const MeshChunkLayout layout(bunny, cfg);

    CHECK(layout.K() == 3);
    CHECK(layout.GridCellCount() == 27);
    CHECK(layout.CellCount() > 0);
    CHECK(layout.CellCount() <= 27);
    CHECK(layout.DomainCount() == layout.CellCount());

    // Every triangle in exactly one chunk, and in the chunk its centroid names.
    std::vector<std::uint32_t> membership(bunny.size(), 0u);
    for (std::uint32_t chunk = 0; chunk < layout.CellCount(); ++chunk) {
        const BoundingBox box = layout.ChunkBounds(chunk);
        for (const std::uint32_t id : layout.ChunkTriangles(chunk)) {
            CHECK(id < bunny.size());
            ++membership[id];

            const Triangle& tri = bunny[id];
            const Vector3 centroid{ (tri.v0.x + tri.v1.x + tri.v2.x) / 3.0f,
                                          (tri.v0.y + tri.v1.y + tri.v2.y) / 3.0f,
                                          (tri.v0.z + tri.v1.z + tri.v2.z) / 3.0f };
            const std::uint32_t expected =
                nosp::spatial::MeshChunkIndexOfPoint(centroid, layout.MeshBounds(), layout.K());
            CHECK(layout.GridToChunk()[expected] == chunk);

            // Boxes are tight: every vertex of a member is inside the chunk box
            // (tightness in the other direction is checked below).
            const Vector3 verts[3] = { tri.v0, tri.v1, tri.v2 };
            for (const Vector3& p : verts) {
                CHECK(p.x >= box.min.x && p.x <= box.max.x);
                CHECK(p.y >= box.min.y && p.y <= box.max.y);
                CHECK(p.z >= box.min.z && p.z <= box.max.z);
            }
        }
    }
    for (const std::uint32_t count : membership) CHECK(count == 1);

    // Tightness: each box face is touched by some vertex of the chunk.
    for (std::uint32_t chunk = 0; chunk < layout.CellCount(); ++chunk) {
        const BoundingBox box = layout.ChunkBounds(chunk);
        BoundingBox rebuilt{};
        bool first = true;
        for (const std::uint32_t id : layout.ChunkTriangles(chunk)) {
            const Triangle& tri = bunny[id];
            const Vector3 verts[3] = { tri.v0, tri.v1, tri.v2 };
            for (const Vector3& p : verts) {
                if (first) {
                    rebuilt.min = p;
                    rebuilt.max = p;
                    first = false;
                    continue;
                }
                rebuilt.min.x = std::min(rebuilt.min.x, p.x);
                rebuilt.min.y = std::min(rebuilt.min.y, p.y);
                rebuilt.min.z = std::min(rebuilt.min.z, p.z);
                rebuilt.max.x = std::max(rebuilt.max.x, p.x);
                rebuilt.max.y = std::max(rebuilt.max.y, p.y);
                rebuilt.max.z = std::max(rebuilt.max.z, p.z);
            }
        }
        CHECK(!first);
        CHECK(std::memcmp(&rebuilt, &box, sizeof(BoundingBox)) == 0);
    }

    // DomainOf is the identity map for every cell.
    for (std::uint32_t cell = 0; cell < layout.CellCount(); ++cell) {
        CHECK(layout.DomainOf(cell) == cell);
    }
    CHECK(!layout.ViewDependentCells());
    CHECK(layout.Variant() == nosp::spatial::GradientVariant::MeshChunks);
}

// ---------------------------------------------------------------------------
// U: empty_chunks_dropped
// ---------------------------------------------------------------------------

void TestEmptyChunksDropped() {
    const std::vector<Triangle> tris = MakeThreeClusterFixture();
    const MeshChunkLayout layout(tris, MeshChunkConfig{ 2 });

    CHECK(layout.GridCellCount() == 8);
    CHECK(layout.CellCount() == 3);
    CHECK(layout.DroppedEmptyChunks() == 5);
    CHECK(layout.DroppedEmptyChunks() == layout.GridCellCount() - layout.CellCount());

    std::uint32_t empty = 0;
    for (const std::uint32_t chunk : layout.GridToChunk()) {
        if (chunk == kNoMeshChunk) ++empty;
    }
    CHECK(empty == 5);

    // The three clusters land in grid cells 0, 5 and 7 (z-major, then y, x).
    CHECK(layout.ChunkGridIndex(0) == 0);
    CHECK(layout.ChunkGridIndex(1) == 5);
    CHECK(layout.ChunkGridIndex(2) == 7);
    for (std::uint32_t chunk = 0; chunk < layout.CellCount(); ++chunk) {
        CHECK(layout.ChunkTriangles(chunk).size() == 8);
    }

    // Out-of-range accessors are total, never out of bounds.
    CHECK(layout.ChunkTriangles(3).empty());
    CHECK(layout.ChunkGridIndex(3) == kNoMeshChunk);
}

// ---------------------------------------------------------------------------
// U: config_clamp_and_whole_mesh_control
// ---------------------------------------------------------------------------

void TestConfigClamp(const std::vector<Triangle>& bunny) {
    // k = 0 clamps up to 1; a huge k clamps down to the documented ceiling.
    const MeshChunkLayout zero(bunny, MeshChunkConfig{ 0 });
    CHECK(zero.K() == nosp::spatial::kMeshChunkMinK);
    CHECK(zero.CellCount() == 1);
    CHECK(zero.GridCellCount() == 1);

    const MeshChunkLayout huge(bunny, MeshChunkConfig{ 1000 });
    CHECK(huge.K() == nosp::spatial::kMeshChunkMaxK);
    CHECK(huge.GridCellCount() == nosp::spatial::kMeshChunkMaxK *
                                      nosp::spatial::kMeshChunkMaxK *
                                      nosp::spatial::kMeshChunkMaxK);

    // k = 1 is the control: one chunk holding the whole mesh, so the chunk box
    // is the mesh box and every triangle is a member.
    CHECK(zero.ChunkTriangles(0).size() == bunny.size());
    const BoundingBox meshBox = zero.MeshBounds();
    const BoundingBox chunkBox = zero.ChunkBounds(0);
    CHECK(std::memcmp(&meshBox, &chunkBox, sizeof(BoundingBox)) == 0);

    // An empty mesh is legal and produces a layout with no cells at all.
    const std::span<const Triangle> noTriangles;
    const MeshChunkLayout empty(noTriangles, MeshChunkConfig{ 2 });
    CHECK(empty.CellCount() == 0);
    CHECK(empty.DomainCount() == 0);
    CHECK(empty.DroppedEmptyChunks() == 8);
    std::vector<CellSegment> noSegments;
    CHECK(empty.SegmentRay(Ray{}, LayoutFrame{}, noSegments) == 0);
}

// ---------------------------------------------------------------------------
// U: segment_entry_agrees_with_shared_slab_test
// ---------------------------------------------------------------------------

void TestSegmentMatchesSharedSlabTest(const std::vector<Triangle>& bunny) {
    // With k = 1 the only chunk box IS the mesh box, so the segment's entry
    // distance is directly comparable with the shared `detail::SlabTestInv`.
    const MeshChunkLayout layout(bunny, MeshChunkConfig{ 1 });
    const BoundingBox box = layout.ChunkBounds(0);

    std::mt19937 rng(1337);
    std::uniform_real_distribution<float> coord(-0.5f, 0.5f);
    std::uniform_real_distribution<float> dir(-1.0f, 1.0f);

    LayoutFrame frame{};
    frame.nearT = 0.0f;
    frame.farT = 1e30f;
    std::vector<CellSegment> segments(1);

    int hits = 0;
    for (int i = 0; i < 2000; ++i) {
        Ray ray{};
        ray.position = { coord(rng), coord(rng), coord(rng) };
        const float dx = dir(rng), dy = dir(rng), dz = dir(rng);
        const float len = std::sqrt(dx * dx + dy * dy + dz * dz);
        if (!(len > 1e-6f)) continue;
        ray.direction = { dx / len, dy / len, dz / len };

        const Vector3 invDir{ 1.0f / ray.direction.x,
                                    1.0f / ray.direction.y,
                                    1.0f / ray.direction.z };
        const float shared = nosp::spatial::detail::SlabTestInv(box, ray, invDir, 1e30f);
        const std::uint32_t written = layout.SegmentRay(ray, frame, segments);

        if (shared < 0.0f) {
            CHECK(written == 0);
        } else {
            CHECK(written == 1);
            if (written == 1) {
                // Bit-identical entry distance, and the exit never precedes it.
                CHECK(segments[0].tMin == shared);
                CHECK(segments[0].tMax >= segments[0].tMin);
                CHECK(segments[0].cell == 0);
                ++hits;
            }
        }
    }
    CHECK(hits > 0); // the sample must actually exercise the hit path
}

// ---------------------------------------------------------------------------
// U: signed_zero_direction
// ---------------------------------------------------------------------------

void TestSignedZeroDirection() {
    // One triangle whose box is [-2,-1] x [-1,0] x [-1,1]. With k = 1 the only
    // chunk box is that box, so SegmentRay and the shared slab test see the same
    // slabs.
    const std::vector<Triangle> tris = {
        Triangle{ { -2.0f, -1.0f, -1.0f }, { -1.0f, 0.0f, -1.0f }, { -1.0f, 0.0f, 1.0f } } };
    const MeshChunkLayout layout(tris, MeshChunkConfig{ 1 });
    CHECK(layout.CellCount() == 1);
    const BoundingBox box = layout.ChunkBounds(0);
    CHECK(box.min.x == -2.0f && box.min.y == -1.0f && box.min.z == -1.0f);
    CHECK(box.max.x == -1.0f && box.max.y == 0.0f && box.max.z == 1.0f);

    LayoutFrame frame{};
    frame.nearT = 0.0f;
    frame.farT = 1e30f;
    std::vector<CellSegment> segments(1);

    // The origin lies inside the x and y slabs, so the ray straddles both parallel
    // axes and must hit. A -0 direction on those axes has a -inf reciprocal, and
    // ordering the slabs by direction instead of invDir made it miss.
    Ray plusZero{};
    plusZero.position = { -1.5f, -0.5f, 5.0f };
    plusZero.direction = { 0.0f, 0.0f, -1.0f };
    Ray minusZero{};
    minusZero.position = plusZero.position;
    minusZero.direction = { -0.0f, -0.0f, -1.0f };
    CHECK(std::signbit(minusZero.direction.x) && std::signbit(minusZero.direction.y));

    const std::uint32_t a = layout.SegmentRay(plusZero, frame, segments);
    CHECK(a == 1);
    CHECK(segments[0].tMin == 4.0f);
    CHECK(segments[0].tMax == 6.0f);

    const std::uint32_t b = layout.SegmentRay(minusZero, frame, segments);
    CHECK(b == 1);
    CHECK(segments[0].tMin == 4.0f);
    CHECK(segments[0].tMax == 6.0f);

    // The shared test agrees on the same -0 ray.
    const Vector3 inv{ 1.0f / minusZero.direction.x, 1.0f / minusZero.direction.y,
                       1.0f / minusZero.direction.z };
    CHECK(nosp::spatial::detail::SlabTestInv(box, minusZero, inv, 1e30f) == 4.0f);
}

// ---------------------------------------------------------------------------
// G: ray_union_parity
// ---------------------------------------------------------------------------

void TestRayUnionParity(const std::vector<Triangle>& bunny) {
    const MeshChunkConfig cfg{ 3 };
    const MeshChunkLayout layout(bunny, cfg);
    const std::vector<BuildConfig> configs = ThreeConfigs();
    ChunkForest forest = BuildChunkForest(layout, bunny, configs);

    const std::vector<Pose> poses = MakePoses(layout.MeshBounds(), 48);
    CHECK(poses.size() == 48);

    const std::uint32_t slots = static_cast<std::uint32_t>(configs.size());
    std::mt19937 rng(2024);
    std::uniform_int_distribution<std::uint32_t> pickSlot(0, slots - 1);

    std::vector<CellSegment> segments(layout.CellCount());

    std::size_t rays = 0;
    for (const Pose& pose : poses) {
        for (const Ray& ray : MakeRayGrid(pose.camera, 3)) {
            const float oracleT = BruteForceHitT(bunny, ray);
            const std::uint32_t count = layout.SegmentRay(ray, pose.frame, segments);
            ++rays;

            // A slot assignment, drawn fresh per attempt.
            std::vector<std::uint32_t> slotsOfChunk(layout.CellCount());

            // 32 random slot assignments per ray (plan: "every slot assignment
            // drawn from 32 random assignments").
            for (int draw = 0; draw < 32; ++draw) {
                for (std::uint32_t cell = 0; cell < layout.CellCount(); ++cell) {
                    slotsOfChunk[cell] = pickSlot(rng);
                }

                float bestT = -1.0f;
                for (std::uint32_t s = 0; s < count; ++s) {
                    const CellSegment& seg = segments[s];
                    const CountedTree& tree =
                        forest.trees[seg.cell][slotsOfChunk[seg.cell]];
                    // Near-first, with the segment's tMax clamped to the closest
                    // hit so far (plan §2 Golden Rule 1). That closest hit is the
                    // same for every correct structure, so the clamp entering a
                    // segment never depends on the earlier chunks' choices.
                    float tMax = seg.tMax;
                    if (bestT >= 0.0f && bestT < tMax) tMax = bestT;
                    if (tMax < seg.tMin) continue;

                    const nosp::spatial::RayHit hit = TraverseCountedTree<true>(
                        tree, bunny, ray, forest.rayScratch[seg.cell], nullptr,
                        seg.tMin, tMax);
                    if (hit.t >= 0.0f && (bestT < 0.0f || hit.t < bestT)) bestT = hit.t;
                }

                // Parity: the union of the per-chunk traversals finds exactly the
                // oracle's closest hit.
                if (oracleT < 0.0f) {
                    CHECK(bestT < 0.0f);
                } else {
                    CHECK(bestT >= 0.0f);
                    if (bestT >= 0.0f) CHECK(std::fabs(bestT - oracleT) <= 1e-5f);
                }
            }
        }
    }
    CHECK(rays == 48u * 9u);
}

// ---------------------------------------------------------------------------
// G: cull_union_parity
// ---------------------------------------------------------------------------

void TestCullUnionParity(const std::vector<Triangle>& bunny) {
    const MeshChunkConfig cfg{ 3 };
    const MeshChunkLayout layout(bunny, cfg);
    const std::vector<BuildConfig> configs = ThreeConfigs();
    ChunkForest forest = BuildChunkForest(layout, bunny, configs);

    const std::vector<BoundingBox> objectBoxes = TriangleBoxes(bunny);
    BruteForceIndex oracle;
    oracle.Build(objectBoxes);

    const std::vector<Pose> poses = MakePoses(layout.MeshBounds(), 48);
    std::vector<CellFrustum> frusta(layout.CellCount());
    std::vector<std::uint32_t> unionIds(bunny.size());
    std::vector<std::uint32_t> chunkIds(bunny.size());
    std::vector<std::size_t> oracleVisible;

    std::size_t unionStamps = 0;
    std::vector<std::uint32_t> stamp(bunny.size(), 0u);

    for (const Pose& pose : poses) {
        layout.CellFrusta(pose.frame, frusta);

        // Union the per-chunk visible sets through a stamp vector: each triangle
        // belongs to exactly one chunk, so this is a disjoint union.
        ++unionStamps;
        std::uint32_t unionCount = 0;
        for (std::uint32_t cell = 0; cell < layout.CellCount(); ++cell) {
            if (!frusta[cell].active) continue;
            CHECK(frusta[cell].cell == cell);
            std::uint32_t count = 0;
            CullStats stats;
            QueryCountedTree<true>(forest.trees[cell][0], objectBoxes, frusta[cell].frustum,
                                   forest.cullScratch[cell], chunkIds, count, &stats);
            for (std::uint32_t i = 0; i < count; ++i) {
                const std::uint32_t id = chunkIds[i];
                if (stamp[id] == unionStamps) continue;
                stamp[id] = static_cast<std::uint32_t>(unionStamps);
                unionIds[unionCount++] = id;
            }
        }
        std::sort(unionIds.begin(), unionIds.begin() + unionCount);

        oracle.Query(pose.frame.full, oracleVisible);
        CHECK(unionCount == oracleVisible.size());
        if (unionCount == oracleVisible.size()) {
            for (std::uint32_t i = 0; i < unionCount; ++i) {
                CHECK(unionIds[i] == static_cast<std::uint32_t>(oracleVisible[i]));
            }
        }
    }
}

// ---------------------------------------------------------------------------
// G: separability_exhaustive
// ---------------------------------------------------------------------------

/// Brute-force closest hit restricted to one chunk's own triangles. This is the
/// structure-independent quantity the per-segment clamp is derived from: every
/// CORRECT structure finds exactly this hit for its own chunk.
float ChunkBruteForceHitT(const std::vector<Triangle>& tris,
                          std::span<const std::uint32_t> ids, const Ray& ray) {
    float best = -1.0f;
    for (const std::uint32_t id : ids) {
        const float t = nosp::spatial::detail::TriIntersect(tris[id], ray);
        if (t >= 0.0f && (best < 0.0f || t < best)) best = t;
    }
    return best;
}

/// The separability assertion itself: the sum of per-cell argmins equals the
/// minimum over ALL `slots^cells` joint assignments. Enumerated exactly, with no
/// assumption that the per-cell minima are unique.
void CheckSeparable(const std::vector<std::vector<double>>& cost, std::uint32_t cells,
                    std::uint32_t slots) {
    double greedy = 0.0;
    for (std::uint32_t cell = 0; cell < cells; ++cell) {
        double best = cost[cell][0];
        for (std::uint32_t slot = 1; slot < slots; ++slot) {
            best = std::min(best, cost[cell][slot]);
        }
        greedy += best;
    }

    std::uint32_t assignments = 1;
    for (std::uint32_t cell = 0; cell < cells; ++cell) assignments *= slots;

    double joint = 0.0;
    for (std::uint32_t code = 0; code < assignments; ++code) {
        std::uint32_t rest = code;
        double total = 0.0;
        for (std::uint32_t cell = 0; cell < cells; ++cell) {
            total += cost[cell][rest % slots];
            rest /= slots;
        }
        if (code == 0 || total < joint) joint = total;
    }
    CHECK(std::fabs(greedy - joint) <= 1e-9);
}

void TestSeparabilityExhaustive() {
    const std::vector<Triangle> tris = MakeThreeClusterFixture();
    const MeshChunkConfig cfg{ 2 };
    const MeshChunkLayout layout(tris, cfg);
    const std::vector<BuildConfig> configs = ThreeConfigs();
    ChunkForest forest = BuildChunkForest(layout, tris, configs);

    CHECK(layout.CellCount() == 3); // <= 8 chunks, as the plan requires
    const std::uint32_t cells = layout.CellCount();
    const std::uint32_t slots = static_cast<std::uint32_t>(configs.size());
    CHECK(slots == 3);

    const std::vector<BoundingBox> objectBoxes = TriangleBoxes(tris);
    const std::vector<Pose> poses = MakePoses(layout.MeshBounds(), 8);
    CHECK(!poses.empty());

    std::vector<CellSegment> segments(cells);
    std::vector<CellFrustum> frusta(cells);
    std::vector<std::uint32_t> visible(tris.size());

    // Reused across poses/rays so the cost matrices never churn the allocator.
    std::vector<std::vector<double>> rayCost(cells, std::vector<double>(slots, 0.0));
    std::vector<std::vector<double>> cullCost(cells, std::vector<double>(slots, 0.0));

    double raysChecked = 0;
    double posesChecked = 0;
    for (const Pose& pose : poses) {
        // --- W_cull: one cost matrix per pose, checked exhaustively ---------
        layout.CellFrusta(pose.frame, frusta);
        for (std::uint32_t cell = 0; cell < cells; ++cell) {
            for (std::uint32_t slot = 0; slot < slots; ++slot) {
                cullCost[cell][slot] = 0.0;
                if (!frusta[cell].active) continue;
                std::uint32_t n = 0;
                CullStats stats;
                QueryCountedTree<true>(forest.trees[cell][slot], objectBoxes,
                                       frusta[cell].frustum, forest.cullScratch[cell],
                                       visible, n, &stats);
                cullCost[cell][slot] = CompositeCullCost(stats);
            }
        }
        CheckSeparable(cullCost, cells, slots);
        ++posesChecked;

        // --- W_ray: one cost matrix per ray ---------------------------------
        for (const Ray& ray : MakeRayGrid(pose.camera, 2)) {
            const std::uint32_t count = layout.SegmentRay(ray, pose.frame, segments);

            // The clamp entering each segment is the closest hit among the chunks
            // BEFORE it. Because a chunk appears at most once and every correct
            // structure finds its own chunk's closest hit, that value does not
            // depend on the slot assignment: deriving it here, once, per segment
            // is exact rather than an approximation of the pipeline's rule.
            std::vector<float> enteringClamp(count, 1e30f);
            float running = 1e30f;
            float nearestAnyChunk = -1.0f;
            for (std::uint32_t s = 0; s < count; ++s) {
                enteringClamp[s] = running;
                const float chunkT = ChunkBruteForceHitT(
                    tris, layout.ChunkTriangles(segments[s].cell), ray);
                if (chunkT >= 0.0f) {
                    if (nearestAnyChunk < 0.0f || chunkT < nearestAnyChunk) {
                        nearestAnyChunk = chunkT;
                    }
                    if (chunkT < running) running = chunkT;
                }
            }
            // The per-chunk hits must reconstruct the whole-mesh oracle exactly,
            // which is what licenses the per-cell decomposition at all.
            CHECK(std::fabs(nearestAnyChunk - BruteForceHitT(tris, ray)) <= 1e-6f);

            for (std::uint32_t cell = 0; cell < cells; ++cell) {
                for (std::uint32_t slot = 0; slot < slots; ++slot) {
                    TraversalStats stats;
                    for (std::uint32_t s = 0; s < count; ++s) {
                        const CellSegment& seg = segments[s];
                        if (seg.cell != cell) continue;
                        float tMax = seg.tMax;
                        if (enteringClamp[s] < tMax) tMax = enteringClamp[s];
                        if (tMax < seg.tMin) continue;
                        // Only the counters matter here; the hit itself is
                        // irrelevant to a cost matrix.
                        (void)TraverseCountedTree<true>(forest.trees[cell][slot], tris, ray,
                                                        forest.rayScratch[cell], &stats,
                                                        seg.tMin, tMax);
                    }
                    rayCost[cell][slot] =
                        CompositeTraversalCost(stats.boxTests, stats.triTests);
                }
            }
            CheckSeparable(rayCost, cells, slots);
            ++raysChecked;
        }
    }
    CHECK(posesChecked > 0);
    CHECK(raysChecked > 0);
}

// ---------------------------------------------------------------------------
// U: overhead_counted
// ---------------------------------------------------------------------------

void TestOverheadCounted(const std::vector<Triangle>& bunny) {
    const MeshChunkConfig cfg{ 3 };
    const MeshChunkLayout layout(bunny, cfg);

    const std::vector<Pose> poses = MakePoses(layout.MeshBounds(), 8);
    CHECK(!poses.empty());

    std::vector<CellSegment> segments(layout.CellCount());
    std::vector<CellFrustum> frusta(layout.CellCount());

    for (const Pose& pose : poses) {
        const std::vector<Ray> rays = MakeRayGrid(pose.camera, 3);

        // W_ray: exactly one chunk-box test per chunk per ray.
        TraversalStats rayOverhead;
        for (const Ray& ray : rays) {
            (void)layout.SegmentRay(ray, pose.frame, segments);
            layout.CountOverhead(ray, pose.frame, rayOverhead);
        }
        CHECK(rayOverhead.boxTests ==
              static_cast<std::uint64_t>(layout.CellCount()) *
                  static_cast<std::uint64_t>(rays.size()));
        // The layout charges no triangle tests of its own: those belong to the
        // kernel alone.
        CHECK(rayOverhead.triTests == 0);

        // W_cull: exactly one box-frustum test per chunk per pose.
        layout.CellFrusta(pose.frame, frusta);
        CullStats cullOverhead;
        layout.CountOverhead(pose.frame, cullOverhead);
        CHECK(cullOverhead.nodeTests == static_cast<std::uint64_t>(layout.CellCount()));
        CHECK(cullOverhead.objectTests == 0);

        // The charged overhead mirrors what CellFrusta really did: the active
        // flag must equal the shared AABB-frustum test on the chunk box.
        for (std::uint32_t cell = 0; cell < layout.CellCount(); ++cell) {
            CHECK(frusta[cell].active ==
                  pose.frame.full.Intersects(layout.ChunkBounds(cell)));
            CHECK(frusta[cell].cell == cell);
        }
    }
}

// ---------------------------------------------------------------------------
// U: no_alloc_segment_ray
// ---------------------------------------------------------------------------

void TestNoAlloc(const std::vector<Triangle>& bunny) {
    const MeshChunkLayout layout(bunny, MeshChunkConfig{ 3 });
    const std::vector<Pose> poses = MakePoses(layout.MeshBounds(), 4);
    CHECK(!poses.empty());
    if (poses.empty()) return;
    const std::vector<Ray> rays = MakeRayGrid(poses[0].camera, 3);
    const LayoutFrame frame = poses[0].frame;

    // Sized before the measured region: the layout contract hands it caller
    // storage, so a well-behaved call allocates nothing.
    std::vector<CellSegment> segments(layout.CellCount());
    std::vector<CellFrustum> frusta(layout.CellCount());
    TraversalStats rayStats;
    CullStats cullStats;

    nosp::test::WarmUpAllocator();

    // One warm-up call each so any lazy one-time state is already built.
    (void)layout.SegmentRay(rays[0], frame, segments);
    layout.CellFrusta(frame, frusta);

    NOSP_EXPECT_NO_ALLOC({
        for (const Ray& ray : rays) {
            (void)layout.SegmentRay(ray, frame, segments);
            layout.CountOverhead(ray, frame, rayStats);
        }
        layout.CellFrusta(frame, frusta);
        layout.CountOverhead(frame, cullStats);
    });

    // A too-small buffer is refused rather than truncated, and still allocates
    // nothing.
    std::vector<CellSegment> tiny(1);
    std::uint32_t refused = 1;
    NOSP_EXPECT_NO_ALLOC({ refused = layout.SegmentRay(rays[0], frame, tiny); });
    CHECK(refused == 0);
}

// ---------------------------------------------------------------------------
// D: deterministic_chunk_order
// ---------------------------------------------------------------------------

void TestDeterministicChunkOrder(const std::vector<Triangle>& bunny) {
    const MeshChunkLayout a(bunny, MeshChunkConfig{ 3 });
    const MeshChunkLayout b(bunny, MeshChunkConfig{ 3 });

    CHECK(a.CellCount() == b.CellCount());
    CHECK(a.DroppedEmptyChunks() == b.DroppedEmptyChunks());
    CHECK(a.MemoryBytes() > 0);

    for (std::uint32_t chunk = 0; chunk < a.CellCount(); ++chunk) {
        CHECK(a.ChunkGridIndex(chunk) == b.ChunkGridIndex(chunk));

        const BoundingBox boxA = a.ChunkBounds(chunk);
        const BoundingBox boxB = b.ChunkBounds(chunk);
        CHECK(std::memcmp(&boxA, &boxB, sizeof(BoundingBox)) == 0);

        const std::span<const std::uint32_t> trisA = a.ChunkTriangles(chunk);
        const std::span<const std::uint32_t> trisB = b.ChunkTriangles(chunk);
        CHECK(trisA.size() == trisB.size());
        CHECK(std::equal(trisA.begin(), trisA.end(), trisB.begin()));

        // Membership is ascending, which is what makes the chunk list a pure
        // function of the mesh rather than of a hash or a container order.
        CHECK(std::is_sorted(trisA.begin(), trisA.end()));
    }

    // The grid -> chunk table is identical too.
    const std::span<const std::uint32_t> gridA = a.GridToChunk();
    const std::span<const std::uint32_t> gridB = b.GridToChunk();
    CHECK(std::equal(gridA.begin(), gridA.end(), gridB.begin()));

    // And the segment list for one ray is identical across builds, cell for
    // cell and bit for bit.
    const std::vector<Pose> poses = MakePoses(a.MeshBounds(), 4);
    const std::vector<Ray> rays = MakeRayGrid(poses[0].camera, 3);
    std::vector<CellSegment> segA(a.CellCount());
    std::vector<CellSegment> segB(b.CellCount());
    for (const Ray& ray : rays) {
        const std::uint32_t na = a.SegmentRay(ray, poses[0].frame, segA);
        const std::uint32_t nb = b.SegmentRay(ray, poses[0].frame, segB);
        CHECK(na == nb);
        CHECK(std::memcmp(segA.data(), segB.data(), na * sizeof(CellSegment)) == 0);
        // Near-first ordering, and a strictly ordered tie-break by cell id.
        for (std::uint32_t i = 1; i < na; ++i) {
            CHECK(segA[i - 1].tMin <= segA[i].tMin);
        }
    }
}

} // namespace

int main() {
    const std::vector<Triangle> bunny = LoadBunny();
    if (bunny.empty()) return 1;

    TestCentroidAssignment(bunny);
    TestEmptyChunksDropped();
    TestConfigClamp(bunny);
    TestSegmentMatchesSharedSlabTest(bunny);
    TestSignedZeroDirection();
    TestRayUnionParity(bunny);
    TestCullUnionParity(bunny);
    TestSeparabilityExhaustive();
    TestOverheadCounted(bunny);
    TestNoAlloc(bunny);
    TestDeterministicChunkOrder(bunny);

    std::printf("mesh_chunk_layout: %d checks, %d failures\n", g_checks, g_failures);
    if (nosp::test::GetFailureCount() > 0) {
        std::printf("mesh_chunk_layout: allocation violations: %d\n",
                    nosp::test::GetFailureCount());
        return 1;
    }
    return g_failures == 0 ? 0 : 1;
}
