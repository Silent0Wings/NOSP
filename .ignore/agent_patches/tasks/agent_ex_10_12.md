# Directive: pipeline-stage examples E10–E12

You are a senior C++20 / Raylib engineer. Your repository is
`C:\Users\silent\Github\NOSP-` on Windows. The shell is Windows PowerShell 5.1
(no `pwsh`); the compiler is MSYS2 UCRT64 g++ at `C:/msys64/ucrt64/bin/c++.exe`;
the CMake generator is Ninja.

## Your goal

Build pipeline-stage examples **E10, E11 and E12** — the last three stages of the
pipeline — as delay-stepped, self-verifying architectural snapshots, per
`.ignore/implementation/plan_pipeline_stage_examples.md`, on top of the shared
framework from `.ignore/implementation/plan_example_step_player_framework.md`.

Each of these three depends on a feature that has **not landed**. That is expected
and planned for. The plan is explicit about what to do: **show an
"unavailable: <entry>" panel naming the blocking backlog entry, and never a
stand-in.** An honest "this part is not built yet, here is the entry that owns it"
is a correct, finished deliverable; a fabricated curve or a synthetic scene is a
defect that will fail the `placeholder-elimination-guard` lint.

Your examples are still real examples even so: they must run, step with a delay,
narrate what is genuinely available, verify what is genuinely checkable, and be
honest about the rest.

## Read these first, in order

1. `C:\Users\silent\Github\NOSP-\.ignore\implementation\plan_pipeline_stage_examples.md` — your rows are E10, E11, E12 in section 1.2. **Section 1.3 and section 3 list exactly which dependencies are missing.**
2. The framework headers `C:\Users\silent\Github\NOSP-\include\nosp\render\example\*.hpp` and the worked model `src/render/example/FrameworkSelftestExample.cpp`. **Read them; they are your API.**
3. `C:\Users\silent\Github\NOSP-\cmake\NospExamples.cmake` (frozen helper) and `cmake/examples/10_example_framework.cmake` (CMake shape to copy).
4. The real modules that *do* exist and that you must drive where possible:
   - `include/nosp/neural/DynamicPartitionController.hpp` — the runtime refit-gate / stabilizer / rebuild loop (E10).
   - `include/nosp/spatial/NOSPNeuralIndex.hpp` and `include/nosp/spatial/BruteForceIndex.hpp` — the neural index and the oracle (E11). Note `NOSPNeuralIndex` currently falls back to a dominant-axis heuristic; `neural-index-real-predictor` is the entry that will make it require a real predictor.
   - `include/nosp/render/InstancedRenderer.hpp`, `include/nosp/spatial/UniformGridIndex.hpp`, `OctreeIndex.hpp`, `BVHIndex.hpp` — the backends E12 will compare.
5. **Verify every backlog slug you cite.** Search `.ignore/todo/todo*.md` for the exact entry name before printing it in an "unavailable" panel. If the real entry is named differently from the plan's shorthand, use the real name and say so in your report.

## Hard constraints

- **NEVER run a mutating git command** (`add`, `commit`, `push`, `checkout`, `branch`, `merge`, `rebase`, `reset`, `stash`, `clean`, `tag`, `pull`). `git status` / `git diff` are fine.
- All code comments, docs and test assertions in **English**.
- Production C++ only in `include/nosp/` and `src/`, namespace `nosp::render::example`.
- **Build only in `build-f/`**: `cmake -B build-f -S . -DNOSP_BUILD_BENCHMARKS=OFF`. Do **not** touch any other `build*` directory — other agents own those.
- If a configure fails inside a file you do not own, wait 30 seconds and retry.
- **No synthetic scenes, no synthetic data, no placeholders** — not even "temporarily". The bunny comes from `MeshAsset::LoadBunnyMesh()` or an explicit `--mesh`; a missing mesh is exit 2.
- **Never re-implement production logic.**
- **Zero heap allocation per frame after warm-up.**

## Exclusive file ownership

Create and edit **only**:

- `src/examples/neural_runtime/InferenceRebuildExample.cpp`
- `src/examples/spatial_indexing/InstanceCullingExample.cpp`
- `src/examples/benchmark/CompareBackendsExample.cpp`
- `include/nosp/render/example/models/InferenceRebuildModel.hpp`
- `include/nosp/render/example/models/InstanceCullingModel.hpp`
- `include/nosp/render/example/models/CompareBackendsModel.hpp`
- `src/render/example/models/InferenceRebuildModel.cpp`
- `src/render/example/models/InstanceCullingModel.cpp`
- `src/render/example/models/CompareBackendsModel.cpp`
- `tests/render/examples/test_inference_rebuild_model.cpp`
- `tests/render/examples/test_instance_culling_model.cpp`
- `tests/render/examples/test_compare_backends_model.cpp`
- `cmake/examples/23_e10_e12.cmake`

Do **not** edit `CMakeLists.txt`, `cmake/NospExamples.cmake`, the framework
sources, `scripts/*`, or any other `cmake/examples/*.cmake`.

## The three examples

### E10 — `nosp_ex_inference_rebuild`, category `Neural Runtime`, ORDER `1000`, EXAMPLE_ID `E10`

