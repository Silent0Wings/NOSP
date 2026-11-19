#pragma once

// Idea 110 (learned batching of tree nodes per camera region): the draw lists the timed tool reads. Plan:
// .ignore/implementation/plan_learned_node_batching.md, section 3.3 (REDESIGNED 2026-11-13, second redesign). Host code only:
// no GL, no engine state.
//
// The flow writes one int32 stream per arm and mesh. For each view, in order: ndraws, then for each draw: count (>= 1), then
// count group indices (0..G-1). A draw is one node of the tree (or one leaf) and one material: it draws EVERY group under the
// node with that material, hidden ones too (the wasted triangles of a coarse batch). The tool draws each draw as one call.

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::x110 {

/// One draw call of a view: `count` group indices starting at `offset` in the view's member list.
struct Draw {
    std::uint32_t offset = 0;
    std::uint32_t count = 0;
};

class DrawLists {
public:
    /// Reads the int32 stream (little endian, as numpy writes it). False with `error` on an open, size, count or value failure.
    [[nodiscard]] bool Load(const std::string& path, std::uint32_t views, std::uint32_t groups, std::string& error);

    /// Takes the stream values directly (self-check and tests). False with `error` when the stream is malformed.
    [[nodiscard]] bool Assign(std::uint32_t views, std::uint32_t groups, std::span<const std::int32_t> stream, std::string& error);

    /// The draws of `view` (empty for an out-of-range view) and the group indices they draw, in draw order.
    [[nodiscard]] std::span<const Draw> Draws(std::uint32_t view) const;
    [[nodiscard]] std::span<const std::uint32_t> Members(std::uint32_t view) const;

    [[nodiscard]] std::uint32_t Views() const noexcept { return static_cast<std::uint32_t>(views_.size()); }
    [[nodiscard]] std::uint32_t Groups() const noexcept { return groups_; }

private:
    struct View {
        std::vector<Draw> draws;
        std::vector<std::uint32_t> members;
    };
    std::uint32_t groups_ = 0;
    std::vector<View> views_;
};

}  // namespace nosp::x110
