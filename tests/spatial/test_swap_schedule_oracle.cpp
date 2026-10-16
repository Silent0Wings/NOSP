// test_swap_schedule_oracle — exact swap-schedule DP, realized cost, objective and
// regret table (plan_path_segment_swap_scheduler.md Stage 2 Item 4, Stage 3, R6).
//
//   1  dp_equals_bruteforce: 200 seeded random cases; DP J equals an exhaustive
//      enumeration of the header's decision rules; ScheduleObjective agrees.
//   2  lambda_zero_free_swap: lambda = 0 and no load time -> sum of per-segment minima.
//   3  huge_lambda_no_swap: lambda = 1e12 -> no event, J = initial tree's row sum.
//   4  late_load_charged: activation before ready -> +inf objective; a late load is
//      realized at the first ready boundary (stall = frames to it), exact cost identity
//      against the on-time load, and realized >= oracle J.
//   5  one_load_in_flight: an issue before the previous activation is infeasible.
//   6  dp_matches_realized (R6): replayed DP events reproduce dp.objective, zero stall.
//   7  regret_table: row minima >= 0, zero at the oracle's first action, +inf rules,
//      wrong-size output untouched.
//   8  no_alloc: RealizedCost and ScheduleObjective allocate nothing.
//   9  bad_input: K = 0, K = 6, wrong size, initialTree >= K -> empty / +inf.
//  10  realized_never_below_oracle: 300 random instances; DP, greedy, random plan-feasible
//      and foreign-DP event lists all realize to >= the oracle J.
//  11  drop_rule: a stale from is dropped (nothing charged); one event per boundary,
//      so an event left over at the end is dropped too.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/PathSegmentation.hpp"
#include "nosp/spatial/SwapScheduleOracle.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <random>
#include <string>
#include <vector>

using nosp::spatial::OracleSchedule;
using nosp::spatial::PathSegmentation;
using nosp::spatial::SwapCostModel;
using nosp::spatial::SwapEvent;

