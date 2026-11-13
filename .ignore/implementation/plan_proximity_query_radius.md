# Plan: a learned search radius per cell for nearby-object queries (idea 117)

**Plan Status:** PLANNED 2026-11-13. Implementation only; the gate in section 2 is PROPOSED and must be confirmed by the owner before any run. Backlog: `proximity-query-radius` (speculative, to be added on the owner's yes). Folder: `playground/117_proximity_query_radius/`.

**Source:** the owner's line "a tree or grid built once over the mesh plus data from many views (or object motion) trains a small model that cuts X"; this idea learns from query positions instead of camera views, for nearby-object queries (AI: which objects lie within a radius of an agent).

## 1. Why

A uniform grid answers "which objects lie within radius R of p" by visiting every cell whose box lies within R of p. Most of those cells are empty or far from where the queries actually go, but the search radius is the same everywhere. A small network reads each grid cell and predicts how far the search really has to reach from that cell, so the query visits fewer cells. Where the prediction is short, the learned query can miss an object that is within R but beyond the predicted reach; those misses are counted and reported.

## 2. Gate (PROPOSED 2026-11-13; not yet confirmed by the owner)

Proposed by the main session for the owner's confirmation (multiple choice) before any run. The metric is CPU time per query path, not cells scanned: the owner's "cells scanned" is the mechanism and is reported beside it, because a count has no timing noise to check the A/A control against.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on a deterministic set of query paths over each mesh's bounding box (split test, 64 paths of 200 steps), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over query paths of the median CPU time of the learned radius query (each query scans the cells whose box lies within the learned radius of its own cell, then tests their objects) / the median CPU time of the same grid's exact radius query (every cell whose box lies within the radius) < 1, and the upper end of its 95 % bootstrap CI over whole query paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. The CPU time is timed single-thread by idea 117's tool (build-variants/x117), 20 timed rounds after 5 warm-up rounds, in an arm order drawn per round. Per tier, a pooled A/A control (the exact radius query timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the processor is not the laptop's CPU named in the config, the verdict is INCOMPLETE, recorded BLOCKED. Cells scanned, objects tested and the neighbours the learned radius misses are reported only.

## 3. Design (frozen interfaces for the workers)

### 3.1 Scene and queries (pure, `scripts/proximity_query_radius_core.py`)

- Objects: the vertices of idea 96's 9 merged meshes (idea 95's size tiers T100k, T250k, T500k), read from their OBJ files (`v` lines). Pinned by sha256 in `configs/proximity_query_radius.json`; an empty pin ends the run INCOMPLETE.
- Radius R = 0.03 x the mesh's bounding-box diagonal (config `radius_frac`). Grid cell = 0.5 R (`cell_frac`), one uniform grid per mesh, built once.
- Query paths: `split_query_paths(split, seed, lo, hi, paths, steps, step_len)`, deterministic random walks (normal steps of length 0.01 x diagonal, started uniformly in the box, clipped to it), seed 20261117 (config `query_seed`), split salts train = 0 and test = 1. Test: 64 paths of 200 steps. Train: 4 times as many paths, same steps.

### 3.2 The grid and the exact query (C++, `cpp/src/nosp_x117_proximity_query_radius.cpp`, `scan`)

- Cells in the flat order (ix * ny + iy) * nz + iz, objects grouped by cell (CSR).
- The radius query `scan(g, p, radius, reach)`: visit the cells whose box lies within `reach` of p (box distance squared at most reach squared), test every object in them against `radius`. Exact query: reach = R. Learned query: reach = min(table[cell of p], R).

### 3.3 Labels and the network (flow stages `labels` and `train`)

