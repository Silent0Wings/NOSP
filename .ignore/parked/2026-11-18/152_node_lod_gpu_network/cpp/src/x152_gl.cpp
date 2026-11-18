// Idea 152: OpenGL helpers for the GPU level-of-detail tool. Idea 123's x123_gl.cpp, renamed to nosp::x152 (compute,
// storage and indirect entries), plus glMultiDrawArraysIndirect, glDrawArrays and glReadPixels. Declarations: x152_gl.hpp.

#include "x152_gl.hpp"

#include "raylib.h"

// glFinish, glDrawElements, glGetString and glGetIntegerv are GL 1.1, exported by opengl32 (declared here, not through <GL/gl.h>,
// as idea 121 does, so the Windows headers stay out of this file). Global scope: they have C linkage.
#if defined(_WIN32)
extern "C" __declspec(dllimport) void __stdcall glFinish(void);
extern "C" __declspec(dllimport) void __stdcall glDrawElements(unsigned int mode, int count, unsigned int type, const void* indices);
extern "C" __declspec(dllimport) void __stdcall glDrawArrays(unsigned int mode, int first, int count);
extern "C" __declspec(dllimport) void __stdcall glReadPixels(int x, int y, int width, int height, unsigned int format,
                                                             unsigned int type, void* pixels);
extern "C" __declspec(dllimport) const unsigned char* __stdcall glGetString(unsigned int name);
extern "C" __declspec(dllimport) void __stdcall glGetIntegerv(unsigned int name, int* data);
#else
extern "C" void glFinish(void);
extern "C" void glDrawElements(unsigned int mode, int count, unsigned int type, const void* indices);
extern "C" void glDrawArrays(unsigned int mode, int first, int count);
extern "C" void glReadPixels(int x, int y, int width, int height, unsigned int format, unsigned int type, void* pixels);
extern "C" const unsigned char* glGetString(unsigned int name);
extern "C" void glGetIntegerv(unsigned int name, int* data);
#endif

// GLFW's loader, linked statically into raylib.lib (same declaration as idea 121 and glfw3.h).
extern "C" void (*glfwGetProcAddress(const char* procname))(void);

namespace nosp::x152 {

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

    const bool loaded[] = { api.genVertexArrays != nullptr, api.deleteVertexArrays != nullptr,
                            api.bindVertexArray != nullptr, api.genBuffers != nullptr, api.deleteBuffers != nullptr,
                            api.bindBuffer != nullptr, api.bufferData != nullptr, api.bufferSubData != nullptr,
                            api.vertexAttribPointer != nullptr, api.enableVertexAttribArray != nullptr,
                            api.vertexAttrib4f != nullptr };
    const char* const names[] = { "glGenVertexArrays", "glDeleteVertexArrays", "glBindVertexArray", "glGenBuffers",
                                  "glDeleteBuffers", "glBindBuffer", "glBufferData", "glBufferSubData",
                                  "glVertexAttribPointer", "glEnableVertexAttribArray", "glVertexAttrib4f" };
    return AllLoaded(loaded, names, error);
}

