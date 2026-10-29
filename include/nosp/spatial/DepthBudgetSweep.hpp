#pragma once

// DepthBudgetSweep - pure helpers of the asymmetric-split-depth-experiment
// (plan .ignore/implementation/plan_asymmetric_split_depth_experiment.md).
//
// Header-only, standard library only (no nosp_core dependency), so the unit
// tests and the sweep tool share exactly the same code:
//   * far-share pre-gate verdict (median f <= 0.2 on the bunny AND >= 1 contrast mesh);
//   * mode (A) / mode (B) grid enumeration;
//   * equal-node-budget reference choice for mode (B);
//   * Pareto front (two minimised objectives, ties kept);
//   * CSV reading + aggregation of mode A / mode B rows;
//   * the Pareto gate, the equal-budget decision gate, and the REPORT.md writer.
// Every verdict string is produced from the tables, never typed by hand.

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <tuple>
#include <vector>

namespace nosp::spatial::sweep {

inline constexpr double kPreGateMaxMedianFarShare = 0.2;
inline constexpr double kEqualNodeTolerance = 0.02;     // plan: same node count within +-2 %
inline constexpr double kAsymmetryWinMargin = 0.01;     // >= 1 % better than the equal-budget reference
inline constexpr double kParetoCostSlack = 0.01;        // <= 1 % higher mean C/C_SAH
inline constexpr double kParetoSaving = 0.20;           // >= 20 % fewer nodes or less build time
inline constexpr int kMinWinningShells = 2;

[[nodiscard]] inline double Nan() noexcept { return std::nan(""); }

/// Median of the finite values; NaN when there are none. Even count: mean of the middle pair.
[[nodiscard]] inline double Median(std::vector<double> v) {
    v.erase(std::remove_if(v.begin(), v.end(), [](double x) { return !std::isfinite(x); }), v.end());
    if (v.empty()) return Nan();
    std::sort(v.begin(), v.end());
    const std::size_t mid = v.size() / 2;
    return (v.size() % 2 == 1) ? v[mid] : 0.5 * (v[mid - 1] + v[mid]);
}

// ---------------------------------------------------------------- grids

struct GridPoint {
    int kind = 0;       ///< A: 0 = labelled planes (dNear, dFar); B: 0 = leafSize pair, 1 = maxDepth pair
    int nearParam = 0;
    int farParam = 0;
    bool operator==(const GridPoint&) const = default;
};

inline constexpr std::array<int, 6> kLeafSizes{ 1, 2, 4, 8, 16, 32 };
inline constexpr std::array<int, 4> kMaxDepths{ 4, 8, 16, 48 };
inline constexpr int kDefaultLeafSize = 4;
inline constexpr int kDefaultMaxDepth = 48;

/// Mode A: dNear x dFar in {0..3}^2, dNear-major (16 points).
[[nodiscard]] inline std::vector<GridPoint> EnumerateModeA() {
    std::vector<GridPoint> g;
    for (int n = 0; n < 4; ++n)
        for (int f = 0; f < 4; ++f) g.push_back({ 0, n, f });
    return g;
}

/// Mode B: leafSize pairs {1,2,4,8,16,32}^2 at maxDepth 48 (kind 0, 36 points), then
/// maxDepth pairs {4,8,16,48}^2 at leafSize 4 (kind 1, 16 points). The default symmetric
/// build (4,4)/(48,48) appears once in each family (it is the family's own reference).
[[nodiscard]] inline std::vector<GridPoint> EnumerateModeB() {
    std::vector<GridPoint> g;
    for (int n : kLeafSizes)
        for (int f : kLeafSizes) g.push_back({ 0, n, f });
    for (int n : kMaxDepths)
        for (int f : kMaxDepths) g.push_back({ 1, n, f });
    return g;
}

[[nodiscard]] inline const char* ModeBKindName(int kind) { return kind == 0 ? "leaf" : "depth"; }

/// Setting role relative to the symmetric diagonal. Leaf: larger leaf = coarser. Depth: smaller cap = coarser.
[[nodiscard]] inline const char* ModeBRole(int kind, int nearParam, int farParam) {
    if (nearParam == farParam) return "symmetric";
    const bool farCoarser = (kind == 0) ? (farParam > nearParam) : (farParam < nearParam);
    return farCoarser ? "coarse_far" : "coarse_near";
}

/// Equal-node-budget reference: index of the diagonal entry whose node count is within
/// +-tol (relative to \p cellNodes) and closest; ties keep the lowest index; -1 when none.
/// Entries <= 0 are unavailable.
[[nodiscard]] inline int PickNodeRef(const std::vector<double>& diagNodes, double cellNodes,
                                     double tol = kEqualNodeTolerance) {
    if (!(cellNodes > 0.0)) return -1;
    int best = -1;
    double bestRel = 0.0;
    for (std::size_t i = 0; i < diagNodes.size(); ++i) {
        if (!(diagNodes[i] > 0.0)) continue;
        const double rel = std::fabs(diagNodes[i] - cellNodes) / cellNodes;
        if (rel <= tol && (best < 0 || rel < bestRel)) {
            best = static_cast<int>(i);
            bestRel = rel;
        }
    }
    return best;
}

// ---------------------------------------------------------------- Pareto

/// Indices (ascending) of the non-dominated points when both objectives are minimised.
/// p dominates q iff p <= q in both and p < q in at least one, so exact duplicates do
/// not dominate each other and are all kept. Points with a non-finite objective are dropped.
[[nodiscard]] inline std::vector<std::size_t> ParetoFront(const std::vector<std::array<double, 2>>& pts) {
    std::vector<std::size_t> front;
    for (std::size_t i = 0; i < pts.size(); ++i) {
        if (!std::isfinite(pts[i][0]) || !std::isfinite(pts[i][1])) continue;
        bool dominated = false;
        for (std::size_t j = 0; j < pts.size() && !dominated; ++j) {
            if (j == i || !std::isfinite(pts[j][0]) || !std::isfinite(pts[j][1])) continue;
            const bool le = pts[j][0] <= pts[i][0] && pts[j][1] <= pts[i][1];
            const bool lt = pts[j][0] < pts[i][0] || pts[j][1] < pts[i][1];
            dominated = le && lt;
        }
        if (!dominated) front.push_back(i);
    }
    return front;
}

// ---------------------------------------------------------------- pre-gate

struct MeshFarShare {
    std::string mesh;
    double median = 0.0;
    std::size_t views = 0;
};

struct PreGateVerdict {
    bool pass = false;
    bool bunnyOk = false;
    bool contrastOk = false;
    double threshold = kPreGateMaxMedianFarShare;
    std::vector<MeshFarShare> meshes;
    std::string text;
};

/// Continue the occlusion readout only if median f <= threshold on the bunny AND on >= 1 other mesh.
[[nodiscard]] inline PreGateVerdict ComputePreGate(const std::vector<MeshFarShare>& meshes,
                                                   double threshold = kPreGateMaxMedianFarShare,
                                                   const std::string& bunnyName = "bunny") {
    PreGateVerdict v;
    v.threshold = threshold;
    v.meshes = meshes;
    std::string contrastNames;
    std::string failing;
    for (const MeshFarShare& m : meshes) {
        const bool ok = std::isfinite(m.median) && m.median <= threshold;
        if (m.mesh == bunnyName) v.bunnyOk = ok;
        else if (ok) {
            v.contrastOk = true;
            contrastNames += (contrastNames.empty() ? "" : ", ") + m.mesh;
        }
        if (!ok) failing += (failing.empty() ? "" : ", ") + m.mesh;
    }
    v.pass = v.bunnyOk && v.contrastOk;
    char buf[64];
    std::snprintf(buf, sizeof buf, "%.3g", threshold);
    if (v.pass) {
        v.text = std::string("PASS: median far share f <= ") + buf + " on the bunny and on contrast mesh(es) " +
                 contrastNames + "; the occlusion readout continues.";
    } else {
        v.text = std::string("FAIL: occlusion does not leave the far side idle (median f <= ") + buf +
                 " required on the bunny and on >= 1 contrast mesh; not met" +
                 (failing.empty() ? std::string(".") : " for: " + failing + ".") +
                 " The equal-budget gate still runs on its own.";
    }
    return v;
}

[[nodiscard]] inline std::string JsonEscape(const std::string& s) {
    std::string o;
    for (char c : s) {
        if (c == '"' || c == '\\') { o += '\\'; o += c; }
        else if (static_cast<unsigned char>(c) < 0x20) o += ' ';
        else o += c;
    }
    return o;
}

[[nodiscard]] inline std::string PreGateJson(const PreGateVerdict& v) {
    std::ostringstream o;
    char b[64];
    o << "{\n  \"threshold\": ";
    std::snprintf(b, sizeof b, "%.6g", v.threshold);
    o << b << ",\n  \"pass\": " << (v.pass ? "true" : "false")
      << ",\n  \"bunny_ok\": " << (v.bunnyOk ? "true" : "false")
      << ",\n  \"contrast_ok\": " << (v.contrastOk ? "true" : "false") << ",\n  \"meshes\": [";
    for (std::size_t i = 0; i < v.meshes.size(); ++i) {
        o << (i ? "," : "") << "\n    {\"mesh\": \"" << JsonEscape(v.meshes[i].mesh) << "\", \"views\": "
          << v.meshes[i].views << ", \"median_far_share\": ";
        if (std::isfinite(v.meshes[i].median)) {
            std::snprintf(b, sizeof b, "%.6f", v.meshes[i].median);
            o << b;
        } else {
            o << "null";
        }
        o << "}";
    }
    o << "\n  ],\n  \"verdict\": \"" << JsonEscape(v.text) << "\"\n}\n";
    return o.str();
}

// ---------------------------------------------------------------- CSV

[[nodiscard]] inline std::vector<std::string> SplitCsvLine(const std::string& line) {
    std::vector<std::string> f;
    std::string cur;
    for (char c : line) {
        if (c == ',') { f.push_back(cur); cur.clear(); }
        else if (c != '\r') cur += c;
    }
    f.push_back(cur);
    return f;
}

struct CsvTable {
    std::vector<std::string> header;
    std::vector<std::vector<std::string>> rows;
    [[nodiscard]] int Col(const std::string& name) const {
        for (std::size_t i = 0; i < header.size(); ++i)
            if (header[i] == name) return static_cast<int>(i);
        return -1;
    }
};

[[nodiscard]] inline CsvTable ParseCsv(const std::string& text) {
    CsvTable t;
    std::istringstream in(text);
    std::string line;
    bool first = true;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        if (first) { t.header = SplitCsvLine(line); first = false; }
        else t.rows.push_back(SplitCsvLine(line));
    }
    return t;
}

