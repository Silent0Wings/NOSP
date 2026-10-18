# Visual Confirmation Session Log (`visual_confirmation_session_log.md`)
> Driver for [todo_visual_confirmation.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_visual_confirmation.md). That file holds the Expect lists (from code); this file tracks the one-by-one loop.

## Loop (per stage)
1. **Describe**: the agent summarises what the demo should show and what the user should do (keys to press, what to look at).
2. **Run**: the agent launches the exe from the repo root (background); the user drives the window.
3. **MCQ**: the agent asks for a verdict, with options `MATCH` / `PARTIAL` / `MISMATCH` / `Didn't launch`, plus Other for free text. Gap and Code≠docs rows get their own `accept` / `file bug` question.
4. **Record**: the agent writes the verdict here and on the Verdict line in `todo_visual_confirmation.md` (date + `git rev-parse --short HEAD` + power state). The box is ticked **only on MATCH**. Each MISMATCH or `file bug` becomes a new entry in the owning todo file.
5. **Cleanup**: ESC closes the window, and the agent checks that no `nosp_*` process is left before the next stage.

## Session state
- Started: 2026-10-16 · HEAD `edcf889` · build Release · power **battery 51%** (timing/FPS numbers on screen are not representative)
- Build check (2026-10-16): 31/31 exes present (V-E00 now built).
- Current stage: **12 (V-E11 culling stand-in)**. Stages 1–11 MATCH. Power: AC. Pending owner answer: re-run playground idea 06.
- Check-in format: one AskUserQuestion per stage, with the full checklist inside the option previews (the user asked for labels and explanations in the dialog itself).

## Stages

Status legend: `todo` · `running` · `MATCH` · `PARTIAL` · `MISMATCH` · `skipped` · `blocked`

