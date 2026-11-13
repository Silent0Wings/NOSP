#pragma once

// Idea 114: the renderer and vendor strings of the current GL context, for the header of the tool's report (the RTX 3080 check
// of plan section 2). Kept in its own translation unit so the GL 1.1 header does not meet raylib's GL loader.

#include <string>

namespace nosp::x114 {

/// glGetString(GL_RENDERER) as text ("unknown" when the driver returns null). Needs a current GL context.
[[nodiscard]] std::string GlRendererText();

/// glGetString(GL_VENDOR) as text ("unknown" when the driver returns null). Needs a current GL context.
[[nodiscard]] std::string GlVendorText();

} // namespace nosp::x114
