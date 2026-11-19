// k-means Bucket Gate (idea 35), Stage 2 Item 9: benchmark of the gated entrants on the P_E workloads.
//
//   kbg_bench --scenes S.json --ids S01,S08 --gate gate.nospkbg --control gate_k1.nospkbg
//             --model m0.onnx[,m1.onnx,...] --out DIR --repo-root DIR
//             [--directions N] [--gridM M] [--eval-directions N] [--eval-gridM M]
//             [--parity-rays N] [--parity-frusta N]
//
// Pose sets, seeds, scene assembly, the P_L face rays passed to the scene start, ScoreFace, the per-pose aggregate,
// number format and parity sampling are those of dsb_bench (idea 34), so E0 and E2 match idea 34 exactly.
//
// Entrants (all scored on the SAME P_E rays / frusta through ScoreFace; the served tree of face f is T_f):
//   E0       static SAH (BuildDefaultSAH)
//   E2_s<i>  dsb::RunSceneStart with model i (always runs Model D)
//   G_s<i>   RunGatedSceneStart, gate from --gate, model i
//   C1_s<i>  RunGatedSceneStart, gate from --control, model i
//   C2_s<i>  RunSceneStartWithDecisions with G_s<i>'s decisions permuted across faces (Fisher-Yates, mt19937_64 seeded
//            with 35 + scene index + i; scene index = position in the scenes file)
// Every tree of every entrant is checked against the oracles on sampled data (closest hit vs brute force, culled set
// vs BruteForceIndex). Parity below 100 % exits 5.
//
// Outputs in --out: bench.csv, bench.json, bench.md (deterministic) and bench_timing.json (wall clock, NOT deterministic).
// Exit codes: 0 ok, 1 error / usage, 2 ONNX model missing or unloadable, 5 oracle parity below 100 %.
#include "nosp/dsb/DsbCollect.hpp"
#include "nosp/dsb/DsbBucketRuntime.hpp"
#include "nosp/dsb/DsbSceneStart.hpp"
#include "nosp/dsb/DsbScorer.hpp"
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/dsb/SceneDescriptor.hpp"
#include "nosp/kbg/BucketGate.hpp"
#include "nosp/kbg/ClusterLabels.hpp"
#include "nosp/kbg/GatedSceneStart.hpp"
#include "nosp/kbg/KbgBucketRuntime.hpp"
#include "nosp/kbg/KbgFile.hpp"
#include "nosp/neural/OnnxRuntimeBridge.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <exception>
#include <filesystem>
#include <fstream>
#include <initializer_list>
#include <iterator>
#include <limits>
#include <map>
#include <memory>
#include <optional>
#include <random>
#include <set>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

namespace fs = std::filesystem;
using namespace nosp;
using namespace nosp::dsb;
using namespace nosp::kbg;

