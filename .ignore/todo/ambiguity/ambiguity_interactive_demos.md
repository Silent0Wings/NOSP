# Design Ambiguity: Interactive Demo Executables Scope & Features

## Problem Statement
The repo enforces the **Runnable Interactive Demo Rule**, requiring interactive Raylib visualizer executables for every major stage (`nosp_orbit_demo`, `nosp_evaluator_demo`, `nosp_slice_demo`, `nosp_partition_gizmo_demo`, `nosp_neural_runtime_demo`, `nosp_telemetry_hud_demo`, `nosp_oriented_split_demo`). 

While `nosp_orbit_demo` and `nosp_evaluator_demo` are already implemented and verified, we need to clarify the scope and interactive features for the remaining demo executables:
1. Should all interactive demos share a single unified Raylib viewer template (e.g., standard keybindings: `SPACE` to pause/snap, `R` to reset camera, `TAB` to toggle HUD overlay, `ESC` to exit)?
2. For `nosp_slice_demo`, should split planes be manipulated interactively via keyboard/mouse inputs or driven along automated animation curves?
3. For `nosp_neural_runtime_demo`, should ONNX inference run on every frame or only when the camera pose changes beyond a threshold?

=========================
