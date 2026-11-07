# Implementation Plan: Idea 56's classifier in wall-clock traversal time (idea 58)

**Feature Name:** `classifier-wall-clock-idea`
**Plan Status:** 🟢 Built, no full run (2026-11-06). Small tests only; the full run waits for the owner's reboot (owner_decisions.md round 3, items 3-4).
**Backlog entry:** none yet. This build could not edit `.ignore/todo/todo.md`. The owner should add `classifier-wall-clock-idea` with a `**Playground:**` line and a high-priority full-run sub-task.
**Playground:** `playground/58_classifier_wall_clock/`
**Isolation:** a separate idea. No file of another idea, `playground/_shared/`, `tools/training/`, `src/`, `include/`, `tests/` or `CMakeLists.txt` changes. They are imported or called. **One edit outside the folder is still needed:** the `add_subdirectory` block in section 4, Stage 1, which this build was not allowed to make.

---

## 1. Problem Statement & Scope

Idea 56 passed its gate on the proxy Ct * boxTests + Ci * triTests. On its unseen-direction test split (`cap_holdout`: 972 views, 162 directions x 6 shells) the classifier's chosen trees cost 0.99459 / 0.99641 / 0.99773 x SAH (seeds 1337 / 7 / 42) and beat the best constant cell, candidate 73. The cost-basis audit found that the proxy tracks wall clock (Pearson 0.988-0.991 per family), but a gain of 0.2-0.5 % is close to timing noise. So this idea times the same trees on the same views and rays, and gates the wall clock.

### 1.1 Gate (owner, 2026-11-06, `.ignore/owner_decisions.md` "Owner decisions, round 2 (2026-11-06)" item 1)

> idea 56's classifier, on every seed of idea 56's unseen-direction test split: pooled wall-clock classifier / pooled wall-clock SAH < 1, the upper bound of its 95 % CI < 1, and the upper bound of the same CI on pooled classifier / pooled best-constant-tree wall clock < 1.

Timing (item 2, part of the gate):

> traversal only. Cost-basis audit kernel (uncounted, single thread, same rays as idea 56), 20 warm-up + 50 timed repeats per view, median per view, the arms alternating per view. Preflight must pass on AC. Classifier inference time is reported, not gated.

Outcomes (round 4, item 3):

> PASS starts a new idea, gate declared first, that measures the classifier inside the runtime path including inference. FAIL closes the classifier line; idea 56 stays a proxy-only PASS.

