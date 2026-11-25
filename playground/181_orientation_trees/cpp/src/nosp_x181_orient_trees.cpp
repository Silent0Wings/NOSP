// nosp_x181_orient_trees - idea 181 (n orientation trees), step 1: the CPU count-only ceiling check.
// Plan: .ignore/implementation/plan_181_orientation_trees.md. No GPU, no timing of rays: box tests and triangle tests
// are COUNTED. The GPU part of the idea (tracing through idea 182's tracer) is not in this tool yet.
//
//   --self-check                 regions, builder, cutting, walk, B1 conversion, seen set, on a made-up mesh (seconds)
//   --dump-regions N             the N region directions, the spacing and the build margin, as CSV on stdout
//   --step1 --mesh P --name S --out DIR [options]
//                                seen set per region, region trees, baselines B1 and B2, both ablations, counted
//                                walks on held-out views; writes S_summary.json, S_views.csv, S_regions.csv and
//                                pictures (S_shot_*.ppm) into DIR
// Options of --step1 (defaults in brackets): --n-list 6,14,26,62  --k 32  --dists 1.5,2.5,4  --seen-res 768
//   --held 256  --held-res 384  --fov 50  --band-deg 3  --threads 6  --bins 32  --ref-slack 0.5
//   --seed-held 9181  --shots-n 26  --shot-res 512  --candidates 20000  --limit 1  --limit-views 0
// Exit 0 ok, 1 error or failed self-check, 2 bad arguments.

#include "x181_builder.hpp"
#include "x181_regions.hpp"
#include "x181_tinybvh.hpp"
#include "x181_trace.hpp"

#include <atomic>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <map>
#include <mutex>
#include <thread>

using namespace nosp::x181;

namespace {

double NowMs() {
    using clock = std::chrono::steady_clock;
    return std::chrono::duration<double, std::milli>(clock::now().time_since_epoch()).count();
}

template <class F>
void ParallelFor(std::size_t count, int threads, F fn) {
    std::atomic<std::size_t> next{0};
    std::mutex errorMutex;
    std::string error;
    auto work = [&]() {
        for (;;) {
            const std::size_t i = next.fetch_add(1);
            if (i >= count) return;
            try {
                fn(i);
            } catch (const std::exception& e) {
                std::lock_guard<std::mutex> lock(errorMutex);
                if (error.empty()) error = e.what();
                next.store(count);
                return;
            }
        }
    };
    const int t = std::max(1, std::min<int>(threads, static_cast<int>(count)));
    std::vector<std::thread> pool;
    for (int i = 1; i < t; ++i) pool.emplace_back(work);
    work();
    for (std::thread& th : pool) th.join();
    if (!error.empty()) throw std::runtime_error(error);
}

struct Scene {
    Mesh mesh;
    V3 centre;
    float radius = 1.0f;
    std::vector<std::uint32_t> all;                       ///< every triangle id
    std::vector<std::vector<std::uint32_t>> vertexTris;   ///< triangles around each vertex
    float orient = 1.0f;                                  ///< -1 when the mesh's normals point inwards (negative volume)
    explicit Scene(Mesh m) : mesh(std::move(m)) {
        const Box b = mesh.Bounds();
        centre = b.Center();
        radius = 0.5f * Length(b.Extent());
        all.resize(mesh.TriCount());
        for (std::size_t t = 0; t < all.size(); ++t) all[t] = static_cast<std::uint32_t>(t);
        vertexTris.resize(mesh.verts.size());
        double volume = 0.0;
        for (std::size_t t = 0; t < mesh.TriCount(); ++t) {
            const V3 p = mesh.Vert(t, 0) - centre, q = mesh.Vert(t, 1) - centre, r = mesh.Vert(t, 2) - centre;
            volume += static_cast<double>(Dot(p, Cross(q, r)));
        }
        orient = volume < 0.0 ? -1.0f : 1.0f;
        for (std::size_t t = 0; t < mesh.TriCount(); ++t)
            for (int k = 0; k < 3; ++k) vertexTris[mesh.tri[t * 3 + static_cast<std::size_t>(k)]].push_back(static_cast<std::uint32_t>(t));
    }
    V3 Eye(V3 dir, float dist) const noexcept { return centre + dir * (dist * radius); }
};

/// The field of view that frames the mesh's bounding sphere from `eye` (a little wider, at most 120 degrees).
float FramedFov(const Scene& sc, V3 eye) {
    const float half = std::asin(std::min(0.999f, sc.radius / Length(eye - sc.centre)));
    return std::min(120.0f, Degrees(2.0f * half) * 1.04f);
}

/// Marks every triangle a ray of one framed build view hits (the picture frames the mesh's bounding sphere).
void TraceSeenView(const Scene& sc, const Tree& full, const TriBuffer& tb, V3 eye, int res, std::vector<std::uint8_t>& flags) {
    const Camera cam(eye, sc.centre, FramedFov(sc, eye));
    for (int y = 0; y < res; ++y)
        for (int x = 0; x < res; ++x) {
            const Hit h = Trace(full, tb, cam.Pixel(x, y, res), Order::kNearestFirst, nullptr);
            if (h.tri != kNoTri) flags[h.tri] = 1;
        }
}

struct RegionSet {
    std::vector<V3> buildDirs;
    V3 weights{1.0f, 1.0f, 1.0f};
    std::vector<std::vector<std::uint8_t>> seenByDist;  ///< [distance][triangle]
    std::vector<std::uint32_t> kept;                    ///< the seen set plus the safety ring
    std::vector<std::uint8_t> keptFlag;                 ///< [triangle] 1 when kept
    std::uint32_t seen = 0, ringAdded = 0, seenNear = 0, seenFar = 0;
    double distDiffShare = 0.0;  ///< triangles seen from the nearest or the farthest distance but not both / seen
};

/// Direction-aware weights: the mean |d| over the rays from the given camera positions to a spread of mesh vertices,
/// scaled to sum to 3 (the plain rule is (1, 1, 1)).
V3 WeightsFromEyes(const Scene& sc, const std::vector<V3>& eyes) {
    double w[3] = {0.0, 0.0, 0.0};
    const std::size_t step = std::max<std::size_t>(1, sc.mesh.verts.size() / 256);
    for (const V3& eye : eyes)
        for (std::size_t v = 0; v < sc.mesh.verts.size(); v += step) {
            const V3 r = Normalize(sc.mesh.verts[v] - eye);
            w[0] += std::fabs(r.x); w[1] += std::fabs(r.y); w[2] += std::fabs(r.z);
        }
    const double sum = w[0] + w[1] + w[2];
    if (!(sum > 0.0)) return {1.0f, 1.0f, 1.0f};
    return {static_cast<float>(3.0 * w[0] / sum), static_cast<float>(3.0 * w[1] / sum), static_cast<float>(3.0 * w[2] / sum)};
}

/// The weights of a region: camera positions spread evenly over the region itself (not widened; up to about 200
/// directions, every distance).
V3 RegionWeights(const Scene& sc, const Regions& regions, int region, const std::vector<V3>& candidates,
                 const std::vector<float>& dists) {
    std::vector<V3> dirs{regions.dir[static_cast<std::size_t>(region)]};
    for (const V3& c : candidates)
        if (NearestRegion(regions, c) == region) dirs.push_back(c);
    if (dirs.size() > 200) {
        std::vector<V3> thin;
        for (std::size_t i = 0; i < 200; ++i) thin.push_back(dirs[i * dirs.size() / 200]);
        dirs.swap(thin);
    }
    std::vector<V3> eyes;
    for (const V3& d : dirs)
        for (float dist : dists) eyes.push_back(sc.Eye(d, dist));
    return WeightsFromEyes(sc, eyes);
}

/// From the per-distance hit flags: the seen set, the safety ring (front-facing neighbours of seen triangles) and the
/// distance statistics.
void FinishRegionSet(const Scene& sc, const std::vector<float>& dists, RegionSet& rs) {
    const std::size_t n = sc.mesh.TriCount();
    std::vector<std::uint8_t> seen(n, 0);
    for (const auto& flags : rs.seenByDist)
        for (std::size_t t = 0; t < n; ++t) seen[t] |= flags[t];
    std::vector<V3> eyes;
    for (const V3& d : rs.buildDirs)
        for (float dist : dists) eyes.push_back(sc.Eye(d, dist));
    std::vector<std::uint8_t> keep = seen;
    for (std::size_t t = 0; t < n; ++t) {
        if (!seen[t]) continue;
        for (int k = 0; k < 3; ++k)
            for (std::uint32_t nb : sc.vertexTris[sc.mesh.tri[t * 3 + static_cast<std::size_t>(k)]]) {
                if (keep[nb]) continue;
                const V3 nrm = sc.mesh.Normal(nb) * sc.orient, v0 = sc.mesh.Vert(nb, 0);
                for (const V3& eye : eyes)
                    if (Dot(nrm, eye - v0) > 0.0f) { keep[nb] = 1; break; }
            }
    }
    rs.kept.clear();
    rs.keptFlag = keep;
    rs.seen = rs.ringAdded = rs.seenNear = rs.seenFar = 0;
    std::uint32_t differ = 0;
    const auto& nearFlags = rs.seenByDist.front();
    const auto& farFlags = rs.seenByDist.back();
    for (std::size_t t = 0; t < n; ++t) {
        if (keep[t]) rs.kept.push_back(static_cast<std::uint32_t>(t));
        rs.seen += seen[t];
        rs.ringAdded += static_cast<std::uint32_t>(keep[t] && !seen[t]);
        rs.seenNear += nearFlags[t];
        rs.seenFar += farFlags[t];
        differ += static_cast<std::uint32_t>(nearFlags[t] != farFlags[t]);
    }
    rs.distDiffShare = rs.seen ? static_cast<double>(differ) / rs.seen : 0.0;
}

struct ArmCounts {
    Counts all, in;            ///< over every ray of the frame; over the rays that enter the whole mesh's box
    std::uint64_t wrong = 0;   ///< pixels that differ from the full tree's picture
};

ArmCounts TraceArm(const Tree& tree, const TriBuffer& tb, const std::vector<Ray>& rays, Order order,
                   const std::vector<Hit>& full, const std::vector<std::uint8_t>& inBox, V3 nearDir = V3{}) {
    ArmCounts out;
    for (std::size_t i = 0; i < rays.size(); ++i) {
        Counts c;
        const Hit h = Trace(tree, tb, rays[i], order, &c, nullptr, nearDir);
        out.all.box += c.box; out.all.tri += c.tri;
        if (inBox[i]) { out.in.box += c.box; out.in.tri += c.tri; }
        out.wrong += static_cast<std::uint64_t>(!SamePixel(h, full[i]));
    }
    return out;
}

std::vector<Ray> ViewRays(const Scene& sc, V3 dir, float dist, float fov, int res) {
    const Camera cam(sc.Eye(dir, dist), sc.centre, fov);
    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(res) * static_cast<std::size_t>(res));
    for (int y = 0; y < res; ++y)
        for (int x = 0; x < res; ++x) rays.push_back(cam.Pixel(x, y, res));
    return rays;
}