namespace {

using Clock = std::chrono::steady_clock;
double MsSince(Clock::time_point t0) { return std::chrono::duration<double, std::milli>(Clock::now() - t0).count(); }

constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();
constexpr std::uint32_t kDecideCalls = 1000;
volatile double g_decideSink = 0.0;   // keeps the timed Decide calls from being optimised away

// ---------------------------------------------------------------------------------------------
// Arguments
// ---------------------------------------------------------------------------------------------
struct Args {
    std::map<std::string, std::string> kv;
    bool Has(const std::string& k) const { return kv.count(k) != 0; }
    std::string Get(const std::string& k, const std::string& d = "") const {
        const auto it = kv.find(k);
        return it == kv.end() ? d : it->second;
    }
};

bool Parse(int argc, char** argv, Args& a, std::string& err) {
    static const char* const kKnown[] = {"control", "directions", "eval-directions", "eval-gridM", "gate", "gridM", "ids",
                                         "model", "out", "parity-frusta", "parity-rays", "repo-root", "scenes"};
    for (int i = 1; i < argc; ++i) {
        const std::string k = argv[i];
        if (k.rfind("--", 0) != 0 || i + 1 >= argc) { err = "bad argument: " + k; return false; }
        // Unknown flags are refused, as in dsb_bench.
        const std::string key = k.substr(2);
        if (std::find(std::begin(kKnown), std::end(kKnown), key) == std::end(kKnown)) { err = "unknown flag: " + k; return false; }
        a.kv[key] = argv[++i];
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
    std::fprintf(stderr, "kbg_bench: %s\n", m.c_str());
    return code;
}

// ---------------------------------------------------------------------------------------------
// Results
// ---------------------------------------------------------------------------------------------
struct FaceCost {
    double ray = kNaN, cull = kNaN;
    std::uint32_t poses = 0;
};

struct Parity {
    std::uint64_t rayOk = 0, rayN = 0, cullOk = 0, cullN = 0;
    void Add(const Parity& o) { rayOk += o.rayOk; rayN += o.rayN; cullOk += o.cullOk; cullN += o.cullN; }
    bool Full() const { return rayOk == rayN && cullOk == cullN; }
};

enum class EntKind : std::uint8_t { E0, E2, G, C1, C2 };

struct EntrantRes {
    std::string id;
    EntKind kind = EntKind::E0;
    int model = -1;                                  // model index; -1 for E0
    std::array<FaceCost, kFaceCount> face{};
    FaceCost all;
    std::size_t memoryBytes = 0;
    std::uint32_t t0 = 0, t1 = 0, t2 = 0, treesBuilt = 0;
    std::uint64_t onnxCalls = 0, onnxCallsAfterStart = 0;
    bool hasDecisions = false;
    std::array<GateDecision, kFaceCount> decisions{};
    Parity parity;
    // wall clock (bench_timing.json only)
    double staticBuildMs = 0, descriptorMs = 0, gateMs = 0, inferenceMs = 0, workloadMs = 0, buildMs = 0;
};

struct SceneRes {
    std::string id, split;
    std::vector<EntrantRes> ents;
    double decideP99Ms = kNaN;
};

struct Ctx {
    fs::path repo;
    PoseSetConfig labelPose, evalPose;       // P_L (faceRays of the scene start) and P_E (scoring)
    std::vector<std::string> models;
    const BucketGate* gateG = nullptr;
    const BucketGate* gateC1 = nullptr;
    std::uint32_t parityRays = 64, parityFrusta = 16;
    std::map<std::string, std::string> splitOf;
};

const EntrantRes* FindEnt(const SceneRes& s, const std::string& id) {
    for (const EntrantRes& e : s.ents) if (e.id == id) return &e;
    return nullptr;
}

// ---------------------------------------------------------------------------------------------
// Helpers copied from dsb_bench (identical behaviour)
// ---------------------------------------------------------------------------------------------
FaceCost ToCost(const FaceScore& s) {
    FaceCost c;
    c.ray = s.rayComposite;
    c.cull = s.cullTests;
    c.poses = s.poses;
    return c;
}

std::size_t TreeBytes(const spatial::FlatBVH& t) noexcept {
    return t.nodes.size() * sizeof(spatial::BvhNode) + t.primIndices.size() * sizeof(std::uint32_t);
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

// Scores one entrant on the P_E workloads: per-face ScoreFace, the per-pose weighted aggregate as in dsb_bench,
// and oracle parity of every face tree.
bool ScoreEntrant(EntrantRes& r, const std::array<const spatial::FlatBVH*, kFaceCount>& trees, const DsbScene& scene,
                  const std::array<FaceWorkload, kFaceCount>& ev, const std::vector<BoundingBox>& boxes,
                  const ParityRef& pref, DsbScratch& scratch, ParityScratch& ps, std::string& err) {
    double sumRay = 0, sumCull = 0;
    std::uint32_t poses = 0;
    for (std::uint32_t f = 0; f < kFaceCount; ++f) {
        const spatial::FlatBVH& tree = *trees[f];
        const FaceScore s = ScoreFace(tree, scene.tris, ev[f], scratch);
        if (!s.ok) { err = r.id + " face " + std::to_string(f) + ": ScoreFace refused"; return false; }
        r.face[f] = ToCost(s);
        sumRay += s.rayComposite * s.poses;
        sumCull += s.cullTests * s.poses;
        poses += s.poses;
        CheckTreeParity(tree, f, scene, ev, boxes, pref, ps, r.parity);
    }
    r.all.poses = poses;
    r.all.ray = sumRay / double(poses);
    r.all.cull = sumCull / double(poses);
    return true;
}

// ---- ONNX ----------------------------------------------------------------------------------
std::unique_ptr<neural::OnnxRuntimeBridge> LoadBridge(const std::string& path, std::string& err) {
    try {
        return std::make_unique<neural::OnnxRuntimeBridge>(path);
    } catch (const std::exception& e) {
        err = "cannot load ONNX model " + path + ": " + e.what();
        return nullptr;
    }
}

// ---- decisions and timing ------------------------------------------------------------------
// Fisher-Yates over the six faces. Raw mt19937_64 words, index = word mod (j + 1). No std:: distributions.
std::array<GateDecision, kFaceCount> PermuteDecisions(const std::array<GateDecision, kFaceCount>& d, std::uint64_t seed) {
    std::array<std::uint32_t, kFaceCount> p{};
    for (std::uint32_t i = 0; i < kFaceCount; ++i) p[i] = i;
    std::mt19937_64 rng(seed);
    for (std::uint32_t j = kFaceCount - 1; j > 0; --j) {
        const std::uint64_t r = rng() % (std::uint64_t(j) + 1);
        std::swap(p[j], p[std::size_t(r)]);
    }
    std::array<GateDecision, kFaceCount> out{};
    for (std::uint32_t f = 0; f < kFaceCount; ++f) out[f] = d[p[f]];
    return out;
}

// kDecideCalls timed Decide calls, cycling over the six descriptors of the scene.
double TimeDecide(const BucketGate& gate, const std::array<SceneDescriptor, kFaceCount>& descs) {
    std::vector<double> samples;
    samples.reserve(kDecideCalls);
    GateDecision out;
    double sink = 0;
    for (std::uint32_t i = 0; i < kDecideCalls; ++i) {
        const auto t = Clock::now();
        gate.Decide(descs[i % kFaceCount], out);
        samples.push_back(MsSince(t));
        sink += out.distance;
    }
    g_decideSink = sink;
    return QuantileLower(samples, 0.99);
}

// One gated entrant: the gated start (gate != nullptr) or the same start with fixed decisions (C2).
bool RunGatedEntrant(const std::string& id, EntKind kind, int model, const DsbScene& scene, const BucketGate* gate,
                     const std::array<GateDecision, kFaceCount>* fixed, const std::string& modelPath,
                     const PoseSetConfig& faceRays, const std::array<FaceWorkload, kFaceCount>& ev,
                     const std::vector<BoundingBox>& boxes, const ParityRef& pref, DsbScratch& scratch,
                     ParityScratch& ps, EntrantRes& r, std::string& err, int& code) {
    r.id = id;
    r.kind = kind;
    r.model = model;
    std::unique_ptr<neural::OnnxRuntimeBridge> bridge = LoadBridge(modelPath, err);
    if (!bridge) { code = 2; return false; }
    const std::uint64_t before = bridge->GetInferenceCount();
    std::optional<KbgBucketRuntime> kr;
    GatedStartReport rep;
    const bool started = gate ? RunGatedSceneStart(scene, *gate, *bridge, faceRays, kr, rep, err)
                              : RunSceneStartWithDecisions(scene, *fixed, *bridge, faceRays, kr, rep, err);
    if (!started || !kr) { err = id + ": " + err; code = 1; return false; }
    const std::uint64_t atStart = bridge->GetInferenceCount();
    r.onnxCalls = atStart - before;
    r.t0 = rep.t0;
    r.t1 = rep.t1;
    r.t2 = rep.t2;
    r.treesBuilt = rep.treesBuilt;
    r.memoryBytes = kr->MemoryBytes();
    // The tiers that were served: the gate's decisions, or the caller's fixed (shuffled) ones for C2.
    r.decisions = gate ? rep.decisions : *fixed;
    r.hasDecisions = true;
    r.staticBuildMs = rep.staticBuildMs;
    r.descriptorMs = rep.descriptorMs;
    r.gateMs = rep.gateMs;
    r.inferenceMs = rep.inferenceMs;
    r.workloadMs = rep.workloadMs;
    r.buildMs = rep.buildMs;
    std::array<const spatial::FlatBVH*, kFaceCount> trees{};
    for (std::uint32_t f = 0; f < kFaceCount; ++f) trees[f] = &kr->ServedTree(std::uint8_t(f));
    if (!ScoreEntrant(r, trees, scene, ev, boxes, pref, scratch, ps, err)) { code = 1; return false; }
    r.onnxCallsAfterStart = bridge->GetInferenceCount() - atStart;
    return true;
}

// ---------------------------------------------------------------------------------------------
// One scene
// ---------------------------------------------------------------------------------------------
bool BenchScene(const DsbSceneSpec& spec, std::size_t sceneIdx, const Ctx& c, SceneRes& res, std::string& err, int& code) {
    res.id = spec.id;
    const auto sp = c.splitOf.find(spec.id);
    res.split = sp == c.splitOf.end() ? "" : sp->second;
    DsbScene scene;
    if (!AssembleScene(spec, c.repo, scene, err)) { err = spec.id + ": " + err; code = 1; return false; }
    const spatial::BuildConfig base{};
    spatial::BuildArena arena;
    const auto tStatic = Clock::now();
    spatial::FlatBVH staticTree = spatial::SplitConstrainedBuilder::BuildDefaultSAH(scene.tris, base, arena);
    const double staticMs = MsSince(tStatic);

    std::array<FaceWorkload, kFaceCount> evalWl;
    if (!BuildFaceWorkloads(scene, c.evalPose, evalWl, err)) { err = spec.id + " (P_E): " + err; code = 1; return false; }
    std::vector<BoundingBox> boxes;
    spatial::ComputeTriangleBounds(scene.tris, boxes);
    ParityRef pref;
    BuildParityRef(scene, evalWl, boxes, c.parityRays, c.parityFrusta, pref);
    DsbScratch scratch;
    ParityScratch ps;

    // Decide latency: the six descriptors of this scene on the static tree, as the gate sees them at scene start.
    std::array<SceneDescriptor, kFaceCount> descs{};
    for (std::uint32_t f = 0; f < kFaceCount; ++f) {
        if (!ComputeSceneDescriptor(scene, staticTree, std::uint8_t(f), descs[f], err)) {
            err = spec.id + ": " + err;
            code = 1;
            return false;
        }
    }
    res.decideP99Ms = TimeDecide(*c.gateG, descs);

    std::vector<EntrantRes> ents;

    // E0: static SAH
    {
        EntrantRes r;
        r.id = "E0";
        r.kind = EntKind::E0;
        r.memoryBytes = TreeBytes(staticTree);
        r.staticBuildMs = staticMs;
        std::array<const spatial::FlatBVH*, kFaceCount> trees{};
        trees.fill(&staticTree);
        if (!ScoreEntrant(r, trees, scene, evalWl, boxes, pref, scratch, ps, err)) { err = spec.id + ": " + err; code = 1; return false; }
        ents.push_back(std::move(r));
    }

    // E2_s<i>: dsb::RunSceneStart, always Model D
    for (std::size_t mi = 0; mi < c.models.size(); ++mi) {
        EntrantRes r;
        r.id = "E2_s" + std::to_string(mi);
        r.kind = EntKind::E2;
        r.model = int(mi);
        std::unique_ptr<neural::OnnxRuntimeBridge> bridge = LoadBridge(c.models[mi], err);
        if (!bridge) { code = 2; return false; }
        const std::uint64_t before = bridge->GetInferenceCount();
        std::optional<DsbBucketRuntime> rt;
        SceneStartReport rep;
        if (!RunSceneStart(scene, *bridge, c.labelPose, rt, rep, err)) { err = spec.id + " E2: " + err; code = 1; return false; }
        if (!rt) { err = spec.id + " E2: no runtime after RunSceneStart"; code = 1; return false; }
        const std::uint64_t atStart = bridge->GetInferenceCount();
        r.onnxCalls = atStart - before;
        r.t0 = 0;
        r.t1 = 0;
        r.t2 = kFaceCount;
        r.treesBuilt = kFaceCount;
        r.memoryBytes = rt->MemoryBytes();
        r.descriptorMs = rep.descriptorMs;
        r.inferenceMs = rep.inferenceMs;
        r.buildMs = rep.buildMs;
        std::array<const spatial::FlatBVH*, kFaceCount> trees{};
        for (std::uint32_t f = 0; f < kFaceCount; ++f) trees[f] = &rt->Tree(std::uint8_t(f));
        if (!ScoreEntrant(r, trees, scene, evalWl, boxes, pref, scratch, ps, err)) { err = spec.id + ": " + err; code = 1; return false; }
        r.onnxCallsAfterStart = bridge->GetInferenceCount() - atStart;
        ents.push_back(std::move(r));
    }

    // G_s<i>: gate from --gate
    std::vector<std::array<GateDecision, kFaceCount>> gateDec(c.models.size());
    for (std::size_t mi = 0; mi < c.models.size(); ++mi) {
        EntrantRes r;
        if (!RunGatedEntrant("G_s" + std::to_string(mi), EntKind::G, int(mi), scene, c.gateG, nullptr, c.models[mi],
                             c.labelPose, evalWl, boxes, pref, scratch, ps, r, err, code)) {
            err = spec.id + ": " + err;
            return false;
        }
        gateDec[mi] = r.decisions;
        ents.push_back(std::move(r));
    }

    // C1_s<i>: single global decision from --control
    for (std::size_t mi = 0; mi < c.models.size(); ++mi) {
        EntrantRes r;
        if (!RunGatedEntrant("C1_s" + std::to_string(mi), EntKind::C1, int(mi), scene, c.gateC1, nullptr, c.models[mi],
                             c.labelPose, evalWl, boxes, pref, scratch, ps, r, err, code)) {
            err = spec.id + ": " + err;
            return false;
        }
        ents.push_back(std::move(r));
    }

    // C2_s<i>: G_s<i>'s decisions shuffled across faces
    for (std::size_t mi = 0; mi < c.models.size(); ++mi) {
        const std::uint64_t seed = std::uint64_t(35) + std::uint64_t(sceneIdx) + std::uint64_t(mi);
        const std::array<GateDecision, kFaceCount> perm = PermuteDecisions(gateDec[mi], seed);
        EntrantRes r;
        if (!RunGatedEntrant("C2_s" + std::to_string(mi), EntKind::C2, int(mi), scene, nullptr, &perm, c.models[mi],
                             c.labelPose, evalWl, boxes, pref, scratch, ps, r, err, code)) {
            err = spec.id + ": " + err;
            return false;
        }
        ents.push_back(std::move(r));
    }

    res.ents = std::move(ents);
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

std::string Pct(double v) {
    if (!std::isfinite(v)) return "n/a";
    char b[32];
    std::snprintf(b, sizeof b, "%+.2f %%", 100.0 * v);
    return b;
}

std::string Rate(double v) {
    if (!std::isfinite(v)) return "n/a";
    char b[32];
    std::snprintf(b, sizeof b, "%.2f %%", 100.0 * v);
    return b;
}

double Change(double v, double ref) { return ref > 0 && std::isfinite(v) ? v / ref - 1.0 : kNaN; }

double MaxFinite(double a, double b) {
    if (!std::isfinite(b)) return a;
    if (!std::isfinite(a)) return b;
    return std::max(a, b);
}

nlohmann::json NumJ(double v) { return std::isfinite(v) ? nlohmann::json(v) : nlohmann::json(nullptr); }

Parity TotalParity(const std::vector<SceneRes>& scenes) {
    Parity total;
    for (const SceneRes& s : scenes)
        for (const EntrantRes& e : s.ents) total.Add(e.parity);
    return total;
}

bool WriteFile(const fs::path& p, const std::string& text, std::string& err) {
    std::ofstream f(p, std::ios::binary | std::ios::trunc);
    if (!f) { err = "cannot write " + p.string(); return false; }
    f << text;
    if (!f) { err = "write failed: " + p.string(); return false; }
    return true;
}

bool WriteCsv(const fs::path& dir, const std::vector<SceneRes>& scenes, std::string& err) {
    std::ostringstream f;
    f << "scene,split,entrant,face,poses,c_ray,c_cull,memory_bytes,t0,t1,t2,onnx_calls,onnx_calls_after_start,trees_built,"
         "tier,outside_radius\n";
    for (const SceneRes& s : scenes)
        for (const EntrantRes& e : s.ents)
            for (std::uint32_t fi = 0; fi <= kFaceCount; ++fi) {
                const bool isFace = fi < kFaceCount;
                const FaceCost& c = isFace ? e.face[fi] : e.all;
                std::string tier, outside;
                if (isFace && e.hasDecisions) {
                    tier = std::to_string(int(e.decisions[fi].tier));
                    outside = e.decisions[fi].outsideRadius ? "1" : "0";
                }
                f << s.id << ',' << s.split << ',' << e.id << ',' << (isFace ? std::to_string(fi) : std::string("all")) << ','
                  << c.poses << ',' << Num(c.ray) << ',' << Num(c.cull) << ',' << e.memoryBytes << ',' << e.t0 << ','
                  << e.t1 << ',' << e.t2 << ',' << e.onnxCalls << ',' << e.onnxCallsAfterStart << ',' << e.treesBuilt << ','
                  << tier << ',' << outside << '\n';
            }
    return WriteFile(dir / "bench.csv", f.str(), err);
}

bool WriteJson(const fs::path& dir, const std::vector<SceneRes>& scenes, std::string& err) {
    nlohmann::json j;
    j["schema"] = "kbg-bench-v1";
    const Parity total = TotalParity(scenes);
    j["parity_total"] = {{"ray_ok", total.rayOk}, {"ray_n", total.rayN}, {"cull_ok", total.cullOk},
                         {"cull_n", total.cullN}, {"full", total.Full()}};
    j["scenes"] = nlohmann::json::array();
    for (const SceneRes& s : scenes) {
        nlohmann::json js;
        js["id"] = s.id;
        js["split"] = s.split;
        js["entrants"] = nlohmann::json::array();
        for (const EntrantRes& e : s.ents) {
            nlohmann::json je;
            je["id"] = e.id;
            je["all"] = {{"poses", e.all.poses}, {"c_ray", NumJ(e.all.ray)}, {"c_cull", NumJ(e.all.cull)}};
            je["memory_bytes"] = e.memoryBytes;
            je["t0"] = e.t0;
            je["t1"] = e.t1;
            je["t2"] = e.t2;
            je["onnx_calls"] = e.onnxCalls;
            je["onnx_calls_after_start"] = e.onnxCallsAfterStart;
            je["trees_built"] = e.treesBuilt;
            js["entrants"].push_back(je);
        }
        j["scenes"].push_back(js);
    }
    return WriteFile(dir / "bench.json", j.dump(2) + "\n", err);
}

bool WriteTimingJson(const fs::path& dir, const std::vector<SceneRes>& scenes, std::string& err) {
    nlohmann::json j;
    j["note"] = "wall-clock milliseconds; NOT deterministic";
    j["scenes"] = nlohmann::json::array();
    for (const SceneRes& s : scenes) {
        nlohmann::json js;
        js["id"] = s.id;
        js["decide_p99_ms"] = NumJ(s.decideP99Ms);
        js["entrants"] = nlohmann::json::array();
        for (const EntrantRes& e : s.ents) {
            nlohmann::json t;
            t["id"] = e.id;
            if (e.kind == EntKind::E0) {
                t["static_build_ms"] = e.staticBuildMs;
            } else if (e.kind == EntKind::E2) {
                t["descriptor_ms"] = e.descriptorMs;
                t["inference_ms"] = e.inferenceMs;
                t["build_ms"] = e.buildMs;
            } else {
                t["static_build_ms"] = e.staticBuildMs;
                t["descriptor_ms"] = e.descriptorMs;
                t["gate_ms"] = e.gateMs;
                t["inference_ms"] = e.inferenceMs;
                t["workload_ms"] = e.workloadMs;
                t["build_ms"] = e.buildMs;
            }
            js["entrants"].push_back(t);
        }
        j["scenes"].push_back(js);
    }
    return WriteFile(dir / "bench_timing.json", j.dump(2) + "\n", err);
}

// bench.md is deterministic: no timings in it (they live in bench_timing.json only).
bool WriteMd(const fs::path& dir, const std::vector<SceneRes>& scenes, const Ctx& c, std::string& err) {
    std::ostringstream f;
    f << "# kbg_bench: k-means bucket gate on the P_E workloads\n\n";
    f << "P_L: " << c.labelPose.directions << " directions x 3 radii, M = " << c.labelPose.gridM << ", seed "
      << c.labelPose.seed << ". P_E: " << c.evalPose.directions << " directions x 3 radii, M = " << c.evalPose.gridM
      << ", seed " << c.evalPose.seed << ". A pose is served by T_{F(p)}.\n\n";
    f << "Entrants: E0 static SAH; E2_sK always runs Model D (RunSceneStart, model K); G_sK k-means gate "
         "(gate.nospkbg, model K); C1_sK single global decision (gate_k1.nospkbg, model K); C2_sK G_sK's tiers shuffled "
         "across faces.\n\n";

    std::vector<std::string> ids;
    if (!scenes.empty())
        for (const EntrantRes& e : scenes[0].ents) ids.push_back(e.id);

    for (int pass = 0; pass < 2; ++pass) {
        f << (pass == 0 ? "## Mean composite ray cost (C_ray)" : "## Mean culling cost (C_cull, nodeTests + objectTests)")
          << "\n\nCell = value (change vs E0; negative is better).\n\n| scene | split |";
        for (const std::string& id : ids) f << ' ' << id << " |";
        f << "\n|---|---|";
        for (std::size_t i = 0; i < ids.size(); ++i) f << "---:|";
        f << '\n';
        for (const SceneRes& s : scenes) {
            const EntrantRes* e0 = FindEnt(s, "E0");
            f << "| " << s.id << " | " << s.split << " |";
            for (const std::string& id : ids) {
                const EntrantRes* e = FindEnt(s, id);
                if (!e) { f << " n/a |"; continue; }
                const double v = pass == 0 ? e->all.ray : e->all.cull;
                const double v0 = !e0 ? kNaN : (pass == 0 ? e0->all.ray : e0->all.cull);
                f << ' ' << Num(v) << " (" << Pct(Change(v, v0)) << ") |";
            }
            f << '\n';
        }
        f << '\n';
    }

    f << "## Scene start: tiers, ONNX calls, trees built, memory\n\n"
         "| scene | entrant | t0 | t1 | t2 | ONNX calls | ONNX calls after start | trees built | memory bytes |\n"
         "|---|---|---:|---:|---:|---:|---:|---:|---:|\n";
    for (const SceneRes& s : scenes)
        for (const EntrantRes& e : s.ents)
            f << "| " << s.id << " | " << e.id << " | " << e.t0 << " | " << e.t1 << " | " << e.t2 << " | " << e.onnxCalls
              << " | " << e.onnxCallsAfterStart << " | " << e.treesBuilt << " | " << e.memoryBytes << " |\n";
    f << '\n';

    f << "## Criteria (plan section 5), pooled over the scenes listed\n\n"
         "Skip rate = (t0 + t1) / (6 x scenes). Pooled ray = ratio of the per-scene sums of the all-face ray cost, against "
         "E2 of the same model. Worst scene = largest per-scene change against E0.\n\n"
         "| entrant | skip rate | pooled ray vs E2 | worst scene ray vs E0 | worst scene cull vs E0 |\n"
         "|---|---:|---:|---:|---:|\n";
    for (const std::string& id : ids) {
        const EntrantRes* first = scenes.empty() ? nullptr : FindEnt(scenes[0], id);
        if (!first || first->kind == EntKind::E0 || first->kind == EntKind::E2) continue;
        std::uint64_t skipped = 0;
        double sumE = 0, sumE2 = 0, worstRay = kNaN, worstCull = kNaN;
        std::size_t used = 0;
        for (const SceneRes& s : scenes) {
            const EntrantRes* e = FindEnt(s, id);
            const EntrantRes* e0 = FindEnt(s, "E0");
            const EntrantRes* e2 = nullptr;
            for (const EntrantRes& x : s.ents)
                if (x.kind == EntKind::E2 && x.model == first->model) e2 = &x;
            if (!e || !e0 || !e2) continue;
            ++used;
            skipped += std::uint64_t(e->t0) + std::uint64_t(e->t1);
            sumE += e->all.ray;
            sumE2 += e2->all.ray;
            worstRay = MaxFinite(worstRay, Change(e->all.ray, e0->all.ray));
            worstCull = MaxFinite(worstCull, Change(e->all.cull, e0->all.cull));
        }
        const double skip = used ? double(skipped) / (6.0 * double(used)) : kNaN;
        f << "| " << id << " | " << Rate(skip) << " | " << Pct(Change(sumE, sumE2)) << " | " << Pct(worstRay) << " | "
          << Pct(worstCull) << " |\n";
    }
    f << '\n';

    const Parity total = TotalParity(scenes);
    f << "## Oracle parity (every tree of every entrant; closest hit vs brute force, culled set vs BruteForceIndex)\n\n"
         "| scene | entrant | ray ok / n | cull ok / n |\n|---|---|---:|---:|\n";
    for (const SceneRes& s : scenes)
        for (const EntrantRes& e : s.ents)
            f << "| " << s.id << " | " << e.id << " | " << e.parity.rayOk << " / " << e.parity.rayN << " | "
              << e.parity.cullOk << " / " << e.parity.cullN << " |\n";
    f << "\nTotal: ray " << total.rayOk << "/" << total.rayN << ", cull " << total.cullOk << "/" << total.cullN
      << (total.Full() ? " (100 % parity)" : " (PARITY FAILURE)") << ".\n\n"
      << "Scene-start and Decide timings are in bench_timing.json (not deterministic).\n";
    return WriteFile(dir / "bench.md", f.str(), err);
}

int Run(int argc, char** argv) {
    Args a;
    std::string err;
    if (!Parse(argc, argv, a, err)) return Fail(err);
    for (const char* k : {"scenes", "ids", "gate", "control", "model", "out", "repo-root"})
        if (!a.Has(k)) return Fail(std::string("--") + k + " is required");

    Ctx c;
    c.repo = a.Get("repo-root");
    const CollectOptions opt;   // same defaults as dsb_bench (non-smoke)
    c.labelPose = opt.labelPose;
    c.evalPose = opt.evalPose;
    if (a.Has("directions")) c.labelPose.directions = std::uint32_t(std::stoul(a.Get("directions")));
    if (a.Has("gridM")) c.labelPose.gridM = std::uint32_t(std::stoul(a.Get("gridM")));
    if (a.Has("eval-directions")) c.evalPose.directions = std::uint32_t(std::stoul(a.Get("eval-directions")));
    if (a.Has("eval-gridM")) c.evalPose.gridM = std::uint32_t(std::stoul(a.Get("eval-gridM")));
    c.parityRays = std::uint32_t(std::stoul(a.Get("parity-rays", "64")));
    c.parityFrusta = std::uint32_t(std::stoul(a.Get("parity-frusta", "16")));
    if (c.parityRays == 0 || c.parityFrusta == 0) return Fail("--parity-rays and --parity-frusta must be >= 1");

    // Model files: missing or unloadable -> exit 2 before any scene runs.
    c.models = Split(a.Get("model"));
    if (c.models.empty()) return Fail("--model needs at least one ONNX path");
    for (const std::string& p : c.models) {
        if (!fs::is_regular_file(p)) return Fail("ONNX model not found: " + p, 2);
        std::string merr;
        if (!LoadBridge(p, merr)) return Fail(merr, 2);
    }

    // Gates. Both are fitted by kbg_fit on training scenes only; this tool never re-fits.
    KbgModel gm, cm;
    if (!LoadKbg(a.Get("gate"), gm, err)) return Fail(err);
    if (!LoadKbg(a.Get("control"), cm, err)) return Fail(err);
    const BucketGate gateG(std::move(gm));
    const BucketGate gateC1(std::move(cm));
    c.gateG = &gateG;
    c.gateC1 = &gateC1;

    // Scenes and split derivation, as in dsb_bench.
    const fs::path scenesFile = a.Get("scenes");
    std::vector<DsbSceneSpec> all;
    if (!LoadSceneSpecs(scenesFile, all, err)) return Fail(err);
    {
        std::ifstream f(scenesFile);
        const nlohmann::json raw = nlohmann::json::parse(f, nullptr, false);
        if (raw.is_discarded() || !raw.contains("scenes")) return Fail("cannot parse " + scenesFile.string());
        for (const auto& s : raw["scenes"]) c.splitOf[s.at("id").get<std::string>()] = s.value("split", "");
    }
    const std::vector<std::string> wantIds = Split(a.Get("ids"));
    const std::set<std::string> want(wantIds.begin(), wantIds.end());
    if (want.empty()) return Fail("--ids names no scene");
    std::vector<std::pair<std::size_t, const DsbSceneSpec*>> sel;
    for (std::size_t i = 0; i < all.size(); ++i)
        if (want.count(all[i].id)) sel.emplace_back(i, &all[i]);
    for (const std::string& w : want) {
        const bool found = std::any_of(all.begin(), all.end(), [&w](const DsbSceneSpec& s) { return s.id == w; });
        if (!found) return Fail("--ids names an unknown scene: " + w);
    }

    const fs::path out = a.Get("out");
    fs::create_directories(out);

    std::printf("kbg_bench: scenes=%zu models=%zu P_L=%ux3 M=%u P_E=%ux3 M=%u parity rays=%u frusta=%u\n", sel.size(),
                c.models.size(), c.labelPose.directions, c.labelPose.gridM, c.evalPose.directions, c.evalPose.gridM,
                c.parityRays, c.parityFrusta);

    std::vector<SceneRes> results;
    for (const auto& [idx, sp] : sel) {
        SceneRes res;
        std::string serr;
        int code = 1;
        if (!BenchScene(*sp, idx, c, res, serr, code)) return Fail(serr, code);
        std::fprintf(stderr, "[kbg_bench] %s done\n", sp->id.c_str());
        results.push_back(std::move(res));
    }

    if (!WriteCsv(out, results, err)) return Fail(err);
    if (!WriteJson(out, results, err)) return Fail(err);
    if (!WriteMd(out, results, c, err)) return Fail(err);
    if (!WriteTimingJson(out, results, err)) return Fail(err);

    for (const SceneRes& s : results) {
        const EntrantRes* e0 = FindEnt(s, "E0");
        for (const EntrantRes& e : s.ents)
            std::printf("  %-4s %-6s C_ray %12.4f (%s)  C_cull %12.4f (%s)  mem %zu\n", s.id.c_str(), e.id.c_str(), e.all.ray,
                        Pct(e0 ? Change(e.all.ray, e0->all.ray) : kNaN).c_str(), e.all.cull,
                        Pct(e0 ? Change(e.all.cull, e0->all.cull) : kNaN).c_str(), e.memoryBytes);
    }
    const Parity total = TotalParity(results);
    std::printf("parity: ray %llu/%llu, cull %llu/%llu\n", static_cast<unsigned long long>(total.rayOk),
                static_cast<unsigned long long>(total.rayN), static_cast<unsigned long long>(total.cullOk),
                static_cast<unsigned long long>(total.cullN));
    std::printf("wrote %s (bench.csv, bench.json, bench.md, bench_timing.json)\n", out.string().c_str());
    if (!total.Full()) {
        std::printf("PARITY FAILURE\n");
        return 5;
    }
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    try {
        return Run(argc, argv);
    } catch (const std::exception& e) {
        return Fail(e.what());
    }
}
