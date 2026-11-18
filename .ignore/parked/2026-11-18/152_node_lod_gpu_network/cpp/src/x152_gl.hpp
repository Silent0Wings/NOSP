#pragma once

// Idea 152 (copied from idea 123's x123_gl.hpp, renamed): OpenGL helpers for the GPU level-of-detail tool. Added here: glMultiDrawArraysIndirect
// (and its count variant), glDrawArrays and glReadPixels. The query timer and
// the vertex and index buffer owners are idea 121's, with Bind on the index buffer. Added: GL 4.3 compute (programs, storage
// buffers, dispatch, barriers, glClearBufferSubData) and glMultiDrawElementsIndirect, with the count variant when the driver
// has it. Plan: .ignore/implementation/plan_occlusion_gpu_driven_culling.md, sections 3 and 4.
//
// Entry points beyond GL 1.1 are loaded at run time through glfwGetProcAddress (raylib links GLFW statically), as idea 121 does.
// Every function here needs a live window and its GL context, GL 4.3 or later for the compute entries. Owners are destroyed
// before CloseWindow: the caller declares them after its RaylibWindow.

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

#if defined(_WIN32)
#define NOSP_X152_GLAPI __stdcall
#else
#define NOSP_X152_GLAPI
#endif

namespace nosp::x152 {

// GL enums (values from the OpenGL 4.6 headers).
inline constexpr unsigned int kGlVendor = 0x1F00;
inline constexpr unsigned int kGlRenderer = 0x1F01;
inline constexpr unsigned int kGlMajorVersion = 0x821B;
inline constexpr unsigned int kGlMinorVersion = 0x821C;
inline constexpr unsigned int kGlTimeElapsed = 0x88BF;
inline constexpr unsigned int kGlQueryResult = 0x8866;
inline constexpr unsigned int kGlArrayBuffer = 0x8892;
inline constexpr unsigned int kGlElementArrayBuffer = 0x8893;
inline constexpr unsigned int kGlShaderStorageBuffer = 0x90D2;
inline constexpr unsigned int kGlDrawIndirectBuffer = 0x8F3F;
inline constexpr unsigned int kGlParameterBuffer = 0x80EE;
inline constexpr unsigned int kGlStaticDraw = 0x88E4;
inline constexpr unsigned int kGlDynamicDraw = 0x88E8;
inline constexpr unsigned int kGlFloat = 0x1406;
inline constexpr unsigned int kGlUnsignedInt = 0x1405;
inline constexpr unsigned int kGlUnsignedByte = 0x1401;
inline constexpr unsigned int kGlRgba = 0x1908;
inline constexpr unsigned int kGlTriangles = 0x0004;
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
    using GenQueries = void(NOSP_X152_GLAPI*)(int, unsigned int*);
    using DeleteQueries = void(NOSP_X152_GLAPI*)(int, const unsigned int*);
    using BeginQuery = void(NOSP_X152_GLAPI*)(unsigned int, unsigned int);
    using EndQuery = void(NOSP_X152_GLAPI*)(unsigned int);
    using GetQueryObjectui64v = void(NOSP_X152_GLAPI*)(unsigned int, unsigned int, std::uint64_t*);

    GenQueries genQueries = nullptr;
    DeleteQueries deleteQueries = nullptr;
    BeginQuery beginQuery = nullptr;
    EndQuery endQuery = nullptr;
    GetQueryObjectui64v getQueryObjectui64v = nullptr;
};

/// The vertex array and buffer entry points, loaded from the current context.
struct GlBufferApi {
    using GenVertexArrays = void(NOSP_X152_GLAPI*)(int, unsigned int*);
    using DeleteVertexArrays = void(NOSP_X152_GLAPI*)(int, const unsigned int*);
    using BindVertexArray = void(NOSP_X152_GLAPI*)(unsigned int);
    using GenBuffers = void(NOSP_X152_GLAPI*)(int, unsigned int*);
    using DeleteBuffers = void(NOSP_X152_GLAPI*)(int, const unsigned int*);
    using BindBuffer = void(NOSP_X152_GLAPI*)(unsigned int, unsigned int);
    using BufferData = void(NOSP_X152_GLAPI*)(unsigned int, std::ptrdiff_t, const void*, unsigned int);
    using BufferSubData = void(NOSP_X152_GLAPI*)(unsigned int, std::ptrdiff_t, std::ptrdiff_t, const void*);
    using VertexAttribPointer = void(NOSP_X152_GLAPI*)(unsigned int, int, unsigned int, unsigned char, int, const void*);
    using EnableVertexAttribArray = void(NOSP_X152_GLAPI*)(unsigned int);
    using VertexAttrib4f = void(NOSP_X152_GLAPI*)(unsigned int, float, float, float, float);

