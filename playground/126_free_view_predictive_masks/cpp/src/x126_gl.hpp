#pragma once

// Idea 126: OpenGL helpers of the free-view tool. Everything beyond GL 1.1 is loaded through glfwGetProcAddress (raylib links
// GLFW statically), as idea 121 does. Owners need a live window: destroy them before CloseWindow. Plan: .ignore/implementation/
// plan_free_view_predictive_masks.md, sections 3 and 4.
//
// This tool builds raylib at OpenGL 4.3 (cpp/CMakeLists.txt): the mask network runs in compute shaders (x126_gpu.hpp).
// Persistent mapping (glBufferStorage with GL_MAP_PERSISTENT_BIT) needs GL 4.4: the back-face ring uses it when the driver
// gives a 4.4 or newer context, else glBufferSubData on two buffers with fences (MeshBuffers::Persistent() says which one
// ran; the tool reports it in its header).

#include "x126_core.hpp"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#if defined(_WIN32)
#define NOSP_X126_GLAPI __stdcall
#else
#define NOSP_X126_GLAPI
#endif

namespace nosp::x126 {

using GLenum = unsigned int;
using GLbitfield = unsigned int;
using GLuint = unsigned int;
using GLint = int;
using GLsizei = int;
using GLboolean = unsigned char;
using GLfloat = float;
using GLchar = char;
using GLsizeiptr = std::ptrdiff_t;
using GLintptr = std::ptrdiff_t;
using GLuint64 = std::uint64_t;
struct GLsyncOpaque;
using GLsync = GLsyncOpaque*;

/// The entry points this tool calls. Filled by LoadGlApi.
struct GlApi {
    GLuint(NOSP_X126_GLAPI* glCreateShader)(GLenum) = nullptr;
    void(NOSP_X126_GLAPI* glShaderSource)(GLuint, GLsizei, const GLchar* const*, const GLint*) = nullptr;
    void(NOSP_X126_GLAPI* glCompileShader)(GLuint) = nullptr;
    void(NOSP_X126_GLAPI* glGetShaderiv)(GLuint, GLenum, GLint*) = nullptr;
    void(NOSP_X126_GLAPI* glGetShaderInfoLog)(GLuint, GLsizei, GLsizei*, GLchar*) = nullptr;
    GLuint(NOSP_X126_GLAPI* glCreateProgram)() = nullptr;
    void(NOSP_X126_GLAPI* glAttachShader)(GLuint, GLuint) = nullptr;
    void(NOSP_X126_GLAPI* glLinkProgram)(GLuint) = nullptr;
    void(NOSP_X126_GLAPI* glGetProgramiv)(GLuint, GLenum, GLint*) = nullptr;
    void(NOSP_X126_GLAPI* glGetProgramInfoLog)(GLuint, GLsizei, GLsizei*, GLchar*) = nullptr;
    void(NOSP_X126_GLAPI* glUseProgram)(GLuint) = nullptr;
    GLint(NOSP_X126_GLAPI* glGetUniformLocation)(GLuint, const GLchar*) = nullptr;
    void(NOSP_X126_GLAPI* glUniformMatrix4fv)(GLint, GLsizei, GLboolean, const GLfloat*) = nullptr;
    void(NOSP_X126_GLAPI* glUniform1i)(GLint, GLint) = nullptr;
    void(NOSP_X126_GLAPI* glGenVertexArrays)(GLsizei, GLuint*) = nullptr;
    void(NOSP_X126_GLAPI* glBindVertexArray)(GLuint) = nullptr;
    void(NOSP_X126_GLAPI* glGenBuffers)(GLsizei, GLuint*) = nullptr;
    void(NOSP_X126_GLAPI* glBindBuffer)(GLenum, GLuint) = nullptr;
    void(NOSP_X126_GLAPI* glBufferData)(GLenum, GLsizeiptr, const void*, GLenum) = nullptr;
    void(NOSP_X126_GLAPI* glBufferSubData)(GLenum, GLintptr, GLsizeiptr, const void*) = nullptr;
    void(NOSP_X126_GLAPI* glBufferStorage)(GLenum, GLsizeiptr, const void*, GLbitfield) = nullptr; // optional (GL 4.4)
    void*(NOSP_X126_GLAPI* glMapBufferRange)(GLenum, GLintptr, GLsizeiptr, GLbitfield) = nullptr; // optional (GL 4.4)
    GLboolean(NOSP_X126_GLAPI* glUnmapBuffer)(GLenum) = nullptr;                                  // optional (GL 4.4)
    void(NOSP_X126_GLAPI* glVertexAttribPointer)(GLuint, GLint, GLenum, GLboolean, GLsizei, const void*) = nullptr;
    void(NOSP_X126_GLAPI* glEnableVertexAttribArray)(GLuint) = nullptr;
    void(NOSP_X126_GLAPI* glGenFramebuffers)(GLsizei, GLuint*) = nullptr;
    void(NOSP_X126_GLAPI* glBindFramebuffer)(GLenum, GLuint) = nullptr;
    void(NOSP_X126_GLAPI* glGenRenderbuffers)(GLsizei, GLuint*) = nullptr;
    void(NOSP_X126_GLAPI* glBindRenderbuffer)(GLenum, GLuint) = nullptr;
    void(NOSP_X126_GLAPI* glRenderbufferStorage)(GLenum, GLenum, GLsizei, GLsizei) = nullptr;
    void(NOSP_X126_GLAPI* glFramebufferRenderbuffer)(GLenum, GLenum, GLenum, GLuint) = nullptr;
    GLenum(NOSP_X126_GLAPI* glCheckFramebufferStatus)(GLenum) = nullptr;
    void(NOSP_X126_GLAPI* glGenQueries)(GLsizei, GLuint*) = nullptr;
    void(NOSP_X126_GLAPI* glBeginQuery)(GLenum, GLuint) = nullptr;
    void(NOSP_X126_GLAPI* glEndQuery)(GLenum) = nullptr;
    void(NOSP_X126_GLAPI* glGetQueryObjectui64v)(GLuint, GLenum, GLuint64*) = nullptr;
    GLsync(NOSP_X126_GLAPI* glFenceSync)(GLenum, GLbitfield) = nullptr;
    GLenum(NOSP_X126_GLAPI* glClientWaitSync)(GLsync, GLbitfield, GLuint64) = nullptr;
    void(NOSP_X126_GLAPI* glDeleteSync)(GLsync) = nullptr;
    void(NOSP_X126_GLAPI* glMultiDrawElements)(GLenum, const GLsizei*, GLenum, const void* const*, GLsizei) = nullptr;
    // GL 4.3 (compute, storage buffers, indirect draws): optional here, required by GpuMaskNet::Create.
    void(NOSP_X126_GLAPI* glUniform1ui)(GLint, GLuint) = nullptr;
    void(NOSP_X126_GLAPI* glUniform1f)(GLint, GLfloat) = nullptr;
    void(NOSP_X126_GLAPI* glUniform3f)(GLint, GLfloat, GLfloat, GLfloat) = nullptr;
    void(NOSP_X126_GLAPI* glUniform1fv)(GLint, GLsizei, const GLfloat*) = nullptr;
    void(NOSP_X126_GLAPI* glDispatchCompute)(GLuint, GLuint, GLuint) = nullptr;
    void(NOSP_X126_GLAPI* glMemoryBarrier)(GLbitfield) = nullptr;
    void(NOSP_X126_GLAPI* glBindBufferBase)(GLenum, GLuint, GLuint) = nullptr;
    void(NOSP_X126_GLAPI* glGetBufferSubData)(GLenum, GLintptr, GLsizeiptr, void*) = nullptr;
    void(NOSP_X126_GLAPI* glClearBufferSubData)(GLenum, GLenum, GLintptr, GLsizeiptr, GLenum, GLenum, const void*) = nullptr;
    void(NOSP_X126_GLAPI* glMultiDrawElementsIndirect)(GLenum, GLenum, const void*, GLsizei, GLsizei) = nullptr;
    /// GL 4.6 or ARB_indirect_parameters; null when the driver lacks it (the draw then uses zero-count commands).
    void(NOSP_X126_GLAPI* glMultiDrawElementsIndirectCount)(GLenum, GLenum, const void*, GLintptr, GLsizei, GLsizei) = nullptr;
};

/// Loads every entry point above. False with \p error naming the missing required ones (the optional GL 4.4 ones may be
/// missing). Needs a current context.
[[nodiscard]] bool LoadGlApi(GlApi& api, std::string& error);

/// glGetString as text ("unknown" on null). GL 1.1, from opengl32. Needs a current context.
[[nodiscard]] std::string GlString(unsigned int name);

/// glFinish (GL 1.1). Used only outside the timed regions.
void GlFinish() noexcept;

/// True when the context is GL \p major.\p minor or newer.
[[nodiscard]] bool GlVersionAtLeast(const GlApi& gl, int major, int minor) noexcept;

/// Column-major view-projection matrix of \p pose: perspective (\p fovyDeg vertical field of view) times look-at.
void BuildViewProj(const Pose& pose, float fovyDeg, float aspect, float zNear, float zFar, float out[16]) noexcept;

/// The shader program and the offscreen target (RGBA8 colour, 24-bit depth) of both passes. Timed draws use a grey colour;
/// label draws write each cell's id + 1 as RGB, one byte per channel (0 = background).
class ViewRenderer {
public:
    ViewRenderer() = default;
    ~ViewRenderer() = default;
    ViewRenderer(const ViewRenderer&) = delete;
    ViewRenderer& operator=(const ViewRenderer&) = delete;

