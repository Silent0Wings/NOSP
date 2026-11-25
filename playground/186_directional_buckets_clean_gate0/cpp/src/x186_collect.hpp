#pragma once
// Idea 186: the arms, scoring, timing, CSV and gate-file writing. Idea 34's SearchFace (cpp/include/nosp/dsb/
// DsbCollect.hpp) is called unchanged. Its callback builds on P_B and returns the P_S score (see SearchArmFace).
#include "x186_builder.hpp"
#include "x186_poses.hpp"

#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/dsb/DsbCollect.hpp"
#include "nosp/dsb/DsbDatasetFile.hpp"
#include "nosp/dsb/DsbScene.hpp"
#include "nosp/dsb/DsbScorer.hpp"
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <limits>
#include <map>
#include <mutex>
#include <span>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

namespace nosp::x186 {

// Pose seeds and sizes (the flow's configs/gate.json repeats them; a test checks the two agree).
inline constexpr std::uint32_t kSeedBuild = 1001;    // P_B: idea 34's P_L (made by dsb::BuildFaceWorkloads)
inline constexpr std::uint32_t kSeedSelect = 3003;   // P_S: new, made by BuildFaceWorkloadsOffset
inline constexpr std::uint32_t kSeedScore = 2002;    // P_E: idea 34's P_E (made by dsb::BuildFaceWorkloads)
inline constexpr std::uint32_t kDirsFull = 256, kGridFull = 32;     // P_B and P_S
inline constexpr std::uint32_t kDirsScore = 1024, kGridScore = 64;  // P_E
inline constexpr std::uint32_t kDirsQuick = 64, kGridQuick = 16;    // --quick, all three sets
inline constexpr float kAzimuthOffsetS = 17.5f;                     // P_S only; P_B and P_E use offset 0
inline constexpr std::uint32_t kParityStride = 97;                  // every 97th P_E ray is checked
inline constexpr std::array<std::uint16_t, 3> kCLeafChoices{2, 4, 8};   // C_LEAF candidates, in order
inline constexpr std::uint32_t kStageACount = 15;                    // SAH candidate ids 0..14 (alpha x leaf)

enum class Arm { G, R1, R2, C_LEAF, C_ALL };

[[nodiscard]] inline const char* ArmName(Arm a) noexcept {
    switch (a) {
        case Arm::G: return "G";
        case Arm::R1: return "R1";
        case Arm::R2: return "R2";
        case Arm::C_LEAF: return "C_LEAF";
        case Arm::C_ALL: return "C_ALL";
    }
    return "?";
}

[[nodiscard]] inline bool ParseArm(const std::string& s, Arm& out) noexcept {
    if (s == "G") out = Arm::G;
    else if (s == "R1") out = Arm::R1;
    else if (s == "R2") out = Arm::R2;
    else if (s == "C_LEAF") out = Arm::C_LEAF;
    else if (s == "C_ALL") out = Arm::C_ALL;
    else return false;
    return true;
}

/// Builder rule of each searching arm. C_ALL also builds with the G rule.
[[nodiscard]] inline ColdRule RuleOf(Arm a) noexcept {
    if (a == Arm::R1) return kOldRule;
    if (a == Arm::R2) return kRule16;
    return kCleanRule;
}

struct PoseSets {
    dsb::PoseSetConfig B, S, E;
};

[[nodiscard]] inline PoseSets MakePoseSets(bool quick) {
    PoseSets p;
    const std::uint32_t d = quick ? kDirsQuick : kDirsFull;
    const std::uint32_t m = quick ? kGridQuick : kGridFull;
    p.B.directions = d; p.B.gridM = m; p.B.seed = kSeedBuild;
    p.S.directions = d; p.S.gridM = m; p.S.seed = kSeedSelect;
    p.E.directions = quick ? kDirsQuick : kDirsScore;
    p.E.gridM = quick ? kGridQuick : kGridScore;
    p.E.seed = kSeedScore;
    return p;
}

// ---- timing (wall clock per part; reported, never gated) -------------------------------------------------------
using Clock = std::chrono::steady_clock;
[[nodiscard]] inline double SecondsSince(Clock::time_point t0) noexcept {
    return std::chrono::duration<double>(Clock::now() - t0).count();
}

struct PartTimes {
    struct Entry {
        double seconds = 0.0;
        std::uint64_t calls = 0;
    };
    std::map<std::string, Entry> parts;
    void Add(const std::string& key, double seconds, std::uint64_t calls = 1) {
        Entry& e = parts[key];
        e.seconds += seconds;
        e.calls += calls;
    }
};

namespace part {
inline const std::string kAssembly = "scene assembly";
inline const std::string kPoseB = "pose generation P_B";
inline const std::string kPoseS = "pose generation P_S";
inline const std::string kPoseE = "pose generation P_E";
inline const std::string kStaticBuild = "static build";
inline const std::string kStaticScore = "static scoring";
inline const std::string kCandBuild = "candidate tree builds";
inline const std::string kCandScoreS = "candidate scoring on P_S";
inline const std::string kWinnerBuild = "winner rebuild";
inline const std::string kFinalBS = "final scoring on P_B and P_S";
inline const std::string kFinalE = "final scoring on P_E";
inline const std::string kParity = "parity check";
} // namespace part

struct ArmRow {
    std::string scene;
    int face = 0;
    std::uint32_t winner = 0;   // candidate id (G, R1, R2, C_ALL); leaf size (C_LEAF)
    std::uint32_t ties = 0;
    double staticPB = 0, armPB = 0;
    double staticPS = 0, armPS = 0;
    double staticPE = 0, armPE = 0;
    double staticPECull = 0, armPECull = 0;
};

struct SceneOut {
    std::vector<ArmRow> rows;
    std::vector<dsb::DsbRow> gate;   // arm G only: one main row and one "<id>@E" row per face
    PartTimes times;
    std::uint64_t parityRays = 0, parityHits = 0, parityBad = 0;
};

/// Search for one face: SearchFace (idea 34, unchanged) with a callback that builds on the P_B rays and returns the
/// P_S score. `buildSources` (optional) records the ray buffer each build used; `tm` (optional) collects timing.
[[nodiscard]] inline bool SearchArmFace(const dsb::DsbScene& scene, const dsb::FaceWorkload& wB,
                                        const dsb::FaceWorkload& wS, const ColdRule& rule,
                                        const spatial::BuildConfig& base, spatial::BuildArena& arena,
                                        dsb::DsbScratch& scratch, dsb::FaceSearchResult& res, std::string& err,
                                        std::vector<const void*>* buildSources = nullptr,
                                        PartTimes* tm = nullptr) {
    spatial::FlatBVH tree;
    const dsb::CandidateEval eval = [&](std::uint32_t id) {
        dsb::DsbCandidateCost c;
        c.candidateId = id;
        if (buildSources) buildSources->push_back(static_cast<const void*>(wB.rays.data()));
        std::string berr;
        const Clock::time_point t0 = Clock::now();
        const bool built = BuildTree(scene.tris, wB.rays, dsb::FromCandidateIndex(id), rule, base, arena, tree, berr);
        if (tm) tm->Add(part::kCandBuild, SecondsSince(t0));
        if (!built) {
            c.refused = 1;
            return c;
        }
        const Clock::time_point t1 = Clock::now();
        const dsb::FaceScore s = dsb::ScoreFace(tree, scene.tris, wS, scratch);
        if (tm) tm->Add(part::kCandScoreS, SecondsSince(t1));
        if (!s.ok) { c.refused = 1; return c; }
        c.rayComposite = s.rayComposite;
        c.cullTests = s.cullTests;
        return c;
    };
    const dsb::SearchSpace space;   // idea 34's default: 15 Stage A + 57 Stage B candidates
    return dsb::SearchFace(space, eval, res, err);
}

/// One scene under one arm. Every score comes from ScoreFace on the named pose set; a refused score is an error.
[[nodiscard]] inline bool RunScene(const dsb::DsbSceneSpec& spec, const std::filesystem::path& repo, Arm arm,
                                   const PoseSets& P, SceneOut& out, std::string& err) {
    out = SceneOut{};
    PartTimes& pt = out.times;
    dsb::DsbScene scene;
    Clock::time_point t = Clock::now();
    if (!dsb::AssembleScene(spec, repo, scene, err)) { err = spec.id + ": " + err; return false; }
    pt.Add(part::kAssembly, SecondsSince(t));

    const spatial::BuildConfig base{};   // leaf 4, as idea 34
    spatial::BuildArena arena;
    std::array<dsb::FaceWorkload, dsb::kFaceCount> wB, wS, wE;
    t = Clock::now();
    if (!dsb::BuildFaceWorkloads(scene, P.B, wB, err)) { err = spec.id + " (P_B): " + err; return false; }
    pt.Add(part::kPoseB, SecondsSince(t));
    t = Clock::now();
    if (!BuildFaceWorkloadsOffset(scene, P.S, kAzimuthOffsetS, wS, err)) { err = spec.id + " (P_S): " + err; return false; }
    pt.Add(part::kPoseS, SecondsSince(t));
    t = Clock::now();
    if (!dsb::BuildFaceWorkloads(scene, P.E, wE, err)) { err = spec.id + " (P_E): " + err; return false; }
    pt.Add(part::kPoseE, SecondsSince(t));

    t = Clock::now();
    const spatial::FlatBVH staticTree = spatial::SplitConstrainedBuilder::BuildDefaultSAH(scene.tris, base, arena);
    pt.Add(part::kStaticBuild, SecondsSince(t));

    dsb::DsbScratch scratch;
    std::array<dsb::FaceScore, dsb::kFaceCount> stB, stS, stE;
    t = Clock::now();
    for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
        stB[f] = dsb::ScoreFace(staticTree, scene.tris, wB[f], scratch);
        stS[f] = dsb::ScoreFace(staticTree, scene.tris, wS[f], scratch);
        stE[f] = dsb::ScoreFace(staticTree, scene.tris, wE[f], scratch);
        if (!stB[f].ok || !stS[f].ok || !stE[f].ok) { err = spec.id + ": static baseline refused"; return false; }
    }
    pt.Add(part::kStaticScore, SecondsSince(t), 3 * dsb::kFaceCount);

