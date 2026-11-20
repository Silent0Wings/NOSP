# Open questions (as of 2026-10-07)

Questions this session raised and did not resolve. Each one gives what is known (with evidence), what would settle it, and the backlog entry that owns it, if any. Planned work that is already scoped lives in `.ignore/todo/todo.md`; this file holds only what is still **unknown or undecided**.

Status tags: **UNMEASURED** (no data yet) · **UNEXPLAINED** (data exists, cause unknown) · **UNVERIFIED** (claimed, not checked) · **DECISION** (needs the user).

---

## ★ Most problematic issues (fill in the solutions)
Ranked by impact. Each has the problem, what we already know, search terms, and a **Solution** slot to paste the fix into.

### P1. The full build is broken right now
- **Problem:** `cmake --build build` fails: `OverlayLayout.hpp:473` uses an undeclared `kShellRowNames`, and `MeshAssetExample.cpp:38-201` uses an undeclared `MeshAssetBadgeLines` / `kMeshAssetBadgeW`. This looks like an agent's half-finished overlay edit. Until fixed, every test run risks using stale binaries.
- **Search:** not an online problem. Find the agent or edit that owns these files and finish or revert it.
- **Solution:**
- **Note (2026-11-09):** the symbols named here now exist: `MeshAssetBadgeLines` is declared at `include/nosp/render/example/OverlayLayout.hpp:260`, and `kShellRowNames` no longer appears in `include/` or `src/`. Whether the full build is clean was not re-run for this note. `owner_decisions.md` does not answer this item.

### P2. Measuring real GPU time per draw pass in raylib (OpenGL 3.3) (ANSWERED: todo gpu-timer-queries-demo, DONE 2026-10-11.)
- **Backlog entry:** `gpu-timer-queries-demo` (todo.md, 2026-10-07).
- **Problem:** `glFinish` timing inflates the cost (196 ms vs 18 ms frames). We need non-blocking GPU timer queries.
- **Known:**
  - `libraylib.a` exports `glfwGetProcAddress` and glad pointers such as `glad_glQueryCounter` and `glad_glGetQueryObjectui64v`;
  - `DrawMesh` issues its draw immediately (not batched);
  - nested `GL_TIME_ELAPSED` queries are illegal, so use `GL_TIMESTAMP` via `glQueryCounter` with a ring of queries read 2+ frames later.
- **Search:** `raylib rlgl glQueryCounter GL_TIMESTAMP`, `OpenGL timer query ring buffer avoid stall`, `glad function pointers access from raylib application`.
- **Solution (received 2026-10-07, not yet applied or measured):**
  - Replace `glFinish` timing with OpenGL timer queries. Read the results 1–2 frames late (check `GL_QUERY_RESULT_AVAILABLE`) so the pipeline never stalls.
  - Nested `GL_TIME_ELAPSED` queries are not allowed. To time the bunny pass inside the whole frame, use `GL_TIMESTAMP` markers (`glQueryCounter`) at pass boundaries, in a ring of 4–8 frames.
  - Time each pass: grid, bunnies, sub-volumes, HUD, and the whole frame. Flush raylib's batch (`rlDrawRenderBatchActive`) before each marker, because grid and HUD are batched until `EndDrawing`.
  - Report the median over many frames. Keep `glFinish` only as a separately labelled "forced-sync completion latency".
  - **Verified locally:** `libraylib.a` exports `glfwGetProcAddress` and the glad pointers (`glad_glQueryCounter`, `glad_glGetQueryObjectui64v`); `DrawMesh` issues its draw immediately (not batched); the context is GL 3.3, which has timer queries in core.

