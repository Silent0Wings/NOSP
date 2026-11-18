// Idea 126: OpenGL helpers (declarations and contracts: x126_gl.hpp). Plan: .ignore/implementation/plan_free_view_predictive_masks.md.

#include "x126_gl.hpp"

#include "raylib.h"

#include <cmath>
#include <cstring>

// GL 1.1 entry points come from opengl32 (the same declarations as idea 121, kept out of <GL/gl.h>).
#if defined(_WIN32)
extern "C" __declspec(dllimport) void __stdcall glFinish(void);
extern "C" __declspec(dllimport) void __stdcall glDrawElements(unsigned int mode, int count, unsigned int type, const void* indices);
extern "C" __declspec(dllimport) const unsigned char* __stdcall glGetString(unsigned int name);
extern "C" __declspec(dllimport) void __stdcall glGetIntegerv(unsigned int pname, int* params);
extern "C" __declspec(dllimport) void __stdcall glClear(unsigned int mask);
extern "C" __declspec(dllimport) void __stdcall glClearColor(float r, float g, float b, float a);
extern "C" __declspec(dllimport) void __stdcall glClearDepth(double depth);
extern "C" __declspec(dllimport) void __stdcall glEnable(unsigned int cap);
extern "C" __declspec(dllimport) void __stdcall glDisable(unsigned int cap);
extern "C" __declspec(dllimport) void __stdcall glCullFace(unsigned int mode);
extern "C" __declspec(dllimport) void __stdcall glFrontFace(unsigned int mode);
extern "C" __declspec(dllimport) void __stdcall glViewport(int x, int y, int w, int h);
extern "C" __declspec(dllimport) void __stdcall glReadPixels(int x, int y, int w, int h, unsigned int format, unsigned int type, void* pixels);
#else
extern "C" void glFinish(void);
extern "C" void glDrawElements(unsigned int mode, int count, unsigned int type, const void* indices);
extern "C" const unsigned char* glGetString(unsigned int name);
extern "C" void glGetIntegerv(unsigned int pname, int* params);
extern "C" void glClear(unsigned int mask);
extern "C" void glClearColor(float r, float g, float b, float a);
extern "C" void glClearDepth(double depth);
extern "C" void glEnable(unsigned int cap);
extern "C" void glDisable(unsigned int cap);
extern "C" void glCullFace(unsigned int mode);
extern "C" void glFrontFace(unsigned int mode);
extern "C" void glViewport(int x, int y, int w, int h);
extern "C" void glReadPixels(int x, int y, int w, int h, unsigned int format, unsigned int type, void* pixels);
#endif

// GLFW's loader, linked statically into raylib.lib (same declaration as idea 121).
extern "C" void (*glfwGetProcAddress(const char* procname))(void);

namespace nosp::x126 {

namespace {

// GL enums (OpenGL 3.3 and 4.4 headers).
constexpr GLenum kTriangles = 0x0004;
constexpr GLenum kUnsignedInt = 0x1405;
constexpr GLenum kUnsignedByte = 0x1401;
constexpr GLenum kFloat = 0x1406;
constexpr GLenum kRgba = 0x1908;
constexpr GLenum kRgba8 = 0x8058;
constexpr GLenum kDepthComponent24 = 0x81A6;
constexpr GLenum kArrayBuffer = 0x8892;
constexpr GLenum kElementArrayBuffer = 0x8893;
constexpr GLenum kStaticDraw = 0x88E4;
constexpr GLenum kDynamicDraw = 0x88E8;
constexpr GLenum kVertexShader = 0x8B31;
constexpr GLenum kFragmentShader = 0x8B30;
constexpr GLenum kCompileStatus = 0x8B81;
constexpr GLenum kLinkStatus = 0x8B82;
constexpr GLenum kInfoLogLength = 0x8B84;
constexpr GLenum kFramebuffer = 0x8D40;
constexpr GLenum kRenderbuffer = 0x8D41;
constexpr GLenum kColorAttachment0 = 0x8CE0;
constexpr GLenum kDepthAttachment = 0x8D00;
constexpr GLenum kFramebufferComplete = 0x8CD5;
constexpr GLenum kTimeElapsed = 0x88BF;
constexpr GLenum kQueryResult = 0x8866;
constexpr GLbitfield kMapWrite = 0x0002;
constexpr GLbitfield kMapPersistent = 0x0040;
constexpr GLbitfield kMapCoherent = 0x0080;
constexpr GLenum kSyncGpuCommandsComplete = 0x9117;
constexpr GLenum kAlreadySignaled = 0x911A;
constexpr GLenum kConditionSatisfied = 0x911C;
constexpr GLenum kWaitFailed = 0x911D;
constexpr GLbitfield kSyncFlushCommands = 0x00000001;
constexpr GLenum kMajorVersion = 0x821B;
constexpr GLenum kMinorVersion = 0x821C;
constexpr GLenum kDepthTest = 0x0B71;
constexpr GLenum kCullFace = 0x0B44;
constexpr GLenum kBack = 0x0405;
constexpr GLenum kCcw = 0x0901;
constexpr unsigned int kColorBufferBit = 0x4000;
constexpr unsigned int kDepthBufferBit = 0x0100;
constexpr GLboolean kGlFalse = 0;
constexpr std::uint64_t kWaitTimeoutNs = 1000000000ull;

constexpr const char* kVertexSource = R"(#version 330 core
layout(location = 0) in vec3 aPos;
layout(location = 1) in float aId;
uniform mat4 uMvp;
flat out float vId;
void main() {
    gl_Position = uMvp * vec4(aPos, 1.0);
    vId = aId;
}
)";

constexpr const char* kFragmentSource = R"(#version 330 core
flat in float vId;
uniform int uLabel;
out vec4 fragColor;
void main() {
    if (uLabel == 0) {
        fragColor = vec4(0.5, 0.5, 0.5, 1.0);
        return;
    }
    float id = vId + 1.0;
    float r = mod(id, 256.0);
    float g = mod(floor(id / 256.0), 256.0);
    float b = floor(id / 65536.0);
    fragColor = vec4(r / 255.0, g / 255.0, b / 255.0, 1.0);
}
)";

