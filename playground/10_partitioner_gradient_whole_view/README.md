# 10_partitioner_gradient_whole_view

**Status: IMPLEMENTED — quick (smoke) pass runs end to end; no full run yet.**

Idea 10 is variant A of the "partitioner gradient": **the cell IS the whole view**.
For every (camera pose, orientation, depth level) the tool records which cached spatial
partitioning structure is cheapest for the *whole* mesh, under two strictly separated
workloads — `W_ray` (triangle ray traversal, `Ct*nodeTests + Ci*triTests`) and `W_cull`
(frustum culling, `Cn*nodeTests + Co*objectTests`) — and this folder turns those
measurements into the **Gate 1** tournament table and the keep/drop decision.

> **Verdict status (2026-10-16):** the on-disk full verdict (PASS 1/2, 2026-10-09) predates the integrity check (no provenance) and is **unverified**. Read it with its pooled numbers: the PASS comes from ONE depth level of ONE workload — `W_cull` best level **5.02 %** — while `W_cull` pooled is **0.84 %** (< the 1 % threshold) and `W_ray` is **0.0 %** with flat share 1.0 (no view dependence). "PASS" here does not mean the idea works. A full re-run is queued as `playground-full-rerun-idea-10`; whether this "at least one level / at least one workload" gate is re-declared is an owner decision (rule 4).

**Gate (declared before results):** `Gate 1: variant A (whole-view) has complete rows for both workloads (W_ray, W_cull) and its net oracle gain 1 - C_oracle(with overhead)/C_globalBest >= 1% on at least one depth level in at least one workload; otherwise the pair is NOTHING TO LEARN and the idea is a recorded FAIL (exit 4), never an ERROR`

The gate text is fixed in this README (rule 4 of `../PLAYGROUND_RULES.md`) and is the
identical string the flow puts in `verdict.json` (`GATE` in `scripts/run_flow.py`). It does
not move to fit a result: a "NOTHING TO LEARN" outcome is a **FAIL with the numbers
recorded**, not an error.

## Layout

```
run_all.bat                        the only entry point (exit code = gate decision)
README.md                          this file
scripts/run_flow.py                the Pipeline declaration (collect -> tournament -> plots -> decide)
scripts/plot_partitioner_gradient.py  gradient maps + tables; also the flow's table readers
```

No `configs/` is needed: the Gate 1 thresholds are module constants in
`scripts/run_flow.py` (`NET_GAIN_MIN = 1 %`, `FLAT_TOLERANCE = 0.5 %`) and are written into
`04_gate1_decision/gate1_rules.json` so every run records the thresholds it used.

All output is written under `playground/_output/10_partitioner_gradient_whole_view/<mode>/`:

```
<mode>/verdict.json            the decision (gate, passed/total, key metrics, detail)
<mode>/state.json              resume state
<mode>/01_collect/             nosp_partitioner_gradient --variant whole-view --workload both
                               (manifest.json, bucket_table.json, cells.csv, costs.csv, records.bin)
<mode>/02_tournament/          tournament.md + tournament.json (the C++ computed rules)
<mode>/03_plots/               gradient_*_d<L>.png / .txt, margin_*_d<L>.png, win_share.csv,
                               gradient_summary.md, plots_status.json
<mode>/04_gate1_decision/      gate1_summary.md + gate1_rules.json (the four Gate 1 quantities,
                               the computed rules, the cross-check against the C++ tournament)
```

## How to run

```bat
cd playground\10_partitioner_gradient_whole_view

run_all.bat                rem full run: 6 depth levels x 1024 directions x 64^2 rays
run_all.bat --quick        rem smoke run: 2 depth levels x 16 directions x 16^2 rays, mode="quick"
run_all.bat --list         rem list the stages and their resume status
run_all.bat --from plots   rem re-run from a stage on (--only STAGE for developer mode)
```

Exit codes: `0` PASS, `4` FAIL (including the valid "nothing to learn" outcome), `3`
INCOMPLETE, `1` ERROR, `2` environment missing. `--quick` proves the wiring and **never
counts as a result** (rule 5): only a `"mode": "full"` run may be quoted as a gate result.

The PNG gradient maps need `matplotlib`, which the training venv does not have. The plot
script then degrades to the text tables, `win_share.csv` and `gradient_summary.md`, says so
in the log and in `plots_status.json`, and the flow keeps going. To also get the PNGs, point
`NOSP_PLOT_PY` at an interpreter that has matplotlib (`set NOSP_PLOT_PY=...\python.exe`); the
flow probes it and logs which interpreter it used.

## What the flow computes (and how it is verified)

`02_tournament` publishes the C++ tournament: `tournament.md` plus `tournament.json`
(`rows`, `outcomes` with `nothingToLearn`/`dropped`, `recommendation`, `allNothingToLearn`).
`04_gate1_decision` takes **those computed rules as the decision** and independently
recomputes all four Gate 1 quantities from the measured `cells.csv` / `costs.csv` /
`bucket_table.json`:

1. **net oracle gain** per depth level and pooled = `1 - C_oracle(variant, including its
   dispatch overhead) / C_globalBest`, where `C_globalBest` is the single structure with the
   lowest total cost over the whole dataset, used for every view, with no layout overhead;
2. **view-dependence index** = share of cells whose winner differs from the variant's own
   globally best structure;
3. **runtime memory** = summed bucket memory (`totalMemoryBytes` in `bucket_table.json`);
4. **flat share** = share of cells whose oracle beats the global best by less than 0.5 %.

