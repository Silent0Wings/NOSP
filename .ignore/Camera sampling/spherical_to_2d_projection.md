# Spherical to 2D Rectangular Map Projection
## Mapping 3D Spherical Camera Viewpoints to 2D Planar Rectangles

> **Core Objective**: Map 3D unit sphere camera positions $\mathbf{p} = (x, y, z)$ (generated via Fibonacci sampling or Thomson repulsion relaxation) to a 2D rectangular $(u, v) \in [0, 1]^2$ domain for visualization, density verification, texture mapping, and 2D HUD telemetry.

---

## 1. Mathematical Coordinate Conventions

For camera viewpoints generated around a target 3D mesh with **$Y$ as the polar (up) axis** and $(X, Z)$ defining the equatorial plane:
- **Longitude ($\lambda$ or $\text{lon}$)**: Angle in the horizontal $XZ$ plane, $\lambda \in [-\pi, \pi]$:
  $$\lambda = \text{atan2}(z, x)$$
- **Latitude ($\phi$ or $\text{lat}$)**: Angle above/below the equator toward poles $\pm Y$, $\phi \in \left[-\frac{\pi}{2}, \frac{\pi}{2}\right]$:
  $$\phi = \text{asin}(y)$$

---

## 2. Standard Equirectangular Projection (Lat/Lon Mapping)

The equirectangular projection maps longitude and latitude linearly to a rectangular grid (standard 2:1 aspect ratio representing $2\pi \times \pi$ spherical coordinates).

```cpp
#include <cmath>

struct Vec3 { double x, y, z; };
struct UV   { double u, v; };

UV sphereToEquirectangular(const Vec3& p) {
    // p is assumed to be normalized on the unit sphere (|p| = 1.0)
    double lon = std::atan2(p.z, p.x); // Range [-pi, pi]
    double lat = std::asin(p.y);        // Range [-pi/2, pi/2]

    UV uv;
    uv.u = (lon + M_PI) / (2.0 * M_PI); // Normalize to [0.0, 1.0]
    uv.v = (lat + M_PI / 2.0) / M_PI;   // Normalize to [0.0, 1.0]
    return uv;
}
```

To plot on a 2D screen or texture buffer of size $W \times H$:
$$X_{\text{screen}} = u \times W, \quad Y_{\text{screen}} = (1.0 - v) \times H$$

---

## 3. The Distortion Problem: Area Distortion vs. Point Density

While equirectangular projection is standard for 360° panoramas and UV mapping, it is **not area-preserving**:
- **Polar Stretching**: A single infinitesimal point at the north pole ($y = 1$) is stretched across the entire width of the top boundary ($v = 1$).
- **Visual Artifacts**: Points that are maximally and uniformly spaced in 3D (via Fibonacci sampling and Thomson relaxation) appear **falsely clustered near the equator** and **falsely sparse/spread out near the poles** when viewed on a standard equirectangular map.
- If using a 2D display to visually verify whether camera viewpoint relaxation eliminated gaps, equirectangular distortion makes accurate visual assessment impossible.

---

## 4. Projection Comparison for Point Density & Verification

| Projection | Preserved Property | Pole Geometry | Best Use Case in NOSP |
|---|---|---|---|
| **Equirectangular** | None (neither angle, area, nor distance) | Stretched to full rectangle width | Standard UV texturing, 360° environment map indexing |
| **Lambert Cylindrical Equal-Area** | **Area-preserving** | Full rectangle width, **vertically compressed** | **2D rectangular debug map, verifying point spacing & density** |
| **Sinusoidal (Sanson–Flamsteed)** | **Area-preserving** | Tapered to a single point | True visual spacing without boundary rectangular constraints |
| **Mollweide** | **Area-preserving** | Elliptical whole-sphere boundary | Whole-sphere overview with balanced shape distortion |

---

## 5. Recommended Solution: Lambert Cylindrical Equal-Area Projection

To retain a strict **2D rectangular canvas** while guaranteeing that equal-area patches on the 3D sphere map to equal-area regions on the 2D map, replace linear latitude scaling with $\sin(\text{lat})$.

Since $p.y = \sin(\text{lat})$ directly on the unit sphere, no trigonometric $\text{asin}$ call is needed:

```cpp
UV sphereToLambertEqualArea(const Vec3& p) {
    // Longitude remains linear in [0, 1]
    double lon = std::atan2(p.z, p.x);
    double u = (lon + M_PI) / (2.0 * M_PI);

    // Latitude uses sin(lat) == p.y directly, preserving spherical surface area
    double v = (p.y + 1.0) / 2.0;

    return { u, v };
}
```

### Why Lambert Equal-Area is Ideal for NOSP Telemetry:
1. **True Visual Density**: A region containing 10 camera viewpoints per unit area in 3D will display exactly 10 points per unit area in 2D anywhere on the map.
2. **Gap & Cluster Detection**: Any visible cluster or hole in the 2D plot corresponds to a real deficiency in the spherical viewpoint sampling.
3. **Computational Efficiency**: Evaluates in $\mathcal{O}(1)$ with only a single `atan2` and basic arithmetic (bypassing `asin`).

