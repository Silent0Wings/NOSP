// Per-Instance View Bucket (idea 37), Stage 2 Item 8: all entrants on identical frames of the held-out scenes.
//
//   pivb_bench --scenes configs/scenes.json --buckets DIR --policy configs/policy.json --mode full|quick --out DIR
//
// Entrants (same local triangles, top-level tree, rays, frusta and counters; only the local tree a ray or frustum enters
// differs):
//   E0  one static SAH tree for all instances       gate baseline
//   E1  camera direction + hysteresis               gated entrant
//   E2  camera direction + keep cone                reported
//   E3  camera direction, nearest                   reported
//   E4  per-ray nearest                             reported, ray cost only
//   C1  best single variant for all instances       gated control
//   C2  random fixed variant per instance           reported control
//
// Trees are rebuilt from bucket.json and each score is checked against the stored value; nothing is searched here.
// Selection state is reset per path. Each sampled frame checks every entrant against the oracles: closest hit over all
// instances and triangles on sampled rays, culled sets against BruteForceIndex. Counted runs are single-threaded.
//
// Outputs in --out: bench.csv, bench.json, bench.md (deterministic), bench_timing.json (wall clock, not deterministic).
// Exit codes: 0 ok, 1 error, 2 bad arguments or a missing input, 5 oracle parity below 100 %.
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/pivb/PivbScene.hpp"
#include "nosp/pivb/SharedBucket.hpp"
#include "nosp/pivb/TwoLevelTrace.hpp"
#include "nosp/pivb/VariantSelector.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
#include <map>
#include <memory>
#include <sstream>
#include <string>
#include <vector>

namespace fs = std::filesystem;
using namespace nosp;
using namespace nosp::pivb;
using Clock = std::chrono::steady_clock;

namespace {

constexpr float kRayAspect = 1.0f;          // the labeler's constant
constexpr double kHitTolerance = 1e-5;      // relative: t goes through one float scale per instance
constexpr double kMaxUnitError = 1e-3;      // world rays must have a unit direction
constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();

int Fail(int code, const std::string& m) {
    std::fprintf(stderr, "pivb_bench: %s\n", m.c_str());
    return code;
}

// ---------------------------------------------------------------------------------------------
// Inputs
// ---------------------------------------------------------------------------------------------
struct Policy {
    float hysteresisDot = 0.0f;
    std::uint64_t randomSeed = 0;
    std::uint32_t frames = 0, gridM = 0, paritySampleEvery = 0, parityRaysPerFrame = 0;
    std::uint64_t instanceCount = 0;       // 0 = as the scene file says
    std::vector<PathKind> paths;
    std::vector<std::string> scenes;
};

bool ReadText(const fs::path& path, std::string& out) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    std::ostringstream s;
    s << in.rdbuf();
    out = s.str();
    return true;
}

bool LoadPolicy(const fs::path& path, const std::string& mode, Policy& p, std::string& err) {
    std::string text;
    if (!ReadText(path, text)) { err = "cannot read " + path.string(); return false; }
    try {
        const nlohmann::json j = nlohmann::json::parse(text);
        if (j.at("schema").get<std::string>() != "pivb-policy-v1") { err = "policy: unknown schema"; return false; }
        p.hysteresisDot = j.at("hysteresisDot").get<float>();
        p.randomSeed = j.at("randomSeed").get<std::uint64_t>();
        const nlohmann::json& m = j.at(mode);
        p.frames = m.at("frames").get<std::uint32_t>();
        p.gridM = m.at("gridM").get<std::uint32_t>();
        p.paritySampleEvery = m.at("paritySampleEvery").get<std::uint32_t>();
        p.parityRaysPerFrame = m.at("parityRaysPerFrame").get<std::uint32_t>();
        p.instanceCount = m.value("instanceCount", std::uint64_t(0));
        for (const nlohmann::json& name : m.at("paths")) {
            PathKind kind{};
            if (!ParsePathKind(name.get<std::string>(), kind)) { err = "policy: unknown path " + name.dump(); return false; }
            p.paths.push_back(kind);
        }
        p.scenes = m.at("scenes").get<std::vector<std::string>>();
    } catch (const std::exception& e) {
        err = std::string("policy: ") + e.what();
        return false;
    }
    if (p.frames == 0 || p.gridM < 16 || p.gridM > 128 || p.paritySampleEvery == 0 || p.parityRaysPerFrame == 0 ||
        p.paths.empty() || p.scenes.empty()) {
        err = "policy: frames, gridM in [16,128], parity sampling, paths and scenes are all required";
        return false;
    }
    return true;
}