namespace {

int g_checks = 0;
int g_failures = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

constexpr double kInf = std::numeric_limits<double>::infinity();

/// Relative comparison (absolute below magnitude 1); equal infinities compare equal.
bool Close(double a, double b, double tol) {
    if (std::isinf(a) || std::isinf(b)) return a == b;
    return std::fabs(a - b) <= tol * std::max(1.0, std::max(std::fabs(a), std::fabs(b)));
}

std::uint32_t UInt(std::mt19937& rng, std::uint32_t lo, std::uint32_t hi) {
    return std::uniform_int_distribution<std::uint32_t>(lo, hi)(rng);
}

double Real(std::mt19937& rng, double lo, double hi) {
    return std::uniform_real_distribution<double>(lo, hi)(rng);
}

/// Straight-line path along +X with random (non-uniform) frame steps, cut into
/// `segments` equal-arc segments. Segments end up with different frame counts.
PathSegmentation BuildPath(std::mt19937& rng, std::uint32_t segments, std::uint32_t frames) {
    std::uniform_real_distribution<float> step(0.2f, 3.0f);
    std::vector<nosp::camera::OrbitPose> poses(frames);
    float x = 0.0f;
    for (std::uint32_t f = 0; f < frames; ++f) {
        if (f > 0) x += step(rng);
        nosp::camera::OrbitPose& p = poses[f];
        p.index = static_cast<int>(f);
        p.position = Vector3{x, 0.0f, 0.0f};
        p.target = Vector3{x, 0.0f, -10.0f};
        p.up = Vector3{0.0f, 1.0f, 0.0f};
        p.camera.position = p.position;
        p.camera.target = p.target;
        p.camera.up = p.up;
        p.camera.fovy = 45.0f;
        p.camera.projection = CAMERA_PERSPECTIVE;
    }
    PathSegmentation seg;
    std::string err;
    nosp::spatial::SegmentationConfig cfg;
    cfg.segments = segments;
    if (!PathSegmentation::Build(poses, 1.0f, cfg, seg, err)) {
        std::fprintf(stderr, "PathSegmentation::Build failed: %s\n", err.c_str());
        ++g_failures;
    }
    return seg;
}

/// One random problem: path, cost matrix K x N, cost model and initial tree.
/// Load times are chosen so that L(k) = 0 .. about three segments of frames.
struct Instance {
    PathSegmentation seg;
    std::vector<double> cost; ///< K x N row-major
    SwapCostModel model;
    std::uint8_t init = 0;
    std::uint32_t N = 0;
    std::uint32_t K = 0;
};

Instance MakeInstance(std::mt19937& rng, std::uint32_t N, std::uint32_t K) {
    Instance in;
    in.N = N;
    in.K = K;
    const std::uint32_t F = UInt(rng, 2 * N, 5 * N);
    in.seg = BuildPath(rng, N, F);
    in.cost.resize(static_cast<std::size_t>(N) * K);
    for (double& c : in.cost) c = Real(rng, 1.0, 10.0);
    constexpr std::array<double, 3> kLambdas{0.0, 0.5, 2.0};
    in.model.frameMs = 1.0;
    in.model.lambda = kLambdas[UInt(rng, 0, 2)];
    for (std::uint32_t k = 0; k < K; ++k) {
        // loadMs = L - 0.5 frames gives ceil(loadMs / frameMs) == L exactly.
        const std::uint32_t L = UInt(rng, 0, 3 * F / N + 1);
        in.model.loadMs[k] = L >= 1 ? static_cast<double>(L) - 0.5 : 0.0;
    }
    in.init = static_cast<std::uint8_t>(UInt(rng, 0, K - 1));
    return in;
}

/// Exhaustive enumeration of the decision rules of SwapScheduleOracle.hpp, with
/// no memoisation and no shared code with the DP. Returns the minimum J.
class Brute {
public:
    explicit Brute(const Instance& in) : in_(in) {
        for (const auto& s : in.seg.Segments()) start_.push_back(s.firstFrame);
        for (std::uint32_t k = 0; k < in.K; ++k) {
            L_[k] = static_cast<std::uint32_t>(std::ceil(in.model.loadMs[k] / in.model.frameMs));
        }
    }

    double Solve() {
        Go(0, in_.init, false, 0, 0, 0.0);
        return best_;
    }

private:
    double C(std::uint32_t k, std::uint32_t s) const {
        return in_.cost[static_cast<std::size_t>(k) * in_.N + s];
    }

    /// Smallest y >= x with start(y) - start(x) >= L(b), or N if none.
    std::uint32_t ReadyOf(std::uint32_t x, std::uint32_t b) const {
        for (std::uint32_t y = x; y < in_.N; ++y) {
            if (start_[y] - start_[x] >= L_[b]) return y;
        }
        return in_.N;
    }

    /// Slot free at the start of segment s with active tree a1 (after step 1).
    void Free(std::uint32_t s, std::uint32_t a1, double acc) {
        Go(s + 1, a1, false, 0, 0, acc + C(a1, s)); // no issue
        for (std::uint32_t x = 0; x < in_.K; ++x) {
            if (x == a1) continue;
            const std::uint32_t rx = ReadyOf(s, x);
            if (rx >= in_.N) continue; // never ready: could not be activated
            const double add = in_.model.lambda * in_.model.loadMs[x];
            if (rx == s) {
                Go(s + 1, x, false, 0, 0, acc + add + C(x, s));  // step 3: activate now
                Go(s + 1, a1, true, x, s, acc + add + C(a1, s)); // step 3: keep staged
            } else {
                Go(s + 1, a1, true, x, rx, acc + add + C(a1, s));
            }
        }
    }