    GenVertexArrays genVertexArrays = nullptr;
    DeleteVertexArrays deleteVertexArrays = nullptr;
    BindVertexArray bindVertexArray = nullptr;
    GenBuffers genBuffers = nullptr;
    DeleteBuffers deleteBuffers = nullptr;
    BindBuffer bindBuffer = nullptr;
    BufferData bufferData = nullptr;
    BufferSubData bufferSubData = nullptr;
    VertexAttribPointer vertexAttribPointer = nullptr;
    EnableVertexAttribArray enableVertexAttribArray = nullptr;
    VertexAttrib4f vertexAttrib4f = nullptr;
};

/// The GL 4.3 compute, storage and indirect-draw entry points. indirectCount is optional (GL 4.6 or ARB_indirect_parameters).
struct GlComputeApi {
    using CreateShader = unsigned int(NOSP_X152_GLAPI*)(unsigned int);
    using DeleteShader = void(NOSP_X152_GLAPI*)(unsigned int);
    using ShaderSource = void(NOSP_X152_GLAPI*)(unsigned int, int, const char* const*, const int*);
    using CompileShader = void(NOSP_X152_GLAPI*)(unsigned int);
    using GetShaderiv = void(NOSP_X152_GLAPI*)(unsigned int, unsigned int, int*);
    using GetShaderInfoLog = void(NOSP_X152_GLAPI*)(unsigned int, int, int*, char*);
    using CreateProgram = unsigned int(NOSP_X152_GLAPI*)();
    using DeleteProgram = void(NOSP_X152_GLAPI*)(unsigned int);
    using AttachShader = void(NOSP_X152_GLAPI*)(unsigned int, unsigned int);
    using LinkProgram = void(NOSP_X152_GLAPI*)(unsigned int);
    using GetProgramiv = void(NOSP_X152_GLAPI*)(unsigned int, unsigned int, int*);
    using GetProgramInfoLog = void(NOSP_X152_GLAPI*)(unsigned int, int, int*, char*);
    using UseProgram = void(NOSP_X152_GLAPI*)(unsigned int);
    using GetUniformLocation = int(NOSP_X152_GLAPI*)(unsigned int, const char*);
    using Uniform1ui = void(NOSP_X152_GLAPI*)(int, unsigned int);
    using Uniform1f = void(NOSP_X152_GLAPI*)(int, float);
    using Uniform3f = void(NOSP_X152_GLAPI*)(int, float, float, float);
    using DispatchCompute = void(NOSP_X152_GLAPI*)(unsigned int, unsigned int, unsigned int);
    using MemoryBarrier = void(NOSP_X152_GLAPI*)(unsigned int);
    using BindBufferBase = void(NOSP_X152_GLAPI*)(unsigned int, unsigned int, unsigned int);
    using GetBufferSubData = void(NOSP_X152_GLAPI*)(unsigned int, std::ptrdiff_t, std::ptrdiff_t, void*);
    using ClearBufferSubData = void(NOSP_X152_GLAPI*)(unsigned int, unsigned int, std::ptrdiff_t, std::ptrdiff_t, unsigned int,
                                                      unsigned int, const void*);
    using MultiDrawElementsIndirect = void(NOSP_X152_GLAPI*)(unsigned int, unsigned int, const void*, int, int);
    using MultiDrawElementsIndirectCount = void(NOSP_X152_GLAPI*)(unsigned int, unsigned int, const void*, std::ptrdiff_t, int,
                                                                  int);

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
    DispatchCompute dispatchCompute = nullptr;
    MemoryBarrier memoryBarrier = nullptr;
    BindBufferBase bindBufferBase = nullptr;
    GetBufferSubData getBufferSubData = nullptr;
    ClearBufferSubData clearBufferSubData = nullptr;
    MultiDrawElementsIndirect multiDrawElementsIndirect = nullptr;
    MultiDrawElementsIndirectCount multiDrawElementsIndirectCount = nullptr; ///< null when the driver lacks it

