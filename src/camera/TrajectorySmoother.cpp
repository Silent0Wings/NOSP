#include "nosp/camera/TrajectorySmoother.hpp"

#include "nosp/camera/OrbitRig.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <limits>
#include <vector>

namespace nosp::camera {

namespace {

constexpr float kDefaultFovy = 45.0f;
// A quaternion shorter than this is treated as degenerate and replaced by the
// identity rotation (so normalization never divides by a near-zero length).
constexpr float kQuatEps = 1e-6f;
// A tangent shorter than this is replaced by the segment chord direction.
constexpr float kTangentEps = 1e-6f;

// ---- small Vector3 helpers ------------------------------------------------

inline float Length3(Vector3 v) {
    return std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
}
inline Vector3 Sub3(Vector3 a, Vector3 b) {
    return { a.x - b.x, a.y - b.y, a.z - b.z };
}
inline float Dot3(Vector3 a, Vector3 b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}
inline Vector3 Cross3(Vector3 a, Vector3 b) {
    return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}
inline Vector3 Scale3(Vector3 v, float s) {
    return { v.x * s, v.y * s, v.z * s };
}
inline Vector3 Normalize3(Vector3 v, Vector3 fallback) {
    const float len = Length3(v);
    return len < kTangentEps ? fallback : Scale3(v, 1.0f / len);
}

// ---- quaternion helpers (scalar-first: [0]=w, [1]=x, [2]=y, [3]=z) ---------

using Quat = std::array<float, 4>;

inline float QuatDot(const Quat& a, const Quat& b) {
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3];
}
inline Quat QuatNegate(const Quat& q) {
    return { -q[0], -q[1], -q[2], -q[3] };
}
inline Quat QuatNormalize(const Quat& q) {
    const float len = std::sqrt(QuatDot(q, q));
    if (len < kQuatEps) return { 1.0f, 0.0f, 0.0f, 0.0f };  // identity fallback
    const float ilen = 1.0f / len;
    return { q[0] * ilen, q[1] * ilen, q[2] * ilen, q[3] * ilen };
}

// ---- generic component-space array helpers --------------------------------

template <std::size_t N>
std::array<float, N> arrSub(const std::array<float, N>& a, const std::array<float, N>& b) {
    std::array<float, N> r{};
    for (std::size_t k = 0; k < N; ++k) r[k] = a[k] - b[k];
    return r;
}
template <std::size_t N>
std::array<float, N> arrScale(const std::array<float, N>& a, float s) {
    std::array<float, N> r{};
    for (std::size_t k = 0; k < N; ++k) r[k] = a[k] * s;
    return r;
}
template <std::size_t N>
std::array<float, N> arrAdd(const std::array<float, N>& a, const std::array<float, N>& b) {
    std::array<float, N> r{};
    for (std::size_t k = 0; k < N; ++k) r[k] = a[k] + b[k];
    return r;
}

// ---- cubic Catmull-Rom in Hermite form ------------------------------------

/// Value + derivative pair in an N-dimensional component space.
template <std::size_t N>
struct Pv {
    std::array<float, N> p{};
    std::array<float, N> d{};
};

/// Evaluate a cubic Hermite segment over local parameter s in [0, 1].
/// p1/p2 are the endpoint values, m1/m2 the tangents w.r.t. the RAW parameter
/// (so the s-space tangent is m * dt), dt the raw knot length of the segment.
/// Returns the value and its derivative w.r.t. the raw parameter.
template <std::size_t N>
Pv<N> CubicHermite(const std::array<float, N>& p1, const std::array<float, N>& p2,
                   const std::array<float, N>& m1, const std::array<float, N>& m2,
                   float dt, float s) {
    Pv<N> r;
    if (dt <= 0.0f) {  // defensive: identical knots collapse the segment
        r.p = p1;
        return r;
    }
    const float s2 = s * s;
    const float s3 = s2 * s;
    // "Delta" Hermite basis: p(s) = p1 + a*(p2-p1) + b*(m1*dt) + c*(m2*dt).
    // Written this way (rather than the four h00..h11 basis functions) the
    // result is EXACTLY p1 at s=0 and p2 at s=1, and exactly constant when the
    // endpoints coincide with zero tangents - the naive basis has h00+h01 != 1
    // in floating point, which made an all-identical path wobble by ~1e-7.
    const float a = 3.0f * s2 - 2.0f * s3;         // weight of (p2 - p1)
    const float b = s - 2.0f * s2 + s3;            // weight of m1*dt
    const float c = -s2 + s3;                      // weight of m2*dt
    const float da = 6.0f * s - 6.0f * s2;         // d a / ds
    const float db = 1.0f - 4.0f * s + 3.0f * s2;  // d b / ds
    const float dc = -2.0f * s + 3.0f * s2;        // d c / ds

    for (std::size_t k = 0; k < N; ++k) {
        const float diff = p2[k] - p1[k];
        const float t1 = m1[k] * dt;
        const float t2 = m2[k] * dt;
        r.p[k] = p1[k] + a * diff + b * t1 + c * t2;
        // derivative w.r.t. raw parameter = (d/ds) / dt
        r.d[k] = (da * diff + db * t1 + dc * t2) / dt;
    }
    return r;
}

/// Resolved neighbour indices and knot values around waypoint i.
struct TangentCtx {
    std::size_t prev = 0;
    std::size_t next = 0;
    float tPrev = 0.0f;
    float tCur = 0.0f;
    float tNext = 0.0f;
    bool leftOnly = false;   ///< open first waypoint: tangent is the forward slope only
    bool rightOnly = false;  ///< open last waypoint: tangent is the backward slope only
};

/// Compute the neighbour indices and knots around waypoint i. This implements
/// the endpoint conventions once, in a single place:
///   - open loop: first/last waypoints are treated with the phantom points
///     P0 = 2*W0 - W1 and Pn+1 = 2*Wn - W(n-1), which reduce the endpoint
///     tangent to the first/last segment's single-sided slope;
///   - closed loop: neighbour indices wrap around.
TangentCtx TangentContext(std::size_t i, std::size_t n, bool closed,
                          const std::vector<float>& knots) {
    TangentCtx c;
    c.tCur = knots[i];
    if (closed) {
        const float total = knots[n];
        c.prev = (i + n - 1) % n;
        c.next = (i + 1) % n;
        c.tPrev = (i > 0) ? knots[i - 1] : (knots[n - 1] - total);
        c.tNext = (i < n - 1) ? knots[i + 1] : knots[n];
    } else if (i == 0) {
        c.rightOnly = true;
        c.next = 1;
        c.tNext = knots[1];
    } else if (i == n - 1) {
        c.leftOnly = true;
        c.prev = n - 2;
        c.tPrev = knots[n - 2];
    } else {
        c.prev = i - 1;
        c.next = i + 1;
        c.tPrev = knots[i - 1];
        c.tNext = knots[i + 1];
    }
    return c;
}

/// Catmull-Rom tangent (w.r.t. the raw parameter) at waypoint i, for an
/// N-component point sequence. The weighted blend
///   m = L*(tNext-tCur)/(tNext-tPrev) + R*(tCur-tPrev)/(tNext-tPrev)
/// of the left/right slopes is what makes the spline C1 at the knots.
template <std::size_t N>
std::array<float, N> CatmullRomTangent(const std::vector<std::array<float, N>>& pts,
                                       const std::vector<float>& knots,
                                       std::size_t i, bool closed) {
    const std::size_t n = pts.size();
    if (n < 2) return std::array<float, N>{};
    const TangentCtx c = TangentContext(i, n, closed, knots);

    if (c.rightOnly) return arrScale<N>(arrSub<N>(pts[c.next], pts[i]), 1.0f / (c.tNext - c.tCur));
    if (c.leftOnly) return arrScale<N>(arrSub<N>(pts[i], pts[c.prev]), 1.0f / (c.tCur - c.tPrev));

    const auto L = arrScale<N>(arrSub<N>(pts[i], pts[c.prev]), 1.0f / (c.tCur - c.tPrev));
    const auto R = arrScale<N>(arrSub<N>(pts[c.next], pts[i]), 1.0f / (c.tNext - c.tCur));
    const float wL = (c.tNext - c.tCur) / (c.tNext - c.tPrev);
    const float wR = (c.tCur - c.tPrev) / (c.tNext - c.tPrev);
    return arrAdd<N>(arrScale<N>(L, wL), arrScale<N>(R, wR));
}

/// Quaternion-component Catmull-Rom tangent. Identical structure to
/// CatmullRomTangent, except every neighbour difference applies the
/// DOUBLE-COVER fix: a neighbour in the opposite hemisphere (dot < 0) is
/// negated first, so the component spline can never walk the long way round.
Quat QuatCatmullRomTangent(const std::vector<Quat>& quats, const std::vector<float>& knots,
                           std::size_t i, bool closed) {
    const std::size_t n = quats.size();
    if (n < 2) return Quat{};
    const TangentCtx c = TangentContext(i, n, closed, knots);
    const Quat qCur = quats[i];

    auto leftDiff = [&](const Quat& nb) {
        const Quat q = (QuatDot(qCur, nb) < 0.0f) ? QuatNegate(nb) : nb;
        return arrSub<4>(qCur, q);
    };
    auto rightDiff = [&](const Quat& nb) {
        const Quat q = (QuatDot(qCur, nb) < 0.0f) ? QuatNegate(nb) : nb;
        return arrSub<4>(q, qCur);
    };

    if (c.rightOnly) return arrScale<4>(rightDiff(quats[c.next]), 1.0f / (c.tNext - c.tCur));
    if (c.leftOnly) return arrScale<4>(leftDiff(quats[c.prev]), 1.0f / (c.tCur - c.tPrev));

    const auto L = arrScale<4>(leftDiff(quats[c.prev]), 1.0f / (c.tCur - c.tPrev));
    const auto R = arrScale<4>(rightDiff(quats[c.next]), 1.0f / (c.tNext - c.tCur));
    const float wL = (c.tNext - c.tCur) / (c.tNext - c.tPrev);
    const float wR = (c.tCur - c.tPrev) / (c.tNext - c.tPrev);
    return arrAdd<4>(arrScale<4>(L, wL), arrScale<4>(R, wR));
}

// ---- camera basis -> quaternion -------------------------------------------

/// Convert an orthonormal camera basis to a unit quaternion (scalar-first).
/// The basis is X = right, Y = trueUp, Z = -forward; the world-from-camera
/// rotation is R = [right | trueUp | backward]. Shepperd's trace method is
/// used, so the result is numerically stable for all axes.
Quat QuatFromBasis(Vector3 forward, Vector3 right, Vector3 trueUp) {
    // Rotation matrix entries (row-major R[row][col]):
    const float r00 = right.x,  r01 = trueUp.x,  r02 = -forward.x;
    const float r10 = right.y,  r11 = trueUp.y,  r12 = -forward.y;
    const float r20 = right.z,  r21 = trueUp.z,  r22 = -forward.z;

    const float tr = r00 + r11 + r22;
    Quat q{};
    if (tr > 0.0f) {
        const float s = std::sqrt(tr + 1.0f) * 2.0f;
        q[0] = 0.25f * s;
        q[1] = (r21 - r12) / s;
        q[2] = (r02 - r20) / s;
        q[3] = (r10 - r01) / s;
    } else if (r00 > r11 && r00 > r22) {
        const float s = std::sqrt(1.0f + r00 - r11 - r22) * 2.0f;
        q[0] = (r21 - r12) / s;
        q[1] = 0.25f * s;
        q[2] = (r01 + r10) / s;
        q[3] = (r02 + r20) / s;
    } else if (r11 > r22) {
        const float s = std::sqrt(1.0f + r11 - r00 - r22) * 2.0f;
        q[0] = (r02 - r20) / s;
        q[1] = (r01 + r10) / s;
        q[2] = 0.25f * s;
        q[3] = (r12 + r21) / s;
    } else {
        const float s = std::sqrt(1.0f + r22 - r00 - r11) * 2.0f;
        q[0] = (r10 - r01) / s;
        q[1] = (r02 + r20) / s;
        q[2] = (r12 + r21) / s;
        q[3] = 0.25f * s;
    }
    return QuatNormalize(q);  // absorb floating-point drift
}

// ---- build-time sanitization ----------------------------------------------

TrajectoryParams SanitizeParams(const TrajectoryParams& p) {
    TrajectoryParams r = p;
    if (!std::isfinite(r.alpha) || r.alpha < 0.0f) r.alpha = 0.0f;
    if (r.alpha > 1.0f) r.alpha = 1.0f;
    if (r.arcLengthSamplesPerSegment < 1) r.arcLengthSamplesPerSegment = 1;
    if (!std::isfinite(r.tension) || r.tension < 0.0f) r.tension = 0.5f;
    return r;
}

// Normalize a sample: unit quaternion (identity fallback), finite position and
// fovy so degenerate input cannot poison the curve with NaN/Inf.
TrajectorySample NormalizeSample(const TrajectorySample& in) {
    TrajectorySample s = in;
    const Quat q = QuatNormalize(Quat{ s.rotW, s.rotX, s.rotY, s.rotZ });
    s.rotW = q[0];
    s.rotX = q[1];
    s.rotY = q[2];
    s.rotZ = q[3];
    if (!std::isfinite(s.position.x)) s.position.x = 0.0f;
    if (!std::isfinite(s.position.y)) s.position.y = 0.0f;
    if (!std::isfinite(s.position.z)) s.position.z = 0.0f;
    if (!std::isfinite(s.fovyDeg)) s.fovyDeg = kDefaultFovy;
    return s;
}

TrajectoryPose PoseFromSample(const TrajectorySample& s) {
    TrajectoryPose p;
    p.position = s.position;
    p.rotW = s.rotW;
    p.rotX = s.rotX;
    p.rotY = s.rotY;
    p.rotZ = s.rotZ;
    p.fovyDeg = s.fovyDeg;
    p.tangent = { 1.0f, 0.0f, 0.0f };
    return p;
}

TrajectoryPose DefaultPose() {
    TrajectoryPose p;
    p.position = { 0.0f, 0.0f, 0.0f };
    p.rotW = 1.0f;
    p.rotX = 0.0f;
    p.rotY = 0.0f;
    p.rotZ = 0.0f;
    p.fovyDeg = kDefaultFovy;
    p.tangent = { 1.0f, 0.0f, 0.0f };
    return p;
}

}  // namespace