// ---------------------------------------------------------------------------------------------
// Entrants and accumulators
// ---------------------------------------------------------------------------------------------
struct Entrant {
    const char* id;
    bool selects;            // has a per-instance choice (selection, flips, groups, histogram)
    SelectPolicy policy;
    RayVariantRule rule;
    bool useStatic;
    bool culls;              // E4 has no per-instance choice, so it is not scored on culling
};

constexpr std::array<Entrant, 7> kEntrants{{
    {"E0", false, SelectPolicy::Nearest, RayVariantRule::StaticTree, true, true},
    {"E1", true, SelectPolicy::Hysteresis, RayVariantRule::InstanceActive, false, true},
    {"E2", true, SelectPolicy::KeepCone, RayVariantRule::InstanceActive, false, true},
    {"E3", true, SelectPolicy::Nearest, RayVariantRule::InstanceActive, false, true},
    {"E4", false, SelectPolicy::Nearest, RayVariantRule::PerRay, false, false},
    {"C1", true, SelectPolicy::BestSingle, RayVariantRule::InstanceActive, false, true},
    {"C2", true, SelectPolicy::RandomFixed, RayVariantRule::InstanceActive, false, true},
}};

struct Acc {
    std::uint64_t frames = 0, rays = 0, hits = 0;
    double ray = 0, rayTop = 0, rayLocal = 0;
    std::uint64_t topNodeTests = 0, instanceBoxTests = 0, localBoxTests = 0, triTests = 0;
    double cull = 0, cullTop = 0, cullLocal = 0;
    std::uint64_t visibleInstances = 0, visibleTris = 0;
    std::uint64_t flips = 0, groups = 0;
    std::array<std::uint64_t, kVariantCount> histogram{};
    std::uint64_t rayParityN = 0, rayParityOk = 0, cullParityN = 0, cullParityOk = 0;
    double selectSeconds = 0;

    void Add(const Acc& o) {
        frames += o.frames; rays += o.rays; hits += o.hits;
        ray += o.ray; rayTop += o.rayTop; rayLocal += o.rayLocal;
        topNodeTests += o.topNodeTests; instanceBoxTests += o.instanceBoxTests;
        localBoxTests += o.localBoxTests; triTests += o.triTests;
        cull += o.cull; cullTop += o.cullTop; cullLocal += o.cullLocal;
        visibleInstances += o.visibleInstances; visibleTris += o.visibleTris;
        flips += o.flips; groups += o.groups;
        for (std::size_t k = 0; k < histogram.size(); ++k) histogram[k] += o.histogram[k];
        rayParityN += o.rayParityN; rayParityOk += o.rayParityOk;
        cullParityN += o.cullParityN; cullParityOk += o.cullParityOk;
        selectSeconds += o.selectSeconds;
    }
    [[nodiscard]] double PerFrame(double total) const noexcept { return frames ? total / double(frames) : kNaN; }
};

// ---------------------------------------------------------------------------------------------
// Oracle data of one sampled frame, shared by every entrant
// ---------------------------------------------------------------------------------------------
struct FrameOracle {
    std::uint32_t frame = 0;
    std::vector<std::uint32_t> rayIndex;
    std::vector<float> rayT;                  // brute-force closest t, < 0 = miss
    std::vector<std::size_t> topVisible;
    std::vector<std::size_t> localOffsets;    // localIds range of topVisible[i]
    std::vector<std::size_t> localIds;
};

bool SameAsOracle(std::span<const std::uint32_t> got, std::span<const std::size_t> expected) noexcept {
    if (got.size() != expected.size()) return false;
    for (std::size_t i = 0; i < got.size(); ++i) {
        if (got[i] != expected[i]) return false;
    }
    return true;
}

bool SameHit(float t, float oracle) noexcept {
    if (t < 0.0f || oracle < 0.0f) return t < 0.0f && oracle < 0.0f;
    return std::fabs(double(t) - double(oracle)) <= kHitTolerance * std::max(1.0, double(oracle));
}

