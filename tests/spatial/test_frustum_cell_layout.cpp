// Tests for variant C of the partitioner-gradient cell layout
// (plan_partitioner_gradient_frustum_cells.md Stage 3), one test per plan row:
//   U    cell_indexing            CellOf is a bijection onto 0..T^2 S - 1 (and the
//                                 inverses invert it); config clamping
//   U    slice_boundaries         uniform and log boundaries match closed forms;
//                                 monotone; t_0 = sliceNear, t_S = sliceFar
//   U    subfrustum_tiling        T = S = 1 equals the shared full frustum plane by
//                                 plane; for T = 2 sample points inside the full
//                                 frustum fall in exactly one cell frustum
//        (+ segments_match_frusta  every ray segment lies inside its own cell
//                                 frustum: the two workloads cut the view alike)
//   G    ray_parity               front-to-back composed closest hit under 32 random
//                                 slot assignments == brute force, 48 poses
//   G    per_cell_cull_parity     each cell's visible set == BruteForce on that
//                                 sub-frustum, every slot, 100%
//   E/G  union_vs_full_frustum    extra / missing objects vs the full-frustum
//                                 BruteForce, reported per configuration; the
//                                 labeler's own diagnostics must equal an
//                                 independent recomputation (gated)
//   G    separability_exhaustive  T = 2, S = 2 (8 cells), n = 3: for every one of
//                                 the 3^8 joint assignments the SIMULATED joint cost
//                                 equals the sum of the per-cell table entries, so
//                                 the sum of per-cell argmins == the joint minimum,
//                                 both workloads
//   U    overhead_counted         restart root tests and duplicate object tests are
//                                 counted, land in the overhead fields, and the net
//                                 per-slot total equals the raw kernel total
//   U    no_alloc                 NOSP_EXPECT_NO_ALLOC around SegmentRay, CellFrusta,
//                                 the union helpers and LabelPose
//
// The geometry is the canonical Stanford Bunny; a missing asset is a hard
// failure (no synthetic substitute).

#include "NoAllocTestHarness.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/FrustumCellLayout.hpp"
#include "nosp/spatial/PartitionerBucket.hpp"
#include "nosp/spatial/PartitionerGradientLabeler.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <random>
#include <vector>

using nosp::spatial::BruteForceIndex;
using nosp::spatial::BucketSlotSpec;
using nosp::spatial::CellCounts;
using nosp::spatial::CellFrustum;
using nosp::spatial::CellSegment;
using nosp::spatial::CountedScratch;
using nosp::spatial::CountedTree;
using nosp::spatial::CullScratch;
using nosp::spatial::CullStats;
using nosp::spatial::EntrantId;
using nosp::spatial::Frustum;
using nosp::spatial::FrustumCellConfig;
using nosp::spatial::FrustumCellLayout;
using nosp::spatial::GradientConfig;
using nosp::spatial::GradientPoseRecord;
using nosp::spatial::GradientScratch;
using nosp::spatial::LayoutFrame;
using nosp::spatial::PartitionConfig;
using nosp::spatial::PartitionerBucket;
using nosp::spatial::PartitionerGradientLabeler;
using nosp::spatial::QueryCountedTree;
using nosp::spatial::SliceSpacing;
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
// Fixtures
// ---------------------------------------------------------------------------

std::vector<Triangle> LoadBunny() {
    const nosp::render::MeshLoadResult loaded = nosp::render::LoadBunnyMesh();
    if (!loaded.ok) {
        std::fprintf(stderr, "FATAL: canonical bunny not found (%s)\n",
                     nosp::render::kBunnyAssetRelativePath);
        return {};
    }
    return loaded.mesh.triangles;
}

BoundingBox MeshBounds(const std::vector<Triangle>& tris) {
    BoundingBox b{ tris[0].v0, tris[0].v0 };
    for (const Triangle& t : tris) {
        for (const Vector3& p : { t.v0, t.v1, t.v2 }) {
            b.min.x = std::min(b.min.x, p.x);
            b.min.y = std::min(b.min.y, p.y);
            b.min.z = std::min(b.min.z, p.z);
            b.max.x = std::max(b.max.x, p.x);
            b.max.y = std::max(b.max.y, p.y);
            b.max.z = std::max(b.max.z, p.z);
        }
    }
    return b;
}

/// 3 shells (0.4 = camera inside the bounding sphere, 1, 4) x 16 directions.
std::vector<Camera3D> MakeCameras(const BoundingBox& bounds, int directions) {
    nosp::camera::OrbitParams params;
    params.count = directions;
    params.radiusMode = nosp::camera::RadiusMode::Shells;
    params.radiusScales = { 0.4f, 1.0f, 4.0f };
    std::vector<Camera3D> cameras;
    for (const nosp::camera::OrbitPose& pose : nosp::camera::OrbitRig::Generate(bounds, params)) {
        cameras.push_back(pose.camera);
    }
    return cameras;
}

