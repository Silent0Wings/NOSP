// Idea 79 (view-culled imposter buckets): the full-mesh answer per view on its hole grid (TightFovy), the measured arms
// (per-view trees, cost on the cost grid, holes on the hole grid, and frustum culling), the stress poses and the scripted
// paths, and the normal-cone baseline.
// The contract is x79_contract.hpp; the plan is .ignore/implementation/plan_view_culled_imposter_buckets.md, sections 3,
// 4, 7 and 12.

#include "x79_contract.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/DirectionalVisibilityEnvelope.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <mutex>
#include <random>
#include <span>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

namespace nosp::x79 {

namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr double kPathTiltRad = 20.0 * kPi / 180.0;

// Hands out item indices to the workers of one parallel section. The first failure stops further claims.
class ClaimPool {
public:
    explicit ClaimPool(std::size_t items) noexcept : items_(items) {}

    bool Claim(std::size_t& item) noexcept {
        if (failed_.load(std::memory_order_relaxed)) return false;
        const std::size_t i = next_.fetch_add(1, std::memory_order_relaxed);
        if (i >= items_) return false;
        item = i;
        return true;
    }

    void Fail(const std::string& msg) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (error_.empty()) error_ = msg;
        failed_.store(true, std::memory_order_relaxed);
    }

    // Called after every worker has joined, so error_ needs no lock here.
    void Rethrow() const {
        if (failed_.load()) throw std::runtime_error(error_);
    }

private:
    std::size_t items_;
    std::atomic<std::size_t> next_{ 0 };
    std::atomic<bool> failed_{ false };
    std::mutex mutex_;
    std::string error_;
};

// Runs body(pool) on min(threads, items) workers; each worker claims items until the pool is empty.
template <class Body>
void RunWorkers(std::uint32_t threads, std::size_t items, Body&& body) {
    if (items == 0) return;
    const std::size_t count = std::min<std::size_t>(std::max<std::uint32_t>(threads, 1u), items);
    ClaimPool pool(items);
    {
        std::vector<std::jthread> workers;
        workers.reserve(count);
        for (std::size_t t = 0; t < count; ++t) {
            workers.emplace_back([&pool, &body]() {
                try {
                    body(pool);
                } catch (const std::exception& e) {
                    pool.Fail(e.what());
                } catch (...) {
                    pool.Fail("unknown exception in a measurement worker");
                }
            });
        }
    }
    pool.Rethrow();
}

void RequireInputs(const MeasureInputs& in) {
    if (in.full == nullptr || in.topo == nullptr || in.groups == nullptr || in.bucket == nullptr) {
        throw std::runtime_error("MeasureInputs: a required pointer is null");
    }
    if (in.boxes.size() != in.tris.size()) throw std::runtime_error("MeasureInputs: boxes and tris differ in size");
    if (in.topo->closedTriangle.size() != in.tris.size()) {
        throw std::runtime_error("Topology: closedTriangle size differs from the triangle count");
    }
    if (!(in.meshRadius > 0.0f)) throw std::runtime_error("MeasureInputs: meshRadius must be positive");
}

// Per-worker buffers. Each worker owns one of these for the whole section; nothing here is shared.
struct TraceBuffers {
    explicit TraceBuffers(std::size_t objectCount) : visible(objectCount) {}

    spatial::CountedScratch scratch;      // the arm's tree
    spatial::CountedScratch fullScratch;  // the full-mesh tree
    const CountedTree* scratchTree = nullptr;  // the tree `scratch` was last reserved for, see EnsureReserved
    const CountedTree* fullTree = nullptr;     // the tree `fullScratch` was last reserved for
    spatial::CullScratch cull;
    std::vector<std::uint32_t> visible;
    std::vector<Ray> rays;      // the cost grid
    std::vector<Ray> holeRays;  // the hole grid
    std::vector<std::int32_t> fullPrim;
};

