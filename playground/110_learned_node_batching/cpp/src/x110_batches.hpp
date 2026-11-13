#pragma once

// Idea 110 (learned batching of tree nodes per camera region): the batch table the timed tool reads. Plan:
// .ignore/implementation/plan_learned_node_batching.md, section 3.3. Host code only: no GL, no engine state.
//
// The flow writes one int32 file per arm: (views, groups) row-major, value = the draw batch of that group in that view
// (dense per view), -1 = not drawn (hidden). One draw call per batch id. BuildRuns turns one view's row into the order of
// the drawn groups (sorted by batch id, then group index) and the runs of equal id.

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::x110 {

/// One draw call: `count` entries of the view's order array, starting at `first`, all with batch id `id`.
struct BatchRun {
    std::uint32_t first = 0;
    std::uint32_t count = 0;
    std::int32_t id = -1;
};

class BatchTable {
public:
    /// Reads the int32 file (views x groups, row-major). False with `error` on an open, size or value failure.
    [[nodiscard]] bool Load(const std::string& path, std::uint32_t views, std::uint32_t groups, std::string& error);

    /// Takes the values directly (self-check and tests). False when the size differs or a value is below -1.
    [[nodiscard]] bool Assign(std::uint32_t views, std::uint32_t groups, std::span<const std::int32_t> values);

    /// Fills `order` with the drawn groups of `view` (ordered by batch id, ties by group index) and `runs` with one run per
    /// batch id. Both vectors are cleared, not shrunk; the caller reserves `groups` entries of each before the timed loop, so
    /// the timed loop never allocates. Returns the number of runs (the draw calls). An out-of-range view gives 0 runs.
    std::size_t BuildRuns(std::uint32_t view, std::vector<std::uint32_t>& order, std::vector<BatchRun>& runs) const;

    /// Sum of `triangles[g]` over the drawn groups of `view`. `triangles` must hold one entry per group; otherwise 0.
    [[nodiscard]] std::uint64_t KeptTriangles(std::uint32_t view, std::span<const std::uint32_t> triangles) const;

    [[nodiscard]] std::uint32_t Views() const noexcept { return views_; }
    [[nodiscard]] std::uint32_t Groups() const noexcept { return groups_; }

private:
    std::uint32_t views_ = 0;
    std::uint32_t groups_ = 0;
    std::vector<std::int32_t> ids_;
};

}  // namespace nosp::x110
