#pragma once

// Idea 162: the OpenGL helpers of the shadow-pass tool. GlString, GlFinish, the query loader and the GL_TIME_ELAPSED timer
// are idea 145's x145_gl (itself ideas 121, 99 and 97), copied and renamed; GpuRangeBuffer is new: one resident vertex
// buffer of positions and glMultiDrawArrays over a list of vertex ranges (the kept groups of a light pose).
// Plan: .ignore/implementation/plan_shadow_caster_table_tuned_baseline.md, section 3.
//
// The entry points beyond GL 1.1 are core in the OpenGL 3.3 context raylib creates, but opengl32 exports only GL 1.1, so
// they are loaded at run time through glfwGetProcAddress (raylib links GLFW statically). Every function here needs a live
// window and its GL context. Owners are destroyed before CloseWindow.

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#if defined(_WIN32)
#define NOSP_X162_GLAPI __stdcall
#else
#define NOSP_X162_GLAPI
#endif

namespace nosp::x162 {

inline constexpr unsigned int kGlVendor = 0x1F00;
inline constexpr unsigned int kGlRenderer = 0x1F01;
inline constexpr unsigned int kGlTimeElapsed = 0x88BF;
inline constexpr unsigned int kGlSamplesPassed = 0x8914;
inline constexpr unsigned int kGlQueryResult = 0x8866;
inline constexpr unsigned int kGlArrayBuffer = 0x8892;
inline constexpr unsigned int kGlStaticDraw = 0x88E4;
inline constexpr unsigned int kGlFloat = 0x1406;
inline constexpr unsigned int kGlTriangles = 0x0004;

/// The query entry points, loaded from the current context.
struct GlQueryApi {
    using GenQueries = void(NOSP_X162_GLAPI*)(int, unsigned int*);
    using DeleteQueries = void(NOSP_X162_GLAPI*)(int, const unsigned int*);
    using BeginQuery = void(NOSP_X162_GLAPI*)(unsigned int, unsigned int);
    using EndQuery = void(NOSP_X162_GLAPI*)(unsigned int);
    using GetQueryObjectui64v = void(NOSP_X162_GLAPI*)(unsigned int, unsigned int, std::uint64_t*);

    GenQueries genQueries = nullptr;
    DeleteQueries deleteQueries = nullptr;
    BeginQuery beginQuery = nullptr;
    EndQuery endQuery = nullptr;
    GetQueryObjectui64v getQueryObjectui64v = nullptr;
};

/// The vertex array, buffer and multi-draw entry points, loaded from the current context.
struct GlBufferApi {
    using GenVertexArrays = void(NOSP_X162_GLAPI*)(int, unsigned int*);
    using DeleteVertexArrays = void(NOSP_X162_GLAPI*)(int, const unsigned int*);
    using BindVertexArray = void(NOSP_X162_GLAPI*)(unsigned int);
    using GenBuffers = void(NOSP_X162_GLAPI*)(int, unsigned int*);
    using DeleteBuffers = void(NOSP_X162_GLAPI*)(int, const unsigned int*);
    using BindBuffer = void(NOSP_X162_GLAPI*)(unsigned int, unsigned int);
    using BufferData = void(NOSP_X162_GLAPI*)(unsigned int, std::ptrdiff_t, const void*, unsigned int);
    using VertexAttribPointer = void(NOSP_X162_GLAPI*)(unsigned int, int, unsigned int, unsigned char, int, const void*);
    using EnableVertexAttribArray = void(NOSP_X162_GLAPI*)(unsigned int);
    using VertexAttrib4f = void(NOSP_X162_GLAPI*)(unsigned int, float, float, float, float);
    using MultiDrawArrays = void(NOSP_X162_GLAPI*)(unsigned int, const int*, const int*, int);

    GenVertexArrays genVertexArrays = nullptr;
    DeleteVertexArrays deleteVertexArrays = nullptr;
    BindVertexArray bindVertexArray = nullptr;
    GenBuffers genBuffers = nullptr;
    DeleteBuffers deleteBuffers = nullptr;
    BindBuffer bindBuffer = nullptr;
    BufferData bufferData = nullptr;
    VertexAttribPointer vertexAttribPointer = nullptr;
    EnableVertexAttribArray enableVertexAttribArray = nullptr;
    VertexAttrib4f vertexAttrib4f = nullptr;
    MultiDrawArrays multiDrawArrays = nullptr;
};

/// Loads the query entry points through glfwGetProcAddress. False with \p error naming the first one that is missing.
[[nodiscard]] bool LoadGlQueryApi(GlQueryApi& api, std::string& error);

/// Loads the buffer entry points the same way.
[[nodiscard]] bool LoadGlBufferApi(GlBufferApi& api, std::string& error);

/// glFinish, from opengl32. Needs a current context.
void GlFinish() noexcept;

/// glGetString as text ("unknown" when the driver returns null). Needs a current context.
[[nodiscard]] std::string GlString(unsigned int name);

/// RAII owner of \p slots GL_TIME_ELAPSED query objects. Create it after the window and destroy it before CloseWindow.
class GpuDrawTimer {
public:
    GpuDrawTimer() = default;
    ~GpuDrawTimer();
    GpuDrawTimer(const GpuDrawTimer&) = delete;
    GpuDrawTimer& operator=(const GpuDrawTimer&) = delete;

    [[nodiscard]] bool Init(std::size_t slots, std::string& error);
    void Begin(std::size_t slot) noexcept;
    void End() noexcept;
    /// Elapsed nanoseconds of query slot \p slot. Call only after GlFinish().
    [[nodiscard]] std::uint64_t Elapsed(std::size_t slot) const noexcept;

private:
    GlQueryApi api_{};
    std::vector<unsigned int> ids_;
    bool created_ = false;
};

/// RAII owner of one vertex array and one static vertex buffer of tightly packed float positions (3 per vertex, attribute
/// 0). MultiDrawBound draws a list of vertex ranges with ONE glMultiDrawArrays call: the per-frame CPU-to-GPU hand-off of
/// a kept list is the two small arrays that call reads; the vertices stay resident.
class GpuRangeBuffer {
public:
    GpuRangeBuffer() = default;
    ~GpuRangeBuffer();
    GpuRangeBuffer(const GpuRangeBuffer&) = delete;
    GpuRangeBuffer& operator=(const GpuRangeBuffer&) = delete;

    /// Creates the VAO and uploads \p count floats from \p data. False with \p error on a GL failure.
    [[nodiscard]] bool Create(const GlBufferApi& api, const float* data, std::size_t count, std::string& error);

    void Bind() const noexcept;
    void Unbind() const noexcept;
    /// One glMultiDrawArrays(GL_TRIANGLES) over \p ranges ranges, with this buffer's VAO already bound by Bind().
    void MultiDrawBound(const int* first, const int* count, int ranges) const noexcept;

private:
    GlBufferApi api_{};
    unsigned int vao_ = 0;
    unsigned int vbo_ = 0;
};

} // namespace nosp::x162
