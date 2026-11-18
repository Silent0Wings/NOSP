// Idea 126: the mask network on the GPU (declarations and contracts: x126_gpu.hpp).

#include "x126_gpu.hpp"

#include <cstring>
#include <vector>

namespace nosp::x126 {

namespace {

constexpr GLenum kComputeShader = 0x91B9;
constexpr GLenum kCompileStatus = 0x8B81;
constexpr GLenum kLinkStatus = 0x8B82;
constexpr GLenum kInfoLogLength = 0x8B84;
constexpr GLenum kShaderStorageBuffer = 0x90D2;
constexpr GLenum kDrawIndirectBuffer = 0x8F3F;
constexpr GLenum kParameterBuffer = 0x80EE;
constexpr GLenum kStaticDraw = 0x88E4;
constexpr GLenum kDynamicCopy = 0x88EA;
constexpr GLenum kTriangles = 0x0004;
constexpr GLenum kUnsignedInt = 0x1405;
constexpr GLenum kR32Ui = 0x8236;
constexpr GLenum kRedInteger = 0x8D94;
constexpr GLbitfield kStorageBarrier = 0x2000;
constexpr GLbitfield kBufferUpdateBarrier = 0x0200;
constexpr GLbitfield kAllBarriers = 0xFFFFFFFFu;
constexpr std::uint32_t kNetGroup = 512; // invocations per work group of the network pass (GL 4.3 guarantees 1024)
constexpr GLsizei kCommandStride = 20; // DrawElementsIndirectCommand: 5 uint

// Weights buffer layout (floats): W1 (h1 x 9, row-major), b1 (h1), W2 (h2 x h1), b2 (h2), W3 (cells x h2, TREE order), b3.

constexpr const char* kCellStruct = R"(
struct CellRec {
    vec4 sphere;      // centre, radius
    vec4 cone;        // unit axis, cos of the half-angle
    float sinCone;
    uint removable;
    uint firstIndex;
    uint indexCount;
};
)";

// The network, ONE dispatch. Each work group of NET_GROUP invocations computes the two hidden layers into shared memory
// (thread t owns neurons t, t + NET_GROUP, ...), then each invocation does the output layer, the sigmoid and the threshold
// of its own cell. Recomputing the small hidden layers per group costs less than a dispatch and a barrier per layer. H1 and H2 are defined by the
// tool from the weights file.
constexpr const char* kNetSource = R"(
layout(local_size_x = NET_GROUP) in;
layout(std430, binding = 0) readonly buffer Weights { float w[]; };
layout(std430, binding = 2) writeonly buffer Probs { float prob[]; };
layout(std430, binding = 3) writeonly buffer Mask { uint mask[]; };
layout(std430, binding = 4) readonly buffer Cells { CellRec cells[]; };
uniform float feat[9];
uniform uint cellCount;
uniform uint w3Off;
uniform uint b3Off;
uniform uint maskOff;
uniform float tau;
shared float s1[H1];
shared float s2[H2];
void main() {
    uint t = gl_LocalInvocationID.x;
    for (uint i = t; i < H1; i += NET_GROUP) {
        float a = w[H1 * 9u + i];
        uint r = i * 9u;
        for (uint k = 0u; k < 9u; ++k) a += w[r + k] * feat[k];
        s1[i] = max(a, 0.0);
    }
    memoryBarrierShared();
    barrier();
    uint w2 = H1 * 10u;
    for (uint j = t; j < H2; j += NET_GROUP) {
        float acc = w[w2 + H2 * H1 + j];
        uint row = w2 + j * H1;
        uint i = 0u;
        for (; i + 3u < H1; i += 4u) {
            acc += dot(vec4(w[row + i], w[row + i + 1u], w[row + i + 2u], w[row + i + 3u]),
                       vec4(s1[i], s1[i + 1u], s1[i + 2u], s1[i + 3u]));
        }
        for (; i < H1; ++i) acc += w[row + i] * s1[i];
        s2[j] = max(acc, 0.0);
    }
    memoryBarrierShared();
    barrier();
    uint c = gl_GlobalInvocationID.x;
    if (c < cellCount) {
        float acc = w[b3Off + c];
        uint row = w3Off + c * H2;
        uint i = 0u;
        for (; i + 3u < H2; i += 4u) {
            acc += dot(vec4(w[row + i], w[row + i + 1u], w[row + i + 2u], w[row + i + 3u]),
                       vec4(s2[i], s2[i + 1u], s2[i + 2u], s2[i + 3u]));
        }
        for (; i < H2; ++i) acc += w[row + i] * s2[i];
        float p = 1.0 / (1.0 + exp(-acc));
        prob[c] = p;
        mask[maskOff + c] = (p >= tau || cells[c].removable == 0u) ? 1u : 0u;
    }
}
)";