[[nodiscard]] inline bool ReadTextFile(const std::string& path, std::string& out) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return false;
    std::ostringstream ss;
    ss << f.rdbuf();
    out = ss.str();
    return true;
}

[[nodiscard]] inline double ToDouble(const std::vector<std::string>& r, int col) {
    if (col < 0 || static_cast<std::size_t>(col) >= r.size() || r[static_cast<std::size_t>(col)].empty()) return Nan();
    char* end = nullptr;
    const double v = std::strtod(r[static_cast<std::size_t>(col)].c_str(), &end);
    return (end == r[static_cast<std::size_t>(col)].c_str()) ? Nan() : v;
}

[[nodiscard]] inline std::string ToStr(const std::vector<std::string>& r, int col) {
    return (col < 0 || static_cast<std::size_t>(col) >= r.size()) ? std::string() : r[static_cast<std::size_t>(col)];
}

/// Per-mesh median of far_share from far_share.csv text(s). Meshes in first-seen order.
[[nodiscard]] inline std::vector<MeshFarShare> FarShareMedians(const std::vector<std::string>& csvTexts) {
    std::vector<std::string> order;
    std::map<std::string, std::vector<double>> values;
    for (const std::string& text : csvTexts) {
        const CsvTable t = ParseCsv(text);
        const int cm = t.Col("mesh"), cf = t.Col("far_share");
        if (cm < 0 || cf < 0) continue;
        for (const auto& r : t.rows) {
            const std::string m = ToStr(r, cm);
            if (!values.count(m)) order.push_back(m);
            values[m].push_back(ToDouble(r, cf));
        }
    }
    std::vector<MeshFarShare> out;
    for (const std::string& m : order) {
        std::size_t n = 0;
        for (double x : values[m]) if (std::isfinite(x)) ++n;
        out.push_back({ m, Median(values[m]), n });
    }
    return out;
}