    struct Pick {
        spatial::FlatBVH tree;
        std::uint32_t winner = 0;
        std::uint32_t ties = 0;
        double searchS = -1.0;   // P_S cost recorded by the search (search arms only)
    };
    std::vector<Pick> picks(dsb::kFaceCount);

    if (arm == Arm::G || arm == Arm::R1 || arm == Arm::R2) {
        const ColdRule rule = RuleOf(arm);
        for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
            dsb::FaceSearchResult res;
            if (!SearchArmFace(scene, wB[f], wS[f], rule, base, arena, scratch, res, err, nullptr, &pt)) {
                err = spec.id + " face " + std::to_string(f) + ": " + err;
                return false;
            }
            std::string berr;
            t = Clock::now();
            if (!BuildTree(scene.tris, wB[f].rays, dsb::FromCandidateIndex(res.winner), rule, base, arena,
                           picks[f].tree, berr)) {
                err = spec.id + " face " + std::to_string(f) + ": winner rebuild on P_B refused: " + berr;
                return false;
            }
            pt.Add(part::kWinnerBuild, SecondsSince(t));
            picks[f].winner = res.winner;
            picks[f].ties = static_cast<std::uint32_t>(res.ties.size());
            for (const dsb::DsbCandidateCost& c : res.searched)
                if (c.candidateId == res.winner) picks[f].searchS = c.rayComposite;
            if (arm == Arm::G) {
                // Gate rows in idea 34's format: the main row (search costs on P_S) and the "<id>@E" row.
                dsb::DsbRow mainRow;
                dsb::SetSceneId(mainRow.sceneId, spec.id);
                mainRow.face = static_cast<std::uint8_t>(f);
                mainRow.sceneHash = scene.sceneHash;
                mainRow.searched = res.searched;
                mainRow.winnerCandidate = res.winner;
                mainRow.staticRay = stS[f].rayComposite;
                mainRow.staticCull = stS[f].cullTests;
                mainRow.tieIds = res.ties;
                out.gate.push_back(mainRow);
            }
        }
    } else if (arm == Arm::C_LEAF) {
        std::vector<spatial::FlatBVH> trees(kCLeafChoices.size());
        std::array<double, 3> sumS{0.0, 0.0, 0.0};
        for (std::size_t k = 0; k < kCLeafChoices.size(); ++k) {
            spatial::BuildConfig bc = base;
            bc.leafSize = kCLeafChoices[k];
            t = Clock::now();
            trees[k] = spatial::SplitConstrainedBuilder::BuildDefaultSAH(scene.tris, bc, arena);
            pt.Add(part::kCandBuild, SecondsSince(t));
            t = Clock::now();
            for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
                const dsb::FaceScore s = dsb::ScoreFace(trees[k], scene.tris, wS[f], scratch);
                if (!s.ok) { err = spec.id + ": C_LEAF refused on P_S"; return false; }
                sumS[k] += s.rayComposite;
            }
            pt.Add(part::kCandScoreS, SecondsSince(t), dsb::kFaceCount);
        }
        std::size_t best = 0;   // ties go to the smaller leaf
        for (std::size_t k = 1; k < sumS.size(); ++k)
            if (sumS[k] < sumS[best]) best = k;
        for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
            picks[f].tree = trees[best];
            picks[f].winner = kCLeafChoices[best];
            picks[f].ties = 0;
        }
    } else {   // C_ALL: the 15 Stage A candidates on all six faces' P_B rays; lowest summed P_S cost wins
        std::vector<Ray> allRays;
        for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f)
            allRays.insert(allRays.end(), wB[f].rays.begin(), wB[f].rays.end());
        std::uint32_t bestId = 0;
        double bestSum = std::numeric_limits<double>::infinity();
        for (std::uint32_t id = 0; id < kStageACount; ++id) {   // ascending id: a tie keeps the lower id
            spatial::FlatBVH tree;
            std::string berr;
            t = Clock::now();
            const bool built = BuildTree(scene.tris, allRays, dsb::FromCandidateIndex(id), kCleanRule, base, arena,
                                         tree, berr);
            pt.Add(part::kCandBuild, SecondsSince(t));
            if (!built) { err = spec.id + ": C_ALL candidate " + std::to_string(id) + " refused: " + berr; return false; }
            double sum = 0.0;
            t = Clock::now();
            for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
                const dsb::FaceScore s = dsb::ScoreFace(tree, scene.tris, wS[f], scratch);
                if (!s.ok) { err = spec.id + ": C_ALL candidate refused on P_S"; return false; }
                sum += s.rayComposite;
            }
            pt.Add(part::kCandScoreS, SecondsSince(t), dsb::kFaceCount);
            if (sum < bestSum) { bestSum = sum; bestId = id; }
        }
        spatial::FlatBVH tree;
        std::string berr;
        t = Clock::now();
        if (!BuildTree(scene.tris, allRays, dsb::FromCandidateIndex(bestId), kCleanRule, base, arena, tree, berr)) {
            err = spec.id + ": C_ALL winner rebuild refused: " + berr;
            return false;
        }
        pt.Add(part::kWinnerBuild, SecondsSince(t));
        for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
            picks[f].tree = tree;
            picks[f].winner = bestId;
            picks[f].ties = 0;
        }
    }

    for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
        t = Clock::now();
        const dsb::FaceScore aB = dsb::ScoreFace(picks[f].tree, scene.tris, wB[f], scratch);
        const dsb::FaceScore aS = dsb::ScoreFace(picks[f].tree, scene.tris, wS[f], scratch);
        pt.Add(part::kFinalBS, SecondsSince(t), 2);
        t = Clock::now();
        const dsb::FaceScore aE = dsb::ScoreFace(picks[f].tree, scene.tris, wE[f], scratch);
        pt.Add(part::kFinalE, SecondsSince(t));
        if (!aB.ok || !aS.ok || !aE.ok) { err = spec.id + " face " + std::to_string(f) + ": arm tree refused"; return false; }
        if (picks[f].searchS >= 0.0 &&
            std::fabs(picks[f].searchS - aS.rayComposite) > 1e-12 * std::max(1.0, aS.rayComposite)) {
            err = spec.id + " face " + std::to_string(f) + ": search cost on P_S differs from the rescore";
            return false;
        }

        // Parity: the arm's tree against idea 34's static tree (both exact closest hit) on every 97th P_E ray.
        t = Clock::now();
        std::uint64_t rays = 0, hits = 0, bad = 0;
        for (std::size_t i = 0; i < wE[f].rays.size(); i += kParityStride) {
            ++rays;
            const spatial::RayHit ht = spatial::TraverseRay<false>(picks[f].tree, scene.tris, wE[f].rays[i], nullptr);
            const spatial::RayHit hs = spatial::TraverseRay<false>(staticTree, scene.tris, wE[f].rays[i], nullptr);
            if (ht.t >= 0.0f) ++hits;
            if (ht.t != hs.t) ++bad;
        }
        pt.Add(part::kParity, SecondsSince(t));
        out.parityRays += rays;
        out.parityHits += hits;
        out.parityBad += bad;
        if (bad != 0) {
            err = spec.id + " face " + std::to_string(f) + ": arm tree differs from the static tree on " +
                  std::to_string(bad) + " of " + std::to_string(rays) + " P_E rays";
            return false;
        }
        if (hits == 0) { err = spec.id + " face " + std::to_string(f) + ": no P_E ray hits the arm tree"; return false; }

        ArmRow r;
        r.scene = spec.id;
        r.face = static_cast<int>(f);
        r.winner = picks[f].winner;
        r.ties = picks[f].ties;
        r.staticPB = stB[f].rayComposite; r.armPB = aB.rayComposite;
        r.staticPS = stS[f].rayComposite; r.armPS = aS.rayComposite;
        r.staticPE = stE[f].rayComposite; r.armPE = aE.rayComposite;
        r.staticPECull = stE[f].cullTests; r.armPECull = aE.cullTests;
        out.rows.push_back(r);
        if (arm == Arm::G) {
            dsb::DsbRow e;
            dsb::SetSceneId(e.sceneId, spec.id, "@E");
            e.face = static_cast<std::uint8_t>(f);
            e.sceneHash = scene.sceneHash;
            e.staticRay = stE[f].rayComposite;
            e.staticCull = stE[f].cullTests;
            e.searched.push_back({dsb::SahCandidateId(0, 1), stE[f].rayComposite, stE[f].cullTests, 0});
            e.searched.push_back({picks[f].winner, aE.rayComposite, aE.cullTests, 0});
            e.winnerCandidate = picks[f].winner;
            e.tieIds = {picks[f].winner};
            out.gate.push_back(e);
        }
    }
    return true;
}

