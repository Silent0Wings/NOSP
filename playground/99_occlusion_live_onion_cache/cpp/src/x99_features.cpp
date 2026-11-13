// nosp_x99 features - idea 99 (occlusion live onion cache): the live-ball network input, a port of idea 79's
// bucket_core.features for one entry. Plan: .ignore/implementation/plan_occlusion_live_onion_cache.md, section 3.1.
// Column order and formulas follow bucket_core.py exactly; the arithmetic runs in double and each value is stored as float.

#include "x99_features.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <limits>
#include <stdexcept>

namespace nosp::x99 {

namespace {

constexpr double kTolerance = 1.0e-6;

}  // namespace

GroupStats MakeGroupStats(const nosp::x79::Groups& groups) {
    if (groups.desc.empty()) throw std::invalid_argument("x99: the group table is empty");
    GroupStats s;
    const std::size_t n = groups.desc.size();
    s.centroid.reserve(n);
    s.normal.reserve(n);
    s.cone.reserve(n);
    s.area.reserve(n);
    s.triangles.reserve(n);
    s.removable.reserve(n);
    double sumArea = 0.0;
    for (const nosp::x79::GroupDesc& d : groups.desc) {
        s.centroid.push_back(DVec3{ d.centroid.x, d.centroid.y, d.centroid.z });
        s.normal.push_back(DVec3{ d.meanNormal.x, d.meanNormal.y, d.meanNormal.z });
        s.cone.push_back(static_cast<double>(d.coneHalfAngle));
        s.area.push_back(static_cast<double>(d.area));
        s.triangles.push_back(d.triangles);
        s.removable.push_back(d.removable);
        sumArea += static_cast<double>(d.area);
    }
    s.meanArea = sumArea / static_cast<double>(n);
    if (!(s.meanArea > 0.0)) throw std::invalid_argument("x99: the mean group area must be positive");
    return s;
}

void LiveFeatures(const GroupStats& g, Vector3 ballCentre, float ballRadius, Vector3 rigCentre, double unitRadius,
                  int maxGroup, std::span<float> out) noexcept {
    const std::size_t groups = g.Count();
    if (out.size() < groups * kFeatureDim) return;
    float* rows = out.data();

    // d = unit(centre - rig) and dist, once per ball.
    const double cx = static_cast<double>(ballCentre.x) - static_cast<double>(rigCentre.x);
    const double cy = static_cast<double>(ballCentre.y) - static_cast<double>(rigCentre.y);
    const double cz = static_cast<double>(ballCentre.z) - static_cast<double>(rigCentre.z);
    const double dist = std::sqrt(cx * cx + cy * cy + cz * cz);
    if (!(dist > 0.0) || !(unitRadius > 0.0) || maxGroup <= 0) {
        std::fill(rows, rows + groups * kFeatureDim, std::numeric_limits<float>::quiet_NaN());
        return;
    }
    const double dx = cx / dist;
    const double dy = cy / dist;
    const double dz = cz / dist;
    const double radius = static_cast<double>(ballRadius);
    const double logDist = std::log(dist / unitRadius);
    const double radiusOverDist = radius / dist;
    const double maxGroupValue = static_cast<double>(maxGroup);

    for (std::size_t i = 0; i < groups; ++i) {
        const DVec3& c = g.centroid[i];
        const DVec3& n = g.normal[i];

        // margin: the ball's centre, relative to the group's plane, plus the radius, over the distance.
        const double sx = static_cast<double>(ballCentre.x) - c.x;
        const double sy = static_cast<double>(ballCentre.y) - c.y;
        const double sz = static_cast<double>(ballCentre.z) - c.z;
        const double side = n.x * sx + n.y * sy + n.z * sz;
        const double margin = (side + radius) / dist;

        // v = centroid - rig; depth along d; lateral distance from the view axis.
        const double vx = c.x - static_cast<double>(rigCentre.x);
        const double vy = c.y - static_cast<double>(rigCentre.y);
        const double vz = c.z - static_cast<double>(rigCentre.z);
        const double depth = dx * vx + dy * vy + dz * vz;
        const double wx = vx - depth * dx;
        const double wy = vy - depth * dy;
        const double wz = vz - depth * dz;
        const double lateral = std::sqrt(wx * wx + wy * wy + wz * wz);

        const double dotDn = dx * n.x + dy * n.y + dz * n.z;

        float* row = rows + i * kFeatureDim;
        row[0] = static_cast<float>(margin);
        row[1] = static_cast<float>(depth / unitRadius);
        row[2] = static_cast<float>(lateral / unitRadius);
        row[3] = static_cast<float>(dotDn);
        row[4] = static_cast<float>(g.cone[i]);
        row[5] = static_cast<float>(std::log1p(g.area[i] / g.meanArea));
        row[6] = static_cast<float>(static_cast<double>(g.triangles[i]) / maxGroupValue);
        row[7] = static_cast<float>(logDist);
        row[8] = static_cast<float>(radiusOverDist);
        row[9] = static_cast<float>(dy);
    }
}

float LiveBallRadius(Vector3 camera, Vector3 rigCentre, double coveringRadiusRad, double margin, double scale) noexcept {
    const double dx = static_cast<double>(camera.x) - static_cast<double>(rigCentre.x);
    const double dy = static_cast<double>(camera.y) - static_cast<double>(rigCentre.y);
    const double dz = static_cast<double>(camera.z) - static_cast<double>(rigCentre.z);
    const double dist = std::sqrt(dx * dx + dy * dy + dz * dz);
    return static_cast<float>(scale * 2.0 * dist * std::sin(0.5 * coveringRadiusRad) * (1.0 + margin));
}

bool FeaturesSelfCheck(std::string& err) {
    // One group: centroid (1,0,0), normal (1,0,0), cone 0.5, area 2, 32 triangles, mean area 2 (the only group).
    GroupStats g;
    g.centroid.push_back(DVec3{ 1.0, 0.0, 0.0 });
    g.normal.push_back(DVec3{ 1.0, 0.0, 0.0 });
    g.cone.push_back(0.5);
    g.area.push_back(2.0);
    g.triangles.push_back(32);
    g.removable.push_back(1);
    g.meanArea = 2.0;

    // Rig (0,0,0), ball centre (3,0,0), radius 0.5, unit 1, maxGroup 64.
    // d = (1,0,0), dist = 3, v = centroid - rig = (1,0,0), depth = dot(d, v) = 1, centre - centroid = (2,0,0).
    constexpr double kExpected[kFeatureDim] = {
        // margin = (dot((1,0,0), (2,0,0)) + 0.5) / 3 = 2.5 / 3
        2.5 / 3.0,
        // depth / unit = 1 / 1
        1.0,
        // lateral / unit = |v - 1 d| / 1 = |(0,0,0)| = 0
        0.0,
        // dot(d, normal) = 1
        1.0,
        // cone = 0.5
        0.5,
        // log1p(area / mean area) = log1p(2 / 2) = ln 2
        0.69314718056,
        // triangles / maxGroup = 32 / 64
        0.5,
        // log(dist / unit) = ln 3
        1.09861228867,
        // radius / dist = 0.5 / 3
        0.5 / 3.0,
        // d.y = 0
        0.0,
    };

    std::array<float, kFeatureDim> row{};
    LiveFeatures(g, Vector3{ 3.0f, 0.0f, 0.0f }, 0.5f, Vector3{ 0.0f, 0.0f, 0.0f }, 1.0, 64, row);

    bool ok = true;
    for (std::size_t c = 0; c < kFeatureDim; ++c) {
        const double diff = std::fabs(static_cast<double>(row[c]) - kExpected[c]);
        if (!(diff <= kTolerance)) {
            char buf[160];
            std::snprintf(buf, sizeof buf, "column %zu: got %.9g, expected %.9g\n", c,
                          static_cast<double>(row[c]), kExpected[c]);
            err += buf;
            ok = false;
        }
    }
    return ok;
}

} // namespace nosp::x99
