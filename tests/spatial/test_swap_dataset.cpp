// Tests for nosp::spatial SwapDataset (.nospsws) and the Model 5 feature layout
// v1 / LabelFromRegret (plan_path_segment_swap_scheduler.md Stage 2 Item 5).
//
// Cases:
//   features   hand-computed layout v1 values, short span, zero allocations
//   labels     argmin with ties (no-swap block d = H first, then lower d, then lower
//              k_to), infinities, bad size
//   round_trip Save -> Load, every field equal (bitwise for floats and doubles)
//   corruption flipped byte, truncation, layout / version patch with CRC fix-up
//   save_refuses inconsistent sizes and writes nothing
//
// Harness style copied from tests/spatial/test_flatbvh_serialize.cpp. The
// zero-allocation gate comes from tests/NoAllocTestHarness.hpp, which needs its
// .cpp linked.

#include "nosp/spatial/FlatBvhSerialize.hpp"
#include "nosp/spatial/SwapDataset.hpp"

#include "../NoAllocTestHarness.hpp"

#include <array>
#include <bit>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
#include <random>
#include <span>
#include <string>
#include <vector>

using nosp::spatial::EncodeSwapFeaturesV1;
using nosp::spatial::LabelFromRegret;
using nosp::spatial::SwapDataset;
using nosp::spatial::SwapFeatureCount;
using nosp::spatial::SwapFeatureInput;
using nosp::spatial::SwapRegime;
using nosp::spatial::SwapRow;
using nosp::spatial::SwapRun;
using nosp::spatial::kSwapFeatureLayout;

namespace fs = std::filesystem;