struct ArmRun {
    std::vector<ArmRow> rows;
    std::vector<dsb::DsbRow> gate;
    std::uint64_t parityRays = 0, parityHits = 0, parityBad = 0;
};

inline bool WriteTimesHeader(const std::filesystem::path& path, std::string& err) {
    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    if (!f) { err = "cannot write " + path.string(); return false; }
    f << "arm,scene,part,seconds,calls,threads\n";
    return bool(f);
}

inline bool AppendTimes(const std::filesystem::path& path, Arm arm, const std::string& scene, const PartTimes& pt,
                        unsigned threads) {
    std::ofstream f(path, std::ios::binary | std::ios::app);
    if (!f) return false;
    char buf[256];
    for (const auto& [name, e] : pt.parts) {
        std::snprintf(buf, sizeof buf, "%s,%s,%s,%.6f,%llu,%u\n", ArmName(arm), scene.c_str(), name.c_str(), e.seconds,
                      static_cast<unsigned long long>(e.calls), threads);
        f << buf;
    }
    return bool(f);
}

/// Scenes in parallel; output in scene order whatever the thread count. The times of each scene are appended to
/// `timesFile` as soon as the scene finishes.
[[nodiscard]] inline bool CollectArm(const std::vector<dsb::DsbSceneSpec>& specs, const std::filesystem::path& repo,
                                     Arm arm, const PoseSets& P, unsigned threads, ArmRun& out, std::string& err,
                                     const std::filesystem::path& timesFile) {
    out = ArmRun{};
    std::vector<SceneOut> per(specs.size());
    std::vector<std::string> errs(specs.size());
    std::atomic<std::size_t> next{0};
    std::atomic<bool> failed{false};
    std::mutex logMu;
    const unsigned nt = std::max(1u, std::min<unsigned>(threads, unsigned(specs.size())));
    auto worker = [&] {
        for (;;) {
            const std::size_t i = next.fetch_add(1);
            if (i >= specs.size() || failed.load()) return;
            std::string e;
            if (!RunScene(specs[i], repo, arm, P, per[i], e)) {
                errs[i] = e;
                failed = true;
                return;
            }
            std::lock_guard<std::mutex> lk(logMu);
            if (!AppendTimes(timesFile, arm, specs[i].id, per[i].times, nt)) {
                errs[i] = "cannot append " + timesFile.string();
                failed = true;
                return;
            }
            std::fprintf(stderr, "[x186 %s] %zu/%zu %s done\n", ArmName(arm), i + 1, specs.size(), specs[i].id.c_str());
        }
    };
    std::vector<std::thread> pool;
    for (unsigned t = 1; t < nt; ++t) pool.emplace_back(worker);
    worker();
    for (auto& t : pool) t.join();
    for (std::size_t i = 0; i < specs.size(); ++i)
        if (!errs[i].empty()) { err = errs[i]; return false; }
    for (auto& s : per) {
        for (auto& r : s.rows) out.rows.push_back(std::move(r));
        for (auto& g : s.gate) out.gate.push_back(std::move(g));
        out.parityRays += s.parityRays;
        out.parityHits += s.parityHits;
        out.parityBad += s.parityBad;
    }
    return true;
}