// ---------------------------------------------------------------------------------------------------------------
// Self-check
// ---------------------------------------------------------------------------------------------------------------

void AddSphere(Mesh& m, float radius, int stacks, int slices) {
    const std::uint32_t base = static_cast<std::uint32_t>(m.verts.size());
    for (int i = 0; i <= stacks; ++i) {
        const float theta = kPi * static_cast<float>(i) / static_cast<float>(stacks);
        for (int j = 0; j < slices; ++j) {
            const float phi = 2.0f * kPi * static_cast<float>(j) / static_cast<float>(slices);
            m.verts.push_back({radius * std::sin(theta) * std::cos(phi), radius * std::cos(theta), radius * std::sin(theta) * std::sin(phi)});
        }
    }
    for (int i = 0; i < stacks; ++i)
        for (int j = 0; j < slices; ++j) {
            const std::uint32_t a = base + static_cast<std::uint32_t>(i * slices + j);
            const std::uint32_t b = base + static_cast<std::uint32_t>(i * slices + (j + 1) % slices);
            const std::uint32_t c = a + static_cast<std::uint32_t>(slices), d = b + static_cast<std::uint32_t>(slices);
            // counter-clockwise seen from outside
            m.tri.insert(m.tri.end(), {a, b, c});
            m.tri.insert(m.tri.end(), {b, d, c});
        }
}

/// An outer sphere, an inner sphere nobody outside can see, and long thin slanted triangles that only cutting handles well.
Mesh SelfCheckMesh(std::uint32_t& outerTris, std::uint32_t& innerTris) {
    Mesh m;
    AddSphere(m, 1.0f, 20, 40);
    outerTris = static_cast<std::uint32_t>(m.TriCount());
    AddSphere(m, 0.5f, 12, 24);
    innerTris = static_cast<std::uint32_t>(m.TriCount()) - outerTris;
    Rng rng(4181);
    for (int i = 0; i < 24; ++i) {
        const V3 a = rng.UnitVector() * 1.6f, b = rng.UnitVector() * 1.6f;
        const V3 side = Normalize(Cross(a - b, rng.UnitVector())) * 0.02f;
        const std::uint32_t base = static_cast<std::uint32_t>(m.verts.size());
        m.verts.push_back(a);
        m.verts.push_back(b);
        m.verts.push_back(a + side);
        m.tri.insert(m.tri.end(), {base, base + 1, base + 2});
    }
    return m;
}

struct Fail : std::runtime_error {
    using std::runtime_error::runtime_error;
};
void Require(bool ok, const std::string& what) {
    if (!ok) throw Fail(what);
}

std::uint64_t WrongAgainstBrute(const Tree& tree, const TriBuffer& tb, const std::vector<std::uint32_t>& triangles,
                                const std::vector<Ray>& rays, Order order) {
    std::uint64_t wrong = 0;
    for (const Ray& r : rays) wrong += static_cast<std::uint64_t>(!SamePixel(Trace(tree, tb, r, order, nullptr), TraceBrute(tb, triangles, r)));
    return wrong;
}