// Hit frames only: the draw list of one mask slot, one dispatch. A cell is drawn when its mask is set and it is not cone-culled from the eye (the
// rule of ConeCulled in x126_core.cpp). Neighbours merge into one command; a run also starts at every multiple of RUN_CAP.
constexpr const char* kRangesSource = R"(
layout(local_size_x = 64) in;
layout(std430, binding = 3) readonly buffer Mask { uint mask[]; };
layout(std430, binding = 4) readonly buffer Cells { CellRec cells[]; };
layout(std430, binding = 5) writeonly buffer Commands { uint cmds[]; };
layout(std430, binding = 6) buffer Counter { uint runs; };
layout(std430, binding = 7) writeonly buffer Flags { uint flags[]; };
uniform uint cellCount;
uniform uint maskOff;
uniform uint compactDraw;
uniform vec3 eye;
bool kept(uint c) {
    if (mask[maskOff + c] == 0u) return false;
    CellRec r = cells[c];
    if (r.removable == 0u) return true;
    vec3 v = eye - r.sphere.xyz;
    float d = length(v);
    if (!(d > r.sphere.w)) return true;
    float cosPhi = dot(r.cone.xyz, v) / d;
    if (cosPhi >= r.cone.w) return true;
    float sinPhi = sqrt(max(0.0, 1.0 - cosPhi * cosPhi));
    float cosDiff = cosPhi * r.cone.w + sinPhi * r.sinCone;
    return !(cosDiff <= -r.sphere.w / d);
}
void writeCommand(uint slot, uint count, uint firstIndex) {
    uint o = 5u * slot;
    cmds[o] = count;
    cmds[o + 1u] = 1u;
    cmds[o + 2u] = firstIndex;
    cmds[o + 3u] = 0u;
    cmds[o + 4u] = 0u;
}
void main() {
    uint c = gl_GlobalInvocationID.x;
    if (c >= cellCount) return;
    bool k = kept(c);
    flags[c] = k ? 1u : 0u;
    bool start = k && (c == 0u || (c % RUN_CAP) == 0u || !kept(c - 1u));
    if (start) {
        uint count = cells[c].indexCount;
        uint e = c + 1u;
        while (e < cellCount && (e % RUN_CAP) != 0u && kept(e)) {
            count += cells[e].indexCount;
            ++e;
        }
        if (compactDraw != 0u) {
            writeCommand(atomicAdd(runs, 1u), count, cells[c].firstIndex);
        } else {
            atomicAdd(runs, 1u);
            writeCommand(c, count, cells[c].firstIndex);
        }
    } else if (compactDraw == 0u) {
        writeCommand(c, 0u, 0u);
    }
}
)";

bool BuildCompute(const GlApi& gl, const std::string& source, GLuint& program, std::string& error) {
    const GLuint shader = gl.glCreateShader(kComputeShader);
    const GLchar* src = source.c_str();
    gl.glShaderSource(shader, 1, &src, nullptr);
    gl.glCompileShader(shader);
    GLint ok = 0;
    gl.glGetShaderiv(shader, kCompileStatus, &ok);
    if (ok == 0) {
        GLint len = 0;
        gl.glGetShaderiv(shader, kInfoLogLength, &len);
        std::string log(static_cast<std::size_t>(len > 1 ? len : 1), '\0');
        gl.glGetShaderInfoLog(shader, len, nullptr, log.data());
        error = "compute shader compile failed: " + log;
        return false;
    }
    program = gl.glCreateProgram();
    gl.glAttachShader(program, shader);
    gl.glLinkProgram(program);
    gl.glGetProgramiv(program, kLinkStatus, &ok);
    if (ok == 0) {
        GLint len = 0;
        gl.glGetProgramiv(program, kInfoLogLength, &len);
        std::string log(static_cast<std::size_t>(len > 1 ? len : 1), '\0');
        gl.glGetProgramInfoLog(program, len, nullptr, log.data());
        error = "compute program link failed: " + log;
        return false;
    }
    return true;
}

