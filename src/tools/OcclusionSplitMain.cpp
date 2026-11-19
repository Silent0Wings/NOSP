// nosp_occ_split -- idea 19 (occlusion-aware near/far split) Phase I CLI.
// Plan: .ignore/implementation/plan_occlusion_aware_near_far_split.md
//   Stage 2 Item 5 (modes), Stage 0 (G1 gate), Stage 3 Item 3 (resolution sweep),
//   Stage 0 Item 2 (B-sensitivity smoke).
//
// Modes
//   audit  G1 headroom gate: per mesh x resolution x budget, the exact Stage A
//          depth-cut ORACLE (S_ff, P) over N seeded orbit views, plus the
//          lossless / ceiling reference. Writes occ_split_audit.{md,csv,json}.
//   curve  The 64-station S/P/J curve per view -> occ_split_curve.csv.
//   datagen  NOT IMPLEMENTED: the plan names the .nospocc v1 fields but not the
//          byte layout, so the mode refuses (exit 3) rather than guess a format.
//
// Exit codes (repo convention): 0 PASS / ok, 4 G1 FAIL, 3 usage, 2 input error.
//
// Gate verdict is taken on the PRIMARY combination (first --resolution, first
// --budget) over every requested mesh; other combinations are reported as
// context (sweep / B-sensitivity). Output files contain no timings, so two runs
// with the same flags are byte-identical.
//
// NOT built here: the tilted-oracle audit (Stage 2 Item 4a) because the Phase I
// library has no ExactTiltedCut; a G1 FAIL says so instead of running it.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/MeshWindingCheck.hpp"
#include "nosp/spatial/NearFarSplitScore.hpp"
#include "nosp/spatial/OcclusionSplitOracle.hpp"
#include "nosp/spatial/VisibilityIdBuffer.hpp"

#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <limits>
#include <map>
#include <sstream>
#include <string>
#include <vector>

using namespace nosp::spatial;

namespace {

/// JSON string body: escapes quotes, backslashes (Windows paths) and control bytes.
std::string JsonEscape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8);
    for (const char ch : s) {
        const unsigned char c = static_cast<unsigned char>(ch);
        if (ch == '"' || ch == '\\') { out += '\\'; out += ch; }
        else if (c < 0x20) { char buf[8]; std::snprintf(buf, sizeof(buf), "\\u%04x", c); out += buf; }
        else out += ch;
    }
    return out;
}

constexpr int kExitOk = 0;
constexpr int kExitInput = 2;
constexpr int kExitUsage = 3;
constexpr int kExitGateFail = 4;
constexpr int kStations = 64;

// ---------------------------------------------------------------- arguments
struct Args {
    std::string mode;
    std::map<std::string, std::string> kv;
    std::map<std::string, bool> used;
    std::string error;

    bool Has(const std::string& k) { used[k] = true; return kv.count(k) != 0; }
    std::string Str(const std::string& k, const std::string& d) {
        used[k] = true;
        auto it = kv.find(k);
        return it == kv.end() ? d : it->second;
    }
};

bool ParseArgs(int argc, char** argv, Args& a) {
    if (argc < 2) { a.error = "missing mode (audit | curve | datagen)"; return false; }
    a.mode = argv[1];
    for (int i = 2; i < argc; ++i) {
        std::string s = argv[i];
        if (s.rfind("--", 0) != 0) { a.error = "unexpected argument '" + s + "'"; return false; }
        s = s.substr(2);
        const bool boolFlag = (s == "smoke");
        if (boolFlag) { a.kv[s] = "1"; continue; }
        if (i + 1 >= argc) { a.error = "--" + s + " needs a value"; return false; }
        a.kv[s] = argv[++i];
    }
    return true;
}

std::vector<std::string> Split(const std::string& s) {
    std::vector<std::string> out;
    std::string cur;
    for (char c : s) {
        if (c == ',') { out.push_back(cur); cur.clear(); }
        else cur.push_back(c);
    }
    out.push_back(cur);
    return out;
}

