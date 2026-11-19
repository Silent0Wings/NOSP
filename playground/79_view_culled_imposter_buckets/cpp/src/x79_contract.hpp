#pragma once

// Idea 79 (view-culled imposter buckets): the frozen C++ contract of tool nosp_x79_buckets.
// Plan: .ignore/implementation/plan_view_culled_imposter_buckets.md, sections 3, 4, 6, 7 and 12.
//
// Every function below is implemented in exactly one x79_*.cpp file. Only nosp_x79_buckets.cpp reads and writes files;
// everything here works in memory. Matrices of entries x groups are row-major: index = entry * groupCount + group.
// Engine code is called and never copied or edited. Triangle winding: n = cross(v1 - v0, v2 - v0) is the front side.

#include "nosp/Core.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::x79 {

using spatial::CountedTree;
using spatial::Triangle;

// ---- x79_topology.cpp ------------------------------------------------------------------------------------

/// Closure audit of a triangle soup. Vertices are welded by exact float bits (x, y, z). A triangle with a repeated
/// welded vertex is degenerate: it takes no part in edges and forms its own open one-triangle component. Components
/// join triangles that share an edge. A component is closed when every undirected edge has exactly two triangles,
/// which traverse it in opposite directions, and its signed volume (sum of dot(v0, cross(v1, v2)) / 6) is positive.
struct Topology {
    std::vector<std::uint32_t> componentOf;   ///< per triangle
    std::vector<std::uint8_t> closedTriangle; ///< per triangle, 1 when its component is closed
    std::vector<std::uint8_t> closedComponent; ///< per component
    std::vector<BoundingBox> componentBox;    ///< per component, the bounds of its triangles
    std::uint64_t closedTriangles = 0;
    std::uint64_t boundaryEdges = 0;     ///< undirected edges with one triangle
    std::uint64_t nonManifoldEdges = 0;  ///< undirected edges with more than two triangles
    std::uint64_t misorientedEdges = 0;  ///< two triangles that traverse the edge in the same direction
    std::uint64_t degenerateTriangles = 0;
    std::uint64_t negativeVolumeComponents = 0; ///< otherwise closed, signed volume <= 0
};

[[nodiscard]] Topology AnalyseTopology(std::span<const Triangle> tris);

// ---- x79_groups.cpp --------------------------------------------------------------------------------------

/// One view-independent triangle group.
struct GroupDesc {
    Vector3 centroid{};      ///< area-weighted centroid of its triangles
    Vector3 meanNormal{};    ///< unit area-weighted mean normal; (0,0,1) when the group has no area
    float coneHalfAngle = 0; ///< radians: the largest angle between meanNormal and a non-degenerate triangle's normal
    float area = 0;          ///< sum of triangle areas
    std::uint32_t triangles = 0;
    std::uint8_t removable = 0; ///< 1 when its triangles are all in closed components
};

struct Groups {
    std::vector<std::uint32_t> groupOf; ///< per triangle
    std::vector<GroupDesc> desc;        ///< per group
};

/// Sort triangles by (closed flag descending, icosahedron-face bin of the normal, 30-bit Morton code of the centroid
/// within the mesh bounds, triangle id), then cut each run of equal (closed flag, bin) into groups of at most
/// \p maxGroupSize. A group never mixes closed and open triangles. The bin is the nearest of the 20 icosahedron face
/// centres by dot product (a degenerate normal uses bin 0). Deterministic.
[[nodiscard]] Groups BuildGroups(std::span<const Triangle> tris, const Topology& topo, std::uint32_t maxGroupSize);

// ---- x79_bucket.cpp --------------------------------------------------------------------------------------

/// One ball of camera positions.
struct BucketEntry {
    Vector3 centre{};
    float radius = 0;
    std::uint32_t shell = 0;     ///< index into the shell radii passed to BuildBucket
    std::uint32_t direction = 0; ///< index into the Fibonacci lattice
};

struct Bucket {
    std::vector<BucketEntry> entries; ///< ordered shell, then direction: index = shell * directions + direction
    std::uint32_t directions = 0;
    double coveringRadius = 0; ///< radians, measured as described at BuildBucket
};

/// Unit direction i of a Fibonacci lattice of n points: y = 1 - (2 i + 1) / n, azimuth = i * pi * (3 - sqrt(5)),
/// (x, z) = sqrt(1 - y * y) * (cos azimuth, sin azimuth). Computed in double.
[[nodiscard]] Vector3 FibonacciDirection(std::uint32_t i, std::uint32_t n) noexcept;

