// Tests for the automated report exporter —
// .ignore/implementation/plan_automated_report_exporter.md (Stages 1-2 +
// acceptance criteria), architecture §3.4, the "No unit tests exist for ...
// AutomatedReportExporter" gap in
// audits/audit_20261002-143151_Workers_7_8_9_Audit.md, and the newer dispatch
// requirements: per-backend neural inference latency, SAH headroom %, and a
// nanosecond-precision timing breakdown.
//
// Self-contained house CHECK harness (pattern:
// tests/spatial/test_baseline_static_partitioner.cpp), own main(), no
// GoogleTest, deterministic. Every expected value is computed BY HAND in this
// file — never by calling the helper under test. No raylib/raymath FUNCTIONS
// are called; only the Vector3 POD that nosp/Core.hpp pulls in via raylib.h.
//
// All output is written under temp/report_exporter_test/ and removed before
// exit (the directory itself is kept). .ignore/benchmark_results/ — the
// production default — is never touched by this suite.

#include "nosp/benchmark/AutomatedReportExporter.hpp"

#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <random>
#include <sstream>
#include <string>
#include <vector>

#ifdef _WIN32
#include <direct.h>
#else
#include <unistd.h>
#endif

using nosp::benchmark::AutomatedReportExporter;
using nosp::benchmark::BackendType;
using nosp::benchmark::BenchmarkMetrics;
using nosp::benchmark::ReportConfig;
using nosp::benchmark::ViewpointMetrics;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

// --- tolerances (documented per format) ---------------------------------------
// CSV numeric fields are written with the default ostream precision (6
// significant digits); every fixture value below is exactly representable at
// that precision, so round-tripping is exact in practice — 1e-9 is slack.
constexpr double kCsvTol = 1e-9;
// Markdown numbers go through FormatValue with decimalPrecision = 4 (fixed),
// so a hand-computed 50/15 = 3.33333... is emitted as "3.3333": 1e-4 covers
// exactly that rounding and nothing looser.
constexpr double kMdTol = 1e-4;
// Direct statistics comparisons: plain double arithmetic, hand-computed.
constexpr double kStatTol = 1e-9;
// Nanosecond timing cells are to_chars(fixed, 3): rounding to 0.001 ns.
constexpr double kNsTol = 1e-3;

// --- scratch area --------------------------------------------------------------
constexpr const char* kTestDir = "temp/report_exporter_test";

std::string InTestDir(const std::string& leaf) {
    return std::string(kTestDir) + "/" + leaf;
}

bool FileExists(const std::string& path) {
    std::ifstream f(path.c_str());
    return f.is_open();
}

std::string ReadFile(const std::string& path) {
    std::ifstream f(path.c_str(), std::ios::binary);
    if (!f.is_open()) return std::string();
    std::ostringstream ss;
    ss << f.rdbuf();
    return ss.str();
}