### P3. Frame time stuck at ~18 ms, and 1k slower than 10k, windowed with vsync off on an Intel iGPU (Windows 11) (CLOSED by owner 2026-11-20)
- **Backlog entry:** `frame-plateau-diagnosis` (todo.md, 2026-10-07).
- **Problem:** Total frame time doesn't follow the number of draws (500–2,000) and isn't explained by the timed phases. 1k instances give 25–68 ms against 17 ms at 10k.
- **Search:** `Windows DWM compositor frame pacing windowed OpenGL vsync off`, `Intel iGPU power state low load frame time higher`, `glfwSwapInterval 0 still capped windowed Windows`.
- **Solution (received 2026-10-07, not yet applied or measured):**
  - **Reading:** the timed CPU phases are 3–4 ms, yet frames take about 18 ms, so roughly 14 ms comes from something untimed. In ranked order, that is:
    1. GPU work in untimed passes (grid, HUD text, bunnies) that completes asynchronously;
    2. DWM or vsync pacing on present;
    3. iGPU driver queue depth (2–3 frames), which moves the wait into whatever call blocks next;
    4. untimed CPU draw calls.

    The no-cap case (72–75 ms) is the only one where real cost exceeds that floor.
  - **Fact checked 2026-10-07:** the display is **60 Hz** (16.7 ms per refresh; Intel Graphics, 2880×1800). The demo uses `SetTargetFPS(0)` and never sets `FLAG_VSYNC_HINT`, so 18 ms sits close to one refresh interval. That makes compositor pacing (hypothesis 2) plausible even without vsync.
  - **Tests, in order:**
    1. per-pass GPU timer queries (P2); a GPU sum of ≥ 14 ms confirms hypothesis 1;
    2. a test build with `glFinish` at the end of each CPU phase, checking whether the phases then sum to about 18 ms;
    3. 500 instances with vsync explicitly off (`glfwSwapInterval(0)`);
    4. exclusive fullscreen, or a borderless DWM flip-model window;
    5. a frame-time histogram: clusters at 16.7 / 33.3 ms mean vsync or pacing, a smooth spread means GPU cost.

### P4. An ODR violation that only fails in unoptimised builds
- **Problem:** `BackendTypeToString` / `CalculateSpeedupFactor` are defined `inline` in `ReportExporter.hpp:194,229` and again out of line in `AutomatedReportExporter.cpp:908,938`. Builds without a build type fail to link `nosp_app` with "multiple definition"; Release (-O3) hides it.
- **Note (2026-11-09):** `ReportExporter.hpp` no longer exists. `include/nosp/benchmark/AutomatedReportExporter.hpp` now only declares both functions (lines 384 and 395), and `src/benchmark/AutomatedReportExporter.cpp` defines each once (lines 1075 and 1105). The unoptimised link was not re-run for this note.
- **Search:** `C++ inline function and non-inline definition same name multiple definition only in debug`, `ODR violation detection GCC -fno-inline` / `-Wodr` / `-flto`.
- **Solution:**

### P5. Timing-budget tests flake under `ctest -j 8`
- **Problem:** `orbit_rig` (`test_orbit_rig.cpp:483`, `ms < 5.0`) and `optimal_slice_evaluator` (`:568`) fail intermittently under parallel load, and pass alone.
- **Note (2026-11-09):** the owner accepted `RUN_SERIAL` with no fixture (`owner_decisions.md`, Round 8, 2026-11-05, `test-suite-load-flakiness`), but kept the entry open until `induced-load-rerun` is green. The induced-load test was not green on 2026-11-05 (same file, "Goal progress"), so this stays open.
- **Search:** `CTest RUN_SERIAL vs RESOURCE_LOCK performance tests`, `best practice wall-clock assertions in unit tests`, `ctest label exclude perf tests`.
- **Solution:**

### P6. Benchmark/demo windows steal focus and react to the user's typing (CLOSED by owner 2026-11-20)
- **Problem:** every bench run opens a raylib window that takes keyboard focus; a keypress corrupted one run. Keys are now ignored in bench mode, but the windows still pop up over the user's work.
- **Search:** `raylib FLAG_WINDOW_UNFOCUSED`, `raylib FLAG_WINDOW_HIDDEN render offscreen`, `GLFW create window without focus Windows`, `raylib headless rendering RenderTexture benchmark`.
- **Solution:**

### P7. A stopped background job keeps running (Git Bash on Windows) (CLOSED by owner 2026-11-20)
- **Problem:** stopping the background shell left its loop alive, and it kept launching demo windows. It had to be killed by PID tree.
- **Search:** `Git Bash background process child not killed Windows`, `taskkill /T process tree MSYS bash`, `bash trap kill children on exit Windows`.
- **Solution:**

### P8. Text width measurement without a window (raylib default font) (CLOSED by owner 2026-11-20)
- **Problem:** HUD layout tests need text widths headless, but `MeasureText` needs the default font, which needs a window. We currently use a calibrated upper bound, and panel text is still cut mid-glyph.
- **Search:** `raylib MeasureText without InitWindow`, `raylib default font glyph advance table`, `LoadFontDefault headless`.
- **Solution:**

