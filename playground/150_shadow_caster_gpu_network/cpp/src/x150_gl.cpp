// Idea 150: the OpenGL helpers of the shadow-pass tool (declarations and contract: x150_gl.hpp). The loader pattern, the
// timer and the range buffer are idea 146's x146_gl.cpp; the compute program and the storage buffer are idea 123's
// x123_gl.cpp. Copied and renamed.

#include "x150_gl.hpp"

#include "raylib.h"

// glFinish and glGetString are GL 1.1, exported by opengl32 (declared here so the Windows headers stay out of this file).
#if defined(_WIN32)
extern "C" __declspec(dllimport) void __stdcall glFinish(void);
extern "C" __declspec(dllimport) const unsigned char* __stdcall glGetString(unsigned int name);
extern "C" __declspec(dllimport) void __stdcall glGetIntegerv(unsigned int name, int* data);
extern "C" __declspec(dllimport) unsigned int __stdcall glGetError(void);
#else
extern "C" void glFinish(void);
extern "C" const unsigned char* glGetString(unsigned int name);
extern "C" void glGetIntegerv(unsigned int name, int* data);
extern "C" unsigned int glGetError(void);
#endif

// GLFW's loader, linked statically into raylib.lib (the declaration of glfw3.h).
extern "C" void (*glfwGetProcAddress(const char* procname))(void);

