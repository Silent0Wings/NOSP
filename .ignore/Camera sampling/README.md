# Camera Viewpoint Sampling & 2D Projection Specifications

This directory contains the mathematics, algorithms, and visualization tools for camera viewpoint generation and spatial mapping in the NOSP engine.

---

### Core Specifications

1. [camera_viewpoint_sampling.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Camera%20sampling/camera_viewpoint_sampling.md)
   - **Theoretical Basis**: Tammes and Thomson packing/energy problems on $S^2$.
   - **Sampling Techniques**:
     - Fast deterministic Fibonacci Sphere Lattice ($\mathcal{O}(N)$).
     - Electrostatic Repulsion Relaxation with simulated annealing cooling.
     - Recommended hybrid: Fibonacci seed + 50–100 relaxation iterations.
   - **Engine Integration**: Tight circumscribed bounding sphere fitting, Raylib `Camera3D` generation, and 7D pose serialization.
   - **Splitting Strategy**: Interleaved stratified train/val splits for interpolation validation.

2. [spherical_to_2d_projection.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Camera%20sampling/spherical_to_2d_projection.md)
   - **Coordinate Mapping**: Polar $Y$-up coordinate transformation from 3D unit sphere to 2D $(u, v)$ rectangle.
   - **Distortion Analysis**: Why standard equirectangular projection falsely distorts polar spacing when evaluating point density.
   - **Lambert Cylindrical Equal-Area**: Exact area-preserving 2D rectangular projection formula using $p.y$ directly.
   - **Telemetry Radar**: Raylib 2D HUD implementation for rendering live camera orbit tracking against sampled viewpoints.
   - **Academic Citations**: 16 citations covering cartographic projections, UV mapping, and graphics algorithms.
