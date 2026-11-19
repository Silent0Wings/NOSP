// Idea 151 (idea 120's fixed variant): the frustum decision made ON the GPU, with and without a network.
// Plan: .ignore/implementation/plan_frustum_early_stop_gpu_network.md.
//
// Per view and arm the tool times, with glFinish on both sides:
//   decision  the compute passes only (for a network arm: the hidden pass and the cull pass with the output layer)
//   frame     the same decision, then the indirect draw of the mesh that reads the decision's commands on the GPU
// Arms: exact (six-plane box test per group), floor (every group kept, no test), net (the network, weights in GPU buffers).
// Nothing is read back to the CPU inside a timed interval. After the timing, a separate pass reads the flags back to
// count kept groups, network accepts, extra and missed groups, and to compare the GPU answers with a CPU reference.
//
// Standalone: Win32 + WGL + OpenGL 4.3 core, no engine library, no raylib. Exit codes: 0 ok, 1 error, 2 bad arguments,
// 3 not on AC power (time mode, without --allow-battery), 5 no OpenGL 4.3 context.
//
//   nosp_x151_frustum_gpu_net --self-check
//   nosp_x151_frustum_gpu_net --scene scene.bin --out PREFIX --warmup N --repeats N --width W --height H
//                             [--net NAME=FILE:TAU]... --arm NAME=exact|floor|net:NETNAME ... [--allow-battery]

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>

#include <GL/gl.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>

#include "x151_shaders.hpp"

// Ask hybrid-graphics drivers for the discrete GPU (read by the driver when the exe starts).
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 0x00000001;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}

namespace {

using namespace nosp::x151;

// -- OpenGL entry points beyond GL 1.1 -------------------------------------------------------------------------------

using GLchar = char;
using GLsizeiptr = std::ptrdiff_t;
using GLintptr = std::ptrdiff_t;
using GLuint64 = std::uint64_t;

constexpr GLenum GL_ARRAY_BUFFER = 0x8892;
constexpr GLenum GL_ELEMENT_ARRAY_BUFFER = 0x8893;
constexpr GLenum GL_SHADER_STORAGE_BUFFER = 0x90D2;
constexpr GLenum GL_DRAW_INDIRECT_BUFFER = 0x8F3F;
constexpr GLenum GL_STATIC_DRAW = 0x88E4;
constexpr GLenum GL_DYNAMIC_COPY = 0x88EA;
constexpr GLenum GL_COMPUTE_SHADER = 0x91B9;
constexpr GLenum GL_VERTEX_SHADER = 0x8B31;
constexpr GLenum GL_FRAGMENT_SHADER = 0x8B30;
constexpr GLenum GL_COMPILE_STATUS = 0x8B81;
constexpr GLenum GL_LINK_STATUS = 0x8B82;
constexpr GLenum GL_SHADER_STORAGE_BARRIER_BIT = 0x2000;
constexpr GLenum GL_COMMAND_BARRIER_BIT = 0x0040;
constexpr GLenum GL_BUFFER_UPDATE_BARRIER_BIT = 0x0200;
constexpr GLenum GL_FRAMEBUFFER = 0x8D40;
constexpr GLenum GL_RENDERBUFFER = 0x8D41;
constexpr GLenum GL_COLOR_ATTACHMENT0 = 0x8CE0;
constexpr GLenum GL_DEPTH_ATTACHMENT = 0x8D00;
constexpr GLenum GL_FRAMEBUFFER_COMPLETE = 0x8CD5;
constexpr GLenum GL_RGBA8_ = 0x8058;
constexpr GLenum GL_DEPTH_COMPONENT24 = 0x81A6;
constexpr GLenum GL_TIME_ELAPSED = 0x88BF;
constexpr GLenum GL_QUERY_RESULT = 0x8866;
constexpr GLenum GL_MAJOR_VERSION = 0x821B;
constexpr GLenum GL_MINOR_VERSION = 0x821C;

#define X151_GL_FUNCS(X) \
    X(GLuint, glCreateShader, (GLenum)) \
    X(void, glShaderSource, (GLuint, GLsizei, const GLchar* const*, const GLint*)) \
    X(void, glCompileShader, (GLuint)) \
    X(void, glGetShaderiv, (GLuint, GLenum, GLint*)) \
    X(void, glGetShaderInfoLog, (GLuint, GLsizei, GLsizei*, GLchar*)) \
    X(void, glDeleteShader, (GLuint)) \
    X(GLuint, glCreateProgram, ()) \
    X(void, glAttachShader, (GLuint, GLuint)) \
    X(void, glLinkProgram, (GLuint)) \
    X(void, glGetProgramiv, (GLuint, GLenum, GLint*)) \
    X(void, glGetProgramInfoLog, (GLuint, GLsizei, GLsizei*, GLchar*)) \
    X(void, glUseProgram, (GLuint)) \
    X(GLint, glGetUniformLocation, (GLuint, const GLchar*)) \
    X(void, glUniform1i, (GLint, GLint)) \
    X(void, glUniform1ui, (GLint, GLuint)) \
    X(void, glUniform1f, (GLint, GLfloat)) \
    X(void, glUniform1fv, (GLint, GLsizei, const GLfloat*)) \
    X(void, glUniform4fv, (GLint, GLsizei, const GLfloat*)) \
    X(void, glUniform4iv, (GLint, GLsizei, const GLint*)) \
    X(void, glUniformMatrix4fv, (GLint, GLsizei, GLboolean, const GLfloat*)) \
    X(void, glDispatchCompute, (GLuint, GLuint, GLuint)) \
    X(void, glMemoryBarrier, (GLbitfield)) \
    X(void, glGenBuffers, (GLsizei, GLuint*)) \
    X(void, glBindBuffer, (GLenum, GLuint)) \
    X(void, glBufferData, (GLenum, GLsizeiptr, const void*, GLenum)) \
    X(void, glBindBufferBase, (GLenum, GLuint, GLuint)) \
    X(void, glGetBufferSubData, (GLenum, GLintptr, GLsizeiptr, void*)) \
    X(void, glGenVertexArrays, (GLsizei, GLuint*)) \
    X(void, glBindVertexArray, (GLuint)) \
    X(void, glVertexAttribPointer, (GLuint, GLint, GLenum, GLboolean, GLsizei, const void*)) \
    X(void, glEnableVertexAttribArray, (GLuint)) \
    X(void, glMultiDrawElementsIndirect, (GLenum, GLenum, const void*, GLsizei, GLsizei)) \
    X(void, glGenFramebuffers, (GLsizei, GLuint*)) \
    X(void, glBindFramebuffer, (GLenum, GLuint)) \
    X(void, glFramebufferRenderbuffer, (GLenum, GLenum, GLenum, GLuint)) \
    X(void, glGenRenderbuffers, (GLsizei, GLuint*)) \
    X(void, glBindRenderbuffer, (GLenum, GLuint)) \
    X(void, glRenderbufferStorage, (GLenum, GLenum, GLsizei, GLsizei)) \
    X(GLenum, glCheckFramebufferStatus, (GLenum)) \
    X(void, glGenQueries, (GLsizei, GLuint*)) \
    X(void, glBeginQuery, (GLenum, GLuint)) \
    X(void, glEndQuery, (GLenum)) \
    X(void, glGetQueryObjectui64v, (GLuint, GLenum, GLuint64*))

#define X151_DECLARE(ret, name, args) ret (APIENTRY* name) args = nullptr;
X151_GL_FUNCS(X151_DECLARE)
#undef X151_DECLARE

struct Fail : std::runtime_error {
    int code;
    Fail(int c, const std::string& what) : std::runtime_error(what), code(c) {}
};

// A hidden window with an OpenGL 4.3 core context. Nothing is presented: the draw goes to an off-screen framebuffer.
struct GlContext {
    HWND window = nullptr;
    HDC dc = nullptr;
    HGLRC rc = nullptr;

