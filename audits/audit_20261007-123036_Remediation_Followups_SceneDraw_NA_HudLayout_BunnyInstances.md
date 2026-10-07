# Audit: 2026-10-07 remediation follow-ups (SceneDraw migration, n/a invariants, HUD layout, bunny-instance demo, closure gate)

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**
>   - *Action*: Task is fully complete and verified. **Do not modify audited code.** Proceed to the next task in the roadmap.
> - **Case 2: Verdict GOOD (Minor / Optional Improvements)**
>   - *Action*: Core code is safe and operational. Review non-blocking suggestions in *Needs Work* or *Out of Scope* only if user requests polish.
> - **Case 3: Verdict MEDIUM / NEEDS WORK (Gaps or Bugs Present)**
>   - *Action*: Functional gaps or bugs exist. Execute the numbered steps in **Prioritized Action List** in order, re-run tests, and update the audit.
> - **Case 4: Verdict BAD (Broken or Misaligned Implementation)**
>   - *Action*: Implementation contradicts spec or has critical flaws. **Halt dependent work.** Resolve critical items in **Prioritized Action List** immediately.
> - **Case 5: Verification Blocked / Incomplete (Environment / Tool Limit)**
>   - *Action*: Static read complete but runtime unverified. Inspect **Assumptions & Limits**, resolve build/test environment, execute verification, and re-audit.

- **Date:** 2026-10-07 12:30:36 (audit start, local clock); report written at 12:42.
- **Scope:** the uncommitted working tree on HEAD `6fc4818`, covering what an orchestrator and four sub-agents produced:
  - **`agent_scenedraw_migration`:** SceneDraw / SceneDrawMath and 12 `*Demo.cpp`;
  - **`agent_invariant_na`:** InvariantPanel, ExampleShell, 6 models and their tests;
  - **`agent_hud_layout`:** HudLayout, OverlayLayout, StepModel, ExampleShell and 12 example views;
  - **`agent_bunny_instances`:** SceneGenerator, NeuralIndexDemoScene, NOSPNeuralIndexDemo and tests;
  - **bookkeeping:** `.ignore/todo/*.md`, the four plan status lines, and evidence under `.ignore/benchmark_results/`;
  - **by-products:** `build-*` trees, root logs, `.ignore/agent_patches/**`.
- **Target/Oracle:**
  - `.ignore/implementation/plan_demo_scenedraw_helper_migration.md` (P1), `plan_invariant_not_applicable_status.md` (P2), `plan_example_hud_overlay_layout.md` (P3), `plan_neural_index_demo_bunny_instances.md` (P4), `plan_section_i_examples_closure_gate.md` (P5);
  - the matching todo.md entries (HTP rows, Done-when);
  - the user's standing rule: "never guess, test; claims only at measured scope".
- **Method:**
  - read the four agent reports (UTF-16 logs, converted);
  - targeted reads of every changed core file, plus the diffs of TrainingReplayModel, InvariantPanel and SceneDrawMath;
  - a full Release `cmake --build build` → **exit 0, 0 warnings**;
  - full `ctest -j 8` three times: 115/115, then 114/115, then 114/115 (timing flakes, see W7). The first, mixed run is excluded, see Limits;
  - **independent pixel diff** of the parity PNGs (Pillow);
  - **visual inspection** of 7 regenerated snapshots (E02, E04, E07, E08, E09, E10, E12);
  - the missing-mesh run of `nosp_neural_index_demo`;
  - reproduction of the `nosp_app` link failure in `build-h`.
- **Overall verdict:** **MEDIUM**
- **Alignment score:** **72.9 %** (21 met, 9 partial, 5 missed of 35): (21 + 0.5 × 9) / 35.

## Summary
- **What works:** the code largely does what the four plans asked and the integrated tree is healthy: a Release build with 0 warnings, and 115 registered tests, all passing in a clean run.
- **Per plan:**
  - **SceneDraw hoist:** correct, and pinned by a real legacy oracle (627,200 cases through the production functions).
  - **Pixel parity:** **better than the agent reported**. All 12 demos match on geometry, and the only differences are inside live timing-text boxes.
  - **Tri-state invariants:** solid, with the vacuity rule tested both ways.
  - **HUD layout:** fixed the two collisions it was opened for.
  - **Bunny-instance demo:** delivers set-exact oracle parity and exits 2 when the mesh is missing (verified).
