// test_algo_depth_decoder.cpp -- Model 5 (algorithm + split depth) pair decoder.
// Hand tables: argmax decode, absent pair, pruned-out pair -> highest joint
// probability cached pair, uncached count, non-finite logits, bad construction,
// zero allocation in DecodeAll.

#include "nosp/neural/AlgoDepthDecoder.hpp"

#include "../NoAllocTestHarness.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <stdexcept>
#include <vector>

using namespace nosp::neural;

namespace {

int g_failures = 0, g_checks = 0;
#define CHECK(c) do { ++g_checks; if (!(c)) { ++g_failures; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

constexpr float kMask = -1.0e9f; // what the ONNX graph writes for a rung beyond a ladder

// E = 3 entrants, R = 3 rungs.  entrant 0: rungs 0..2 -> slots 0,1,2
//                               entrant 1: rungs 0..1 -> slots 3,4 (rung 2 has no slot)
//                               entrant 2: rung 0     -> slot 5
AlgoDepthLayout Layout(std::uint32_t cells) {
    AlgoDepthLayout l;
    l.cellCount = cells;
    l.entrantCount = 3;
    l.rungMax = 3;
    l.slotOf = { 0, 1, 2,
                 3, 4, -1,
                 5, -1, -1 };
    return l;
}

// One cell's heads. rung rows for entrants 1 and 2 carry the graph mask on absent rungs.
struct Heads {
    std::vector<float> algo;
    std::vector<float> rung;
};

Heads MakeHeads(std::vector<float> algo, std::vector<float> r0, std::vector<float> r1, std::vector<float> r2) {
    Heads h;
    h.algo = std::move(algo);
    for (const auto* r : { &r0, &r1, &r2 }) h.rung.insert(h.rung.end(), r->begin(), r->end());
    return h;
}

void TestArgmaxDecode() {
    const AlgoDepthDecoder dec(Layout(1));
    CHECK(dec.EntrantCount() == 3 && dec.RungMax() == 3 && dec.CellCount() == 1);
    // entrant 1 wins; its best rung is 1 -> slot 4
    Heads h = MakeHeads({ 0.f, 2.f, 1.f }, { 0.f, 0.f, 0.f }, { 0.5f, 3.f, kMask }, { 1.f, kMask, kMask });
    const AlgoDepthDecoded d = dec.DecodeCell(h.algo, h.rung);
    CHECK(d.valid && !d.uncached && d.entrant == 1 && d.rung == 1 && d.slot == 4);

    // ties go to the lowest entrant and rung
    Heads t = MakeHeads({ 1.f, 1.f, 1.f }, { 2.f, 2.f, 2.f }, { 0.f, 0.f, kMask }, { 0.f, kMask, kMask });
    const AlgoDepthDecoded dt = dec.DecodeCell(t.algo, t.rung);
    CHECK(dt.valid && dt.entrant == 0 && dt.rung == 0 && dt.slot == 0);
}

void TestMaskedRungNeverDecodedFallsBack() {
    // Argmax rung of entrant 1 is the slot-less rung 2 (mask violated): fallback, counted.
    const AlgoDepthDecoder dec(Layout(1));
    Heads h = MakeHeads({ 0.f, 5.f, 0.f }, { 0.f, 0.f, 0.f }, { 1.f, 0.f, 3.f }, { 0.f, 0.f, 0.f });
    const AlgoDepthDecoded d = dec.DecodeCell(h.algo, h.rung);
    CHECK(d.valid && d.uncached);
    // cached pairs ranked by p(v) p(r|v): entrant 1 dominates; rung 2 (no slot) is skipped; rung 0 beats rung 1
    CHECK(d.entrant == 1 && d.rung == 0 && d.slot == 3);
}

void TestPrunedFallbackExact() {
    const std::vector<std::uint16_t> cached = { 1, 3, 5 };
    const AlgoDepthDecoder dec(Layout(1), cached);
    Heads h = MakeHeads({ 1.f, 3.f, 2.f }, { 0.f, 1.f, 0.f }, { 0.f, 2.f, kMask }, { 0.f, kMask, kMask });
    const AlgoDepthDecoded d = dec.DecodeCell(h.algo, h.rung);
    // joint(0,1) = 1 - ln(2+e) - lseA ... ; joint(1,0) = 3 - ln(1+e^2) - lseA ; joint(2,0) = 2 - lseA.
    // 1 - ln(4.718) = -0.55 ; 3 - ln(8.389) = 0.87 ; 2 -> the maximum is (2,0), slot 5.
    CHECK(d.valid && d.uncached && d.entrant == 2 && d.rung == 0 && d.slot == 5);

    // Make entrant 1 dominant enough that (1,0) beats (2,0): algo gap 3 vs 0.
    Heads g = MakeHeads({ 0.f, 6.f, 0.f }, { 0.f, 1.f, 0.f }, { 0.f, 2.f, kMask }, { 0.f, kMask, kMask });
    const AlgoDepthDecoded dg = dec.DecodeCell(g.algo, g.rung);
    CHECK(dg.valid && dg.uncached && dg.entrant == 1 && dg.rung == 0 && dg.slot == 3);

    // A cached argmax pair is not an uncached decode.
    Heads ok = MakeHeads({ 0.f, 0.f, 9.f }, { 0.f, 0.f, 0.f }, { 0.f, 0.f, kMask }, { 4.f, kMask, kMask });
    const AlgoDepthDecoded dok = dec.DecodeCell(ok.algo, ok.rung);
    CHECK(dok.valid && !dok.uncached && dok.slot == 5);
}

void TestNonFiniteAndHold() {
    const float nan = std::numeric_limits<float>::quiet_NaN();
    const float inf = std::numeric_limits<float>::infinity();
    const AlgoDepthDecoder dec(Layout(1));
    // NaN algorithm logit never wins; +inf is treated as masked (-inf), not as a winner
    Heads h = MakeHeads({ nan, inf, 1.f }, { 0.f, 0.f, 0.f }, { 0.f, 0.f, kMask }, { 3.f, kMask, kMask });
    const AlgoDepthDecoded d = dec.DecodeCell(h.algo, h.rung);
    CHECK(d.valid && d.entrant == 2 && d.slot == 5);
    // nothing finite: hold
    Heads dead = MakeHeads({ nan, nan, nan }, { 0.f, 0.f, 0.f }, { 0.f, 0.f, 0.f }, { 0.f, 0.f, 0.f });
    const AlgoDepthDecoded dd = dec.DecodeCell(dead.algo, dead.rung);
    CHECK(!dd.valid && dd.uncached);
    // wrong span size: invalid, not a crash
    CHECK(!dec.DecodeCell(std::span<const float>(h.algo).first(2), h.rung).valid);
}

void TestDecodeAllAndNoAlloc() {
    const std::vector<std::uint16_t> cached = { 0, 3, 5 };
    const AlgoDepthDecoder dec(Layout(2), cached);
    Heads a = MakeHeads({ 5.f, 0.f, 0.f }, { 4.f, 0.f, 0.f }, { 0.f, 0.f, kMask }, { 0.f, kMask, kMask }); // (0,0) cached
    Heads b = MakeHeads({ 0.f, 5.f, 0.f }, { 0.f, 0.f, 0.f }, { 0.f, 4.f, kMask }, { 0.f, kMask, kMask }); // (1,1) uncached
    std::vector<float> algo = a.algo, rung = a.rung;
    algo.insert(algo.end(), b.algo.begin(), b.algo.end());
    rung.insert(rung.end(), b.rung.begin(), b.rung.end());
    std::vector<std::uint16_t> out = { 9, 9 };
    CHECK(dec.DecodeAll(algo, rung, out) == 1);
    CHECK(out[0] == 0 && out[1] == 3); // cell 1 falls back to cached (1,0)

    // wrong output size decodes nothing
    std::vector<std::uint16_t> wrong(3, 7);
    CHECK(dec.DecodeAll(algo, rung, wrong) == 0 && wrong[0] == 7);

    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();
    std::uint32_t total = 0;
    NOSP_EXPECT_NO_ALLOC({
        for (int i = 0; i < 10000; ++i) total += dec.DecodeAll(algo, rung, out);
    });
    CHECK(total == 10000);
}

void TestBadConstruction() {
    bool threw = false;
    try { AlgoDepthLayout l = Layout(1); l.slotOf.pop_back(); const AlgoDepthDecoder d(l); } catch (const std::invalid_argument&) { threw = true; }
    CHECK(threw);
    threw = false;
    try { AlgoDepthLayout l = Layout(1); l.slotOf[1] = 0; const AlgoDepthDecoder d(l); } catch (const std::invalid_argument&) { threw = true; }
    CHECK(threw); // slot 0 used twice
    threw = false;
    try { const std::vector<std::uint16_t> c = { 17 }; const AlgoDepthDecoder d(Layout(1), c); } catch (const std::invalid_argument&) { threw = true; }
    CHECK(threw); // cached slot not in table
    threw = false;
    try { AlgoDepthLayout l = Layout(0); const AlgoDepthDecoder d(l); } catch (const std::invalid_argument&) { threw = true; }
    CHECK(threw);
}

} // namespace

int main() {
    TestArgmaxDecode();
    TestMaskedRungNeverDecodedFallsBack();
    TestPrunedFallbackExact();
    TestNonFiniteAndHold();
    TestDecodeAllAndNoAlloc();
    TestBadConstruction();
    g_failures += static_cast<int>(nosp::test::GetFailureCount());
    std::printf("%d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