### P9. Does raylib `TakeScreenshot` honour directory paths? (CLOSED by owner 2026-11-20)
- **Problem:** the other demos' `--smoke-shot` uses `TakeScreenshot`; some raylib versions keep only the file name and write to the working directory. This is unverified in our vendored version.
- **Search:** `raylib TakeScreenshot GetFileName path ignored`, `raylib export screen to path LoadImageFromScreen ExportImage`.
- **Solution:**

---

---

## A. Neural-index demo performance
Source: `.ignore/benchmark_results/neural_index_demo_bunny_instances.md` and `_raw.txt` (35 runs).

### A1. What is the real per-frame GPU cost of the bunny draws? (ANSWERED 2026-10-11 on an AMD Radeon iGPU; Intel 155U still unmeasured)
- **Result (2026-10-11, `--bench-gpu timer`, evidence `benchmark_results/neural_index_demo_bunny_instances.md` §4):** on the AMD Ryzen 9 5900HS iGPU (Radeon), one bunny draw costs **7.8 us** of pipelined GPU time, linear from 500 to 10,000 draws (fit 7.899 us/draw, R^2 1.0000); bunny draws are over 99 % of the in-frame GPU time; the frame is GPU-bound (GPU period = Total Frame within 0.1 ms). Bench-mode frames since `a9cb701` (2026-10-08) draw the bunnies twice (the no-cull loop), so a bench Total Frame from after that commit overstates an interactive frame; the 2026-10-07 Intel numbers below predate the loop and are not affected. The Intel numbers below were not re-measured: different machine.
- **Backlog entry:** `gpu-timer-queries-demo` (todo.md, 2026-10-07).
- **Known:**
  - Forcing `glFinish` around the draws gives 26 / 62 / 196 / 534 ms for 500 / 1,000 / 2,000 / 10,000 bunnies.
  - Unsynchronised frames drawing 2,000 bunnies take about 18 ms in total.
  - So the synced numbers are upper bounds for a serialised GPU, not the pipelined cost.
- **Would settle it:** GL timer queries (`GL_TIME_ELAPSED`) around the draw loop, read back one or two frames later so the pipeline is not stalled.
- **Owner:** none yet.

### A2. What bounds Total Frame at about 18 ms when the cap is 500–2,000? (UNEXPLAINED)
- **Note (2026-10-11):** the plateau does not appear on the AMD Ryzen 9 5900HS iGPU (Total Frame p50 8.5 / 16.3 / 32.1 ms at caps 500 / 1,000 / 2,000, GPU-bound; evidence §4.2). It is a property of the Intel 155U setup; diagnose it there.
- **Backlog entry:** `frame-plateau-diagnosis` (todo.md, 2026-10-07).
- **Known:**
  - At 10k, caps of 500, 1,000 and 2,000 give 17.8 / 19.3 / 17.9 ms; no cap gives 72–75 ms.
  - The measured CPU phases sum to about 3–4 ms, and Present to under 1 ms.
- **Candidates:** GPU throughput, compositor (DWM) pacing, driver queue depth, or unmeasured work in the frame (`DrawGrid`, HUD text, `DrawSubVolume`).
- **Would settle it:** timer queries (A1) plus a CPU timer around the un-timed draw calls; a run in exclusive fullscreen to remove the compositor.
- **Owner:** none yet.

### A3. Why is Total Frame at 1k higher and noisier than at 10k? (HYPOTHESES, untested)
- **Backlog entry:** `frame-plateau-diagnosis` (test 6). The separate `frame-time-1k-anomaly` entry was removed on 2026-10-07: its overdraw premise is false, because instance scale is 0.5–1.5 regardless of count (`SceneGenerator.cpp:84-85`) and 10k draws twice as many bunnies, so coverage predicts 1k is *faster*. The remaining hypotheses are GPU frequency scaling and pacing.
- **Known:**
  - Per-run means at 1k are 25–68 ms, against 16.5–18.1 ms at 10k (cap 2,000).
  - The timed phases at 1k sum to under 5 ms, so most of the frame is not attributed.
- **Hypotheses (untested):**
  - fill-rate: each bunny may cover more of the screen at 1k;
  - GPU power state: lower load may let the iGPU down-clock.
