// Uniform-grid adapter over queelius/sparse_spatial_hash —
// plan_baseline_static_partitioner.md §3-§4 (`uniform-grid-adapter`, todo L416,
// `update-semantics`, `memory-accounting`).
//
// Contract honoured here (asserted by tests/spatial/test_baseline_static_
// partitioner.cpp):
//   * Query() returns exactly the oracle's visible set, ascending, by
//     (1) gathering candidate cells, (2) exact-testing candidates once per
//     query through a generation-stamp array (todo L416: NO std::set),
//     (3) emitting ids in ascending order from a stamp-gated sweep, so no
//     std::sort and no dependence on the hash table's iteration order;
//   * Query() allocates ZERO heap after Build(): the grid, the box copy and
//     both stamp arrays are sized in Build(), and the cell walk uses the
//     library's non-allocating cell_contents() view;
//   * MemoryUsage() reports reserved capacity of our own buffers (and an
//     explicit size-based ESTIMATE for the library heap, which the library
//     does not expose as capacity — documented in UniformGridState::Bytes);
//   * Update() is an incremental REFIT: sparse_spatial_hash::update_one()
//     swap-and-pops the id out of its old cell into the new one ("refit: cell
//     re-place", exposed in Name()); it may allocate for a brand-new cell,
//     which the suite allows because Query() stays clean;
//   * degenerate inputs never throw: cell/world sizes are clamped strictly
//     positive before they reach validate_config(), Build({}) releases all
//     storage, Update(id >= N) is ignored.
//
// Deviation from plan §4's literal wording (documented, not silent): the plan
// says Query "computes frustum-AABB from the 6 planes' p-vertex trick", but
// the shared frustum extractor is explicitly unbuilt (plan §2) and the
// p-vertex trick tests a BOX against a plane — it cannot derive the AABB of an
// arbitrary hexahedron without plane-triple vertex enumeration (degenerate
// plane triples => divisions by zero). Instead each OCCUPIED cell's box,
// padded as proved below, is run through the shared Frustum::Intersects test:
// that keeps exactly the cells a frustum-AABB gather would keep (both are
// supersets of "cells holding visible boxes") at O(occupied cells) instead of
// O(frustum-AABB range volume).
//
// Why a padded cell test is a complete candidate filter (parity proof):
// the library buckets each box by its CENTRE c into cell C (one cell per
// entity). If box b is visible, some p in b lies inside the frustum. c is in
// C's box up to one multiply-by-reciprocal rounding, b is within maxHalf of c,
// so b lies inside C's box padded componentwise by (maxHalf + one cell) — the
// pad absorbs the rounding and the build-time maxHalf is grown monotonically
// in Update, so it over-estimates every CURRENT box's half-extent. A padded
// cell box containing both p and the frustum cannot fail the p-vertex test
// (a plane that rejects a box rejects everything inside it), so C is always
// gathered and b always becomes a candidate; candidates are then exact-tested
// with the same Frustum::Intersects the oracle uses.

#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

// Vendored header included last and under a diagnostic shield so its
// -Wall/-Wextra noise cannot leak into this TU (the CMake wiring also marks
// the include dir SYSTEM). Push/pop bounds the include only; our code below —
// and the library instantiations it triggers — compile under the normal
// warning set.
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wall"
#pragma GCC diagnostic ignored "-Wextra"
#include <spatial/sparse_spatial_hash.hpp>
#pragma GCC diagnostic pop

// Placement customisation: bucket every box by its CENTRE (see the padded-cell
// parity proof at the top of this file). Specialisation must precede the first
// instantiation of sparse_spatial_hash<::BoundingBox, 3> below.
namespace spatial {

template <>
struct position_accessor<::BoundingBox, 3> {
    static float get(const ::BoundingBox& box, std::size_t dim) noexcept {
        const float lo = (dim == 0) ? box.min.x : (dim == 1) ? box.min.y : box.min.z;
        const float hi = (dim == 0) ? box.max.x : (dim == 1) ? box.max.y : box.max.z;
        return 0.5f * (lo + hi);
    }
};

} // namespace spatial

namespace nosp::spatial {
namespace {

/// Update-semantics tag for T6 (name-metadata): the grid re-places a moved id
/// in its cell via the library's incremental update — a refit, not a rebuild.
constexpr const char* kUniformGridName =
    "UniformGridIndex (sparse_spatial_hash grid; refit: cell re-place on dirty update)";

/// validate_config() rejects cell/world sizes that are not > 0 by throwing,
/// and Build must stay exception-free for degenerate scenes (all-identical or
/// zero-extent boxes => mean extent 0), so the cell size is clamped here.
constexpr float kMinCellSize = 1.0e-4f;

} // namespace

namespace detail {

struct UniformGridState {
    using Grid = ::spatial::sparse_spatial_hash<::BoundingBox, 3, float, std::size_t, 16>;

    explicit UniformGridState(const Grid::config_type& config) : grid(config) {}