// ---------------------------------------------------------------------------------------------
// One scene
// ---------------------------------------------------------------------------------------------
struct LoadedBucket {
    SharedBucket bucket;
    spatial::BruteForceIndex triOracle;
};

struct SceneResult {
    PivbSceneSpec spec;
    std::uint64_t instances = 0, triangles = 0;
    std::size_t bucketBytes = 0, oneTreeBytes = 0, instanceBytes = 0, topTreeBytes = 0;
    std::uint64_t oracleRayHits = 0;
    double wallSeconds = 0;
    std::array<Acc, kEntrants.size()> total{};
    std::array<std::array<Acc, kPathCount>, kEntrants.size()> perPath{};
    std::vector<PathKind> paths;
};

bool BenchScene(const PivbSceneSpec& spec, LoadedBucket& loaded, const Policy& policy, SceneResult& res, std::string& err) {
    const auto wall0 = Clock::now();
    const SharedBucket& bucket = loaded.bucket;
    std::vector<InstanceRef> instances;
    if (!MakeSceneInstances(spec, bucket, instances, err)) return false;
    TopLevel top;
    if (!BuildTopLevel(instances, top, err)) return false;
    TwoLevelScratch scratch;
    scratch.Reserve(top, bucket);
    if (!scratch.IsReservedFor(top, bucket)) { err = "scratch reservation failed"; return false; }
    VariantGroups groups;
    groups.Reserve(instances.size());
    SelectorConfig selector;
    selector.hysteresisDot = policy.hysteresisDot;

    spatial::BruteForceIndex instanceOracle;
    instanceOracle.Build(top.instanceBoxes);

    const BoundingBox bounds = SceneBounds(instances);
    const float diag = Vector3Length(Vector3Subtract(bounds.max, bounds.min));
    const float radius = PathRadius(bounds);
    const dsb::PoseSetConfig cullView;
    const std::uint32_t raysPerFrame = policy.gridM * policy.gridM;
    // Parity rays: the centres of a side x side block of the image. A plain stride over the flat grid would land in one
    // column whenever it is a multiple of gridM, and a column at the image edge misses everything, proving nothing.
    const auto paritySide = std::clamp(static_cast<std::uint32_t>(std::sqrt(double(policy.parityRaysPerFrame))), 1u, policy.gridM);
    std::vector<std::uint32_t> parityRays;
    for (std::uint32_t row = 0; row < paritySide; ++row) {
        for (std::uint32_t col = 0; col < paritySide; ++col) {
            parityRays.push_back((2 * row + 1) * policy.gridM / (2 * paritySide) * policy.gridM +
                                 (2 * col + 1) * policy.gridM / (2 * paritySide));
        }
    }
    const std::uint64_t seed = policy.randomSeed + spec.layoutSeed;

    res.spec = spec;
    res.paths = policy.paths;
    res.instances = instances.size();
    res.triangles = bucket.localTris.size();
    res.bucketBytes = bucket.PartitionBytes();
    res.oneTreeBytes = TreeBytes(bucket.staticTree);
    res.instanceBytes = sizeof(InstanceRef) * instances.size();
    res.topTreeBytes = TreeBytes(top.tree);

    std::vector<Camera3D> cameras;
    std::vector<Ray> rays, grid;
    std::vector<math::Frustum> frusta;
    std::vector<std::size_t> scratchIds;
    for (const PathKind path : policy.paths) {
        MakePathFrames(bounds, path, policy.frames, seed, cameras);

        // ---- identical frames for every entrant ----
        rays.clear();
        rays.reserve(std::size_t(policy.frames) * raysPerFrame);
        frusta.clear();
        for (std::uint32_t f = 0; f < policy.frames; ++f) {
            grid.clear();
            camera::ViewpointMetricProfiler::GenerateRayGrid(cameras[f], policy.gridM, kRayAspect, grid, 0);
            if (grid.size() != raysPerFrame) { err = "GenerateRayGrid produced an unexpected ray count"; return false; }
            for (const Ray& r : grid) {
                if (std::fabs(double(Vector3Length(r.direction)) - 1.0) > kMaxUnitError) {
                    err = "a world ray has no unit direction";
                    return false;
                }
            }
            rays.insert(rays.end(), grid.begin(), grid.end());
            frusta.push_back(dsb::MakeCullFrustum(cameras[f], f, 0.5f * diag, radius + diag, cullView));
        }

        // ---- oracles of the sampled frames ----
        std::vector<FrameOracle> oracles;
        for (std::uint32_t f = 0; f < policy.frames; f += policy.paritySampleEvery) {
            FrameOracle o;
            o.frame = f;
            const std::span<const Ray> frameRays(rays.data() + std::size_t(f) * raysPerFrame, raysPerFrame);
            for (const std::uint32_t r : parityRays) {
                const TwoLevelHit hit = BruteForceTwoLevel(instances, frameRays[r]);
                if (hit.t >= 0.0f) ++res.oracleRayHits;
                o.rayIndex.push_back(r);
                o.rayT.push_back(hit.t);
            }
            instanceOracle.Query(frusta[f], o.topVisible);
            o.localOffsets.push_back(0);
            for (const std::size_t id : o.topVisible) {
                scratchIds.clear();
                loaded.triOracle.Query(LocalFrustum(frusta[f], instances[id]), scratchIds);
                o.localIds.insert(o.localIds.end(), scratchIds.begin(), scratchIds.end());
                o.localOffsets.push_back(o.localIds.size());
            }
            oracles.push_back(std::move(o));
        }

        // ---- every entrant walks the same frames, state reset per path ----
        for (std::size_t e = 0; e < kEntrants.size(); ++e) {
            const Entrant& entrant = kEntrants[e];
            Acc& acc = res.perPath[e][static_cast<std::size_t>(path)];
            ResetSelection(instances);
            if (entrant.selects && entrant.policy == SelectPolicy::RandomFixed) AssignRandomFixed(instances, seed);
            std::size_t nextOracle = 0;
            for (std::uint32_t f = 0; f < policy.frames; ++f) {
                ++acc.frames;
                if (entrant.selects) {
                    SelectTelemetry telemetry;
                    const auto t0 = Clock::now();
                    SelectVariants(entrant.policy, cameras[f].position, selector, instances, telemetry);
                    GroupByVariant(instances, groups);
                    acc.selectSeconds += std::chrono::duration<double>(Clock::now() - t0).count();
                    acc.flips += telemetry.flips;
                    acc.groups += groups.nonEmpty;
                    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
                        acc.histogram[k] += groups.offsets[k + 1] - groups.offsets[k];
                    }
                }
                const std::span<const Ray> frameRays(rays.data() + std::size_t(f) * raysPerFrame, raysPerFrame);
                TwoLevelStats stats;
                for (const Ray& r : frameRays) {
                    const TwoLevelHit hit = TraceTwoLevel(top, instances, r, entrant.rule, scratch, stats);
                    if (hit.t >= 0.0f) ++acc.hits;
                }
                acc.rays += raysPerFrame;
                acc.ray += stats.Composite();
                acc.rayTop += stats.TopComposite();
                acc.rayLocal += stats.LocalComposite();
                acc.topNodeTests += stats.topNodeTests;
                acc.instanceBoxTests += stats.instanceBoxTests;
                acc.localBoxTests += stats.localBoxTests;
                acc.triTests += stats.triTests;

                spatial::CullStats cullTop, cullLocal;
                if (entrant.culls) {
                    CullTwoLevel(top, instances, frusta[f], entrant.useStatic, scratch, cullTop, cullLocal);
                    acc.cullTop += spatial::CompositeCullCost(cullTop);
                    acc.cullLocal += spatial::CompositeCullCost(cullLocal);
                    acc.cull += spatial::CompositeCullCost(cullTop) + spatial::CompositeCullCost(cullLocal);
                    acc.visibleInstances += cullTop.visible;
                    acc.visibleTris += cullLocal.visible;
                }

                // ---- oracle parity on sampled frames; its queries are never added to the counters ----
                if (nextOracle >= oracles.size() || oracles[nextOracle].frame != f) continue;
                const FrameOracle& o = oracles[nextOracle++];
                TwoLevelStats unused;
                for (std::size_t i = 0; i < o.rayIndex.size(); ++i) {
                    const TwoLevelHit hit = TraceTwoLevel(top, instances, frameRays[o.rayIndex[i]], entrant.rule, scratch, unused);
                    ++acc.rayParityN;
                    if (SameHit(hit.t, o.rayT[i])) ++acc.rayParityOk;
                }
                if (entrant.culls) {
                    const auto visibleCount = static_cast<std::size_t>(cullTop.visible);
                    ++acc.cullParityN;
                    if (SameAsOracle(std::span<const std::uint32_t>(scratch.visibleInstances.data(), visibleCount), o.topVisible)) {
                        ++acc.cullParityOk;
                    }
                    for (std::size_t i = 0; i < o.topVisible.size() && i < visibleCount; ++i) {
                        std::uint32_t count = 0;
                        CullOneInstance(instances[o.topVisible[i]], frusta[f], entrant.useStatic, scratch, count, nullptr);
                        ++acc.cullParityN;
                        const std::span<const std::size_t> expected(o.localIds.data() + o.localOffsets[i],
                                                                    o.localOffsets[i + 1] - o.localOffsets[i]);
                        if (SameAsOracle(std::span<const std::uint32_t>(scratch.visibleLocal.data(), count), expected)) {
                            ++acc.cullParityOk;
                        }
                    }
                }
            }
            res.total[e].Add(acc);
        }
    }
    res.wallSeconds = std::chrono::duration<double>(Clock::now() - wall0).count();
    return true;
}