bool LoadGlComputeApi(GlComputeApi& api, bool& indirectCount, std::string& error) {
    api.createShader = reinterpret_cast<GlComputeApi::CreateShader>(glfwGetProcAddress("glCreateShader"));
    api.deleteShader = reinterpret_cast<GlComputeApi::DeleteShader>(glfwGetProcAddress("glDeleteShader"));
    api.shaderSource = reinterpret_cast<GlComputeApi::ShaderSource>(glfwGetProcAddress("glShaderSource"));
    api.compileShader = reinterpret_cast<GlComputeApi::CompileShader>(glfwGetProcAddress("glCompileShader"));
    api.getShaderiv = reinterpret_cast<GlComputeApi::GetShaderiv>(glfwGetProcAddress("glGetShaderiv"));
    api.getShaderInfoLog = reinterpret_cast<GlComputeApi::GetShaderInfoLog>(glfwGetProcAddress("glGetShaderInfoLog"));
    api.createProgram = reinterpret_cast<GlComputeApi::CreateProgram>(glfwGetProcAddress("glCreateProgram"));
    api.deleteProgram = reinterpret_cast<GlComputeApi::DeleteProgram>(glfwGetProcAddress("glDeleteProgram"));
    api.attachShader = reinterpret_cast<GlComputeApi::AttachShader>(glfwGetProcAddress("glAttachShader"));
    api.linkProgram = reinterpret_cast<GlComputeApi::LinkProgram>(glfwGetProcAddress("glLinkProgram"));
    api.getProgramiv = reinterpret_cast<GlComputeApi::GetProgramiv>(glfwGetProcAddress("glGetProgramiv"));
    api.getProgramInfoLog = reinterpret_cast<GlComputeApi::GetProgramInfoLog>(glfwGetProcAddress("glGetProgramInfoLog"));
    api.useProgram = reinterpret_cast<GlComputeApi::UseProgram>(glfwGetProcAddress("glUseProgram"));
    api.getUniformLocation = reinterpret_cast<GlComputeApi::GetUniformLocation>(glfwGetProcAddress("glGetUniformLocation"));
    api.uniform1ui = reinterpret_cast<GlComputeApi::Uniform1ui>(glfwGetProcAddress("glUniform1ui"));
    api.uniform1f = reinterpret_cast<GlComputeApi::Uniform1f>(glfwGetProcAddress("glUniform1f"));
    api.uniform3f = reinterpret_cast<GlComputeApi::Uniform3f>(glfwGetProcAddress("glUniform3f"));
    api.dispatchCompute = reinterpret_cast<GlComputeApi::DispatchCompute>(glfwGetProcAddress("glDispatchCompute"));
    api.memoryBarrier = reinterpret_cast<GlComputeApi::MemoryBarrier>(glfwGetProcAddress("glMemoryBarrier"));
    api.bindBufferBase = reinterpret_cast<GlComputeApi::BindBufferBase>(glfwGetProcAddress("glBindBufferBase"));
    api.getBufferSubData = reinterpret_cast<GlComputeApi::GetBufferSubData>(glfwGetProcAddress("glGetBufferSubData"));
    api.clearBufferSubData =
        reinterpret_cast<GlComputeApi::ClearBufferSubData>(glfwGetProcAddress("glClearBufferSubData"));
    api.multiDrawElementsIndirect =
        reinterpret_cast<GlComputeApi::MultiDrawElementsIndirect>(glfwGetProcAddress("glMultiDrawElementsIndirect"));

    const bool loaded[] = { api.createShader != nullptr, api.deleteShader != nullptr, api.shaderSource != nullptr,
                            api.compileShader != nullptr, api.getShaderiv != nullptr, api.getShaderInfoLog != nullptr,
                            api.createProgram != nullptr, api.deleteProgram != nullptr, api.attachShader != nullptr,
                            api.linkProgram != nullptr, api.getProgramiv != nullptr, api.getProgramInfoLog != nullptr,
                            api.useProgram != nullptr, api.getUniformLocation != nullptr, api.uniform1ui != nullptr,
                            api.uniform1f != nullptr, api.uniform3f != nullptr, api.dispatchCompute != nullptr,
                            api.memoryBarrier != nullptr, api.bindBufferBase != nullptr, api.getBufferSubData != nullptr,
                            api.clearBufferSubData != nullptr, api.multiDrawElementsIndirect != nullptr };
    const char* const names[] = { "glCreateShader", "glDeleteShader", "glShaderSource", "glCompileShader",
                                  "glGetShaderiv", "glGetShaderInfoLog", "glCreateProgram", "glDeleteProgram",
                                  "glAttachShader", "glLinkProgram", "glGetProgramiv", "glGetProgramInfoLog",
                                  "glUseProgram", "glGetUniformLocation", "glUniform1ui", "glUniform1f", "glUniform3f",
                                  "glDispatchCompute", "glMemoryBarrier", "glBindBufferBase", "glGetBufferSubData",
                                  "glClearBufferSubData", "glMultiDrawElementsIndirect" };
    if (!AllLoaded(loaded, names, error)) return false;

    // The count variant: core in GL 4.6, or the ARB name. Optional: without it the tool uses the zero-count fallback.
    api.multiDrawElementsIndirectCount = reinterpret_cast<GlComputeApi::MultiDrawElementsIndirectCount>(
        glfwGetProcAddress("glMultiDrawElementsIndirectCount"));
    if (api.multiDrawElementsIndirectCount == nullptr) {
        api.multiDrawElementsIndirectCount = reinterpret_cast<GlComputeApi::MultiDrawElementsIndirectCount>(
            glfwGetProcAddress("glMultiDrawElementsIndirectCountARB"));
    }
    api.multiDrawArraysIndirect =
        reinterpret_cast<GlComputeApi::MultiDrawArraysIndirect>(glfwGetProcAddress("glMultiDrawArraysIndirect"));
    if (api.multiDrawArraysIndirect == nullptr) {
        error = "GL entry point unavailable: glMultiDrawArraysIndirect could not be loaded";
        return false;
    }
    api.multiDrawArraysIndirectCount = reinterpret_cast<GlComputeApi::MultiDrawArraysIndirectCount>(
        glfwGetProcAddress("glMultiDrawArraysIndirectCount"));
    if (api.multiDrawArraysIndirectCount == nullptr) {
        api.multiDrawArraysIndirectCount = reinterpret_cast<GlComputeApi::MultiDrawArraysIndirectCount>(
            glfwGetProcAddress("glMultiDrawArraysIndirectCountARB"));
    }
    // This tool draws arrays: the count variant it needs is the arrays one.
    indirectCount = api.multiDrawArraysIndirectCount != nullptr;
    return true;
}

