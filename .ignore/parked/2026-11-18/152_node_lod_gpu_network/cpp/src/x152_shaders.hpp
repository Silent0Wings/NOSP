#pragma once

// Idea 152: the GLSL sources of the tool. Three compute shaders (the level network, the distance rule, the command
// writer) and the draw program. The tool inserts "#define NAME value" lines after the first line of the network shader
// (the layer sizes and the weight offsets), so its loops have constant bounds.
//
// Node code, written by a decide shader into Codes[n] and read by the command writer:
//   0 descend (the children decide), 1 the whole subtree at level 0 (full), 2 at level 1, 3 at level 2.
// A leaf never gets 0. The same rules are in the tool's CPU reference (RefNetCode, RefDistanceCode) and in
// scripts/gpu_lod_core.py (net_codes, distance_codes).

namespace nosp::x152 {

// The level network, one invocation per tree node. Static inputs per node (STRIDE floats): centre xyz, sqrt(area),
// mean normal xyz, coherence, cone, leaf flag, depth, one unused, then EMB learned numbers. Inputs of the network:
// unit direction node -> camera (3), log(distance / unit radius), normal . direction, log(sqrt(area) / distance),
// coherence, cone, leaf flag, depth, then the EMB numbers. Two hidden layers with ReLU, four outputs.
// "Finer when unsure": level 2 only when its probability is at least tau, level 1 only when levels 1 and 2 together
// reach tau; otherwise full (a leaf, or full more likely than descend) or descend.
inline constexpr char kDecideNetSource[] = R"SHADER(#version 430
layout(local_size_x = 64) in;

layout(std430, binding = 0) readonly buffer NodeStatic { float s[]; };
layout(std430, binding = 1) readonly buffer Weights { float w[]; };
layout(std430, binding = 2) writeonly buffer Codes { uint code[]; };

uniform vec3 camera;
uniform float unitRadius;
uniform float tau;
uniform uint nodeCount;

void main() {
    uint n = gl_GlobalInvocationID.x;
    if (n >= nodeCount) {
        return;
    }
    uint o = n * uint(STRIDE);
    vec3 centre = vec3(s[o], s[o + 1u], s[o + 2u]);
    float sqrtArea = s[o + 3u];
    vec3 normal = vec3(s[o + 4u], s[o + 5u], s[o + 6u]);
    vec3 delta = camera - centre;
    float dist = max(length(delta), 1e-12);
    vec3 dir = delta / dist;

    float x[IN_DIM];
    x[0] = dir.x;
    x[1] = dir.y;
    x[2] = dir.z;
    x[3] = log(dist / unitRadius);
    x[4] = dot(normal, dir);
    x[5] = log(sqrtArea / dist);
    x[6] = s[o + 7u];
    x[7] = s[o + 8u];
    x[8] = s[o + 9u];
    x[9] = s[o + 10u];
    for (int k = 0; k < EMB; ++k) {
        x[10 + k] = s[o + 12u + uint(k)];
    }

    float h1[H1];
    for (int j = 0; j < H1; ++j) {
        float acc = w[B1_OFF + j];
        int row = W1_OFF + j * IN_DIM;
        for (int i = 0; i < IN_DIM; ++i) {
            acc += w[row + i] * x[i];
        }
        h1[j] = max(acc, 0.0);
    }
    float h2[H2];
    for (int j = 0; j < H2; ++j) {
        float acc = w[B2_OFF + j];
        int row = W2_OFF + j * H1;
        for (int i = 0; i < H1; ++i) {
            acc += w[row + i] * h1[i];
        }
        h2[j] = max(acc, 0.0);
    }
    float z[4];
    for (int j = 0; j < 4; ++j) {
        float acc = w[B3_OFF + j];
        int row = W3_OFF + j * H2;
        for (int i = 0; i < H2; ++i) {
            acc += w[row + i] * h2[i];
        }
        z[j] = acc;
    }
    float m = max(max(z[0], z[1]), max(z[2], z[3]));
    float e0 = exp(z[0] - m);
    float e1 = exp(z[1] - m);
    float e2 = exp(z[2] - m);
    float e3 = exp(z[3] - m);
    float need = tau * (e0 + e1 + e2 + e3);
    bool leaf = s[o + 9u] > 0.5;
    uint c;
    if (e3 >= need) {
        c = 3u;
    } else if (e2 + e3 >= need) {
        c = 2u;
    } else if (leaf || e1 >= e0) {
        c = 1u;
    } else {
        c = 0u;
    }
    code[n] = c;
}
)SHADER";

