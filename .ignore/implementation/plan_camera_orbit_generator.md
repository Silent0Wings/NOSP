> **SUPERSEDED (2026-10-15)** by `plan_orbit_generator_reconciliation.md`: the formulation is frozen to the code as R1-R4 (`Camera sampling/camera_viewpoint_sampling.md` §7). Kept as history; do not implement from this file.

# Plan: camera-orbit-generator

Stage 1 · Item 1 · Difficulty: Medium · Effort: Medium
Files:
- include/nosp/camera/OrbitRig.hpp
- src/camera/OrbitRig.cpp
- tests/camera/test_orbit_rig.cpp (new)

## 1. Goal
Generate N camera poses on a sphere around a target mesh. The poses are evenly distributed
(Fibonacci spiral) and all look at the mesh center. Output is a list of `Camera3D`
plus metadata, for rendering, capture, or dataset generation.

## 2. Non-goals
- No rendering or image capture (consumer's job).
- No animation or interpolation (could be a later item).
- No mesh loading (the caller passes a BoundingBox).

## 3. Requirements
| ID | Requirement |
|----|-------------|
| R1 | Deterministic: same params give identical poses |
| R2 | Even coverage for any N >= 1 |
| R3 | Radius auto-fit from bounding box + FOV, with a manual override |
| R4 | Elevation range clamp (e.g. skip poles) |
| R5 | Safe up-vector at the poles (no gimbal flip) |
| R6 | No Raylib dependency in the math core; only the Camera3D conversion touches Raylib |

## 4. Public API (OrbitRig.hpp)
```cpp
namespace nosp::camera {

struct OrbitParams {
    int    count        = 64;
    float  radius       = 0.0f;     // 0 = auto-fit
    float  fovyDeg      = 45.0f;
    float  fitMargin    = 1.15f;
    float  elevMinDeg   = -90.0f;   // lower clamp
    float  elevMaxDeg   =  90.0f;   // upper clamp
    float  azimuthOffsetDeg = 0.0f;
    bool   yUp          = true;
    int    projection   = CAMERA_PERSPECTIVE;
};

struct OrbitPose {
    int      index;
    Vector3  position;
    Vector3  target;
    Vector3  up;
    float    azimuthDeg, elevationDeg, radius;
    Camera3D camera;   // ready for BeginMode3D
};

class OrbitRig {
public:
    static std::vector<OrbitPose> Generate(const BoundingBox& bounds, const OrbitParams& p);
    static float AutoRadius(const BoundingBox& b, float fovyDeg, float margin);
    static Vector3 SphericalToCartesian(float r, float azRad, float elRad, bool yUp);
};

}
```

## 5. Algorithm

### 5.1 Fibonacci sphere
Golden angle: g = pi * (3 - sqrt(5)) ≈ 2.399963 rad.
For i in [0, N): z_i = 1 - 2(i + 0.5)/N, theta_i = g * i.
The half-offset (+0.5) keeps points off the exact poles.

### 5.2 Pseudo code
```
function Generate(bounds, p):
    validate(p)                          # count>=1, fov in (1,179), elevMin<elevMax
    center = (bounds.min + bounds.max) / 2
    R = p.radius > 0 ? p.radius : AutoRadius(bounds, p.fovyDeg, p.fitMargin)

    sinMin = sin(radians(p.elevMinDeg))
    sinMax = sin(radians(p.elevMaxDeg))
    golden = PI * (3 - sqrt(5))
    poses = []

    for i in 0 .. p.count-1:
        t   = (i + 0.5) / p.count
        s   = lerp(sinMin, sinMax, t)    # equal-area band via sin(elevation)
        el  = asin(s)
        az  = fmod(golden * i + radians(p.azimuthOffsetDeg), 2*PI)

        offset = SphericalToCartesian(R, az, el, p.yUp)
        pos    = center + offset
        up     = SafeUp(offset, p.yUp)

        cam = Camera3D{ position=pos, target=center, up=up,
                        fovy=p.fovyDeg, projection=p.projection }
        poses.push({i, pos, center, up, deg(az), deg(el), R, cam})
    return poses

function SphericalToCartesian(r, az, el, yUp):
    x = r * cos(el) * cos(az)
    y = r * sin(el)
    z = r * cos(el) * sin(az)
    return yUp ? (x, y, z) : (x, z, y)   # Z-up swaps axes

function SafeUp(offset, yUp):
    worldUp = yUp ? (0,1,0) : (0,0,1)
    if abs(dot(normalize(offset), worldUp)) > 0.9995:   # near pole
        return yUp ? (0,0,-1) : (0,1,0)                 # alternate up
    return worldUp

function AutoRadius(b, fovyDeg, margin):
    halfDiag = length(b.max - b.min) / 2           # bounding-sphere radius
    return margin * halfDiag / sin(radians(fovyDeg) / 2)
```

Notes:
- Mapping z (or sin el) linearly gives equal-area spacing. Do not map elevation linearly, because points would cluster at the poles.
- The bounding-sphere fit is conservative, so the object fits from any angle.
- For a tight fit, use the horizontal FOV with the aspect ratio. Treat this as an optional extension.

## 6. Implementation steps
1. [x] Add the header with the structs and declarations (compiles standalone).
2. [x] Implement SphericalToCartesian, AutoRadius, SafeUp (pure math).
3. [x] Implement Generate and the validation (return an empty vector and log on invalid input).
4. [x] Add the file to the CMake/VS project; confirm the build.
5. [x] Write the unit tests (section 7).
6. [x] Add a debug demo: draw the poses as small spheres and frustum lines, and cycle through them with the arrow keys.
7. [x] Review: naming, `const`, `reserve(count)`, no per-pose allocations.

## 7. Tests
| Test | Assertion |
|------|-----------|
| count | `Generate(N).size() == N` |
| radius | every `length(pos - center)` ≈ R (±1e-4) |
| determinism | two runs give bit-identical output |
| elevation clamp | every elevation lies in [elevMin, elevMax] |
| uniformity | the minimum pairwise distance is within ~2x of the ideal for N=100 |
| pole safety | N=1 and elevMax=90: up is not parallel to the view direction |
| auto-fit | all 8 bounding-box corners project inside the frustum |
| axes | Z-up mode yields the same radius with the axes swapped |
| edge | N=0 or fov=0 returns empty without a crash |

## 8. Edge cases and risks
| Risk | Mitigation |
|------|------------|
| Degenerate bounds (zero size) | Fall back to a radius of 1 and warn |
| Up parallel to view | SafeUp threshold |
| Float drift at large N | Compute in double, cast to float at the end |
| Raylib axis convention | Raylib is Y-up and right-handed; verify with a demo |
| Orthographic projection | `fovy` means the view height in world units; set it to 2*halfDiag*margin |

## 9. Acceptance criteria
- [x] All tests pass.
- [ ] The demo shows an evenly covered sphere with every camera facing the center. (builds and runs; awaiting visual confirmation)
- [x] No Raylib calls in the math functions other than the types.
- [x] Generating 10k poses takes under 5 ms. (measured 0.94 ms)

## 10. Future extensions
- Multi-ring or turntable mode.
- A look-at jitter for dataset augmentation.
- JSON/NeRF `transforms.json` export.
- A tight fit using the aspect ratio and the actual mesh projection.

## Design choices
- **Equal area:** the Fibonacci spiral with elevation sampled in sin(el) space stays uniform even when the elevation range is clamped.
- **Raylib isolation:** only `Camera3D` and `BoundingBox` appear in the API, so the math can be tested without opening a window.
- **Pole handling:** a swapped up-vector near the poles avoids the usual look-at flip.
