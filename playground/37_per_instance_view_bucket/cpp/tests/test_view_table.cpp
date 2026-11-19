// Per-Instance View Bucket (idea 37), Stage 3 Item 1: keep cones and best single variant on hand-made cost matrices.
#include "PivbTestMesh.hpp"
#include "nosp/pivb/ViewTable.hpp"

#include <cmath>
#include <cstdio>
#include <limits>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::pivb;

PIVB_TEST_PREAMBLE

namespace {

/// A unit direction at `deg` degrees from n, in a plane through n.
Vector3 AtAngle(Vector3 n, float deg) {
    const Vector3 helper = std::fabs(n.y) < 0.9f ? Vector3{0, 1, 0} : Vector3{1, 0, 0};
    const Vector3 side = Vector3Normalize(Vector3CrossProduct(n, helper));
    const float rad = deg * 3.14159265f / 180.0f;
    return Vector3Normalize(Vector3Add(Vector3Scale(n, std::cos(rad)), Vector3Scale(side, std::sin(rad))));
}

/// All variants cost 100 everywhere, so rho = 1 and the keep cones hold over every direction.
ViewCostMatrix Flat(const std::vector<Vector3>& dirs, double cost = 100.0) {
    ViewCostMatrix t;
    t.Resize(dirs.size());
    t.directions = dirs;
    for (double& c : t.ray) c = cost;
    for (double& c : t.cull) c = cost;
    for (double& c : t.staticRay) c = cost;
    for (double& c : t.staticCull) c = cost;
    return t;
}

} // namespace

