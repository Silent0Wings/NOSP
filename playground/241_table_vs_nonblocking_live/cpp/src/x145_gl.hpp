#pragma once

// Idea 145 (owner 2026-11-17): idea 121's x121_gl.hpp, copied and renamed (itself idea 99's), plus the live-culling
// entry points: occlusion queries (idea 101's OcclusionQueries, copied), conditional rendering, a depth clear, and bound
// draws that keep one VAO bound across many group draws. Idea 121's text follows:
// OpenGL helpers for the one-mesh cell-mask tool. GlString, GlFinish,
// the GL_TIME_ELAPSED timer and the vertex and index buffer owners are idea 99's, unchanged except for one addition:
// MultiDraw, glMultiDrawElements over a list of ranges of one element buffer (the masked cells of a view).
// Plan: .ignore/implementation/plan_occlusion_cell_mask_one_mesh.md, sections 3 and 4.
//
// The entry points beyond GL 1.1 are core in the OpenGL 3.3 context raylib creates, but opengl32 exports only GL 1.1, so they
// are loaded at run time through glfwGetProcAddress (raylib links GLFW statically), as the engine's NeuralIndexDemo does.
// Every function here needs a live window and its GL context. Owners are destroyed before CloseWindow: the caller declares
// them after its RaylibWindow.

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

#if defined(_WIN32)
#define NOSP_X145_GLAPI __stdcall
#else
#define NOSP_X145_GLAPI
#endif

namespace nosp::x145 {

// GL enums used by the timer, the renderer report and the buffers (values from the OpenGL 3.3 headers).
inline constexpr unsigned int kGlVendor = 0x1F00;
inline constexpr unsigned int kGlRenderer = 0x1F01;
inline constexpr unsigned int kGlTimeElapsed = 0x88BF;
inline constexpr unsigned int kGlQueryResult = 0x8866;
inline constexpr unsigned int kGlQueryResultAvailable = 0x8867;
inline constexpr unsigned int kGlArrayBuffer = 0x8892;
inline constexpr unsigned int kGlElementArrayBuffer = 0x8893;
inline constexpr unsigned int kGlStaticDraw = 0x88E4;
inline constexpr unsigned int kGlDynamicDraw = 0x88E8;
inline constexpr unsigned int kGlFloat = 0x1406;
inline constexpr unsigned int kGlUnsignedInt = 0x1405;
inline constexpr unsigned int kGlTriangles = 0x0004;
inline constexpr unsigned int kGlAnySamplesPassed = 0x8C2F;
inline constexpr unsigned int kGlQueryWait = 0x8E13;
inline constexpr unsigned int kGlDepthBufferBit = 0x00000100;

/// The query entry points, loaded from the current context.
struct GlQueryApi {
    using GenQueries = void(NOSP_X145_GLAPI*)(int, unsigned int*);
    using DeleteQueries = void(NOSP_X145_GLAPI*)(int, const unsigned int*);
    using BeginQuery = void(NOSP_X145_GLAPI*)(unsigned int, unsigned int);
    using EndQuery = void(NOSP_X145_GLAPI*)(unsigned int);
    using GetQueryObjectui64v = void(NOSP_X145_GLAPI*)(unsigned int, unsigned int, std::uint64_t*);

    GenQueries genQueries = nullptr;
    DeleteQueries deleteQueries = nullptr;
    BeginQuery beginQuery = nullptr;
    EndQuery endQuery = nullptr;
    GetQueryObjectui64v getQueryObjectui64v = nullptr;
};

/// The vertex array, buffer, attribute and multi-draw entry points, loaded from the current context.
struct GlBufferApi {
    using GenVertexArrays = void(NOSP_X145_GLAPI*)(int, unsigned int*);
    using DeleteVertexArrays = void(NOSP_X145_GLAPI*)(int, const unsigned int*);
    using BindVertexArray = void(NOSP_X145_GLAPI*)(unsigned int);
    using GenBuffers = void(NOSP_X145_GLAPI*)(int, unsigned int*);
    using DeleteBuffers = void(NOSP_X145_GLAPI*)(int, const unsigned int*);
    using BindBuffer = void(NOSP_X145_GLAPI*)(unsigned int, unsigned int);
    using BufferData = void(NOSP_X145_GLAPI*)(unsigned int, std::ptrdiff_t, const void*, unsigned int);
    using BufferSubData = void(NOSP_X145_GLAPI*)(unsigned int, std::ptrdiff_t, std::ptrdiff_t, const void*);
    using VertexAttribPointer = void(NOSP_X145_GLAPI*)(unsigned int, int, unsigned int, unsigned char, int, const void*);
    using EnableVertexAttribArray = void(NOSP_X145_GLAPI*)(unsigned int);
    using VertexAttrib4f = void(NOSP_X145_GLAPI*)(unsigned int, float, float, float, float);
    using MultiDrawElements = void(NOSP_X145_GLAPI*)(unsigned int, const int*, unsigned int, const void* const*, int);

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
    MultiDrawElements multiDrawElements = nullptr;
};

/// The live-culling entry points beyond the timer: occlusion query results and conditional rendering (GL 3.0 core).
struct GlLiveApi {
    using GetQueryObjectuiv = void(NOSP_X145_GLAPI*)(unsigned int, unsigned int, unsigned int*);
    using BeginConditionalRender = void(NOSP_X145_GLAPI*)(unsigned int, unsigned int);
    using EndConditionalRender = void(NOSP_X145_GLAPI*)(void);

