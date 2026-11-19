// Tests for nosp::neural::KnnPrototypeSolver (onion-knn-prototype-solver, plan
// plan_onion_knn_prototype_solver section 4.4; playground idea 32). Self-contained harness.

#include "nosp/neural/KnnPrototypeSolver.hpp"

#include "nosp/spatial/DatasetSchema.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
#include <optional>
#include <random>
#include <span>
#include <stdexcept>
#include <string>
#include <system_error>
#include <utility>
#include <vector>

using namespace nosp;
using namespace nosp::neural;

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

constexpr float kInf = std::numeric_limits<float>::infinity();
constexpr std::size_t kN = 300;           // prototypes
constexpr std::size_t kQueries = 2000;    // random queries per parity check
constexpr std::size_t kHeaderBytes = 56;  // .nospknn v1 header, count included
constexpr std::size_t kRecordBytes = 16 + 2 + 4 + 612 + 4;
constexpr std::size_t kTrailerBytes = 4;

/// Hit rule: agreeMin 0.95 accepts a query only when every one of its k neighbours
/// shares the voted plane as its winner (see MakePrototypes: a neighbour from the other
/// region has rho 0.85..0.895 on the voted plane, below 0.95). marginMin is harmless
/// here (unanimous margin = 1); distMax is open so only agreement decides.
KnnGateThresholds SolverThresholds() {
    KnnGateThresholds t;
    t.agreeMin = 0.95f;
    t.marginMin = 0.2f;
    t.distMax = kInf;
    t.k = 5;
    return t;
}

/// Two spatially coherent regions split by the half-space x0 < 0 (winner bin 3) and
/// x0 >= 0 (winner bin 90). Each prototype is non-flat (sah 20, optimum ~10, headroom
/// ~100 %). Its winner cost is the unique minimum; the other region's bin costs 11.5,
/// so that bin keeps rho = (20 - 11.5) / (20 - opt) in [0.85, 0.895]. Queries whose
/// 5 nearest neighbours lie all on one side accept (about half of the uniform queries
/// in [-1, 1]^4 lie farther than the 5-NN radius from x0 = 0); the rest reject.
std::vector<KnnPrototype> MakePrototypes(std::uint32_t seed, std::size_t n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> pos(-1.0f, 1.0f);
    std::uniform_real_distribution<float> jitter(0.0f, 0.5f);

    std::vector<KnnPrototype> out;
    out.reserve(n);
    for (std::size_t i = 0; i < n; ++i) {
        KnnPrototype p;
        for (float& x : p.key.x) {
            x = pos(rng);
        }
        const bool negative = p.key.x[0] < 0.0f;
        const auto winner = static_cast<std::uint16_t>(negative ? 3u : 90u);
        const auto other = static_cast<std::uint16_t>(negative ? 90u : 3u);
        p.planeBin = winner;
        p.costs.fill(kInf);
        p.costs[winner] = 10.0f + jitter(rng);  // [10.0, 10.5): unique minimum
        p.costs[other] = 11.5f;
        p.sah = 20.0f;
        p.sourceRecordId = static_cast<std::uint32_t>(i);
        out.push_back(p);
    }
    return out;
}

std::vector<PoseKey> KeysOf(const std::vector<KnnPrototype>& protos) {
    std::vector<PoseKey> keys;
    keys.reserve(protos.size());
    for (const KnnPrototype& p : protos) {
        keys.push_back(p.key);
    }
    return keys;
}

std::vector<PoseKey> MakeQueries(std::uint32_t seed, std::size_t n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> pos(-1.0f, 1.0f);
    std::vector<PoseKey> out;
    out.reserve(n);
    for (std::size_t i = 0; i < n; ++i) {
        PoseKey key;
        for (float& x : key.x) {
            x = pos(rng);
        }
        out.push_back(key);
    }
    return out;
}

