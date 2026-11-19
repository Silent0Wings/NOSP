// Directional Scene Buckets (idea 34), Stage 2 Item 11: benchmark of the entrants on the P_E workloads.
//
//   dsb_bench --out DIR [--scenes S.json] [--ids S01,S02] [--dataset A.nospdsb[,B.nospdsb]]
//             [--model m0.onnx[,m1.onnx,...]] [--entrants E0,E1,E2,E3] [--threads T]
//             [--directions N] [--gridM M] [--eval-directions N] [--eval-gridM M]
//             [--path-frames N] [--path-gridM M] [--parity-rays N] [--parity-frusta N]
//             [--smoke] [--repo-root DIR]
//
// Entrants (all scored on the SAME P_E rays / frusta through ScoreFace; the served tree of a pose is T_{F(p)}):
//   E0  static SAH           BuildDefaultSAH, one tree for every face (the normal render)
//   E1  direct-optimized     per (scene, face) P_L winner of dsb_collect (--dataset), rebuilt on the P_L face rays
//   E2  model-built          RunSceneStart with each --model ONNX (one id per model: E2_s0, E2_s1, ...)
//   E3  fixed heuristic      every face {Sah, alpha 0.75, leaf 4} on its P_L face rays, no model
//   E4  per-frame NOSP       NOT RUN here, never estimated (the report says so)
// Every tree of every entrant is checked against the oracles on sampled data: closest hit per ray vs brute force
// over all triangles, culled set per frustum vs BruteForceIndex. Scripted camera paths (slow orbit, fast orbit,
// pole crossing, teleport) run through DsbBucketRuntime (hysteresis K = 3, margin flip 1/32); the cost of every frame
// is the ScoreFace cost of the tree the runtime served.
//
// Outputs in --out: bench.csv, bench.md, bench.json, bench_paths.csv (all deterministic) and bench_timing.json
// (wall-clock milliseconds, NOT deterministic).
// Exit codes: 0 ok, 1 error / usage, 2 ONNX model (or ONNX support) missing, 5 oracle parity below 100 %.
#include "nosp/dsb/DsbCollect.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/dsb/DsbBucketRuntime.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#ifdef DSB_HAVE_ONNX
#include "nosp/dsb/DsbSceneStart.hpp"
#endif

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <filesystem>
#include <iomanip>
#include <map>
#include <memory>
#include <optional>
#include <set>

namespace fs = std::filesystem;
using namespace nosp;
using namespace nosp::dsb;

