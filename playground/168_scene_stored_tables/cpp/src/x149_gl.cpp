// Idea 149: OpenGL loader and program helper. See x149_gl.hpp.
#include "x149_gl.hpp"

#include <vector>

// The loader of GLFW, linked statically into raylib.lib (same declaration as glfw3.h).
extern "C" void (*glfwGetProcAddress(const char* procname))(void);

namespace nosp::x149 {

Gl gl;

bool LoadGl(std::string& error) {
#define X149_LOAD(ret, name, args) \
    gl.name = reinterpret_cast<ret (*) args>(glfwGetProcAddress("gl" #name)); \
    if (gl.name == nullptr) { error = "GL entry point unavailable: gl" #name; return false; }
    X149_GL_FUNCTIONS(X149_LOAD)
#undef X149_LOAD
    using CountFn = void (*)(GLenum, GLenum, const void*, GLintptr, GLsizei, GLsizei);
    gl.MultiDrawElementsIndirectCount = reinterpret_cast<CountFn>(glfwGetProcAddress("glMultiDrawElementsIndirectCount"));
    if (gl.MultiDrawElementsIndirectCount == nullptr) {
        gl.MultiDrawElementsIndirectCount =
            reinterpret_cast<CountFn>(glfwGetProcAddress("glMultiDrawElementsIndirectCountARB"));
    }
    using MultiFn = void (*)(GLenum, const GLsizei*, GLenum, const void* const*, GLsizei);
    gl.MultiDrawElements = reinterpret_cast<MultiFn>(glfwGetProcAddress("glMultiDrawElements"));
    return true;
}

std::string WithDefines(const char* source, const std::string& defines) {
    std::string src = source;
    const std::size_t eol = src.find('\n');
    if (eol != std::string::npos) src.insert(eol + 1, defines);
    return src;
}

GLuint MakeProgram(std::initializer_list<std::pair<GLenum, std::string>> stages, std::string& error) {
    const GLuint program = gl.CreateProgram();
    for (const auto& [stage, text] : stages) {
        const GLuint shader = gl.CreateShader(stage);
        const GLchar* src = text.c_str();
        gl.ShaderSource(shader, 1, &src, nullptr);
        gl.CompileShader(shader);
        GLint ok = 0;
        gl.GetShaderiv(shader, kCompileStatus, &ok);
        if (ok == 0) {
            std::vector<GLchar> log(8192, 0);
            gl.GetShaderInfoLog(shader, static_cast<GLsizei>(log.size() - 1), nullptr, log.data());
            error = std::string("shader compile failed: ") + log.data();
            return 0;
        }
        gl.AttachShader(program, shader);
        gl.DeleteShader(shader);
    }
    gl.LinkProgram(program);
    GLint ok = 0;
    gl.GetProgramiv(program, kLinkStatus, &ok);
    if (ok == 0) {
        std::vector<GLchar> log(8192, 0);
        gl.GetProgramInfoLog(program, static_cast<GLsizei>(log.size() - 1), nullptr, log.data());
        error = std::string("program link failed: ") + log.data();
        return 0;
    }
    return program;
}

} // namespace nosp::x149