GLuint MakeStorage(const GlApi& gl, std::size_t bytes, const void* data, GLenum usage) {
    GLuint id = 0;
    gl.glGenBuffers(1, &id);
    gl.glBindBuffer(kShaderStorageBuffer, id);
    gl.glBufferData(kShaderStorageBuffer, static_cast<GLsizeiptr>(bytes), data, usage);
    return id;
}

struct CellRecord { // std430 CellRec: 48 bytes
    float sphere[4];
    float cone[4];
    float sinCone;
    std::uint32_t removable;
    std::uint32_t firstIndex;
    std::uint32_t indexCount;
};
static_assert(sizeof(CellRecord) == 48, "CellRecord must match the shader's CellRec");

} // namespace

const GpuMaskNet* GpuMaskNet::sBound = nullptr;

GpuMaskNet::~GpuMaskNet() {
    if (sBound == this) sBound = nullptr;
}

bool GpuMaskNet::Create(const GlApi& gl, const NetWeights& weights, std::span<const std::uint32_t> order,
                        std::span<const Cell> cells, float tau, std::uint32_t slots, std::string& error) {
    gl_ = &gl;
    if (!GlVersionAtLeast(gl, 4, 3) || gl.glDispatchCompute == nullptr || gl.glMultiDrawElementsIndirect == nullptr ||
        gl.glUniform1ui == nullptr || gl.glUniform1f == nullptr || gl.glUniform3f == nullptr || gl.glUniform1fv == nullptr ||
        gl.glMemoryBarrier == nullptr || gl.glBindBufferBase == nullptr || gl.glGetBufferSubData == nullptr ||
        gl.glClearBufferSubData == nullptr) {
        error = "the GPU network needs an OpenGL 4.3 context (compute shaders, indirect draws)";
        return false;
    }
    if (weights.inputs != kNetInputs || weights.cells != cells.size() || weights.cells == 0 ||
        (!order.empty() && order.size() != cells.size())) {
        error = "the network has " + std::to_string(weights.cells) + " outputs and " + std::to_string(weights.inputs) +
                " inputs; the tree has " + std::to_string(cells.size()) + " cells and the tool feeds 9 inputs";
        return false;
    }
    cells_ = weights.cells;
    slots_ = slots > 0 ? slots : 1;
    indirectCount_ = gl.glMultiDrawElementsIndirectCount != nullptr;

    const std::string cap = "#define RUN_CAP " + std::to_string(kRunCap) + "u\n";
    const std::string dims = "#define NET_GROUP " + std::to_string(kNetGroup) + "u\n#define H1 " +
                             std::to_string(weights.h1) + "u\n#define H2 " + std::to_string(weights.h2) + "u\n";
    if (!BuildCompute(gl, std::string("#version 430\n") + dims + kCellStruct + kNetSource, progNet_, error) ||
        !BuildCompute(gl, std::string("#version 430\n") + cap + kCellStruct + kRangesSource, progRanges_, error)) {
        return false;
    }

    // Weights in one buffer; the output layer's rows go to tree order, so output j is the cell at tree position j.
    const std::size_t h1 = weights.h1;
    const std::size_t h2 = weights.h2;
    const std::size_t n = cells_;
    std::vector<float> flat;
    flat.reserve(h1 * 10 + h2 * h1 + h2 + n * h2 + n);
    flat.insert(flat.end(), weights.w1.begin(), weights.w1.end());
    flat.insert(flat.end(), weights.b1.begin(), weights.b1.end());
    flat.insert(flat.end(), weights.w2.begin(), weights.w2.end());
    flat.insert(flat.end(), weights.b2.begin(), weights.b2.end());
    const std::size_t w3Off = flat.size();
    for (std::size_t p = 0; p < n; ++p) {
        const std::size_t g = order.empty() ? p : order[p];
        if (g >= n) {
            error = "the tree order names a group outside the network's outputs";
            return false;
        }
        flat.insert(flat.end(), weights.w3.begin() + static_cast<std::ptrdiff_t>(g * h2),
                    weights.w3.begin() + static_cast<std::ptrdiff_t>((g + 1) * h2));
    }
    const std::size_t b3Off = flat.size();
    for (std::size_t p = 0; p < n; ++p) flat.push_back(weights.b3[order.empty() ? p : order[p]]);

    std::vector<CellRecord> recs(n);
    for (std::size_t p = 0; p < n; ++p) {
        const Cell& c = cells[p];
        recs[p] = CellRecord{ { c.center.x, c.center.y, c.center.z, c.radius },
                              { c.axis.x, c.axis.y, c.axis.z, c.cosCone },
                              c.sinCone, c.removable, c.firstIndex, c.indexCount };
    }

    weights_ = MakeStorage(gl, flat.size() * sizeof(float), flat.data(), kStaticDraw);
    probs_ = MakeStorage(gl, n * sizeof(float), nullptr, kDynamicCopy);
    const std::vector<std::uint32_t> zeros(static_cast<std::size_t>(slots_) * n > 5 * n ? static_cast<std::size_t>(slots_) * n : 5 * n, 0u);
    mask_ = MakeStorage(gl, static_cast<std::size_t>(slots_) * n * 4, zeros.data(), kDynamicCopy);
    cellData_ = MakeStorage(gl, recs.size() * sizeof(CellRecord), recs.data(), kStaticDraw);
    commands_ = MakeStorage(gl, 5 * n * 4, zeros.data(), kDynamicCopy);
    counter_ = MakeStorage(gl, 16, zeros.data(), kDynamicCopy);
    flags_ = MakeStorage(gl, n * 4, zeros.data(), kDynamicCopy);
    gl.glBindBuffer(kShaderStorageBuffer, 0);
    residentBytes_ = flat.size() * sizeof(float) + n * 4 + static_cast<std::uint64_t>(slots_) * n * 4 +
                     recs.size() * sizeof(CellRecord) + 5 * n * 4 + 16 + n * 4;

    // Constants of each program, set once.
    gl.glUseProgram(progNet_);
    featLoc_ = gl.glGetUniformLocation(progNet_, "feat");
    netMaskOffLoc_ = gl.glGetUniformLocation(progNet_, "maskOff");
    gl.glUniform1ui(gl.glGetUniformLocation(progNet_, "cellCount"), cells_);
    gl.glUniform1ui(gl.glGetUniformLocation(progNet_, "w3Off"), static_cast<GLuint>(w3Off));
    gl.glUniform1ui(gl.glGetUniformLocation(progNet_, "b3Off"), static_cast<GLuint>(b3Off));
    gl.glUniform1f(gl.glGetUniformLocation(progNet_, "tau"), tau);
    gl.glUseProgram(progRanges_);
    rangesMaskOffLoc_ = gl.glGetUniformLocation(progRanges_, "maskOff");
    eyeLoc_ = gl.glGetUniformLocation(progRanges_, "eye");
    gl.glUniform1ui(gl.glGetUniformLocation(progRanges_, "cellCount"), cells_);
    gl.glUniform1ui(gl.glGetUniformLocation(progRanges_, "compactDraw"), indirectCount_ ? 1u : 0u);
    gl.glUseProgram(0);
    if (featLoc_ < 0 || netMaskOffLoc_ < 0 || rangesMaskOffLoc_ < 0 || eyeLoc_ < 0) {
        error = "a compute uniform is missing";
        return false;
    }
    return true;
}