// ---------------------------------------------------------------- mode A aggregation + gate

struct CellAgg {
    std::string mesh;
    int shell = 0;
    double shellScale = 0.0;
    int dNear = 0, dFar = 0;
    std::size_t n = 0;              // ok rows with a ratio
    double meanRatioSah = Nan();
    double meanPlanes = Nan();
    std::size_t nExact = 0;         // rows with budget_exact == 1 and a ref ratio
    double meanRatioRefExact = Nan();
    double meanRatioRefAll = Nan();
};

struct ModeAShell {
    std::string mesh;
    int shell = 0;
    double shellScale = 0.0;
    std::array<std::array<CellAgg, 4>, 4> cell{};
    bool win = false;               // some off-diagonal exact-budget cell <= (1 - margin) x its reference
    double bestRatio = Nan();       // min over off-diagonal cells (exact-budget ref ratio)
    int bestNear = -1, bestFar = -1;
};

[[nodiscard]] inline std::vector<ModeAShell> AggregateModeA(const std::vector<std::string>& csvTexts,
                                                            double margin = kAsymmetryWinMargin) {
    struct Acc { double sumS = 0, sumP = 0, sumE = 0, sumA = 0; std::size_t n = 0, ne = 0, na = 0; double scale = 0; };
    std::map<std::tuple<std::string, int, int, int>, Acc> acc;
    std::vector<std::pair<std::string, int>> shellOrder;
    for (const std::string& text : csvTexts) {
        const CsvTable t = ParseCsv(text);
        const int cMesh = t.Col("mesh"), cShell = t.Col("shell"), cScale = t.Col("shell_scale"),
                  cDn = t.Col("d_near"), cDf = t.Col("d_far"), cSt = t.Col("status"),
                  cRs = t.Col("ratio_to_sah"), cRr = t.Col("ratio_to_sym_ref"),
                  cEx = t.Col("budget_exact"), cPl = t.Col("plane_count");
        if (cMesh < 0 || cShell < 0 || cDn < 0 || cDf < 0 || cSt < 0 || cRs < 0) continue;
        for (const auto& r : t.rows) {
            if (ToStr(r, cSt) != "ok") continue;
            const double rs = ToDouble(r, cRs);
            if (!std::isfinite(rs)) continue;
            const std::string mesh = ToStr(r, cMesh);
            const int shell = static_cast<int>(ToDouble(r, cShell));
            const int dn = static_cast<int>(ToDouble(r, cDn)), df = static_cast<int>(ToDouble(r, cDf));
            if (dn < 0 || dn > 3 || df < 0 || df > 3) continue;
            if (std::find(shellOrder.begin(), shellOrder.end(), std::make_pair(mesh, shell)) == shellOrder.end())
                shellOrder.emplace_back(mesh, shell);
            Acc& a = acc[{ mesh, shell, dn, df }];
            a.scale = ToDouble(r, cScale);
            a.sumS += rs;
            if (std::isfinite(ToDouble(r, cPl))) a.sumP += ToDouble(r, cPl);
            ++a.n;
            const double rr = ToDouble(r, cRr);
            if (std::isfinite(rr)) {
                a.sumA += rr;
                ++a.na;
                if (ToDouble(r, cEx) == 1.0) { a.sumE += rr; ++a.ne; }
            }
        }
    }
    std::vector<ModeAShell> out;
    for (const auto& [mesh, shell] : shellOrder) {
        ModeAShell s;
        s.mesh = mesh;
        s.shell = shell;
        for (int dn = 0; dn < 4; ++dn) {
            for (int df = 0; df < 4; ++df) {
                CellAgg& c = s.cell[static_cast<std::size_t>(dn)][static_cast<std::size_t>(df)];
                c.mesh = mesh; c.shell = shell; c.dNear = dn; c.dFar = df;
                const auto it = acc.find({ mesh, shell, dn, df });
                if (it == acc.end()) continue;
                const Acc& a = it->second;
                s.shellScale = a.scale;
                c.shellScale = a.scale;
                c.n = a.n;
                c.meanRatioSah = a.sumS / static_cast<double>(a.n);
                c.meanPlanes = a.sumP / static_cast<double>(a.n);
                c.nExact = a.ne;
                if (a.ne) c.meanRatioRefExact = a.sumE / static_cast<double>(a.ne);
                if (a.na) c.meanRatioRefAll = a.sumA / static_cast<double>(a.na);
                if (dn != df && a.ne && c.meanRatioRefExact <= 1.0 - margin &&
                    (!std::isfinite(s.bestRatio) || c.meanRatioRefExact < s.bestRatio)) {
                    s.win = true;
                    s.bestRatio = c.meanRatioRefExact;
                    s.bestNear = dn;
                    s.bestFar = df;
                }
            }
        }
        out.push_back(s);
    }
    return out;
}