// ---------------------------------------------------------------------------------------------
// Reports
// ---------------------------------------------------------------------------------------------
std::string Num(double v) {
    if (!std::isfinite(v)) return "";
    char buf[64];
    std::snprintf(buf, sizeof buf, "%.17g", v);
    return buf;
}

nlohmann::json NumJson(double v) {
    return std::isfinite(v) ? nlohmann::json(v) : nlohmann::json(nullptr);
}

void CsvRow(std::ostream& s, const SceneResult& r, const Entrant& e, const char* path, const Acc& a) {
    const double perInstanceFrame = double(a.frames) * double(r.instances);
    s << r.spec.id << ',' << r.spec.mesh << ',' << e.id << ',' << path << ',' << a.frames << ','
      << Num(a.PerFrame(a.ray)) << ',' << Num(a.PerFrame(a.rayTop)) << ',' << Num(a.PerFrame(a.rayLocal)) << ','
      << Num(e.culls ? a.PerFrame(a.cull) : kNaN) << ',' << Num(e.culls ? a.PerFrame(a.cullTop) : kNaN) << ','
      << Num(e.culls ? a.PerFrame(a.cullLocal) : kNaN) << ','
      << Num(e.selects ? double(a.flips) / perInstanceFrame : kNaN) << ','
      << Num(e.selects ? a.PerFrame(double(a.groups)) : kNaN) << ','
      << a.rayParityOk << ',' << a.rayParityN << ',' << a.cullParityOk << ',' << a.cullParityN << '\n';
}