/// Brute-force Voronoi owner: minimum dist2, ties to the lowest id.
std::uint32_t BruteNearest(const std::vector<PoseKey>& keys, const PoseKey& q) {
    std::uint32_t best = 0;
    float bestD2 = kInf;
    for (std::uint32_t i = 0; i < keys.size(); ++i) {
        float d2 = 0.0f;
        for (std::size_t j = 0; j < 4; ++j) {
            const float diff = q.x[j] - keys[i].x[j];
            d2 += diff * diff;
        }
        if (d2 < bestD2) {
            bestD2 = d2;
            best = i;
        }
    }
    return best;
}

bool SameLookup(const KnnLookup& a, const KnnLookup& b) {
    return a.hit == b.hit && a.planeBin == b.planeBin && a.prototype == b.prototype;
}

std::vector<KnnLookup> LookupAll(const KnnPrototypeSolver& solver, const std::vector<PoseKey>& queries) {
    std::vector<KnnLookup> out;
    out.reserve(queries.size());
    std::array<KnnHit, kKnnGateMaxK> scratch{};
    for (const PoseKey& q : queries) {
        out.push_back(solver.Lookup(q, scratch));
    }
    return out;
}

std::size_t CountMismatches(const std::vector<KnnLookup>& a, const std::vector<KnnLookup>& b) {
    std::size_t mismatches = 0;
    for (std::size_t i = 0; i < a.size() && i < b.size(); ++i) {
        if (!SameLookup(a[i], b[i])) {
            ++mismatches;
        }
    }
    return mismatches + (a.size() != b.size() ? 1 : 0);
}

std::size_t CountHits(const std::vector<KnnLookup>& ls) {
    std::size_t n = 0;
    for (const KnnLookup& l : ls) {
        if (l.hit) {
            ++n;
        }
    }
    return n;
}

std::filesystem::path TempPath(const char* tag) {
    const auto stamp = std::chrono::steady_clock::now().time_since_epoch().count();
    return std::filesystem::temp_directory_path() /
           ("nosp_knn_proto_" + std::string(tag) + "_" + std::to_string(stamp) + ".nospknn");
}

void RemoveQuiet(const std::filesystem::path& p) {
    std::error_code ec;
    std::filesystem::remove(p, ec);
}