void GlFinish() noexcept { glFinish(); }

void GlDrawElements(unsigned int mode, int count, unsigned int type, std::size_t byteOffset) noexcept {
    glDrawElements(mode, count, type, reinterpret_cast<const void*>(byteOffset));
}

void GlDrawArrays(unsigned int mode, int first, int count) noexcept { glDrawArrays(mode, first, count); }

void GlReadRgba(int width, int height, void* pixels) noexcept {
    glReadPixels(0, 0, width, height, kGlRgba, kGlUnsignedByte, pixels);
}

std::string GlString(unsigned int name) {
    const unsigned char* s = glGetString(name);
    return s != nullptr ? std::string(reinterpret_cast<const char*>(s)) : std::string("unknown");
}

void GlVersion(int& major, int& minor) noexcept {
    major = 0;
    minor = 0;
    glGetIntegerv(kGlMajorVersion, &major);
    glGetIntegerv(kGlMinorVersion, &minor);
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
    // A null \p initial leaves the store uninitialised (glBufferData with a null pointer), as idea 121 does.
    api_.bufferData(kGlElementArrayBuffer, static_cast<std::ptrdiff_t>(indexCapacity * sizeof(std::uint32_t)), initial,
                    dynamic ? kGlDynamicDraw : kGlStaticDraw);
    api_.bindVertexArray(0);
    return true;
}

void GpuIndexBuffer::Draw(std::size_t firstIndex, std::uint32_t count) const noexcept {
    api_.bindVertexArray(vao_);
    GlDrawElements(kGlTriangles, static_cast<int>(count), kGlUnsignedInt, firstIndex * sizeof(std::uint32_t));
    api_.bindVertexArray(0);
}

void GpuIndexBuffer::Upload(std::size_t firstIndex, std::span<const std::uint32_t> indices) const noexcept {
    // The element buffer is part of the VAO's state, so the VAO is bound while its store is written.
    api_.bindVertexArray(vao_);
    api_.bufferSubData(kGlElementArrayBuffer, static_cast<std::ptrdiff_t>(firstIndex * sizeof(std::uint32_t)),
                       static_cast<std::ptrdiff_t>(indices.size_bytes()), indices.data());
    api_.bindVertexArray(0);
}

void GpuIndexBuffer::Bind() const noexcept { api_.bindVertexArray(vao_); }

void GpuIndexBuffer::BindNone() const noexcept { api_.bindVertexArray(0); }

GpuComputeProgram::~GpuComputeProgram() {
    if (id_ != 0 && IsWindowReady()) api_.deleteProgram(id_);
}

