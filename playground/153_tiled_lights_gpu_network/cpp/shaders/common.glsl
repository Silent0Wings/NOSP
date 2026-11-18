// Idea 153, shared by every compute pass (the tool pastes it after the #defines of the grid: X_ACROSS, X_DOWN, X_TILES,
// X_LIGHTS, X_WORDS). Buffers: the lights (resident), the per-frame camera data (one small upload per frame, the same for
// every arm), and the hand-off the shading reads: grid[2 t] = t * X_LIGHTS (the tile's slot), grid[2 t + 1] = its count,
// idx[slot + k] = light index, increasing. Nothing is read back on a timed path.
layout(std430, binding = 0) readonly buffer LightsB { vec4 light[]; };  // xyz centre, w radius
layout(std430, binding = 1) readonly buffer FrameB { vec4 frame[]; };   // 0 offset, 1 eye, 2-3 view inputs, then planes
layout(std430, binding = 2) writeonly buffer GridB { uint grid[]; };
layout(std430, binding = 3) writeonly buffer IdxB { uint idx[]; };

const uint kPlaneX = 4u;                       // first x plane in frame[]
const uint kPlaneY = 4u + uint(X_ACROSS) + 1u; // first y plane

// n . d with the CPU reference's order of operations: (nx*dx + ny*dy) + nz*dz, no contraction.
float planeDot(vec3 n, vec3 d) {
    precise float s = (n.x * d.x + n.y * d.y) + n.z * d.z;
    return s;
}

// d = (light centre + offset) - eye, as the CPU reference computes it.
vec3 lightDelta(uint l) {
    precise vec3 moved = light[l].xyz + frame[0].xyz;
    precise vec3 d = moved - frame[1].xyz;
    return d;
}

// The exact tile test of one light: column i, row j.
bool inTile(uint i, uint j, uint l) {
    vec3 d = lightDelta(l);
    float r = light[l].w;
    return planeDot(frame[kPlaneX + i].xyz, d) >= -r && planeDot(frame[kPlaneX + i + 1u].xyz, d) <= r &&
           planeDot(frame[kPlaneY + j].xyz, d) >= -r && planeDot(frame[kPlaneY + j + 1u].xyz, d) <= r;
}
