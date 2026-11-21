#version 430
// Idea 149: the small programs, one file; the tool picks one with a #define after the #version line.
//   DRAW_VERT / DRAW_FRAG   the mesh draw (flat white; with ID_OUT the primitive's part id + 1 into an R32UI target;
//                           with PART_ID the base instance's part id + 1, for an indirect draw of a part list)
//   PYR_COMP                four levels of the depth pyramid in one dispatch (farthest depth of 2 x 2 below)
//   COUNT_COMP              pixels per part of the id image (exact labels, never timed)

#ifdef PART_ID
#extension GL_ARB_shader_draw_parameters : enable  // gl_BaseInstanceARB: the part id of the command
#endif

#ifdef DRAW_VERT
layout(location = 0) in vec3 pos;
uniform mat4 mvp;
#ifdef PART_ID
flat out uint partOf;  // the command's base instance: the part id the cull wrote (PART_ID draws only)
#endif
void main() {
#ifdef PART_ID
    partOf = uint(gl_BaseInstanceARB);
#endif
    gl_Position = mvp * vec4(pos, 1.0);
}
#endif

#ifdef DRAW_FRAG
#ifdef PART_ID
flat in uint partOf;
out uint id;
void main() { id = partOf + 1u; }  // the arm's own indirect draw, part id + 1 per pixel (never the primitive id)
#elif defined(ID_OUT)
layout(std430, binding = 0) readonly buffer PartOfTri { uint partOfTri[]; };
out uint id;
void main() { id = partOfTri[gl_PrimitiveID] + 1u; }
#else
out vec4 colour;
void main() { colour = vec4(1.0); }
#endif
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

#ifdef COVER_FRAG
out uint id;
void main() { id = 1u; }  // coverage only (ground truth of idea 171 hole report)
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

// Idea 175 (step 2): the shaded camera pass, one pair for every arm. Diffuse light from the sun direction and ONE
// shadow lookup into the sun depth map (sampler2DShadow: the hardware depth comparison, LEQUAL, nearest taps). The
// normal comes from the screen derivatives of the world position (no normal buffer). The constant bias is in depth
// buffer units (0..1 over the sun's near..far). The model matrix and the sun's view-projection are per draw.
#ifdef SHADE_VERT
layout(location = 0) in vec3 pos;
uniform mat4 vp;      // camera view-projection
uniform mat4 model;   // the object's model matrix (world)
uniform mat4 sunVp;   // the sun's view-projection
out vec3 wPos;
out vec4 sunPos;
void main() {
    vec4 w = model * vec4(pos, 1.0);
    wPos = w.xyz;
    sunPos = sunVp * w;
    gl_Position = vp * w;
}
#endif

#ifdef SHADE_FRAG
in vec3 wPos;
in vec4 sunPos;
uniform sampler2DShadow sunMap;
uniform vec3 sunDir;     // unit, towards the sun
uniform int shadowOn;    // 0: the lookup is skipped (self-check only)
uniform float bias;      // constant depth bias
#ifdef SHADE_MASK
uniform vec3 eye;        // bias check only: the camera position
#endif
out vec4 colour;
void main() {
    vec3 n = normalize(cross(dFdx(wPos), dFdy(wPos)));
    float lit = 1.0;
    if (shadowOn != 0) {
        vec3 p = sunPos.xyz / sunPos.w * 0.5 + 0.5;
        // Outside the sun map nothing shadows the point (the map's edge texel is not a caster).
        if (all(greaterThanEqual(p.xy, vec2(0.0))) && all(lessThanEqual(p.xy, vec2(1.0))))
            lit = texture(sunMap, vec3(p.xy, p.z - bias));
    }
#ifdef SHADE_MASK
    // Bias check mask: r = lit by the sun map, g = the visible side faces the sun (the normal turned to the eye).
    if (dot(n, eye - wPos) < 0.0) n = -n;
    colour = vec4(lit, max(dot(n, sunDir), 0.0), 0.0, 1.0);
#else
    float lambert = abs(dot(n, sunDir));
    colour = vec4(vec3(0.15 + 0.85 * lambert * lit), 1.0);
#endif
}
#endif