int SelfCheck() {
    try {
        // Regions.
        const std::map<int, float> spacing{{6, 90.0f}, {14, 54.7356f}, {26, 35.2644f}, {62, 20.9052f}};
        Rng rng(181);
        const std::vector<V3> candidates = FibonacciDirections(20000);
        for (const auto& [n, wantSpacing] : spacing) {
            const Regions r = MakeRegions(n, 3.0f);
            Require(static_cast<int>(r.dir.size()) == n, "region count for n = " + std::to_string(n));
            for (int i = 0; i < n; ++i) {
                Require(std::fabs(Length(r.dir[static_cast<std::size_t>(i)]) - 1.0f) < 1e-5f, "region direction not unit");
                Require(NearestRegion(r, r.dir[static_cast<std::size_t>(i)]) == i, "a region direction is not its own nearest (duplicate direction)");
            }
            Require(std::fabs(r.spacingDeg - wantSpacing) < 0.05f, "region spacing for n = " + std::to_string(n));
            Require(std::fabs(r.marginDeg - (3.0f + 0.25f * wantSpacing)) < 0.05f, "build margin");
            for (int i = 0; i < 2000; ++i) {
                const V3 d = rng.UnitVector();
                const int own = NearestRegion(r, d);
                Require(InWidened(r, own, d, 0.0f), "a direction lies outside its own region");
                Require(InWidened(r, own, d, r.marginDeg), "a direction lies outside its own widened region");
            }
            const std::vector<V3> dirs = BuildDirections(r, 0, 32, candidates);
            Require(dirs.size() == 32, "32 build directions");
            int outside = 0;
            for (const V3& d : dirs) {
                Require(InWidened(r, 0, d, r.marginDeg + 0.01f), "a build direction outside the widened region");
                outside += static_cast<int>(NearestRegion(r, d) != 0);
            }
            Require(outside > 0, "no build direction in the margin (the border is not covered)");
        }
        Require(static_cast<int>(RegionDirections(40).size()) == 40, "spiral layout size");

        // Counting on trees small enough to count by hand.
        {
            Mesh m;
            m.verts = {{0, 0, 0}, {1, 0, 0}, {0, 1, 0}, {0, 0, 5}, {1, 0, 5}, {0, 1, 5}};
            m.tri = {0, 1, 2, 3, 4, 5};
            const TriBuffer tb(m);
            const Tree one = BuildTree(m, {0}, BuildOptions{});
            Counts c;
            Hit h = Trace(one, tb, {{0.2f, 0.2f, -1.0f}, {0, 0, 1}}, Order::kNearestFirst, &c);
            Require(h.tri == 0 && c.box == 1 && c.tri == 1, "one-leaf tree: 1 box test and 1 triangle test on a hit");
            c = {};
            h = Trace(one, tb, {{5.0f, 5.0f, -1.0f}, {0, 0, 1}}, Order::kNearestFirst, &c);
            Require(h.tri == kNoTri && c.box == 1 && c.tri == 0, "one-leaf tree: 1 box test on a miss");
            BuildOptions o;
            o.nearFirst = true;
            o.nearDir = {0, 0, -1};  // the camera sits at -z, so triangle 0 (z = 0) is the near one
            const Tree two = BuildTree(m, {0, 1}, o);
            Require(two.nodes.size() == 3, "two far-apart triangles make a root and two leaves");
            Require(two.ids[two.nodes[1].left] == 0, "the near child is stored first");
            c = {};
            h = Trace(two, tb, {{0.2f, 0.2f, -1.0f}, {0, 0, 1}}, Order::kStoredFirst, &c);
            Require(h.tri == 0 && c.box == 3 && c.tri == 1, "near first: 3 box tests, 1 triangle test (the far leaf is dropped)");
            const Tree flipped = ReorderNearFirst(two, {0, 0, 1});
            c = {};
            h = Trace(flipped, tb, {{0.2f, 0.2f, -1.0f}, {0, 0, 1}}, Order::kStoredFirst, &c);
            Require(h.tri == 0 && c.box == 3 && c.tri == 2, "far first: both leaves are tested");
            c = {};
            h = Trace(two, tb, {{0.2f, 0.2f, -1.0f}, {0, 0, 1}}, Order::kDirFirst, &c, nullptr, {0, 0, 1});
            Require(h.tri == 0 && c.box == 3 && c.tri == 2, "direction order walks as the reordered copy does");
            c = {};
            h = Trace(flipped, tb, {{0.2f, 0.2f, -1.0f}, {0, 0, 1}}, Order::kNearestFirst, &c);
            Require(h.tri == 0 && c.tri == 1, "nearest-first order ignores the stored order");
        }

        // Builder, cutting and the walk against brute force.
        std::uint32_t outerTris = 0, innerTris = 0;
        const Scene sc(SelfCheckMesh(outerTris, innerTris));
        const TriBuffer tb(sc.mesh);
        std::vector<Ray> rays;
        for (int i = 0; i < 6000; ++i) {
            const V3 o = rng.UnitVector() * 4.0f;
            rays.push_back({o, Normalize(rng.UnitVector() * 1.5f - o)});
        }
        const V3 skew{2.2f, 0.5f, 0.3f};
        std::uint32_t cutEntriesOn = 0;
        for (int dirAware = 0; dirAware < 2; ++dirAware)
            for (int cutting = 0; cutting < 2; ++cutting) {
                BuildOptions o;
                o.cutting = cutting != 0;
                if (dirAware) o.weights = skew;
                o.nearFirst = true;
                o.nearDir = {1, 0, 0};
                const Tree t = BuildTree(sc.mesh, sc.all, o);
                const std::string err = CheckTree(t, sc.all, sc.mesh.TriCount());
                Require(err.empty(), "tree check (" + std::to_string(dirAware) + "," + std::to_string(cutting) + "): " + err);
                Require(WrongAgainstBrute(t, tb, sc.all, rays, Order::kNearestFirst) == 0, "nearest-first walk differs from brute force");
                Require(WrongAgainstBrute(t, tb, sc.all, rays, Order::kStoredFirst) == 0, "stored-first walk differs from brute force");
                if (cutting) cutEntriesOn += t.cutEntries;
                else Require(t.cutEntries == 0 && t.ids.size() == sc.all.size(), "cutting off must list every triangle once");
                Require(t.cutEntries <= static_cast<std::uint32_t>(o.refSlack * static_cast<float>(sc.all.size())), "cut entries over the slack");
            }
        Require(cutEntriesOn > 0, "cutting never cut a triangle on the slanted-needle mesh (no teeth)");
        {
            // Cutting must pay on this mesh in the builder's own terms: fewer counted tests than without it.
            BuildOptions on, off;
            off.cutting = false;
            const Tree a = BuildTree(sc.mesh, sc.all, on), b = BuildTree(sc.mesh, sc.all, off);
            Counts ca, cb;
            for (const Ray& r : rays) { Trace(a, tb, r, Order::kNearestFirst, &ca); Trace(b, tb, r, Order::kNearestFirst, &cb); }
            Require(ca.box + ca.tri < cb.box + cb.tri, "cutting did not lower the counted tests on the slanted-needle mesh");
        }

        // B1 (tinybvh) in this layout.
        const Tree full = BuildTree(sc.mesh, sc.all, BuildOptions{});
        {
            // The direction order on a tree counts exactly what the stored order counts on its reordered copy.
            const V3 dir = Normalize({0.3f, -0.8f, 0.5f});
            const Tree copy = ReorderNearFirst(full, dir);
            Counts ca, cb;
            for (const Ray& r : rays) {
                const Hit ha = Trace(full, tb, r, Order::kDirFirst, &ca, nullptr, dir);
                const Hit hb = Trace(copy, tb, r, Order::kStoredFirst, &cb);
                Require(ha.tri == hb.tri && ha.t == hb.t, "direction order and the reordered copy disagree on a hit");
            }
            Require(ca.box == cb.box && ca.tri == cb.tri, "direction order and the reordered copy count differently");
        }
        for (int bins : {8, 32}) {
            const Tree b1 = BuildTinyBvhHQ(sc.mesh, bins);
            Require(!b1.nodes.empty() && b1.ids.size() >= sc.all.size(), "tinybvh tree is empty");
            Require(WrongAgainstBrute(b1, tb, sc.all, rays, Order::kNearestFirst) == 0, "tinybvh tree differs from brute force");
        }

        // Seen set: the hidden inner sphere is never kept; a build view's picture is the full tree's picture.
        const Regions regions = MakeRegions(6, 3.0f);
        const std::vector<float> dists{1.5f, 4.0f};
        RegionSet rs;
        rs.buildDirs = BuildDirections(regions, 0, 8, candidates);
        rs.seenByDist.assign(dists.size(), std::vector<std::uint8_t>(sc.mesh.TriCount(), 0));
        for (std::size_t d = 0; d < dists.size(); ++d)
            for (const V3& dir : rs.buildDirs) TraceSeenView(sc, full, tb, sc.Eye(dir, dists[d]), 256, rs.seenByDist[d]);
        FinishRegionSet(sc, dists, rs);
        Require(!rs.kept.empty() && rs.kept.size() < sc.all.size(), "the seen set is empty or the whole mesh");
        for (std::uint32_t t : rs.kept)
            Require(t < outerTris || t >= outerTris + innerTris, "a triangle of the hidden inner sphere was kept");
        Require(rs.ringAdded > 0, "the safety ring added nothing");
        rs.weights = RegionWeights(sc, regions, 0, candidates, dists);
        Require(rs.weights.x > rs.weights.y && rs.weights.x > rs.weights.z, "a region on the x axis must weight the x-facing area most");
        BuildOptions ro;
        ro.weights = rs.weights;
        ro.nearFirst = true;
        ro.nearDir = regions.dir[0];
        const Tree region = BuildTree(sc.mesh, rs.kept, ro);
        Require(CheckTree(region, rs.kept, sc.mesh.TriCount()).empty(), "region tree check: " + CheckTree(region, rs.kept, sc.mesh.TriCount()));
        Require(region.nodes.size() < full.nodes.size(), "the region tree is not smaller than the full tree");
        // The same rays as the region's first build view, so the picture must be exact.
        const std::vector<Ray> view = ViewRays(sc, regions.dir[0], 1.5f, FramedFov(sc, sc.Eye(regions.dir[0], 1.5f)), 256);
        std::vector<Hit> fullHits;
        std::vector<std::uint8_t> inBox(view.size(), 1);
        for (const Ray& r : view) fullHits.push_back(Trace(full, tb, r, Order::kNearestFirst, nullptr));
        const ArmCounts own = TraceArm(region, tb, view, Order::kStoredFirst, fullHits, inBox);
        const ArmCounts base = TraceArm(full, tb, view, Order::kNearestFirst, fullHits, inBox);
        Require(base.wrong == 0, "the full tree differs from itself");
        Require(own.wrong == 0, "the region tree's picture differs from the full tree's at its own centre view");
        // Teeth: a tree that lacks visible triangles must show wrong pixels.
        std::vector<std::uint32_t> holed;
        for (std::uint32_t t : rs.kept)
            if (t % 3 != 0) holed.push_back(t);
        const ArmCounts bad = TraceArm(BuildTree(sc.mesh, holed, ro), tb, view, Order::kStoredFirst, fullHits, inBox);
        Require(bad.wrong > 0, "the wrong-pixel count has no teeth");
        std::printf("x181 self-check ok: regions 6/14/26/62, builder (plain and direction-aware, cutting on and off, %u cut entries), "
                    "walk equals brute force on %zu rays, tinybvh layout, seen set %zu of %zu triangles (ring +%u)\n",
                    cutEntriesOn, rays.size(), rs.kept.size(), sc.all.size(), rs.ringAdded);
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "x181 self-check FAILED: %s\n", e.what());
        return 1;
    }
}

