// Uniform-grid adapter over queelius/sparse_spatial_hash —
// plan_baseline_static_partitioner.md §3-§4 (`uniform-grid-adapter`, todo L416,
// `update-semantics`, `memory-accounting`).
//
// Contract honoured here (asserted by tests/spatial/test_baseline_static_
// partitioner.cpp):
//   * Query() returns exactly the oracle's visible SET (order unspecified,
//     SpatialIndex contract) by (1) gathering candidate cells,
//     (2) exact-testing each candidate once per query through a
//     generation-stamp array (todo L416: NO std::set), and (3) emitting an id
//     at its first exact test -- no O(N) sweep, no std::sort
//     (unordered-query-production). The order follows the hash table's
//     iteration order, which is deterministic for one build and input;
//   * Query() allocates ZERO heap after Build(): the grid, the box copy and
//     the stamp array are sized in Build(), and the cell walk uses the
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
#include "nosp/spatial/PlacementBoxes.hpp"
#include "nosp/render/ScaleAwareEpsilons.hpp"
#include <atomic>
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/GridDdaTraversal.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

// Vendored header included last and under a diagnostic shield so its
// -Wall/-Wextra noise cannot leak into this TU (the CMake wiring also marks
// the include dir SYSTEM). Push/pop bounds the include only; our code below —
// and the library instantiations it triggers — compile under the normal
// warning set.
#if defined(__GNUC__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wall"
#pragma GCC diagnostic ignored "-Wextra"
#endif
#include <spatial/sparse_spatial_hash.hpp>
#if defined(__GNUC__)
#pragma GCC diagnostic pop
#endif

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

/// Build serials (per backend class) for QueryScratch validation: every Build() and
/// every structure-changing Update() takes a fresh one.
std::atomic<std::uint64_t> gBuildSerial{ 0 };

/// Update-semantics tag for T6 (name-metadata): the grid re-places a moved id
/// in its cell via the library's incremental update — a refit, not a rebuild.
constexpr const char* kUniformGridName =
    "UniformGridIndex (sparse_spatial_hash grid; refit: cell re-place on dirty update)";

/// validate_config() rejects cell/world sizes that are not > 0 by throwing,
/// and Build must stay exception-free for degenerate scenes (all-identical or
/// zero-extent boxes => mean extent 0), so the cell size is clamped in Build to
/// the scene's `degenerateBoxExtent` (scale-aware-epsilons-unwired: 1e-6 of the
/// scene's bounding-sphere radius instead of an absolute 1e-4).

} // namespace

namespace detail {

struct UniformGridState {
    using Grid = ::spatial::sparse_spatial_hash<::BoundingBox, 3, float, std::size_t, 16>;

    explicit UniformGridState(const Grid::config_type& config) : grid(config) {}