// The distance rule, one invocation per tree node. Per node 8 floats: box minimum xyz, leaf flag, box maximum xyz, unused.
// near and far are the smallest and largest distance from the camera to the box. Level 2 when the whole box is beyond t2;
// level 1 when the whole box lies between t1 and t2; full when the whole box is within t1 (or the node is a leaf);
// otherwise the children decide. A leaf's box is one point, so a leaf is the plain two-threshold rule on its distance.
inline constexpr char kDecideDistanceSource[] = R"SHADER(#version 430
layout(local_size_x = 64) in;

layout(std430, binding = 0) readonly buffer NodeBox { float b[]; };
layout(std430, binding = 2) writeonly buffer Codes { uint code[]; };

uniform vec3 camera;
uniform float t1;
uniform float t2;
uniform uint nodeCount;

void main() {
    uint n = gl_GlobalInvocationID.x;
    if (n >= nodeCount) {
        return;
    }
    uint o = n * 8u;
    vec3 lo = vec3(b[o], b[o + 1u], b[o + 2u]);
    bool leaf = b[o + 3u] > 0.5;
    vec3 hi = vec3(b[o + 4u], b[o + 5u], b[o + 6u]);
    float near = length(max(lo - camera, vec3(0.0)) + max(camera - hi, vec3(0.0)));
    float far = length(max(abs(camera - lo), abs(camera - hi)));
    uint c;
    if (near > t2) {
        c = 3u;
    } else if (near > t1 && far <= t2) {
        c = 2u;
    } else if (leaf || far <= t1) {
        c = 1u;
    } else {
        c = 0u;
    }
    code[n] = c;
}
)SHADER";

// The command writer, one invocation per tree node. A node draws when its code is not 0 and every node above it has code
// 0. It then writes one DrawArraysIndirectCommand {count, 1, first, 0} for its whole subtree at its level. With compactDraw
// 1 the command takes the next slot through the atomic counter (the counter is the draw count); with compactDraw 0 it is
// written to slot n, with count 0 for a node that does not draw.
inline constexpr char kEmitSource[] = R"SHADER(#version 430
layout(local_size_x = 64) in;

layout(std430, binding = 2) readonly buffer Codes { uint code[]; };
layout(std430, binding = 3) readonly buffer Parents { int parent[]; };
layout(std430, binding = 4) readonly buffer Ranges { uint ranges[]; };   // per node: first, count for levels 0, 1, 2
layout(std430, binding = 5) writeonly buffer Commands { uint cmds[]; };  // 4 uint per command
layout(std430, binding = 6) buffer Counter { uint emitted; };

uniform uint nodeCount;
uniform uint compactDraw;

void writeCommand(uint slot, uint count, uint first) {
    uint o = 4u * slot;
    cmds[o] = count;
    cmds[o + 1u] = 1u;
    cmds[o + 2u] = first;
    cmds[o + 3u] = 0u;
}

void main() {
    uint n = gl_GlobalInvocationID.x;
    if (n >= nodeCount) {
        return;
    }
    uint c = code[n];
    bool draws = c != 0u;
    int a = parent[n];
    while (draws && a >= 0) {
        draws = code[a] == 0u;
        a = parent[a];
    }
    uint first = 0u;
    uint count = 0u;
    if (draws) {
        uint o = 6u * n + 2u * (c - 1u);
        first = ranges[o];
        count = ranges[o + 1u];
    }
    if (compactDraw != 0u) {
        if (count != 0u) {
            uint slot = atomicAdd(emitted, 1u);
            writeCommand(slot, count, first);
        }
    } else {
        if (count != 0u) {
            atomicAdd(emitted, 1u);
        }
        writeCommand(n, count, first);
    }
}
)SHADER";

// The draw program: position and a baked colour per vertex, no light at draw time (as idea 102's draws).
inline constexpr char kDrawVertexSource[] = R"SHADER(#version 430
layout(location = 0) in vec3 vertexPosition;
layout(location = 1) in vec4 vertexColor;
uniform mat4 mvp;
out vec4 fragColor;
void main() {
    fragColor = vertexColor;
    gl_Position = mvp * vec4(vertexPosition, 1.0);
}
)SHADER";

inline constexpr char kDrawFragmentSource[] = R"SHADER(#version 430
in vec4 fragColor;
out vec4 finalColor;
void main() {
    finalColor = fragColor;
}
)SHADER";

} // namespace nosp::x152