// Reserves \p scratch for \p tree unless it already is. \p last remembers the tree the scratch was last reserved for,
// so the O(nodes) IsReservedFor scan runs once per tree rather than once per ray grid. Only the address is remembered:
// a caller must clear \p last when the tree object at that address is rebuilt in place (ViewExact does).
void EnsureReserved(spatial::CountedScratch& scratch, const CountedTree*& last, const CountedTree& tree) {
    if (last == &tree) return;
    if (!scratch.IsReservedFor(tree)) {
        scratch.Reserve(tree);
        if (!scratch.IsReservedFor(tree)) throw std::runtime_error("CountedScratch is not reserved for the tree");
    }
    last = &tree;
}

void EnsureCullReserved(spatial::CullScratch& scratch, const CountedTree& tree, std::size_t objectCount) {
    if (scratch.IsReservedFor(tree, objectCount)) return;
    scratch.Reserve(tree, objectCount);
    if (!scratch.IsReservedFor(tree, objectCount)) {
        throw std::runtime_error("CullScratch is not reserved for the tree");
    }
}

// Camera built as ComputeLabels builds it: look at the rig target, up (0, 1, 0) unless the view is near vertical.
Camera3D MakeLabelCamera(Vector3 eye, Vector3 target, float fovy) noexcept {
    Camera3D cam{};
    cam.position = eye;
    cam.target = target;
    const double dx = static_cast<double>(eye.x) - static_cast<double>(target.x);
    const double dy = static_cast<double>(eye.y) - static_cast<double>(target.y);
    const double dz = static_cast<double>(eye.z) - static_cast<double>(target.z);
    const double len = std::sqrt(dx * dx + dy * dy + dz * dz);
    const bool nearVertical = std::fabs(dy / len) > 1.0 - 1e-3;
    cam.up = nearVertical ? Vector3{ 1.0f, 0.0f, 0.0f } : Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = fovy;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

// Counted trace of every ray against \p tree; returns the composite cost and fills the counters.
double TraceCost(const CountedTree& tree, std::span<const Triangle> tris, std::span<const Ray> rays,
                 spatial::CountedScratch& scratch, const TreeParams& params, spatial::TraversalStats& stats) {
    stats = spatial::TraversalStats{};
    for (const Ray& ray : rays) (void)spatial::TraverseCountedTree<true>(tree, tris, ray, scratch, &stats);
    return spatial::CompositeTraversalCost(stats.boxTests, stats.triTests, params.ct, params.ci);
}

// Uncounted full-mesh trace: fullPrim per ray (the closest triangle, or -1); returns the number of hit rays.
std::uint32_t TraceFull(const CountedTree& full, std::span<const Triangle> tris, std::span<const Ray> rays,
                        spatial::CountedScratch& scratch, std::vector<std::int32_t>& fullPrim) {
    fullPrim.resize(rays.size());
    std::uint32_t hits = 0;
    for (std::size_t r = 0; r < rays.size(); ++r) {
        const auto hit = spatial::TraverseCountedTree<false>(full, tris, rays[r], scratch);
        const bool isHit = hit.t >= 0.0f;
        fullPrim[r] = isHit ? static_cast<std::int32_t>(hit.prim) : -1;
        if (isHit) ++hits;
    }
    return hits;
}

// Rays whose full-mesh triangle the removal takes away.
std::uint32_t CountHoles(std::span<const std::int32_t> fullPrim, std::span<const std::uint8_t> removal) noexcept {
    std::uint32_t holes = 0;
    for (const std::int32_t p : fullPrim) {
        if (p >= 0 && removal[static_cast<std::size_t>(p)] != 0) ++holes;
    }
    return holes;
}

std::size_t CountOnes(std::span<const std::uint8_t> mask) noexcept {
    std::size_t n = 0;
    for (const std::uint8_t b : mask) {
        if (b != 0) ++n;
    }
    return n;
}

// One view on one tree: composite cost and counters, holes against the removal (none when removal is empty), then the
// frustum cull over the same tree.
ViewRow MeasureOneView(const MeasureInputs& in, const ViewData& v, const CountedTree& tree,
                       std::span<const std::uint8_t> removal, std::int32_t entry, TraceBuffers& buf) {
    ViewRow row;
    row.view = v.view;
    row.entry = entry;
    row.hitRays = v.hitRays;

    EnsureReserved(buf.scratch, buf.scratchTree, tree);
    spatial::TraversalStats stats{};
    row.cost = TraceCost(tree, in.tris, v.rays, buf.scratch, in.params, stats);
    row.boxTests = stats.boxTests;
    row.triTests = stats.triTests;
    if (!removal.empty()) row.holes = CountHoles(v.fullPrim, removal);

    EnsureCullReserved(buf.cull, tree, in.boxes.size());
    const auto frustum = render::MakeFrustumFromCamera(v.camera, 1.0f, 0.01f, 1.0e5f);
    spatial::CullStats cullStats{};
    std::uint32_t visibleCount = 0;
    spatial::QueryCountedTree<true>(tree, in.boxes, frustum, buf.cull, buf.visible, visibleCount, &cullStats);
    row.cullNodeTests = cullStats.nodeTests;
    row.cullObjectTests = cullStats.objectTests;
    row.cullVisible = cullStats.visible;
    return row;
}

// Per-entry trees of a Backface or GroupMask arm. masks[e] is the removal the entry uses (zeroed on fallback).
struct EntryTrees {
    std::vector<std::vector<std::uint8_t>> masks;
    std::vector<CountedTree> owned;            // built trees, unused on fallback
    std::vector<std::uint8_t> fallback;        // 1 when the entry uses the full tree
    std::vector<const CountedTree*> tree;      // the tree each entry uses
    std::vector<EntryRow> rows;
};

EntryTrees BuildEntries(const MeasureInputs& in, const ArmSpec& arm) {
    const std::size_t triCount = in.tris.size();
    const std::size_t entryCount = in.bucket->entries.size();
    const std::size_t groupCount = in.groups->desc.size();
    const bool usesGroups = arm.kind == ArmKind::GroupMask || arm.kind == ArmKind::BackfaceGroupMask;
    if (usesGroups && arm.removeGroup.size() != entryCount * groupCount) {
        throw std::runtime_error("ArmSpec '" + arm.name + "': removeGroup is not entries x groups");
    }

    EntryTrees eb;
    eb.masks.resize(entryCount);
    eb.owned.resize(entryCount);
    eb.fallback.assign(entryCount, 0);
    eb.tree.assign(entryCount, in.full);
    eb.rows.resize(entryCount);

    RunWorkers(in.threads, entryCount, [&](ClaimPool& pool) {
        std::size_t e = 0;
        while (pool.Claim(e)) {
            const BucketEntry& be = in.bucket->entries[e];
            std::vector<std::uint8_t>& mask = eb.masks[e];
            mask.assign(triCount, 0);
            if (arm.kind == ArmKind::Backface) {
                MarkBackfaceRemoval(in.tris, in.topo->closedTriangle, be.centre, be.radius, mask);
            } else if (arm.kind == ArmKind::GroupMask) {
                MarkGroupRemoval(*in.groups, std::span<const std::uint8_t>(arm.removeGroup).subspan(e * groupCount, groupCount),
                                 mask);
            } else {
                // BackfaceGroupMask: the back-face triangles, then the union with the groups the mask names.
                MarkBackfaceRemoval(in.tris, in.topo->closedTriangle, be.centre, be.radius, mask);
                AddGroupRemoval(*in.groups, std::span<const std::uint8_t>(arm.removeGroup).subspan(e * groupCount, groupCount),
                                mask);
            }
            // The open-part veto applies to every arm, after the removal is complete.
            ApplyBallVeto(*in.topo, be.centre, be.radius, mask);
            const std::size_t removed = CountOnes(mask);

            EntryRow& row = eb.rows[e];
            row.entry = static_cast<std::int32_t>(e);
            if (removed == 0 || removed == triCount) {
                std::fill(mask.begin(), mask.end(), std::uint8_t{ 0 });
                eb.fallback[e] = 1;
                row.nodes = static_cast<std::uint64_t>(in.full->nodes.size());
                row.prims = static_cast<std::uint64_t>(in.full->primIndices.size());
                row.bytes = TreeBytes(*in.full);
                row.removedTriangles = 0;
                row.buildSeconds = 0.0;
            } else {
                std::string why;
                const auto t0 = std::chrono::steady_clock::now();
                const bool ok = BuildKeptTree(in.boxes, in.tris, mask, in.params, eb.owned[e], why);
                const auto t1 = std::chrono::steady_clock::now();
                if (!ok) throw std::runtime_error("entry " + std::to_string(e) + ": BuildKeptTree: " + why);
                row.nodes = static_cast<std::uint64_t>(eb.owned[e].nodes.size());
                row.prims = static_cast<std::uint64_t>(eb.owned[e].primIndices.size());
                row.bytes = TreeBytes(eb.owned[e]);
                row.removedTriangles = static_cast<std::uint64_t>(removed);
                row.buildSeconds = std::chrono::duration<double>(t1 - t0).count();
            }
        }
    });

    for (std::size_t e = 0; e < entryCount; ++e) {
        if (eb.fallback[e] == 0) eb.tree[e] = &eb.owned[e];
    }
    return eb;
}

// Eye of stress pose k of entry e: centre + 0.9 radius unit(p), p drawn in the unit ball as ComputeLabels draws it.
Vector3 StressEye(const BucketEntry& be, std::uint32_t entry, std::uint32_t pose, std::uint32_t seed) {
    std::mt19937 rng(seed + entry * 65537u + pose);
    double x = 0.0;
    double y = 0.0;
    double z = 0.0;
    double n2 = 0.0;
    do {
        x = 2.0 * (static_cast<double>(rng()) / 4294967296.0) - 1.0;
        y = 2.0 * (static_cast<double>(rng()) / 4294967296.0) - 1.0;
        z = 2.0 * (static_cast<double>(rng()) / 4294967296.0) - 1.0;
        n2 = x * x + y * y + z * z;
    } while (n2 > 1.0 || n2 == 0.0); // n2 == 0 has no direction; a fresh draw is taken instead
    const double len = std::sqrt(n2);
    const double s = 0.9 * static_cast<double>(be.radius) / len;
    return Vector3{ be.centre.x + static_cast<float>(s * x), be.centre.y + static_cast<float>(s * y),
                    be.centre.z + static_cast<float>(s * z) };
}

// Eye of path frame f on a shell of distance d around the rig target: direction (cos a, sin a sin20, sin a cos20).
Vector3 PathEye(Vector3 target, double d, std::uint32_t frame, std::uint32_t frames) {
    const double a = 2.0 * kPi * static_cast<double>(frame) / static_cast<double>(frames);
    const double dx = std::cos(a);
    const double dy = std::sin(a) * std::sin(kPathTiltRad);
    const double dz = std::sin(a) * std::cos(kPathTiltRad);
    return Vector3{ target.x + static_cast<float>(d * dx), target.y + static_cast<float>(d * dy),
                    target.z + static_cast<float>(d * dz) };
}

struct PoseResult {
    double cost = 0.0;
    std::uint32_t hits = 0;
    std::uint32_t holes = 0;
};

// One pose: the cost on \p tree over the cost grid of \p camera, and the full-mesh hits and holes against \p removal on
// the hole grid (the same eye at TightFovy, as PrepareViews makes it). \p removal is empty when there are no holes to count.
PoseResult EvaluatePose(const MeasureInputs& in, const Camera3D& camera, const CountedTree& tree,
                        std::span<const std::uint8_t> removal, TraceBuffers& buf) {
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, in.rays, 1.0f, buf.rays, 0);
    EnsureReserved(buf.scratch, buf.scratchTree, tree);
    spatial::TraversalStats stats{};
    PoseResult result;
    result.cost = TraceCost(tree, in.tris, buf.rays, buf.scratch, in.params, stats);

    const float holeFovy = TightFovy(camera.position, in.rigTarget, in.meshRadius, in.fovy);
    const Camera3D holeCamera = MakeLabelCamera(camera.position, in.rigTarget, holeFovy);
    camera::ViewpointMetricProfiler::GenerateRayGrid(holeCamera, in.rays, 1.0f, buf.holeRays, 0);
    EnsureReserved(buf.fullScratch, buf.fullTree, *in.full);
    result.hits = TraceFull(*in.full, in.tris, buf.holeRays, buf.fullScratch, buf.fullPrim);
    if (!removal.empty()) result.holes = CountHoles(buf.fullPrim, removal);
    return result;
}