void GpuMaskNet::BindBuffers() const noexcept {
    // The storage bindings are touched by GpuMaskNet objects only, so they are set again only when another network had them
    // (re-binding before every dispatch makes the driver wait for the previous one: measured about 24 us each).
    if (sBound == this) return;
    const GlApi& gl = *gl_;
    gl.glBindBufferBase(kShaderStorageBuffer, 0, weights_);
    gl.glBindBufferBase(kShaderStorageBuffer, 2, probs_);
    gl.glBindBufferBase(kShaderStorageBuffer, 3, mask_);
    gl.glBindBufferBase(kShaderStorageBuffer, 4, cellData_);
    gl.glBindBufferBase(kShaderStorageBuffer, 5, commands_);
    gl.glBindBufferBase(kShaderStorageBuffer, 6, counter_);
    gl.glBindBufferBase(kShaderStorageBuffer, 7, flags_);
    sBound = this;
}

void GpuMaskNet::Infer(const float* features, std::uint32_t slot) const noexcept {
    const GlApi& gl = *gl_;
    BindBuffers();
    gl.glUseProgram(progNet_);
    gl.glUniform1fv(featLoc_, static_cast<GLsizei>(kNetInputs), features);
    gl.glUniform1ui(netMaskOffLoc_, (slot % slots_) * cells_);
    gl.glDispatchCompute((cells_ + kNetGroup - 1u) / kNetGroup, 1, 1);
    // No barrier here: the mask is read frames later, and every reader (BuildDrawList, the Read* calls) sets its own.
}

