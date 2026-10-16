// test_family_compare.cpp -- nosp_family_compare's library (family-comparison-report).
//
//  U  deterministic, evenly spaced equal-budget subsample; ties within the
//     tolerance are counted as shared, not as outright wins.
//  G  budget-bias fixture: family A = family B's candidates (made slightly
//     WORSE exactly at A's equal-budget sample positions) plus cheaper extras
//     elsewhere. A must lead at full budget and lose at equal budget, and the
//     verdict must say the lead does not survive. Every number in the verdict
//     lines must appear in the report tables.
//  N  missing sidecar -> LoadFamilyCompareInput refuses (the CLI exits 2).
//  D  the same input gives byte-identical Markdown.

#include "nosp/spatial/FamilyCompare.hpp"

#include <cmath>
#include <cstdio>
#include <filesystem>
#include <limits>
#include <random>
#include <regex>
#include <string>
#include <vector>

using namespace nosp::spatial;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

void TestSubsampleAndTies() {
    const auto a = EqualBudgetIndices(100, 10);
    CHECK(a.size() == 10);
    CHECK(a.front() == 5 && a.back() == 95);
    for (std::size_t i = 1; i < a.size(); ++i) CHECK(a[i] - a[i - 1] == 10);
    CHECK(EqualBudgetIndices(100, 10) == a); // deterministic
    CHECK(EqualBudgetIndices(7, 20).size() == 7);

    // Two families, one view: costs 100.00 and 100.05 tie at 0.1 %.
    FamilyCompareInput in;
    in.views = 1;
    in.sahCost = { 200.0f };
    in.families = { { "p", 1, { 100.00f } }, { "q", 1, { 100.05f } } };
    const auto r = CompareFamilies(in, 0.001);
    CHECK(r.perViewWinnerFull[0] == -1);
    CHECK(r.full[0].wins == 0 && r.full[0].ties == 1 && r.full[1].ties == 1);
    const auto r2 = CompareFamilies(in, 0.0); // no tolerance: p wins outright
    CHECK(r2.perViewWinnerFull[0] == 0 && r2.full[0].wins == 1);
    std::printf("U: subsample 100->10 = 5,15,...,95 (deterministic); a 0.05%% gap is a shared win at "
                "tie 0.1%%, an outright win at tie 0\n");
}

FamilyCompareInput BudgetBiasFixture() {
    const std::uint32_t views = 40;
    std::mt19937 rng(7u);
    std::uniform_real_distribution<float> u(100.0f, 200.0f);
    FamilyCompareInput in;
    in.views = views;
    in.sahCost.assign(views, 250.0f);
    FamilyCostTable B{ "B", 10, std::vector<float>(views * 10) };
    for (auto& c : B.costs) c = u(rng);
    FamilyCostTable A{ "A", 100, std::vector<float>(views * 100) };
    const auto sample = EqualBudgetIndices(100, 10);
    for (std::uint32_t v = 0; v < views; ++v) {
        float bBest = std::numeric_limits<float>::infinity();
        for (std::uint32_t c = 0; c < 10; ++c) bBest = std::min(bBest, B.costs[v * 10 + c]);
        for (std::uint32_t c = 0; c < 100; ++c) A.costs[v * 100 + c] = 300.0f; // poor by default
        // A's equal-budget sample = B's candidates, each made 5 % worse.
        for (std::uint32_t k = 0; k < 10; ++k) A.costs[v * 100 + sample[k]] = B.costs[v * 10 + k] * 1.05f;
        // Cheaper extras OFF the sample positions: A wins at full budget.
        A.costs[v * 100 + 1] = bBest * 0.9f;
    }
    in.families = { A, B };
    return in;
}

void TestBudgetBias() {
    const auto r = CompareFamilies(BudgetBiasFixture());
    CHECK(r.equalBudget == 10);
    CHECK(r.full[0].name == "A" && r.full[0].wins == r.views);  // A leads at full budget
    CHECK(r.equal[1].name == "B" && r.equal[1].wins == r.views); // B leads at equal budget
    bool flagged = false;
    for (const auto& v : r.verdicts) flagged = flagged || v.find("does not survive equal budget") != std::string::npos;
    CHECK(flagged);

    // Every number in the verdicts is printed in a table.
    const std::string md = FormatFamilyCompareMarkdown(r, "fixture");
    const std::string tables = md.substr(0, md.find("## Verdict"));
    const std::regex num(R"((\d+\.\d+))");
    int untraceable = 0;
    for (const auto& v : r.verdicts) {
        for (std::sregex_iterator it(v.begin(), v.end(), num), end; it != end; ++it) {
            if (tables.find(it->str()) == std::string::npos) ++untraceable;
        }
    }
    CHECK(untraceable == 0);
    std::printf("G: budget-bias fixture: A wins %u/%u at full budget, B wins %u/%u at equal budget, "
                "flip flagged in the verdict; %d untraceable verdict numbers\n",
                r.full[0].wins, r.views, r.equal[1].wins, r.views, untraceable);
}

void TestMissingSidecarAndDeterminism() {
    FamilyCompareInput in;
    std::string err;
    CHECK(!LoadFamilyCompareInput(std::filesystem::path("does_not_exist.nospds"), in, err));
    CHECK(!err.empty());
    const auto f = BudgetBiasFixture();
    CHECK(FormatFamilyCompareMarkdown(CompareFamilies(f), "x") ==
          FormatFamilyCompareMarkdown(CompareFamilies(f), "x"));
    std::printf("N/D: missing dataset refused ('%s'); report byte-identical on rerun\n", err.c_str());
}

} // namespace

int main() {
    TestSubsampleAndTies();
    TestBudgetBias();
    TestMissingSidecarAndDeterminism();
    std::printf("family_compare: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