/// Structural equality of two trees: same nodes (bytes) and same primitive order.
[[nodiscard]] inline bool SameTree(const spatial::FlatBVH& a, const spatial::FlatBVH& b) {
    return a.nodes.size() == b.nodes.size() && a.primIndices.size() == b.primIndices.size() &&
           std::memcmp(a.nodes.data(), b.nodes.data(), a.nodes.size() * sizeof(spatial::BvhNode)) == 0 &&
           std::memcmp(a.primIndices.data(), b.primIndices.data(), a.primIndices.size() * sizeof(std::uint32_t)) == 0;
}

/// Closest-hit parity with brute force over every `stride`-th ray. Returns the mismatch count; `hits` counts rays
/// that hit something in the brute-force reference.
[[nodiscard]] inline std::size_t BruteParity(const spatial::FlatBVH& tree, std::span<const spatial::Triangle> tris,
                                             std::span<const Ray> rays, std::size_t stride, std::size_t& hits) {
    std::size_t bad = 0;
    hits = 0;
    for (std::size_t i = 0; i < rays.size(); i += stride) {
        const spatial::RayHit h = spatial::TraverseRay<false>(tree, tris, rays[i], nullptr);
        float best = -1.0f;
        for (const auto& tr : tris) {
            const float v = spatial::detail::TriIntersect(tr, rays[i]);
            if (v >= 0.0f && (best < 0.0f || v < best)) best = v;
        }
        if (best >= 0.0f) ++hits;
        if (h.t != best) ++bad;
    }
    return bad;
}