- **Main problems:**
  - **Wrong evidence:** the parity report gives wrong pixel counts and invents a root cause ("Raylib's lit shader"; no demo loads a shader).
  - **Lost coverage:** the n/a agent **deleted E09's honest-absence checks** while silencing a vacuous registration.
  - **Untested drawing:** the HUD collision test checks a **parallel copy** of each view's geometry, not what is drawn, and a real text overflow in E09 slipped past it.
  - **Unfinished plan item:** panel text fitting was not implemented.
  - **Premature ticks:** the four entries were ticked while every sub-task box is open and no dated Result/Evidence was recorded. The HUD entry was ticked against its own Done-when.
  - **Hygiene:** about 2.0 GB of new build trees, root logs, debug PNGs and re-created probe files.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | Pure `ApplyOrbitInput` + `OrbitInputProfile`, `kLegacyDemoProfile`/`kExampleProfile` | P1 S1.1 (explicit) | MET | `SceneDrawMath.hpp:196-253`, `SceneDrawMath.cpp` ApplyOrbitInput | `yawSign` added; example profile reproduces the old `yaw -= dx·rpp` |
| R2 | Camera3D bridge `OrbitStateFromCamera` + profile-aware `HandleMouseOrbit` | P1 S1.2 | MET | `SceneDraw.cpp:135-171` | Re-derives state every call (no desync), as planned |
| R3 | Drifted overloads: fill+edge plane quad, OrbitPose frustum, `ToPlane3` | P1 S1.3 | MET | `SceneDraw.hpp:48,154,165`; used at `NeuralRuntimeDemo.cpp:337,341`, `OrbitRigDemo.cpp:165` | |
| R4 | `--smoke-shot` baseline captured **before** migration | P1 S1.4 | PARTIAL | 12 demos parse `--smoke-shot` | Timing-text freezes were added after the baseline, so 3 pairs can never match; capture order unverifiable (no history) |
| R5 | 12 demos migrated; 0 private helper definitions | P1 S2.2, Done-when | MET | plan grep → no output; `demo_helper_duplication` passes | ViewerPresets keeps a private camera writer outside the lint's name list (M1) |
| R6 | `ModelHandle`, no `UnloadModel` in migrated demos | P1 Golden Rule 4 | MET | `grep UnloadModel` → only MeshViewer and ViewpointRadar (not in scope) | Verified |
| R7 | Legacy-parity grid ≤1e-5·r; round-trip 10,000 cameras ≤1e-6·r | P1 S3.1-2 | MET | `test_scene_draw_math.cpp:384-565` | Oracle is the verbatim legacy code; per-camera relative check is correct (5.7e-5 absolute at r ≤ 100) |
| R8 | Pixel parity 12/12, or each diff root-caused | P1 S3.3 | PARTIAL | `demo_scenedraw_parity.md:39-63` | Real result is 12/12 outside timing text, but the stated counts and cause are wrong (B3) |
| R9 | Duplication lint + seeded violation | P1 S3.4 | MET | `tests/lint/test_demo_helper_duplication.py:30-48`; CTests `demo_helper_duplication(_selftest)` | |
| R10 | `NOSP_EXPECT_NO_ALLOC` around `ApplyOrbitInput` (×300) | P1 S3.5 | MISSED | no use in `tests/` (`grep ApplyOrbitInput tests/` → only the parity test) | W5 |
| R11 | Smoke shots byte-identical across two runs (D row) | P1 HTP D | PARTIAL | `new/*_r1.png == *_r2.png` for 4 demos | 4 of 12 checked |
| R12 | Evidence artifact `demo_scenedraw_parity.md` | P1 HTP E | PARTIAL | file exists | Content inaccurate (B3) |
| R13 | Tri-state `CheckStatus`, `ok()`, counters, empty reason → Fail | P2 S1.1-2 | MET | `InvariantPanel.hpp:53-58`, `InvariantPanel.cpp` counters | |
| R14 | Vacuous-pass inventory recorded before editing | P2 S2.1 | PARTIAL | table only in the agent log | Not in the plan Evidence or todo entry (W3) |
| R15 | Every vacuous pass → `NotApplicable` | P2 S2.2 | MET | 12 sites across E02/E03/E06/E08/E09/E10 | Reaches beyond the regex lower bound, as intended |
| R16 | `--verify` P/F/A; vacuity FAIL (all levels) / WARN (single) | P2 S2.3 | MET | `ExampleShell.cpp:355-436`; `test_invariant_panel.cpp:157-475` | Tested both directions |
| R17 | Panel `[n/a]` row + header counts | P2 S2.5 | MET | `InvariantPanel.cpp` diff; seen in the E02/E08 snapshots | |
| R18 | Snapshot JSON `"status"`, regenerated | P2 S2.6 | MET | `e02_fibonacci_orbit_step33.json` (6 `"status"` keys) | |
| R19 | P/F/A pinned for **every** example; E02 = 115 | P2 S3.3 | PARTIAL | `test_fibonacci_orbit_model.cpp:311-314` | Pinned for 4 of 13 (W4) |
| R20 | Vacuity trips handled by fixing the fixture or removing with justification, without losing real checks | P2 S3.4 | PARTIAL | `TrainingReplayModel.cpp:1027-1068` | Honest-absence checks deleted (B2) |
| R21 | Pure `ComputeHudLayout` reproducing the 1280×720 literals | P3 S1.1, S2.1 | MET | `HudLayout.cpp:57`; `hud_layout` 3457 checks | |
| R22 | Views declare overlays through a pure function **that matches what they draw** | P3 S1.2, Rule 2 | PARTIAL | `OverlayLayout.hpp:85-110` vs `FibonacciOrbitExample.cpp:188-231` | Parallel copy; already drifts (W1) |
| R23 | No literal HUD screen coordinates in `src/examples/**` | P3 Done-when | MET | plan grep → no output | |
| R24 | Font-width calibration + `FitText` | P3 S1.3-4 | MET | `font_calibration` passes; `FitText` used e.g. `FibonacciOrbitExample.cpp:228` | |
| R25 | Panel text fitting: ellipsis or 2-line wrap, "+N more" | P3 S2.4 | MISSED | `NarrationPanel.cpp` unchanged; clipped text in E02/E04/E10 snapshots | W2 |
| R26 | Collision grid incl. the seeded old E02 box | P3 S3.1-2 | MET | `example_overlay_layout` (1049 checks) passes | Does not cover text-vs-box overflow (B1) |
| R27 | Snapshots regenerated **and viewed**; `LAYOUT_REVIEW.md` | P3 S3.4 | PARTIAL | `LAYOUT_REVIEW.md` exists | Agent could not view images; E09 overflow is visible (B1) |
| R28 | `test-scene-generator` (dependency of P4) | P4 §3 | MET | `SceneGenerator.hpp/.cpp`; `scene_generator` passes | Its own todo entry was not updated (W3) |
| R29 | Demo on bunny instances; `BuildSyntheticScene` gone; honest HUD; exit 2 on missing mesh | P4 S2.1-4 | MET | `grep BuildSyntheticScene src/` → none; missing-mesh run **exit 2** (Verified) | |
| R30 | Set-exact parity 2 sizes × 64 frusta × 2 modes; crafted `CompareVisibleSets` cases | P4 S3.1-2 | MET | `neural_index_demo_scene` passes | |
| R31 | Evidence artifact with measured frame times at 1k/10k | P4 HTP E, Risk 1 | MISSED | no `neural_index_demo_bunny_instances.md` | W6 |
| R32 | P5 left open with blockers named | P5 | MET | todo.md entry still `[ ]` | |
| R33 | Ticks only with fresh dated evidence; sub-tasks ticked; Done-when met | P5 Rule 1, entries' Done-when | MISSED | parents `[x]`, all sub-tasks `[ ]`, no Result blocks | W3 |
| R34 | Full suite green on the integrated tree | inferred | MET | this audit: build exit 0, 115/115 clean | Orchestrator ran only 9 of 115 |
| R35 | No new repository debris | inferred (prior audit M3/M4) | MISSED | see M2 | |

