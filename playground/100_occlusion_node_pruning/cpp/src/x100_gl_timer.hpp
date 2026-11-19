#pragma once

// Idea 100 (a network that switches off tree nodes from the camera position): OpenGL timer queries for the GPU draw time,
// as a small RAII helper. Plan: .ignore/implementation/plan_occlusion_node_pruning.md, sections 3.5 and 4. Idea 92's timer,
// unchanged apart from the namespace.
//
// The query entry points are core in the OpenGL 3.3 context raylib creates, but opengl32 exports only GL 1.1, so they are
// loaded at run time through glfwGetProcAddress (raylib links GLFW statically), as the engine's NeuralIndexDemo does.
// Every function here needs a live window and its GL context; the caller brackets its own DrawMesh calls with Begin/End.
// The timer is GL_TIME_ELAPSED (0x88BF): one query object per timed unit (the caller's N repeated draws), never nested.
// Results are read only after GlFinish(), so Elapsed() never waits on the GPU.

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#if defined(_WIN32)
#define NOSP_X100_GLAPI __stdcall
#else
#define NOSP_X100_GLAPI
#endif

namespace nosp::x100 {

// GL enums used by the timer and by the renderer report (values from the OpenGL 3.3 headers).
inline constexpr unsigned int kGlVendor = 0x1F00;
inline constexpr unsigned int kGlRenderer = 0x1F01;
inline constexpr unsigned int kGlTimeElapsed = 0x88BF;
inline constexpr unsigned int kGlQueryResult = 0x8866;

/// The query entry points, loaded from the current context.
struct GlQueryApi {
    using GenQueries = void(NOSP_X100_GLAPI*)(int, unsigned int*);
    using DeleteQueries = void(NOSP_X100_GLAPI*)(int, const unsigned int*);
    using BeginQuery = void(NOSP_X100_GLAPI*)(unsigned int, unsigned int);
    using EndQuery = void(NOSP_X100_GLAPI*)(unsigned int);
    using GetQueryObjectui64v = void(NOSP_X100_GLAPI*)(unsigned int, unsigned int, std::uint64_t*);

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

} // namespace nosp::x100