// The largest holes / hitRays over the poses that had a hit ray; NaN when none did.
struct WorstShare {
    float worst = std::numeric_limits<float>::quiet_NaN();
    bool any = false;

    void Add(std::uint32_t holes, std::uint32_t hits) noexcept {
        if (hits == 0) return;
        const float share = static_cast<float>(static_cast<double>(holes) / static_cast<double>(hits));
        if (!any || share > worst) worst = share;
        any = true;
    }

    [[nodiscard]] float Value() const noexcept {
        return any ? worst : std::numeric_limits<float>::quiet_NaN();
    }
};

StressRow MeasureStressEntry(const MeasureInputs& in, const EntryTrees& eb, std::size_t e, TraceBuffers& buf) {
    const BucketEntry& be = in.bucket->entries[e];
    const auto entry = static_cast<std::uint32_t>(e);
    const std::span<const std::uint8_t> removal(eb.masks[e]);
    StressRow row;
    row.entry = static_cast<std::int32_t>(e);
    row.poses = in.stressPoses;
    WorstShare worst;
    for (std::uint32_t k = 0; k < in.stressPoses; ++k) {
        const Vector3 eye = StressEye(be, entry, k, in.stressSeed);
        const Camera3D camera = MakeLabelCamera(eye, in.rigTarget, in.fovy);
        const PoseResult p = EvaluatePose(in, camera, *eb.tree[e], removal, buf);
        row.cost += p.cost;
        row.hitRays += p.hits;
        row.holes += p.holes;
        worst.Add(p.holes, p.hits);
    }
    row.worstHoleShare = worst.Value();
    return row;
}