| # | ID | Exe | Status | Verdict / notes | Bugs filed |
|---|---|---|---|---|---|
| 1 | V-E00 | `examples/render_engine/nosp_example_framework_selftest` | MATCH | 2026-10-16 `edcf889` battery | — |
| 2 | V-E01 | `examples/data_collection/nosp_ex_mesh_asset` | MATCH | 2026-10-16 `edcf889` battery | — |
| 3 | V-E02 | `examples/camera_rig/nosp_ex_fibonacci_orbit` | MATCH | 2026-10-16, after the shell + E02 fixes (owner: "ALL GOOD NOW"); F11 not explicitly tested | shell + E02 entries in `todo_raylib_integration.md` (2026-10-16 section) |
| 4 | V-E03 | `examples/camera_rig/nosp_ex_camera_rays` | MATCH | 2026-10-16 (owner: "ALL GOOD"); agent pre-check fixed the `[n/a] +N more` row | `invariant-more-row-tagged-na` (fixed) |
| 5 | V-E04 | `examples/spatial_indexing/nosp_ex_candidate_sweep` | MATCH | 2026-10-17 (owner: "consider it good") after the fixes and the winner display | `e04-stale-registry-unavailable-claim`, `e04-cost-curve-unreadable`, `axis-family-offset-rounding` (prod fix), `e04-no-winner-shown`, `model-hot-reload-flaky-under-load` |
| 6 | V-E05 | `examples/spatial_indexing/nosp_ex_forced_build_and_traverse` | MATCH | 2026-10-17 (owner: "its good") on the redesigned 4-level demo | `e05-build-level-narration-wrong`, `e05-status-rows-cut`, `e05-traversal-tree-collapses`, `e05-ray-and-hit-invisible`, `e05-whole-view-redesign` (+ `pick-walk-ray`), `e05-plane-fixed-by-design` |
| 7 | V-E06 | `examples/data_collection/nosp_ex_collection_loop` | MATCH | 2026-10-17 (owner: "i validate this step") on the redesigned readable view | `e06-state-depends-on-history`, `e06-live-dataset-test-race`, `e06-off-by-one-and-cut-rows`, `e06-readability-redesign`, `e06-depth-column` (optional) |
| 8 | V-E07 | `examples/spatial_indexing/nosp_ex_split_gallery` | MATCH | 2026-10-17 (owner: "mark this as done") on the redesigned per-camera view | `e07-numbering-and-placeholder`, `e07-no-conclusion-redesign`, `e07-cameras-all-under-mesh`, `e07-ranking-rows-overflow` (fixed); `e07-ties-credited-to-axis`, `e07-free-oriented-contains-axis` (open) |
| 9 | V-E08 | `examples/training_evaluation/nosp_ex_headroom_audit` | MATCH | 2026-10-17 (owner: "ok mark it done") on the redesigned view | `e08-5000-steps-unwatchable`, `e08-shell-level-history`, `e08-readability-redesign` (fixed); `e08-say-axis-planes`, `panel-text-fitting-table-stale` (open) |
| 10 | V-E09 | `examples/training_evaluation/nosp_ex_training_replay` | MATCH | 2026-10-17 (owner: "clean work mark as done") on the bound demo run | `e09-*` (8 fixed), `shell-red-repauses-every-step` (shell-wide); `e09-heldout-vs-val-accuracy` (open) |
| 11 | V-E10 | `examples/neural_runtime/nosp_ex_inference_rebuild` | MATCH | 2026-10-17 (owner: "ok update todo ...") on the timeline view with the bound runtime model | `e10-stale-unavailable-claim`, `e10-timeline-redesign`, `e10-stage-labels-and-wording` (fixed); `e10-default-model-reproducible`, `model1-single-distance-out-of-range` (open) |
| 12 | V-E11 | `examples/spatial_indexing/nosp_ex_instance_culling` | todo | | |
| 13 | V-E12 | `examples/benchmark/nosp_ex_compare_backends` | todo | | |
| 14 | V-L01 | `examples/camera_rig/nosp_orbit_demo` | todo | | |
| 15 | V-L02 | `examples/spatial_indexing/nosp_evaluator_demo` | todo | | |
| 16 | V-L03 | `examples/render_engine/nosp_mesh_viewer` | todo | | |
| 17 | V-L04 | `examples/spatial_indexing/nosp_slice_demo` | todo | | |
| 18 | V-L05 | `examples/render_engine/nosp_partition_gizmo_demo` | todo | | |
| 19 | V-L06 | `examples/neural_runtime/nosp_neural_runtime_demo` | todo | | |
| 20 | V-L07 | `examples/render_engine/nosp_telemetry_hud_demo` | todo | | |
| 21 | V-L08 | `examples/spatial_indexing/nosp_oriented_split_demo` | todo | | |
| 22 | V-L09 | `examples/camera_rig/nosp_viewpoint_profiler_demo` | todo | | |
| 23 | V-L10 | `examples/camera_rig/nosp_trajectory_smoother_demo` | todo | | |
| 24 | V-L11 | `examples/benchmark/nosp_benchmark_gui_demo` | todo | | |
| 25 | V-L12 | `examples/camera_rig/nosp_viewpoint_radar_demo` | todo | | |
| 26 | V-L13 | `examples/render_engine/nosp_instanced_renderer_demo` | todo | | |
| 27 | V-L14 | `examples/render_engine/nosp_viewer_presets_demo` | todo | | |
| 28 | V-L15 | `examples/spatial_indexing/nosp_neural_index_demo` | todo | | |
| 29 | V-L16 | `examples/spatial_indexing/nosp_tinybvh_demo` | todo | | |
| 30 | V-L17 | `examples/training_evaluation/nosp_headroom_evaluator_demo` | todo | | |
| 31 | V-APP | `bin/nosp_app` | todo | | |

## Stage journal
<!-- One block per stage, appended as we go: date, HEAD, power, verdict, the user's exact words, gap/doc decisions, bugs filed. -->

### Stage 1: V-E00 framework self-test
- Launched 2026-10-16, HEAD `edcf889`, battery. First attempt: the checklist was only in chat and the user couldn't see it in the dialog, so the stage was redone with the checklist in the option previews.
- Verdict: **MATCH** (scene, HUD and keys). The box is ticked in `todo_visual_confirmation.md`. The window was closed by the agent after the verdict.

