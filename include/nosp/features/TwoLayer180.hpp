// Winner 180 (two-layer onion cache: an answer now, and a prefetch for the zone the camera is about to enter) as a
// host rule for feature 149's mode TwoLayer180 (GpuVisibility149.hpp). Pure C++: no raylib, no GL, no allocation per
// frame after Reset. See TwoLayer180.cpp for the rule, its winner files and what was copied.
//
// Per camera frame the rule answers four things: which stored list draws the frame (layer 1: winner 160's V2 zone test,
// with one stored anchor), whether layer 1 must run the network (a miss, for an anchor that may be ahead of the camera),
// which spare lists layer 2 prefetches (up to `chain` anchors ahead of the zone edge, one network run each), and whether
// the frame was served by a spare list (a promotion). All network runs of a frame are listed in Frame::runs; the GPU
// runs them in ONE lean pass (the vertex-stage form of winner 180's network pass).
#pragma once

#include <cstdint>
#include <memory>

namespace nosp::features::twolayer180 {

/// A point in the mesh's world frame (the same layout as the feature's float vectors).
struct Vec3f {
    float x = 0.0f, y = 0.0f, z = 0.0f;
};

/// Lists the rule may hold: the layer-1 anchors (K) plus `chain` spare lists, all in physical list indices.
inline constexpr std::uint32_t kMaxChain = 4;
/// Network runs one frame may issue: layer 1's miss and one per spare list (winner 180's cap, 1 + chain).
inline constexpr std::uint32_t kMaxRuns = 1 + kMaxChain;

/// The rule's settings. The defaults are winner 180's gated arm `two160` (the improved rule, graduated 2026-11-25).
struct Config {
    float zoneDeg = 2.0f;            ///< layer 1's zone (winner 160's V2 setting: one anchor, 2 degrees)
    float shellsPerOctave = 2.0f;    ///< distance shells per octave (both layers)
    std::uint32_t anchors = 1;       ///< layer 1 stored anchors (K; the V2 setting is 1, ring store)
    std::uint32_t chain = 2;         ///< spare lists = most prefetch runs per frame (0 = layer 2 off, 1 .. kMaxChain)
    std::uint32_t lead = 2;          ///< L: prefetch when the zone edge is at most this many frames away
    double share = 0.25;             ///< confidence: the last two steps agree within this share
    double margin = 0.10;            ///< the anchor sits this share of half a zone inside the new zone
    bool useAccel = true;            ///< the march uses the angular acceleration
    bool keepRetired = true;         ///< a list replaced by a promoted prefetch stays usable in a spare list
    std::uint32_t window = 64;       ///< switch-off: finished prefetches looked at
    std::uint32_t minOutcomes = 8;   ///< switch-off: needs at least this many finished prefetches
    std::uint32_t sleepFrames = 64;  ///< switch-off: frames layer 2 sleeps (its misses are then winner 160's V2 misses)
    bool missAhead = true;           ///< a confident miss computes the ahead-centred anchor
    int wideSteps = 1;               ///< a new anchor's zone holds at least this many steps (0: never widened)
    double zoneMaxDeg = 4.0;         ///< a widened zone never exceeds this (winner 165's zone)
    std::uint32_t chainFrames = 8;   ///< zones after the next one are prefetched at most lead + this many frames ahead
    bool sameFrame = true;           ///< layer 2 may run in a frame where layer 1 ran the network
    bool retireMiss = true;          ///< a miss keeps the list it replaces, in a spare list with no pending prefetch
};

/// The setting the app runs (winner 180's gated arm two160; the layer-1 zone is winner 160's V2 setting).
[[nodiscard]] Config GatedConfig() noexcept;

/// One network run of a frame: the eye the network is evaluated at and the physical list it fills.
struct Run {
    Vec3f eye;
    std::uint32_t list = 0;
};

/// What one camera frame decided.
struct Frame {
    std::uint32_t drawList = 0;       ///< the list the frame draws (its serving anchor's list)
    Vec3f servingEye;                 ///< the eye of the anchor that serves the frame
    float servingZoneDeg = 0.0f;      ///< that anchor's zone
    bool layer1 = false;              ///< layer 1 missed: runs[0] is its network run (into drawList)
    bool spareHit = false;            ///< a spare list served the frame (promoted into layer 1)
    bool retiredHit = false;          ///< ... and it was a list layer 1 had given up, not a prefetch
    bool asleep = false;              ///< layer 2 is switched off at this frame
    std::uint32_t comparisons = 0;    ///< zone tests of the frame (host work)
    std::uint32_t runCount = 0;       ///< runs[0 .. runCount): layer 1's run (if any), then the prefetches, one pass
    Run runs[kMaxRuns];

    [[nodiscard]] std::uint32_t Prefetches() const noexcept { return runCount - (layer1 ? 1u : 0u); }
};

/// Totals since the last Reset (one camera path, or one new view).
struct Counts {
    std::uint64_t layer1Runs = 0;       ///< layer-1 misses (network runs in the frame's own list)
    std::uint64_t prefetchRuns = 0;     ///< layer-2 prefetches started (each one network run)
    std::uint64_t promotions = 0;       ///< frames served by a spare list
    std::uint64_t retiredHits = 0;      ///< ... of which the list was a retired anchor, not a prefetch
    std::uint64_t prefetchUsed = 0;     ///< prefetches that went on to serve a frame
    std::uint64_t prefetchWasted = 0;   ///< prefetches overwritten before they served a frame
    std::uint64_t sleeps = 0;           ///< times the switch-off put layer 2 to sleep
};

namespace detail {
struct RuleState; // the lists and the history of one view (TwoLayer180.cpp)
}

/// The rule's host state. Reset at the start of every view (and on a camera jump, a mode or mesh switch).
class Rule {
public:
    Rule();
    ~Rule();
    Rule(const Rule&) = delete;
    Rule& operator=(const Rule&) = delete;

    /// Starts a view with \p cfg. Out-of-range settings are clamped to the rule's limits (see TwoLayer180.cpp).
    void Reset(const Config& cfg);

    /// One camera frame. \p eye is the camera, \p rig the rig centre of the mesh; \p idx counts the frames since Reset.
    [[nodiscard]] Frame Step(const Vec3f& eye, const Vec3f& rig, std::uint32_t idx);

    /// Layer 2 sleeps at decision index \p idx (the switch-off has fired and the sleep has not run out).
    [[nodiscard]] bool Asleep(std::uint32_t idx) const noexcept;

    [[nodiscard]] const Config& Settings() const noexcept;
    [[nodiscard]] const Counts& Totals() const noexcept;

private:
    std::unique_ptr<detail::RuleState> impl_;
};

/// The validity ball of layer 1 and of V2: idea 149's InsideBall in float (the same operations, in the same order).
[[nodiscard]] bool InsideBallF(const Vec3f& eye, const Vec3f& stored, const Vec3f& rig, float zoneDeg,
                               float shellsPerOctave) noexcept;

} // namespace nosp::features::twolayer180
