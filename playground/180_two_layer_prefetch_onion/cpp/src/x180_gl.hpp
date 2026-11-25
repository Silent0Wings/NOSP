// Idea 180: three more OpenGL entry points for the lean network run (several runs in one pass, and the vertex-stage
// pass). Header only. The copied layer (x149_gl.hpp / x149_gl.cpp) stays byte-identical to winner 165's; these are
// loaded beside it, by name, through the same GLFW loader.
#pragma once

#include "x149_gl.hpp"

#include <string>

extern "C" void (*glfwGetProcAddress(const char* procname))(void);

namespace nosp::x149 {

struct GlExtra {
    void (*Uniform3fv)(GLint, GLsizei, const GLfloat*) = nullptr;
    void (*Uniform1uiv)(GLint, GLsizei, const GLuint*) = nullptr;
    void (*DrawArraysInstanced)(GLenum, GLint, GLsizei, GLsizei) = nullptr;
};

inline GlExtra glx;

inline constexpr GLenum kPoints = 0x0000, kRasterizerDiscard = 0x8C89;

/// Loads the three entry points. False, with the first missing name in \p error.
inline bool LoadGlExtra(std::string& error) {
    glx.Uniform3fv = reinterpret_cast<void (*)(GLint, GLsizei, const GLfloat*)>(glfwGetProcAddress("glUniform3fv"));
    glx.Uniform1uiv = reinterpret_cast<void (*)(GLint, GLsizei, const GLuint*)>(glfwGetProcAddress("glUniform1uiv"));
    glx.DrawArraysInstanced =
        reinterpret_cast<void (*)(GLenum, GLint, GLsizei, GLsizei)>(glfwGetProcAddress("glDrawArraysInstanced"));
    if (glx.Uniform3fv == nullptr) { error = "GL entry point unavailable: glUniform3fv"; return false; }
    if (glx.Uniform1uiv == nullptr) { error = "GL entry point unavailable: glUniform1uiv"; return false; }
    if (glx.DrawArraysInstanced == nullptr) { error = "GL entry point unavailable: glDrawArraysInstanced"; return false; }
    return true;
}

} // namespace nosp::x149
