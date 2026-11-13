#pragma once

// Idea 112 (a material and state sort learned together with the draw order): the order of one view's draw set, as pure
// header-only functions. Mirrors state_sort_order_core.py (state_sort_order, learned_order, count_switches) so the
// Python tests and the tool agree on the same order. Plan: .ignore/implementation/plan_state_sort_order.md, sections 3.1
// and 3.5.
//
// Allocation: the orders are built once per view and arm, before that view's timed block. The caller reserves `out` once
// (reserve to the group count) and calls clear() before each order, so no heap allocation runs inside a timed draw.

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <span>
#include <string>
#include <vector>

namespace nosp::x112 {

/// One arm of the tool: "NAME=statesort" (the baseline) or "NAME=learned:PATH" (float32 keys, one row per view).
struct ArmSpec {
    std::string name;
    bool learned = false;
    std::string keysPath;
};

/// Parses an --arm value. False with \p err for a bad name, an unknown kind, or a learned arm without a path.
[[nodiscard]] inline bool ParseArmSpec(const std::string& text, ArmSpec& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || eq == 0) {
        err = "--arm needs NAME=KIND, got '" + text + "'";
        return false;
    }
    spec.name = text.substr(0, eq);
    const std::string kind = text.substr(eq + 1);
    if (kind == "statesort") {
        spec.learned = false;
        spec.keysPath.clear();
        return true;
    }
    const std::string prefix = "learned:";
    if (kind.rfind(prefix, 0) == 0 && kind.size() > prefix.size()) {
        spec.learned = true;
        spec.keysPath = kind.substr(prefix.size());
        return true;
    }
    err = "--arm kind must be statesort or learned:PATH, got '" + kind + "'";
    return false;
}

/// Baseline order (plan 3.1): the draw set sorted by shader, then texture, then distance (front to back); ties by index.
/// `out` is overwritten; its capacity is kept.
inline void StateSortOrder(std::span<const std::uint32_t> drawSet, std::span<const std::int32_t> shader,
                           std::span<const std::int32_t> texture, std::span<const float> distance,
                           std::vector<std::uint32_t>& out) {
    out.assign(drawSet.begin(), drawSet.end());
    std::sort(out.begin(), out.end(), [&](std::uint32_t a, std::uint32_t b) {
        if (shader[a] != shader[b]) return shader[a] < shader[b];
        if (texture[a] != texture[b]) return texture[a] < texture[b];
        if (distance[a] != distance[b]) return distance[a] < distance[b];
        return a < b;
    });
}

/// Learned order (plan 3.1): the draw set sorted by the network's key, ascending; ties by index. `keys` is the view's row
/// of the float32 keys file (one value per group). `out` is overwritten; its capacity is kept.
inline void LearnedOrder(std::span<const std::uint32_t> drawSet, std::span<const float> keys,
                         std::vector<std::uint32_t>& out) {
    out.assign(drawSet.begin(), drawSet.end());
    std::sort(out.begin(), out.end(), [&](std::uint32_t a, std::uint32_t b) {
        if (keys[a] != keys[b]) return keys[a] < keys[b];
        return a < b;
    });
}

/// State switches of an order: consecutive draws whose (shader, texture) differ (plan 3.5).
[[nodiscard]] inline std::uint32_t CountSwitches(std::span<const std::uint32_t> order, std::span<const std::int32_t> shader,
                                                 std::span<const std::int32_t> texture) {
    std::uint32_t n = 0;
    for (std::size_t i = 1; i < order.size(); ++i) {
        const std::uint32_t a = order[i - 1];
        const std::uint32_t b = order[i];
        if (shader[a] != shader[b] || texture[a] != texture[b]) ++n;
    }
    return n;
}

/// Reads exactly \p count little-endian elements of T from a raw binary file. False with \p err when the file is missing
/// or its size differs (a file of another size is never read partly).
template <typename T>
[[nodiscard]] inline bool ReadBinary(const std::string& path, std::size_t count, std::vector<T>& out, std::string& err) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    const std::streamsize bytes = in.tellg();
    if (bytes < 0 || static_cast<std::size_t>(bytes) != count * sizeof(T)) {
        err = path + " holds " + std::to_string(static_cast<long long>(bytes)) + " bytes, expected " +
              std::to_string(count * sizeof(T));
        return false;
    }
    in.seekg(0, std::ios::beg);
    out.resize(count);
    if (count > 0 && !in.read(reinterpret_cast<char*>(out.data()), static_cast<std::streamsize>(count * sizeof(T)))) {
        err = "short read of " + path;
        return false;
    }
    return true;
}

}  // namespace nosp::x112
