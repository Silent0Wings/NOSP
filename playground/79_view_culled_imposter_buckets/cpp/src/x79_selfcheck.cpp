// Idea 79 (view-culled imposter buckets): the built-in self-check of nosp_x79_buckets --self-check.
// The contract is x79_contract.hpp; the plan is .ignore/implementation/plan_view_culled_imposter_buckets.md, section 6.
// Built-in meshes only (an icosphere, a cube, an open quad and an inside-out cube). No file is read.

#include "x79_contract.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <exception>
#include <map>
#include <random>
#include <span>
#include <string>
#include <utility>
#include <vector>

namespace nosp::x79 {

namespace {

constexpr std::uint32_t kIcoSubdivisions = 3; // 20 * 4^3 = 1280 triangles
constexpr std::uint32_t kMaxGroup = 64;
constexpr std::uint32_t kRayGrid = 32;        // GenerateRayGrid resolution, as idea 75 calls it
constexpr std::uint32_t kSeed = 79u;

// ---- double-precision vector helpers ------------------------------------------------------------------------

struct D3 {
    double x = 0.0;
    double y = 0.0;
    double z = 0.0;
};

D3 ToD(Vector3 v) noexcept {
    return D3{ static_cast<double>(v.x), static_cast<double>(v.y), static_cast<double>(v.z) };
}

D3 operator+(D3 a, D3 b) noexcept { return D3{ a.x + b.x, a.y + b.y, a.z + b.z }; }
D3 operator-(D3 a, D3 b) noexcept { return D3{ a.x - b.x, a.y - b.y, a.z - b.z }; }
D3 operator*(D3 a, double s) noexcept { return D3{ a.x * s, a.y * s, a.z * s }; }

double Dot3(D3 a, D3 b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }

D3 Cross3(D3 a, D3 b) noexcept {
    return D3{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}

double Len3(D3 a) noexcept { return std::sqrt(Dot3(a, a)); }

double DistD(Vector3 a, Vector3 b) noexcept { return Len3(ToD(a) - ToD(b)); }

Vector3 UnitV(Vector3 v) noexcept {
    const float l = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
    return Vector3{ v.x / l, v.y / l, v.z / l };
}

float Comp(Vector3 v, int a) noexcept {
    return a == 0 ? v.x : (a == 1 ? v.y : v.z);
}

/// Un-normalised normal, cross(v1 - v0, v2 - v0), in double.
D3 RawNormal(const Triangle& t) noexcept {
    return Cross3(ToD(t.v1) - ToD(t.v0), ToD(t.v2) - ToD(t.v0));
}

// ---- built-in meshes ----------------------------------------------------------------------------------------

/// Swaps v1 and v2 of every triangle whose normal points towards the origin (valid for meshes centred on it).
void OrientOutward(std::vector<Triangle>& tris) noexcept {
    for (Triangle& t : tris) {
        const D3 centroid = ToD(t.v0) + ToD(t.v1) + ToD(t.v2);
        if (Dot3(RawNormal(t), centroid) < 0.0) std::swap(t.v1, t.v2);
    }
}

/// Welded, closed, outward-wound icosphere of radius 1. Edge midpoints are cached, so shared vertices are bitwise equal.
std::vector<Triangle> Icosphere(std::uint32_t subdivisions) {
    using Face = std::array<std::uint32_t, 3>;
    const float t = (1.0f + std::sqrt(5.0f)) * 0.5f;
    std::vector<Vector3> v = {
        Vector3{ -1.0f, t, 0.0f },  Vector3{ 1.0f, t, 0.0f },   Vector3{ -1.0f, -t, 0.0f }, Vector3{ 1.0f, -t, 0.0f },
        Vector3{ 0.0f, -1.0f, t },  Vector3{ 0.0f, 1.0f, t },   Vector3{ 0.0f, -1.0f, -t }, Vector3{ 0.0f, 1.0f, -t },
        Vector3{ t, 0.0f, -1.0f },  Vector3{ t, 0.0f, 1.0f },   Vector3{ -t, 0.0f, -1.0f }, Vector3{ -t, 0.0f, 1.0f },
    };
    for (Vector3& p : v) p = UnitV(p);
    std::vector<Face> faces = {
        Face{ 0, 11, 5 }, Face{ 0, 5, 1 },   Face{ 0, 1, 7 },    Face{ 0, 7, 10 },   Face{ 0, 10, 11 },
        Face{ 1, 5, 9 },  Face{ 5, 11, 4 },  Face{ 11, 10, 2 },  Face{ 10, 7, 6 },   Face{ 7, 1, 8 },
        Face{ 3, 9, 4 },  Face{ 3, 4, 2 },   Face{ 3, 2, 6 },    Face{ 3, 6, 8 },    Face{ 3, 8, 9 },
        Face{ 4, 9, 5 },  Face{ 2, 4, 11 },  Face{ 6, 2, 10 },   Face{ 8, 6, 7 },    Face{ 9, 8, 1 },
    };
    for (std::uint32_t s = 0; s < subdivisions; ++s) {
        std::map<std::pair<std::uint32_t, std::uint32_t>, std::uint32_t> cache;
        auto midpoint = [&v, &cache](std::uint32_t a, std::uint32_t b) -> std::uint32_t {
            const auto key = std::make_pair(std::min(a, b), std::max(a, b));
            const auto it = cache.find(key);
            if (it != cache.end()) return it->second;
            const Vector3 m{ 0.5f * (v[a].x + v[b].x), 0.5f * (v[a].y + v[b].y), 0.5f * (v[a].z + v[b].z) };
            v.push_back(UnitV(m));
            const auto id = static_cast<std::uint32_t>(v.size() - 1);
            cache.emplace(key, id);
            return id;
        };
        std::vector<Face> next;
        next.reserve(faces.size() * 4);
        for (const Face& f : faces) {
            const std::uint32_t ab = midpoint(f[0], f[1]);
            const std::uint32_t bc = midpoint(f[1], f[2]);
            const std::uint32_t ca = midpoint(f[2], f[0]);
            next.push_back(Face{ f[0], ab, ca });
            next.push_back(Face{ f[1], bc, ab });
            next.push_back(Face{ f[2], ca, bc });
            next.push_back(Face{ ab, bc, ca });
        }
        faces = std::move(next);
    }
    std::vector<Triangle> tris;
    tris.reserve(faces.size());
    for (const Face& f : faces) tris.push_back(Triangle{ v[f[0]], v[f[1]], v[f[2]] });
    OrientOutward(tris);
    return tris;
}

/// Axis-aligned cube, corners at +-1, closed and outward wound.
std::vector<Triangle> Cube() {
    std::array<Vector3, 8> p{};
    for (std::uint32_t i = 0; i < 8; ++i) {
        p[i] = Vector3{ (i & 1u) != 0 ? 1.0f : -1.0f, (i & 2u) != 0 ? 1.0f : -1.0f, (i & 4u) != 0 ? 1.0f : -1.0f };
    }
    static constexpr std::uint32_t kFaces[12][3] = {
        { 1, 3, 7 }, { 1, 7, 5 }, { 0, 4, 6 }, { 0, 6, 2 }, { 2, 6, 7 }, { 2, 7, 3 },
        { 0, 1, 5 }, { 0, 5, 4 }, { 4, 5, 7 }, { 4, 7, 6 }, { 0, 2, 3 }, { 0, 3, 1 },
    };
    std::vector<Triangle> tris;
    for (const auto& f : kFaces) tris.push_back(Triangle{ p[f[0]], p[f[1]], p[f[2]] });
    OrientOutward(tris);
    return tris;
}

/// Two triangles sharing one edge, lying in z = 0. Open: four boundary edges.
std::vector<Triangle> OpenQuad() {
    const Vector3 a{ 0.0f, 0.0f, 0.0f };
    const Vector3 b{ 1.0f, 0.0f, 0.0f };
    const Vector3 c{ 1.0f, 1.0f, 0.0f };
    const Vector3 d{ 0.0f, 1.0f, 0.0f };
    return { Triangle{ a, b, c }, Triangle{ a, c, d } };
}

/// The cube with every triangle's v1 and v2 swapped.
std::vector<Triangle> InsideOutCube() {
    std::vector<Triangle> tris = Cube();
    for (Triangle& t : tris) std::swap(t.v1, t.v2);
    return tris;
}

// ---- checks -------------------------------------------------------------------------------------------------

struct Check {
    int failures = 0;
    int total = 0;
    void Expect(bool ok, const std::string& what) {
        ++total;
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "[x79_buckets] self-check FAILED: %s\n", what.c_str());
    }
};

/// True when \p inner lies inside \p outer, up to a relative tolerance (float box arithmetic). As idea 75 does.
bool Contains(const BoundingBox& outer, const BoundingBox& inner) noexcept {
    for (int a = 0; a < 3; ++a) {
        const float extent = std::max(Comp(outer.max, a) - Comp(outer.min, a), 1.0f);
        const float tol = 1e-5f * extent;
        if (Comp(inner.min, a) < Comp(outer.min, a) - tol) return false;
        if (Comp(inner.max, a) > Comp(outer.max, a) + tol) return false;
    }
    return true;
}

void CollectPrims(const CountedTree& t, std::uint32_t node, std::vector<std::uint32_t>& out) {
    const spatial::CountedNode& n = t.nodes[node];
    if (n.childCount == 0) {
        for (std::uint32_t k = 0; k < n.primCount; ++k) out.push_back(t.primIndices[n.firstPrim + k]);
        return;
    }
    for (std::uint32_t k = 0; k < n.childCount; ++k) CollectPrims(t, n.firstChild + k, out);
}

/// Every parent box contains its children's boxes, and every leaf box contains its triangles' boxes.
bool BoxesNest(const CountedTree& t, std::span<const BoundingBox> boxes) {
    for (const spatial::CountedNode& node : t.nodes) {
        if (node.childCount > 0) {
            for (std::uint32_t k = 0; k < node.childCount; ++k) {
                if (!Contains(node.box, t.nodes[node.firstChild + k].box)) return false;
            }
        } else {
            for (std::uint32_t k = 0; k < node.primCount; ++k) {
                const std::uint32_t p = t.primIndices[node.firstPrim + k];
                if (p >= boxes.size() || !Contains(node.box, boxes[p])) return false;
            }
        }
    }
    return true;
}

/// One camera at \p eye looking at \p target, rays from GenerateRayGrid with jitter 0 (as idea 75 calls it).
std::vector<Ray> ViewRays(Vector3 eye, Vector3 target) {
    Camera3D cam{};
    cam.position = eye;
    cam.target = target;
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = 0;
    std::vector<Ray> rays;
    nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(cam, kRayGrid, 1.0f, rays, 0);
    return rays;
}

void CheckTopology(Check& chk) {
    const std::vector<Triangle> cube = Cube();
    const Topology c = AnalyseTopology(cube);
    bool oneComponent = c.componentBox.size() == 1;
    for (const std::uint32_t id : c.componentOf) oneComponent = oneComponent && id == c.componentOf[0];
    chk.Expect(oneComponent, "cube: all triangles form one component");
    chk.Expect(c.closedTriangles == 12, "cube: all 12 triangles are closed");
    chk.Expect(c.boundaryEdges == 0, "cube: no boundary edges");

    const Topology quad = AnalyseTopology(OpenQuad());
    chk.Expect(quad.closedTriangles == 0, "open quad: no triangle is closed");
    chk.Expect(quad.boundaryEdges == 4, "open quad: four boundary edges");

    const Topology inside = AnalyseTopology(InsideOutCube());
    chk.Expect(inside.negativeVolumeComponents == 1, "inside-out cube: one negative-volume component");
    chk.Expect(inside.closedTriangles == 0, "inside-out cube: no triangle is closed");

    std::vector<Triangle> flipped = Cube();
    std::swap(flipped[0].v1, flipped[0].v2);
    const Topology fl = AnalyseTopology(flipped);
    chk.Expect(fl.misorientedEdges > 0, "cube with one flipped triangle: misoriented edges reported");
    chk.Expect(fl.closedTriangles == 0, "cube with one flipped triangle: no triangle is closed");
}

void CheckGroups(Check& chk) {
    const std::vector<Triangle> tris = Icosphere(kIcoSubdivisions);
    const Topology topo = AnalyseTopology(tris);
    const Groups g = BuildGroups(tris, topo, kMaxGroup);
    const std::size_t groups = g.desc.size();

    std::vector<std::uint32_t> count(groups, 0);
    bool inRange = g.groupOf.size() == tris.size();
    for (const std::uint32_t id : g.groupOf) {
        if (id < groups) {
            ++count[id];
        } else {
            inRange = false;
        }
    }
    chk.Expect(inRange, "icosphere groups: every triangle's group is in range");

    bool countsMatch = true;
    bool fitsGroup = true;
    bool allRemovable = true;
    std::uint64_t sum = 0;
    for (std::size_t i = 0; i < groups; ++i) {
        if (g.desc[i].triangles != count[i]) countsMatch = false;
        if (g.desc[i].triangles > kMaxGroup) fitsGroup = false;
        if (g.desc[i].removable != 1) allRemovable = false;
        sum += g.desc[i].triangles;
    }
    chk.Expect(countsMatch, "icosphere groups: triangles per group do not match groupOf");
    chk.Expect(fitsGroup, "icosphere groups: a group holds more than 64 triangles");
    chk.Expect(sum == tris.size(), "icosphere groups: group triangles do not sum to the mesh size");
    chk.Expect(allRemovable, "icosphere groups: a group is not removable although the mesh is closed");

    const std::vector<Triangle> quad = OpenQuad();
    const Groups qg = BuildGroups(quad, AnalyseTopology(quad), kMaxGroup);
    bool noneRemovable = !qg.desc.empty();
    for (const GroupDesc& d : qg.desc) noneRemovable = noneRemovable && d.removable == 0;
    chk.Expect(noneRemovable, "open quad groups: every group is non-removable");
}

void CheckFibonacci(Check& chk) {
    bool unit = true;
    for (std::uint32_t i = 0; i < 32; ++i) {
        const double len = Len3(ToD(FibonacciDirection(i, 32)));
        if (std::fabs(len - 1.0) > 1e-5) unit = false;
    }
    chk.Expect(unit, "FibonacciDirection(i, 32) is unit length within 1e-5 for i in 0..31");
}

void CheckBucket(Check& chk) {
    const float shells[] = { 6.0f, 12.0f };
    const Vector3 origin{ 0.0f, 0.0f, 0.0f };
    const Bucket b = BuildBucket(origin, shells, 32, 0.01f);
    chk.Expect(b.entries.size() == 64, "bucket: 2 shells x 32 directions give 64 entries");
    chk.Expect(b.entries.size() > 37 && b.entries[37].shell == 1, "bucket: entry 37 is in shell 1");
    chk.Expect(b.coveringRadius > 0.0 && b.coveringRadius < 1.2, "bucket: covering radius is in (0, 1.2) radians");

    std::size_t misses = 0;
    std::size_t outside = 0;
    for (std::uint32_t k = 0; k < 2000; ++k) {
        const Vector3 d = FibonacciDirection(k, 2000);
        const Vector3 p{ 6.0f * d.x, 6.0f * d.y, 6.0f * d.z };
        const std::int32_t idx = FindEntry(b, p);
        if (idx < 0) {
            ++misses;
            continue;
        }
        const BucketEntry& e = b.entries[static_cast<std::size_t>(idx)];
        if (DistD(p, e.centre) > static_cast<double>(e.radius) * (1.0 + 1e-5)) ++outside;
    }
    chk.Expect(misses == 0, "bucket: FindEntry returned -1 for a point on the radius-6 sphere");
    chk.Expect(outside == 0, "bucket: FindEntry returned an entry whose ball does not contain the point");
    chk.Expect(FindEntry(b, origin) == -1, "bucket: FindEntry at the origin returns -1");
}

void CheckBallRemoval(Check& chk) {
    const std::vector<Triangle> tris = Icosphere(kIcoSubdivisions);
    const Topology topo = AnalyseTopology(tris);
    const std::size_t n = tris.size();
    std::vector<std::uint8_t> removeTri(n, 0);
    const Vector3 centre{ 6.0f, 0.0f, 0.0f };
    const float radius = 2.0f;
    MarkBackfaceRemoval(tris, topo.closedTriangle, centre, radius, removeTri);

    // 256 deterministic points in the ball, by rejection in the cube.
    std::mt19937 rng(kSeed);
    std::uniform_real_distribution<double> unit(-1.0, 1.0);
    std::vector<D3> samples;
    const D3 c = ToD(centre);
    while (samples.size() < 256) {
        const double x = unit(rng);
        const double y = unit(rng);
        const double z = unit(rng);
        if (x * x + y * y + z * z > 1.0) continue;
        samples.push_back(c + D3{ 2.0 * x, 2.0 * y, 2.0 * z });
    }

    std::size_t removed = 0;
    std::size_t violating = 0;
    for (std::size_t t = 0; t < n; ++t) {
        if (removeTri[t] == 0) continue;
        ++removed;
        const D3 raw = RawNormal(tris[t]);
        const double len = Len3(raw);
        if (len == 0.0) {
            ++violating;
            continue;
        }
        const D3 nrm = raw * (1.0 / len);
        const D3 v0 = ToD(tris[t].v0);
        for (const D3& p : samples) {
            if (!(Dot3(nrm, p - v0) < 0.0)) {
                ++violating;
                break;
            }
        }
    }
    chk.Expect(removed > 0, "ball test: the ball marks at least one triangle");
    chk.Expect(violating == 0, "ball test: a triangle marked for removal faces towards a sampled ball point");
}

void CheckVeto(Check& chk) {
    const std::vector<Triangle> tris = Icosphere(kIcoSubdivisions);
    const Topology topo = AnalyseTopology(tris);
    const std::size_t n = tris.size();

    std::vector<std::uint8_t> atOrigin(n, 1);
    ApplyBallVeto(topo, Vector3{ 0.0f, 0.0f, 0.0f }, 0.5f, atOrigin);
    bool allCleared = true;
    for (const std::uint8_t r : atOrigin) allCleared = allCleared && r == 0;
    chk.Expect(allCleared, "ball veto: a ball at the origin that meets every component clears every triangle");

    std::vector<std::uint8_t> farAway(n, 1);
    ApplyBallVeto(topo, Vector3{ 6.0f, 0.0f, 0.0f }, 2.0f, farAway);
    bool allKept = true;
    for (const std::uint8_t r : farAway) allKept = allKept && r == 1;
    chk.Expect(allKept, "ball veto: a ball that misses every component clears nothing");
}

void CheckKeptTreeParity(Check& chk) {
    const std::vector<Triangle> tris = Icosphere(kIcoSubdivisions);
    const std::size_t n = tris.size();
    std::vector<BoundingBox> boxes;
    spatial::ComputeTriangleBounds(tris, boxes);
    const std::vector<std::uint8_t> none(n, 0);
    const TreeParams params{};

    CountedTree kept;
    std::string why;
    const bool built = BuildKeptTree(boxes, tris, none, params, kept, why);
    chk.Expect(built, "kept tree with nothing removed: BuildKeptTree failed: " + why);
    if (!built) return;

    std::vector<std::uint32_t> ids;
    CollectPrims(kept, 0, ids);
    std::vector<std::uint8_t> seen(n, 0);
    bool once = ids.size() == n;
    for (const std::uint32_t p : ids) {
        if (p >= n || seen[p] != 0) {
            once = false;
            break;
        }
        seen[p] = 1;
    }
    chk.Expect(once, "kept tree with nothing removed: every triangle appears exactly once in the leaves");
    chk.Expect(BoxesNest(kept, boxes), "kept tree with nothing removed: a parent box does not contain its children");

    spatial::ExportInputs in{};
    in.triangles = tris;
    in.objectBoxes = boxes;
    in.bucketSize = params.bucket;
    in.maxDepth = params.maxDepth;
    in.binCount = params.bins;
    CountedTree sah;
    const spatial::ExportResult sr = spatial::BuildCountedSahTree(in, sah);
    chk.Expect(sr.ok(), "default SAH reference tree failed: " + sr.reason);
    if (!sr.ok()) return;

    spatial::CountedScratch keptScratch;
    spatial::CountedScratch sahScratch;
    keptScratch.Reserve(kept);
    sahScratch.Reserve(sah);

    const Vector3 dirs[3] = { { 1.0f, 0.3f, 0.2f }, { -0.4f, 1.0f, 0.5f }, { 0.2f, -0.6f, -1.0f } };
    std::size_t tMismatch = 0;
    std::size_t hits = 0;
    std::size_t ties = 0;
    for (const Vector3& d : dirs) {
        const float len = std::sqrt(d.x * d.x + d.y * d.y + d.z * d.z);
        const Vector3 eye{ 3.0f * d.x / len, 3.0f * d.y / len, 3.0f * d.z / len };
        const std::vector<Ray> rays = ViewRays(eye, Vector3{ 0.0f, 0.0f, 0.0f });
        for (const Ray& ray : rays) {
            const spatial::RayHit a = spatial::TraverseCountedTree<true>(kept, tris, ray, keptScratch);
            const spatial::RayHit b = spatial::TraverseCountedTree<true>(sah, tris, ray, sahScratch);
            if (a.t != b.t) {
                ++tMismatch;
                continue;
            }
            if (a.t >= 0.0f) {
                ++hits;
                if (a.prim != b.prim) ++ties; // an exactly equal t on two triangles (a shared edge)
            }
        }
    }
    chk.Expect(hits > 0, "parity: no ray hit the icosphere");
    chk.Expect(tMismatch == 0, "parity: closest-hit t differs from the default SAH tree");
    chk.Expect(ties * 200 <= hits, "parity: closest-hit prim differs from the default SAH tree on more than 0.5 % of hits");
}

void CheckNoHoles(Check& chk) {
    const std::vector<Triangle> tris = Icosphere(kIcoSubdivisions);
    const Topology topo = AnalyseTopology(tris);
    const std::size_t n = tris.size();
    std::vector<BoundingBox> boxes;
    spatial::ComputeTriangleBounds(tris, boxes);
    const TreeParams params{};

    std::vector<std::uint8_t> removeTri(n, 0);
    MarkBackfaceRemoval(tris, topo.closedTriangle, Vector3{ 6.0f, 0.0f, 0.0f }, 2.0f, removeTri);
    std::size_t removed = 0;
    for (const std::uint8_t r : removeTri) removed += r != 0 ? 1u : 0u;
    chk.Expect(removed * 10 >= n, "no holes: the back-face rule removes at least 10 % of the triangles");
    chk.Expect(removed < n, "no holes: at least one triangle is kept");

    const std::vector<std::uint8_t> none(n, 0);
    CountedTree full;
    CountedTree kept;
    std::string why;
    const bool fullOk = BuildKeptTree(boxes, tris, none, params, full, why);
    chk.Expect(fullOk, "no holes: full tree failed: " + why);
    const bool keptOk = BuildKeptTree(boxes, tris, removeTri, params, kept, why);
    chk.Expect(keptOk, "no holes: kept tree failed: " + why);
    if (!fullOk || !keptOk) return;

    spatial::CountedScratch fullScratch;
    spatial::CountedScratch keptScratch;
    fullScratch.Reserve(full);
    keptScratch.Reserve(kept);

    std::mt19937 rng(kSeed);
    std::uniform_real_distribution<double> unit(-1.0, 1.0);
    std::size_t mismatches = 0;
    std::size_t overfullViews = 0;
    for (std::uint32_t e = 0; e < 64; ++e) {
        double x = 0.0;
        double y = 0.0;
        double z = 0.0;
        do {
            x = unit(rng);
            y = unit(rng);
            z = unit(rng);
        } while (x * x + y * y + z * z > 1.0);
        const Vector3 eye{ 6.0f + 2.0f * static_cast<float>(x), 2.0f * static_cast<float>(y),
                           2.0f * static_cast<float>(z) };
        const std::vector<Ray> rays = ViewRays(eye, Vector3{ 0.0f, 0.0f, 0.0f });
        std::size_t viewHits = 0;
        std::size_t viewHoles = 0;
        for (const Ray& ray : rays) {
            const spatial::RayHit rf = spatial::TraverseCountedTree<true>(full, tris, ray, fullScratch);
            const spatial::RayHit rk = spatial::TraverseCountedTree<true>(kept, tris, ray, keptScratch);
            if (rf.t != rk.t) ++mismatches;
            if (rf.t >= 0.0f) ++viewHits;
            if (rf.t >= 0.0f && removeTri[rf.prim] != 0) ++viewHoles;
        }
        // A view may hold one hole, or 0.1 % of its hits when that is larger, from a float tie on a shared edge (plan 4).
        if (static_cast<double>(viewHoles) > std::max(1.0, 0.001 * static_cast<double>(viewHits))) ++overfullViews;
    }
    chk.Expect(overfullViews == 0,
               "no holes: a view holds more back-face holes than one ray or 0.1 % of its hits");
    chk.Expect(mismatches == 0, "no holes: kept-tree closest-hit t differs from the full tree");
}

// ---- measured-arm, label, field-of-view and covering checks (round 26) -----------------------------------------

constexpr float kFullFovy = 45.0f;
constexpr float kShellDistance = 6.0f;
constexpr std::uint32_t kDirections = 32;

/// The icosphere with the inputs MeasureArm and ComputeLabels need: one shell of 32 entries, the full-mesh tree.
struct Fixture {
    std::vector<Triangle> tris;
    std::vector<BoundingBox> boxes;
    Topology topo;
    Groups groups;
    Bucket bucket;
    CountedTree full;
    float meshRadius = 0.0f;
    bool treeOk = false;
    std::string why;
};

Fixture MakeFixture() {
    Fixture f;
    f.tris = Icosphere(kIcoSubdivisions);
    spatial::ComputeTriangleBounds(f.tris, f.boxes);
    f.topo = AnalyseTopology(f.tris);
    f.groups = BuildGroups(f.tris, f.topo, kMaxGroup);
    const float shells[] = { kShellDistance };
    f.bucket = BuildBucket(Vector3{ 0.0f, 0.0f, 0.0f }, shells, kDirections, 0.01f);
    f.meshRadius = MeshRadiusAround(f.tris, Vector3{ 0.0f, 0.0f, 0.0f });
    const std::vector<std::uint8_t> none(f.tris.size(), 0);
    f.treeOk = BuildKeptTree(f.boxes, f.tris, none, TreeParams{}, f.full, f.why);
    return f;
}

/// MeasureInputs over a fixture, with the hole grids at MeshRadiusAround and small stress and path counts.
MeasureInputs MakeInputs(const Fixture& f) {
    MeasureInputs in;
    in.tris = f.tris;
    in.boxes = f.boxes;
    in.topo = &f.topo;
    in.groups = &f.groups;
    in.bucket = &f.bucket;
    in.full = &f.full;
    in.rays = kRayGrid;
    in.fovy = kFullFovy;
    in.rigTarget = Vector3{ 0.0f, 0.0f, 0.0f };
    in.meshRadius = f.meshRadius;
    in.threads = 1;
    in.stressPoses = 1;
    in.pathFrames = 2;
    return in;
}

Camera3D MakeCamera(Vector3 eye, Vector3 target, float fovy) {
    Camera3D cam{};
    cam.position = eye;
    cam.target = target;
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = fovy;
    cam.projection = 0;
    return cam;
}

/// Rays of GenerateRayGrid for \p cam with jitter 0, at kRayGrid resolution.
std::vector<Ray> GridRays(const Camera3D& cam) {
    std::vector<Ray> rays;
    nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(cam, kRayGrid, 1.0f, rays, 0);
    return rays;
}

/// Closest full-mesh triangle per ray, or -1 on a miss.
std::vector<std::int32_t> ClosestPrims(const CountedTree& full, std::span<const Triangle> tris,
                                       std::span<const Ray> rays) {
    spatial::CountedScratch scratch;
    scratch.Reserve(full);
    std::vector<std::int32_t> out(rays.size(), -1);
    for (std::size_t k = 0; k < rays.size(); ++k) {
        const spatial::RayHit hit = spatial::TraverseCountedTree<true>(full, tris, rays[k], scratch);
        if (hit.t >= 0.0f) out[k] = static_cast<std::int32_t>(hit.prim);
    }
    return out;
}

std::uint32_t HitCount(const std::vector<std::int32_t>& prims) noexcept {
    std::uint32_t hits = 0;
    for (const std::int32_t p : prims) hits += p >= 0 ? 1u : 0u;
    return hits;
}

/// A view from \p eye at \p target: the cost grid at kFullFovy, the hole grid at TightFovy, both traced on the full mesh.
ViewData MakeView(std::uint32_t id, Vector3 eye, Vector3 target, const Fixture& f) {
    ViewData v;
    v.view = id;
    v.camera = MakeCamera(eye, target, kFullFovy);
    v.rays = GridRays(v.camera);
    const float fovy = TightFovy(eye, target, f.meshRadius, kFullFovy);
    v.holeRays = GridRays(MakeCamera(eye, target, fovy));
    v.fullPrim = ClosestPrims(f.full, f.tris, v.holeRays);
    v.hitRays = HitCount(v.fullPrim);
    return v;
}

ArmSpec MakeArm(const char* name, ArmKind kind, std::vector<std::uint8_t> removeGroup) {
    ArmSpec arm;
    arm.name = name;
    arm.kind = kind;
    arm.removeGroup = std::move(removeGroup);
    return arm;
}

/// [CODE-01] A group-mask arm on the closed icosphere: removing one visible group makes holes, and exactly the hole rays
/// whose closest triangle lies in that group.
void CheckGroupMaskHoles(Check& chk, const Fixture& f) {
    const std::size_t entries = f.bucket.entries.size();
    const std::size_t groups = f.groups.desc.size();
    const Vector3 origin{ 0.0f, 0.0f, 0.0f };
    // Entry 0's ball misses the mesh bounds, so the ball veto keeps its groups. Its centre is the eye, so the view uses entry 0.
    const std::vector<ViewData> views = { MakeView(0, f.bucket.entries[0].centre, origin, f) };
    const ViewData& view = views[0];

    std::int32_t firstHit = -1;
    for (const std::int32_t p : view.fullPrim) {
        if (p >= 0) {
            firstHit = p;
            break;
        }
    }
    chk.Expect(firstHit >= 0, "group mask: the view sees the closed icosphere");
    if (firstHit < 0) return;
    const std::uint32_t group = f.groups.groupOf[static_cast<std::size_t>(firstHit)];

    std::vector<std::uint8_t> removeGroup(entries * groups, 0);
    removeGroup[group] = 1; // entry 0, row 0
    const ArmSpec arm = MakeArm("group", ArmKind::GroupMask, std::move(removeGroup));
    const MeasureInputs in = MakeInputs(f);
    const ArmResult result = MeasureArm(in, views, arm);
    const ViewRow& row = result.views[0];

    std::uint32_t expected = 0;
    for (const std::int32_t p : view.fullPrim) {
        if (p >= 0 && f.groups.groupOf[static_cast<std::size_t>(p)] == group) ++expected;
    }
    chk.Expect(row.entry == 0, "group mask: the view uses the tree of entry 0");
    chk.Expect(row.holes > 0, "group mask: removing a visible group makes holes");
    chk.Expect(row.holes == expected, "group mask: holes equal the hole rays whose closest triangle is in the removed group");
}

/// The back-face arms on the closed icosphere. A BackfaceGroupMask arm removes at least the triangles a Backface arm
/// removes for each entry. A Backface arm leaves at most one hole per view, the exact-edge view included ([GFX-03]).
void CheckBackfaceArms(Check& chk, const Fixture& f) {
    const std::size_t entries = f.bucket.entries.size();
    const std::size_t groups = f.groups.desc.size();
    const Vector3 origin{ 0.0f, 0.0f, 0.0f };

    std::vector<ViewData> views;
    for (std::size_t e = 0; e < entries; e += 8) {
        views.push_back(MakeView(static_cast<std::uint32_t>(views.size()), f.bucket.entries[e].centre, origin, f));
    }

    // [GFX-03] One ray aimed exactly through the midpoint of a shared edge (edge v0-v1 of triangle 0, which a closed
    // mesh shares with its neighbour), from a radial eye on the shell. The view's hole grid is that single ray.
    const Vector3 a = f.tris[0].v0;
    const Vector3 b = f.tris[0].v1;
    const Vector3 mid{ 0.5f * (a.x + b.x), 0.5f * (a.y + b.y), 0.5f * (a.z + b.z) };
    const float midLen = std::sqrt(mid.x * mid.x + mid.y * mid.y + mid.z * mid.z);
    const float scale = kShellDistance / midLen;
    const Vector3 eye{ mid.x * scale, mid.y * scale, mid.z * scale };
    ViewData edge = MakeView(static_cast<std::uint32_t>(views.size()), eye, origin, f);
    edge.holeRays = { Ray{ eye, Vector3{ mid.x - eye.x, mid.y - eye.y, mid.z - eye.z } } };
    edge.fullPrim = ClosestPrims(f.full, f.tris, edge.holeRays);
    edge.hitRays = HitCount(edge.fullPrim);
    views.push_back(edge);

    std::vector<std::uint8_t> mask(entries * groups, 0);
    for (std::size_t e = 0; e < entries; ++e) {
        for (std::size_t g = 0; g < groups; ++g) mask[e * groups + g] = (e + g) % 2 == 0 ? 1 : 0;
    }
    const MeasureInputs in = MakeInputs(f);
    const ArmSpec backface = MakeArm("backface", ArmKind::Backface, {});
    const ArmSpec masked = MakeArm("backface+mask", ArmKind::BackfaceGroupMask, std::move(mask));
    const ArmResult rb = MeasureArm(in, views, backface);
    const ArmResult rm = MeasureArm(in, views, masked);

    bool oneHole = rb.views.size() == views.size();
    for (const ViewRow& row : rb.views) oneHole = oneHole && row.holes <= 1;
    chk.Expect(oneHole, "backface arm: at most one hole per view on the closed icosphere, the exact-edge view included");

    bool moreRemoved = rb.entries.size() == entries && rm.entries.size() == entries;
    for (std::size_t e = 0; moreRemoved && e < entries; ++e) {
        moreRemoved = rm.entries[e].removedTriangles >= rb.entries[e].removedTriangles;
    }
    chk.Expect(moreRemoved, "backface+mask arm: removes at least as many triangles per entry as the backface arm");
}

/// AddGroupRemoval sets every triangle of the removed group and leaves the triangles of other groups as they were.
void CheckAddGroupRemoval(Check& chk, const Fixture& f) {
    const std::size_t n = f.tris.size();
    const std::size_t groups = f.groups.desc.size();
    const std::uint32_t target = static_cast<std::uint32_t>(groups / 2);
    std::vector<std::uint8_t> prior(n, 0);
    for (std::size_t t = 0; t < n; ++t) prior[t] = static_cast<std::uint8_t>(t % 3 == 0 ? 1 : 0);
    std::vector<std::uint8_t> removeGroup(groups, 0);
    removeGroup[target] = 1;

    std::vector<std::uint8_t> out = prior;
    AddGroupRemoval(f.groups, removeGroup, out);
    bool inGroup = true;
    bool others = true;
    for (std::size_t t = 0; t < n; ++t) {
        if (f.groups.groupOf[t] == target) {
            inGroup = inGroup && out[t] == 1;
        } else {
            others = others && out[t] == prior[t];
        }
    }
    chk.Expect(inGroup, "add group removal: every triangle of the removed group is set");
    chk.Expect(others, "add group removal: triangles of other groups keep their previous value");
}

/// ComputeLabels on the closed icosphere with a small budget: for every entry, the removed groups' shareMax sum is within
/// the budget, and every removed group has a finite share.
void CheckLabelBudget(Check& chk, const Fixture& f) {
    const std::size_t entries = f.bucket.entries.size();
    const std::size_t groups = f.groups.desc.size();
    LabelParams params;
    params.rigTarget = Vector3{ 0.0f, 0.0f, 0.0f };
    params.fovy = kFullFovy;
    params.meshRadius = f.meshRadius;
    params.posesPerEntry = 4;
    params.rays = 16;
    params.seed = kSeed;
    params.budget = 0.02f;
    const LabelResult r = ComputeLabels(f.full, f.tris, f.groups, f.bucket, params);
    chk.Expect(r.entryCount == entries && r.groupCount == groups && r.measuredRemove.size() == entries * groups &&
                   r.shareMax.size() == entries * groups,
               "labels: sizes match the entries and the groups");

    bool within = true;
    for (std::size_t e = 0; e < entries; ++e) {
        double sum = 0.0;
        for (std::size_t g = 0; g < groups; ++g) {
            const std::size_t i = e * groups + g;
            if (r.measuredRemove[i] == 0) continue;
            if (!std::isfinite(r.shareMax[i])) within = false;
            sum += static_cast<double>(r.shareMax[i]);
        }
        if (sum > static_cast<double>(params.budget) + 1e-6) within = false;
    }
    chk.Expect(within, "labels: the removed groups' shareMax sums stay within the budget for every entry");
}

/// MeshRadiusAround covers every vertex, TightFovy is below fullFovy for a far eye, equals fullFovy when the eye is inside
/// the radius or the field is capped, and a far hole grid holds more full-mesh hits than the full-frame grid.
void CheckFieldOfView(Check& chk, const Fixture& f) {
    const Vector3 origin{ 0.0f, 0.0f, 0.0f };
    const Vector3 offset{ 0.3f, -0.2f, 0.1f };
    const float radius = MeshRadiusAround(f.tris, origin);
    const float offsetRadius = MeshRadiusAround(f.tris, offset);
    bool covers = true;
    for (const Triangle& t : f.tris) {
        for (const Vector3 v : { t.v0, t.v1, t.v2 }) {
            covers = covers && DistD(v, origin) <= static_cast<double>(radius) &&
                     DistD(v, offset) <= static_cast<double>(offsetRadius);
        }
    }
    chk.Expect(covers, "MeshRadiusAround: at least every vertex distance from the target");

    const Vector3 farEye{ 0.0f, 0.0f, 20.0f };
    const Vector3 innerEye{ 0.0f, 0.0f, 0.5f };
    const Vector3 nearEye{ 0.0f, 0.0f, 1.5f };
    const float farFovy = TightFovy(farEye, origin, radius, kFullFovy);
    chk.Expect(farFovy > 0.0f && farFovy < kFullFovy, "TightFovy: a far eye gives a field of view below fullFovy");
    chk.Expect(TightFovy(innerEye, origin, radius, kFullFovy) == kFullFovy,
               "TightFovy: an eye inside the mesh radius gives fullFovy");
    chk.Expect(TightFovy(nearEye, origin, 1.0f, kFullFovy) == kFullFovy, "TightFovy: a capped field of view gives fullFovy");

    const std::vector<Ray> fullFrame = GridRays(MakeCamera(farEye, origin, kFullFovy));
    const std::vector<Ray> holeGrid = GridRays(MakeCamera(farEye, origin, farFovy));
    const std::vector<std::int32_t> fullHits = ClosestPrims(f.full, f.tris, fullFrame);
    const std::vector<std::int32_t> holeHits = ClosestPrims(f.full, f.tris, holeGrid);
    chk.Expect(HitCount(holeHits) > HitCount(fullHits),
               "TightFovy: a far hole grid holds more full-mesh hits than the full-frame grid from the same eye");
}

/// [GFX-04] Every direction of a second lattice, 199999 points not nested in the 32-point one, lies within the covering
/// radius of its nearest bucket direction.
void CheckCoveringProbe(Check& chk, const Fixture& f) {
    std::vector<D3> dirs;
    for (std::uint32_t j = 0; j < f.bucket.directions; ++j) {
        dirs.push_back(ToD(FibonacciDirection(j, f.bucket.directions)));
    }
    const std::uint32_t probes = 199999;
    const double limit = f.bucket.coveringRadius + 1e-6;
    std::size_t outside = 0;
    for (std::uint32_t k = 0; k < probes; ++k) {
        const D3 d = ToD(FibonacciDirection(k, probes));
        double best = -1.0;
        for (const D3& u : dirs) best = std::max(best, Dot3(d, u));
        if (std::acos(std::clamp(best, -1.0, 1.0)) > limit) ++outside;
    }
    chk.Expect(outside == 0,
               "covering: every direction of FibonacciDirection(k, 199999) lies within coveringRadius of a bucket direction");
}

} // namespace

int RunSelfCheck() {
    Check chk;
    try {
        CheckTopology(chk);
        CheckGroups(chk);
        CheckFibonacci(chk);
        CheckBucket(chk);
        CheckBallRemoval(chk);
        CheckVeto(chk);
        CheckKeptTreeParity(chk);
        CheckNoHoles(chk);
        const Fixture fixture = MakeFixture();
        chk.Expect(fixture.treeOk, "fixture: full tree failed: " + fixture.why);
        CheckCoveringProbe(chk, fixture);
        CheckAddGroupRemoval(chk, fixture);
        if (fixture.treeOk) {
            CheckGroupMaskHoles(chk, fixture);
            CheckBackfaceArms(chk, fixture);
            CheckLabelBudget(chk, fixture);
            CheckFieldOfView(chk, fixture);
        }
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[x79_buckets] self-check FAILED: exception: %s\n", e.what());
        return 2;
    }
    std::fprintf(stderr, "[x79_buckets] self-check: %d checks, %d failure(s)\n", chk.total, chk.failures);
    return chk.failures == 0 ? 0 : 2;
}

} // namespace nosp::x79
