// Idea 105: glFinish and glGetString. Declarations and the contract: x105_gl_sync.hpp.
// Plan: .ignore/implementation/plan_occlusion_streaming_prefetch.md, sections 3 and 4.

#include "x105_gl_sync.hpp"

// glFinish and glGetString are GL 1.1, exported by opengl32 (the same declarations as idea 92's x92_gl_timer.cpp, kept out of
// <GL/gl.h> so the Windows headers stay out of this file). Global scope: they have C linkage.
#if defined(_WIN32)
extern "C" __declspec(dllimport) void __stdcall glFinish(void);
extern "C" __declspec(dllimport) const unsigned char* __stdcall glGetString(unsigned int name);
#else
extern "C" void glFinish(void);
extern "C" const unsigned char* glGetString(unsigned int name);
#endif

namespace nosp::x105 {

void GlFinish() noexcept { glFinish(); }

std::string GlString(unsigned int name) {
    const unsigned char* s = glGetString(name);
    return s != nullptr ? std::string(reinterpret_cast<const char*>(s)) : std::string("unknown");
}

} // namespace nosp::x105