struct GateVerdict {
    bool pass = false;
    std::map<std::string, int> winShells;     // mesh -> winning shells
    std::map<std::string, int> totalShells;
    std::string text;
};

/// Decision gate (plan "Done when"): asymmetry useful only if, at equal budget, an off-diagonal setting
/// beats its symmetric reference by >= margin on >= minShells shells for the bunny AND one contrast mesh.
[[nodiscard]] inline GateVerdict ModeAGate(const std::vector<ModeAShell>& shells, int minShells = kMinWinningShells,
                                           const std::string& bunnyName = "bunny") {
    GateVerdict g;
    for (const ModeAShell& s : shells) {
        g.totalShells[s.mesh] += 1;
        g.winShells[s.mesh] += s.win ? 1 : 0;
    }
    bool bunny = false, contrast = false;
    std::string detail;
    for (const auto& [m, w] : g.winShells) {
        const bool ok = w >= minShells;
        if (m == bunnyName) bunny = ok; else contrast = contrast || ok;
        detail += (detail.empty() ? "" : "; ") + m + " " + std::to_string(w) + "/" + std::to_string(g.totalShells[m]) + " shells";
    }
    g.pass = bunny && contrast;
    g.text = std::string(g.pass ? "USEFUL: " : "NOT USEFUL: ") +
             (g.pass ? "an asymmetric (dNear != dFar) setting beats its equal-budget symmetric reference by >= 1 % "
                       "mean C ratio on >= 2 shells for the bunny and a contrast mesh"
                     : "no asymmetric setting beats its equal-budget symmetric reference by >= 1 % on >= 2 shells for "
                       "both the bunny and a contrast mesh") +
             " (" + (detail.empty() ? std::string("no data") : detail) + ").";
    return g;
}