// ---------------------------------------------------------------------------------------------------------------
// Step 1
// ---------------------------------------------------------------------------------------------------------------

struct Args {
    std::string mesh, name, out;
    std::vector<int> nList{6, 14, 26, 62};
    std::vector<float> dists{1.5f, 2.5f, 4.0f};
    int k = 32, seenRes = 768, held = 256, heldRes = 384, threads = 6, bins = 32, shotsN = 26, shotRes = 512, candidates = 20000;
    float fov = 50.0f, bandDeg = 3.0f, refSlack = 0.5f;
    std::uint64_t seedHeld = 9181;
    bool limit = true;  ///< also count the per-view limit trees (--limit 0 turns it off)
    int limitViews = 0; ///< the limit trees on about this many evenly spaced held-out views (0: every view)
};

struct TreeStat {
    std::size_t nodes = 0, ids = 0, cut = 0, spatial = 0, depth = 0;
    double buildMs = 0.0;
    void Set(const Tree& t, double ms) {
        nodes = t.nodes.size(); ids = t.ids.size(); cut = t.cutEntries; spatial = t.spatialSplits; depth = t.depth; buildMs = ms;
    }
};

const char* const kArmNames[4] = {"ot", "seen_plain", "whole_dir", "b2_reordered"};

struct RegionTrees {
    Tree arm[4];
    TreeStat stat[4];
};

struct Row {
    int view = 0, n = 0, region = -1;
    float dist = 0.0f, borderDeg = 0.0f;
    const char* arm = "";
    const char* order = "";
    ArmCounts c;
    std::uint64_t rays = 0, raysIn = 0, covered = 0;
    std::uint32_t visibleTris = 0;  ///< distinct triangles the view's rays hit in the full tree
    std::uint32_t missingTris = 0;  ///< of those, the ones the tree of this row does not hold
};

void WritePpm(const std::string& path, int w, int h, const std::vector<std::uint8_t>& rgb) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (!f) throw std::runtime_error("cannot write " + path);
    std::fprintf(f, "P6\n%d %d\n255\n", w, h);
    std::fwrite(rgb.data(), 1, rgb.size(), f);
    std::fclose(f);
}

