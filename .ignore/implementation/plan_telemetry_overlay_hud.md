# Implementation Plan: Telemetry Overlay HUD
> **Component:** `telemetry-overlay-hud` | **Difficulty:** Low | **Effort:** Low  
> **Source Target:** `src/render/TelemetryOverlayHud.cpp`, `include/nosp/render/TelemetryOverlayHud.hpp`  
> **Traceability:**  
> - **Todo Item:** [telemetry-overlay-hud](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_raylib_integration.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.5)  
> **Status:** 🟢 Completed  

---

## 1. Abstracted Goals
- Present live performance metrics and partitioning states directly in the Raylib window.
- Display latency breakdown, instance visibility ratios, and active backend name.

---

## 2. Staged Implementation Plan

### Stage 1: Metric Ingestion & Formatting
- [x] **Item 1:** Ingest FPS, frame time (ms), query latency (µs), and neural inference latency (µs).
- [x] **Item 2:** Calculate visible vs culled instance counts and cull percentage.

### Stage 2: Raylib 2D HUD Rendering
- [x] **Item 3:** Render semi-transparent background panel card with styled typography.
- [x] **Item 4:** Provide hotkey toggle (`F1` / `H`) to show/hide the HUD overlay.

---

## 3. Acceptance Criteria & Verification
- [x] HUD renders cleanly without interfering with 3D scene depth buffers; headless-safe.
- [x] Performance numbers update in real time with EMA smoothing.
- [x] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
