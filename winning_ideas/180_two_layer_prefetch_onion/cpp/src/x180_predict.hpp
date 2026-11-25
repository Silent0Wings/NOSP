// Idea 180: the zone predictor (host side, double precision, no GL). Header only.
// Mirrors scripts/predict_rule.py operation for operation; tests compare the two through nosp_x180_rule_check.
//
// It predicts a ZONE, not a pose. From the last three camera eyes (relative to the rig) it takes the direction on
// the sphere, the angular velocity (a rotation vector, radians per frame), its change per frame and the log2-distance
// velocity, and marches that arc ahead until the camera leaves the zone of the anchor that serves the current frame.
#pragma once

#include <algorithm>
#include <cmath>
#include <limits>

namespace nosp::x180 {

struct D3 {
    double x = 0, y = 0, z = 0;
};
inline D3 Sub(D3 a, D3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
inline D3 Add(D3 a, D3 b) { return { a.x + b.x, a.y + b.y, a.z + b.z }; }
inline D3 Scale(D3 a, double s) { return { a.x * s, a.y * s, a.z * s }; }
inline double Dot(D3 a, D3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline D3 Cross(D3 a, D3 b) { return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; }
inline double Norm(D3 a) { return std::sqrt(Dot(a, a)); }

inline constexpr double kMinSpeedRad = 1.0e-7;  // below this turn per frame (radians) the camera does not turn
inline constexpr double kMinSpeedLog = 1.0e-5;  // below this log2-distance step per frame the distance does not change
inline constexpr double kRadialSlack = 2.0e-3;  // log2-distance velocities closer than this per frame always agree
inline constexpr int kEdgeBisections = 24;      // halvings that locate the zone-edge crossing inside one step
inline constexpr double kTiny = 1.0e-15;
inline constexpr double kPi = 3.141592653589793;
inline constexpr double kDegPerRad = 180.0 / kPi;
inline constexpr double kRadPerDeg = kPi / 180.0;

/// The unit direction from the rig and the log2 of the distance.
struct DirLog {
    D3 d;
    double l = 0;
};
inline DirLog DirLogDist(D3 eye, D3 rig) {
    const D3 r = Sub(eye, rig);
    const double n = std::max(Norm(r), 1.0e-12);
    return { Scale(r, 1.0 / n), std::log2(n) };
}

/// The rotation vector (axis x angle, radians) of the great-circle turn that takes unit d0 to unit d1.
inline D3 RotationVector(D3 d0, D3 d1) {
    const D3 c = Cross(d0, d1);
    const double s = Norm(c);
    if (s < kTiny) return {};
    return Scale(c, std::atan2(s, Dot(d0, d1)) / s);
}

/// Unit d turned by the rotation vector w (Rodrigues), renormalised.
inline D3 Rotate(D3 d, D3 w) {
    const double ang = Norm(w);
    if (ang < kTiny) return d;
    const D3 k = Scale(w, 1.0 / ang);
    const double c = std::cos(ang), s = std::sin(ang);
    const D3 kxd = Cross(k, d);
    const double kd = Dot(k, d) * (1.0 - c);
    const D3 out{ d.x * c + kxd.x * s + k.x * kd, d.y * c + kxd.y * s + k.y * kd, d.z * c + kxd.z * s + k.z * kd };
    return Scale(out, 1.0 / Norm(out));
}

struct Motion {
    D3 d;                    // the current unit direction from the rig
    double l = 0;            // the current log2 distance
    D3 w;                    // angular velocity of the last step (rotation vector, radians per frame)
    D3 a;                    // its change over the last step
    double vl = 0;           // log2-distance velocity of the last step
    bool confident = false;  // the camera moves, and its last two steps agree within the share
};

/// The motion of the last three eyes, given as their directions and log2 distances (0 oldest, 2 newest).
inline Motion MotionOf(const DirLog& p0, const DirLog& p1, const DirLog& p2, double share) {
    Motion m;
    const D3 w1 = RotationVector(p0.d, p1.d);
    m.w = RotationVector(p1.d, p2.d);
    m.a = Sub(m.w, w1);
    const double n2 = Norm(m.w);
    m.vl = p2.l - p1.l;
    const double vl1 = p1.l - p0.l;
    const bool moving = n2 >= kMinSpeedRad || std::fabs(m.vl) >= kMinSpeedLog;
    m.confident = moving && Norm(m.a) <= share * n2 + kMinSpeedRad && std::fabs(m.vl - vl1) <= share * std::fabs(m.vl) + kRadialSlack;
    m.d = p2.d;
    m.l = p2.l;
    return m;
}

/// The validity ball on (unit direction, log2 distance), double precision.
inline bool InsideZone(D3 d, double l, D3 anchorD, double anchorL, double zoneDeg, double shellsPerOctave) {
    const double c = std::min(1.0, std::max(-1.0, Dot(d, anchorD)));
    return std::acos(c) * kDegPerRad <= 0.5 * zoneDeg && std::fabs(l - anchorL) <= 0.5 / shellsPerOctave;
}

/// The same ball on eye positions, double precision (python: two_layer_rule.inside_ball64). The cover test uses it.
inline bool InsideBall64(D3 eye, D3 stored, D3 rig, double zoneDeg, double shellsPerOctave) {
    const D3 a = Sub(eye, rig), b = Sub(stored, rig);
    const double la = std::max(std::sqrt(a.x * a.x + a.y * a.y + a.z * a.z), 1.0e-12);
    const double lb = std::max(std::sqrt(b.x * b.x + b.y * b.y + b.z * b.z), 1.0e-12);
    const double c = std::min(1.0, std::max(-1.0, (a.x * b.x + a.y * b.y + a.z * b.z) / (la * lb)));
    return std::acos(c) * kDegPerRad <= 0.5 * zoneDeg && std::fabs(std::log2(la / lb)) <= 0.5 / shellsPerOctave;
}

struct ExitState {
    int frames = 0;  // frames ahead at which the marched arc is first outside the zone (1 = the next frame)
    D3 d;            // the direction where the arc crosses the zone edge (the last point still inside)
    double l = 0;    // the log2 distance at that crossing
    D3 w;            // the marched angular velocity of the step that crosses
    D3 pd;           // the marched direction at that first outside frame
    double pl = 0;   // its log2 distance
};

/// March the arc ahead at most \p lead frames. True, with \p out, when it leaves the anchor's zone within them.
inline bool FramesToEdge(const Motion& m, D3 anchorD, double anchorL, double zoneDeg, double shellsPerOctave, int lead,
                         bool useAccel, ExitState& out) {
    D3 d = m.d, w = m.w;
    double l = m.l;
    for (int j = 1; j <= lead; ++j) {
        if (useAccel) w = Add(w, m.a);
        const D3 nd = Rotate(d, w);
        const double nl = l + m.vl;
        if (!InsideZone(nd, nl, anchorD, anchorL, zoneDeg, shellsPerOctave)) {
            double lo = 0.0, hi = 1.0;
            for (int it = 0; it < kEdgeBisections; ++it) {
                const double mid = 0.5 * (lo + hi);
                if (InsideZone(Rotate(d, Scale(w, mid)), l + m.vl * mid, anchorD, anchorL, zoneDeg, shellsPerOctave)) lo = mid;
                else hi = mid;
            }
            out.frames = j;
            out.d = Rotate(d, Scale(w, lo));
            out.l = l + m.vl * lo;
            out.w = w;
            out.pd = nd;
            out.pl = nl;
            return true;
        }
        d = nd;
        l = nl;
    }
    return false;
}

/// The prefetch anchor (an eye position): the point the camera reaches t frames after it crosses the edge, t the
/// longest time for which the crossing point is still inside the new zone with the margin. False when the camera
/// does not move.
inline bool AnchorAhead(const ExitState& ex, const Motion& m, D3 rig, double zoneDeg, double shellsPerOctave, double margin,
                        D3& out) {
    const double theta = (1.0 - margin) * 0.5 * (zoneDeg * kRadPerDeg);
    const double lim = (1.0 - margin) * 0.5 / shellsPerOctave;
    const double wn = Norm(ex.w);
    const double avl = std::fabs(m.vl);
    double t = std::numeric_limits<double>::infinity();
    if (wn >= kMinSpeedRad) t = theta / wn;
    if (avl >= kMinSpeedLog) t = std::min(t, lim / avl);
    if (t == std::numeric_limits<double>::infinity()) return false;
    const D3 dc = Rotate(ex.d, Scale(ex.w, t));
    const double r = std::pow(2.0, ex.l + m.vl * t);
    out = { rig.x + dc.x * r, rig.y + dc.y * r, rig.z + dc.z * r };
    return true;
}

/// Mode arc2's anchor (python: predict_rule.anchor_centred). (d0, l0) is the first frame the new zone must serve; the
/// camera then moves by w and vl per frame. The zone, less its margin, holds floor(T) whole steps; the anchor sits
/// half of them ahead, so the served frames are centred in the zone. False when the camera does not move.
inline bool AnchorCentred(D3 d0, double l0, D3 w, double vl, D3 rig, double zoneDeg, double shellsPerOctave, double margin,
                          D3& out) {
    const double theta2 = (1.0 - margin) * (zoneDeg * kRadPerDeg);
    const double lim2 = (1.0 - margin) / shellsPerOctave;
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

/// The eye at (unit direction, log2 distance) from the rig.
inline D3 EyeAt(D3 d, double l, D3 rig) {
    const double r = std::pow(2.0, l);
    return { rig.x + d.x * r, rig.y + d.y * r, rig.z + d.z * r };
}

} // namespace nosp::x180
