# Directive: `examples-category-folders` — build-system half

You are a senior C++20 / CMake build-systems engineer. Your repository is
`C:\Users\silent\Github\NOSP-` on Windows. The shell is Windows PowerShell 5.1
(no `pwsh`), the compiler is MSYS2 UCRT64 g++ at `C:/msys64/ucrt64/bin/c++.exe`,
and the CMake generator is Ninja.

## Your goal

Make every interactive demo an example declared in exactly one place, emitted
into its category folder, covered by a generated manifest, and guarded by a lint
test — i.e. implement the build-system half of the approved plan
`.ignore/implementation/plan_examples_category_folders.md`.

## Read these first, in order

1. `C:\Users\silent\Github\NOSP-\.ignore\implementation\plan_examples_category_folders.md` — the authoritative specification.
2. `C:\Users\silent\Github\NOSP-\cmake\NospExamples.cmake` — **already written and FROZEN**. It defines `nosp_example_category_folder()`, `nosp_add_example()` and the deferred `nosp_write_examples_manifest()` call. Read its header comment; it is your interface contract.
3. `C:\Users\silent\Github\NOSP-\.agents\execute_prompt.md` — the execution protocol and hard architectural invariants.
4. `C:\Users\silent\Github\NOSP-\CMakeLists.txt` — especially the demo block (roughly lines 700–1100), the smoke-test block (`NOSP_DEMO_SMOKE_TESTS`), and the ONNX Runtime DLL copy loop (around line 167).

## Hard constraints

- **NEVER run a mutating git command** (`add`, `commit`, `push`, `checkout`, `branch`, `merge`, `rebase`, `reset`, `stash`, `clean`, `tag`, `pull`). `git status` and `git diff` are allowed and encouraged.
- All comments, documentation and test assertions in **English**.
- Production C++ code may only live in `src/` and `include/nosp/`. You are not adding C++ source files; you are changing the build system and adding a Python lint test.
- **Use only the `build/` directory** for configure/build/test. Do **not** create or touch any other `build*` directory: other agents are configuring and building this same repository concurrently, and a second Ninja process in the same directory corrupts the build tree.
- Other agents are editing other files in this repository at the same time. If a configure fails with an error inside a file you do not own, wait 30 seconds and retry — that is a transient concurrent edit, not your bug.

## What already exists (do not redo it)

`CMakeLists.txt` was already changed to:
- exclude `src/render/example/` from the core-engine glob,
- include `cmake/NospExamples.cmake` right after the ONNX Runtime block,
- glob-include every `cmake/examples/*.cmake` fragment before the link-dependency guard.

**Preserve all three.** Do not remove or relocate them.

## Work items

### 1. Migrate all 17 demo targets to `nosp_add_example`

There are **17** demos, not 16 — the 17th is `nosp_mesh_viewer` (source
`src/render/MeshViewerDemo.cpp`, guarded by `if(NOSP_MESH_ASSET_SOURCES)`), which
was added recently. Migrate every one. Keep each target's existing `SOURCES`,
`LIBS`, `INCLUDE_DIRS` and `SYSTEM_INCLUDE_DIRS` exactly as they are today — for
example `nosp_benchmark_gui_demo` needs `external/Octree/include` as a normal
include dir and `external/sparse_spatial_hash/include` + `external/bvh/src` as
SYSTEM include dirs. Where a target is currently wrapped in
`if(EXISTS "...")`, keep that guard by wrapping the `nosp_add_example(...)` call
in the same condition.

Categories (this is the whole point of the feature — declare each exactly once):

| target | CATEGORY |
|---|---|
| `nosp_orbit_demo` | Camera & Rig |
| `nosp_viewpoint_profiler_demo` | Camera & Rig |
| `nosp_trajectory_smoother_demo` | Camera & Rig |
| `nosp_viewpoint_radar_demo` | Camera & Rig |
| `nosp_evaluator_demo` | Spatial Indexing |
| `nosp_slice_demo` | Spatial Indexing |
| `nosp_oriented_split_demo` | Spatial Indexing |
| `nosp_neural_index_demo` | Spatial Indexing |
| `nosp_tinybvh_demo` | Spatial Indexing |
| `nosp_partition_gizmo_demo` | Render Engine |
| `nosp_telemetry_hud_demo` | Render Engine |
| `nosp_instanced_renderer_demo` | Render Engine |
| `nosp_viewer_presets_demo` | Render Engine |
| `nosp_mesh_viewer` | Render Engine |
| `nosp_neural_runtime_demo` | Neural Runtime |
| `nosp_benchmark_gui_demo` | Benchmark |
| `nosp_headroom_evaluator_demo` | **Training & Evaluation**, with `MOVED_FROM "Benchmark"` |

