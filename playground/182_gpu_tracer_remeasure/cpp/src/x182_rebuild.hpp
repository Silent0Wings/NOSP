// Idea 182: rebuild a winner's tree the winner's way, as a CountedTree, by CALLING the engine's builders
// (build/nosp_core.lib). Nothing of a winner is edited or copied in place; the one piece that is a copy is idea 75's
// join (C++ cannot be imported), taken from idea 80's timer, which copied it from winner 75.
//
// No winner stores its trees on disk, so a tree is rebuilt from its recipe and proved equal by the counted cost it
// gives on the winner's recorded views (the tool's --count mode; the flow compares with the winner's record).
//
// One line of the trees file: `id,kind,arg,...`
//   sah,<bucket>,<depth>,<bins>      BuildCountedSahTree (winners 75/81: 4,48,16; winner 14's flatbvh-sah: 8,12,16;
//                                    the default SAH of winners 47, 56, 61, 62 is 4,48,16)
//   plain,<bucket>,<depth>,<bins>    BuildCountedBvhIndex over every triangle (75/81: 4,48,16; 14's bvh-index: 8,12,16)
//   joined,<plane>,<bucket>,<bins>   winner 75's tree: AxisFamily(50) plane 0..152, a bvh-index subtree on each side
//   rootsplit,<axis>,<t>             winners 56/62 (and 14's oracle): SplitPlane::AxisAligned(axis, scene bounds, t),
//                                    SplitConstrainedBuilder::BuildWithSplit (SAH below), ExportFlatBvh
//   planes,<view>,<n:axis:t;...>     winners 47/61: up to 7 axis planes in label heap order, resolved for that view
//                                    (ResolveFamilyTree), BuildWithSplitTree (SAH below), ExportFlatBvh
//   tiny                             winner 14's tinybvh entrant: BuildCountedTinyBvh
//   brute                            one leaf with every triangle (no structure: the cost ceiling), BuildCountedBruteForce
//   copy,<id>                        a second, separate copy of another tree (the A/A control)
//   file,<path>                      a tree written by another tool (idea 181): WriteTreeFile's format
// A plane the splitter rejects gives status `rejected`; the arm then traces the tree named as its fallback.
#pragma once

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <numeric>
#include <span>
#include <sstream>
#include <string>
#include <vector>