// ---------------------------------------------------------------------------
// Sample construction
// ---------------------------------------------------------------------------

TrajectorySample TrajectorySample::FromCamera(const Camera3D& camera) {
    TrajectorySample s;
    s.position = camera.position;
    s.fovyDeg = camera.fovy;

    // Fallbacks keep the conversion finite when target == position or the view
    // direction is parallel to up.
    const Vector3 forward = Normalize3(Sub3(camera.target, camera.position), Vector3{ 0.0f, 0.0f, -1.0f });
    const Vector3 right = Normalize3(Cross3(forward, camera.up), Vector3{ 1.0f, 0.0f, 0.0f });
    const Vector3 trueUp = Cross3(right, forward);

    const Quat q = QuatFromBasis(forward, right, trueUp);
    s.rotW = q[0];
    s.rotX = q[1];
    s.rotY = q[2];
    s.rotZ = q[3];
    return s;
}

TrajectorySample TrajectorySample::FromOrbitPose(const OrbitPose& pose) {
    TrajectorySample s;
    s.position = pose.position;
    s.fovyDeg = pose.camera.fovy;

    const Vector3 forward = Normalize3(Sub3(pose.target, pose.position), Vector3{ 0.0f, 0.0f, -1.0f });
    const Vector3 right = Normalize3(Cross3(forward, pose.up), Vector3{ 1.0f, 0.0f, 0.0f });
    const Vector3 trueUp = Cross3(right, forward);

    const Quat q = QuatFromBasis(forward, right, trueUp);
    s.rotW = q[0];
    s.rotX = q[1];
    s.rotY = q[2];
    s.rotZ = q[3];
    return s;
}

