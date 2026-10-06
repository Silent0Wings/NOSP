# Implementation Plan: Example Step-Player Framework (delay-stepped, self-verifying pipeline snapshots)

**Feature Name:** `example-step-player-framework`
**Plan Status:** 🟡 Planned
**Target Files:**
- `include/nosp/render/example/StepPlayer.hpp`, `src/render/example/StepPlayer.cpp` (step state machine + delay timer)
- `include/nosp/render/example/ExampleShell.hpp`, `src/render/example/ExampleShell.cpp` (common CLI, window lifecycle, smoke/verify, snapshot export)
- `include/nosp/render/example/NarrationPanel.hpp`, `src/render/example/NarrationPanel.cpp` (what the code is doing at this step, with real values)
- `include/nosp/render/example/InvariantPanel.hpp`, `src/render/example/InvariantPanel.cpp` (live behaviour checks, green/red)
- `include/nosp/render/example/PipelineStrip.hpp`, `src/render/example/PipelineStrip.cpp` (architectural snapshot strip: pipeline stages with the current one highlighted)
- `include/nosp/render/example/SceneDraw.hpp`, `src/render/example/SceneDraw.cpp` (hoisted helpers: mesh model from triangles, mouse orbit, plane quad clipped to an AABB, side-coloured mesh, frustum, ray fan, child boxes)
- `tests/render/test_step_player.cpp`, `tests/render/test_invariant_panel.cpp`, `tests/render/test_scene_draw_math.cpp` (new)

**Architectural References:**
- `.ignore/architectural_solution.md` §3.5 (Raylib rendering & submission pipeline; RAII for GPU resources) and §4 (module boundaries).
- `.ignore/design_intent.md` §1 (panels ①–④ define the pipeline the examples must make visible).
- Existing `ViewerPresets` (`include/nosp/render/ViewerPresets.hpp`: `IViewerPreset`, `ViewerSharedContext`, `ViewerController`) and `TelemetryOverlayHUD` are reused, not replaced.

---

## 1. Problem Statement & Scope

### 1.1 Problem
The user needs examples that act as **architectural snapshots**: watch a pipeline piece run **one step at a time with a delay**, interact with it, and **confirm the implementation behaves correctly**. Today:
- the demos run free (60 fps loops) or step only on key presses (`NeuralRuntimeDemo` refits on ←/→ only);
- no demo explains what it is computing at each moment;
- no demo checks its own behaviour while running; correctness lives only in CTest;
- `DrawPlaneQuad` / `HandleMouseOrbit` / `BuildModelFromTriangles` are copy-pasted into about 10 demos (`grep` 2026-10-06);
- 8 demos carry private bunny loaders with silent synthetic fallback (`bunny-loader-duplication-in-demos`).

### 1.2 Scope
1. **`StepPlayer`:** each example exposes its pipeline piece as a sequence of discrete steps (`std::size_t StepCount()`, `void Apply(std::size_t k)`, `StepInfo Describe(std::size_t k)`), and the player drives it:
   - auto-advance every `delayMs` (default 500 ms, range 0–10,000);
   - `Space` pause/resume, `N` / `→` single step, `B` / `←` step back (examples declare whether they are rewindable; non-rewindable ones replay from step 0 deterministically up to k−1), `+` / `−` halve/double the delay, `Home` restart, `End` run to completion;
   - step granularity levels (`[` / `]`): e.g. per-ray → per-row → per-candidate → per-pose, so the user can zoom from one candidate to the whole orbit;
   - the step index and total are always on screen.