The `nosp_headroom_evaluator_demo` recategorization is the one move the plan
sanctions: it scores predictions against ground truth, which is evaluation, not
benchmarking. Record it with `MOVED_FROM "Benchmark"` so the manifest carries the
provenance.

For TITLE, SUMMARY and KEYS: **recover the real text from the existing
`scripts/dashboard.html` cards** — each of the 17 cards has a title, a one-line
description and a keyboard legend. Move that text into the arguments verbatim
(adapting only where a card was for a target that no longer matches). Do not
invent new marketing copy and do not drop the keyboard legends. Note that another
agent owns `scripts/dashboard.html`: **read it, do not write it.**

### 2. Delete the hand-maintained smoke list

Remove the `NOSP_DEMO_SMOKE_TESTS` variable and its `foreach` loop
(roughly lines 1033–1067). Smoke registration now happens inside
`nosp_add_example`, so a demo built without the helper is structurally impossible
to smoke and therefore fails the lint. Verify the smoke test count is unchanged
(17).

### 3. Generated `build/examples/README.txt`

`nosp_write_examples_manifest()` writes the manifest but not the README. Add
writing `build/examples/README.txt` — a plain-text table mapping each example's
old flat path (`build/examples/<target>.exe`) to its new category path
(`build/examples/<folder>/<target>.exe`), plus a one-line note that the manifest
is the machine-readable source of truth. Generate it from the same registered
rows (extend `nosp_write_examples_manifest()` in `cmake/NospExamples.cmake` — you
may add to that file, but you may **not** change the signature or the meaning of
any documented public parameter).

### 4. `tests/lint/test_examples_manifest.py` (new)

A Python 3 lint that takes the binary dir and the source dir as arguments
(default `build` and `.`) and asserts, with a clear message per failure:

- `build/examples/examples_manifest.json` exists and parses; `version == 1`; every row has the documented keys.
- every row's executable exists at its `rel_path` under the binary dir.
- **no executable remains in the flat `build/examples/` root.**
- every `nosp_*_demo` / `nosp_ex_*` / `nosp_mesh_viewer` executable produced by the build appears in the manifest (scan the allowed output dirs for executables and compare sets both ways).
- every category folder that holds an executable also holds `onnxruntime.dll` when the manifest declares ONNX Runtime is configured (detect it by the presence of `build/examples/<any folder>/onnxruntime.dll`, or accept an explicit flag).
- `build/examples/README.txt` exists and names every example.
- the manifest is deterministic: re-running configure twice produces byte-identical bytes — implement this by comparing the recorded `build/examples/examples_manifest.json` against a copy made before a reconfigure, and skip cleanly (with a printed SKIP line, not a failure) when the caller has not asked for it.
- the category counts derived from the manifest match what `scripts/dashboard.html` would render: assert that `dashboard.html` contains no hard-coded per-card category literal (i.e. it renders from `/manifest`) and that it fetches `/manifest`. Be honest here — if you cannot verify a claim without a browser, assert the weaker structural property and say so in a comment; do not write a check that always passes.

Register it as a CTest named `examples_manifest_lint` with label `lint`, using
`find_package(Python3 COMPONENTS Interpreter)`. If Python 3 is not found, print a
`message(STATUS ...)` and register nothing rather than failing configuration.
`python` on this machine is Python 3.12.10 and `pytest` is available.

## Verification you must perform and report

1. `cmake -B build -S .` configures with no new warnings and prints the
   `NOSP: examples manifest -> ...` status line.
2. `cmake --build build` builds every target (the 17 demos plus everything else).
3. `ctest --test-dir build --output-on-failure` — **all tests pass**, including
   all 17 `smoke_*` tests. The baseline before your change was 60/60 passing.
4. Run the lint: `ctest --test-dir build -R examples_manifest_lint --output-on-failure`.
5. `Get-ChildItem build\examples` shows **only** the 7 category folders, the
   manifest and `README.txt` — no stray `.exe` in the root.
6. Prove the closed-category table works: temporarily pass a bogus CATEGORY in a
   scratch copy, confirm CMake fails with the FATAL_ERROR naming it, then revert.
   Report the exact message.
7. Prove determinism: hash `build/examples/examples_manifest.json`, re-run
   `cmake -B build -S .`, hash again, and report both hashes.
8. `git diff --stat` to show the shape of your change.

## Reporting

Finish with a summary that begins with the line
`AGENT RESULT: agent_categories` and then, for each of the 8 verification steps
above, the command you ran and its observed result. If any step failed and you
could not fix it, say exactly which step, the error text, and what you tried —
an honest blocker is far more useful than a claim of success.
