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
//
// Mode Arc2 (2026-11-25, python: TwoLayerCache._step2) is the improved rule: centred anchors, the ahead-centred miss,
// a zone widened just enough at speed, up to `chain` spare lists (K + chain physical lists; sp[i].phys), layer 2 in a
// frame where layer 1 ran. Mode Arc is the first rule, unchanged (the arm two160_v1).
//
// Every step function takes a probe (a type with Lap(int)); the default NoProbe compiles to nothing. The tool's
// breakdown mode passes a probe that reads the time-stamp counter, so the timed arms carry no measuring code.
#pragma once

#include "x149_math.hpp"
#include "x180_predict.hpp"

#include <cstdint>
#include <vector>

namespace nosp::x180 {

enum class Mode { Off, Arc, Pf158, Arc2 };

inline constexpr std::uint32_t kMaxChain = 4;
inline constexpr double kWideSlack = 1.001;  // a widened zone holds its steps with this much room (rounding)

/// The parts of one host decision a probe can tell apart.
enum ProbeLap : int { kLapZone = 0, kLapPromote = 1, kLapPredict = 2, kLapCount = 3 };
struct NoProbe {
    void Lap(int) {}
};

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
    // mode Arc2 only
    bool missAhead = false;           // a confident miss computes the ahead-centred anchor
    int wideSteps = 0;                // 0: never widen; n: a new anchor's zone holds at least n steps
    double zoneMaxDeg = 4.0;          // a widened zone never exceeds this
    std::uint32_t chain = 1;          // spare lists = most prefetch runs per frame (1 .. kMaxChain)
    int chainFrames = 8;              // zones after the next one: at most lead + this many frames ahead
    bool sameFrame = false;           // layer 2 may run in a frame where layer 1 ran
    bool retireMiss = false;          // a miss keeps the list it replaces (in a spare with no pending prefetch)
    [[nodiscard]] std::uint32_t Spares() const { return mode == Mode::Arc2 ? chain : 1u; }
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
    // the anchor layer 1's run is computed for (the camera, or mode Arc2's ahead-centred anchor), and every prefetch
    // of the frame (prefetchList / prefetchEye above repeat the first)
    D3 runEye;
    std::uint32_t started = 0;
    std::uint32_t pfList[kMaxChain] = {};
    D3 pfEye[kMaxChain];
};

/// One spare list of mode Arc2 (python: the dicts of TwoLayerCache.sp).
struct Spare {
    bool full = false, retired = false;
    D3 eye;
    nosp::x149::V3 eyeF;
    double zone = 0;
    std::uint32_t ready = 0, phys = 0;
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
    // mode Arc2: each anchor's own zone, its direction and log2 distance (kept from the store), the spare lists, and
    // the angular velocity of the last two steps (kept from frame to frame: the same values MotionOf would compute)
    std::vector<double> zone;
    std::vector<DirLog> anchorDl;
    Spare sp[kMaxChain];
    D3 wCur, wPrev;