template <class F>
bool Bind(F& fn, const char* name) {
    fn = reinterpret_cast<F>(glfwGetProcAddress(name));
    return fn != nullptr;
}

/// Column-major product out = a * b of two 4 x 4 matrices.
void MatMul(const float* a, const float* b, float* out) noexcept {
    for (int c = 0; c < 4; ++c) {
        for (int r = 0; r < 4; ++r) {
            float s = 0.0f;
            for (int k = 0; k < 4; ++k) s += a[k * 4 + r] * b[c * 4 + k];
            out[c * 4 + r] = s;
        }
    }
}

bool CompileStage(const GlApi& gl, GLenum type, const char* source, GLuint& id, std::string& error) {
    id = gl.glCreateShader(type);
    const GLchar* src = source;
    gl.glShaderSource(id, 1, &src, nullptr);
    gl.glCompileShader(id);
    GLint ok = 0;
    gl.glGetShaderiv(id, kCompileStatus, &ok);
    if (ok == 0) {
        GLint len = 0;
        gl.glGetShaderiv(id, kInfoLogLength, &len);
        std::string log(static_cast<std::size_t>(len > 1 ? len : 1), '\0');
        gl.glGetShaderInfoLog(id, len, nullptr, log.data());
        error = "shader compile failed: " + log;
        return false;
    }
    return true;
}

} // namespace

