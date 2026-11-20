#version 430
// Idea 149: the small programs, one file; the tool picks one with a #define after the #version line.
//   DRAW_VERT / DRAW_FRAG   the mesh draw (flat white; with ID_OUT the part id + 1 into an R32UI target)
//   PYR_COMP                four levels of the depth pyramid in one dispatch (farthest depth of 2 x 2 below)
//   COUNT_COMP              pixels per part of the id image (exact labels, never timed)

#ifdef DRAW_VERT
layout(location = 0) in vec3 pos;
uniform mat4 mvp;
void main() { gl_Position = mvp * vec4(pos, 1.0); }
#endif

#ifdef DRAW_FRAG
#ifdef ID_OUT
layout(std430, binding = 0) readonly buffer PartOfTri { uint partOfTri[]; };
out uint id;
void main() { id = partOfTri[gl_PrimitiveID] + 1u; }
#else
out vec4 colour;
void main() { colour = vec4(1.0); }
#endif
#endif

// Idea 173 (copy of 168) (drawn-pixel check): the group of each vertex comes from an unwelded copy of the mesh (one vertex per triangle
// corner, the group of its triangle as a float), so the id of a pixel is the group of the triangle it shows, whatever
// the draw call (an indirect multi-draw restarts gl_PrimitiveID for each command). id = idBase + group.
#ifdef GROUP_VERT
layout(location = 0) in vec3 pos;
layout(location = 1) in float grp;
uniform mat4 mvp;
flat out float vGrp;
void main() { gl_Position = mvp * vec4(pos, 1.0); vGrp = grp; }
#endif

#ifdef GROUP_FRAG
flat in float vGrp;
uniform uint idBase;
out uint id;
void main() { id = idBase + uint(vGrp + 0.5); }
#endif

#ifdef PYR_COMP
// Four levels in one dispatch: each 8 x 8 group reduces its tile through shared memory.
layout(local_size_x = 8, local_size_y = 8) in;
uniform sampler2D src;
uniform int srcLod;
uniform int srcScale;  // 2: the farthest of 2 x 2 source texels; 1: a copy (level 0 at the target's own size)
layout(r32f, binding = 0) uniform writeonly image2D dst0;
layout(r32f, binding = 1) uniform writeonly image2D dst1;
layout(r32f, binding = 2) uniform writeonly image2D dst2;
layout(r32f, binding = 3) uniform writeonly image2D dst3;
shared float tile[64];
void main() {
    ivec2 l = ivec2(gl_LocalInvocationID.xy);
    ivec2 g = ivec2(gl_GlobalInvocationID.xy);
    int at = l.y * 8 + l.x;
    float d;
    if (srcScale == 1) {
        d = texelFetch(src, g, srcLod).r;
    } else {
        ivec2 p = g * 2;
        d = max(max(texelFetch(src, p, srcLod).r, texelFetch(src, p + ivec2(1, 0), srcLod).r),
                max(texelFetch(src, p + ivec2(0, 1), srcLod).r, texelFetch(src, p + ivec2(1, 1), srcLod).r));
    }
    imageStore(dst0, g, vec4(d));
    tile[at] = d;
    memoryBarrierShared();
    barrier();
    if ((l.x & 1) == 0 && (l.y & 1) == 0) {
        d = max(max(tile[at], tile[at + 1]), max(tile[at + 8], tile[at + 9]));
        imageStore(dst1, g >> 1, vec4(d));
        tile[at] = d;
    }
    memoryBarrierShared();
    barrier();
    if ((l.x & 3) == 0 && (l.y & 3) == 0) {
        d = max(max(tile[at], tile[at + 2]), max(tile[at + 16], tile[at + 18]));
        imageStore(dst2, g >> 2, vec4(d));
        tile[at] = d;
    }
    memoryBarrierShared();
    barrier();
    if (l.x == 0 && l.y == 0) {
        d = max(max(tile[0], tile[4]), max(tile[32], tile[36]));
        imageStore(dst3, g >> 3, vec4(d));
    }
}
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
