# Plan: idea 100 with a usable-network rule on three view sets, the held-out far cap views included (idea 136, "idea 135 + cap")

**Plan Status:** CODED 2026-11-16 (code only; nothing built, trained or run). Owner decision 56 (`.ignore/owner_decisions.md`, item 56, 2026-11-16, multiple choice). Folder: `playground/136_occlusion_node_pruning_cap_usable/`. Pins and `tool_sha256` are empty strings: the run stops INCOMPLETE at the source stage until the main session records them.

**Idea:** 136, a variant of idea 135 (`playground/135_occlusion_node_pruning_far_usable/`), which is idea 134 plus a far-training-view test.

**Root or variant:** variant of 135 (and so of 134 and 100).

## 1. Why

Idea 135 tests each trained network on two view sets: the validation far poses (idea 134's view set) and the training split's far poses (the same distance shells as the held-out far cap views). In its full run (2026-11-16) idea 100's seed-1337 network on T100k_1 (tau 2.59e-06) passed both. On the held-out far cap views (idea 96's `cap_far_rows`, read by ideas 114, 121 and 122) the same network keeps every node, so the family stayed blocked (`playground/135_occlusion_node_pruning_far_usable/README.md`; owner decision 55).

Owner decision 56 (2026-11-16): the usable-network test must also run on the held-out far cap views themselves. This changes the choice of network, so a held-out view now helps choose a seed. The owner made that choice knowingly; it is logged in section 7.

## 2. Gate (idea 100's, unchanged)

The gate sentence is idea 100's, reached through idea 135's `far_usable_core.GATE` (idea 134's verbatim copy; a test checks it against idea 100's `node_core.GATE`). The GateSpec is idea 100's, loaded by path (`every tier`, minimum 3 units). Declared by the owner in the goal of 2026-11-13 (round 50); unchanged here. `cap_usable_core.DECLARED` says so.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of the node-pruning network (its kept tree nodes' groups, then exact back-face culling at the view's camera position) / that of exact back-face culling at the camera position alone, the median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed back to back. Per tier, a pooled A/A control (two separate uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported only.

The retries go in the verdict note; they do not move the gate.

## 3. The new rule (usable network, three view sets)

- **Validation test (idea 134, unchanged):** the validation views are the held-out far poses idea 100's tau uses (same split and far filter, the attempt's training seed). The walk at the attempt's tau gives the mask (kept groups plus non-removable groups). `usable_core.degenerate_reason` (idea 121's guard, from idea 134) must return ''.
- **Far training-view test (idea 135, unchanged):** the walk at the same tau on every training-split pose whose shell is in `far_shell_indices`. The same guard must return ''.
- **Held-out far cap view test (new, owner decision 56):** the walk at the same tau on idea 96's `cap_far_rows`, the rows the labels stage writes as `rows_cap` (features from the same poses file). The same guard must return ''.
- **All three must pass.** `cap_usable_core.usable_reason3` returns (combined, validation, far, cap); combined is '' only when all three are ''. Each attempt logs `degenerate_validation`, `degenerate_far_training` and `degenerate_cap`.
- **Retry:** the attempts for original seed `S` are `S`, then the fixed list in `configs/cap_usable_pruning.json` (1337 -> 1338, 1339, 1340; 2024 -> 2025, 2026, 2027; 7 -> 8, 9, 10; the same lists as idea 135 and idea 134). At most `max_retries = 3` retries, each logged. `usable_core.check_retry_map` rejects a retry that is an original seed or repeats.
- **Failure:** no usable attempt after the retries raises `Incomplete("BLOCKED: degenerate, ...")`. A mesh with no training pose at the far shells, or with no held-out cap view, also raises Incomplete. No verdict is read.
- **Layout (kept as idea 100's):** `05_train/<mesh>/seed<S>/node_net_seed<S>.onnx`, keyed by the original `S`; `state.json` stage `train`, `outputs.trained[m][S]` with idea 100's keys plus `train_seed`, `retries`, `attempts`, `far_training_views`, `cap_views`. Failed attempts sit in `seed<S>/attempt_seed<a>/`. Summary in `05_train/train_summary.md`; retries in the verdict note.

## 4. Stages

Idea 100's stages, in order, with the train stage changed (the rest are idea 100's functions, used as they are):

