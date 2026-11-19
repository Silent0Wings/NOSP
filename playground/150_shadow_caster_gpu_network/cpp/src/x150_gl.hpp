#pragma once

// Idea 150: the OpenGL helpers of the shadow-pass tool. The query timer and GpuRangeBuffer (one resident vertex buffer,
// glMultiDrawArrays over vertex ranges) are idea 146's x146_gl, copied and renamed. Added from idea 123's x123_gl: GL 4.3
// compute (programs, storage buffers, dispatch, barriers) and, for a non-indexed buffer, glMultiDrawArraysIndirect with
// its count variant when the driver has it.
// Plan: .ignore/implementation/plan_shadow_caster_gpu_network.md, section 3.
//
// The entry points beyond GL 1.1 are core in the OpenGL 4.3 context this tool's raylib creates, but opengl32 exports only GL 1.1, so
// they are loaded at run time through glfwGetProcAddress (raylib links GLFW statically). Every function here needs a live
// window and its GL context. Owners are destroyed before CloseWindow.

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#if defined(_WIN32)
#define NOSP_X150_GLAPI __stdcall
#else
#define NOSP_X150_GLAPI
#endif

namespace nosp::x150 {

inline constexpr unsigned int kGlVendor = 0x1F00;
inline constexpr unsigned int kGlRenderer = 0x1F01;
inline constexpr unsigned int kGlTimeElapsed = 0x88BF;
inline constexpr unsigned int kGlSamplesPassed = 0x8914;
inline constexpr unsigned int kGlQueryResult = 0x8866;
inline constexpr unsigned int kGlArrayBuffer = 0x8892;
inline constexpr unsigned int kGlStaticDraw = 0x88E4;
inline constexpr unsigned int kGlFloat = 0x1406;
inline constexpr unsigned int kGlTriangles = 0x0004;
inline constexpr unsigned int kGlMajorVersion = 0x821B;
inline constexpr unsigned int kGlMinorVersion = 0x821C;
inline constexpr unsigned int kGlShaderStorageBuffer = 0x90D2;
inline constexpr unsigned int kGlDrawIndirectBuffer = 0x8F3F;
inline constexpr unsigned int kGlParameterBuffer = 0x80EE;
inline constexpr unsigned int kGlDynamicDraw = 0x88E8;
inline constexpr unsigned int kGlUnsignedInt = 0x1405;
inline constexpr unsigned int kGlComputeShader = 0x91B9;
inline constexpr unsigned int kGlCompileStatus = 0x8B81;
inline constexpr unsigned int kGlLinkStatus = 0x8B82;
inline constexpr unsigned int kGlInfoLogLength = 0x8B84;
inline constexpr unsigned int kGlShaderStorageBarrierBit = 0x00002000;
inline constexpr unsigned int kGlCommandBarrierBit = 0x00000040;
inline constexpr unsigned int kGlBufferUpdateBarrierBit = 0x00000200;
inline constexpr unsigned int kGlR32ui = 0x8236;
inline constexpr unsigned int kGlRedInteger = 0x8D94;

/// The query entry points, loaded from the current context.
struct GlQueryApi {
    using GenQueries = void(NOSP_X150_GLAPI*)(int, unsigned int*);
    using DeleteQueries = void(NOSP_X150_GLAPI*)(int, const unsigned int*);
    using BeginQuery = void(NOSP_X150_GLAPI*)(unsigned int, unsigned int);
    using EndQuery = void(NOSP_X150_GLAPI*)(unsigned int);
    using GetQueryObjectui64v = void(NOSP_X150_GLAPI*)(unsigned int, unsigned int, std::uint64_t*);