bool ParseUInt(const std::string& s, std::uint64_t& v) {
    if (s.empty()) return false;
    char* end = nullptr;
    errno = 0;
    const unsigned long long x = std::strtoull(s.c_str(), &end, 10);
    if (*end != '\0' || errno != 0 || s[0] == '-') return false;
    v = x;
    return true;
}

bool ParseDouble(const std::string& s, double& v) {
    if (s.empty()) return false;
    char* end = nullptr;
    const double x = std::strtod(s.c_str(), &end);
    if (*end != '\0' || !std::isfinite(x)) return false;
    v = x;
    return true;
}

// ---------------------------------------------------------------- statistics
double Percentile(std::vector<double> v, double q) {
    if (v.empty()) return std::numeric_limits<double>::quiet_NaN();
    std::sort(v.begin(), v.end());
    const double pos = q * double(v.size() - 1);
    const std::size_t lo = std::size_t(std::floor(pos));
    const std::size_t hi = std::min(v.size() - 1, lo + 1);
    return v[lo] + (v[hi] - v[lo]) * (pos - double(lo));
}

std::string Num(double v) {
    if (!std::isfinite(v)) return "nan";
    char b[48];
    std::snprintf(b, sizeof b, "%.6g", v);
    return b;
}

// ---------------------------------------------------------------- meshes
struct OccMesh {
    std::string name;
    std::string path;
    std::vector<Triangle> tris; ///< winding-repaired
    Vector3 center{};
    float radius = 1.0f;
    BoundingBox bounds{};
    WindingReport winding{};
};

bool LoadMesh(const std::string& spec, OccMesh& m, std::string& err) {
    std::string rel;
    if (spec == "bunny") rel = "external/3d/bunny.obj.txt";
    else if (spec == "dragon_res4") rel = "external/3d/dragon_res4.obj.txt";
    else rel = spec;
    m.name = (spec == "bunny" || spec == "dragon_res4")
                 ? spec
                 : std::filesystem::path(spec).stem().string();
    const std::string path = nosp::render::ResolveAssetPath(rel);
    if (path.empty()) { err = "mesh not found: " + rel; return false; }
    m.path = rel;
    auto load = nosp::render::LoadObjMesh(path);
    if (!load.ok || load.mesh.Empty()) { err = "cannot load mesh: " + path; return false; }
    m.center = load.mesh.Center();
    m.radius = load.mesh.BoundingRadius();
    m.bounds = load.mesh.bounds;
    m.winding = MeshWindingCheck::CheckAndRepair(load.mesh.triangles, m.tris);
    return true;
}

struct View {
    ViewFrame frame;
    Frustum frustum;
};

std::vector<View> MakeViews(const OccMesh& m, int count, float fovy, std::uint64_t seed) {
    nosp::camera::OrbitParams op;
    op.count = count;
    op.fovyDeg = fovy;
    op.relaxSeed = seed;
    std::vector<View> out;
    for (const auto& p : nosp::camera::OrbitRig::Generate(m.bounds, op)) {
        const float dist = Vector3Distance(p.position, m.center);
        const float nearD = std::max(1e-3f * dist, 0.5f * (dist - m.radius));
        const float farD = dist + 2.0f * m.radius;
        View v;
        v.frame = VisibilityIdBuffer::MakeFrame(p.position, p.target, p.up, fovy, nearD, farD);
        Camera3D cam = p.camera;
        cam.fovy = fovy;
        v.frustum = nosp::render::MakeFrustumFromCamera(cam, 1.0f, nearD, farD);
        out.push_back(v);
    }
    return out;
}

// Per-(mesh, resolution) workspace: renders one view and gathers stats.
struct Workspace {
    std::vector<std::uint32_t> ids;
    std::vector<float> depth;
    std::vector<TriangleViewStats> stats;
    std::vector<float> keys;
    std::vector<std::uint32_t> scratch;
    std::uint32_t R = 0;

    Workspace(std::size_t tris, std::uint32_t res)
        : ids(std::size_t(res) * res), depth(std::size_t(res) * res), stats(tris), keys(tris),
          scratch(tris), R(res) {}

    bool Prepare(const OccMesh& m, const View& v) {
        IdBufferView buf{ ids, depth, R };
        if (!VisibilityIdBuffer::Render(m.tris, v.frame, { R }, buf)) return false;
        NearFarSplitScore::Gather(m.tris, buf, v.frustum, v.frame, stats);
        return true;
    }
};

