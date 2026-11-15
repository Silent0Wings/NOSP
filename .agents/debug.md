# NOSP Engine Debugging & Diagnostics Guide (`.agents/debug.md`)

> **DIAGNOSTIC DIRECTIVE: ZERO HEAP ALLOCATIONS & BIT-EXACT PARITY**
> When debugging performance drops, assertion failures, or visual artifacts in the NOSP engine,
> follow these standardized diagnostic protocols. All debugging notes and logs must be authored in English.

---

## 1. Zero-Allocation Hot Path Debugging

The NOSP engine strictly forbids dynamic heap allocations inside `SpatialIndex::Query`, `InstancedRenderer::Draw`, and per-frame update loops.

### Diagnosing Unintended Allocations
- Run tests equipped with the test-only global allocation guard:
  ```cpp
  #include "../NoAllocTestHarness.hpp"   // tests/NoAllocTestHarness.hpp, from tests/<module>/

  NOSP_EXPECT_NO_ALLOC({
      spatialIndex->Query(frustum, visibleIds);
  });
  ```
- If an allocation occurs, check for:
  - Re-allocating `std::vector::push_back` (call `reserve()` during initialization).
  - Implicit temporary container conversions (e.g. passing `std::vector` by value instead of `std::span`).
  - Returning heap containers by value instead of writing into caller-provided out-buffers.
  - Temporary string formatting inside hot loops (use `std::to_chars` with fixed char buffers).

---

## 2. Spatial Parity & Oracle Verification

Every spatial partition backend must return the exact same visible object set as `BruteForceIndex`.

### Debugging Parity Failures
- Run the dedicated parity test runner:
  ```powershell
  ctest --test-dir build -C Release --output-on-failure -R test_baseline_static_partitioner
  ```
- When a parity failure occurs:
  1. Dump the camera pose: `pos[3]`, `rot[4]`, `fov`.
  2. Print the ID sets returned by Oracle vs Test Backend (`BruteForceCount` vs `BackendCount`).
  3. Identify missed or false-positive bounding boxes:
     - Check if the box straddles partition boundaries or octree node boundaries.
     - Check for conservative AABB inflation or floating-point epsilon grazing in `Frustum::Intersects`.

---

## 3. Headless vs Interactive Raylib Execution

Raylib GPU resources require an initialized window context unless using headless CPU paths.

### Headless Debugging (Google Benchmark & CTest)
- When executing in headless CI or benchmark runs, ensure windowing is disabled or hidden:
  ```powershell
  # Run Google Benchmark headless
  .\build\bin\nosp_benchmark.exe --benchmark_format=json
  ```
- All rendering and gizmo classes must guard native Raylib calls:
  ```cpp
  if (!IsWindowReady()) return;
  ```

### Interactive Visual Debugging
- Launch the interactive app (the evaluator demo is `.\build\examples\spatial_indexing\nosp_evaluator_demo.exe`, with its own keys listed in `CMakeLists.txt`):
  ```powershell
  .\build\bin\nosp_app.exe
  ```
  Keys come from `src/render/AppShellState.cpp`:
  - `TAB`: Next backend
  - `H`: Toggle HUD
  - `G`: Toggle gizmos
  - `M`: Animate / manual camera
  - `C`: Camera mode, `V`: next viewpoint, `R`: restart replay / reset camera

---

## 4. RenderDoc GPU Capture Hook

RenderDoc can be triggered programmatically to inspect instanced mesh draws and shader bindings:
- Press `F9` (`CaptureFrame` in `src/render/AppShellState.cpp`) during an active interactive session to capture a single frame.
- Captures are saved to `.ignore/benchmark_results/captures/`.
- Open `.rdc` captures in the RenderDoc desktop application to verify instance buffer layout.

---

## 5. Tracy CPU/GPU Profiling

When built with `NOSP_ENABLE_TRACY=ON`:
- Connect the Tracy Profiler GUI (`tracy.exe`) to `localhost:8086`.
- Inspect isolated zones:
  - `"Partition Query"` (spatial query time)
  - `"Neural Inference"` (ONNX Runtime latency)
  - `"Instance Submission"` (Raylib instancing CPU time)
  - `"Split Rebuild"` (dynamic partition update time)

---

<!-- idea-docs-footer -->
## Ideas & Documentation

**Where the ideas are.** An "idea" is one experimental implementation we are running or building: its playground folder plus the project code that belongs to it (`.agents/AGENTS.md`, "What Idea Means").
- **Start here:** `doc/ideas/README.md` lists every idea with its status, integrity, document, folder and plan.
- **Idea folder and document:** `playground/NN_idea_name/` and its `README.md`, which opens with a generated card: abstract, formal declaration, status, links.
- **Run outputs:** `playground/_output/NN_idea_name/<mode>/`, including `verdict.json`.
- **Plan:** `.ignore/implementation/plan_<feature>.md`.
- **Backlog:** `.ignore/todo/todo.md`, its domain `todo_*.md` file, and `.agents/todo.md`.
- **Abstracts and families:** `doc/ideas/catalog.json`.
- **Binding rules:** `playground/PLAYGROUND_RULES.md`.

**If you plan something, document it in the right path.**
- Write the plan to `.ignore/implementation/plan_<feature>.md` and link it from its backlog entry, as the planning prompt requires.
- For a new idea, also state its declared gate in the plan and add a `**Playground:**` line naming `playground/NN_idea_name/` to the entry. Check `playground/` and the backlog for numbers already claimed by another session.
- Add the idea to `doc/ideas/catalog.json` when its folder is created, not before: the generator and the `ideas_docs_lint` test require a folder for every entry.
- Wire every new idea or variant into the idea graph (`playground/PLAYGROUND_RULES.md` rule 12): a variant names its parent in the first words of its one-line description (`Idea 99 rebuilt so ...`), a root names none; then run `tools/docs/build_idea_lineage.py` and commit `doc/ideas/lineage.json`, `lineage.puml` and `LINEAGE.md` with the idea (`tests/lint/test_idea_lineage.py` checks it).

**If you implement something, check the todo and update the documentation.**
- **Before starting:** read the entry in `.ignore/todo/todo.md`, its domain file and `.agents/todo.md`. Skip anything another session has marked as occupied, and reserve the entry you take.
- **When done:** update the plan status and tick the entries you finished. Add anything you found and did not fix to `.agents/todo.md`.
- **Documentation:** update `doc/ideas/catalog.json` if the idea's purpose, plans or backlog keys changed, and update the hand-written README text outside the card. Then run `tools/training/.venv/Scripts/python.exe -B tools/docs/build_ideas_docs.py`.
- **Never edit by hand:** `doc/ideas/README.md`, the idea cards, and the idea path list in `.agents/AGENTS.md` are generated.

**In this prompt:** use the index to find which idea and flow a problem belongs to. Add any bug you find and do not fix to `.agents/todo.md`.