    void Reset(const TwoCfg& cfg) {
        zone.assign(cfg.K, 0.0);
        anchorDl.assign(cfg.K, DirLog{});
        for (std::uint32_t i = 0; i < kMaxChain; ++i) {
            sp[i] = Spare{};
            sp[i].phys = cfg.K + i;
        }
        wCur = wPrev = D3{};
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
template <class PR>
inline StepOut TwoStep(TwoState& s, const TwoCfg& cfg, nosp::x149::V3 eye, nosp::x149::V3 rig, const nosp::x149::ZoneParams& zone,
                       std::uint32_t idx, PR& pr) {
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
    bool spareInside = false;
    if (slot < 0 && s.spare && s.spareLeft == 0 && idx >= s.spareReady) {
        ++o.comparisons;
        spareInside = InsideBall(eye, s.spareEyeF, rig, zone);
    }
    pr.Lap(kLapZone);
    if (spareInside) {
        {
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
    o.runEye = e;
    pr.Lap(kLapPromote);
    struct Done {   // whatever follows is the predictor's time
        PR& p;
        ~Done() { p.Lap(kLapPredict); }
    } done{ pr };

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
    o.started = 1;
    o.pfList[0] = s.sparePhys;
    o.pfEye[0] = anchor;
    return o;
}

/// The zone of a NEW anchor for a camera turning wn radians per frame (python: _zone_for).
inline double ZoneFor(const TwoCfg& cfg, double baseDeg, double wn) {
    if (cfg.wideSteps <= 0) return baseDeg;
    const double need = static_cast<double>(cfg.wideSteps) * (wn * kDegPerRad) / (1.0 - cfg.margin) * kWideSlack;
    return std::min(cfg.zoneMaxDeg, std::max(baseDeg, need));
}

/// One camera frame of mode Arc2 (python: TwoLayerCache._step2), decision for decision.
template <class PR>
inline StepOut TwoStep2(TwoState& s, const TwoCfg& cfg, nosp::x149::V3 eye, nosp::x149::V3 rig, const nosp::x149::ZoneParams& zone,
                        std::uint32_t idx, PR& pr) {
    using nosp::x149::InsideBall;
    using nosp::x149::ZoneParams;
    StepOut o;
    const D3 e = ToD(eye), rigD = ToD(rig);
    const double baseDeg = double(zone.zoneDeg), shells = double(zone.shellsPerOctave);
    if (s.histCount == 3) {
        s.hist[0] = s.hist[1];
        s.hist[1] = s.hist[2];
    } else {
        ++s.histCount;
    }
    s.hist[s.histCount - 1] = DirLogDist(e, rigD);
    // the angular velocity of the newest step, kept: next frame it is the older one (MotionOf's two rotation vectors)
    s.wPrev = s.wCur;
    if (s.histCount >= 2) s.wCur = RotationVector(s.hist[s.histCount - 2].d, s.hist[s.histCount - 1].d);

    // layer 1: the winners' lookup, slot order, each anchor with its own zone
    int slot = -1;
    for (std::uint32_t k = 0; k < cfg.K; ++k) {
        if (s.full[k] == 0) continue;
        ++o.comparisons;
        if (InsideBall(eye, s.eyeF[k], rig, ZoneParams{ static_cast<float>(s.zone[k]), zone.shellsPerOctave })) {
            slot = static_cast<int>(k);
            break;
        }
    }
    int hitSpare = -1;
    if (slot < 0) {
        for (std::uint32_t i = 0; i < cfg.chain; ++i) {
            const Spare& sp = s.sp[i];
            if (!sp.full || idx < sp.ready) continue;
            ++o.comparisons;
            if (InsideBall(eye, sp.eyeF, rig, ZoneParams{ static_cast<float>(sp.zone), zone.shellsPerOctave })) {
                hitSpare = static_cast<int>(i);
                break;
            }
        }
    }
    pr.Lap(kLapZone);
    if (hitSpare >= 0) {
        // promotion: the spare takes the slot the winners' store would have filled; the lists swap roles
        Spare& sp = s.sp[hitSpare];
        const std::uint32_t k = TwoSlotForStore(s, cfg);
        const bool hadOld = s.full[k] != 0, wasRetired = sp.retired;
        const D3 oldEye = s.eye[k];
        const double oldZone = s.zone[k];
        const std::uint32_t oldPhys = s.phys[k];
        TwoPut(s, k, sp.eye, idx);
        s.zone[k] = sp.zone;
        s.anchorDl[k] = DirLogDist(sp.eye, rigD);
        s.phys[k] = sp.phys;
        sp.phys = oldPhys;
        sp.full = cfg.keepRetired && hadOld;
        sp.retired = sp.full;
        sp.ready = 0;
        if (sp.full) {
            sp.eye = oldEye;
            sp.eyeF = ToF(oldEye);
            sp.zone = oldZone;
        }
        slot = static_cast<int>(k);
        o.spareHit = true;
        o.retiredHit = wasRetired;
        if (!wasRetired) TwoOutcome(s, cfg, true, idx);
    }
    pr.Lap(kLapPromote);
    // the motion of the last three eyes; none while layer 2 sleeps, or without a confident motion
    Motion m;
    bool haveMotion = false;
    if (s.histCount == 3 && idx >= s.sleepUntil) {
        const DirLog& p0 = s.hist[0];
        const DirLog& p1 = s.hist[1];
        const DirLog& p2 = s.hist[2];
        m.w = s.wCur;
        m.a = Sub(m.w, s.wPrev);
        const double n2 = Norm(m.w);
        m.vl = p2.l - p1.l;
        const double vl1 = p1.l - p0.l;
        const bool moving = n2 >= kMinSpeedRad || std::fabs(m.vl) >= kMinSpeedLog;
        m.confident = moving && Norm(m.a) <= cfg.share * n2 + kMinSpeedRad &&
                      std::fabs(m.vl - vl1) <= cfg.share * std::fabs(m.vl) + kRadialSlack;
        m.d = p2.d;
        m.l = p2.l;
        haveMotion = m.confident;
    }
    pr.Lap(kLapPredict);
    if (slot < 0) {
        D3 anchor = e;
        double z = baseDeg;
        if (haveMotion && cfg.missAhead) {
            const D3 w = cfg.useAccel ? Add(m.w, m.a) : m.w;
            const double zz = ZoneFor(cfg, baseDeg, Norm(w));
            D3 a2;
            if (AnchorCentred(m.d, m.l, w, m.vl, rigD, zz, shells, cfg.margin, a2)) {
                anchor = a2;
                z = zz;
            }
        }
        const std::uint32_t k = TwoSlotForStore(s, cfg);
        if (cfg.retireMiss && s.full[k] != 0) {
            // the miss writes a spare list that holds no pending prefetch; the list it replaces stays usable there
            int at = -1;
            for (std::uint32_t i = 0; i < cfg.chain && at < 0; ++i)
                if (!s.sp[i].full) at = static_cast<int>(i);
            for (std::uint32_t i = 0; i < cfg.chain && at < 0; ++i)
                if (s.sp[i].retired) at = static_cast<int>(i);
            if (at >= 0) {
                Spare& sp = s.sp[at];
                sp.full = sp.retired = true;
                sp.eye = s.eye[k];
                sp.eyeF = s.eyeF[k];
                sp.zone = s.zone[k];
                sp.ready = 0;
                std::swap(sp.phys, s.phys[k]);
            }
        }
        TwoPut(s, k, anchor, idx);
        s.zone[k] = z;
        s.anchorDl[k] = DirLogDist(anchor, rigD);
        slot = static_cast<int>(k);
        o.run = true;
        o.runEye = anchor;
    } else if (!o.spareHit) {
        s.used[static_cast<std::size_t>(slot)] = ++s.clock;
    }
    o.slot = static_cast<std::uint32_t>(slot);
    o.drawList = s.phys[o.slot];
    pr.Lap(kLapPromote);
    struct Done {   // whatever follows is the predictor's time
        PR& p;
        ~Done() { p.Lap(kLapPredict); }
    } done{ pr };

    // layer 2: at most `chain` runs per frame; in a frame where layer 1 ran only with sameFrame
    if (!haveMotion || (o.run && !cfg.sameFrame)) return o;
    D3 curEye = s.eye[o.slot];
    double curZone = s.zone[o.slot];
    DirLog cur = s.anchorDl[o.slot];
    D3 d = m.d, w = m.w;
    double l = m.l;
    // A sure "no": the camera cannot reach the zone edge within `lead` frames (each step turns by |w|, growing by at
    // most |a| per step). The march below would find the same, so skipping it changes no decision.
    {
        const double c = std::min(1.0, std::max(-1.0, Dot(d, cur.d)));
        const double la = static_cast<double>(cfg.lead);
        const double travel = la * Norm(w) + (cfg.useAccel ? 0.5 * la * (la + 1.0) * Norm(m.a) : 0.0);
        if ((std::acos(c) + travel) * 1.01 + 1.0e-9 < 0.5 * (curZone * kRadPerDeg) &&
            (std::fabs(l - cur.l) + la * std::fabs(m.vl)) * 1.01 + 1.0e-9 < 0.5 / shells) {
            return o;
        }
    }
    int j = 0;
    bool fresh[kMaxChain] = {};
    for (std::uint32_t depth = 0; depth < cfg.chain; ++depth) {
        const int limit = depth == 0 ? cfg.lead : cfg.lead + cfg.chainFrames;
        if (depth > 0) cur = DirLogDist(curEye, rigD);
        bool found = false;
        D3 nd = d;
        double nl = l;
        while (j < limit) {
            ++j;
            if (cfg.useAccel && depth == 0) w = Add(w, m.a);
            nd = Rotate(d, w);
            nl = l + m.vl;
            if (!InsideZone(nd, nl, cur.d, cur.l, curZone, shells)) {
                found = true;
                break;
            }
            d = nd;
            l = nl;
        }
        if (!found) break;
        const D3 firstOut = EyeAt(nd, nl, rigD);
        bool covered = false;
        D3 covEye;
        double covZone = 0;
        for (std::uint32_t k = 0; k < cfg.K && !covered; ++k) {
            if (s.full[k] == 0) continue;
            ++o.comparisons;
            if (InsideBall64(firstOut, s.eye[k], rigD, s.zone[k], shells)) {
                covered = true;
                covEye = s.eye[k];
                covZone = s.zone[k];
            }
        }
        for (std::uint32_t i = 0; i < cfg.chain && !covered; ++i) {
            const Spare& sp = s.sp[i];
            if (!sp.full) continue;
            ++o.comparisons;
            if (InsideBall64(firstOut, sp.eye, rigD, sp.zone, shells)) {
                covered = true;
                covEye = sp.eye;
                covZone = sp.zone;
            }
        }
        if (!covered) {
            const double z = ZoneFor(cfg, baseDeg, Norm(w));
            D3 anchor;
            if (!AnchorCentred(nd, nl, w, m.vl, rigD, z, shells, cfg.margin, anchor)) break;
            // the spare list to write: an empty one, else a retired one, else the first pending prefetch (wasted)
            int at = -1;
            for (std::uint32_t i = 0; i < cfg.chain && at < 0; ++i)
                if (!s.sp[i].full) at = static_cast<int>(i);
            for (std::uint32_t i = 0; i < cfg.chain && at < 0; ++i)
                if (s.sp[i].retired && !fresh[i]) at = static_cast<int>(i);
            for (std::uint32_t i = 0; i < cfg.chain && at < 0; ++i)
                if (!fresh[i]) at = static_cast<int>(i);
            if (at < 0) break;
            Spare& sp = s.sp[at];
            if (sp.full && !sp.retired) {
                TwoOutcome(s, cfg, false, idx);  // the old prefetch was never used
                if (idx < s.sleepUntil) {        // that put layer 2 to sleep
                    sp.full = sp.retired = false;
                    break;
                }
            }
            sp.full = true;
            sp.retired = false;
            sp.eye = anchor;
            sp.eyeF = ToF(anchor);
            sp.zone = z;
            sp.ready = idx + 1;
            fresh[at] = true;
            ++s.issued;
            o.pfList[o.started] = sp.phys;
            o.pfEye[o.started] = anchor;
            ++o.started;
            covEye = anchor;
            covZone = z;
        }
        if (o.started == 0 && !o.run) break;  // further zones only in a frame that already runs the network
        curEye = covEye;
        curZone = covZone;
        d = nd;
        l = nl;
    }
    if (o.started > 0) {
        o.prefetchStarted = o.prefetchWork = true;
        o.prefetchList = o.pfList[0];
        o.prefetchEye = o.pfEye[0];
    }
    return o;
}

/// One camera frame of any mode.
template <class PR>
inline StepOut TwoStepAny(TwoState& s, const TwoCfg& cfg, nosp::x149::V3 eye, nosp::x149::V3 rig, const nosp::x149::ZoneParams& zone,
                          std::uint32_t idx, PR& pr) {
    return cfg.mode == Mode::Arc2 ? TwoStep2(s, cfg, eye, rig, zone, idx, pr) : TwoStep(s, cfg, eye, rig, zone, idx, pr);
}
inline StepOut TwoStepAny(TwoState& s, const TwoCfg& cfg, nosp::x149::V3 eye, nosp::x149::V3 rig, const nosp::x149::ZoneParams& zone,
                          std::uint32_t idx) {
    NoProbe none;
    return TwoStepAny(s, cfg, eye, rig, zone, idx, none);
}

} // namespace nosp::x180