// ---------------------------------------------------------------- mode B aggregation, Pareto readout, gate

struct BAgg {
    std::string mesh;
    int shell = 0;
    double shellScale = 0.0;
    GridPoint pt;
    std::size_t n = 0;
    double meanRatio = Nan();      // mean cost / SAH cost
    double meanNodes = Nan();
    double meanBuildMs = Nan();
    double meanFarShare = Nan();
    bool onFrontNodes = false;
    bool onFrontBuild = false;
};

[[nodiscard]] inline std::vector<BAgg> AggregateModeB(const std::vector<std::string>& csvTexts) {
    struct Acc { double r = 0, nodes = 0, ms = 0, f = 0; std::size_t n = 0, nms = 0, nf = 0; double scale = 0; };
    std::map<std::tuple<std::string, int, int, int, int>, Acc> acc;
    std::vector<std::tuple<std::string, int, int, int, int>> order;
    for (const std::string& text : csvTexts) {
        const CsvTable t = ParseCsv(text);
        const int cMesh = t.Col("mesh"), cShell = t.Col("shell"), cScale = t.Col("shell_scale"), cKind = t.Col("kind"),
                  cNear = t.Col("near_param"), cFar = t.Col("far_param"), cSt = t.Col("status"),
                  cRs = t.Col("ratio_to_sah"), cNodes = t.Col("node_count"), cMs = t.Col("build_ms"), cF = t.Col("far_share");
        if (cMesh < 0 || cShell < 0 || cKind < 0 || cNear < 0 || cFar < 0 || cSt < 0 || cRs < 0 || cNodes < 0) continue;
        for (const auto& r : t.rows) {
            if (ToStr(r, cSt) != "ok") continue;
            const double rs = ToDouble(r, cRs), nodes = ToDouble(r, cNodes);
            if (!std::isfinite(rs) || !std::isfinite(nodes)) continue;
            const int kind = ToStr(r, cKind) == "depth" ? 1 : 0;
            const auto key = std::make_tuple(ToStr(r, cMesh), static_cast<int>(ToDouble(r, cShell)), kind,
                                             static_cast<int>(ToDouble(r, cNear)), static_cast<int>(ToDouble(r, cFar)));
            if (!acc.count(key)) order.push_back(key);
            Acc& a = acc[key];
            a.scale = ToDouble(r, cScale);
            a.r += rs; a.nodes += nodes; ++a.n;
            if (std::isfinite(ToDouble(r, cMs))) { a.ms += ToDouble(r, cMs); ++a.nms; }
            if (std::isfinite(ToDouble(r, cF))) { a.f += ToDouble(r, cF); ++a.nf; }
        }
    }
    std::vector<BAgg> out;
    for (const auto& key : order) {
        const Acc& a = acc[key];
        BAgg b;
        b.mesh = std::get<0>(key); b.shell = std::get<1>(key); b.shellScale = a.scale;
        b.pt = { std::get<2>(key), std::get<3>(key), std::get<4>(key) };
        b.n = a.n;
        b.meanRatio = a.r / static_cast<double>(a.n);
        b.meanNodes = a.nodes / static_cast<double>(a.n);
        if (a.nms) b.meanBuildMs = a.ms / static_cast<double>(a.nms);
        if (a.nf) b.meanFarShare = a.f / static_cast<double>(a.nf);
        out.push_back(b);
    }
    return out;
}