bool GpuComputeProgram::Create(const GlComputeApi& api, const char* source, std::string& error) {
    if (id_ != 0) {
        error = "compute program already created";
        return false;
    }
    api_ = api;
    const unsigned int shader = api_.createShader(kGlComputeShader);
    if (shader == 0) {
        error = "GL refused a compute shader";
        return false;
    }
    api_.shaderSource(shader, 1, &source, nullptr);
    api_.compileShader(shader);
    int status = 0;
    api_.getShaderiv(shader, kGlCompileStatus, &status);
    if (status == 0) {
        int length = 0;
        api_.getShaderiv(shader, kGlInfoLogLength, &length);
        std::string log(static_cast<std::size_t>(length > 1 ? length : 1), '\0');
        api_.getShaderInfoLog(shader, length, nullptr, log.data());
        error = "compute shader does not compile: " + log;
        api_.deleteShader(shader);
        return false;
    }
    const unsigned int program = api_.createProgram();
    api_.attachShader(program, shader);
    api_.linkProgram(program);
    api_.deleteShader(shader);
    api_.getProgramiv(program, kGlLinkStatus, &status);
    if (status == 0) {
        int length = 0;
        api_.getProgramiv(program, kGlInfoLogLength, &length);
        std::string log(static_cast<std::size_t>(length > 1 ? length : 1), '\0');
        api_.getProgramInfoLog(program, length, nullptr, log.data());
        error = "compute program does not link: " + log;
        api_.deleteProgram(program);
        return false;
    }
    id_ = program;
    return true;
}

void GpuComputeProgram::Use() const noexcept { api_.useProgram(id_); }

int GpuComputeProgram::Location(const char* name) const noexcept { return api_.getUniformLocation(id_, name); }

GpuStorage::~GpuStorage() {
    if (id_ != 0 && IsWindowReady()) buffers_.deleteBuffers(1, &id_);
}

bool GpuStorage::Create(const GlBufferApi& buffers, const GlComputeApi& compute, std::size_t bytes, const void* data,
                        bool dynamic, std::string& error) {
    if (id_ != 0) {
        error = "storage buffer already created";
        return false;
    }
    buffers_ = buffers;
    compute_ = compute;
    buffers_.genBuffers(1, &id_);
    if (id_ == 0) {
        error = "GL refused a storage buffer";
        return false;
    }
    buffers_.bindBuffer(kGlShaderStorageBuffer, id_);
    buffers_.bufferData(kGlShaderStorageBuffer, static_cast<std::ptrdiff_t>(bytes), data,
                        dynamic ? kGlDynamicDraw : kGlStaticDraw);
    buffers_.bindBuffer(kGlShaderStorageBuffer, 0);
    bytes_ = bytes;
    return true;
}

void GpuStorage::Upload(std::size_t offset, const void* data, std::size_t bytes) const noexcept {
    buffers_.bindBuffer(kGlShaderStorageBuffer, id_);
    buffers_.bufferSubData(kGlShaderStorageBuffer, static_cast<std::ptrdiff_t>(offset), static_cast<std::ptrdiff_t>(bytes),
                           data);
    buffers_.bindBuffer(kGlShaderStorageBuffer, 0);
}

void GpuStorage::Read(std::size_t offset, void* data, std::size_t bytes) const noexcept {
    buffers_.bindBuffer(kGlShaderStorageBuffer, id_);
    compute_.getBufferSubData(kGlShaderStorageBuffer, static_cast<std::ptrdiff_t>(offset), static_cast<std::ptrdiff_t>(bytes),
                              data);
    buffers_.bindBuffer(kGlShaderStorageBuffer, 0);
}

void GpuStorage::Bind(unsigned int index) const noexcept { compute_.bindBufferBase(kGlShaderStorageBuffer, index, id_); }

void GpuStorage::BindTo(unsigned int target) const noexcept { buffers_.bindBuffer(target, id_); }

void GpuStorage::ClearWord() const noexcept {
    const unsigned int zero = 0;
    buffers_.bindBuffer(kGlShaderStorageBuffer, id_);
    compute_.clearBufferSubData(kGlShaderStorageBuffer, kGlR32ui, 0, 4, kGlRedInteger, kGlUnsignedInt, &zero);
    buffers_.bindBuffer(kGlShaderStorageBuffer, 0);
}

} // namespace nosp::x152