// ---------------------------------------------------------------- audit
struct Row {
    std::string mesh;
    std::uint32_t R = 0;
    double B = 0;
    std::size_t view = 0;
    std::uint64_t covered = 0;
    double S = 0, Sall = 0, P = 0, J = 0, Sceil = 0, Slossless = 0, tStar = 0;
    int feasible = 0;
};

struct Combo {
    std::string mesh;
    std::uint32_t R = 0;
    double B = 0;
    std::size_t evaluated = 0, degenerate = 0, feasible = 0;
    double medS = 0, medP = 0, p95P = 0, p99P = 0, maxP = 0, medCeil = 0, medLossless = 0, medSall = 0,
           medT = 0;
    bool pass = false;
    std::string failing;
};

struct Gate {
    double sffFloor = 0.15, p95Cap = 0.02, p99Cap = 0.05;
};

double Median(const std::vector<double>& v) { return Percentile(v, 0.5); }

int RunAudit(const std::vector<OccMesh>& meshes, const std::vector<std::uint32_t>& resolutions,
             const std::vector<double>& budgets, std::size_t viewCount, std::uint64_t seed, float fovy,
             const Gate& gate, bool smoke, const std::string& outDir) {
    std::vector<Row> rows;
    std::vector<Combo> combos;
    for (const OccMesh& m : meshes) {
        const std::vector<View> views = MakeViews(m, int(viewCount), fovy, seed);
        for (std::uint32_t R : resolutions) {
            Workspace ws(m.tris.size(), R);
            std::vector<std::vector<double>> S(budgets.size()), Sall(budgets.size()), P(budgets.size()),
                ceil(budgets.size()), lossless(budgets.size()), tstar(budgets.size());
            std::vector<Combo> cs(budgets.size());
            for (std::size_t b = 0; b < budgets.size(); ++b) {
                cs[b].mesh = m.name; cs[b].R = R; cs[b].B = budgets[b];
            }
            for (std::size_t vi = 0; vi < views.size(); ++vi) {
                if (!ws.Prepare(m, views[vi])) {
                    for (auto& c : cs) ++c.degenerate;
                    continue;
                }
                // depth range of frustum survivors for tNorm
                float dmin = std::numeric_limits<float>::infinity(), dmax = -dmin;
                for (const auto& s : ws.stats) {
                    if (!s.frustumSurvivor) continue;
                    dmin = std::min(dmin, s.centroidDepth);
                    dmax = std::max(dmax, s.centroidDepth);
                }
                const float lossless0 = OcclusionSplitOracle::CeilingSkip(ws.stats, 0.0f, ws.scratch);
                for (std::size_t b = 0; b < budgets.size(); ++b) {
                    const float B = float(budgets[b]);
                    const KeyCut cut = OcclusionSplitOracle::ExactDepthCut(ws.stats, B, ws.keys, ws.scratch);
                    if (cut.score.degenerate) { ++cs[b].degenerate; continue; }
                    const float ceilS = OcclusionSplitOracle::CeilingSkip(ws.stats, B, ws.scratch);
                    double t = 0.0;
                    if (dmax > dmin && std::isfinite(cut.tau)) {
                        t = std::clamp((double(-cut.tau) - double(dmin)) / (double(dmax) - double(dmin)),
                                       0.0, 1.0);
                    } else if (!std::isfinite(cut.tau)) {
                        t = 0.0;
                    }
                    Row r;
                    r.mesh = m.name; r.R = R; r.B = budgets[b]; r.view = vi;
                    r.covered = cut.score.coveredPixels;
                    r.S = cut.score.skipped; r.Sall = cut.score.skippedAll; r.P = cut.score.pixelLoss;
                    r.J = cut.score.visObjective; r.Sceil = ceilS; r.Slossless = lossless0;
                    r.tStar = t; r.feasible = cut.feasible ? 1 : 0;
                    rows.push_back(r);
                    S[b].push_back(r.S); Sall[b].push_back(r.Sall); P[b].push_back(r.P);
                    ceil[b].push_back(r.Sceil); lossless[b].push_back(r.Slossless); tstar[b].push_back(t);
                    ++cs[b].evaluated;
                    cs[b].feasible += r.feasible;
                }
            }
            for (std::size_t b = 0; b < budgets.size(); ++b) {
                Combo& c = cs[b];
                c.medS = Median(S[b]); c.medSall = Median(Sall[b]); c.medP = Median(P[b]);
                c.p95P = Percentile(P[b], 0.95); c.p99P = Percentile(P[b], 0.99);
                c.maxP = P[b].empty() ? std::numeric_limits<double>::quiet_NaN()
                                      : *std::max_element(P[b].begin(), P[b].end());
                c.medCeil = Median(ceil[b]); c.medLossless = Median(lossless[b]); c.medT = Median(tstar[b]);
                const float Bf = float(c.B);
                c.pass = c.evaluated > 0 && c.medP <= double(Bf) && c.p95P <= gate.p95Cap &&
                         c.p99P <= gate.p99Cap && c.medS >= gate.sffFloor;
                std::string f;
                if (c.evaluated == 0) f = "no evaluable view";
                else {
                    if (!(c.medP <= double(Bf))) f += "median P > B; ";
                    if (!(c.p95P <= gate.p95Cap)) f += "p95 P > cap95; ";
                    if (!(c.p99P <= gate.p99Cap)) f += "p99 P > cap99; ";
                    if (!(c.medS >= gate.sffFloor)) f += "median S_ff < floor; ";
                }
                c.failing = f;
                combos.push_back(c);
            }
        }
    }

    // Verdict: primary combination (first R, first B) for every mesh.
    bool verdict = true;
    for (const Combo& c : combos) {
        if (c.R == resolutions.front() && c.B == budgets.front() && !c.pass) verdict = false;
    }
    const std::string status = smoke ? (verdict ? "PASS (smoke, not a result)" : "FAIL (smoke, not a result)")
                                     : (verdict ? "PASS" : "FAIL");

    std::error_code ec;
    std::filesystem::create_directories(outDir, ec);
    const std::filesystem::path dir(outDir);

    {
        std::ofstream f(dir / "occ_split_audit.csv", std::ios::binary);
        if (!f) { std::fprintf(stderr, "audit: cannot write under %s\n", outDir.c_str()); return kExitInput; }
        f << "mesh,resolution,budget,view,covered,S_ff,S_all,P,J,S_ceil,S_lossless,t_star,feasible\n";
        for (const Row& r : rows) {
            f << r.mesh << ',' << r.R << ',' << Num(r.B) << ',' << r.view << ',' << r.covered << ','
              << Num(r.S) << ',' << Num(r.Sall) << ',' << Num(r.P) << ',' << Num(r.J) << ','
              << Num(r.Sceil) << ',' << Num(r.Slossless) << ',' << Num(r.tStar) << ',' << r.feasible << '\n';
        }
    }
    {
        std::ofstream f(dir / "occ_split_audit.json", std::ios::binary);
        f << "{\n  \"mode\": \"audit\",\n  \"verdict\": \"" << status << "\",\n"
          << "  \"seed\": " << seed << ",\n  \"views\": " << viewCount << ",\n  \"fovy_deg\": " << Num(fovy)
          << ",\n  \"smoke\": " << (smoke ? "true" : "false") << ",\n"
          << "  \"gate\": {\"sff_floor\": " << Num(gate.sffFloor) << ", \"p95_cap\": " << Num(gate.p95Cap)
          << ", \"p99_cap\": " << Num(gate.p99Cap) << ", \"primary_resolution\": " << resolutions.front()
          << ", \"primary_budget\": " << Num(budgets.front()) << "},\n"
          << "  \"tilted_audit\": \"not implemented (no ExactTiltedCut in the Phase I library)\",\n"
          << "  \"meshes\": [\n";
        for (std::size_t i = 0; i < meshes.size(); ++i) {
            const WindingReport& w = meshes[i].winding;
            f << "    {\"name\": \"" << meshes[i].name << "\", \"path\": \"" << JsonEscape(meshes[i].path)
              << "\", \"triangles\": " << meshes[i].tris.size() << ", \"winding_consistent\": "
              << (w.consistent ? "true" : "false") << ", \"flipped\": " << w.flippedCount
              << ", \"boundary_edges\": " << w.boundaryEdges << ", \"non_manifold_edges\": "
              << w.nonManifoldEdges << ", \"outward\": " << (w.outward ? "true" : "false") << "}"
              << (i + 1 < meshes.size() ? "," : "") << "\n";
        }
        f << "  ],\n  \"combos\": [\n";
        for (std::size_t i = 0; i < combos.size(); ++i) {
            const Combo& c = combos[i];
            f << "    {\"mesh\": \"" << c.mesh << "\", \"resolution\": " << c.R << ", \"budget\": " << Num(c.B)
              << ", \"evaluated\": " << c.evaluated << ", \"degenerate\": " << c.degenerate
              << ", \"feasible\": " << c.feasible << ", \"median_S_ff\": " << Num(c.medS)
              << ", \"median_S_all\": " << Num(c.medSall) << ", \"median_P\": " << Num(c.medP)
              << ", \"p95_P\": " << Num(c.p95P) << ", \"p99_P\": " << Num(c.p99P)
              << ", \"max_P\": " << Num(c.maxP) << ", \"median_S_ceil\": " << Num(c.medCeil)
              << ", \"median_S_lossless\": " << Num(c.medLossless) << ", \"median_t_star\": " << Num(c.medT)
              << ", \"pass\": " << (c.pass ? "true" : "false") << "}"
              << (i + 1 < combos.size() ? "," : "") << "\n";
        }
        f << "  ]\n}\n";
    }
    {
        std::ofstream f(dir / "occ_split_audit.md", std::ios::binary);
        f << "# nosp_occ_split audit (G1 headroom, Stage A depth-cut oracle)\n\n"
          << "Verdict: **" << status << "** (primary: R=" << resolutions.front() << ", B=" << Num(budgets.front())
          << "; every mesh must pass)\n\n"
          << "Seed " << seed << ", " << viewCount << " views per mesh, fovy " << Num(fovy)
          << " deg. Gate: median P <= B, p95 P <= " << Num(gate.p95Cap) << ", p99 P <= " << Num(gate.p99Cap)
          << ", median S_ff >= " << Num(gate.sffFloor) << ".\n\n"
          << "## Meshes (winding check)\n\n| mesh | tris | consistent | flipped | boundary edges | non-manifold | outward |\n"
          << "|---|---|---|---|---|---|---|\n";
        for (const OccMesh& m : meshes) {
            f << "| " << m.name << " | " << m.tris.size() << " | " << (m.winding.consistent ? "yes" : "no")
              << " | " << m.winding.flippedCount << " | " << m.winding.boundaryEdges << " | "
              << m.winding.nonManifoldEdges << " | " << (m.winding.outward ? "yes" : "no") << " |\n";
        }
        f << "\n## Combinations\n\n| mesh | R | B | n | feasible | med S_ff | med S_all | med P | p95 P | p99 P | max P "
             "| med S_ceil | med S_lossless | med t* | pass |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n";
        for (const Combo& c : combos) {
            f << "| " << c.mesh << " | " << c.R << " | " << Num(c.B) << " | " << c.evaluated << " | " << c.feasible
              << " | " << Num(c.medS) << " | " << Num(c.medSall) << " | " << Num(c.medP) << " | " << Num(c.p95P)
              << " | " << Num(c.p99P) << " | " << Num(c.maxP) << " | " << Num(c.medCeil) << " | "
              << Num(c.medLossless) << " | " << Num(c.medT) << " | " << (c.pass ? "yes" : "NO") << " |\n";
        }
        bool anyFail = false;
        for (const Combo& c : combos) anyFail = anyFail || !c.pass;
        if (anyFail) {
            f << "\nFailing combinations:\n\n";
            for (const Combo& c : combos) {
                if (!c.pass) f << "- " << c.mesh << " R=" << c.R << " B=" << Num(c.B) << ": " << c.failing << "\n";
            }
        }
        f << "\nNotes: S_lossless here is the per-triangle P=0 reference (front-facing visible-pixel-free "
             "fraction, CeilingSkip at B=0), not the cluster Hi-Z reference of the plan. S_ceil is the best "
             "any per-triangle rule reaches at B. The tilted-oracle audit is not implemented (the library "
             "has no ExactTiltedCut); on a FAIL it is the next step.\n";
    }
    std::printf("occ_split audit: %s\n", status.c_str());
    for (const Combo& c : combos) {
        std::printf("  %-12s R=%-5u B=%-8s n=%-5zu medS_ff=%s medP=%s p95P=%s p99P=%s ceil=%s lossless=%s %s\n",
                    c.mesh.c_str(), c.R, Num(c.B).c_str(), c.evaluated, Num(c.medS).c_str(),
                    Num(c.medP).c_str(), Num(c.p95P).c_str(), Num(c.p99P).c_str(), Num(c.medCeil).c_str(),
                    Num(c.medLossless).c_str(), c.pass ? "pass" : "fail");
    }
    return verdict ? kExitOk : kExitGateFail;
}

