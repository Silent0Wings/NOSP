# 143_structure_table_more_meshes

**Status: CODED, NOT RUN.** Written 2026-11-16 (owner request). No build, no flow run, no result. A run ends INCOMPLETE
(exit 3) until idea 141's tool `nosp_x141_decision_timing` is built.

**Gate: owner proposal accepted, item 64** (owner_decisions, 2026-11-16). The headroom-aware gate decides; idea 65's
criterion is printed beside it as a reported "original gate reading".

- **Plan:** [`.ignore/implementation/plan_structure_table_more_meshes.md`](../../.ignore/implementation/plan_structure_table_more_meshes.md)
- **Lineage:** a variant of idea 65 (structure bucket table). It reads idea 72's recorded panel, and it calls idea 141's
  `scripts/decision_timing.py` and C++ tool by path. Idea 65's folder and verdict are not touched.
- **Rules:** [`../PLAYGROUND_RULES.md`](../PLAYGROUND_RULES.md)

## Why (owner finding, 2026-11-16)

Idea 65 ended FAIL 2/6: the direction table is 5 % and 14 % cheaper than the best single structure on the bunny and ties
on the two dragons, with only 3 meshes. The table had a fixed size (96 cells), no check of whether a mesh had anything to
win, an untimed lookup, and empty cells filled from a neighbour.

## Idea

A table picks one prebuilt structure per view from the camera's direction cell and distance band. This rework:

1. **More meshes.** The 9 meshes idea 72 measured (240 directions x 6 shells, 8 structures counted per view). Its recorded
   costs are read; nothing is measured again. `rungholt` was skipped by idea 72 and is listed as not measured.
2. **Headroom first.** Before any table, per mesh and split: the per-view ceiling (the cheapest structure on every view)
   over the best single structure. The value on the **training** views marks a unit `no_headroom` when it is above 0.97
   (the gate's 3 %); the held-out value is reported. No-headroom units get their own table in the summary.
3. **A table sized by the data.** Candidates: 1, 2, 3, 4, 6 or 8 cells per cube face side, times 1, 2, 3 or 6 distance
   bands. The rule reads training-view positions only, never a cost: take the candidate with the most keys whose 10th
   percentile of training views per non-empty key is at least 12 and whose share of keys with no training view is at
   most 25 %. A tie keeps fewer bands.
4. **A defined fallback.** A key with fewer than 12 training views (empty keys included) has no answer; its views take the
   best single structure. The share of views served by each path (table, best single) is reported per unit.
5. **An O(1) lookup, timed and counted.** The table is written in idea 141's file format and timed by its tool (arms
   `table` and `single`, native, median ns per view). The tool's answers must equal the Python lookup on the same
   float32 poses. On the bunny the summary gives the counted ratio: (walk + lookup) / (best single's walk + constant),
   each view's counted cost priced at idea 55's recorded time per unit.

Reported, not gated: the same table with idea 65's nearest-cell fill, and idea 65's fixed 96-cell table.

## Gate (owner proposal accepted, item 64)

Gate: owner proposal accepted, item 64 (owner_decisions, 2026-11-16). In `configs/table.json` and as `GATE` /
`GATE_SPEC` in `scripts/run_flow.py`:

> for every mesh (the 9 measured meshes of idea 72's panel) and every split (interleaved, cap_holdout): pooled table cost / pooled best-single-structure cost on the held-out views <= 0.97 where the unit has headroom on seen directions (interleaved, per-view ceiling on the training views <= 0.97), and <= 1.0 (do no harm) for a unit with no headroom and for every cap_holdout unit

- `GateSpec`: every mesh x split, 18 units, one criterion `excess_vs_limit <= 0`, where `excess_vs_limit` is the
  unit's table / best single minus the unit's own limit. A missing or NaN ratio fails.
- **Limit 0.97 (kind `gain`):** an interleaved unit whose per-view ceiling on the **training** views is at most 0.97.
- **Limit 1.0 (kind `do_no_harm`):** a unit marked `no_headroom`, and every `cap_holdout` unit. The held-out cap has no
  training view by design, so the best-single fallback serves it and the ratio is exactly 1.0. These units are reported
  with their kind and limit.
- The headroom mark reads training views only; no held-out cost picks a unit's limit.
- Baseline: the best single structure of the same training views. The 95 % bootstrap CI over whole directions is
  reported, as in idea 65.
- The limits are in the config under `gate_proposal` (`gain_max_ratio`, `harm_max_ratio`, `do_no_harm_splits`).

**Original gate reading (reported, not the verdict).** Idea 65's criterion over the same 18 units (`original_gate` in
the config):

> for every mesh (the 9 measured meshes of idea 72's panel) and every split (interleaved, cap_holdout): pooled table cost / pooled best-single-structure cost on the held-out views <= 0.97

The summary prints it as "original gate reading (idea 65's criterion, not the verdict)" with its would-be pass count.
Under it a correct fallback (exactly 1.0) fails, which is why the owner replaced it.

## Stages (`scripts/run_flow.py`)

| Stage | What |
|---|---|
| `inputs` | idea 72's pose lists and `costs.npz` per mesh, counts and shell order checked, mesh sha256, pins |
| `headroom` | per mesh x split: ceiling / best single on training and held-out views; `no_headroom` marks |
| `score` | per mesh x split: size the table, fit on training views, score held-out views, CI; writes the table and pose files |
| `timing` | idea 141's tool on every unit: lookup ns, parity check, counted ratio on the bunny |
| `summary` | `gate_summary.md`: the gate, the original gate reading, headroom, sizes, path shares, reported arms, lookup time |

## What it does not say

- Costs are counted, from idea 72's record. A structure rejected on a view is charged that view's default SAH cost; the
  count of such entries is reported per mesh.
- Idea 72 has 240 directions per mesh, idea 65 had 1000. The table is smaller where the data is thinner; that is the rule
  working, not a like-for-like repeat of idea 65.
- Time per unit exists for the bunny only (idea 55). The default SAH has no record and is priced as `flatbvh-sah`;
  `lbvh` has none, so a unit that picks it reports the counted ratio as not available. Other meshes report the lookup
  time only.
- The structures' memory and one-time builds are not counted.

## Before a run (main session)

1. Gate: done. Owner proposal accepted, item 64 (2026-11-16); nothing to confirm.
2. Build idea 141's tool: `playground\141_selection_calibrated_fallback\cpp\build_tool.bat`, then its `--self-check`.
3. The three pins in `configs/table.json` (idea 72's `03_score/scores.json`, idea 141's `decision_timing.py`, the
   built exe) were filled by the main session. Re-pin if any of those files changes.
4. `run_all.bat --quick` (3 meshes, wiring only), then `run_all.bat`.

## Tests

`PYTHONDONTWRITEBYTECODE=1 tools/training/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider playground/143_structure_table_more_meshes/tests`
(45 tests, pass, 2026-11-16).

## Log

- 2026-11-16, owner request: folder created as a rework of idea 65 (more meshes, headroom first, data-sized table,
  best-single fallback, timed and counted lookup). Code and tests only; nothing built or run.
- 2026-11-16, owner decision (owner_decisions item 64): the proposal is the deciding gate. `GATE`, `GATE_SPEC` and the
  decision rows use the per-unit limits (0.97 with headroom on interleaved, 1.0 do-no-harm otherwise); idea 65's
  criterion is printed as the original gate reading. Config, flow, core, tests, README and plan updated. Nothing built
  or run.
