// Idea 186: clean Gate 0 retry of idea 34 (plan .ignore/implementation/plan_186_directional_buckets_clean_gate0.md).
//
//   nosp_x186_dsb_gate0 --self-check --replay FILE.nospdsb [--repo-root DIR]
//   nosp_x186_dsb_gate0 --boundary DIR [--repo-root DIR]
//   nosp_x186_dsb_gate0 --arm G|R1|R2|C_LEAF|C_ALL --out DIR [--ids S01,S02] [--threads N] [--quick]
//                       [--gate-out FILE.nospdsb] [--repo-root DIR]
//
// --self-check : the checks of plan section 10 on S01 (replay of idea 34's stored P_L costs, alpha 0 leaf 4 equal to
//                BuildDefaultSAH, cold leaves, disjoint pose sets, search callback on P_B only, winner never above
//                static on P_S, closest hit against brute force). Seconds per check are printed. Exit 0 all pass, 5 not.
// --boundary   : writes gate_499.nospdsb (pooled 4.99 %) and gate_500.nospdsb (pooled 5.00 %) in idea 34's row format.
//                Idea 34's own binary must read the first as NOTHING TO LEARN (exit 4) and the second as PASS (exit 0).
// --arm        : one arm on the chosen scenes. Writes DIR/arm_<ARM>.csv and DIR/arm_<ARM>_times.csv. Only arm G may
//                write a gate file (--gate-out).
// Exit codes: 0 ok, 1 error or usage, 5 self-check failed.
//
// Idea 34 symbols used unchanged (declared in playground/34_directional_scene_buckets/cpp/include/nosp/dsb/):
//   DsbCollect.hpp: SearchFace, SearchSpace, FaceSearchResult, CandidateEval, SahCandidateId, SetSceneId, HashText,
//                   CollectOptions (seed defaults)
//   DsbScene.hpp: AssembleScene, LoadSceneSpecs, DsbScene, DsbSceneSpec
//   FaceWorkload.hpp: BuildFaceWorkloads (P_B and P_E), FaceWorkload, FaceOf, MakeCullFrustum, kFaceCount
//   DsbScorer.hpp: ScoreFace, FaceScore, DsbScratch
//   DsbDatasetFile.hpp: SaveDsbDataset, LoadDsbDataset, DsbDataset, DsbRow, DsbCandidateCost
//   DirectionalBuildParams.hpp: FromCandidateIndex, CandidateIndex, RootMode, DirectionalBuildParams, kAlphaSteps,
//                   kLeafSteps
#include "x186_collect.hpp"

#include <map>
#include <set>

using namespace nosp;
using namespace nosp::x186;
namespace fs = std::filesystem;

