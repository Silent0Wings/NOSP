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

#ifdef BINS_COMP
// Idea 174: the bin test of idea 147 for every row entry of every kept object, in one dispatch. A row entry is one bin or one
// tail of one kept group; the record of an object gives its eye (object frame), its first entry and its region of commands.
// Operation order of ConeSide as the host (float32): a result at a boundary may differ by one bin (reported by the check).
layout(local_size_x = 64) in;
struct Cone { vec4 c; vec4 a; vec4 b; };          // c: centre, radius; a: axis, cos(half angle); b: sin(half angle)
struct Entry { uint first; uint count; uint bin; uint grp; uint flags; };  // bin, grp: cone indices inside the mesh's block; flags: 1 tail, 2 single-bin group
struct Rec { vec4 eye; uint tBase; uint count; uint outBase; uint coneBase; };  // eye.xyz; first entry; entries; region start; cones of the mesh
layout(std430, binding = 0) readonly buffer Cones { Cone cones[]; };
layout(std430, binding = 1) readonly buffer Entries { Entry ent[]; };
layout(std430, binding = 2) readonly buffer Recs { Rec rec[]; };
layout(std430, binding = 3) writeonly buffer Cmds { uint cmd[]; };  // 5 uint per command (DrawElementsIndirect)
uniform uint recCount;
uniform uint itemCount;
const uint SIDE_BACK = 0u;
const uint SIDE_FRONT = 1u;
const uint SIDE_MIXED = 2u;
const float SIDE_MARGIN = 1.0e-5;

uint coneSide(uint ci, vec3 e) {
    Cone k = cones[min(ci, uint(cones.length()) - 1u)];  // clamped: a fault must not read outside the buffer
    float dx = e.x - k.c.x;
    float dy = e.y - k.c.y;
    float dz = e.z - k.c.z;
    float x = (k.a.x * dx + k.a.y * dy) + k.a.z * dz;
    float px = dx - x * k.a.x;
    float py = dy - x * k.a.y;
    float pz = dz - x * k.a.z;
    float y = sqrt((px * px + py * py) + pz * pz);
    float xc = x * k.a.w;
    float ys = y * k.b.x;
    float m = SIDE_MARGIN * ((abs(x) + y) + k.c.w);
    if ((xc + ys) + k.c.w < -m) return SIDE_BACK;
    if ((xc - ys) - k.c.w > m) return SIDE_FRONT;
    return SIDE_MIXED;
}

void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i >= itemCount || recCount == 0u) return;
    // The last record whose region starts at or before i (zero-count records share a start with the next one).
    uint lo = 0u;
    uint hi = recCount;
    while (lo < hi) {
        uint mid = (lo + hi) >> 1;
        if (rec[mid].outBase <= i) lo = mid + 1u; else hi = mid;
    }
    Rec r = rec[lo - 1u];
    uint c = i - r.outBase;
    Entry e = ent[r.tBase + c];
    uint vis = 1u;
    if ((e.flags & 1u) == 0u) {
        uint gcls = coneSide(r.coneBase + e.grp, r.eye.xyz);
        if (gcls == SIDE_BACK) vis = 0u;
        else if (gcls == SIDE_MIXED) {
            if ((e.flags & 2u) == 0u && coneSide(r.coneBase + e.bin, r.eye.xyz) == SIDE_BACK) vis = 0u;
        }
    }
    uint o = 5u * i;
    cmd[o] = vis != 0u ? e.count : 0u;
    cmd[o + 1u] = 1u;
    cmd[o + 2u] = e.first;
    cmd[o + 3u] = 0u;
    cmd[o + 4u] = 0u;
}
#endif