/// Entries at target + d * direction for every shell distance d. coveringRadius is the largest angle, over the N = 2^20
/// directions FibonacciDirection(k, N), to the nearest of the n lattice directions, plus the sampling bound
/// 2 * sqrt(pi / N). Each entry's radius is 2 d sin(coveringRadius / 2) * (1 + margin). Computed in double, stored as float.
[[nodiscard]] Bucket BuildBucket(Vector3 target, std::span<const float> shellDistances, std::uint32_t directions,
                                 float margin);

/// The largest distance from \p target to any triangle vertex, computed in double and rounded up to the next float.
[[nodiscard]] float MeshRadiusAround(std::span<const Triangle> tris, Vector3 target) noexcept;

/// The vertical field of view, in degrees, of the hole and label grid: 2 * asin(meshRadius / distance(eye, target))
/// * 1.02, in double, capped at \p fullFovy. Returns \p fullFovy when the eye is not outside the mesh radius. With
/// aspect 1 the square grid then holds the mesh's bounding disc as seen from the eye.
[[nodiscard]] float TightFovy(Vector3 eye, Vector3 target, float meshRadius, float fullFovy) noexcept;

/// True when the squared distance from \p eye to the centre is at most radius * radius.
[[nodiscard]] bool EntryContains(const BucketEntry& entry, Vector3 eye) noexcept;

/// The entry with the nearest centre among those that contain \p eye (lowest index on a tie), or -1 when none does.
[[nodiscard]] std::int32_t FindEntry(const Bucket& bucket, Vector3 eye) noexcept;

// ---- x79_removal.cpp -------------------------------------------------------------------------------------

/// removeTri[t] = 1 for every closed-component, non-degenerate triangle that faces away from every point of the ball:
/// dot(unit n, centre - v0) + radius < 0, evaluated in double. Other entries are set to 0. Sizes must equal tris.size().
void MarkBackfaceRemoval(std::span<const Triangle> tris, std::span<const std::uint8_t> closedTriangle, Vector3 centre,
                         float radius, std::span<std::uint8_t> removeTri) noexcept;

/// removeTri[t] = 1 when removeGroup[groupOf[t]] != 0 and the group is removable, else 0.
void MarkGroupRemoval(const Groups& groups, std::span<const std::uint8_t> removeGroup,
                      std::span<std::uint8_t> removeTri) noexcept;

/// removeTri[t] = 1 when removeGroup[groupOf[t]] != 0 and the group is removable; any other entry is left unchanged.
/// Called after MarkBackfaceRemoval, it gives the union of the back-face triangles and the removed groups.
void AddGroupRemoval(const Groups& groups, std::span<const std::uint8_t> removeGroup,
                     std::span<std::uint8_t> removeTri) noexcept;

/// Clears removeTri for every triangle of a component whose bounding box meets the ball (closest point on the box to
/// the centre within radius). A camera could be inside such a component, so its back faces are not provably hidden.
void ApplyBallVeto(const Topology& topo, Vector3 centre, float radius, std::span<std::uint8_t> removeTri) noexcept;

struct TreeParams {
    std::size_t bucket = 4;
    std::size_t bins = 16;
    std::size_t maxDepth = 48;
    float ct = 1.0f;
    float ci = 1.2f;
};

/// BuildCountedBvhIndex over the boxes of the triangles with removeTri == 0, in ascending id order, then
/// ValidateCountedTree(out, keptCount), then primIndices are remapped to global triangle ids so the tree traces against
/// the full \p tris span. False with \p why when nothing is kept or a step fails; \p out is then unspecified.
[[nodiscard]] bool BuildKeptTree(std::span<const BoundingBox> boxes, std::span<const Triangle> tris,
                                 std::span<const std::uint8_t> removeTri, const TreeParams& params, CountedTree& out,
                                 std::string& why);

/// 40 bytes per node plus 4 per primitive index.
[[nodiscard]] std::uint64_t TreeBytes(const CountedTree& tree) noexcept;

// ---- x79_labels.cpp --------------------------------------------------------------------------------------