namespace {

constexpr const char* kScenesFile = "playground/34_directional_scene_buckets/configs/scenes.json";
const std::vector<std::string> kGateScenes{"S01", "S02", "S03", "S04", "S05", "S06", "S07"};
const std::vector<std::string> kQuickScenes{"S01", "S03"};

struct Args {
    std::string mode;
    std::map<std::string, std::string> kv;
    bool self = false;
    bool quick = false;
    bool Has(const std::string& k) const { return kv.count(k) != 0; }
    std::string Get(const std::string& k, const std::string& d = "") const {
        auto it = kv.find(k);
        return it == kv.end() ? d : it->second;
    }
};

bool Parse(int argc, char** argv, Args& a, std::string& err) {
    for (int i = 1; i < argc; ++i) {
        const std::string k = argv[i];
        if (k == "--self-check") { a.self = true; continue; }
        if (k == "--quick") { a.quick = true; continue; }
        if (k.rfind("--", 0) != 0 || i + 1 >= argc) { err = "bad argument: " + k; return false; }
        a.kv[k.substr(2)] = argv[++i];
    }
    return true;
}

std::vector<std::string> SplitIds(const std::string& s) {
    std::vector<std::string> out;
    std::string t;
    std::stringstream ss(s);
    while (std::getline(ss, t, ',')) if (!t.empty()) out.push_back(t);
    return out;
}

int Fail(const std::string& m) {
    std::fprintf(stderr, "x186: %s\n", m.c_str());
    return 1;
}

std::array<std::uint8_t, 32> ExeShaOf(const char* argv0) {
    std::array<std::uint8_t, 32> out{};
    for (const std::string cand : {std::string(argv0), std::string(argv0) + ".exe"}) {
        std::string hex, e;
        if (fs::exists(cand) && nosp::spatial::ComputeFileSha256Hex(cand, hex, &e) && hex.size() >= 64) {
            for (int i = 0; i < 32; ++i) out[i] = std::uint8_t(std::stoi(hex.substr(2 * i, 2), nullptr, 16));
            break;
        }
    }
    return out;
}

const dsb::DsbSceneSpec* FindSpec(const std::vector<dsb::DsbSceneSpec>& specs, const std::string& id) {
    for (const auto& s : specs) if (s.id == id) return &s;
    return nullptr;
}

struct Report {
    int failed = 0;
    int total = 0;
    Clock::time_point last = Clock::now();
    void Check(const std::string& name, bool ok, const std::string& detail) {
        ++total;
        if (!ok) ++failed;
        const double secs = SecondsSince(last);
        last = Clock::now();
        std::printf("%s %-40s %6.2f s  %s\n", ok ? "ok  " : "FAIL", name.c_str(), secs, detail.c_str());
    }
};

using PosKey = std::array<std::uint32_t, 3>;
PosKey KeyOf(const Vector3& v) {
    PosKey k{};
    std::memcpy(&k[0], &v.x, sizeof(float));
    std::memcpy(&k[1], &v.y, sizeof(float));
    std::memcpy(&k[2], &v.z, sizeof(float));
    return k;
}

struct Dir {
    double x, y, z;
};

// Unit direction from the pose target to the camera (the scene centre).
std::vector<Dir> DirsOf(const std::array<dsb::FaceWorkload, dsb::kFaceCount>& w) {
    std::vector<Dir> out;
    for (const auto& fw : w)
        for (const auto& p : fw.poses) {
            const double dx = double(p.position.x) - double(p.target.x);
            const double dy = double(p.position.y) - double(p.target.y);
            const double dz = double(p.position.z) - double(p.target.z);
            const double n = std::sqrt(dx * dx + dy * dy + dz * dz);
            out.push_back({dx / n, dy / n, dz / n});
        }
    return out;
}

double AngleBetween(const Dir& a, const Dir& b) {
    const double d = a.x * b.x + a.y * b.y + a.z * b.z;
    return std::acos(std::max(-1.0, std::min(1.0, d)));
}

double NearestAngle(const Dir& a, const std::vector<Dir>& set) {
    double best = std::numeric_limits<double>::infinity();
    for (const Dir& b : set) best = std::min(best, AngleBetween(a, b));
    return best;
}

double Median(std::vector<double> v) {
    std::sort(v.begin(), v.end());
    if (v.empty()) return std::numeric_limits<double>::quiet_NaN();
    const std::size_t m = v.size() / 2;
    return v.size() % 2 ? v[m] : 0.5 * (v[m - 1] + v[m]);
}

void CheckSeeds(Report& rep) {
    const dsb::CollectOptions o;   // idea 34's defaults
    const PoseSets P = MakePoseSets(false);
    const bool idea34 = o.labelPose.seed == kSeedBuild && o.labelPose.directions == kDirsFull &&
                        o.labelPose.gridM == kGridFull && o.evalPose.seed == kSeedScore &&
                        o.evalPose.directions == kDirsScore && o.evalPose.gridM == kGridScore;
    const bool distinct = kSeedBuild != kSeedSelect && kSeedSelect != kSeedScore && kSeedBuild != kSeedScore;
    const bool mine = P.B.seed == 1001 && P.S.seed == 3003 && P.E.seed == 2002 && P.S.directions == kDirsFull &&
                      P.S.gridM == kGridFull;
    rep.Check("pose seeds", idea34 && distinct && mine,
              "P_B 1001, P_S 3003, P_E 2002; idea 34's P_L and P_E defaults agree");
}

// Two checks: exact-bit overlap of camera positions (must be zero), and the angular spacing of P_S cameras to the
// nearest P_B or P_E camera, in units of the mean spacing sqrt(4*pi/N), N = number of P_B cameras. Fails when the
// median of the nearest-camera distance is under 0.25 spacing.
void CheckDisjoint(Report& rep, const std::array<dsb::FaceWorkload, dsb::kFaceCount>& wB,
                   const std::array<dsb::FaceWorkload, dsb::kFaceCount>& wS,
                   const std::array<dsb::FaceWorkload, dsb::kFaceCount>& wE) {
    std::set<PosKey> b, s, e;
    std::size_t nb = 0, ns = 0, ne = 0;
    for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
        for (const auto& p : wB[f].poses) { b.insert(KeyOf(p.position)); ++nb; }
        for (const auto& p : wS[f].poses) { s.insert(KeyOf(p.position)); ++ns; }
        for (const auto& p : wE[f].poses) { e.insert(KeyOf(p.position)); ++ne; }
    }
    std::size_t overlap = 0;
    for (const auto& k : b) overlap += s.count(k) + e.count(k);
    for (const auto& k : s) overlap += e.count(k);
    const bool exactOk = overlap == 0 && b.size() == nb && s.size() == ns && e.size() == ne;

