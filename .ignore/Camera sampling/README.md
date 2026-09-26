# Camera Sampling & Viewpoint Generation Specification

This directory contains the mathematics, algorithms, and implementation specifications for generating training viewpoints for NOSP.

- **Primary Specification**: [camera_viewpoint_sampling.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Camera%20sampling/camera_viewpoint_sampling.md)
  - Mathematical problem statement (Tammes & Thomson problems)
  - Fast deterministic sampling via Fibonacci Sphere Lattice ($\mathcal{O}(N)$)
  - Higher-quality optimization via Repulsion Relaxation (electrostatic annealing)
  - Recommended hybrid workflow: Fibonacci seed + 50–100 relaxation steps
  - Raylib `Camera3D` integration and pose encoding
  - Dataset train/validation splitting strategies (interleaved vs spherical cap)
  - Academic citations & literature
