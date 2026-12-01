// Idea 145 (owner 2026-11-17): idea 121's x121_gl.cpp, copied and renamed, plus the live-culling helpers (x145_gl.hpp).
// Idea 121's text: OpenGL helpers for the one-mesh cell-mask tool. Idea 99's x99_gl.cpp, renamed to nosp::x145, plus MultiDraw.
// Declarations and the RAII contract: x145_gl.hpp. Plan: .ignore/implementation/plan_occlusion_cell_mask_one_mesh.md, sections 3 and 4.

#include "x145_gl.hpp"

#include "raylib.h"

// glFinish, glDrawElements and glGetString are GL 1.1, exported by opengl32 (the same declarations as idea 99, kept out of
// <GL/gl.h> so the Windows headers stay out of this file, which sees raylib). Global scope: they have C linkage.
#if defined(_WIN32)
extern "C" __declspec(dllimport) void __stdcall glFinish(void);
extern "C" __declspec(dllimport) void __stdcall glClear(unsigned int mask);
extern "C" __declspec(dllimport) void __stdcall glDrawElements(unsigned int mode, int count, unsigned int type, const void* indices);
extern "C" __declspec(dllimport) const unsigned char* __stdcall glGetString(unsigned int name);
#else
extern "C" void glFinish(void);
extern "C" void glClear(unsigned int mask);
extern "C" void glDrawElements(unsigned int mode, int count, unsigned int type, const void* indices);
extern "C" const unsigned char* glGetString(unsigned int name);
#endif

// GLFW's loader, linked statically into raylib.lib (same declaration as idea 99 and glfw3.h).
extern "C" void (*glfwGetProcAddress(const char* procname))(void);

namespace nosp::x145 {

namespace {

/// The first entry point that did not load, named in \p error. False when all loaded.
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

    const bool loaded[] = { api.genQueries != nullptr, api.deleteQueries != nullptr, api.beginQuery != nullptr,
                            api.endQuery != nullptr, api.getQueryObjectui64v != nullptr };
    const char* const names[] = { "glGenQueries", "glDeleteQueries", "glBeginQuery", "glEndQuery",
                                  "glGetQueryObjectui64v" };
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
    api.bufferSubData = reinterpret_cast<GlBufferApi::BufferSubData>(glfwGetProcAddress("glBufferSubData"));
    api.vertexAttribPointer =
        reinterpret_cast<GlBufferApi::VertexAttribPointer>(glfwGetProcAddress("glVertexAttribPointer"));
    api.enableVertexAttribArray =
        reinterpret_cast<GlBufferApi::EnableVertexAttribArray>(glfwGetProcAddress("glEnableVertexAttribArray"));
    api.vertexAttrib4f = reinterpret_cast<GlBufferApi::VertexAttrib4f>(glfwGetProcAddress("glVertexAttrib4f"));
    // GL 1.4: core in the 3.3 context, not exported by opengl32, so it is loaded like the rest.
    api.multiDrawElements =
        reinterpret_cast<GlBufferApi::MultiDrawElements>(glfwGetProcAddress("glMultiDrawElements"));