    /// Compiles the program and creates the target. False with \p error on a GL failure (the log is included).
    [[nodiscard]] bool Init(const GlApi& gl, int width, int height, std::string& error);

    /// Binds the target, sets the viewport and the depth test, and selects the pass: label (cull back faces, id colours) or
    /// timed (no culling, grey). The matrix is set with SetViewProj.
    void BeginPass(bool label) const noexcept;
    void SetViewProj(const float* m) const noexcept;
    /// Makes the draw program current again (a compute pass selects its own program).
    void UseProgram() const noexcept;
    void Clear() const noexcept;
    void EndPass() const noexcept;

    /// Reads the colour target (RGBA, width x height, bottom row first). Call after the pass, before EndPass.
    void ReadColor(std::vector<std::uint8_t>& rgba) const;

    /// glDrawElements of \p count indices from the bound element buffer (offset 0). Timed draw call.
    void DrawElements(GLsizei count) const noexcept;

    /// glMultiDrawElements of \p ranges ranges of the bound element buffer. Timed draw call.
    void DrawRanges(const int* counts, const void* const* offsets, int ranges) const noexcept;

    [[nodiscard]] int Width() const noexcept { return width_; }
    [[nodiscard]] int Height() const noexcept { return height_; }

private:
    const GlApi* gl_ = nullptr;
    GLuint program_ = 0;
    GLuint fbo_ = 0;
    GLuint colorRb_ = 0;
    GLuint depthRb_ = 0;
    GLint mvpLoc_ = -1;
    GLint labelLoc_ = -1;
    int width_ = 0;
    int height_ = 0;
};

/// One vertex buffer (interleaved x, y, z, id as floats: 16 bytes per vertex), one static element buffer and a ring of
/// element buffers for the back-face arm. Vao(0) reads the static buffer; Vao(1 + slot) the ring slot.
class MeshBuffers {
public:
    MeshBuffers() = default;
    ~MeshBuffers() = default; // Release() is called by the owner while the context is alive
    MeshBuffers(const MeshBuffers&) = delete;
    MeshBuffers& operator=(const MeshBuffers&) = delete;

