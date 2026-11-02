#pragma once
// Directional Scene Buckets (idea 34), Stage 2 Items 5-7: collection search, procedural variants, Gate 0.
// Header-only on purpose (no change to the dsb_core source list); used by tools/dsb_collect.cpp and tests.
//
// Search order (plan Item 5, coordinate search, 15 + 57 = 72 candidates per (scene, face)):
//   Stage A : rootMode = Sah x alpha steps x leaf steps                       (5 x 3 = 15)
//   Stage B : at Stage A's best (alpha, leaf) (lowest ray composite, ties -> lowest id),
//             rootMode in {ForceX, ForceY, ForceZ} x root-t steps             (3 x 19 = 57)
//   Winner  : lowest rayComposite over all searched, refused excluded, ties -> lowest candidate id.
//   Tie set : every non-refused candidate within 0.1 % of the winner (plan default D2: ray objective only).
// Searched rows are stored sorted by candidate id, so the file order is independent of evaluation order.
#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/dsb/DirectionalTreeBuilder.hpp"
#include "nosp/dsb/DsbDatasetFile.hpp"
#include "nosp/dsb/DsbScene.hpp"
#include "nosp/dsb/DsbScorer.hpp"
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/dsb/SceneDescriptor.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <functional>
#include <limits>
#include <mutex>
#include <random>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