| # | stage | what |
|---:|---|---|
| 1 | source | this idea's pins (its scripts, idea 135's and idea 134's cores), then idea 100's source stage (idea 96's and idea 95's recorded outputs, read, not re-run) |
| 2 | tool | idea 100's tool at its pin, then `--self-check` |
| 3 | tree | idea 100's tree stage |
| 4 | labels | idea 100's labels stage (training poses and held-out far cap views) |
| 5 | train | this idea's: attempts, tau, the three walks, the combined verdict, the first usable attempt kept |
| 6 | masks | idea 100's masks stage |
| 7 | draw | idea 100's draw stage (RTX 3080, `--draws 512`) |
| 8 | score | idea 100's score stage (pooled A/A control, pooled worst-seed median, joint CI) |
| 9 | summary | the gate (GateSpec, one row per tier), retries in the note, `gate_summary.md` |

Reuse: `scripts/run_flow.py` is a copy of idea 135's flow with the train stage changed. Idea 135's flow is not imported, because its config, pins, output root and summary text are its own. Idea 135's `far_usable_core.py` and idea 134's `usable_core.py` are loaded by path, never edited or copied.

Pins: `configs/cap_usable_pruning.json` `pins` (this idea's two scripts, idea 135's core and idea 134's core) and `tool_sha256` (idea 100's tool) are empty strings. The run stops INCOMPLETE at the source stage until they are recorded.

## 5. Cost

About the same as idea 135 (about 70 min, the full run's stage times), plus one ONNX pass per attempt over the held-out far cap views of each mesh (their count is printed in the run's log; not measured yet). The retries multiply the train stage time by up to 4 per seed. Training is 8 CPU threads as in idea 100.

## 6. Tests and checks

`PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -p no:cacheprovider playground/136_occlusion_node_pruning_cap_usable/tests` (pure; no binary, no torch, no flow run). It checks:

- the three-part verdict: an all-keep cap mask fails the cap test alone while the validation and far tests pass; all three passing is usable; each view set alone is named; a shape mismatch raises;
- the gate sentence equals idea 100's, the GateSpec is idea 100's by value, the declared note names decision 56, and the README quotes the gate;
- the retry lists equal idea 135's and idea 134's, and idea 100's seeds have complete, collision-free lists;
- the config pins are empty strings, the stage order is idea 100's with train fifth, the train stage reads the labels stage's held-out cap rows and applies the three-part verdict, the idea 100 keys are written, nothing draws random numbers, no module ends with an assignment, and the launcher calls the integrity check and returns the flow's exit code.

## 7. What it does not say

- Only the cap test is new; the gate, the tool, the training settings and the seeds are idea 100's.
- **A held-out view now helps choose a network.** Idea 135's rule read no held-out cap view to choose a seed; this one does, by owner decision 56 (2026-11-16, item 56). The gate's measurement reads the same cap views as before. The choice is the owner's and is logged here.
- The far training-view test still reads poses the network was fit on; it is not a held-out test on its own.
- A retrained seed is a different network from idea 100's for that seed; idea 100's record is not changed.
- The tree, labels and draw are idea 100's, so the denominator is exact back-face culling at the camera point, which a renderer can do on the GPU for free.
- Nothing has been run. The verdict is unknown until a full run with pins filled and the RTX 3080 on AC power.

## 8. Execution log

- 2026-11-16 (main session): quick run INCOMPLETE as expected (one mesh), every stage ran, record VALID. Full run PASS 3/3: node pruning / back-face 0.9691 (CI upper 0.9725) at T100k, 0.9009 (0.9037) at T250k, 0.8193 (0.8302) at T500k, i.e. 3-18 % faster; pooled A/A 0.9996-1.0003, half-width 0.049-0.071 %. T100k_1 seed 1337: train seeds 1337, 1338, 1339 degenerate on the held-out far cap views, 1340 kept (3 retries). Hardware record INVALID (load during the train stage only). owner_decisions item 57.