[[nodiscard]] inline bool WriteArmCsv(const std::filesystem::path& path, Arm arm, bool quick,
                                      const std::vector<ArmRow>& rows, std::string& err) {
    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    if (!f) { err = "cannot write " + path.string(); return false; }
    f << "arm,quick,scene,face,winner,ties,static_pb_ray,arm_pb_ray,static_ps_ray,arm_ps_ray,"
         "static_pe_ray,arm_pe_ray,static_pe_cull,arm_pe_cull\n";
    char buf[512];
    for (const ArmRow& r : rows) {
        std::snprintf(buf, sizeof buf, "%s,%d,%s,%d,%u,%u,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g\n",
                      ArmName(arm), quick ? 1 : 0, r.scene.c_str(), r.face, r.winner, r.ties, r.staticPB, r.armPB,
                      r.staticPS, r.armPS, r.staticPE, r.armPE, r.staticPECull, r.armPECull);
        f << buf;
    }
    return bool(f);
}

[[nodiscard]] inline std::string ConfigText(Arm arm, bool quick, const PoseSets& P) {
    std::ostringstream s;
    s << "x186-gate0-v2;arm=" << ArmName(arm) << ";quick=" << (quick ? 1 : 0);
    auto pose = [&](const char* n, const dsb::PoseSetConfig& p) {
        s << ";" << n << "=" << p.directions << "x" << p.gridM << ",seed" << p.seed << ",relax" << p.relaxSteps;
    };
    pose("PB", P.B);
    pose("PS", P.S);
    pose("PE", P.E);
    s << ";azS=" << kAzimuthOffsetS << ";kMinG=" << kCleanRule.kMin << ";coldG=leaf;kMinOld=" << kOldRule.kMin
      << ";coldOld=max16";
    return s.str();
}

} // namespace nosp::x186
