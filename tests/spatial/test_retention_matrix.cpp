// Tests for nosp::spatial::RetentionMatrix, the bucket selector and the .nosprm file
// (backlog cached-partition-buckets: retention-matrix, bucket-selector, heldout-and-paths).
// Synthetic DatasetRecords only: hand-checked retention values, greedy vs exhaustive
// on tiny instances, curve monotonicity, knee, .nosprm round trip and CRC refusal.

#include "nosp/spatial/RetentionMatrix.hpp"

#include "../NoAllocTestHarness.hpp"

#include <bit>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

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

#define CHECK_NEAR(a, b, eps)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        const double va_ = static_cast<double>(a);                                   \
        const double vb_ = static_cast<double>(b);                                   \
        if (!(std::fabs(va_ - vb_) <= (eps))) {                                      \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s = %.9g, expected %.9g\n", __FILE__, \
                         __LINE__, #a, va_, vb_);                                    \
        }                                                                            \
    } while (0)

constexpr float kInf = std::numeric_limits<float>::infinity();
constexpr float kNaN = std::numeric_limits<float>::quiet_NaN();

/// A record with every candidate rejected (+inf) and the given SAH / best costs.
DatasetRecord MakeRecord(std::uint32_t viewpointId, float sah, float best) {
    DatasetRecord r{};
    r.pose.viewpointId = viewpointId;
    r.sahCost = sah;
    r.bestCost = best;
    for (std::size_t c = 0; c < kCandidateCount; ++c) r.costVector[c] = kInf;
    return r;
}

/// Records for a cover table: `covers[c]` lists the poses where candidate c keeps
/// the best cost (8.0 against SAH 10, so rho = 1 and covered); everywhere else it
/// costs 9.5 (rho = 0.25, not covered). Candidates not listed stay rejected.
std::vector<DatasetRecord> MakeCoverRecords(std::uint32_t poses,
                                            const std::vector<std::vector<std::uint32_t>>& covers) {
    std::vector<DatasetRecord> records;
    for (std::uint32_t p = 0; p < poses; ++p) records.push_back(MakeRecord(p, 10.0f, 8.0f));
    for (std::uint32_t c = 0; c < covers.size(); ++c) {
        for (std::uint32_t p = 0; p < poses; ++p) {
            bool in = false;
            for (const std::uint32_t q : covers[c]) in = in || (q == p);
            records[p].costVector[c] = in ? 8.0f : 9.5f;
        }
    }
    return records;
}

/// Exhaustive maximum coverage of any n-subset of the usable candidates (tiny instances only).
std::uint32_t ExhaustiveMaxCover(const RetentionMatrix& m, std::uint32_t n, std::uint32_t poses) {
    std::vector<std::uint32_t> usable;
    for (std::uint32_t c = 0; c < m.CandidateCount(); ++c) {
        if (m.CandidateUsable(c)) usable.push_back(c);
    }
    std::uint32_t best = 0;
    const std::uint32_t k = static_cast<std::uint32_t>(usable.size());
    for (std::uint32_t mask = 0; mask < (1u << k); ++mask) {
        if (static_cast<std::uint32_t>(std::popcount(mask)) != n) continue;
        std::uint32_t covered = 0;
        for (std::uint32_t p = 0; p < poses; ++p) {
            for (std::uint32_t j = 0; j < k; ++j) {
                if (((mask >> j) & 1u) && m.Covers(p, usable[j])) {
                    ++covered;
                    break;
                }
            }
        }
        if (covered > best) best = covered;
    }
    return best;
}

std::filesystem::path ScratchDir() {
    const std::filesystem::path dir = std::filesystem::temp_directory_path() / "nosp_retention_matrix_test";
    std::filesystem::create_directories(dir);
    return dir;
}

// -----------------------------------------------------------------------------
// Axis candidate grid
// -----------------------------------------------------------------------------
void TestAxisCandidateGrid() {
    const AxisCandidate first = AxisCandidateOf(0);
    CHECK(first.axis == 0 && first.step == 0 && first.offset == 0.0f);
    const AxisCandidate mid = AxisCandidateOf(25);
    CHECK(mid.axis == 0 && mid.step == 25 && mid.offset == 0.5f);
    const AxisCandidate yFirst = AxisCandidateOf(51);
    CHECK(yFirst.axis == 1 && yFirst.step == 0);
    const AxisCandidate last = AxisCandidateOf(152);
    CHECK(last.axis == 2 && last.step == 50 && last.offset == 1.0f);
}

// -----------------------------------------------------------------------------
// Hand-checked retention values and the flat rule
// -----------------------------------------------------------------------------
void TestRetentionHandChecked() {
    // pose 0: SAH 10, best 8 (headroom 2 = 20 % of SAH, non-flat)
    // pose 1: SAH 10, best 9.99 (headroom 0.1 % < 0.5 %: flat)
    // pose 2: SAH 10, no optimum (flat; cOpt collapses to SAH)
    // pose 3: SAH 10, best 8 (non-flat, the winner is candidate 0)
    std::vector<DatasetRecord> records;
    records.push_back(MakeRecord(100, 10.0f, 8.0f));
    records.push_back(MakeRecord(101, 10.0f, 9.99f));
    records.push_back(MakeRecord(102, 10.0f, kInf));
    records.push_back(MakeRecord(103, 10.0f, 8.0f));
    records[0].costVector[0] = 9.0f;   // rho = (10 - 9) / 2 = 0.5
    records[0].costVector[1] = 8.0f;   // rho = 1
    records[0].costVector[2] = 10.5f;  // rho = -0.25
    records[0].costVector[3] = 8.1f;   // rho = 0.95, covers
    records[0].costVector[4] = 8.19f;  // rho = 0.905, covers
    records[0].costVector[5] = 8.3f;   // rho = 0.85, does not cover
    records[1].costVector[0] = 10.0f;  // flat: 10 <= 9.99 * 1.005 = 10.04
    records[1].costVector[1] = 10.1f;  // flat: 10.1 > 10.04
    records[2].costVector[0] = 10.04f; // flat without optimum: 10.04 <= 10 * 1.005 = 10.05
    records[2].costVector[1] = 10.06f;
    records[3].costVector[0] = 8.0f;   // winner: rho = 1

    const RetentionMatrix m = RetentionMatrix::FromDataset(records);
    CHECK(m.PoseCount() == 4 && m.CandidateCount() == kCandidateCount);
    CHECK(m.PoseId(0) == 100 && m.PoseId(3) == 103);

    CHECK_NEAR(m.Rho(0, 0), 0.5, 1e-6);
    CHECK_NEAR(m.Rho(0, 1), 1.0, 1e-6);
    CHECK_NEAR(m.Rho(0, 2), -0.25, 1e-6);
    CHECK(std::isinf(m.Rho(0, 6)) && m.Rho(0, 6) < 0.0f);
    CHECK(m.Covers(0, 1));
    CHECK(m.Covers(0, 3));
    CHECK(m.Covers(0, 4));
    CHECK(!m.Covers(0, 5));
    CHECK(!m.Covers(0, 2));
    CHECK(!m.Covers(0, 6));

    CHECK(!m.IsFlat(0));
    CHECK(m.IsFlat(1) && m.IsFlat(2) && !m.IsFlat(3));
    CHECK(std::isnan(m.Rho(1, 0)) && std::isnan(m.Rho(2, 0)));
    CHECK(m.Covers(1, 0));
    CHECK(!m.Covers(1, 1));
    CHECK(m.Covers(2, 0));
    CHECK(!m.Covers(2, 1));

    CHECK_NEAR(m.Rho(3, 0), 1.0, 1e-6); // own winner keeps the whole gain
    CHECK(m.Covers(3, 0));

    CHECK(m.CandidateUsable(0) && m.CandidateUsable(1));
    CHECK(!m.CandidateUsable(6)); // rejected (+inf) at every pose: a degenerate plane
    CHECK(!m.CandidateUsable(7));

    // rho <= 1 for every finite value (the axis minimum bounds every candidate).
    bool bounded = true;
    for (std::uint32_t p = 0; p < m.PoseCount(); ++p) {
        for (std::uint32_t c = 0; c < m.CandidateCount(); ++c) {
            const float r = m.Rho(p, c);
            if (!std::isnan(r) && r > 1.0f + 1e-6f) bounded = false;
        }
    }
    CHECK(bounded);
    CHECK(m.FlatCount() == 2);
}

void TestFromDatasetRefusals() {
    bool threw = false;
    try {
        (void)RetentionMatrix::FromDataset(std::span<const DatasetRecord>{});
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);

    std::vector<DatasetRecord> bad;
    bad.push_back(MakeRecord(0, kNaN, 8.0f));
    threw = false;
    try {
        (void)RetentionMatrix::FromDataset(bad);
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);
}

// -----------------------------------------------------------------------------
// Greedy cover vs exhaustive on a tiny instance
// -----------------------------------------------------------------------------
void TestGreedyFixtureAndExhaustive() {
    // 6 poses, 4 candidates:  c0 {0,1,2}  c1 {3,4}  c2 {0,3,5}  c3 {4,5}
    const auto records = MakeCoverRecords(6, { { 0, 1, 2 }, { 3, 4 }, { 0, 3, 5 }, { 4, 5 } });
    const RetentionMatrix m = RetentionMatrix::FromDataset(records);

    const BucketSuggestion s = SuggestBucketCount(m, 4);
    CHECK(s.greedyOrder.size() == 4);
    // Gain ties go to the larger sum of rho, then to the lower id: c0, then c2, then c1.
    CHECK(s.greedyOrder.size() >= 3 && s.greedyOrder[0] == 0 && s.greedyOrder[1] == 2 && s.greedyOrder[2] == 1);
    CHECK(s.curve.size() == 4);
    CHECK(s.curve[0].covered == 3 && s.curve[1].covered == 5 && s.curve[2].covered == 6);
    CHECK(s.fullCoverageN.has_value() && *s.fullCoverageN == 3);

    // Greedy matches exhaustive on this instance for every n.
    for (std::uint32_t n = 1; n <= 3; ++n) {
        CHECK(s.curve[n - 1].covered == ExhaustiveMaxCover(m, n, 6));
    }

    // Coverage curve: non-decreasing.
    for (std::size_t i = 1; i < s.curve.size(); ++i) {
        CHECK(s.curve[i].coverage >= s.curve[i - 1].coverage);
    }

    // Flat share and non-flat coverage are printed with every figure.
    CHECK_NEAR(s.curve[2].flatShare, 0.0, 1e-12);
    CHECK_NEAR(s.curve[2].nonFlatCoverage, 1.0, 1e-12);
    CHECK_NEAR(s.curve[2].optimumUpperBound, 6.0, 1e-9); // covered / (1 - 1/e) capped at 6 poses
}

void TestSwapRefinementImprovesGreedy() {
    // 6 poses, 3 candidates: c0 {0,1,2,3}  c1 {0,1,4}  c2 {2,3,5}.
    // Greedy n = 2 picks c0 then c1 (covers 5); swapping c0 for c2 covers all 6.
    const auto records = MakeCoverRecords(6, { { 0, 1, 2, 3 }, { 0, 1, 4 }, { 2, 3, 5 } });
    const RetentionMatrix m = RetentionMatrix::FromDataset(records);

    const BucketSuggestion s = SuggestBucketCount(m, 2);
    CHECK(s.curve.size() == 2 && s.curve[1].covered == 5);

    const BucketSelection sel = SelectBuckets(m, 2);
    CHECK(sel.n == 2);
    CHECK(sel.swapsApplied == 1);
    CHECK(sel.point.covered == 6 && sel.point.uncovered == 0);
    CHECK(sel.buckets.size() == 2 && sel.buckets[0] == 2 && sel.buckets[1] == 1);
    CHECK(sel.assignment.size() == 6);
    for (std::uint32_t p = 0; p < 6; ++p) CHECK(sel.assignment[p] != kNoBucket);
}

void TestUncoverablePoseReported() {
    // Pose 3 is covered by no candidate: no full coverage, and it stays uncovered.
    const auto records = MakeCoverRecords(4, { { 0, 1 }, { 2 } });
    const RetentionMatrix m = RetentionMatrix::FromDataset(records);

    const BucketSuggestion s = SuggestBucketCount(m, 2);
    CHECK(!s.fullCoverageN.has_value());
    CHECK(s.curve.back().uncovered == 1);

    const BucketSelection sel = SelectBuckets(m, 2);
    CHECK(sel.point.uncovered == 1);
    CHECK(sel.point.covered == 3);
}

void TestHeldOutMaskSeparate() {
    // Selection on poses 1..3 only; pose 0 is held out and covered by nothing selected.
    const auto records = MakeCoverRecords(4, { { 1, 2 }, { 3 }, { 0 } });
    const RetentionMatrix m = RetentionMatrix::FromDataset(records);
    const std::vector<std::uint8_t> selectMask = { 0, 1, 1, 1 };
    const std::vector<std::uint8_t> heldMask = { 1, 0, 0, 0 };

    const BucketSuggestion s = SuggestBucketCount(m, 3, selectMask);
    CHECK(s.curve.back().poses == 3);
    CHECK(s.curve.back().uncovered == 0);
    CHECK(s.fullCoverageN.has_value() && *s.fullCoverageN == 2);

    const std::vector<std::uint32_t> picked = s.greedyOrder;
    const CoveragePoint held = EvaluateBuckets(m, std::span<const std::uint32_t>(picked.data(), 2), heldMask);
    CHECK(held.poses == 1 && held.covered == 0 && held.uncovered == 1);
    // The held-out figures never feed the selection.
    CHECK(s.curve.back().poses != held.poses);
}

void TestRandomGreedyBoundAndMonotone() {
    // Deterministic LCG: 30 poses x 10 candidates, a random cover table.
    std::uint32_t state = 12345u;
    auto next = [&state]() {
        state = state * 1664525u + 1013904223u;
        return state >> 8;
    };
    bool monotone = true;
    bool bound = true;
    for (int trial = 0; trial < 8; ++trial) {
        std::vector<std::vector<std::uint32_t>> covers(10);
        for (std::uint32_t c = 0; c < 10; ++c) {
            for (std::uint32_t p = 0; p < 30; ++p) {
                if (next() % 4u == 0u) covers[c].push_back(p);
            }
        }
        const auto records = MakeCoverRecords(30, covers);
        const RetentionMatrix m = RetentionMatrix::FromDataset(records);
        const BucketSuggestion s = SuggestBucketCount(m, 4);
        for (std::size_t i = 1; i < s.curve.size(); ++i) {
            if (s.curve[i].covered < s.curve[i - 1].covered) monotone = false;
        }
        for (std::uint32_t n = 1; n <= s.curve.size(); ++n) {
            const double opt = static_cast<double>(ExhaustiveMaxCover(m, n, 30));
            // Greedy is within (1 - 1/e) of the optimum; exact only in these tiny cases.
            if (static_cast<double>(s.curve[n - 1].covered) < (1.0 - 0.36787944117144233) * opt - 1e-9) bound = false;
        }
    }
    CHECK(monotone);
    CHECK(bound);
}

// -----------------------------------------------------------------------------
// Knee
// -----------------------------------------------------------------------------
void TestKneedleKnownCurve() {
    const std::vector<double> saturating = { 0.3, 0.6, 0.8, 0.9, 0.95, 0.97, 0.98, 0.99 };
    CHECK(KneedleKnee(saturating) == 4);
    const std::vector<double> flat = { 0.5, 0.5, 0.5 };
    CHECK(KneedleKnee(flat) == 1);
    const std::vector<double> single = { 0.7 };
    CHECK(KneedleKnee(single) == 1);
}

// -----------------------------------------------------------------------------
// .nosprm round trip and refusals
// -----------------------------------------------------------------------------
std::vector<char> ReadAll(const std::filesystem::path& path) {
    std::ifstream in(path, std::ios::binary);
    return std::vector<char>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

void WriteAll(const std::filesystem::path& path, const std::vector<char>& bytes) {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
}

bool LoadThrows(const std::filesystem::path& path, const char* needle) {
    try {
        (void)RetentionMatrix::Load(path);
        return false;
    } catch (const std::runtime_error& e) {
        return std::string(e.what()).find(needle) != std::string::npos;
    }
}

void TestNosprmRoundTripAndCrc() {
    const auto records = MakeCoverRecords(5, { { 0, 1 }, { 2, 3, 4 }, { 1, 4 } });
    RetentionConfig cfg{};
    cfg.threshold = 0.9f;
    RetentionMatrix m = RetentionMatrix::FromDataset(records, cfg, 0xABCD1234u);
    const std::filesystem::path dir = ScratchDir();
    const std::filesystem::path file = dir / "roundtrip.nosprm";
    m.Save(file);

    const RetentionMatrix back = RetentionMatrix::Load(file);
    CHECK(back.PoseCount() == m.PoseCount() && back.CandidateCount() == m.CandidateCount());
    CHECK(back.DatasetPayloadCrc32() == 0xABCD1234u);
    CHECK(back.Config().threshold == cfg.threshold && back.Config().epsilonFlat == cfg.epsilonFlat);
    bool same = true;
    for (std::uint32_t p = 0; p < m.PoseCount(); ++p) {
        same = same && back.PoseId(p) == m.PoseId(p) && back.IsFlat(p) == m.IsFlat(p);
        for (std::uint32_t c = 0; c < m.CandidateCount(); ++c) {
            const float a = m.Rho(p, c);
            const float b = back.Rho(p, c);
            if (std::memcmp(&a, &b, sizeof a) != 0) same = false;
            if (m.Covers(p, c) != back.Covers(p, c)) same = false;
        }
    }
    for (std::uint32_t c = 0; c < m.CandidateCount(); ++c) {
        same = same && back.CandidateUsable(c) == m.CandidateUsable(c);
    }
    CHECK(same);

    // One flipped byte inside the rho block -> CRC refusal.
    std::vector<char> bytes = ReadAll(file);
    const std::filesystem::path corrupt = dir / "corrupt.nosprm";
    std::vector<char> flipped = bytes;
    flipped[flipped.size() / 2] = static_cast<char>(flipped[flipped.size() / 2] ^ 0x5A);
    WriteAll(corrupt, flipped);
    CHECK(LoadThrows(corrupt, "CRC32"));

    // Bad magic.
    std::vector<char> badMagic = bytes;
    badMagic[0] = 'X';
    WriteAll(corrupt, badMagic);
    CHECK(LoadThrows(corrupt, "magic"));

    // Truncated file.
    std::vector<char> truncated(bytes.begin(), bytes.end() - 16);
    WriteAll(corrupt, truncated);
    CHECK(LoadThrows(corrupt, "size"));

    std::error_code ec;
    std::filesystem::remove(corrupt, ec);
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    TestAxisCandidateGrid();
    TestRetentionHandChecked();
    TestFromDatasetRefusals();
    TestGreedyFixtureAndExhaustive();
    TestSwapRefinementImprovesGreedy();
    TestUncoverablePoseReported();
    TestHeldOutMaskSeparate();
    TestRandomGreedyBoundAndMonotone();
    TestKneedleKnownCurve();
    TestNosprmRoundTripAndCrc();

    std::printf("retention_matrix: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0 && nosp::test::GetFailureCount() == 0) ? 0 : 1;
}
