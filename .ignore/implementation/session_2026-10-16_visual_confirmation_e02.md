# Session 2026-10-16: Visual confirmation loop, stage 3 (V-E02) and the step-player shell fixes
> Linked from: [todo_visual_confirmation.md → V-E02](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_visual_confirmation.md) · loop tracker: [visual_confirmation_session_log.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/visual_confirmation_session_log.md) · new todo entries: [todo_raylib_integration.md → "Visual-confirmation findings (2026-10-16)"](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_raylib_integration.md)

**State when halted (owner's request, 2026-10-16):** HEAD `edcf889`, Release build, laptop on **battery**. The work tree has **uncommitted** changes (listed below). Nothing is committed.

> ✅ **Update (resumed later on 2026-10-16): the HUD UI-scale bug is FIXED and guarded** (§5 and §8). It was in `HudScaleScope`: calling `rlMatrixMode(RL_MODELVIEW)` before `rlPopMatrix()` made the pop restore `modelview` instead of rlgl's separate `transform`, so the view's scale leaked into the shell's pass (scale²). Placement now matches 2× within 1 px in all 13 E-examples. A per-frame leak check fails any smoke run that leaves the transform scaled (proven red→green), and 14 `hud_scale_*` CTests run every shell example at 2560×1440.
>
> ~~Read first: the HUD UI-scale change is half-finished and BROKEN above 1920×1080.~~ (historical, kept for the record: the shell HUD drew at ≈4× while view overlays were correct at 2×.)

---

## 1. How the loop ran (stages 1–3)

| Stage | Demo | Verdict | Notes |
|---|---|---|---|
| 1 | V-E00 framework self-test | **MATCH** | First check-in failed because the checklist was only in chat; redone with the checklist inside the AskUserQuestion option previews (saved as memory `mcq-context-inside-question`). |
| 2 | V-E01 mesh asset load | **MATCH** | |
| 3 | V-E02 Fibonacci orbit | **PARTIAL (open)** | Four runs. Led to the shell fixes below. Level 1 and 2 confirmed by the owner's screenshots after the fix; level 3 not re-shot after the fix; relax trails and HUD scale not yet seen in a live window. |

Check-in format that works: launch the exe in the background, then **one** AskUserQuestion whose option previews hold the whole checklist. The owner rejects multi-question dialogs and dialogs sent while a window is already closed.

## 2. What the owner reported on V-E02, and the cause of each

| # | Owner report / evidence | Cause (from code) | Status |
|---|---|---|---|
| R1 | "64/64 … running but nothing happens", "still gets stuck" | Not frozen: per-pose has 64 steps and stops at the last one. The status said `running` (only `PAUSED`/`running` existed). | Fixed (SH-2, SH-4) |
| R2 | `delay 0 ms` in the screenshot, then `delay 94 ms` | `+` **halves** the delay (faster). 1500 → 94 = four presses. Below ~1 ms it snapped to 0, and `-` doubled 0 into 0: a dead end. A headless run proved the start delay is honoured (`delay_ms` 500/1500 in the snapshot JSON). | Fixed (SH-1) |
| R3 | "those commands were not shown in the keys menu, so how is a user expected to know?" | The only on-screen hint was `H keys  TAB panels`. The H card said `+ / - halve / double the delay` and `[ / ] step level`, with no level count or names and no "what next" at the end. | Fixed (SH-3, SH-5) |
| R4 | Window can't be maximized / full-screened | No `FLAG_WINDOW_RESIZABLE`. | Fixed for E00–E12 (SH-7); **the 22 other demo windows are still fixed-size** (F-7) |
| R5 | (screenshots) the H card covered the bottom readout; stray `le…` | Card was bottom-anchored over `bottomCentre`. | Fixed (SH-5, centred) |
| R6 | (screenshots) status text hard to read over spheres | No backing behind status/hint. | Fixed (SH-6) |
| R7 | (screenshots) `tour pose = 63 / 63` vs `step 64 / 64` | Narration printed the 0-based index over `size-1`. | Fixed (1-based) |
| R8 | At fullscreen the HUD text is tiny | Fixed pixel font sizes (13–16 px). | **In progress, broken above scale 1** (§5) |
| R9 | Yellow relax lines invisible | Only the last iteration's step was drawn; it is ~0.009 R (a few px). | Fixed: path through iterations 0..k (drift 0.22 R) |

## 3. Code changes in the work tree (uncommitted)

### 3a. Done and verified
- **SH-1 delay ladder** (`include/nosp/render/example/StepPlayer.hpp`, `src/render/example/StepPlayer.cpp`): `kSmallestNudgedDelayMs = kDefaultDelayMs / 64` (7.8125 ms). `+` below it → 0. `-` from 0 → 7.8125. The ladder is symmetric: 500 → 0 in 7 presses and back in 7. Tests added in `tests/render/test_step_player.cpp` (`TestDelayClampAndNudge`): 0→non-zero, a round trip from 500, and a round trip from 1500. Confirmed live: the owner's screenshot shows `delay 8 ms` after the fix (the 7.8 rung, not a dead 0).
- **SH-2 `done` state**, **SH-3 always-on hint line** (`level i/N '<name>'  [ ] change level  Space pause  N/B step  - slower + faster  Home replay  H all keys  F11 fullscreen  TAB panels`, with a short fallback for narrow windows), **SH-4 yellow end-of-level hint** (`done -- press ] for level 2/3 '<next>', or Home to replay this level`), **SH-5 help card** (`- slower / + faster`, every level listed by name, centred, clipped to its box), **SH-6 dark backing** behind status + hint. All in `src/render/example/ExampleShell.cpp`. Confirmed in the owner's maximized screenshots (images 7–9) and in agent renders at 1280×720.
- **SH-7 resizable window + F11** (`ExampleShell.cpp` `RunWindowed`: `FLAG_WINDOW_RESIZABLE`, `SetWindowMinSize(960, 600)`, `F11` → `ToggleBorderlessWindowed()`). Maximize confirmed by the owner's screenshot. **F11 not yet confirmed in-window.**
- **Usage text** now lists `- slower  + faster  ] next level  [ previous level … F11 fullscreen`. No test pins the usage text (grep of tests/ and scripts/).
- **E02 tour off-by-one** (`src/render/example/models/FibonacciOrbitModel.cpp`): `tour pose k / 64`, 1-based like `step k / N`. Agent render: `tour pose = 12 / 64` at `step 12 / 64`.

### 3b. Done, tested, not yet seen in a live window
- **E02 relax path** (`src/examples/camera_rig/FibonacciOrbitExample.cpp`): at level 2/3 (`per-relax-iteration`) each pose's path through iterations 0..k is drawn in yellow (the sampler's own positions, nothing scaled). The grey previous-iteration markers are gone.
  - Model: `IterationPoses(k)`, `CurrentMaxDriftFromRaw()`, and narration fields `yellow lines = each pose's path, iteration 0 -> k` and `max drift from raw / R` (narration is now 19 rows at this level).
  - Test `TestRelaxPathCorrespondence` (`tests/render/examples/test_fibonacci_orbit_model.cpp`): `IterationPoses(0) == RawPoses`, `IterationPoses(50) == RelaxedPoses`, and at every iteration pose i's nearest pose in the previous iteration is pose i (0 mismatches). Prints `last-iteration max step 0.008949 R, max drift from raw 0.219695 R`.
  - Agent render at 2880×1704, iteration 25: short yellow paths visible next to most cyan poses.