/// Three panels side by side: the full tree, the region tree, and the difference (red: wrong pixel).
void WriteShot(const std::string& path, const Scene& sc, const TriBuffer& tb, const Tree& full, const Tree& region,
               V3 dir, float dist, float fov, int res) {
    const std::vector<Ray> rays = ViewRays(sc, dir, dist, fov, res);
    std::vector<std::uint8_t> rgb(static_cast<std::size_t>(res) * 3u * static_cast<std::size_t>(res) * 3u, 0);
    auto put = [&](int panel, int x, int y, std::uint8_t r, std::uint8_t g, std::uint8_t b) {
        const std::size_t o = (static_cast<std::size_t>(y) * static_cast<std::size_t>(res) * 3u + static_cast<std::size_t>(panel * res + x)) * 3u;
        rgb[o] = r; rgb[o + 1] = g; rgb[o + 2] = b;
    };
    auto shade = [&](const Hit& h, const Ray& r, std::uint8_t out[3]) {
        if (h.tri == kNoTri) { out[0] = 18; out[1] = 22; out[2] = 40; return; }
        const float facing = std::fabs(Dot(Normalize(sc.mesh.Normal(h.tri)), r.d));
        const std::uint8_t v = static_cast<std::uint8_t>(40.0f + 200.0f * facing);
        out[0] = out[1] = out[2] = v;
    };
    for (int y = 0; y < res; ++y)
        for (int x = 0; x < res; ++x) {
            const Ray& r = rays[static_cast<std::size_t>(y) * static_cast<std::size_t>(res) + static_cast<std::size_t>(x)];
            const Hit a = Trace(full, tb, r, Order::kNearestFirst, nullptr);
            const Hit b = Trace(region, tb, r, Order::kStoredFirst, nullptr);
            std::uint8_t ca[3], cb[3];
            shade(a, r, ca);
            shade(b, r, cb);
            put(0, x, y, ca[0], ca[1], ca[2]);
            put(1, x, y, cb[0], cb[1], cb[2]);
            if (SamePixel(a, b)) put(2, x, y, static_cast<std::uint8_t>(ca[0] / 3), static_cast<std::uint8_t>(ca[1] / 3), static_cast<std::uint8_t>(ca[2] / 3));
            else put(2, x, y, 255, 30, 30);
        }
    WritePpm(path, res * 3, res, rgb);
}

