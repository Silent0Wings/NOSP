#pragma once

// Idea 151: the GLSL sources of the tool. The tool inserts its #define lines after the "#version 430" line.
//   hidden pass: the hidden layers of the network for one view, one work group, one invocation per neuron (NL layers).
//   cull pass:   one invocation per triangle group. MODE 0 = the exact six-plane box test (the baseline),
//                MODE 1 = the floor (every group kept, no test, no network: the least a decision pass can cost),
//                MODE 2 = the network arm (output layer of the group; logit >= tau keeps it with no test, else the test).
//                The answer is written as the group's indirect draw command, on the GPU, and the draw reads it there.
//   draw pass:   the mesh, one indirect command per group.

namespace nosp::x151 {

inline constexpr int kMaxWidth = 128;    // widest hidden layer the hidden pass holds
inline constexpr int kMaxHidden = 4;     // most hidden layers
inline constexpr int kFeatures = 8;      // inputs of the network (idea 120's frustum features)

inline constexpr char kHiddenBody[] = R"GLSL(
layout(local_size_x = 128) in;
layout(std430, binding = 0) readonly buffer HidW { float w[]; };
layout(std430, binding = 1) writeonly buffer Hid { float h[]; };
uniform float feat[8];
uniform ivec4 layer[4];   // per hidden layer: inDim, outDim, weight offset, bias offset (floats in HidW)
shared float act[2][128];

void main() {
    int j = int(gl_LocalInvocationIndex);
    act[0][j] = (j < 8) ? feat[j] : 0.0;
    barrier();
    int src = 0;
    for (int l = 0; l < NL; ++l) {
        ivec4 d = layer[l];
        float acc = 0.0;
        if (j < d.y) {
            acc = w[d.w + j];
            int row = d.z + j * d.x;
            for (int i = 0; i < d.x; ++i) {
                acc += w[row + i] * act[src][i];
            }
            acc = max(acc, 0.0);
        }
        act[1 - src][j] = acc;
        barrier();
        src = 1 - src;
    }
    if (j < layer[NL - 1].y) {
        h[j] = act[src][j];
    }
}
)GLSL";

inline constexpr char kCullBody[] = R"GLSL(
layout(local_size_x = 64) in;
struct Box { vec4 lo; vec4 hi; };
struct Cmd { uint count; uint instanceCount; uint firstIndex; int baseVertex; uint baseInstance; };
layout(std430, binding = 1) readonly buffer Hid { float h[]; };
layout(std430, binding = 2) readonly buffer Boxes { Box box[]; };
layout(std430, binding = 3) readonly buffer Ranges { uvec2 range[]; };   // firstIndex, index count
layout(std430, binding = 4) writeonly buffer Cmds { Cmd cmd[]; };
layout(std430, binding = 5) readonly buffer OutW { float ow[]; };        // per group: hidDim weights, then the bias
layout(std430, binding = 6) writeonly buffer Flags { uint flag[]; };
uniform vec4 planes[6];   // n . p + d >= 0 inside
uniform uint groups;
uniform int hidDim;
uniform float tau;        // accept threshold on the logit

// Outside when the box corner furthest along a plane's normal is behind that plane (idea 120's rule).
bool inView(vec3 lo, vec3 hi) {
    for (int p = 0; p < 6; ++p) {
        vec3 n = planes[p].xyz;
        vec3 pos = mix(lo, hi, greaterThanEqual(n, vec3(0.0)));
        if (dot(n, pos) + planes[p].w < 0.0) {
            return false;
        }
    }
    return true;
}

void main() {
    uint g = gl_GlobalInvocationID.x;
    if (g >= groups) {
        return;
    }
    bool vis;
    uint accepted = 0u;
#if MODE == 0
    vis = inView(box[g].lo.xyz, box[g].hi.xyz);
#elif MODE == 1
    vis = true;
#else
    uint row = g * uint(hidDim + 1);
    float z = ow[row + uint(hidDim)];
    for (int i = 0; i < hidDim; ++i) {
        z += ow[row + uint(i)] * h[i];
    }
    if (z >= tau) {
        vis = true;
        accepted = 1u;
    } else {
        vis = inView(box[g].lo.xyz, box[g].hi.xyz);
    }
#endif
    cmd[g] = Cmd(vis ? range[g].y : 0u, 1u, range[g].x, 0, 0u);
#ifdef WRITE_FLAGS
    flag[g] = (vis ? 1u : 0u) | (accepted << 1);
#endif
}
)GLSL";

inline constexpr char kDrawVertex[] = R"GLSL(#version 430
layout(location = 0) in vec3 position;
uniform mat4 viewProj;
void main() {
    gl_Position = viewProj * vec4(position, 1.0);
}
)GLSL";

inline constexpr char kDrawFragment[] = R"GLSL(#version 430
out vec4 colour;
void main() {
    colour = vec4(vec3(gl_FragCoord.z), 1.0);
}
)GLSL";

} // namespace nosp::x151
