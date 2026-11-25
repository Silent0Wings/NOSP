// Idea 180: the two-layer onion cache, host side (no GL). Header only.
// Mirrors scripts/two_layer_rule.py decision for decision; nosp_x180_rule_check prints these decisions so the tests
// can compare them with the Python rule without a GPU.
//
// Layer 1 is the winners' store (idea 165's OnionState, linear search, one layer): K anchors, the first empty slot,
// else the ring pointer or the least recently used slot; the zone test is idea 149's InsideBall (float).
// Layer 2 owns ONE spare list. A prefetch writes the list of an anchor ahead of the zone edge into it; the frame that
// leaves the old zone finds it by the same zone test and promotes it into the winners' store. The list it replaces
// stays usable in the spare (a retired anchor) until the next prefetch overwrites it.
//
// Physical lists: K + 1 on the GPU. phys[slot] is the list of a stored anchor; sparePhys is the spare's list.
#pragma once

#include "x149_math.hpp"
#include "x180_predict.hpp"

#include <cstdint>
#include <vector>

namespace nosp::x180 {

enum class Mode { Off, Arc, Pf158 };

struct TwoCfg {
    std::uint32_t K = 1;              // layer 1 anchors (1 = winner 160's setting)
    bool lru = false;                 // layer 1 store: false ring, true least recently used
    Mode mode = Mode::Off;            // layer 2
    int lead = 2;                     // L: prefetch when the edge is at most this many frames away
    int split = 1;                    // C: frames one prefetch run is spread over (part ranges)
    double share = 0.25;              // confidence: the last two steps agree within this share
    double margin = 0.10;             // the edge crossing sits this share of half a zone inside the new zone
    bool useAccel = true;             // the march uses the angular acceleration
    bool keepRetired = true;          // an anchor replaced by a promoted prefetch stays usable in the spare
    int ahead158 = 3;                 // mode Pf158: steps ahead
    std::uint32_t window = 64;        // switch-off: finished prefetches looked at
    std::uint32_t minOutcomes = 8;    // switch-off: needs at least this many
    std::uint32_t sleepFrames = 64;   // switch-off: frames layer 2 stays quiet
};

/// What one frame decided. Lists are physical list indices (0 .. K).
struct StepOut {
    std::uint32_t slot = 0;          // the stored anchor that serves the frame
    std::uint32_t drawList = 0;      // its list
    bool run = false;                // layer 1 runs the network into drawList, at the camera
    bool spareHit = false;           // the spare served the frame (promoted)
    bool retiredHit = false;         // ... and it was a retired anchor, not a prefetch
    bool prefetchStarted = false;    // a prefetch starts in this frame
    bool prefetchWork = false;       // layer 2 runs one part range of the network into prefetchList this frame
    std::uint32_t prefetchList = 0;
    std::uint32_t chunk = 0;         // which of the `split` part ranges (0 = the first: the list is reset)
    D3 prefetchEye;                  // the anchor the prefetch is computed for
    std::uint32_t comparisons = 0;   // zone tests of the frame
};

struct TwoState {
    // layer 1 (python: eye, frame, used, ring_next, clock)
    std::vector<D3> eye;
    std::vector<nosp::x149::V3> eyeF;  // the same anchors in float, as InsideBall reads them
    std::vector<std::uint8_t> full;
    std::vector<std::uint32_t> frame, used, phys;
    std::uint32_t ringNext = 0, clock = 0, decisions = 0;
    // layer 2
    bool spare = false, spareRetired = false;
    D3 spareEye;
    nosp::x149::V3 spareEyeF;
    std::uint32_t spareReady = 0, spareLeft = 0, sparePhys = 0;
    DirLog hist[3];                    // the last three eyes as (direction, log2 distance), oldest first
    D3 histEye[3];
    std::uint32_t histCount = 0;
    std::vector<std::uint8_t> outcomes;  // ring of the last `window` finished prefetches (1 used, 0 wasted)
    std::uint32_t outcomeCount = 0, outcomeNext = 0;
    std::uint32_t sleepUntil = 0;
    // totals since the reset
    std::uint32_t issued = 0, usedPf = 0, wasted = 0, sleeps = 0;