/// Brute-force closest hit (the ray oracle), the kernels' `t >= 0` predicate.
float BruteForceHitT(const std::vector<Triangle>& tris, const Ray& ray) {
    float best = -1.0f;
    for (const Triangle& tri : tris) {
        const float t = nosp::spatial::detail::TriIntersect(tri, ray);
        if (t >= 0.0f && (best < 0.0f || t < best)) best = t;
    }
    return best;
}

bool PointInFrustum(const Frustum& f, const Vector3& p, float slack = 0.0f) {
    for (const auto& plane : f.planes) {
        if (plane.SignedDistance(p) < -slack) return false;
    }
    return true;
}

float MinAbsPlaneDistance(const Frustum& f, const Vector3& p) {
    float best = 1e30f;
    for (const auto& plane : f.planes) best = std::min(best, std::fabs(plane.SignedDistance(p)));
    return best;
}

/// The n = 3 bucket used by the exhaustive fixture: three genuinely different
/// SAH trees (leaf 4 / 8 / 16), fast enough to enumerate 3^8 assignments.
std::vector<BucketSlotSpec> ThreeSahSpecs() {
    const auto sah = static_cast<std::uint16_t>(EntrantId::FlatBvhSah);
    return { { sah, 4, "flatbvh-sah-leaf4" }, { sah, 8, "flatbvh-sah-leaf8" },
             { sah, 16, "flatbvh-sah-leaf16" } };
}

std::vector<BucketSlotSpec> DefaultSpecs() {
    const auto span = PartitionerBucket::DefaultSpecs();
    return std::vector<BucketSlotSpec>(span.begin(), span.end());
}

GradientConfig SmallConfig(std::uint32_t rays) {
    GradientConfig g{};
    g.rays = rays;
    return g;
}

const char* SpacingName(SliceSpacing s) { return s == SliceSpacing::Log ? "log" : "uniform"; }

// ---------------------------------------------------------------------------
// U: cell_indexing
// ---------------------------------------------------------------------------

void TestCellIndexing() {
    for (const std::uint32_t T : { 1u, 2u, 3u, 4u }) {
        for (const std::uint32_t S : { 1u, 2u, 3u, 4u }) {
            const FrustumCellLayout layout(FrustumCellConfig{ T, S, SliceSpacing::Uniform });
            CHECK(layout.CellCount() == T * T * S);
            CHECK(layout.DomainCount() == 1);
            CHECK(layout.ViewDependentCells());
            CHECK(layout.ChargesRepeatQueriesAsOverhead());
            std::vector<int> hit(layout.CellCount(), 0);
            for (std::uint32_t ty = 0; ty < T; ++ty) {
                for (std::uint32_t tx = 0; tx < T; ++tx) {
                    for (std::uint32_t s = 0; s < S; ++s) {
                        const std::uint32_t cell = layout.CellOf(tx, ty, s);
                        CHECK(cell < layout.CellCount());
                        if (cell >= layout.CellCount()) continue;
                        ++hit[cell];
                        CHECK(layout.TileXOf(cell) == tx);
                        CHECK(layout.TileYOf(cell) == ty);
                        CHECK(layout.SliceOf(cell) == s);
                        CHECK(layout.DomainOf(cell) == 0);
                    }
                }
            }
            for (const int h : hit) CHECK(h == 1); // onto + injective = bijection
        }
    }
    // Clamping: out-of-range configs become the documented bounds.
    const FrustumCellLayout low(FrustumCellConfig{ 0, 0, SliceSpacing::Log });
    CHECK(low.Config().tiles == nosp::spatial::kFrustumCellMinTiles);
    CHECK(low.Config().slices == nosp::spatial::kFrustumCellMinSlices);
    const FrustumCellLayout high(FrustumCellConfig{ 99, 99, SliceSpacing::Uniform });
    CHECK(high.Config().tiles == nosp::spatial::kFrustumCellMaxTiles);
    CHECK(high.Config().slices == nosp::spatial::kFrustumCellMaxSlices);
}

// ---------------------------------------------------------------------------
// U: slice_boundaries
// ---------------------------------------------------------------------------