## Findings

### Bugs
#### B1 [Medium] E09 "unavailable" text overflows its box into the invariant column — `src/examples/training_evaluation/TrainingReplayExample.cpp` (unavailable panel), `include/nosp/render/example/OverlayLayout.hpp:246-272` — Verified
- **What:**
  - In `.ignore/benchmark_results/example_snapshots/E09_nosp_ex_training_replay/training_replay_step2.png`, the red "unavailable: no held-out predictions for this run" line runs past its box (box ends at x≈930) and is cut by the invariant column at x≈940.
  - The second line ("…no exported CSV names the run's checkpoint") shows through under the invariant panel.
- **Trigger/Impact:**
  - Any run without held-out predictions, which includes the CTest bound fixture.
  - The `example_overlay_layout` test passes because it checks the box rectangle, not the text extent.
  - It also checks a separate copy of the geometry (W1), so "0 intersections" does not describe the drawn frame.
- **Fix:** draw the text through `FitText(text, size, box.w - 16, buf)`, or wrap it to the box. Include each text rect (via `TextWidthUpperBound`) in `TrainingReplayOverlayRects`, so the test checks the text, not just its container.

#### B2 [Medium] E09's honest-absence checks were deleted along with the vacuous registration — `src/render/example/models/TrainingReplayModel.cpp:1027-1068` — Verified (diff against HEAD)
- **What:** HEAD's `e09_held_out_state_is_honest` had a `!heldOutAvailable_` branch with three **genuine** checks:
  - `heldOut_` is empty;
  - the held-out level is exactly 1 step;
  - the reason names the missing file.

  The agent now registers the invariant only `if (heldOutAvailable_)`, so on every run without predictions, including the CTest fixture, none of these is checked any more.