/// Mark the C-vs-nodes and C-vs-build-time Pareto fronts per (mesh, shell), over all kinds together.
inline void MarkParetoFronts(std::vector<BAgg>& rows) {
    std::map<std::pair<std::string, int>, std::vector<std::size_t>> groups;
    for (std::size_t i = 0; i < rows.size(); ++i) groups[{ rows[i].mesh, rows[i].shell }].push_back(i);
    for (const auto& [key, idx] : groups) {
        std::vector<std::array<double, 2>> pn, pb;
        for (std::size_t i : idx) {
            pn.push_back({ rows[i].meanRatio, rows[i].meanNodes });
            pb.push_back({ rows[i].meanRatio, rows[i].meanBuildMs });
        }
        for (std::size_t k : ParetoFront(pn)) rows[idx[k]].onFrontNodes = true;
        for (std::size_t k : ParetoFront(pb)) rows[idx[k]].onFrontBuild = true;
    }
}

[[nodiscard]] inline std::string ParetoCsv(const std::vector<BAgg>& rows) {
    std::ostringstream o;
    o << "mesh,shell,shell_scale,kind,near_param,far_param,role,n_views,mean_ratio_to_sah,mean_nodes,"
         "mean_build_ms,mean_far_share,on_front_nodes,on_front_build_ms\n";
    char b[64];
    const auto num = [&](double v, const char* fmt) {
        if (!std::isfinite(v)) return std::string();
        std::snprintf(b, sizeof b, fmt, v);
        return std::string(b);
    };
    for (const BAgg& r : rows) {
        o << r.mesh << ',' << r.shell << ',' << num(r.shellScale, "%.6g") << ',' << ModeBKindName(r.pt.kind) << ','
          << r.pt.nearParam << ',' << r.pt.farParam << ','
          << ModeBRole(r.pt.kind, r.pt.nearParam, r.pt.farParam) << ',' << r.n << ','
          << num(r.meanRatio, "%.9g") << ',' << num(r.meanNodes, "%.9g") << ',' << num(r.meanBuildMs, "%.6g") << ','
          << num(r.meanFarShare, "%.6f") << ',' << (r.onFrontNodes ? 1 : 0) << ',' << (r.onFrontBuild ? 1 : 0) << '\n';
    }
    return o.str();
}

struct ParetoGateVerdict {
    bool pass = false;
    std::map<std::string, int> winShells;
    std::map<std::string, int> totalShells;
    std::string text;
};