---

## 6. Practical Implementation: Raylib 2D Telemetry Radar

In the NOSP engine HUD, a 2D camera radar mini-map can render all sampled viewpoints alongside the active camera's current trajectory:

> **Implementation note (2026-11-09):** the engine's radar is `ViewpointRadar` (`include/nosp/render/ViewpointRadar.hpp`, `src/render/ViewpointRadar.cpp`), not `TelemetryOverlayHUD`. It projects with a Lambert **azimuthal** equal-area map onto a unit disc ([-1, 1]), not the Lambert cylindrical rectangle recommended in section 5. Both are area-preserving, so the density argument above holds for either. The code below is a sketch of the rectangular version.

```cpp
#include "raylib.h"

void DrawCameraViewpointMap2D(
    const std::vector<Vec3>& allSampledPoints, 
    const Vec3& currentCameraPos,
    Rectangle mapRect,
    bool useEqualArea = true)
{
    // Draw map background
    DrawRectangleRec(mapRect, Fade(BLACK, 0.75f));
    DrawRectangleLinesEx(mapRect, 1.0f, DARKGRAY);

    // Draw all training viewpoints
    for (const auto& pt : allSampledPoints) {
        UV uv = useEqualArea ? sphereToLambertEqualArea(pt) : sphereToEquirectangular(pt);
        Vector2 screenPos = {
            mapRect.x + static_cast<float>(uv.u * mapRect.width),
            mapRect.y + static_cast<float>((1.0 - uv.v) * mapRect.height)
        };
        DrawCircleV(screenPos, 2.0f, Fade(SKYBLUE, 0.6f));
    }

    // Draw current active camera position
    UV activeUV = useEqualArea ? sphereToLambertEqualArea(currentCameraPos) : sphereToEquirectangular(currentCameraPos);
    Vector2 activePos = {
        mapRect.x + static_cast<float>(activeUV.u * mapRect.width),
        mapRect.y + static_cast<float>((1.0 - activeUV.v) * mapRect.height)
    };
    DrawCircleV(activePos, 4.0f, RED);
    DrawCircleLines(activePos.x, activePos.y, 6.0f, YELLOW);
}
```

---

## 7. Academic References & Citations

1. [Equirectangular Projection - Wikipedia](https://en.wikipedia.org/wiki/Equirectangular_projection)
2. [Paul Bourke: Spherical Transformations and Projections](https://paulbourke.net/geometry/transformationprojection/)
3. [Catlike Coding: Procedural UV Spheres](https://catlikecoding.com/unity/tutorials/procedural-meshes/uv-sphere/)
4. [UV Mapping Principles - Wikipedia](https://en.wikipedia.org/wiki/UV_mapping)
5. [StackOverflow: Converting Spherical Coordinates to Equirectangular Coordinates](https://stackoverflow.com/questions/43741885/how-to-convert-spherical-coordinates-to-equirectangular-projection-coordinates)
6. [Austin Christian (Georgia Tech): Map Projections & Cylindrical Equal-Area](https://austinchristian.math.gatech.edu/teaching/4441-f22/activity-6.pdf)
7. [StackOverflow: Convert 3D Point on Sphere to UV Coordinate](https://stackoverflow.com/questions/19357290/convert-3d-point-on-sphere-to-uv-coordinate)
8. [GameDev StackExchange: UV Coordinates for Cylindrical Projections](https://gamedev.stackexchange.com/questions/114412/how-to-get-uv-coordinates-for-sphere-cylindrical-projection)
9. [GIS StackExchange: Great Circle Lines in Equirectangular Maps](https://gis.stackexchange.com/questions/52949/great-circle-lines-in-equirectangular-projection)
10. [Three.js Discourse: Calculating UV Coordinates from Spherical Positions](https://discourse.threejs.org/t/calculate-uv-coordinates-from-spherical-coordinates/60222/7)
11. [Madeline James: Mathematical Map Projections](https://www.madelinejameswrites.com/blog/projections)
12. [Reddit /r/GraphicsProgramming: Sphere Texture Mapping Algorithms](https://www.reddit.com/r/GraphicsProgramming/comments/b9pa82/sphere_texture_mapping_algorithm/)
13. [ODForce: Spherical UV Mapping Best Practices](https://forums.odforce.net/topic/43651-how-to-get-a-decent-spherical-uv-map/)
14. [Polycount: Texture Coordinates and Spherical Projections](http://wiki.polycount.com/wiki/Texture_Coordinates)
15. [Optimal Point Configurations on Spheres (arXiv:2411.16038)](https://arxiv.org/html/2411.16038v1)
16. [Spherical Coordinate Mapping Preprint (SciELO)](https://preprints.scielo.org/index.php/scielo/preprint/download/11297/21603/22246)
