# Plan: idea 206, texture level prefetch with the network run only when the camera has moved

Status: PLAN, 2026-11-26. Folder `playground/206_mip_residency_on_demand/`. Ideas 192, 195 and 196 are read, never
edited. A COUNT, never a win (owner's multiple choice 2026-11-26: "Yes, count first, low priority").

## 1. Why

Idea 196: with a fast feedback baseline the learned prefetch is 2 to 3.3 times slower, because the network runs every
view. Idea 195: the level hysteresis rule P4 is the only rule below feedback on upload bytes (0.97 / 0.84 / 0.82) and on
stall bytes (0.76 / 0.61 / 0.67). The open question: how often must the network really run?

## 2. Method counted (arm `on_demand`)

Keep the pose of the last network run. At each view: if the camera has turned less than `theta` degrees AND moved less
than `d` (a fraction of the scene radius) since that pose, reuse the last decision (no network run); else run the
network and store the pose. The reused or new decision then goes through idea 195's level hysteresis (P) and the same
greedy plan step under the same byte budget.

Arms, all on the same views, same budget:
- `feedback`: idea 195's feedback plan (the fair baseline of idea 196).
- `every_view_P`: the network every view plus hysteresis (idea 195's best rule): the reference for what reuse costs.
- `on_demand`: grid of theta in {1, 2, 4, 8, 16} degrees and d in {0.5, 1, 2, 4} % of the scene radius, with idea 195's
  chosen P; one setting chosen on the tuning views only, then scored once.
- `on_demand_no_P`: the chosen setting without hysteresis (what the hysteresis adds).

## 3. Counted per tier (mean over meshes and model seeds, each as a ratio to `feedback`)

1. Decision cost per view: `run_fraction * t_net + t_plan`, against feedback's `t_plan_feedback`, with the three times
   read from idea 196's recorded per-part timings (pinned file, named in the summary). Also the plain run fraction.
2. Upload bytes.
3. Stall bytes (needed, not resident).

"Ahead on all three" (each ratio below 1 in every tier) is the condition, written here first, for proposing a timed
build to the owner. It is not a gate and not a win.

## 4. Data

Scoring views: NEW camera path seeds (never read by 192, 195 or 196), with the same textures and the same trained
networks; labels produced the way idea 195's label stage does. Tuning views: idea 195's tuning split. If new path seeds
cannot be produced with the existing networks, STOP and say so (do not score on views 195 already read).

## 5. Code

`scripts/on_demand_core.py` (pure numpy: the reuse rule, run mask, the decision table with reuse; no random numbers),
`scripts/run_flow.py` (source with pins -> labels -> tune -> count -> summary; the standard flow skeleton, measurement
gate `pins_match` as in idea 195), `configs/on_demand.json`, `tests/`, `run_all.bat` (calls `check_integrity.bat`),
`README.md`. Idea 195's `lookahead_core.py` and idea 192's modules are loaded by path and pinned by sha256. Network
scores are computed on the GPU (as idea 195 does); nothing is trained.

## 6. What a result means

Ahead on all three: put a timed build to the owner. Not ahead: record which of the three lost, and by how much the run
fraction would have to fall.