void TestSliceBoundaries() {
    LayoutFrame frame{};
    frame.sliceNear = 0.5f;
    frame.sliceFar = 2.0f;
    frame.sceneRadius = 1.0f;

    for (const std::uint32_t S : { 1u, 2u, 3u, 4u }) {
        const FrustumCellLayout uni(FrustumCellConfig{ 2, S, SliceSpacing::Uniform });
        const FrustumCellLayout log(FrustumCellConfig{ 2, S, SliceSpacing::Log });
        CHECK(uni.SliceBoundary(frame, 0) == frame.sliceNear);
        CHECK(uni.SliceBoundary(frame, S) == frame.sliceFar);
        CHECK(log.SliceBoundary(frame, 0) == frame.sliceNear);
        CHECK(log.SliceBoundary(frame, S) == frame.sliceFar);
        for (std::uint32_t s = 0; s <= S; ++s) {
            const double f = static_cast<double>(s) / S;
            CHECK(std::fabs(uni.SliceBoundary(frame, s) - (0.5 + 1.5 * f)) <= 1e-6);
            // base = max(sliceNear, 0.05 * R) = 0.5; ratio 4.
            CHECK(std::fabs(log.SliceBoundary(frame, s) - 0.5 * std::pow(4.0, f)) <= 1e-6);
            if (s > 0) {
                CHECK(uni.SliceBoundary(frame, s) > uni.SliceBoundary(frame, s - 1));
                CHECK(log.SliceBoundary(frame, s) > log.SliceBoundary(frame, s - 1));
            }
        }
    }

    // Camera inside the sphere: sliceNear sits at the near plane, so the log
    // progression starts at the documented floor eps * R instead.
    LayoutFrame close = frame;
    close.sliceNear = 1e-3f;
    const FrustumCellLayout log4(FrustumCellConfig{ 2, 4, SliceSpacing::Log });
    const double base = nosp::spatial::kLogSliceEpsilon * 1.0;
    CHECK(log4.SliceBoundary(close, 0) == close.sliceNear);
    for (std::uint32_t s = 1; s < 4; ++s) {
        CHECK(std::fabs(log4.SliceBoundary(close, s) - base * std::pow(2.0 / base, s / 4.0)) <= 1e-6);
    }

    // Degenerate range: interior boundaries collapse onto sliceNear, never cross.
    LayoutFrame flat = frame;
    flat.sliceFar = flat.sliceNear;
    for (std::uint32_t s = 0; s <= 4; ++s) CHECK(log4.SliceBoundary(flat, s) == flat.sliceNear);
}

// ---------------------------------------------------------------------------
// U: subfrustum_tiling (+ segments_match_frusta)
// ---------------------------------------------------------------------------

void TestSubfrustumTiling(const std::vector<Triangle>& bunny) {
    const FrustumCellLayout whole(FrustumCellConfig{ 1, 1, SliceSpacing::Uniform });
    const PartitionerGradientLabeler labeler(bunny, whole, PartitionConfig{}, ThreeSahSpecs(),
                                             SmallConfig(8));
    const std::vector<Camera3D> cameras = MakeCameras(MeshBounds(bunny), 16);
    CHECK(cameras.size() == 48);

    // T = S = 1 reproduces the shared extractor's frustum exactly.
    std::vector<CellFrustum> one(1);
    for (const Camera3D& camera : cameras) {
        LayoutFrame frame{};
        labeler.MakeFrame(camera, frame);
        whole.CellFrusta(frame, one);
        CHECK(one[0].active);
        for (int p = 0; p < 6; ++p) {
            const auto& a = one[0].frustum.planes[p];
            const auto& b = frame.full.planes[p];
            CHECK(std::fabs(a.normal.x - b.normal.x) <= 1e-6f);
            CHECK(std::fabs(a.normal.y - b.normal.y) <= 1e-6f);
            CHECK(std::fabs(a.normal.z - b.normal.z) <= 1e-6f);
            CHECK(std::fabs(a.distance - b.distance) <= 1e-6f);
        }
    }

    // T = 2 (and T = 4 x S = 3 log): random points inside the full frustum and
    // the mesh's depth range fall in exactly one cell frustum; and each ray
    // segment's interior lies in its own cell's frustum.
    std::mt19937 rng(1337);
    std::uniform_real_distribution<float> unit(-1.0f, 1.0f);
    std::uniform_real_distribution<float> depth01(0.0f, 1.0f);
    for (const FrustumCellConfig cfg : { FrustumCellConfig{ 2, 1, SliceSpacing::Uniform },
                                         FrustumCellConfig{ 2, 2, SliceSpacing::Uniform },
                                         FrustumCellConfig{ 4, 3, SliceSpacing::Log } }) {
        const FrustumCellLayout layout(cfg);
        std::vector<CellFrustum> frusta(layout.CellCount());
        std::vector<CellSegment> segments(layout.CellCount());
        std::vector<Ray> rays(64);
        std::size_t samples = 0, exactlyOne = 0, segChecks = 0, segInside = 0;
        for (const Camera3D& camera : cameras) {
            LayoutFrame frame{};
            labeler.MakeFrame(camera, frame);
            layout.CellFrusta(frame, frusta);

            const Vector3 f = { camera.target.x - camera.position.x, camera.target.y - camera.position.y,
                                camera.target.z - camera.position.z };
            const float fl = std::sqrt(f.x * f.x + f.y * f.y + f.z * f.z);
            const Vector3 fwd{ f.x / fl, f.y / fl, f.z / fl };
            Vector3 right{ fwd.y * camera.up.z - fwd.z * camera.up.y, fwd.z * camera.up.x - fwd.x * camera.up.z,
                           fwd.x * camera.up.y - fwd.y * camera.up.x };
            const float rl = std::sqrt(right.x * right.x + right.y * right.y + right.z * right.z);
            right = { right.x / rl, right.y / rl, right.z / rl };
            const Vector3 up{ right.y * fwd.z - right.z * fwd.y, right.z * fwd.x - right.x * fwd.z,
                              right.x * fwd.y - right.y * fwd.x };
            const float tanV = std::tan(camera.fovy * 0.017453292f * 0.5f);

            for (int i = 0; i < 200; ++i) {
                const float d = frame.sliceNear * 0.5f +
                                depth01(rng) * (frame.sliceFar * 1.5f - frame.sliceNear * 0.5f);
                const float u = unit(rng) * tanV * d, v = unit(rng) * tanV * d;
                const Vector3 p{ camera.position.x + fwd.x * d + right.x * u + up.x * v,
                                 camera.position.y + fwd.y * d + right.y * u + up.y * v,
                                 camera.position.z + fwd.z * d + right.z * u + up.z * v };
                if (!PointInFrustum(frame.full, p)) continue;
                // Points within float noise of a cell plane are on a shared face.
                bool nearFace = false;
                for (const CellFrustum& cf : frusta) {
                    if (MinAbsPlaneDistance(cf.frustum, p) < 1e-5f) nearFace = true;
                }
                if (nearFace) continue;
                ++samples;
                int inside = 0;
                for (const CellFrustum& cf : frusta) {
                    if (cf.active && PointInFrustum(cf.frustum, p)) ++inside;
                }
                if (inside == 1) ++exactlyOne;
                CHECK(inside == 1);
            }

            labeler.BuildRayGrid(frame, 8, rays);
            for (const Ray& ray : rays) {
                const std::uint32_t n = layout.SegmentRay(ray, frame, segments);
                CHECK(n >= 1);
                for (std::uint32_t s = 0; s < n; ++s) {
                    if (s > 0) CHECK(segments[s].tMin == segments[s - 1].tMax); // no gap
                    const float tMax = std::min(segments[s].tMax, frame.sliceFar * 2.0f);
                    if (!(tMax > segments[s].tMin)) continue;
                    const float t = 0.5f * (segments[s].tMin + tMax);
                    const Vector3 p{ ray.position.x + ray.direction.x * t,
                                     ray.position.y + ray.direction.y * t,
                                     ray.position.z + ray.direction.z * t };
                    if (!PointInFrustum(frame.full, p)) continue;
                    ++segChecks;
                    const bool in = PointInFrustum(frusta[segments[s].cell].frustum, p, 1e-6f);
                    if (in) ++segInside;
                    CHECK(in);
                }
                CHECK(segments[0].tMin == frame.nearT);
                CHECK(segments[n - 1].tMax == frame.farT);
            }
        }
        std::printf("subfrustum_tiling T=%u S=%u %s: %zu/%zu points in exactly one cell; "
                    "%zu/%zu segment midpoints inside their own cell\n",
                    cfg.tiles, cfg.slices, SpacingName(cfg.spacing), exactlyOne, samples,
                    segInside, segChecks);
        CHECK(samples > 1000);
        CHECK(segChecks > 100);
    }
}

