#pragma once

// Idea 105 (predictive loading of tree nodes for scenes larger than GPU memory): the GL calls the upload timing needs, as
// two free functions. Plan: .ignore/implementation/plan_occlusion_streaming_prefetch.md, sections 3 and 4. Idea 92's
// x92_gl_timer.hpp, reduced to the sync and report calls: the upload timer uses steady_clock, not GL time queries.
//
// Every function here needs a live window and its GL context.

#include <string>

namespace nosp::x105 {

// GL enums used by the renderer report (values from the OpenGL 3.3 headers).
inline constexpr unsigned int kGlVendor = 0x1F00;
inline constexpr unsigned int kGlRenderer = 0x1F01;

/// glFinish, from opengl32. Blocks until the GPU has finished the uploads issued before it.
void GlFinish() noexcept;

/// glGetString as text ("unknown" when the driver returns null).
[[nodiscard]] std::string GlString(unsigned int name);

} // namespace nosp::x105