void GpuMaskNet::BuildDrawList(std::uint32_t slot, V3 eye) const noexcept {
    const GlApi& gl = *gl_;
    BindBuffers();
    gl.glMemoryBarrier(kStorageBarrier | kBufferUpdateBarrier); // the mask written by an earlier Infer; the counter reset
    gl.glBindBuffer(kShaderStorageBuffer, counter_);
    gl.glClearBufferSubData(kShaderStorageBuffer, kR32Ui, 0, 4, kRedInteger, kUnsignedInt, nullptr);
    gl.glUseProgram(progRanges_);
    gl.glUniform1ui(rangesMaskOffLoc_, (slot % slots_) * cells_);
    gl.glUniform3f(eyeLoc_, eye.x, eye.y, eye.z);
    gl.glDispatchCompute((cells_ + 63u) / 64u, 1, 1);
    gl.glMemoryBarrier(kAllBarriers); // the commands and the count, before the indirect draw reads them
}

void GpuMaskNet::Draw() const noexcept {
    const GlApi& gl = *gl_;
    gl.glBindBuffer(kDrawIndirectBuffer, commands_);
    if (indirectCount_) {
        gl.glBindBuffer(kParameterBuffer, counter_);
        gl.glMultiDrawElementsIndirectCount(kTriangles, kUnsignedInt, nullptr, 0, static_cast<GLsizei>(cells_), kCommandStride);
    } else {
        gl.glMultiDrawElementsIndirect(kTriangles, kUnsignedInt, nullptr, static_cast<GLsizei>(cells_), kCommandStride);
    }
}

void GpuMaskNet::ReadProbs(std::span<float> out) const noexcept {
    gl_->glMemoryBarrier(kBufferUpdateBarrier);
    gl_->glBindBuffer(kShaderStorageBuffer, probs_);
    gl_->glGetBufferSubData(kShaderStorageBuffer, 0, static_cast<GLsizeiptr>(out.size() * sizeof(float)), out.data());
}

void GpuMaskNet::ReadMask(std::uint32_t slot, std::span<std::uint32_t> out) const noexcept {
    gl_->glMemoryBarrier(kBufferUpdateBarrier);
    gl_->glBindBuffer(kShaderStorageBuffer, mask_);
    gl_->glGetBufferSubData(kShaderStorageBuffer, static_cast<GLintptr>((slot % slots_) * cells_) * 4,
                            static_cast<GLsizeiptr>(out.size() * 4), out.data());
}

void GpuMaskNet::ReadFlags(std::span<std::uint32_t> out) const noexcept {
    gl_->glMemoryBarrier(kBufferUpdateBarrier);
    gl_->glBindBuffer(kShaderStorageBuffer, flags_);
    gl_->glGetBufferSubData(kShaderStorageBuffer, 0, static_cast<GLsizeiptr>(out.size() * 4), out.data());
}

std::uint32_t GpuMaskNet::ReadRunCount() const noexcept {
    std::uint32_t v = 0;
    gl_->glMemoryBarrier(kBufferUpdateBarrier);
    gl_->glBindBuffer(kShaderStorageBuffer, counter_);
    gl_->glGetBufferSubData(kShaderStorageBuffer, 0, 4, &v);
    return v;
}

} // namespace nosp::x126