    GlContext() {
        WNDCLASSA wc{};
        wc.lpfnWndProc = DefWindowProcA;
        wc.hInstance = GetModuleHandleA(nullptr);
        wc.lpszClassName = "nosp_x151_window";
        wc.style = CS_OWNDC;
        RegisterClassA(&wc);
        window = CreateWindowA(wc.lpszClassName, "nosp_x151", WS_OVERLAPPEDWINDOW, 0, 0, 64, 64, nullptr, nullptr,
                               wc.hInstance, nullptr);
        if (window == nullptr) {
            throw Fail(5, "CreateWindow failed");
        }
        dc = GetDC(window);
        PIXELFORMATDESCRIPTOR pfd{};
        pfd.nSize = sizeof(pfd);
        pfd.nVersion = 1;
        pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
        pfd.iPixelType = PFD_TYPE_RGBA;
        pfd.cColorBits = 32;
        pfd.cDepthBits = 24;
        const int format = ChoosePixelFormat(dc, &pfd);
        if (format == 0 || !SetPixelFormat(dc, format, &pfd)) {
            throw Fail(5, "no OpenGL pixel format");
        }
        HGLRC legacy = wglCreateContext(dc);
        if (legacy == nullptr || !wglMakeCurrent(dc, legacy)) {
            throw Fail(5, "no OpenGL context");
        }
        using CreateAttribs = HGLRC(WINAPI*)(HDC, HGLRC, const int*);
        const auto create = reinterpret_cast<CreateAttribs>(
            reinterpret_cast<void*>(wglGetProcAddress("wglCreateContextAttribsARB")));
        if (create == nullptr) {
            throw Fail(5, "wglCreateContextAttribsARB is missing");
        }
        const int attribs[] = {0x2091, 4, 0x2092, 3, 0x9126, 0x0001, 0};  // major 4, minor 3, core profile
        rc = create(dc, nullptr, attribs);
        wglMakeCurrent(nullptr, nullptr);
        wglDeleteContext(legacy);
        if (rc == nullptr || !wglMakeCurrent(dc, rc)) {
            throw Fail(5, "no OpenGL 4.3 core context on this machine");
        }
#define X151_LOAD(ret, name, args) \
        name = reinterpret_cast<ret (APIENTRY*) args>(reinterpret_cast<void*>(wglGetProcAddress(#name))); \
        if (name == nullptr) { throw Fail(5, std::string("OpenGL entry point missing: ") + #name); }
        X151_GL_FUNCS(X151_LOAD)
#undef X151_LOAD
        GLint major = 0;
        GLint minor = 0;
        glGetIntegerv(GL_MAJOR_VERSION, &major);
        glGetIntegerv(GL_MINOR_VERSION, &minor);
        if (major < 4 || (major == 4 && minor < 3)) {
            throw Fail(5, "the context is older than OpenGL 4.3");
        }
    }
    ~GlContext() {
        wglMakeCurrent(nullptr, nullptr);
        if (rc != nullptr) {
            wglDeleteContext(rc);
        }
        if (window != nullptr) {
            if (dc != nullptr) {
                ReleaseDC(window, dc);
            }
            DestroyWindow(window);
        }
    }
    GlContext(const GlContext&) = delete;
    GlContext& operator=(const GlContext&) = delete;
};

std::string glText(GLenum name) {
    const GLubyte* s = glGetString(name);
    return s != nullptr ? std::string(reinterpret_cast<const char*>(s)) : std::string("unknown");
}

GLuint compile(GLenum kind, const std::string& source, const char* label) {
    const GLuint shader = glCreateShader(kind);
    const char* text = source.c_str();
    glShaderSource(shader, 1, &text, nullptr);
    glCompileShader(shader);
    GLint ok = 0;
    glGetShaderiv(shader, GL_COMPILE_STATUS, &ok);
    if (ok == 0) {
        char log[4096] = {0};
        glGetShaderInfoLog(shader, sizeof(log) - 1, nullptr, log);
        throw Fail(1, std::string("shader ") + label + " does not compile: " + log);
    }
    return shader;
}

GLuint link(const std::vector<GLuint>& shaders, const char* label) {
    const GLuint program = glCreateProgram();
    for (GLuint s : shaders) {
        glAttachShader(program, s);
    }
    glLinkProgram(program);
    GLint ok = 0;
    glGetProgramiv(program, GL_LINK_STATUS, &ok);
    if (ok == 0) {
        char log[4096] = {0};
        glGetProgramInfoLog(program, sizeof(log) - 1, nullptr, log);
        throw Fail(1, std::string("program ") + label + " does not link: " + log);
    }
    for (GLuint s : shaders) {
        glDeleteShader(s);
    }
    return program;
}

GLuint computeProgram(const std::string& defines, const char* body, const char* label) {
    return link({compile(GL_COMPUTE_SHADER, "#version 430\n" + defines + body, label)}, label);
}

GLuint makeBuffer(GLenum target, std::size_t bytes, const void* data, GLenum usage) {
    GLuint id = 0;
    glGenBuffers(1, &id);
    glBindBuffer(target, id);
    glBufferData(target, static_cast<GLsizeiptr>(std::max<std::size_t>(bytes, 4)), data, usage);
    return id;
}

// -- inputs ----------------------------------------------------------------------------------------------------------

constexpr int kViewFloats = 48;  // 6 planes x 4, 8 features, the 4x4 view-projection (row-major)

struct Scene {
    std::uint32_t groups = 0;
    std::uint32_t views = 0;
    std::vector<float> boxes;           // groups x 8: lo xyz, 0, hi xyz, 0
    std::vector<std::uint32_t> ranges;  // groups x 2: firstIndex, index count
    std::vector<float> viewData;        // views x 48
    std::vector<float> vertices;        // xyz
    std::vector<std::uint32_t> indices;
};

template <typename T>
void readArray(std::ifstream& in, std::vector<T>& out, std::size_t count, const std::string& path) {
    out.resize(count);
    in.read(reinterpret_cast<char*>(out.data()), static_cast<std::streamsize>(count * sizeof(T)));
    if (!in) {
        throw Fail(1, path + ": the file is shorter than its header says");
    }
}

// scene.bin: "X151", uint32 version 1, groups, views, vertices, indices; then boxes, ranges, views, vertices, indices.
Scene readScene(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        throw Fail(1, "cannot open " + path);
    }
    char magic[4] = {0};
    std::uint32_t head[5] = {0};
    in.read(magic, 4);
    in.read(reinterpret_cast<char*>(head), sizeof(head));
    if (!in || std::memcmp(magic, "X151", 4) != 0 || head[0] != 1) {
        throw Fail(1, path + ": not a version 1 scene file of idea 151");
    }
    Scene s;
    s.groups = head[1];
    s.views = head[2];
    if (s.groups == 0 || s.views == 0 || head[3] == 0 || head[4] == 0 || head[4] % 3 != 0) {
        throw Fail(1, path + ": empty scene");
    }
    readArray(in, s.boxes, std::size_t{s.groups} * 8, path);
    readArray(in, s.ranges, std::size_t{s.groups} * 2, path);
    readArray(in, s.viewData, std::size_t{s.views} * kViewFloats, path);
    readArray(in, s.vertices, std::size_t{head[3]} * 3, path);
    readArray(in, s.indices, std::size_t{head[4]}, path);
    for (std::uint32_t g = 0; g < s.groups; ++g) {
        if (std::uint64_t{s.ranges[2 * g]} + s.ranges[2 * g + 1] > s.indices.size()) {
            throw Fail(1, path + ": a group's index range is out of the index buffer");
        }
    }
    return s;
}

struct Net {
    std::string name;
    float tau = 0.0f;
    std::vector<int> dims;                  // 8, hidden..., groups
    std::vector<std::vector<float>> w;      // per layer, out x in row-major
    std::vector<std::vector<float>> b;
    GLuint hidBuffer = 0;                   // hidden layers' weights and biases
    GLuint outBuffer = 0;                   // per group: hidDim weights, then the bias
    std::vector<GLint> layerDesc;           // per hidden layer: inDim, outDim, wOff, bOff
};

// net.bin: "N151", uint32 layers, uint32 dims[layers + 1], then per layer W (out x in, row-major) and b (out), float32.
Net readNet(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        throw Fail(1, "cannot open " + path);
    }
    char magic[4] = {0};
    std::uint32_t layers = 0;
    in.read(magic, 4);
    in.read(reinterpret_cast<char*>(&layers), 4);
    if (!in || std::memcmp(magic, "N151", 4) != 0 || layers < 2 || layers > kMaxHidden + 1) {
        throw Fail(1, path + ": not a network file of idea 151 (1 to 4 hidden layers)");
    }
    std::vector<std::uint32_t> dims;
    readArray(in, dims, layers + 1, path);
    Net net;
    for (std::uint32_t d : dims) {
        net.dims.push_back(static_cast<int>(d));
    }
    if (net.dims[0] != kFeatures) {
        throw Fail(1, path + ": the network must read 8 features");
    }
    for (std::uint32_t l = 0; l < layers; ++l) {
        if (l + 1 < layers && (net.dims[l + 1] < 1 || net.dims[l + 1] > kMaxWidth)) {
            throw Fail(1, path + ": a hidden layer is wider than 128");
        }
        net.w.emplace_back();
        net.b.emplace_back();
        readArray(in, net.w.back(), std::size_t(net.dims[l + 1]) * std::size_t(net.dims[l]), path);
        readArray(in, net.b.back(), std::size_t(net.dims[l + 1]), path);
    }
    return net;
}

void uploadNet(Net& net) {
    const int hidden = static_cast<int>(net.dims.size()) - 2;
    std::vector<float> packed;
    for (int l = 0; l < hidden; ++l) {
        const int wOff = static_cast<int>(packed.size());
        packed.insert(packed.end(), net.w[l].begin(), net.w[l].end());
        const int bOff = static_cast<int>(packed.size());
        packed.insert(packed.end(), net.b[l].begin(), net.b[l].end());
        net.layerDesc.insert(net.layerDesc.end(), {net.dims[l], net.dims[l + 1], wOff, bOff});
    }
    net.hidBuffer = makeBuffer(GL_SHADER_STORAGE_BUFFER, packed.size() * 4, packed.data(), GL_STATIC_DRAW);
    const int hid = net.dims[hidden];
    const int groups = net.dims.back();
    std::vector<float> out(std::size_t(groups) * std::size_t(hid + 1));
    for (int g = 0; g < groups; ++g) {
        std::copy_n(net.w[hidden].begin() + std::ptrdiff_t(g) * hid, hid, out.begin() + std::ptrdiff_t(g) * (hid + 1));
        out[std::size_t(g) * std::size_t(hid + 1) + std::size_t(hid)] = net.b[hidden][g];
    }
    net.outBuffer = makeBuffer(GL_SHADER_STORAGE_BUFFER, out.size() * 4, out.data(), GL_STATIC_DRAW);
}

// -- CPU references (never timed) --------------------------------------------------------------------------------------

bool cpuInView(const float* box, const float* planes) {
    for (int p = 0; p < 6; ++p) {
        const float* n = planes + 4 * p;
        float d = n[3];
        for (int a = 0; a < 3; ++a) {
            d += n[a] * (n[a] >= 0.0f ? box[4 + a] : box[a]);
        }
        if (d < 0.0f) {
            return false;
        }
    }
    return true;
}

std::vector<float> cpuLogits(const Net& net, const float* feat) {
    std::vector<float> x(feat, feat + kFeatures);
    const std::size_t layers = net.w.size();
    for (std::size_t l = 0; l < layers; ++l) {
        const int in = net.dims[l];
        const int out = net.dims[l + 1];
        std::vector<float> y(std::size_t(out), 0.0f);
        for (int j = 0; j < out; ++j) {
            float acc = net.b[l][std::size_t(j)];
            const float* row = net.w[l].data() + std::size_t(j) * std::size_t(in);
            for (int i = 0; i < in; ++i) {
                acc += row[i] * x[std::size_t(i)];
            }
            y[std::size_t(j)] = (l + 1 < layers) ? std::max(acc, 0.0f) : acc;
        }
        x.swap(y);
    }
    return x;
}

// -- the GPU side ------------------------------------------------------------------------------------------------------

enum class Mode { Exact = 0, Floor = 1, Net = 2 };

struct Arm {
    std::string name;
    Mode mode = Mode::Exact;
    int net = -1;
};

struct CullProgram {
    GLuint id = 0;
    GLint planes = -1;
    GLint groups = -1;
    GLint hidDim = -1;
    GLint tau = -1;
};

struct Gpu {
    const Scene* scene = nullptr;
    std::vector<Net>* nets = nullptr;
    CullProgram cull[3];
    CullProgram cullFlags[3];
    GLuint hidden = 0;
    GLint hiddenFeat = -1;
    GLint hiddenLayer = -1;
    GLuint draw = 0;
    GLint drawViewProj = -1;
    GLuint boxes = 0, ranges = 0, cmds = 0, flags = 0, hid = 0, vao = 0, vbo = 0, ebo = 0, fbo = 0, query = 0;
    int hiddenLayers = 0;

    static CullProgram makeCull(int mode, bool withFlags) {
        std::string defines = "#define MODE " + std::to_string(mode) + "\n";
        if (withFlags) {
            defines += "#define WRITE_FLAGS\n";
        }
        CullProgram p;
        p.id = computeProgram(defines, kCullBody, "cull");
        p.planes = glGetUniformLocation(p.id, "planes");
        p.groups = glGetUniformLocation(p.id, "groups");
        p.hidDim = glGetUniformLocation(p.id, "hidDim");
        p.tau = glGetUniformLocation(p.id, "tau");
        return p;
    }

    Gpu(const Scene& s, std::vector<Net>& n, int width, int height) : scene(&s), nets(&n) {
        for (int m = 0; m < 3; ++m) {
            cull[m] = makeCull(m, false);
            cullFlags[m] = makeCull(m, true);
        }
        if (!n.empty()) {
            hiddenLayers = static_cast<int>(n[0].dims.size()) - 2;
            hidden = computeProgram("#define NL " + std::to_string(hiddenLayers) + "\n", kHiddenBody, "hidden");
            hiddenFeat = glGetUniformLocation(hidden, "feat");
            hiddenLayer = glGetUniformLocation(hidden, "layer");
            for (Net& net : n) {
                uploadNet(net);
            }
        }
        draw = link({compile(GL_VERTEX_SHADER, kDrawVertex, "draw.vert"),
                     compile(GL_FRAGMENT_SHADER, kDrawFragment, "draw.frag")}, "draw");
        drawViewProj = glGetUniformLocation(draw, "viewProj");

        boxes = makeBuffer(GL_SHADER_STORAGE_BUFFER, s.boxes.size() * 4, s.boxes.data(), GL_STATIC_DRAW);
        ranges = makeBuffer(GL_SHADER_STORAGE_BUFFER, s.ranges.size() * 4, s.ranges.data(), GL_STATIC_DRAW);
        cmds = makeBuffer(GL_SHADER_STORAGE_BUFFER, std::size_t{s.groups} * 20, nullptr, GL_DYNAMIC_COPY);
        flags = makeBuffer(GL_SHADER_STORAGE_BUFFER, std::size_t{s.groups} * 4, nullptr, GL_DYNAMIC_COPY);
        hid = makeBuffer(GL_SHADER_STORAGE_BUFFER, std::size_t{kMaxWidth} * 4, nullptr, GL_DYNAMIC_COPY);
        glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 1, hid);
        glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 2, boxes);
        glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 3, ranges);
        glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 4, cmds);
        glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 5, hid);  // a valid buffer for the arms that do not read it
        glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 6, flags);

        glGenVertexArrays(1, &vao);
        glBindVertexArray(vao);
        vbo = makeBuffer(GL_ARRAY_BUFFER, s.vertices.size() * 4, s.vertices.data(), GL_STATIC_DRAW);
        glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, 12, nullptr);
        glEnableVertexAttribArray(0);
        ebo = makeBuffer(GL_ELEMENT_ARRAY_BUFFER, s.indices.size() * 4, s.indices.data(), GL_STATIC_DRAW);
        glBindBuffer(GL_DRAW_INDIRECT_BUFFER, cmds);

        GLuint colour = 0;
        GLuint depth = 0;
        glGenFramebuffers(1, &fbo);
        glBindFramebuffer(GL_FRAMEBUFFER, fbo);
        glGenRenderbuffers(1, &colour);
        glBindRenderbuffer(GL_RENDERBUFFER, colour);
        glRenderbufferStorage(GL_RENDERBUFFER, GL_RGBA8_, width, height);
        glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_RENDERBUFFER, colour);
        glGenRenderbuffers(1, &depth);
        glBindRenderbuffer(GL_RENDERBUFFER, depth);
        glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, width, height);
        glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, depth);
        if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE) {
            throw Fail(1, "the off-screen framebuffer is not complete");
        }
        glViewport(0, 0, width, height);
        glEnable(GL_DEPTH_TEST);
        glClearColor(0.0f, 0.0f, 0.0f, 1.0f);
        glGenQueries(1, &query);
    }

    // The decision of one view: compute passes only; the answer is the command buffer, left on the GPU.
    void decide(const Arm& arm, std::uint32_t view, bool withFlags) const {
        const float* v = scene->viewData.data() + std::size_t{view} * kViewFloats;
        const CullProgram& p = (withFlags ? cullFlags : cull)[static_cast<int>(arm.mode)];
        if (arm.mode == Mode::Net) {
            const Net& net = (*nets)[std::size_t(arm.net)];
            glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 0, net.hidBuffer);
            glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 5, net.outBuffer);
            glUseProgram(hidden);
            glUniform1fv(hiddenFeat, kFeatures, v + 24);
            glUniform4iv(hiddenLayer, hiddenLayers, net.layerDesc.data());
            glDispatchCompute(1, 1, 1);
            glMemoryBarrier(GL_SHADER_STORAGE_BARRIER_BIT);
            glUseProgram(p.id);
            glUniform1i(p.hidDim, net.dims[std::size_t(hiddenLayers)]);
            glUniform1f(p.tau, net.tau);
        } else {
            glUseProgram(p.id);
        }
        glUniform4fv(p.planes, 6, v);
        glUniform1ui(p.groups, scene->groups);
        glDispatchCompute((scene->groups + 63u) / 64u, 1, 1);
        glMemoryBarrier(GL_COMMAND_BARRIER_BIT | GL_SHADER_STORAGE_BARRIER_BIT);
    }

    // The draw of one view: one indirect command per group, read from the buffer the decision wrote.
    void drawView(std::uint32_t view) const {
        const float* v = scene->viewData.data() + std::size_t{view} * kViewFloats;
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        glUseProgram(draw);
        glUniformMatrix4fv(drawViewProj, 1, GL_TRUE, v + 32);
        glMultiDrawElementsIndirect(GL_TRIANGLES, GL_UNSIGNED_INT, nullptr, static_cast<GLsizei>(scene->groups), 0);
    }

    std::vector<std::uint32_t> readFlags(const Arm& arm, std::uint32_t view) const {
        decide(arm, view, true);
        glMemoryBarrier(GL_BUFFER_UPDATE_BARRIER_BIT);
        glFinish();
        std::vector<std::uint32_t> out(scene->groups);
        glBindBuffer(GL_SHADER_STORAGE_BUFFER, flags);
        glGetBufferSubData(GL_SHADER_STORAGE_BUFFER, 0, static_cast<GLsizeiptr>(out.size() * 4), out.data());
        return out;
    }

    std::vector<std::uint32_t> readCommands() const {
        std::vector<std::uint32_t> out(std::size_t{scene->groups} * 5);
        glBindBuffer(GL_SHADER_STORAGE_BUFFER, cmds);
        glGetBufferSubData(GL_SHADER_STORAGE_BUFFER, 0, static_cast<GLsizeiptr>(out.size() * 4), out.data());
        return out;
    }
};