// ---------------------------------------------------------------------------
// G: ray_parity
// ---------------------------------------------------------------------------

void TestRayParity(const std::vector<Triangle>& bunny) {
    for (const FrustumCellConfig cfg : { FrustumCellConfig{ 4, 4, SliceSpacing::Uniform },
                                         FrustumCellConfig{ 2, 3, SliceSpacing::Log } }) {
        const FrustumCellLayout layout(cfg);
        const PartitionerGradientLabeler labeler(bunny, layout, PartitionConfig{}, DefaultSpecs(),
                                                 SmallConfig(8));
        const PartitionerBucket& bucket = labeler.Bucket();
        const std::uint32_t slots = bucket.Size();
        CHECK(slots >= 3);
        CountedScratch scratch;
        CountedTree sizing{};
        sizing.nodes.assign(bucket.MaxNodeCount(), {});
        sizing.nodes[0].childCount = static_cast<std::uint16_t>(bucket.MaxChildCount());
        scratch.Reserve(sizing);

        const std::vector<Camera3D> cameras = MakeCameras(MeshBounds(bunny), 16);
        std::mt19937 rng(2024);
        std::uniform_int_distribution<std::uint32_t> pick(0, slots - 1);
        std::vector<CellSegment> segments(layout.CellCount());
        std::vector<std::uint32_t> assign(layout.CellCount());
        std::vector<Ray> rays(64);
        std::size_t compared = 0, agree = 0, hits = 0;
        for (const Camera3D& camera : cameras) {
            LayoutFrame frame{};
            labeler.MakeFrame(camera, frame);
            labeler.BuildRayGrid(frame, 8, rays);
            for (const Ray& ray : rays) {
                const float oracle = BruteForceHitT(bunny, ray);
                if (oracle >= 0.0f) ++hits;
                const std::uint32_t n = layout.SegmentRay(ray, frame, segments);
                for (int draw = 0; draw < 32; ++draw) {
                    for (std::uint32_t& a : assign) a = pick(rng);
                    float best = -1.0f;
                    for (std::uint32_t s = 0; s < n && best < 0.0f; ++s) {
                        // Front to back; the ray stops at the slice of its first hit.
                        const nosp::spatial::RayHit hit = TraverseCountedTree<false>(
                            *bucket.Tree(static_cast<std::uint16_t>(assign[segments[s].cell])),
                            bunny, ray, scratch, nullptr, segments[s].tMin, segments[s].tMax);
                        best = hit.t;
                    }
                    ++compared;
                    const bool ok = (oracle < 0.0f) ? (best < 0.0f)
                                                    : (best >= 0.0f &&
                                                       std::fabs(best - oracle) <= 1e-5f * std::max(1.0f, oracle));
                    if (ok) ++agree;
                    CHECK(ok);
                }
            }
        }
        std::printf("ray_parity T=%u S=%u %s: %zu/%zu composed hits == brute force "
                    "(48 poses x 64 rays x 32 assignments; %zu rays hit)\n",
                    cfg.tiles, cfg.slices, SpacingName(cfg.spacing), agree, compared, hits);
        CHECK(hits > 0);
    }
}