    using MultiDrawArraysIndirect = void(NOSP_X152_GLAPI*)(unsigned int, const void*, int, int);
    using MultiDrawArraysIndirectCount = void(NOSP_X152_GLAPI*)(unsigned int, const void*, std::ptrdiff_t, int, int);
    MultiDrawArraysIndirect multiDrawArraysIndirect = nullptr;
    MultiDrawArraysIndirectCount multiDrawArraysIndirectCount = nullptr; ///< null when the driver lacks it
};

/// Loads the query entry points through glfwGetProcAddress. False with \p error naming the first one that is missing.
[[nodiscard]] bool LoadGlQueryApi(GlQueryApi& api, std::string& error);

/// Loads the buffer entry points the same way. False with \p error naming the first one that is missing.
[[nodiscard]] bool LoadGlBufferApi(GlBufferApi& api, std::string& error);

/// Loads the compute entry points. Sets \p indirectCount when glMultiDrawElementsIndirectCount (or its ARB name) loaded.
[[nodiscard]] bool LoadGlComputeApi(GlComputeApi& api, bool& indirectCount, std::string& error);

/// glFinish, from opengl32. Needs a current context.
void GlFinish() noexcept;

/// glDrawElements of \p count indices of type uint32 from byte offset \p byteOffset of the bound element buffer, from
/// opengl32 (GL 1.1). Needs a current context and a bound vertex array.
void GlDrawElements(unsigned int mode, int count, unsigned int type, std::size_t byteOffset) noexcept;

/// glDrawArrays of \p count vertices from vertex \p first of the bound vertex array, from opengl32 (GL 1.1).
void GlDrawArrays(unsigned int mode, int first, int count) noexcept;

/// glReadPixels of the bound framebuffer as RGBA8 into \p pixels (4 x width x height bytes), from opengl32 (GL 1.1).
void GlReadRgba(int width, int height, void* pixels) noexcept;

/// glGetString as text ("unknown" when the driver returns null). Needs a current context.
[[nodiscard]] std::string GlString(unsigned int name);

/// The context version (GL_MAJOR_VERSION, GL_MINOR_VERSION); both 0 when the driver does not report them.
void GlVersion(int& major, int& minor) noexcept;

/// RAII owner of \p slots GL_TIME_ELAPSED query objects. Create it after the window and destroy it before CloseWindow.
class GpuDrawTimer {
public:
    GpuDrawTimer() = default;
    ~GpuDrawTimer();
    GpuDrawTimer(const GpuDrawTimer&) = delete;
    GpuDrawTimer& operator=(const GpuDrawTimer&) = delete;

    /// Loads the entry points and creates \p slots query objects. False with \p error when the loader or the GL
    /// call fails; nothing is created then.
    [[nodiscard]] bool Init(std::size_t slots, std::string& error);

    /// Starts GL_TIME_ELAPSED into query slot \p slot. Put it after the render batch is flushed, and never nest it.
    void Begin(std::size_t slot) noexcept;

    /// Ends the query started by the last Begin().
    void End() noexcept;

    /// Elapsed nanoseconds of query slot \p slot, read with GL_QUERY_RESULT. Call only after GlFinish().
    [[nodiscard]] std::uint64_t Elapsed(std::size_t slot) const noexcept;

    [[nodiscard]] std::size_t Slots() const noexcept { return ids_.size(); }

private:
    GlQueryApi api_{};
    std::vector<unsigned int> ids_;
    bool created_ = false;
};

/// RAII owner of one vertex buffer of tightly packed float positions (3 floats per vertex, GL_ARRAY_BUFFER, static).
class GpuVertexBuffer {
public:
    GpuVertexBuffer() = default;
    ~GpuVertexBuffer();
    GpuVertexBuffer(const GpuVertexBuffer&) = delete;
    GpuVertexBuffer& operator=(const GpuVertexBuffer&) = delete;

    /// Creates the buffer and uploads \p count floats from \p data. False with \p error on a GL failure.
    [[nodiscard]] bool Create(const GlBufferApi& api, const float* data, std::size_t count, std::string& error);