    Grid grid;                          // occupied cells -> ids (one cell per id)
    std::vector<::BoundingBox> boxes;   // id-ordered copy, exact-tested in Query
    std::vector<std::uint32_t> tested;  // per-id query generation stamp (dedupe, todo L416)
    std::vector<std::uint8_t> visible;  // exact-test result valid when tested[id] == gen
    float maxHalf[3] = { 0.0f, 0.0f, 0.0f }; // componentwise |extent|/2 over-estimate
    std::uint32_t gen = 0;              // current query generation (0 = no query yet)

    /// Memory accounting (todo `memory-accounting`): reports CAPACITY of every
    /// buffer we own. The library heap can only be reported as a size-based
    /// ESTIMATE because sparse_spatial_hash exposes neither its unordered_map
    /// bucket count nor its small_vector overflow capacities; the estimate
    /// counts one entry header (cell key + inline id list) per occupied cell
    /// and one tracked cell per entity. The value is stable across Query()
    /// because Query() only reads the grid.
    [[nodiscard]] std::size_t Bytes() const noexcept {
        using ::spatial::detail::small_vector;
        std::size_t bytes = sizeof(UniformGridState);
        bytes += boxes.capacity() * sizeof(::BoundingBox);
        bytes += tested.capacity() * sizeof(std::uint32_t);
        bytes += visible.capacity() * sizeof(std::uint8_t);
        bytes += grid.cell_count() *
                 (sizeof(Grid::cell_type) + sizeof(small_vector<std::size_t, 16>));
        bytes += grid.entity_count() * sizeof(Grid::cell_type);
        return bytes;
    }
};

} // namespace detail

UniformGridIndex::UniformGridIndex() = default;

UniformGridIndex::UniformGridIndex(const PartitionConfig&) {
    // PartitionConfig carries no grid-tuning fields (cell size derives from
    // the data per plan §3), so the config is accepted for ctor symmetry with
    // the tree adapters — sweeps can build every backend from one
    // PartitionConfig — and stored nowhere, keeping MemoryUsage() honest.
}

void UniformGridIndex::Build(std::span<const BoundingBox> objects) {
    // Release everything first: Build({}) must leave MemoryUsage() == 0, and
    // a rebuild must not inherit stale stamp capacity (swap-out, not clear —
    // todo `memory-accounting`).
    state_.reset();
    if (objects.empty()) {
        return;
    }

    // Cell size from the MEAN object extent (largest axis per box), plan §3.
    // Clamp keeps degenerate scenes (all zero-extent) from producing a
    // non-positive cell size, which the library would reject by throwing.
    double extentSum = 0.0;
    float min0[3] = { 1.0e30f, 1.0e30f, 1.0e30f };
    float max0[3] = { -1.0e30f, -1.0e30f, -1.0e30f };
    for (const BoundingBox& b : objects) {
        const float e0 = std::fabs(b.max.x - b.min.x);
        const float e1 = std::fabs(b.max.y - b.min.y);
        const float e2 = std::fabs(b.max.z - b.min.z);
        extentSum += static_cast<double>(std::max(e0, std::max(e1, e2)));
        min0[0] = std::min(min0[0], b.min.x); max0[0] = std::max(max0[0], b.max.x);
        min0[1] = std::min(min0[1], b.min.y); max0[1] = std::max(max0[1], b.max.y);
        min0[2] = std::min(min0[2], b.min.z); max0[2] = std::max(max0[2], b.max.z);
    }
    float cellSize = static_cast<float>(extentSum / static_cast<double>(objects.size()));
    if (!(cellSize > kMinCellSize)) {
        cellSize = kMinCellSize;
    }

    // topology::infinite: world_size is only the cell-coordinate origin
    // offset (no clamping), so an Update that moves a box outside the build
    // scene still lands in a cell whose box actually contains it — a clamped
    // (bounded) topology would break the padded-cell parity proof. The extent
    // padding keeps cell coordinates small for typical scenes, and the 4x
    // cellSize floor keeps world_size > 0 with resolution >= 1 even when the
    // scene is a single point (validate_config() requirements).
    ::spatial::grid_config<3, float> config;
    config.cell_size = { cellSize, cellSize, cellSize };
    for (int d = 0; d < 3; ++d) {
        const float extent = std::max(max0[d] - min0[d], 0.0f);
        config.world_size[static_cast<std::size_t>(d)] = extent + 4.0f * cellSize;
    }
    config.topology_type = ::spatial::topology::infinite;

    auto st = std::make_shared<detail::UniformGridState>(config);
    st->boxes.assign(objects.begin(), objects.end());
    st->grid.rebuild(st->boxes); // one cell per id, keyed on the box centre
    st->tested.assign(st->boxes.size(), 0u);
    st->visible.assign(st->boxes.size(), 0u);
    for (std::size_t i = 0; i < st->boxes.size(); ++i) {
        const BoundingBox& b = st->boxes[i];
        st->maxHalf[0] = std::max(st->maxHalf[0], 0.5f * std::fabs(b.max.x - b.min.x));
        st->maxHalf[1] = std::max(st->maxHalf[1], 0.5f * std::fabs(b.max.y - b.min.y));
        st->maxHalf[2] = std::max(st->maxHalf[2], 0.5f * std::fabs(b.max.z - b.min.z));
    }
    state_ = std::move(st);
}

void UniformGridIndex::Update(std::size_t id, const BoundingBox& bounds) {
    // Out-of-range ids are ignored, never an insert: the index models a fixed
    // object set built by Build() (suite contract, T7).
    if (!state_ || id >= state_->boxes.size()) {
        return;
    }
    detail::UniformGridState& st = *state_;
    st.boxes[id] = bounds;

    // Keep the padded-cell filter complete: maxHalf may only grow, so it
    // always over-estimates every CURRENT box's half-extent (a box that
    // shrinks stays covered by the old, larger value).
    st.maxHalf[0] = std::max(st.maxHalf[0], 0.5f * std::fabs(bounds.max.x - bounds.min.x));
    st.maxHalf[1] = std::max(st.maxHalf[1], 0.5f * std::fabs(bounds.max.y - bounds.min.y));
    st.maxHalf[2] = std::max(st.maxHalf[2], 0.5f * std::fabs(bounds.max.z - bounds.min.z));

    // Refit (documented in Name()): incremental cell re-place, O(ids in old
    // cell); may allocate for a new cell or a rehash — permitted for Update,
    // Query never touches the structure (todo `update-semantics`).
    st.grid.update_one(id, bounds);
}

void UniformGridIndex::Query(const Frustum& frustum,
                             std::vector<std::size_t>& visibleOutput) const {
    // Replace semantics: the caller reuses one output vector across queries
    // and clear() keeps its capacity (suite contract, T4).
    visibleOutput.clear();
    if (!state_) {
        return;
    }
    detail::UniformGridState& st = *state_;

    // Fresh generation: stamps from older queries stop matching, which is the
    // dedupe/emit gate (todo L416). Wrapping to 0 re-clears the stamp array —
    // std::fill, no allocation.
    std::uint32_t gen = ++st.gen;
    if (gen == 0) {
        std::fill(st.tested.begin(), st.tested.end(), 0u);
        gen = ++st.gen;
    }

    const auto& config = st.grid.config();
    // Walk every OCCUPIED cell (a sparse hash has no range query — see the
    // header note) and keep the ones the shared p-vertex test accepts, padded
    // by maxHalf + one cell so every cell holding part of a visible box is
    // provably kept. cell_contents() is a borrowed view: no allocation.
    for (const auto& entry : st.grid.cell_contents()) {
        const auto& cell = entry.first;
        BoundingBox probe;
        probe.min.x = static_cast<float>(cell[0]) * config.cell_size[0] - 0.5f * config.world_size[0];
        probe.min.y = static_cast<float>(cell[1]) * config.cell_size[1] - 0.5f * config.world_size[1];
        probe.min.z = static_cast<float>(cell[2]) * config.cell_size[2] - 0.5f * config.world_size[2];
        probe.max.x = probe.min.x + config.cell_size[0];
        probe.max.y = probe.min.y + config.cell_size[1];
        probe.max.z = probe.min.z + config.cell_size[2];
        probe.min.x -= st.maxHalf[0] + config.cell_size[0];
        probe.min.y -= st.maxHalf[1] + config.cell_size[1];
        probe.min.z -= st.maxHalf[2] + config.cell_size[2];
        probe.max.x += st.maxHalf[0] + config.cell_size[0];
        probe.max.y += st.maxHalf[1] + config.cell_size[1];
        probe.max.z += st.maxHalf[2] + config.cell_size[2];
        if (!frustum.Intersects(probe)) {
            continue;
        }

        for (const std::size_t id : entry.second) {
            if (st.tested[id] == gen) {
                continue; // generation-stamp dedupe: no std::set, no repeats
            }
            st.tested[id] = gen;
            st.visible[id] = frustum.Intersects(st.boxes[id]) ? 1u : 0u;
        }
    }

    // Ascending emit, gated on the current generation: ids whose cell was
    // rejected keep an old stamp and stay invisible, so the output equals the
    // oracle set in ascending order with no sort and no dependence on the
    // unordered_map iteration order (determinism: only this sweep feeds the
    // output).
    for (std::size_t id = 0; id < st.boxes.size(); ++id) {
        if (st.tested[id] == gen && st.visible[id] != 0u) {
            visibleOutput.push_back(id);
        }
    }
}

std::size_t UniformGridIndex::MemoryUsage() const {
    return state_ ? state_->Bytes() : 0u;
}

const char* UniformGridIndex::Name() const noexcept {
    return kUniformGridName;
}

} // namespace nosp::spatial