    const std::vector<Dir> dB = DirsOf(wB), dS = DirsOf(wS), dE = DirsOf(wE);
    const double spacing = std::sqrt(4.0 * 3.141592653589793 / double(dB.size()));
    std::vector<double> nearB, nearE, nearAny;
    for (const Dir& c : dS) {
        const double ab = NearestAngle(c, dB) / spacing;
        const double ae = NearestAngle(c, dE) / spacing;
        nearB.push_back(ab);
        nearE.push_back(ae);
        nearAny.push_back(std::min(ab, ae));
    }
    const double minAny = *std::min_element(nearAny.begin(), nearAny.end());
    const double medAny = Median(nearAny);
    const bool spacingOk = medAny >= 0.25;
    rep.Check("pose sets disjoint", exactOk && spacingOk,
              "P_B " + std::to_string(nb) + ", P_S " + std::to_string(ns) + ", P_E " + std::to_string(ne) +
                  "; shared bits " + std::to_string(overlap) + "; P_S nearest camera in spacing units: min " +
                  std::to_string(minAny) + ", median " + std::to_string(medAny) + " (P_B median " +
                  std::to_string(Median(nearB)) + ", P_E median " + std::to_string(Median(nearE)) +
                  "); must be >= 0.25");
}

void CheckReplay(Report& rep, const dsb::DsbScene& scene, const fs::path& replayFile,
                 const std::array<dsb::FaceWorkload, dsb::kFaceCount>& wB) {
    dsb::DsbDataset ds;
    std::string err;
    if (!dsb::LoadDsbDataset(replayFile, ds, err)) { rep.Check("replay file", false, err); return; }
    const spatial::BuildConfig base{};
    spatial::BuildArena arena;
    const spatial::FlatBVH staticTree = spatial::SplitConstrainedBuilder::BuildDefaultSAH(scene.tris, base, arena);
    dsb::DsbScratch scratch;
    std::size_t rows = 0, compared = 0, mism = 0, refusedMism = 0;
    double worst = 0.0;
    bool hashOk = true;
    std::set<int> faces;
    auto same = [&](double got, double want) {
        const double scale = std::max(1.0, std::fabs(want));
        const double rel = std::fabs(got - want) / scale;
        worst = std::max(worst, rel);
        ++compared;
        return rel <= 1e-12;
    };
    for (const dsb::DsbRow& r : ds.rows) {
        const std::string id(r.sceneId, strnlen(r.sceneId, sizeof r.sceneId));
        if (id != "S01" || r.face >= dsb::kFaceCount) continue;
        ++rows;
        faces.insert(r.face);
        if (r.sceneHash != scene.sceneHash) hashOk = false;
        const dsb::FaceWorkload& w = wB[r.face];
        const dsb::FaceScore st = dsb::ScoreFace(staticTree, scene.tris, w, scratch);
        const bool stOk1 = same(st.rayComposite, r.staticRay);
        const bool stOk2 = same(st.cullTests, r.staticCull);
        if (!(stOk1 && stOk2)) ++mism;
        for (const dsb::DsbCandidateCost& c : r.searched) {
            spatial::FlatBVH tree;
            std::string berr;
            const dsb::DirectionalBuildParams p = dsb::FromCandidateIndex(c.candidateId);
            const bool built = BuildTree(scene.tris, w.rays, p, kOldRule, base, arena, tree, berr);
            if (c.refused) { if (built) ++refusedMism; continue; }
            if (!built) { ++mism; continue; }
            const dsb::FaceScore s = dsb::ScoreFace(tree, scene.tris, w, scratch);
            const bool ok1 = same(s.rayComposite, c.rayComposite);
            const bool ok2 = same(s.cullTests, c.cullTests);
            if (!(ok1 && ok2)) ++mism;
        }
    }
    rep.Check("replay rows", rows > 0 && faces.size() == dsb::kFaceCount && hashOk,
              "S01 rows " + std::to_string(rows) + ", faces " + std::to_string(faces.size()) +
                  ", scene hash equal " + (hashOk ? "yes" : "NO"));
    rep.Check("replay equals 34's stored P_L costs", mism == 0 && refusedMism == 0 && compared > 0,
              "compared " + std::to_string(compared) + " costs with old settings (kMin 1, cold 16); mismatches " +
                  std::to_string(mism) + ", refused disagreements " + std::to_string(refusedMism) +
                  ", worst relative diff " + std::to_string(worst));
}

