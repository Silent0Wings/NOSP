// Directional Scene Buckets (idea 34), Stage 2 Items 5-7: label collection, variant generation, Gate 0.
//
//   dsb_collect --split train|benchmark --out X.nospdsb [--scenes S.json] [--variants V.json]
//               [--pose-set label|eval] [--directions N] [--gridM M] [--eval-directions N] [--eval-gridM M]
//               [--threads T] [--ids S01,S02] [--faces 0,2] [--smoke] [--repo-root DIR]
//   dsb_collect gen-variants --scenes S.json --out V.json     (writes the 17-per-train-base variants file)
//   dsb_collect gate0 --in benchmark.nospdsb [--out gate0.json] [--threshold 0.05]
//
// --split train      : every scene of --variants (119 scenes = 7 bases x 17), P_L search.
// --split benchmark  : every scene of --scenes (10 scenes; filter with --ids), P_L search, plus the "<id>@E" rows
//                      (P_L winner rebuilt and scored on P_E) that Gate 0 reads. Held-out rows go to their own file
//                      by running it twice with --ids S08,S09,S10 / --ids S01,...,S07.
// Exit codes: 0 ok, 1 error / usage, 4 Gate 0 "NOTHING TO LEARN".
#include "nosp/dsb/DsbCollect.hpp"

#include <chrono>
#include <filesystem>
#include <map>
#include <set>

namespace fs = std::filesystem;
using namespace nosp::dsb;