- **`--window WxH` CLI option** (`ExampleShell.hpp` `Options::windowWidth/Height`, parse + usage in `ExampleShell.cpp`): min 960×600, max 16384. **No unit test yet.**

### 3c. In progress, BROKEN above scale 1 (see §5)
- `HudLayout::scale`, `HudScaleFor`, `ComputeScaledHudLayout` (`include/nosp/render/example/HudLayout.hpp`, `src/render/example/HudLayout.cpp`). Scale = min(W/1280, H/720), snapped **down** to 0.5 steps, clamped to [1, 4]. Tests `TestHudScale` in `tests/render/test_hud_layout.cpp` pass.
- `HudScaleScope` (RAII `rlPushMatrix` + `rlScalef`, flushes the batch first) and `BeginHudScissor` (logical rect × scale, rounded **outward**) in `include/nosp/render/example/SceneDraw.hpp` / `src/render/example/SceneDraw.cpp`.
- The shell uses `ComputeScaledHudLayout` at init/TAB/resize and draws `DrawShellHud` inside a `HudScaleScope` with `BeginHudScissor`.
- All 12 views open `HudScaleScope(layout_.scale)` right after `EndMode3D()` (E08/E09, which are pure 2D, after `RefreshOverlays()`). CandidateSweep's guard flash now uses `layout_.width/height`. E02 now renders its inset **before** the scope, because `BeginTextureMode`/`EndTextureMode` reset the model-view matrix.

