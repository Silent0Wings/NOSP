# Plan: idea 100 with a usable-network rule (idea 134, "idea 100b")

**Plan Status:** CODED 2026-11-15 (code only; nothing built, trained or run). Owner decision 40d (`.ignore/owner_decisions.md`, 2026-11-15). Folder: `playground/134_occlusion_node_pruning_usable/`. Pins empty: the run stops INCOMPLETE at source until the main session records them.

**Idea:** 134, a variant of idea 100 (`playground/100_occlusion_node_pruning/`). Parent: idea 100 (its one-line description names it first; lineage not run, see section 7).

**Root or variant:** variant of 100.

## 1. Why

Idea 100's seed-1337 network on mesh T100k_1 keeps every cell (tau 2.59e-06; a constant output). Ideas 121 and 122 read idea 100's networks and their network-must-decide guard (the mask is the complement of the removable cells, keeps or drops everything, is the same on every view, or has more than 90 % of its views on one mask) blocked that run. The owner decided: same as idea 100, plus a rule that retrains a degenerate seed with a fixed next seed, so the networks ideas 121, 122 and 125 read are usable.

## 2. Gate (idea 100's, unchanged)

The gate is idea 100's gate sentence, copied verbatim (`scripts/usable_core.py` `GATE`; a test checks it against idea 100's `node_core.GATE`). The GateSpec is idea 100's, loaded by path (`every tier`, minimum 3 units). Declared by the owner in the goal of 2026-11-13 (round 50); unchanged here.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of the node-pruning network (its kept tree nodes' groups, then exact back-face culling at the view's camera position) / that of exact back-face culling at the camera position alone, the median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed back to back. Per tier, a pooled A/A control (two separate uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported only.

Only the usable-network rule (section 3) is new. The retries go in the verdict note; they do not move the gate.

## 3. The new rule (usable network)

- Trigger: after training a seed's network, the seed's validation views are the held-out far poses idea 100's tau uses (the same split and far filter as idea 100's train stage, computed with the attempt's training seed). The walk at the attempt's tau gives the mask (kept groups plus non-removable groups).
- Test: `usable_core.degenerate_reason(mask, removable)`, idea 121's guard with the same wording (copied; idea 121 reads these networks, so idea 134 does not import idea 121). Non-empty reason = degenerate.
- Retry: the attempts for original seed `S` are `S`, then the fixed list in `configs/usable_pruning.json`: `1337 -> 1338, 1339, 1340`; `2024 -> 2025, 2026, 2027`; `7 -> 8, 9, 10`. At most `max_retries = 3` retries. The first usable attempt is kept.
- Failure: no usable attempt after the retries raises `Incomplete("BLOCKED: degenerate, ...")`. No verdict is read.
- Layout (kept as idea 100's): `05_train/<mesh>/seed<S>/node_net_seed<S>.onnx`, keyed by the original `S`; `state.json` stage `train`, `outputs.trained[m][S]` with idea 100's keys (`onnx`, `tau`, losses, steps, threads) plus `train_seed`, `retries`, `attempts`. Failed attempts sit in `seed<S>/attempt_seed<a>/`. A summary table in `05_train/train_summary.md`; the retries in the verdict note.
- Check of the retry lists before any training: every original seed has a list of at least `max_retries` entries, no retry is an original seed, and no retry seed appears twice (`usable_core.check_retry_map`). The retry seeds also pick the held-out split, so a repeated seed would repeat a split.

## 4. Stages

Idea 100's stage functions are reused, loaded by path (`scripts/run_flow.py` loads idea 100's `run_flow.py` as `idea100_flow`; nothing is copied or edited):

| # | stage | source |
|---|---|---|
| 1 | source | this idea's pins (its scripts, `tool_sha256`), then idea 100's source stage |
| 2 | tool | idea 100's tool stage (its pin, `--self-check`) |
| 3 | tree | idea 100's tree stage |
| 4 | labels | idea 100's labels stage |
| 5 | train | **new**: usable-network rule, section 3 |
| 6 | masks | idea 100's masks stage (reads `trained[m][S].onnx` and `.tau`) |
| 7 | draw | idea 100's draw stage |
| 8 | score | idea 100's score stage |
| 9 | summary | new: the gate (GateSpec from idea 100), the retries in the note, `gate_summary.md` |

The train stage is the 5th, so the folder stays `05_train`.

## 5. Cost

Idea 100's cost plus retraining: a seed that is degenerate costs up to 3 more trainings (at most 4 per seed, typically 1). Training runs 3000 steps full batch on CPU (8 threads) per attempt, as idea 100. The cost is not measured; no run has been made. The GPU draw is unchanged (512 draws, 20 timed rounds, 3 tiers, 9 meshes).

## 6. Tests and checks

- `playground/134_occlusion_node_pruning_usable/tests/test_usable_pruning.py`: pure (numpy, the JSON config, the usable_core functions, text of idea 100's node_core and of run_flow.py, parsed not imported). Run with `PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -p no:cacheprovider playground/134_occlusion_node_pruning_usable/tests` (22 tests).
- No random draw in the new code (draws stay in idea 100's `split_holdout` and `train_node_net`, called as they are).
- Config pins and `tool_sha256` are empty strings (tests accept empty or 64-char hex).

## 7. What it does not say

- Only the usable-network rule is new. Everything else is idea 100's: its source runs, its tool, its training settings, seeds, gate, draws and score.
- The retries change the network for a degenerate seed. A retrained seed has another held-out split and another network. Idea 100's record stays as it is.
- The guard uses the seed's own validation views. A few such views can trip "same on every view".
- Not done here (outside this coding task): the catalog entry for idea 134 (`doc/ideas/catalog.json`), the lineage graph run (rule 12: parent idea 100), the `.ignore/todo` entry, the owner-decision record, and any build, training, run or git step.
- The verdict's code hash covers this idea's `scripts/`; idea 100's stage functions run from idea 100's files, pinned in idea 100's config.
- No measured results. The gate has not been checked on any run.

## 8. Execution log

- 2026-11-15: folder `playground/134_occlusion_node_pruning_usable/` coded (configs, scripts, tests, run_all.bat, README). Tests run: pure, 22 tests.

2026-11-15 (main session): pinned (no build: idea 100's tool), quick run (wiring only). PASS 2026-11-15 (full run, hardware record VALID), 3/3 (idea 100's gate): learned / back-face 0.9688 (CI upper 0.9723) at T100k, 0.9002 (0.9032) at T250k, 0.8193 (0.8301) at T500k, i.e. 3-18 % faster; A/A 0.9997-0.9999. BUT the usable-network rule never fired (retries: none): T100k_1 seed 1337 kept tau 2.59e-06, the same network that blocked 114, 115, 121 and 122. The rule tests each network on its own validation views (where it decides), while the downstream guards test the held-out far cap views (where it keeps every node), so 134 reproduces idea 100 and does NOT unblock the family. Fix needed (owner): run the degenerate test on the same held-out far cap views the downstream ideas use (idea 134b).
