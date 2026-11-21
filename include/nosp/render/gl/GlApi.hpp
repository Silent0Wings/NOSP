// The few OpenGL 4.3 calls raylib's rlgl layer does not expose (plan_app_runnable_winners.md, step 1).
//
// The runnable winners use raylib for everything it has: the window and context, and through rlgl the
// shaders (graphics and compute), shader storage buffers, vertex arrays, framebuffers, depth textures and
// image binding (raylib built with OPENGL_VERSION 4.3). What rlgl lacks, and the winners depend on, is
// loaded here by name through rlGetProcAddress:
//   - GPU-written draw lists: glMultiDrawElementsIndirect and ...IndirectCount (GL 4.6 or the ARB version),
//     with glBindBuffer for the indirect and parameter targets;
//   - glMemoryBarrier between a compute pass and the draw that reads its output;
//   - GPU timer queries, for the live side-by-side costs;
//   - glTexParameteri, for the shadow map's compare mode.
// Replaces the scene winners' own 70-call layer (winning_ideas/*/cpp/src/x149_gl.*, which stays as it is).
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

namespace nosp::render::gl {

using GLenum = unsigned int;
using GLuint = unsigned int;
using GLint = int;
using GLsizei = int;
using GLbitfield = unsigned int;
using GLintptr = std::ptrdiff_t;

/// The loaded entry points. One instance per process (`gl::api`), filled by Load().
struct Api {
    void (*BindBuffer)(GLenum, GLuint) = nullptr;
    void (*MultiDrawElementsIndirect)(GLenum, GLenum, const void*, GLsizei, GLsizei) = nullptr;
    /// GL 4.6 core or ARB_indirect_parameters.
    void (*MultiDrawElementsIndirectCount)(GLenum, GLenum, const void*, GLintptr, GLsizei, GLsizei) = nullptr;
    void (*MemoryBarrier)(GLbitfield) = nullptr;
    void (*GenQueries)(GLsizei, GLuint*) = nullptr;
    void (*DeleteQueries)(GLsizei, const GLuint*) = nullptr;
    void (*BeginQuery)(GLenum, GLuint) = nullptr;
    void (*EndQuery)(GLenum) = nullptr;
    void (*GetQueryObjectiv)(GLuint, GLenum, GLint*) = nullptr;
    void (*GetQueryObjectui64v)(GLuint, GLenum, std::uint64_t*) = nullptr;
    void (*TexParameteri)(GLenum, GLenum, GLint) = nullptr;
    bool loaded = false;
};

extern Api api;

/// Checks the context is OpenGL 4.3 (rlGetVersion) and loads the calls above. Call after InitWindow.
/// False, with the reason in \p error (the version, or the first missing name).
[[nodiscard]] bool Load(std::string& error);

/// GPU time of a span of commands, read back a few frames later so the CPU never waits on the GPU.
class GpuTimer {
public:
    GpuTimer() = default;
    ~GpuTimer();
    GpuTimer(const GpuTimer&) = delete;
    GpuTimer& operator=(const GpuTimer&) = delete;

    void Begin();
    void End();
    /// Microseconds of the newest finished span; negative until one has finished.
    [[nodiscard]] double LastMicroseconds();

private:
    static constexpr int kRing = 4;
    GLuint queries_[kRing] = {};
    bool pending_[kRing] = {};
    int next_ = 0;
    bool created_ = false;
    bool open_ = false;
    double lastUs_ = -1.0;
};

inline constexpr GLenum kTimeElapsed = 0x88BF, kQueryResult = 0x8866, kQueryResultAvailable = 0x8867;
inline constexpr GLenum kIndirectBuffer = 0x8F3F, kParameterBuffer = 0x80EE, kElementBuffer = 0x8893;
inline constexpr GLenum kTriangles = 0x0004, kUnsignedInt = 0x1405;
inline constexpr GLbitfield kStorageBarrier = 0x2000, kCommandBarrier = 0x40, kFetchBarrier = 0x8;
inline constexpr GLenum kTexture2D = 0x0DE1;
inline constexpr GLenum kCompareMode = 0x884C, kCompareRefToTexture = 0x884E, kCompareFunc = 0x884D, kLequal = 0x0203;

} // namespace nosp::render::gl