Every pair is then compared against the C++ numbers (`## Agreement with the C++
tournament` in `gate1_summary.md`, `crossCheck` in `gate1_rules.json`); a disagreement is
recorded and printed instead of being hidden. The fixed rules (parent plan
`plan_partitioner_gradient.md` Stage 2 Item 5) are applied as written:

1. a (variant, workload) pair is **NOTHING TO LEARN** when its net oracle gain is under 1 %
   on *every* depth level;
2. per workload the variant with the lowest pooled net oracle gain is dropped — not
   applicable here, the tournament has a single entrant (`dropped=false` in the JSON too);
3. a variant dropped under both workloads is closed with its numbers recorded;
4. the workload whose best surviving variant has the higher pooled net gain is the
   **recommendation**;
5. if every pair is NOTHING TO LEARN the report says so plainly; that is a recorded FAIL.

`PASS` requires complete rows for both workloads **and** at least one surviving workload —
exactly the declared gate string above.

## Smoke-run evidence (wiring only, not a result)

`run_all.bat --quick` completes with exit 0 (`"mode": "quick"`): 2 depth levels (radius scales
0.4, 8) x 16 directions x 16^2 rays x 4 bucket slots, both workloads.

| workload | pooled net oracle gain | best level | view-dependence | flat share |
|---|---:|---:|---:|---:|
| W_ray | 0.000000 % → NOTHING TO LEARN | 0.000000 % (L0) | 0.156250 | 1.000000 |
| W_cull | 2.545784 % → not nothing to learn | 5.091568 % (L0) | 0.312500 | 0.687500 |

The flow's recomputation agrees with the C++ tournament on all 16 compared pairs
(max absolute difference 3e-9, i.e. output formatting only), and 314608 bytes of bucket
memory is reported by both. Bucket at this size: `bruteforce`, `flatbvh-sah-leaf4`,
`flatbvh-sah-leaf8`, `flatbvh-sah-leaf16`; nine further entrants are recorded as
`uncounted` (no read-only node accessor yet) or `not_applicable` (quadtree).

This is a **smoke result on a 2-level / 16-pose grid and is not a verdict** — the gate
decision in `verdict.json` must be re-established by a full run.

## Interface notes (reconciled against the real tool, 2026-10-09)

The flow programs against the tool as built, not against the plan's draft:

- `--help` exits **1** (not 0) and documents exit codes `0 ok, 1 usage/IO error`. It
  documents **no** "nothing to learn" code, so any non-zero collection/tournament exit is a
  crashed stage → `ERROR`; `gradient_preflight` still parses such a code out of `--help`
  should the tool ever add one (`nothing_to_learn_codes`), and would turn it into a FAIL.
  Every long option the flow passes is checked against `--help` first, and the help text is
  kept in `<stage>/collect_help.txt`.
- `cells.csv` is `workload,depthLevel,poseId,cell,posX,posY,posZ,winnerSlot,tieMask,marginPct,oracleCost,globalBestSlot,globalBestCost`
  and `costs.csv` is `workload,depthLevel,poseId,cell,slot,nodeTests,triTests,composite,overheadNodeTests,overheadObjectTests`
  (the plan's draft mentioned `lookOffsetIdx`/`lookAzimuthIdx` and `entrantId`, which the
  real tables do not carry). The readers require only what the flow needs, treat
  `cell`/positions/`globalBest*`/`entrantId` as optional, and fail loudly (`TableError` →
  `fc.StepFailed`) when a required column is missing.
- `globalBestSlot`/`globalBestCost` are **blank in `cells.csv`** (the global best is a
  dataset-wide quantity); the flow falls back to the dataset-wide argmin of the summed
  `composite` per slot, and that fallback reproduces the C++ tournament's global-best slot
  and costs exactly.
- The pose-sphere geometry comes from `posX/posY/posZ`, so the maps are exact
  (equirectangular, look direction towards the sampled-position centroid). Without
  positions the flow searches `manifest.json`, and failing that it draws a clearly labelled
  pose-index grid instead of inventing a sphere.
- **Tool bug (reported, not worked around silently):** `bucket_table.json` and
  `manifest.json` are written with unescaped Windows backslashes (`"mesh": "C:\Users\..."`
  is an invalid JSON escape) and do not parse. The readers re-read them after escaping the
  stray backslashes and record the repair in the stage log, `gradient_summary.md` and
  `plots_status.json`.
- The tool repeats the **workload-wide** `viewDependenceIndex`/`flatShare` in every
  per-level tournament row, so the cross-check compares those two on the pooled row only
  and compares net gain and global-best slot per level.
- The collection writes `records.bin` (the manifest lists `.nospgrad` container framing as
  not implemented in this stage); the flow does not depend on that file's name.

## Not implemented here

- Model 4 training, `StructureSwitchController`, `GradientSwitchIndex` and Gate 2 belong to
  the parent plan's later stages and to `13_partitioner_gradient_algorithm_depth`; this idea
  ends at Gate 1 by design, so they are **not** declared as `not_implemented` stages (that
  would stop the flow before it can decide anything).
- `switch_boundaries_d<L>.png` (the plan's optional extra, neighbours with a different
  winner) is not drawn; the maps, the margin maps and the binned majority tables are.
- The tournament with several variants (A+B+C, rule 2's "omit the worst") needs the sibling
  ideas 11/12 to collect; the flow already accepts several collection directories
  (`tournament_stage(dirs=...)`) and the rules are implemented generically.