bool WriteText(const fs::path& path, const std::string& text) {
    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    f << text;
    return bool(f);
}

bool WriteReports(const fs::path& out, const std::string& mode, const std::vector<SceneResult>& results) {
    std::ostringstream csv, md;
    csv << "scene,mesh,entrant,path,frames,c_ray,c_ray_top,c_ray_local,c_cull,c_cull_top,c_cull_local,"
           "flips_per_instance_frame,groups_per_frame,ray_parity_ok,ray_parity_n,cull_parity_ok,cull_parity_n\n";
    md << "# pivb_bench (" << mode << ")\n\n"
       << "| scene | entrant | C_ray | top level | local level | C_cull | flips per instance frame | groups per frame |\n"
       << "|---|---|---:|---:|---:|---:|---:|---:|\n";
    nlohmann::json scenes = nlohmann::json::array(), timing = nlohmann::json::array();
    std::uint64_t rayOk = 0, rayN = 0, cullOk = 0, cullN = 0;
    for (const SceneResult& r : results) {
        nlohmann::json entrants = nlohmann::json::array(), timingEntrants = nlohmann::json::array();
        for (std::size_t e = 0; e < kEntrants.size(); ++e) {
            const Entrant& ent = kEntrants[e];
            const Acc& a = r.total[e];
            for (const PathKind path : r.paths) {
                CsvRow(csv, r, ent, PathName(path), r.perPath[e][static_cast<std::size_t>(path)]);
            }
            CsvRow(csv, r, ent, "all", a);
            rayOk += a.rayParityOk; rayN += a.rayParityN; cullOk += a.cullParityOk; cullN += a.cullParityN;
            const double perInstanceFrame = double(a.frames) * double(r.instances);
            char row[256];
            std::snprintf(row, sizeof row, "| %s | %s | %.1f | %.1f | %.1f | %s | %s | %s |\n", r.spec.id.c_str(), ent.id,
                          a.PerFrame(a.ray), a.PerFrame(a.rayTop), a.PerFrame(a.rayLocal),
                          ent.culls ? Num(a.PerFrame(a.cull)).c_str() : "n/a",
                          ent.selects ? Num(double(a.flips) / perInstanceFrame).c_str() : "n/a",
                          ent.selects ? Num(a.PerFrame(double(a.groups))).c_str() : "n/a");
            md << row;
            nlohmann::json j;
            j["id"] = ent.id;
            j["c_ray"] = NumJson(a.PerFrame(a.ray));
            j["c_ray_top"] = NumJson(a.PerFrame(a.rayTop));
            j["c_ray_local"] = NumJson(a.PerFrame(a.rayLocal));
            j["c_cull"] = NumJson(ent.culls ? a.PerFrame(a.cull) : kNaN);
            j["c_cull_top"] = NumJson(ent.culls ? a.PerFrame(a.cullTop) : kNaN);
            j["c_cull_local"] = NumJson(ent.culls ? a.PerFrame(a.cullLocal) : kNaN);
            j["rays"] = a.rays;
            j["ray_hits"] = a.hits;
            j["top_node_tests"] = a.topNodeTests;
            j["instance_box_tests"] = a.instanceBoxTests;
            j["local_box_tests"] = a.localBoxTests;
            j["tri_tests"] = a.triTests;
            j["visible_instances_per_frame"] = NumJson(ent.culls ? a.PerFrame(double(a.visibleInstances)) : kNaN);
            j["visible_tris_per_frame"] = NumJson(ent.culls ? a.PerFrame(double(a.visibleTris)) : kNaN);
            j["flips_per_instance_frame"] = NumJson(ent.selects ? double(a.flips) / perInstanceFrame : kNaN);
            j["groups_per_frame"] = NumJson(ent.selects ? a.PerFrame(double(a.groups)) : kNaN);
            if (ent.selects) j["variant_histogram"] = a.histogram;
            entrants.push_back(std::move(j));
            nlohmann::json t;
            t["id"] = ent.id;
            t["select_ms_per_frame"] = NumJson(ent.selects ? 1000.0 * a.PerFrame(a.selectSeconds) : kNaN);
            timingEntrants.push_back(std::move(t));
        }
        nlohmann::json s;
        s["id"] = r.spec.id;
        s["mesh"] = r.spec.mesh;
        s["instances"] = r.instances;
        s["triangles"] = r.triangles;
        s["bucket_bytes"] = r.bucketBytes;
        s["one_tree_bytes"] = r.oneTreeBytes;
        s["n_times_one_tree_bytes"] = r.oneTreeBytes * r.instances;
        s["instance_bytes"] = r.instanceBytes;
        s["top_tree_bytes"] = r.topTreeBytes;
        s["oracle_ray_hits"] = r.oracleRayHits;
        s["entrants"] = std::move(entrants);
        scenes.push_back(std::move(s));
        nlohmann::json st;
        st["id"] = r.spec.id;
        st["wall_seconds"] = r.wallSeconds;
        st["entrants"] = std::move(timingEntrants);
        timing.push_back(std::move(st));
    }
    nlohmann::json bench;
    bench["schema"] = "pivb-bench-v1";
    bench["mode"] = mode;
    bench["scenes"] = std::move(scenes);
    bench["parity_total"] = {{"ray_ok", rayOk}, {"ray_n", rayN}, {"cull_ok", cullOk}, {"cull_n", cullN},
                             {"full", rayOk == rayN && cullOk == cullN}};
    nlohmann::json timed;
    timed["note"] = "wall clock, not deterministic; reported, never gated";
    timed["scenes"] = std::move(timing);
    return WriteText(out / "bench.csv", csv.str()) && WriteText(out / "bench.md", md.str()) &&
           WriteText(out / "bench.json", bench.dump(2) + "\n") &&
           WriteText(out / "bench_timing.json", timed.dump(2) + "\n");
}