    /// Creates the buffers. \p vertices4 holds 4 floats per vertex, \p staticIndices the static index list, \p ringCapacity
    /// the number of indices each of the two ring slots can hold (0: no ring).
    [[nodiscard]] bool Create(const GlApi& gl, const std::vector<float>& vertices4, const std::vector<std::uint32_t>& staticIndices,
                              std::size_t ringCapacity, std::string& error);

    void Release() noexcept;

    [[nodiscard]] GLuint Vao(std::size_t k) const noexcept { return vao_[k]; }

    /// Writes \p count indices into ring slot \p slot (0 or 1). Waits for the slot's fence first (see FenceWait).
    void UploadRing(std::size_t slot, const std::uint32_t* data, std::size_t count) noexcept;

    /// Records a fence after the GPU work that reads ring slot \p slot.
    void FenceSet(std::size_t slot) noexcept;

    /// Blocks until the fence of ring slot \p slot has signalled (returns at once when none is pending).
    void FenceWait(std::size_t slot) noexcept;

    /// True when the ring is persistently mapped (GL 4.4 path), false for the glBufferSubData fallback.
    [[nodiscard]] bool Persistent() const noexcept { return persistent_; }

    [[nodiscard]] std::size_t RingCapacity() const noexcept { return ringCapacity_; }

private:
    const GlApi* gl_ = nullptr;
    GLuint vbo_ = 0;
    GLuint vao_[3] = { 0, 0, 0 };
    GLuint ebo_[3] = { 0, 0, 0 };
    std::uint32_t* mapped_[2] = { nullptr, nullptr };
    GLsync fence_[2] = { nullptr, nullptr };
    std::size_t ringCapacity_ = 0;
    bool persistent_ = false;
};

/// One GL_TIME_ELAPSED query object.
class GpuTimer {
public:
    GpuTimer() = default;
    ~GpuTimer() = default;
    GpuTimer(const GpuTimer&) = delete;
    GpuTimer& operator=(const GpuTimer&) = delete;

    [[nodiscard]] bool Create(const GlApi& gl, std::string& error);
    void Begin() const noexcept;
    void End() const noexcept;
    /// Elapsed nanoseconds of the last ended query. Call after GlFinish().
    [[nodiscard]] std::uint64_t Elapsed() const noexcept;

private:
    const GlApi* gl_ = nullptr;
    GLuint id_ = 0;
};

} // namespace nosp::x126