// ---------------------------------------------------------------------------
// Build
// ---------------------------------------------------------------------------

TrajectorySmoother TrajectorySmoother::Build(std::span<const TrajectoryWaypoint> waypoints,
                                             const TrajectoryParams& params) {
    TrajectorySmoother s;
    s.params_ = SanitizeParams(params);
    s.samples_.reserve(waypoints.size());
    s.tensions_.reserve(waypoints.size());
    for (const auto& w : waypoints) {
        s.samples_.push_back(NormalizeSample(w.sample));
        s.tensions_.push_back(std::isfinite(w.tension) && w.tension >= 0.0f ? w.tension : 0.5f);
    }
    s.FinishBuild();
    return s;
}

TrajectorySmoother TrajectorySmoother::Build(std::span<const TrajectorySample> samples,
                                             const TrajectoryParams& params) {
    TrajectorySmoother s;
    s.params_ = SanitizeParams(params);
    s.samples_.reserve(samples.size());
    s.tensions_.reserve(samples.size());
    for (const auto& smp : samples) {
        s.samples_.push_back(NormalizeSample(smp));
        s.tensions_.push_back(s.params_.tension);
    }
    s.FinishBuild();
    return s;
}

void TrajectorySmoother::FinishBuild() {
    const std::size_t n = samples_.size();
    if (n == 0) return;

    // A closed loop needs at least 3 points to form a cycle; below that we
    // fall back to an open path so a 2-waypoint "loop" stays a valid segment.
    closed_ = params_.closedLoop && n >= 3;

    // Orient quaternions to a consistent hemisphere (double-cover fix), so the
    // component-wise Catmull-Rom interpolates the short way between every
    // adjacent pair instead of spinning through the opposite rotation.
    for (std::size_t i = 1; i < n; ++i) {
        const Quat prev{ samples_[i - 1].rotW, samples_[i - 1].rotX,
                         samples_[i - 1].rotY, samples_[i - 1].rotZ };
        Quat cur{ samples_[i].rotW, samples_[i].rotX, samples_[i].rotY, samples_[i].rotZ };
        if (QuatDot(prev, cur) < 0.0f) cur = QuatNegate(cur);
        samples_[i].rotW = cur[0];
        samples_[i].rotX = cur[1];
        samples_[i].rotY = cur[2];
        samples_[i].rotZ = cur[3];
    }

    BuildKnots();
    ComputeTangents();
    if (params_.arcLengthParameterize) BuildArcLengthTable();
}