- **Trigger/Impact:**
  - A regression that loads stray held-out rows, or that changes the unavailable step count or reason, now passes `verify_nosp_ex_training_replay`.
  - Inconsistent with the agent's own rule, which kept other "honest-absence" checks as genuine (CandidateSweep, SplitGallery and others, per its report).
- **Fix:** keep the conditional registration for the populated check, and add an always-registered invariant for the empty case:
  ```cpp
  if (!heldOutAvailable_) {
      reg.Add("e09_held_out_absence_is_honest", [this]() -> CheckResult {
          if (!heldOut_.empty()) return CheckResult::Fail("no prediction file matched yet held-out views are loaded");
          if (StepCount(kLevelPerHeldOutView) != 1) return CheckResult::Fail("the unavailable held-out state must be exactly one step");
          if (HeldOutUnavailableReason() != kHeldOutUnavailable) return CheckResult::Fail("unavailable state does not name the missing file: " + HeldOutUnavailableReason());
          return CheckResult::Pass(std::string("held-out absent and reported: ") + kHeldOutUnavailable);
      });
  }
  ```
  It applies on every step, so the vacuity rule is not tripped.

#### B3 [Medium] The pixel-parity evidence states wrong numbers and an invented root cause — `.ignore/benchmark_results/demo_scenedraw_parity.md:39-63`, comment at `src/render/ViewerPresetsDemo.cpp:112-117` — Verified
- **What:**
  - **Reported:** neuralruntime 472,500 px, instancedrenderer 591,369 px, tinybvh 69,665 px, plus "a numerical sensitivity of Raylib's default lit shader … over the lit geometry".
  - **Measured** in this audit (Pillow, RGB difference of `base/` vs `new/`):

    | Demo | Differing px | Diff bounding box | Content of that box |
    |---|---|---|---|
    | neuralruntime | **222** | (552,58)-(592,69) | the "infer" text |
    | instancedrenderer | **373** | (128,146)-(206,158) | the "CPU submit" text |
    | tinybvh | **460** | (1180,12)-(1258,26) | the FPS counter |

  - Geometry is identical in all three.
  - No demo loads a shader (`grep LoadShader|SHADER_LOC src/*/*Demo.cpp` → none), and the default Raylib shader is unlit.
- **Trigger/Impact:**
  - The evidence file and the orchestrator's summary misstate the result in the pessimistic direction. The cause they give does not exist, and the same myth was written into a code comment.
  - This is exactly the "claim without measurement" the user's rule forbids.
- **Fix:**
  - Replace the table with the measured counts and boxes, and state "12/12 identical outside live timing text".
  - Delete both "lit shader" explanations.
  - Optionally re-capture the 3 baselines with the freeze applied, to reach byte-identical results.

#### B4 [Low] E12 backend table draws the bars over the "mismatches" digits — `src/examples/benchmark/CompareBackendsExample.cpp:179-189` — Verified (visual, `compare_backends_step25.png`)
- **What:** the rows are drawn as one formatted text line (`:179`) and the bars at `left + 200 / left + 300` (`:184`, `:189`). The bars start inside the "mismatches" column, so the `0` digits are painted over. This layout was introduced in this change (absent at HEAD).
- **Fix:** derive the bar x positions from `TextWidthUpperBound` of the preceding columns, or draw the numbers after the bars, to the right of each bar.