namespace {

int g_checks = 0;
int g_failures = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

constexpr float kInf = std::numeric_limits<float>::infinity();

bool Near(float a, float b, float tol = 1e-6f) { return std::fabs(a - b) <= tol; }

bool SameFloat(float a, float b) { return std::bit_cast<std::uint32_t>(a) == std::bit_cast<std::uint32_t>(b); }

bool SameDouble(double a, double b) { return std::bit_cast<std::uint64_t>(a) == std::bit_cast<std::uint64_t>(b); }

// ---------------------------------------------------------------------------
// features
// ---------------------------------------------------------------------------

void TestFeatures() {
    CHECK(SwapFeatureCount(5) == 23);
    CHECK(kSwapFeatureLayout == 1);

    // Case 1: camera at (2,0,0) looking at the origin, radius 1, u = 0.25,
    // active tree 2 of 5, 4 of H = 8 segments since the swap, no previous segment.
    //   [0..2]   (2,0,0) / 1                      -> 2, 0, 0
    //   [3..5]   unit (target - position)         -> -1, 0, 0
    //   [6..8]   zeros (no previous segment)      -> 0, 0, 0
    //   [9]      u                                -> 0.25
    //   [10..15] sin(2pi u), cos(2pi u), sin(4pi u), cos(4pi u), sin(8pi u), cos(8pi u)
    //            at u = 1/4: sin(pi/2)=1, cos(pi/2)=0, sin(pi)=0, cos(pi)=-1, sin(2pi)=0, cos(2pi)=1
    //   [16..20] one-hot of tree 2                -> 0, 0, 1, 0, 0
    //   [21]     min(4, 8) / 8                    -> 0.5
    //   [22]     in-flight flag                   -> 0
    {
        SwapFeatureInput in;
        in.position = {2.0f, 0.0f, 0.0f};
        in.target = {0.0f, 0.0f, 0.0f};
        in.meshCenter = {0.0f, 0.0f, 0.0f};
        in.meshRadius = 1.0f;
        in.arc01 = 0.25f;
        in.activeTree = 2;
        in.k = 5;
        in.segmentsSinceSwap = 4;
        in.horizon = 8;
        in.hasPrevious = false;
        in.inFlight = false;

        const std::array<float, 23> expect = {2.0f,  0.0f, 0.0f, -1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f,
                                              0.25f, 1.0f, 0.0f, 0.0f,  -1.0f, 0.0f, 1.0f, 0.0f, 0.0f,
                                              1.0f,  0.0f, 0.0f, 0.5f,  0.0f};
        std::array<float, 23> f{};
        NOSP_EXPECT_NO_ALLOC({ EncodeSwapFeaturesV1(in, f); });
        for (std::size_t i = 0; i < expect.size(); ++i) {
            CHECK(Near(f[i], expect[i]));
        }
    }

    // Case 2: center (1,1,1), radius 2, previous segment start (4,0,-2),
    // position (5,1,-2), target (5,4,2) so the direction is (0, 0.6, 0.8).
    //   [0..2]   ((5,1,-2) - (1,1,1)) / 2         -> 2, 0, -1.5
    //   [6..8]   ((5,1,-2) - (4,0,-2)) / 2        -> 0.5, 0.5, 0
    //   u = 0.5: sin/cos of pi, 2pi, 4pi          -> 0, -1, 0, 1, 0, 1
    //   active 0 -> one-hot first slot
    //   since 12 > H = 8 -> clamped, feature 1.0; in-flight 1
    {
        SwapFeatureInput in;
        in.position = {5.0f, 1.0f, -2.0f};
        in.target = {5.0f, 4.0f, 2.0f};
        in.meshCenter = {1.0f, 1.0f, 1.0f};
        in.meshRadius = 2.0f;
        in.previousSegmentPosition = {4.0f, 0.0f, -2.0f};
        in.hasPrevious = true;
        in.arc01 = 0.5f;
        in.activeTree = 0;
        in.k = 5;
        in.segmentsSinceSwap = 12;
        in.horizon = 8;
        in.inFlight = true;

        const std::array<float, 23> expect = {2.0f, 0.0f,  -1.5f, 0.0f, 0.6f, 0.8f, 0.5f,  0.5f, 0.0f,
                                              0.5f, 0.0f,  -1.0f, 0.0f, 1.0f, 0.0f, 1.0f,  1.0f, 0.0f,
                                              0.0f, 0.0f,  0.0f,  1.0f, 1.0f};
        std::array<float, 23> f{};
        NOSP_EXPECT_NO_ALLOC({ EncodeSwapFeaturesV1(in, f); });
        for (std::size_t i = 0; i < expect.size(); ++i) {
            CHECK(Near(f[i], expect[i], 1e-5f));
        }
    }

    // Case 3: degenerate inputs. Position equals target, radius 0 (falls back to 1),
    // horizon 0 (since-swap feature 1.0), active tree 9 is outside K = 5 (all zeros).
    //   [0..2] (1,2,3) / 1 -> 1, 2, 3; [3..5] zeros; [6..8] zeros; [9] 0
    //   [10..15] at u = 0: 0, 1, 0, 1, 0, 1
    //   [16..20] zeros; [21] 1.0; [22] 0
    {
        SwapFeatureInput in;
        in.position = {1.0f, 2.0f, 3.0f};
        in.target = {1.0f, 2.0f, 3.0f};
        in.meshCenter = {0.0f, 0.0f, 0.0f};
        in.meshRadius = 0.0f;
        in.arc01 = 0.0f;
        in.activeTree = 9;
        in.k = 5;
        in.segmentsSinceSwap = 0;
        in.horizon = 0;

        const std::array<float, 23> expect = {1.0f, 2.0f, 3.0f, 0.0f, 0.0f, 0.0f, 0.0f,  0.0f, 0.0f,
                                              0.0f, 0.0f, 1.0f, 0.0f, 1.0f, 0.0f, 1.0f,  0.0f, 0.0f,
                                              0.0f, 0.0f, 0.0f, 1.0f, 0.0f};
        std::array<float, 23> f{};
        NOSP_EXPECT_NO_ALLOC({ EncodeSwapFeaturesV1(in, f); });
        for (std::size_t i = 0; i < expect.size(); ++i) {
            CHECK(Near(f[i], expect[i]));
        }
    }

    // Too-short span: nothing is written.
    {
        SwapFeatureInput in;
        in.position = {2.0f, 0.0f, 0.0f};
        in.target = {0.0f, 0.0f, 0.0f};
        in.k = 5;
        in.horizon = 8;
        std::array<float, 22> f{};
        f.fill(-7.0f);
        NOSP_EXPECT_NO_ALLOC({ EncodeSwapFeaturesV1(in, std::span<float>(f)); });
        bool untouched = true;
        for (float v : f) {
            untouched = untouched && SameFloat(v, -7.0f);
        }
        CHECK(untouched);
    }
}

// ---------------------------------------------------------------------------
// labels
// ---------------------------------------------------------------------------

void TestLabels() {
    std::uint8_t delta = 255, to = 255;

    // K = 2, H = 1: flat order is d-major, so index = d * K + to.
    // {5, 3, 1, 4}: unique minimum 1 at index 2 -> d = 1, k_to = 0.
    {
        const std::array<float, 4> regret = {5.0f, 3.0f, 1.0f, 4.0f};
        bool ok = false;
        NOSP_EXPECT_NO_ALLOC({ ok = LabelFromRegret(regret, 2, 1, delta, to); });
        CHECK(ok);
        CHECK(delta == 1 && to == 0);
    }

    // Tie between d = H ("no swap") and d = 0: {3, 1, 1, 4}, minimum 1 at index 1
    // (d = 0, k_to = 1) and index 2 (d = H = 1, k_to = 0). The no-swap block is
    // scanned first, so it wins -> (1, 0). (Before the audit fix this was (0, 1).)
    {
        delta = 255;
        to = 255;
        const std::array<float, 4> regret = {3.0f, 1.0f, 1.0f, 4.0f};
        CHECK(LabelFromRegret(regret, 2, 1, delta, to));
        CHECK(delta == 1 && to == 0);
    }

    // Same tie with the no-swap entry at a higher k_to: {1, 9, 1, 9}, index 0
    // (d = 0, k_to = 0) and index 2 (d = H, k_to = 0) -> d = H wins -> (1, 0).
    {
        delta = 255;
        to = 255;
        const std::array<float, 4> regret = {1.0f, 9.0f, 1.0f, 9.0f};
        CHECK(LabelFromRegret(regret, 2, 1, delta, to));
        CHECK(delta == 1 && to == 0);
    }

    // Ties across d < H: K = 2, H = 2, {5, 1, 1, 5, 9, 9}. The no-swap block (9, 9)
    // is scanned first but is not minimal; then d = 0 finds 1 at k_to = 1 and
    // d = 1 ties it later and loses -> (0, 1).
    {
        delta = 255;
        to = 255;
        const std::array<float, 6> regret = {5.0f, 1.0f, 1.0f, 5.0f, 9.0f, 9.0f};
        CHECK(LabelFromRegret(regret, 2, 2, delta, to));
        CHECK(delta == 0 && to == 1);
    }

    // Tie across d < H with the no-swap block holding a larger value: the no-swap
    // block is scanned first, the unique minimum sits at d = 1, k_to = 0 -> (1, 0).
    {
        delta = 255;
        to = 255;
        const std::array<float, 6> regret = {5.0f, 4.0f, 2.0f, 5.0f, 7.0f, 8.0f};
        CHECK(LabelFromRegret(regret, 2, 2, delta, to));
        CHECK(delta == 1 && to == 0);
    }

    // Ties within one d: K = 3, H = 0, {4, 1, 1} -> lower k_to wins -> (0, 1).
    {
        delta = 255;
        to = 255;
        const std::array<float, 3> regret = {4.0f, 1.0f, 1.0f};
        CHECK(LabelFromRegret(regret, 3, 0, delta, to));
        CHECK(delta == 0 && to == 1);
    }

    // Infinities are infeasible and skipped: {inf, 7, 7, inf}. The tie 7 = 7 is
    // between d = 0, k_to = 1 and d = H, k_to = 0; the no-swap block wins -> (1, 0).
    {
        delta = 255;
        to = 255;
        const std::array<float, 4> regret = {kInf, 7.0f, 7.0f, kInf};
        CHECK(LabelFromRegret(regret, 2, 1, delta, to));
        CHECK(delta == 1 && to == 0);
    }

    // Infinities only in the no-swap block: {1, 9, inf, inf} -> (0, 0).
    {
        delta = 255;
        to = 255;
        const std::array<float, 4> regret = {1.0f, 9.0f, kInf, kInf};
        CHECK(LabelFromRegret(regret, 2, 1, delta, to));
        CHECK(delta == 0 && to == 0);
    }

    // Every entry infinite -> false.
    {
        const std::array<float, 4> regret = {kInf, kInf, kInf, kInf};
        CHECK(!LabelFromRegret(regret, 2, 1, delta, to));
    }

    // Wrong size -> false (expects (H + 1) * K = 4 entries).
    {
        const std::array<float, 3> shortTable = {1.0f, 2.0f, 3.0f};
        const std::array<float, 5> longTable = {1.0f, 2.0f, 3.0f, 4.0f, 5.0f};
        CHECK(!LabelFromRegret(shortTable, 2, 1, delta, to));
        CHECK(!LabelFromRegret(longTable, 2, 1, delta, to));
    }
}

// ---------------------------------------------------------------------------
// round trip, corruption, refusal
// ---------------------------------------------------------------------------

constexpr std::uint32_t kK = 5;
constexpr std::uint32_t kN = 4;
constexpr std::uint32_t kH = 3;

/// Synthetic dataset: 3 runs with different regimes, +inf regret entries, and -0.0 features.
SwapDataset MakeDataset() {
    SwapDataset ds;
    ds.k = kK;
    ds.n = kN;
    ds.horizon = kH;
    ds.lambda = 0.125;
    ds.frameMs = 1000.0 / 60.0;
    ds.loadMs = {1.5, 2.25, 3.0, 4.125, 5.0};

    for (std::size_t i = 0; i < ds.prov.meshSha256.size(); ++i) {
        ds.prov.meshSha256[i] = static_cast<std::uint8_t>(i * 3u);
        ds.prov.poseSha256[i] = static_cast<std::uint8_t>(0xA0u + i);
        ds.prov.segmentationFp[i] = static_cast<std::uint8_t>(0x10u ^ i);
        ds.prov.rayFp[i] = static_cast<std::uint8_t>(0xFFu - i);
    }
    ds.prov.segments = kN;
    ds.prov.gridResolution = 16;
    ds.prov.alpha = 0.75f;
    ds.prov.kMin = 2;
    ds.prov.builderKind = 1;

    std::mt19937 rng(20260716u);
    std::uniform_real_distribution<float> unit(-1.0f, 1.0f);
    std::uniform_real_distribution<double> cost(0.0, 1000.0);

    const std::uint32_t fIn = SwapFeatureCount(kK);
    const std::uint32_t regretCells = (kH + 1u) * kK;

    const SwapRegime regimes[3] = {SwapRegime::R1NominalTrain, SwapRegime::R2Train, SwapRegime::R2Test};
    const std::uint32_t seeds[3] = {0u, 3u, 7u};
    const std::uint32_t frames[3] = {8u, 6u, 5u};
    const std::array<std::array<std::uint32_t, kN>, 3> perSegment = {{{2, 2, 2, 2}, {2, 2, 1, 1}, {1, 2, 1, 1}}};

    for (std::size_t r = 0; r < 3; ++r) {
        SwapRun run;
        run.regime = regimes[r];
        run.seed = seeds[r];
        run.frames = frames[r];
        run.oracleJ = cost(rng);
        run.bestSingleJ = cost(rng);
        run.wholePathJ = cost(rng);
        run.greedyJ = cost(rng);
        run.lookupJ = cost(rng);
        run.bestSingleTree = static_cast<std::uint32_t>(r);
        run.oracleStallFrames = 1u + static_cast<std::uint32_t>(r);
        run.greedyStallFrames = 2u;
        run.lookupStallFrames = 3u + static_cast<std::uint32_t>(r);
        run.framesPerSegment.assign(perSegment[r].begin(), perSegment[r].end());
        run.segmentCost.resize(static_cast<std::size_t>(kK + 1u) * kN);
        for (double& c : run.segmentCost) {
            c = cost(rng);
        }
        run.frameCost.resize(static_cast<std::size_t>(kK + 1u) * run.frames);
        for (double& c : run.frameCost) {
            c = cost(rng);
        }

        for (std::uint32_t row = 0; row < kN * kK; ++row) {
            SwapRow sr;
            sr.features.resize(fIn);
            for (float& v : sr.features) {
                v = unit(rng);
            }
            // -0.0 must survive the round trip bit for bit.
            sr.features[0] = -0.0f;
            sr.labelDelta = static_cast<std::uint8_t>(row % (kH + 1u));
            sr.labelTo = static_cast<std::uint8_t>(row % kK);
            sr.active = static_cast<std::uint8_t>((row / kN) % kK);
            sr.valid = static_cast<std::uint8_t>((row % 5u == 4u) ? 0u : 1u);
            sr.regret.resize(regretCells);
            for (std::uint32_t c = 0; c < regretCells; ++c) {
                sr.regret[c] = (c % 4u == 1u) ? kInf : unit(rng);
            }
            run.rows.push_back(std::move(sr));
        }
        ds.runs.push_back(std::move(run));
    }
    return ds;
}

void CompareDatasets(const SwapDataset& a, const SwapDataset& b) {
    CHECK(a.k == b.k);
    CHECK(a.n == b.n);
    CHECK(a.horizon == b.horizon);
    CHECK(SameDouble(a.lambda, b.lambda));
    CHECK(SameDouble(a.frameMs, b.frameMs));
    CHECK(a.loadMs.size() == b.loadMs.size());
    for (std::size_t i = 0; i < a.loadMs.size() && i < b.loadMs.size(); ++i) {
        CHECK(SameDouble(a.loadMs[i], b.loadMs[i]));
    }
    CHECK(a.prov == b.prov);
    CHECK(a.runs.size() == b.runs.size());
    if (a.runs.size() != b.runs.size()) {
        return;
    }
    for (std::size_t r = 0; r < a.runs.size(); ++r) {
        const SwapRun& x = a.runs[r];
        const SwapRun& y = b.runs[r];
        CHECK(x.regime == y.regime);
        CHECK(x.seed == y.seed);
        CHECK(x.frames == y.frames);
        CHECK(SameDouble(x.oracleJ, y.oracleJ));
        CHECK(SameDouble(x.bestSingleJ, y.bestSingleJ));
        CHECK(SameDouble(x.wholePathJ, y.wholePathJ));
        CHECK(SameDouble(x.greedyJ, y.greedyJ));
        CHECK(SameDouble(x.lookupJ, y.lookupJ));
        CHECK(x.bestSingleTree == y.bestSingleTree);
        CHECK(x.oracleStallFrames == y.oracleStallFrames);
        CHECK(x.greedyStallFrames == y.greedyStallFrames);
        CHECK(x.lookupStallFrames == y.lookupStallFrames);
        CHECK(x.framesPerSegment == y.framesPerSegment);
        CHECK(x.segmentCost.size() == y.segmentCost.size());
        for (std::size_t i = 0; i < x.segmentCost.size() && i < y.segmentCost.size(); ++i) {
            CHECK(SameDouble(x.segmentCost[i], y.segmentCost[i]));
        }
        CHECK(x.frameCost.size() == y.frameCost.size());
        for (std::size_t i = 0; i < x.frameCost.size() && i < y.frameCost.size(); ++i) {
            CHECK(SameDouble(x.frameCost[i], y.frameCost[i]));
        }
        CHECK(x.rows.size() == y.rows.size());
        for (std::size_t i = 0; i < x.rows.size() && i < y.rows.size(); ++i) {
            const SwapRow& p = x.rows[i];
            const SwapRow& q = y.rows[i];
            CHECK(p.features.size() == q.features.size());
            for (std::size_t j = 0; j < p.features.size() && j < q.features.size(); ++j) {
                CHECK(SameFloat(p.features[j], q.features[j]));
            }
            CHECK(p.labelDelta == q.labelDelta);
            CHECK(p.labelTo == q.labelTo);
            CHECK(p.active == q.active);
            CHECK(p.valid == q.valid);
            CHECK(p.regret.size() == q.regret.size());
            for (std::size_t j = 0; j < p.regret.size() && j < q.regret.size(); ++j) {
                CHECK(SameFloat(p.regret[j], q.regret[j]));
            }
        }
    }
}

std::vector<std::byte> ReadAll(const fs::path& p) {
    std::ifstream in(p, std::ios::binary);
    std::vector<char> raw((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    std::vector<std::byte> out(raw.size());
    for (std::size_t i = 0; i < raw.size(); ++i) {
        out[i] = static_cast<std::byte>(raw[i]);
    }
    return out;
}

bool WriteAll(const fs::path& p, const std::vector<std::byte>& bytes) {
    std::ofstream out(p, std::ios::binary | std::ios::trunc);
    if (!out) {
        return false;
    }
    out.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    return static_cast<bool>(out);
}

/// Recomputes the trailing CRC32 over everything before it (little-endian).
void FixCrc(std::vector<std::byte>& bytes) {
    const std::size_t body = bytes.size() - 4;
    const std::uint32_t crc = nosp::spatial::FlatBvhCrc32(std::span<const std::byte>(bytes.data(), body));
    std::memcpy(bytes.data() + body, &crc, sizeof(crc));
}

void TestRoundTrip(const fs::path& dir) {
    const SwapDataset ds = MakeDataset();
    const fs::path file = dir / "round_trip.nospsws";

    std::string err = "unset";
    CHECK(ds.Save(file, err));
    CHECK(err.empty());
    CHECK(fs::exists(file));

    SwapDataset loaded;
    err = "unset";
    CHECK(SwapDataset::Load(file, loaded, err));
    CHECK(err.empty());
    CompareDatasets(ds, loaded);

    // Load of a missing file fails cleanly.
    SwapDataset missing;
    CHECK(!SwapDataset::Load(dir / "does_not_exist.nospsws", missing, err));
}

void TestCorruption(const fs::path& dir) {
    const SwapDataset ds = MakeDataset();
    const fs::path good = dir / "good.nospsws";
    std::string err;
    CHECK(ds.Save(good, err));
    const std::vector<std::byte> original = ReadAll(good);
    CHECK(original.size() > 300);

    // Flipped byte in the middle of the body.
    {
        std::vector<std::byte> bytes = original;
        bytes[bytes.size() / 2] ^= std::byte{0x40};
        const fs::path p = dir / "flipped.nospsws";
        CHECK(WriteAll(p, bytes));
        SwapDataset out;
        CHECK(!SwapDataset::Load(p, out, err));
        CHECK(!err.empty());
    }

    // Flipped byte in the CRC trailer itself.
    {
        std::vector<std::byte> bytes = original;
        bytes.back() ^= std::byte{0x01};
        const fs::path p = dir / "flipped_crc.nospsws";
        CHECK(WriteAll(p, bytes));
        SwapDataset out;
        CHECK(!SwapDataset::Load(p, out, err));
    }

    // Truncated file (last 7 bytes removed).
    {
        std::vector<std::byte> bytes(original.begin(), original.end() - 7);
        const fs::path p = dir / "truncated.nospsws";
        CHECK(WriteAll(p, bytes));
        SwapDataset out;
        CHECK(!SwapDataset::Load(p, out, err));
    }

    // Truncated to the header only.
    {
        std::vector<std::byte> bytes(original.begin(), original.begin() + 40);
        const fs::path p = dir / "header_only.nospsws";
        CHECK(WriteAll(p, bytes));
        SwapDataset out;
        CHECK(!SwapDataset::Load(p, out, err));
    }

    // Wrong featureLayout (offset 12), CRC fixed up so only the layout check can fail.
    {
        std::vector<std::byte> bytes = original;
        const std::uint32_t two = 2;
        std::memcpy(bytes.data() + 12, &two, sizeof(two));
        FixCrc(bytes);
        const fs::path p = dir / "layout_v2.nospsws";
        CHECK(WriteAll(p, bytes));
        SwapDataset out;
        CHECK(!SwapDataset::Load(p, out, err));
    }

    // Wrong file version (offset 8), CRC fixed up.
    {
        std::vector<std::byte> bytes = original;
        const std::uint32_t two = 2;
        std::memcpy(bytes.data() + 8, &two, sizeof(two));
        FixCrc(bytes);
        const fs::path p = dir / "version_2.nospsws";
        CHECK(WriteAll(p, bytes));
        SwapDataset out;
        CHECK(!SwapDataset::Load(p, out, err));
    }

    // Bad magic, CRC fixed up.
    {
        std::vector<std::byte> bytes = original;
        bytes[0] = std::byte{'X'};
        FixCrc(bytes);
        const fs::path p = dir / "bad_magic.nospsws";
        CHECK(WriteAll(p, bytes));
        SwapDataset out;
        CHECK(!SwapDataset::Load(p, out, err));
    }

    // A run count that claims more runs than the bytes hold, CRC fixed up.
    {
        std::vector<std::byte> bytes = original;
        const std::uint32_t runs = 99;
        std::memcpy(bytes.data() + 32, &runs, sizeof(runs));
        FixCrc(bytes);
        const fs::path p = dir / "too_many_runs.nospsws";
        CHECK(WriteAll(p, bytes));
        SwapDataset out;
        CHECK(!SwapDataset::Load(p, out, err));
    }
}

void TestSaveRefusal(const fs::path& dir) {
    std::string err;

    // loadMs size differs from k.
    {
        SwapDataset ds = MakeDataset();
        ds.loadMs.pop_back();
        const fs::path p = dir / "refused_loadms.nospsws";
        CHECK(!ds.Save(p, err));
        CHECK(!err.empty());
        CHECK(!fs::exists(p));
    }

    // A run's framesPerSegment size differs from n.
    {
        SwapDataset ds = MakeDataset();
        ds.runs[1].framesPerSegment.push_back(1);
        const fs::path p = dir / "refused_frames.nospsws";
        CHECK(!ds.Save(p, err));
        CHECK(!fs::exists(p));
    }

    // A run's frameCost size differs from (K + 1) * F.
    {
        SwapDataset ds = MakeDataset();
        ds.runs[0].frameCost.pop_back();
        const fs::path p = dir / "refused_framecost.nospsws";
        CHECK(!ds.Save(p, err));
        CHECK(!fs::exists(p));
    }

    // Row count differs from n * k.
    {
        SwapDataset ds = MakeDataset();
        ds.runs[2].rows.pop_back();
        const fs::path p = dir / "refused_rows.nospsws";
        CHECK(!ds.Save(p, err));
        CHECK(!fs::exists(p));
    }

    // A row's regret table has the wrong size.
    {
        SwapDataset ds = MakeDataset();
        ds.runs[0].rows[3].regret.push_back(0.0f);
        const fs::path p = dir / "refused_regret.nospsws";
        CHECK(!ds.Save(p, err));
        CHECK(!fs::exists(p));
    }

    // A row's feature vector has the wrong size.
    {
        SwapDataset ds = MakeDataset();
        ds.runs[0].rows[0].features.pop_back();
        const fs::path p = dir / "refused_features.nospsws";
        CHECK(!ds.Save(p, err));
        CHECK(!fs::exists(p));
    }
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();

    const fs::path dir = fs::temp_directory_path() / "nosp_swap_dataset_test";
    std::error_code ec;
    fs::remove_all(dir, ec);
    fs::create_directories(dir, ec);

    TestFeatures();
    TestLabels();
    TestRoundTrip(dir);
    TestCorruption(dir);
    TestSaveRefusal(dir);

    fs::remove_all(dir, ec);

    const int allocFailures = nosp::test::GetFailureCount();
    std::printf("swap_dataset: %d checks, %d failures, %d allocation violations\n", g_checks, g_failures,
                allocFailures);
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