// ---------------------------------------------------------------------------------------------
// Main
// ---------------------------------------------------------------------------------------------
int Run(int argc, char** argv) {
    std::map<std::string, std::string> kv;
    static const char* const kKnown[] = {"buckets", "mode", "out", "policy", "scenes"};
    for (int i = 1; i < argc; ++i) {
        const std::string k = argv[i];
        if (k.rfind("--", 0) != 0 || i + 1 >= argc) return Fail(2, "bad argument: " + k);
        const std::string key = k.substr(2);
        if (std::find(std::begin(kKnown), std::end(kKnown), key) == std::end(kKnown)) return Fail(2, "unknown flag: " + k);
        kv[key] = argv[++i];
    }
    for (const char* need : kKnown) {
        if (kv.count(need) == 0) return Fail(2, std::string("missing --") + need);
    }
    const std::string mode = kv["mode"];
    if (mode != "full" && mode != "quick") return Fail(2, "--mode must be full or quick");

    std::string err;
    Policy policy;
    if (!LoadPolicy(kv["policy"], mode, policy, err)) return Fail(2, err);
    std::vector<PivbSceneSpec> all;
    if (!LoadPivbScenes(kv["scenes"], all, err)) return Fail(2, err);
    std::vector<PivbSceneSpec> selected;
    for (const std::string& id : policy.scenes) {
        const auto it = std::find_if(all.begin(), all.end(), [&](const PivbSceneSpec& s) { return s.id == id; });
        if (it == all.end()) return Fail(2, "policy names an unknown scene " + id);
        selected.push_back(*it);
        if (policy.instanceCount != 0) selected.back().instanceCount = policy.instanceCount;
    }

    // ---- one bucket per mesh, rebuilt from its params; every scene shares it ----
    std::map<std::string, std::unique_ptr<LoadedBucket>> buckets;
    for (const PivbSceneSpec& spec : selected) {
        if (buckets.count(spec.mesh)) continue;
        const fs::path file = fs::path(kv["buckets"]) / spec.mesh / "bucket.json";
        std::string text;
        if (!ReadText(file, text)) return Fail(2, "missing " + file.string());
        BucketParamsFile params;
        if (!ParseBucketJson(text, params, err)) return Fail(1, err);
        if (params.meshSha256 != spec.sha256) return Fail(1, file.string() + " was built from another mesh");
        render::MeshData mesh;
        if (!LoadPivbMesh(spec.path, spec.sha256, mesh, err)) return Fail(2, err);
        auto loaded = std::make_unique<LoadedBucket>();
        if (!RebuildBucketFromParams(mesh.triangles, params, loaded->bucket, err)) return Fail(1, spec.mesh + ": " + err);
        loaded->triOracle.Build(loaded->bucket.localTriBoxes);
        buckets[spec.mesh] = std::move(loaded);
    }

    std::vector<SceneResult> results;
    results.reserve(selected.size());
    for (const PivbSceneSpec& spec : selected) {
        results.emplace_back();
        if (!BenchScene(spec, *buckets[spec.mesh], policy, results.back(), err)) return Fail(1, spec.id + ": " + err);
        std::fprintf(stderr, "[pivb_bench] %s done (%.1f s)\n", spec.id.c_str(), results.back().wallSeconds);
    }

    const fs::path out = kv["out"];
    std::error_code ec;
    fs::create_directories(out, ec);
    if (!WriteReports(out, mode, results)) return Fail(1, "cannot write reports in " + out.string());

    std::uint64_t missed = 0;
    for (const SceneResult& r : results) {
        for (const Acc& a : r.total) missed += (a.rayParityN - a.rayParityOk) + (a.cullParityN - a.cullParityOk);
    }
    if (missed != 0) return Fail(5, "oracle parity below 100 %: " + std::to_string(missed) + " misses (see bench.json)");
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    try {
        return Run(argc, argv);
    } catch (const std::exception& e) {
        return Fail(1, e.what());
    }
}
