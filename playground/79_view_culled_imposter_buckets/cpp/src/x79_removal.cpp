// Idea 79 (view-culled imposter buckets): per-entry triangle removal, the open-part veto, and the kept-triangle tree.
// The contract is x79_contract.hpp; the plan is .ignore/implementation/plan_view_culled_imposter_buckets.md, section 4.

#include "x79_contract.hpp"

#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::x79 {

namespace {

struct Vec3d {
    double x = 0.0;
    double y = 0.0;
    double z = 0.0;
};

Vec3d ToDouble(Vector3 v) noexcept {
    return Vec3d{ static_cast<double>(v.x), static_cast<double>(v.y), static_cast<double>(v.z) };
}

Vec3d Sub(const Vec3d& a, const Vec3d& b) noexcept {
    return Vec3d{ a.x - b.x, a.y - b.y, a.z - b.z };
}

Vec3d Cross(const Vec3d& a, const Vec3d& b) noexcept {
    return Vec3d{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}

double Dot(const Vec3d& a, const Vec3d& b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

double ClampDouble(double v, double lo, double hi) noexcept {
    return v < lo ? lo : (v > hi ? hi : v);
}

} // namespace

void MarkBackfaceRemoval(std::span<const Triangle> tris, std::span<const std::uint8_t> closedTriangle, Vector3 centre,
                         float radius, std::span<std::uint8_t> removeTri) noexcept {
    const std::size_t n = tris.size();
    // Contract: sizes must equal tris.size(). A mismatch is a caller bug; writing nothing avoids out-of-range access.
    if (closedTriangle.size() != n || removeTri.size() != n) return;

    const Vec3d c = ToDouble(centre);
    const double r = static_cast<double>(radius);
    for (std::size_t t = 0; t < n; ++t) {
        removeTri[t] = 0;
        if (closedTriangle[t] == 0) continue;

        const Vec3d v0 = ToDouble(tris[t].v0);
        const Vec3d e1 = Sub(ToDouble(tris[t].v1), v0);
        const Vec3d e2 = Sub(ToDouble(tris[t].v2), v0);
        const Vec3d cr = Cross(e1, e2);
        const double len = std::sqrt(Dot(cr, cr));
        // A zero-length (or non-finite) cross has no usable normal: the triangle is kept.
        if (!(len > 0.0)) continue;

        const Vec3d nrm{ cr.x / len, cr.y / len, cr.z / len };
        const double side = Dot(nrm, Sub(c, v0)) + r;
        if (side < 0.0) removeTri[t] = 1;
    }
}

void MarkGroupRemoval(const Groups& groups, std::span<const std::uint8_t> removeGroup,
                      std::span<std::uint8_t> removeTri) noexcept {
    const std::size_t n = groups.groupOf.size();
    if (removeTri.size() != n) return;

    for (std::size_t t = 0; t < n; ++t) {
        const std::uint32_t g = groups.groupOf[t];
        const bool inRange = g < removeGroup.size() && g < groups.desc.size();
        const bool remove = inRange && removeGroup[g] != 0 && groups.desc[g].removable != 0;
        removeTri[t] = remove ? 1 : 0;
    }
}

void AddGroupRemoval(const Groups& groups, std::span<const std::uint8_t> removeGroup,
                     std::span<std::uint8_t> removeTri) noexcept {
    const std::size_t n = groups.groupOf.size();
    if (removeTri.size() != n) return;

    // Only sets entries: a triangle already marked by MarkBackfaceRemoval stays marked.
    for (std::size_t t = 0; t < n; ++t) {
        const std::uint32_t g = groups.groupOf[t];
        const bool inRange = g < removeGroup.size() && g < groups.desc.size();
        const bool remove = inRange && removeGroup[g] != 0 && groups.desc[g].removable != 0;
        if (remove) removeTri[t] = 1;
    }
}

void ApplyBallVeto(const Topology& topo, Vector3 centre, float radius, std::span<std::uint8_t> removeTri) noexcept {
    const std::size_t componentCount = topo.componentBox.size();
    const std::size_t n = std::min(removeTri.size(), topo.componentOf.size());

    // One flag per component, set when the component's box meets the ball.
    std::vector<std::uint8_t> vetoed(componentCount, 0);
    const Vec3d c = ToDouble(centre);
    const double r = static_cast<double>(radius);
    const double r2 = r * r;
    for (std::size_t k = 0; k < componentCount; ++k) {
        const BoundingBox& box = topo.componentBox[k];
        const Vec3d lo = ToDouble(box.min);
        const Vec3d hi = ToDouble(box.max);
        const double qx = ClampDouble(c.x, lo.x, hi.x);
        const double qy = ClampDouble(c.y, lo.y, hi.y);
        const double qz = ClampDouble(c.z, lo.z, hi.z);
        const Vec3d d{ c.x - qx, c.y - qy, c.z - qz };
        if (Dot(d, d) <= r2) vetoed[k] = 1;
    }

    for (std::size_t t = 0; t < n; ++t) {
        const std::uint32_t comp = topo.componentOf[t];
        if (comp < componentCount && vetoed[comp] != 0) removeTri[t] = 0;
    }
}

bool BuildKeptTree(std::span<const BoundingBox> boxes, std::span<const Triangle> tris,
                   std::span<const std::uint8_t> removeTri, const TreeParams& params, CountedTree& out,
                   std::string& why) {
    const std::size_t n = tris.size();
    if (boxes.size() != n || removeTri.size() != n) {
        why = "BuildKeptTree: boxes, tris and removeTri sizes differ";
        return false;
    }

    // Kept ids in ascending order, with their boxes in the same order.
    std::vector<std::uint32_t> ids;
    std::vector<BoundingBox> keptBoxes;
    ids.reserve(n);
    keptBoxes.reserve(n);
    for (std::size_t t = 0; t < n; ++t) {
        if (removeTri[t] != 0) continue;
        ids.push_back(static_cast<std::uint32_t>(t));
        keptBoxes.push_back(boxes[t]);
    }
    if (ids.empty()) {
        why = "nothing kept";
        return false;
    }

    spatial::ExportInputs in{};
    in.triangles = tris; // BuildCountedBvhIndex reads only the boxes
    in.objectBoxes = keptBoxes;
    in.bucketSize = params.bucket;
    in.maxDepth = params.maxDepth;
    in.binCount = params.bins;
    in.traversalCost = params.ct;
    in.intersectionCost = params.ci;
    const spatial::ExportResult r = spatial::BuildCountedBvhIndex(in, out);
    if (!r.ok()) {
        why = "BuildCountedBvhIndex: " + r.reason;
        return false;
    }

    // Validate in subset space (object ids 0 .. keptCount-1), then map to global triangle ids.
    std::string vwhy;
    if (!spatial::ValidateCountedTree(out, ids.size(), &vwhy)) {
        why = "ValidateCountedTree: " + vwhy;
        return false;
    }
    for (std::uint32_t& prim : out.primIndices) {
        if (prim >= ids.size()) {
            why = "BuildKeptTree: primitive id outside the kept set";
            return false;
        }
        prim = ids[prim];
    }
    return true;
}

std::uint64_t TreeBytes(const CountedTree& tree) noexcept {
    return static_cast<std::uint64_t>(tree.nodes.size()) * 40u +
           static_cast<std::uint64_t>(tree.primIndices.size()) * 4u;
}

} // namespace nosp::x79