// ---------------------------------------------------------------- curve
int RunCurve(const std::vector<OccMesh>& meshes, const std::vector<std::uint32_t>& resolutions,
             std::size_t viewCount, std::uint64_t seed, float fovy, const std::string& outDir) {
    std::error_code ec;
    std::filesystem::create_directories(outDir, ec);
    std::ofstream f(std::filesystem::path(outDir) / "occ_split_curve.csv", std::ios::binary);
    if (!f) { std::fprintf(stderr, "curve: cannot write under %s\n", outDir.c_str()); return kExitInput; }
    f << "mesh,resolution,view,station,t,depth,S_ff,P,J\n";
    for (const OccMesh& m : meshes) {
        const std::vector<View> views = MakeViews(m, int(viewCount), fovy, seed);
        for (std::uint32_t R : resolutions) {
            Workspace ws(m.tris.size(), R);
            for (std::size_t vi = 0; vi < views.size(); ++vi) {
                if (!ws.Prepare(m, views[vi])) continue;
                float dmin = std::numeric_limits<float>::infinity(), dmax = -dmin;
                for (std::size_t u = 0; u < ws.stats.size(); ++u) {
                    ws.keys[u] = -ws.stats[u].centroidDepth;
                    if (!ws.stats[u].frustumSurvivor) continue;
                    dmin = std::min(dmin, ws.stats[u].centroidDepth);
                    dmax = std::max(dmax, ws.stats[u].centroidDepth);
                }
                if (!(dmax >= dmin)) continue; // no survivor
                // Station i: t = i/63; depth d = dmin + t (dmax - dmin); near iff centroidDepth <= d.
                for (int i = 0; i < kStations; ++i) {
                    const double t = double(i) / double(kStations - 1);
                    const float d = dmin + float(t) * (dmax - dmin);
                    const NearFarScore sc = NearFarSplitScore::EvaluateKey(ws.stats, ws.keys, -d);
                    f << m.name << ',' << R << ',' << vi << ',' << i << ',' << Num(t) << ',' << Num(d) << ','
                      << Num(sc.skipped) << ',' << Num(sc.pixelLoss) << ',' << Num(sc.visObjective) << '\n';
                }
            }
        }
    }
    std::printf("occ_split curve: wrote %s\n", (std::filesystem::path(outDir) / "occ_split_curve.csv").string().c_str());
    return kExitOk;
}