2. **`NarrationPanel`:** for the current step, prints the **actual function being exercised** and its live inputs and outputs (e.g. "`OptimalSliceEvaluator::scorePlane` axis=Y t=0.44 → left 2,311 / right 2,657 tris, boxTests 7,102, triTests 1,190, C = 8,530.0"). The text is generated from the example model's state, never hand-written prose.
3. **`InvariantPanel`:** each example registers named invariants (`Invariant{ name, std::function<CheckResult()> }`), evaluated after every step and shown green/red with the offending value (e.g. "every pose on sphere: ‖p − c‖ = R ± 1e-5", "forced SAH root == SAH cost: 24/24", "record CRC matches file"). Any red invariant pauses auto-advance and flashes, so a bug is visible at the step that causes it.
4. **`PipelineStrip`** (the architectural snapshot): a top bar of the full pipeline (mesh → orbit → rays → candidates → forced build → record → audit → train → export → infer → rebuild → render / cull → compare) with the current example's stage highlighted and its inputs/outputs named, so every example shows where it sits.
5. **`ExampleShell`** (common CLI for every example):
   - `--smoke N`: headless N steps, then `SMOKE OK` (the existing convention);
   - `--verify`: headless, run ALL steps, evaluate every invariant at every step, print a table, exit 1 on any failure;
   - `--delay-ms`, `--step-level`, `--start-step`;
   - `--mesh` (default bunny via `LoadBunnyMesh()`, SHA-verified; **no synthetic fallback**: a missing mesh is an error screen and exit 2);
   - `--seed`;
   - `--snapshot-dir D` + key `S`: write `D/<example>_step<k>.png` and `D/<example>_step<k>.json` (all narration values + invariant results at that step), so a snapshot can be inspected or diffed later.
6. **`SceneDraw`:** one implementation of the hoisted helpers; the existing demos migrate to it in `pipeline-stage-examples` / `bunny-loader-duplication-in-demos`.

### 1.3 Non-Goals
- The examples themselves (`pipeline-stage-examples`).
- Folder layout / dashboard (`examples-category-folders`).

## 2. Architectural Principles & Golden Rules
1. **Model/View split:** every example is a window-free model (`IStepModel`) plus a thin Raylib view. Everything the user confirms visually is also checked headlessly by `--verify` through the same invariants. The visual and the test cannot disagree.
2. **Determinism:** `Apply(k)` after `Apply(0..k-1)` is a pure function of (seed, mesh, config, k); stepping back replays exactly; snapshot JSON for step k is byte-identical across runs.
3. **Zero per-frame allocation** in the view loop after warm-up (reused text buffers, preallocated geometry); heavy work happens inside `Apply`, never per frame.
4. **RAII** for every Raylib resource (`Model`, `Mesh`, `RenderTexture`); a `--smoke` teardown proves it (`SMOKE OK` printed after unload).
5. **Real data only:** bunny or an explicit `--mesh`; real collector/evaluator/builder code paths; no stubs (enforced by `placeholder-elimination-guard`).
6. Namespace `nosp::render::example`.

## 3. Already-Implemented / Baseline State
- `--smoke <frames>` on all 16 demos (`smoke-flag-coverage-across-demos` [x]); the CTest smoke block in `CMakeLists.txt`.
- `ViewerPresets` (`IViewerPreset`, `ViewerController`), `TelemetryOverlayHUD`, `ViewpointRadar`, `PartitionGizmo`.
- `MeshAsset::LoadBunnyMesh()`, `kBunnyAssetSha256`.

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures
- **Stage 1, Item 1:**
  ```cpp
  struct StepInfo { std::string_view stage; std::string_view function; std::uint32_t level; };
  class IStepModel {
  public:
      virtual ~IStepModel() = default;
      virtual std::size_t StepCount(std::uint32_t level) const = 0;
      virtual void Reset() = 0;                                   // back to step 0
      virtual void Apply(std::uint32_t level, std::size_t k) = 0;  // advance to step k
      virtual bool Rewindable() const noexcept = 0;
      virtual void Narrate(NarrationSink& out) const = 0;          // live values of the current step
      virtual void RegisterInvariants(InvariantRegistry& reg) = 0;
      virtual void WriteSnapshotJson(std::ostream& os) const = 0;
  };
  ```