std::int64_t nowNs() {
    static LARGE_INTEGER freq = [] {
        LARGE_INTEGER f;
        QueryPerformanceFrequency(&f);
        return f;
    }();
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    return static_cast<std::int64_t>((static_cast<long double>(t.QuadPart) * 1e9L) / static_cast<long double>(freq.QuadPart));
}

bool onAcPower() {
    SYSTEM_POWER_STATUS s{};
    return GetSystemPowerStatus(&s) != 0 && s.ACLineStatus == 1;
}

// -- self-check --------------------------------------------------------------------------------------------------------

int selfCheck() {
    GlContext context;
    // Four unit boxes on the x axis at -3, -1, 1, 3; a view that keeps -2 <= x <= 2. One triangle per box.
    Scene s;
    s.groups = 4;
    s.views = 1;
    const float centres[4] = {-3.0f, -1.0f, 1.0f, 3.0f};
    for (std::uint32_t g = 0; g < 4; ++g) {
        const float c = centres[g];
        s.boxes.insert(s.boxes.end(), {c - 0.4f, -0.4f, -0.4f, 0.0f, c + 0.4f, 0.4f, 0.4f, 0.0f});
        s.ranges.insert(s.ranges.end(), {3 * g, 3u});
        s.vertices.insert(s.vertices.end(), {c - 0.4f, -0.4f, 0.0f, c + 0.4f, -0.4f, 0.0f, c, 0.4f, 0.0f});
        s.indices.insert(s.indices.end(), {3 * g, 3 * g + 1, 3 * g + 2});
    }
    s.viewData.assign(kViewFloats, 0.0f);
    const float planes[24] = {1, 0, 0, 2, -1, 0, 0, 2, 0, 1, 0, 100, 0, -1, 0, 100, 0, 0, 1, 100, 0, 0, -1, 100};
    std::copy_n(planes, 24, s.viewData.begin());
    s.viewData[24] = 1.0f;  // features: 1, 0, ...
    for (int i = 0; i < 4; ++i) {
        s.viewData[std::size_t(32 + 5 * i)] = (i == 0) ? 0.25f : 1.0f;  // a scale on x, identity elsewhere
    }
    // Network 8 -> 2 -> 4: hidden = relu([f0, -f0]) = [1, 0]; logits = [5, -5, -5, -5] . hidden[0]; tau 0.
    std::vector<Net> nets(1);
    Net& net = nets[0];
    net.name = "check";
    net.tau = 0.0f;
    net.dims = {8, 2, 4};
    net.w = {std::vector<float>(16, 0.0f), {5, 0, -5, 0, -5, 0, -5, 0}};
    net.w[0][0] = 1.0f;
    net.w[0][8] = -1.0f;
    net.b = {{0.0f, 0.0f}, {0.0f, 0.0f, 0.0f, 0.0f}};
    Gpu gpu(s, nets, 64, 64);

    const std::uint32_t wantExact[4] = {0, 1, 1, 0};
    const std::uint32_t wantFloor[4] = {1, 1, 1, 1};
    const std::uint32_t wantNet[4] = {3, 1, 1, 0};  // group 0 accepted by the network (bit 1) though outside the view
    const Arm arms[3] = {{"exact", Mode::Exact, -1}, {"floor", Mode::Floor, -1}, {"net", Mode::Net, 0}};
    const std::uint32_t* wants[3] = {wantExact, wantFloor, wantNet};
    int bad = 0;
    for (int a = 0; a < 3; ++a) {
        const std::vector<std::uint32_t> got = gpu.readFlags(arms[a], 0);
        gpu.decide(arms[a], 0, false);  // the timed path's program must write the same commands
        glFinish();
        const std::vector<std::uint32_t> cmd = gpu.readCommands();
        for (std::uint32_t g = 0; g < 4; ++g) {
            const std::uint32_t wantCount = (wants[a][g] & 1u) != 0 ? 3u : 0u;
            if (got[g] != wants[a][g] || cmd[5 * g] != wantCount || cmd[5 * g + 1] != 1u || cmd[5 * g + 2] != 3 * g) {
                std::printf("self-check: arm %s group %u: flag %u (want %u), command count %u (want %u)\n",
                            arms[a].name.c_str(), g, got[g], wants[a][g], cmd[5 * g], wantCount);
                ++bad;
            }
        }
        gpu.drawView(0);
        glFinish();
    }
    // The CPU references agree with the expected answers too.
    const std::vector<float> logits = cpuLogits(net, s.viewData.data() + 24);
    for (std::uint32_t g = 0; g < 4; ++g) {
        if (cpuInView(s.boxes.data() + 8 * g, planes) != (wantExact[g] != 0) || (logits[g] >= 0.0f) != (g == 0)) {
            std::printf("self-check: the CPU reference is wrong on group %u\n", g);
            ++bad;
        }
    }
    const GLenum err = glGetError();
    if (err != GL_NO_ERROR) {
        std::printf("self-check: OpenGL error 0x%04X\n", err);
        ++bad;
    }
    std::printf("renderer: %s\nversion: %s\n", glText(GL_RENDERER).c_str(), glText(GL_VERSION).c_str());
    std::printf(bad == 0 ? "self-check OK\n" : "self-check FAILED\n");
    return bad == 0 ? 0 : 1;
}

