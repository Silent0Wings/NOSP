#version 430
// Idea 179: the small programs, one file; the tool picks one with a #define after the #version line. The draw and
// count programs are idea 149's (playground/149_gpu_resident_visibility/cpp/shaders/misc.glsl), copied.
//   DRAW_VERT / DRAW_FRAG   the mesh draw (flat white; ID_OUT: the unit id + 1 into an R32UI target;
//                           SHADE: a lit picture for the screenshots, never timed)
//   COUNT_COMP              pixels per unit of the id image (exact labels, never timed)
//   DENSE_COMP              one layer of the hyper network on the GPU (reported arm hyper)
//   COEF_COMP               theta of this camera from the hyper network's weight row

#ifdef DRAW_VERT
layout(location = 0) in vec3 pos;
uniform mat4 mvp;
#ifdef SHADE
out vec3 wpos;
#endif
void main() {
    gl_Position = mvp * vec4(pos, 1.0);
#ifdef SHADE
    wpos = pos;
#endif
}
#endif

#ifdef DRAW_FRAG
#ifdef ID_OUT
layout(std430, binding = 0) readonly buffer UnitOfTri { uint unitOfTri[]; };
out uint id;
void main() { id = unitOfTri[gl_PrimitiveID] + 1u; }
#else
#ifdef SHADE
in vec3 wpos;
uniform vec3 eye;
out vec4 colour;
void main() {
    vec3 n = normalize(cross(dFdx(wpos), dFdy(wpos)));
    float d = abs(dot(n, normalize(eye - wpos)));
    colour = vec4(vec3(0.12 + 0.88 * d), 1.0);
}
#else
out vec4 colour;
void main() { colour = vec4(1.0); }
#endif
#endif
#endif

#ifdef COUNT_COMP
layout(local_size_x = 16, local_size_y = 16) in;
uniform usampler2D ids;
layout(std430, binding = 0) buffer Counts { uint counts[]; };
void main() {
    ivec2 p = ivec2(gl_GlobalInvocationID.xy);
    ivec2 size = textureSize(ids, 0);
    if (p.x >= size.x || p.y >= size.y) return;
    uint id = texelFetch(ids, p, 0).r;
    if (id != 0u) atomicAdd(counts[id - 1u], 1u);
}
#endif

#ifdef DENSE_COMP
// out[o] = act(b[o] + sum_i W[o][i] in[i]); one thread per output. The activations of every layer live in one buffer.
layout(local_size_x = 32) in;
layout(std430, binding = 5) readonly buffer NetParams { float netp[]; };
layout(std430, binding = 6) buffer NetActs { float act[]; };
uniform uint inOff;
uniform uint inN;
uniform uint outOff;
uniform uint outN;
uniform uint wOff;
uniform uint bOff;
uniform int relu;
void main() {
    uint o = gl_GlobalInvocationID.x;
    if (o >= outN) return;
    float s = netp[bOff + o];
    uint row = wOff + o * inN;
    for (uint i = 0u; i < inN; ++i) s += netp[row + i] * act[inOff + i];
    act[outOff + o] = relu != 0 ? max(s, 0.0) : s;
}
#endif

#ifdef COEF_COMP
// theta = [a omega, b0, (w_k cos u_k, -w_k sin u_k)], u_k = h_k . omega + s_k rho + phi_k; one thread per feature.
layout(local_size_x = 64) in;
struct RffK { vec4 hs; vec4 phi; };  // hs: h_k (xyz), s_k (w); phi.x: phi_k
layout(std430, binding = 6) readonly buffer NetActs { float act[]; };
layout(std430, binding = 7) readonly buffer RffBuf { RffK rff[]; };
layout(std430, binding = 3) writeonly buffer Theta { vec4 head; vec2 coef[]; };
uniform uint wOff;          // the weight row [a, b0, w...] inside act
uniform uint featureCount;  // D
uniform vec3 omega;
uniform float rho;
void main() {
    uint k = gl_GlobalInvocationID.x;
    if (k >= featureCount) return;
    if (k == 0u) head = vec4(act[wOff] * omega, act[wOff + 1u]);
    RffK r = rff[k];
    float u = dot(r.hs.xyz, omega) + r.hs.w * rho + r.phi.x;
    float w = act[wOff + 2u + k];
    coef[k] = vec2(w * cos(u), -w * sin(u));
}
#endif