void TrajectorySmoother::BuildKnots() {
    const std::size_t n = samples_.size();
    knots_.clear();
    if (n == 0) return;

    // Scale-aware epsilon: a chord shorter than this fraction of the largest
    // chord is treated as zero. This keeps the knot spacing positive even for
    // identical consecutive waypoints, so the spline never divides by zero.
    float maxChord = 0.0f;
    const std::size_t edges = closed_ ? n : (n - 1);
    for (std::size_t i = 0; i < edges; ++i) {
        const std::size_t j = NextIndex(i);
        const float d = Length3(Sub3(samples_[i].position, samples_[j].position));
        if (d > maxChord) maxChord = d;
    }
    const float eps = (maxChord > 0.0f) ? maxChord * 1e-6f : 1e-6f;

    knots_.reserve(closed_ ? n + 1 : n);
    knots_.push_back(0.0f);
    for (std::size_t i = 0; i < edges; ++i) {
        const std::size_t j = NextIndex(i);
        const float chord = Length3(Sub3(samples_[i].position, samples_[j].position));
        // alpha <= 0 degenerates to uniform (unit) spacing; otherwise the
        // spacing is chord^alpha with the epsilon floor for zero chords.
        const float step = (params_.alpha <= 0.0f)
                               ? 1.0f
                               : std::pow(chord > eps ? chord : eps, params_.alpha);
        knots_.push_back(knots_.back() + step);
    }
}