- **Would settle it:** timer queries (A1); a run with the 1k scene scaled to the 10k instance size; an on-screen pixel-coverage count.
- **Received solution (2026-10-07, not measured):**
  - **Leading hypotheses:**
    - overdraw / screen coverage: fill-rate cost follows pixels shaded, not instance count, so if 1k bunnies cover more screen they cost more per frame;
    - GPU frequency scaling (DVFS): a lighter or bursty load leaves the iGPU at low clocks and flipping between them, which would explain the 1k noise; 10k holds it at a steady high clock;
    - measurement: GPU work shows up as unattributed time, and swap or vsync multiples could explain the 1k swings.
  - **Tests:** per-pass GPU timers (P2); fix the bunny's on-screen size equal in both scenes; log per-frame coverage (projected bbox area ÷ screen area); log the GPU clock (Intel GPA / HWiNFO / Task Manager); 1k with a dummy extra GPU load (if it gets faster and steadier, the cause is DVFS); compare the GPU-time sum with wall frame time.
  - **Not applicable here:** the received text mentions a "shadow pass". This demo has none; its passes are grid, bunnies, sub-volumes and HUD.
- **Owner:** none yet.

### A4. Is view-depth really a net loss at 10k? (ANSWERED 2026-11-04 on the AMD Ryzen 9 5900HS: yes at 10k, not at 1k)
- **Result (2026-11-04, `nosp_view_depth_ab` under `run_measured`, VALID, evidence `benchmark_results/view_depth_ab/report.md`):** threshold fixed in advance at max(0.05 ms, 5 % of the view-depth-off median), which is **0.05 ms** at both scales. The verdict is on SetView + Query, comparing 15 per-repeat medians per mode; a verdict needs the whole CI past the threshold.
  - **10,000 instances: real loss.** 0.3039 ms off, 0.3989 ms on, **+0.0950 ms**, 95 % CI [+0.0895, +0.0980], MWU p = 3.4e-06.
  - **1,000 instances: indistinguishable at the threshold.** 0.0210 ms off, 0.0412 ms on, **+0.0202 ms**, 95 % CI [+0.0200, +0.0203], MWU p = 2.7e-06. The CI excludes 0, so the cost is real, but it is below the threshold.
  - **Split (descriptive):** at 10k, SetView costs +0.2890 ms and Query saves 0.1937 ms. At 1k, +0.0297 ms and 0.0094 ms.
  - **Still pure overhead here:** parity and determinism PASS, so view-depth returns the same visible set in both modes. The +0.095 ms is close to the windowed +0.11 ms below. One machine only (A7).
- **Backlog entry:** `view-depth-headless-ab-benchmark` (todo.md, 2026-10-07).
- **Known:**
  - Index Query + Set View: 0.77 ms with view-depth off vs 0.88 ms with it on.
  - The spreads are large: the off configuration rests on 2 repeats, and Set View with view-depth on ranges 0.40–0.70 ms.
- **Would settle it:** about 10 repeats per mode, or a headless micro-benchmark of `SetView` + `Query` over the same poses (no window, no GPU noise).
- **Received method (2026-10-07, not run):**
  - **Harness:** a headless micro-benchmark with no GL context:
    - a fixed, seeded set of 200–1,000 poses, the same poses for both modes;
    - warm-up first;
    - alternate A/B/A/B over 20–30 repeats, so drift and background load cannot favour one mode;
    - pin the thread, use the same power plan, time batches of queries, and keep the per-repeat median plus the full distribution.
  - **Analysis:**
    - compare medians;
    - Mann–Whitney U;
    - a bootstrap 95 % CI (10,000 resamples) on the difference in medians: if the CI excludes 0, the effect is real;
    - fix a practical threshold beforehand (e.g. 0.05 ms or 5 %).
  - **Fact that narrows "net loss" for this demo:** the received text says to weigh view-depth's cost against fewer candidates reaching rendering. Here the index's visible set is always **identical** to the oracle's (exact parity), so view-depth cannot reduce the candidate count. Any extra cost is pure overhead in this demo. That changes only once a predictor that can return a different set is in place.
- **Owner:** none yet.

### A5. What should the demo's camera path be so that culling actually happens? (PROPOSAL received; DECISION)
- **Backlog entry:** `culling-camera-paths` (todo.md, 2026-10-07).
- **Known:** in every run, all instances are visible on every frame, because the auto-fitted orbit keeps the whole scene in view. The demo currently shows "return everything", not culling.
- **Options:**
  - orbit closer than the auto-fit radius;
  - fly-through paths inside the cluster;
  - a narrower FOV.