namespace nosp::x150 {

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

bool LoadGlComputeApi(GlComputeApi& api, bool& indirectCount, std::string& error) {
#define NOSP_X150_LOAD(member, Type, name) api.member = reinterpret_cast<GlComputeApi::Type>(glfwGetProcAddress(name))
    NOSP_X150_LOAD(createShader, CreateShader, "glCreateShader");
    NOSP_X150_LOAD(deleteShader, DeleteShader, "glDeleteShader");
    NOSP_X150_LOAD(shaderSource, ShaderSource, "glShaderSource");
    NOSP_X150_LOAD(compileShader, CompileShader, "glCompileShader");
    NOSP_X150_LOAD(getShaderiv, GetShaderiv, "glGetShaderiv");
    NOSP_X150_LOAD(getShaderInfoLog, GetShaderInfoLog, "glGetShaderInfoLog");
    NOSP_X150_LOAD(createProgram, CreateProgram, "glCreateProgram");
    NOSP_X150_LOAD(deleteProgram, DeleteProgram, "glDeleteProgram");
    NOSP_X150_LOAD(attachShader, AttachShader, "glAttachShader");
    NOSP_X150_LOAD(linkProgram, LinkProgram, "glLinkProgram");
    NOSP_X150_LOAD(getProgramiv, GetProgramiv, "glGetProgramiv");
    NOSP_X150_LOAD(getProgramInfoLog, GetProgramInfoLog, "glGetProgramInfoLog");
    NOSP_X150_LOAD(useProgram, UseProgram, "glUseProgram");
    NOSP_X150_LOAD(getUniformLocation, GetUniformLocation, "glGetUniformLocation");
    NOSP_X150_LOAD(uniform1ui, Uniform1ui, "glUniform1ui");
    NOSP_X150_LOAD(uniform1f, Uniform1f, "glUniform1f");
    NOSP_X150_LOAD(uniform3f, Uniform3f, "glUniform3f");
    NOSP_X150_LOAD(uniform4fv, Uniform4fv, "glUniform4fv");
    NOSP_X150_LOAD(dispatchCompute, DispatchCompute, "glDispatchCompute");
    NOSP_X150_LOAD(memoryBarrier, MemoryBarrier, "glMemoryBarrier");
    NOSP_X150_LOAD(bindBufferBase, BindBufferBase, "glBindBufferBase");
    NOSP_X150_LOAD(bufferSubData, BufferSubData, "glBufferSubData");
    NOSP_X150_LOAD(getBufferSubData, GetBufferSubData, "glGetBufferSubData");
    NOSP_X150_LOAD(clearBufferSubData, ClearBufferSubData, "glClearBufferSubData");
    NOSP_X150_LOAD(multiDrawArraysIndirect, MultiDrawArraysIndirect, "glMultiDrawArraysIndirect");
    const bool loaded[] = {api.createShader != nullptr,     api.deleteShader != nullptr,       api.shaderSource != nullptr,
                           api.compileShader != nullptr,    api.getShaderiv != nullptr,        api.getShaderInfoLog != nullptr,
                           api.createProgram != nullptr,    api.deleteProgram != nullptr,      api.attachShader != nullptr,
                           api.linkProgram != nullptr,      api.getProgramiv != nullptr,       api.getProgramInfoLog != nullptr,
                           api.useProgram != nullptr,       api.getUniformLocation != nullptr, api.uniform1ui != nullptr,
                           api.uniform1f != nullptr,        api.uniform3f != nullptr,          api.uniform4fv != nullptr,
                           api.dispatchCompute != nullptr,  api.memoryBarrier != nullptr,      api.bindBufferBase != nullptr,
                           api.bufferSubData != nullptr,    api.getBufferSubData != nullptr,   api.clearBufferSubData != nullptr,
                           api.multiDrawArraysIndirect != nullptr};
    const char* const names[] = {"glCreateShader",     "glDeleteShader",       "glShaderSource",   "glCompileShader",
                                 "glGetShaderiv",      "glGetShaderInfoLog",   "glCreateProgram",  "glDeleteProgram",
                                 "glAttachShader",     "glLinkProgram",        "glGetProgramiv",   "glGetProgramInfoLog",
                                 "glUseProgram",       "glGetUniformLocation", "glUniform1ui",     "glUniform1f",
                                 "glUniform3f",        "glUniform4fv",         "glDispatchCompute", "glMemoryBarrier",
                                 "glBindBufferBase",   "glBufferSubData",      "glGetBufferSubData", "glClearBufferSubData",
                                 "glMultiDrawArraysIndirect"};
    if (!AllLoaded(loaded, names, error)) return false;
    // The count variant: core in GL 4.6, or the ARB name. Optional.
    NOSP_X150_LOAD(multiDrawArraysIndirectCount, MultiDrawArraysIndirectCount, "glMultiDrawArraysIndirectCount");
    if (api.multiDrawArraysIndirectCount == nullptr) {
        NOSP_X150_LOAD(multiDrawArraysIndirectCount, MultiDrawArraysIndirectCount, "glMultiDrawArraysIndirectCountARB");
    }
#undef NOSP_X150_LOAD
    indirectCount = api.multiDrawArraysIndirectCount != nullptr;
    return true;
}

void GlVersion(int& major, int& minor) noexcept {
    major = 0;
    minor = 0;
    glGetIntegerv(kGlMajorVersion, &major);
    glGetIntegerv(kGlMinorVersion, &minor);
}

unsigned int GlError() noexcept { return glGetError(); }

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
    buffers_.bufferData(kGlShaderStorageBuffer, static_cast<std::ptrdiff_t>(bytes), data, dynamic ? kGlDynamicDraw : kGlStaticDraw);
    buffers_.bindBuffer(kGlShaderStorageBuffer, 0);
    return true;
}

void GpuStorage::Upload(std::size_t offset, const void* data, std::size_t bytes) const noexcept {
    buffers_.bindBuffer(kGlShaderStorageBuffer, id_);
    compute_.bufferSubData(kGlShaderStorageBuffer, static_cast<std::ptrdiff_t>(offset), static_cast<std::ptrdiff_t>(bytes), data);
    buffers_.bindBuffer(kGlShaderStorageBuffer, 0);
}

void GpuStorage::Read(std::size_t offset, void* data, std::size_t bytes) const noexcept {
    buffers_.bindBuffer(kGlShaderStorageBuffer, id_);
    compute_.getBufferSubData(kGlShaderStorageBuffer, static_cast<std::ptrdiff_t>(offset), static_cast<std::ptrdiff_t>(bytes), data);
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

} // namespace nosp::x150