void TrajectorySmoother::ComputeTangents() {
    const std::size_t n = samples_.size();
    tanPos_.assign(n, std::array<float, 3>{});
    tanQuat_.assign(n, Quat{});
    if (n < 2) return;

    std::vector<std::array<float, 3>> pos(n);
    std::vector<Quat> quat(n);
    for (std::size_t i = 0; i < n; ++i) {
        pos[i] = { samples_[i].position.x, samples_[i].position.y, samples_[i].position.z };
        quat[i] = { samples_[i].rotW, samples_[i].rotX, samples_[i].rotY, samples_[i].rotZ };
    }

    for (std::size_t i = 0; i < n; ++i) {
        // tension 0.5 reproduces the standard Catmull-Rom tangent, so the
        // scale factor is tension / 0.5 = 2 * tension.
        const float scale = 2.0f * tensions_[i];
        tanPos_[i] = arrScale<3>(CatmullRomTangent<3>(pos, knots_, i, closed_), scale);
        tanQuat_[i] = arrScale<4>(QuatCatmullRomTangent(quat, knots_, i, closed_), scale);
    }
}

void TrajectorySmoother::BuildArcLengthTable() {
    arcU_.clear();
    arcS_.clear();
    const std::size_t S = SegmentCount();
    if (S == 0) return;

    // This table cumulates CHORD lengths between consecutive evaluated curve
    // points (arcLengthSamplesPerSegment per segment). It is a chord-length
    // approximation of the true arc length whose error shrinks quadratically
    // with the sample count, so callers should pick the count according to the
    // accuracy they actually need.
    const std::uint32_t perSeg = params_.arcLengthSamplesPerSegment;
    arcU_.reserve(S * perSeg + 1);
    arcS_.reserve(S * perSeg + 1);
    arcU_.push_back(0.0f);
    arcS_.push_back(0.0f);

    Vector3 prev = EvaluatePosition(0.0f);
    for (std::size_t j = 0; j < S; ++j) {
        const float u0 = knots_[j];
        const float u1 = knots_[j + 1];
        for (std::uint32_t k = 1; k <= perSeg; ++k) {
            const float u = u0 + (float(k) / float(perSeg)) * (u1 - u0);
            const Vector3 cur = EvaluatePosition(u);
            arcS_.push_back(arcS_.back() + Length3(Sub3(cur, prev)));
            arcU_.push_back(u);
            prev = cur;
        }
    }
}

