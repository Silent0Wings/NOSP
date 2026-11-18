// Idea 146: the OpenGL helpers of the shadow-pass tool (declarations and contract: x146_gl.hpp). The loader pattern, the
// timer and the GL 1.1 declarations are idea 145's x145_gl.cpp, copied and renamed.

#include "x146_gl.hpp"

#include "raylib.h"

// glFinish and glGetString are GL 1.1, exported by opengl32 (declared here so the Windows headers stay out of this file).
#if defined(_WIN32)
extern "C" __declspec(dllimport) void __stdcall glFinish(void);
extern "C" __declspec(dllimport) const unsigned char* __stdcall glGetString(unsigned int name);
#else
extern "C" void glFinish(void);
extern "C" const unsigned char* glGetString(unsigned int name);
#endif

// GLFW's loader, linked statically into raylib.lib (the declaration of glfw3.h).
extern "C" void (*glfwGetProcAddress(const char* procname))(void);

namespace nosp::x146 {

namespace {

template <std::size_t N>
bool AllLoaded(const bool (&loaded)[N], const char* const (&names)[N], std::string& error) {
    for (std::size_t i = 0; i < N; ++i) {
        if (!loaded[i]) {
            error = std::string("GL entry point unavailable: ") + names[i] + " could not be loaded";
            return false;
        }
    }
    return true;
}

} // namespace

bool LoadGlQueryApi(GlQueryApi& api, std::string& error) {
    api.genQueries = reinterpret_cast<GlQueryApi::GenQueries>(glfwGetProcAddress("glGenQueries"));
    api.deleteQueries = reinterpret_cast<GlQueryApi::DeleteQueries>(glfwGetProcAddress("glDeleteQueries"));
    api.beginQuery = reinterpret_cast<GlQueryApi::BeginQuery>(glfwGetProcAddress("glBeginQuery"));
    api.endQuery = reinterpret_cast<GlQueryApi::EndQuery>(glfwGetProcAddress("glEndQuery"));
    api.getQueryObjectui64v =
        reinterpret_cast<GlQueryApi::GetQueryObjectui64v>(glfwGetProcAddress("glGetQueryObjectui64v"));
    const bool loaded[] = {api.genQueries != nullptr, api.deleteQueries != nullptr, api.beginQuery != nullptr,
                           api.endQuery != nullptr, api.getQueryObjectui64v != nullptr};
    const char* const names[] = {"glGenQueries", "glDeleteQueries", "glBeginQuery", "glEndQuery", "glGetQueryObjectui64v"};
    return AllLoaded(loaded, names, error);
}

bool LoadGlBufferApi(GlBufferApi& api, std::string& error) {
    api.genVertexArrays = reinterpret_cast<GlBufferApi::GenVertexArrays>(glfwGetProcAddress("glGenVertexArrays"));
    api.deleteVertexArrays =
        reinterpret_cast<GlBufferApi::DeleteVertexArrays>(glfwGetProcAddress("glDeleteVertexArrays"));
    api.bindVertexArray = reinterpret_cast<GlBufferApi::BindVertexArray>(glfwGetProcAddress("glBindVertexArray"));
    api.genBuffers = reinterpret_cast<GlBufferApi::GenBuffers>(glfwGetProcAddress("glGenBuffers"));
    api.deleteBuffers = reinterpret_cast<GlBufferApi::DeleteBuffers>(glfwGetProcAddress("glDeleteBuffers"));
    api.bindBuffer = reinterpret_cast<GlBufferApi::BindBuffer>(glfwGetProcAddress("glBindBuffer"));
    api.bufferData = reinterpret_cast<GlBufferApi::BufferData>(glfwGetProcAddress("glBufferData"));
    api.vertexAttribPointer =
        reinterpret_cast<GlBufferApi::VertexAttribPointer>(glfwGetProcAddress("glVertexAttribPointer"));
    api.enableVertexAttribArray =
        reinterpret_cast<GlBufferApi::EnableVertexAttribArray>(glfwGetProcAddress("glEnableVertexAttribArray"));
    api.vertexAttrib4f = reinterpret_cast<GlBufferApi::VertexAttrib4f>(glfwGetProcAddress("glVertexAttrib4f"));
    // GL 1.4: core in the 3.3 context, not exported by opengl32, so it is loaded like the rest.
    api.multiDrawArrays = reinterpret_cast<GlBufferApi::MultiDrawArrays>(glfwGetProcAddress("glMultiDrawArrays"));
    const bool loaded[] = {api.genVertexArrays != nullptr,         api.deleteVertexArrays != nullptr,
                           api.bindVertexArray != nullptr,         api.genBuffers != nullptr,
                           api.deleteBuffers != nullptr,           api.bindBuffer != nullptr,
                           api.bufferData != nullptr,              api.vertexAttribPointer != nullptr,
                           api.enableVertexAttribArray != nullptr, api.vertexAttrib4f != nullptr,
                           api.multiDrawArrays != nullptr};
    const char* const names[] = {"glGenVertexArrays",         "glDeleteVertexArrays", "glBindVertexArray",
                                 "glGenBuffers",              "glDeleteBuffers",      "glBindBuffer",
                                 "glBufferData",              "glVertexAttribPointer",
                                 "glEnableVertexAttribArray", "glVertexAttrib4f",     "glMultiDrawArrays"};
    return AllLoaded(loaded, names, error);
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

GpuRangeBuffer::~GpuRangeBuffer() {
    if (!IsWindowReady()) return;
    if (vao_ != 0) api_.deleteVertexArrays(1, &vao_);
    if (vbo_ != 0) api_.deleteBuffers(1, &vbo_);
}

bool GpuRangeBuffer::Create(const GlBufferApi& api, const float* data, std::size_t count, std::string& error) {
    if (vao_ != 0 || vbo_ != 0) {
        error = "range buffer already created";
        return false;
    }
    api_ = api;
    api_.genVertexArrays(1, &vao_);
    api_.genBuffers(1, &vbo_);
    if (vao_ == 0 || vbo_ == 0) {
        error = "GL refused a vertex array or a vertex buffer";
        return false;
    }
    api_.bindVertexArray(vao_);
    api_.bindBuffer(kGlArrayBuffer, vbo_);
    api_.bufferData(kGlArrayBuffer, static_cast<std::ptrdiff_t>(count * sizeof(float)), data, kGlStaticDraw);
    api_.vertexAttribPointer(0, 3, kGlFloat, 0, static_cast<int>(3 * sizeof(float)), nullptr);
    api_.enableVertexAttribArray(0);
    api_.bindVertexArray(0);
    api_.bindBuffer(kGlArrayBuffer, 0);
    return true;
}

void GpuRangeBuffer::Bind() const noexcept {
    api_.bindVertexArray(vao_);
    api_.vertexAttrib4f(3, 1.0f, 1.0f, 1.0f, 1.0f); // colour attribute of raylib's default shader: positions only here
}

void GpuRangeBuffer::Unbind() const noexcept { api_.bindVertexArray(0); }

void GpuRangeBuffer::MultiDrawBound(const int* first, const int* count, int ranges) const noexcept {
    api_.multiDrawArrays(kGlTriangles, first, count, ranges);
}

} // namespace nosp::x146
