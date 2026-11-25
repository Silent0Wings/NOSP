// Idea 180: screenshots of the frame an arm drew (untimed; --mode shots only).
#pragma once

#include <cstdint>
#include <string>

namespace nosp::x180 {

/// Reads the depth of the currently bound framebuffer (\p width x \p height) and writes it as a grey PNG: near is
/// bright, far is darker, background (nothing drawn) is black. A part that was wrongly hidden shows as a black gap
/// or as the surface behind it. Returns the number of covered pixels in \p covered. False with \p error on failure.
bool SaveDepthPng(const std::string& path, int width, int height, std::uint64_t& covered, std::string& error);

} // namespace nosp::x180