bool LoadGlApi(GlApi& api, std::string& error) {
    std::string missing;
#define X126_BIND(f)                              \
    if (!Bind(api.f, #f)) {                       \
        missing += " " #f;                        \
    }
    X126_BIND(glCreateShader)
    X126_BIND(glShaderSource)
    X126_BIND(glCompileShader)
    X126_BIND(glGetShaderiv)
    X126_BIND(glGetShaderInfoLog)
    X126_BIND(glCreateProgram)
    X126_BIND(glAttachShader)
    X126_BIND(glLinkProgram)
    X126_BIND(glGetProgramiv)
    X126_BIND(glGetProgramInfoLog)
    X126_BIND(glUseProgram)
    X126_BIND(glGetUniformLocation)
    X126_BIND(glUniformMatrix4fv)
    X126_BIND(glUniform1i)
    X126_BIND(glGenVertexArrays)
    X126_BIND(glBindVertexArray)
    X126_BIND(glGenBuffers)
    X126_BIND(glBindBuffer)
    X126_BIND(glBufferData)
    X126_BIND(glBufferSubData)
    X126_BIND(glVertexAttribPointer)
    X126_BIND(glEnableVertexAttribArray)
    X126_BIND(glGenFramebuffers)
    X126_BIND(glBindFramebuffer)
    X126_BIND(glGenRenderbuffers)
    X126_BIND(glBindRenderbuffer)
    X126_BIND(glRenderbufferStorage)
    X126_BIND(glFramebufferRenderbuffer)
    X126_BIND(glCheckFramebufferStatus)
    X126_BIND(glGenQueries)
    X126_BIND(glBeginQuery)
    X126_BIND(glEndQuery)
    X126_BIND(glGetQueryObjectui64v)
    X126_BIND(glFenceSync)
    X126_BIND(glClientWaitSync)
    X126_BIND(glDeleteSync)
    X126_BIND(glMultiDrawElements)
#undef X126_BIND
    // Optional (GL 4.4 persistent mapping): loaded when present, never required.
    Bind(api.glBufferStorage, "glBufferStorage");
    Bind(api.glMapBufferRange, "glMapBufferRange");
    Bind(api.glUnmapBuffer, "glUnmapBuffer");
    // Optional here (GL 4.3 compute path): GpuMaskNet::Create refuses to run without them.
    Bind(api.glUniform1ui, "glUniform1ui");
    Bind(api.glUniform1f, "glUniform1f");
    Bind(api.glUniform3f, "glUniform3f");
    Bind(api.glUniform1fv, "glUniform1fv");
    Bind(api.glDispatchCompute, "glDispatchCompute");
    Bind(api.glMemoryBarrier, "glMemoryBarrier");
    Bind(api.glBindBufferBase, "glBindBufferBase");
    Bind(api.glGetBufferSubData, "glGetBufferSubData");
    Bind(api.glClearBufferSubData, "glClearBufferSubData");
    Bind(api.glMultiDrawElementsIndirect, "glMultiDrawElementsIndirect");
    if (!Bind(api.glMultiDrawElementsIndirectCount, "glMultiDrawElementsIndirectCount")) {
        Bind(api.glMultiDrawElementsIndirectCount, "glMultiDrawElementsIndirectCountARB");
    }
    if (!missing.empty()) {
        error = "GL entry points unavailable:" + missing;
        return false;
    }
    return true;
}

std::string GlString(unsigned int name) {
    const unsigned char* s = glGetString(name);
    return s ? reinterpret_cast<const char*>(s) : std::string("unknown");
}

void GlFinish() noexcept { glFinish(); }

bool GlVersionAtLeast(const GlApi& gl, int major, int minor) noexcept {
    (void)gl;
    int maj = 0;
    int min = 0;
    glGetIntegerv(kMajorVersion, &maj);
    glGetIntegerv(kMinorVersion, &min);
    return maj > major || (maj == major && min >= minor);
}

void BuildViewProj(const Pose& pose, float fovyDeg, float aspect, float zNear, float zFar, float out[16]) noexcept {
    const V3 f = Normalized(pose.fwd);
    const V3 s = Normalized(Cross(f, pose.up));
    const V3 u = Cross(s, f);
    const V3 e = pose.pos;
    const float view[16] = {
        s.x, u.x, -f.x, 0.0f,
        s.y, u.y, -f.y, 0.0f,
        s.z, u.z, -f.z, 0.0f,
        -Dot(s, e), -Dot(u, e), Dot(f, e), 1.0f,
    };
    const float t = 1.0f / std::tan(fovyDeg * kPi / 360.0f);
    const float proj[16] = {
        t / aspect, 0.0f, 0.0f, 0.0f,
        0.0f, t, 0.0f, 0.0f,
        0.0f, 0.0f, (zFar + zNear) / (zNear - zFar), -1.0f,
        0.0f, 0.0f, 2.0f * zFar * zNear / (zNear - zFar), 0.0f,
    };
    MatMul(proj, view, out);
}

// ---- ViewRenderer ----------------------------------------------------------------------------------------------

bool ViewRenderer::Init(const GlApi& gl, int width, int height, std::string& error) {
    gl_ = &gl;
    width_ = width;
    height_ = height;
    GLuint vs = 0;
    GLuint fs = 0;
    if (!CompileStage(gl, kVertexShader, kVertexSource, vs, error)) return false;
    if (!CompileStage(gl, kFragmentShader, kFragmentSource, fs, error)) return false;
    program_ = gl.glCreateProgram();
    gl.glAttachShader(program_, vs);
    gl.glAttachShader(program_, fs);
    gl.glLinkProgram(program_);
    GLint ok = 0;
    gl.glGetProgramiv(program_, kLinkStatus, &ok);
    if (ok == 0) {
        GLint len = 0;
        gl.glGetProgramiv(program_, kInfoLogLength, &len);
        std::string log(static_cast<std::size_t>(len > 1 ? len : 1), '\0');
        gl.glGetProgramInfoLog(program_, len, nullptr, log.data());
        error = "program link failed: " + log;
        return false;
    }
    mvpLoc_ = gl.glGetUniformLocation(program_, "uMvp");
    labelLoc_ = gl.glGetUniformLocation(program_, "uLabel");

    gl.glGenRenderbuffers(1, &colorRb_);
    gl.glBindRenderbuffer(kRenderbuffer, colorRb_);
    gl.glRenderbufferStorage(kRenderbuffer, kRgba8, width, height);
    gl.glGenRenderbuffers(1, &depthRb_);
    gl.glBindRenderbuffer(kRenderbuffer, depthRb_);
    gl.glRenderbufferStorage(kRenderbuffer, kDepthComponent24, width, height);
    gl.glGenFramebuffers(1, &fbo_);
    gl.glBindFramebuffer(kFramebuffer, fbo_);
    gl.glFramebufferRenderbuffer(kFramebuffer, kColorAttachment0, kRenderbuffer, colorRb_);
    gl.glFramebufferRenderbuffer(kFramebuffer, kDepthAttachment, kRenderbuffer, depthRb_);
    const GLenum status = gl.glCheckFramebufferStatus(kFramebuffer);
    gl.glBindFramebuffer(kFramebuffer, 0);
    if (status != kFramebufferComplete) {
        error = "offscreen framebuffer incomplete";
        return false;
    }
    return true;
}

void ViewRenderer::BeginPass(bool label) const noexcept {
    gl_->glBindFramebuffer(kFramebuffer, fbo_);
    glViewport(0, 0, width_, height_);
    glEnable(kDepthTest);
    if (label) {
        glEnable(kCullFace);
        glCullFace(kBack);
        glFrontFace(kCcw);
    } else {
        glDisable(kCullFace);
    }
    gl_->glUseProgram(program_);
    gl_->glUniform1i(labelLoc_, label ? 1 : 0);
}

void ViewRenderer::SetViewProj(const float* m) const noexcept { gl_->glUniformMatrix4fv(mvpLoc_, 1, kGlFalse, m); }

void ViewRenderer::UseProgram() const noexcept { gl_->glUseProgram(program_); }

void ViewRenderer::Clear() const noexcept {
    glClearColor(0.0f, 0.0f, 0.0f, 0.0f);
    glClearDepth(1.0);
    glClear(kColorBufferBit | kDepthBufferBit);
}

void ViewRenderer::EndPass() const noexcept { gl_->glBindFramebuffer(kFramebuffer, 0); }

void ViewRenderer::ReadColor(std::vector<std::uint8_t>& rgba) const {
    rgba.resize(static_cast<std::size_t>(width_) * static_cast<std::size_t>(height_) * 4u);
    glReadPixels(0, 0, width_, height_, kRgba, kUnsignedByte, rgba.data());
}

void ViewRenderer::DrawElements(GLsizei count) const noexcept { glDrawElements(kTriangles, count, kUnsignedInt, nullptr); }

void ViewRenderer::DrawRanges(const int* counts, const void* const* offsets, int ranges) const noexcept {
    gl_->glMultiDrawElements(kTriangles, counts, kUnsignedInt, offsets, ranges);
}

// ---- MeshBuffers -----------------------------------------------------------------------------------------------

bool MeshBuffers::Create(const GlApi& gl, const std::vector<float>& vertices4, const std::vector<std::uint32_t>& staticIndices,
                         std::size_t ringCapacity, std::string& error) {
    gl_ = &gl;
    ringCapacity_ = ringCapacity;
    persistent_ = ringCapacity > 0 && gl.glBufferStorage != nullptr && gl.glMapBufferRange != nullptr &&
                  gl.glUnmapBuffer != nullptr && GlVersionAtLeast(gl, 4, 4);

    gl.glGenBuffers(1, &vbo_);
    gl.glBindBuffer(kArrayBuffer, vbo_);
    gl.glBufferData(kArrayBuffer, static_cast<GLsizeiptr>(vertices4.size() * sizeof(float)), vertices4.data(), kStaticDraw);

    gl.glGenBuffers(1, &ebo_[0]);
    gl.glBindBuffer(kElementArrayBuffer, ebo_[0]);
    gl.glBufferData(kElementArrayBuffer, static_cast<GLsizeiptr>(staticIndices.size() * sizeof(std::uint32_t)),
                    staticIndices.data(), kStaticDraw);

    const GLbitfield ringFlags = kMapWrite | kMapPersistent | kMapCoherent;
    const GLsizeiptr ringBytes = static_cast<GLsizeiptr>(ringCapacity * sizeof(std::uint32_t));
    for (std::size_t slot = 0; slot < 2 && ringCapacity > 0; ++slot) {
        gl.glGenBuffers(1, &ebo_[1 + slot]);
        gl.glBindBuffer(kElementArrayBuffer, ebo_[1 + slot]);
        if (persistent_) {
            gl.glBufferStorage(kElementArrayBuffer, ringBytes, nullptr, ringFlags);
            mapped_[slot] = static_cast<std::uint32_t*>(gl.glMapBufferRange(kElementArrayBuffer, 0, ringBytes, ringFlags));
            if (mapped_[slot] == nullptr) {
                error = "glMapBufferRange returned null";
                return false;
            }
        } else {
            gl.glBufferData(kElementArrayBuffer, ringBytes, nullptr, kDynamicDraw);
        }
    }

    for (std::size_t k = 0; k < 3; ++k) {
        if (k > 0 && ringCapacity == 0) break;
        gl.glGenVertexArrays(1, &vao_[k]);
        gl.glBindVertexArray(vao_[k]);
        gl.glBindBuffer(kArrayBuffer, vbo_);
        gl.glVertexAttribPointer(0, 3, kFloat, kGlFalse, 16, nullptr);
        gl.glEnableVertexAttribArray(0);
        gl.glVertexAttribPointer(1, 1, kFloat, kGlFalse, 16, reinterpret_cast<const void*>(12));
        gl.glEnableVertexAttribArray(1);
        gl.glBindBuffer(kElementArrayBuffer, ebo_[k]); // recorded in this VAO
    }
    gl.glBindVertexArray(0);
    gl.glBindBuffer(kArrayBuffer, 0);
    return true;
}

void MeshBuffers::Release() noexcept {
    if (gl_ == nullptr) return;
    for (std::size_t slot = 0; slot < 2; ++slot) {
        if (fence_[slot] != nullptr) gl_->glDeleteSync(fence_[slot]);
        fence_[slot] = nullptr;
        if (persistent_ && mapped_[slot] != nullptr) {
            gl_->glBindBuffer(kElementArrayBuffer, ebo_[1 + slot]);
            gl_->glUnmapBuffer(kElementArrayBuffer);
        }
        mapped_[slot] = nullptr;
    }
    gl_ = nullptr;
}

void MeshBuffers::UploadRing(std::size_t slot, const std::uint32_t* data, std::size_t count) noexcept {
    if (persistent_) {
        std::memcpy(mapped_[slot], data, count * sizeof(std::uint32_t));
        return;
    }
    // Bind the slot's own VAO first: the element binding it records must not change the static VAO.
    gl_->glBindVertexArray(vao_[1 + slot]);
    gl_->glBindBuffer(kElementArrayBuffer, ebo_[1 + slot]);
    gl_->glBufferSubData(kElementArrayBuffer, 0, static_cast<GLsizeiptr>(count * sizeof(std::uint32_t)), data);
}

void MeshBuffers::FenceSet(std::size_t slot) noexcept {
    if (fence_[slot] != nullptr) gl_->glDeleteSync(fence_[slot]);
    fence_[slot] = gl_->glFenceSync(kSyncGpuCommandsComplete, 0);
}

void MeshBuffers::FenceWait(std::size_t slot) noexcept {
    if (fence_[slot] == nullptr) return;
    for (;;) {
        const GLenum r = gl_->glClientWaitSync(fence_[slot], kSyncFlushCommands, kWaitTimeoutNs);
        if (r == kAlreadySignaled || r == kConditionSatisfied || r == kWaitFailed) break;
    }
    gl_->glDeleteSync(fence_[slot]);
    fence_[slot] = nullptr;
}

// ---- GpuTimer --------------------------------------------------------------------------------------------------

bool GpuTimer::Create(const GlApi& gl, std::string& error) {
    gl_ = &gl;
    gl.glGenQueries(1, &id_);
    if (id_ == 0) {
        error = "glGenQueries returned no query";
        return false;
    }
    return true;
}

void GpuTimer::Begin() const noexcept { gl_->glBeginQuery(kTimeElapsed, id_); }

void GpuTimer::End() const noexcept { gl_->glEndQuery(kTimeElapsed); }

std::uint64_t GpuTimer::Elapsed() const noexcept {
    GLuint64 v = 0;
    gl_->glGetQueryObjectui64v(id_, kQueryResult, &v);
    return static_cast<std::uint64_t>(v);
}

} // namespace nosp::x126