std::vector<std::string> SplitLines(const std::string& text) {
    std::vector<std::string> lines;
    std::istringstream ss(text);
    std::string line;
    while (std::getline(ss, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        lines.push_back(line);
    }
    return lines;
}

std::vector<std::string> SplitChar(const std::string& line, char sep) {
    std::vector<std::string> cells;
    std::string cur;
    for (char c : line) {
        if (c == sep) {
            cells.push_back(cur);
            cur.clear();
        } else {
            cur += c;
        }
    }
    cells.push_back(cur);
    return cells;
}

std::string Trim(const std::string& s) {
    std::size_t b = 0;
    std::size_t e = s.size();
    while (b < e && (s[b] == ' ' || s[b] == '\t')) ++b;
    while (e > b && (s[e - 1] == ' ' || s[e - 1] == '\t')) --e;
    return s.substr(b, e - b);
}

/// Remove Markdown bold markers so a highlighted cell stays parseable.
std::string StripBold(const std::string& s) {
    std::string out;
    for (char c : s) {
        if (c != '*') out += c;
    }
    return out;
}

/// Strict strtod: whole string must be consumed (after trimming).
bool ParseNum(const std::string& raw, double& out) {
    const std::string s = Trim(raw);
    const char* begin = s.c_str();
    char* end = nullptr;
    errno = 0;
    out = std::strtod(begin, &end);
    if (end == begin || errno == ERANGE) return false;
    while (*end == ' ' || *end == '\t') ++end;
    return *end == '\0';
}

bool Near(double a, double b, double tol) {
    return std::fabs(a - b) <= tol;
}

// --- fixture -------------------------------------------------------------------
ViewpointMetrics MakeVp(std::uint32_t id, double queryUs, std::uint32_t visible,
                        std::uint32_t total, double buildUs, double updateUs,
                        double neuralUs, double sahHeadroomPct) {
    ViewpointMetrics vp{};
    vp.viewpointId = id;
    vp.cameraPosition = { 1.0f, 2.0f, 3.0f };
    vp.cameraTarget = { 4.0f, 5.0f, 6.0f };
    vp.cameraFov = 60.0f;
    vp.queryTimeUs = queryUs;
    vp.visibleCount = visible;
    vp.totalCount = total;
    vp.buildTimeUs = buildUs;
    vp.updateTimeUs = updateUs;
    vp.neuralInferenceLatencyUs = neuralUs;
    vp.sahHeadroomPercent = sahHeadroomPct;
    return vp;
}

/// AddViewpointMetrics deliberately does not touch BackendDataset::backendType
/// (existing behaviour, preserved), so the Type column needs a one-time seed
/// through AddMetrics first; viewpoints added afterwards re-aggregate on top.
void SeedBackendType(AutomatedReportExporter& ex, const char* name, BackendType type) {
    BenchmarkMetrics m{};
    m.backendName = name;
    m.backendType = type;
    ex.AddMetrics(m);
}

// Reference fixture, hand-computed (all "/200" ratios exact in binary):
//
//   backend        viewpts  query us (per vp)   mean   culling(avg vis)  neural(us)   headroom(%)
//   Brute Force    40, 60   -> mean 50          50.0   1-(40/200)=0.80   0            0
//   Uniform Grid   30       -> mean 30          30.0   1-(55/200)=0.725  0            0
//   NOSP Model 1   10, 20   -> mean 15          15.0   1-(50/200)=0.75   (250.5+251.5)/2 = 251.0
//                                                            (best)                 (12.5+13.5)/2 = 13.0 (best)
//
// Per-viewpoint culling (CSV): 1-vis/total -> 0.75, 0.85, 0.80, 0.70, 0.725.
// Best mean query time: NOSP Model 1 (15). Best culling: Brute Force (0.80).
// Speedups vs Brute Force (50): NOSP 50/15 = 3.3333..., UG 50/30 = 1.6666...
AutomatedReportExporter MakeReferenceExporter() {
    ReportConfig cfg;
    cfg.outputDirectory = InTestDir("/");
    AutomatedReportExporter ex(cfg);

    SeedBackendType(ex, "Brute Force", BackendType::BRUTE_FORCE);
    ex.AddViewpointMetrics("Brute Force", MakeVp(0, 40.0, 50, 200, 10.0, 2.0, 0.0, 0.0));
    ex.AddViewpointMetrics("Brute Force", MakeVp(1, 60.0, 30, 200, 30.0, 4.0, 0.0, 0.0));

    SeedBackendType(ex, "Uniform Grid", BackendType::UNIFORM_GRID);
    ex.AddViewpointMetrics("Uniform Grid", MakeVp(0, 30.0, 55, 200, 8.0, 2.0, 0.0, 0.0));

    SeedBackendType(ex, "NOSP Model 1", BackendType::NOSP_MODEL1);
    ex.AddViewpointMetrics("NOSP Model 1", MakeVp(0, 10.0, 40, 200, 5.0, 1.0, 250.5, 12.5));
    ex.AddViewpointMetrics("NOSP Model 1", MakeVp(1, 20.0, 60, 200, 7.0, 3.0, 251.5, 13.5));
    return ex;
}

/// Header line -> column-name -> index.
std::map<std::string, std::size_t> HeaderIndex(const std::string& header) {
    std::map<std::string, std::size_t> idx;
    const std::vector<std::string> cells = SplitChar(header, ',');
    for (std::size_t i = 0; i < cells.size(); ++i) {
        idx[Trim(cells[i])] = i;
    }
    return idx;
}

/// Locate a comparison-table row ("| <backend> | ..."); the table ends at the
/// first blank line, which keeps this from matching the speedup table rows.
int FindComparisonRow(const std::vector<std::string>& lines, int start,
                      const std::string& backend) {
    const std::string prefix = "| " + backend + " |";
    for (int i = start; i < static_cast<int>(lines.size()); ++i) {
        if (lines[static_cast<std::size_t>(i)].empty()) break;
        if (lines[static_cast<std::size_t>(i)].rfind(prefix, 0) == 0) return i;
    }
    return -1;
}

// Every file this suite may create, relative to the repo/cwd — removed both
// before and after the run so a previous failed run cannot mask a regression
// and the scratch directory is left file-free (the directory itself stays).
const char* const kCreatedFiles[] = {
    "temp/report_exporter_test/summary.csv",
    "temp/report_exporter_test/report.md",
    "temp/report_exporter_test/empty.csv",
    "temp/report_exporter_test/nosp_benchmark_emptyts.csv",
    "temp/report_exporter_test/nosp_benchmark_emptyts.md",
    "temp/report_exporter_test/nosp_benchmark_emptyts_summary.md",
    "temp/report_exporter_test/timings.csv",
    "temp/report_exporter_test/nested/deeper/nosp_benchmark_nest.csv",
    "temp/report_exporter_test/nested/deeper/nosp_benchmark_nest.md",
    "temp/report_exporter_test/nested/deeper/nosp_benchmark_nest_summary.md",
    "temp/report_exporter_test/long.csv",
    "temp/report_exporter_test/long_quoted.csv",
    "temp/report_exporter_test/provenance.md",
    "temp/report_exporter_test/provenance_default.md",
};

void RemoveCreatedArtifacts() {
    for (const char* f : kCreatedFiles) {
        std::remove(f);
    }
    // Drop the nested dirs test 8 created (only succeeds when empty — a
    // non-empty dir means a file above was NOT cleaned up, which the final
    // file-removal pass already handled on the next run).
#ifdef _WIN32
    (void)_rmdir("temp/report_exporter_test/nested/deeper");
    (void)_rmdir("temp/report_exporter_test/nested");
#else
    (void)rmdir("temp/report_exporter_test/nested/deeper");
    (void)rmdir("temp/report_exporter_test/nested");
#endif
}

// ---------------------------------------------------------------------------
// 1 — CSV round-trip: ExportCSV("summary") must write
// <outputDirectory>/summary.csv (creating the directory when missing), carry
// the new columns, and emit one row per viewpoint whose numeric fields parse
// back to the exact inputs.
// ---------------------------------------------------------------------------
void TestCsvRoundTrip() {
    AutomatedReportExporter ex = MakeReferenceExporter();
    CHECK(ex.ExportCSV("summary")); // dispatch requirement: "summary" -> <outputDirectory>/summary.csv
    const std::string path = InTestDir("summary.csv");
    CHECK(FileExists(path));

    const std::vector<std::string> lines = SplitLines(ReadFile(path));
    CHECK(lines.size() == 6); // header + 2 + 1 + 2 viewpoint rows

    const std::map<std::string, std::size_t> idx = HeaderIndex(lines[0]);
    CHECK(idx.count("QueryTimeUs") == 1);
    CHECK(idx.count("NeuralInferenceLatencyUs") == 1); // new column
    CHECK(idx.count("SAHHeadroomPercent") == 1);       // new column
    CHECK(idx.count("CullingRatio") == 1);

    struct ExpectedRow {
        const char* backend;
        const char* type;
        double queryUs;
        double visible;
        double total;
        double culling;
        double neuralUs;
        double headroom;
    };
    // std::map orders backends alphabetically: Brute Force < NOSP Model 1 <
    // Uniform Grid; viewpoints keep insertion order.
    const ExpectedRow expected[] = {
        { "Brute Force", "Brute Force", 40.0, 50, 200, 0.75, 0.0, 0.0 },
        { "Brute Force", "Brute Force", 60.0, 30, 200, 0.85, 0.0, 0.0 },
        { "NOSP Model 1", "NOSP Model 1", 10.0, 40, 200, 0.80, 250.5, 12.5 },
        { "NOSP Model 1", "NOSP Model 1", 20.0, 60, 200, 0.70, 251.5, 13.5 },
        { "Uniform Grid", "Uniform Grid", 30.0, 55, 200, 0.725, 0.0, 0.0 },
    };

    const std::size_t headerCols = SplitChar(lines[0], ',').size();
    CHECK(headerCols == 19); // 17 original columns + the 2 new ones

    for (std::size_t r = 0; r < sizeof(expected) / sizeof(expected[0]); ++r) {
        const std::size_t lineNo = r + 1;
        if (lineNo >= lines.size()) {
            CHECK(lineNo < lines.size()); // report the short file once
            break;
        }
        const std::vector<std::string> cells = SplitChar(lines[lineNo], ',');
        CHECK(cells.size() == headerCols);
        CHECK(cells[idx.at("Backend")] == expected[r].backend);
        CHECK(cells[idx.at("Type")] == expected[r].type); // BackendTypeToString through CSV

        double v = 0.0;
        CHECK(ParseNum(cells[idx.at("QueryTimeUs")], v) && Near(v, expected[r].queryUs, kCsvTol));
        CHECK(ParseNum(cells[idx.at("VisibleCount")], v) && Near(v, expected[r].visible, kCsvTol));
        CHECK(ParseNum(cells[idx.at("TotalCount")], v) && Near(v, expected[r].total, kCsvTol));
        CHECK(ParseNum(cells[idx.at("CullingRatio")], v) && Near(v, expected[r].culling, kCsvTol));
        // The dispatch-required columns must survive the round-trip:
        CHECK(ParseNum(cells[idx.at("NeuralInferenceLatencyUs")], v) &&
              Near(v, expected[r].neuralUs, kCsvTol));
        CHECK(ParseNum(cells[idx.at("SAHHeadroomPercent")], v) &&
              Near(v, expected[r].headroom, kCsvTol));
    }
    std::printf("csv-round-trip: summary.csv header + 5 rows parsed back "
                "within %.0e (PASS)\n", kCsvTol);
}

// ---------------------------------------------------------------------------
// 2 — Markdown: header row + separator row of equal width, one row per
// backend, and the best-highlight (**) lands specifically on the lowest
// mean query time (NOSP Model 1 = 15), not merely "somewhere". Speedup cells
// must match CalculateSpeedupFactor's documented baselineTime/testTime.
// ---------------------------------------------------------------------------
void TestMarkdownHighlightAndSpeedup() {
    AutomatedReportExporter ex = MakeReferenceExporter();
    CHECK(ex.ExportMarkdown("report"));
    const std::string path = InTestDir("report.md");
    CHECK(FileExists(path));

    const std::vector<std::string> lines = SplitLines(ReadFile(path));

    int headerIdx = -1;
    for (std::size_t i = 0; i < lines.size(); ++i) {
        if (lines[i].find("| Backend |") != std::string::npos &&
            lines[i].find("Mean Query Time") != std::string::npos) {
            headerIdx = static_cast<int>(i);
            break;
        }
    }
    CHECK(headerIdx >= 0);
    if (headerIdx < 0) return;

    const std::vector<std::string> headerCells = SplitChar(lines[static_cast<std::size_t>(headerIdx)], '|');
    const std::vector<std::string> sepCells =
        SplitChar(lines[static_cast<std::size_t>(headerIdx) + 1], '|');
    CHECK(headerCells.size() == sepCells.size());
    CHECK(headerCells.size() >= 12); // leading/trailing empty + 10 columns
    for (std::size_t c = 1; c + 1 < sepCells.size(); ++c) {
        const std::string cell = Trim(sepCells[c]);
        bool dashes = !cell.empty();
        for (char ch : cell) dashes = dashes && (ch == '-');
        CHECK(dashes); // separator row really is a separator
    }

    // Column positions come from the header itself, so the assertions track
    // the format instead of hardcoding offsets.
    auto col = [&headerCells](const char* needle) -> int {
        for (std::size_t c = 0; c < headerCells.size(); ++c) {
            if (headerCells[c].find(needle) != std::string::npos) return static_cast<int>(c);
        }
        return -1;
    };
    const int meanCol = col("Mean Query Time");
    const int cullCol = col("Culling Ratio");
    const int neuralCol = col("Neural Inference Latency");
    const int sahCol = col("SAH Headroom");
    CHECK(meanCol >= 0);
    CHECK(cullCol >= 0);
    CHECK(neuralCol >= 0); // new column present
    CHECK(sahCol >= 0);    // new column present

    // Exactly one comparison-table row per backend, and the bolded mean cell
    // is on NOSP Model 1 (mean 15, hand-computed) only.
    struct RowExpect {
        const char* backend;
        double mean;
        bool meanBold;
        bool cullingBold;
        bool neuralBold;
        bool sahBold;
    };
    const RowExpect rows[] = {
        // best mean; NOT best culling; best positive neural; best headroom
        { "NOSP Model 1", 15.0, true, false, true, true },
        { "Brute Force", 50.0, false, true, false, false },
        { "Uniform Grid", 30.0, false, false, false, false },
    };
    int foundRows = 0;
    for (const RowExpect& re : rows) {
        const int lineIdx = FindComparisonRow(lines, headerIdx + 2, re.backend);
        CHECK(lineIdx >= 0);
        if (lineIdx < 0) continue;
        ++foundRows;
        const std::vector<std::string> cells = SplitChar(lines[static_cast<std::size_t>(lineIdx)], '|');
        CHECK(cells.size() == headerCells.size());

        const std::string meanCell = Trim(cells[static_cast<std::size_t>(meanCol)]);
        const std::string cullCell = Trim(cells[static_cast<std::size_t>(cullCol)]);
        const std::string neuralCell = Trim(cells[static_cast<std::size_t>(neuralCol)]);
        const std::string sahCell = Trim(cells[static_cast<std::size_t>(sahCol)]);

        // Placement, not mere presence: the bold marker must sit in THIS
        // row's mean cell exactly when the row is the fastest backend.
        const bool meanBold = meanCell.rfind("**", 0) == 0 && meanCell.size() >= 4 &&
                              meanCell.compare(meanCell.size() - 2, 2, "**") == 0;
        CHECK(meanBold == re.meanBold);
        const bool cullingBold = cullCell.rfind("**", 0) == 0;
        CHECK(cullingBold == re.cullingBold);
        const bool neuralBold = neuralCell.rfind("**", 0) == 0;
        CHECK(neuralBold == re.neuralBold);
        const bool sahBold = sahCell.rfind("**", 0) == 0;
        CHECK(sahBold == re.sahBold);

        double v = 0.0;
        CHECK(ParseNum(StripBold(meanCell), v) && Near(v, re.mean, kMdTol));
    }
    CHECK(foundRows == 3);

    // Culling highlight (existing behaviour) must sit on Brute Force — this is
    // the "not merely present" guard: Brute Force's row CONTAINS ** (culling)
    // while its mean cell must stay unbolded (checked above).
    // Speedup section: values equal the hand-computed baselineTime/testTime.
    int speedupIdx = -1;
    for (std::size_t i = 0; i < lines.size(); ++i) {
        if (lines[i].find("## Speedup Factors") != std::string::npos) {
            speedupIdx = static_cast<int>(i);
            break;
        }
    }
    CHECK(speedupIdx >= 0);

    auto speedupValue = [&lines](int start, const char* backend) -> double {
        const std::string prefix = std::string("| ") + backend + " |";
        for (std::size_t i = static_cast<std::size_t>(start); i < lines.size(); ++i) {
            if (lines[i].rfind(prefix, 0) == 0) {
                const std::vector<std::string> cells = SplitChar(lines[i], '|');
                if (cells.size() >= 3) {
                    std::string cell = Trim(cells[2]);
                    if (!cell.empty() && (cell.back() == 'x' || cell.back() == 'X')) {
                        cell.pop_back();
                    }
                    double v = 0.0;
                    if (ParseNum(cell, v)) return v;
                }
            }
        }
        return -1.0;
    };
    if (speedupIdx >= 0) {
        const double nosp = speedupValue(speedupIdx, "NOSP Model 1");
        const double grid = speedupValue(speedupIdx, "Uniform Grid");
        // 50/15 = 3.33333... and 50/30 = 1.66666..., emitted at 4 decimals.
        CHECK(Near(nosp, 3.3333333333333335, kMdTol));
        CHECK(Near(grid, 1.6666666666666667, kMdTol));
        CHECK(nosp > 1.0 && grid > 1.0); // direction: baseline/test, faster -> >1

        // speedup-with-ci: each row shows BootstrapSpeedupCI95's interval, the same
        // numbers the API returns, and the interval brackets the point estimate.
        bool ciHeader = false;
        for (std::size_t i = static_cast<std::size_t>(speedupIdx); i < lines.size() && !ciHeader; ++i) {
            ciHeader = lines[i].find("| Speedup Factor | 95% CI (bootstrap) |") != std::string::npos;
        }
        CHECK(ciHeader);
        const std::map<std::string, nosp::benchmark::SpeedupWithCI> withCi =
            ex.CalculateSpeedupFactorsWithCI("Brute Force");
        for (const char* backend : { "NOSP Model 1", "Uniform Grid" }) {
            const std::string prefix = std::string("| ") + backend + " |";
            bool sawRow = false;
            for (std::size_t i = static_cast<std::size_t>(speedupIdx); i < lines.size() && !sawRow; ++i) {
                if (lines[i].rfind(prefix, 0) != 0) continue;
                sawRow = true;
                const std::vector<std::string> cells = SplitChar(lines[i], '|');
                CHECK(cells.size() >= 4);
                if (cells.size() < 4) break;
                const std::string ci = Trim(cells[3]);
                const std::size_t comma = ci.find(", ");
                CHECK(ci.size() > 2 && ci.front() == '[' && ci.back() == ']' && comma != std::string::npos);
                if (comma == std::string::npos) break;
                double lo = 0.0;
                double hi = 0.0;
                CHECK(ParseNum(ci.substr(1, comma - 1), lo));
                CHECK(ParseNum(ci.substr(comma + 2, ci.size() - comma - 3), hi));
                const nosp::benchmark::SpeedupWithCI api = withCi.at(backend);
                CHECK(Near(lo, api.lo, kMdTol));
                CHECK(Near(hi, api.hi, kMdTol));
                CHECK(lo <= api.speedup + kMdTol && api.speedup <= hi + kMdTol);
            }
            CHECK(sawRow);
        }

        // The baseline itself is excluded from its own speedup table.
        bool baselineRow = false;
        for (std::size_t i = static_cast<std::size_t>(speedupIdx); i < lines.size(); ++i) {
            if (lines[i].rfind("| Brute Force |", 0) == 0) baselineRow = true;
        }
        CHECK(!baselineRow);
    }

    // The API behind the table: same hand-computed ratios, plus the
    // documented empty result for an unknown baseline.
    const std::map<std::string, double> factors = ex.CalculateSpeedupFactors("Brute Force");
    CHECK(factors.size() == 3);
    CHECK(Near(factors.at("Brute Force"), 1.0, kStatTol));   // 50/50
    CHECK(Near(factors.at("NOSP Model 1"), 50.0 / 15.0, kStatTol));
    CHECK(Near(factors.at("Uniform Grid"), 50.0 / 30.0, kStatTol));
    CHECK(ex.CalculateSpeedupFactors("No Such Backend").empty());

    std::printf("markdown: 10-col table, best-highlight on NOSP Model 1 (15us), "
                "speedups 50/15 and 50/30 (PASS)\n");
}

// ---------------------------------------------------------------------------
// 3 — Statistics with known answers (mean/median/p50/p95/stddev) and the
// even-length median convention: the median AVERAGES the two middle samples.
// ---------------------------------------------------------------------------
void TestStatisticsKnownAnswers() {
    ReportConfig cfg;
    cfg.outputDirectory = InTestDir("/");
    AutomatedReportExporter ex(cfg);

    auto addTimes = [&ex](const char* backend, const std::vector<double>& times) {
        std::uint32_t id = 0;
        for (double t : times) {
            ViewpointMetrics vp{};
            vp.viewpointId = id++;
            vp.queryTimeUs = t;
            vp.visibleCount = 1;
            vp.totalCount = 2;
            ex.AddViewpointMetrics(backend, vp);
        }
    };

    // Odd-length symmetric set {1,2,3,4,5}:
    //   mean = 15/5 = 3
    //   median = middle sample = 3
    //   p50: rank 0.50*(5-1) = 2 -> values[2] = 3
    //   p95: rank 0.95*(5-1) = 3.8 -> 4 + 0.8*(5-4) = 4.8
    //   stddev = sqrt(((1+4+0+1+4))/5) = sqrt(2) = 1.4142135623730951...
    //   queryTimeUs (existing contract) = SUM = 15
    addTimes("Stats", { 1.0, 2.0, 3.0, 4.0, 5.0 });
    const nosp::benchmark::BenchmarkMetrics* odd = ex.GetAggregatedMetrics("Stats");
    CHECK(odd != nullptr);
    if (odd) {
        CHECK(Near(odd->meanQueryTimeUs, 3.0, kStatTol));
        CHECK(Near(odd->medianQueryTimeUs, 3.0, kStatTol));
        CHECK(Near(odd->p50QueryTimeUs, 3.0, kStatTol));
        CHECK(Near(odd->p95QueryTimeUs, 4.8, kStatTol));
        CHECK(Near(odd->stdDevQueryTimeUs, 1.4142135623730951, kStatTol));
        CHECK(Near(odd->queryTimeUs, 15.0, kStatTol)); // SUM across viewpoints
        CHECK(Near(odd->buildTimeUs, 0.0, kStatTol));  // no build data fed -> 0
        CHECK(Near(odd->neuralInferenceLatencyUs, 0.0, kStatTol));
        CHECK(Near(odd->sahHeadroomPercent, 0.0, kStatTol));
    }

    // Even-length {10,20,30,40}: median AVERAGES the two middle samples,
    // (20+30)/2 = 25 — the convention this suite pins.
    //   mean = 100/4 = 25
    //   p50: rank 0.50*3 = 1.5 -> 20 + 0.5*(30-20) = 25
    //   p95: rank 0.95*3 = 2.85 -> 30 + 0.85*(40-30) = 38.5
    //   stddev = sqrt((225+25+25+225)/4) = sqrt(125) = 11.180339887498949...
    ex.Clear();
    addTimes("Stats", { 10.0, 20.0, 30.0, 40.0 });
    const nosp::benchmark::BenchmarkMetrics* even = ex.GetAggregatedMetrics("Stats");
    CHECK(even != nullptr);
    if (even) {
        CHECK(Near(even->meanQueryTimeUs, 25.0, kStatTol));
        CHECK(Near(even->medianQueryTimeUs, 25.0, kStatTol)); // averaged middles
        CHECK(Near(even->p50QueryTimeUs, 25.0, kStatTol));
        CHECK(Near(even->p95QueryTimeUs, 38.5, kStatTol));
        CHECK(Near(even->stdDevQueryTimeUs, 11.180339887498949, kStatTol));
        CHECK(Near(even->queryTimeUs, 100.0, kStatTol));
    }

    // Unknown backend -> nullptr (documented contract).
    CHECK(ex.GetAggregatedMetrics("No Such Backend") == nullptr);

    std::printf("statistics: {1..5} -> mean/median/p50=3 p95=4.8 sd=sqrt(2); "
                "{10,20,30,40} -> median=25 averaged (PASS)\n");
}

// ---------------------------------------------------------------------------
// 4 — Empty input: documented contract is "success = every enabled file was
// written"; a no-dataset CSV is header-only (not an empty file) and still
// returns true. If it ever becomes a silent empty file, this fails.
// ---------------------------------------------------------------------------
void TestEmptyInput() {
    ReportConfig cfg;
    cfg.outputDirectory = InTestDir("/");
    AutomatedReportExporter ex(cfg);
    CHECK(ex.GetBackendCount() == 0);
    CHECK(ex.GetBackendNames().empty());

    CHECK(ex.ExportCSV("empty")); // documented: header-only CSV -> true
    const std::string path = InTestDir("empty.csv");
    CHECK(FileExists(path));
    const std::vector<std::string> lines = SplitLines(ReadFile(path));
    CHECK(lines.size() == 1); // header row only, zero data rows
    if (!lines.empty()) {
        CHECK(lines[0].rfind("Backend,Type,", 0) == 0);
        CHECK(lines[0].find("NeuralInferenceLatencyUs") != std::string::npos);
        CHECK(lines[0].find("SAHHeadroomPercent") != std::string::npos);
    }

    // Documented ExportAll contract with no datasets: true, all three files.
    CHECK(ex.ExportAll("emptyts"));
    CHECK(FileExists(InTestDir("nosp_benchmark_emptyts.csv")));
    CHECK(FileExists(InTestDir("nosp_benchmark_emptyts.md")));
    CHECK(FileExists(InTestDir("nosp_benchmark_emptyts_summary.md")));

    std::printf("empty-input: header-only CSV + ExportAll -> true, "
                "3 files written (PASS)\n");
}

// ---------------------------------------------------------------------------
// 5 — Enum round-trip for every enumerator (UNKNOWN included) and the
// defined behaviour for unrecognized input: UNKNOWN, never a guess.
// ---------------------------------------------------------------------------
void TestEnumRoundTrip() {
    struct Case { BackendType type; const char* text; };
    const Case cases[] = {
        { BackendType::BRUTE_FORCE, "Brute Force" },
        { BackendType::UNIFORM_GRID, "Uniform Grid" },
        { BackendType::OCTREE, "Octree" },
        { BackendType::BVH, "BVH" },
        { BackendType::NOSP_MODEL1, "NOSP Model 1" },
        { BackendType::NOSP_MODEL2, "NOSP Model 2" },
        { BackendType::UNKNOWN, "Unknown" },
    };
    for (const Case& c : cases) {
        const std::string s = nosp::benchmark::BackendTypeToString(c.type);
        CHECK(s == c.text);
        CHECK(nosp::benchmark::StringToBackendType(s) == c.type);
    }

    // Accepted aliases (as implemented) map to their enumerators.
    CHECK(nosp::benchmark::StringToBackendType("brute_force") == BackendType::BRUTE_FORCE);
    CHECK(nosp::benchmark::StringToBackendType("BRUTE_FORCE") == BackendType::BRUTE_FORCE);
    CHECK(nosp::benchmark::StringToBackendType("uniform_grid") == BackendType::UNIFORM_GRID);
    CHECK(nosp::benchmark::StringToBackendType("UNIFORM_GRID") == BackendType::UNIFORM_GRID);
    CHECK(nosp::benchmark::StringToBackendType("octree") == BackendType::OCTREE);
    CHECK(nosp::benchmark::StringToBackendType("bvh") == BackendType::BVH);
    CHECK(nosp::benchmark::StringToBackendType("nosp_model1") == BackendType::NOSP_MODEL1);
    CHECK(nosp::benchmark::StringToBackendType("NOSP_MODEL2") == BackendType::NOSP_MODEL2);

    // Unrecognized input -> UNKNOWN (including the empty string).
    CHECK(nosp::benchmark::StringToBackendType("Totally Bogus Backend") == BackendType::UNKNOWN);
    CHECK(nosp::benchmark::StringToBackendType("") == BackendType::UNKNOWN);
    CHECK(nosp::benchmark::StringToBackendType("octree ") == BackendType::UNKNOWN); // no trimming, exact match only

    std::printf("enum-round-trip: 7/7 enumerators, aliases, UNKNOWN fallback (PASS)\n");
}

// ---------------------------------------------------------------------------
// 6 — Nanosecond formatting: 1.5e-6 ms = 1.5 ns = 0.0015 us must render as a
// non-zero nanosecond cell and round-trip; a 4-decimal microsecond format
// would round this to "0.0015" us but the ns path must say "1.500".
// ---------------------------------------------------------------------------
void TestNanosecondFormatting() {
    ReportConfig cfg;
    cfg.outputDirectory = InTestDir("/");
    AutomatedReportExporter ex(cfg);

    // Sub-microsecond backend: 1.5e-6 ms stored as 0.0015 us (the
    // BenchmarkMetrics unit), build 0.002 us, update 0.001 us.
    ex.AddViewpointMetrics("Neural", MakeVp(0, 0.0015, 100, 200, 0.002, 0.001, 0.0015, 0.0));
    // Large backend pins the integer part: 1234.5678 us -> 1234567.800 ns.
    ex.AddViewpointMetrics("Classic", MakeVp(0, 1234.5678, 100, 200, 1234.5678, 0.0, 0.0, 0.0));

    CHECK(ex.ExportTimingBreakdown("timings")); // bare name -> <outputDirectory>/timings.csv
    const std::string path = InTestDir("timings.csv");
    CHECK(FileExists(path));

    const std::vector<std::string> lines = SplitLines(ReadFile(path));
    CHECK(lines.size() == 3); // header + one row per backend
    if (lines.size() < 3) return;

    const std::map<std::string, std::size_t> idx = HeaderIndex(lines[0]);
    CHECK(idx.count("BuildTimeNs") == 1);
    CHECK(idx.count("UpdateTimeNs") == 1);
    CHECK(idx.count("QueryTimeNs") == 1);
    CHECK(idx.count("NeuralInferenceLatencyNs") == 1);

    auto rowFor = [&lines](const char* backend) -> std::vector<std::string> {
        const std::string prefix = std::string(backend) + ",";
        for (std::size_t i = 1; i < lines.size(); ++i) {
            if (lines[i].rfind(prefix, 0) == 0) return SplitChar(lines[i], ',');
        }
        return std::vector<std::string>();
    };

    const std::vector<std::string> neural = rowFor("Neural");
    CHECK(neural.size() == SplitChar(lines[0], ',').size());
    if (!neural.empty()) {
        double buildNs = 0.0, updateNs = 0.0, queryNs = 0.0, inferNs = 0.0;
        CHECK(ParseNum(neural[idx.at("BuildTimeNs")], buildNs));
        CHECK(ParseNum(neural[idx.at("UpdateTimeNs")], updateNs));
        CHECK(ParseNum(neural[idx.at("QueryTimeNs")], queryNs));
        CHECK(ParseNum(neural[idx.at("NeuralInferenceLatencyNs")], inferNs));
        // Non-zero: sub-microsecond data must not collapse to 0.000.
        CHECK(queryNs > 0.0);
        CHECK(inferNs > 0.0);
        // 1.5e-6 ms -> 1.5 ns, round-trips within the 3-decimal ns precision.
        CHECK(Near(queryNs, 1.5, kNsTol));
        CHECK(Near(inferNs, 1.5, kNsTol));
        CHECK(Near(queryNs / 1000.0, 0.0015, kStatTol)); // back to the stored us value
        CHECK(Near(buildNs, 2.0, kNsTol));               // 0.002 us
        CHECK(Near(updateNs, 1.0, kNsTol));              // 0.001 us
    }

    const std::vector<std::string> classic = rowFor("Classic");
    if (!classic.empty()) {
        double queryNs = 0.0;
        CHECK(ParseNum(classic[idx.at("QueryTimeNs")], queryNs));
        CHECK(Near(queryNs, 1234567.8, kNsTol)); // 1234.5678 us * 1000
    }

    std::printf("nanosecond-format: 1.5e-6 ms -> 1.500 ns (non-zero), "
                "1234.5678 us -> 1234567.800 ns (PASS)\n");
}

// ---------------------------------------------------------------------------
// 7 — CalculateSpeedupFactor: header contract (fixed to match the
// implementation) says baselineTime / testTime, > 1.0 = test is faster.
// ---------------------------------------------------------------------------
void TestCalculateSpeedupFactor() {
    CHECK(Near(nosp::benchmark::CalculateSpeedupFactor(100.0, 25.0), 4.0, 1e-12));
    CHECK(Near(nosp::benchmark::CalculateSpeedupFactor(25.0, 100.0), 0.25, 1e-12)); // slower -> < 1
    CHECK(Near(nosp::benchmark::CalculateSpeedupFactor(50.0, 50.0), 1.0, 1e-12));
    // Documented guards: non-positive inputs -> 1.0 (no meaningful ratio).
    CHECK(Near(nosp::benchmark::CalculateSpeedupFactor(0.0, 10.0), 1.0, 1e-12));
    CHECK(Near(nosp::benchmark::CalculateSpeedupFactor(10.0, 0.0), 1.0, 1e-12));
    CHECK(Near(nosp::benchmark::CalculateSpeedupFactor(-5.0, 10.0), 1.0, 1e-12));
    std::printf("speedup-factor: 100/25=4, 25/100=0.25, guards->1 (PASS)\n");
}

// ---------------------------------------------------------------------------
// 8 — Recursive directory creation: a two-level-missing output directory is
// created by ExportAll and all three reports land inside it.
// ---------------------------------------------------------------------------
void TestRecursiveDirectoryCreation() {
    ReportConfig cfg;
    cfg.outputDirectory = InTestDir("nested/deeper/"); // both levels missing
    AutomatedReportExporter ex(cfg);
    SeedBackendType(ex, "Brute Force", BackendType::BRUTE_FORCE);
    ex.AddViewpointMetrics("Brute Force", MakeVp(0, 40.0, 50, 200, 10.0, 2.0, 0.0, 0.0));

    CHECK(ex.ExportAll("nest"));
    CHECK(FileExists(InTestDir("nested/deeper/nosp_benchmark_nest.csv")));
    CHECK(FileExists(InTestDir("nested/deeper/nosp_benchmark_nest.md")));
    CHECK(FileExists(InTestDir("nested/deeper/nosp_benchmark_nest_summary.md")));

    std::printf("recursive-mkdir: temp/report_exporter_test/nested/deeper "
                "created, 3 reports written (PASS)\n");
}

// --- long CSV / bootstrap / provenance helpers ----------------------------------

bool HasLine(const std::vector<std::string>& lines, const std::string& text) {
    for (const std::string& l : lines) {
        if (l == text) return true;
    }
    return false;
}

/// Uniform(0,1) draws from a fixed-seed mt19937_64 (53-bit mantissa). Local to
/// the test so fixtures never depend on the helper under test.
std::vector<double> UniformSamples(std::uint64_t seed, std::size_t n) {
    std::mt19937_64 gen(seed);
    std::vector<double> out;
    out.reserve(n);
    for (std::size_t i = 0; i < n; ++i) {
        out.push_back(static_cast<double>(gen() >> 11) * (1.0 / 9007199254740992.0));
    }
    return out;
}

/// Value of the long-CSV row (backend, metric, rep); false when absent.
bool FindLongRow(const std::vector<std::string>& lines, const std::string& backend,
                 const std::string& metric, const std::string& rep, double& value) {
    for (std::size_t i = 1; i < lines.size(); ++i) {
        const std::vector<std::string> cells = SplitChar(lines[i], ',');
        if (cells.size() == 5 && cells[1] == backend && cells[2] == metric && cells[3] == rep) {
            return ParseNum(cells[4], value);
        }
    }
    return false;
}

// ---------------------------------------------------------------------------
// 9 — Long-format CSV: header scenario,backend,metric,rep,value; one row per
// (viewpoint, metric), rep = viewpoint id. Known answers are the reference
// fixture's hand-computed values. Shortest round-trip rendering pins "40",
// "251.5". A backend name containing a comma is quoted so the row keeps 5 fields.
// ---------------------------------------------------------------------------
void TestLongCsvKnownAnswer() {
    AutomatedReportExporter ex = MakeReferenceExporter();
    CHECK(ex.ExportLongCSV("scn", "long"));
    const std::string path = InTestDir("long.csv");
    CHECK(FileExists(path));

    const std::vector<std::string> lines = SplitLines(ReadFile(path));
    // header + 5 viewpoints x 7 metrics
    CHECK(lines.size() == 36);
    if (!lines.empty()) {
        CHECK(lines[0] == "scenario,backend,metric,rep,value");
    }

    bool shapeOk = true;
    for (std::size_t i = 1; i < lines.size(); ++i) {
        const std::vector<std::string> cells = SplitChar(lines[i], ',');
        shapeOk = shapeOk && cells.size() == 5 && cells[0] == "scn";
    }
    CHECK(shapeOk);

    struct Known {
        const char* backend;
        const char* metric;
        const char* rep;
        double value;
    };
    const Known known[] = {
        { "Brute Force", "query_time_us", "0", 40.0 },
        { "Brute Force", "query_time_us", "1", 60.0 },
        { "Brute Force", "update_time_us", "1", 4.0 },
        { "Brute Force", "culling_ratio", "1", 0.85 },        // 1 - 30/200
        { "Uniform Grid", "build_time_us", "0", 8.0 },
        { "Uniform Grid", "culling_ratio", "0", 0.725 },      // 1 - 55/200
        { "NOSP Model 1", "neural_inference_latency_us", "1", 251.5 },
        { "NOSP Model 1", "sah_headroom_percent", "0", 12.5 },
    };
    for (const Known& k : known) {
        double v = 0.0;
        CHECK(FindLongRow(lines, k.backend, k.metric, k.rep, v) && Near(v, k.value, kCsvTol));
    }

    // Exact text of one whole row: integers and halves render without noise.
    bool exactFound = false;
    for (const std::string& l : lines) {
        exactFound = exactFound || l == "scn,NOSP Model 1,neural_inference_latency_us,1,251.5";
    }
    CHECK(exactFound);

    // Quoting: a comma inside a backend name must not split the row.
    ReportConfig cfg;
    cfg.outputDirectory = InTestDir("/");
    AutomatedReportExporter comma(cfg);
    comma.AddViewpointMetrics("Fast, Tiny", MakeVp(0, 5.0, 1, 2, 0.0, 0.0, 0.0, 0.0));
    CHECK(comma.ExportLongCSV("scn", "long_quoted"));
    const std::vector<std::string> qlines = SplitLines(ReadFile(InTestDir("long_quoted.csv")));
    CHECK(qlines.size() == 8); // header + 7 metrics for one viewpoint
    if (qlines.size() > 1) {
        CHECK(qlines[1] == "scn,\"Fast, Tiny\",query_time_us,0,5");
    }

    std::printf("long-csv: 36 rows (header + 5x7), known values, \"251.5\" exact, "
                "comma-quoting (PASS)\n");
}

// ---------------------------------------------------------------------------
// 10 — Bootstrap 95% CI: determinism, containment of the symmetric centre,
// width shrinkage with N, and the degenerate-input sentinels. Expectations are
// properties (not literal bounds), because bounds are data-dependent.
// ---------------------------------------------------------------------------
void TestBootstrapCI() {
    using nosp::benchmark::BootstrapMeanCI95;
    using nosp::benchmark::ConfidenceInterval;
    using nosp::benchmark::kDefaultBootstrapResamples;
    using nosp::benchmark::kDefaultBootstrapSeed;

    // Determinism: same seed -> identical bounds; different seed -> different.
    const std::vector<double> s20 = UniformSamples(11, 20);
    const ConfidenceInterval a = BootstrapMeanCI95(s20, 42, 2000);
    const ConfidenceInterval b = BootstrapMeanCI95(s20, 42, 2000);
    CHECK(a.lo == b.lo && a.hi == b.hi);
    const ConfidenceInterval c = BootstrapMeanCI95(s20, 43, 2000);
    CHECK(a.lo != c.lo || a.hi != c.hi);
    CHECK(a.lo < a.hi);

    // Defaults are the documented constants.
    const ConfidenceInterval def = BootstrapMeanCI95(s20);
    const ConfidenceInterval explicitDef =
        BootstrapMeanCI95(s20, kDefaultBootstrapSeed, kDefaultBootstrapResamples);
    CHECK(def.lo == explicitDef.lo && def.hi == explicitDef.hi);
    CHECK(kDefaultBootstrapResamples == 2000);

    // Symmetric sample {1..21}: median = mean = 11 lies inside the interval.
    std::vector<double> sym;
    for (int k = 1; k <= 21; ++k) sym.push_back(static_cast<double>(k));
    const ConfidenceInterval symCi = BootstrapMeanCI95(sym);
    CHECK(symCi.lo <= 11.0 && 11.0 <= symCi.hi);
    CHECK(symCi.lo < symCi.hi);

    // Width shrinks with N: same U(0,1) distribution, N=20 vs N=2000. Expected
    // ratio is ~sqrt(100) = 10x; the assertion only demands > 3x.
    const ConfidenceInterval ciSmall = BootstrapMeanCI95(UniformSamples(101, 20));
    const ConfidenceInterval ciLarge = BootstrapMeanCI95(UniformSamples(202, 2000));
    const double widthSmall = ciSmall.hi - ciSmall.lo;
    const double widthLarge = ciLarge.hi - ciLarge.lo;
    CHECK(widthSmall > 0.0 && widthLarge > 0.0);
    CHECK(widthLarge < widthSmall / 3.0);

    // Degenerate inputs.
    const ConfidenceInterval none = BootstrapMeanCI95(std::vector<double>());
    CHECK(std::isnan(none.lo) && std::isnan(none.hi));
    const ConfidenceInterval one = BootstrapMeanCI95(std::vector<double>{ 7.5 });
    CHECK(Near(one.lo, 7.5, kStatTol) && Near(one.hi, 7.5, kStatTol));
    const ConfidenceInterval noResamples = BootstrapMeanCI95(sym, 42, 0);
    CHECK(std::isnan(noResamples.lo) && std::isnan(noResamples.hi));

    // Member form over the reference fixture: Brute Force query times {40, 60}.
    AutomatedReportExporter ex = MakeReferenceExporter();
    const ConfidenceInterval bf = ex.CalculateMeanCI95("Brute Force");
    CHECK(bf.lo <= 50.0 && 50.0 <= bf.hi);
    const ConfidenceInterval missing = ex.CalculateMeanCI95("No Such Backend");
    CHECK(std::isnan(missing.lo) && std::isnan(missing.hi));

    std::printf("bootstrap-ci: same seed identical, other seed differs, "
                "symmetric centre inside, N=20 wider than N=2000, NaN/point sentinels (PASS)\n");
}

// ---------------------------------------------------------------------------
// 11 — Speedup with CI. Test times t sum to 100 (mean 10); baseline = 2t, so
// the point ratio of means is exactly 2.0. The bootstrap interval must bracket
// it and exclude 1.0 (no speedup). Degenerate single-value case: 5/10 -> 0.5.
// ---------------------------------------------------------------------------
void TestSpeedupWithCI() {
    using nosp::benchmark::BootstrapSpeedupCI95;
    using nosp::benchmark::ConfidenceInterval;
    using nosp::benchmark::SpeedupWithCI;

    const double t[] = { 10.0, 12.0, 8.0, 11.0, 9.0, 10.0, 13.0, 7.0, 10.0, 10.0 };
    std::vector<double> test(t, t + 10);
    std::vector<double> base;
    for (double v : test) base.push_back(2.0 * v);

    const ConfidenceInterval ci = BootstrapSpeedupCI95(base, test);
    CHECK(ci.lo < 2.0 && 2.0 < ci.hi);
    CHECK(ci.lo > 1.0);
    const ConfidenceInterval again = BootstrapSpeedupCI95(base, test);
    CHECK(ci.lo == again.lo && ci.hi == again.hi);

    const ConfidenceInterval single = BootstrapSpeedupCI95(std::vector<double>{ 5.0 },
                                                           std::vector<double>{ 10.0 });
    CHECK(Near(single.lo, 0.5, kStatTol) && Near(single.hi, 0.5, kStatTol));
    const ConfidenceInterval empty = BootstrapSpeedupCI95(std::vector<double>(), test);
    CHECK(std::isnan(empty.lo) && std::isnan(empty.hi));

    // Exporter path: per-backend point estimates equal CalculateSpeedupFactors.
    ReportConfig cfg;
    cfg.outputDirectory = InTestDir("/");
    AutomatedReportExporter ex(cfg);
    for (std::size_t i = 0; i < 10; ++i) {
        ex.AddViewpointMetrics("Baseline", MakeVp(static_cast<std::uint32_t>(i), 2.0 * t[i], 1, 2,
                                                  0.0, 0.0, 0.0, 0.0));
        ex.AddViewpointMetrics("NOSP", MakeVp(static_cast<std::uint32_t>(i), t[i], 1, 2,
                                              0.0, 0.0, 0.0, 0.0));
    }
    const std::map<std::string, SpeedupWithCI> speedups = ex.CalculateSpeedupFactorsWithCI("Baseline");
    CHECK(speedups.size() == 2);
    if (speedups.count("NOSP") == 1 && speedups.count("Baseline") == 1) {
        const SpeedupWithCI& nosp = speedups.at("NOSP");
        CHECK(Near(nosp.speedup, 2.0, kStatTol));
        CHECK(nosp.lo <= nosp.speedup && nosp.speedup <= nosp.hi);
        CHECK(nosp.lo < 2.0 && 2.0 < nosp.hi);

        // Baseline against itself: point 1.0, interval centred on 1.0.
        const SpeedupWithCI& self = speedups.at("Baseline");
        CHECK(Near(self.speedup, 1.0, kStatTol));
        CHECK(self.lo <= 1.0 && 1.0 <= self.hi);
    }
    CHECK(ex.CalculateSpeedupFactorsWithCI("No Such Backend").empty());

    // Point estimates agree with the existing (CI-free) API.
    const std::map<std::string, double> bare = ex.CalculateSpeedupFactors("Baseline");
    CHECK(bare.size() == speedups.size());
    for (const auto& [name, entry] : speedups) {
        CHECK(bare.count(name) == 1 && Near(bare.at(name), entry.speedup, kStatTol));
    }

    std::printf("speedup-ci: point 2.0 bracketed by bootstrap CI, baseline-vs-self "
                "contains 1.0, unknown baseline -> empty (PASS)\n");
}

// ---------------------------------------------------------------------------
// 12 — Markdown provenance header: caller values appear verbatim, empty fields
// render "unknown", and the default (no provenance) config is all "unknown".
// ---------------------------------------------------------------------------
void TestProvenanceHeader() {
    ReportConfig cfg;
    cfg.outputDirectory = InTestDir("/");
    cfg.provenance.gitSha = "deadbeef1234";
    cfg.provenance.configHash = "";            // empty -> "unknown"
    cfg.provenance.machineInfo = "Test Rig 8C";
    AutomatedReportExporter ex(cfg);
    SeedBackendType(ex, "Brute Force", BackendType::BRUTE_FORCE);
    ex.AddViewpointMetrics("Brute Force", MakeVp(0, 40.0, 50, 200, 10.0, 2.0, 0.0, 0.0));

    CHECK(ex.ExportMarkdown("provenance"));
    const std::vector<std::string> lines = SplitLines(ReadFile(InTestDir("provenance.md")));
    CHECK(HasLine(lines, "## Provenance"));
    CHECK(HasLine(lines, "- **Git SHA:** deadbeef1234"));
    CHECK(HasLine(lines, "- **Config hash:** unknown"));
    CHECK(HasLine(lines, "- **Machine:** Test Rig 8C"));

    ReportConfig bareCfg;
    bareCfg.outputDirectory = InTestDir("/");
    AutomatedReportExporter bare(bareCfg);
    SeedBackendType(bare, "Brute Force", BackendType::BRUTE_FORCE);
    bare.AddViewpointMetrics("Brute Force", MakeVp(0, 40.0, 50, 200, 10.0, 2.0, 0.0, 0.0));
    CHECK(bare.ExportMarkdown("provenance_default"));
    const std::vector<std::string> bareLines =
        SplitLines(ReadFile(InTestDir("provenance_default.md")));
    CHECK(HasLine(bareLines, "- **Git SHA:** unknown"));
    CHECK(HasLine(bareLines, "- **Config hash:** unknown"));
    CHECK(HasLine(bareLines, "- **Machine:** unknown"));

    std::printf("provenance: Git SHA / Machine verbatim, empty fields -> unknown (PASS)\n");
}

} // namespace

int main() {
    std::printf("Running report-exporter tests...\n");
    RemoveCreatedArtifacts(); // idempotent: clear leftovers from a failed run

    TestCsvRoundTrip();
    TestMarkdownHighlightAndSpeedup();
    TestStatisticsKnownAnswers();
    TestEmptyInput();
    TestEnumRoundTrip();
    TestNanosecondFormatting();
    TestCalculateSpeedupFactor();
    TestRecursiveDirectoryCreation();
    TestLongCsvKnownAnswer();
    TestBootstrapCI();
    TestSpeedupWithCI();
    TestProvenanceHeader();

    RemoveCreatedArtifacts(); // leave temp/report_exporter_test/ file-free (dir kept)

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
