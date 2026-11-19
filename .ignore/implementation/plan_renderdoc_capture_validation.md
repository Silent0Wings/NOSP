# Implementation Plan: RenderDoc Capture Validation (Hotkey Capture, Checklist, Archived Proofs)

**Feature Name:** `renderdoc-capture-validation`
**Plan Status:** 🟡 Reopened 2026-11-04: no capture exists, so acceptance criteria 2 and 3 are unmet (see `capture_checklist.md`)
**Target Files:**
- `include/nosp/benchmark/RenderDocHook.hpp`, `src/benchmark/RenderDocHook.cpp` (implemented; wiring only)
- `src/main.cpp` (current app shell — hook + hotkey host)
- `tests/benchmark/test_renderdoc_hook.cpp`
- `.ignore/benchmark_results/capture_checklist.md` (new — the checklist document)
- `.ignore/benchmark_results/captures/` (new — archived captures, scenario-ID subfolders)
**Architectural References:**
- Backlog entry: `renderdoc-capture-validation` in `.ignore/todo/todo.md`
- Entry spec: `.ignore/architectural_solution.md` §2 (RenderDoc "draw call & instance validation" node) and §5 milestone "Verify draw calls and pipeline states via RenderDoc"

## 1. Problem Statement & Scope

### 1.1 Problem
`RenderDocHook` is fully implemented — a self-contained `RENDERDOC_API_1_5_0` function table acquired dynamically (no vendored `renderdoc_app.h` needed), RAII with move semantics, `Initialize` defaulting its capture directory to `.ignore/benchmark_results/captures`, `StartCapture`/`EndCapture`/`TriggerCapture`, and a documented no-op fallback when RenderDoc is absent — with `tests/benchmark/test_renderdoc_hook.cpp` green. Nothing consumes it: no application wires a hotkey, no document states the expected draw-call or instance counts per backend, the captures directory does not exist, and zero captures are archived. All three sub-tasks (`in-app-api-hook`, `capture-checklist`, `capture-archive`) and the Done-when (one validated capture per backend) are therefore unmet at the integration level.

### 1.2 Scope
- Wire the hook into the current app shell with a capture hotkey and scenario-ID capture path.
- Author the checklist: expected draw calls per frame and instance count per draw, per backend.
- Produce, verify against the checklist, and archive one capture per backend (requires a machine where RenderDoc is injected/available).

### 1.3 Non-Goals
- No vendoring of RenderDoc headers or libraries (dynamic load is the design); no automated pixel/draw-call parsing of `.rdc` files (verification is against the checklist by inspection).
- No `interactive-app-shell` refactor — **scoped assumption:** `src/main.cpp` is the host until that entry lands; the hook instance is kept in one place so the refactor can carry it forward.
- No changes to `RenderDocHook`'s API surface beyond what host wiring needs.

## 2. Architectural Principles & Golden Rules
- **Graceful no-op:** with RenderDoc absent, `Initialize` reports unavailable, the hotkey logs once, the app keeps running — never a crash (header contract).
- **RAII stays:** hook initialized at start-up, `Shutdown()` before `CloseWindow()`.
- **Captures are benchmark artifacts:** archived under `.ignore/benchmark_results/captures/<scenario-id>/` — the documented benchmark-results location (AGENTS.md directory roles).
- **The checklist is the oracle:** expected draw calls and instance counts are derived from the instancing contract (one `DrawMeshInstanced` per mesh group, chunked) and must name their derivation, not just a number.
- **No per-frame cost when unused:** the hook adds no per-frame work outside the hotkey path.