### Needs Work
#### W1 [Medium] Overlay rects are a parallel copy of the drawing code — `include/nosp/render/example/OverlayLayout.hpp:85-110` vs `src/examples/camera_rig/FibonacciOrbitExample.cpp:188-231`
- **Gap:**
  - No view draws from its `*OverlayRects` output: each of the 12 calls the function only inside `OverlayRects()`.
  - The geometry already disagrees. For the E02 tour inset, the test uses an 8-px-inset scene, y + 84 within it (= raw + 92), height 236 and a clamp. The drawing uses the raw `sceneRect`, y + 84, height 236.25 and no clamp.
  - The agent's claim "the exact geometry the views draw and the test checks" is false.
- **Work required:**
  1. Make each view's `Draw` call its `*OverlayRects` into a fixed `std::array<NamedRect, N>` and draw every overlay at the returned rect, looked up by name.
  2. Add text rects (B1).
  3. Re-run `example_overlay_layout` and re-view the snapshots.

#### W2 [Medium] Panel text fitting not implemented — `src/render/example/NarrationPanel.cpp` (unchanged), `src/render/example/InvariantPanel.cpp` (rows)
- **Gap:** P3 Stage 2 Item 4 / sub-task `panel-text-fitting`. Narration and invariant lines are still cut mid-glyph by the scissor, for example:
  - E02: "bit-identica", "multi-distance-or";
  - E04: "guard rejec", "only the 15";
  - E10: several narration lines.

  P3's Done-when "no text is cut mid-glyph" is unmet.
- **Work required:**
  1. `FitText` every narration value to the column width.
  2. Wrap invariant details to at most 2 lines, with the row height following.
  3. Draw "+N more" when rows overflow.
  4. Re-snapshot and view the images.

#### W3 [Medium] Backlog ticked without evidence, sub-tasks, or a met Done-when — `.ignore/todo/todo.md` (follow-ups block), `.ignore/todo/todo_raylib_integration.md`
- **Gap:**
  - The four parents are `[x]` while every one of their sub-task boxes is `[ ]`, and there is no dated Result/Evidence line (the project convention and P5 Rule 1).
  - `example-hud-overlay-layout` is ticked although its Done-when (no mid-glyph cuts; snapshots reviewed) is unmet.
  - `test-scene-generator` was implemented but its entry is untouched.
  - The cross-linked sub-tasks were not updated: `pipeline-stage-examples` → `migrate-existing-demos-to-scenedraw` and `neural-index-real-predictor` → `demo-on-bunny-instances`.
  - The P2 vacuous-pass inventory and the P/F/A table live only in the agent log.
- **Work required:**
  1. Untick `example-hud-overlay-layout` until W1, W2 and B1 close.
  2. For the other three, tick the sub-tasks backed by passing tests. Leave unticked the rows this audit shows as open (P1 S3.5; P2 S3.3 for 9 examples).
  3. Add a dated Result block per entry: commands, counts, the parity table from B3, the inventory and P/F/A table.
  4. Update `test-scene-generator` and both cross-links.

#### W4 [Low] P/F/A pinned for 4 of 13 examples — `tests/render/examples/test_*_model.cpp`
- **Gap:** P2 §3.3 asks for every example's P/F/A to be pinned exactly. The agent pinned E02, E06, E08 and E10 and relied on "0 red" for the rest, so an invariant silently turning n/a in E01, E03–E05, E07, E09, E11 or E12 would go unnoticed.
- **Work required:** record `--verify-all-levels` P/F/A for the 9 remaining examples, and assert those exact strings in their model tests.

#### W5 [Low] No allocation guard on `ApplyOrbitInput` — `tests/render/test_scene_draw_math.cpp`
- **Gap:** P1 Stage 3 Item 5 asks for `NOSP_EXPECT_NO_ALLOC` over 300 calls. The function is allocation-free by construction, but the row is unproven.
- **Work required:** add the 300-iteration guard, using the `NoAllocTestHarness` pattern from `test_example_noalloc.cpp`.

#### W6 [Low] Missing P4 evidence: frame times at 1k / 10k instances — `.ignore/benchmark_results/` (absent)
- **Gap:** P4 HTP E and Risk 1 ("measure the frame time at 1k and 10k, rather than assuming it").
- **Work required:** run the demo at both sizes, record mean and p95 frame time with the draw cap engaged, and write `neural_index_demo_bunny_instances.md` with the parity table and the commands.