## 4. Verification run (after 3a–3c, at 1280×720)
- Built with `-Werror`: 6 test binaries + 13 E-examples, clean.
- `nosp_step_player_tests` 411/0 · `nosp_hud_layout_tests` 8512/0 · `nosp_example_overlay_layout_tests` 21486/0 · `nosp_panel_text_fitting_tests` 15726/0 · `nosp_example_noalloc_tests` 9/0 (0 allocation violations) · `nosp_fibonacci_orbit_model_tests` 1867/0.
- `--verify-all-levels`: 12/13 VERIFY OK. **E09 VERIFY FAILED: 4 red. Data, not code** (F-9).
- Pixel check at 1280×720 (E02 level 0, step 64), new vs pre-scale build: **not byte-identical**. 1244 px differ, all on the narration panel's right edge (x≈340), the invariant panel's right edge (x≈1271) and its bottom edge (y≈429). Cause: the old scissor **truncated** (332.8 → 332) and clipped those borders to a dim fringe `(31,35,44)`; outward rounding draws them `(58,66,82)` (left border is `(70,80,100)`). Judged a fix, and the header comment says so. Two renders of the same build are byte-identical, so the renders are deterministic.

## 5. Open: shell HUD double-scaled at scale > 1
- **Symptom** (`--window 2880x1704`, scale 2): view overlays (unavailable panel at device y=168 = 84×2, spacing graph, level readout) are correct. Shell elements are ≈4×: pipeline cells ~425 px wide vs ~220 expected, status line at y≈250 vs 124.
- **Hypotheses (untested):**
  1. raylib 6.1-dev's `rlPushMatrix`/`rlPopMatrix` with `RLGL.State.transform` vs `modelview` and `transformRequired`: a pop at stack 0 switches `currentMatrix` back to `modelview`, so a later push may save or scale a different matrix than the one the view scope restored.
  2. Something in the shell path (e.g. `PipelineStrip::Draw`, the panels, or `BeginScissorMode`'s batch flush) interacts with the transform.
  3. The `ComputeScaledHudLayout` call at init runs before the OS settles the window size.
- **Next step:** instrument one smoke frame: print `rlGetMatrixModelview()`/`rlGetMatrixTransform()`, `GetScreenWidth/GetRenderWidth`, and the layout scale at the start of `DrawShellHud`. Test each hypothesis before changing code. If raylib's push/pop is unreliable here, the alternative is one `BeginMode2D(Camera2D{ .zoom = scale })` per HUD pass (it sets the matrix with `rlLoadIdentity` + `rlMultMatrixf`, so it doesn't depend on stack state).
- **Done when:** at `--window 2880x1704` and `--window 1920x1080`, every shell and view element is exactly `scale ×` its 1280×720 position (checked by rendering at 1280 and at scale 2 and comparing rects), the test suite is green, and the owner confirms a maximized window in person.

## 6. Open questions / ambiguity for the owner
- **Q1:** Should `+` mean *faster* (current, halve the delay) or *slower*? The owner's first instinct seemed to be the opposite. Now labelled clearly; swapping is a one-line change.
- **Q2:** The screen shows levels 1-based (`level 1/3`), while `--step-level` and the snapshot JSON are 0-based. Keep the split or align the CLI?
- **Q3:** Fullscreen for the 22 non-shell windows (Group B demos, `nosp_app`, tools): their HUDs use fixed pixels, so each needs size-aware layout. Batch them now, or one by one as Group B is reached?
- **Q4:** The narration panel (bottom H−26) overlaps the key-hint band (H−44..H−22); the existing test explicitly allows it. The new backed hint line covers the bottom ~20 px of the narration column. Acceptable, or end the narration above the hint?
- **Q5:** The help card is now modal and centred over the scene. OK to cover the inset/scene while H is on?