### Stage 2: V-E01 mesh asset load
- Launched 2026-10-16, HEAD `edcf889`, battery.
- Verdict: **MATCH**. The box is ticked.

### Stage 3: V-E02 Fibonacci orbit sampling
- Launched 2026-10-16, HEAD `edcf889`, battery. Run 1 at the default 500 ms; run 2 with `--delay-ms 1500`.
- User report (with screenshot): "still gets stuck". The window showed `step 64 / 64  level 0 'per-pose'  delay 0 ms  running`. Per-pose items look right in the screenshot: blue orbit sphere, orange poses, dark raw dots, red `unavailable: multi-distance-…`, spacing graph, readout `level 'per-pose' R 0.3747 poses 64 relaxSeed 1337`, invariants 5 ok / 0 red / 1 n/a (the n/a is the tour check, n/a by design at per-pose).
- Findings (from code; shell-wide, so they affect every E-example):
  - **SH-1 delay stuck at 0:** `NudgeDelay(-1)` doubles `delayMs_`, and 0×2 = 0, so once `+` has driven the delay to 0 ms, `−` can never raise it again (`StepPlayer.cpp:125-132`). Not covered by `test_step_player.cpp:347-352`.
  - **SH-2 'running' at the end:** the status line shows only `PAUSED|running` (`ExampleShell.cpp:275`), so it says `running` after auto-advance has stopped at the last step (`StepPlayer.cpp:104`, `ExampleShell.cpp:531`).
  - UX note: `+` = faster (halve the delay) and `−` = slower. That's the reverse of what a user may expect, and it's how the delay got to 0.
- Run 3 (`--delay-ms 1500`): the user's screenshot shows `step 64 / 64  delay 94 ms` (= `+` pressed 4×) and "nothing changed". Per-pose finished correctly, with all 64 poses on screen. A headless smoke run confirms the start delay is honoured (`delay_ms` 500 / 1500 in the snapshot JSON).
- **User finding (2026-10-16):** "those commands were not shown in the keys menu, so how is a user expected to know?" Agreed. The on-screen hint is only `H keys   TAB panels`. The H card (`ExampleShell.cpp:232-237`) says `+ / - halve / double the delay` (doesn't say + = faster) and `[ / ] step level` (doesn't say how many levels or their names). Nothing signals the end of a level or what to do next.
  - **SH-3:** add an always-visible hint line: `level i/N '<name>'   ] next level   Home replay   H all keys`.
  - **SH-4:** at the end of a level, show `done: press ] for '<next level>' or Home to replay`.
  - **SH-5:** the help card says `+ faster  - slower` and lists the level names.
- Levels 1–2 (`per-relax-iteration`, `per-pose-tour`) are **not checked yet**.
- Screenshots from run 3 (the user drove it): level 0 and level 2 (tour) match. Level 2 shows the pink-bordered inset with the bunny and the tour check `[ok] step 63 -> final pose 63`. Level 1 was not shown. Further findings: the H card sat on the bottom edge and cut the bottom-centre readout (a stray `le…`); the status line had no backing, so spheres showed through it; the narration said `tour pose = 63 / 63` while the status said `step 64 / 64`; the maximize button was disabled.
- **Fixed 2026-10-16 (user: "fix ofc")**, all in the shared shell unless noted:
  - SH-1 `StepPlayer::NudgeDelay`: a ladder `500 → … → 7.8125 → 0` that `-` walks back up. `kSmallestNudgedDelayMs` is new; `test_step_player.cpp` covers 0→non-zero, a round trip from 500, and a round trip from 1500.
  - SH-2: the status line shows `done` on the last step (`PAUSED` still wins).
  - SH-3: an always-visible hint line `level i/N '<name>'  [ ] change level  Space pause  N/B step  - slower + faster  Home replay  H all keys  F11 fullscreen  TAB panels`, with a short fallback for narrow windows. Levels are 1-based on screen (`level 1/3`); `--step-level` stays 0-based.
  - SH-4: at the end of a level, a yellow hint `done -- press ] for level 2/3 '<next>', or Home to replay this level`.
  - SH-5: the help card says `- slower / + faster`, lists every level by name, is centred (no longer cuts the bottom readouts), and is clipped to its box.
  - SH-6: dark backing boxes behind the status line and the hint line.
  - SH-7: the window is resizable (maximize works, min 960×600); `F11` toggles borderless fullscreen. Resize goes through the existing `IsWindowResized` → `ComputeHudLayout` + `view->OnResize` path.
  - E02 `FibonacciOrbitModel`: `tour pose` is 1-based (`64 / 64`).