    GlQueryApi query{};
    GetQueryObjectuiv getQueryObjectuiv = nullptr;
    BeginConditionalRender beginConditionalRender = nullptr;
    EndConditionalRender endConditionalRender = nullptr;
};

/// Loads the query entry points and the live-culling ones. False with \p error naming the first one that is missing.
[[nodiscard]] bool LoadGlLiveApi(GlLiveApi& api, std::string& error);

/// glClear(GL_DEPTH_BUFFER_BIT), from opengl32 (GL 1.1). Needs a current context.
void GlClearDepth() noexcept;

/// RAII owner of \p slots GL_ANY_SAMPLES_PASSED query objects (idea 101's OcclusionQueries, copied), with conditional
/// rendering on a slot. Create it after the window and destroy it before CloseWindow.
class OcclusionQueries {
public:
    OcclusionQueries() = default;
    ~OcclusionQueries();
    OcclusionQueries(const OcclusionQueries&) = delete;
    OcclusionQueries& operator=(const OcclusionQueries&) = delete;

    [[nodiscard]] bool Init(std::size_t slots, std::string& error);
    void Begin(std::size_t slot) noexcept;
    void End() noexcept;
    /// glBeginConditionalRender(slot, GL_QUERY_WAIT): the GPU waits for the slot's result, the CPU does not.
    void BeginConditional(std::size_t slot) noexcept;
    void EndConditional() noexcept;
    /// True when any sample of slot \p slot passed. Waits for the GPU when the result is not ready (call after GlFinish).
    [[nodiscard]] bool AnySamplesPassed(std::size_t slot) const noexcept;
    /// Idea 241: the slot's result WITHOUT waiting. True when any sample passed, and also when the result is not
    /// available yet (then the cluster is drawn, to be safe). Two driver calls at most; the GPU is never waited for.
    [[nodiscard]] bool PassedNoWait(std::size_t slot) const noexcept;
    [[nodiscard]] std::size_t Slots() const noexcept { return ids_.size(); }

private:
    GlLiveApi api_{};
    std::vector<unsigned int> ids_;
    bool created_ = false;
};

/// Loads the query entry points through glfwGetProcAddress. False with \p error naming the first one that is missing.
/// Needs a live window (a current context).
[[nodiscard]] bool LoadGlQueryApi(GlQueryApi& api, std::string& error);

/// Loads the buffer entry points the same way. False with \p error naming the first one that is missing.
[[nodiscard]] bool LoadGlBufferApi(GlBufferApi& api, std::string& error);

/// glFinish, from opengl32. Needs a current context.
void GlFinish() noexcept;

/// glDrawElements of \p count indices of type uint32 from byte offset \p byteOffset of the bound element buffer, from
/// opengl32 (GL 1.1). Needs a current context and a bound vertex array.
void GlDrawElements(unsigned int mode, int count, unsigned int type, std::size_t byteOffset) noexcept;

/// glGetString as text ("unknown" when the driver returns null). Needs a current context.
[[nodiscard]] std::string GlString(unsigned int name);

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
/// indices into that vertex buffer. Draw draws a range from a byte offset (glDrawElements); MultiDraw draws a list of ranges
/// (glMultiDrawElements) from the same element buffer, so many index lists share one vertex buffer and one VAO.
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

    /// Writes \p indices at element \p firstIndex (glBufferSubData). Needs indices to fit the capacity.
    void Upload(std::size_t firstIndex, std::span<const std::uint32_t> indices) noexcept;

    /// Draws \p count triangle indices starting at element \p firstIndex.
    void Draw(std::size_t firstIndex, std::uint32_t count) const noexcept;

    /// Draws \p ranges index ranges in one call: range i has counts[i] indices, starting at the byte offset offsets[i] of the
    /// element buffer (the pointers are byte offsets, as glMultiDrawElements takes them with an element buffer bound).
    void MultiDraw(const int* counts, const void* const* offsets, int ranges) const noexcept;

    /// Binds this buffer's VAO, for many DrawBound calls in a row (the live arm's per-group draws).
    void Bind() const noexcept;
    /// Unbinds any VAO.
    void Unbind() const noexcept;
    /// Draws \p count indices from element \p firstIndex with this buffer's VAO already bound by Bind().
    void DrawBound(std::size_t firstIndex, std::uint32_t count) const noexcept;

    [[nodiscard]] std::size_t Capacity() const noexcept { return capacity_; }

private:
    GlBufferApi api_{};
    unsigned int vao_ = 0;
    unsigned int ebo_ = 0;
    std::size_t capacity_ = 0;
    bool created_ = false;
};

} // namespace nosp::x145
