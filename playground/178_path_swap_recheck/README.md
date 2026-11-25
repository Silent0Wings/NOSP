# 178_path_swap_recheck

**Status: BUILT, NOT RUN (2026-11-24).** Stage 1 only. No quick run and no full run has been made; both wait for the owner's OK.

Re-check of idea 26 (path segment swap scheduler, FAIL at Gate 1) and of idea 53 (FAIL inherited from 26). Both stay untouched, with their outputs.

- **Plan:** [`plan_178_path_swap_recheck.md`](../../.ignore/implementation/plan_178_path_swap_recheck.md)
- **Backlog:** `idea-178-build` (this build), `idea-178-run` (the owner's runs) in `.ignore/todo/todo.md`
- **Flow:** [`scripts/run_flow.py`](./scripts/run_flow.py)
- **Decision rule:** [`configs/gate.yaml`](./configs/gate.yaml), CONFIRMED by the owner 2026-11-24 (option 1)

## The question

Can swapping trees along a camera path pay? Idea 26 answered "no" from one bunny run, with a swap price that was chosen, not measured. This idea measures the real price in ms and tests a big mesh (dragon_res1, 871,414 triangles) on paths whose views really differ. A predictor (stage 2) is trained only if the measured gain is large. Stage 2 is not built.

Stage 1 has no network: nothing is trained and nothing is inferred. Tree builds, ray traces and the oracle run on the CPU. The GPU is used only to time a buffer upload.

## Decision rule (owner, 2026-11-24, option 1)

"Gain" = pooled cost of the oracle schedule against the one whole-path tree, on the perturbed held-out runs.

- **CLOSE for good** if the free-swap gain (lambda 0, the upper limit) is under 2 % on every dragon_res1 cell. The idea rests, ideas 26 and 53 keep their FAIL, no network.
- **OPEN stage 2** only if, at the measured swap cost, some dragon_res1 cell gains at least 5 % over both the whole-path tree and the best single tree, with the low end of its 95 % range at least 2 %, and the ms saved above the total swap ms.
- **AT REST** for anything between: reported, and it goes back to the owner.

The bunny is a control only. How the flow turns this into an exit code:

| Exit | Verdict | Meaning here |
|---:|---|---|
| 0 | PASS | OPEN stage 2 (a second OK from the owner is still needed before stage 2 is built) |
| 4 | FAIL | CLOSE for good, or AT REST. `verdict.json`'s detail and `11_decision/decision.json` say which |
| 3 | INCOMPLETE | a quick run; or the measurement repeats disagree by more than 10 % (noisy machine) |
| 1 | ERROR | a step crashed, timed out or stalled; or the bunny control does not reproduce idea 26's record |

Two cases never decide alone and end AT REST with the reason: the run fell back to dragon_res2, or "ms per cost unit" is not one number on the mesh (fit error over 10 %).

## What is measured (the new tool)

`build/bin/nosp_x178_swap_cost.exe` (sources in `cpp/src/`, built by the repo's normal build):

- `measure`: for one bucket of trees,
  - **ray work in ms**: every tree traces the path's rays frame by frame with the same counted traversal the oracle's cost comes from. Per tree and segment: cost units and wall ms (median and 99th percentile over the repeats). One thread. The flow fits "ms per cost unit" per mesh and reports the fit error.
  - **a swap in ms**, per tree: warm load (the label tool's own read + rebuild, file cache warm); cold load (the same bytes read with the Windows file cache bypassed, then the same rebuild); GPU upload (the tree's two buffers into new GL buffers, then `glFinish`).
  - It writes the load times in the format `nosp_swap_scheduler label --load-ms` reads, so the oracle uses the measured loads.
- `dump`: one CSV row per run of a schedule dataset: the tool's own cost numbers plus the oracle's swaps (count, target trees, load ms). It solves the same exact oracle again on the stored costs and refuses to write if the re-solved cost differs from the stored one.

Idea 26's tool `nosp_swap_scheduler.exe` is called as it is (`write-path`, `build`, `label --lambda`, `gate1`). Its source is not edited.

**The measured price.** The label tool prices one ms of load at `--lambda` x its own unit (`lambda_unit_cost_per_ms` in `label_summary.json`). The measured price of one ms is the cost units the machine traces in one ms. So `--lambda` = measured cost units per ms / the tool's unit. The flow checks that the dataset's lambda then equals the measured rate.

## Flow

```
paths            pose files: great_circle, revisit, helix (the tool's); skim, two_sides (scripts/make_paths.py)
build_control    bunny great circle: 5 trees + the whole-path tree
build_first      first dragon_res1 cell; over 45 minutes -> switch to dragon_res2 and say so
build_paths      the other four paths
measure          TIMED: ray work in ms + swap ms (bunny and dragon great circle); swap ms for every bucket
control          bunny free-swap gain against idea 26's record (1.72 % same path, 0.90 % perturbed, +-0.05 points)
oracle_paths     per cell: label at lambda 0; label at the measured cost when the free gain is 2 % or more; gate1; dump
build_sweeps     segments 32 and 128 on the great circle and on the best path; alpha 0.5 and 1.0 on the best path
measure_sweeps   TIMED: swap ms for the sweep buckets
oracle_sweeps    as oracle_paths
decision         the rule above -> decision.md, decision.json, verdict.json
```

| | quick (wiring only, never a result) | full |
|---|---|---|
| meshes | bunny; dragon_res4 (11,102 triangles) | bunny (control); dragon_res1 |
| paths | great_circle | 5 paths at 64 segments |
| segments, rays | 16, 16 x 16 | 64 (plus 32 and 128 on two paths), 64 x 64 |
| alpha | 0.75 | 0.75 (plus 0.5 and 1.0 on the best path) |
| held-out runs | 4 | 32 |
| measurement repeats | 3 | 31 |

Every tool command runs with a timeout and a stall check (`scripts/timed_run.py`): it is stopped when it passes its time limit, or when for 5 minutes it wrote nothing and used no CPU. While a command runs, one line is printed every minute. An interrupted full run can be started again with the same command: finished stages and finished cells are reused when the parameters, the code and the tools are unchanged.

Early stops, as planned: the bunny control does not match (ERROR, find out why); the first dragon cell passes 45 minutes (fallback mesh); the free-swap gain is under 1 % on all five paths (one 128-segment cell only, then the decision); the repeats disagree by more than 10 % (INCOMPLETE, re-measure with `run_all.bat --from measure`).

## How to run (owner; both wait for his OK)

Needs: the Release build (`scripts\build.bat`) with `build\bin\nosp_swap_scheduler.exe` and `build\bin\nosp_x178_swap_cost.exe`, and the training venv (Python only; no network work). On mains power: the tool refuses to time on battery.

```
playground\178_path_swap_recheck\run_all.bat --list
playground\178_path_swap_recheck\run_all.bat --quick
playground\178_path_swap_recheck\run_all.bat
```

| Run | Estimate | Whole-run timeout | Stall |
|---|---|---|---|
| `--quick` | about 4 minutes | 8 minutes | a command with no output and no CPU use for 5 minutes; for a watcher: no new log line for 5 minutes |
| full | about 4 to 7 hours (about 1.5 to 3 hours if the free-swap gain is under 1 % everywhere) | 14 hours | the same per command; for a watcher: no new log line for 30 minutes |

Where the full run's time goes (estimates from idea 26's record, scaled; the first dragon cell is timed and printed):
bunny control about 5 minutes; five dragon builds 30 to 75 minutes; measurements about 10 minutes; labels 25 to 100 minutes; sweeps (up to six cells) 1 to 3.5 hours.

**Quiet machine.** The stages `measure` and `measure_sweeps` time the machine: nothing else may run beside them (no commits, no agents, no session turns; a silent watcher only), and the cooldown rule applies. The other stages count ray work and need no quiet machine. The quick run is wiring only; its timings are thrown away, so it does not need a quiet machine either.

Outputs: `playground/_output/178_path_swap_recheck/<quick|full>/`, one numbered folder per stage; the decision is in `11_decision/`.

## Tests (small, seconds)

```
tools\training\.venv\Scripts\python.exe -m pytest playground\178_path_swap_recheck\tests -q
```

Conversion maths, the decision rule (and that `gate.yaml`, `recheck.json` and the flow hold the same numbers), the path files, record parsing, the timeout and stall check, and the tool against real scheduler files on a 320-triangle sphere (correctness only, no measurement).

## Deviations from the plan

- **Build.** The plan put the tool in a standalone `cpp/CMakeLists.txt` built into `build-variants/x178/`. It is registered in the root `CMakeLists.txt` instead and built into `build/bin` by the normal build script (the build session's instruction). There is no `cpp/CMakeLists.txt` and no `cpp/build_tool.bat`.
- **Two label calls per cell.** `label` takes one `--lambda` per call, so a cell that reaches 2 % at lambda 0 is labelled twice (lambda 0, then the measured cost). Cells under 2 % are labelled once: a priced gain can only be smaller, so it cannot change the decision. This is why the full estimate is 4 to 7 hours against the plan's 4 to 5.
- **Swap ms per bucket.** The label tool only accepts load times whose byte sizes match the bucket, so the swap ms are measured for every cell's own bucket (a few seconds each), not once per mesh. The sweep buckets get their own short timed stage (`measure_sweeps`).
- **Which swap cost is gated.** The warm load of the cell's own bucket. Cold loads and warm + GPU upload are reported beside it as "swap ms per path", not gated (`swap_cost_column` in `configs/recheck.json`).
- **"Cold" is an unbuffered read.** A user process cannot empty the Windows file cache, so the cold load reads the tree with the cache bypassed: every byte comes from the drive.
- **Skim distance.** The plan says a close pass "at 0.4 radius". The camera flies 0.4 mesh radii above the bounding sphere (1.4 radii from the center), so it is never inside the mesh and the perturbed runs (up to 0.25 radii sideways) stay outside it too. Far pass: 8 radii.
- **Fit error over 10 %.** The plan says to report gains in traced ms then. The tool gives traced ms on the nominal great circle only, so the flow reports that upper limit and sends the decision to the owner (AT REST) instead of deciding from cost units.
- **Repeats that disagree.** Measured as the spread between the 10th and 90th percentile of the whole-path trace, over its median, worst tree.
- **95 % range and ms saved.** The low end is the lower of the two baselines' low ends; the ms saved are counted against the cheaper of the two baselines.
- **Not done here (main session):** the catalog entry, the lineage graph and the README card.

## Limits

- At most 5 trees per bucket (the tool's limit). More trees might gain more; not tested.
- The oracle is an upper limit on its own segment grid. A close is safe; an open is not yet a win.
- Ray work is timed on one thread with the counted traversal (the counters cost a little time on every tree alike).
- The GPU upload time ends at `glFinish`; a driver may still delay part of the copy until first use.

## Latest result

None. Not run.
