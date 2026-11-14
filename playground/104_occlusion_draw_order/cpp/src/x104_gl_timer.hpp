#pragma once

// Idea 104 (a learned draw order for early depth rejection): OpenGL query objects, as a small RAII helper.
// Plan: .ignore/implementation/plan_occlusion_draw_order.md, sections 3 and 4. Idea 92's timer, generalised over the query
// target so the same loader serves GL_TIME_ELAPSED (the GPU draw time) and GL_SAMPLES_PASSED (the overdraw count).
//
// The query entry points are core in the OpenGL 3.3 context raylib creates, but opengl32 exports only GL 1.1, so they are
// loaded at run time through glfwGetProcAddress (raylib links GLFW statically), as the engine's NeuralIndexDemo does.
// Every function here needs a live window and its GL context; the caller brackets its own DrawMesh calls with Begin/End.
// One query object per timed or counted unit (the caller's N repeated draws), never nested within one target.
// Results are read only after GlFinish(), so Result() never waits on the GPU.

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#if defined(_WIN32)
#define NOSP_X104_GLAPI __stdcall
#else
#define NOSP_X104_GLAPI
#endif

namespace nosp::x104 {

// GL enums used by the queries and by the renderer report (values from the OpenGL 3.3 headers).
inline constexpr unsigned int kGlVendor = 0x1F00;
inline constexpr unsigned int kGlRenderer = 0x1F01;
inline constexpr unsigned int kGlTimeElapsed = 0x88BF;
inline constexpr unsigned int kGlSamplesPassed = 0x8914;
inline constexpr unsigned int kGlQueryResult = 0x8866;

/// The query entry points, loaded from the current context.
struct GlQueryApi {
    using GenQueries = void(NOSP_X104_GLAPI*)(int, unsigned int*);
    using DeleteQueries = void(NOSP_X104_GLAPI*)(int, const unsigned int*);
    using BeginQuery = void(NOSP_X104_GLAPI*)(unsigned int, unsigned int);
    using EndQuery = void(NOSP_X104_GLAPI*)(unsigned int);
    using GetQueryObjectui64v = void(NOSP_X104_GLAPI*)(unsigned int, unsigned int, std::uint64_t*);

    GenQueries genQueries = nullptr;
    DeleteQueries deleteQueries = nullptr;
    BeginQuery beginQuery = nullptr;
    EndQuery endQuery = nullptr;
    GetQueryObjectui64v getQueryObjectui64v = nullptr;
};

/// Loads the query entry points through glfwGetProcAddress. False with \p error naming the first one that is missing.
/// Needs a live window (a current context).
[[nodiscard]] bool LoadGlQueryApi(GlQueryApi& api, std::string& error);

/// glFinish, from opengl32. Needs a current context.
void GlFinish() noexcept;

/// glClear of the depth buffer only (GL_DEPTH_BUFFER_BIT), from opengl32. Needs a current context. The colour buffer is
/// not touched, so the clear costs the same in every arm; the draw tool calls it before every draw of a timed query.
void GlClearDepth() noexcept;

/// glGetString as text ("unknown" when the driver returns null). Needs a current context.
[[nodiscard]] std::string GlString(unsigned int name);

/// RAII owner of \p slots query objects of one target (GL_TIME_ELAPSED or GL_SAMPLES_PASSED). Create it after the window
/// and destroy it before CloseWindow.
class GlQueryPool {
public:
    explicit GlQueryPool(unsigned int target) noexcept : target_(target) {}
    ~GlQueryPool();
    GlQueryPool(const GlQueryPool&) = delete;
    GlQueryPool& operator=(const GlQueryPool&) = delete;

    /// Loads the entry points and creates \p slots query objects. False with \p error when the loader or the GL call
    /// fails; nothing is created then.
    [[nodiscard]] bool Init(std::size_t slots, std::string& error);

    /// Starts the query of query slot \p slot. Put it after the render batch is flushed, and never nest it.
    void Begin(std::size_t slot) noexcept;

    /// Ends the query started by the last Begin().
    void End() noexcept;

    /// The result of query slot \p slot (nanoseconds for GL_TIME_ELAPSED, a count for GL_SAMPLES_PASSED). Call only after
    /// GlFinish().
    [[nodiscard]] std::uint64_t Result(std::size_t slot) const noexcept;

    [[nodiscard]] std::size_t Slots() const noexcept { return ids_.size(); }

private:
    unsigned int target_ = 0;
    GlQueryApi api_{};
    std::vector<unsigned int> ids_;
    bool created_ = false;
};

} // namespace nosp::x104