    void Reset(const TwoCfg& cfg) {
        eye.assign(cfg.K, D3{});
        eyeF.assign(cfg.K, nosp::x149::V3{});
        full.assign(cfg.K, 0);
        frame.assign(cfg.K, 0);
        used.assign(cfg.K, 0);
        phys.resize(cfg.K);
        for (std::uint32_t k = 0; k < cfg.K; ++k) phys[k] = k;
        ringNext = clock = decisions = 0;
        spare = spareRetired = false;
        spareReady = spareLeft = 0;
        sparePhys = cfg.K;
        histCount = 0;
        outcomes.assign(cfg.window, 0);
        outcomeCount = outcomeNext = 0;
        sleepUntil = 0;
        issued = usedPf = wasted = sleeps = 0;
    }
};

inline nosp::x149::V3 ToF(D3 e) { return { static_cast<float>(e.x), static_cast<float>(e.y), static_cast<float>(e.z) }; }
inline D3 ToD(nosp::x149::V3 e) { return { double(e.x), double(e.y), double(e.z) }; }

/// The winners' store rule (python: _slot_for_store): the first empty slot, else the ring pointer or the LRU slot.
inline std::uint32_t TwoSlotForStore(TwoState& s, const TwoCfg& cfg) {
    for (std::uint32_t k = 0; k < cfg.K; ++k)
        if (s.full[k] == 0) return k;
    if (cfg.lru) {
        std::uint32_t slot = 0;
        for (std::uint32_t k = 1; k < cfg.K; ++k)
            if (s.used[k] < s.used[slot]) slot = k;
        return slot;
    }
    const std::uint32_t slot = s.ringNext;
    s.ringNext = (s.ringNext + 1) % cfg.K;
    return slot;
}

inline void TwoPut(TwoState& s, std::uint32_t slot, D3 eye, std::uint32_t idx) {
    s.eye[slot] = eye;
    s.eyeF[slot] = ToF(eye);
    s.frame[slot] = idx;
    s.full[slot] = 1;
    s.used[slot] = ++s.clock;
}

/// A prefetch finished: used (promoted) or wasted (overwritten before any hit). Drives the switch-off.
inline void TwoOutcome(TwoState& s, const TwoCfg& cfg, bool usedIt, std::uint32_t idx) {
    if (usedIt) ++s.usedPf;
    else ++s.wasted;
    s.outcomes[s.outcomeNext] = usedIt ? 1 : 0;
    s.outcomeNext = (s.outcomeNext + 1) % cfg.window;
    if (s.outcomeCount < cfg.window) ++s.outcomeCount;
    std::uint32_t lost = 0;
    for (std::uint32_t i = 0; i < s.outcomeCount; ++i) lost += s.outcomes[i] == 0 ? 1u : 0u;
    if (s.outcomeCount >= cfg.minOutcomes && 2 * lost > s.outcomeCount) {
        s.sleepUntil = idx + 1 + cfg.sleepFrames;
        s.outcomeCount = s.outcomeNext = 0;
        ++s.sleeps;
    }
}

/// One camera frame (python: TwoLayerCache.step). \p idx is the decision index, \p eye the camera, \p rig the rig
/// centre, \p zone the zone settings (the same for both layers).
inline StepOut TwoStep(TwoState& s, const TwoCfg& cfg, nosp::x149::V3 eye, nosp::x149::V3 rig, const nosp::x149::ZoneParams& zone,
                       std::uint32_t idx) {
    using nosp::x149::InsideBall;
    StepOut o;
    const D3 e = ToD(eye), rigD = ToD(rig);
    const double zoneDeg = double(zone.zoneDeg), shells = double(zone.shellsPerOctave);
    // the history of eyes (the predictor reads the last three, this one included)
    if (s.histCount == 3) {
        s.hist[0] = s.hist[1];
        s.hist[1] = s.hist[2];
        s.histEye[0] = s.histEye[1];
        s.histEye[1] = s.histEye[2];
    } else {
        ++s.histCount;
    }
    s.hist[s.histCount - 1] = DirLogDist(e, rigD);
    s.histEye[s.histCount - 1] = e;

    // layer 1: the winners' lookup, slot order
    int slot = -1;
    for (std::uint32_t k = 0; k < cfg.K; ++k) {
        if (s.full[k] == 0) continue;
        ++o.comparisons;
        if (InsideBall(eye, s.eyeF[k], rig, zone)) {
            slot = static_cast<int>(k);
            break;
        }
    }
    if (slot < 0 && s.spare && s.spareLeft == 0 && idx >= s.spareReady) {
        ++o.comparisons;
        if (InsideBall(eye, s.spareEyeF, rig, zone)) {
            // promotion: the spare takes the slot the winners' store would have filled; the lists swap roles
            const std::uint32_t k = TwoSlotForStore(s, cfg);
            const bool hadOld = s.full[k] != 0, wasRetired = s.spareRetired;
            const D3 oldEye = s.eye[k];
            const std::uint32_t oldPhys = s.phys[k];
            TwoPut(s, k, s.spareEye, idx);
            s.phys[k] = s.sparePhys;
            s.sparePhys = oldPhys;
            s.spare = cfg.keepRetired && hadOld;
            s.spareRetired = s.spare;
            if (s.spare) {
                s.spareEye = oldEye;
                s.spareEyeF = ToF(oldEye);
            }
            slot = static_cast<int>(k);
            o.spareHit = true;
            o.retiredHit = wasRetired;
            if (!wasRetired) TwoOutcome(s, cfg, true, idx);
        }
    }
    if (slot < 0) {
        slot = static_cast<int>(TwoSlotForStore(s, cfg));
        TwoPut(s, static_cast<std::uint32_t>(slot), e, idx);
        o.run = true;
    } else if (!o.spareHit) {
        s.used[static_cast<std::size_t>(slot)] = ++s.clock;
    }
    o.slot = static_cast<std::uint32_t>(slot);
    o.drawList = s.phys[o.slot];

    // layer 2: never in a frame where layer 1 ran the network; at most one part range of one prefetch per frame
    if (cfg.mode == Mode::Off || o.run) return o;
    if (s.spareLeft > 0) {
        o.prefetchWork = true;
        o.prefetchList = s.sparePhys;
        o.chunk = static_cast<std::uint32_t>(cfg.split) - s.spareLeft;
        o.prefetchEye = s.spareEye;
        if (--s.spareLeft == 0) s.spareReady = idx + 1;
        return o;
    }
    if (idx < s.sleepUntil) return o;
    D3 anchor, mustCover;
    if (cfg.mode == Mode::Arc) {
        if (s.histCount < 3) return o;
        const Motion m = MotionOf(s.hist[0], s.hist[1], s.hist[2], cfg.share);
        if (!m.confident) return o;
        const DirLog serving = DirLogDist(s.eye[o.slot], rigD);
        ExitState ex;
        if (!FramesToEdge(m, serving.d, serving.l, zoneDeg, shells, cfg.lead, cfg.useAccel, ex)) return o;
        if (!AnchorAhead(ex, m, rigD, zoneDeg, shells, cfg.margin, anchor)) return o;
        mustCover = EyeAt(ex.pd, ex.pl, rigD);  // the first frame outside the serving zone: is it already stored?
    } else {
        if (s.histCount < 2) return o;
        const D3 p = s.histEye[s.histCount - 1], q = s.histEye[s.histCount - 2];
        const double h = static_cast<double>(cfg.ahead158);
        anchor = { p.x + h * (p.x - q.x), p.y + h * (p.y - q.y), p.z + h * (p.z - q.z) };
        mustCover = anchor;
    }
    for (std::uint32_t k = 0; k < cfg.K; ++k) {
        if (s.full[k] == 0) continue;
        ++o.comparisons;
        if (InsideBall64(mustCover, s.eye[k], rigD, zoneDeg, shells)) return o;
    }
    if (s.spare) {
        ++o.comparisons;
        if (InsideBall64(mustCover, s.spareEye, rigD, zoneDeg, shells)) return o;
        if (!s.spareRetired) TwoOutcome(s, cfg, false, idx);  // the old prefetch was never used
    }
    if (idx < s.sleepUntil) {  // the outcome above put layer 2 to sleep
        s.spare = s.spareRetired = false;
        return o;
    }
    s.spare = true;
    s.spareRetired = false;
    s.spareEye = anchor;
    s.spareEyeF = ToF(anchor);
    s.spareLeft = static_cast<std::uint32_t>(cfg.split) - 1;
    s.spareReady = s.spareLeft == 0 ? idx + 1 : 0xFFFFFFFFu;
    ++s.issued;
    o.prefetchStarted = true;
    o.prefetchWork = true;
    o.prefetchList = s.sparePhys;
    o.chunk = 0;
    o.prefetchEye = anchor;
    return o;
}

} // namespace nosp::x180
