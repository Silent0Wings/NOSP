#pragma once

// Idea 104 (a learned draw order for early depth rejection): the pure helpers of tool nosp_x104_draw_order. Nothing here
// touches raylib, GL or the file system; the tool reads and writes the files and passes their bytes in.
// Plan: .ignore/implementation/plan_occlusion_draw_order.md, sections 3 and 4.

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::x104 {

/// Fragment steps of the timed fixed-cost shader when --shader-steps is not given (plan: 64 dependent steps per pixel).
inline constexpr std::uint32_t kDefaultShaderSteps = 64;

/// Stamps carry a group in 24 bits (the colour's red, green and blue). Groups 0 .. kMaxStampGroups - 1 fit.
inline constexpr std::uint32_t kMaxStampGroups = (1u << 24) - 1u;

/// One --order NAME=PATH argument: a group order per view, read from PATH.
struct OrderArg {
    std::string name;
    std::string path;
};

/// NAME=PATH with NAME in [A-Za-z0-9_.-]+ and a non-empty PATH (a drive-letter path is kept whole).
[[nodiscard]] bool ParseOrderArg(const std::string& text, OrderArg& out, std::string& err);

/// Little-endian int32 values read from raw bytes: exactly \p expected of them, or false with \p err.
[[nodiscard]] bool ParseInt32Bytes(const std::string& bytes, std::size_t expected, std::vector<std::int32_t>& out,
                                   std::string& err);

/// Little-endian float32 bytes of \p values, appended to \p out after clearing it.
void FloatsToBytes(std::span<const float> values, std::string& out);

/// Every row of \p orders (\p views rows of \p groups values, row-major) is a permutation of 0 .. groups - 1. False with
/// \p err naming the first row that is not.
[[nodiscard]] bool ValidateOrderRows(std::span<const std::int32_t> orders, std::size_t views, std::size_t groups,
                                     std::string& err);

/// The triangles of each group: offsets has groups + 1 entries, members has one entry per triangle, in ascending triangle
/// id within a group. Every value of \p groupOf must be below \p groups.
void BuildGroupMembers(std::span<const std::uint32_t> groupOf, std::size_t groups, std::vector<std::uint32_t>& offsets,
                       std::vector<std::uint32_t>& members);

/// The triangle ids in the draw order of one view: the members of each group, the groups taken in the rank order of
/// \p rowOrder. \p out is cleared, then filled; reserve it to the triangle count first.
void OrderedTriangles(std::span<const std::uint32_t> offsets, std::span<const std::uint32_t> members,
                      std::span<const std::int32_t> rowOrder, std::vector<std::uint32_t>& out);

/// The stamp of a group is group + 1, so 0 means no group (the background). Stamp to colour and back, through the three
/// colour bytes red, green, blue (little-endian).
[[nodiscard]] std::uint32_t GroupStamp(std::uint32_t group) noexcept;
void StampRgb(std::uint32_t stamp, std::uint8_t rgb[3]) noexcept;
[[nodiscard]] std::uint32_t StampFromRgb(const std::uint8_t* rgb) noexcept;

/// The number of pixels with a non-zero stamp.
[[nodiscard]] std::uint64_t CoveredPixels(std::span<const std::uint32_t> stamps) noexcept;

/// Adds one to counts[stamp - 1] for every stamp above 0, and returns the covered count in \p covered. False when a stamp
/// is above counts.size() (counts must be zeroed by the caller).
[[nodiscard]] bool CountStamps(std::span<const std::uint32_t> stamps, std::span<std::uint32_t> counts,
                               std::uint64_t& covered) noexcept;

/// Per view, the sum of the group pixel counts over each tree node: out[v * nodes + n] adds groupPixels[v * groups + g] for
/// every group g with nodeOfGroup[g] == n. A value of -1 names no node (the group adds nothing). False, with out
/// unspecified, when a size is wrong or a node index is below -1 or not below \p nodes.
[[nodiscard]] bool SumByNode(std::span<const float> groupPixels, std::size_t views, std::size_t groups,
                             std::span<const std::int32_t> nodeOfGroup, std::size_t nodes, std::span<float> out);

/// Fragments that pass the depth test in the depth-only pass, divided by the covered pixels. NaN when nothing is covered.
[[nodiscard]] double Overdraw(std::uint64_t samplesPassed, std::uint64_t coveredPixels) noexcept;

/// Vertex shader of both programs: the mvp transform, and the vertex colour passed to the fragment stage without
/// interpolation (every vertex of a triangle carries the same group stamp).
inline constexpr const char* kStampVertexSource = R"GLSL(#version 330
in vec3 vertexPosition;
in vec4 vertexColor;
uniform mat4 mvp;
flat out vec4 fragStamp;
void main()
{
    fragStamp = vertexColor;
    gl_Position = mvp*vec4(vertexPosition, 1.0);
}
)GLSL";

/// Fragment shader of the stamp pass: writes the group stamp colour (labels, coverage and overdraw).
inline constexpr const char* kStampFragmentSource = R"GLSL(#version 330
flat in vec4 fragStamp;
out vec4 finalColor;
void main()
{
    finalColor = vec4(fragStamp.rgb, 1.0);
}
)GLSL";

/// Fragment shader of the timed draws (GLSL 330): \p steps dependent fract() steps per pixel, the result written to the
/// colour so the loop cannot be removed. The step count is baked into the source.
[[nodiscard]] std::string BuildCostFragmentSource(std::uint32_t steps);

} // namespace nosp::x104