// ---------------------------------------------------------------------------
// G: per_cell_cull_parity  and  E/G: union_vs_full_frustum
// ---------------------------------------------------------------------------

void TestCullParityAndUnion(const std::vector<Triangle>& bunny) {
    const std::vector<Camera3D> cameras = MakeCameras(MeshBounds(bunny), 16);
    for (const std::uint32_t T : { 2u, 4u }) {
        for (const std::uint32_t S : { 2u, 3u, 4u }) {
            for (const SliceSpacing spacing : { SliceSpacing::Uniform, SliceSpacing::Log }) {
                const FrustumCellLayout layout(FrustumCellConfig{ T, S, spacing });
                const PartitionerGradientLabeler labeler(bunny, layout, PartitionConfig{},
                                                         DefaultSpecs(), SmallConfig(4));
                const PartitionerBucket& bucket = labeler.Bucket();
                const auto boxes = bucket.ObjectBoxes();
                BruteForceIndex oracle;
                oracle.Build(boxes);

                CullScratch scratch;
                CountedTree sizing{};
                sizing.nodes.assign(bucket.MaxNodeCount(), {});
                sizing.nodes[0].childCount = static_cast<std::uint16_t>(bucket.MaxChildCount());
                scratch.Reserve(sizing, boxes.size());
                CHECK(scratch.IsReservedFor(sizing, boxes.size()));

                GradientScratch gs;
                labeler.ReserveScratch(gs);
                GradientPoseRecord record;
                labeler.ResizeRecord(record);

                std::vector<CellFrustum> frusta(layout.CellCount());
                std::vector<std::uint32_t> visible(boxes.size());
                std::vector<std::size_t> cellOracle, fullOracle;
                std::vector<char> inUnion(boxes.size());
                std::size_t cellQueries = 0, cellParity = 0;
                std::uint64_t extraTotal = 0, missingTotal = 0, posesMissing = 0;
                std::uint32_t poseId = 0;
                for (const Camera3D& camera : cameras) {
                    LayoutFrame frame{};
                    labeler.MakeFrame(camera, frame);
                    layout.CellFrusta(frame, frusta);
                    std::fill(inUnion.begin(), inUnion.end(), 0);
                    std::uint64_t duplicates = 0;
                    for (const CellFrustum& cf : frusta) {
                        if (!cf.active) continue;
                        oracle.Query(cf.frustum, cellOracle);
                        std::sort(cellOracle.begin(), cellOracle.end());
                        for (std::uint16_t slot = 0; slot < bucket.Size(); ++slot) {
                            std::uint32_t count = 0;
                            QueryCountedTree<false>(*bucket.Tree(slot), boxes, cf.frustum, scratch,
                                                    visible, count, nullptr);
                            ++cellQueries;
                            bool same = (count == cellOracle.size());
                            for (std::uint32_t i = 0; same && i < count; ++i) {
                                same = (visible[i] == cellOracle[i]);
                            }
                            if (same) ++cellParity;
                            CHECK(same);
                        }
                        for (const std::size_t id : cellOracle) {
                            if (inUnion[id]) ++duplicates;
                            inUnion[id] = 1;
                        }
                    }
                    oracle.Query(frame.full, fullOracle);
                    std::uint32_t missing = 0, fullCount = 0, unionCount = 0;
                    for (const std::size_t id : fullOracle) {
                        ++fullCount;
                        if (!inUnion[id]) {
                            ++missing;
                            if (missingTotal + missing <= 5) {
                                std::printf("  union_vs_full T=%u S=%u %s pose %u: object %zu is "
                                            "in the full-frustum set but in no cell\n",
                                            T, S, SpacingName(spacing), poseId, id);
                            }
                        }
                    }
                    for (const char c : inUnion) unionCount += c ? 1u : 0u;
                    const std::uint32_t extra = unionCount - (fullCount - missing);
                    extraTotal += extra;
                    missingTotal += missing;
                    posesMissing += missing ? 1u : 0u;

                    // The labeler's own diagnostics equal this recomputation.
                    labeler.LabelPose(frame, 0, 0, 0, poseId, record, gs);
                    CHECK(record.unionVisible == unionCount);
                    CHECK(record.fullVisible == fullCount);
                    CHECK(record.unionMissing == missing);
                    CHECK(record.unionExtra == extra);
                    CHECK(record.duplicateVisible == duplicates);
                    CHECK(record.rayHitMismatches == 0);
                    ++poseId;
                }
                std::printf("cull T=%u S=%u %-7s: per-cell parity %zu/%zu; union vs full over %zu "
                            "poses: extra %llu, missing %llu (poses with misses %llu)\n",
                            T, S, SpacingName(spacing), cellParity, cellQueries, cameras.size(),
                            static_cast<unsigned long long>(extraTotal),
                            static_cast<unsigned long long>(missingTotal),
                            static_cast<unsigned long long>(posesMissing));
            }
        }
    }
}

