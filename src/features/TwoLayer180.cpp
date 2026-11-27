// Winner 180 (two-layer onion cache) as the host rule of feature 149's mode TwoLayer180. See the header for the interface.
//
// Copied from winning_ideas/180_two_layer_prefetch_onion/cpp/src/x180_two_layer.hpp (TwoStep2: mode Arc2, the improved
// rule that the gated arm two160 runs) and x180_predict.hpp (the zone predictor, double precision), decision for
// decision, and from scripts/two_layer_rule.py (_step2, the same rule in Python). The rule's parts:
//   - the predictor: the last three eyes give the direction, the angular velocity (a rotation vector) and its change,
//     and the log2-distance velocity; a motion is confident when the last two steps agree within `share`;
//   - layer 1 (winner 160's V2 setting, one anchor, 2 degrees): the zone test on each stored anchor, then the spare
//     lists (a promotion), then the miss: an ahead-centred anchor when the motion is confident (its zone widened just
//     enough, up to 4 degrees), else the camera's own eye;
//   - layer 2: up to `chain` spare lists; at most `lead` frames ahead, the first frame outside the zone and the zones
//     after it (up to lead + chainFrames frames ahead) when layer 1 ran the network; the cover test; the switch-off;
//   - the switch-off: more than half of the last `window` finished prefetches wasted (at least `minOutcomes` of them)
//     puts layer 2 to sleep for `sleepFrames`; while it sleeps the misses are the plain V2 misses (no motion is used).
// Differences, and why:
//   - the tool's time-stamp probes are left out (they time the tool only); the other arms of the tool (the first rule,
//     pf158, split prefetches, the LRU store) are not ported: the app runs the gated arm only (ring store, one anchor).
//   - the float zone test is InsideBallF (idea 149's InsideBall, the app's own V2 test), not the tool's header copy.
//   - the per-view lists are fixed arrays; nothing is allocated per frame after Reset.
#include "nosp/features/TwoLayer180.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <memory>
#include <utility>
#include <vector>

