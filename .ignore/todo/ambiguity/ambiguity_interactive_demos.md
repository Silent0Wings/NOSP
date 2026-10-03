# Design Decision: Interactive Demo Executables Scope & Features

> **Status:** ✅ RESOLVED  
> **Topic:** Raylib visualizer executables architecture, user controls, and neural inference caching.

---

## 1. Problem Statement
The repository enforces the **Runnable Interactive Demo Rule**, requiring interactive Raylib visualizer executables for every major stage (`nosp_orbit_demo`, `nosp_evaluator_demo`, `nosp_slice_demo`, `nosp_partition_gizmo_demo`, `nosp_neural_runtime_demo`, `nosp_telemetry_hud_demo`, `nosp_oriented_split_demo`).

Key design decisions addressed:
1. **Template Structure:** Unified viewer vs. specialized preset templates?
2. **Slice Manipulation (`nosp_slice_demo`):** Interactive mouse/keyboard manipulation vs. automated animation curves?
3. **Inference Execution (`nosp_neural_runtime_demo`):** Per-frame inference vs. pose-delta hysteresis and caching?

---

## 2. Resolved Decisions

### 1. Preset Template System (3 Specialized Viewers)
- **Decision:** Rather than forcing a single rigid viewer, provide a **Preset Template System** tailored to specific visualizer goals:
  - **Preset A: `OrbitInspectionViewer`** — Camera orbit rig, mesh rendering, split plane gizmo toggle, camera pose readout.
  - **Preset B: `SpatialPartitionViewer`** — Multi-backend comparison, wireframe bounding boxes, frustum planes, instance culling visualization.
  - **Preset C: `TelemetryHUDViewer`** — Real-time performance ring-buffers, FPS/frametime graphs, query latency histograms, benchmark export triggers.
- **Shared Baseline Keybindings across all presets:**
  - `SPACE`: Pause / resume camera motion.
  - `R`: Reset camera to default canonical orbit pose.
  - `TAB`: Toggle 2D Telemetry HUD overlay.
  - `ESC`: Clean exit.

### 2. Dual-Mode Slice Manipulation with Single-Key Toggle
- **Decision:** Support **both** manual manipulation and automated animation, toggleable via single keypress (`M`):
  - **Manual Mode (Default on launch):**
    - Arrow keys / Mouse scroll: Slide split offset $t \in [0.0, 1.0]$.
    - `X` / `Y` / `Z`: Cycle active partition cutting axis.
  - **Animation Mode:**
    - Drives split plane smoothly along automated sine/orbit curves to visualize continuous dynamic repartitioning.

### 3. Pose-Delta Hysteresis & Bounded Flushing Cache
- **Decision:** Implement **pose-delta hysteresis** and a **bounded flushing cache** to prevent unnecessary per-frame inference:
  - **Hysteresis Activation Gate:**
    - Only trigger ONNX Runtime inference if camera pose changes beyond threshold:
      $$\Delta \text{distance} > 0.05 \cdot R \quad \text{OR} \quad \Delta \text{angle} > 2.5^\circ$$
    - If camera is stationary or moving infinitesimally, retain the current partition configuration with zero CPU/GPU overhead.
  - **Bounded Flushing Cache (Ring / LRU Cache):**
    - Capacity: 64 to 128 quantized pose entries.
    - If camera trajectory loops back to a previously visited orbital neighborhood ($\Delta \text{pos} \le \epsilon$), immediately reuse the cached partition decision ($O(1)$ lookup) without invoking ONNX Runtime.