namespace nosp::x182 {

using namespace nosp::spatial;

enum class BuildStatus { Ok, Rejected, Failed };

struct TreeSpec {
    std::string id;
    std::string kind;
    std::vector<std::string> args;
};

struct RebuildContext {
    std::span<const Triangle> tris;
    std::span<const BoundingBox> boxes;                 ///< per-triangle boxes, mesh order
    BoundingBox sceneBounds{};                          ///< the winner's scene bounds (provenance) or the tight bounds
    float minTriangleRatio = MeshSplitter::kDefaultMinTriangleRatio;
    float ct = 1.0f, ci = 1.2f;
    const std::vector<FamilyCandidate>* axisCandidates = nullptr;  ///< AxisFamily(50), for `joined`
    const std::vector<nosp::camera::OrbitPose>* poses = nullptr;   ///< for `planes`
    BuildArena* arena = nullptr;
};

inline constexpr std::size_t kPlaneCount = 153;  // AxisFamily(50): 3 * (50 + 1)

inline std::vector<std::string> SplitOn(const std::string& line, char sep) {
    std::vector<std::string> out;
    std::stringstream ss(line);
    for (std::string tok; std::getline(ss, tok, sep);) {
        while (!tok.empty() && (tok.back() == '\r' || tok.back() == ' ')) tok.pop_back();
        out.push_back(tok);
    }
    return out;
}

inline bool ToU32(const std::string& s, std::uint32_t& out) {
    if (s.empty() || s[0] == '-' || s[0] == '+') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v > 0xFFFFFFFFull) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

inline bool ToFloat(const std::string& s, float& out) {
    char* end = nullptr;
    const float v = std::strtof(s.c_str(), &end);
    if (end == s.c_str() || *end != '\0') return false;
    out = v;
    return true;
}

inline std::vector<FamilyCandidate> AxisCandidates(std::span<const Triangle> tris) {
    const AxisFamily family(50);
    std::vector<FamilyCandidate> cands(family.CandidateCount());
    Camera3D camera{};  // the axis family reads no camera
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const FamilyContext ctx{ camera, bounds, tris, nullptr, MeshSplitter::kDefaultMinTriangleRatio };
    family.Generate(ctx, cands);
    return cands;
}

namespace detail {

inline ExportInputs Inputs(const RebuildContext& c, std::span<const BoundingBox> boxes, std::uint32_t bucket,
                           std::uint32_t depth, std::uint32_t bins) {
    ExportInputs in{};
    in.triangles = c.tris;
    in.objectBoxes = boxes;
    in.bucketSize = bucket;
    in.maxDepth = depth;
    in.binCount = bins;
    in.traversalCost = c.ct;
    in.intersectionCost = c.ci;
    return in;
}

inline BoundingBox UnionBox(const BoundingBox& a, const BoundingBox& b) noexcept {
    BoundingBox o = a;
    o.min.x = std::min(a.min.x, b.min.x);
    o.min.y = std::min(a.min.y, b.min.y);
    o.min.z = std::min(a.min.z, b.min.z);
    o.max.x = std::max(a.max.x, b.max.x);
    o.max.y = std::max(a.max.y, b.max.y);
    o.max.z = std::max(a.max.z, b.max.z);
    return o;
}

/// Idea 75's join (copy of nosp_x80_timer.cpp's JoinSubtrees): \p low is the first child, \p high the second, under
/// a new root whose axis is \p axis.
inline bool JoinSubtrees(const CountedTree& low, std::span<const std::uint32_t> lowIds, const CountedTree& high,
                         std::span<const std::uint32_t> highIds, int axis, CountedTree& out, std::string& why) {
    if (low.nodes.empty() || high.nodes.empty()) { why = "a subtree is empty"; return false; }
    const std::size_t na = low.nodes.size();
    const std::size_t nb = high.nodes.size();
    const std::uint32_t offA = 2;
    const std::uint32_t offB = static_cast<std::uint32_t>(na) + 1;
    const std::uint32_t primShiftB = static_cast<std::uint32_t>(low.primIndices.size());
    out.nodes.assign(1 + na + nb, CountedNode{});
    out.primIndices.clear();
    out.primIndices.reserve(low.primIndices.size() + high.primIndices.size());
    for (const std::uint32_t p : low.primIndices) {
        if (p >= lowIds.size()) { why = "low subtree primitive id out of range"; return false; }
        out.primIndices.push_back(lowIds[p]);
    }
    for (const std::uint32_t p : high.primIndices) {
        if (p >= highIds.size()) { why = "high subtree primitive id out of range"; return false; }
        out.primIndices.push_back(highIds[p]);
    }
    const auto place = [&](const CountedTree& sub, std::uint32_t slotOfRoot, std::uint32_t offset, std::uint32_t primShift) {
        for (std::size_t j = 0; j < sub.nodes.size(); ++j) {
            CountedNode n = sub.nodes[j];
            if (n.childCount > 0) n.firstChild += offset;
            else n.firstPrim += primShift;
            out.nodes[(j == 0) ? slotOfRoot : j + offset] = n;
        }
    };
    place(low, 1u, offA, 0u);
    place(high, 2u, offB, primShiftB);
    CountedNode& root = out.nodes[0];
    root.box = UnionBox(out.nodes[1].box, out.nodes[2].box);
    root.firstChild = 1;
    root.childCount = 2;
    root.axis = static_cast<std::uint8_t>(axis);
    out.maxChildren = 2;
    out.maxDepth = 1u + std::max(low.maxDepth, high.maxDepth);
    return true;
}

inline bool BvhIndexOver(const RebuildContext& c, std::span<const std::uint32_t> ids, std::uint32_t bucket,
                         std::uint32_t bins, CountedTree& out, std::string& why) {
    std::vector<BoundingBox> sub;
    sub.reserve(ids.size());
    for (const std::uint32_t id : ids) sub.push_back(c.boxes[id]);
    const ExportResult r = BuildCountedBvhIndex(Inputs(c, sub, bucket, 48, bins), out);
    if (!r.ok()) { why = "BuildCountedBvhIndex: " + r.reason; return false; }
    return true;
}

inline BuildStatus Exported(const FlatBVH& bvh, CountedTree& out, std::string& why) {
    if (!HasUsableRoot(bvh)) { why = "the builder fell back to a single leaf"; return BuildStatus::Rejected; }
    const ExportResult r = ExportFlatBvh(bvh, out);
    if (!r.ok()) { why = "ExportFlatBvh: " + r.reason; return BuildStatus::Failed; }
    return BuildStatus::Ok;
}

}  // namespace detail

// ---- the tree file (another tool's tree, e.g. idea 181's) -------------------------------------------------------

inline constexpr char kTreeMagic[8] = { 'X', '1', '8', '2', 'T', 'R', 'E', 'E' };

/// File: magic, u32 version (1), u32 node count, u32 prim count, u32 max depth, the 40-byte CountedNodes, the ids.
inline bool WriteTreeFile(const std::string& path, const CountedTree& t) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) return false;
    const std::uint32_t head[4] = { 1u, static_cast<std::uint32_t>(t.nodes.size()),
                                    static_cast<std::uint32_t>(t.primIndices.size()), t.maxDepth };
    bool ok = std::fwrite(kTreeMagic, 1, 8, f) == 8 && std::fwrite(head, 4, 4, f) == 4;
    ok = ok && std::fwrite(t.nodes.data(), sizeof(CountedNode), t.nodes.size(), f) == t.nodes.size();
    ok = ok && std::fwrite(t.primIndices.data(), 4, t.primIndices.size(), f) == t.primIndices.size();
    return std::fclose(f) == 0 && ok;
}