- **Received proposal (2026-10-07):**
  - **Primary:** an interior fly-through (a spline through the dense cluster) with a narrow FOV of 30–45° and tight near/far planes, smooth translation, 10–30 s.
  - **Secondary:** a fixed position with a narrow-FOV pan (about 30°), to isolate angular culling.
  - **Keep the current auto-fit orbit as the baseline:** expected visible fraction ≈ 1, no speedup.
  - **Metrics per frame:**
    - visible fraction `N_vis / N_total` (ground truth from `BruteForceIndex`);
    - speedup `T_no-cull / T_with-cull`;
    - index precision and recall against the oracle, and the index query overhead.
  - **Caveat for this codebase:** the indices do **frustum** culling only. The proposal's occlusion-culling parts do not apply unless an occlusion stage is added. Precision and recall are 1.0 by construction today, because parity with the oracle is exact; they become meaningful once a learned predictor replaces the heuristic (`neural-index-real-predictor`).
- **Owner:** none yet. It relates to `neural-index-real-predictor` and `test-scene-generator`.

### A6. Why does `glFinish` cost grow faster than draw count? (NOT REPRODUCED on the AMD iGPU 2026-10-11; Intel-specific, open at low priority)
- **Result (2026-10-11, evidence §4.2-4.3):** on the AMD Radeon iGPU both the pipelined cost (per-draw ratio cap 2000 / cap 500 = 1.002 <= 1.25, the rule in `tools/bench/gpu_timer_a6.py`) and the forced-sync cost (x2.03 then x1.95) are **linear**. The superlinearity was seen only on the Intel 155U, so this run neither confirms nor refutes the received explanation for it. **RTX 3080 on the same laptop (evidence §5): no verdict possible** -- the GPU is starved by CPU draw submission in every configuration (e.g. 4.4 ms GPU vs 6.7 ms CPU submit at cap 2000), so the timestamp interval measures submission; the naive ratio 1.988 is an artifact. See `.ignore/HARDWARE_ENVIRONMENT_WARNING.md`. Closing it needs the same `--bench-gpu timer` + `finish` runs on the Intel machine (`cross-gpu-transfer-benchmark`).
- **Backlog entry:** `gpu-timer-queries-demo` (todo.md, 2026-10-07).
- **Known:** 2× the draws gives 2.4× the time (500 → 1,000), then 3.2× (1,000 → 2,000).
- **Candidates:** power-state ramp, memory pressure, driver batching.
- **Would settle it:** only worth pursuing if A1 shows the pipelined cost behaves the same way.
- **Received explanation (2026-10-07):** `glFinish` forces a full CPU–GPU sync and drains every pending batch, so what it times includes driver work:
  - command-buffer validation and finalisation;
  - submission thresholds;
  - power-state ramps on the iGPU;
  - shared-memory and cache effects.

  These can grow faster than linearly with draw count even when the GPU's raster cost is near-linear. The Khronos performance wiki makes the same point: draw time is not proportional to the number of things drawn.
- **Interpretation:** treat the 2.4× / 3.2× growth as synchronisation and driver overhead, not GPU cost.
- **Confirmation step:** A1's pipelined timer queries. If pipelined GPU time scales about linearly with draws, A6 is closed as a measurement artifact; if it is also superlinear, look at fill rate, overdraw or bandwidth next.

### A7. Do any of these numbers transfer to other machines? (UNMEASURED)
- **Backlog entry:** `cross-gpu-transfer-benchmark` (todo.md, 2026-10-07).
- **Known:** everything was measured on one laptop iGPU (Intel Core Ultra 7 155U, Intel Graphics driver 32.0.101.6881).
- **Would settle it:** the same commands on a discrete GPU.
- **Received procedure (2026-10-07):**
  - **Baseline:** Intel Core Ultra 7 155U iGPU, driver 32.0.101.6881, 60 Hz 2880×1800.
  - **Test:** run the identical executable, scene, resolution, window mode, vsync state and timing method on at least one discrete GPU (NVIDIA or AMD; ideally both).
  - **Control:**
    - power mode and plugged-in state;
    - thermal warm-up;
    - background load;
    - recorded driver versions.
  - **Measure:** at least 5 measured passes per GPU. Report mean, median, 1 % / 0.1 % low frame time, and SD or coefficient of variation, plus clocks, temperature and utilisation where available.
  - **Interpret:**
    - compare rankings and qualitative conclusions, not ratios;
    - never present an Intel-normalised ratio as hardware-independent;
    - different scaling by scene means the benchmark mixes bottlenecks.
  - **Acceptance:** the main ranking and conclusions hold on the tested GPUs; deviations are reported per GPU.
  - **Gap in our current method:** we run 3 passes, not 5, and record neither 1 % lows nor clocks.