## 3. Already-Implemented / Baseline State
- `src/benchmark/RenderDocHook.cpp`: inline API v1.5.0 function-pointer table (lines 20–36), dynamic module load in `Initialize` (line 70), `TriggerCapture` single-frame path, `SetCaptureFilePathTemplate` support, move-only RAII, `Shutdown` releasing handles; default capture dir `.ignore/benchmark_results/captures` (header line 23) — matches the entry's `capture-archive` destination.
- `tests/benchmark/test_renderdoc_hook.cpp`: availability/fallback/move semantics — green.
- `src/main.cpp`: 86-line shell with an existing hotkey pattern (`KEY_H`/`KEY_G`/`KEY_TAB` handling at lines 38–42) — the natural attachment point; it renders the mock backend HUD (backend names cycled by TAB).
- `interactive-app-shell` (the intended multi-backend host) is still open with `plan: _pending_`; `raylib-instanced-renderer` (the draw-submission whose counts are validated) is implemented as `src/render/InstancedRenderer.cpp`.
- `.ignore/benchmark_results/` exists (holds prior reports) but has no `.ignore/benchmark_results/captures/` subdirectory and no checklist document anywhere; grep finds no `RenderDocHook` consumer outside its own files and test.

## 4. Staged Implementation Breakdown

### Stage 1: Checklist Derivation & Capture Naming
- **Stage 1, Item 1:** Derive the expected numbers per backend: draw calls per frame = fixed passes (grid/gizmo/HUD) + one `DrawMeshInstanced` per mesh group chunked at the renderer's documented max-instance count; instance count per draw = visible-instance count from the backend's query ÷ chunk size. Record the derivation and the per-backend table skeleton in `.ignore/benchmark_results/capture_checklist.md`.
- **Stage 1, Item 2:** Fix the capture naming: `SetCaptureFilePathTemplate` with a scenario-ID prefix so files land as `.ignore/benchmark_results/captures/<scenario-id>/<backend>`; define the scenario ID used (first manifest scenario from `assets/benchmarks/scenario_manifest.json` unless the executor records another).
- **Stage 1, Item 3:** Confirm the host decision (assumption above) and list the backend rows the checklist covers — the six names `src/main.cpp` cycles plus any the instanced renderer can submit.

### Stage 2: In-App Hook & Checklist Completion
- **Stage 2, Item 1 (`in-app-api-hook`):** Add a `RenderDocHook` member to `src/main.cpp`: `Initialize` with the scenario-ID capture directory at start-up, a hotkey (e.g. `KEY_F9`) calling `TriggerCapture()` for a single-frame capture, an on-screen hint line showing capture availability, and `Shutdown()` before `CloseWindow()`. When unavailable, the key logs one informational line and does nothing else.
- **Stage 2, Item 2 (`capture-checklist`):** Finish `.ignore/benchmark_results/capture_checklist.md`: full table (backend × expected draw calls/frame × expected instances/draw), the derivation, the exact launch/hotkey procedure, and an empty verification column.
- **Stage 2, Item 3 (`capture-archive`):** Execute the procedure on a RenderDoc-available machine: launch the shell, cycle to each backend, trigger one capture, and archive it under `.ignore/benchmark_results/captures/<scenario-id>/`; fill the verification column with the observed draw-call/instance counts from the capture.

### Stage 3: Verification
- **Stage 3, Item 1:** `tests/benchmark/test_renderdoc_hook.cpp` stays green; run the shell headless-ish (no RenderDoc injected) and confirm the hotkey path is a clean no-op (log line, no crash, exit 0 on close).
- **Stage 3, Item 2:** Inspect `.ignore/benchmark_results/captures/<scenario-id>/`: one capture file per checklist backend row, each row's observed counts matching the expected counts (or the discrepancy recorded with a reason).
- **Stage 3, Item 3:** Full CTest green; `node .ignore/scripts/check-orphan-references.js` reports 0 after adding the new document.

## 5. Definite Acceptance Criteria
1. The hotkey triggers exactly one frame capture when RenderDoc is present, and is a logged no-op otherwise — the shell runs identically with and without RenderDoc (entry `in-app-api-hook`).
2. `.ignore/benchmark_results/capture_checklist.md` documents the expected draw calls per frame and the instance count per draw for every backend it lists, with the derivation shown (entry `capture-checklist`).
3. `.ignore/benchmark_results/captures/<scenario-id>/` contains at least one validated capture per backend, each verified against its checklist row, with results recorded (entry Done-when: one validated capture per backend is archived).
4. Full CTest green; both reference-integrity scripts report 0.
