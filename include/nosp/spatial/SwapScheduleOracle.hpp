#pragma once

// Exact swap-schedule oracle for the path segment swap scheduler
// (plan_path_segment_swap_scheduler.md Stage 1 Item 5, Stage 2 Item 4).
//
// Model (one resident tree + one staging slot):
//   * K <= kMaxSwapTrees trees, N segments; cost C[k, s] (K x N row-major) is
//     the traversal cost of segment s with tree k resident.
//   * L(k) = ceil(loadMs[k] / frameMs) frames to load tree k (0 if loadMs <= 0).
//   * A load of tree b is ISSUED at the start of segment x (frame start(x)).
//     It is READY at the first segment y >= x with start(y) - start(x) >= L(b);
//     when no such segment exists the load can never be used.
//   * A ready staged tree may be ACTIVATED at the start of any segment y' >= its
//     ready segment; from that segment on it is the active tree.
//   * At most one load is in flight or staged: no new load may be issued until
//     the staged one is activated. A load of the active tree is not allowed.
//   * Order of decisions at the start of segment s: (1) optionally activate a
//     ready staged tree; (2) if the slot is free, optionally issue a load of
//     b != active; (3) if that load is ready at s (L(b) == 0), optionally
//     activate it at s as well.
//   * J = sum_s C[active(s), s] + lambda * sum_{issued loads} loadMs[b].
//   * Ties are broken deterministically: prefer doing nothing over swapping,
//     then the lower tree index, then the earlier activation.
// The DP is exact for this discretization (tested against brute force).

#include "nosp/spatial/PathSegmentation.hpp"

#include <array>
#include <cstdint>
#include <limits>
#include <span>
#include <vector>

namespace nosp::spatial {

inline constexpr std::uint32_t kMaxSwapTrees = 5;

struct SwapCostModel {
    std::array<double, kMaxSwapTrees> loadMs{};  ///< Measured median load time per tree (ms)
    double lambda = 0.0;                         ///< Exchange rate: cost units per ms of load
    double frameMs = 1000.0 / 60.0;              ///< D4: 60 fps
};

struct SwapEvent {
    std::uint32_t issueSegment = 0;     ///< Load starts at the first frame of this segment
    std::uint32_t activateSegment = 0;  ///< Tree becomes active at the first frame of this segment (>= issue)
    std::uint8_t from = 0;
    std::uint8_t to = 0;
};

struct OracleSchedule {
    std::vector<std::uint8_t> active;  ///< Active tree per segment (size N)
    std::vector<SwapEvent> events;     ///< In issue order
    double objective = 0.0;            ///< J of this schedule
};

/// Load frames L(k) = ceil(loadMs / frameMs), 0 when loadMs <= 0.
[[nodiscard]] std::uint32_t LoadFrames(double loadMs, double frameMs) noexcept;

/// Exact DP. `costKxN.size()` must be K * seg.SegmentCount() with
/// 1 <= K <= kMaxSwapTrees and initialTree < K; otherwise the result has an
/// empty `active` and objective = +infinity.
[[nodiscard]] OracleSchedule SolveSwapSchedule(std::span<const double> costKxN, const PathSegmentation& seg,
                                               const SwapCostModel& model, std::uint8_t initialTree);

/// J of a given event list under the segment model (no DP). +infinity when
/// the events are infeasible: not in issue order, from != active at issue,
/// to == from, to >= K, activate before ready, or an issue while another load
/// is still in flight/staged (issueSegment < previous activateSegment).
[[nodiscard]] double ScheduleObjective(std::span<const double> costKxN, std::span<const SwapEvent> events,
                                       const PathSegmentation& seg, const SwapCostModel& model,
                                       std::uint8_t initialTree) noexcept;

/// Per-frame realized cost of issued events (K x F row-major per-frame costs,
/// F = seg.FrameCount()). Realized at SEGMENT granularity, the same grid the
/// oracle plans on, so a realized schedule is always one the DP could have
/// chosen and RealizedCost >= the oracle's J on the same costs (audit finding 1;
/// neural::SwapScheduler follows the identical rules):
///   * Decisions happen only at segment boundaries (first frame of a segment).
///     At the boundary of segment s: (1) a pending load that is ready
///     (start(s) >= loadStart + L(to)) and whose target segment is <= s is
///     activated; (2) if the slot is free, the next event e with
///     e.issueSegment <= s is taken: if e.from == active and e.to != active its
///     load starts now (loadStart = start(s), target = max(e.activateSegment, s))
///     and lambda * loadMs[to] is charged; otherwise e is DROPPED (a late
///     predecessor changed the active tree; nothing is charged); (3) a load
///     with L(to) == 0 issued at s whose target is s is activated at s.
///   * A load that is not ready at the target boundary keeps the old tree until
///     the first ready boundary; every frame from start(target) to that
///     activation is a stall frame (*stallFrames, if non-null). A pending load
///     never activated by the end of the path is charged but changes nothing.
/// Returns +infinity for events infeasible by plan: not in issue order,
/// to >= K, activateSegment < issueSegment, or a planned overlap
/// (issueSegment < previous event's activateSegment). Allocation-free.
/// `droppedEvents` (if non-null) receives the number of dropped events.
[[nodiscard]] double RealizedCost(std::span<const double> perFrameCostKxF, std::span<const SwapEvent> issued,
                                  const PathSegmentation& seg, const SwapCostModel& model,
                                  std::uint8_t initialTree, std::uint32_t* stallFrames,
                                  std::uint32_t* droppedEvents = nullptr) noexcept;

/// Regret table for training. For each segment n_x and active tree k (with
/// the staging slot free), and each action (d, k_to):
///   d in [0, H): issue a load of k_to at n_x and activate it at n_x + d,
///                then act optimally;
///   d == H:      issue nothing at n_x, then act optimally from n_x + 1
///                (all K k_to entries hold the same value).
/// Entry = J_to_go(action) - V*(n_x, k, slot free) >= 0. Infeasible actions
/// (k_to == k, activation past the end or before ready, k_to >= K) hold
/// +infinity. Layout: out[((n_x * K + k) * (H + 1) + d) * K + k_to]; `out`
/// must have N * K * (H + 1) * K entries (otherwise nothing is written).
void RegretTable(std::span<const double> costKxN, const PathSegmentation& seg, const SwapCostModel& model,
                 std::uint32_t horizon, std::span<float> out);

} // namespace nosp::spatial