#### W7 [Low] Timing assertions flake under `-j 8` with the larger suite — `tests/camera/test_orbit_rig.cpp:483` (and `optimal_slice_evaluator`)
- **Gap:**
  - In 3 clean full runs: run 1 115/115; run 2 `orbit_rig` failed `ms < 5.0` (10k poses took 5.896 ms); and earlier `optimal_slice_evaluator` failed once. Both pass alone.
  - The code under test is unchanged by this work. The 7 new tests add parallel load.
  - Separately, the orchestrator's integrated check ran only 9 of 115 tests.
- **Work required:** mark the perf-budget tests `RUN_SERIAL` (or move them to a `perf` label excluded from the default run), and require the full `ctest -j 8` in the closing checks of future dispatches.

### Out of Scope / Misaligned
#### M1 ViewerPresets keeps a private camera writer and inverts the meaning of `OrbitCameraState::yawRad` — `src/render/ViewerPresetsDemo.cpp:112-148`
- **Why misaligned:**
  - P1 Golden Rule 1 says one implementation of each helper.
  - P1 Stage 2 Item 2 says an adapter must be "allowlisted with a reason".
  - Here, `ApplyOrbit` duplicates `ApplyOrbitCamera`, and the demo stores yaw measured from +X in a field documented as measured from +Z (`SceneDrawMath.hpp:173`), so any shared helper applied to this state (`FitOrbitToBox`, `ApplyOrbitCamera`) would be wrong.
  - The adapter escapes the lint because `ApplyOrbit` is not in its name list, and the allowlist is empty.
- **Action:** **FIX**.
- **Details:** do one of these two:
  - add a `yawOrigin` (+X / +Z) to `OrbitCameraState` handling in `ApplyOrbitCamera`, so the bit-exact write lives in SceneDraw;
  - or keep the adapter, but rename it, add `ApplyOrbit*` to the lint's names, and add an allowlist line with its justification.

#### M2 Repository debris from the dispatch — repo root and `.ignore/`
- **Why misaligned:** not deliverables of any plan; the same class as the prior audit's M3/M4.
- **Action:** **DELETE.** Candidates:
  - **New build trees (≈ 2.0 GB, gitignored):** `build-g/` (500 MB), `build-h/` (583 MB), `build-i/` (189 MB), `build-j/` (512 MB), `build-final/` (188 MB).
  - **Root logs, not gitignored (they show as `??`):** `build-h_build1.log`, `build-h_build2.log`, `build-h_build3.log`, `build-h_build_full.log`, `build-h_configure.log`, `build-h_ctest1.log`, `build-h_ctest_final.log`.
  - **Re-created after the prior audit deleted them (03:48 today):** `.ignore/agent_patches/deepseek_probe.txt` and `logs/probe_deepseek.log`. New probe files: `logs/probe_xiaomi_flash.log`, `logs/probe_xiaomi_pro.log`, `xiaomi_probe.txt`, `tasks/probe_xiaomi.md`.
  - **Parity debug images** under `.ignore/benchmark_results/demo_scenedraw_parity/`:
    - `new/`: `instanced_dbg.png`, `vp_dbg.png`, `vp_oldcam.png`, `viewerpresets_rawmodel.png`;
    - `base/`: `meshsplitter_again.png`, `meshsplitter_test.png`, `telemetryhud_again.png`;
    - top level: `neuralruntime_diff.png`, `viewerpresets_diff.png`.

    Keep `base/<demo>.png`, `new/<demo>.png` and `new/*_r1/_r2.png`, which are evidence for R8 and R11.
- **Keep:** the four `agent_*.log` and `tasks/agent_*.md` files, which back the evidence in this audit.

### Good
- **Orbit hoist is correct and properly pinned:**
  - the parity test feeds a verbatim legacy handler and the production `OrbitStateFromCamera → ApplyOrbitInput → ApplyOrbitCamera` chain (`test_scene_draw_math.cpp:384-415`) across 627,200 cases;
  - the example profile reproduces the pre-change SceneDraw behaviour exactly (`yawSign = -1` → `yaw -= dx·rpp`);
  - 0 private helpers (plan grep and lint with a self-test);
  - every migrated model is a `ModelHandle`.
