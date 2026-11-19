// Idea 104: the pure helpers of tool nosp_x104_draw_order. Declarations and the contract: x104_draw_order.hpp.
// Plan: .ignore/implementation/plan_occlusion_draw_order.md, sections 3 and 4.

#include "x104_draw_order.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>
#include <limits>

namespace nosp::x104 {

namespace {

bool IsNameChar(char c) noexcept {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.';
}

std::uint32_t ReadLittleU32(const std::uint8_t* p) noexcept {
    return static_cast<std::uint32_t>(p[0]) | (static_cast<std::uint32_t>(p[1]) << 8) |
           (static_cast<std::uint32_t>(p[2]) << 16) | (static_cast<std::uint32_t>(p[3]) << 24);
}

} // namespace

bool ParseOrderArg(const std::string& text, OrderArg& out, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || eq == 0 || eq + 1 >= text.size()) {
        err = "--order needs NAME=PATH: " + text;
        return false;
    }
    const std::string name = text.substr(0, eq);
    if (!std::all_of(name.begin(), name.end(), IsNameChar)) {
        err = "--order name must be [A-Za-z0-9_.-]+: " + text;
        return false;
    }
    out.name = name;
    out.path = text.substr(eq + 1);
    return true;
}

bool ParseInt32Bytes(const std::string& bytes, std::size_t expected, std::vector<std::int32_t>& out, std::string& err) {
    if (bytes.size() != expected * 4) {
        err = "file has " + std::to_string(bytes.size()) + " bytes, expected " + std::to_string(expected * 4);
        return false;
    }
    const auto* p = reinterpret_cast<const std::uint8_t*>(bytes.data());
    out.resize(expected);
    for (std::size_t i = 0; i < expected; ++i) out[i] = static_cast<std::int32_t>(ReadLittleU32(p + 4 * i));
    return true;
}

void FloatsToBytes(std::span<const float> values, std::string& out) {
    out.clear();
    out.reserve(values.size() * 4);
    for (const float v : values) {
        const std::uint32_t u = std::bit_cast<std::uint32_t>(v);
        for (int k = 0; k < 4; ++k) out.push_back(static_cast<char>((u >> (8 * k)) & 0xFFu));
    }
}

bool ValidateOrderRows(std::span<const std::int32_t> orders, std::size_t views, std::size_t groups, std::string& err) {
    if (orders.size() != views * groups) {
        err = "order has " + std::to_string(orders.size()) + " values, expected " + std::to_string(views * groups);
        return false;
    }
    std::vector<std::uint8_t> seen(groups);
    for (std::size_t v = 0; v < views; ++v) {
        std::fill(seen.begin(), seen.end(), std::uint8_t{ 0 });
        for (std::size_t g = 0; g < groups; ++g) {
            const std::int32_t x = orders[v * groups + g];
            if (x < 0 || static_cast<std::size_t>(x) >= groups || seen[static_cast<std::size_t>(x)] != 0) {
                err = "order row " + std::to_string(v) + " is not a permutation of 0.." + std::to_string(groups - 1);
                return false;
            }
            seen[static_cast<std::size_t>(x)] = 1;
        }
    }
    return true;
}

void BuildGroupMembers(std::span<const std::uint32_t> groupOf, std::size_t groups, std::vector<std::uint32_t>& offsets,
                       std::vector<std::uint32_t>& members) {
    offsets.assign(groups + 1, 0u);
    for (const std::uint32_t g : groupOf) ++offsets[g + 1];
    for (std::size_t g = 0; g < groups; ++g) offsets[g + 1] += offsets[g];
    std::vector<std::uint32_t> cursor(offsets.begin(), offsets.end() - 1);
    members.resize(groupOf.size());
    for (std::size_t t = 0; t < groupOf.size(); ++t) {
        members[cursor[groupOf[t]]++] = static_cast<std::uint32_t>(t);
    }
}

void OrderedTriangles(std::span<const std::uint32_t> offsets, std::span<const std::uint32_t> members,
                      std::span<const std::int32_t> rowOrder, std::vector<std::uint32_t>& out) {
    out.clear();
    for (const std::int32_t g : rowOrder) {
        const auto group = static_cast<std::size_t>(g);
        for (std::uint32_t k = offsets[group]; k < offsets[group + 1]; ++k) out.push_back(members[k]);
    }
}

std::uint32_t GroupStamp(std::uint32_t group) noexcept { return group + 1u; }

void StampRgb(std::uint32_t stamp, std::uint8_t rgb[3]) noexcept {
    rgb[0] = static_cast<std::uint8_t>(stamp & 0xFFu);
    rgb[1] = static_cast<std::uint8_t>((stamp >> 8) & 0xFFu);
    rgb[2] = static_cast<std::uint8_t>((stamp >> 16) & 0xFFu);
}

std::uint32_t StampFromRgb(const std::uint8_t* rgb) noexcept {
    return static_cast<std::uint32_t>(rgb[0]) | (static_cast<std::uint32_t>(rgb[1]) << 8) |
           (static_cast<std::uint32_t>(rgb[2]) << 16);
}

std::uint64_t CoveredPixels(std::span<const std::uint32_t> stamps) noexcept {
    std::uint64_t covered = 0;
    for (const std::uint32_t s : stamps) covered += (s != 0u) ? 1u : 0u;
    return covered;
}

bool CountStamps(std::span<const std::uint32_t> stamps, std::span<std::uint32_t> counts, std::uint64_t& covered) noexcept {
    covered = 0;
    for (const std::uint32_t s : stamps) {
        if (s == 0u) continue;
        if (static_cast<std::size_t>(s) > counts.size()) return false;
        ++counts[s - 1u];
        ++covered;
    }
    return true;
}

bool SumByNode(std::span<const float> groupPixels, std::size_t views, std::size_t groups,
               std::span<const std::int32_t> nodeOfGroup, std::size_t nodes, std::span<float> out) {
    if (groupPixels.size() != views * groups || nodeOfGroup.size() != groups || out.size() != views * nodes) return false;
    for (const std::int32_t n : nodeOfGroup) {
        if (n < -1 || (n >= 0 && static_cast<std::size_t>(n) >= nodes)) return false;
    }
    std::fill(out.begin(), out.end(), 0.0f);
    for (std::size_t v = 0; v < views; ++v) {
        for (std::size_t g = 0; g < groups; ++g) {
            const std::int32_t n = nodeOfGroup[g];
            if (n < 0) continue;
            out[v * nodes + static_cast<std::size_t>(n)] += groupPixels[v * groups + g];
        }
    }
    return true;
}

double Overdraw(std::uint64_t samplesPassed, std::uint64_t coveredPixels) noexcept {
    if (coveredPixels == 0) return std::numeric_limits<double>::quiet_NaN();
    return static_cast<double>(samplesPassed) / static_cast<double>(coveredPixels);
}

std::string BuildCostFragmentSource(std::uint32_t steps) {
    std::string src = "#version 330\n"
                      "out vec4 finalColor;\n"
                      "void main()\n"
                      "{\n"
                      "    float x = gl_FragCoord.x*0.0009765625 + gl_FragCoord.y*0.00048828125;\n"
                      "    for (int i = 0; i < ";
    src += std::to_string(steps);
    src += "; ++i)\n"
           "    {\n"
           "        x = fract(x*1.6180339 + 0.3141592);\n"
           "    }\n"
           "    finalColor = vec4(x, x, x, 1.0);\n"
           "}\n";
    return src;
}

} // namespace nosp::x104