void CheckAlpha0(Report& rep, const dsb::DsbScene& scene, const std::vector<Ray>& rays) {
    const spatial::BuildConfig base{};   // leaf 4
    spatial::BuildArena arena;
    const spatial::FlatBVH ref = spatial::SplitConstrainedBuilder::BuildDefaultSAH(scene.tris, base, arena);
    dsb::DirectionalBuildParams p;
    p.rootMode = dsb::RootMode::Sah;
    p.alphaIdx = 0;
    p.leafIdx = 1;   // leaf 4
    bool all = true;
    for (const ColdRule& rule : {kCleanRule, kOldRule, kRule16}) {
        spatial::FlatBVH t;
        std::string err;
        all = all && BuildTree(scene.tris, rays, p, rule, base, arena, t, err) && SameTree(t, ref);
    }
    rep.Check("alpha 0 leaf 4 equals default SAH", all, "node for node and primitive order, for all three rules");
}

// An oversize leaf (more primitives than the leaf size) is a breach only when it is provably cold: fewer than kMin
// build rays enter its box (PathWeightedBuilder::SegmentEntersBox with tMax = +inf). Alpha 0 is skipped: there the
// builder is plain SAH, which may decline a split and leave a big leaf, and kMin is ignored.
void CheckColdLeaves(Report& rep, const dsb::DsbScene& scene, const std::vector<Ray>& rays) {
    const spatial::BuildConfig base{};
    spatial::BuildArena arena;
    struct Case {
        dsb::RootMode root;
        std::uint8_t alpha, leaf;
    };
    const std::vector<Case> cases{{dsb::RootMode::Sah, 1, 1}, {dsb::RootMode::Sah, 2, 1}, {dsb::RootMode::Sah, 3, 1},
                                  {dsb::RootMode::Sah, 4, 1}, {dsb::RootMode::ForceZ, 2, 0},
                                  {dsb::RootMode::ForceZ, 4, 2}};
    const float inf = std::numeric_limits<float>::infinity();
    std::size_t builds = 0, oversize = 0, breaches = 0, primBad = 0;
    for (const Case& c : cases) {
        dsb::DirectionalBuildParams p;
        p.rootMode = c.root;
        p.rootT = 0.5f;
        p.alphaIdx = c.alpha;
        p.leafIdx = c.leaf;
        spatial::FlatBVH t;
        std::string err;
        if (!BuildTree(scene.tris, rays, p, kCleanRule, base, arena, t, err)) continue;   // refused root
        ++builds;
        const std::uint32_t leaf = dsb::kLeafSteps[c.leaf];
        std::size_t prims = 0;
        for (const auto& n : t.nodes) {
            if (n.count == 0) continue;
            prims += n.count;
            if (n.count <= leaf) continue;
            ++oversize;
            std::uint32_t entering = 0;
            for (const Ray& r : rays) {
                if (spatial::PathWeightedBuilder::SegmentEntersBox(r, inf, n.box) && ++entering >= kCleanRule.kMin) break;
            }
            if (entering < kCleanRule.kMin) ++breaches;
        }
        if (prims != scene.tris.size()) ++primBad;
    }
    rep.Check("cold leaves above leaf size", builds > 0 && breaches == 0 && primBad == 0,
              "trees " + std::to_string(builds) + ", oversize leaves " + std::to_string(oversize) +
                  " (provably cold: " + std::to_string(breaches) + "), trees with a wrong primitive count " +
                  std::to_string(primBad) + "; alpha 0 skipped");
}