// ---------------------------------------------------------------------------
// G: separability_exhaustive
// ---------------------------------------------------------------------------

void TestSeparabilityExhaustive(const std::vector<Triangle>& bunny) {
    const FrustumCellLayout layout(FrustumCellConfig{ 2, 2, SliceSpacing::Uniform });
    const std::uint32_t cells = layout.CellCount();
    CHECK(cells == 8);
    const GradientConfig gcfg = SmallConfig(6);
    const PartitionerGradientLabeler labeler(bunny, layout, PartitionConfig{}, ThreeSahSpecs(), gcfg);
    const PartitionerBucket& bucket = labeler.Bucket();
    const std::uint32_t slots = bucket.Size();
    CHECK(slots == 3);
    if (slots != 3) return;
    const auto boxes = bucket.ObjectBoxes();

    GradientScratch gs;
    labeler.ReserveScratch(gs);
    GradientPoseRecord record;
    labeler.ResizeRecord(record);
    CountedScratch trace = gs.trace;
    CullScratch cull = gs.cull;

    std::vector<CellSegment> segments(cells);
    std::vector<CellFrustum> frusta(cells);
    std::vector<Ray> rays(static_cast<std::size_t>(gcfg.rays) * gcfg.rays);
    std::vector<std::uint32_t> visible(boxes.size());

    std::uint32_t assignments = 1;
    for (std::uint32_t c = 0; c < cells; ++c) assignments *= slots;
    CHECK(assignments == 6561);

    // Close (camera inside the sphere) and mid shells, where slices matter.
    const std::vector<Camera3D> all = MakeCameras(MeshBounds(bunny), 4);
    const std::vector<Camera3D> cameras = { all[0], all[1], all[5], all[6] };
    std::size_t exactMatches = 0, total = 0;
    for (std::size_t p = 0; p < cameras.size(); ++p) {
        LayoutFrame frame{};
        labeler.MakeFrame(cameras[p], frame);
        labeler.LabelPose(frame, 0, 0, 0, static_cast<std::uint32_t>(p), record, gs);
        labeler.BuildRayGrid(frame, gcfg.rays, rays);
        layout.CellFrusta(frame, frusta);

        for (const bool ray : { true, false }) {
            // The per-cell table, overhead included: what the labeler labels from.
            std::vector<double> table(cells * slots);
            for (std::uint32_t c = 0; c < cells; ++c) {
                for (std::uint32_t s = 0; s < slots; ++s) {
                    table[c * slots + s] = ray ? labeler.RayCost(record.counts[c * slots + s], record.overhead[c])
                                               : labeler.CullCost(record.counts[c * slots + s], record.overhead[c]);
                }
            }
            double greedy = 0.0;
            for (std::uint32_t c = 0; c < cells; ++c) {
                greedy += *std::min_element(table.begin() + c * slots, table.begin() + (c + 1) * slots);
            }

            double jointMin = 1e300;
            std::vector<std::uint32_t> assign(cells);
            for (std::uint32_t code = 0; code < assignments; ++code) {
                std::uint32_t rest = code;
                double fromTable = 0.0;
                for (std::uint32_t c = 0; c < cells; ++c) {
                    assign[c] = rest % slots;
                    rest /= slots;
                    fromTable += table[c * slots + assign[c]];
                }
                // Simulate the joint assignment for real, with no bookkeeping:
                // the raw kernel work this mixed structure set performs.
                double simulated = 0.0;
                if (ray) {
                    TraversalStats st{};
                    for (const Ray& r : rays) {
                        const std::uint32_t n = layout.SegmentRay(r, frame, segments);
                        float best = -1.0f;
                        for (std::uint32_t s = 0; s < n && best < 0.0f; ++s) {
                            best = TraverseCountedTree<true>(
                                       *bucket.Tree(static_cast<std::uint16_t>(assign[segments[s].cell])),
                                       bunny, r, trace, &st, segments[s].tMin, segments[s].tMax).t;
                        }
                    }
                    simulated = gcfg.ct * static_cast<double>(st.boxTests) +
                                gcfg.ci * static_cast<double>(st.triTests);
                } else {
                    for (const CellFrustum& cf : frusta) {
                        if (!cf.active) continue;
                        CullStats st{};
                        std::uint32_t count = 0;
                        QueryCountedTree<true>(*bucket.Tree(static_cast<std::uint16_t>(assign[cf.cell])),
                                               boxes, cf.frustum, cull, visible, count, &st);
                        simulated += gcfg.cn * static_cast<double>(st.nodeTests) +
                                     gcfg.co * static_cast<double>(st.objectTests);
                    }
                }
                ++total;
                const bool match = std::fabs(simulated - fromTable) <= 1e-6 * std::max(1.0, simulated);
                if (match) ++exactMatches;
                else if (total - exactMatches <= 3) {
                    std::fprintf(stderr, "  separability %s pose %zu code %u: simulated %.3f table %.3f\n",
                                 ray ? "W_ray" : "W_cull", p, code, simulated, fromTable);
                }
                CHECK(match);
                jointMin = std::min(jointMin, simulated);
            }
            CHECK(std::fabs(greedy - jointMin) <= 1e-6 * std::max(1.0, jointMin));
        }
    }
    std::printf("separability_exhaustive T=2 S=2 n=3: %zu/%zu joint assignments (4 poses x 2 "
                "workloads x 3^8) simulated cost == sum of per-cell table\n", exactMatches, total);
}