// One shell of the scripted orbit: the entry is kept while the eye stays in its ball, else FindEntry picks one.
PathRow MeasurePathShell(const MeasureInputs& in, const EntryTrees& eb, std::uint32_t shell, TraceBuffers& buf) {
    const std::size_t directions = in.bucket->directions;
    const BucketEntry& first = in.bucket->entries[static_cast<std::size_t>(shell) * directions];
    const double dx = static_cast<double>(first.centre.x) - static_cast<double>(in.rigTarget.x);
    const double dy = static_cast<double>(first.centre.y) - static_cast<double>(in.rigTarget.y);
    const double dz = static_cast<double>(first.centre.z) - static_cast<double>(in.rigTarget.z);
    const double d = std::sqrt(dx * dx + dy * dy + dz * dz);

    PathRow row;
    row.shell = shell;
    row.frames = in.pathFrames;
    WorstShare worst;
    std::int32_t cur = -1;
    for (std::uint32_t f = 0; f < in.pathFrames; ++f) {
        const Vector3 eye = PathEye(in.rigTarget, d, f, in.pathFrames);
        const bool kept = cur >= 0 && EntryContains(in.bucket->entries[static_cast<std::size_t>(cur)], eye);
        const std::int32_t next = kept ? cur : FindEntry(*in.bucket, eye);
        if (cur >= 0 && next != cur) ++row.swaps;
        if (next < 0) ++row.fallbackFrames;

        const auto nextIndex = static_cast<std::size_t>(next < 0 ? 0 : next);
        const CountedTree* tree = next < 0 ? in.full : eb.tree[nextIndex];
        const std::span<const std::uint8_t> removal = next < 0 ? std::span<const std::uint8_t>{}
                                                               : std::span<const std::uint8_t>(eb.masks[nextIndex]);
        const Camera3D camera = MakeLabelCamera(eye, in.rigTarget, in.fovy);
        const PoseResult p = EvaluatePose(in, camera, *tree, removal, buf);
        row.cost += p.cost;
        worst.Add(p.holes, p.hits);
        cur = next;
    }
    row.worstHoleShare = worst.Value();
    return row;
}

} // namespace