// ---------------------------------------------------------------------------
// Accessors
// ---------------------------------------------------------------------------

std::size_t TrajectorySmoother::WaypointCount() const noexcept {
    return samples_.size();
}

std::size_t TrajectorySmoother::SegmentCount() const noexcept {
    const std::size_t n = samples_.size();
    if (n == 0) return 0;
    return closed_ ? n : n - 1;
}

float TrajectorySmoother::TotalArcLength() const noexcept {
    return arcS_.empty() ? 0.0f : arcS_.back();
}

bool TrajectorySmoother::Empty() const noexcept {
    return samples_.empty();
}

// ---------------------------------------------------------------------------
// Evaluation
// ---------------------------------------------------------------------------

float TrajectorySmoother::RawEnd() const noexcept {
    return knots_.empty() ? 0.0f : knots_.back();
}

std::size_t TrajectorySmoother::NextIndex(std::size_t j) const noexcept {
    if (closed_ && j + 1 == samples_.size()) return 0;
    return j + 1;
}

void TrajectorySmoother::LocateSegment(float u, std::size_t* outSegment, float* outLocal) const noexcept {
    const std::size_t S = SegmentCount();
    if (S == 0) {
        *outSegment = 0;
        *outLocal = 0.0f;
        return;
    }
    if (u <= 0.0f) {
        *outSegment = 0;
        *outLocal = 0.0f;
        return;
    }
    const float end = RawEnd();
    if (u >= end) {
        *outSegment = S - 1;
        *outLocal = 1.0f;
        return;
    }
    auto it = std::upper_bound(knots_.begin(), knots_.end(), u);
    std::size_t idx = static_cast<std::size_t>(std::distance(knots_.begin(), it));
    std::size_t j = (idx > 0) ? idx - 1 : 0;
    if (j >= S) j = S - 1;
    const float denom = knots_[j + 1] - knots_[j];
    *outSegment = j;
    *outLocal = (denom > 0.0f) ? (u - knots_[j]) / denom : 0.0f;
}

