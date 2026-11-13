#pragma once

// Idea 101 (learned skipping of GPU occlusion queries): OpenGL queries for the timed occlusion pass, as small RAII helpers.
// Plan: .ignore/implementation/plan_occlusion_query_skip.md, sections 3 and 4. Idea 100's timer, extended with the
// GL_ANY_SAMPLES_PASSED occlusion queries of the walk.
//
// The query entry points are core in the OpenGL 3.3 context raylib creates, but opengl32 exports only GL 1.1, so they are
// loaded at run time through glfwGetProcAddress (raylib links GLFW statically), as the engine's NeuralIndexDemo does.
// Every function here needs a live window and its GL context; the caller brackets its own draws with Begin/End.
// GL_TIME_ELAPSED (0x88BF) is one query object per timed unit (one whole occlusion pass), never nested with another
// GL_TIME_ELAPSED. GL_ANY_SAMPLES_PASSED (0x8C2F) is a different query target, so the walk's occlusion queries run inside
// the timed unit. Results are read only after the work that they measure has been issued; Elapsed() and
// AnySamplesPassed() wait on the GPU when the result is not ready.

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#if defined(_WIN32)
#define NOSP_X101_GLAPI __stdcall
#else
#define NOSP_X101_GLAPI
#endif

namespace nosp::x101 {

// GL enums used by the timer, the occlusion queries and the renderer report (values from the OpenGL 3.3 headers).
inline constexpr unsigned int kGlVendor = 0x1F00;
inline constexpr unsigned int kGlRenderer = 0x1F01;
inline constexpr unsigned int kGlTimeElapsed = 0x88BF;
inline constexpr unsigned int kGlAnySamplesPassed = 0x8C2F;
inline constexpr unsigned int kGlQueryResult = 0x8866;

/// The query entry points, loaded from the current context.
struct GlQueryApi {
    using GenQueries = void(NOSP_X101_GLAPI*)(int, unsigned int*);
    using DeleteQueries = void(NOSP_X101_GLAPI*)(int, const unsigned int*);
    using BeginQuery = void(NOSP_X101_GLAPI*)(unsigned int, unsigned int);
    using EndQuery = void(NOSP_X101_GLAPI*)(unsigned int);
    using GetQueryObjectui64v = void(NOSP_X101_GLAPI*)(unsigned int, unsigned int, std::uint64_t*);
    using GetQueryObjectuiv = void(NOSP_X101_GLAPI*)(unsigned int, unsigned int, unsigned int*);

    GenQueries genQueries = nullptr;
    DeleteQueries deleteQueries = nullptr;
    BeginQuery beginQuery = nullptr;
    EndQuery endQuery = nullptr;
    GetQueryObjectui64v getQueryObjectui64v = nullptr;
    GetQueryObjectuiv getQueryObjectuiv = nullptr;
};

/// Loads the query entry points through glfwGetProcAddress. False with \p error naming the first one that is missing.
/// Needs a live window (a current context).
[[nodiscard]] bool LoadGlQueryApi(GlQueryApi& api, std::string& error);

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

/// RAII owner of \p slots GL_ANY_SAMPLES_PASSED occlusion query objects, one per node box tested in one level of the walk.
/// Create it after the window and destroy it before CloseWindow. A slot is Begin/End-ed once per level, then read.
class OcclusionQueries {
public:
    OcclusionQueries() = default;
    ~OcclusionQueries();
    OcclusionQueries(const OcclusionQueries&) = delete;
    OcclusionQueries& operator=(const OcclusionQueries&) = delete;

    /// Loads the entry points and creates \p slots query objects. False with \p error when the loader or the GL call fails.
    [[nodiscard]] bool Init(std::size_t slots, std::string& error);

    /// Starts an any-samples-passed query into slot \p slot. The box draw goes between Begin and End, with the batch flushed.
    void Begin(std::size_t slot) noexcept;

    /// Ends the query started by the last Begin().
    void End() noexcept;

    /// True when any sample of slot \p slot passed the depth test. Waits for the GPU when the result is not ready.
    [[nodiscard]] bool AnySamplesPassed(std::size_t slot) const noexcept;

    [[nodiscard]] std::size_t Slots() const noexcept { return ids_.size(); }

private:
    GlQueryApi api_{};
    std::vector<unsigned int> ids_;
    bool created_ = false;
};

} // namespace nosp::x101