int Usage(const std::string& why) {
    if (!why.empty()) std::fprintf(stderr, "nosp_occ_split: %s\n", why.c_str());
    std::fprintf(stderr,
                 "usage: nosp_occ_split <audit|curve|datagen> [options]\n"
                 "  --mesh LIST        bunny | dragon_res4 | PATH, comma separated (default bunny,dragon_res4)\n"
                 "  --resolution LIST  ID-buffer sizes, e.g. 128,256,512,1024 (default 512)\n"
                 "  --budget LIST      pixel-loss budgets B as fractions (default 0.0025; audit only)\n"
                 "  --views N          seeded orbit views per mesh (default 2048; curve 8)\n"
                 "  --seed N           pose seed (default 1337)\n"
                 "  --fov DEG          vertical FOV (default 45)\n"
                 "  --sff-floor X      G2-2 median S_ff floor (default 0.15)\n"
                 "  --p95-cap X        G2-1 p95 cap (default 0.02)\n"
                 "  --p99-cap X        G2-1 p99 cap (default 0.05)\n"
                 "  --out-dir DIR      output directory (default occ_split_out)\n"
                 "  --smoke            tiny run: bunny, R=128, 8 views (flags still override)\n"
                 "exit: 0 PASS, 4 G1 FAIL, 3 usage, 2 input\n");
    return kExitUsage;
}

} // namespace

