// Idea 114: glGetString for the renderer and vendor report. Own translation unit (see x114_gl_info.hpp).

#include "x114_gl_info.hpp"

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif

#include <GL/gl.h> // GL 1.1 entry points; opengl32.lib is linked by CMakeLists.txt

namespace nosp::x114 {
namespace {

std::string GlText(GLenum name) {
    const auto* text = reinterpret_cast<const char*>(glGetString(name));
    return text != nullptr ? std::string(text) : std::string("unknown");
}

} // namespace

std::string GlRendererText() { return GlText(GL_RENDERER); }

std::string GlVendorText() { return GlText(GL_VENDOR); }

} // namespace nosp::x114