    const bool loaded[] = { api.genVertexArrays != nullptr, api.deleteVertexArrays != nullptr,
                            api.bindVertexArray != nullptr, api.genBuffers != nullptr, api.deleteBuffers != nullptr,
                            api.bindBuffer != nullptr, api.bufferData != nullptr, api.bufferSubData != nullptr,
                            api.vertexAttribPointer != nullptr, api.enableVertexAttribArray != nullptr,
                            api.vertexAttrib4f != nullptr, api.multiDrawElements != nullptr };
    const char* const names[] = { "glGenVertexArrays", "glDeleteVertexArrays", "glBindVertexArray", "glGenBuffers",
                                  "glDeleteBuffers", "glBindBuffer", "glBufferData", "glBufferSubData",
                                  "glVertexAttribPointer", "glEnableVertexAttribArray", "glVertexAttrib4f",
                                  "glMultiDrawElements" };
    return AllLoaded(loaded, names, error);
}

void GlFinish() noexcept { glFinish(); }

void GlClearDepth() noexcept { glClear(kGlDepthBufferBit); }

bool LoadGlLiveApi(GlLiveApi& api, std::string& error) {
    if (!LoadGlQueryApi(api.query, error)) return false;
    api.getQueryObjectuiv = reinterpret_cast<GlLiveApi::GetQueryObjectuiv>(glfwGetProcAddress("glGetQueryObjectuiv"));
    api.beginConditionalRender =
        reinterpret_cast<GlLiveApi::BeginConditionalRender>(glfwGetProcAddress("glBeginConditionalRender"));
    api.endConditionalRender =
        reinterpret_cast<GlLiveApi::EndConditionalRender>(glfwGetProcAddress("glEndConditionalRender"));
    const bool loaded[] = { api.getQueryObjectuiv != nullptr, api.beginConditionalRender != nullptr,
                            api.endConditionalRender != nullptr };
    const char* const names[] = { "glGetQueryObjectuiv", "glBeginConditionalRender", "glEndConditionalRender" };
    return AllLoaded(loaded, names, error);
}

OcclusionQueries::~OcclusionQueries() {
    if (created_ && IsWindowReady()) api_.query.deleteQueries(static_cast<int>(ids_.size()), ids_.data());
}

bool OcclusionQueries::Init(std::size_t slots, std::string& error) {
    if (created_) {
        error = "occlusion queries already initialised";
        return false;
    }
    if (!LoadGlLiveApi(api_, error)) return false;
    ids_.assign(slots, 0u);
    if (slots > 0) api_.query.genQueries(static_cast<int>(slots), ids_.data());
    created_ = true;
    return true;
}

void OcclusionQueries::Begin(std::size_t slot) noexcept { api_.query.beginQuery(kGlAnySamplesPassed, ids_[slot]); }

void OcclusionQueries::End() noexcept { api_.query.endQuery(kGlAnySamplesPassed); }

void OcclusionQueries::BeginConditional(std::size_t slot) noexcept { api_.beginConditionalRender(ids_[slot], kGlQueryWait); }

void OcclusionQueries::EndConditional() noexcept { api_.endConditionalRender(); }

bool OcclusionQueries::AnySamplesPassed(std::size_t slot) const noexcept {
    unsigned int passed = 0;
    api_.getQueryObjectuiv(ids_[slot], kGlQueryResult, &passed);
    return passed != 0;
}

bool OcclusionQueries::PassedNoWait(std::size_t slot) const noexcept {
    unsigned int ready = 0;
    api_.getQueryObjectuiv(ids_[slot], kGlQueryResultAvailable, &ready);
    if (ready == 0) return true;
    unsigned int passed = 0;
    api_.getQueryObjectuiv(ids_[slot], kGlQueryResult, &passed);
    return passed != 0;
}

void GlDrawElements(unsigned int mode, int count, unsigned int type, std::size_t byteOffset) noexcept {
    glDrawElements(mode, count, type, reinterpret_cast<const void*>(byteOffset));
}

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

GpuVertexBuffer::~GpuVertexBuffer() {
    if (id_ != 0 && IsWindowReady()) api_.deleteBuffers(1, &id_);
}

bool GpuVertexBuffer::Create(const GlBufferApi& api, const float* data, std::size_t count, std::string& error) {
    if (id_ != 0) {
        error = "vertex buffer already created";
        return false;
    }
    api_ = api;
    api_.genBuffers(1, &id_);
    if (id_ == 0) {
        error = "GL refused a vertex buffer";
        return false;
    }
    api_.bindBuffer(kGlArrayBuffer, id_);
    api_.bufferData(kGlArrayBuffer, static_cast<std::ptrdiff_t>(count * sizeof(float)), data, kGlStaticDraw);
    api_.bindBuffer(kGlArrayBuffer, 0);
    return true;
}

GpuIndexBuffer::~GpuIndexBuffer() {
    if (!IsWindowReady()) return;
    if (vao_ != 0) api_.deleteVertexArrays(1, &vao_);
    if (ebo_ != 0) api_.deleteBuffers(1, &ebo_);
}

bool GpuIndexBuffer::Create(const GlBufferApi& api, const GpuVertexBuffer& vertices, std::size_t indexCapacity,
                            const std::uint32_t* initial, bool dynamic, std::string& error) {
    if (created_) {
        error = "index buffer already created";
        return false;
    }
    if (vertices.Id() == 0) {
        error = "index buffer needs a created vertex buffer";
        return false;
    }
    api_ = api;
    capacity_ = indexCapacity;
    api_.genVertexArrays(1, &vao_);
    api_.genBuffers(1, &ebo_);
    if (vao_ == 0 || ebo_ == 0) {
        error = "GL refused a vertex array or an element buffer";
        return false;
    }
    created_ = true;

    // Attribute 0 reads 3 floats per vertex from the shared vertex buffer; the element buffer is recorded in the VAO.
    api_.bindVertexArray(vao_);
    api_.bindBuffer(kGlArrayBuffer, vertices.Id());
    api_.vertexAttribPointer(0, 3, kGlFloat, 0, static_cast<int>(3 * sizeof(float)), nullptr);
    api_.enableVertexAttribArray(0);
    api_.bindBuffer(kGlElementArrayBuffer, ebo_);
    // A null \p initial leaves the store uninitialised (glBufferData with a null pointer), as idea 99 does.
    api_.bufferData(kGlElementArrayBuffer, static_cast<std::ptrdiff_t>(indexCapacity * sizeof(std::uint32_t)), initial,
                    dynamic ? kGlDynamicDraw : kGlStaticDraw);
    api_.bindVertexArray(0);
    return true;
}

void GpuIndexBuffer::Upload(std::size_t firstIndex, std::span<const std::uint32_t> indices) noexcept {
    // The element buffer binding is part of the VAO, so the VAO is bound while the range is written.
    api_.bindVertexArray(vao_);
    api_.bufferSubData(kGlElementArrayBuffer, static_cast<std::ptrdiff_t>(firstIndex * sizeof(std::uint32_t)),
                       static_cast<std::ptrdiff_t>(indices.size() * sizeof(std::uint32_t)), indices.data());
    api_.bindVertexArray(0);
}

void GpuIndexBuffer::Draw(std::size_t firstIndex, std::uint32_t count) const noexcept {
    api_.bindVertexArray(vao_);
    GlDrawElements(kGlTriangles, static_cast<int>(count), kGlUnsignedInt, firstIndex * sizeof(std::uint32_t));
    api_.bindVertexArray(0);
}

void GpuIndexBuffer::Bind() const noexcept { api_.bindVertexArray(vao_); }

void GpuIndexBuffer::Unbind() const noexcept { api_.bindVertexArray(0); }

void GpuIndexBuffer::DrawBound(std::size_t firstIndex, std::uint32_t count) const noexcept {
    GlDrawElements(kGlTriangles, static_cast<int>(count), kGlUnsignedInt, firstIndex * sizeof(std::uint32_t));
}

void GpuIndexBuffer::MultiDraw(const int* counts, const void* const* offsets, int ranges) const noexcept {
    api_.bindVertexArray(vao_);
    api_.multiDrawElements(kGlTriangles, counts, kGlUnsignedInt, offsets, ranges);
    api_.bindVertexArray(0);
}

} // namespace nosp::x145