---

## B. Claims made by other agents that I have not audited (UNVERIFIED)

| Entry | Claimed | Checked by me? |
|---|---|---|
| `e09-held-out-absence-invariant` | 3 absence checks restored; 3 fault injections go red; 6 invariants | No |
| `viewerpresets-orbit-adapter-unification` | private camera writer moved into SceneDraw, pixels identical, lint extended | No |
| `scenedraw-parity-evidence-correction` | parity report rewritten from measured numbers | Partly: its pixel counts (222 / 373 / 460) match my own measurement; the rest is unchecked |

- **Would settle it:** a swe-auditor pass over these three.

### B4. Do the other demos' `--smoke-shot` screenshots land at the path given? (UNVERIFIED)
- **Known:**
  - Raylib's `TakeScreenshot` is believed to keep only the file name and write to the working directory. I have not checked this against the vendored raylib source.
  - The parity agent's images did land in `base/` and `new/`, so either the belief is wrong or the agent worked around it.
  - The neural-index demo avoids the question by using `LoadImageFromScreen` + `ExportImage`.
- **Would settle it:** read `TakeScreenshot` in `external/raylib/src/rcore.c`, or run one demo with a sub-directory path.

### B5. Were the SceneDraw parity baselines really captured from the unmigrated code? (UNVERIFIABLE)
- **Known:** no commit separates the before and after states, so the claim cannot be checked after the fact. The measured diffs are consistent with it.
- **Would settle it:** nothing now. In future, commit before migrating.

---

## C. Decisions waiting on the user (DECISION)

Status 2026-11-20: items 1-3 answered by owner_decisions items 29-31; items 4-5 no longer apply (the named build folders and .dsh/sessions are gone); item 6 is Question 2.

1. **Mouse feel of the legacy demos:** keep the legacy profile (current), or switch to the examples' feel (left-drag only, faster, multiplicative zoom)? It is a one-line change per demo.
2. **The four entries ticked too early** (`demo-scenedraw-helper-migration`, `invariant-not-applicable-status`, `example-hud-overlay-layout`, `neural-index-demo-bunny-instances`): untick them now, or wait for `followup-backlog-tick-correction`? The HUD entry's done condition is not met.
3. **Missing backlog entries:** should these get entries?
   - the `nosp_app` link failure: `ReportExporter.hpp:194,229` (inline; that header has since been renamed, see P4) vs `AutomatedReportExporter.cpp:908,938`; it only fails in builds without a build type;
   - the orbit allocation guard (audit W5).
4. **Older build trees** (`build-b` … `build-f`, `build_bench`, `build-bench`, `build-tracy`, `build-metric`, `build_test`, `build_meshtest`, `build-guardtest`, `build-w1-*`): keep or delete? They were not covered by any audit.
5. **`.dsh/` contents other than `sessions/`**, and committing the deletion of the 4 tracked `.dsh/sessions` files: no git command has been run.
6. **CLOSED by owner 2026-11-20.** **The dispatch tooling** (`.ignore/agent_patches/dispatch.ps1`): it writes probe files into the repo on every run, and they were re-created after deletion. Redirect it, or stop using it?

---

## D. Blocked or not started (known gaps, no unknowns)
For completeness. These are scoped in `todo.md` but have no progress:
- **Not started:**
  - `hud-overlay-rects-single-source`;
  - `example-panel-text-fitting`;
  - `followup-backlog-tick-correction`;
  - `e12-backend-table-column-layout`;
  - `example-pfa-counts-pinned-all`;
  - `perf-budget-tests-serial`: the `orbit_rig` and `optimal_slice_evaluator` timing flakes remain;
  - `dispatch-debris-cleanup`: about 2 GB of build trees and the debris files are still present.
- **Blocked:** `section-i-examples-closure-gate`, which waits on `pipeline-e2e-acceptance-suite`, which does not exist yet.
- **Known limitation:** E09's ONNX stamp check reads a fixed asset, not one produced by the run (needs `dataset-fingerprint-chain`).