inline bool ReadTreeFile(const std::string& path, CountedTree& t, std::string& why) {
    std::FILE* f = std::fopen(path.c_str(), "rb");
    if (f == nullptr) { why = "cannot open " + path; return false; }
    char magic[8];
    std::uint32_t head[4] = {};
    bool ok = std::fread(magic, 1, 8, f) == 8 && std::equal(magic, magic + 8, kTreeMagic) && std::fread(head, 4, 4, f) == 4;
    ok = ok && head[0] == 1u && head[1] > 0u && head[1] < 0x10000000u && head[2] < 0x40000000u;
    if (ok) {
        t.nodes.resize(head[1]);
        t.primIndices.resize(head[2]);
        ok = std::fread(t.nodes.data(), sizeof(CountedNode), t.nodes.size(), f) == t.nodes.size() &&
             std::fread(t.primIndices.data(), 4, t.primIndices.size(), f) == t.primIndices.size();
        t.maxDepth = head[3];
        t.maxChildren = 2;
    }
    std::fclose(f);
    if (!ok) why = path + " is not a version 1 tree file";
    return ok;
}

// ---- checks before upload ----------------------------------------------------------------------------------------

/// The engine's validator, then two checks of this idea: every triangle id appears exactly once, and every parent's
/// box holds its children's boxes.
inline bool CheckTree(const CountedTree& t, std::size_t triangles, std::string& why) {
    std::string vwhy;
    if (!ValidateCountedTree(t, triangles, &vwhy)) { why = "ValidateCountedTree: " + vwhy; return false; }
    std::vector<std::uint8_t> seen(triangles, 0);
    for (const CountedNode& n : t.nodes) {
        if (n.childCount == 0) {
            for (std::uint32_t k = 0; k < n.primCount; ++k) {
                const std::uint32_t id = t.primIndices[n.firstPrim + k];
                if (id >= triangles) { why = "a leaf names a triangle that does not exist"; return false; }
                if (seen[id]++ != 0) { why = "triangle " + std::to_string(id) + " appears in two leaves"; return false; }
            }
            continue;
        }
        for (std::uint32_t c = 0; c < n.childCount; ++c) {
            const BoundingBox& b = t.nodes[n.firstChild + c].box;
            const bool inside = b.min.x >= n.box.min.x && b.min.y >= n.box.min.y && b.min.z >= n.box.min.z &&
                                b.max.x <= n.box.max.x && b.max.y <= n.box.max.y && b.max.z <= n.box.max.z;
            const bool empty = b.min.x > b.max.x || b.min.y > b.max.y || b.min.z > b.max.z;
            if (!inside && !empty) { why = "a child box leaves its parent's box"; return false; }
        }
    }
    for (std::size_t i = 0; i < triangles; ++i) {
        if (seen[i] != 1) { why = "triangle " + std::to_string(i) + " is in no leaf"; return false; }
    }
    return true;
}

