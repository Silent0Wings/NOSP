# Plan: idea 100 with a usable-network rule on the far training views (idea 135, "idea 134b")

**Plan Status:** CODED 2026-11-15 (code only; nothing built, trained or run). Owner decisions 40d (idea 134) and 52 (`.ignore/owner_decisions.md`, 2026-11-15). Folder: `playground/135_occlusion_node_pruning_far_usable/`. Pins and `tool_sha256` are empty: the run stops INCOMPLETE at the source stage until the main session records them.

**Idea:** 135, a variant of idea 134 (`playground/134_occlusion_node_pruning_usable/`), which is idea 100 plus a usable-network rule.

**Root or variant:** variant of 134 (and so of 100).

## 1. Why

Idea 134 tests each trained network for "decides nothing" on its own validation views (the held-out tenth of the training poses, far filter). On mesh T100k_1, idea 100's seed-1337 network (tau 2.59e-06) passes that test. Downstream ideas 114, 121 and 122 test on the held-out far cap views, where the same network keeps every node, so 134 never retrained it (`playground/_output/134_occlusion_node_pruning_usable/full/05_train/train_summary.md`; owner decisions items 51 and 52). Owner decision 52: run the degenerate test on far views. The held-out far cap views are not used to choose a seed, so the far test reads the training split's far views instead: the training poses at the same distance shells (idea 95's `far_shell_indices`, the shells of idea 96's `cap_far_rows`).

## 2. Gate (idea 100's, unchanged)

The gate sentence is idea 134's verbatim copy of idea 100's (`scripts/far_usable_core.py` `GATE` is idea 134's `GATE`; a test checks it against idea 100's `node_core.GATE`). The GateSpec is idea 100's, loaded by path (`every tier`, minimum 3 units). Declared by the owner in the goal of 2026-11-13 (round 50); unchanged here.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of the node-pruning network (its kept tree nodes' groups, then exact back-face culling at the view's camera position) / that of exact back-face culling at the camera position alone, the median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed back to back. Per tier, a pooled A/A control (two separate uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported only.

The retries go in the verdict note; they do not move the gate.

## 3. The new rule (usable network, two views)