namespace nosp::dsb {

// ---------------------------------------------------------------------------------------------
// Search
// ---------------------------------------------------------------------------------------------
struct SearchSpace {
    std::vector<std::uint8_t> alphaIdx{0, 1, 2, 3, 4};
    std::vector<std::uint8_t> leafIdx{0, 1, 2};
    std::vector<std::uint32_t> tSteps;   // indices into the 19 root-t steps (default: all)
    SearchSpace() {
        for (std::uint32_t s = 0; s < kRootTSteps; ++s) tSteps.push_back(s);
    }
};

inline constexpr double kTieFraction = 0.001;   // 0.1 %
inline constexpr double kRefusedCost = std::numeric_limits<double>::infinity();

/// Cost callback: build candidate `id` (via FromCandidateIndex) and score it. A refused build
/// returns refused = 1 (costs are then ignored / stored as +inf).
using CandidateEval = std::function<DsbCandidateCost(std::uint32_t id)>;

struct FaceSearchResult {
    std::vector<DsbCandidateCost> searched;   // sorted by candidateId, unique
    std::uint32_t winner = 0;
    std::vector<std::uint32_t> ties;          // ascending id
};

[[nodiscard]] inline std::uint32_t SahCandidateId(std::uint8_t alphaIdx, std::uint8_t leafIdx) noexcept {
    DirectionalBuildParams p;
    p.rootMode = RootMode::Sah;
    p.alphaIdx = alphaIdx;
    p.leafIdx = leafIdx;
    return CandidateIndex(p);
}

[[nodiscard]] inline std::uint32_t ForcedCandidateId(RootMode m, std::uint32_t tStep, std::uint8_t alphaIdx,
                                                     std::uint8_t leafIdx) noexcept {
    DirectionalBuildParams p;
    p.rootMode = m;
    p.rootT = 0.1f + 0.8f * float(tStep) / float(kRootTSteps - 1);
    p.alphaIdx = alphaIdx;
    p.leafIdx = leafIdx;
    return CandidateIndex(p);
}

/// Every candidate id the two-stage search would visit, given Stage A's best (alpha, leaf).
[[nodiscard]] inline std::vector<std::uint32_t> StageBIds(const SearchSpace& sp, std::uint8_t alpha, std::uint8_t leaf) {
    std::vector<std::uint32_t> ids;
    for (int m = 1; m <= 3; ++m)
        for (std::uint32_t s : sp.tSteps) ids.push_back(ForcedCandidateId(RootMode(m), s, alpha, leaf));
    return ids;
}

[[nodiscard]] inline bool SearchFace(const SearchSpace& sp, const CandidateEval& eval, FaceSearchResult& out,
                                     std::string& err) {
    out = FaceSearchResult{};
    if (sp.alphaIdx.empty() || sp.leafIdx.empty()) { err = "SearchFace: empty Stage A space"; return false; }
    auto run = [&](std::uint32_t id) {
        DsbCandidateCost c = eval(id);
        c.candidateId = id;
        if (c.refused || !std::isfinite(c.rayComposite)) {
            c.refused = 1;
            c.rayComposite = kRefusedCost;
            c.cullTests = kRefusedCost;
        }
        out.searched.push_back(c);
        return c;
    };
    // Stage A.
    bool haveA = false;
    double bestA = 0;
    std::uint32_t bestAId = 0;
    std::uint8_t bestAlpha = 0, bestLeaf = 0;
    std::vector<std::pair<std::uint32_t, std::pair<std::uint8_t, std::uint8_t>>> aList;
    for (std::uint8_t a : sp.alphaIdx)
        for (std::uint8_t l : sp.leafIdx) aList.push_back({SahCandidateId(a, l), {a, l}});
    std::sort(aList.begin(), aList.end());   // evaluate in id order so ties resolve to the lowest id
    for (const auto& [id, al] : aList) {
        const DsbCandidateCost c = run(id);
        if (c.refused) continue;
        if (!haveA || c.rayComposite < bestA) {
            haveA = true; bestA = c.rayComposite; bestAId = id; bestAlpha = al.first; bestLeaf = al.second;
        }
    }
    (void)bestAId;
    if (!haveA) { err = "SearchFace: every Stage A candidate was refused"; return false; }
    // Stage B.
    for (std::uint32_t id : StageBIds(sp, bestAlpha, bestLeaf)) run(id);

    std::sort(out.searched.begin(), out.searched.end(),
              [](const DsbCandidateCost& a, const DsbCandidateCost& b) { return a.candidateId < b.candidateId; });
    out.searched.erase(std::unique(out.searched.begin(), out.searched.end(),
                                   [](const DsbCandidateCost& a, const DsbCandidateCost& b) {
                                       return a.candidateId == b.candidateId;
                                   }),
                       out.searched.end());
    bool have = false;
    double best = 0;
    for (const DsbCandidateCost& c : out.searched) {
        if (c.refused) continue;
        if (!have || c.rayComposite < best) { have = true; best = c.rayComposite; out.winner = c.candidateId; }
    }
    if (!have) { err = "SearchFace: no non-refused candidate"; return false; }
    for (const DsbCandidateCost& c : out.searched)
        if (!c.refused && c.rayComposite <= best * (1.0 + kTieFraction)) out.ties.push_back(c.candidateId);
    return true;
}

// ---------------------------------------------------------------------------------------------
// Collection of one scene / many scenes
// ---------------------------------------------------------------------------------------------
struct CollectOptions {
    PoseSetConfig labelPose;                 // P_L : D1 default 256 directions x 3 radii, M = 32, seed 1001
    PoseSetConfig evalPose;                  // P_E : D1 default 1024 directions x 3 radii, M = 64, seed 2002
    bool searchOnEval = false;               // --pose-set eval: search on P_E instead of P_L
    bool evalRows = false;                   // append "<id>@E" rows (winner built on P_L rays, scored on P_E)
    SearchSpace space;
    std::uint32_t faceMask = 0x3F;
    CollectOptions() {
        labelPose.directions = 256; labelPose.gridM = 32; labelPose.seed = 1001;
        evalPose.directions = 1024; evalPose.gridM = 64; evalPose.seed = 2002;
    }
};

/// Smoke: tiny pose sets, 12 candidates, faces +X and +Z.
[[nodiscard]] inline CollectOptions SmokeOptions() {
    CollectOptions o;
    o.labelPose.directions = 64; o.labelPose.gridM = 16; o.labelPose.relaxSteps = 10;
    o.evalPose.directions = 64;  o.evalPose.gridM = 16;  o.evalPose.relaxSteps = 10;
    o.space.alphaIdx = {0, 2, 4};
    o.space.leafIdx = {1};
    o.space.tSteps = {3, 9, 15};
    o.faceMask = (1u << 0) | (1u << 4);
    o.evalRows = true;
    return o;
}

inline void SetSceneId(char (&dst)[16], const std::string& id, const char* suffix = "") {
    std::snprintf(dst, sizeof dst, "%.*s%s", int(15 - std::char_traits<char>::length(suffix)), id.c_str(), suffix);
}

[[nodiscard]] inline bool CollectScene(const DsbSceneSpec& spec, const std::filesystem::path& repoRoot,
                                       const CollectOptions& opt, std::vector<DsbRow>& rows, std::string& err) {
    rows.clear();
    DsbScene scene;
    if (!AssembleScene(spec, repoRoot, scene, err)) return false;
    spatial::BuildArena arena;
    const spatial::BuildConfig base{};
    spatial::FlatBVH staticTree = spatial::SplitConstrainedBuilder::BuildDefaultSAH(scene.tris, base, arena);
    const PoseSetConfig& searchPose = opt.searchOnEval ? opt.evalPose : opt.labelPose;
    std::array<FaceWorkload, kFaceCount> wl;
    if (!BuildFaceWorkloads(scene, searchPose, wl, err)) { err = spec.id + ": " + err; return false; }

    DsbScratch scratch;
    spatial::FlatBVH tree;
    std::vector<DsbRow> mainRows;
    std::vector<DirectionalBuildParams> winners(kFaceCount);
    for (std::uint32_t f = 0; f < kFaceCount; ++f) {
        if (!(opt.faceMask & (1u << f))) continue;
        DsbRow row;
        SetSceneId(row.sceneId, spec.id);
        row.face = std::uint8_t(f);
        row.sceneHash = scene.sceneHash;
        SceneDescriptor d{};
        if (!ComputeSceneDescriptor(scene, staticTree, std::uint8_t(f), d, err)) { err = spec.id + ": " + err; return false; }
        row.descriptor = d;
        const FaceScore st = ScoreFace(staticTree, scene.tris, wl[f], scratch);
        row.staticRay = st.rayComposite;
        row.staticCull = st.cullTests;
        const FaceWorkload& w = wl[f];
        const CandidateEval eval = [&](std::uint32_t id) {
            DsbCandidateCost c;
            c.candidateId = id;
            DirectionalBuildStats stats;
            std::string berr;
            const bool ok = DirectionalTreeBuilder::Build(scene.tris, w.rays, FromCandidateIndex(id), base, arena,
                                                          tree, berr, &stats);
            if (!ok || stats.forcedRootRefused) { c.refused = 1; return c; }
            const FaceScore s = ScoreFace(tree, scene.tris, w, scratch);
            c.rayComposite = s.rayComposite;
            c.cullTests = s.cullTests;
            return c;
        };
        FaceSearchResult res;
        if (!SearchFace(opt.space, eval, res, err)) { err = spec.id + " face " + std::to_string(f) + ": " + err; return false; }
        row.searched = std::move(res.searched);
        row.winnerCandidate = res.winner;
        row.tieIds = std::move(res.ties);
        winners[f] = FromCandidateIndex(res.winner);
        mainRows.push_back(std::move(row));
    }
    rows = std::move(mainRows);

    if (opt.evalRows && !opt.searchOnEval) {
        // "<id>@E" rows: searched[0] = static baseline on P_E, searched[1] = P_L winner (built on P_L face rays)
        // scored on P_E. winnerCandidate = the winner id; staticRay/staticCull = static on P_E. Read by Gate 0.
        std::array<FaceWorkload, kFaceCount> ev;
        if (!BuildFaceWorkloads(scene, opt.evalPose, ev, err)) { err = spec.id + " (eval): " + err; return false; }
        const std::size_t nMain = rows.size();
        for (std::size_t i = 0; i < nMain; ++i) {
            const DsbRow& m = rows[i];
            const std::uint32_t f = m.face;
            DsbRow row;
            SetSceneId(row.sceneId, spec.id, "@E");
            row.face = m.face;
            row.sceneHash = scene.sceneHash;
            row.descriptor = m.descriptor;
            const FaceScore st = ScoreFace(staticTree, scene.tris, ev[f], scratch);
            row.staticRay = st.rayComposite;
            row.staticCull = st.cullTests;
            DirectionalBuildStats stats;
            std::string berr;
            if (!DirectionalTreeBuilder::Build(scene.tris, wl[f].rays, winners[f], base, arena, tree, berr, &stats) ||
                stats.forcedRootRefused) {
                err = spec.id + ": winner rebuild refused"; return false;
            }
            const FaceScore ws = ScoreFace(tree, scene.tris, ev[f], scratch);
            DirectionalBuildParams sp;
            sp.leafIdx = 1;
            row.searched.push_back({CandidateIndex(sp), st.rayComposite, st.cullTests, 0});
            row.searched.push_back({m.winnerCandidate, ws.rayComposite, ws.cullTests, 0});
            row.winnerCandidate = m.winnerCandidate;
            row.tieIds = {m.winnerCandidate};
            rows.push_back(std::move(row));
        }
    }
    return true;
}

/// Parallel over scenes; output order is the scene order regardless of thread count.
[[nodiscard]] inline bool CollectAll(const std::vector<DsbSceneSpec>& specs, const std::filesystem::path& repoRoot,
                                     const CollectOptions& opt, unsigned threads, std::vector<DsbRow>& rows,
                                     std::string& err, bool verbose = false) {
    rows.clear();
    std::vector<std::vector<DsbRow>> per(specs.size());
    std::vector<std::string> errs(specs.size());
    std::atomic<std::size_t> next{0};
    std::atomic<bool> failed{false};
    std::mutex logMu;
    const unsigned nt = std::max(1u, std::min<unsigned>(threads, unsigned(std::max<std::size_t>(1, specs.size()))));
    auto worker = [&] {
        for (;;) {
            const std::size_t i = next.fetch_add(1);
            if (i >= specs.size() || failed.load()) return;
            std::string e;
            if (!CollectScene(specs[i], repoRoot, opt, per[i], e)) {
                errs[i] = e;
                failed = true;
                return;
            }
            if (verbose) {
                std::lock_guard<std::mutex> lk(logMu);
                std::fprintf(stderr, "[dsb_collect] %zu/%zu %s done\n", i + 1, specs.size(), specs[i].id.c_str());
            }
        }
    };
    std::vector<std::thread> pool;
    for (unsigned t = 1; t < nt; ++t) pool.emplace_back(worker);
    worker();
    for (auto& t : pool) t.join();
    for (std::size_t i = 0; i < specs.size(); ++i)
        if (!errs[i].empty()) { err = errs[i]; return false; }
    for (auto& v : per)
        for (auto& r : v) rows.push_back(std::move(r));
    return true;
}

[[nodiscard]] inline std::array<std::uint8_t, 32> HashText(const std::string& text) {
    const std::string hex = spatial::ComputeSha256Hex(
        std::span<const std::uint8_t>(reinterpret_cast<const std::uint8_t*>(text.data()), text.size()));
    std::array<std::uint8_t, 32> out{};
    for (std::size_t i = 0; i < 32 && 2 * i + 1 < hex.size(); ++i)
        out[i] = std::uint8_t(std::stoi(hex.substr(2 * i, 2), nullptr, 16));
    return out;
}

[[nodiscard]] inline std::string ConfigText(const CollectOptions& o, const std::string& split) {
    std::ostringstream s;
    s << "dsb-collect-v1;split=" << split << ";searchOnEval=" << o.searchOnEval << ";evalRows=" << o.evalRows
      << ";faceMask=" << o.faceMask;
    auto pose = [&](const char* n, const PoseSetConfig& p) {
        s << ";" << n << "=" << p.directions << "x" << p.radiusScale[0] << "," << p.radiusScale[1] << ","
          << p.radiusScale[2] << ",relax" << p.relaxSteps << ",seed" << p.seed << ",M" << p.gridM
          << ",cullFovy" << p.cullFovyScale << ",cullPan" << p.cullPanFrac;
    };
    pose("PL", o.labelPose);
    pose("PE", o.evalPose);
    s << ";alpha=";
    for (auto a : o.space.alphaIdx) s << int(a) << ",";
    s << ";leaf=";
    for (auto l : o.space.leafIdx) s << int(l) << ",";
    s << ";t=";
    for (auto t : o.space.tSteps) s << t << ",";
    return s.str();
}

// ---------------------------------------------------------------------------------------------
// Gate 0 (plan Stage 2 Item 7): nothing to learn
// ---------------------------------------------------------------------------------------------
struct Gate0Result {
    double pooledImprovement = 0;      // 1 - sum(direct P_E ray) / sum(static P_E ray) over the rows used
    double meanRowImprovement = 0;     // reported only: mean over rows of (1 - direct / static)
    std::size_t rows = 0;
    bool nothingToLearn = false;
    double threshold = 0.05;
    std::vector<std::pair<std::string, double>> perScene;   // scene id -> pooled improvement of its faces
};

[[nodiscard]] inline bool IsTrainBenchmarkEvalRow(const std::string& id) {
    // "S01@E" .. "S07@E"
    return id.size() == 5 && id[0] == 'S' && id[1] == '0' && id[2] >= '1' && id[2] <= '7' && id.compare(3, 2, "@E") == 0;
}

[[nodiscard]] inline bool EvaluateGate0(const DsbDataset& ds, double threshold, Gate0Result& out, std::string& err) {
    out = Gate0Result{};
    out.threshold = threshold;
    double sumS = 0, sumD = 0, sumRel = 0;
    std::vector<std::pair<std::string, std::pair<double, double>>> sc;   // id -> (static, direct)
    for (const DsbRow& r : ds.rows) {
        const std::string id(r.sceneId, strnlen(r.sceneId, sizeof r.sceneId));
        if (!IsTrainBenchmarkEvalRow(id)) continue;
        if (r.searched.size() < 2 || !(r.staticRay > 0) || !std::isfinite(r.staticRay)) {
            err = "gate0: malformed eval row for " + id; return false;
        }
        const double d = r.searched[1].rayComposite;
        if (!std::isfinite(d)) { err = "gate0: non-finite direct cost for " + id; return false; }
        sumS += r.staticRay; sumD += d; sumRel += 1.0 - d / r.staticRay;
        ++out.rows;
        auto it = std::find_if(sc.begin(), sc.end(), [&](const auto& p) { return p.first == id; });
        if (it == sc.end()) { sc.push_back({id, {r.staticRay, d}}); }
        else { it->second.first += r.staticRay; it->second.second += d; }
    }
    if (out.rows == 0) { err = "gate0: no S01..S07 '@E' eval rows (was the file collected with --split benchmark?)"; return false; }
    out.pooledImprovement = 1.0 - sumD / sumS;
    out.meanRowImprovement = sumRel / double(out.rows);
    for (const auto& p : sc) out.perScene.push_back({p.first, 1.0 - p.second.second / p.second.first});
    out.nothingToLearn = out.pooledImprovement < threshold;
    return true;
}

[[nodiscard]] inline bool WriteGate0Json(const std::filesystem::path& path, const Gate0Result& g, std::string& err) {
    nlohmann::json j;
    j["schema"] = "dsb-gate0-v1";
    j["verdict"] = g.nothingToLearn ? "NOTHING TO LEARN" : "PASS";
    j["pooled_improvement"] = g.pooledImprovement;
    j["mean_row_improvement"] = g.meanRowImprovement;
    j["threshold"] = g.threshold;
    j["rows"] = g.rows;
    j["definition"] = "1 - sum(direct-optimized P_E ray composite) / sum(static SAH P_E ray composite) over S01..S07 x 6 faces";
    nlohmann::json per = nlohmann::json::object();
    for (const auto& p : g.perScene) per[p.first] = p.second;
    j["per_scene"] = per;
    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    if (!f) { err = "cannot write " + path.string(); return false; }
    f << j.dump(2) << "\n";
    return bool(f);
}

// ---------------------------------------------------------------------------------------------
// Procedural training variants (plan Item 6)
// ---------------------------------------------------------------------------------------------
// Scheme: base number b from the id "S<bb>" (S03 -> 3). Variant v in 1..16 draws from ONE
// std::mt19937_64 seeded  b * 1,000,003 + v  (max 7 * 1,000,003 + 16 = 7,000,037 < 9,000,000, the held-out
// floor). Raw 64-bit words map to U[0,1) as (w >> 11) * 2^-53 (no std:: distributions). Draw order:
//   u1,u2,u3  Shoemake quaternion (x = sqrt(1-u1) sin 2pi u2, y = sqrt(1-u1) cos 2pi u2,
//                                  z = sqrt(u1) sin 2pi u3,   w = sqrt(u1) cos 2pi u3); composed q * base.rotation
//   u4        instance-count factor 0.75 + 0.5 u4   (every part: max(1, round(count * f)); shrunk x0.9 until the
//                                                    scene fits the triangle budget)
//   u5        extent factor         0.8 + 0.4 u5    (every part)
//   u6,u7,u8  per-axis scale        0.8 + 0.45 u    (x, y, z; multiplied into the base scale)
// Layout seed of part p = 10,000 * b + v + 1,000 * p (b <= 7, v <= 16: always < 100,000).
// v = 0 is the base scene itself (id unchanged). Variant ids are "V<bb>_<vv>".
inline constexpr std::uint64_t kHeldOutSeedFloor = 9'000'000;

struct VariantDraw {
    Quaternion q{0, 0, 0, 1};
    double instFactor = 1, extentFactor = 1;
    Vector3 scale{1, 1, 1};
    std::uint64_t rngSeed = 0;
};

[[nodiscard]] inline std::uint64_t VariantRngSeed(int base, int v) noexcept {
    return std::uint64_t(base) * 1'000'003ull + std::uint64_t(v);
}
[[nodiscard]] inline std::uint64_t VariantLayoutSeed(int base, int v, std::size_t part) noexcept {
    return 10'000ull * std::uint64_t(base) + std::uint64_t(v) + 1'000ull * part;
}

[[nodiscard]] inline VariantDraw DrawVariant(int base, int v) {
    VariantDraw d;
    d.rngSeed = VariantRngSeed(base, v);
    std::mt19937_64 rng(d.rngSeed);
    auto u = [&] { return double(rng() >> 11) * (1.0 / 9007199254740992.0); };
    const double u1 = u(), u2 = u(), u3 = u();
    const double tau = 6.283185307179586;
    d.q = {float(std::sqrt(1 - u1) * std::sin(tau * u2)), float(std::sqrt(1 - u1) * std::cos(tau * u2)),
           float(std::sqrt(u1) * std::sin(tau * u3)), float(std::sqrt(u1) * std::cos(tau * u3))};
    d.instFactor = 0.75 + 0.5 * u();
    d.extentFactor = 0.8 + 0.4 * u();
    d.scale = {float(0.8 + 0.45 * u()), float(0.8 + 0.45 * u()), float(0.8 + 0.45 * u())};
    return d;
}

[[nodiscard]] inline Quaternion QuatMul(const Quaternion& a, const Quaternion& b) noexcept {
    return {a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y, a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
            a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w, a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z};
}

[[nodiscard]] inline int BaseNumberOf(const std::string& id) {
    int n = 0;
    for (char c : id)
        if (c >= '0' && c <= '9') n = n * 10 + (c - '0');
    return n;
}

/// instShrink multiplies the instance factor (budget fitting).
[[nodiscard]] inline DsbSceneSpec ApplyVariant(const DsbSceneSpec& base, int baseNum, int v, double instShrink = 1.0) {
    DsbSceneSpec s = base;
    if (v == 0) return s;
    const VariantDraw d = DrawVariant(baseNum, v);
    char id[16];
    std::snprintf(id, sizeof id, "V%02d_%02d", baseNum, v);
    s.id = id;
    s.rotation = QuatMul(d.q, base.rotation);
    s.scale = {base.scale.x * d.scale.x, base.scale.y * d.scale.y, base.scale.z * d.scale.z};
    for (std::size_t p = 0; p < s.parts.size(); ++p) {
        DsbMeshPart& part = s.parts[p];
        const double c = std::round(double(base.parts[p].instanceCount) * d.instFactor * instShrink);
        part.instanceCount = std::uint64_t(std::max(1.0, c));
        part.extent = float(double(base.parts[p].extent) * d.extentFactor);
        part.layoutSeed = VariantLayoutSeed(baseNum, v, p);
    }
    return s;
}

} // namespace nosp::dsb