float TrajectorySmoother::RawParameterForT(float t) const noexcept {
    if (params_.arcLengthParameterize && arcS_.size() > 1) {
        const float total = arcS_.back();
        if (total <= 0.0f) return 0.0f;  // all-identical path: no arc length to invert
        const float target = t * total;
        if (target <= arcS_.front()) return arcU_.front();
        if (target >= total) return arcU_.back();
        const auto it = std::upper_bound(arcS_.begin(), arcS_.end(), target);
        const std::size_t hi = static_cast<std::size_t>(std::distance(arcS_.begin(), it));
        const std::size_t lo = hi - 1;
        const float denom = arcS_[hi] - arcS_[lo];
        const float f = (denom > 0.0f) ? (target - arcS_[lo]) / denom : 0.0f;
        return arcU_[lo] + f * (arcU_[hi] - arcU_[lo]);
    }
    return t * RawEnd();
}

float TrajectorySmoother::RawToNormalized(float u) const noexcept {
    const float end = RawEnd();
    if (end <= 0.0f) return 0.0f;
    if (params_.arcLengthParameterize && arcS_.size() > 1 && arcS_.back() > 0.0f) {
        float s = 0.0f;
        if (u <= arcU_.front()) {
            s = arcS_.front();
        } else if (u >= arcU_.back()) {
            s = arcS_.back();
        } else {
            const auto it = std::upper_bound(arcU_.begin(), arcU_.end(), u);
            const std::size_t hi = static_cast<std::size_t>(std::distance(arcU_.begin(), it));
            const std::size_t lo = hi - 1;
            const float denom = arcU_[hi] - arcU_[lo];
            const float f = (denom > 0.0f) ? (u - arcU_[lo]) / denom : 0.0f;
            s = arcS_[lo] + f * (arcS_[hi] - arcS_[lo]);
        }
        return s / arcS_.back();
    }
    return u / end;
}

Vector3 TrajectorySmoother::EvaluatePosition(float u) const noexcept {
    std::size_t j;
    float s;
    LocateSegment(u, &j, &s);
    const std::size_t p1 = j;
    const std::size_t p2 = NextIndex(j);
    const float dt = knots_[j + 1] - knots_[j];
    const std::array<float, 3> P1{ samples_[p1].position.x, samples_[p1].position.y,
                                   samples_[p1].position.z };
    const std::array<float, 3> P2{ samples_[p2].position.x, samples_[p2].position.y,
                                   samples_[p2].position.z };
    const Pv<3> pv = CubicHermite<3>(P1, P2, tanPos_[p1], tanPos_[p2], dt, s);
    return { pv.p[0], pv.p[1], pv.p[2] };
}

TrajectoryPose TrajectorySmoother::EvaluateRaw(float u) const noexcept {
    std::size_t j;
    float s;
    LocateSegment(u, &j, &s);
    const std::size_t p1 = j;
    const std::size_t p2 = NextIndex(j);
    const float dt = knots_[j + 1] - knots_[j];

    const std::array<float, 3> P1{ samples_[p1].position.x, samples_[p1].position.y,
                                   samples_[p1].position.z };
    const std::array<float, 3> P2{ samples_[p2].position.x, samples_[p2].position.y,
                                   samples_[p2].position.z };
    const Quat Q1{ samples_[p1].rotW, samples_[p1].rotX, samples_[p1].rotY, samples_[p1].rotZ };
    const Quat Q2{ samples_[p2].rotW, samples_[p2].rotX, samples_[p2].rotY, samples_[p2].rotZ };

    const Pv<3> pv = CubicHermite<3>(P1, P2, tanPos_[p1], tanPos_[p2], dt, s);
    const Pv<4> qv = CubicHermite<4>(Q1, Q2, tanQuat_[p1], tanQuat_[p2], dt, s);

    TrajectoryPose out;
    out.position = { pv.p[0], pv.p[1], pv.p[2] };
    // Fallback tangent: the segment chord direction (or +X if the chord is also
    // degenerate, e.g. all-identical waypoints).
    const Vector3 chordDir = Normalize3(Sub3({ P2[0], P2[1], P2[2] }, { P1[0], P1[1], P1[2] }),
                                        Vector3{ 1.0f, 0.0f, 0.0f });
    out.tangent = Normalize3(Vector3{ pv.d[0], pv.d[1], pv.d[2] }, chordDir);

    const Quat q = QuatNormalize(qv.p);
    out.rotW = q[0];
    out.rotX = q[1];
    out.rotY = q[2];
    out.rotZ = q[3];

    out.fovyDeg = samples_[p1].fovyDeg + s * (samples_[p2].fovyDeg - samples_[p1].fovyDeg);
    return out;
}

