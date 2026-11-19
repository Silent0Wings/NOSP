// Idea 97: OpenGL helpers copied from idea 92 (GlString, GlFinish; the timer queries are unused). Declarations: x97_gl_timer.hpp.
// Plan: .ignore/implementation/plan_gpu_draw_batched.md, sections 3 and 5.

#include "x97_gl_timer.hpp"

#include "raylib.h"

// glFinish and glGetString are GL 1.1, exported by opengl32 (the same declarations as NeuralIndexDemo, kept out of
// <GL/gl.h> so the Windows headers stay out of this file, which sees raylib). Global scope: they have C linkage.
#if defined(_WIN32)
extern "C" __declspec(dllimport) void __stdcall glFinish(void);
extern "C" __declspec(dllimport) const unsigned char* __stdcall glGetString(unsigned int name);
#else
extern "C" void glFinish(void);
extern "C" const unsigned char* glGetString(unsigned int name);
#endif

// GLFW's loader, linked statically into raylib.lib (same declaration as NeuralIndexDemo and glfw3.h).
extern "C" void (*glfwGetProcAddress(const char* procname))(void);

namespace nosp::x97 {

bool LoadGlQueryApi(GlQueryApi& api, std::string& error) {
    api.genQueries = reinterpret_cast<GlQueryApi::GenQueries>(glfwGetProcAddress("glGenQueries"));
    api.deleteQueries = reinterpret_cast<GlQueryApi::DeleteQueries>(glfwGetProcAddress("glDeleteQueries"));
    api.beginQuery = reinterpret_cast<GlQueryApi::BeginQuery>(glfwGetProcAddress("glBeginQuery"));
    api.endQuery = reinterpret_cast<GlQueryApi::EndQuery>(glfwGetProcAddress("glEndQuery"));
    api.getQueryObjectui64v =
        reinterpret_cast<GlQueryApi::GetQueryObjectui64v>(glfwGetProcAddress("glGetQueryObjectui64v"));

    const struct {
        bool loaded;
        const char* name;
    } required[] = {
        { api.genQueries != nullptr, "glGenQueries" },
        { api.deleteQueries != nullptr, "glDeleteQueries" },
        { api.beginQuery != nullptr, "glBeginQuery" },
        { api.endQuery != nullptr, "glEndQuery" },
        { api.getQueryObjectui64v != nullptr, "glGetQueryObjectui64v" },
    };
    for (const auto& r : required) {
        if (!r.loaded) {
            error = std::string("GPU timer unavailable: ") + r.name + " could not be loaded";
            return false;
        }
    }
    return true;
}

void GlFinish() noexcept { glFinish(); }

std::string GlString(unsigned int name) {
    const unsigned char* s = glGetString(name);
    return s != nullptr ? std::string(reinterpret_cast<const char*>(s)) : std::string("unknown");
}

GpuDrawTimer::~GpuDrawTimer() {
    // Deleting queries needs the context: only a live window still has one (CloseWindow destroys it).
    if (created_ && IsWindowReady()) api_.deleteQueries(static_cast<int>(ids_.size()), ids_.data());
}

bool GpuDrawTimer::Init(std::size_t slots, std::string& error) {
    if (created_) {
        error = "GPU timer already initialised";
        return false;
    }
    if (!LoadGlQueryApi(api_, error)) return false;
    ids_.assign(slots, 0u);
    api_.genQueries(static_cast<int>(slots), ids_.data());
    created_ = true;
    return true;
}

void GpuDrawTimer::Begin(std::size_t slot) noexcept { api_.beginQuery(kGlTimeElapsed, ids_[slot]); }

void GpuDrawTimer::End() noexcept { api_.endQuery(kGlTimeElapsed); }

std::uint64_t GpuDrawTimer::Elapsed(std::size_t slot) const noexcept {
    std::uint64_t ns = 0;
    api_.getQueryObjectui64v(ids_[slot], kGlQueryResult, &ns);
    return ns;
}

} // namespace nosp::x97