std::vector<ViewData> PrepareViews(const MeasureInputs& in, std::span<const camera::OrbitPose> poses,
                                   std::span<const std::uint32_t> viewRows) {
    RequireInputs(in);
    for (const std::uint32_t row : viewRows) {
        if (row >= poses.size()) throw std::runtime_error("view row " + std::to_string(row) + " is outside the poses");
    }

    std::vector<ViewData> views(viewRows.size());
    RunWorkers(in.threads, views.size(), [&](ClaimPool& pool) {
        spatial::CountedScratch scratch;
        const CountedTree* reserved = nullptr;
        EnsureReserved(scratch, reserved, *in.full);
        std::size_t i = 0;
        while (pool.Claim(i)) {
            const camera::OrbitPose& pose = poses[viewRows[i]];
            ViewData& v = views[i];
            v.view = viewRows[i];
            v.camera = pose.camera;
            camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, in.rays, 1.0f, v.rays, 0);
            // The hole grid: the same eye and ray count, aimed at the mesh's bounding disc by TightFovy.
            Camera3D holeCamera = pose.camera;
            holeCamera.fovy = TightFovy(pose.camera.position, in.rigTarget, in.meshRadius, pose.camera.fovy);
            camera::ViewpointMetricProfiler::GenerateRayGrid(holeCamera, in.rays, 1.0f, v.holeRays, 0);
            v.hitRays = TraceFull(*in.full, in.tris, v.holeRays, scratch, v.fullPrim);
        }
    });
    return views;
}