- **Pixel parity is in fact complete on geometry:** all 12 demos render identically except inside live timing-text boxes (B3 measurements), and the 4 demos with repeat captures are deterministic (`_r1 == _r2`).
- **The tri-state invariants are well built:**
  - 1-byte enum on fixed storage;
  - an empty reason becomes Fail;
  - the vacuity rule is tested in both directions (`test_invariant_panel.cpp:157-475`);
  - E02's 115 n/a is pinned;
  - `[n/a]` rows and header counts are visible in the snapshots.
- **HUD layout fixed the original collisions:** the E02 "unavailable" box now sits in `topBand`, under the status line, and E04's guard banner and unavailable panel are clear of the columns (viewed: `e02_fibonacci_orbit_step63.png`, `candidate_sweep_step1377.png`); no literal coordinates remain.
- **Bunny-instance demo:**
  - real scene generator (4 distributions, binary IO);
  - set-exact `|A△B| = 0` parity over 1k/10k × 64 frusta × 2 modes;
  - `BuildSyntheticScene` gone from `src/`;
  - **missing mesh → exit 2 with message**, run in this audit.
- **Integration:**
  - Release build exit 0 with 0 warnings;
  - all 115 tests pass in a clean run;
  - P5 correctly left open with its blockers.
- **Agents' honest flag confirmed:** the `nosp_app` link failure is real and pre-existing. `ReportExporter.hpp:194,229` defines `BackendTypeToString` / `CalculateSpeedupFactor` `inline`, while `AutomatedReportExporter.cpp:908,938` defines them out of line. It is masked at `-O3` (the main `build` tree is `Release`) and fails in build trees with no `CMAKE_BUILD_TYPE` (`build-h`, reproduced). It deserves its own backlog entry.

## Prioritized Action List
1. **B2:** restore E09's honest-absence checks as an always-applicable invariant; re-run `verify_nosp_ex_training_replay` and `training_replay_model(_bound)`.
2. **W1 + B1:** draw every overlay from its `*OverlayRects` output, add text rects, fix the E09 overflow; re-run `example_overlay_layout` and **view** the snapshots.
3. **W2:** implement panel text fitting (narration ellipsis, invariant 2-line wrap, "+N more").
4. **B3:** correct `demo_scenedraw_parity.md` with the measured counts and boxes; delete the "lit shader" explanations, including the comment at `ViewerPresetsDemo.cpp:112-117`.
5. **W3:** untick `example-hud-overlay-layout`; tick verified sub-tasks only; add dated Result blocks; update `test-scene-generator` and the two cross-links.
6. **M1:** move the +X-yaw writer into SceneDraw, or allowlist it with lint coverage.
7. **B4, W4, W5, W6:** E12 bar placement; pin P/F/A for 9 examples; allocation guard; P4 frame-time evidence.
8. **W7:** `RUN_SERIAL` for the perf-budget tests; require the full suite in dispatch closing checks.
9. **M2:** delete the listed debris; add `build-*.log` to `.gitignore`.
10. **New entry:** the `nosp_app` ODR clash (`ReportExporter.hpp` inline vs `AutomatedReportExporter.cpp`).

## Assumptions & Limits
- **Visual review:** 7 of the 36 regenerated snapshots were viewed (E02, E04, E07, E08, E09, E10, E12). E01, E03, E05, E06 and E11 were not.
- **Pixel-parity baselines:** whether they really came from unmigrated code cannot be verified, because there is no commit between the states. The measured diffs are consistent with the claim.
- **First CTest run excluded:** my two background jobs overlapped, so tests ran while the linker was writing (5 "Permission denied" link errors, stale binaries). That run was discarded. The verdict uses a sequential build (exit 0) followed by three clean full runs.
- **Plan-count error:** the orchestrator correctly noted that the n/a entry's "14/14 `verify_*`" counted wrongly; there are 13 `verify_*` CTests. The error originated in the planning pass, not in the audited work.
- **Orchestrator claim not credited:** "30 examples in the manifest — up from 18" is not supported; the manifest already held 30 examples before this work.
- **Reading depth:** about 4.5k changed lines. Core paths were read in full: orbit math, InvariantPanel, the verify loop, the E09 diff, the overlay functions, the E02 view and the CMake fragment. The other 11 example views and the 6 other demos were checked by grep and snapshot, not line by line.
- **No mutation by the auditor:** no source file was modified and no git command that mutates state was run. Build artifacts were regenerated in `build/` and `build-h/` (my `nosp_app` reproduction).