int main(int argc, char** argv) {
    Args a;
    if (!ParseArgs(argc, argv, a)) return Usage(a.error);
    if (a.mode == "datagen") {
        return Usage("datagen is not implemented: the .nospocc v1 byte layout is not specified in the plan");
    }
    if (a.mode != "audit" && a.mode != "curve") return Usage("unknown mode '" + a.mode + "'");

    const bool smoke = a.Has("smoke");
    const std::string meshArg = a.Str("mesh", smoke ? "bunny" : "bunny,dragon_res4");
    const std::string resArg = a.Str("resolution", smoke ? "128" : "512");
    const std::string budArg = a.Str("budget", "0.0025");
    const std::string viewsArg = a.Str("views", smoke ? "8" : (a.mode == "curve" ? "8" : "2048"));
    const std::string seedArg = a.Str("seed", "1337");
    const std::string fovArg = a.Str("fov", "45");
    const std::string outDir = a.Str("out-dir", "occ_split_out");
    const std::string floorArg = a.Str("sff-floor", "0.15");
    const std::string p95Arg = a.Str("p95-cap", "0.02");
    const std::string p99Arg = a.Str("p99-cap", "0.05");
    for (const auto& kv : a.kv) {
        if (!a.used[kv.first]) return Usage("unknown option --" + kv.first);
    }

    std::vector<std::uint32_t> resolutions;
    for (const auto& s : Split(resArg)) {
        std::uint64_t v;
        if (!ParseUInt(s, v) || v < 16 || v > 4096) return Usage("bad --resolution '" + s + "' (16..4096)");
        resolutions.push_back(std::uint32_t(v));
    }
    std::vector<double> budgets;
    for (const auto& s : Split(budArg)) {
        double v;
        if (!ParseDouble(s, v) || v < 0.0 || v >= 1.0) return Usage("bad --budget '" + s + "' (0 <= B < 1)");
        budgets.push_back(v);
    }
    std::uint64_t views = 0, seed = 0;
    if (!ParseUInt(viewsArg, views) || views == 0 || views > 100000) return Usage("bad --views");
    if (!ParseUInt(seedArg, seed)) return Usage("bad --seed");
    double fov = 0, sffFloor = 0, p95 = 0, p99 = 0;
    if (!ParseDouble(fovArg, fov) || fov <= 1.0 || fov >= 170.0) return Usage("bad --fov");
    if (!ParseDouble(floorArg, sffFloor) || !ParseDouble(p95Arg, p95) || !ParseDouble(p99Arg, p99)) {
        return Usage("bad gate threshold");
    }
    if (outDir.empty()) return Usage("empty --out-dir");

    std::vector<OccMesh> meshes;
    for (const auto& spec : Split(meshArg)) {
        if (spec.empty()) return Usage("empty --mesh entry");
        OccMesh m;
        std::string err;
        if (!LoadMesh(spec, m, err)) {
            std::fprintf(stderr, "nosp_occ_split: %s\n", err.c_str());
            return kExitInput;
        }
        meshes.push_back(std::move(m));
    }

    const auto t0 = std::chrono::steady_clock::now();
    int rc;
    if (a.mode == "audit") {
        Gate g;
        g.sffFloor = sffFloor; g.p95Cap = p95; g.p99Cap = p99;
        rc = RunAudit(meshes, resolutions, budgets, std::size_t(views), seed, float(fov), g, smoke, outDir);
    } else {
        rc = RunCurve(meshes, resolutions, std::size_t(views), seed, float(fov), outDir);
    }
    const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::printf("wall %.2f s\n", sec);
    return rc;
}