namespace {

struct Args {
    std::string mode = "collect";
    std::map<std::string, std::string> kv;
    bool smoke = false;
    bool Has(const std::string& k) const { return kv.count(k) != 0; }
    std::string Get(const std::string& k, const std::string& d = "") const {
        auto it = kv.find(k);
        return it == kv.end() ? d : it->second;
    }
};

bool Parse(int argc, char** argv, Args& a, std::string& err) {
    int i = 1;
    if (i < argc && argv[i][0] != '-') a.mode = argv[i++];
    for (; i < argc; ++i) {
        const std::string k = argv[i];
        if (k == "--smoke") { a.smoke = true; continue; }
        if (k.rfind("--", 0) != 0 || i + 1 >= argc) { err = "bad argument: " + k; return false; }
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

int Fail(const std::string& m) { std::fprintf(stderr, "dsb_collect: %s\n", m.c_str()); return 1; }

// ---- gen-variants -------------------------------------------------------------------------------
int GenVariants(const Args& a) {
    const fs::path repo = a.Get("repo-root", ".");
    const fs::path scenes = a.Get("scenes", "playground/34_directional_scene_buckets/configs/scenes.json");
    const fs::path out = a.Get("out", "playground/34_directional_scene_buckets/configs/variants.json");
    std::vector<DsbSceneSpec> specs;
    std::string err;
    if (!LoadSceneSpecs(scenes, specs, err)) return Fail(err);
    nlohmann::json raw;
    { std::ifstream f(scenes); raw = nlohmann::json::parse(f); }
    nlohmann::json outScenes = nlohmann::json::array();
    for (std::size_t si = 0; si < specs.size(); ++si) {
        const nlohmann::json& jb = raw["scenes"][si];
        if (jb.at("split").get<std::string>() != "train") continue;
        const int bn = BaseNumberOf(specs[si].id);
        for (int v = 0; v <= 16; ++v) {
            DsbSceneSpec s;
            double shrink = 1.0;
            DsbScene probe;
            for (int tries = 0;; ++tries) {
                s = ApplyVariant(specs[si], bn, v, shrink);
                if (AssembleScene(s, repo, probe, err)) break;
                if (v == 0 || tries >= 40 || err.find("budget") == std::string::npos) return Fail(err);
                shrink *= 0.9;
            }
            nlohmann::json j;
            j["id"] = s.id;
            j["split"] = "train";
            j["base"] = specs[si].id;
            j["variant"] = v;
            j["triangles"] = probe.tris.size();
            j["rotation"] = {s.rotation.x, s.rotation.y, s.rotation.z, s.rotation.w};
            j["scale"] = {s.scale.x, s.scale.y, s.scale.z};
            j["parts"] = nlohmann::json::array();
            for (std::size_t p = 0; p < s.parts.size(); ++p) {
                nlohmann::json jp = jb["parts"][p];   // keeps catalogName/path/sha256/layout
                jp["instanceCount"] = s.parts[p].instanceCount;
                jp["layoutSeed"] = s.parts[p].layoutSeed;
                jp["extent"] = s.parts[p].extent;
                j["parts"].push_back(jp);
            }
            outScenes.push_back(j);
            std::fprintf(stderr, "[gen-variants] %s (%zu tris)\n", s.id.c_str(), probe.tris.size());
        }
    }
    nlohmann::json doc;
    doc["schema"] = "dsb-scenes-v1";
    doc["triangleBudget"] = kDsbTriangleBudget;
    doc["seedScheme"] = "variant v of base b: mt19937_64 seed b*1000003+v; layoutSeed(part p)=10000*b+v+1000*p; held-out seeds >= 9000000. See DsbCollect.hpp.";
    doc["scenes"] = outScenes;
    std::ofstream f(out, std::ios::binary | std::ios::trunc);
    if (!f) return Fail("cannot write " + out.string());
    f << doc.dump(2) << "\n";
    std::printf("wrote %zu variant scenes to %s\n", outScenes.size(), out.string().c_str());
    return 0;
}

// ---- gate0 -------------------------------------------------------------------------------------
int RunGate0Dataset(const DsbDataset& ds, const fs::path& jsonOut, double threshold) {
    Gate0Result g;
    std::string err;
    if (!EvaluateGate0(ds, threshold, g, err)) return Fail(err);
    if (!WriteGate0Json(jsonOut, g, err)) return Fail(err);
    std::printf("gate0: pooled mean ray-composite improvement %.3f %% over %zu (scene, face) rows (threshold %.1f %%)\n",
                100.0 * g.pooledImprovement, g.rows, 100.0 * g.threshold);
    for (const auto& p : g.perScene) std::printf("  %s  %.3f %%\n", p.first.c_str(), 100.0 * p.second);
    if (g.nothingToLearn) { std::printf("NOTHING TO LEARN\n"); return 4; }
    std::printf("gate0: PASS\n");
    return 0;
}

int Gate0(const Args& a) {
    if (!a.Has("in")) return Fail("gate0 needs --in FILE.nospdsb");
    DsbDataset ds;
    std::string err;
    if (!LoadDsbDataset(a.Get("in"), ds, err)) return Fail(err);
    fs::path out = a.Has("out") ? fs::path(a.Get("out")) : fs::path(a.Get("in")).parent_path() / "gate0.json";
    return RunGate0Dataset(ds, out, std::stod(a.Get("threshold", "0.05")));
}

// ---- collect -----------------------------------------------------------------------------------
bool ExeSha(const char* argv0, std::array<std::uint8_t, 32>& out) {
    for (const std::string& cand : {std::string(argv0), std::string(argv0) + ".exe"}) {
        std::string hex, e;
        if (fs::exists(cand) && nosp::spatial::ComputeFileSha256Hex(cand, hex, &e) && hex.size() >= 64) {
            for (int i = 0; i < 32; ++i) out[i] = std::uint8_t(std::stoi(hex.substr(2 * i, 2), nullptr, 16));
            return true;
        }
    }
    return false;
}

int Collect(const Args& a, const char* argv0) {
    const auto t0 = std::chrono::steady_clock::now();
    const fs::path repo = a.Get("repo-root", ".");
    const std::string pdir = "playground/34_directional_scene_buckets/";
    std::string split = a.Get("split", a.smoke ? "benchmark" : "");
    if (split != "train" && split != "benchmark") return Fail("--split train|benchmark is required");
    CollectOptions opt = a.smoke ? SmokeOptions() : CollectOptions{};
    const std::string poseSet = a.Get("pose-set", "label");
    if (poseSet != "label" && poseSet != "eval") return Fail("--pose-set label|eval");
    opt.searchOnEval = (poseSet == "eval");
    opt.evalRows = (split == "benchmark") && !opt.searchOnEval;
    PoseSetConfig& sp = opt.searchOnEval ? opt.evalPose : opt.labelPose;
    if (a.Has("directions")) sp.directions = std::uint32_t(std::stoul(a.Get("directions")));
    if (a.Has("gridM")) sp.gridM = std::uint32_t(std::stoul(a.Get("gridM")));
    if (a.Has("eval-directions")) opt.evalPose.directions = std::uint32_t(std::stoul(a.Get("eval-directions")));
    if (a.Has("eval-gridM")) opt.evalPose.gridM = std::uint32_t(std::stoul(a.Get("eval-gridM")));
    if (a.Has("faces")) {
        opt.faceMask = 0;
        for (const auto& f : Split(a.Get("faces"))) opt.faceMask |= 1u << (std::stoul(f) % kFaceCount);
    }

    std::vector<DsbSceneSpec> specs;
    std::string err;
    const fs::path file = split == "train" ? fs::path(a.Get("variants", pdir + "configs/variants.json"))
                                           : fs::path(a.Get("scenes", pdir + "configs/scenes.json"));
    if (!LoadSceneSpecs(file, specs, err)) return Fail(err);
    if (a.Has("ids") || a.smoke) {
        const auto ids = Split(a.Get("ids", "S01"));
        const std::set<std::string> want(ids.begin(), ids.end());
        std::vector<DsbSceneSpec> keep;
        for (auto& s : specs) if (want.count(s.id)) keep.push_back(std::move(s));
        specs = std::move(keep);
        if (specs.empty()) return Fail("--ids matched no scene");
    }
    const unsigned hw = std::max(1u, std::thread::hardware_concurrency());
    const unsigned threads = a.smoke ? 1u : unsigned(std::stoul(a.Get("threads", std::to_string(hw))));
    fs::path out = a.Get("out", a.smoke ? "playground/_output/34_directional_scene_buckets/smoke/smoke.nospdsb" : "");
    if (out.empty()) return Fail("--out PATH.nospdsb is required");
    if (out.has_parent_path()) fs::create_directories(out.parent_path());

    std::printf("dsb_collect: split=%s pose-set=%s scenes=%zu threads=%u P_L=%ux3 M=%u P_E=%ux3 M=%u faceMask=0x%02x%s\n",
                split.c_str(), poseSet.c_str(), specs.size(), threads, opt.labelPose.directions, opt.labelPose.gridM,
                opt.evalPose.directions, opt.evalPose.gridM, opt.faceMask, a.smoke ? " SMOKE" : "");
    std::vector<DsbRow> rows;
    if (!CollectAll(specs, repo, opt, threads, rows, err, true)) return Fail(err);

    DsbDataset ds;
    ds.configHash = HashText(ConfigText(opt, split));
    ExeSha(argv0, ds.binarySha256);
    ds.rows = std::move(rows);
    if (!SaveDsbDataset(out, ds, err)) return Fail(err);

    fs::path csv = out;
    csv.replace_extension(".csv");
    {
        std::ofstream f(csv, std::ios::trunc);
        f << "scene,face,winner,winner_ray,static_ray,improvement,winner_cull,static_cull,ties,searched,refused\n";
        for (const DsbRow& r : ds.rows) {
            const std::string id(r.sceneId, strnlen(r.sceneId, sizeof r.sceneId));
            const bool ev = id.size() > 2 && id.compare(id.size() - 2, 2, "@E") == 0;
            double wRay = 0, wCull = 0;
            std::size_t refused = 0;
            for (const auto& c : r.searched) {
                refused += c.refused;
                if (ev ? (&c == &r.searched[1]) : (c.candidateId == r.winnerCandidate)) { wRay = c.rayComposite; wCull = c.cullTests; }
            }
            f << id << ',' << int(r.face) << ',' << r.winnerCandidate << ',' << wRay << ',' << r.staticRay << ','
              << (r.staticRay > 0 ? 1.0 - wRay / r.staticRay : 0.0) << ',' << wCull << ',' << r.staticCull << ','
              << r.tieIds.size() << ',' << r.searched.size() << ',' << refused << '\n';
        }
    }
    const double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::printf("wrote %zu rows to %s (+ %s) in %.1f s\n", ds.rows.size(), out.string().c_str(), csv.string().c_str(), secs);
    if (a.smoke) {
        // Smoke: the Gate 0 verdict is informational only (S01 alone is not the 7-scene pool).
        DsbDataset back;
        if (!LoadDsbDataset(out, back, err)) return Fail("smoke reload: " + err);
        Gate0Result g;
        if (EvaluateGate0(back, 0.05, g, err)) {
            std::printf("smoke gate0 (informational): pooled improvement %.3f %% -> %s\n", 100 * g.pooledImprovement,
                        g.nothingToLearn ? "NOTHING TO LEARN" : "PASS");
        }
        for (const DsbRow& r : back.rows) {
            std::printf("  %-8s face %d  winner %u  searched %zu  ties %zu  static %.2f\n", r.sceneId, int(r.face),
                        r.winnerCandidate, r.searched.size(), r.tieIds.size(), r.staticRay);
        }
        std::printf("smoke %s (%.1f s)\n", secs < 30.0 ? "OK" : "SLOW", secs);
    }
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    Args a;
    std::string err;
    if (!Parse(argc, argv, a, err)) return Fail(err);
    if (a.mode == "gen-variants") return GenVariants(a);
    if (a.mode == "gate0") return Gate0(a);
    if (a.mode == "collect") return Collect(a, argv[0]);
    return Fail("unknown mode " + a.mode);
}
