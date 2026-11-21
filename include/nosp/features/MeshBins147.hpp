// Winner 147's normal bins as a CPU port (batch 2, unit U6). Read from winning_ideas/147_one_mesh_table_normal_bins/
// cpp/src/nosp_x147_table_normal_bins.cpp (BuildBinLayout, ClassifyGroups, MakeCone, BuildBinRanges). Each group's
// triangles are sorted into k normal bins (6 = dominant axis and sign) at build time; inside every group the bins
// and an always-drawn tail (degenerate triangles and triangles of open components) are kept in one index buffer.
// Per frame: every group is classed for the eye from its normal cone (SSE2, 4 groups per step), then the kept groups
// emit their ranges: an all-front group is its whole range, an all-back group only its tail, a mixed group each bin
// that is not all-back. The bin test is conservative: a bin is skipped only when every triangle in it faces away.
//
// Nothing here draws or needs a GL context.
#pragma once

#include "nosp/Core.hpp"
#include "nosp/features/StoredTable168Io.hpp" // StoredRun168
#include "nosp/spatial/TraversalKernel.hpp"   // Triangle

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::features {

inline constexpr std::uint32_t kBins147 = 6; ///< the winner's config: dominant axis and sign

/// A normal cone on a bounding sphere (the winner's BinCone).
struct BinCone147 {
    float cx = 0.0f, cy = 0.0f, cz = 0.0f;
    float ax = 0.0f, ay = 0.0f, az = 1.0f;
    float cosT = 0.0f, sinT = 1.0f;
    float r = 0.0f;
};

/// The cones of all groups as nine float arrays (structure of arrays, padded to a multiple of 4).
struct ConeTable147 {
    std::vector<float> cx, cy, cz, ax, ay, az, cosT, sinT, r;
    [[nodiscard]] std::size_t Padded() const noexcept { return cx.size(); }
};

/// One cullable bin of a group: its cone and its index range in the binned buffer (elements).
struct BinEntry147 {
    BinCone147 cone;
    std::uint32_t firstIndex = 0;
    std::uint32_t indexCount = 0;
};

/// One group: its whole index range, its bins [binBegin, binEnd) and its always-drawn tail (elements).
struct GroupWalk147 {
    std::uint32_t firstIndex = 0;
    std::uint32_t indexCount = 0;
    std::uint32_t binBegin = 0;
    std::uint32_t binEnd = 0;
    std::uint32_t tailFirst = 0;
    std::uint32_t tailCount = 0;
};

/// A group of the group-ordered triangles: its first triangle position and its triangle count.
struct GroupSpan147 {
    std::uint32_t firstTriangle = 0;
    std::uint32_t triangles = 0;
};

/// The binned layout of one mesh, built once.
struct BinLayout147 {
    std::vector<std::uint32_t> order; ///< per binned triangle, its group-order triangle position
    std::vector<GroupWalk147> walk;   ///< per group
    std::vector<BinEntry147> bins;    ///< the non-empty cullable bins, group by group
    ConeTable147 groupCone;           ///< per group, the cone of its cullable triangles (never when it has none)
    std::size_t alwaysTriangles = 0;  ///< triangles in the always-drawn tails
    std::size_t bytes = 0;            ///< CPU bytes of this layout (as allocated)

    /// The most ranges one frame can emit: one per bin, one per tail, one per group (a whole run merges).
    [[nodiscard]] std::size_t MaxRanges() const noexcept { return bins.size() + walk.size() + 1; }
};

/// Builds the layout of one mesh. \p tris are the triangles in group order (group g is the span \p groups[g]);
/// \p closed is 1 per position when its component is closed. Bins: \p k normal bins; open triangles and degenerate
/// ones go to the always-drawn tail.
[[nodiscard]] BinLayout147 BuildBinLayout147(std::span<const spatial::Triangle> tris, std::span<const std::uint8_t> closed,
                                            std::span<const GroupSpan147> groups, std::uint32_t k, bool openAlways);

/// THE PER-FRAME WORK of the bins arm: classes every group for \p eye (SSE2), then walks the groups \p keep marks 1 and
/// writes their ranges (element first and count, adjacent ranges merged) into \p out (cleared first). \p side must hold
/// l.groupCone.Padded() bytes. Allocates nothing when out has capacity for l.MaxRanges().
void BuildBinRanges147(const BinLayout147& l, const std::uint8_t* keep, Vector3 eye, std::uint8_t* side,
                       std::vector<StoredRun168>& out) noexcept;

} // namespace nosp::features
