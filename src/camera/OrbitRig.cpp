#include "nosp/camera/OrbitRig.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <cstdint>
#include <cstdio>

namespace nosp::camera {

namespace {

constexpr double kPi = 3.14159265358979323846;
// Golden angle = pi * (3 - sqrt(5)) ~ 2.399963 rad (precomputed: std::sqrt is not constexpr in C++20).
constexpr double kGoldenAngle = 2.39996322972865332547;
constexpr double kRadToDeg = 180.0 / kPi;
constexpr double kDegToRad = kPi / 180.0;

/// World up / pole-safe alternate: the shared inline implementation (R4).
inline Vector3 SafeUp(Vector3 offset, bool yUp) {
    return OrbitRig::PoleSafeUp(offset, yUp);
}

/// splitmix64 -> uniform double in [0, 1): platform-identical integer math.
inline double NextUnit(std::uint64_t& state) {
    state += 0x9E3779B97F4A7C15ull;
    std::uint64_t z = state;
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    z = z ^ (z >> 31);
    return double(z >> 11) * (1.0 / 9007199254740992.0);
}

struct DVec3 {
    double x, y, z;
};

/// Half the bounding-box diagonal: radius-independent "bounding sphere" used
/// both by AutoRadius and by the no-camera-inside-geometry guard.
inline double HalfDiagonal(const BoundingBox& b) {
    const double dx = double(b.max.x) - b.min.x;
    const double dy = double(b.max.y) - b.min.y;
    const double dz = double(b.max.z) - b.min.z;
    return 0.5 * std::sqrt(dx * dx + dy * dy + dz * dz);
}

/// Deterministic stratified log-uniform radii in [rMin, rMax]: bucket i of
/// `count` equal-width log-space slices, jittered within the bucket. This
/// guarantees coverage of every decade (unlike plain random draws) while
/// staying reproducible from `seed`.
std::vector<float> LogUniformRadii(int count, double rMin, double rMax, std::uint64_t seed) {
    std::vector<float> radii(size_t(count), 0.0f);
    const double logMin = std::log(rMin);
    const double logMax = std::log(rMax);
    std::uint64_t state = seed;
    for (int i = 0; i < count; ++i) {
        const double jitter = NextUnit(state);
        const double u = (double(i) + jitter) / double(count);
        radii[size_t(i)] = float(std::exp(logMin + (logMax - logMin) * u));
    }
    return radii;
}

/// Clamp a unit direction into the elevation band sin(el) in [sinMin, sinMax]
/// (local frame: y = sin(elevation)), keeping its azimuth.
inline void ClampToBand(DVec3& v, double sinMin, double sinMax) {
    if (v.y >= sinMin && v.y <= sinMax) return;
    const double y = v.y < sinMin ? sinMin : sinMax;
    const double h = std::sqrt(std::max(0.0, 1.0 - y * y));
    const double hl = std::sqrt(v.x * v.x + v.z * v.z);
    if (hl > 1e-15) {
        v.x = v.x / hl * h;
        v.z = v.z / hl * h;
    } else {
        v.x = h;
        v.z = 0.0;
    }
    v.y = y;
}

/// Annealed short-range repulsion on the unit sphere (design_intent.md §2).
///
/// Works in the generator's local frame (x = cos el cos az, y = sin el,
/// z = cos el sin az) and writes the relaxed angles back. Forces use a
/// truncated Coulomb kernel w(d) = 1/d^2 - 1/rc^2 for d < rc = 3 s, where
/// s = sqrt(4 pi / N) is the ideal spacing. Neighbours come from a uniform 3D
/// grid, so a 5,000-view orbit relaxes in milliseconds rather than the
/// seconds an all-pairs sum would take. Each step moves points along their
/// tangential force, normalized by the step's largest force and scaled by a
/// linearly annealed step length, then re-projects onto the sphere and back
/// into the elevation band.
///
/// Determinism: double precision, Jacobi updates (forces read only the
/// previous positions) and a fixed iteration order (cells ascending, points
/// ascending inside a cell). No threads, no unordered containers.
void RelaxAngles(std::vector<double>& azs, std::vector<double>& els,
                 double sinMin, double sinMax, int steps, std::uint64_t seed) {
    const size_t n = azs.size();
    const double spacing = std::sqrt(4.0 * kPi / double(n));
    const double rc = std::min(2.0, 3.0 * spacing);
    const double rc2 = rc * rc;
    const double invRc2 = 1.0 / rc2;

    std::vector<DVec3> pts(n);
    for (size_t i = 0; i < n; ++i) {
        const double ce = std::cos(els[i]);
        pts[i] = { ce * std::cos(azs[i]), std::sin(els[i]), ce * std::sin(azs[i]) };
    }

    // Symmetry-breaking jitter: 1e-3 of the ideal spacing, seeded.
    std::uint64_t state = seed;
    for (auto& v : pts) {
        v.x += (NextUnit(state) - 0.5) * 1e-3 * spacing;
        v.y += (NextUnit(state) - 0.5) * 1e-3 * spacing;
        v.z += (NextUnit(state) - 0.5) * 1e-3 * spacing;
        const double len = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
        v.x /= len; v.y /= len; v.z /= len;
        ClampToBand(v, sinMin, sinMax);
    }

    // Uniform grid over [-1, 1]^3 with cell edge >= rc: every neighbour of a
    // point lies in its own cell or one of the 26 adjacent ones.
    const int cellsPerAxis = std::max(1, int(std::floor(2.0 / rc)));
    const double cellSize = 2.0 / double(cellsPerAxis);
    const size_t cpa = size_t(cellsPerAxis);
    const size_t cellCount = cpa * cpa * cpa;
    auto cellCoord = [&](double c) {
        const int k = int(std::floor((c + 1.0) / cellSize));
        return k < 0 ? 0 : (k >= cellsPerAxis ? cellsPerAxis - 1 : k);
    };

    std::vector<size_t> cellStart(cellCount + 1);
    std::vector<size_t> cellFill(cellCount);
    std::vector<size_t> cellItems(n);
    std::vector<size_t> pointCell(n);
    std::vector<DVec3> force(n);

    const double step0 = 0.5 * spacing;
    for (int k = 0; k < steps; ++k) {
        // Counting sort of points into cells (deterministic order).
        std::fill(cellStart.begin(), cellStart.end(), size_t(0));
        for (size_t i = 0; i < n; ++i) {
            const size_t c = (size_t(cellCoord(pts[i].x)) * cpa + size_t(cellCoord(pts[i].y))) * cpa +
                             size_t(cellCoord(pts[i].z));
            pointCell[i] = c;
            ++cellStart[c + 1];
        }
        for (size_t c = 0; c < cellCount; ++c) cellStart[c + 1] += cellStart[c];
        std::copy(cellStart.begin(), cellStart.end() - 1, cellFill.begin());
        for (size_t i = 0; i < n; ++i) cellItems[cellFill[pointCell[i]]++] = i;

        double maxForce = 0.0;
        for (size_t i = 0; i < n; ++i) {
            const DVec3 pi = pts[i];
            const int cx = cellCoord(pi.x), cy = cellCoord(pi.y), cz = cellCoord(pi.z);
            double fx = 0.0, fy = 0.0, fz = 0.0;
            for (int x = std::max(0, cx - 1); x <= std::min(cellsPerAxis - 1, cx + 1); ++x) {
                for (int y = std::max(0, cy - 1); y <= std::min(cellsPerAxis - 1, cy + 1); ++y) {
                    for (int z = std::max(0, cz - 1); z <= std::min(cellsPerAxis - 1, cz + 1); ++z) {
                        const size_t c = (size_t(x) * cpa + size_t(y)) * cpa + size_t(z);
                        for (size_t e = cellStart[c]; e < cellStart[c + 1]; ++e) {
                            const size_t j = cellItems[e];
                            if (j == i) continue;
                            const double ux = pi.x - pts[j].x;
                            const double uy = pi.y - pts[j].y;
                            const double uz = pi.z - pts[j].z;
                            const double d2 = ux * ux + uy * uy + uz * uz;
                            if (d2 >= rc2 || d2 <= 0.0) continue;
                            const double w = (1.0 / d2 - invRc2) / std::sqrt(d2);
                            fx += ux * w;
                            fy += uy * w;
                            fz += uz * w;
                        }
                    }
                }
            }
            // Tangential component only: radial force is undone by re-projection.
            const double radial = fx * pi.x + fy * pi.y + fz * pi.z;
            fx -= radial * pi.x;
            fy -= radial * pi.y;
            fz -= radial * pi.z;
            force[i] = { fx, fy, fz };
            const double mag = std::sqrt(fx * fx + fy * fy + fz * fz);
            if (mag > maxForce) maxForce = mag;
        }

        if (!(maxForce > 0.0)) break;
        const double scale = step0 * (1.0 - double(k) / double(steps)) / maxForce;
        for (size_t i = 0; i < n; ++i) {
            DVec3& v = pts[i];
            v.x += force[i].x * scale;
            v.y += force[i].y * scale;
            v.z += force[i].z * scale;
            const double len = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
            v.x /= len; v.y /= len; v.z /= len;
            ClampToBand(v, sinMin, sinMax);
        }
    }

    for (size_t i = 0; i < n; ++i) {
        const DVec3& v = pts[i];
        const double y = v.y > 1.0 ? 1.0 : (v.y < -1.0 ? -1.0 : v.y);
        els[i] = std::asin(y);
        double az = std::atan2(v.z, v.x);
        if (az < 0.0) az += 2.0 * kPi;
        azs[i] = az;
    }
}

inline DVec3 DSub(const DVec3& a, const DVec3& b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
inline DVec3 DCross(const DVec3& a, const DVec3& b) {
    return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}
inline double DLen(const DVec3& a) { return std::sqrt(a.x * a.x + a.y * a.y + a.z * a.z); }
inline DVec3 DNorm(const DVec3& a) {
    const double l = DLen(a);
    return l > 0.0 ? DVec3{ a.x / l, a.y / l, a.z / l } : a;
}

/// Camera-dimension sweep construction (orbit-target-fov-roll-sweeps §2.1), all
/// in double and cast once. Only reached when roll or pan is non-default.
///   base basis: f = norm(c - p), r = norm(f x uw), u = r x f
///   pan:        t = c + delta*R_bs*(cos(beta) r + sin(beta) u); f' = norm(t - p);
///               (r', u') re-derived from f' and uw
///   roll:       u_rho = cos(rho) u' + sin(rho) r'
void ApplyTargetPanRoll(const Vector3& pos, const Vector3& center, Vector3 worldUp, bool yUp,
                        double halfDiag, double delta, double betaRad, double rollRad,
                        Vector3& outTarget, Vector3& outUp) {
    const DVec3 p{ pos.x, pos.y, pos.z };
    const DVec3 c{ center.x, center.y, center.z };
    DVec3 uw{ worldUp.x, worldUp.y, worldUp.z };
    const DVec3 alt = yUp ? DVec3{ 0.0, 0.0, -1.0 } : DVec3{ 0.0, 1.0, 0.0 };
    auto basisRight = [&](const DVec3& f) {
        DVec3 r = DCross(f, uw);
        if (DLen(r) < 1e-9) r = DCross(f, alt); // forward parallel to up (pan at a pole)
        return DNorm(r);
    };
    const DVec3 f = DNorm(DSub(c, p));
    const DVec3 r = basisRight(f);
    const DVec3 u = DCross(r, f);
    const double k = delta * halfDiag;
    const double cb = std::cos(betaRad), sb = std::sin(betaRad);
    const DVec3 t{ c.x + k * (cb * r.x + sb * u.x), c.y + k * (cb * r.y + sb * u.y),
                   c.z + k * (cb * r.z + sb * u.z) };
    const DVec3 f2 = DNorm(DSub(t, p));
    const DVec3 r2 = basisRight(f2);
    const DVec3 u2 = DCross(r2, f2);
    const double cr = std::cos(rollRad), sr = std::sin(rollRad);
    const DVec3 ur{ cr * u2.x + sr * r2.x, cr * u2.y + sr * r2.y, cr * u2.z + sr * r2.z };
    outTarget = { float(t.x), float(t.y), float(t.z) };
    outUp = { float(ur.x), float(ur.y), float(ur.z) };
}

} // namespace

Vector3 OrbitRig::SphericalToCartesian(float radius, float azRad, float elRad, bool yUp) {
    // Computed in double, cast once at the end (spec: avoid float drift at large N).
    const double r = radius;
    const double az = azRad;
    const double el = elRad;

    const double x = r * std::cos(el) * std::cos(az);
    const double y = r * std::sin(el);
    const double z = r * std::cos(el) * std::sin(az);

    const Vector3 v = {
        float(x),
        float(yUp ? y : z), // Z-up swaps the Y and Z axes
        float(yUp ? z : y)
    };
    return v;
}

float OrbitRig::AutoRadius(const BoundingBox& b, float fovyDeg, float margin) {
    const double halfDiag = HalfDiagonal(b);

    if (halfDiag <= 0.0 || fovyDeg <= 0.0f || fovyDeg >= 180.0f) {
        // Degenerate bounds or unusable FOV: fall back to a radius of 1 and warn.
        std::fprintf(stderr, "[OrbitRig] AutoRadius: degenerate bounds or invalid fovy; using radius 1\n");
        return 1.0f;
    }
    if (!std::isfinite(margin) || margin <= 0.0f) {
        // A non-positive margin would collapse every camera onto the center.
        std::fprintf(stderr, "[OrbitRig] AutoRadius: invalid margin (%g); using 1.0\n",
                     double(margin));
        margin = 1.0f;
    }

    const double halfFovRad = double(fovyDeg) * kDegToRad * 0.5;
    const double r = double(margin) * halfDiag / std::sin(halfFovRad);
    return float(r);
}

std::vector<OrbitPose> OrbitRig::Generate(const BoundingBox& bounds, const OrbitParams& p) {
    // --- Validation: log and return empty on invalid input (spec section 5.2) ---
    if (p.count < 1) {
        std::fprintf(stderr, "[OrbitRig] Generate: count must be >= 1 (got %d)\n", p.count);
        return {};
    }
    if (!std::isfinite(p.fovyDeg) || !std::isfinite(p.radius) ||
        !std::isfinite(p.fitMargin) || !std::isfinite(p.elevMinDeg) ||
        !std::isfinite(p.elevMaxDeg) || !std::isfinite(p.azimuthOffsetDeg)) {
        // A non-finite parameter would otherwise propagate NaN into every pose.
        std::fprintf(stderr, "[OrbitRig] Generate: non-finite parameter in OrbitParams\n");
        return {};
    }
    if (!std::isfinite(p.rollDeg) || !std::isfinite(p.targetOffsetFrac) ||
        !std::isfinite(p.targetBearingDeg) || p.targetOffsetFrac < 0.0f) {
        std::fprintf(stderr,
                     "[OrbitRig] Generate: roll/target-offset/bearing must be finite and the offset >= 0 "
                     "(roll %g, offset %g, bearing %g)\n",
                     double(p.rollDeg), double(p.targetOffsetFrac), double(p.targetBearingDeg));
        return {};
    }
    if (!(p.fovyDeg > 1.0f && p.fovyDeg < 179.0f)) {
        std::fprintf(stderr, "[OrbitRig] Generate: fovy must be in (1, 179) (got %g)\n",
                     double(p.fovyDeg));
        return {};
    }
    if (!(p.elevMinDeg < p.elevMaxDeg)) {
        std::fprintf(stderr, "[OrbitRig] Generate: elevMin (%g) must be < elevMax (%g)\n",
                     double(p.elevMinDeg), double(p.elevMaxDeg));
        return {};
    }

    // Clamp the elevation band into [-90, 90] (R4): sin(elevation) is only
    // monotonic there, so out-of-range input would silently sample outside
    // the requested range (e.g. [100, 110] would sample 70..80 deg).
    const float elevMinDeg = p.elevMinDeg < -90.0f ? -90.0f
                          : (p.elevMinDeg > 90.0f ? 90.0f : p.elevMinDeg);
    const float elevMaxDeg = p.elevMaxDeg < -90.0f ? -90.0f
                          : (p.elevMaxDeg > 90.0f ? 90.0f : p.elevMaxDeg);
    if (elevMinDeg != p.elevMinDeg || elevMaxDeg != p.elevMaxDeg) {
        std::fprintf(stderr, "[OrbitRig] Generate: elevation range [%g, %g] clamped to [%g, %g]\n",
                     double(p.elevMinDeg), double(p.elevMaxDeg),
                     double(elevMinDeg), double(elevMaxDeg));
    }
    if (!(elevMinDeg < elevMaxDeg)) {
        std::fprintf(stderr, "[OrbitRig] Generate: elevation range empty after clamping\n");
        return {};
    }

    // --- Radius-mode validation (multi-distance-orbit-sampling.md §5, rows
    // bad_scale_lists / camera_inside_geometry_refused): refused loudly,
    // never coerced or clamped silently.
    const double halfDiagGuard = HalfDiagonal(bounds);
    const double minSafeRadius = 1.05 * halfDiagGuard; // no camera inside the geometry
    const float autoR = AutoRadius(bounds, p.fovyDeg, p.fitMargin);

    if (p.radiusMode == RadiusMode::Shells) {
        if (p.radiusScales.empty()) {
            std::fprintf(stderr, "[OrbitRig] Generate: Shells mode requires a non-empty radiusScales\n");
            return {};
        }
        for (size_t i = 0; i < p.radiusScales.size(); ++i) {
            const float s = p.radiusScales[i];
            if (!std::isfinite(s) || s <= 0.0f) {
                std::fprintf(stderr, "[OrbitRig] Generate: radiusScales[%zu] = %g is not finite/positive\n",
                             i, double(s));
                return {};
            }
            for (size_t j = 0; j < i; ++j) {
                if (p.radiusScales[j] == s) {
                    std::fprintf(stderr, "[OrbitRig] Generate: radiusScales has a duplicate (%g)\n", double(s));
                    return {};
                }
            }
        }
        for (float s : p.radiusScales) {
            const double effective = p.radiusAbsolute ? double(s) : double(s) * double(autoR);
            if (effective < minSafeRadius) {
                std::fprintf(stderr,
                             "[OrbitRig] Generate: shell scale %g places the camera inside the "
                             "mesh bounding sphere (radius %.6g < required %.6g)\n",
                             double(s), effective, minSafeRadius);
                return {};
            }
        }
    } else if (p.radiusMode == RadiusMode::LogUniform) {
        if (!std::isfinite(p.radiusMin) || !std::isfinite(p.radiusMax) ||
            p.radiusMin <= 0.0f || !(p.radiusMin < p.radiusMax)) {
            std::fprintf(stderr,
                         "[OrbitRig] Generate: LogUniform mode requires 0 < radiusMin (%g) < radiusMax (%g)\n",
                         double(p.radiusMin), double(p.radiusMax));
            return {};
        }
        const double effMin = p.radiusAbsolute ? double(p.radiusMin) : double(p.radiusMin) * double(autoR);
        if (effMin < minSafeRadius) {
            std::fprintf(stderr,
                         "[OrbitRig] Generate: radiusMin %g places the camera inside the mesh "
                         "bounding sphere (radius %.6g < required %.6g)\n",
                         double(p.radiusMin), effMin, minSafeRadius);
            return {};
        }
    }

    const Vector3 center = {
        (bounds.min.x + bounds.max.x) * 0.5f,
        (bounds.min.y + bounds.max.y) * 0.5f,
        (bounds.min.z + bounds.max.z) * 0.5f
    };

    const float R = (p.radius > 0.0f) ? p.radius : autoR;

    // Orthographic projection: fovy means the view height in world units, not
    // degrees (spec section 8). Fit it to the bounding box so the object is
    // actually framed; a degree-valued fovy (e.g. 45) would show a sliver.
    float camFovy = p.fovyDeg;
    if (p.projection == CAMERA_ORTHOGRAPHIC) {
        const double dx = double(bounds.max.x) - bounds.min.x;
        const double dy = double(bounds.max.y) - bounds.min.y;
        const double dz = double(bounds.max.z) - bounds.min.z;
        const double halfDiag = 0.5 * std::sqrt(dx * dx + dy * dy + dz * dz);
        camFovy = (halfDiag > 0.0)
                      ? float(2.0 * halfDiag * double(p.fitMargin > 0.0f ? p.fitMargin : 1.0f))
                      : 1.0f;
    }

    // Equal-area band: sample sin(elevation) linearly so points do not cluster
    // at the poles when the elevation range is clamped.
    const double sinMin = std::sin(double(elevMinDeg) * kDegToRad);
    const double sinMax = std::sin(double(elevMaxDeg) * kDegToRad);
    const double azOffset = double(p.azimuthOffsetDeg) * kDegToRad;
    const double twoPi = 2.0 * kPi;

    // Fibonacci seed: exactly the historical golden-angle spiral. With
    // relaxSteps == 0 these angles are used as-is, so the output is
    // bit-identical to the pre-relaxation generator.
    std::vector<double> azs(size_t(p.count));
    std::vector<double> els(size_t(p.count));
    for (int i = 0; i < p.count; ++i) {
        const double t = (double(i) + 0.5) / double(p.count);
        const double s = sinMin + (sinMax - sinMin) * t; // lerp in sin(elevation) space
        els[size_t(i)] = std::asin(s);
        double az = std::fmod(kGoldenAngle * double(i) + azOffset, twoPi);
        if (az < 0.0) az += twoPi;
        azs[size_t(i)] = az;
    }

    int relaxSteps = p.relaxSteps;
    if (relaxSteps < 0 || relaxSteps > kMaxRelaxSteps) {
        const int clamped = relaxSteps < 0 ? 0 : kMaxRelaxSteps;
        std::fprintf(stderr, "[OrbitRig] Generate: relaxSteps %d clamped to %d\n",
                     relaxSteps, clamped);
        relaxSteps = clamped;
    }
    if (relaxSteps > 0 && p.count >= 2) {
        RelaxAngles(azs, els, sinMin, sinMax, relaxSteps, p.relaxSeed);
    }

    // Per-direction radius for this generate call: Fixed uses R for every
    // pose; LogUniform draws one stratified radius per direction; Shells is
    // handled separately below (every shell replays this same direction set).
    std::vector<float> perDirectionRadius;
    if (p.radiusMode == RadiusMode::LogUniform) {
        const double rMin = p.radiusAbsolute ? double(p.radiusMin) : double(p.radiusMin) * double(autoR);
        const double rMax = p.radiusAbsolute ? double(p.radiusMax) : double(p.radiusMax) * double(autoR);
        perDirectionRadius = LogUniformRadii(p.count, rMin, rMax, p.radiusSeed);
    }

    auto makePose = [&](int poseIndex, int dirIndex, float poseRadius) {
        const double el = els[size_t(dirIndex)];
        const double az = azs[size_t(dirIndex)];

        const Vector3 offset = SphericalToCartesian(poseRadius, float(az), float(el), p.yUp);
        const Vector3 pos = { center.x + offset.x, center.y + offset.y, center.z + offset.z };
        const Vector3 up = SafeUp(offset, p.yUp);

        OrbitPose pose;
        pose.index = poseIndex;
        pose.position = pos;
        pose.target = center;
        pose.up = up;
        pose.azimuthDeg = float(az * kRadToDeg);
        pose.elevationDeg = float(el * kRadToDeg);
        pose.radius = poseRadius;

        Camera3D cam{};
        cam.position = pos;
        cam.target = center;
        cam.up = up;
        cam.fovy = camFovy;
        cam.projection = p.projection;
        // Roll / target pan: skipped entirely at the defaults so the legacy
        // path above is byte-for-byte what it was.
        if (p.rollDeg != 0.0f || p.targetOffsetFrac != 0.0f) {
            Vector3 panTarget = center;
            Vector3 rolledUp = up;
            ApplyTargetPanRoll(pos, center, up, p.yUp, HalfDiagonal(bounds),
                               double(p.targetOffsetFrac), double(p.targetBearingDeg) * kDegToRad,
                               double(p.rollDeg) * kDegToRad, panTarget, rolledUp);
            pose.target = panTarget;
            pose.up = rolledUp;
            cam.target = panTarget;
            cam.up = rolledUp;
            pose.rollDeg = p.rollDeg;
            pose.targetOffsetFrac = p.targetOffsetFrac;
            pose.targetBearingDeg = p.targetBearingDeg;
        }
        pose.camera = cam;
        return pose;
    };

    std::vector<OrbitPose> poses;
    if (p.radiusMode == RadiusMode::Shells) {
        poses.reserve(size_t(p.count) * p.radiusScales.size());
        int poseIndex = 0;
        for (float scale : p.radiusScales) {
            const float shellR = p.radiusAbsolute ? scale : scale * autoR;
            for (int i = 0; i < p.count; ++i) {
                poses.push_back(makePose(poseIndex++, i, shellR));
            }
        }
    } else if (p.radiusMode == RadiusMode::LogUniform) {
        poses.reserve(size_t(p.count));
        for (int i = 0; i < p.count; ++i) {
            poses.push_back(makePose(i, i, perDirectionRadius[size_t(i)]));
        }
    } else {
        poses.reserve(size_t(p.count));
        for (int i = 0; i < p.count; ++i) {
            poses.push_back(makePose(i, i, R));
        }
    }

    return poses;
}

SamplingStats OrbitRig::ComputeSamplingStats(const std::vector<OrbitPose>& poses) {
    SamplingStats st;

    // Unique directions only (sampling-stats-shells-footgun): Shells mode
    // replays one direction set per scale, and comparing a direction with its
    // own copy on another shell would report a spacing of ~0. A direction is
    // identified by its (azimuthDeg, elevationDeg) bits, which are identical on
    // every shell (both come from the same relaxed doubles); the first
    // occurrence is kept, so Fixed / LogUniform inputs are unchanged.
    std::vector<size_t> unique;
    unique.reserve(poses.size());
    for (size_t i = 0; i < poses.size(); ++i) {
        bool seen = false;
        for (size_t u : unique) {
            if (std::memcmp(&poses[u].azimuthDeg, &poses[i].azimuthDeg, sizeof(float)) == 0 &&
                std::memcmp(&poses[u].elevationDeg, &poses[i].elevationDeg, sizeof(float)) == 0) {
                seen = true;
                break;
            }
        }
        if (!seen) unique.push_back(i);
    }
    const size_t n = unique.size();
    if (n < 2) return st;

    std::vector<DVec3> dirs(n);
    for (size_t k = 0; k < n; ++k) {
        const OrbitPose& pose = poses[unique[k]];
        const double x = double(pose.position.x) - pose.target.x;
        const double y = double(pose.position.y) - pose.target.y;
        const double z = double(pose.position.z) - pose.target.z;
        const double len = std::sqrt(x * x + y * y + z * z);
        dirs[k] = len > 0.0 ? DVec3{ x / len, y / len, z / len } : DVec3{ 0.0, 0.0, 0.0 };
    }

    double sum = 0.0, sumSq = 0.0, minAng = 1e300;
    for (size_t i = 0; i < n; ++i) {
        double bestDot = -2.0;
        for (size_t j = 0; j < n; ++j) {
            if (j == i) continue;
            const double d = dirs[i].x * dirs[j].x + dirs[i].y * dirs[j].y + dirs[i].z * dirs[j].z;
            if (d > bestDot) bestDot = d;
        }
        const double c = bestDot > 1.0 ? 1.0 : (bestDot < -1.0 ? -1.0 : bestDot);
        const double ang = std::acos(c) * kRadToDeg;
        sum += ang;
        sumSq += ang * ang;
        if (ang < minAng) minAng = ang;
    }
    const double mean = sum / double(n);
    const double var = std::max(0.0, sumSq / double(n) - mean * mean);
    st.minAngularSpacingDeg = minAng;
    st.meanNearestNeighbourDeg = mean;
    st.cvNearestNeighbour = mean > 0.0 ? std::sqrt(var) / mean : 0.0;
    return st;
}

} // namespace nosp::camera
