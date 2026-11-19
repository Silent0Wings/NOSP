# Plan: idea 92's GPU draw question, decided by one pooled statistic (idea 93)

**Plan Status:** DONE 2026-11-12: PASS (pooled median 0.982, CI upper 0.985).

**Source:** owner round 43. Backlog: `pooled-gpu-draw`. Folder: `playground/93_pooled_gpu_draw/`.

## 1. Why

Idea 92 timed idea 89's network kept meshes against its exact back-face kept meshes on the RTX 3080, 512 draws per timer query, and ended BLOCKED three times: with 35 separate per-mesh A/A controls, one to three fail in every run, the last time on a quiet machine. Its reported figures (net / back-face median 0.984-0.986) say the network mesh is about 1.5 % cheaper, which the owner considers worth having (round 43). This idea asks the same question once, over all 35 meshes, with one pooled A/A control.

## 2. Gate (declared before any code or run)

Declared by the owner on 2026-11-11 (round 43, multiple choice), before any code or run of this idea.

for the median over idea 89's 35 gated meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of idea 89's network arm / that of its exact back-face arm, the median over the meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions, resampled jointly across the meshes, < 1, with two draws of one mesh never timed back to back. A pooled A/A control, the median over the same meshes of two separate uploads of the full mesh, must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if fewer than 35 meshes are drawn, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: `every` `run` (one aggregate row, `_shared/gate_spec.py`'s `RUN_UNIT`), 1 unit expected, `model_scored=True`. Row criteria: `median_ratio_vs_backface < 1`, `ci_upper_vs_backface < 1`. Each mesh's own ratio, CI and A/A are reported, never gated.

[ambigious] [need revision] (round 43 items 4 and 5) The worst seed is taken per mesh before the median; the bootstrap resamples the 36 shared cap direction ids jointly across meshes and recomputes the worst-seed ratios and the median in each resample. Idea 89's hole limit is not gated; its 4 meshes over 10 % are named in the summary.

Caveat (round 43 item 3): idea 92's reported median was seen before this gate. This is a confirmation on fresh timing, not a blind test.

## 3. Recipe (fixed before any run)

Idea 92's recipe, tool and inputs, unchanged except:
- **Order seed 20261123** (idea 92: 20261122), so the timing is fresh, not a replay.
- **No build:** idea 92's tool (`build-variants/x92/bin/nosp_x92_gpu_batched.exe`) is called by path, pinned to idea 92's recorded sha256; a rebuild would change it, so this flow checks the pin and runs `--self-check` only.
- **Scoring:** per mesh, seed and arm, the per-view median ns per draw from the tool's `PREFIX_draw.csv` (as idea 92). Per mesh m and seed s, `r[m,s] = sum(net) / sum(backface)` over the far cap views; `w[m] = max_s r[m,s]`; the statistic is `median_m w[m]`. The CI: idea 56's `split_bootstrap_draws(36, 10000, 20261109)` positions into the shared sorted direction ids; per resample, each mesh's sums over the drawn directions give `w[m]`, then the median; percentile 2.5 / 97.5. The A/A: `a[m] = sum(full_b) / sum(full)`, median over meshes, the same draws.
- N = 512, 5 warm-up and 20 timed rounds, 3 seeds (1337, 2024, 7), RTX 3080, AC power, through `playground\run_measured.bat`.

Quick mode: idea 89's cheapest gated mesh, one seed, 3 timed rounds, never a verdict.

## 4. Reported, not gated

Per mesh: worst-seed net / back-face with its CI, the A/A ratio and half-width, net / full and back-face / full, kept triangles, the submission-bound flag (idea 92's), the 4 meshes over idea 89's hole limit. Pooled: back-face / full and net / full medians with CIs; the median excluding the 4 hole meshes.

## 5. Interfaces (frozen)

- `scripts/pooled_core.py` (numpy only, no import of another idea): `GATE`, `DECLARED`, `GATE_SPEC`, `direction_sums`, `pooled_median_ci`, `pooled_control`.
- `scripts/run_flow.py`: loads idea 92's `run_flow.py` by path (pinned), points its `CFG` at `configs/pooled.json`, reuses its `pins_stage`, `inputs_stage` and `draw_stage`, and adds its own `tool` (pin and self-check, no build), `score` and `summary` stages.
- `configs/pooled.json`: idea 92's `batched.json` with `order_seed` 20261123, idea 92's flow, core and config pinned, and `hole_limit` 0.10; the hole meshes are read from idea 89's scores (through its `state.json`) by a `check` stage before the draw, which also checks that every mesh shares one direction set (audit S1 and S2).

## 6. Limits

As idea 92: one GPU model, the default material, a fixed resolution, a trivial shader, hot buffers. A pooled median says the typical mesh gains; it does not say every mesh does, and 2 to 3 meshes sat at or above 1 in idea 92.

## 7. Execution log

2026-11-12, full run (owner round 44 goal): **PASS**. The GPU-aware watcher (busy cores < 1.5, RTX 3080 < 5 %) reported QUIET after 181 s; `run_measured.bat`: VALID (AC, Performance plan, foreign load 5.7 %, NVIDIA idle at the start). All 35 meshes drawn on the RTX 3080, about 27 minutes. Gated: the median over the meshes of each mesh's worst-seed net / back-face ratio 0.9818, CI 0.9792-0.9853. Pooled A/A 0.9999, half-width 0.023 %. Reported: net / full 0.944; back-face / full 0.983; net / back-face without the 4 hole meshes 0.955 (CI upper 0.962). Per mesh (never gated): below 1 on 28 of 35, from 0.153 to 1.004. Reading: on the RTX 3080 the network kept mesh draws about 1.8 % faster than the exact back-face kept mesh for the typical mesh; the gain is large on interior and clutter meshes and near zero on lowpoly ones, and 4 meshes have holes over idea 89's 10 % limit. Nothing graduates without the owner.

2026-11-12, quick run: every stage through `score` ran on the RTX 3080 (high_depth_complexity, one seed, 3 rounds); INCOMPLETE on the one-mesh, 3-round A/A control (half-width 3.1 %), as expected of a quick run, never a verdict.

2026-11-11: built by the main session, not run (standing build-only rule; the run is `run-pooled-gpu-draw`). An independent read-only audit found no S0; fixed: one S1 (idea 89's scores were read only after the draw, with no catch: now a `check` stage before the draw, path from idea 89's state.json, INCOMPLETE on failure) and three S2 (the shared direction set is checked before the draw; a pin mismatch of idea 92's flow no longer exits at import, the pins stage ends the run; the config test covers every key idea 92 reads at import). 13 unit tests pass, `--list` and `--describe-gate` work, static integrity OK. Wiring check, not a verdict (the score code on idea 92's run 3 output, no timing): pooled median 0.984 (CI 0.981-0.987), pooled A/A 1.00002 (half-width 0.02 %); without the 4 hole meshes 0.952. The per-mesh ratios have a gap between 0.952 and 0.984, so the median is sensitive to which meshes are counted. Of idea 89's 5 meshes over the hole limit, 4 are drawn here (organic_5b4bf076 is demoted).

2026-11-11: gate declared by the owner (round 43).