int Step1(const Args& a) {
    const double t0 = NowMs();
    const Scene sc(LoadObj(a.mesh));
    const TriBuffer tb(sc.mesh);
    const std::size_t triCount = sc.mesh.TriCount();
    std::printf("[x181] mesh %s: %zu triangles, %zu vertices, radius %.5f, threads %d\n", a.name.c_str(), triCount,
                sc.mesh.verts.size(), static_cast<double>(sc.radius), a.threads);
    std::fflush(stdout);

    // Baselines.
    BuildOptions plain;
    plain.bins = a.bins;
    plain.refSlack = a.refSlack;
    Tree b1_8, b1_32, b2;
    TreeStat sB1_8, sB1_32, sB2;
    double t = NowMs();
    b1_8 = BuildTinyBvhHQ(sc.mesh, 8);
    sB1_8.Set(b1_8, NowMs() - t);
    t = NowMs();
    b1_32 = BuildTinyBvhHQ(sc.mesh, 32);
    sB1_32.Set(b1_32, NowMs() - t);
    t = NowMs();
    b2 = BuildTree(sc.mesh, sc.all, plain);
    sB2.Set(b2, NowMs() - t);
    {
        const std::string err = CheckTree(b2, sc.all, triCount);
        if (!err.empty()) throw std::runtime_error("B2 tree check: " + err);
    }
    std::printf("[x181] baselines built: B1(8 bins) %zu nodes, B1(32 bins) %zu nodes, B2 %zu nodes (%zu cut entries)\n",
                sB1_8.nodes, sB1_32.nodes, sB2.nodes, sB2.cut);
    std::fflush(stdout);

    // Held-out views, part 1: the full tree's picture, the baselines and the per-view limit. What a view needs later
    // (its hits in the full tree, the triangles it shows) is kept; the rays are made again when needed.
    struct ViewState {
        float dist = 0.0f;
        std::vector<Hit> full;
        std::vector<std::uint8_t> inBox;
        std::vector<std::uint32_t> own;  ///< the triangles this view's rays hit
        std::uint64_t raysIn = 0, covered = 0;
    };
    std::mutex printMutex;
    Rng rng(a.seedHeld);
    std::vector<V3> heldDir;
    for (int v = 0; v < a.held; ++v) heldDir.push_back(rng.UnitVector());
    std::vector<ViewState> viewState(static_cast<std::size_t>(a.held));
    std::vector<std::vector<Row>> rowsPerView(static_cast<std::size_t>(a.held));
    const std::size_t limitStride = a.limitViews > 0 ? std::max<std::size_t>(1, static_cast<std::size_t>(a.held / a.limitViews)) : 1;
    std::size_t limitViewCount = 0;
    for (int v = 0; v < a.held; ++v) limitViewCount += static_cast<std::size_t>(a.limit && static_cast<std::size_t>(v) % limitStride == 0);
    auto addRow = [&](std::size_t v, std::size_t rayCount, int n, int region, float border, const char* arm, const char* order,
                      const ArmCounts& c, std::uint32_t missing) {
        const ViewState& vs = viewState[v];
        Row r;
        r.visibleTris = static_cast<std::uint32_t>(vs.own.size());
        r.missingTris = missing;
        r.view = static_cast<int>(v); r.n = n; r.region = region; r.dist = vs.dist; r.borderDeg = border;
        r.arm = arm; r.order = order; r.c = c; r.rays = rayCount; r.raysIn = vs.raysIn; r.covered = vs.covered;
        rowsPerView[v].push_back(r);
    };
    std::atomic<std::size_t> viewsDone{0};
    const double theld = NowMs();
    ParallelFor(static_cast<std::size_t>(a.held), a.threads, [&](std::size_t v) {
        ViewState& vs = viewState[v];
        vs.dist = a.dists[v % a.dists.size()];
        const std::vector<Ray> rays = ViewRays(sc, heldDir[v], vs.dist, a.fov, a.heldRes);
        vs.full.resize(rays.size());
        vs.inBox.assign(rays.size(), 0);
        for (std::size_t i = 0; i < rays.size(); ++i) {
            bool entered = false;
            vs.full[i] = Trace(b2, tb, rays[i], Order::kNearestFirst, nullptr, &entered);
            vs.inBox[i] = entered ? 1 : 0;
            vs.raysIn += vs.inBox[i];
            vs.covered += static_cast<std::uint64_t>(vs.full[i].tri != kNoTri);
        }
        {
            std::vector<std::uint8_t> flag(triCount, 0);
            for (const Hit& h : vs.full)
                if (h.tri != kNoTri) flag[h.tri] = 1;
            for (std::size_t k = 0; k < triCount; ++k)
                if (flag[k]) vs.own.push_back(static_cast<std::uint32_t>(k));
        }
        auto add = [&](int n, const char* arm, const char* order, const ArmCounts& c) { addRow(v, rays.size(), n, -1, 0.0f, arm, order, c, 0); };
        add(0, "b1_bins8", "nearest", TraceArm(b1_8, tb, rays, Order::kNearestFirst, vs.full, vs.inBox));
        add(0, "b1_bins32", "nearest", TraceArm(b1_32, tb, rays, Order::kNearestFirst, vs.full, vs.inBox));
        add(0, "b2", "nearest", TraceArm(b2, tb, rays, Order::kNearestFirst, vs.full, vs.inBox));
        if (a.limit && v % limitStride == 0) {
            // The limit of the idea (n without end, no margin): a tree over exactly the triangles THIS view's rays hit,
            // with the plain rule and with this camera's own weights. No stored tree can drop more than this.
            BuildOptions o = plain;
            o.nearFirst = true;
            o.nearDir = heldDir[v];
            {
                const Tree limitPlain = BuildTree(sc.mesh, vs.own, o);
                add(-1, "limit_seen_plain", "nearest", TraceArm(limitPlain, tb, rays, Order::kNearestFirst, vs.full, vs.inBox));
            }
            o.weights = WeightsFromEyes(sc, {sc.Eye(heldDir[v], vs.dist)});
            {
                const Tree wholeDir = BuildTree(sc.mesh, sc.all, o);
                add(-1, "limit_whole_dir", "nearest", TraceArm(wholeDir, tb, rays, Order::kNearestFirst, vs.full, vs.inBox));
            }
            const Tree limitDir = BuildTree(sc.mesh, vs.own, o);
            add(-1, "limit_ot", "nearest", TraceArm(limitDir, tb, rays, Order::kNearestFirst, vs.full, vs.inBox));
            add(-1, "limit_ot", "stored", TraceArm(limitDir, tb, rays, Order::kStoredFirst, vs.full, vs.inBox));
        }
        const std::size_t d = viewsDone.fetch_add(1) + 1;
        if (d % std::max<std::size_t>(1, static_cast<std::size_t>(a.held) / 16) == 0) {
            std::lock_guard<std::mutex> lock(printMutex);
            std::printf("[x181] %s held-out views, baselines and limit: %zu / %d\n", a.name.c_str(), d, a.held);
            std::fflush(stdout);
        }
    });
    double heldSeconds = (NowMs() - theld) / 1000.0;
    const std::string base = a.out + "/" + a.name;
    std::string regionCsv;
    std::vector<std::string> shots;

    // Regions, seen sets, trees and the held-out walks, one n at a time; an n's trees are freed before the next n.
    const std::vector<V3> candidates = FibonacciDirections(a.candidates);
    std::vector<Regions> regions;
    std::vector<double> seenSeconds, buildSeconds;
    std::vector<std::uint64_t> seenRays;
    for (int n : a.nList) {
        Regions r = MakeRegions(n, a.bandDeg);
        std::vector<RegionSet> rs(r.dir.size());
        for (std::size_t i = 0; i < rs.size(); ++i) {
            rs[i].buildDirs = BuildDirections(r, static_cast<int>(i), a.k, candidates);
            rs[i].weights = RegionWeights(sc, r, static_cast<int>(i), candidates, a.dists);
            rs[i].seenByDist.assign(a.dists.size(), std::vector<std::uint8_t>(triCount, 0));
        }
        struct Task { std::size_t region, dir, dist; };
        std::vector<Task> tasks;
        for (std::size_t i = 0; i < rs.size(); ++i)
            for (std::size_t d = 0; d < rs[i].buildDirs.size(); ++d)
                for (std::size_t s = 0; s < a.dists.size(); ++s) tasks.push_back({i, d, s});
        std::atomic<std::size_t> done{0};
        std::mutex mergeMutex;
        const double ts = NowMs();
        ParallelFor(tasks.size(), a.threads, [&](std::size_t ti) {
            const Task& task = tasks[ti];
            std::vector<std::uint8_t> flags(triCount, 0);
            TraceSeenView(sc, b2, tb, sc.Eye(rs[task.region].buildDirs[task.dir], a.dists[task.dist]), a.seenRes, flags);
            {
                std::lock_guard<std::mutex> lock(mergeMutex);
                auto& into = rs[task.region].seenByDist[task.dist];
                for (std::size_t k = 0; k < triCount; ++k) into[k] |= flags[k];
            }
            const std::size_t d = done.fetch_add(1) + 1;
            if (d % std::max<std::size_t>(1, tasks.size() / 10) == 0) {
                std::lock_guard<std::mutex> lock(printMutex);
                std::printf("[x181] %s n=%d seen set: %zu / %zu build views\n", a.name.c_str(), n, d, tasks.size());
                std::fflush(stdout);
            }
        });
        seenSeconds.push_back((NowMs() - ts) / 1000.0);
        seenRays.push_back(static_cast<std::uint64_t>(tasks.size()) * static_cast<std::uint64_t>(a.seenRes) * static_cast<std::uint64_t>(a.seenRes));

        std::vector<RegionTrees> rt(rs.size());
        const double tbuild = NowMs();
        ParallelFor(rs.size(), a.threads, [&](std::size_t i) {
            FinishRegionSet(sc, a.dists, rs[i]);
            BuildOptions o = plain;
            o.nearFirst = true;
            o.nearDir = r.dir[i];
            const std::vector<std::uint32_t>* setOf[3] = {&rs[i].kept, &rs[i].kept, &sc.all};
            for (int arm = 0; arm < 3; ++arm) {
                const double tb0 = NowMs();
                BuildOptions oa = o;
                oa.weights = arm == 1 ? V3{1.0f, 1.0f, 1.0f} : rs[i].weights;
                rt[i].arm[arm] = BuildTree(sc.mesh, *setOf[arm], oa);
                rt[i].stat[arm].Set(rt[i].arm[arm], NowMs() - tb0);
                const std::string err = CheckTree(rt[i].arm[arm], *setOf[arm], triCount);
                if (!err.empty()) throw std::runtime_error(std::string("tree check, arm ") + kArmNames[arm] + ": " + err);
            }
            rt[i].stat[3].Set(b2, 0.0);  // arm 3 is B2's own tree walked nearer-child-first for this region: no copy is built
            for (auto& flags : rs[i].seenByDist) std::vector<std::uint8_t>().swap(flags);
            {
                std::lock_guard<std::mutex> lock(printMutex);
                std::printf("[x181] %s n=%d trees of region %zu built (%zu kept of %zu triangles)\n", a.name.c_str(), n, i, rs[i].kept.size(), triCount);
                std::fflush(stdout);
            }
        });
        buildSeconds.push_back((NowMs() - tbuild) / 1000.0);
        std::printf("[x181] %s n=%d: spacing %.2f deg, margin %.2f deg, seen sets %.1f s, trees %.1f s\n", a.name.c_str(), n,
                    static_cast<double>(r.spacingDeg), static_cast<double>(r.marginDeg), seenSeconds.back(), buildSeconds.back());
        std::fflush(stdout);

        // Held-out views, part 2: this n's trees.
        const double twalk = NowMs();
        viewsDone.store(0);
        ParallelFor(static_cast<std::size_t>(a.held), a.threads, [&](std::size_t v) {
            const ViewState& vs = viewState[v];
            const std::vector<Ray> rays = ViewRays(sc, heldDir[v], vs.dist, a.fov, a.heldRes);
            const int region = NearestRegion(r, heldDir[v]);
            float best = -2.0f, second = -2.0f;
            for (const V3& d : r.dir) {
                const float dot = Dot(d, heldDir[v]);
                if (dot > best) { second = best; best = dot; }
                else if (dot > second) second = dot;
            }
            const float border = 0.5f * (Degrees(std::acos(std::clamp(second, -1.0f, 1.0f))) - Degrees(std::acos(std::clamp(best, -1.0f, 1.0f))));
            const RegionTrees& tr = rt[static_cast<std::size_t>(region)];
            std::uint32_t missing = 0;
            for (std::uint32_t tri : vs.own) missing += static_cast<std::uint32_t>(!rs[static_cast<std::size_t>(region)].keptFlag[tri]);
            for (int arm = 0; arm < 3; ++arm) {
                const std::uint32_t miss = arm < 2 ? missing : 0;  // arms 0 and 1 hold the seen set; 2 and 3 the whole mesh
                addRow(v, rays.size(), n, region, border, kArmNames[arm], "stored",
                       TraceArm(tr.arm[arm], tb, rays, Order::kStoredFirst, vs.full, vs.inBox), miss);
                addRow(v, rays.size(), n, region, border, kArmNames[arm], "nearest",
                       TraceArm(tr.arm[arm], tb, rays, Order::kNearestFirst, vs.full, vs.inBox), miss);
            }
            addRow(v, rays.size(), n, region, border, kArmNames[3], "stored",
                   TraceArm(b2, tb, rays, Order::kDirFirst, vs.full, vs.inBox, r.dir[static_cast<std::size_t>(region)]), 0);
            const std::size_t d = viewsDone.fetch_add(1) + 1;
            if (d % std::max<std::size_t>(1, static_cast<std::size_t>(a.held) / 8) == 0) {
                std::lock_guard<std::mutex> lock(printMutex);
                std::printf("[x181] %s n=%d held-out views: %zu / %d\n", a.name.c_str(), n, d, a.held);
                std::fflush(stdout);
            }
        });
        heldSeconds += (NowMs() - twalk) / 1000.0;

        // This n's rows of the regions file.
        for (std::size_t i = 0; i < rs.size(); ++i)
            for (int arm = 0; arm < 4; ++arm) {
                const RegionSet& s0 = rs[i];
                const TreeStat& s = rt[i].stat[arm];
                const V3 d = r.dir[i];
                char line[512];
                std::snprintf(line, sizeof(line), "%d,%zu,%.6f,%.6f,%.6f,%.4f,%.4f,%.4f,%zu,%u,%u,%zu,%u,%u,%.5f,%s,%zu,%zu,%zu,%zu,%zu,%.3f\n", n, i,
                              static_cast<double>(d.x), static_cast<double>(d.y), static_cast<double>(d.z), static_cast<double>(s0.weights.x),
                              static_cast<double>(s0.weights.y), static_cast<double>(s0.weights.z), s0.buildDirs.size() * a.dists.size(), s0.seen,
                              s0.ringAdded, s0.kept.size(), s0.seenNear, s0.seenFar, s0.distDiffShare, kArmNames[arm], s.nodes, s.ids, s.cut,
                              s.spatial, s.depth, s.buildMs);
                regionCsv += line;
            }

        // Pictures at shotsN: the view with the most wrong pixels, the view nearest a region border, and view 0.
        if (n == a.shotsN) {
            int worst = 0, border = 0;
            std::uint64_t worstWrong = 0;
            float minBorder = 1.0e9f;
            for (const auto& rows : rowsPerView)
                for (const Row& row : rows) {
                    if (row.n != a.shotsN || std::strcmp(row.arm, "ot") != 0 || std::strcmp(row.order, "stored") != 0) continue;
                    if (row.c.wrong > worstWrong) { worstWrong = row.c.wrong; worst = row.view; }
                    if (row.borderDeg < minBorder) { minBorder = row.borderDeg; border = row.view; }
                }
            const std::pair<const char*, int> picks[3] = {{"worst", worst}, {"border", border}, {"first", 0}};
            for (const auto& [label, v] : picks) {
                const V3 dir = heldDir[static_cast<std::size_t>(v)];
                const float dist = a.dists[static_cast<std::size_t>(v) % a.dists.size()];
                const int region = NearestRegion(r, dir);
                const std::string path = base + "_shot_" + label + "_view" + std::to_string(v) + ".ppm";
                WriteShot(path, sc, tb, b2, rt[static_cast<std::size_t>(region)].arm[0], dir, dist, a.fov, a.shotRes);
                shots.push_back(path);
            }
        }
        regions.push_back(std::move(r));
    }

    // Files.
    {
        std::FILE* f = std::fopen((base + "_views.csv").c_str(), "wb");
        if (!f) throw std::runtime_error("cannot write " + base + "_views.csv");
        std::fprintf(f, "view,dist,n,region,border_deg,arm,order,box,tri,box_in,tri_in,rays,rays_in,covered,wrong,visible_tris,missing_tris\n");
        for (const auto& rows : rowsPerView)
            for (const Row& r : rows)
                std::fprintf(f, "%d,%.3f,%d,%d,%.4f,%s,%s,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%u,%u\n", r.view, static_cast<double>(r.dist), r.n,
                             r.region, static_cast<double>(r.borderDeg), r.arm, r.order, static_cast<unsigned long long>(r.c.all.box),
                             static_cast<unsigned long long>(r.c.all.tri), static_cast<unsigned long long>(r.c.in.box),
                             static_cast<unsigned long long>(r.c.in.tri), static_cast<unsigned long long>(r.rays),
                             static_cast<unsigned long long>(r.raysIn), static_cast<unsigned long long>(r.covered),
                             static_cast<unsigned long long>(r.c.wrong), r.visibleTris, r.missingTris);
        std::fclose(f);
    }
    {
        std::FILE* f = std::fopen((base + "_regions.csv").c_str(), "wb");
        if (!f) throw std::runtime_error("cannot write " + base + "_regions.csv");
        std::fprintf(f, "n,region,dx,dy,dz,wx,wy,wz,build_views,seen,ring_added,kept,seen_near,seen_far,dist_diff_share,arm,nodes,ids,cut_entries,spatial_splits,depth,build_ms\n");
        std::fwrite(regionCsv.data(), 1, regionCsv.size(), f);
        std::fclose(f);
    }

    {
        std::FILE* f = std::fopen((base + "_summary.json").c_str(), "wb");
        if (!f) throw std::runtime_error("cannot write " + base + "_summary.json");
        auto stat = [&](const char* name, const TreeStat& s, const char* tail) {
            std::fprintf(f, "    \"%s\": {\"nodes\": %zu, \"ids\": %zu, \"cut_entries\": %zu, \"spatial_splits\": %zu, \"depth\": %zu, \"build_ms\": %.3f}%s\n",
                         name, s.nodes, s.ids, s.cut, s.spatial, s.depth, s.buildMs, tail);
        };
        std::fprintf(f, "{\n  \"tool\": \"nosp_x181_orient_trees\",\n  \"step\": 1,\n  \"what\": \"counted box and triangle tests on the CPU; nothing is timed on a GPU\",\n");
        std::fprintf(f, "  \"mesh\": \"%s\",\n  \"triangles\": %zu,\n  \"vertices\": %zu,\n  \"radius\": %.6f,\n", a.name.c_str(), triCount, sc.mesh.verts.size(),
                     static_cast<double>(sc.radius));
        std::fprintf(f, "  \"settings\": {\"k\": %d, \"seen_res\": %d, \"held\": %d, \"held_res\": %d, \"fov\": %.2f, \"band_deg\": %.2f, \"threads\": %d, \"bins\": %d, \"ref_slack\": %.3f, \"seed_held\": %llu, \"dists\": [",
                     a.k, a.seenRes, a.held, a.heldRes, static_cast<double>(a.fov), static_cast<double>(a.bandDeg), a.threads, a.bins,
                     static_cast<double>(a.refSlack), static_cast<unsigned long long>(a.seedHeld));
        for (std::size_t i = 0; i < a.dists.size(); ++i) std::fprintf(f, "%s%.3f", i ? ", " : "", static_cast<double>(a.dists[i]));
        std::fprintf(f, "]},\n  \"node_bytes\": 32,\n  \"id_bytes\": 4,\n  \"triangle_bytes_shared\": %zu,\n  \"baselines\": {\n", triCount * 36);
        stat("b1_bins8", sB1_8, ",");
        stat("b1_bins32", sB1_32, ",");
        stat("b2", sB2, "");
        std::fprintf(f, "  },\n  \"per_n\": [\n");
        for (std::size_t ni = 0; ni < a.nList.size(); ++ni) {
            std::fprintf(f, "    {\"n\": %d, \"regions\": %zu, \"spacing_deg\": %.4f, \"margin_deg\": %.4f, \"seen_set_seconds\": %.3f, \"seen_set_rays\": %llu, \"tree_build_seconds_wall\": %.3f}%s\n",
                         a.nList[ni], regions[ni].dir.size(), static_cast<double>(regions[ni].spacingDeg), static_cast<double>(regions[ni].marginDeg),
                         seenSeconds[ni], static_cast<unsigned long long>(seenRays[ni]), buildSeconds[ni], ni + 1 < a.nList.size() ? "," : "");
        }
        std::fprintf(f, "  ],\n  \"limit_views\": %zu,\n  \"held_out_seconds\": %.3f,\n  \"total_seconds\": %.3f,\n  \"shots\": [", limitViewCount, heldSeconds, (NowMs() - t0) / 1000.0);
        for (std::size_t i = 0; i < shots.size(); ++i) {
            std::string p = shots[i];
            std::replace(p.begin(), p.end(), '\\', '/');
            std::fprintf(f, "%s\"%s\"", i ? ", " : "", p.c_str());
        }
        std::fprintf(f, "]\n}\n");
        std::fclose(f);
    }
    std::printf("[x181] %s done in %.1f s (held-out views %.1f s)\n", a.name.c_str(), (NowMs() - t0) / 1000.0, heldSeconds);
    std::fflush(stdout);
    return 0;
}