ArmResult MeasureArm(const MeasureInputs& in, std::span<const ViewData> views, const ArmSpec& arm) {
    RequireInputs(in);
    ArmResult result;
    result.name = arm.name;
    result.views.resize(views.size());
    const std::size_t triCount = in.tris.size();

    if (arm.kind == ArmKind::Plain) {
        RunWorkers(in.threads, views.size(), [&](ClaimPool& pool) {
            TraceBuffers buf(in.boxes.size());
            std::size_t i = 0;
            while (pool.Claim(i)) {
                result.views[i] = MeasureOneView(in, views[i], *in.full, {}, -1, buf);
            }
        });
        return result;
    }

    if (arm.kind == ArmKind::ViewExact) {
        RunWorkers(in.threads, views.size(), [&](ClaimPool& pool) {
            TraceBuffers buf(in.boxes.size());
            std::vector<std::uint8_t> removeTri(triCount, 0);
            CountedTree owned;
            std::size_t i = 0;
            while (pool.Claim(i)) {
                const ViewData& v = views[i];
                const Vector3 eye = v.camera.position;
                MarkBackfaceRemoval(in.tris, in.topo->closedTriangle, eye, 0.0f, removeTri);
                ApplyBallVeto(*in.topo, eye, 0.0f, removeTri);
                const std::size_t removed = CountOnes(removeTri);
                const CountedTree* tree = in.full;
                if (removed == 0 || removed == triCount) {
                    std::fill(removeTri.begin(), removeTri.end(), std::uint8_t{ 0 });
                } else {
                    std::string why;
                    owned = CountedTree{};
                    buf.scratchTree = nullptr; // the same object now holds a different tree
                    if (!BuildKeptTree(in.boxes, in.tris, removeTri, in.params, owned, why)) {
                        throw std::runtime_error("view " + std::to_string(v.view) + ": BuildKeptTree: " + why);
                    }
                    tree = &owned;
                }
                result.views[i] = MeasureOneView(in, v, *tree, removeTri, -2, buf);
            }
        });
        return result;
    }

    // Backface and GroupMask: per-entry trees first, then the views, the stress poses and the paths.
    EntryTrees eb = BuildEntries(in, arm);
    result.entries = std::move(eb.rows);

    RunWorkers(in.threads, views.size(), [&](ClaimPool& pool) {
        TraceBuffers buf(in.boxes.size());
        std::size_t i = 0;
        while (pool.Claim(i)) {
            const ViewData& v = views[i];
            const std::int32_t e = FindEntry(*in.bucket, v.camera.position);
            if (e < 0) {
                result.views[i] = MeasureOneView(in, v, *in.full, {}, -1, buf);
            } else {
                const auto ei = static_cast<std::size_t>(e);
                // An entry that kept all or nothing traces the full tree with a zeroed mask: reported as the fallback (-1).
                const std::int32_t reported = eb.fallback[ei] != 0 ? -1 : e;
                result.views[i] = MeasureOneView(in, v, *eb.tree[ei], eb.masks[ei], reported, buf);
            }
        }
    });

    const std::size_t entryCount = in.bucket->entries.size();
    if (in.stressPoses > 0) {
        result.stress.resize(entryCount);
        RunWorkers(in.threads, entryCount, [&](ClaimPool& pool) {
            TraceBuffers buf(in.boxes.size());
            std::size_t e = 0;
            while (pool.Claim(e)) result.stress[e] = MeasureStressEntry(in, eb, e, buf);
        });
    }

    const std::size_t directions = in.bucket->directions;
    const std::size_t shellCount = directions == 0 ? 0 : entryCount / directions;
    if (in.pathFrames > 0 && shellCount > 0) {
        result.paths.resize(shellCount);
        RunWorkers(in.threads, shellCount, [&](ClaimPool& pool) {
            TraceBuffers buf(in.boxes.size());
            std::size_t s = 0;
            while (pool.Claim(s)) {
                result.paths[s] = MeasurePathShell(in, eb, static_cast<std::uint32_t>(s), buf);
            }
        });
    }
    return result;
}