// Search per face with the G rule: build-source check, winner checks, and brute-force parity of the winner tree.
void CheckSearchAndParity(Report& rep, const dsb::DsbScene& scene, const std::array<dsb::FaceWorkload, dsb::kFaceCount>& wB,
                          const std::array<dsb::FaceWorkload, dsb::kFaceCount>& wS,
                          const std::array<dsb::FaceWorkload, dsb::kFaceCount>& wE) {
    const spatial::BuildConfig base{};
    spatial::BuildArena arena;
    dsb::DsbScratch scratch;
    const spatial::FlatBVH staticTree = spatial::SplitConstrainedBuilder::BuildDefaultSAH(scene.tris, base, arena);
    bool buildsOnPB = true, winnersOk = true;
    std::size_t parityBad = 0, hitsTotal = 0;
    for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
        std::vector<const void*> sources;
        dsb::FaceSearchResult res;
        std::string err;
        if (!SearchArmFace(scene, wB[f], wS[f], kCleanRule, base, arena, scratch, res, err, &sources)) {
            rep.Check("search runs", false, "face " + std::to_string(f) + ": " + err);
            return;
        }
        for (const void* src : sources) if (src != static_cast<const void*>(wB[f].rays.data())) buildsOnPB = false;
        if (sources.size() != res.searched.size()) buildsOnPB = false;
        // Winner: lowest P_S cost among non-refused candidates; the static candidate (id 1) is searched and equal to
        // the static tree on P_S, so the winner is never above it.
        double bestS = std::numeric_limits<double>::infinity(), winnerS = 0.0, candS = -1.0;
        for (const dsb::DsbCandidateCost& c : res.searched) {
            if (c.refused) continue;
            bestS = std::min(bestS, c.rayComposite);
            if (c.candidateId == res.winner) winnerS = c.rayComposite;
            if (c.candidateId == dsb::SahCandidateId(0, 1)) candS = c.rayComposite;
        }
        const double staticS = dsb::ScoreFace(staticTree, scene.tris, wS[f], scratch).rayComposite;
        if (!(winnerS == bestS && candS >= 0.0 && winnerS <= candS &&
              std::fabs(candS - staticS) <= 1e-12 * std::max(1.0, staticS)))
            winnersOk = false;
        spatial::FlatBVH tree;
        std::string berr;
        if (!BuildTree(scene.tris, wB[f].rays, dsb::FromCandidateIndex(res.winner), kCleanRule, base, arena, tree, berr)) {
            rep.Check("winner rebuild", false, "face " + std::to_string(f) + ": " + berr);
            return;
        }
        std::size_t hits = 0;
        parityBad += BruteParity(tree, scene.tris, wE[f].rays, kParityStride, hits);
        hitsTotal += hits;
    }
    rep.Check("search builds on P_B only", buildsOnPB, "every build callback used the P_B rays of its face");
    rep.Check("winner minimises P_S, never above static", winnersOk,
              "winner cost <= static candidate (id 1) on P_S, and the static candidate equals the static tree");
    rep.Check("winner trees match brute force", parityBad == 0 && hitsTotal > 0,
              "closest hit vs brute force on every 97th P_E ray, 6 winner trees; mismatches " +
                  std::to_string(parityBad) + ", hits counted " + std::to_string(hitsTotal));
}