    [[nodiscard]] unsigned int Id() const noexcept { return id_; }

private:
    GlBufferApi api_{};
    unsigned int id_ = 0;
};

/// RAII owner of one vertex array (attribute 0 reads the positions of a GpuVertexBuffer) and one element buffer of uint32
/// indices into that vertex buffer. Draw draws a range from a byte offset (glDrawElements). Bind makes the vertex array
/// current, so the indirect draws of the tool read this element buffer.
class GpuIndexBuffer {
public:
    GpuIndexBuffer() = default;
    ~GpuIndexBuffer();
    GpuIndexBuffer(const GpuIndexBuffer&) = delete;
    GpuIndexBuffer& operator=(const GpuIndexBuffer&) = delete;

    /// Creates the VAO and an element buffer of \p indexCapacity indices. \p initial (indexCapacity entries) fills it when not
    /// null; otherwise it is left uninitialised and must be uploaded before any Draw. \p dynamic selects GL_DYNAMIC_DRAW.
    [[nodiscard]] bool Create(const GlBufferApi& api, const GpuVertexBuffer& vertices, std::size_t indexCapacity,
                              const std::uint32_t* initial, bool dynamic, std::string& error);

    /// Draws \p count triangle indices starting at element \p firstIndex.
    void Draw(std::size_t firstIndex, std::uint32_t count) const noexcept;

    /// Writes \p indices into the element buffer from element \p firstIndex (glBufferSubData, through the VAO that holds it).
    /// Untimed by the caller: the tool writes a view's kept indices here before the view's timed rounds.
    void Upload(std::size_t firstIndex, std::span<const std::uint32_t> indices) const noexcept;

    /// Makes the vertex array (and so the element buffer) current. Unbind with BindNone.
    void Bind() const noexcept;
    void BindNone() const noexcept;

    [[nodiscard]] std::size_t Capacity() const noexcept { return capacity_; }

private:
    GlBufferApi api_{};
    unsigned int vao_ = 0;
    unsigned int ebo_ = 0;
    std::size_t capacity_ = 0;
    bool created_ = false;
};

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

    [[nodiscard]] unsigned int Id() const noexcept { return id_; }

private:
    GlComputeApi api_{};
    unsigned int id_ = 0;
};

/// RAII owner of one buffer object used as a storage buffer (SSBO) and, when bound to another target, as an indirect or
/// parameter buffer. Bind attaches it to an SSBO binding index; Read and ClearWord run outside the timed path.
class GpuStorage {
public:
    GpuStorage() = default;
    ~GpuStorage();
    GpuStorage(const GpuStorage&) = delete;
    GpuStorage& operator=(const GpuStorage&) = delete;

    /// Creates the buffer with \p bytes bytes, filled from \p data when not null (uninitialised otherwise).
    [[nodiscard]] bool Create(const GlBufferApi& buffers, const GlComputeApi& compute, std::size_t bytes, const void* data,
                              bool dynamic, std::string& error);

    /// Writes \p bytes bytes from \p data at byte \p offset (glBufferSubData on the SSBO target).
    void Upload(std::size_t offset, const void* data, std::size_t bytes) const noexcept;

    /// Reads \p bytes bytes at byte \p offset into \p data (glGetBufferSubData). Call only after GlFinish().
    void Read(std::size_t offset, void* data, std::size_t bytes) const noexcept;

    /// Attaches the buffer to SSBO binding \p index (glBindBufferBase).
    void Bind(unsigned int index) const noexcept;

    /// Binds the buffer to \p target (GL_DRAW_INDIRECT_BUFFER or GL_PARAMETER_BUFFER).
    void BindTo(unsigned int target) const noexcept;

    /// Zeroes the first uint32 (glClearBufferSubData, GL_R32UI). The tool's per-frame counter reset.
    void ClearWord() const noexcept;

    [[nodiscard]] unsigned int Id() const noexcept { return id_; }
    [[nodiscard]] std::size_t Bytes() const noexcept { return bytes_; }

private:
    GlBufferApi buffers_{};
    GlComputeApi compute_{};
    unsigned int id_ = 0;
    std::size_t bytes_ = 0;
};

} // namespace nosp::x152