    Grid grid;                          // occupied cells -> ids (one cell per id)
    std::vector<::BoundingBox> boxes;   // id-ordered copy, exact-tested in Query
    std::vector<std::uint32_t> tested;  // per-id query generation stamp (dedupe, todo L416)
    std::vector<std::size_t> unplaced;  // ids with NaN/inf coordinates, exact-tested every query
    float maxHalf[3] = { 0.0f, 0.0f, 0.0f }; // componentwise |extent|/2 over-estimate
    std::uint32_t gen = 0;              // current query generation (0 = no query yet)
    std::uint64_t serial = 0;           // process-unique build serial (QueryScratch::build);
                                        // a heap address can be reused, a serial cannot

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
        bytes += unplaced.capacity() * sizeof(std::size_t);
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
    // Cells, extents and the padding bound come from the SANITIZED boxes
    // (PlacementBoxes.hpp): an infinite extent here made the library throw.
    std::vector<BoundingBox> placed;
    std::vector<std::size_t> unplaced;
    detail::SanitizeForPlacement(objects, placed, unplaced);
    double extentSum = 0.0;
    float min0[3] = { 1.0e30f, 1.0e30f, 1.0e30f };
    float max0[3] = { -1.0e30f, -1.0e30f, -1.0e30f };
    for (const BoundingBox& b : placed) {
        const float e0 = std::fabs(b.max.x - b.min.x);
        const float e1 = std::fabs(b.max.y - b.min.y);
        const float e2 = std::fabs(b.max.z - b.min.z);
        extentSum += static_cast<double>(std::max(e0, std::max(e1, e2)));
        min0[0] = std::min(min0[0], b.min.x); max0[0] = std::max(max0[0], b.max.x);
        min0[1] = std::min(min0[1], b.min.y); max0[1] = std::max(max0[1], b.max.y);
        min0[2] = std::min(min0[2], b.min.z); max0[2] = std::max(max0[2], b.max.z);
    }
    float cellSize = static_cast<float>(extentSum / static_cast<double>(objects.size()));
    float sceneRadius = 0.0f;
    for (int d = 0; d < 3; ++d) {
        const float half = 0.5f * std::max(max0[d] - min0[d], 0.0f);
        sceneRadius += half * half;
    }
    const float minCellSize =
        nosp::render::MakeScaleAwareEpsilons(std::sqrt(sceneRadius)).degenerateBoxExtent;
    if (!(cellSize > minCellSize)) {
        cellSize = minCellSize;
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
    st->unplaced = std::move(unplaced);
    st->grid.rebuild(placed); // one cell per id, keyed on the (sanitized) box centre
    st->tested.assign(st->boxes.size(), 0u);
    for (std::size_t i = 0; i < placed.size(); ++i) {
        const BoundingBox& b = placed[i];
        st->maxHalf[0] = std::max(st->maxHalf[0], 0.5f * std::fabs(b.max.x - b.min.x));
        st->maxHalf[1] = std::max(st->maxHalf[1], 0.5f * std::fabs(b.max.y - b.min.y));
        st->maxHalf[2] = std::max(st->maxHalf[2], 0.5f * std::fabs(b.max.z - b.min.z));
    }
    st->serial = ++gBuildSerial;
    state_ = std::move(st);
}

void UniformGridIndex::Update(std::size_t id, const BoundingBox& bounds) {
    // Out-of-range ids are ignored, never an insert: the index models a fixed
    // object set built by Build() (suite contract, T7).
    if (!state_ || id >= state_->boxes.size()) {
        return;
    }
    detail::UniformGridState& st = *state_;
    if (!detail::IsPlaceable(bounds) || !detail::IsPlaceable(st.boxes[id])) {
        // A NaN/inf box (new or old) changes the placement set and possibly
        // the grid's extent: rebuild from the sanitized boxes.
        std::vector<BoundingBox> all = st.boxes;
        all[id] = bounds;
        Build(std::span<const BoundingBox>(all.data(), all.size()));
        return;
    }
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
    st.serial = ++gBuildSerial; // the grid changed: scratches must be re-prepared
}

namespace {

/// The one cell walk both Query forms run. Reads `st` only; all writes go to
/// `tested` and `genCounter` (thread-safe-scratch-and-wrap).
void WalkGrid(const detail::UniformGridState& st, std::vector<std::uint32_t>& tested,
              std::uint32_t& genCounter, const Frustum& frustum,
              std::vector<std::size_t>& visibleOutput, bool legacy = false,
              nosp::math::FrustumQueryStats* stats = nullptr) {
    // Fresh generation: stamps from older queries stop matching, which is the
    // dedupe gate (todo L416). Wrapping to 0 re-clears the stamp array --
    // std::fill, no allocation.
    std::uint32_t gen = ++genCounter;
    if (gen == 0) {
        std::fill(tested.begin(), tested.end(), 0u);
        gen = ++genCounter;
    }

    nosp::math::FrustumProbe probeQ;
    probeQ.frustum = &frustum;
    probeQ.stats = stats;
    probeQ.legacy = legacy;

    // Unplaceable boxes (NaN / infinite coordinates) are not in the structure
    // in any useful place: exact-test them first, on every query
    // (PlacementBoxes.hpp). Stamping them BEFORE the walk is what lets a
    // fully-inside cell emit its ids untested: their grid proxy box is a
    // finite point, their real box is not, and the stamp skips them there.
    for (const std::size_t id : st.unplaced) {
        if (tested[id] == gen) continue;
        tested[id] = gen;
        if (probeQ.Visible(st.boxes[id])) visibleOutput.push_back(id);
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
        const nosp::math::FrustumClass cls = probeQ.Classify(probe);
        if (cls == nosp::math::FrustumClass::Outside) {
            continue;
        }

        if (cls == nosp::math::FrustumClass::Inside) {
            // The padded probe contains every box bucketed in this cell (the
            // parity proof above), and the probe is wholly inside the
            // frustum, so each box here passes Frustum::Intersects: emit the
            // ids with no per-box test (FrustumClassify.hpp, exactness note).
            if (stats != nullptr) ++stats->insideSubtrees;
            for (const std::size_t id : entry.second) {
                if (tested[id] == gen) continue;
                tested[id] = gen;
                visibleOutput.push_back(id);
                if (stats != nullptr) ++stats->idsWithoutTest;
            }
            continue;
        }

        for (const std::size_t id : entry.second) {
            if (tested[id] == gen) {
                continue; // generation-stamp dedupe: no std::set, no repeats
            }
            tested[id] = gen;
            // Emit on the FIRST exact test (unordered-query-production): the
            // stamp makes each id's test happen once, so the output is the
            // oracle SET with no O(N) sweep; its order follows the cell walk.
            if (probeQ.Visible(st.boxes[id])) visibleOutput.push_back(id);
        }
    }
}

} // namespace

void UniformGridIndex::Query(const Frustum& frustum,
                             std::vector<std::size_t>& visibleOutput) const {
    // Replace semantics: the caller reuses one output vector across queries
    // and clear() keeps its capacity (suite contract, T4).
    visibleOutput.clear();
    if (!state_) {
        return;
    }
    detail::UniformGridState& st = *state_;
    WalkGrid(st, st.tested, st.gen, frustum, visibleOutput);
}

void UniformGridIndex::PrepareScratch(QueryScratch& scratch) const {
    scratch.gen = 0;
    scratch.build = state_ ? state_->serial : 0;
    scratch.stack.clear(); // the grid walk needs no stack
    if (!state_) {
        scratch.tested.clear();
        return;
    }
    scratch.tested.assign(state_->boxes.size(), 0u);
}

void UniformGridIndex::Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput,
                             QueryScratch& scratch) const {
    visibleOutput.clear();
    if (!state_ || scratch.build != state_->serial ||
        scratch.tested.size() != state_->boxes.size()) {
        return; // unprepared, or prepared for another build: no stale read
    }
    WalkGrid(*state_, scratch.tested, scratch.gen, frustum, visibleOutput,
             scratch.legacyFrustumTest, scratch.countTests ? &scratch.stats : nullptr);
}

std::size_t UniformGridIndex::MemoryUsage() const {
    return state_ ? state_->Bytes() : 0u;
}

const char* UniformGridIndex::Name() const noexcept {
    return kUniformGridName;
}

void UniformGridIndex::SetQueryGenerationForTest(std::uint32_t generation) noexcept {
    if (state_) state_->gen = generation;
}

float BackendGridCellSize(const UniformGridIndex& index) noexcept {
    // Friend of UniformGridIndex (SpatialIndex.hpp): the cell size Build()
    // stored in the grid config, the same value DefaultGridCellSize replicates.
    if (!index.state_) return 0.0f;
    return index.state_->grid.config().cell_size[0];
}

} // namespace nosp::spatial