int SelfCheck(const fs::path& repo, const fs::path& replayFile) {
    std::vector<dsb::DsbSceneSpec> specs;
    std::string err;
    if (!dsb::LoadSceneSpecs(repo / kScenesFile, specs, err)) return Fail(err);
    const dsb::DsbSceneSpec* s01 = FindSpec(specs, "S01");
    if (!s01) return Fail("S01 not in the scene file");
    dsb::DsbScene scene;
    if (!dsb::AssembleScene(*s01, repo, scene, err)) return Fail("S01: " + err);
    const PoseSets P = MakePoseSets(false);
    std::array<dsb::FaceWorkload, dsb::kFaceCount> wB, wS, wE;
    if (!dsb::BuildFaceWorkloads(scene, P.B, wB, err) ||
        !BuildFaceWorkloadsOffset(scene, P.S, kAzimuthOffsetS, wS, err) ||
        !dsb::BuildFaceWorkloads(scene, P.E, wE, err))
        return Fail("S01 workloads: " + err);

    Report rep;
    CheckSeeds(rep);
    CheckDisjoint(rep, wB, wS, wE);
    CheckReplay(rep, scene, replayFile, wB);
    CheckAlpha0(rep, scene, wB[0].rays);
    CheckColdLeaves(rep, scene, wB[0].rays);
    CheckSearchAndParity(rep, scene, wB, wS, wE);
    std::printf("self-check: %d checks, %d failed\n", rep.total, rep.failed);
    return rep.failed == 0 ? 0 : 5;
}

// Gate-boundary files: 42 "<id>@E" rows (S01-S07 x 6 faces), static 100 on each, direct 95.01 or 95.0.
int WriteBoundary(const fs::path& dir, const std::array<std::uint8_t, 32>& exeSha) {
    fs::create_directories(dir);
    for (const auto& [name, direct] : std::vector<std::pair<std::string, double>>{{"gate_499.nospdsb", 95.01},
                                                                                  {"gate_500.nospdsb", 95.0}}) {
        dsb::DsbDataset ds;
        ds.binarySha256 = exeSha;
        ds.configHash = dsb::HashText("x186-boundary;" + name);
        for (const std::string& id : kGateScenes) {
            for (std::uint8_t f = 0; f < dsb::kFaceCount; ++f) {
                dsb::DsbRow r;
                dsb::SetSceneId(r.sceneId, id, "@E");
                r.face = f;
                r.staticRay = 100.0;
                r.staticCull = 10.0;
                r.searched.push_back({dsb::SahCandidateId(0, 1), 100.0, 10.0, 0});
                r.searched.push_back({5u, direct, 10.0, 0});
                r.winnerCandidate = 5u;
                r.tieIds = {5u};
                ds.rows.push_back(r);
            }
        }
        std::string err;
        if (!dsb::SaveDsbDataset(dir / name, ds, err)) return Fail(err);
        std::printf("wrote %s (direct %.2f on every row, static 100)\n", (dir / name).string().c_str(), direct);
    }
    return 0;
}