// ---------------------------------------------------------------------------
// U: overhead_counted
// ---------------------------------------------------------------------------

void TestOverheadCounted(const std::vector<Triangle>& bunny) {
    const FrustumCellLayout layout(FrustumCellConfig{ 2, 3, SliceSpacing::Uniform });
    const GradientConfig gcfg = SmallConfig(8);
    const PartitionerGradientLabeler labeler(bunny, layout, PartitionConfig{}, DefaultSpecs(), gcfg);
    const PartitionerBucket& bucket = labeler.Bucket();
    const std::uint32_t cells = layout.CellCount();
    const std::uint32_t slots = bucket.Size();
    const auto boxes = bucket.ObjectBoxes();
    BruteForceIndex oracle;
    oracle.Build(boxes);

    GradientScratch gs;
    labeler.ReserveScratch(gs);
    GradientPoseRecord record;
    labeler.ResizeRecord(record);
    CountedScratch trace = gs.trace;
    CullScratch cull = gs.cull;
    std::vector<CellSegment> segments(cells);
    std::vector<CellFrustum> frusta(cells);
    std::vector<Ray> rays(64);
    std::vector<std::uint32_t> visible(boxes.size());
    std::vector<std::size_t> oracleIds;
    std::vector<char> seen(boxes.size());

    // The layout itself charges nothing.
    TraversalStats none{};
    CullStats noneCull{};
    layout.CountOverhead(Ray{}, LayoutFrame{}, none);
    layout.CountOverhead(LayoutFrame{}, noneCull);
    CHECK(none.boxTests == 0 && none.triTests == 0);
    CHECK(noneCull.nodeTests == 0 && noneCull.objectTests == 0);

    std::uint64_t restartsSeen = 0, dupSeen = 0;
    const std::vector<Camera3D> cameras = MakeCameras(MeshBounds(bunny), 4);
    for (std::size_t p = 0; p < cameras.size(); ++p) {
        LayoutFrame frame{};
        labeler.MakeFrame(cameras[p], frame);
        labeler.LabelPose(frame, 0, 0, 0, static_cast<std::uint32_t>(p), record, gs);
        labeler.BuildRayGrid(frame, gcfg.rays, rays);
        layout.CellFrusta(frame, frusta);

        // Independent recomputation of restarts and duplicates.
        std::uint64_t restarts = 0;
        std::vector<std::uint64_t> restartPerCell(cells, 0);
        for (const Ray& r : rays) {
            const float oracleT = BruteForceHitT(bunny, r);
            const std::uint32_t n = layout.SegmentRay(r, frame, segments);
            for (std::uint32_t s = 0; s < n; ++s) {
                if (oracleT >= 0.0f && oracleT <= segments[s].tMin) break; // stopped earlier
                if (s > 0) {
                    ++restarts;
                    ++restartPerCell[segments[s].cell];
                }
            }
        }
        std::uint64_t cullRestarts = 0, duplicates = 0;
        std::vector<std::uint64_t> dupPerCell(cells, 0);
        std::uint32_t active = 0;
        std::fill(seen.begin(), seen.end(), 0);
        for (const CellFrustum& cf : frusta) {
            if (!cf.active) continue;
            if (active++ > 0) ++cullRestarts;
            oracle.Query(cf.frustum, oracleIds);
            for (const std::size_t id : oracleIds) {
                if (seen[id]) {
                    ++duplicates;
                    ++dupPerCell[cf.cell];
                }
                seen[id] = 1;
            }
        }
        CHECK(record.rayRestarts == restarts);
        CHECK(record.cullRestarts == cullRestarts);
        CHECK(record.duplicateVisible == duplicates);
        restartsSeen += restarts;
        dupSeen += duplicates;

        // They appear in the overhead fields, per cell.
        std::uint32_t firstActive = cells;
        for (const CellFrustum& cf : frusta) {
            if (cf.active) { firstActive = std::min(firstActive, cf.cell); }
        }
        for (std::uint32_t c = 0; c < cells; ++c) {
            CHECK(record.overhead[c].rayNodeTests == restartPerCell[c]);
            CHECK(record.overhead[c].rayTriTests == 0);
            CHECK(record.overhead[c].cullObjectTests == dupPerCell[c]);
            const std::uint64_t cellRestart = (frusta[c].active && c != firstActive) ? 1u : 0u;
            CHECK(record.overhead[c].cullNodeTests == cellRestart);
        }

        // Net per-slot totals equal the raw kernel totals of that slot alone:
        // the bookkeeping moves work, it never creates or removes any.
        for (std::uint16_t slot = 0; slot < slots; ++slot) {
            TraversalStats rawRay{};
            for (const Ray& r : rays) {
                const std::uint32_t n = layout.SegmentRay(r, frame, segments);
                float best = -1.0f;
                for (std::uint32_t s = 0; s < n && best < 0.0f; ++s) {
                    best = TraverseCountedTree<true>(*bucket.Tree(slot), bunny, r, trace, &rawRay,
                                                     segments[s].tMin, segments[s].tMax).t;
                }
            }
            CullStats rawCull{};
            for (const CellFrustum& cf : frusta) {
                if (!cf.active) continue;
                CullStats st{};
                std::uint32_t count = 0;
                QueryCountedTree<true>(*bucket.Tree(slot), boxes, cf.frustum, cull, visible, count, &st);
                rawCull.nodeTests += st.nodeTests;
                rawCull.objectTests += st.objectTests;
            }
            std::uint64_t rn = 0, rt = 0, cn = 0, co = 0;
            for (std::uint32_t c = 0; c < cells; ++c) {
                const CellCounts& k = record.counts[c * slots + slot];
                const CellCounts& o = record.overhead[c];
                rn += k.rayNodeTests + o.rayNodeTests;
                rt += k.rayTriTests + o.rayTriTests;
                cn += k.cullNodeTests + o.cullNodeTests;
                co += k.cullObjectTests + o.cullObjectTests;
            }
            CHECK(rn == rawRay.boxTests);
            CHECK(rt == rawRay.triTests);
            CHECK(cn == rawCull.nodeTests);
            CHECK(co == rawCull.objectTests);
        }
    }
    std::printf("overhead_counted T=2 S=3: %llu ray restarts and %llu duplicate visible objects "
                "over %zu poses, all in the overhead fields\n",
                static_cast<unsigned long long>(restartsSeen), static_cast<unsigned long long>(dupSeen),
                cameras.size());
    CHECK(restartsSeen > 0);
    CHECK(dupSeen > 0);
}