This **absorbs the planned `runtime-inference-replay-runner --visual` entry** —
same example.

Pipeline piece: the runtime loop. Step level: per frame of a scripted camera path
(static, slow orbit, fast orbit, jitter, revisit, teleport).

What the user sees at each step: the refit-gate decision, cache hit/miss, the ONNX
outputs (axis logits, offset, depth), the stabilizer's accept/reject, the rebuild,
and the tree-versus-SAH cost on the same rays.

**Reality:** `assets/neural/` contains only `nosp_model2_lut.onnx` and its int8
variants — there is no `nosp_model1_general.onnx`, so the bound Model 1 needed for
a genuine inference replay has not landed. Therefore:
- the inference-dependent parts must show an **"unavailable: <real entry>"** panel naming the owning backlog entry (the plan names `runtime-inference-replay-runner` and a bound Model 1 ONNX);
- the parts that need no model — the scripted camera-path state machine, the gate ordering, cache bookkeeping — should still run and step, because they are real code paths you can exercise;
- **do not** synthesize model outputs to fill the panels.

Live invariants (only those genuinely checkable today):
- the scripted path advances deterministically and is reproducible from the seed;
- a static path performs exactly one inference request when the gate is exercised;
- the gating order is fixed (verify the real order in `DynamicPartitionController`).

### E11 — `nosp_ex_instance_culling`, category `Spatial Indexing`, ORDER `1100`, EXAMPLE_ID `E11`

Pipeline piece: the runtime workload — frustum culling of bunny instances.
Step levels: per frame, then per sub-volume test.

What the user sees: the frustum, the sub-volume AABB tests, culled versus visible
instances, and the counts.

**Reality:** this needs `neural-index-real-predictor` and `test-scene-generator`
(multi-instance deterministic scenes), neither of which has landed. Show
**"unavailable: <real entry>"** for the missing pieces.

Live invariant that IS checkable and that the plan demands (HTP `e11` parity): the
visible set equals `BruteForceIndex`'s for every predictor backend you can
actually run. Make that a real, running check with the real oracle — this is the
one hard, honest verification available to this example, so it must genuinely work.

### E12 — `nosp_ex_compare_backends`, category `Benchmark`, ORDER `1200`, EXAMPLE_ID `E12`

Pipeline piece: the final comparison. Step level: per scenario, then per backend.

What the user sees: the same views/paths pushed through every backend, with cost
and latency bars and parity results.

**Reality:** the full `comparison-harness` has not landed, so the scenario
catalogue it would provide is missing. Show **"unavailable: comparison-harness"**
for the scenario-driven parts.

The invariant that IS checkable: **every backend must see the identical view set**
and must agree with the oracle (**oracle parity**, the repo's hard architectural
rule). Drive the backends that exist — `BruteForceIndex`, `UniformGridIndex`,
`OctreeIndex`, `BVHIndex` — over a shared view set and report parity as a real
checked result.

## Registration

Register all three in `cmake/examples/23_e10_e12.cmake` via the frozen
`nosp_add_example()`, with category, `ORDER` 1000/1100/1200, `EXAMPLE_ID`
E10/E11/E12, `VERIFY`, and explicit `LIBS` (including `nosp_example_framework raylib`
and the real modules, plus the SYSTEM include dirs for `sparse_spatial_hash` and
`bvh` if you link `UniformGridIndex` / `BVHIndex`). Register CTest entries named
`inference_rebuild_model`, `instance_culling_model` and `compare_backends_model`.

**A caution about `--verify`:** if your model's step count is large, keep `verify`
bounded so it finishes well inside the 900-second CTest timeout. If a full sweep is
not feasible, verify a deterministic representative sweep and say so in the output
and in your report.

## Verification you must perform and report

1. `cmake -B build-f -S . -DNOSP_BUILD_BENCHMARKS=OFF` configures cleanly; your fragment is picked up with no edit to `CMakeLists.txt`.
2. Builds with **zero new warnings**.
3. `ctest --test-dir build-f -R "inference_rebuild_model|instance_culling_model|compare_backends_model" --output-on-failure` — all pass.
4. `ctest --test-dir build-f -R "smoke_nosp_ex_|verify_nosp_ex_" --output-on-failure` — all six pass.
5. Run each example's `--verify` from the repository root; paste the tail of each table.
6. For **every** "unavailable" panel you render, list the exact backlog slug you display and the file/line in `.ignore/todo/todo*.md` where you confirmed that entry exists.
7. **E11**: report the oracle-parity result (which backends, how many views, how many mismatches — must be 0).
8. **E12**: report the identical-view-set check and the per-backend parity result.
9. Prove honesty explicitly: state that each unavailable panel draws **no** substitute content, and describe how you verified that (e.g. the code path that renders the panel and returns before any family scene draw).
10. Paste the `examples` rows your three examples add to `build-f/examples/examples_manifest.json`.

## Reporting

Finish with a summary beginning with the line `AGENT RESULT: agent_ex_10_12`, then
for each verification step the exact command and observed result. Name every step
that failed, paste the error, and say what you tried. **For this directive in
particular, a precise account of what is genuinely unavailable is the deliverable,
not a failure** — do not manufacture a pass. Also list your final model class names
and CMake target names.
