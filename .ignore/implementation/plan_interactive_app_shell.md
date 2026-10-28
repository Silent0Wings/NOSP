# Implementation Plan: Interactive App Shell (structured `main.cpp`, backend registry, camera modes, model switching)

**Feature Name:** `interactive-app-shell`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` (`interactive-app-shell`, Difficulty: Medium, Effort: Medium, line ~1616; entry still reads 🆕 and unchecked)
**Spec decision:** `.ignore/todo/ambiguity/ambiguity_interactive_demos.md` (status RESOLVED: preset system, dual-mode slice manipulation, pose-delta hysteresis with a bounded cache)
**Depends on:**
- `baseline-static-partitioner` ([x]; `SpatialIndex` adapters and the oracle)
- `raylib-instanced-renderer` (open; plan `.ignore/implementation/plan_raylib_instanced_renderer.md`; `include/nosp/render/InstancedRenderer.hpp` already exists)
- `backend-registry` (open, in another entry; a factory registry over the same backends). Overlap with `backend-registry-binding` in this entry (Q2)

**Target Files:**
- `src/main.cpp` (refactor target; currently a 105-line placeholder)
- `include/nosp/render/AppState.hpp`, `src/render/AppState.cpp` (new; named in the entry, not present)
- `include/nosp/render/ViewerPresets.hpp`, `src/render/ViewerPresets.cpp` (existing presets; consumed, not rewritten)
- `src/render/ViewerPresetsDemo.cpp` (existing demo; reference for the controller's input handling)
- `tests/render/test_viewer_presets.cpp` (existing; extended only if the shell changes the controller contract)
- `CMakeLists.txt` (target registration for the new sources)

**Architectural References:**
- `.ignore/todo/ambiguity/ambiguity_interactive_demos.md` (resolved decisions and key bindings)
- `.ignore/implementation/plan_viewer_presets_api_defects.md` ([x]; the `M` hotkey and double-run fixes)
- `.agents/AGENTS.md` (zero allocation per frame; RAII for Raylib resources)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`src/main.cpp` is a placeholder, not an app. Verified by reading the file:
- `backendNames[6]` is a hard-coded string array, and `TAB` cycles an index modulo 6. No object represents a backend; the names are labels only.
- The HUD prints fixed numbers (`"Query Latency: < 12.4 us | Inference: < 42.1 us"`, `"Visible Instances: 1,420 / 2,048 (Culled: 30.7%)"`) that are not computed from anything. Those are fake telemetry.
- The scene is one `BoundingBox` and a fixed `DrawCubeWires` split plane. No mesh, no backend is queried, no `SpatialIndex` is used.
- There is no camera mode, no replay, no model switching, and `M` is not bound.

Meanwhile most of the entry's subject already exists as modules:
- `include/nosp/render/ViewerPresets.hpp`: `ViewerPresetType` (`ORBIT_INSPECTION`, `SPATIAL_PARTITION`, `TELEMETRY_HUD`), the `IViewerPreset` interface, `ViewerSharedContext`, the three presets, and `ViewerController` (`SetPreset`, `CyclePreset`, global input).
- `src/render/ViewerPresetsDemo.cpp` exercises the controller end to end, with a `--smoke N` path.
- `ModelSource` and `SetPredictor` in `DynamicPartitionController` already switch between Model 1, Model 2 and the static baseline (the controller's Stage 1 Item 2 is marked [x] in its plan).
- `src/render/TelemetryOverlayHUD.cpp` and `PartitionGizmoVisualizer` exist as overlay modules.

So the shell's job is composition: it should drive these modules and bind the spec's keys, not duplicate them.

### 1.2 Scope
1. Introduce `AppState` (one owner for the active backend, active preset, camera mode, model source and HUD flags).
2. Replace the hard-coded backend array with a registry view that enumerates real `SpatialIndex` backends and shows each `Name()`.
3. Add camera modes: free orbit, recorded-trajectory replay, and snap to a dataset viewpoint.
4. Add model switching through the controller's existing `ModelSource`.
5. Bind the single key table from the entry, and show it in the HUD.
6. Handle window resize (aspect ratio and frustum).
7. Replace every hard-coded HUD number with a value from `AppState` or from a measurement, or remove it.

### 1.3 Non-Goals
- No change to the ONNX bridge, the predictor seam, or the presets' internal drawing.
- No new HUD framework; reuse `TelemetryOverlayHUD`.
- No build or run as part of this plan's drafting. Verification in Stage 3 is for the main session.

---

## 2. Architectural Principles & Golden Rules
- **One owner of state.** `AppState` holds all mutable app state; `main.cpp` only runs the loop.
- **Compose, do not fork.** `ViewerController` owns preset selection and its global keys; the shell adds only the keys the controller does not own (`M`, `R` replay, `Tab` backend, if Q1 keeps that meaning).
- **No fake numbers.** A HUD value is either measured, or labelled "n/a" with the reason.
- **Zero allocation per frame.** Backend and camera-mode tables are fixed-size arrays built at start-up.

---

## 3. Verified Baseline

| Entry sub-task | Current state | Evidence |
|---|---|---|
| `viewer-presets` (3 presets) | Implemented in the module and in `nosp_viewer_presets_demo`. Not used by `main.cpp` | `ViewerPresets.hpp:115` (`ViewerController`); `ViewerPresetsDemo.cpp` header |
| `manual-animation-toggle` (`M`) | Presets document `M`; the defect `viewer-presets-m-hotkey-doc-mismatch` was fixed (closed [x]). `main.cpp` does not bind `M` | `ViewerPresets.hpp` hotkey comment; `main.cpp` (no `KEY_M`) |
| `pose-delta-hysteresis` (`Δd > 0.05R` or `Δθ > 2.5°`, 64–128 entry ring cache) | Not in `main.cpp`. The rule exists in two different forms elsewhere (see Q6) | `PredictionCache::IsCameraDirty` (0.05R, 2.5°); `DynamicPartitionController::ShouldRefit` (0.25R, 15°) |
| `backend-registry-binding` | Not done. `backendNames[]` is hard-coded | `main.cpp` |
| `camera-modes` (free orbit, replay, snap-to-dataset-viewpoint) | Free orbit only (`UpdateCamera(CAMERA_ORBITAL)`). Trajectory tools exist: `include/nosp/camera/OrbitTrajectory.hpp`, `PoseSerializer.hpp`, `TrajectorySmoother.hpp` | `main.cpp`; file list of `include/nosp/camera/` |
| `keybinding-map` (single table shown in HUD) | Not done. Keys are inline `IsKeyPressed` calls. The HUD text lists four keys | `main.cpp` |
| `resize-handling` | Window is resizable (`FLAG_WINDOW_RESIZABLE`); aspect ratio is fixed at 1280x720 in the camera setup; the frustum is not recomputed | `main.cpp` |
| Model switching | Controller supports it (`ModelSource`, `SetPredictor`); `main.cpp` shows labels only | `DynamicPartitionController.hpp`; plan Stage 1, Item 2 [x] |
| Instanced renderer dependency | `include/nosp/render/InstancedRenderer.hpp` and `src/render/InstancedRenderer.cpp` exist; the entry's dependency is open | file list; `plan_raylib_instanced_renderer.md` |

---

## 4. Staged Implementation Breakdown

### Stage 1: State, Registry and Key Table
- [ ] **Stage 1, Item 1:** Write `include/nosp/render/AppState.hpp`: `struct AppState` with `activeBackend` (index into the registry), `ViewerPresetType preset`, `CameraMode cameraMode` (`FreeOrbit`, `Replay`, `SnapViewpoint`), `ModelSource modelSource`, `bool showHud`, `bool showGizmos`, `bool animate` (the `M` toggle), and `int width`, `height` for resize. No Raylib calls in the header; pure data plus transitions.
- [ ] **Stage 1, Item 2 (`backend-registry-binding`):** Build a fixed-size backend table at start-up: name, constructor (a factory function pointer, no heap per frame), and a `SpatialIndex` instance created once. Show `Name()` from each instance. Q2 decides whether this table is the entry's registry or a view over `backend-registry`.
- [ ] **Stage 1, Item 3 (`keybinding-map`):** One `constexpr` table of `{key, action, label}` rows. The HUD draws it from the table, so the displayed keys cannot drift from the bound keys. Keys follow the Q1 decision.
- [ ] **Stage 1, Item 4:** Unit-test the pure transitions in `AppState` (cycle backend, toggle `animate`, switch `ModelSource`, mode change) without a window. Place the test under `tests/render/`.

### Stage 2: Behaviour
- [ ] **Stage 2, Item 5 (`viewer-presets`):** Route presets through `ViewerController` (`SetPreset`, `CyclePreset`). Pass `AppState` into `ViewerSharedContext` (`activeBackend` name, `isPaused`, `showGizmos`, `showHelp`). Do not reimplement preset drawing.
- [ ] **Stage 2, Item 6 (`manual-animation-toggle`):** `M` toggles `AppState::animate`. When on, the camera follows a generated trajectory (the existing `OrbitTrajectory` or `TrajectorySmoother`); when off, the orbit input drives the camera. The ambiguity doc's slice-offset controls (arrow keys, mouse wheel, `X`/`Y`/`Z` axis cycle) are in scope only if Q3 says the shell owns the split.
- [ ] **Stage 2, Item 7 (`camera-modes`):** `FreeOrbit` (default); `Replay` (plays a recorded pose file through `PoseSerializer`; `R` starts and restarts); `SnapViewpoint` (moves the camera to a dataset viewpoint chosen from the list; source per Q4).
- [ ] **Stage 2, Item 8 (`pose-delta-hysteresis`):** Gate re-partition on the pose-delta rule chosen in Q6, using the existing `PredictionCache` or `ShouldRefit` rather than a third implementation. Keep the cache's 128-entry bound. No new allocation per frame.
- [ ] **Stage 2, Item 9 (model switching):** The model key cycles `ModelSource` (Model 1, Model 2, static baseline) and calls the controller's `SetPredictor` path. When no ONNX file is present, the HUD shows the model as "not loaded" instead of a label that implies inference.
- [ ] **Stage 2, Item 10 (`resize-handling`):** On `IsWindowResized()`, update `AppState` width and height, recompute the camera aspect ratio, and rebuild the frustum through the frustum extractor (`include/nosp/render/FrustumExtractor.hpp`).

### Stage 3: Honest HUD and Verification
- [ ] **Stage 3, Item 11:** Replace every hard-coded number in `main.cpp` with a value from `AppState`, `ViewerSharedContext::metrics`, or a measured timer. Show "n/a" where no measurement exists.
- [ ] **Stage 3, Item 12:** Compile with zero warnings under the strict flags (the main session builds; this agent does not).
- [ ] **Stage 3, Item 13:** Smoke run through the existing headless path (`--smoke <frames>`, as `nosp_viewer_presets_demo` uses) in the main session, and a visual check of each key row in the HUD (`visual-mode`).

---

## 5. Definite Acceptance Criteria
1. `src/main.cpp` contains no backend name literals, and no HUD number that is not measured or explicitly "n/a".
2. The backend registry enumerates at least the five default `SpatialIndex` backends, and the HUD shows each backend's `Name()`.
3. The keybinding HUD is generated from the same table that binds the keys (one source).
4. `M` toggles animation; `R` resets (free orbit) or restarts (replay); `Tab`, `H`, `G` and the preset keys match Q1's decision.
5. Switching `ModelSource` changes the controller's predictor and the HUD label; with no model file, the label says not loaded.
6. Resizing the window changes the aspect ratio and the frustum without an allocation.
7. `AppState` transition tests pass without a window.

---

## 6. Open Questions

- **Q1 Key meanings.** Three sources disagree:
  - Ambiguity doc: `TAB` toggles the 2D HUD; `ESC` quits; `R` resets the camera.
  - Entry: `Tab` switches the backend; `R` is replay; `M` toggles mode and animation.
  - `ViewerPresets` / `ViewerPresetsDemo`: `TAB` cycles presets; `1`/`2`/`3` select presets; `R` resets the camera; `H` is the help card; `G` gizmos.
  Options: (a) keep the presets' meanings and move backend switching to a new key (for example `B`); (b) keep `Tab` for backend and let presets use `1`/`2`/`3` only; (c) follow the ambiguity doc. Owner decides.
- **Q2 Registry ownership.** `backend-registry` (open, another entry) describes the same factory. Options: (a) this entry builds `backend-registry` and `backend-registry-binding` is closed with it; (b) this entry consumes `backend-registry` and waits; (c) this entry builds a local table and `backend-registry` later replaces it.
- **Q3 Slice controls.** The ambiguity doc puts manual split offset (arrows, wheel, `X`/`Y`/`Z`) in the shell. `ViewerPresets` already owns split-plane gizmo state for Orbit Inspection. Should the shell duplicate that or leave it to the preset?
- **Q4 Snap-to-viewpoint source.** Candidates: a dataset file's viewpoints (`DatasetSchema.hpp`), `OrbitRig` samples, or the replay file's poses. Pick one committed source.
- **Q5 Replay source and format.** `PoseSerializer` is the likely format. Confirm the file location and whether `R` replays the whole file or one loop.
- **Q6 Pose-delta rule.** The ambiguity doc says `Δd > 0.05R` or `Δθ > 2.5°`. The code has `PredictionCache::IsCameraDirty` at 0.05R and 2.5° (anchored on the last camera), and `DynamicPartitionController::ShouldRefit` at 0.25R and 15° (anchored on the last refit camera). Which rule does the shell use, and which anchor? This choice also decides `cache-interpolation-and-hysteresis`.
- **Q7 Dependency order.** `raylib-instanced-renderer` is an open dependency. Does the shell use the instanced renderer for the backend view in Stage 2, or does Stage 2 render the scene through the existing presets only?

---

## 7. Execution Status
- Stage 1: not started.
- Stage 2: not started.
- Stage 3: not started.