- **Stage 1, Item 2:** `StepPlayer{ delayMs, paused, level, step }` with `Tick(double dtMs)`, `StepForward()`, `StepBack()`, `SetDelay()`, `SetLevel()` (pure logic, no Raylib).
- **Stage 1, Item 3:** `InvariantRegistry` / `CheckResult{ bool ok; std::string detail; }`; `NarrationSink` (fixed-capacity line buffer).
- **Stage 1, Item 4:** `ExampleShell::Run(int argc, char** argv, IStepModel&, IStepView&) -> int` (parses common flags, dispatches smoke / verify / interactive).

### Stage 2: Core Algorithm & Implementation
- **Stage 2, Item 1:** StepPlayer timing (accumulator on frame dt; one `Apply` per elapsed delay; never more than one `Apply` per frame unless delay = 0, and then at most `stepsPerFrame` with a frame-time budget).
- **Stage 2, Item 2:** step-back by deterministic replay for non-rewindable models (with a cache of every 64th step state when the model provides `SaveState` / `LoadState`).
- **Stage 2, Item 3:** panels (narration, invariants, pipeline strip, help overlay `H`); a red invariant auto-pauses.
- **Stage 2, Item 4:** `--verify` (runs every level-0 step, every invariant, prints a table, exit code); `--snapshot-dir` + `S`.
- **Stage 2, Item 5:** `SceneDraw` hoisted helpers with unit-tested pure math (plane-quad clipping to an AABB, frustum corners, ray fan subsampling).

### Stage 3: Verification, Parity & Benchmarking
- **Stage 3, Item 1:** `tests/render/test_step_player.cpp`: timing (delay 500 ms over 10 s of synthetic dt → exactly 20 steps); pause; single step; step-back equals a fresh replay; the delay clamp; a level change preserves the position.
- **Stage 3, Item 2:** `tests/render/test_invariant_panel.cpp`: a failing invariant auto-pauses and `--verify` exits 1 naming it; all green → exit 0.
- **Stage 3, Item 3:** `tests/render/test_scene_draw_math.cpp`: quad vertices on the plane (|n·x − d| < 1e-5·R) and inside the AABB; frustum corners match the camera fovy/aspect.
- **Stage 3, Item 4:** `NOSP_EXPECT_NO_ALLOC` around 300 view frames of a toy model after warm-up.
- **Stage 3, Item 5:** a toy `IStepModel` example (`nosp_example_framework_selftest`, category Render Engine) proves smoke / verify / snapshot end to end.

#### Heightened Test Protocol
| HTP | Test | Exact assertion |
|---|---|---|
| U | `delay_drives_exact_step_count` | delays {0 (budgeted), 50, 500, 2000} ms × 10 s simulated → expected step counts exactly |
| U | `step_back_equals_replay` | for k ∈ {1, 7, 63, 64, 65, 500}: state after back-step from k+1 == state after fresh replay to k (byte-compare snapshot JSON) |
| U | `levels_preserve_position` | switching per-candidate ↔ per-pose keeps the same underlying pose index |
| G | `red_invariant_pauses_and_fails_verify` | an injected failing invariant at step 13 → auto-pause at 13; `--verify` exit 1, message names it and the step |
| G | `no_synthetic_fallback` | missing mesh → exit 2 and no window; `placeholder-elimination-guard` lint finds no fallback in `ExampleShell` |
| D | `snapshot_json_deterministic` | the same step on two runs → byte-identical JSON |
| N | `bad_cli_values` | delay < 0 or > 10,000, unknown level, start-step beyond count → exit 3 with a message |
| V | `smoke_nosp_example_framework_selftest` | `SMOKE OK` |
| U | `plane_quad_clip_math` | 200 random planes × boxes: every vertex on the plane and inside the box; degenerate (plane misses box) → empty quad |

## 5. Definite Acceptance Criteria
- Every HTP row passes; the self-test example runs interactively with delay / pause / step / back / levels / snapshot; `--verify` and `--smoke` work headless; no per-frame allocation after warm-up; 0 new warnings.