- **Validation test (idea 134, unchanged):** after training a seed's network, the validation views are the held-out far poses idea 100's tau uses (same split and far filter, the attempt's training seed). The walk at the attempt's tau gives the mask (kept groups plus non-removable groups). `usable_core.degenerate_reason` (idea 121's guard, from idea 134) must return ''.
- **Far training-view test (new):** the walk at the same tau on every training-split pose whose shell is in `far_shell_indices` (`far_usable_core.far_training_positions`, the training rows only). The same `degenerate_reason` must return ''.
- **Both must pass.** An attempt is usable only when the combined reason (`far_usable_core.usable_reason`) is ''. Both reasons are logged per attempt (`degenerate_validation`, `degenerate_far_training`).
- **Why the far test is on training poses:** the owner's decision 52 asks for the degenerate test on far views, but the held-out far cap views are the gated views and must not choose a seed. The training split's far poses are the same shells, so they show whether the network decides anything at far distances, without a held-out read. The cost: the network was fit on those poses, so a pass is weaker evidence than a held-out pass.
- **Retry:** the attempts for original seed `S` are `S`, then the fixed list in `configs/far_usable_pruning.json` (1337 -> 1338, 1339, 1340; 2024 -> 2025, 2026, 2027; 7 -> 8, 9, 10; the same lists as idea 134). At most `max_retries = 3` retries, each logged. The retry seeds pick the held-out split, so `usable_core.check_retry_map` rejects a retry that is an original seed or repeats.
- **Failure:** no usable attempt after the retries raises `Incomplete("BLOCKED: degenerate, ...")`. A mesh with no training pose at the far shells also raises Incomplete (the far test cannot be applied). No verdict is read.
- **Layout (kept as idea 100's):** `05_train/<mesh>/seed<S>/node_net_seed<S>.onnx`, keyed by the original `S`; `state.json` stage `train`, `outputs.trained[m][S]` with idea 100's keys (`onnx`, `tau`, losses, steps, threads) plus `train_seed`, `retries`, `attempts`, `far_training_views`. Failed attempts sit in `seed<S>/attempt_seed<a>/`. Summary in `05_train/train_summary.md`; retries in the verdict note.

## 4. Stages

Idea 100's stages, in order, with the train stage replaced by this idea's (the rest are idea 100's functions, used as they are):

| # | stage | what |
|---:|---|---|
| 1 | source | this idea's pins (its scripts, idea 134's `usable_core.py`), then idea 100's source stage (idea 96's and idea 95's recorded outputs, read, not re-run) |
| 2 | tool | idea 100's tool at its pin, then `--self-check` |
| 3 | tree | idea 100's tree stage |
| 4 | labels | idea 100's labels stage (training poses and held-out far cap views) |
| 5 | train | this idea's: attempts, tau, the two views' walks, the combined verdict, the first usable attempt kept |
| 6 | masks | idea 100's masks stage |
| 7 | draw | idea 100's draw stage (RTX 3080, `--draws 512`) |
| 8 | score | idea 100's score stage (pooled A/A control, pooled worst-seed median, joint CI) |
| 9 | summary | the gate (GateSpec, one row per tier), retries in the note, `gate_summary.md` |

Pins: `configs/far_usable_pruning.json` `pins` (this idea's two scripts and idea 134's `usable_core.py`) and `tool_sha256` (idea 100's tool) are empty strings. The run stops INCOMPLETE at the source stage until they are recorded.

## 5. Cost

Each attempt adds one ONNX inference pass over the training split's far poses per mesh (their count is printed in the run's log; not measured yet). The retries multiply the train stage time by up to 4 per seed. Training is 8 CPU threads as in idea 100.

## 6. Tests and checks

`PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -p no:cacheprovider playground/135_occlusion_node_pruning_far_usable/tests` (pure; no binary, no torch, no flow run). It checks:

- the gate sentence equals idea 100's, the GateSpec is idea 100's by value, and the README quotes the gate;
- the retry lists equal idea 134's, and idea 100's seeds have complete, collision-free lists;
- the far-training positions follow the training order and the far shells, and are empty when no training pose is far;
- the combined verdict: a fixture network that keeps every node on the far views but decides on the near validation views is judged degenerate (far reason), while idea 134's validation test alone passes it; a network deciding on both view sets is usable; each degenerate case names its view set; a shape mismatch raises;
- the config pins are empty strings or 64-character hex; the stage order is idea 100's with train fifth; the train stage reads no held-out cap view and applies both guards; the idea 100 keys are written; nothing in this idea draws random numbers; no module ends with an assignment; the launcher calls the integrity check and returns the flow's exit code.

## 7. What it does not say

- Only the two-view rule is new. The gate, the tool, the training settings and the seeds are idea 100's.
- The far training-view test reads poses the network was fit on. It is not a held-out test: a network that passes it can still keep everything on the held-out far cap views. Whether it does is for the held-out gate and the downstream guards (ideas 114, 121, 122) to say, not this idea.
- A retrained seed is a different network from idea 100's for that seed; idea 100's record is not changed.
- The tree, labels and draw are idea 100's, so the denominator is exact back-face culling at the camera point, which a renderer can do on the GPU for free.
- Nothing has been run. The verdict is unknown until a full run with pins filled and the RTX 3080 on AC power.

## 8. Execution log

- 2026-11-15: coded (`scripts/far_usable_core.py`, `scripts/run_flow.py`, `configs/far_usable_pruning.json`, `tests/test_far_usable_pruning.py`, `run_all.bat`, `README.md`). Not built, not run, not pinned.

- 2026-11-16 (main session): full run from the start, PASS 3/3: node pruning / back-face 0.9688 (CI upper 0.9722) at T100k, 0.9007 (0.9035) at T250k, 0.8196 (0.8305) at T500k, i.e. 3-18 % faster; pooled A/A 0.9997-0.9999, half-width 0.046-0.050 %. Hardware record INVALID (one load sample at 18:37:21Z, 31.4 %, desktop-app git, before training). train_summary: every seed usable at the first try, so T100k_1 seed 1337 kept (tau 2.59e-06); the far-training-view test missed it. Owner asked (owner_decisions item 55).