struct LabelParams {
    Vector3 rigTarget{};
    float fovy = 45.0f;
    float meshRadius = 0.0f;          ///< MeshRadiusAround(tris, rigTarget); each pose traces at TightFovy
    std::uint32_t posesPerEntry = 64; ///< attempts per entry; a rejected attempt is not retried
    std::uint32_t rays = 64;
    std::uint32_t seed = 0;
    float capMinY = 1.0f;  ///< an attempt whose unit direction (eye - rigTarget).y >= capMinY is rejected and not traced
    float budget = 0.10f;
    std::uint32_t threads = 1;
};

struct LabelResult {
    std::size_t entryCount = 0;
    std::size_t groupCount = 0;
    std::vector<float> shareMean;   ///< entries x groups: hits on the group / hit rays, summed over the entry's poses; NaN when no hit ray
    std::vector<float> shareMax;    ///< entries x groups: the largest per-pose (hits on the group / hit rays of that pose); NaN when no pose had a hit ray
    std::vector<std::uint8_t> measuredRemove; ///< entries x groups, the measured-oracle mask
    std::vector<std::uint32_t> posesTraced;   ///< per entry
    std::vector<std::uint32_t> posesRejected; ///< per entry
};

/// Measured from-region visibility. For entry e, attempt a: a std::mt19937 seeded with seed + e * 65537 + a draws
/// x, y, z = 2 * (draw / 2^32) - 1 until x*x + y*y + z*z <= 1, and eye = centre + radius * (x, y, z). Camera: eye, the
/// rig target, up (0, 1, 0) (or (1, 0, 0) when the view direction is within 1e-3 of it), perspective, and fovy
/// TightFovy(eye, rigTarget, params.meshRadius, params.fovy), so a pose's grid is aimed at the mesh's bounding disc.
/// Rays: ViewpointMetricProfiler::GenerateRayGrid(camera, rays, 1.0f, out, 0), traced on \p full with
/// TraverseCountedTree<false> and one CountedScratch per worker. Entries run on params.threads workers.
/// measuredRemove: over the removable groups with finite shareMax, ascending (shareMax, group id), set while the
/// cumulative shareMax stays <= budget. Entries with no finite shares keep every group.
[[nodiscard]] LabelResult ComputeLabels(const CountedTree& full, std::span<const Triangle> tris, const Groups& groups,
                                        const Bucket& bucket, const LabelParams& params);

// ---- x79_measure.cpp -------------------------------------------------------------------------------------

/// One view of the measured set, with the full-mesh answer per ray.
struct ViewData {
    std::uint32_t view = 0;     ///< row number in the poses file
    Camera3D camera{};
    std::vector<Ray> rays;              ///< the cost grid: the recipe's full-frame rays
    std::vector<Ray> holeRays;          ///< the hole grid: same eye and ray count, at TightFovy
    std::vector<std::int32_t> fullPrim; ///< per hole ray, the closest triangle of the full mesh, or -1 on a miss
    std::uint32_t hitRays = 0;          ///< hole rays that hit the full mesh
};

struct MeasureInputs {
    std::span<const Triangle> tris;
    std::span<const BoundingBox> boxes;
    const Topology* topo = nullptr;
    const Groups* groups = nullptr;
    const Bucket* bucket = nullptr;
    const CountedTree* full = nullptr; ///< full-mesh bvh-index, the fallback tree and the arm `plain`
    TreeParams params{};
    std::uint32_t rays = 64;
    float fovy = 45.0f;
    Vector3 rigTarget{};
    float meshRadius = 0.0f;         ///< MeshRadiusAround(tris, rigTarget); the hole grids use TightFovy
    std::uint32_t threads = 1;
    std::uint32_t stressPoses = 16;  ///< per entry
    std::uint32_t stressSeed = 0;
    std::uint32_t pathFrames = 240;  ///< per shell
};

enum class ArmKind { Plain, Backface, GroupMask, BackfaceGroupMask, ViewExact };

struct ArmSpec {
    std::string name;
    ArmKind kind = ArmKind::Plain;
    std::vector<std::uint8_t> removeGroup; ///< entries x groups, only for GroupMask and BackfaceGroupMask
};