// -- time mode ---------------------------------------------------------------------------------------------------------

struct Options {
    std::string scene, out;
    int warmup = 5, repeats = 20, width = 1024, height = 1024;
    bool allowBattery = false;
    std::vector<std::pair<std::string, std::string>> nets;  // name, "file:tau"
    std::vector<std::pair<std::string, std::string>> arms;  // name, spec
};

int timeMode(const Options& opt) {
    const bool ac = onAcPower();
    if (!ac && !opt.allowBattery) {
        std::printf("not on AC power; nothing is timed on battery\n");
        return 3;
    }
    Scene scene = readScene(opt.scene);
    std::vector<Net> nets;
    for (const auto& [name, spec] : opt.nets) {
        const std::size_t colon = spec.rfind(':');
        if (colon == std::string::npos) {
            throw Fail(2, "--net " + name + ": expected FILE:TAU");
        }
        Net net = readNet(spec.substr(0, colon));
        net.name = name;
        net.tau = std::strtof(spec.substr(colon + 1).c_str(), nullptr);
        if (net.dims.back() != static_cast<int>(scene.groups)) {
            throw Fail(1, "--net " + name + ": its outputs are not the scene's groups");
        }
        if (!nets.empty() && net.dims != nets[0].dims) {
            throw Fail(1, "--net " + name + ": every network must have the same layer sizes");
        }
        nets.push_back(std::move(net));
    }
    std::vector<Arm> arms;
    int exactArm = -1;
    for (const auto& [name, spec] : opt.arms) {
        Arm arm;
        arm.name = name;
        if (spec == "exact") {
            arm.mode = Mode::Exact;
            if (exactArm < 0) {
                exactArm = static_cast<int>(arms.size());
            }
        } else if (spec == "floor") {
            arm.mode = Mode::Floor;
        } else if (spec.rfind("net:", 0) == 0) {
            arm.mode = Mode::Net;
            for (std::size_t i = 0; i < nets.size(); ++i) {
                if (nets[i].name == spec.substr(4)) {
                    arm.net = static_cast<int>(i);
                }
            }
            if (arm.net < 0) {
                throw Fail(2, "--arm " + name + ": unknown network " + spec.substr(4));
            }
        } else {
            throw Fail(2, "--arm " + name + ": expected exact, floor or net:NAME");
        }
        arms.push_back(arm);
    }
    if (exactArm < 0) {
        throw Fail(2, "an exact arm is needed (the reference of the counts)");
    }

    GlContext context;
    Gpu gpu(scene, nets, opt.width, opt.height);
    const std::size_t nArms = arms.size();

    FILE* samples = std::fopen((opt.out + "_samples.csv").c_str(), "w");
    FILE* counts = std::fopen((opt.out + "_counts.csv").c_str(), "w");
    if (samples == nullptr || counts == nullptr) {
        throw Fail(1, "cannot write " + opt.out + "_samples.csv / _counts.csv");
    }
    std::fprintf(samples, "# tool,nosp_x151_frustum_gpu_net\n# renderer,%s\n# gl_version,%s\n# power,%s\n"
                          "# warmup,%d\n# repeats,%d\n# width,%d\n# height,%d\n# groups,%u\n# views,%u\n"
                          "# triangles,%zu\n# hidden_layers,%d\n",
                 glText(GL_RENDERER).c_str(), glText(GL_VERSION).c_str(), ac ? "ac" : "battery", opt.warmup, opt.repeats,
                 opt.width, opt.height, scene.groups, scene.views, scene.indices.size() / 3, gpu.hiddenLayers);
    std::fprintf(samples, "view,arm,round,decision_ns,decision_gpu_ns,frame_ns\n");

    // Timed rounds. The arm order rotates with the round and the view, so no arm always runs first.
    for (int round = 0; round < opt.warmup + opt.repeats; ++round) {
        for (std::uint32_t view = 0; view < scene.views; ++view) {
            for (std::size_t k = 0; k < nArms; ++k) {
                const Arm& arm = arms[(k + std::size_t(round) + view) % nArms];
                glFinish();
                const std::int64_t t0 = nowNs();
                glBeginQuery(GL_TIME_ELAPSED, gpu.query);
                gpu.decide(arm, view, false);
                glEndQuery(GL_TIME_ELAPSED);
                glFinish();
                const std::int64_t t1 = nowNs();
                GLuint64 gpuNs = 0;
                glGetQueryObjectui64v(gpu.query, GL_QUERY_RESULT, &gpuNs);

                glFinish();
                const std::int64_t t2 = nowNs();
                gpu.decide(arm, view, false);
                gpu.drawView(view);
                glFinish();
                const std::int64_t t3 = nowNs();
                if (round >= opt.warmup) {
                    std::fprintf(samples, "%u,%s,%d,%lld,%llu,%lld\n", view, arm.name.c_str(), round - opt.warmup,
                                 static_cast<long long>(t1 - t0), static_cast<unsigned long long>(gpuNs),
                                 static_cast<long long>(t3 - t2));
                }
            }
        }
    }
    std::fclose(samples);

    // Counts and CPU references, after the timing (read-backs are never inside a timed interval).
    std::fprintf(counts, "view,arm,kept_groups,net_accepts,extra_groups,missed_groups,cpu_mismatch\n");
    for (std::uint32_t view = 0; view < scene.views; ++view) {
        const float* v = scene.viewData.data() + std::size_t{view} * kViewFloats;
        const std::vector<std::uint32_t> ref = gpu.readFlags(arms[std::size_t(exactArm)], view);
        for (const Arm& arm : arms) {
            const std::vector<std::uint32_t> got = gpu.readFlags(arm, view);
            std::vector<float> logits;
            if (arm.mode == Mode::Net) {
                logits = cpuLogits(nets[std::size_t(arm.net)], v + 24);
            }
            std::uint32_t kept = 0, accepts = 0, extra = 0, missed = 0, mismatch = 0;
            for (std::uint32_t g = 0; g < scene.groups; ++g) {
                const bool vis = (got[g] & 1u) != 0;
                const bool acc = (got[g] & 2u) != 0;
                const bool refVis = (ref[g] & 1u) != 0;
                kept += vis ? 1u : 0u;
                accepts += acc ? 1u : 0u;
                extra += (vis && !refVis) ? 1u : 0u;
                missed += (!vis && refVis) ? 1u : 0u;
                bool cpuVis = true;
                bool cpuAcc = false;
                if (arm.mode == Mode::Net) {
                    cpuAcc = logits[g] >= nets[std::size_t(arm.net)].tau;
                }
                if (arm.mode != Mode::Floor && !cpuAcc) {
                    cpuVis = cpuInView(scene.boxes.data() + std::size_t{g} * 8, v);
                }
                mismatch += (cpuVis != vis || cpuAcc != acc) ? 1u : 0u;
            }
            std::fprintf(counts, "%u,%s,%u,%u,%u,%u,%u\n", view, arm.name.c_str(), kept, accepts, extra, missed, mismatch);
        }
    }
    std::fclose(counts);
    const GLenum err = glGetError();
    if (err != GL_NO_ERROR) {
        throw Fail(1, "OpenGL reported error " + std::to_string(err));
    }
    std::printf("timed %u views x %zu arms x %d rounds on %s\n", scene.views, nArms, opt.repeats,
                glText(GL_RENDERER).c_str());
    return 0;
}