std::vector<std::uint8_t> ReadBytes(const std::filesystem::path& p) {
    std::ifstream in(p, std::ios::binary);
    return std::vector<std::uint8_t>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

void WriteBytes(const std::filesystem::path& p, const std::vector<std::uint8_t>& bytes) {
    std::ofstream out(p, std::ios::binary | std::ios::trunc);
    out.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
}

/// Recomputes the trailing CRC so that a deliberate edit reaches the semantic checks.
void RewriteCrc(std::vector<std::uint8_t>& bytes) {
    const std::uint32_t crc = spatial::ComputeCRC32(bytes.data(), bytes.size() - kTrailerBytes);
    std::memcpy(bytes.data() + bytes.size() - kTrailerBytes, &crc, 4);
}

/// True when fn throws anything.
template <typename Fn>
bool Threw(Fn&& fn) {
    try {
        fn();
    } catch (...) {
        return true;
    }
    return false;
}

// -----------------------------------------------------------------------------
// (1) Voronoi parity: Lookup.prototype is the brute-force nearest prototype.
// -----------------------------------------------------------------------------
void TestVoronoiParity() {
    const std::vector<KnnPrototype> protos = MakePrototypes(4242u, kN);
    const std::vector<PoseKey> keys = KeysOf(protos);
    const KnnPrototypeSolver solver(protos, SolverThresholds(), 0xABCDu, 0x1234u);
    CHECK(solver.Size() == kN);

    const std::vector<PoseKey> queries = MakeQueries(5u, kQueries);
    std::array<KnnHit, kKnnGateMaxK> scratch{};
    std::size_t mismatches = 0;
    for (const PoseKey& q : queries) {
        const KnnLookup l = solver.Lookup(q, scratch);
        if (l.prototype != BruteNearest(keys, q)) {
            ++mismatches;
        }
    }
    CHECK(mismatches == 0);
}

// -----------------------------------------------------------------------------
// (2) Parity with a standalone KnnConfidenceGate over the same data: planeBin is the
// gate's vote, and hit is Accepts(Decide, solver thresholds).
// -----------------------------------------------------------------------------
void TestGateParity() {
    const std::vector<KnnPrototype> protos = MakePrototypes(4242u, kN);
    const std::vector<PoseKey> keys = KeysOf(protos);
    std::vector<std::array<float, kKnnGateCandidates>> costs;
    std::vector<float> sah;
    for (const KnnPrototype& p : protos) {
        costs.push_back(p.costs);
        sah.push_back(p.sah);
    }
    const KnnPrototypeSolver solver(protos, SolverThresholds(), 1u, 2u);
    const KnnGateThresholds th = solver.Thresholds();

    const PoseKnnIndex index(keys);
    KnnGateThresholds openT = th;
    openT.agreeMin = -kInf;
    openT.marginMin = -kInf;
    openT.distMax = kInf;
    const KnnConfidenceGate gate(index, costs, sah, openT);

    const std::vector<PoseKey> queries = MakeQueries(6u, kQueries);
    std::array<KnnHit, kKnnGateMaxK> refScratch{};
    std::array<KnnHit, kKnnGateMaxK> solverScratch{};
    std::size_t planeMismatches = 0;
    std::size_t hitMismatches = 0;
    std::size_t signalMismatches = 0;
    std::size_t protoMismatches = 0;
    std::size_t refHits = 0;
    for (const PoseKey& q : queries) {
        const KnnGateDecision d = gate.Decide(q, std::nullopt, refScratch);
        const bool refHit = KnnConfidenceGate::Accepts(d, th);
        refHits += refHit ? 1 : 0;

        KnnGateDecision sd{};
        const KnnLookup l = solver.LookupWithSignals(q, solverScratch, sd);
        if (l.planeBin != d.plane) {
            ++planeMismatches;
        }
        if (l.hit != refHit) {
            ++hitMismatches;
        }
        if (sd.plane != d.plane || sd.sAgree != d.sAgree || sd.sMargin != d.sMargin || sd.sDist != d.sDist) {
            ++signalMismatches;
        }
        if (l.prototype != refScratch[0].id) {
            ++protoMismatches;
        }
    }
    CHECK(planeMismatches == 0);
    CHECK(hitMismatches == 0);
    CHECK(signalMismatches == 0);
    CHECK(protoMismatches == 0);
    // Both outcomes must occur, so the parity above compares hits and misses alike.
    CHECK(refHits > kQueries / 10 && refHits < 9 * kQueries / 10);
    std::printf("gate parity: %zu/%zu queries hit under the solver thresholds\n", refHits, queries.size());
}

// -----------------------------------------------------------------------------
// (3) Out-of-band and in-band queries under a tight distance threshold.
// -----------------------------------------------------------------------------
void TestOutOfBand() {
    const std::vector<KnnPrototype> protos = MakePrototypes(4242u, kN);
    KnnPrototypeSolver solver(protos, SolverThresholds(), 1u, 2u);
    solver.SetHitThresholds(-kInf, -kInf, 2.0f);
    std::array<KnnHit, kKnnGateMaxK> scratch{};

    PoseKey farKey;
    for (float& x : farKey.x) {
        x = 100.0f;
    }
    const KnnLookup lf = solver.Lookup(farKey, scratch);
    CHECK(!lf.hit);
    CHECK(lf.planeBin != kNoPlane);  // a plane is still voted; only the hit is rejected
    CHECK(lf.prototype < kN);

    // A prototype's own key is at distance zero from itself: it hits and owns its cell.
    const KnnLookup self = solver.Lookup(protos[17].key, scratch);
    CHECK(self.hit);
    CHECK(self.prototype == 17u);
}

// -----------------------------------------------------------------------------
// (4) Lookup performs no heap allocation.
// -----------------------------------------------------------------------------
void TestLookupNoAlloc() {
    const std::vector<KnnPrototype> protos = MakePrototypes(4242u, kN);
    const KnnPrototypeSolver solver(protos, SolverThresholds(), 1u, 2u);
    const std::vector<PoseKey> queries = MakeQueries(7u, kQueries);
    std::array<KnnHit, kKnnGateMaxK> scratch{};
    std::vector<KnnLookup> out(queries.size());

    NOSP_EXPECT_NO_ALLOC({
        for (std::size_t i = 0; i < queries.size(); ++i) {
            out[i] = solver.Lookup(queries[i], scratch);
        }
    });
    CHECK(out.size() == queries.size());
}

// -----------------------------------------------------------------------------
// (5) Save / Load round trip: bit-identical re-save, identical lookups, exact layout size.
// -----------------------------------------------------------------------------
void TestSaveLoadRoundTrip() {
    const std::vector<KnnPrototype> protos = MakePrototypes(4242u, kN);
    const KnnPrototypeSolver solver(protos, SolverThresholds(), 0x1111u, 0x2222u);
    const std::filesystem::path p1 = TempPath("rt1");
    const std::filesystem::path p2 = TempPath("rt2");

    solver.Save(p1);
    const std::vector<std::uint8_t> bytes1 = ReadBytes(p1);
    CHECK(bytes1.size() == kHeaderBytes + kN * kRecordBytes + kTrailerBytes);

    const KnnPrototypeSolver loaded = KnnPrototypeSolver::Load(p1, 0x1111u);
    CHECK(loaded.Size() == kN);
    CHECK(loaded.MeshHash() == 0x1111u);
    CHECK(loaded.ProvenanceHash() == 0x2222u);
    CHECK(loaded.Thresholds().k == solver.Thresholds().k);
    CHECK(loaded.Thresholds().agreeMin == solver.Thresholds().agreeMin);
    CHECK(loaded.Thresholds().marginMin == solver.Thresholds().marginMin);
    CHECK(loaded.Thresholds().distMax == solver.Thresholds().distMax);

    loaded.Save(p2);
    CHECK(ReadBytes(p2) == bytes1);

    const std::vector<PoseKey> queries = MakeQueries(77u, 500);
    CHECK(CountMismatches(LookupAll(solver, queries), LookupAll(loaded, queries)) == 0);

    RemoveQuiet(p1);
    RemoveQuiet(p2);
}

// -----------------------------------------------------------------------------
// (6) Corrupt or foreign files are refused with std::runtime_error.
// -----------------------------------------------------------------------------
void TestCorruptFiles() {
    const std::vector<KnnPrototype> protos = MakePrototypes(4242u, kN);
    const KnnPrototypeSolver solver(protos, SolverThresholds(), 0x1111u, 0x2222u);
    const std::filesystem::path good = TempPath("good");
    const std::filesystem::path bad = TempPath("bad");
    solver.Save(good);
    const std::vector<std::uint8_t> bytes = ReadBytes(good);

    // Flipped byte in the body: CRC mismatch.
    std::vector<std::uint8_t> flipped = bytes;
    flipped[bytes.size() / 2] = static_cast<std::uint8_t>(flipped[bytes.size() / 2] ^ 0x5Au);
    WriteBytes(bad, flipped);
    CHECK(Threw([&] { static_cast<void>(KnnPrototypeSolver::Load(bad, 0)); }));

    // Wrong expected mesh hash: refused, and the message carries both hashes in hex.
    std::string msg;
    try {
        static_cast<void>(KnnPrototypeSolver::Load(good, 0x9999u));
    } catch (const std::runtime_error& e) {
        msg = e.what();
    }
    CHECK(msg.find("0x0000000000001111") != std::string::npos);
    CHECK(msg.find("0x0000000000009999") != std::string::npos);

    // Expected mesh hash 0 disables the check.
    CHECK(!Threw([&] { static_cast<void>(KnnPrototypeSolver::Load(good, 0)); }));

    // Truncated file: size no longer matches the count.
    std::vector<std::uint8_t> truncated = bytes;
    truncated.resize(bytes.size() - 10);
    WriteBytes(bad, truncated);
    CHECK(Threw([&] { static_cast<void>(KnnPrototypeSolver::Load(bad, 0)); }));

    // Shorter than the header: too small.
    truncated.resize(20);
    WriteBytes(bad, truncated);
    CHECK(Threw([&] { static_cast<void>(KnnPrototypeSolver::Load(bad, 0)); }));

    // Bad magic with a valid CRC: the magic check itself refuses it.
    std::vector<std::uint8_t> badMagic = bytes;
    badMagic[0] = 'X';
    RewriteCrc(badMagic);
    WriteBytes(bad, badMagic);
    CHECK(Threw([&] { static_cast<void>(KnnPrototypeSolver::Load(bad, 0)); }));

    // Unsupported version with a valid CRC.
    std::vector<std::uint8_t> badVersion = bytes;
    badVersion[8] = 2;
    RewriteCrc(badVersion);
    WriteBytes(bad, badVersion);
    CHECK(Threw([&] { static_cast<void>(KnnPrototypeSolver::Load(bad, 0)); }));

    // A planeBin that is not its cost-vector winner, with a valid CRC.
    std::vector<std::uint8_t> badLabel = bytes;
    const std::size_t planeBinOffset = kHeaderBytes + kN * 16;
    std::uint16_t bin = 0;
    std::memcpy(&bin, badLabel.data() + planeBinOffset, 2);
    bin = static_cast<std::uint16_t>((bin + 1u) % kKnnGateCandidates);
    std::memcpy(badLabel.data() + planeBinOffset, &bin, 2);
    RewriteCrc(badLabel);
    WriteBytes(bad, badLabel);
    CHECK(Threw([&] { static_cast<void>(KnnPrototypeSolver::Load(bad, 0)); }));

    RemoveQuiet(good);
    RemoveQuiet(bad);
}

// -----------------------------------------------------------------------------
// (7) Construction: wrong planeBin label is invalid_argument; k clamps; empty and short
// scratch return the miss result.
// -----------------------------------------------------------------------------
void TestConstructionAndEdges() {
    const std::vector<KnnPrototype> protos = MakePrototypes(4242u, 40);

    std::vector<KnnPrototype> wrongLabel = protos;
    wrongLabel[5].planeBin = static_cast<std::uint16_t>((wrongLabel[5].planeBin + 1u) % kKnnGateCandidates);
    bool invalid = false;
    try {
        const KnnPrototypeSolver rejected(wrongLabel, SolverThresholds(), 0u, 0u);
    } catch (const std::invalid_argument&) {
        invalid = true;
    }
    CHECK(invalid);

    std::vector<KnnPrototype> noPlaneLabel = protos;
    noPlaneLabel[0].planeBin = kNoPlane;
    invalid = false;
    try {
        const KnnPrototypeSolver rejected(noPlaneLabel, SolverThresholds(), 0u, 0u);
    } catch (const std::invalid_argument&) {
        invalid = true;
    }
    CHECK(invalid);

    KnnGateThresholds lo = SolverThresholds();
    lo.k = 0;
    const KnnPrototypeSolver clampedLo(protos, lo, 0u, 0u);
    CHECK(clampedLo.Thresholds().k == 1u);
    KnnGateThresholds hi = SolverThresholds();
    hi.k = 50;
    const KnnPrototypeSolver clampedHi(protos, hi, 0u, 0u);
    CHECK(clampedHi.Thresholds().k == kKnnGateMaxK);

    const KnnPrototypeSolver empty;
    std::array<KnnHit, kKnnGateMaxK> scratch{};
    const KnnLookup le = empty.Lookup(PoseKey{}, scratch);
    CHECK(!le.hit);
    CHECK(le.planeBin == kNoPlane);
    CHECK(le.prototype == kNoHit);
    CHECK(empty.Size() == 0);

    // Scratch smaller than k (k = 5): miss result, no lookup performed.
    const KnnPrototypeSolver solver(protos, SolverThresholds(), 0u, 0u);
    std::array<KnnHit, 2> small{};
    const KnnLookup ls = solver.Lookup(PoseKey{}, small);
    CHECK(!ls.hit);
    CHECK(ls.planeBin == kNoPlane);
    CHECK(ls.prototype == kNoHit);
}

// -----------------------------------------------------------------------------
// (8) Move construction and move assignment keep the gate valid.
// -----------------------------------------------------------------------------
void TestMoveSemantics() {
    const std::vector<KnnPrototype> protos = MakePrototypes(4242u, kN);
    KnnPrototypeSolver solver(protos, SolverThresholds(), 3u, 4u);
    const std::vector<PoseKey> queries = MakeQueries(31u, 300);
    const std::vector<KnnLookup> before = LookupAll(solver, queries);

    KnnPrototypeSolver moved(std::move(solver));
    CHECK(CountMismatches(before, LookupAll(moved, queries)) == 0);

    KnnPrototypeSolver assigned;
    assigned = std::move(moved);
    CHECK(CountMismatches(before, LookupAll(assigned, queries)) == 0);
}

// -----------------------------------------------------------------------------
// (9) SetHitThresholds changes the hits only: open accepts every query (every prototype
// has a winner, so a plane always exists), distMax = 0 rejects every query (the
// k-th distance of a random query is positive). planeBin and prototype never change.
// -----------------------------------------------------------------------------
void TestSetHitThresholds() {
    const std::vector<KnnPrototype> protos = MakePrototypes(4242u, kN);
    KnnPrototypeSolver solver(protos, SolverThresholds(), 0u, 0u);
    const std::vector<PoseKey> queries = MakeQueries(55u, 500);
    const std::vector<KnnLookup> baseline = LookupAll(solver, queries);

    solver.SetHitThresholds(-kInf, -kInf, kInf);
    const std::vector<KnnLookup> openHits = LookupAll(solver, queries);
    CHECK(CountHits(openHits) == queries.size());

    solver.SetHitThresholds(-kInf, -kInf, 0.0f);
    const std::vector<KnnLookup> tight = LookupAll(solver, queries);
    CHECK(CountHits(tight) == 0);
    CHECK(solver.Thresholds().distMax == 0.0f);
    CHECK(solver.Thresholds().k == 5u);

    std::size_t labelMismatches = 0;
    for (std::size_t i = 0; i < queries.size(); ++i) {
        if (openHits[i].planeBin != baseline[i].planeBin || openHits[i].prototype != baseline[i].prototype ||
            tight[i].planeBin != baseline[i].planeBin || tight[i].prototype != baseline[i].prototype) {
            ++labelMismatches;
        }
    }
    CHECK(labelMismatches == 0);
}

// -----------------------------------------------------------------------------
// (10) Lookup latency sanity print. Never fails on timing (Debug builds are slow).
// -----------------------------------------------------------------------------
void TestTimingPrint() {
    const std::vector<KnnPrototype> protos = MakePrototypes(4242u, kN);
    const KnnPrototypeSolver solver(protos, SolverThresholds(), 1u, 2u);
    const std::vector<PoseKey> queries = MakeQueries(99u, kQueries);
    std::array<KnnHit, kKnnGateMaxK> scratch{};

    std::vector<double> micros;
    micros.reserve(queries.size());
    KnnLookup sink{};
    for (const PoseKey& q : queries) {
        const auto t0 = std::chrono::steady_clock::now();
        sink = solver.Lookup(q, scratch);
        const auto t1 = std::chrono::steady_clock::now();
        micros.push_back(std::chrono::duration<double, std::micro>(t1 - t0).count());
    }
    CHECK(sink.prototype < kN);

    std::sort(micros.begin(), micros.end());
    const std::size_t p99Index = std::min(micros.size() - 1, static_cast<std::size_t>(std::ceil(0.99 * micros.size())) - 1);
    std::printf("knn prototype Lookup timing (n=%zu, %zu queries): p50=%.3f us p99=%.3f us (not a gate)\n",
                kN, micros.size(), micros[micros.size() / 2], micros[p99Index]);
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    TestConstructionAndEdges();
    TestVoronoiParity();
    TestGateParity();
    TestOutOfBand();
    TestLookupNoAlloc();
    TestSaveLoadRoundTrip();
    TestCorruptFiles();
    TestMoveSemantics();
    TestSetHitThresholds();
    TestTimingPrint();

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    const int allocFailures = nosp::test::GetFailureCount();
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