- GateSpec: every `seed`, min 3. Criteria `ratio_vs_sah < 1`, `ratio_vs_sah_ci_upper < 1`, `ratio_vs_constant_ci_upper < 1`. `model_scored`; `baseline_nested` (idea 56's rejected pick is the SAH tree, and the constant cell is a pick it can make).
- **CI: idea 56's, on wall clock.** `classifier_core.ratio_ci` and `split_bootstrap_draws` from idea 56, imported and pinned by sha256. It is a percentile bootstrap that resamples whole directions, with the same draws for every arm and seed. Settings: 95 %, 10000 resamples, seed 20261105. Both the level and the seed are checked against idea 56's config.

### 1.2 Premise checks (2026-11-06, before the flow was written)

- **No existing binary times a named tree.** `nosp_cost_basis_audit` (`src/tools/CostBasisAudit{,Main}.cpp`) has the uncounted kernel, but `RunCostBasisAudit` draws its (view, candidate) pairs from a splitmix stream, and the CLI has no pair list. It also never times the SAH tree. Other timers do not fit either: `BM_BunnyLatency_TreeQuery` uses 16 fixed orbit views and 9 planes, `spp_build_timer` times nosp_structsel entrants, `nosp_cost_calibration` times the gradient kernels, and `nosp_runtime_replay` times its scripted paths. No Python binding to `nosp_core` exists.
- **The playground allows idea-local C++.** AGENTS.md says an idea includes "any idea-local C++ under `cpp/`", and ideas 34-39, 41, 47, 52, 54 and 55 have it. Each is wired by one `add_subdirectory` block in the root `CMakeLists.txt`. Idea 55's comment calls that block "the only edit outside the folder".
- **The tool reproduces idea 56.** `cwc_arm_timer` was compiled outside the repo, in a scratch folder, with the canonical build's flags (`/W4 /permissive- /WX`, from `build/compile_commands.json`) and linked against `build/nosp_core.lib`. It compiled clean. Run on 6 and on 30 gate views, seed 7, under both schedules, it matched for every arm: the counted proxy equalled the dataset's stored cost bit for bit, the box and triangle counts equalled the labeler's scorer, and the proxy equalled idea 56's `arms.json` to print precision.
- **Wall time.** 30 gate views x 3 arms at 20 + 50 passes took 4.0 s, about 1.2-1.4 ms per pass on the near shells. Scaled up, that is about 130 s per seed and 6.5 min for three. The inference timing adds about 10 s and the probe and preflight 1-2 min, so about 10 min in all.
- **Idea 56's inputs are on disk and consistent.** The full verdict is PASS 3/3, and integrity C5 on idea 56 is OK. `state.json` holds the 972 gate views, constant 73, and the three cap graphs, whose sha256 is recorded in the verdict's predictions. Each of `picks.json` and `arms.json` covers every gate view per seed. The quick-mode test reruns the graphs on 12 views and they reproduce `picks.json`.

### 1.3 Non-Goals

- No retraining, no new views, no new candidates.
- No build time and no inference charged to any arm. Inference is reported only, as the owner's gate says.
- No tuning of the pass counts, the schedule or the CI.

## 2. Principles & Golden Rules

- Every number is measured (rule 9). The tool times real trees on real rays. The picks come from running idea 56's graphs, and the run refuses unless they equal idea 56's own picks.
- The timed trees are proved to be idea 56's: per tree, the counted proxy is checked against the dataset, the scorer and `arms.json`.
- One decision path: `GATE_SPEC.evaluate` then `ctx.decide_gate` (rule 8, integrity C4).
- No timing off AC or on a loud machine. The preflight (P3: battery is FAIL), the tool's own AC check and a load sample afterwards each end the run INCOMPLETE with no number kept. This is the pattern of ideas 51 and 55.

## 3. Baseline State

Idea 56 is complete (PASS 3/3, `_output/56_classifier_vs_sah/full/`). Before this build, no flow timed its trees.

## 4. Staged Implementation

### Stage 1: The timing tool (done, except the root wiring)
- `cpp/src/cwc_arm_timer.cpp` takes `view,arm,candidate` rows (candidate -1 is the SAH tree) and builds every tree of a view before it times any. The kernel is `TraverseRay<false>` over the view's ray grid, with the audit's warm-up, repeat and median loop. Two schedules: `blocks` (the audit's loop per arm, the default) and `rounds` (one pass per arm in turn). Each row also gets a counted pass, a dataset parity flag and a scorer parity flag. Power is read at start and end, and the tool exits 3 off AC unless `--allow-battery` is passed.
- `cpp/CMakeLists.txt` links `nosp_core` and compiles `src/tools/PowerStatusWin.cpp` in place.
- [ ] **Owner or parent session:** add this to the root `CMakeLists.txt`, after idea 55's block, then `cmake --build build --target cwc_arm_timer`:

```cmake
# Playground idea 58 (classifier-wall-clock): all of its code lives under the idea folder
# (one tool, cwc_arm_timer, linking nosp_core). This is the only edit outside the folder.
option(NOSP_BUILD_PLAYGROUND_X58 "Build playground idea 58 (classifier wall clock)" ON)
if(NOSP_BUILD_PLAYGROUND_X58 AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/58_classifier_wall_clock/cpp/CMakeLists.txt")
    add_subdirectory(playground/58_classifier_wall_clock/cpp)
endif()
```

It also registers the CTest `cwc_flow_py`, which is this idea's pytest suite.

### Stage 2: Flow (done)
- `scripts/wallclock_core.py` handles the arms and timer files and their checks. It computes the ratios with idea 56's CI, and the inference clock.
- `scripts/run_flow.py` runs the stages `inputs`, `inference`, `timing` and `summary` on `pipeline.Pipeline`. It pins idea 56's `classifier_core.py`, idea 51's `rank_candidates.py` and idea 55's `quiet_timing.py` by sha256. Params carry the sha256 of idea 56's outputs and of `tools/bench/preflight.py`, so a new idea 56 run re-runs this flow.
- `configs/wall_clock.json` holds the seeds, arms, passes, schedule, thresholds and CI settings.

### Stage 3: Verification (done, except the full run)
- [x] `tests/test_classifier_wall_clock.py`: 32 tests. They cover the arms rotation and both file formats, the refusal checks, and idea 56's CI on the timed columns. Gate decisions are checked for a PASS, a FAIL where the classifier beats SAH but not the best constant tree, and a FAIL from a slow or missing seed. The timing stage's refusals are tested for preflight, battery and load. The summary stage is run end to end, and so are the inputs and inference stages on idea 56's real run. The two tool tests run where the binary is built.
- [x] `integrity.py 58_classifier_wall_clock`: not BROKEN.
- [ ] **Owner to confirm before the run:** that `blocks` is the meant reading of "the arms alternating per view" (README, "How timing is done").
- [ ] **HIGH PRIORITY (owner, after the reboot, in the queued batch after the break-even rerun):** `playground\58_classifier_wall_clock\run_all.bat`, about 10 min on AC. Then run `tools/docs/build_ideas_docs.py` again.

## 5. Risks

- A new run of idea 56 rewrites its outputs. This flow then re-runs on the new ones, and refuses if idea 56 is no longer a full PASS.
- A `nosp_datagen` rebuild that regenerates idea 56's dataset changes its bytes. The flow then refuses (ERROR) until idea 56 is re-run on the new dataset.
- The `inputs` stage requires idea 56's verdict to pass integrity C5. If a tool idea 56 recorded (`nosp_datagen`, `nosp_pred_eval`, `x38_family_tree`) is rebuilt, that verdict turns BROKEN and this flow refuses until idea 56 is re-run. Build only the new target (`--target cwc_arm_timer`).
- The preflight needs PowerShell, which is hung until the reboot. Until then the flow ends INCOMPLETE at its timing stage, by design.
- The gain to detect is 0.2-0.5 %. A CI that straddles 1 is a FAIL by the owner's gate, not a reason to add repeats.

## 6. Execution log

- **2026-11-07, `classifier-wall-clock-full-run`:** FAIL 0/3 (full run 2026-11-07 at 964781b5, preflight PASS on AC, foreign load after the timing 4.6 %, timing valid, integrity exit 0). Wall clock classifier / SAH: 0.99928 (CI upper 1.00800), 0.99427 (1.00586), 1.00458 (1.01129) for seeds 1337, 7, 42; classifier / best constant: 0.99254 (1.00165), 1.00414 (1.01382), 1.00791 (1.01510). Proxy was 0.99459, 0.99641, 0.99773 x SAH. Inference 15.9-16.9 us per pick, about 2.5-2.9 % of the classifier's traversal. By the round 4 rule fixed before the run, the classifier line closes and idea 56 stays a proxy-only PASS. Raw: `playground/_output/58_classifier_wall_clock/full/03_timing/` (timer CSVs and logs per seed, `timing.json` with the preflight and the load after); run log `.ignore/benchmark_results/post_reboot_2026-11-07/idea58.log`.