int main() {
    const ViewAxes axes = MakeDodecahedronAxes();
    const Vector3 n0 = axes.normals[0];
    std::string err;

    // ---- rho ----
    {
        std::vector<Vector3> dirs{AtAngle(n0, 5.0f)};
        ViewCostMatrix t = Flat(dirs);
        t.Ray(3, 0) = 50.0;
        CHECK(std::fabs(Rho(t, 3, 0) - 1.0) < 1e-12);
        CHECK(std::fabs(Rho(t, 0, 0) - 0.5) < 1e-12);
    }

    // ---- known theta: 40 good directions out to 39 degrees, then all bad ----
    {
        std::vector<Vector3> dirs;
        for (int i = 0; i < 80; ++i) dirs.push_back(AtAngle(n0, float(i)));   // 0, 1, ... 79 degrees
        ViewCostMatrix t = Flat(dirs);
        // Variant 0 is good up to 39 degrees, beyond it rho = 0.5 because variant 1 is twice as cheap.
        for (std::size_t d = 40; d < dirs.size(); ++d) t.Ray(1, d) = 50.0;
        ViewTableResult r;
        CHECK(AnalyzeViewTable(axes, t, r, err));
        // Prefix of 40 good + one bad: 40 / 41 = 0.9756 >= 0.97. Two bad: 40 / 42 = 0.952 < 0.97. So the 41st direction
        // (40 degrees) is the last qualifying prefix.
        CHECK(std::fabs(r.thetaDeg[0] - 40.0) < 0.05);
        CHECK(std::fabs(double(r.cosKeep[0]) - std::cos(40.0 * 3.14159265358979 / 180.0)) < 1e-4);
    }

    // ---- empty prefix: the closest direction is bad and nothing recovers ----
    {
        std::vector<Vector3> dirs;
        for (int i = 0; i < 20; ++i) dirs.push_back(AtAngle(n0, float(i)));
        ViewCostMatrix t = Flat(dirs);
        for (std::size_t d = 0; d < dirs.size(); ++d) t.Ray(1, d) = 50.0;
        ViewTableResult r;
        CHECK(AnalyzeViewTable(axes, t, r, err));
        CHECK(r.thetaDeg[0] == 0.0);
        CHECK(r.cosKeep[0] == 1.0f);
        CHECK(r.thetaDeg[1] > 0.0);     // variant 1 is the cheap one, so its cone holds
        CHECK(r.bestSingleVariant == 1);
    }

    // ---- exactly the 0.97 boundary: 97 of 100 good is a qualifying prefix ----
    {
        std::vector<Vector3> dirs;
        for (int i = 0; i < 100; ++i) dirs.push_back(AtAngle(n0, 0.5f * float(i)));
        ViewCostMatrix t = Flat(dirs);
        for (std::size_t d = 97; d < dirs.size(); ++d) t.Ray(1, d) = 50.0;
        ViewTableResult r;
        CHECK(AnalyzeViewTable(axes, t, r, err));
        CHECK(std::fabs(r.thetaDeg[0] - 49.5) < 0.05);

        // rho exactly at 0.97 counts as good.
        ViewCostMatrix e = Flat({AtAngle(n0, 1.0f)});
        e.Ray(0, 0) = 100.0 / 0.97;
        ViewTableResult re;
        CHECK(AnalyzeViewTable(axes, e, re, err));
        CHECK(re.thetaDeg[0] > 0.0);
    }

    // ---- a prefix cannot end inside a run of equal angles ----
    {
        // Two directions at the same angle from n0, one good and one bad, then nothing else: the prefix of size 1 does
        // not exist, and the prefix of size 2 has 1 / 2 good.
        const Vector3 same = AtAngle(n0, 10.0f);
        ViewCostMatrix t = Flat({same, same});
        t.Ray(1, 1) = 50.0;
        ViewTableResult r;
        CHECK(AnalyzeViewTable(axes, t, r, err));
        CHECK(r.thetaDeg[0] == 0.0);
    }

    // ---- best single variant and its tie rule ----
    {
        std::vector<Vector3> dirs{AtAngle(n0, 1.0f), AtAngle(n0, 2.0f)};
        ViewCostMatrix t = Flat(dirs);
        ViewTableResult tie;
        CHECK(AnalyzeViewTable(axes, t, tie, err));
        CHECK(tie.bestSingleVariant == 0);
        t.Ray(6, 0) = 90.0;
        t.Ray(4, 1) = 90.0;     // equal means: lowest id
        ViewTableResult r;
        CHECK(AnalyzeViewTable(axes, t, r, err));
        CHECK(r.bestSingleVariant == 4);
        CHECK(std::fabs(r.meanRay[6] - 95.0) < 1e-12);
    }

    // ---- diagnostics on a known table ----
    {
        // One direction closest to n0. Static 100, variant 0 costs 80, variant 5 costs 60, the rest 100.
        std::vector<Vector3> dirs{n0};
        ViewCostMatrix t = Flat(dirs);
        t.Ray(0, 0) = 80.0;
        t.Ray(5, 0) = 60.0;
        ViewTableResult r;
        CHECK(AnalyzeViewTable(axes, t, r, err));
        CHECK(std::fabs(r.ceilingGain - 0.4) < 1e-12);
        CHECK(std::fabs(r.nearestGain - 0.2) < 1e-12);
        CHECK(std::fabs(r.nearestRegret - (80.0 / 60.0 - 1.0)) < 1e-12);
        CHECK(std::fabs(r.bestSingleGain - 0.4) < 1e-12);
        CHECK(r.bestSingleVariant == 5);
        const std::uint8_t anti = AntipodeOf(axes, 0);
        CHECK(anti != 5);       // the fixture stays meaningful only if variant 5 is not the antipode
        CHECK(std::fabs(r.antipodalRegret - (100.0 / 80.0 - 1.0)) < 1e-12);
    }
    {
        // Identical costs: antipodal trees are redundant by construction of the fixture.
        ViewCostMatrix t = Flat({AtAngle(n0, 3.0f)});
        ViewTableResult r;
        CHECK(AnalyzeViewTable(axes, t, r, err));
        CHECK(r.antipodalDiff == 0.0);
        CHECK(r.antipodalRegret == 0.0);
        CHECK(r.ceilingGain == 0.0);
    }

    // ---- refusals ----
    {
        ViewCostMatrix empty;
        ViewTableResult r;
        err.clear();
        CHECK(!AnalyzeViewTable(axes, empty, r, err));
        CHECK(!err.empty());
        ViewCostMatrix bad = Flat({n0});
        bad.Ray(2, 0) = std::numeric_limits<double>::quiet_NaN();
        CHECK(!AnalyzeViewTable(axes, bad, r, err));
        ViewCostMatrix zero = Flat({n0});
        zero.staticRay[0] = 0.0;
        CHECK(!AnalyzeViewTable(axes, zero, r, err));
    }

    std::printf("pivb_view_table: %d checks, %d failures\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}
