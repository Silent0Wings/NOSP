// Idea 34 Stage 3 Item 1: dsb_collect (search, refusal, determinism, Gate 0, variant seeds).
#include "nosp/dsb/DsbCollect.hpp"

#include <cstdio>
#include <cstring>
#include <iterator>
#include <set>

using namespace nosp::dsb;
namespace fs = std::filesystem;

namespace {
int g_fails = 0;
#define CHECK(c) do { if (!(c)) { std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); ++g_fails; } } while (0)

std::vector<char> Slurp(const fs::path& p) {
    std::ifstream f(p, std::ios::binary);
    return {std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>()};
}

// Hand cost table: cost depends on the id only; some forced candidates are cheapest but refused.
double HandCost(std::uint32_t id) { return 1000.0 + double((id * 37u) % 101u); }

DsbRow EvalRow(const char* id, double st, double direct) {
    DsbRow r;
    std::snprintf(r.sceneId, sizeof r.sceneId, "%s", id);
    r.staticRay = st;
    r.searched.push_back({0, st, 1, 0});
    r.searched.push_back({1, direct, 1, 0});
    r.winnerCandidate = 1;
    return r;
}
} // namespace

int main() {
    // ---- search finds the argmin of a hand table; refused never wins -----------------------------
    {
        SearchSpace sp;
        sp.alphaIdx = {0, 2, 4};
        sp.leafIdx = {0, 1};
        sp.tSteps = {0, 6, 12, 18};
        std::set<std::uint32_t> refusedIds;
        auto makeEval = [&](bool) {
            return CandidateEval([&](std::uint32_t id) {
                DsbCandidateCost c;
                c.candidateId = id;
                c.rayComposite = HandCost(id);
                c.cullTests = 5;
                if (refusedIds.count(id)) c.refused = 1;
                return c;
            });
        };
        FaceSearchResult res;
        std::string err;
        CHECK(SearchFace(sp, makeEval(false), res, err));
        // exhaustive scan over exactly the searched ids
        std::uint32_t best = 0;
        double bestCost = 1e300;
        for (const auto& c : res.searched)
            if (c.rayComposite < bestCost) { bestCost = c.rayComposite; best = c.candidateId; }
        CHECK(res.winner == best);
        CHECK(res.searched.size() == 6 + 3 * 4);   // Stage A 3x2, Stage B 3 modes x 4 t
        for (std::size_t i = 1; i < res.searched.size(); ++i) CHECK(res.searched[i - 1].candidateId < res.searched[i].candidateId);
        // Stage B shares Stage A's best (alpha, leaf)
        std::uint32_t bestA = 0;
        double bA = 1e300;
        for (std::uint8_t a : sp.alphaIdx)
            for (std::uint8_t l : sp.leafIdx)
                if (HandCost(SahCandidateId(a, l)) < bA ||
                    (HandCost(SahCandidateId(a, l)) == bA && SahCandidateId(a, l) < bestA)) { bA = HandCost(SahCandidateId(a, l)); bestA = SahCandidateId(a, l); }
        const auto pa = FromCandidateIndex(bestA);
        for (const auto& c : res.searched) {
            const auto p = FromCandidateIndex(c.candidateId);
            if (p.rootMode != RootMode::Sah) CHECK(p.alphaIdx == pa.alphaIdx && p.leafIdx == pa.leafIdx);
        }
        // tie set: all within 0.1 % of the winner, includes the winner
        CHECK(std::find(res.ties.begin(), res.ties.end(), res.winner) != res.ties.end());
        for (std::uint32_t t : res.ties) CHECK(HandCost(t) <= bestCost * 1.001);

        // refuse the unconstrained winner: it must not win, the new winner is the argmin of the rest
        refusedIds.insert(res.winner);
        FaceSearchResult res2;
        CHECK(SearchFace(sp, makeEval(false), res2, err));
        std::uint32_t b2 = 0;
        double c2 = 1e300;
        for (const auto& c : res2.searched)
            if (!c.refused && c.rayComposite < c2) { c2 = c.rayComposite; b2 = c.candidateId; }
        CHECK(res2.winner == b2);
        CHECK(refusedIds.count(res2.winner) == 0);
        for (const auto& c : res2.searched)
            if (c.candidateId == res.winner) CHECK(c.refused == 1 && std::isinf(c.rayComposite));
        for (std::uint32_t t : res2.ties) CHECK(refusedIds.count(t) == 0);

        // everything refused in Stage B except none -> still a (Stage A) winner; all refused -> error
        CandidateEval allRefused = [](std::uint32_t id) { DsbCandidateCost c; c.candidateId = id; c.refused = 1; return c; };
        FaceSearchResult r3;
        CHECK(!SearchFace(sp, allRefused, r3, err));
    }

    // ---- real tiny scene: determinism (same bytes twice, any thread count) ----------------------
    {
        const fs::path dir = fs::temp_directory_path() / "nosp_dsb_collect_test_tmp"; // never the cwd (CTest runs from the repo root)
        fs::create_directories(dir);
        std::vector<DsbSceneSpec> specs;
        std::string err;
        const bool haveScenes = LoadSceneSpecs("playground/34_directional_scene_buckets/configs/scenes.json", specs, err);
        CHECK(haveScenes);
        if (haveScenes) {
            std::vector<DsbSceneSpec> two{specs[0], specs[0]};
            two[1].id = "S01b";
            CollectOptions opt = SmokeOptions();
            auto run = [&](unsigned threads, const fs::path& p) {
                std::vector<DsbRow> rows;
                std::string e;
                const bool ok = CollectAll(two, ".", opt, threads, rows, e);
                CHECK(ok);
                DsbDataset ds;
                ds.configHash = HashText(ConfigText(opt, "benchmark"));
                ds.rows = std::move(rows);
                CHECK(SaveDsbDataset(p, ds, e));
                return ds;
            };
            const DsbDataset a = run(1, dir / "a.nospdsb");
            const DsbDataset b = run(2, dir / "b.nospdsb");
            run(1, dir / "c.nospdsb");
            CHECK(!Slurp(dir / "a.nospdsb").empty());
            CHECK(Slurp(dir / "a.nospdsb") == Slurp(dir / "b.nospdsb"));
            CHECK(Slurp(dir / "a.nospdsb") == Slurp(dir / "c.nospdsb"));
            // rows: 2 faces x (main + @E) per scene, in scene order
            CHECK(a.rows.size() == 8);
            for (const DsbRow& r : a.rows) {
                // the stored winner equals the argmin over the stored (non-refused) searched costs
                if (std::strstr(r.sceneId, "@E")) continue;
                double best = 1e300;
                std::uint32_t id = 0;
                for (const auto& c : r.searched)
                    if (!c.refused && c.rayComposite < best) { best = c.rayComposite; id = c.candidateId; }
                CHECK(id == r.winnerCandidate);
                CHECK(r.searched.size() >= 12);
            }
            // the direct-optimized winner is never worse than the static SAH (it contains the baseline family)
            DsbDataset back;
            CHECK(LoadDsbDataset(dir / "a.nospdsb", back, err));
            Gate0Result g;
            CHECK(EvaluateGate0(back, 0.05, g, err));
            CHECK(g.rows == 2);   // only S01@E counts; "S01b@E" is not a Gate 0 scene
        }
        std::error_code ec;
        fs::remove_all(dir, ec);
    }

    // ---- Gate 0 verdict at 4.9 % and 5.1 % ----------------------------------------------------------
    {
        const fs::path dir = fs::temp_directory_path() / "nosp_dsb_collect_test_tmp_g0";
        fs::create_directories(dir);
        for (const double improvement : {0.049, 0.051}) {
            DsbDataset ds;
            for (int s = 1; s <= 7; ++s) {
                char id[16];
                std::snprintf(id, sizeof id, "S%02d@E", s);
                for (int f = 0; f < 6; ++f) {
                    DsbRow r = EvalRow(id, 100.0, 100.0 * (1.0 - improvement));
                    r.face = std::uint8_t(f);
                    ds.rows.push_back(r);
                }
            }
            ds.rows.push_back(EvalRow("S08@E", 100.0, 10.0));    // held-out: ignored
            ds.rows.push_back(EvalRow("S01", 100.0, 10.0));      // label row: ignored
            Gate0Result g;
            std::string err;
            CHECK(EvaluateGate0(ds, 0.05, g, err));
            CHECK(g.rows == 42);
            CHECK(std::fabs(g.pooledImprovement - improvement) < 1e-12);
            CHECK(g.nothingToLearn == (improvement < 0.05));
            CHECK(WriteGate0Json(dir / "gate0.json", g, err));
            const std::vector<char> jb = Slurp(dir / "gate0.json");
            const std::string js(jb.begin(), jb.end());
            CHECK(js.find(improvement < 0.05 ? "NOTHING TO LEARN" : "PASS") != std::string::npos);
        }
        DsbDataset empty;
        Gate0Result g;
        std::string err;
        CHECK(!EvaluateGate0(empty, 0.05, g, err));
        std::error_code ec;
        fs::remove_all(dir, ec);
    }

    // ---- variants: seed scheme -----------------------------------------------------------------
    {
        std::vector<DsbSceneSpec> scenes;
        std::string sceneErr;
        CHECK(LoadSceneSpecs("playground/34_directional_scene_buckets/configs/scenes.json", scenes, sceneErr));
        int heldOutParts = 0;
        for (const DsbSceneSpec& s : scenes) {
            if (s.id != "S08" && s.id != "S09" && s.id != "S10") continue;
            for (const auto& part : s.parts) {
                CHECK(part.layoutSeed >= kHeldOutSeedFloor);
                ++heldOutParts;
            }
        }
        CHECK(heldOutParts == 4);
        for (int b = 1; b <= 7; ++b)
            for (int v = 1; v <= 16; ++v) {
                CHECK(VariantRngSeed(b, v) < kHeldOutSeedFloor);
                for (std::size_t p = 0; p < 3; ++p) CHECK(VariantLayoutSeed(b, v, p) < kHeldOutSeedFloor);
            }
        const VariantDraw d1 = DrawVariant(3, 5), d2 = DrawVariant(3, 5), d3 = DrawVariant(3, 6);
        CHECK(d1.q.x == d2.q.x && d1.instFactor == d2.instFactor && d1.scale.y == d2.scale.y);
        CHECK(d1.q.x != d3.q.x || d1.instFactor != d3.instFactor);
        const float n = d1.q.x * d1.q.x + d1.q.y * d1.q.y + d1.q.z * d1.q.z + d1.q.w * d1.q.w;
        CHECK(std::fabs(n - 1.0f) < 1e-5f);
        CHECK(d1.instFactor >= 0.75 && d1.instFactor <= 1.25 && d1.extentFactor >= 0.8 && d1.extentFactor <= 1.2);
        CHECK(d1.scale.x >= 0.8f && d1.scale.x <= 1.25f);
        DsbSceneSpec base;
        base.id = "S03";
        base.parts.push_back({"bunny", "x.obj", "00", 256, nosp::benchmark::SceneDistribution::UNIFORM_BOX, 2003, 10.0f});
        CHECK(ApplyVariant(base, 3, 0).id == "S03" && ApplyVariant(base, 3, 0).parts[0].layoutSeed == 2003);
        const DsbSceneSpec v = ApplyVariant(base, 3, 4);
        CHECK(v.id == "V03_04" && v.parts[0].layoutSeed == 30004);
    }

    std::printf(g_fails ? "dsb_collect: %d FAILED\n" : "dsb_collect: all passed\n", g_fails);
    return g_fails ? 1 : 0;
}