- Labels, from the tool (`--mode labels`), for each train query: its path, step, cell, and `need_frac` = (distance of the farthest object within R) / R, 0 when there is none. Output `PREFIX_labels.csv`.
- Network (torch, CPU; `train_radius_net`): inputs `cell_features` (position of the cell centre in the grid box (3), log(1 + objects in the cell's 3 x 3 x 3 neighbourhood), bias 1); output one sigmoid = the fraction of R. Hidden layers 32 and 32 (config), Adam at learning rate 0.01, 300 full-batch epochs (fixed, no early stop), seeds 1337, 2024, 7.
- Loss: pinball at tau = 1 - budget, budget 0.01 (config): the output is the predicted 99th percentile of the need of the queries in the cell.
- Table: the network on every cell centre, `radius = fraction x R` clipped to [0, R], written as float32 little-endian, one value per cell in the flat order (`table_seedS.f32`).

### 3.4 The timing (C++, `--mode timing`)

- Arms: `baseline` and `baseline_b` (the exact query, the A/A pair, same code), and `learned_seedS` (table of seed S). Arm spec on the command line: `NAME=baseline` or `NAME=learned:TABLE`.
- Per warm-up round and per timed round, every arm runs every path; the arm order of a round is a shuffle with `mt19937(order seed + round index)` (config `order_seed` 20261117, warm-up 5, repeats 20). Each path is timed with `steady_clock`. The sample buffers are sized before the first round.
- Counts (exact, untimed pass): cells scanned, objects tested, objects found, and the oracle's objects found (the exact query with reach R).
- Output `PREFIX_timing.csv` with the `#` header lines (tool, mesh, processor, objects, dims, lo, cell_size, radius, paths, queries, warmup, repeats, order_seed, sink) and the columns `path,arm,queries,cells_scanned,objects_tested,found,oracle_found,ns_median,ns_min`.

### 3.5 Flow and score (`scripts/run_flow.py`)

- Loads idea 96's flow by path (as idea 97 does) for idea 93's `pooled_core` (P), idea 56's bootstrap draws (K), idea 73's CI constants (BAR) and idea 96's tier check (Z).
- Stages: `source` (pins), `tool` (pin, `--self-check`), `queries` (3.1), `labels` (3.3), `train` (3.3), `timing` (3.4; the processor check), `score` (per tier: the pooled A/A control of baseline_b against baseline, the pooled worst-seed median of learned / baseline with its joint CI over paths, and the reported cells and found ratios), `summary` (GateSpec, one row per tier; `gate_summary.md`).
- `configs/proximity_query_radius.json`: the settings above, empty tool and mesh pins, empty `cpu_required`.
- `tests/test_proximity_query_radius.py`: pure tests only (gate text, grid geometry, query paths, loss, tables, config, stage order).

### 3.6 Reused code (by path, never copied)

- Idea 96's flow (for P, K, BAR, Z), idea 93's pooled_core, idea 56's draws, idea 73's constants, the engine's `gate_spec`, `pipeline` and `flow_common` (as idea 97).
- Idea 92's timing recipe (warm-up, timed rounds, the order rule) is described in 3.4 and copied in shape, not in code: the tool does not use idea 92's GPU tool.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/117_proximity_query_radius/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x117_proximity_query_radius.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/proximity_query_radius_core.py`, `scripts/run_flow.py`, `configs/proximity_query_radius.json`, `tests/test_proximity_query_radius.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Limits

- The objects are mesh vertices and the queries are synthetic random walks. Real agents, real object sets and moving objects are not measured; a moving object needs new labels and training.
- No fallback: a learned query can miss an object that is within R but beyond its cell's predicted reach. The misses are reported as data; a use in a game would need a fallback or a tested miss budget first.
- The baseline is the uniform grid's exact query. A tree (idea 100's `build_tree` over idea 79's groups) is the owner's line's shared structure, but a radius query on a grid is the usual engine technique and the fair baseline here; a tree variant is not planned in this idea. TODO(main session): confirm the grid, or ask the owner (multiple choice) whether to add the tree as a second baseline.
- The learned arm pays one cell index and one table read per query, which the exact arm does not; the timing includes that cost.
- CPU timing on one laptop: hot caches, one thread, no other GL or GPU work. The A/A control is the check on that noise.
- Config, pins and the processor name are empty: nothing is pinned, so nothing can be run yet.

## 6. Execution log

2026-11-13: planned; implementation only, no build, no run, no training, no git (owner: "no running, just coding"). Written by a haiku worker from the main session's brief; the main session fixes every TODO(main session) before any build.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Files written (none built, run or trained):
> 
> - `C:/Users/Gica/Github_Clones/NOSP-/.ignore/implementation/plan_proximity_query_radius.md`
> - `C:/Users/Gica/Github_Clones/NOSP-/playground/117_proximity_query_radius/` (cpp/src, cpp/CMakeLists.txt, cpp/build_tool.bat, scripts/proximity_query_radius_core.py, scripts/run_flow.py, configs/proximity_query_radius.json, tests/test_proximity_query_radius.py, run_all.bat, README.md)
> 
> Gate (PROPOSED): learned / exact grid radius query CPU time per path, pooled per tier, worst of 3 seeds, median < 1 with CI upper < 1, A/A half-width ≤ 0.5 %.
> 
> Deviations to confirm:
> - The tool is standalone CPU code, so the CMake file links no engine libraries.
> - The baseline is a uniform grid, not idea 100's tree.
> - Timing is the gate metric; cells scanned and misses are reported only.
> 
> TODO(main session):
> - Confirm the grid baseline and the timing metric with the owner.
> - Fill the mesh sha256 pins, tool pin and `cpu_required`.
> - Check the `run_flow.py` pipeline and `Z.tier_shortfalls` call against idea 96's code.
> - Check that the C++ tool compiles.
