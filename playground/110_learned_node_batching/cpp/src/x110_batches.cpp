// Idea 110: the draw lists (plan section 3.3, second redesign). Host code only.

#include "x110_batches.hpp"

#include <fstream>
#include <iterator>
#include <limits>

namespace nosp::x110 {

bool DrawLists::Load(const std::string& path, std::uint32_t views, std::uint32_t groups, std::string& error) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        error = "cannot open " + path;
        return false;
    }
    std::vector<std::int32_t> stream;
    std::int32_t value = 0;
    while (in.read(reinterpret_cast<char*>(&value), sizeof value)) stream.push_back(value);
    if (in.gcount() != 0) {  // the last read was partial: the file is not a whole number of int32 values
        error = path + " is not a whole number of int32 values";
        return false;
    }
    return Assign(views, groups, stream, error);
}

bool DrawLists::Assign(std::uint32_t views, std::uint32_t groups, std::span<const std::int32_t> stream, std::string& error) {
    views_.assign(views, View{});
    groups_ = groups;
    std::size_t at = 0;
    const auto need = [&](std::size_t n) { return at + n <= stream.size(); };
    for (std::uint32_t v = 0; v < views; ++v) {
        if (!need(1) || stream[at] < 0) {
            error = "draw lists end early or hold a negative draw count at view " + std::to_string(v);
            return false;
        }
        const std::int32_t ndraws = stream[at++];
        View& view = views_[v];
        for (std::int32_t d = 0; d < ndraws; ++d) {
            if (!need(1) || stream[at] < 1) {
                error = "a draw of view " + std::to_string(v) + " has no members";
                return false;
            }
            const std::int32_t count = stream[at++];
            if (!need(static_cast<std::size_t>(count))) {
                error = "draw lists of view " + std::to_string(v) + " are shorter than their counts";
                return false;
            }
            Draw draw;
            draw.offset = static_cast<std::uint32_t>(view.members.size());
            draw.count = static_cast<std::uint32_t>(count);
            for (std::int32_t k = 0; k < count; ++k) {
                const std::int32_t g = stream[at++];
                if (g < 0 || static_cast<std::uint32_t>(g) >= groups) {
                    error = "group " + std::to_string(g) + " of view " + std::to_string(v) + " is outside 0.." +
                            std::to_string(groups - 1);
                    return false;
                }
                view.members.push_back(static_cast<std::uint32_t>(g));
            }
            view.draws.push_back(draw);
        }
    }
    if (at != stream.size()) {
        error = "draw lists hold " + std::to_string(stream.size() - at) + " values after the last view";
        return false;
    }
    return true;
}

std::span<const Draw> DrawLists::Draws(std::uint32_t view) const {
    if (view >= views_.size()) return {};
    return views_[view].draws;
}

std::span<const std::uint32_t> DrawLists::Members(std::uint32_t view) const {
    if (view >= views_.size()) return {};
    return views_[view].members;
}

}  // namespace nosp::x110
