# Task Directive: `hierarchical-footprint-threshold-tuning` (NOSP repository)

## Goal
Implement and close the backlog entry `hierarchical-footprint-threshold-tuning` in this repository
(`C:\Users\silent\Github\NOSP-`, a C++20 / Raylib engine). Work strictly within this directory — never
assume a different workspace path.

## Read first (all paths relative to the repository root)
1. `.agents/execute_prompt.md` — the execution protocol and hard architectural invariants you MUST
   follow: NO mutating git commands (only `git status` / `git diff` inspection); English-only
   comments/tests/docs; C++20; `nosp::*` namespaces; zero heap allocation in query/render loops;
   strict RAII. At the very end run `scripts\play_sound.bat 1`.
2. `.ignore/implementation/plan_hierarchical_footprint_threshold_tuning.md` — the APPROVED plan.
   Follow its Stage 1–3 items exactly. Set its status to `🔵 In Progress` when you start and
   `🟢 Completed` when verified.
3. The backlog entry: in `.ignore/todo/todo.md` search for `hierarchical-footprint-threshold-tuning`
   (around line 492) and its mirror in `.ignore/todo/todo_spatial_splitting.md`.
4. `include/nosp/spatial/HierarchicalLabeler.hpp` — `HierarchicalLabelerConfig::footprintSmallMax =
   0.06f` and `footprintMediumMax = 0.30f` (the two unvalidated depth-clamp defaults) plus the
   `ClampDepth` contract.
5. `tests/spatial/test_hierarchical_labeler.cpp` — the suite to extend (`CfgForcingDepth` currently
   forces every band synthetically; `TestClampDepth` asserts the current default boundaries;
   `MakeGrid(camera, 64)` produces the 64×64 = 4096-ray grid).
6. `tests/spatial/test_bunny_view_depth_headroom.cpp` — the proven pattern to COPY: headless bunny
   loading via `nosp/render/MeshAsset.hpp` (`kBunnyAssetRelativePath`, `ParseObjMesh`, no
   `InitWindow`) and the deterministic 48-pose orbit (equatorial/helical/polar × 16 in
   `GeneratePoses`), each pose looking at the AABB center.
7. `CMakeLists.txt` lines ~481–498 — the `nosp_hierarchical_label_tests` target. It does NOT compile
   `src/render/MeshAsset.cpp` today; the headroom target does. Add it, EXISTS-guarded like the
   headroom block.

## What to implement (per the plan)

### Stage 1 — `measure-orbit-footprints`
- Wire `src/render/MeshAsset.cpp` into `nosp_hierarchical_label_tests` in `CMakeLists.txt`.
- Add `MeasureOrbitFootprints()` to `tests/spatial/test_hierarchical_labeler.cpp`:
  - Load `external/3d/bunny.obj.txt` with the same path candidates and actionable missing-asset
    failure message as the headroom suite; if the asset is absent, fail with an actionable message
    (never skip silently).
  - Enumerate the 48-pose orbit (3 families × 16, same construction as the headroom `GeneratePoses`;
    duplicate it locally — do NOT link another suite).
  - Label every pose with the DEFAULT config through
    `HierarchicalLabeler::LabelViewpointWithCachedRays` on a 64×64 grid (`MakeGrid(camera, 64)`),
    recording `(footprint, appliedDepth)` per pose.
  - Print the distribution: min / median / max footprint, per-band counts under the current
    0.06 / 0.30 defaults, and per-pose rows.
  - `CHECK` every footprint in [0,1] and every `appliedDepth` in [1,3].
  - Same mesh + poses + grid ⇒ byte-identical printed distribution across reruns (determinism
    contract of the cached-ray path).
  - No windowing: `ParseObjMesh` needs no `InitWindow`; keep the test headless.

### Stage 2 — `band-calibration`
- Classify the measured distribution against the resolved spec mapping
  (`.ignore/todo/ambiguity/ambiguity_hierarchical_recursion.md`: small/distant → D=1,
  large/near → D=3):
  - Branch A (intent unmet): retune `footprintSmallMax` / `footprintMediumMax` defaults in
    `HierarchicalLabeler.hpp` so near poses land in D=3 and far poses in D=1; rewrite the config
    comment to cite the measured distribution as rationale.
  - Branch B (intent met): keep the defaults and record the measured distribution as the documented
    justification in the comment.
- Update `TestClampDepth`'s boundary assertions to the final chosen values (both branches: the
  comment in the hpp must state the exact numbers the test asserts).
- Scope limit: only the two default values, their documentation, the tests, and the one CMakeLists
  line. Do NOT change `ClampDepth` semantics, the exporter, dataset formats, or the flat pipeline.
- Honest acceptance: if a band cannot be populated by real poses, document precisely why — never
  fake it with synthetic poses.

### Stage 3 — Verification (run from the repository root)
```
cmake -B build -S . -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release -R hierarchical_labeler --output-on-failure
```
- Build at least the `nosp_hierarchical_label_tests` target (full build preferred).
- The suite must be green including ALL pre-existing ~4305 structural/determinism checks plus the
  new measurement case.
- Run the suite TWICE; the printed distribution must be identical between runs.
- Re-confirm the ClampDepth guard checks stay green: monotonicity, [1,3] range clamp,
  NaN/degenerate footprints, inverted-config sanity.
- Never weaken, delete, or skip a pre-existing test to make the suite green.

## Backlog & plan synchronization (after green verification)
- In `.ignore/todo/todo.md`: mark the sub-task boxes `measure-orbit-footprints` and
  `band-calibration` `- [x]` and the entry box `- [x]`; add a Status note containing the measured
  numbers (min/median/max, per-band counts, 48 poses, rayGrid=64), which branch (A or B) was taken
  and why, and the final threshold values.
- Mirror the same check-off in `.ignore/todo/todo_spatial_splitting.md`.
- Check off the plan's items and set the plan status to `🟢 Completed`.

## Completion signal
At the very end run `scripts\play_sound.bat 1`.

## Boundaries
- NEVER run mutating git commands (add, commit, push, checkout, branch, merge, rebase, reset,
  stash, clean, tag, pull). Inspection (`git status`, `git diff`) is allowed.
- Edit only: `include/nosp/`, `src/`, `tests/`, `CMakeLists.txt`,
  `.ignore/implementation/plan_hierarchical_footprint_threshold_tuning.md`,
  `.ignore/todo/todo.md`, `.ignore/todo/todo_spatial_splitting.md`.
- Author all comments, docs, test assertions and logs in English only.

## Collision protocol (other agents are editing this repository concurrently)
If an edit fails because the file changed underneath you, or the content you re-read differs from
what you last saw: PAUSE briefly, re-read the whole relevant file, confirm your intended change
still aligns with the current content, and CONTINUE. Do not stop just because something was
edited; never overwrite another agent's unrelated changes — apply your delta to the fresh content.

## Reporting
Finish with a self-contained summary containing:
1. The full measured 48-pose distribution numbers.
2. Branch taken (A or B) with rationale and the final threshold values.
3. Exact build/ctest commands run and their results, including both determinism runs.
4. Every file changed, each with a one-line description.
5. The backlog/plan sync actions taken.
If a partial finding changes what the orchestrator should do next (bunny asset missing, broken
build, irreconcilable file collision), say so explicitly in the summary with the exact blocker.