    GenQueries genQueries = nullptr;
    DeleteQueries deleteQueries = nullptr;
    BeginQuery beginQuery = nullptr;
    EndQuery endQuery = nullptr;
    GetQueryObjectui64v getQueryObjectui64v = nullptr;
};

/// The vertex array, buffer and multi-draw entry points, loaded from the current context.
struct GlBufferApi {
    using GenVertexArrays = void(NOSP_X150_GLAPI*)(int, unsigned int*);
    using DeleteVertexArrays = void(NOSP_X150_GLAPI*)(int, const unsigned int*);
    using BindVertexArray = void(NOSP_X150_GLAPI*)(unsigned int);
    using GenBuffers = void(NOSP_X150_GLAPI*)(int, unsigned int*);
    using DeleteBuffers = void(NOSP_X150_GLAPI*)(int, const unsigned int*);
    using BindBuffer = void(NOSP_X150_GLAPI*)(unsigned int, unsigned int);
    using BufferData = void(NOSP_X150_GLAPI*)(unsigned int, std::ptrdiff_t, const void*, unsigned int);
    using VertexAttribPointer = void(NOSP_X150_GLAPI*)(unsigned int, int, unsigned int, unsigned char, int, const void*);
    using EnableVertexAttribArray = void(NOSP_X150_GLAPI*)(unsigned int);
    using VertexAttrib4f = void(NOSP_X150_GLAPI*)(unsigned int, float, float, float, float);
    using MultiDrawArrays = void(NOSP_X150_GLAPI*)(unsigned int, const int*, const int*, int);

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

/// The GL 4.3 compute, storage and indirect-draw entry points. multiDrawArraysIndirectCount is optional (GL 4.6 or
/// ARB_indirect_parameters); without it the tool draws one command per group, with count 0 for a dropped group.
struct GlComputeApi {
    using CreateShader = unsigned int(NOSP_X150_GLAPI*)(unsigned int);
    using DeleteShader = void(NOSP_X150_GLAPI*)(unsigned int);
    using ShaderSource = void(NOSP_X150_GLAPI*)(unsigned int, int, const char* const*, const int*);
    using CompileShader = void(NOSP_X150_GLAPI*)(unsigned int);
    using GetShaderiv = void(NOSP_X150_GLAPI*)(unsigned int, unsigned int, int*);
    using GetShaderInfoLog = void(NOSP_X150_GLAPI*)(unsigned int, int, int*, char*);
    using CreateProgram = unsigned int(NOSP_X150_GLAPI*)();
    using DeleteProgram = void(NOSP_X150_GLAPI*)(unsigned int);
    using AttachShader = void(NOSP_X150_GLAPI*)(unsigned int, unsigned int);
    using LinkProgram = void(NOSP_X150_GLAPI*)(unsigned int);
    using GetProgramiv = void(NOSP_X150_GLAPI*)(unsigned int, unsigned int, int*);
    using GetProgramInfoLog = void(NOSP_X150_GLAPI*)(unsigned int, int, int*, char*);
    using UseProgram = void(NOSP_X150_GLAPI*)(unsigned int);
    using GetUniformLocation = int(NOSP_X150_GLAPI*)(unsigned int, const char*);
    using Uniform1ui = void(NOSP_X150_GLAPI*)(int, unsigned int);
    using Uniform1f = void(NOSP_X150_GLAPI*)(int, float);
    using Uniform3f = void(NOSP_X150_GLAPI*)(int, float, float, float);
    using Uniform4fv = void(NOSP_X150_GLAPI*)(int, int, const float*);
    using DispatchCompute = void(NOSP_X150_GLAPI*)(unsigned int, unsigned int, unsigned int);
    using MemoryBarrier = void(NOSP_X150_GLAPI*)(unsigned int);
    using BindBufferBase = void(NOSP_X150_GLAPI*)(unsigned int, unsigned int, unsigned int);
    using BufferSubData = void(NOSP_X150_GLAPI*)(unsigned int, std::ptrdiff_t, std::ptrdiff_t, const void*);
    using GetBufferSubData = void(NOSP_X150_GLAPI*)(unsigned int, std::ptrdiff_t, std::ptrdiff_t, void*);
    using ClearBufferSubData = void(NOSP_X150_GLAPI*)(unsigned int, unsigned int, std::ptrdiff_t, std::ptrdiff_t, unsigned int,
                                                      unsigned int, const void*);
    using MultiDrawArraysIndirect = void(NOSP_X150_GLAPI*)(unsigned int, const void*, int, int);
    using MultiDrawArraysIndirectCount = void(NOSP_X150_GLAPI*)(unsigned int, const void*, std::ptrdiff_t, int, int);