    void Go(std::uint32_t s, std::uint32_t a, bool pending, std::uint32_t b, std::uint32_t r, double acc) {
        if (s == in_.N) {
            if (!pending) best_ = std::min(best_, acc);
            return;
        }
        if (!pending) {
            Free(s, a, acc);
            return;
        }
        if (r <= s) Free(s, b, acc);                      // step 1: activate the staged tree
        Go(s + 1, a, true, b, r, acc + C(a, s));          // step 1: keep it staged
    }

    const Instance& in_;
    std::vector<std::uint32_t> start_;
    std::array<std::uint32_t, nosp::spatial::kMaxSwapTrees> L_{};
    double best_ = kInf;
};

/// Per-frame costs that sum to C per segment: each segment's cost sits on its first frame.
std::vector<double> FirstFrameCosts(const Instance& in) {
    const std::uint32_t F = in.seg.FrameCount();
    std::vector<double> pf(static_cast<std::size_t>(in.K) * F, 0.0);
    const auto segs = in.seg.Segments();
    for (std::uint32_t k = 0; k < in.K; ++k) {
        for (std::uint32_t s = 0; s < in.N; ++s) {
            pf[static_cast<std::size_t>(k) * F + segs[s].firstFrame] = in.cost[static_cast<std::size_t>(k) * in.N + s];
        }
    }
    return pf;
}

/// Random per-frame costs (K x F) and the segment costs they sum to, so the DP
/// sees exactly the same numbers as the realized replay. Segments hold different
/// frame counts, so the sums are not uniform.
std::vector<double> RandomFrameCosts(std::mt19937& rng, Instance& in) {
    const std::uint32_t F = in.seg.FrameCount();
    std::vector<double> pf(static_cast<std::size_t>(in.K) * F);
    for (double& c : pf) c = Real(rng, 0.0, 10.0);
    std::fill(in.cost.begin(), in.cost.end(), 0.0);
    for (std::uint32_t k = 0; k < in.K; ++k) {
        for (std::uint32_t f = 0; f < F; ++f) {
            in.cost[static_cast<std::size_t>(k) * in.N + in.seg.SegmentOfFrame(f)] +=
                pf[static_cast<std::size_t>(k) * F + f];
        }
    }
    return pf;
}

/// Greedy list: at every segment where the cheapest tree differs from the greedy's
/// own active tree, issue it with activation at the same segment (no load time is
/// considered, so the realized replay has to absorb the lateness).
std::vector<SwapEvent> GreedyEvents(const Instance& in, std::uint8_t init) {
    std::vector<SwapEvent> events;
    std::uint8_t active = init;
    for (std::uint32_t s = 0; s < in.N; ++s) {
        std::uint32_t arg = 0;
        for (std::uint32_t k = 1; k < in.K; ++k) {
            if (in.cost[static_cast<std::size_t>(k) * in.N + s] < in.cost[static_cast<std::size_t>(arg) * in.N + s]) {
                arg = k;
            }
        }
        if (arg != active) {
            const auto to = static_cast<std::uint8_t>(arg);
            events.push_back(SwapEvent{s, s, active, to});
            active = to;
        }
    }
    return events;
}

/// Random list that is plan-feasible (issue order, activation at or after the
/// issue, next issue no earlier than the previous activation). About one event in
/// eight carries a random from, so the drop rule is exercised as well.
std::vector<SwapEvent> RandomPlanEvents(std::mt19937& rng, std::uint32_t N, std::uint32_t K, std::uint8_t init) {
    std::vector<SwapEvent> events;
    std::uint8_t plan = init;
    std::uint32_t s = 0;
    while (s < N) {
        if (UInt(rng, 0, 2) == 0) {
            ++s;
            continue;
        }
        const auto to = static_cast<std::uint8_t>(UInt(rng, 0, K - 1));
        if (to == plan) {
            ++s;
            continue;
        }
        const std::uint32_t act = UInt(rng, s, N - 1);
        const std::uint8_t from = UInt(rng, 0, 7) == 0 ? static_cast<std::uint8_t>(UInt(rng, 0, K - 1)) : plan;
        events.push_back(SwapEvent{s, act, from, to});
        plan = to;
        // The next issue may share the activation boundary, but must move forward when act == s.
        s = act > s ? act : s + 1;
    }
    return events;
}

/// Realized cost of `events` must not fall below the oracle's J (with the usual slack).
void CheckAgainstOracle(const Instance& in, std::span<const double> pf, std::span<const SwapEvent> events, double J) {
    const double realized = nosp::spatial::RealizedCost(pf, events, in.seg, in.model, in.init, nullptr, nullptr);
    CHECK(std::isfinite(realized));
    CHECK(realized >= J - 1e-9 * std::fabs(J));
}

/// True when the events are issue-ordered and never overlap in flight.
bool NoOverlap(const std::vector<SwapEvent>& events) {
    for (std::size_t i = 1; i < events.size(); ++i) {
        if (events[i].issueSegment < events[i - 1].activateSegment) return false;
    }
    return true;
}

void DpEqualsBruteForce() {
    std::mt19937 rng(1);
    for (int c = 0; c < 200; ++c) {
        const std::uint32_t N = UInt(rng, 2, 8);
        Instance in = MakeInstance(rng, N, 3);
        const OracleSchedule dp = nosp::spatial::SolveSwapSchedule(in.cost, in.seg, in.model, in.init);
        const double bf = Brute(in).Solve();
        CHECK(std::isfinite(dp.objective));
        CHECK(Close(dp.objective, bf, 1e-9));
        CHECK(dp.active.size() == N);
        CHECK(Close(nosp::spatial::ScheduleObjective(in.cost, dp.events, in.seg, in.model, in.init), dp.objective, 1e-9));
        CHECK(NoOverlap(dp.events));
    }
}

void LambdaZeroFreeSwap() {
    std::mt19937 rng(2);
    for (int c = 0; c < 50; ++c) {
        const std::uint32_t N = UInt(rng, 2, 8);
        Instance in = MakeInstance(rng, N, 3);
        in.model.lambda = 0.0;
        for (double& l : in.model.loadMs) l = 0.0;

        double sumMin = 0.0;
        for (std::uint32_t s = 0; s < N; ++s) {
            std::uint32_t arg = 0;
            for (std::uint32_t k = 1; k < 3; ++k) {
                if (in.cost[static_cast<std::size_t>(k) * N + s] < in.cost[static_cast<std::size_t>(arg) * N + s]) arg = k;
            }
            sumMin += in.cost[static_cast<std::size_t>(arg) * N + s];
        }
        const OracleSchedule dp = nosp::spatial::SolveSwapSchedule(in.cost, in.seg, in.model, in.init);
        CHECK(Close(dp.objective, sumMin, 1e-9));
        // Continuous random costs have no exact ties, so the argmin is unique.
        for (std::uint32_t s = 0; s < N; ++s) {
            std::uint32_t arg = 0;
            for (std::uint32_t k = 1; k < 3; ++k) {
                if (in.cost[static_cast<std::size_t>(k) * N + s] < in.cost[static_cast<std::size_t>(arg) * N + s]) arg = k;
            }
            CHECK(static_cast<std::uint32_t>(dp.active[s]) == arg);
        }
    }
}

void HugeLambdaNoSwap() {
    std::mt19937 rng(3);
    for (int c = 0; c < 50; ++c) {
        const std::uint32_t N = UInt(rng, 2, 8);
        Instance in = MakeInstance(rng, N, 3);
        in.model.lambda = 1e12;
        // Every tree has a positive load time, so each swap costs at least 1e12.
        for (std::uint32_t k = 0; k < 3; ++k) in.model.loadMs[k] = 1.0;

        double rowSum = 0.0;
        for (std::uint32_t s = 0; s < N; ++s) rowSum += in.cost[static_cast<std::size_t>(in.init) * N + s];
        const OracleSchedule dp = nosp::spatial::SolveSwapSchedule(in.cost, in.seg, in.model, in.init);
        CHECK(dp.events.empty());
        CHECK(Close(dp.objective, rowSum, 1e-9));
        for (std::uint8_t a : dp.active) CHECK(a == in.init);
    }
}

/// Late load (issued at y, planned to activate at r, but ready only after r) versus
/// the same load issued in time (at segment 0, ready by r). The old frame-level rule
/// activated mid-segment at the ready frame, which made late issue cheaper than the
/// oracle. Now the late load switches at the first segment boundary >= r that is
/// ready, and it is charged for the stall. For random per-frame costs:
///   * the stall is exactly the frames from start(r) to that boundary;
///   * realized(late) - realized(early) equals the per-frame difference of the two
///     trees over the stalled frames (the stall pays the old tree, nothing else);
///   * realized(late) >= the oracle J.
/// A plain "late >= early" does not hold for arbitrary costs: when the new tree is
/// cheaper than the old one on the stalled frames, the late load is cheaper. The
/// oracle bound is the guarantee that matters, so the test checks that instead.
void LateLoadCharged() {
    std::mt19937 rng(4);
    for (int c = 0; c < 200; ++c) {
        const std::uint32_t N = UInt(rng, 3, 8);
        Instance in = MakeInstance(rng, N, 2);
        const std::vector<double> pf = RandomFrameCosts(rng, in);
        const auto segs = in.seg.Segments();
        const std::uint32_t F = in.seg.FrameCount();
        const std::uint8_t init = in.init;
        const auto t = static_cast<std::uint8_t>(1 - init);

        // Planned activation r >= 1. A load of L <= start(r) frames issued at segment 0
        // is ready by r, so the early event is on time.
        const std::uint32_t r = UInt(rng, 1, N - 1);
        const std::uint32_t L = UInt(rng, 1, segs[r].firstFrame);
        in.model.loadMs[t] = static_cast<double>(L) - 0.5;  // frameMs == 1
        CHECK(nosp::spatial::LoadFrames(in.model.loadMs[t], in.model.frameMs) == L);
        // The late issue at y in [1, r] is the same event (same from, to, activation).
        const std::uint32_t y = UInt(rng, 1, r);

        const std::array<SwapEvent, 1> early{SwapEvent{0, r, init, t}};
        const std::array<SwapEvent, 1> late{SwapEvent{y, r, init, t}};
        std::uint32_t stallEarly = 1;
        std::uint32_t stallLate = 0;
        const double cEarly = nosp::spatial::RealizedCost(pf, early, in.seg, in.model, init, &stallEarly);
        const double cLate = nosp::spatial::RealizedCost(pf, late, in.seg, in.model, init, &stallLate);

        // First boundary >= r at which the late load is ready; none means it is never active.
        const std::uint64_t readyFrame = static_cast<std::uint64_t>(segs[y].firstFrame) + L;
        std::uint64_t actFrame = F;
        for (std::uint32_t b = r; b < N; ++b) {
            if (segs[b].firstFrame >= readyFrame) {
                actFrame = segs[b].firstFrame;
                break;
            }
        }

        CHECK(stallEarly == 0);
        CHECK(stallLate == actFrame - segs[r].firstFrame);
        double diff = 0.0;
        for (std::uint64_t f = segs[r].firstFrame; f < actFrame; ++f) {
            diff += pf[static_cast<std::size_t>(init) * F + f] - pf[static_cast<std::size_t>(t) * F + f];
        }
        CHECK(Close(cLate - cEarly, diff, 1e-9));

        const double J = nosp::spatial::SolveSwapSchedule(in.cost, in.seg, in.model, init).objective;
        CheckAgainstOracle(in, pf, late, J);
    }
}

/// Drop rule and one-event-per-boundary rule.
void DropRule() {
    std::mt19937 rng(11);
    const std::uint32_t N = 4;
    const PathSegmentation seg = BuildPath(rng, N, 12);
    const std::uint32_t F = seg.FrameCount();
    SwapCostModel model;
    model.frameMs = 1.0;
    model.lambda = 1.0;
    model.loadMs[0] = 0.0;
    model.loadMs[1] = 0.0;  // the swap 0 -> 1 is free and ready at once
    model.loadMs[2] = 5.0;  // the dropped event would be expensive if it were charged
    std::vector<double> pf(3 * static_cast<std::size_t>(F));
    for (std::uint32_t k = 0; k < 3; ++k) {
        for (std::uint32_t f = 0; f < F; ++f) pf[static_cast<std::size_t>(k) * F + f] = k + 1.0;
    }

    // e1 is planned from tree 0, but at segment 2 the active tree is 1: dropped.
    const std::array<SwapEvent, 1> only{SwapEvent{0, 1, 0, 1}};
    const std::array<SwapEvent, 2> stale{SwapEvent{0, 1, 0, 1}, SwapEvent{2, 3, 0, 2}};
    std::uint32_t stallOnly = 1;
    std::uint32_t stallStale = 1;
    std::uint32_t droppedOnly = 1;
    std::uint32_t droppedStale = 0;
    const double cOnly = nosp::spatial::RealizedCost(pf, only, seg, model, 0, &stallOnly, &droppedOnly);
    const double cStale = nosp::spatial::RealizedCost(pf, stale, seg, model, 0, &stallStale, &droppedStale);
    CHECK(droppedOnly == 0);
    CHECK(droppedStale == 1);
    CHECK(Close(cStale, cOnly, 1e-12));
    CHECK(stallOnly == 0);
    CHECK(stallStale == 0);

    // One event per boundary: two events both issued at the last segment. Only the
    // first is taken (it is activated at that boundary); the second is left over
    // and counted as dropped, charging nothing.
    const std::array<SwapEvent, 1> firstOnly{SwapEvent{3, 3, 0, 1}};
    const std::array<SwapEvent, 2> pair{SwapEvent{3, 3, 0, 1}, SwapEvent{3, 3, 1, 2}};
    std::uint32_t droppedPair = 0;
    const double cFirst = nosp::spatial::RealizedCost(pf, firstOnly, seg, model, 0, nullptr, nullptr);
    const double cPair = nosp::spatial::RealizedCost(pf, pair, seg, model, 0, nullptr, &droppedPair);
    CHECK(droppedPair == 1);
    CHECK(Close(cPair, cFirst, 1e-12));
}

/// Realized cost of every list must be at least the oracle J for the same costs.
/// The lists are the DP's own events (realized == J), a greedy list, random
/// plan-feasible lists and the DP events of a different random instance.
void RealizedNeverBelowOracle() {
    std::mt19937 rng(10);
    for (int c = 0; c < 300; ++c) {
        const std::uint32_t N = UInt(rng, 2, 10);
        const std::uint32_t K = UInt(rng, 2, 5);
        Instance in = MakeInstance(rng, N, K);
        const std::vector<double> pf = RandomFrameCosts(rng, in);
        const OracleSchedule dp = nosp::spatial::SolveSwapSchedule(in.cost, in.seg, in.model, in.init);
        CHECK(std::isfinite(dp.objective));
        const double J = dp.objective;

        CheckAgainstOracle(in, pf, dp.events, J);
        CheckAgainstOracle(in, pf, GreedyEvents(in, in.init), J);
        for (int r = 0; r < 3; ++r) {
            CheckAgainstOracle(in, pf, RandomPlanEvents(rng, N, K, in.init), J);
        }

        // Events of another instance (same N and K, different costs, loads and path),
        // planned from the same initial tree.
        Instance other = MakeInstance(rng, N, K);
        other.init = in.init;
        const OracleSchedule foreign = nosp::spatial::SolveSwapSchedule(other.cost, other.seg, other.model, other.init);
        CheckAgainstOracle(in, pf, foreign.events, J);
    }
}

void OneLoadInFlight() {
    std::mt19937 rng(5);
    const std::uint32_t N = 4;
    const PathSegmentation seg = BuildPath(rng, N, 10);
    const std::uint32_t F = seg.FrameCount();
    SwapCostModel model;
    model.frameMs = 1.0; // all load times zero: ready at the issue segment
    std::vector<double> cost(2 * static_cast<std::size_t>(N), 1.0);
    std::vector<double> perFrame(2 * static_cast<std::size_t>(F), 1.0);

    // Event 0 is activated at segment 2; event 1 is issued at segment 1, while
    // event 0 is still staged. Infeasible.
    const std::array<SwapEvent, 2> bad{SwapEvent{0, 2, 0, 1}, SwapEvent{1, 3, 1, 0}};
    CHECK(nosp::spatial::ScheduleObjective(cost, bad, seg, model, 0) == kInf);
    std::uint32_t stall = 0;
    CHECK(nosp::spatial::RealizedCost(perFrame, bad, seg, model, 0, &stall) == kInf);

    // Control: the same pair with the second issue at the activation segment is feasible.
    const std::array<SwapEvent, 2> good{SwapEvent{0, 2, 0, 1}, SwapEvent{2, 3, 1, 0}};
    CHECK(std::isfinite(nosp::spatial::ScheduleObjective(cost, good, seg, model, 0)));
    CHECK(std::isfinite(nosp::spatial::RealizedCost(perFrame, good, seg, model, 0, &stall)));
}

void DpMatchesRealized() {
    std::mt19937 rng(6);
    for (int c = 0; c < 200; ++c) {
        const std::uint32_t N = UInt(rng, 2, 8);
        Instance in = MakeInstance(rng, N, 3);
        const OracleSchedule dp = nosp::spatial::SolveSwapSchedule(in.cost, in.seg, in.model, in.init);
        const std::vector<double> pf = FirstFrameCosts(in);
        std::uint32_t stall = 1;
        const double realized = nosp::spatial::RealizedCost(pf, dp.events, in.seg, in.model, in.init, &stall);
        CHECK(Close(realized, dp.objective, 1e-9));
        CHECK(stall == 0);
    }
}

void RegretTableChecks() {
    std::mt19937 rng(7);
    for (int c = 0; c < 100; ++c) {
        const std::uint32_t N = UInt(rng, 2, 8);
        const std::uint32_t K = 3;
        const std::uint32_t H = UInt(rng, 0, 4);
        Instance in = MakeInstance(rng, N, K);
        const std::size_t H1 = H + 1;
        std::vector<float> out(static_cast<std::size_t>(N) * K * H1 * K, -1.0f);
        nosp::spatial::RegretTable(in.cost, in.seg, in.model, H, out);

        const auto at = [&](std::uint32_t nx, std::uint32_t k, std::uint32_t d, std::uint32_t kto) {
            return out[((static_cast<std::size_t>(nx) * K + k) * H1 + d) * K + kto];
        };
        for (std::uint32_t nx = 0; nx < N; ++nx) {
            for (std::uint32_t k = 0; k < K; ++k) {
                float rowMin = std::numeric_limits<float>::infinity();
                for (std::uint32_t d = 0; d <= H; ++d) {
                    for (std::uint32_t kto = 0; kto < K; ++kto) {
                        const float v = at(nx, k, d, kto);
                        if (d < H && kto == k) CHECK(std::isinf(v) && v > 0.0f);
                        if (d == H) CHECK(v == at(nx, k, H, 0));  // all k_to hold the same value
                        if (std::isfinite(v)) {
                            CHECK(v >= 0.0f);
                            rowMin = std::min(rowMin, v);
                        }
                    }
                }
                CHECK(std::isfinite(rowMin));
                CHECK(rowMin >= 0.0f);
            }
        }

        // The oracle's first action from (0, initial, free) costs exactly V*.
        const OracleSchedule dp = nosp::spatial::SolveSwapSchedule(in.cost, in.seg, in.model, in.init);
        if (!dp.events.empty() && dp.events[0].issueSegment == 0 && dp.events[0].activateSegment < H) {
            const std::uint32_t d = dp.events[0].activateSegment;
            CHECK(std::fabs(at(0, in.init, d, dp.events[0].to)) <= 1e-6f);
        } else if (dp.events.empty() || dp.events[0].issueSegment > 0) {
            CHECK(std::fabs(at(0, in.init, H, 0)) <= 1e-6f);
        }

        // Wrong-size output: nothing is written.
        std::vector<float> bad(out.size() + 1, 7.0f);
        nosp::spatial::RegretTable(in.cost, in.seg, in.model, H, bad);
        bool untouched = true;
        for (float v : bad) untouched = untouched && v == 7.0f;
        CHECK(untouched);
        std::vector<float> shortOut(out.size() - 1, 7.0f);
        nosp::spatial::RegretTable(in.cost, in.seg, in.model, H, shortOut);
        untouched = true;
        for (float v : shortOut) untouched = untouched && v == 7.0f;
        CHECK(untouched);
    }
}

void NoAllocChecks() {
    std::mt19937 rng(1);
    double total = 0.0;
    std::uint32_t stall = 0;
    for (int c = 0; c < 20; ++c) {
        const std::uint32_t N = UInt(rng, 2, 8);
        Instance in = MakeInstance(rng, N, 3);
        const OracleSchedule dp = nosp::spatial::SolveSwapSchedule(in.cost, in.seg, in.model, in.init);
        const std::vector<double> pf = FirstFrameCosts(in);
        NOSP_EXPECT_NO_ALLOC(total = nosp::spatial::RealizedCost(pf, dp.events, in.seg, in.model, in.init, &stall));
        CHECK(std::isfinite(total));
        NOSP_EXPECT_NO_ALLOC(total = nosp::spatial::ScheduleObjective(in.cost, dp.events, in.seg, in.model, in.init));
        CHECK(std::isfinite(total));
    }
}

void BadInput() {
    std::mt19937 rng(9);
    const PathSegmentation seg = BuildPath(rng, 4, 12);
    const SwapCostModel model{};
    const std::vector<double> ok(3 * 4, 1.0);
    const std::vector<double> wide(6 * 4, 1.0);
    const std::vector<double> wrong(3 * 4 + 1, 1.0);
    const std::vector<double> empty;

    const OracleSchedule k0 = nosp::spatial::SolveSwapSchedule(empty, seg, model, 0);
    CHECK(k0.active.empty());
    CHECK(k0.objective == kInf);

    const OracleSchedule k6 = nosp::spatial::SolveSwapSchedule(wide, seg, model, 0);
    CHECK(k6.active.empty());
    CHECK(k6.objective == kInf);

    const OracleSchedule sz = nosp::spatial::SolveSwapSchedule(wrong, seg, model, 0);
    CHECK(sz.active.empty());
    CHECK(sz.objective == kInf);

    const OracleSchedule initBad = nosp::spatial::SolveSwapSchedule(ok, seg, model, 3);
    CHECK(initBad.active.empty());
    CHECK(initBad.objective == kInf);

    CHECK(nosp::spatial::ScheduleObjective(wide, {}, seg, model, 0) == kInf);
    CHECK(nosp::spatial::ScheduleObjective(ok, {}, seg, model, 3) == kInf);
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    DpEqualsBruteForce();
    LambdaZeroFreeSwap();
    HugeLambdaNoSwap();
    LateLoadCharged();
    OneLoadInFlight();
    DpMatchesRealized();
    RegretTableChecks();
    NoAllocChecks();
    BadInput();
    DropRule();
    RealizedNeverBelowOracle();

    const int harnessFailures = nosp::test::GetFailureCount();
    std::printf("test_swap_schedule_oracle: %d checks, %d failures, %d allocation violations\n", g_checks,
                g_failures, harnessFailures);
    return (g_failures == 0 && harnessFailures == 0) ? 0 : 1;
}
