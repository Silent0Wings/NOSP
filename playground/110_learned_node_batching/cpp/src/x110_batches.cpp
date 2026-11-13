// Idea 110: the batch table (plan section 3.3). Host code only.

#include "x110_batches.hpp"

#include <algorithm>
#include <cstdint>
#include <fstream>
#include <limits>
#include <vector>

namespace nosp::x110 {

bool BatchTable::Load(const std::string& path, std::uint32_t views, std::uint32_t groups, std::string& error) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        error = "cannot open " + path;
        return false;
    }
    const std::size_t count = static_cast<std::size_t>(views) * groups;
    const std::size_t bytes = count * sizeof(std::int32_t);
    std::vector<std::int32_t> values(count);
    in.read(reinterpret_cast<char*>(values.data()), static_cast<std::streamsize>(bytes));
    if (static_cast<std::size_t>(in.gcount()) != bytes) {
        error = path + " is shorter than " + std::to_string(views) + " x " + std::to_string(groups) + " int32";
        return false;
    }
    if (in.peek() != std::ifstream::traits_type::eof()) {
        error = path + " is longer than " + std::to_string(views) + " x " + std::to_string(groups) + " int32";
        return false;
    }
    if (!Assign(views, groups, values)) {
        error = path + " holds a batch id below -1";
        return false;
    }
    return true;
}

bool BatchTable::Assign(std::uint32_t views, std::uint32_t groups, std::span<const std::int32_t> values) {
    if (values.size() != static_cast<std::size_t>(views) * groups) return false;
    for (const std::int32_t id : values) {
        if (id < -1) return false;
    }
    ids_.assign(values.begin(), values.end());
    views_ = views;
    groups_ = groups;
    return true;
}

std::size_t BatchTable::BuildRuns(std::uint32_t view, std::vector<std::uint32_t>& order,
                                  std::vector<BatchRun>& runs) const {
    order.clear();
    runs.clear();
    if (view >= views_) return 0;
    const std::int32_t* row = ids_.data() + static_cast<std::size_t>(view) * groups_;
    for (std::uint32_t g = 0; g < groups_; ++g) {
        if (row[g] >= 0) order.push_back(g);
    }
    std::sort(order.begin(), order.end(), [row](std::uint32_t a, std::uint32_t b) {
        return row[a] != row[b] ? row[a] < row[b] : a < b;
    });
    for (std::size_t i = 0; i < order.size();) {
        const std::int32_t id = row[order[i]];
        std::size_t j = i;
        while (j < order.size() && row[order[j]] == id) ++j;
        runs.push_back(BatchRun{static_cast<std::uint32_t>(i), static_cast<std::uint32_t>(j - i), id});
        i = j;
    }
    return runs.size();
}

std::uint64_t BatchTable::KeptTriangles(std::uint32_t view, std::span<const std::uint32_t> triangles) const {
    if (view >= views_ || triangles.size() != groups_) return 0;
    const std::int32_t* row = ids_.data() + static_cast<std::size_t>(view) * groups_;
    std::uint64_t sum = 0;
    for (std::uint32_t g = 0; g < groups_; ++g) {
        if (row[g] >= 0) sum += triangles[g];
    }
    return sum;
}

}  // namespace nosp::x110
