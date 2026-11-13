#pragma once

// Idea 99 (occlusion live onion cache): the onion cache of live network answers. A cell is (shell, direction) of the
// camera around the rig centre; a stored answer is reused for a camera in the same cell whose direction lies within
// reuseAngle of the stored one. Plan: .ignore/implementation/plan_occlusion_live_onion_cache.md, section 3.2.
//
// Storage is reserved in the constructor. Cell, Find, Insert and Touch allocate nothing. The index lists themselves
// live in the tool's GPU index buffer; this class only decides which slot a camera uses.

#include "nosp/Core.hpp"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::x99 {

/// One cache cell: the shell index and the nearest Fibonacci direction of the camera about the rig centre.
struct CellKey {
    std::int32_t shell = 0;
    std::int32_t direction = 0;

    friend bool operator==(const CellKey&, const CellKey&) = default;
};

/// A unit direction in double (internal to the cache, shared with the .cpp).
struct OnionDir {
    double x = 0.0;
    double y = 0.0;
    double z = 0.0;
};

/// Fixed-size LRU cache of answers keyed by cell. Slots are a flat array, scanned linearly (512 slots: a scan of
/// 512 small structs costs less than a hash with its own bookkeeping, and needs no allocation).
class OnionCache {
public:
    /// shell = floor(log(dist / unitRadius) / log(shellRatio)); direction = nearest of cacheDirections Fibonacci
    /// directions. reuseAngleRad is the largest angle between two cameras of one cell that still share an answer.
    /// maxIndicesPerSlot is the size the tool reserves for each slot's index list; it is recorded here, not stored.
    /// Throws std::invalid_argument on a bad value (shellRatio <= 1, unitRadius <= 0, zero counts, reuse outside [0, pi]).
    OnionCache(Vector3 rigCentre, double unitRadius, double shellRatio, std::uint32_t cacheDirections,
               double reuseAngleRad, std::uint32_t slots, std::uint32_t maxIndicesPerSlot);

    /// The cell of a camera. A camera at the rig centre gets shell INT32_MIN.
    [[nodiscard]] CellKey Cell(Vector3 camera) const noexcept;

    /// The slot holding an answer for this cell whose ball (the stored camera and radius) contains this camera, or -1
    /// on a miss. The kept mesh of a ball is exact for every camera inside it (idea 79's from-region rule), so this is
    /// the reuse condition (audit S2; the reuse angle is kept only as the record of the cell spacing).
    [[nodiscard]] std::int32_t Find(CellKey key, Vector3 camera) const noexcept;

    /// Claims a slot for a miss: the first unused slot, else the least recently used one (evicted). The slot is marked
    /// used with this key and camera direction; the caller fills its index list. Returns the slot index.
    [[nodiscard]] std::int32_t Insert(CellKey key, Vector3 camera, float radius) noexcept;

    /// Marks a slot as used now (call on a hit). Out-of-range or unused slots are ignored.
    void Touch(std::int32_t slot) noexcept;

    [[nodiscard]] std::uint32_t SlotCount() const noexcept { return static_cast<std::uint32_t>(slots_.size()); }
    [[nodiscard]] std::uint32_t DirectionCount() const noexcept { return static_cast<std::uint32_t>(directions_.size()); }
    [[nodiscard]] std::uint32_t MaxIndicesPerSlot() const noexcept { return maxIndices_; }

private:
    struct Slot {
        CellKey key{};
        OnionDir dir{};
        Vector3 centre{};      ///< the camera the answer was computed for
        float radius = 0.0f;   ///< its live ball's radius
        std::uint64_t lastUse = 0;
        bool used = false;
    };

    /// unit(camera - rig); false (and \p out zeroed) when the camera is at the rig centre or not finite.
    [[nodiscard]] bool DirOf(Vector3 camera, OnionDir& out) const noexcept;

    Vector3 rig_{};
    double unit_ = 1.0;
    double logRatio_ = 1.0;
    double cosReuse_ = 1.0;
    std::uint32_t maxIndices_ = 0;
    std::uint64_t clock_ = 0;
    std::vector<OnionDir> directions_;
    std::vector<Slot> slots_;
};

/// Hand-computed check of the cache: the shell of a point at unit * shellRatio^2.5, a hit after an insert, a miss beyond
/// reuseAngle, and LRU eviction of the oldest slot with two slots. Returns true when all hold; \p err names failures.
[[nodiscard]] bool OnionSelfCheck(std::string& err);

} // namespace nosp::x99
