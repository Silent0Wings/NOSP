// Idea 120: binary loaders for the tool's inputs. Declarations: x120_io.hpp. Layouts: plan section 3.4.

#include "x120_io.hpp"

#include <algorithm>
#include <cstring>
#include <fstream>
#include <iterator>

namespace nosp::x120 {

namespace {

bool ReadBytes(const std::string& path, std::vector<char>& bytes, std::string& error) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        error = "cannot open " + path;
        return false;
    }
    bytes.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

}  // namespace

bool ReadTree(const std::string& path, TreeData& out, std::string& error) {
    std::vector<char> bytes;
    if (!ReadBytes(path, bytes, error)) return false;
    if (bytes.size() < sizeof(std::int32_t)) {
        error = path + ": shorter than the node count";
        return false;
    }
    std::int32_t n = 0;
    std::memcpy(&n, bytes.data(), sizeof n);
    if (n <= 0) {
        error = path + ": node count " + std::to_string(n) + " is not positive";
        return false;
    }
    const auto nodes = static_cast<std::size_t>(n);
    const std::size_t want = sizeof(std::int32_t) * (1 + 3 * nodes) + sizeof(float) * (6 * nodes);
    if (bytes.size() != want) {
        error = path + ": " + std::to_string(bytes.size()) + " bytes, expected " + std::to_string(want) + " for " +
                std::to_string(n) + " nodes";
        return false;
    }
    const char* p = bytes.data() + sizeof(std::int32_t);
    auto take_ints = [&](std::vector<std::int32_t>& v) {
        v.resize(nodes);
        std::memcpy(v.data(), p, sizeof(std::int32_t) * nodes);
        p += sizeof(std::int32_t) * nodes;
    };
    auto take_floats = [&](std::vector<float>& v, std::size_t count) {
        v.resize(count);
        std::memcpy(v.data(), p, sizeof(float) * count);
        p += sizeof(float) * count;
    };
    take_ints(out.left);
    take_ints(out.right);
    take_ints(out.group);
    take_floats(out.box_min, 3 * nodes);
    take_floats(out.box_max, 3 * nodes);

    out.groups = 0;
    for (std::size_t k = 0; k < nodes; ++k) {
        const bool leaf = out.left[k] < 0;
        if (leaf != (out.right[k] < 0)) {
            error = path + ": node " + std::to_string(k) + " has one child";
            return false;
        }
        if (leaf) {
            if (out.group[k] < 0) {
                error = path + ": leaf " + std::to_string(k) + " has no group";
                return false;
            }
            out.groups = std::max(out.groups, static_cast<std::size_t>(out.group[k]) + 1);
        } else {
            if (out.group[k] != -1 || out.left[k] <= static_cast<std::int32_t>(k) ||
                out.right[k] <= static_cast<std::int32_t>(k) || out.left[k] >= n || out.right[k] >= n) {
                error = path + ": inner node " + std::to_string(k) + " has a bad child id or group";
                return false;
            }
        }
    }
    if (out.groups == 0) {
        error = path + ": no leaf";
        return false;
    }
    return true;
}

bool ReadFloats(const std::string& path, std::size_t unit, std::vector<float>& out, std::string& error) {
    std::vector<char> bytes;
    if (!ReadBytes(path, bytes, error)) return false;
    if (bytes.size() % sizeof(float) != 0 || (bytes.size() / sizeof(float)) % unit != 0) {
        error = path + ": size is not a whole number of " + std::to_string(unit) + " float32 per row";
        return false;
    }
    out.resize(bytes.size() / sizeof(float));
    std::memcpy(out.data(), bytes.data(), bytes.size());
    return true;
}

}  // namespace nosp::x120