- Checks after the fix: the unit tests step_player (411 checks), hud_layout, example_overlay_layout, panel_text_fitting, example_noalloc and fibonacci_orbit_model all exit 0. `--verify-all-levels`: 12/13 E-examples VERIFY OK. **V-E09 is VERIFY FAILED from data, not this change**: the default run `model1_soft_ce_20261006-090712` has no dataset hash in its manifest (`e09_fingerprint_chain` UNBOUND) and no per-epoch metrics. To look at in stage 10. The snapshots at the end of level 1 and on the tour level were viewed by the agent: the new status, hint, done-hint and `tour pose 12 / 64` render correctly.
- **Not yet in-window:** resizing, F11, and the centred H card (smoke mode can't press keys). For the user to check on the rerun.
- **Fullscreen in the other 22 windows:** none sets `FLAG_WINDOW_RESIZABLE` or reads `GetScreenWidth`; their HUDs use fixed pixels. Planned per demo as Group B is reached (pending the user's call on batching).
- Verdict: _pending_
- Later on 2026-10-16 (after "fix ofc" and "enhance this, it has so many loose ends, it is important for me that this work is clean"): added the E02 relax paths (iterations 0..k), the HUD UI scale (+ `--window WxH`), and outward-rounded scissors. Tests are green and 12/13 verify OK at 1280×720. **The HUD scale is broken above 1920×1080** (shell HUD ≈4× at scale 2). Halted mid-investigation at the owner's request. All detail is in the session file.
- Resumed 2026-10-16: fixed the HUD scale bug (rlMatrixMode before rlPopMatrix leaked the scale; see session file §8). Added a per-frame leak guard (red→green) and 14 `hud_scale_*` CTests. `ctest -L examples` 64/64; unit tests + manifest lint green. New: `e09-red-banner-unfitted`, `example-keys-docs-stale`. Next: the V-E02 live rerun (level 2 paths, level 3, F11, maximized).

### Stage 3 closed: V-E02 MATCH (2026-10-16)
- The owner's live rerun after the level-3 fixes: "ALL GOOD NOW". Details: session file §9–§10. Work-tree changes are on top of `8776b99` (the owner committed part of this work at 21:57); the rest is uncommitted.

### Stage 4: V-E03 camera ray generation
- Launched 2026-10-16, AC power.
- Verdict: _pending_


### Stage 4 closed: V-E03 MATCH (2026-10-16)
- Owner: "ALL GOOD".

### Stage 5: V-E04 candidate sweep
- Launched 2026-10-16, AC power.
- Verdict: _pending_

### Stage 5 closed: V-E04 MATCH (2026-10-17)
- Owner: "consider it good".

### Stage 6: V-E05 forced build & traverse
- Pre-check by the agent, then launch.
- Verdict: _pending_

### Stage 6 closed: V-E05 MATCH (2026-10-17)
- Owner: "its good" (redesigned demo).

### Stage 7: V-E06 collection loop
- Pre-check by the agent, then launch.
- Verdict: _pending_

### Stage 7 closed: V-E06 MATCH (2026-10-17)
- Owner: "i validate this step".

### Stage 8: V-E07 split gallery
- Pre-check by the agent (fixed `e07-numbering-and-placeholder`), then launch.
- Owner questions on the first run (2026-10-17): "does it still split on 1 of the 3 axes?" (level 1 yes; the family level adds 4 non-axis families), "can the plane rotate with the camera?" (view_depth / camera_frame do), "the camera never changed position, it just rotated from under the rabbit" (true: see `e07-cameras-all-under-mesh`), "by family you mean?", then: "its not exposing any visible interpretation ... no graph or anything to draw a conclusion from".
- Redesign (2026-10-17): `e07-no-conclusion-redesign`, `e07-cameras-all-under-mesh`, `e07-ranking-rows-overflow` (all fixed); design question `e07-free-oriented-contains-axis` logged. Model test 287 checks / 0 failures (VERIFY 32 steps, 160 checks, 128 pass, 32 n/a); overlay test 23188 / 0; renders at 960/1280/1920.
- Owner (after "planes facing the camera don't pay off on the bunny"): whether a plane works on one model affects nothing; the technique cannot be built around one 3D model. Agent retracted the claim, renamed the end line `on <mesh>: ...`, measured the 4 other meshes (elongated_diagonal: free_oriented 7/16 wins), logged `e07-ties-credited-to-axis`.
- Verdict: **MATCH** (owner: "mark this as done", 2026-10-17, AC, `17919ff` + work tree).

### Stage 9: V-E08 headroom audit
- Pre-check by the agent (2026-10-17): 5000 one-view steps (~42 min to the verdict), the shells level drew 0.000000 bars and "gain 100 %" when started on its own (history-dependent), an unlabeled 0.98..1.05 bar window, and nearly every line cut with "...". Fixed: `e08-5000-steps-unwatchable`, `e08-shell-level-history`, `e08-readability-redesign`; logged `panel-text-fitting-table-stale`.
- Owner questions: "is this for the axis split?" (yes: the 153 root X/Y/Z planes only), "inference vs static?" (oracle = perfect network, an upper bound; best constant / SAH = static; no network runs here), "at best 1% for depth, 0.69 for the other?" (no: 1% is the threshold, there is no depth in E08; per-distance ceilings 0.4x +2.20, 0.6x +0.83, 1.0x +0.68, 2.0x +1.03, 4.0x +1.57, 8.0x +1.08 %).
- Verdict: **MATCH** (owner: "ok mark it done", 2026-10-17).

### Stage 10: V-E09 training replay
- Pre-check (2026-10-17): every checked-in run is unbound (red by design); the default picked an older run by name sort; the radar was never shown (no bound run with predictions); levels wiped each other (a spurious red at level 2); text cut. Owner chose "recommended": fix the code, give the CTest fixture its own predictions (small, honest, green), and check visuals on the real M2 run (red, honest).
- Fixed: `e09-default-run-unbound` (decided + newest-by-timestamp), `e09-red-banner-unfitted`, `e09-levels-wipe-each-other`, `e09-radar-never-shown`, `e09-text-cut`; observation `e09-heldout-vs-val-accuracy` logged. Tests: model 106 / 0, overlay 23003 / 0, `ctest -L examples` 64/64.
- Owner: the unbound M2 run looked broken (red everywhere, paused at step 0, "no model loaded"). Fixed the shell re-pause (`shell-red-repauses-every-step`), then trained a bound demo run (`e09-bound-demo-run`): all green, 473 / 500 right.
- Verdict: **MATCH** (owner: "clean work mark as done", 2026-10-17).

### Stage 11: V-E10 inference rebuild
- Pre-check (2026-10-17): the "unavailable: runtime-inference-replay-runner" badge was stale (the runner was done 2026-10-16). Owner: "do the logical thing" -> E10 wired to the bound runtime model (`e10-stale-unavailable-claim`); finding: the model proposes ~the same split for every camera so the stabilizer keeps the frame-0 tree. Opened `e10-default-model-reproducible`, `model1-single-distance-out-of-range`.
- Owner: "not visually clear" -> timeline redesign (`e10-timeline-redesign`); questions on infer vs rebuild and tree vs SAH -> `e10-stage-labels-and-wording`.
- Verdict: **MATCH** (owner: "ok update todo and all that needs to be updated", 2026-10-17).