std::vector<NormalConeRow> MeasureNormalCone(const MeasureInputs& in, std::span<const ViewData> views) {
    RequireInputs(in);
    const std::size_t triCount = in.tris.size();
    const std::size_t groupCount = in.groups->desc.size();
    if (in.groups->groupOf.size() != triCount) {
        throw std::runtime_error("Groups: groupOf size differs from the triangle count");
    }

    // Triangles reordered so that each group is one contiguous span.
    std::vector<std::size_t> offset(groupCount + 1, 0);
    for (std::size_t t = 0; t < triCount; ++t) {
        const std::uint32_t g = in.groups->groupOf[t];
        if (g >= groupCount) throw std::runtime_error("Groups: group id out of range");
        ++offset[g + 1];
    }
    for (std::size_t g = 0; g < groupCount; ++g) offset[g + 1] += offset[g];
    std::vector<std::size_t> fill(offset.begin(), offset.end() - 1);
    std::vector<Triangle> ordered(triCount);
    for (std::size_t t = 0; t < triCount; ++t) ordered[fill[in.groups->groupOf[t]]++] = in.tris[t];

    std::vector<spatial::NormalCone> cones(groupCount);
    const std::span<const Triangle> orderedSpan(ordered);
    for (std::size_t g = 0; g < groupCount; ++g) {
        cones[g] = spatial::ComputeNormalCone(orderedSpan.subspan(offset[g], offset[g + 1] - offset[g]));
    }

    std::vector<NormalConeRow> rows(views.size());
    for (std::size_t i = 0; i < views.size(); ++i) {
        const Vector3 eye = views[i].camera.position;
        NormalConeRow& row = rows[i];
        row.view = views[i].view;
        for (std::size_t g = 0; g < groupCount; ++g) {
            const auto count = static_cast<std::uint64_t>(offset[g + 1] - offset[g]);
            // Open groups are never culled; NormalConeBackfacing is false for an invalid cone.
            if (in.groups->desc[g].removable != 0 && spatial::NormalConeBackfacing(cones[g], eye)) {
                ++row.groupsCulled;
            } else {
                row.trianglesSubmitted += count;
            }
        }
    }
    return rows;
}

} // namespace nosp::x79