/// Pareto gate (proposed in the plan): on a shell, some coarse-far setting reaches <= 1 % higher mean C/C_SAH than
/// the symmetric default of its own family ((4,4) leaf / (48,48) depth) with >= 20 % fewer nodes OR >= 20 % less
/// build time. Mesh passes on >= 2 shells; gate passes for the bunny and >= 1 contrast mesh.
[[nodiscard]] inline ParetoGateVerdict ParetoGate(const std::vector<BAgg>& rows, const std::string& bunnyName = "bunny",
                                                  int minShells = kMinWinningShells) {
    ParetoGateVerdict g;
    std::map<std::pair<std::string, int>, bool> shellWin;
    for (const BAgg& r : rows) shellWin[{ r.mesh, r.shell }];
    for (const BAgg& base : rows) {
        const bool isDefault = base.pt.nearParam == base.pt.farParam &&
                               base.pt.nearParam == (base.pt.kind == 0 ? kDefaultLeafSize : kDefaultMaxDepth);
        if (!isDefault) continue;
        for (const BAgg& r : rows) {
            if (r.mesh != base.mesh || r.shell != base.shell || r.pt.kind != base.pt.kind) continue;
            if (std::string(ModeBRole(r.pt.kind, r.pt.nearParam, r.pt.farParam)) != "coarse_far") continue;
            if (!(r.meanRatio <= base.meanRatio * (1.0 + kParetoCostSlack))) continue;
            const bool fewerNodes = r.meanNodes <= base.meanNodes * (1.0 - kParetoSaving);
            const bool lessBuild = std::isfinite(r.meanBuildMs) && std::isfinite(base.meanBuildMs) &&
                                   r.meanBuildMs <= base.meanBuildMs * (1.0 - kParetoSaving);
            if (fewerNodes || lessBuild) shellWin[{ r.mesh, r.shell }] = true;
        }
    }
    for (const auto& [key, win] : shellWin) {
        g.totalShells[key.first] += 1;
        g.winShells[key.first] += win ? 1 : 0;
    }
    bool bunny = false, contrast = false;
    std::string detail;
    for (const auto& [m, w] : g.winShells) {
        const bool ok = w >= minShells;
        if (m == bunnyName) bunny = ok; else contrast = contrast || ok;
        detail += (detail.empty() ? "" : "; ") + m + " " + std::to_string(w) + "/" + std::to_string(g.totalShells[m]) + " shells";
    }
    g.pass = bunny && contrast;
    g.text = std::string(g.pass ? "PASS: " : "FAIL: ") +
             (g.pass ? "a coarse-far setting stays within 1 % of the symmetric default C/C_SAH with >= 20 % fewer nodes "
                       "or less build time on >= 2 shells for the bunny and a contrast mesh"
                     : "no coarse-far setting stays within 1 % of the symmetric default C/C_SAH with >= 20 % fewer nodes "
                       "or less build time on >= 2 shells for both the bunny and a contrast mesh") +
             " (" + (detail.empty() ? std::string("no data") : detail) + ").";
    return g;
}

// ---------------------------------------------------------------- REPORT.md

struct ReportInput {
    std::string command;                          ///< exact command line, recorded verbatim
    std::vector<std::string> farShareCsv;         ///< far_share.csv texts
    std::vector<std::string> modeACsv;            ///< rows.csv texts
    std::vector<std::string> modeBCsv;            ///< rows_b.csv texts
};