template <class T>
std::vector<T> ParseList(const std::string& s) {
    std::vector<T> out;
    std::stringstream ss(s);
    std::string item;
    while (std::getline(ss, item, ','))
        if (!item.empty()) out.push_back(static_cast<T>(std::stod(item)));
    return out;
}

} // namespace

int main(int argc, char** argv) {
    try {
        if (argc >= 2 && std::strcmp(argv[1], "--self-check") == 0) return SelfCheck();
        if (argc >= 3 && std::strcmp(argv[1], "--dump-regions") == 0) {
            float band = 3.0f;
            for (int i = 3; i + 1 < argc; ++i)
                if (std::strcmp(argv[i], "--band-deg") == 0) band = static_cast<float>(std::atof(argv[i + 1]));
            const Regions r = MakeRegions(std::atoi(argv[2]), band);
            std::printf("n,spacing_deg,margin_deg\n%zu,%.6f,%.6f\nindex,x,y,z\n", r.dir.size(), static_cast<double>(r.spacingDeg),
                        static_cast<double>(r.marginDeg));
            for (std::size_t i = 0; i < r.dir.size(); ++i)
                std::printf("%zu,%.9g,%.9g,%.9g\n", i, static_cast<double>(r.dir[i].x), static_cast<double>(r.dir[i].y), static_cast<double>(r.dir[i].z));
            return 0;
        }
        if (argc >= 2 && std::strcmp(argv[1], "--step1") == 0) {
            Args a;
            for (int i = 2; i < argc; ++i) {
                const std::string key = argv[i];
                if (i + 1 >= argc) { std::fprintf(stderr, "missing value for %s\n", key.c_str()); return 2; }
                const std::string val = argv[++i];
                if (key == "--mesh") a.mesh = val;
                else if (key == "--name") a.name = val;
                else if (key == "--out") a.out = val;
                else if (key == "--n-list") a.nList = ParseList<int>(val);
                else if (key == "--dists") a.dists = ParseList<float>(val);
                else if (key == "--k") a.k = std::stoi(val);
                else if (key == "--seen-res") a.seenRes = std::stoi(val);
                else if (key == "--held") a.held = std::stoi(val);
                else if (key == "--held-res") a.heldRes = std::stoi(val);
                else if (key == "--fov") a.fov = std::stof(val);
                else if (key == "--band-deg") a.bandDeg = std::stof(val);
                else if (key == "--threads") a.threads = std::stoi(val);
                else if (key == "--bins") a.bins = std::stoi(val);
                else if (key == "--ref-slack") a.refSlack = std::stof(val);
                else if (key == "--seed-held") a.seedHeld = std::stoull(val);
                else if (key == "--shots-n") a.shotsN = std::stoi(val);
                else if (key == "--shot-res") a.shotRes = std::stoi(val);
                else if (key == "--candidates") a.candidates = std::stoi(val);
                else if (key == "--limit") a.limit = std::stoi(val) != 0;
                else if (key == "--limit-views") a.limitViews = std::stoi(val);
                else { std::fprintf(stderr, "unknown option %s\n", key.c_str()); return 2; }
            }
            if (a.mesh.empty() || a.name.empty() || a.out.empty() || a.nList.empty() || a.dists.empty() || a.k < 1 || a.held < 1 ||
                a.threads < 1 || a.bins < 2) {
                std::fprintf(stderr, "--step1 needs --mesh, --name and --out, and sane numbers\n");
                return 2;
            }
            return Step1(a);
        }
        std::fprintf(stderr, "usage: nosp_x181_orient_trees --self-check | --dump-regions N | --step1 --mesh P --name S --out DIR [options]\n");
        return 2;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "nosp_x181_orient_trees: error: %s\n", e.what());
        return 1;
    }
}
