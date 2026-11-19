// Idea 104: OpenGL query objects for the GPU draw time and the overdraw count. Declarations and the RAII contract:
// x104_gl_timer.hpp. Plan: .ignore/implementation/plan_occlusion_draw_order.md, sections 3 and 4.

#include "x104_gl_timer.hpp"

#include "raylib.h"

// glFinish and glGetString are GL 1.1, exported by opengl32 (the same declarations as idea 92's timer, kept out of
// <GL/gl.h> so the Windows headers stay out of this file, which sees raylib). Global scope: they have C linkage.
#if defined(_WIN32)
extern "C" __declspec(dllimport) void __stdcall glFinish(void);
extern "C" __declspec(dllimport) const unsigned char* __stdcall glGetString(unsigned int name);
extern "C" __declspec(dllimport) void __stdcall glClear(unsigned int mask);
#else
extern "C" void glFinish(void);
extern "C" const unsigned char* glGetString(unsigned int name);
extern "C" void glClear(unsigned int mask);
#endif

// GL_DEPTH_BUFFER_BIT (OpenGL 3.3 headers).
inline constexpr unsigned int kGlDepthBufferBit = 0x00000100u;

// GLFW's loader, linked statically into raylib.lib (same declaration as NeuralIndexDemo and glfw3.h).
extern "C" void (*glfwGetProcAddress(const char* procname))(void);

namespace nosp::x104 {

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
            error = std::string("GL query unavailable: ") + r.name + " could not be loaded";
            return false;
        }
    }
    return true;
}

void GlFinish() noexcept { glFinish(); }

void GlClearDepth() noexcept { glClear(kGlDepthBufferBit); }

std::string GlString(unsigned int name) {
    const unsigned char* s = glGetString(name);
    return s != nullptr ? std::string(reinterpret_cast<const char*>(s)) : std::string("unknown");
}

GlQueryPool::~GlQueryPool() {
    // Deleting queries needs the context: only a live window still has one (CloseWindow destroys it).
    if (created_ && IsWindowReady()) api_.deleteQueries(static_cast<int>(ids_.size()), ids_.data());
}

bool GlQueryPool::Init(std::size_t slots, std::string& error) {
    if (created_) {
        error = "GL query pool already initialised";
        return false;
    }
    if (!LoadGlQueryApi(api_, error)) return false;
    ids_.assign(slots, 0u);
    api_.genQueries(static_cast<int>(slots), ids_.data());
    created_ = true;
    return true;
}

void GlQueryPool::Begin(std::size_t slot) noexcept { api_.beginQuery(target_, ids_[slot]); }

void GlQueryPool::End() noexcept { api_.endQuery(target_); }

std::uint64_t GlQueryPool::Result(std::size_t slot) const noexcept {
    std::uint64_t value = 0;
    api_.getQueryObjectui64v(ids_[slot], kGlQueryResult, &value);
    return value;
}

} // namespace nosp::x104
