#include "nosp/spatial/SwapScheduleOracle.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>

// Formulation (see SwapScheduleOracle.hpp for the model and tie-breaking):
//   State at the start of segment s, before decisions: (active a, pending p),
//   where p = 0 when the slot is free and p = 1 + b * N + r when tree b is
//   staged with ready segment r (r < N; a load that is never ready is never
//   issued). Backward value V[s][a][p] = minimum J of segments s..N-1. Each
//   segment enumerates the legal decision combinations in tie-break order:
//   activate a ready staged load (earlier activation first), then no issue
//   before an issue of the lower tree index, and an issue that is ready at s
//   is activated at s before it is kept staged. A forward pass over the same
//   enumeration with V picks the first option that attains the minimum, so
//   the result is deterministic. Complexity O(N * K * P * K) time with
//   P = 1 + K * N, i.e. O(N^2 K^3) for N <= 128, K <= 5.

namespace nosp::spatial {

namespace {

constexpr double kInf = std::numeric_limits<double>::infinity();

/// Upper bound on the decision combinations at one segment (two step-1
/// options, each with no issue or up to K - 1 issues of two activation timings).
constexpr std::size_t kMaxCands = 2 * (1 + 2 * kMaxSwapTrees);

/// K = size / count when size == K * count with 1 <= K <= kMaxSwapTrees, else 0.
std::uint32_t TreeCount(std::size_t size, std::uint32_t count) noexcept {
    if (count == 0 || size == 0 || size % count != 0) return 0;
    const std::size_t k = size / count;
    return k <= kMaxSwapTrees ? static_cast<std::uint32_t>(k) : 0;
}

/// First segment y >= x with start(y) - start(x) >= L, or the segment count
/// (never) when there is none.
std::uint32_t ReadySegment(std::span<const PathSegment> segs, std::uint32_t x, std::uint32_t L) noexcept {
    const std::uint32_t t0 = segs[x].firstFrame;
    const std::uint32_t n = static_cast<std::uint32_t>(segs.size());
    for (std::uint32_t y = x; y < n; ++y) {
        if (segs[y].firstFrame - t0 >= L) return y;
    }
    return n;
}

/// Pending-state code of a staged tree b with ready segment r (r < N).
constexpr std::uint32_t Pending(std::uint32_t b, std::uint32_t r, std::uint32_t N) noexcept {
    return 1 + b * N + r;
}

/// One legal decision combination at a segment.
struct Step {
    std::uint32_t from = 0; ///< Active tree after step 1 (source of an issue)
    std::uint32_t a2 = 0;   ///< Active tree at this segment after all decisions
    std::uint32_t p2 = 0;   ///< Pending state after all decisions (0 = slot free)
    std::uint32_t to = 0;   ///< Issued tree (valid when issue)
    double add = 0.0;       ///< lambda * loadMs[to] when issued
    bool act1 = false;      ///< Staged load activated by step 1
    bool issue = false;     ///< Load issued by step 2
    bool act3 = false;      ///< Issued load activated by step 3
};

using Candidates = std::array<Step, kMaxCands>;

struct Context {
    std::span<const double> cost;             ///< K x N row-major
    std::uint32_t N = 0;
    std::uint32_t K = 0;
    std::size_t P = 0;                        ///< Pending states: 1 + K * N
    std::array<double, kMaxSwapTrees> add{};  ///< lambda * loadMs[b]
    std::vector<std::uint32_t> ready;         ///< N x K: readySeg(x, b), N = never
};

Context MakeContext(std::span<const double> cost, const PathSegmentation& seg, const SwapCostModel& model,
                    std::uint32_t K) {
    Context ctx;
    ctx.cost = cost;
    ctx.N = seg.SegmentCount();
    ctx.K = K;
    ctx.P = 1 + static_cast<std::size_t>(K) * ctx.N;
    const auto segs = seg.Segments();
    ctx.ready.assign(static_cast<std::size_t>(ctx.N) * K, ctx.N);
    for (std::uint32_t b = 0; b < K; ++b) {
        ctx.add[b] = model.lambda * model.loadMs[b];
        const std::uint32_t L = LoadFrames(model.loadMs[b], model.frameMs);
        for (std::uint32_t x = 0; x < ctx.N; ++x) {
            ctx.ready[static_cast<std::size_t>(x) * K + b] = ReadySegment(segs, x, L);
        }
    }
    return ctx;
}

std::size_t StateIndex(const Context& ctx, std::uint32_t s, std::uint32_t a, std::uint32_t p) noexcept {
    return (static_cast<std::size_t>(s) * ctx.K + a) * ctx.P + p;
}

/// Enumerates the legal decision combinations at the start of segment s from
/// state (a, p), in tie-break order. Returns how many entries were written.
std::size_t Enumerate(const Context& ctx, std::uint32_t s, std::uint32_t a, std::uint32_t p,
                      Candidates& out) noexcept {
    const std::uint32_t N = ctx.N;
    const std::uint32_t K = ctx.K;
    const bool staged = p != 0;
    const std::uint32_t bStaged = staged ? (p - 1) / N : 0;
    const std::uint32_t rStaged = staged ? (p - 1) % N : 0;
    const bool canActivate = staged && rStaged <= s;
    std::size_t n = 0;
    for (int opt = 0; opt < 2; ++opt) {
        const bool act1 = opt == 0;
        if (act1 && !canActivate) continue;
        const std::uint32_t a1 = act1 ? bStaged : a;
        const std::uint32_t p1 = act1 ? 0 : p;
        if (p1 != 0) {
            // Slot still occupied: no issue is possible.
            out[n++] = Step{a1, a1, p1, 0, 0.0, act1, false, false};
            continue;
        }
        out[n++] = Step{a1, a1, 0, 0, 0.0, act1, false, false};
        for (std::uint32_t b = 0; b < K; ++b) {
            if (b == a1) continue;
            const std::uint32_t r = ctx.ready[static_cast<std::size_t>(s) * K + b];
            if (r >= N) continue;
            if (r == s) {
                out[n++] = Step{a1, b, 0, b, ctx.add[b], act1, true, true};
                out[n++] = Step{a1, a1, Pending(b, s, N), b, ctx.add[b], act1, true, false};
            } else {
                out[n++] = Step{a1, a1, Pending(b, r, N), b, ctx.add[b], act1, true, false};
            }
        }
    }
    return n;
}

/// Cost-to-go of one decision combination at segment s, given the values of s + 1.
double Total(const Context& ctx, const std::vector<double>& V, std::uint32_t s, const Step& c) noexcept {
    return c.add + ctx.cost[static_cast<std::size_t>(c.a2) * ctx.N + s] + V[StateIndex(ctx, s + 1, c.a2, c.p2)];
}

/// Backward value function V[s][a][p] for s in [0, N], size (N + 1) * K * P.
/// V[N][a][0] = 0; a staged load still pending at the end is infeasible.
std::vector<double> BackwardValues(const Context& ctx) {
    const std::uint32_t N = ctx.N;
    std::vector<double> V((static_cast<std::size_t>(N) + 1) * ctx.K * ctx.P, kInf);
    for (std::uint32_t a = 0; a < ctx.K; ++a) V[StateIndex(ctx, N, a, 0)] = 0.0;
    Candidates cands{};
    for (std::uint32_t s = N; s-- > 0;) {
        for (std::uint32_t a = 0; a < ctx.K; ++a) {
            for (std::uint32_t p = 0; p < ctx.P; ++p) {
                const std::size_t n = Enumerate(ctx, s, a, p, cands);
                double best = kInf;
                for (std::size_t i = 0; i < n; ++i) best = std::min(best, Total(ctx, V, s, cands[i]));
                V[StateIndex(ctx, s, a, p)] = best;
            }
        }
    }
    return V;
}

} // namespace

std::uint32_t LoadFrames(double loadMs, double frameMs) noexcept {
    constexpr std::uint32_t kNeverFrames = std::numeric_limits<std::uint32_t>::max();
    if (!(loadMs > 0.0)) return 0;
    if (!(frameMs > 0.0)) return kNeverFrames;
    const double frames = std::ceil(loadMs / frameMs);
    if (!(frames < static_cast<double>(kNeverFrames))) return kNeverFrames;
    return static_cast<std::uint32_t>(frames);
}

OracleSchedule SolveSwapSchedule(std::span<const double> costKxN, const PathSegmentation& seg,
                                 const SwapCostModel& model, std::uint8_t initialTree) {
    OracleSchedule result;
    result.objective = kInf;
    const std::uint32_t N = seg.SegmentCount();
    const std::uint32_t K = TreeCount(costKxN.size(), N);
    if (K == 0 || std::uint32_t{initialTree} >= K) return result;

    const Context ctx = MakeContext(costKxN, seg, model, K);
    const std::vector<double> V = BackwardValues(ctx);
    if (!std::isfinite(V[StateIndex(ctx, 0, initialTree, 0)])) return result;

    result.active.assign(N, 0);
    result.events.reserve(N);
    Candidates cands{};
    std::array<double, kMaxCands> totals{};
    std::uint32_t a = initialTree;
    std::uint32_t p = 0;
    std::size_t pending = 0;
    for (std::uint32_t s = 0; s < N; ++s) {
        const std::size_t n = Enumerate(ctx, s, a, p, cands);
        double best = kInf;
        for (std::size_t i = 0; i < n; ++i) {
            totals[i] = Total(ctx, V, s, cands[i]);
            best = std::min(best, totals[i]);
        }
        // First option (in enumeration order) that attains the minimum.
        const double tol = 1e-12 * std::max(1.0, std::fabs(best));
        std::size_t pick = 0;
        while (pick + 1 < n && totals[pick] > best + tol) ++pick;

        const Step& c = cands[pick];
        if (c.act1) result.events[pending].activateSegment = s;
        if (c.issue) {
            result.events.push_back(SwapEvent{s, s, static_cast<std::uint8_t>(c.from),
                                              static_cast<std::uint8_t>(c.to)});
            pending = result.events.size() - 1;
        }
        if (c.act3) result.events[pending].activateSegment = s;
        result.active[s] = static_cast<std::uint8_t>(c.a2);
        a = c.a2;
        p = c.p2;
    }
    result.objective = ScheduleObjective(costKxN, result.events, seg, model, initialTree);
    return result;
}

double ScheduleObjective(std::span<const double> costKxN, std::span<const SwapEvent> events,
                         const PathSegmentation& seg, const SwapCostModel& model,
                         std::uint8_t initialTree) noexcept {
    const std::uint32_t N = seg.SegmentCount();
    const std::uint32_t K = TreeCount(costKxN.size(), N);
    if (K == 0 || std::uint32_t{initialTree} >= K) return kInf;
    const auto segs = seg.Segments();

    std::uint32_t cur = initialTree;   // active tree of the current run of segments
    std::uint32_t runStart = 0;        // first segment of that run
    std::uint32_t prevActivate = 0;    // previous event's activation (slot free from here)
    double total = 0.0;
    for (const SwapEvent& e : events) {
        const std::uint32_t from = e.from;
        const std::uint32_t to = e.to;
        if (e.issueSegment >= N || e.activateSegment >= N || e.activateSegment < e.issueSegment) return kInf;
        if (e.issueSegment < prevActivate) return kInf;
        if (from >= K || to >= K || to == from || from != cur) return kInf;
        const std::uint32_t L = LoadFrames(model.loadMs[to], model.frameMs);
        if (ReadySegment(segs, e.issueSegment, L) > e.activateSegment) return kInf;

        for (std::uint32_t s = runStart; s < e.activateSegment; ++s) {
            total += costKxN[static_cast<std::size_t>(cur) * N + s];
        }
        cur = to;
        runStart = e.activateSegment;
        prevActivate = e.activateSegment;
        total += model.lambda * model.loadMs[to];
    }
    for (std::uint32_t s = runStart; s < N; ++s) {
        total += costKxN[static_cast<std::size_t>(cur) * N + s];
    }
    return total;
}

double RealizedCost(std::span<const double> perFrameCostKxF, std::span<const SwapEvent> issued,
                    const PathSegmentation& seg, const SwapCostModel& model, std::uint8_t initialTree,
                    std::uint32_t* stallFrames, std::uint32_t* droppedEvents) noexcept {
    if (stallFrames != nullptr) *stallFrames = 0;
    if (droppedEvents != nullptr) *droppedEvents = 0;
    const std::uint32_t N = seg.SegmentCount();
    const std::uint32_t F = seg.FrameCount();
    const std::uint32_t K = TreeCount(perFrameCostKxF.size(), F);
    if (N == 0 || K == 0 || std::uint32_t{initialTree} >= K) return kInf;
    const auto segs = seg.Segments();

    // Plan-level feasibility, checked before any state is touched. The from
    // rule is not a plan rule: a stale from is a drop at run time.
    std::uint32_t prevIssue = 0;
    std::uint32_t prevActivate = 0;
    for (const SwapEvent& e : issued) {
        if (e.issueSegment >= N || e.activateSegment >= N || e.activateSegment < e.issueSegment) return kInf;
        if (e.issueSegment < prevIssue || e.issueSegment < prevActivate) return kInf;
        if (e.to >= K) return kInf;
        prevIssue = e.issueSegment;
        prevActivate = e.activateSegment;
    }

    // Realized state: active tree and the single pending load (in flight or staged).
    std::uint32_t cur = initialTree;
    bool pending = false;
    std::uint32_t pendingTo = 0;
    std::uint32_t pendingTarget = 0;       // activation segment (>= issue, >= the boundary of issue)
    std::uint64_t pendingTargetFrame = 0;  // first frame of pendingTarget
    std::uint64_t pendingReady = 0;        // first frame at which the pending load may be active
    std::uint64_t cursor = 0;              // first frame not yet charged
    std::uint64_t stall = 0;
    std::uint32_t dropped = 0;
    double total = 0.0;
    std::size_t next = 0;

    // Charges the frames before `frame` to the old tree and switches to the pending one.
    const auto activate = [&](std::uint64_t frame) {
        for (std::uint64_t f = cursor; f < frame; ++f) {
            total += perFrameCostKxF[static_cast<std::size_t>(cur) * F + f];
        }
        cursor = frame;
        stall += frame - pendingTargetFrame;
        cur = pendingTo;
        pending = false;
    };

    // Decisions happen only at segment boundaries (the first frame of a segment).
    for (std::uint32_t s = 0; s < N; ++s) {
        const std::uint64_t frame = segs[s].firstFrame;
        // (1) A ready pending load whose target has come is activated.
        if (pending && pendingTarget <= s && frame >= pendingReady) activate(frame);

        // (2) With the slot free, take the next event: issue it or drop it. One event per boundary.
        if (!pending && next < issued.size() && issued[next].issueSegment <= s) {
            const SwapEvent& e = issued[next++];
            const std::uint32_t from = e.from;
            const std::uint32_t to = e.to;
            if (from == cur && to != cur) {
                pending = true;
                pendingTo = to;
                pendingTarget = std::max(e.activateSegment, s);
                pendingTargetFrame = segs[pendingTarget].firstFrame;
                pendingReady = frame + LoadFrames(model.loadMs[to], model.frameMs);
                total += model.lambda * model.loadMs[to];
            } else {
                ++dropped;
            }
        }

        // (3) A zero-time load issued at this boundary with target s is active at s.
        if (pending && pendingTarget <= s && frame >= pendingReady) activate(frame);
    }

    // A load never activated stalls to the end of the path; events never reached are dropped.
    if (pending) stall += F - pendingTargetFrame;
    dropped += static_cast<std::uint32_t>(issued.size() - next);
    for (std::uint64_t f = cursor; f < F; ++f) {
        total += perFrameCostKxF[static_cast<std::size_t>(cur) * F + f];
    }
    if (stallFrames != nullptr) *stallFrames = static_cast<std::uint32_t>(stall);
    if (droppedEvents != nullptr) *droppedEvents = dropped;
    return total;
}

void RegretTable(std::span<const double> costKxN, const PathSegmentation& seg, const SwapCostModel& model,
                 std::uint32_t horizon, std::span<float> out) {
    const std::uint32_t N = seg.SegmentCount();
    const std::uint32_t K = TreeCount(costKxN.size(), N);
    if (K == 0) return;
    const std::size_t H1 = static_cast<std::size_t>(horizon) + 1;
    if (out.size() != static_cast<std::size_t>(N) * K * H1 * K) return;

    const Context ctx = MakeContext(costKxN, seg, model, K);
    const std::vector<double> V = BackwardValues(ctx);
    const auto cost = [&](std::uint32_t a, std::uint32_t s) { return costKxN[static_cast<std::size_t>(a) * N + s]; };

    for (std::uint32_t nx = 0; nx < N; ++nx) {
        for (std::uint32_t k = 0; k < K; ++k) {
            const double base = V[StateIndex(ctx, nx, k, 0)];
            const std::size_t rowBase = (static_cast<std::size_t>(nx) * K + k) * H1 * K;

            // d == H: no issue at nx, then act optimally from nx + 1.
            const double keep = cost(k, nx) + V[StateIndex(ctx, nx + 1, k, 0)];
            for (std::uint32_t kto = 0; kto < K; ++kto) {
                out[rowBase + static_cast<std::size_t>(horizon) * K + kto] =
                    static_cast<float>(std::max(0.0, keep - base));
            }

            for (std::uint32_t d = 0; d < horizon; ++d) {
                for (std::uint32_t kto = 0; kto < K; ++kto) {
                    double value = kInf;
                    if (kto != k) {
                        const std::uint32_t r = ctx.ready[static_cast<std::size_t>(nx) * K + kto];
                        const std::uint32_t m = nx + d;
                        if (m < N && r <= m) {
                            double J = ctx.add[kto];
                            if (d == 0) {
                                J += cost(kto, nx) + V[StateIndex(ctx, nx + 1, kto, 0)];
                            } else {
                                for (std::uint32_t s = nx; s < m; ++s) J += cost(k, s);
                                J += V[StateIndex(ctx, m, kto, 0)];
                            }
                            value = std::max(0.0, J - base);
                        }
                    }
                    out[rowBase + static_cast<std::size_t>(d) * K + kto] = static_cast<float>(value);
                }
            }
        }
    }
}

} // namespace nosp::spatial