namespace nosp::features::twolayer180 {

namespace detail {

/// One layer-1 anchor: its eye (double, as the rule computes it; float for the zone test), its zone and its direction
/// and log2 distance from the rig (kept from the store, as the tool does).
struct DirLog {
    double dx = 0.0, dy = 0.0, dz = 0.0;  ///< the unit direction from the rig
    double l = 0.0;                       ///< log2 of the distance from the rig
};

struct Anchor {
    bool full = false;
    double ex = 0.0, ey = 0.0, ez = 0.0;   ///< the eye (double)
    Vec3f eyeF;                            ///< the eye (float, the zone test reads this)
    double zone = 0.0;
    DirLog dl;
    std::uint32_t phys = 0;                ///< the physical list the anchor's network run fills
};

/// One spare list of layer 2: a prefetched anchor (or a retired one, kept after a promotion).
struct Spare {
    bool full = false;
    bool retired = false;
    double ex = 0.0, ey = 0.0, ez = 0.0;
    Vec3f eyeF;
    double zone = 0.0;
    std::uint32_t ready = 0;               ///< the first decision index the spare may serve
    std::uint32_t phys = 0;
};

struct RuleState {
    Config cfg;
    std::vector<Anchor> anchors;           ///< layer 1: cfg.anchors stored lists
    std::uint32_t ringNext = 0;
    Spare sp[kMaxChain];
    DirLog hist[3];                        ///< the last three steps' directions and log distances, oldest first
    std::uint32_t histCount = 0;
    double wx[2] = { 0.0, 0.0 }, wy[2] = { 0.0, 0.0 }, wz[2] = { 0.0, 0.0 }; ///< [0] the previous step's rotation vector, [1] the newest
    std::vector<std::uint8_t> outcomes;    ///< ring of the last `window` finished prefetches (1 used, 0 wasted)
    std::uint32_t outcomeCount = 0, outcomeNext = 0;
    std::uint32_t sleepUntil = 0;
    Counts counts;
};

} // namespace detail

namespace {

constexpr double kPi = 3.141592653589793;
constexpr double kDegPerRad = 180.0 / kPi;
constexpr double kRadPerDeg = kPi / 180.0;
constexpr double kMinSpeedRad = 1.0e-7;   // below this turn per frame (radians) the camera does not turn
constexpr double kMinSpeedLog = 1.0e-5;   // below this log2-distance step per frame the distance does not change
constexpr double kRadialSlack = 2.0e-3;   // log2-distance velocities closer than this per frame always agree
constexpr double kTiny = 1.0e-15;
constexpr double kWideSlack = 1.001;      // a widened zone holds its steps with this much room (rounding)
constexpr float kPiF = 3.14159265358979f; // the float pi of idea 149's InsideBall
constexpr double kMinZone = 0.05;

struct D3 {
    double x = 0.0, y = 0.0, z = 0.0;
};

D3 Add(D3 a, D3 b) { return { a.x + b.x, a.y + b.y, a.z + b.z }; }
D3 Sub(D3 a, D3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
D3 Scale(D3 a, double s) { return { a.x * s, a.y * s, a.z * s }; }
double Dot(D3 a, D3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
D3 Cross(D3 a, D3 b) { return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; }
double Norm(D3 a) { return std::sqrt(Dot(a, a)); }
D3 ToD(const Vec3f& v) { return { double(v.x), double(v.y), double(v.z) }; }
Vec3f ToF(D3 v) { return { static_cast<float>(v.x), static_cast<float>(v.y), static_cast<float>(v.z) }; }

/// The unit direction from the rig and the log2 of the distance (the tool's DirLogDist).
detail::DirLog DirLogDist(D3 eye, D3 rig) {
    const D3 r = Sub(eye, rig);
    const double n = std::max(Norm(r), 1.0e-12);
    const D3 d = Scale(r, 1.0 / n);
    return detail::DirLog{ d.x, d.y, d.z, std::log2(n) };
}

D3 DirOf(const detail::DirLog& dl) { return { dl.dx, dl.dy, dl.dz }; }

/// The rotation vector (axis x angle, radians) of the great-circle turn that takes unit d0 to unit d1.
D3 RotationVector(D3 d0, D3 d1) {
    const D3 c = Cross(d0, d1);
    const double s = Norm(c);
    if (s < kTiny) return {};
    return Scale(c, std::atan2(s, Dot(d0, d1)) / s);
}

/// Unit d turned by the rotation vector w (Rodrigues), renormalised.
D3 Rotate(D3 d, D3 w) {
    const double ang = Norm(w);
    if (ang < kTiny) return d;
    const D3 k = Scale(w, 1.0 / ang);
    const double c = std::cos(ang), s = std::sin(ang);
    const D3 kxd = Cross(k, d);
    const double kd = Dot(k, d) * (1.0 - c);
    const D3 out{ d.x * c + kxd.x * s + k.x * kd, d.y * c + kxd.y * s + k.y * kd, d.z * c + kxd.z * s + k.z * kd };
    return Scale(out, 1.0 / Norm(out));
}

/// The validity ball on (unit direction, log2 distance), double precision (the tool's InsideZone).
bool InsideZone(D3 d, double l, D3 anchorD, double anchorL, double zoneDeg, double shells) {
    const double c = std::min(1.0, std::max(-1.0, Dot(d, anchorD)));
    return std::acos(c) * kDegPerRad <= 0.5 * zoneDeg && std::fabs(l - anchorL) <= 0.5 / shells;
}

/// The same ball on eye positions, double precision (the tool's InsideBall64; the cover test uses it).
bool InsideBall64(D3 eye, D3 stored, D3 rig, double zoneDeg, double shells) {
    const D3 a = Sub(eye, rig), b = Sub(stored, rig);
    const double la = std::max(std::sqrt(a.x * a.x + a.y * a.y + a.z * a.z), 1.0e-12);
    const double lb = std::max(std::sqrt(b.x * b.x + b.y * b.y + b.z * b.z), 1.0e-12);
    const double c = std::min(1.0, std::max(-1.0, (a.x * b.x + a.y * b.y + a.z * b.z) / (la * lb)));
    return std::acos(c) * kDegPerRad <= 0.5 * zoneDeg && std::fabs(std::log2(la / lb)) <= 0.5 / shells;
}

/// The eye at (unit direction, log2 distance) from the rig.
D3 EyeAt(D3 d, double l, D3 rig) {
    const double r = std::pow(2.0, l);
    return { rig.x + d.x * r, rig.y + d.y * r, rig.z + d.z * r };
}

/// The anchor for a camera that turns w per frame and moves vl (log2) per frame, from the frame (d0, l0) on: the zone,
/// less its margin, holds floor(T) whole steps; the anchor sits half of them ahead (the tool's AnchorCentred).
bool AnchorCentred(D3 d0, double l0, D3 w, double vl, D3 rig, double zoneDeg, double shells, double margin, D3& out) {
    const double theta2 = (1.0 - margin) * (zoneDeg * kRadPerDeg);
    const double lim2 = (1.0 - margin) / shells;
    const double wn = Norm(w);
    const double avl = std::fabs(vl);
    double T = std::numeric_limits<double>::infinity();
    if (wn >= kMinSpeedRad) T = theta2 / wn;
    if (avl >= kMinSpeedLog) T = std::min(T, lim2 / avl);
    if (T == std::numeric_limits<double>::infinity()) return false;
    const double t = 0.5 * std::floor(T);
    const D3 dc = Rotate(d0, Scale(w, t));
    const double r = std::pow(2.0, l0 + vl * t);
    out = { rig.x + dc.x * r, rig.y + dc.y * r, rig.z + dc.z * r };
    return true;
}

/// The zone of a NEW anchor for a camera turning wn radians per frame: the base zone, or just wide enough to hold
/// `wideSteps` steps (with the margin), never above zoneMaxDeg (the tool's ZoneFor).
double ZoneFor(const Config& cfg, double baseDeg, double wn) {
    if (cfg.wideSteps <= 0) return baseDeg;
    const double need = static_cast<double>(cfg.wideSteps) * (wn * kDegPerRad) / (1.0 - cfg.margin) * kWideSlack;
    return std::min(cfg.zoneMaxDeg, std::max(baseDeg, need));
}

/// The motion of the last three eyes (the tool's Arc2 motion block).
struct Motion {
    D3 d;
    double l = 0.0;
    D3 w;
    D3 a;
    double vl = 0.0;
    bool confident = false;
};

/// A sure "no": the camera cannot reach the zone edge within `lead` frames (each step turns by |w|, growing by at most
/// |a| per step). The march below would find the same, so skipping it changes no decision (the tool's check).
bool CannotReachEdge(const Config& cfg, const Motion& m, D3 d, const detail::DirLog& cur, double curZone, double l,
                     double shells) {
    const double c = std::min(1.0, std::max(-1.0, Dot(d, DirOf(cur))));
    const double la = static_cast<double>(cfg.lead);
    const double travel = la * Norm(m.w) + (cfg.useAccel ? 0.5 * la * (la + 1.0) * Norm(m.a) : 0.0);
    return (std::acos(c) + travel) * 1.01 + 1.0e-9 < 0.5 * (curZone * kRadPerDeg) &&
           (std::fabs(l - cur.l) + la * std::fabs(m.vl)) * 1.01 + 1.0e-9 < 0.5 / shells;
}

/// The layer-1 store: the first empty anchor, else the ring pointer (K anchors, the winners' rule).
std::uint32_t StoreSlot(detail::RuleState& s) {
    const std::uint32_t K = s.cfg.anchors;
    for (std::uint32_t k = 0; k < K; ++k) {
        if (!s.anchors[k].full) return k;
    }
    const std::uint32_t slot = s.ringNext;
    s.ringNext = (s.ringNext + 1) % K;
    return slot;
}

void PutAnchor(detail::Anchor& an, D3 eye, double zone, const detail::DirLog& dl) {
    an.full = true;
    an.ex = eye.x;
    an.ey = eye.y;
    an.ez = eye.z;
    an.eyeF = ToF(eye);
    an.zone = zone;
    an.dl = dl;
}

D3 AnchorEye(const detail::Anchor& an) { return { an.ex, an.ey, an.ez }; }
D3 SpareEye(const detail::Spare& sp) { return { sp.ex, sp.ey, sp.ez }; }

/// A prefetch finished: used (promoted) or wasted (overwritten before any hit). Drives the switch-off (TwoOutcome).
void Outcome(detail::RuleState& s, bool used, std::uint32_t idx) {
    const Config& cfg = s.cfg;
    if (used) ++s.counts.prefetchUsed;
    else ++s.counts.prefetchWasted;
    s.outcomes[s.outcomeNext] = used ? 1 : 0;
    s.outcomeNext = (s.outcomeNext + 1) % cfg.window;
    if (s.outcomeCount < cfg.window) ++s.outcomeCount;
    std::uint32_t lost = 0;
    for (std::uint32_t i = 0; i < s.outcomeCount; ++i) lost += s.outcomes[i] == 0 ? 1u : 0u;
    if (s.outcomeCount >= cfg.minOutcomes && 2 * lost > s.outcomeCount) {
        s.sleepUntil = idx + 1 + cfg.sleepFrames;
        s.outcomeCount = 0;
        s.outcomeNext = 0;
        ++s.counts.sleeps;
    }
}

} // namespace

// ---- public -------------------------------------------------------------------------------------------------------

Config GatedConfig() noexcept { return Config{}; }

bool InsideBallF(const Vec3f& eye, const Vec3f& stored, const Vec3f& rig, float zoneDeg, float shellsPerOctave) noexcept {
    // idea 149's InsideBall, operation for operation: the vectors from the rig, their lengths, the cosine, the angle.
    const Vec3f a{ eye.x - rig.x, eye.y - rig.y, eye.z - rig.z };
    const Vec3f b{ stored.x - rig.x, stored.y - rig.y, stored.z - rig.z };
    const float la = std::max(std::sqrt(a.x * a.x + a.y * a.y + a.z * a.z), 1.0e-12f);
    const float lb = std::max(std::sqrt(b.x * b.x + b.y * b.y + b.z * b.z), 1.0e-12f);
    const float cosang = std::clamp((a.x * b.x + a.y * b.y + a.z * b.z) / (la * lb), -1.0f, 1.0f);
    const float ang = std::acos(cosang) * 180.0f / kPiF;
    return ang <= 0.5f * zoneDeg && std::fabs(std::log2(la / lb)) <= 0.5f / shellsPerOctave;
}

Rule::Rule() : impl_(std::make_unique<detail::RuleState>()) {}

Rule::~Rule() = default;

void Rule::Reset(const Config& in) {
    detail::RuleState& s = *impl_;
    Config c = in;
    // out-of-range settings are clamped to the rule's own limits (a wrong setting never reads past a list)
    c.anchors = std::clamp<std::uint32_t>(c.anchors, 1u, 32u);
    c.chain = std::min<std::uint32_t>(c.chain, kMaxChain);
    c.lead = std::clamp<std::uint32_t>(c.lead, 1u, 64u);
    c.chainFrames = std::min<std::uint32_t>(c.chainFrames, 64u);
    c.window = std::clamp<std::uint32_t>(c.window, 1u, 256u);
    c.minOutcomes = std::clamp<std::uint32_t>(c.minOutcomes, 1u, c.window);
    if (!(c.zoneDeg >= static_cast<float>(kMinZone))) c.zoneDeg = static_cast<float>(kMinZone);
    c.zoneDeg = std::min(c.zoneDeg, 8.0f);
    if (!(c.shellsPerOctave > 0.0f)) c.shellsPerOctave = 2.0f;
    c.share = std::clamp(c.share, 0.0, 1.0);
    c.margin = std::clamp(c.margin, 0.0, 0.99);
    c.wideSteps = std::clamp(c.wideSteps, 0, 8);
    c.zoneMaxDeg = std::clamp(c.zoneMaxDeg, static_cast<double>(c.zoneDeg), 8.0);

    s.cfg = c;
    s.anchors.assign(c.anchors, detail::Anchor{});
    for (std::uint32_t k = 0; k < c.anchors; ++k) s.anchors[k].phys = k;
    s.ringNext = 0;
    for (std::uint32_t i = 0; i < kMaxChain; ++i) {
        s.sp[i] = detail::Spare{};
        s.sp[i].phys = c.anchors + i;
    }
    s.histCount = 0;
    s.wx[0] = s.wx[1] = s.wy[0] = s.wy[1] = s.wz[0] = s.wz[1] = 0.0;
    s.outcomes.assign(c.window, 0);
    s.outcomeCount = 0;
    s.outcomeNext = 0;
    s.sleepUntil = 0;
    s.counts = Counts{};
}

bool Rule::Asleep(std::uint32_t idx) const noexcept { return idx < impl_->sleepUntil; }

const Config& Rule::Settings() const noexcept { return impl_->cfg; }

const Counts& Rule::Totals() const noexcept { return impl_->counts; }

Frame Rule::Step(const Vec3f& eyeF, const Vec3f& rigF, std::uint32_t idx) {
    detail::RuleState& s = *impl_;
    const Config& cfg = s.cfg;
    Frame o;
    const D3 e = ToD(eyeF);
    const D3 rig = ToD(rigF);
    const double baseDeg = static_cast<double>(cfg.zoneDeg);
    const double shells = static_cast<double>(cfg.shellsPerOctave);
    const std::uint32_t K = cfg.anchors;

    // the eye history (the predictor reads the last three, this one included) and the newest step's rotation vector
    if (s.histCount == 3) {
        s.hist[0] = s.hist[1];
        s.hist[1] = s.hist[2];
    } else {
        ++s.histCount;
    }
    s.hist[s.histCount - 1] = DirLogDist(e, rig);
    s.wx[0] = s.wx[1];
    s.wy[0] = s.wy[1];
    s.wz[0] = s.wz[1];
    if (s.histCount >= 2) {
        const D3 w = RotationVector(DirOf(s.hist[s.histCount - 2]), DirOf(s.hist[s.histCount - 1]));
        s.wx[1] = w.x;
        s.wy[1] = w.y;
        s.wz[1] = w.z;
    }
    const D3 wCur{ s.wx[1], s.wy[1], s.wz[1] };
    const D3 wPrev{ s.wx[0], s.wy[0], s.wz[0] };

    // layer 1: the stored anchors in slot order, each with its own zone
    int slot = -1;
    for (std::uint32_t k = 0; k < K; ++k) {
        const detail::Anchor& an = s.anchors[k];
        if (!an.full) continue;
        ++o.comparisons;
        if (InsideBallF(eyeF, an.eyeF, rigF, static_cast<float>(an.zone), cfg.shellsPerOctave)) {
            slot = static_cast<int>(k);
            break;
        }
    }

    // a spare list serves the frame: it is promoted into layer 1 (the slot the store would have filled)
    int hitSpare = -1;
    if (slot < 0) {
        for (std::uint32_t i = 0; i < cfg.chain; ++i) {
            const detail::Spare& sp = s.sp[i];
            if (!sp.full || idx < sp.ready) continue;
            ++o.comparisons;
            if (InsideBallF(eyeF, sp.eyeF, rigF, static_cast<float>(sp.zone), cfg.shellsPerOctave)) {
                hitSpare = static_cast<int>(i);
                break;
            }
        }
    }
    if (hitSpare >= 0) {
        detail::Spare& sp = s.sp[hitSpare];
        const std::uint32_t k = StoreSlot(s);
        detail::Anchor& an = s.anchors[k];
        const bool hadOld = an.full, wasRetired = sp.retired;
        const D3 oldEye = AnchorEye(an);
        const double oldZone = an.zone;
        const std::uint32_t oldPhys = an.phys;
        PutAnchor(an, SpareEye(sp), sp.zone, DirLogDist(SpareEye(sp), rig));
        an.phys = sp.phys;
        sp.phys = oldPhys;
        // the list it replaces stays usable in the spare slot until the next prefetch overwrites it (keep_retired)
        sp.full = cfg.keepRetired && hadOld;
        sp.retired = sp.full;
        sp.ready = 0;
        if (sp.full) {
            sp.ex = oldEye.x;
            sp.ey = oldEye.y;
            sp.ez = oldEye.z;
            sp.eyeF = ToF(oldEye);
            sp.zone = oldZone;
        }
        slot = static_cast<int>(k);
        o.spareHit = true;
        o.retiredHit = wasRetired;
        ++s.counts.promotions;
        if (wasRetired) ++s.counts.retiredHits;
        else Outcome(s, true, idx);
    }

    // the motion of the last three eyes; none while layer 2 sleeps, or without a confident motion
    Motion m;
    bool haveMotion = false;
    if (s.histCount == 3 && idx >= s.sleepUntil) {
        const detail::DirLog& p0 = s.hist[0];
        const detail::DirLog& p1 = s.hist[1];
        const detail::DirLog& p2 = s.hist[2];
        m.w = wCur;
        m.a = Sub(wCur, wPrev);
        const double n2 = Norm(m.w);
        m.vl = p2.l - p1.l;
        const double vl1 = p1.l - p0.l;
        const bool moving = n2 >= kMinSpeedRad || std::fabs(m.vl) >= kMinSpeedLog;
        m.confident = moving && Norm(m.a) <= cfg.share * n2 + kMinSpeedRad &&
                      std::fabs(m.vl - vl1) <= cfg.share * std::fabs(m.vl) + kRadialSlack;
        m.d = DirOf(p2);
        m.l = p2.l;
        haveMotion = m.confident;
    }

    // layer 1's miss: the camera's own eye, or (with a confident motion) the ahead-centred anchor
    D3 runEye;
    if (slot < 0) {
        D3 anchor = e;
        double z = baseDeg;
        if (haveMotion && cfg.missAhead) {
            const D3 w = cfg.useAccel ? Add(m.w, m.a) : m.w;
            const double zz = ZoneFor(cfg, baseDeg, Norm(w));
            D3 a2;
            if (AnchorCentred(m.d, m.l, w, m.vl, rig, zz, shells, cfg.margin, a2)) {
                anchor = a2;
                z = zz;
            }
        }
        const std::uint32_t k = StoreSlot(s);
        detail::Anchor& an = s.anchors[k];
        if (cfg.retireMiss && an.full) {
            // the miss writes a spare list that holds no pending prefetch; the list it replaces stays usable there
            int at = -1;
            for (std::uint32_t i = 0; i < cfg.chain && at < 0; ++i) {
                if (!s.sp[i].full) at = static_cast<int>(i);
            }
            for (std::uint32_t i = 0; i < cfg.chain && at < 0; ++i) {
                if (s.sp[i].retired) at = static_cast<int>(i);
            }
            if (at >= 0) {
                detail::Spare& sp = s.sp[at];
                sp.full = true;
                sp.retired = true;
                sp.ex = an.ex;
                sp.ey = an.ey;
                sp.ez = an.ez;
                sp.eyeF = an.eyeF;
                sp.zone = an.zone;
                sp.ready = 0;
                std::swap(sp.phys, an.phys);
            }
        }
        PutAnchor(an, anchor, z, DirLogDist(anchor, rig));
        slot = static_cast<int>(k);
        o.layer1 = true;
        runEye = anchor;
        ++s.counts.layer1Runs;
    }

    const detail::Anchor& serving = s.anchors[static_cast<std::uint32_t>(slot)];
    o.drawList = serving.phys;
    o.servingEye = serving.eyeF;
    o.servingZoneDeg = static_cast<float>(serving.zone);

    // layer 2: at most `chain` spare lists; in a frame where layer 1 ran only with sameFrame
    std::uint32_t started = 0;
    D3 pfEye[kMaxChain];
    std::uint32_t pfList[kMaxChain] = {};
    if (haveMotion && cfg.chain > 0 && !(o.layer1 && !cfg.sameFrame)) {
        D3 curEye = AnchorEye(serving);
        double curZone = serving.zone;
        detail::DirLog cur = serving.dl;
        D3 d = m.d;
        D3 w = m.w;
        double l = m.l;
        if (!CannotReachEdge(cfg, m, d, cur, curZone, l, shells)) {
            int j = 0;
            bool fresh[kMaxChain] = {};
            for (std::uint32_t depth = 0; depth < cfg.chain; ++depth) {
                const int limit = depth == 0 ? static_cast<int>(cfg.lead) : static_cast<int>(cfg.lead + cfg.chainFrames);
                if (depth > 0) cur = DirLogDist(curEye, rig);
                bool found = false;
                D3 nd = d;
                double nl = l;
                while (j < limit) {
                    ++j;
                    if (cfg.useAccel && depth == 0) w = Add(w, m.a);
                    nd = Rotate(d, w);
                    nl = l + m.vl;
                    if (!InsideZone(nd, nl, DirOf(cur), cur.l, curZone, shells)) {
                        found = true;
                        break;
                    }
                    d = nd;
                    l = nl;
                }
                if (!found) break;
                // the first frame outside the zone: covered by a stored anchor or a spare list already?
                const D3 firstOut = EyeAt(nd, nl, rig);
                bool covered = false;
                D3 covEye;
                double covZone = 0.0;
                for (std::uint32_t k = 0; k < K && !covered; ++k) {
                    const detail::Anchor& an = s.anchors[k];
                    if (!an.full) continue;
                    ++o.comparisons;
                    if (InsideBall64(firstOut, AnchorEye(an), rig, an.zone, shells)) {
                        covered = true;
                        covEye = AnchorEye(an);
                        covZone = an.zone;
                    }
                }
                for (std::uint32_t i = 0; i < cfg.chain && !covered; ++i) {
                    const detail::Spare& sp = s.sp[i];
                    if (!sp.full) continue;
                    ++o.comparisons;
                    if (InsideBall64(firstOut, SpareEye(sp), rig, sp.zone, shells)) {
                        covered = true;
                        covEye = SpareEye(sp);
                        covZone = sp.zone;
                    }
                }
                if (!covered) {
                    const double z = ZoneFor(cfg, baseDeg, Norm(w));
                    D3 anchor;
                    if (!AnchorCentred(nd, nl, w, m.vl, rig, z, shells, cfg.margin, anchor)) break;
                    // the spare list to write: an empty one, else a retired one, else the first pending prefetch
                    int at = -1;
                    for (std::uint32_t i = 0; i < cfg.chain && at < 0; ++i) {
                        if (!s.sp[i].full) at = static_cast<int>(i);
                    }
                    for (std::uint32_t i = 0; i < cfg.chain && at < 0; ++i) {
                        if (s.sp[i].retired && !fresh[i]) at = static_cast<int>(i);
                    }
                    for (std::uint32_t i = 0; i < cfg.chain && at < 0; ++i) {
                        if (!fresh[i]) at = static_cast<int>(i);
                    }
                    if (at < 0) break;
                    detail::Spare& sp = s.sp[at];
                    if (sp.full && !sp.retired) {
                        Outcome(s, false, idx); // the old prefetch was never used
                        if (idx < s.sleepUntil) { // that put layer 2 to sleep
                            sp.full = false;
                            sp.retired = false;
                            break;
                        }
                    }
                    sp.full = true;
                    sp.retired = false;
                    sp.ex = anchor.x;
                    sp.ey = anchor.y;
                    sp.ez = anchor.z;
                    sp.eyeF = ToF(anchor);
                    sp.zone = z;
                    sp.ready = idx + 1;
                    fresh[at] = true;
                    ++s.counts.prefetchRuns;
                    pfList[started] = sp.phys;
                    pfEye[started] = anchor;
                    ++started;
                    covEye = anchor;
                    covZone = z;
                }
                if (started == 0 && !o.layer1) break; // further zones only in a frame that already runs the network
                curEye = covEye;
                curZone = covZone;
                d = nd;
                l = nl;
            }
        }
    }

    // the frame's network runs, all in one pass on the GPU: layer 1's miss, then the prefetches
    std::uint32_t n = 0;
    if (o.layer1) {
        o.runs[n].eye = ToF(runEye);
        o.runs[n].list = o.drawList;
        ++n;
    }
    for (std::uint32_t i = 0; i < started; ++i) {
        o.runs[n].eye = ToF(pfEye[i]);
        o.runs[n].list = pfList[i];
        ++n;
    }
    o.runCount = n;
    o.asleep = idx < s.sleepUntil;
    return o;
}

} // namespace nosp::features::twolayer180