int RunArm(const Args& a, const fs::path& repo, const char* argv0) {
    Arm arm;
    if (!ParseArm(a.Get("arm"), arm)) return Fail("--arm G|R1|R2|C_LEAF|C_ALL");
    if (!a.Has("out")) return Fail("--out DIR is required");
    if (a.Has("gate-out") && arm != Arm::G) return Fail("only arm G may write a gate file (--gate-out)");
    const bool quick = a.quick;
    const std::vector<std::string> ids = a.Has("ids") ? SplitIds(a.Get("ids"))
                                         : (quick ? kQuickScenes : kGateScenes);
    const unsigned threads = unsigned(std::stoul(a.Get("threads", "7")));

    std::vector<dsb::DsbSceneSpec> all, specs;
    std::string err;
    if (!dsb::LoadSceneSpecs(repo / kScenesFile, all, err)) return Fail(err);
    for (const std::string& id : ids) {
        const dsb::DsbSceneSpec* s = FindSpec(all, id);
        if (!s) return Fail("scene " + id + " not in the scene file");
        specs.push_back(*s);
    }
    const PoseSets P = MakePoseSets(quick);
    std::printf("x186: arm=%s quick=%d scenes=%zu threads=%u P_B=%ux%u seed %u, P_S=%ux%u seed %u azimuth %.1f, "
                "P_E=%ux%u seed %u\n",
                ArmName(arm), quick ? 1 : 0, specs.size(), threads, P.B.directions, P.B.gridM, P.B.seed,
                P.S.directions, P.S.gridM, P.S.seed, kAzimuthOffsetS, P.E.directions, P.E.gridM, P.E.seed);

    const fs::path dir = a.Get("out");
    fs::create_directories(dir);
    const fs::path times = dir / (std::string("arm_") + ArmName(arm) + "_times.csv");
    if (!WriteTimesHeader(times, err)) return Fail(err);
    ArmRun run;
    if (!CollectArm(specs, repo, arm, P, threads, run, err, times)) return Fail(err);

    const fs::path csv = dir / (std::string("arm_") + ArmName(arm) + ".csv");
    if (!WriteArmCsv(csv, arm, quick, run.rows, err)) return Fail(err);

    double sumS = 0, sumA = 0;
    for (const ArmRow& r : run.rows) { sumS += r.staticPE; sumA += r.armPE; }
    std::printf("x186: %s pooled P_E ray-composite improvement %.3g %% over %zu (scene, face) rows -> %s\n",
                ArmName(arm), run.rows.empty() ? 0.0 : 100.0 * (1.0 - sumA / sumS), run.rows.size(),
                csv.string().c_str());
    std::printf("x186: parity with the static tree on P_E: %llu rays checked, %llu hit, %llu mismatches\n",
                static_cast<unsigned long long>(run.parityRays), static_cast<unsigned long long>(run.parityHits),
                static_cast<unsigned long long>(run.parityBad));

    if (a.Has("gate-out")) {
        dsb::DsbDataset ds;
        ds.configHash = dsb::HashText(ConfigText(arm, quick, P));
        ds.binarySha256 = ExeShaOf(argv0);
        ds.rows = std::move(run.gate);
        const fs::path gate = a.Get("gate-out");
        if (gate.has_parent_path()) fs::create_directories(gate.parent_path());
        if (!dsb::SaveDsbDataset(gate, ds, err)) return Fail(err);
        std::printf("x186: gate file %s (%zu rows)\n", gate.string().c_str(), ds.rows.size());
    }
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    Args a;
    std::string err;
    if (!Parse(argc, argv, a, err)) return Fail(err);
    const fs::path repo = a.Get("repo-root", ".");
    if (a.self) {
        if (!a.Has("replay")) return Fail("--self-check needs --replay FILE.nospdsb (idea 34's benchmark file)");
        return SelfCheck(repo, repo / a.Get("replay"));
    }
    if (a.Has("boundary")) return WriteBoundary(a.Get("boundary"), ExeShaOf(argv[0]));
    if (a.Has("arm")) return RunArm(a, repo, argv[0]);
    return Fail("usage: --self-check --replay FILE | --boundary DIR | --arm G|R1|R2|C_LEAF|C_ALL --out DIR");
}