## 7. Not done / not verified
- V-E02 level 3 (`per-pose-tour`) after the fix: the owner's 2nd and 3rd images were the same frame.
- F11 in a live window.
- The relax paths and HUD scale in a live window.
- No test for `--window` parsing.
- No test pins the new status/hint/done strings.

## 8. Resumed 2026-10-16 ("CONTINUE YOUR WORK"): the scale bug fixed and guarded

### 8a. Root cause (read from code, then proven)
`external/raylib/src/rlgl.h` (6.1-dev, GL3.3 path, lines ~1197–1240): `rlPushMatrix()` in MODELVIEW mode sets `currentMatrix = &transform` and pushes `transform`. `rlPopMatrix()` writes the saved matrix into `*currentMatrix`. `rlMatrixMode(RL_MODELVIEW)` sets `currentMatrix = &modelview`. `HudScaleScope`'s destructor called `rlMatrixMode(RL_MODELVIEW)` and then `rlPopMatrix()`, so the pop wrote into `modelview` and **`transform` kept the 2× scale**. The shell's own scope then pushed that leftover 2× and scaled again: 4×. Fix: no `rlMatrixMode` call in either the constructor or the destructor (`src/render/example/SceneDraw.cpp`, with a comment explaining why).

### 8b. Evidence
- **Exact 2× render** (`--window 2560x1440` vs 1280×720, E02 tour level). The bounding boxes of 9 HUD elements (pipeline strip, status line, narration, invariants, spacing graph, level readout, key hint, footer, inset caption) all match 2× the 1× box within **≤ 1 px**. Pixel-exact equality isn't expected: the default font is a 10-px bitmap drawn at size 13 (1.3×) vs 26 (2.6×), so glyph pixels round differently. Measured text-pixel agreement was 55–84%, which is why placement is the test.
- **All 13 E-examples at 1× vs 2×.** Contact sheets viewed: identical layout, nothing displaced or oversized. Placement of the strip, status and hint is ≤ 1 px everywhere, except the hint band's far-right edge in 6 examples (4–8 px). Measuring on the text rows only brings the vertical error to 0. A zoom shows the remaining x error is a 3D grid line just right of the hint's backing box (not HUD).
- **Guard, red→green.** The shell checks `rlGetMatrixTransform() == identity` after the view's Draw and after the shell HUD every frame. On a leak it prints `HUD matrix leak after …` once and fails a smoke run (exit 1, no `SMOKE OK`). With the bug put back temporarily: `e02_fibonacci_orbit: HUD matrix leak after the view's Draw …`, exit 1 at 2560×1440; `SMOKE OK` at 1280×720 (no scope active). With the fix: `SMOKE OK`.
- **CTest.** `hud_scale_<target>` (`--smoke 30 --window 2560x1440`, FAIL regex `HUD matrix leak`) for every VERIFY example (= exactly the 13 ExampleShell examples), plus `hud_scale_tour_nosp_ex_fibonacci_orbit` (level 2, where the inset's `BeginTextureMode` runs inside the frame). First named `smoke_scaled_*`; `examples_manifest_lint` rightly rejected that (it maps every `smoke_<x>` to an example target `<x>`), so they were renamed.
- **Suites:** `ctest -L examples`: 64/64 pass. Unit tests step_player, hud_layout, example_overlay_layout, panel_text_fitting, example_noalloc, fibonacci_orbit_model, scene_draw_math, font_calibration, invariant_panel: all pass. `examples_manifest_lint` + 14 `hud_scale_*`: 15/15. Full `ninja` build clean (`-Werror`).
- **`--window` parse test** (`TestBadCliValues` in `tests/render/test_invariant_panel.cpp`): rejects `800x600`, `1280x500`, `1280`, `1280x`, `x720`, `1280x720junk`, `1280*720`, `-1280x720`, `99999x720` and a missing value; accepts `2560x1440`; the default is 0.

### 8c. Nuance found on E09
`verify_nosp_ex_training_replay` **passes** in CTest because the test passes a bound run through `VERIFY_ARGS`. The failure in F-9 applies only to a **default launch** (no `--run-dir`), which is what a user runs and what stage 10 of the loop runs.

### 8d. New finding
- E09's red-invariant banner (`RED INVARIANT 'e09_fingerprint_chain' at step 0 -- auto-advance paused: UNBOUND: manifest.json records …`) runs past the window's right edge, cut mid-word at 1280 and at 2560. The banner text isn't fitted to `redBanner` like the other overlays are. Seen in the contact sheet.

### 8e. Still open (unchanged by this pass)
- Live confirmation by the owner: V-E02 level 3, the relax paths, F11, and a maximized window.
- Q1–Q5 (§6). Q3 (fullscreen for the 22 other windows) blocks `legacy-windows`.
- The CMake `KEYS` strings for E00–E12 (`+/- delay  [/] level …`) still omit `Home`/`End`/`TAB`/`F11` (the existing "Shell Code ≠ docs" note in `todo_visual_confirmation.md`). Not changed here because `KEYS` feeds the manifest/dashboard. Pending the owner's call.

## 9. Owner's live rerun (2026-10-16, maximized 2880×1704)
- **Owner verdict:** level 1/3 correct, level 2/3 correct (yellow paths visible, HUD scaled cleanly at scale 2). Level 3/3: "just shows brown dots, blue dots, a centered camera view (the last one) + camera frustum in pink". **The pink current-pose sphere is missing.**
- **Cause, proven by experiment** (temporary env switch that skipped the inset, reverted afterwards): with the inset hidden, the pink sphere appears, and all its pixels lie inside the inset rect. Across all 64 tour poses at 1280×720: **48 fully under the inset, 14 visible, 2 off-screen**. The sphere is also tiny: 2/25/63 px (min/median/max). The inset (`e02.tour_inset`, 420×236, top of the scene column) covers the upper orbit, where most poses project.
- **Owner questions:**
  - "What is the point of `unavailable: multi-distance-...`?" It's an honesty badge: the planned multi-distance orbit sampling (several camera distances) isn't built, so the demo says so instead of faking it. But the box is too narrow, so the text is cut to `multi-distance-...` and says nothing a viewer can use.
  - "In levels 1 and 2 the last row is still `[n/a] tour visits…`." By design: that check can only be evaluated on the tour level. But the grey `n/a at level 'per-pose'` row reads like a failure or leftover.
- Also noted: the tour invariant's detail is 0-based (`step 63 -> final pose 63`) while the status and narration are now 1-based (`64 / 64`).

## 10. Fixes for the owner's level-3 findings (owner: "SURE" to the recommendations, 2026-10-16)
- **Inset moved off the scene** (`FibonacciOrbitTourInsetRect` in `OverlayLayout.hpp`, used by both the declaration and the view's caption fitting): into the free column under the invariants panel, 16:9, up to 420 px wide. With panels hidden (TAB) it goes to the scene's bottom-right corner, clear of the spacing graph and the readout band. `TestE02TourInsetContained` now checks both panel states at 960/1280/1920: inside its slot, never over `sceneRect` when panels show, ≥ 240 px wide, 16:9.
- **Bigger current-pose marker**: sphere 1.9 → 3.0 × marker radius, plus a pink wire ring (5.5×).
- **Measured after the fix** (all 64 tour steps at 1280×720): marker visible on **64/64** (was 14/64); size min/median/max 3/63/167 px (was 2/25/63).
- **Caption** `inset: view through tour pose` → `view from the pink pose`. The old one (29 chars, 261 px at the 10 px/char bound) would have been cut at the 960-px minimum window, where the inset is 252 px wide; the overlay grid caught it.
- **Badge** `unavailable: multi-distance-orbit-sampling` (cut to `…multi-distance-...` in a 330-px box) → `not built yet: several camera distances (one sphere shown)` in a 600-px box (58 chars need 580 of 588 px). Narration row: `not built yet: one sphere only (task multi-distance-orbit-sampling)`.
- **n/a wording**: `n/a at level 'per-pose'` → `checked on level 3/3 'per-pose-tour' only`. The panel tag stays `[n/a]`: it's shell-wide (13 examples) and matches the header count `1 n/a`. Only the detail changed (deviation from the `[--]` floated to the owner, stated here).
- **Tour check detail 1-based**: `step 64 -> final pose 64`.
- Tests: `ctest -L examples` 64/64; step_player, hud_layout, example_overlay_layout, panel_text_fitting, example_noalloc, fibonacci_orbit_model, examples_manifest_lint, scene_draw_math, font_calibration, invariant_panel: 10/10.

## 11. Stage 5 (V-E04) pre-check findings and fixes (2026-10-17)
- **Owner:** "fix first" for (A) the false `unavailable: split-family-registry` badge and (B) the unreadable cost curve.
- **A, done:** the badge, its overlay declaration, the strings and the window-title wording are removed. The narration now says `split families = axis + view_depth (registry default)`. The always-passing check `split-family-registry is unavailable` is replaced by a real one, `candidates == split-family registry planes`: per pose, every one of the 172 scored planes is compared bit-for-bit with `SplitFamilyRegistry::CreateDefault(50, 19)`. JSON: `split_families`, `registry_planes_compared`, `registry_plane_mismatches`. Model test: narration names the families, never claims "unavailable", and 0 mismatches over 16 poses.
- **A exposed a production inconsistency:** 35 of 153 axis planes per pose differ by one float step (|Δd| ≈ 7e-9). `AxisFamily::Generate` computes `t = step * (1/50)` (SplitFamily.cpp); `OptimalSliceEvaluator::GenerateCandidateGrid` and E04 compute `t = i / 50` (OptimalSliceEvaluator.cpp:64). `EvaluateViewpointWithCachedRays` takes its costs from the registry planes (line 325–334) but its reported candidate offsets from `GenerateCandidateGrid` (line 336), so the scored plane and the stored `t` differ on those 35. The view-depth family (19) matches exactly. **Measured impact on the bunny:** 0 triangle side-flips over 16 poses × 35 planes (temporary diagnostic, reverted), so no cost changes today; the risk is theoretical (geometry exactly on a plane). Contradicts the todo note "moved behind it bit-identically". **Owner decision pending:** fix `AxisFamily` to divide (one line) or not.
- **B, done:** the cost axis spans [min finite cost, max finite cost] ∪ SAH (padded when flat) instead of [0, max]. Rejected candidates are red ticks in a 10 px bottom strip and break the line (they used to draw strokes down to the floor). Label: `k/N scored  best <cost>  SAH <cost>` (fits 404 px; the old label was cut to `max 38982...`).
- **2026-10-17, option 1 applied:** `AxisFamily::Generate` divides. E04 registry check: 2752 compared, 0 differ. Full suite 194/196 (`model_hot_reload` timing-flaky under -j8, passes alone 2/2; `playground_integrity_selftest`: ideas 04/06 flagged as "binary rebuilt after the run"; 04 was re-run at 04:35 UTC by someone else and is OK; 06 still needs a re-run, owner to approve). `ctest -L examples` 64/64; E04/split-family/layout tests 11/11. Renders: the curve's green best-circle sits in the visible dip, rejected = red ticks, the live guard flash and banner were captured on t = 1.0. Check detail is now `N pose(s) x 172 planes bit-identical (axis 153 + view_depth 19)`.

## 12. E04 winner display (owner request, 2026-10-17)
- Owner: "there is no final conclusion of optimal axis + which winner we got … green plane of the best plane split that updates to be the best performer so far". Also asked whether the curve "looks right": yes. The x-axis is X 0–50 | Y 51–101 | Z 102–152 | view-depth 153–171; rejected runs sit at each axis's ends (and Z's first ~20%); the best is the lowest dip below SAH; on that pose (16) the best was the 59th candidate, Y at t = 0.14, 0.84% below SAH.
- Added: the green best plane in 3D; a result panel (best so far → gold `WINNER p/16`); family section labels and dividers on the curve; 1-based best numbering; blue-grey child boxes. All declared through the overlay system (`e04.result*`, `e04.cost-curve.section.*`).

## 13. Stage 6 (V-E05): from "one ray around the ear" to "what a tree costs a camera" (2026-10-17)
- Owner questions led here: "does it align with the goal?" (answer: E05 forces the ROOT only; levels 2–15 are view-agnostic SAH, which design_intent.md:45 already measured as "largely washed out"; multi-level splits are the project's answer, playground 06/09, still blocked on tree-mode scoring), "what does this demo really show?", "it only shows 1 ray", "I need to be able to visualize".
- Built (owner: "sure"): 4 levels on E04's view set (see `e05-whole-view-redesign` in todo_raylib_integration.md for the full list and numbers). Key property: every number on screen is the scorer's own, cross-checked bit-for-bit (sum of 4096 per-ray costs == `ScoreDefaultSah`; best-plane tree == the evaluator's candidate cost), and the best plane IS E04's WINNER per pose.
- Not done (logged as `pick-walk-ray`): choosing the walk ray by clicking or `,`/`.`.


## 14. Stage 8 (V-E07): from "no graph, no conclusion" to a per-camera verdict (2026-10-17)
- Owner: "its not exposing any visible interpretation for me to make no graph or anything to draw a conclusion from". The old family level was 5 steps on camera 1 only, one plane at a time, plus a text table.
- New level 1/2 `families` (16 steps, one per camera): all 5 families' best planes in 5 colours (winner filled), the camera as a dot + short frustum, and a table with a bar per family (saving vs the SAH tree), wins so far, average so far, a winner line and a running conclusion that becomes the VERDICT on camera 16. The 5-family pass (~3 s per camera) runs in background workers from load. Level 2/2 `candidates` keeps the detailed ranking.
- Found while rendering: all 16 cameras were the orbit's first 16 poses, i.e. the bottom pole (what the owner noticed: "the camera never moved position"). Now the middle pose of each 1/16 slice: -70 .. +70 deg. On the bunny the count moved from 12/16 (polar cap) to 14/16 for axis. Owner: whether a plane family wins on one mesh does not decide anything; the technique cannot be built around one model. Measured on the 4 other repo meshes: curved_torus axis 16 (3 ties), ellipsoid_cluster axis 16 (9 ties), elongated_diagonal free_oriented 7 / axis 4 / pca 3 / camera_frame 2 (11 ties), high_depth_complexity axis 16 (16 ties, i.e. axis = free_oriented = pca every time). The end line now names the mesh (`on bunny: ...`), never "VERDICT".
- Also fixed: level-2 ranking rows overflowed onto the key-hint bar (box holds 12 rows at 1280x720, 14 were drawn); the overlay fixture now uses full-size rows and caught it red before the fix.
- Open design question for the owner: `e07-free-oriented-contains-axis` (free_oriented's icosphere includes the 3 world axes at 25 offsets vs axis's 51).
- Entries: `e07-no-conclusion-redesign`, `e07-cameras-all-under-mesh`, `e07-ranking-rows-overflow` (fixed), `e07-free-oriented-contains-axis` (open) in `todo_raylib_integration.md`.

## 15. Stages 9-11 (V-E08, V-E09, V-E10) (2026-10-17)
- **E08 headroom audit:** 5000 one-view steps -> 50 steps of 100; the shells level was history-dependent (zeros, "gain 100 %"); readability redesign (bars of "% better than SAH", the 1% threshold mark, the two deciding tests, a verdict naming the dataset). Owner learned: the audit covers only the 153 root X/Y/Z planes; the oracle is a perfect network (an upper bound); 1% is the threshold. MATCH.
- **E09 training replay:** every checked-in run is unbound (red by design); default picked an older run by name sort; levels wiped each other; radar never shown; shell re-paused on every red step (fixed shell-wide). The owner saw "all broken" on the unbound run -> trained a BOUND demo run on m1_dataset_5000 (`.ignore/training_runs/model1_generalizer_20261018-004539`, 27 s, 473/500 held-out right, verify 3144/3144 green). MATCH.
- **E10 inference & rebuild:** the "unavailable" badge was stale; E10 now runs the documented bound runtime model through the production `ConfigureModel1` + cache + stabilizer, with an additive `FrameTelemetry::proposedAxis/Offset`. Finding: the model proposes X @ 0.30-0.36 for every camera, so the stabilizer keeps the frame-1 tree; NOSP tree 1.6% dearer than static SAH on the bunny. Redesigned to a 36-frame timeline at the owner's request; stage labels and "NOSP vs SAH" wording fixed. MATCH.
- Owner principle recorded (E07): a result on one mesh decides nothing about the technique; every verdict on screen names its dataset/mesh.