    CreateShader createShader = nullptr;
    DeleteShader deleteShader = nullptr;
    ShaderSource shaderSource = nullptr;
    CompileShader compileShader = nullptr;
    GetShaderiv getShaderiv = nullptr;
    GetShaderInfoLog getShaderInfoLog = nullptr;
    CreateProgram createProgram = nullptr;
    DeleteProgram deleteProgram = nullptr;
    AttachShader attachShader = nullptr;
    LinkProgram linkProgram = nullptr;
    GetProgramiv getProgramiv = nullptr;
    GetProgramInfoLog getProgramInfoLog = nullptr;
    UseProgram useProgram = nullptr;
    GetUniformLocation getUniformLocation = nullptr;
    Uniform1ui uniform1ui = nullptr;
    Uniform1f uniform1f = nullptr;
    Uniform3f uniform3f = nullptr;
    Uniform4fv uniform4fv = nullptr;
    DispatchCompute dispatchCompute = nullptr;
    MemoryBarrier memoryBarrier = nullptr;
    BindBufferBase bindBufferBase = nullptr;
    BufferSubData bufferSubData = nullptr;
    GetBufferSubData getBufferSubData = nullptr;
    ClearBufferSubData clearBufferSubData = nullptr;
    MultiDrawArraysIndirect multiDrawArraysIndirect = nullptr;
    MultiDrawArraysIndirectCount multiDrawArraysIndirectCount = nullptr; ///< null when the driver lacks it
};

/// Loads the compute entry points. Sets \p indirectCount when glMultiDrawArraysIndirectCount (or its ARB name) loaded.
[[nodiscard]] bool LoadGlComputeApi(GlComputeApi& api, bool& indirectCount, std::string& error);

/// The context version (GL_MAJOR_VERSION, GL_MINOR_VERSION); both 0 when the driver does not report them.
void GlVersion(int& major, int& minor) noexcept;

/// glGetError, from opengl32 (0 = no error). Checks only, never in a timed region.
[[nodiscard]] unsigned int GlError() noexcept;

/// RAII owner of one compute program (one compute shader). Create compiles and links it; Use makes it current.
class GpuComputeProgram {
public:
    GpuComputeProgram() = default;
    ~GpuComputeProgram();
    GpuComputeProgram(const GpuComputeProgram&) = delete;
    GpuComputeProgram& operator=(const GpuComputeProgram&) = delete;

    /// Compiles and links \p source (a complete GLSL 4.30 compute shader). False with \p error and the driver's log otherwise.
    [[nodiscard]] bool Create(const GlComputeApi& api, const char* source, std::string& error);
    void Use() const noexcept;
    /// Uniform location, -1 when the name is not active in this program.
    [[nodiscard]] int Location(const char* name) const noexcept;

private:
    GlComputeApi api_{};
    unsigned int id_ = 0;
};

/// RAII owner of one buffer object used as a storage buffer (SSBO) and, bound to another target, as the indirect or the
/// parameter buffer of a draw. Read and Upload run outside the timed path.
class GpuStorage {
public:
    GpuStorage() = default;
    ~GpuStorage();
    GpuStorage(const GpuStorage&) = delete;
    GpuStorage& operator=(const GpuStorage&) = delete;

    /// Creates the buffer with \p bytes bytes, filled from \p data when not null (uninitialised otherwise).
    [[nodiscard]] bool Create(const GlBufferApi& buffers, const GlComputeApi& compute, std::size_t bytes, const void* data,
                              bool dynamic, std::string& error);
    /// Writes \p bytes bytes from \p data at byte \p offset.
    void Upload(std::size_t offset, const void* data, std::size_t bytes) const noexcept;
    /// Reads \p bytes bytes at byte \p offset into \p data. Call only after GlFinish().
    void Read(std::size_t offset, void* data, std::size_t bytes) const noexcept;
    /// Attaches the buffer to SSBO binding \p index.
    void Bind(unsigned int index) const noexcept;
    /// Binds the buffer to \p target (GL_DRAW_INDIRECT_BUFFER or GL_PARAMETER_BUFFER).
    void BindTo(unsigned int target) const noexcept;
    /// Zeroes the first uint32 on the GPU (glClearBufferSubData): the per-frame counter reset, no CPU data sent.
    void ClearWord() const noexcept;

private:
    GlBufferApi buffers_{};
    GlComputeApi compute_{};
    unsigned int id_ = 0;
};

} // namespace nosp::x150