std::pair<std::string, std::string> splitNamed(const std::string& text, const char* flag) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || eq == 0 || eq + 1 >= text.size()) {
        throw Fail(2, std::string(flag) + " expects NAME=VALUE, got " + text);
    }
    return {text.substr(0, eq), text.substr(eq + 1)};
}

} // namespace

int main(int argc, char** argv) {
    try {
        Options opt;
        bool check = false;
        for (int i = 1; i < argc; ++i) {
            const std::string a = argv[i];
            const auto value = [&]() -> std::string {
                if (i + 1 >= argc) {
                    throw Fail(2, a + " needs a value");
                }
                return argv[++i];
            };
            if (a == "--self-check") {
                check = true;
            } else if (a == "--scene") {
                opt.scene = value();
            } else if (a == "--out") {
                opt.out = value();
            } else if (a == "--warmup") {
                opt.warmup = std::atoi(value().c_str());
            } else if (a == "--repeats") {
                opt.repeats = std::atoi(value().c_str());
            } else if (a == "--width") {
                opt.width = std::atoi(value().c_str());
            } else if (a == "--height") {
                opt.height = std::atoi(value().c_str());
            } else if (a == "--allow-battery") {
                opt.allowBattery = true;
            } else if (a == "--net") {
                opt.nets.push_back(splitNamed(value(), "--net"));
            } else if (a == "--arm") {
                opt.arms.push_back(splitNamed(value(), "--arm"));
            } else {
                throw Fail(2, "unknown argument " + a);
            }
        }
        if (check) {
            return selfCheck();
        }
        if (opt.scene.empty() || opt.out.empty() || opt.arms.empty() || opt.warmup < 0 || opt.repeats < 1 ||
            opt.width < 1 || opt.height < 1) {
            throw Fail(2, "usage: --scene FILE --out PREFIX --warmup N --repeats N --width W --height H "
                          "[--net NAME=FILE:TAU]... --arm NAME=exact|floor|net:NAME ... [--allow-battery] | --self-check");
        }
        return timeMode(opt);
    } catch (const Fail& f) {
        std::fprintf(stderr, "nosp_x151_frustum_gpu_net: %s\n", f.what());
        return f.code;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "nosp_x151_frustum_gpu_net: %s\n", e.what());
        return 1;
    }
}