TrajectoryPose TrajectorySmoother::SampleAt(float t) const noexcept {
    if (samples_.empty()) return DefaultPose();
    if (samples_.size() == 1) return PoseFromSample(samples_[0]);
    if (t < 0.0f) t = 0.0f;
    if (t > 1.0f) t = 1.0f;
    return EvaluateRaw(RawParameterForT(t));
}

TrajectoryPose TrajectorySmoother::SampleSegment(float segmentParam) const noexcept {
    if (samples_.empty()) return DefaultPose();
    if (samples_.size() == 1) return PoseFromSample(samples_[0]);
    const float end = RawEnd();
    float u = segmentParam;
    if (u < 0.0f) u = 0.0f;
    if (u > end) u = end;
    return EvaluateRaw(u);
}

std::size_t TrajectorySmoother::SampleUniform(std::span<TrajectoryPose> out, std::size_t n) const {
    const std::size_t want = n + 1;
    const std::size_t count = want < out.size() ? want : out.size();
    for (std::size_t k = 0; k < count; ++k) {
        const float t = (n == 0) ? 0.0f : float(k) / float(n);
        out[k] = SampleAt(t);
    }
    return count;
}

void TrajectorySmoother::FindClosest(float t, std::size_t* outSegment, float* outLocal) const noexcept {
    if (outSegment) *outSegment = 0;
    if (outLocal) *outLocal = 0.0f;
    if (samples_.size() < 2) return;
    if (t < 0.0f) t = 0.0f;
    if (t > 1.0f) t = 1.0f;
    const float u = RawParameterForT(t);
    std::size_t seg;
    float local;
    LocateSegment(u, &seg, &local);
    if (outSegment) *outSegment = seg;
    if (outLocal) *outLocal = local;
}

float TrajectorySmoother::LocateParameter(const TrajectoryPose& prev) const noexcept {
    const std::size_t n = samples_.size();
    if (n == 0) return 0.0f;
    if (n == 1) return 0.0f;
    const float end = RawEnd();

    // Coarse: nearest arc-length table sample to prev.position.
    std::size_t best = 0;
    float bestD = std::numeric_limits<float>::infinity();
    if (!arcU_.empty()) {
        for (std::size_t k = 0; k < arcU_.size(); ++k) {
            const float d = Length3(Sub3(EvaluatePosition(arcU_[k]), prev.position));
            if (d < bestD) {
                bestD = d;
                best = k;
            }
        }
    }
    float u = arcU_.empty() ? 0.0f : arcU_[best];

    // Refine: project the residual onto the unit tangent and step along the
    // curve (Newton on closest-point distance). This is local - it only reads
    // the existing table and never rebuilds it.
    for (int it = 0; it < 8; ++it) {
        const TrajectoryPose p = EvaluateRaw(u);
        const float residual = Dot3(Sub3(p.position, prev.position), p.tangent);
        if (std::abs(residual) < 1e-4f) break;
        u -= residual;
        if (u < 0.0f) u = 0.0f;
        if (u > end) u = end;
    }
    return RawToNormalized(u);
}

TrajectoryPose TrajectorySmoother::ContinueFrom(const TrajectoryPose& prev, float deltaT) const {
    if (samples_.empty()) return DefaultPose();
    if (samples_.size() == 1) return PoseFromSample(samples_[0]);

    const float t = LocateParameter(prev);
    float target = t + deltaT;
    if (closed_) {
        target = std::fmod(target, 1.0f);
        if (target < 0.0f) target += 1.0f;
    } else {
        if (target < 0.0f) target = 0.0f;
        if (target > 1.0f) target = 1.0f;
    }
    return SampleAt(target);
}

}  // namespace nosp::camera