// ---- the builders --------------------------------------------------------------------------------------------------

/// Builds the tree of \p spec. `copy` and `file` are resolved by the caller (they need the other trees and no mesh).
inline BuildStatus Rebuild(const RebuildContext& c, const TreeSpec& spec, CountedTree& out, std::string& why) {
    const auto& a = spec.args;
    std::uint32_t u0 = 0, u1 = 0, u2 = 0;
    if (spec.kind == "sah" || spec.kind == "plain") {
        if (a.size() != 3 || !ToU32(a[0], u0) || !ToU32(a[1], u1) || !ToU32(a[2], u2) || u0 == 0 || u2 < 2) {
            why = spec.kind + " needs bucket,depth,bins";
            return BuildStatus::Failed;
        }
        const ExportInputs in = detail::Inputs(c, c.boxes, u0, u1, u2);
        const ExportResult r = spec.kind == "sah" ? BuildCountedSahTree(in, out) : BuildCountedBvhIndex(in, out);
        if (!r.ok()) { why = spec.kind + ": " + r.reason; return BuildStatus::Failed; }
        return BuildStatus::Ok;
    }
    if (spec.kind == "brute") {
        const ExportResult r = BuildCountedBruteForce(c.boxes, out);
        if (!r.ok()) { why = "brute: " + r.reason; return BuildStatus::Failed; }
        return BuildStatus::Ok;
    }
    if (spec.kind == "tiny") {
        const ExportResult r = BuildCountedTinyBvh(detail::Inputs(c, c.boxes, 8, 12, 16), out);
        if (!r.ok()) { why = "tiny: " + r.reason; return BuildStatus::Failed; }
        return BuildStatus::Ok;
    }
    if (spec.kind == "joined") {
        if (a.size() != 3 || !ToU32(a[0], u0) || !ToU32(a[1], u1) || !ToU32(a[2], u2) || u0 >= kPlaneCount || u1 == 0 ||
            c.axisCandidates == nullptr || c.axisCandidates->size() != kPlaneCount) {
            why = "joined needs plane (0..152),bucket,bins";
            return BuildStatus::Failed;
        }
        const FamilyCandidate& cand = (*c.axisCandidates)[u0];
        const int axis = static_cast<int>(cand.params[0]);
        std::vector<std::uint32_t> idx(c.tris.size());
        std::iota(idx.begin(), idx.end(), 0u);
        std::uint32_t leftCount = 0;  // the h >= 0 (high-coordinate) side
        MeshSplitter::ClassifyTriangles(cand.plane, c.tris, idx, leftCount);
        const std::uint32_t rightCount = static_cast<std::uint32_t>(c.tris.size()) - leftCount;
        if (MeshSplitter::ValidateSplit(leftCount, rightCount) != SplitReject::None) {
            why = "the splitter rejects this plane";
            return BuildStatus::Rejected;
        }
        std::vector<std::uint32_t> highIds(idx.begin(), idx.begin() + leftCount);
        std::vector<std::uint32_t> lowIds(idx.begin() + leftCount, idx.end());
        std::sort(highIds.begin(), highIds.end());
        std::sort(lowIds.begin(), lowIds.end());
        CountedTree low, high;
        if (!detail::BvhIndexOver(c, lowIds, u1, u2, low, why) || !detail::BvhIndexOver(c, highIds, u1, u2, high, why)) {
            return BuildStatus::Failed;
        }
        return detail::JoinSubtrees(low, lowIds, high, highIds, axis, out, why) ? BuildStatus::Ok : BuildStatus::Failed;
    }
    if (spec.kind == "rootsplit") {
        float t = 0.0f;
        if (a.size() != 2 || !ToU32(a[0], u0) || u0 > 2 || !ToFloat(a[1], t) || c.arena == nullptr) {
            why = "rootsplit needs axis (0..2),t";
            return BuildStatus::Failed;
        }
        const SplitPlane plane = SplitPlane::AxisAligned(static_cast<int>(u0), c.sceneBounds, t);
        std::vector<std::uint32_t> idx(c.tris.size());
        std::iota(idx.begin(), idx.end(), 0u);
        std::uint32_t left = 0;
        MeshSplitter::ClassifyTriangles(plane, c.tris, idx, left);
        const std::uint32_t right = static_cast<std::uint32_t>(c.tris.size()) - left;
        if (MeshSplitter::ValidateSplit(left, right, c.minTriangleRatio) != SplitReject::None) {
            why = "the splitter rejects this plane";
            return BuildStatus::Rejected;
        }
        const FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplit(c.tris, plane, BuildConfig{}, *c.arena);
        return detail::Exported(bvh, out, why);
    }
    if (spec.kind == "planes") {
        if (a.size() != 2 || !ToU32(a[0], u0) || c.poses == nullptr || u0 >= c.poses->size() || c.arena == nullptr) {
            why = "planes needs view,node:axis:t;... and the poses";
            return BuildStatus::Failed;
        }
        std::array<FamilyTreeNode, kFamilyTreeInternalNodes> nodes{};
        for (const std::string& item : SplitOn(a[1], ';')) {
            if (item.empty()) continue;
            const std::vector<std::string> f = SplitOn(item, ':');
            std::uint32_t node = 0, axis = 0;
            float t = 0.0f;
            if (f.size() != 3 || !ToU32(f[0], node) || node >= kFamilyTreeInternalNodes || !ToU32(f[1], axis) || axis > 2 ||
                !ToFloat(f[2], t) || nodes[node].present) {
                why = "planes: bad or repeated node '" + item + "'";
                return BuildStatus::Failed;
            }
            nodes[node].present = true;
            nodes[node].familyId = kFamilyIdAxis;
            nodes[node].params = { static_cast<float>(axis), t, 0.0f, 0.0f };
        }
        for (std::uint32_t n = 1; n < kFamilyTreeInternalNodes; ++n) {
            if (nodes[n].present && !nodes[(n - 1) / 2].present) { why = "planes: a node under an absent parent"; return BuildStatus::Failed; }
        }
        const ResolvedFamilyTree resolved =
            ResolveFamilyTree(c.tris, (*c.poses)[u0].camera,
                              std::span<const FamilyTreeNode, kFamilyTreeInternalNodes>(nodes), c.minTriangleRatio);
        BuildConfig cfg{};
        cfg.minTriangleRatio = c.minTriangleRatio;
        const FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplitTree(c.tris, resolved.builder, cfg, *c.arena);
        return detail::Exported(bvh, out, why);
    }
    why = "unknown tree kind '" + spec.kind + "'";
    return BuildStatus::Failed;
}

}  // namespace nosp::x182