namespace {

using Clock = std::chrono::steady_clock;
double MsSince(Clock::time_point t0) { return std::chrono::duration<double, std::milli>(Clock::now() - t0).count(); }

constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();

// ---------------------------------------------------------------------------------------------
// Arguments
// ---------------------------------------------------------------------------------------------
struct Args {
    std::map<std::string, std::string> kv;
    bool smoke = false;
    bool Has(const std::string& k) const { return kv.count(k) != 0; }
    std::string Get(const std::string& k, const std::string& d = "") const {
        const auto it = kv.find(k);
        return it == kv.end() ? d : it->second;
    }
};

bool Parse(int argc, char** argv, Args& a, std::string& err) {
    for (int i = 1; i < argc; ++i) {
        const std::string k = argv[i];
        if (k == "--smoke") { a.smoke = true; continue; }
        if (k.rfind("--", 0) != 0 || i + 1 >= argc) { err = "bad argument: " + k; return false; }
        // Unknown flags are refused: a mistyped one (e.g. --out-dir for --out)
        // would otherwise send the outputs somewhere else silently.
        static const char* const kKnown[] = { "dataset", "directions", "entrants", "eval-directions", "eval-gridM",
                                              "gridM", "ids", "model", "out", "parity-frusta", "parity-rays",
                                              "path-frames", "path-gridM", "repo-root", "scenes", "threads" };
        const std::string key = k.substr(2);
        if (std::find(std::begin(kKnown), std::end(kKnown), key) == std::end(kKnown)) { err = "unknown flag: " + k; return false; }
        a.kv[k.substr(2)] = argv[++i];
    }
    return true;
}

std::vector<std::string> Split(const std::string& s) {
    std::vector<std::string> out;
    std::stringstream ss(s);
    std::string t;
    while (std::getline(ss, t, ',')) if (!t.empty()) out.push_back(t);
    return out;
}

int Fail(const std::string& m, int code = 1) {
    std::fprintf(stderr, "dsb_bench: %s\n", m.c_str());
    return code;
}

// ---------------------------------------------------------------------------------------------
// Results
// ---------------------------------------------------------------------------------------------
struct FaceCost {
    double ray = kNaN, cull = kNaN;
    std::uint32_t poses = 0;
    std::uint64_t boxTests = 0, triTests = 0, nodeTests = 0, objectTests = 0;
};

struct Parity {
    std::uint64_t rayOk = 0, rayN = 0, cullOk = 0, cullN = 0;
    void Add(const Parity& o) { rayOk += o.rayOk; rayN += o.rayN; cullOk += o.cullOk; cullN += o.cullN; }
    bool Full() const { return rayOk == rayN && cullOk == cullN; }
};

struct PathRes {
    std::string name;
    std::uint32_t frames = 0, mismatchFrames = 0;
    std::uint64_t flips = 0, heldFrames = 0, marginFlips = 0;
    double meanRay = 0, meanCull = 0;           // cost of the tree served
    double meanRayIdeal = 0, meanCullIdeal = 0; // cost of T_{F(camera)} every frame (no hysteresis)
    double heldRayPenalty = 0;                  // sum over mismatch frames of (served - ideal) ray cost
    double heldRayMean = 0;                     // mean served ray cost over mismatch frames (0 when none)
};

struct EntrantRes {
    std::string id, label;
    std::array<FaceCost, kFaceCount> face{};
    FaceCost all;
    std::size_t memoryBytes = 0;
    std::uint32_t fallbacks = 0;
    std::array<DirectionalBuildParams, kFaceCount> params{};
    bool hasParams = false;
    Parity parity;
    std::vector<PathRes> paths;
    double buildMs = 0, descriptorMs = 0, inferenceMs = 0;
    std::uint64_t onnxCallsAtStart = 0, onnxCallsAfterPaths = 0;
    bool hasOnnx = false;
    double xcheckMaxRel = kNaN;   // E1 only: bench vs dsb_collect "<id>@E" row (kNaN = no row)
};

struct SceneRes {
    std::string id, split;
    std::size_t triangles = 0;
    std::vector<EntrantRes> ents;
    double wallMs = 0;
    std::string err;
};

// ---------------------------------------------------------------------------------------------
// Context shared by the workers
// ---------------------------------------------------------------------------------------------
struct EvalRow {
    double staticRay = kNaN, directRay = kNaN;
};

struct Ctx {
    fs::path repo;
    CollectOptions opt;                       // labelPose = P_L, evalPose = P_E (same defaults as dsb_collect)
    std::set<std::string> entrants;           // subset of E0..E3
    std::vector<std::string> models;
    std::map<std::pair<std::string, int>, std::uint32_t> winners;      // (scene, face) -> candidate id
    std::map<std::pair<std::string, int>, EvalRow> evalRows;           // (scene, face) -> "<id>@E" row
    std::uint32_t pathFrames = 120, pathGridM = 32, parityRays = 64, parityFrusta = 16;
    std::map<std::string, std::string> splitOf;
    bool want(const char* e) const { return entrants.count(e) != 0; }
};

// ---------------------------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------------------------
FaceCost ToCost(const FaceScore& s) {
    FaceCost c;
    c.ray = s.rayComposite;
    c.cull = s.cullTests;
    c.poses = s.poses;
    c.boxTests = s.boxTests;
    c.triTests = s.triTests;
    c.nodeTests = s.nodeTests;
    c.objectTests = s.objectTests;
    return c;
}

std::size_t TreeBytes(const spatial::FlatBVH& t) noexcept {
    return t.nodes.size() * sizeof(spatial::BvhNode) + t.primIndices.size() * sizeof(std::uint32_t);
}

Vector3 SceneCentre(const BoundingBox& b) {
    return {0.5f * (b.min.x + b.max.x), 0.5f * (b.min.y + b.max.y), 0.5f * (b.min.z + b.max.z)};
}

// ---- oracle parity -------------------------------------------------------------------------
struct ParityRef {
    std::array<std::vector<std::size_t>, kFaceCount> rayIdx;
    std::array<std::vector<float>, kFaceCount> best;                       // brute-force closest hit (-1 = miss)
    std::array<std::vector<std::size_t>, kFaceCount> frIdx;
    std::array<std::vector<std::vector<std::uint32_t>>, kFaceCount> culled; // BruteForceIndex, sorted
};

void BuildParityRef(const DsbScene& scene, const std::array<FaceWorkload, kFaceCount>& ev,
                    const std::vector<BoundingBox>& boxes, std::uint32_t nRays, std::uint32_t nFrusta, ParityRef& ref) {
    spatial::BruteForceIndex bf;
    bf.Build(boxes);
    for (std::uint32_t f = 0; f < kFaceCount; ++f) {
        const FaceWorkload& w = ev[f];
        const std::size_t nr = w.rays.size();
        const std::size_t stride = std::max<std::size_t>(1, nr / std::max<std::uint32_t>(1, nRays));
        for (std::size_t i = f % stride; i < nr && ref.rayIdx[f].size() < nRays; i += stride) {
            ref.rayIdx[f].push_back(i);
            float best = -1.f;
            for (const spatial::Triangle& tr : scene.tris) {
                const float v = spatial::detail::TriIntersect(tr, w.rays[i]);
                if (v >= 0.f && (best < 0.f || v < best)) best = v;
            }
            ref.best[f].push_back(best);
        }
        const std::size_t nf = w.frusta.size();
        const std::size_t fs2 = std::max<std::size_t>(1, nf / std::max<std::uint32_t>(1, nFrusta));
        for (std::size_t i = f % fs2; i < nf && ref.frIdx[f].size() < nFrusta; i += fs2) {
            ref.frIdx[f].push_back(i);
            std::vector<std::size_t> want;
            bf.Query(w.frusta[i], want);
            std::vector<std::uint32_t> v;
            v.reserve(want.size());
            for (const std::size_t id : want) v.push_back(static_cast<std::uint32_t>(id));
            std::sort(v.begin(), v.end());
            ref.culled[f].push_back(std::move(v));
        }
    }
}

struct ParityScratch {
    spatial::CountedTree counted;
    spatial::CullScratch cull;
    std::vector<std::uint32_t> visible;
};

void CheckTreeParity(const spatial::FlatBVH& tree, std::uint32_t face, const DsbScene& scene,
                     const std::array<FaceWorkload, kFaceCount>& ev, const std::vector<BoundingBox>& boxes,
                     const ParityRef& ref, ParityScratch& ps, Parity& out) {
    const FaceWorkload& w = ev[face];
    for (std::size_t k = 0; k < ref.rayIdx[face].size(); ++k) {
        const spatial::RayHit h = spatial::TraverseRay<false>(tree, scene.tris, w.rays[ref.rayIdx[face][k]], nullptr);
        ++out.rayN;
        if (h.t == ref.best[face][k]) ++out.rayOk;
    }
    if (ref.frIdx[face].empty()) return;
    if (!spatial::ExportFlatBvh(tree, ps.counted).ok()) {
        out.cullN += ref.frIdx[face].size();   // an unexportable tree fails every culling check
        return;
    }
    ps.cull.Reserve(ps.counted, boxes.size());
    ps.visible.resize(boxes.size());
    for (std::size_t k = 0; k < ref.frIdx[face].size(); ++k) {
        std::uint32_t n = 0;
        spatial::QueryCountedTree<true>(ps.counted, boxes, w.frusta[ref.frIdx[face][k]], ps.cull, ps.visible, n);
        std::vector<std::uint32_t> got(ps.visible.begin(), ps.visible.begin() + std::min<std::size_t>(n, ps.visible.size()));
        std::sort(got.begin(), got.end());
        ++out.cullN;
        if (got == ref.culled[face][k]) ++out.cullOk;
    }
}

// ---- scripted camera paths -----------------------------------------------------------------
// Pure math, deterministic (no RNG). Radius r0 = OrbitRig auto-fit radius (R1 rule), look-at = scene centre.
constexpr double kPi = 3.14159265358979323846;

Camera3D MakeCam(Vector3 centre, double dx, double dy, double dz, float r) {
    const double l = std::sqrt(dx * dx + dy * dy + dz * dz);
    const Vector3 dir{float(dx / l), float(dy / l), float(dz / l)};
    Camera3D cam{};
    cam.position = {centre.x + dir.x * r, centre.y + dir.y * r, centre.z + dir.z * r};
    cam.target = centre;
    cam.up = std::fabs(dir.y) > 0.98f ? Vector3{0, 0, 1} : Vector3{0, 1, 0};
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

const char* const kPathNames[4] = {"slow_orbit", "fast_orbit", "pole_crossing", "teleport"};

Camera3D PathCamera(int path, std::uint32_t i, std::uint32_t n, Vector3 centre, float r) {
    const double u = n > 1 ? double(i) / double(n) : 0.0;
    switch (path) {
        case 0: {   // one revolution at 25 degrees elevation
            const double az = 2 * kPi * u, e = 25.0 * kPi / 180.0;
            return MakeCam(centre, std::cos(e) * std::cos(az), std::sin(e), std::cos(e) * std::sin(az), r);
        }
        case 1: {   // four revolutions over the same frame count
            const double az = 2 * kPi * 4.0 * u, e = 25.0 * kPi / 180.0;
            return MakeCam(centre, std::cos(e) * std::cos(az), std::sin(e), std::cos(e) * std::sin(az), r);
        }
        case 2: {   // great circle through the +Y pole, from -150 to +150 degrees, tilted 20 degrees off the XY plane
            const double t = n > 1 ? double(i) / double(n - 1) : 0.0;
            const double psi = (-150.0 + 300.0 * t) * kPi / 180.0, tilt = 20.0 * kPi / 180.0;
            return MakeCam(centre, std::sin(psi) * std::cos(tilt), std::cos(psi), std::sin(psi) * std::sin(tilt), r);
        }
        default: {  // teleport: every 12 frames jump to a near-tie direction (runner-up 0.985 of the dominant, inside the 1/32 margin) of the next face, so the K = 3 hold is exercised
            static const int order[6] = {0, 3, 4, 1, 2, 5};
            const std::uint32_t seg = i / 12;
            const int face = order[seg % 6];
            const int a = face >> 1;
            double d[3] = {0, 0, 0};
            d[a] = (face & 1) ? -1.0 : 1.0;
            d[(a + 1) % 3] = 0.985 * ((seg % 2) ? -1.0 : 1.0);
            d[(a + 2) % 3] = 0.5 * ((seg % 3 == 0) ? -1.0 : 1.0);
            return MakeCam(centre, d[0], d[1], d[2], r);
        }
    }
}

// ---------------------------------------------------------------------------------------------
// One scene
// ---------------------------------------------------------------------------------------------
bool BenchScene(const DsbSceneSpec& spec, const Ctx& c, SceneRes& res, std::string& err) {
    const auto tScene = Clock::now();
    res.id = spec.id;
    const auto sp = c.splitOf.find(spec.id);
    res.split = sp == c.splitOf.end() ? "" : sp->second;
    DsbScene scene;
    if (!AssembleScene(spec, c.repo, scene, err)) { err = spec.id + ": " + err; return false; }
    res.triangles = scene.tris.size();
    const Vector3 centre = SceneCentre(scene.bounds);
    const spatial::BuildConfig base{};
    spatial::BuildArena arena;
    spatial::FlatBVH staticTree = spatial::SplitConstrainedBuilder::BuildDefaultSAH(scene.tris, base, arena);

    std::array<FaceWorkload, kFaceCount> evalWl, labelWl;
    if (!BuildFaceWorkloads(scene, c.opt.evalPose, evalWl, err)) { err = spec.id + " (P_E): " + err; return false; }
    if (c.want("E1") || c.want("E3")) {
        if (!BuildFaceWorkloads(scene, c.opt.labelPose, labelWl, err)) { err = spec.id + " (P_L): " + err; return false; }
    }
    std::vector<BoundingBox> boxes;
    spatial::ComputeTriangleBounds(scene.tris, boxes);
    ParityRef pref;
    BuildParityRef(scene, evalWl, boxes, c.parityRays, c.parityFrusta, pref);

    DsbScratch scratch;
    ParityScratch pscratch;

    // Entrant containers: id, label, optional runtime. The runtime owns its 6 trees plus a static copy.
    struct Slot {
        EntrantRes r;
        std::optional<DsbBucketRuntime> rt;   // none for E0
#ifdef DSB_HAVE_ONNX
        std::unique_ptr<neural::OnnxRuntimeBridge> bridge;
#endif
    };
    std::vector<std::unique_ptr<Slot>> slots;
    const auto treeOf = [&](const Slot& s, std::uint32_t f) -> const spatial::FlatBVH& {
        return s.rt ? s.rt->Tree(std::uint8_t(f)) : staticTree;
    };
    const auto centreRuntime = [&](std::array<spatial::FlatBVH, kFaceCount>&& trees) {
        return DsbBucketRuntime(std::move(trees), spatial::FlatBVH(staticTree), centre);
    };

    if (c.want("E0")) {
        auto s = std::make_unique<Slot>();
        s->r.id = "E0";
        s->r.label = "static SAH";
        s->r.memoryBytes = TreeBytes(staticTree);
        slots.push_back(std::move(s));
    }

    // Builds the 6 trees of a fixed per-face parameter set on the P_L face rays.
    const auto buildSix = [&](const std::array<DirectionalBuildParams, kFaceCount>& params,
                              std::array<spatial::FlatBVH, kFaceCount>& trees, const char* who) {
        for (std::uint32_t f = 0; f < kFaceCount; ++f) {
            DirectionalBuildStats st;
            std::string berr;
            if (!DirectionalTreeBuilder::Build(scene.tris, labelWl[f].rays, params[f], base, arena, trees[f], berr, &st) ||
                st.forcedRootRefused) {
                err = spec.id + " " + who + " face " + std::to_string(f) + ": build refused (" + berr + ")";
                return false;
            }
        }
        return true;
    };

    if (c.want("E1")) {
        auto s = std::make_unique<Slot>();
        s->r.id = "E1";
        s->r.label = "direct-optimized buckets";
        std::array<DirectionalBuildParams, kFaceCount> params{};
        for (std::uint32_t f = 0; f < kFaceCount; ++f) {
            const auto it = c.winners.find({spec.id, int(f)});
            if (it == c.winners.end()) {
                err = spec.id + ": no dsb_collect winner for face " + std::to_string(f) + " in --dataset";
                return false;
            }
            params[f] = FromCandidateIndex(it->second);
        }
        std::array<spatial::FlatBVH, kFaceCount> trees;
        const auto t0 = Clock::now();
        if (!buildSix(params, trees, "E1")) return false;
        s->r.buildMs = MsSince(t0);
        s->r.params = params;
        s->r.hasParams = true;
        s->rt.emplace(centreRuntime(std::move(trees)));
        slots.push_back(std::move(s));
    }

    if (c.want("E2")) {
#ifdef DSB_HAVE_ONNX
        for (std::size_t mi = 0; mi < c.models.size(); ++mi) {
            auto s = std::make_unique<Slot>();
            s->r.id = "E2_s" + std::to_string(mi);
            s->r.label = "model-built buckets (" + fs::path(c.models[mi]).filename().string() + ")";
            try {
                s->bridge = std::make_unique<neural::OnnxRuntimeBridge>(c.models[mi]);
            } catch (const std::exception& e) {
                err = "cannot load ONNX model " + c.models[mi] + ": " + e.what();
                return false;
            }
            SceneStartReport rep;
            if (!RunSceneStart(scene, *s->bridge, c.opt.labelPose, s->rt, rep, err)) {
                err = spec.id + " E2: " + err;
                return false;
            }
            s->r.params = rep.params;
            s->r.hasParams = true;
            s->r.fallbacks = rep.fallbacks;
            s->r.descriptorMs = rep.descriptorMs;
            s->r.inferenceMs = rep.inferenceMs;
            s->r.buildMs = rep.buildMs;
            s->r.hasOnnx = true;
            s->r.onnxCallsAtStart = s->bridge->GetInferenceCount();
            slots.push_back(std::move(s));
        }
#else
        err = "dsb_bench was built without ONNX Runtime support (DSB_HAVE_ONNX): E2 unavailable";
        return false;
#endif
    }

    if (c.want("E3")) {
        auto s = std::make_unique<Slot>();
        s->r.id = "E3";
        s->r.label = "fixed heuristic {Sah, alpha 0.75, leaf 4}";
        DirectionalBuildParams h;
        h.rootMode = RootMode::Sah;
        h.alphaIdx = 3;   // kAlphaSteps[3] = 0.75
        h.leafIdx = 1;    // kLeafSteps[1] = 4
        std::array<DirectionalBuildParams, kFaceCount> params;
        params.fill(h);
        std::array<spatial::FlatBVH, kFaceCount> trees;
        const auto t0 = Clock::now();
        if (!buildSix(params, trees, "E3")) return false;
        s->r.buildMs = MsSince(t0);
        s->r.params = params;
        s->r.hasParams = true;
        s->rt.emplace(centreRuntime(std::move(trees)));
        slots.push_back(std::move(s));
    }

    // ---- P_E scoring (ScoreFace) + oracle parity ----
    for (auto& sp2 : slots) {
        EntrantRes& r = sp2->r;
        if (sp2->rt) r.memoryBytes = sp2->rt->MemoryBytes();
        double sumRay = 0, sumCull = 0;
        std::uint32_t poses = 0;
        for (std::uint32_t f = 0; f < kFaceCount; ++f) {
            const spatial::FlatBVH& tree = treeOf(*sp2, f);
            const FaceScore s = ScoreFace(tree, scene.tris, evalWl[f], scratch);
            if (!s.ok) { err = spec.id + " " + r.id + " face " + std::to_string(f) + ": ScoreFace refused"; return false; }
            r.face[f] = ToCost(s);
            sumRay += s.rayComposite * s.poses;
            sumCull += s.cullTests * s.poses;
            poses += s.poses;
            r.all.boxTests += s.boxTests;
            r.all.triTests += s.triTests;
            r.all.nodeTests += s.nodeTests;
            r.all.objectTests += s.objectTests;
            CheckTreeParity(tree, f, scene, evalWl, boxes, pref, pscratch, r.parity);
        }
        r.all.poses = poses;
        r.all.ray = sumRay / double(poses);
        r.all.cull = sumCull / double(poses);
    }

    // E1 consistency with the dsb_collect "<id>@E" rows (same pose configs -> identical numbers).
    {
        const EntrantRes* e0 = nullptr;
        for (auto& s : slots) if (s->r.id == "E0") e0 = &s->r;
        for (auto& s : slots) {
            if (s->r.id != "E1") continue;
            double worst = kNaN;
            for (std::uint32_t f = 0; f < kFaceCount; ++f) {
                const auto it = c.evalRows.find({spec.id, int(f)});
                if (it == c.evalRows.end()) continue;
                const auto rel = [](double a, double b) { return std::fabs(a - b) / std::max(std::fabs(b), 1e-30); };
                double d = rel(s->r.face[f].ray, it->second.directRay);
                if (e0) d = std::max(d, rel(e0->face[f].ray, it->second.staticRay));
                worst = std::isnan(worst) ? d : std::max(worst, d);
            }
            s->r.xcheckMaxRel = worst;
        }
    }

    // ---- scripted paths through the runtime ----
    const float r0 = camera::OrbitRig::AutoRadius(scene.bounds, 45.0f, 1.15f);
    const float diag = Vector3Length(Vector3Subtract(scene.bounds.max, scene.bounds.min));
    std::vector<Ray> grid;
    for (int p = 0; p < 4; ++p) {
        // Frames are generated once per path and shared by every entrant.
        std::vector<Camera3D> cams;
        std::vector<FaceWorkload> frameWl;
        cams.reserve(c.pathFrames);
        frameWl.reserve(c.pathFrames);
        for (std::uint32_t i = 0; i < c.pathFrames; ++i) {
            cams.push_back(PathCamera(p, i, c.pathFrames, centre, r0));
            FaceWorkload w;
            w.poses.resize(1);
            grid.clear();
            camera::ViewpointMetricProfiler::GenerateRayGrid(cams.back(), c.pathGridM, 1.0f, grid, 0);
            w.rays = grid;
            w.raysPerPose = c.pathGridM * c.pathGridM;
            w.frusta.push_back(MakeCullFrustum(cams.back(), i, 0.5f * diag, r0 + diag, c.opt.evalPose));
            frameWl.push_back(std::move(w));
        }
        for (auto& sp2 : slots) {
            EntrantRes& r = sp2->r;
            PathRes pr;
            pr.name = kPathNames[p];
            pr.frames = c.pathFrames;
            if (sp2->rt) sp2->rt->ResetRuntimeState();
            double sumRay = 0, sumCull = 0, sumRayI = 0, sumCullI = 0, heldRay = 0;
            for (std::uint32_t i = 0; i < c.pathFrames; ++i) {
                const std::uint8_t ideal = FaceOf(cams[i].position, centre);
                const spatial::FlatBVH* served = &staticTree;
                std::uint8_t active = ideal;
                if (sp2->rt) {
                    served = &sp2->rt->Update(cams[i]);
                    active = sp2->rt->ActiveFace();
                }
                const FaceScore sv = ScoreFace(*served, scene.tris, frameWl[i], scratch);
                if (!sv.ok) { err = spec.id + " " + r.id + " path " + pr.name + ": ScoreFace refused"; return false; }
                FaceScore id = sv;
                if (active != ideal) {
                    id = ScoreFace(treeOf(*sp2, ideal), scene.tris, frameWl[i], scratch);
                    if (!id.ok) { err = spec.id + " " + r.id + " path " + pr.name + ": ScoreFace(ideal) refused"; return false; }
                    ++pr.mismatchFrames;
                    pr.heldRayPenalty += sv.rayComposite - id.rayComposite;
                    heldRay += sv.rayComposite;
                }
                sumRay += sv.rayComposite;
                sumCull += sv.cullTests;
                sumRayI += id.rayComposite;
                sumCullI += id.cullTests;
            }
            pr.meanRay = sumRay / c.pathFrames;
            pr.meanCull = sumCull / c.pathFrames;
            pr.meanRayIdeal = sumRayI / c.pathFrames;
            pr.meanCullIdeal = sumCullI / c.pathFrames;
            pr.heldRayMean = pr.mismatchFrames ? heldRay / pr.mismatchFrames : 0.0;
            if (sp2->rt) {
                const DsbRuntimeTelemetry& t = sp2->rt->Telemetry();
                pr.flips = t.flips;
                pr.heldFrames = t.heldFrames;
                pr.marginFlips = t.marginFlips;
            }
            r.paths.push_back(pr);
        }
    }
#ifdef DSB_HAVE_ONNX
    for (auto& sp2 : slots)
        if (sp2->bridge) sp2->r.onnxCallsAfterPaths = sp2->bridge->GetInferenceCount();
#endif

    for (auto& sp2 : slots) res.ents.push_back(std::move(sp2->r));
    res.wallMs = MsSince(tScene);
    return true;
}

// ---------------------------------------------------------------------------------------------
// Output
// ---------------------------------------------------------------------------------------------
std::string Num(double v) {
    if (!std::isfinite(v)) return "nan";
    char b[48];
    std::snprintf(b, sizeof b, "%.12g", v);
    return b;
}

const EntrantRes* Find(const SceneRes& s, const std::string& id) {
    for (const EntrantRes& e : s.ents) if (e.id == id) return &e;
    return nullptr;
}

double Change(double v, double ref) { return ref > 0 && std::isfinite(v) ? v / ref - 1.0 : kNaN; }

void WriteCsv(const fs::path& dir, const std::vector<SceneRes>& scenes) {
    std::ofstream f(dir / "bench.csv", std::ios::trunc);
    f << "scene,split,entrant,face,poses,c_ray,c_cull,ray_vs_e0,cull_vs_e0,memory_bytes,fallbacks,"
         "parity_ray_ok,parity_ray_n,parity_cull_ok,parity_cull_n\n";
    for (const SceneRes& s : scenes) {
        const EntrantRes* e0 = Find(s, "E0");
        for (const EntrantRes& e : s.ents) {
            for (int fi = 0; fi <= int(kFaceCount); ++fi) {
                const FaceCost& c = fi < int(kFaceCount) ? e.face[fi] : e.all;
                const FaceCost* c0 = e0 ? (fi < int(kFaceCount) ? &e0->face[fi] : &e0->all) : nullptr;
                f << s.id << ',' << s.split << ',' << e.id << ',' << (fi < int(kFaceCount) ? std::to_string(fi) : "all")
                  << ',' << c.poses << ',' << Num(c.ray) << ',' << Num(c.cull) << ','
                  << Num(c0 ? Change(c.ray, c0->ray) : kNaN) << ',' << Num(c0 ? Change(c.cull, c0->cull) : kNaN) << ','
                  << e.memoryBytes << ',' << e.fallbacks << ',' << e.parity.rayOk << ',' << e.parity.rayN << ','
                  << e.parity.cullOk << ',' << e.parity.cullN << '\n';
            }
        }
    }
}

void WritePathsCsv(const fs::path& dir, const std::vector<SceneRes>& scenes) {
    std::ofstream f(dir / "bench_paths.csv", std::ios::trunc);
    f << "scene,entrant,path,frames,flips,held_frames,margin_flips,mismatch_frames,mean_ray,mean_cull,"
         "mean_ray_ideal,mean_cull_ideal,held_ray_penalty_sum,held_ray_mean\n";
    for (const SceneRes& s : scenes)
        for (const EntrantRes& e : s.ents)
            for (const PathRes& p : e.paths)
                f << s.id << ',' << e.id << ',' << p.name << ',' << p.frames << ',' << p.flips << ',' << p.heldFrames
                  << ',' << p.marginFlips << ',' << p.mismatchFrames << ',' << Num(p.meanRay) << ',' << Num(p.meanCull)
                  << ',' << Num(p.meanRayIdeal) << ',' << Num(p.meanCullIdeal) << ',' << Num(p.heldRayPenalty) << ','
                  << Num(p.heldRayMean) << '\n';
}

nlohmann::json ParamsJson(const EntrantRes& e) {
    nlohmann::json a = nlohmann::json::array();
    if (!e.hasParams) return a;
    for (std::uint32_t f = 0; f < kFaceCount; ++f) {
        const DirectionalBuildParams& p = e.params[f];
        nlohmann::json j;
        j["face"] = f;
        j["candidate"] = CandidateIndex(p);
        j["root_mode"] = int(p.rootMode);
        j["root_t"] = p.rootMode == RootMode::Sah ? 0.0 : double(p.rootT);
        j["alpha"] = double(kAlphaSteps[p.alphaIdx]);
        j["leaf"] = int(kLeafSteps[p.leafIdx]);
        a.push_back(j);
    }
    return a;
}

nlohmann::json CostJson(const FaceCost& c) {
    nlohmann::json j;
    j["poses"] = c.poses;
    j["c_ray"] = std::isfinite(c.ray) ? nlohmann::json(c.ray) : nlohmann::json(nullptr);
    j["c_cull"] = std::isfinite(c.cull) ? nlohmann::json(c.cull) : nlohmann::json(nullptr);
    j["box_tests"] = c.boxTests;
    j["tri_tests"] = c.triTests;
    j["node_tests"] = c.nodeTests;
    j["object_tests"] = c.objectTests;
    return j;
}

void WriteJson(const fs::path& dir, const std::vector<SceneRes>& scenes, const Ctx& c, bool smoke) {
    nlohmann::json j;
    j["schema"] = "dsb-bench-v1";
    j["smoke"] = smoke;
    nlohmann::json cfg;
    cfg["P_L"] = {{"directions", c.opt.labelPose.directions}, {"gridM", c.opt.labelPose.gridM},
                  {"seed", c.opt.labelPose.seed}, {"relaxSteps", c.opt.labelPose.relaxSteps}};
    cfg["P_E"] = {{"directions", c.opt.evalPose.directions}, {"gridM", c.opt.evalPose.gridM},
                  {"seed", c.opt.evalPose.seed}, {"relaxSteps", c.opt.evalPose.relaxSteps},
                  {"cullFovyScale", c.opt.evalPose.cullFovyScale}, {"cullPanFrac", c.opt.evalPose.cullPanFrac}};
    cfg["path_frames"] = c.pathFrames;
    cfg["path_gridM"] = c.pathGridM;
    cfg["parity_rays_per_face"] = c.parityRays;
    cfg["parity_frusta_per_face"] = c.parityFrusta;
    cfg["entrants"] = std::vector<std::string>(c.entrants.begin(), c.entrants.end());
    cfg["models"] = c.models;
    cfg["e3_heuristic"] = "every face {Sah, alpha 0.75, leaf 4} on its P_L face rays";
    cfg["e4"] = "not run (never estimated)";
    j["config"] = cfg;
    j["scenes"] = nlohmann::json::array();
    Parity total;
    for (const SceneRes& s : scenes) {
        nlohmann::json js;
        js["id"] = s.id;
        js["split"] = s.split;
        js["triangles"] = s.triangles;
        js["entrants"] = nlohmann::json::array();
        for (const EntrantRes& e : s.ents) {
            nlohmann::json je;
            je["id"] = e.id;
            je["label"] = e.label;
            je["all"] = CostJson(e.all);
            je["faces"] = nlohmann::json::array();
            for (const FaceCost& fc : e.face) je["faces"].push_back(CostJson(fc));
            je["memory_bytes"] = e.memoryBytes;
            je["fallbacks"] = e.fallbacks;
            je["params"] = ParamsJson(e);
            je["parity"] = {{"ray_ok", e.parity.rayOk}, {"ray_n", e.parity.rayN},
                            {"cull_ok", e.parity.cullOk}, {"cull_n", e.parity.cullN}};
            if (e.hasOnnx)
                je["onnx"] = {{"calls_at_scene_start", e.onnxCallsAtStart}, {"calls_after_paths", e.onnxCallsAfterPaths},
                              {"calls_after_start", e.onnxCallsAfterPaths - e.onnxCallsAtStart}};
            if (std::isfinite(e.xcheckMaxRel)) je["collect_xcheck_max_rel_diff"] = e.xcheckMaxRel;
            je["paths"] = nlohmann::json::array();
            for (const PathRes& p : e.paths)
                je["paths"].push_back({{"name", p.name}, {"frames", p.frames}, {"flips", p.flips},
                                       {"held_frames", p.heldFrames}, {"margin_flips", p.marginFlips},
                                       {"mismatch_frames", p.mismatchFrames}, {"mean_ray", p.meanRay},
                                       {"mean_cull", p.meanCull}, {"mean_ray_ideal", p.meanRayIdeal},
                                       {"mean_cull_ideal", p.meanCullIdeal}, {"held_ray_penalty_sum", p.heldRayPenalty},
                                       {"held_ray_mean", p.heldRayMean}});
            total.Add(e.parity);
            js["entrants"].push_back(je);
        }
        j["scenes"].push_back(js);
    }
    j["parity_total"] = {{"ray_ok", total.rayOk}, {"ray_n", total.rayN}, {"cull_ok", total.cullOk}, {"cull_n", total.cullN},
                         {"full", total.Full()}};
    std::ofstream f(dir / "bench.json", std::ios::trunc);
    f << j.dump(2) << "\n";
}

void WriteTimingJson(const fs::path& dir, const std::vector<SceneRes>& scenes) {
    nlohmann::json j;
    j["note"] = "wall-clock milliseconds; NOT deterministic";
    j["scenes"] = nlohmann::json::array();
    for (const SceneRes& s : scenes) {
        nlohmann::json js;
        js["id"] = s.id;
        js["wall_ms"] = s.wallMs;
        js["entrants"] = nlohmann::json::array();
        for (const EntrantRes& e : s.ents)
            js["entrants"].push_back({{"id", e.id}, {"build_ms", e.buildMs}, {"descriptor_ms", e.descriptorMs},
                                      {"inference_ms", e.inferenceMs}});
        j["scenes"].push_back(js);
    }
    std::ofstream f(dir / "bench_timing.json", std::ios::trunc);
    f << j.dump(2) << "\n";
}

std::string Pct(double v) {
    if (!std::isfinite(v)) return "n/a";
    char b[32];
    std::snprintf(b, sizeof b, "%+.2f %%", 100.0 * v);
    return b;
}

void WriteMd(const fs::path& dir, const std::vector<SceneRes>& scenes, const Ctx& c, bool smoke) {
    std::ofstream f(dir / "bench.md", std::ios::trunc);
    std::vector<std::string> ids;   // entrant column order = first scene's
    if (!scenes.empty()) for (const EntrantRes& e : scenes[0].ents) ids.push_back(e.id);
    f << "# dsb_bench: directional scene buckets on the P_E workloads" << (smoke ? " (SMOKE, never a result)" : "") << "\n\n";
    f << "P_L: " << c.opt.labelPose.directions << " directions x 3 radii, M = " << c.opt.labelPose.gridM << ", seed "
      << c.opt.labelPose.seed << ". P_E: " << c.opt.evalPose.directions << " directions x 3 radii, M = "
      << c.opt.evalPose.gridM << ", seed " << c.opt.evalPose.seed << ". A pose is served by T_{F(p)}.\n\n";
    f << "Entrants: E0 static SAH; E1 direct-optimized (dsb_collect winners); E2_sK model-built (RunSceneStart, model K); "
         "E3 fixed heuristic {Sah, alpha 0.75, leaf 4}; E4 per-frame NOSP: **not run** (never estimated).\n\n";
    for (int pass = 0; pass < 2; ++pass) {
        f << (pass == 0 ? "## Mean composite ray cost (C_ray)" : "## Mean culling cost (C_cull, nodeTests + objectTests)")
          << "\n\nCell = value (change vs E0; negative is better).\n\n| scene | split | tris |";
        for (const auto& id : ids) f << ' ' << id << " |";
        f << "\n|---|---|---:|";
        for (std::size_t i = 0; i < ids.size(); ++i) f << "---:|";
        f << '\n';
        std::map<std::string, std::map<std::string, std::pair<double, double>>> pool;   // split -> entrant -> (sum, sumE0)
        for (const SceneRes& s : scenes) {
            const EntrantRes* e0 = Find(s, "E0");
            f << "| " << s.id << " | " << s.split << " | " << s.triangles << " |";
            for (const auto& id : ids) {
                const EntrantRes* e = Find(s, id);
                if (!e) { f << " n/a |"; continue; }
                const double v = pass == 0 ? e->all.ray : e->all.cull;
                const double v0 = e0 ? (pass == 0 ? e0->all.ray : e0->all.cull) : kNaN;
                f << ' ' << Num(v) << " (" << Pct(Change(v, v0)) << ") |";
                auto& pp = pool[s.split][id];
                pp.first += v;
                pp.second += v0;
            }
            f << '\n';
        }
        for (const auto& [split, m] : pool) {
            f << "| pooled | " << split << " | |";
            for (const auto& id : ids) {
                const auto it = m.find(id);
                if (it == m.end()) { f << " n/a |"; continue; }
                f << ' ' << Pct(Change(it->second.first, it->second.second)) << " |";
            }
            f << '\n';
        }
        f << "\nPooled = ratio of the per-scene sums (sum E / sum E0 - 1).\n\n";
    }
    f << "## Memory (bytes of all resident trees: E0 = 1 tree, others = 6 + the static fallback)\n\n| scene |";
    for (const auto& id : ids) f << ' ' << id << " |";
    f << "\n|---|";
    for (std::size_t i = 0; i < ids.size(); ++i) f << "---:|";
    f << '\n';
    for (const SceneRes& s : scenes) {
        f << "| " << s.id << " |";
        for (const auto& id : ids) { const EntrantRes* e = Find(s, id); f << ' ' << (e ? std::to_string(e->memoryBytes) : "n/a") << " |"; }
        f << '\n';
    }
    f << "\n## Scripted paths through DsbBucketRuntime (K = 3, margin 1/32; " << c.pathFrames << " frames, M = " << c.pathGridM
      << ")\n\nflips / held frames / margin flips / frames served by a non-ideal tree / mean ray cost per frame "
         "(ideal = T_{F(camera)} without hysteresis).\n\n| scene | entrant | path | flips | held | margin | non-ideal | mean ray | ideal ray | held penalty (sum) |\n"
         "|---|---|---|---:|---:|---:|---:|---:|---:|---:|\n";
    for (const SceneRes& s : scenes)
        for (const EntrantRes& e : s.ents)
            for (const PathRes& p : e.paths)
                f << "| " << s.id << " | " << e.id << " | " << p.name << " | " << p.flips << " | " << p.heldFrames << " | "
                  << p.marginFlips << " | " << p.mismatchFrames << " | " << Num(p.meanRay) << " | " << Num(p.meanRayIdeal)
                  << " | " << Num(p.heldRayPenalty) << " |\n";
    Parity total;
    f << "\n## Oracle parity (every tree of every entrant; closest hit vs brute force, culled set vs BruteForceIndex)\n\n"
         "| scene | entrant | ray ok / n | cull ok / n | ONNX calls after scene start | E1 vs dsb_collect max rel diff |\n"
         "|---|---|---:|---:|---:|---:|\n";
    for (const SceneRes& s : scenes)
        for (const EntrantRes& e : s.ents) {
            f << "| " << s.id << " | " << e.id << " | " << e.parity.rayOk << " / " << e.parity.rayN << " | " << e.parity.cullOk
              << " / " << e.parity.cullN << " | "
              << (e.hasOnnx ? std::to_string(e.onnxCallsAfterPaths - e.onnxCallsAtStart) : std::string("n/a")) << " | "
              << (std::isfinite(e.xcheckMaxRel) ? Num(e.xcheckMaxRel) : std::string("n/a")) << " |\n";
            total.Add(e.parity);
        }
    f << "\nTotal: ray " << total.rayOk << "/" << total.rayN << ", cull " << total.cullOk << "/" << total.cullN
      << (total.Full() ? " (100 % parity)" : " (PARITY FAILURE)") << ".\n\n"
      << "Scene-start timings (descriptor / inference / builds) are in bench_timing.json (not deterministic).\n";
}

// ---------------------------------------------------------------------------------------------
// main
// ---------------------------------------------------------------------------------------------
void Ingest(const std::vector<DsbRow>& rows, Ctx& c) {
    for (const DsbRow& r : rows) {
        std::string id(r.sceneId, strnlen(r.sceneId, sizeof r.sceneId));
        const bool ev = id.size() > 2 && id.compare(id.size() - 2, 2, "@E") == 0;
        if (ev) {
            id.resize(id.size() - 2);
            if (r.searched.size() >= 2) c.evalRows[{id, int(r.face)}] = {r.staticRay, r.searched[1].rayComposite};
        } else {
            c.winners[{id, int(r.face)}] = r.winnerCandidate;
        }
    }
}

} // namespace

int main(int argc, char** argv) {
    Args a;
    std::string err;
    if (!Parse(argc, argv, a, err)) return Fail(err);
    const std::string pdir = "playground/34_directional_scene_buckets/";
    Ctx c;
    c.repo = a.Get("repo-root", ".");
    c.opt = a.smoke ? SmokeOptions() : CollectOptions{};
    c.opt.faceMask = 0x3F;
    if (a.Has("directions")) c.opt.labelPose.directions = std::uint32_t(std::stoul(a.Get("directions")));
    if (a.Has("gridM")) c.opt.labelPose.gridM = std::uint32_t(std::stoul(a.Get("gridM")));
    if (a.Has("eval-directions")) c.opt.evalPose.directions = std::uint32_t(std::stoul(a.Get("eval-directions")));
    if (a.Has("eval-gridM")) c.opt.evalPose.gridM = std::uint32_t(std::stoul(a.Get("eval-gridM")));
    c.pathFrames = std::uint32_t(std::stoul(a.Get("path-frames", a.smoke ? "36" : "120")));
    c.pathGridM = std::uint32_t(std::stoul(a.Get("path-gridM", a.smoke ? "16" : "32")));
    c.parityRays = std::uint32_t(std::stoul(a.Get("parity-rays", a.smoke ? "32" : "64")));
    c.parityFrusta = std::uint32_t(std::stoul(a.Get("parity-frusta", a.smoke ? "8" : "16")));
    if (c.pathFrames == 0 || c.pathGridM < 16 || c.pathGridM > 128) return Fail("--path-frames >= 1, --path-gridM in [16,128]");
    for (const std::string& e : Split(a.Get("entrants", "E0,E1,E2,E3"))) {
        if (e != "E0" && e != "E1" && e != "E2" && e != "E3") return Fail("--entrants takes E0,E1,E2,E3 (E4 is never run here)");
        c.entrants.insert(e);
    }
    if (!c.want("E0")) return Fail("E0 (static SAH) is the reference and cannot be dropped");

    // ---- E2 model(s): refuse with exit 2 when missing ----
    if (c.want("E2")) {
        std::string m = a.Get("model");
        if (m.empty() && a.smoke) m = pdir + "cpp/tests/fixtures/dsb_model_tiny.onnx";
        if (m.empty()) return Fail("E2 requested but --model PATH.onnx[,PATH2.onnx] was not given", 2);
        c.models = Split(m);
        for (const std::string& p : c.models)
            if (!fs::is_regular_file(p)) return Fail("ONNX model not found: " + p, 2);
#ifndef DSB_HAVE_ONNX
        return Fail("built without ONNX Runtime support (DSB_HAVE_ONNX): E2 unavailable", 2);
#endif
    }

    const fs::path scenesFile = a.Get("scenes", pdir + "configs/scenes.json");
    std::vector<DsbSceneSpec> all;
    if (!LoadSceneSpecs(scenesFile, all, err)) return Fail(err);
    {
        std::ifstream f(scenesFile);
        const nlohmann::json raw = nlohmann::json::parse(f, nullptr, false);
        if (raw.is_discarded() || !raw.contains("scenes")) return Fail("cannot parse " + scenesFile.string());
        for (const auto& s : raw["scenes"]) c.splitOf[s.at("id").get<std::string>()] = s.value("split", "");
    }
    std::vector<DsbSceneSpec> specs;
    {
        const auto ids = Split(a.Get("ids", a.smoke ? "S01" : ""));
        const std::set<std::string> want(ids.begin(), ids.end());
        for (auto& s : all) if (want.empty() || want.count(s.id)) specs.push_back(std::move(s));
        if (specs.empty()) return Fail("--ids matched no scene");
    }

    // ---- E1 winners ----
    if (c.want("E1")) {
        if (a.Has("dataset")) {
            for (const std::string& p : Split(a.Get("dataset"))) {
                DsbDataset ds;
                if (!LoadDsbDataset(p, ds, err)) return Fail(p + ": " + err);
                Ingest(ds.rows, c);
            }
        } else if (a.smoke) {
            std::vector<DsbRow> rows;
            for (const DsbSceneSpec& s : specs) {
                std::vector<DsbRow> r;
                if (!CollectScene(s, c.repo, c.opt, r, err)) return Fail("smoke collect: " + err);
                for (auto& x : r) rows.push_back(std::move(x));
            }
            Ingest(rows, c);
        } else {
            return Fail("E1 needs --dataset A.nospdsb[,B.nospdsb] (dsb_collect --split benchmark output)");
        }
    }

    fs::path out = a.Get("out", a.smoke ? "playground/_output/34_directional_scene_buckets/smoke/bench" : "");
    if (out.empty()) return Fail("--out DIR is required");
    fs::create_directories(out);

    const unsigned hw = std::max(1u, std::thread::hardware_concurrency());
    const unsigned threads = a.smoke ? 1u : unsigned(std::stoul(a.Get("threads", std::to_string(std::min(hw, 2u)))));
    std::printf("dsb_bench: scenes=%zu entrants=", specs.size());
    for (const auto& e : c.entrants) std::printf("%s ", e.c_str());
    std::printf("models=%zu threads=%u P_L=%ux3 M=%u P_E=%ux3 M=%u paths=%ux M%u%s\n", c.models.size(), threads,
                c.opt.labelPose.directions, c.opt.labelPose.gridM, c.opt.evalPose.directions, c.opt.evalPose.gridM,
                c.pathFrames, c.pathGridM, a.smoke ? " SMOKE" : "");

    const auto t0 = Clock::now();
    std::vector<SceneRes> results(specs.size());
    std::vector<std::string> errs(specs.size());
    std::atomic<std::size_t> next{0};
    std::atomic<bool> failed{false};
    std::mutex logMu;
    auto worker = [&] {
        for (;;) {
            const std::size_t i = next.fetch_add(1);
            if (i >= specs.size() || failed.load()) return;
            std::string e;
            if (!BenchScene(specs[i], c, results[i], e)) { errs[i] = e; failed = true; return; }
            std::lock_guard<std::mutex> lk(logMu);
            std::fprintf(stderr, "[dsb_bench] %zu/%zu %s done (%.1f s)\n", i + 1, specs.size(), specs[i].id.c_str(),
                         results[i].wallMs / 1000.0);
        }
    };
    {
        std::vector<std::thread> pool;
        const unsigned nt = std::max(1u, std::min<unsigned>(threads, unsigned(specs.size())));
        for (unsigned t = 1; t < nt; ++t) pool.emplace_back(worker);
        worker();
        for (auto& t : pool) t.join();
    }
    for (std::size_t i = 0; i < specs.size(); ++i)
        if (!errs[i].empty()) return Fail(errs[i]);

    WriteCsv(out, results);
    WritePathsCsv(out, results);
    WriteJson(out, results, c, a.smoke);
    WriteMd(out, results, c, a.smoke);
    WriteTimingJson(out, results);

    Parity total;
    for (const SceneRes& s : results)
        for (const EntrantRes& e : s.ents) total.Add(e.parity);
    const double secs = std::chrono::duration<double>(Clock::now() - t0).count();
    for (const SceneRes& s : results) {
        const EntrantRes* e0 = Find(s, "E0");
        for (const EntrantRes& e : s.ents)
            std::printf("  %-4s %-6s C_ray %12.4f (%s)  C_cull %12.4f (%s)  mem %zu  fallbacks %u\n", s.id.c_str(),
                        e.id.c_str(), e.all.ray, Pct(e0 ? Change(e.all.ray, e0->all.ray) : kNaN).c_str(), e.all.cull,
                        Pct(e0 ? Change(e.all.cull, e0->all.cull) : kNaN).c_str(), e.memoryBytes, e.fallbacks);
    }
    std::printf("parity: ray %llu/%llu, cull %llu/%llu\n", (unsigned long long)total.rayOk, (unsigned long long)total.rayN,
                (unsigned long long)total.cullOk, (unsigned long long)total.cullN);
    std::printf("wrote %s (bench.csv, bench_paths.csv, bench.json, bench.md, bench_timing.json) in %.1f s\n",
                out.string().c_str(), secs);
    if (!total.Full()) { std::printf("PARITY FAILURE\n"); return 5; }
    if (a.smoke) std::printf("smoke %s (%.1f s)\n", secs < 30.0 ? "OK" : "SLOW", secs);
    return 0;
}