[[nodiscard]] inline std::string BuildReport(const ReportInput& in) {
    std::ostringstream o;
    char b[96];
    o << "# Depth budget sweep report\n\n";
    if (!in.command.empty()) o << "Command: `" << in.command << "`\n\n";
    o << "Generated from the CSV tables below; every verdict sentence is computed, none is typed by hand.\n\n";

    o << "## 1. Far-share pre-gate\n\n";
    const std::vector<MeshFarShare> fs = FarShareMedians(in.farShareCsv);
    if (fs.empty()) {
        o << "No far_share.csv supplied: pre-gate not evaluated.\n\n";
    } else {
        const PreGateVerdict pg = ComputePreGate(fs);
        o << "| mesh | views | median f |\n|---|---|---|\n";
        for (const MeshFarShare& m : fs) {
            std::snprintf(b, sizeof b, "%.4f", m.median);
            o << "| " << m.mesh << " | " << m.views << " | " << b << " |\n";
        }
        o << "\n" << pg.text << "\n\n";
    }

    o << "## 2. Mode A: labelled plane levels (dNear x dFar)\n\n";
    const std::vector<ModeAShell> as = AggregateModeA(in.modeACsv);
    if (as.empty()) {
        o << "No mode A rows supplied.\n\n";
    } else {
        for (const ModeAShell& s : as) {
            std::snprintf(b, sizeof b, "%.6g", s.shellScale);
            o << "### " << s.mesh << ", shell " << s.shell << " (scale " << b << ")\n\n";
            o << "Mean C / C_SAH (rows = dNear, columns = dFar):\n\n| dNear \\ dFar | 0 | 1 | 2 | 3 |\n|---|---|---|---|---|\n";
            for (int dn = 0; dn < 4; ++dn) {
                o << "| " << dn << " |";
                for (int df = 0; df < 4; ++df) {
                    const CellAgg& c = s.cell[static_cast<std::size_t>(dn)][static_cast<std::size_t>(df)];
                    if (c.n == 0) { o << " - |"; continue; }
                    std::snprintf(b, sizeof b, "%.4f", c.meanRatioSah);
                    o << ' ' << b << " |";
                }
                o << '\n';
            }
            o << "\nMean C / equal-budget symmetric reference (exact-budget rows only; `-` = none):\n\n"
                 "| dNear \\ dFar | 0 | 1 | 2 | 3 |\n|---|---|---|---|---|\n";
            for (int dn = 0; dn < 4; ++dn) {
                o << "| " << dn << " |";
                for (int df = 0; df < 4; ++df) {
                    const CellAgg& c = s.cell[static_cast<std::size_t>(dn)][static_cast<std::size_t>(df)];
                    if (c.nExact == 0) { o << " - |"; continue; }
                    std::snprintf(b, sizeof b, "%.4f", c.meanRatioRefExact);
                    o << ' ' << b << " |";
                }
                o << '\n';
            }
            o << '\n';
        }
        o << "**Mode A decision gate:** " << ModeAGate(as).text << "\n\n";
    }

    o << "## 3. Mode B: SAH granularity per side, Pareto readout\n\n";
    std::vector<BAgg> bs = AggregateModeB(in.modeBCsv);
    if (bs.empty()) {
        o << "No mode B rows supplied.\n\n";
    } else {
        MarkParetoFronts(bs);
        o << "| mesh | shell | kind | near | far | role | C/C_SAH | nodes | build ms | f | front(nodes) | front(ms) |\n"
             "|---|---|---|---|---|---|---|---|---|---|---|---|\n";
        for (const BAgg& r : bs) {
            if (!r.onFrontNodes && !r.onFrontBuild) continue;
            const auto f = [&](double v, const char* fmt) {
                if (!std::isfinite(v)) return std::string("-");
                std::snprintf(b, sizeof b, fmt, v);
                return std::string(b);
            };
            o << "| " << r.mesh << " | " << r.shell << " | " << ModeBKindName(r.pt.kind) << " | " << r.pt.nearParam
              << " | " << r.pt.farParam << " | " << ModeBRole(r.pt.kind, r.pt.nearParam, r.pt.farParam) << " | "
              << f(r.meanRatio, "%.4f") << " | " << f(r.meanNodes, "%.1f") << " | " << f(r.meanBuildMs, "%.3f") << " | "
              << f(r.meanFarShare, "%.3f") << " | " << (r.onFrontNodes ? "yes" : "") << " | "
              << (r.onFrontBuild ? "yes" : "") << " |\n";
        }
        o << "\nOnly Pareto-front rows are listed (full table: pareto.csv).\n\n";
        o << "**Pareto gate:** " << ParetoGate(bs).text << "\n\n";
    }

    o << "## 4. Not covered\n\n"
         "- Other root families: unavailable (the sweep builds only the labeller's axis-aligned view-optimal root); never substituted.\n"
         "- occlusion-camera-motion-cost (camera-path near/far flip cost): not built.\n";
    return o.str();
}

} // namespace nosp::spatial::sweep