struct ViewRow {
    std::uint32_t view = 0;
    std::int32_t entry = -1;     ///< the tree used; -1 the fallback tree (also an entry that kept all or nothing), -2 a ViewExact per-view tree
    double cost = 0;             ///< CompositeTraversalCost over the cost grid (Ct, Ci from params)
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    std::uint32_t hitRays = 0;   ///< copied from the view: hits of the hole grid
    std::uint32_t holes = 0;     ///< hole rays with fullPrim >= 0 whose triangle this tree removed
    std::uint64_t cullNodeTests = 0;
    std::uint64_t cullObjectTests = 0;
    std::uint64_t cullVisible = 0;
};

struct EntryRow {
    std::int32_t entry = 0;
    std::uint64_t nodes = 0;
    std::uint64_t prims = 0;
    std::uint64_t bytes = 0;
    std::uint64_t removedTriangles = 0;
    double buildSeconds = 0;     ///< reported only, never gated
};

struct StressRow {
    std::int32_t entry = 0;
    std::uint32_t poses = 0;
    double cost = 0;             ///< summed over the poses, on the cost grid
    std::uint32_t hitRays = 0;   ///< summed, hole grid
    std::uint32_t holes = 0;     ///< summed, hole grid
    float worstHoleShare = 0;    ///< NaN when no pose had a hit ray
};

struct PathRow {
    std::uint32_t shell = 0;
    std::uint32_t frames = 0;
    std::uint32_t swaps = 0;
    std::uint32_t fallbackFrames = 0;
    double cost = 0;             ///< summed over the frames
    float worstHoleShare = 0;    ///< NaN when no frame had a hit ray
};

struct ArmResult {
    std::string name;
    std::vector<ViewRow> views;      ///< one per ViewData, same order
    std::vector<EntryRow> entries;   ///< Plain and ViewExact: empty. Others: one per bucket entry
    std::vector<StressRow> stress;   ///< Plain and ViewExact: empty
    std::vector<PathRow> paths;      ///< Plain and ViewExact: empty
};

/// Camera, both ray grids and the full-mesh answer on the hole grid for each row of \p poses named in \p viewRows, in
/// \p viewRows order. The cost grid is GenerateRayGrid(pose.camera, rays, 1.0f, out, 0), jitter 0, the same call idea 75
/// makes. The hole grid is the same call on a copy of the camera with fovy TightFovy(eye, rigTarget, meshRadius, fovy).
[[nodiscard]] std::vector<ViewData> PrepareViews(const MeasureInputs& in, std::span<const camera::OrbitPose> poses,
                                                 std::span<const std::uint32_t> viewRows);

/// Count one arm, as plan section 4. Per entry the removal is MarkBackfaceRemoval, MarkGroupRemoval, or for
/// BackfaceGroupMask MarkBackfaceRemoval then AddGroupRemoval, then always ApplyBallVeto, then BuildKeptTree. If an
/// entry keeps every triangle or nothing, it uses the full tree, with removedTriangles 0 (nothing kept is reported the
/// same way), and its views report entry -1. A view uses FindEntry(eye); -1 traces the full tree. Cost is counted on
/// the cost grid and holes on the hole grid; stress poses and path frames do the same.
/// ViewExact builds one tree per view with MarkBackfaceRemoval(centre = eye, radius = 0) and ApplyBallVeto(eye, 0).
/// Culling: Frustum from render::MakeFrustumFromCamera(camera, 1.0f, 0.01f, 1.0e5f), QueryCountedTree<true> over the
/// tree used. Stress poses and paths are described in plan section 12. Throws std::runtime_error on an internal
/// failure. A hole in a Backface arm is NOT checked here; the flow checks it.
[[nodiscard]] ArmResult MeasureArm(const MeasureInputs& in, std::span<const ViewData> views, const ArmSpec& arm);

struct NormalConeRow {
    std::uint32_t view = 0;
    std::uint64_t trianglesSubmitted = 0; ///< triangles of groups whose cone is not back-facing from the eye
    std::uint64_t groupsCulled = 0;
};

/// The per-view normal-cone cluster culling baseline over the same groups (spatial::ComputeNormalCone and
/// spatial::NormalConeBackfacing), for the culling report only. Open groups are never culled.
[[nodiscard]] std::vector<NormalConeRow> MeasureNormalCone(const MeasureInputs& in, std::span<const ViewData> views);

// ---- x79_selfcheck.cpp -----------------------------------------------------------------------------------

/// Built-in meshes only (no file read). Returns 0 when every check holds, else 2, printing each failure to stderr.
[[nodiscard]] int RunSelfCheck();

} // namespace nosp::x79