// ---------------------------------------------------------------------------
// U: no_alloc
// ---------------------------------------------------------------------------

void TestNoAlloc(const std::vector<Triangle>& bunny) {
    const FrustumCellLayout layout(FrustumCellConfig{ 4, 4, SliceSpacing::Log });
    const PartitionerGradientLabeler labeler(bunny, layout, PartitionConfig{}, ThreeSahSpecs(),
                                             SmallConfig(8));
    const std::vector<Camera3D> cameras = MakeCameras(MeshBounds(bunny), 2);
    LayoutFrame frame{};
    labeler.MakeFrame(cameras[0], frame);

    std::vector<CellSegment> segments(layout.CellCount());
    std::vector<CellFrustum> frusta(layout.CellCount());
    std::vector<Ray> rays(64);
    labeler.BuildRayGrid(frame, 8, rays);
    CullScratch unionScratch;
    unionScratch.stamp.assign(bunny.size(), 0u);
    std::vector<std::uint32_t> unionOut(bunny.size());
    const std::vector<std::uint32_t> ids = { 3, 7, 3, 11 };
    GradientScratch gs;
    labeler.ReserveScratch(gs);
    GradientPoseRecord record;
    labeler.ResizeRecord(record);
    TraversalStats rs{};
    CullStats cs{};

    nosp::test::WarmUpAllocator();
    labeler.LabelPose(frame, 0, 0, 0, 0, record, gs); // warm-up

    std::uint32_t unionCount = 0, dups = 0;
    NOSP_EXPECT_NO_ALLOC({
        for (const Ray& r : rays) {
            (void)layout.SegmentRay(r, frame, segments);
            layout.CountOverhead(r, frame, rs);
        }
        layout.CellFrusta(frame, frusta);
        layout.CountOverhead(frame, cs);
        nosp::spatial::BeginCellUnion(unionScratch);
        dups = nosp::spatial::AddToCellUnion(ids, unionScratch, unionOut, unionCount);
        labeler.LabelPose(frame, 0, 0, 0, 1, record, gs);
    });
    CHECK(unionCount == 3);
    CHECK(dups == 1);

    // A too-small segment buffer is refused, not truncated.
    std::vector<CellSegment> tiny(1);
    CHECK(layout.SegmentRay(rays[0], frame, tiny) == 0);
}

} // namespace

int main() {
    const std::vector<Triangle> bunny = LoadBunny();
    if (bunny.empty()) return 1;

    TestCellIndexing();
    TestSliceBoundaries();
    TestSubfrustumTiling(bunny);
    TestRayParity(bunny);
    TestCullParityAndUnion(bunny);
    TestSeparabilityExhaustive(bunny);
    TestOverheadCounted(bunny);
    TestNoAlloc(bunny);

    std::printf("frustum_cell_layout: %d checks, %d failures\n", g_checks, g_failures);
    if (nosp::test::GetFailureCount() > 0) {
        std::printf("frustum_cell_layout: allocation violations: %d\n", nosp::test::GetFailureCount());
        return 1;
    }
    return g_failures == 0 ? 0 : 1;
}
