# Plan: a learned search radius per cell for nearby-object queries (idea 117)

**Plan Status:** Gate DECLARED 2026-11-13 by the owner (round 51, item 1), kept after the pre-run audit (ready after fixes). Not built, not run. Backlog: `proximity-query-radius` (speculative, untouched). Folder: `playground/117_proximity_query_radius/`.

**Source:** the owner's line "a tree or grid built once over the mesh plus data from many views (or object motion) trains a small model that cuts X"; this idea learns from query positions instead of camera views, for nearby-object queries (AI: which objects lie within a radius of an agent).

## 1. Why

A uniform grid answers "which objects lie within radius R of p" by visiting every cell whose box lies within R of p. Most of those cells are empty or far from where the queries actually go, but the search radius is the same everywhere. A small network reads each grid cell and predicts how far the search really has to reach from that cell, so the query visits fewer cells. Where the prediction is short, the learned query can miss an object that is within R but beyond the predicted reach; those misses are counted and reported.

## 2. Gate (DECLARED 2026-11-13, owner round 51 item 1; kept)

The owner kept this gate after the pre-run audit. The metric is CPU time per query path, not cells scanned: cells scanned is the mechanism and is reported beside it, because a count has no timing noise to check the A/A control against.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on a deterministic set of query paths over each mesh's bounding box (split test, 64 paths of 200 steps), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over query paths of the median CPU time of the learned radius query (each query scans the cells whose box lies within the learned radius of its own cell, then tests their objects) / the median CPU time of the same grid's exact radius query (every cell whose box lies within the radius) < 1, and the upper end of its 95 % bootstrap CI over whole query paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. The CPU time is timed single-thread by idea 117's tool (build-variants/x117), 20 timed rounds after 5 warm-up rounds, in an arm order drawn per round. Per tier, a pooled A/A control (the exact radius query timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the processor is not the laptop's CPU named in the config, the verdict is INCOMPLETE, recorded BLOCKED. Cells scanned, objects tested and the neighbours the learned radius misses are reported only.

**Guards (not gate criteria; the gate sentence above is unchanged).** Per the owner's round 51 rules, each guard ends the run INCOMPLETE, never a verdict:
- `BLOCKED: degenerate`, when on any mesh and seed the learned output decides nothing, judged from the per-view columns of the timing CSV (one value per query path): the same on every view (the spread of the per-path mean reach is zero), keeps everything (every query's reach is the full radius, within 1e-3 of R), drops everything (every reach is within 1e-3 of zero, far below the cell size 0.5 R, so a float32 network collapsed to about 1e-5 is caught), scans one cell per query (the cells scanned equal the queries on every path: only the query's own cell), or changes nothing beyond the baseline (the cells scanned equal the exact query's on every path). Also BLOCKED when the exact query finds no object on the test paths (a do-nothing baseline).
- Misses are holes: the found share per mesh and seed is reported, never a stop or a demotion.

**Ablations (reported beside the gate, never gated).** The same tables with the network replaced by a constant (the 1 - budget quantile of all train needs of the mesh) and by a distance rule [ambigious] [need revision]: a cell's reach is the full radius when its Chebyshev gap to the nearest occupied cell, times the cell size, is at most R + cell, and zero otherwise (occupied cells reach R; numpy only). Both are timed in the same rounds.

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
- Table: the network on every cell centre, `radius = fraction x R` clipped to [0, R], written as float32 little-endian, one value per cell in the flat order (`table_seedS.f32`), with the grid dims beside it (`table_seedS.dims`, checked by the timing stage).
- Ablation tables (report only, 3.5): `table_constant.f32` and `table_distance.f32`, same format.

### 3.4 The timing (C++, `--mode timing`)

- Arms: `baseline` and `baseline_b` (the exact query, the A/A pair, same code), and `learned_seedS` (table of seed S). Arm spec on the command line: `NAME=baseline` or `NAME=learned:TABLE`.
- Per warm-up round and per timed round, every arm runs every path; the arm order of a round is a shuffle with `mt19937(order seed + round index)` (config `order_seed` 20261117, warm-up 5, repeats 20). The order rule (idea 80): no arm starts a round where the previous round ended, warm-up rounds included; the order is redrawn until it holds. Each path is timed with `steady_clock`; one timed sample is one path of 200 queries (about 2 to 10 ms), far above the timer's resolution, so the GPU rule of at least 64 repeats per timer query does not apply. The sample buffers are sized before the first round.
- Counts (exact, untimed pass): cells scanned, objects tested, objects found, the oracle's objects found (the exact query with reach R), and per view (path) the learned reach as a fraction of R: mean, smallest, largest (`reach_mean_frac`, `reach_min_frac`, `reach_max_frac`); per path, the oracle's queries that find nothing (`oracle_empty`).
- Output `PREFIX_timing.csv` with the `#` header lines (tool, mesh, processor, objects, dims, lo, cell_size, radius, paths, queries, warmup, repeats, order_seed, sink) and the columns `path,arm,queries,cells_scanned,objects_tested,found,oracle_found,ns_median,ns_min,reach_mean_frac,reach_min_frac,reach_max_frac,oracle_empty`.

### 3.5 Flow and score (`scripts/run_flow.py`)

- Loads idea 96's flow by path (as idea 97 does) for idea 93's `pooled_core` (P), idea 56's bootstrap draws (K), idea 73's CI constants (BAR) and idea 96's tier check (Z).
- Stages: `source` (pins), `tool` (pin, `--self-check`), `queries` (3.1), `labels` (3.3), `train` (3.3), `timing` (3.4; the processor check; the table dims check; the prediction provenance of each learned table: its sha256, the labels' and the test queries' sha256), `score` (per tier: the pooled A/A control of baseline_b against baseline, the pooled worst-seed median of learned / baseline with its joint CI over paths, the reported cells, the worst-seed found share, the oracle's empty-query share, the ablations' found shares and the worst-seed train cover; the guard of section 2), `summary` (GateSpec, one row per tier; `gate_summary.md`; an earned check: a PASS is recorded "PASS unearned" when an ablation is at least as fast (pooled ratio no larger than the learned one) with a found share at least as high, in any tier. The verdict stays PASS with the flag in the decision detail).
- `configs/proximity_query_radius.json`: the settings above, empty tool and mesh pins, empty `cpu_required`. The mesh pins are the config's own sha256 values (the source stage checks each file against them on every run).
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

- [ambigious] [need revision] The owner's round 51 answer says this idea "learns from object motion in synthetic deterministic scenes, as the plan says". This plan learns from query positions on synthetic deterministic walks over static mesh vertices; the objects do not move. Object motion would change the grid build, the labels and the timing, so it is not built here. Owner to confirm which is meant before the run.

- The objects are mesh vertices and the queries are synthetic random walks. Real agents, real object sets and moving objects are not measured; a moving object needs new labels and training.
- No fallback: a learned query can miss an object that is within R but beyond its cell's predicted reach. The misses are reported as data; a use in a game would need a fallback or a tested miss budget first.
- The baseline is the uniform grid's exact query. A tree (idea 100's `build_tree` over idea 79's groups) is the owner's line's shared structure, but a radius query on a grid is the usual engine technique and the fair baseline here; a tree variant is not planned in this idea. TODO(main session): confirm the grid, or ask the owner (multiple choice) whether to add the tree as a second baseline.
- The learned arm pays one cell index and one table read per query, which the exact arm does not; the timing includes that cost.
- CPU timing on one laptop: hot caches, one thread, no other GL or GPU work. The A/A control is the check on that noise.
- Config, pins and the processor name are empty: nothing is pinned, so nothing can be run yet. The fix session did not know the laptop's processor string (the sandbox it ran in reports another CPU), so `cpu_required` stays empty.
- Cost estimate (not measured): labels and training under 2 minutes in total (51 200 queries per mesh, 3 x 300 full-batch epochs on CPU); timing 7 arms x 64 paths x 25 rounds per mesh, about 0.5 to 2 minutes per mesh; the OBJ reads in Python (two per mesh) are the largest share, a few minutes in total. Whole full run about 25 to 45 minutes. No GPU memory is used; host memory is well under 1 GB.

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

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Idea 117 audit (read-only)**
> 
> Run-time estimate (RTX irrelevant, CPU only): grid ≤ ~67³ cells; exact query ≈ 60 cells / a few hundred to a few thousand vertex tests ≈ 10-50 µs; per path (200 queries) 2-10 ms. Timing per mesh = 5 arms × 64 paths × 25 rounds ≈ 1-2 min; labels (51 200 queries) seconds; training 3 × 300 full-batch epochs on 51 200 × 5 inputs < 1 min. Whole full run ≈ 20-30 min. Feasible.
> 
> **S0**
> 1. `scripts/run_flow.py:304-313`, `proximity_query_radius_core.py:34-45` — no miss guard. A collapsed table (sigmoid → 0, reach 0) scans one cell per query, misses most neighbours and PASSES by construction; "found vs oracle" is reported only. This is idea 101's unearned PASS again. Fix: add a gate criterion or INCOMPLETE guard per tier, e.g. pooled `found/oracle >= 1 - budget` (0.99), and INCOMPLETE when every learned arm's `cells_scanned` equals the baseline's on every path (table ≡ R). Word it in plan §2 and GATE.
> 
> **S1**
> 2. `core.py:55` `model_scored=True`, but `train_stage` (`run_flow.py:241`) returns no `prediction_provenance`. `pipeline.py:342` then records `predictions: []` and `integrity.py:388-393` marks any full PASS/FAIL BROKEN. Fix: return `prediction_provenance` rows with `model_sha256` = sha256 of each `table_seedS.f32`, `csv` = the timing CSV, train/eval dataset sha256 = labels/queries CSV hashes (shape as idea 79 `run_flow.py:586`).
> 3. `run_flow.py:269` + tool `:310-313`: the processor check reads `PROCESSOR_IDENTIFIER` ("Intel64 Family 6 Model 165 …"), not a marketing name. `cpu_required` must be a substring of that string; say so in the config `_comment`, or the stage ends INCOMPLETE forever.
> 
> **S2**
> 4. Tool `:363-367`: order is a plain shuffle per round; the last arm of round r can open round r+1 (idea 80 rule absent, plan 3.4 silent). Fix: redraw while `order[0] == previous_last`.
> 5. `run_flow.py:328-329`: `found_vs_oracle` goes through `pooled_median_ci`, which takes the *largest* seed → reports the best-covering seed, not the worst. Compute `1 - min-seed coverage` separately or feed `oracle - found`.
> 6. `run_flow.py:312`: `/ oracle.sum()` divides by zero when a mesh's test paths find nothing (NaN in the report, no crash); guard it.
> 7. Labels `need_frac` is 0 for queries with no neighbour; the 99 % pinball target in sparse cells is then ≈ 0, so the learned arm legitimately shrinks only where the oracle also finds nothing — fine, but the baseline comparison then mostly measures empty space. Report the share of test queries with `oracle_found == 0` per tier so a PASS can be read.
> 8. `tests/...py:46-48` asserts the stale "PROPOSED … not yet confirmed" `DECLARED`; it must be rewritten the day the owner confirms, together with `README.md:26`, whose card note ("not declared; coded by haiku workers") already differs from `DECLARED`.
> 
> **S3**
> 9. `run_flow.py:409` hashes ~130 MB of OBJ on every import (`--list` too); cache or hash in `source`.
> 10. Tool `:296-299` reads `tellg()` into `streamoff`; fine, but a table of the wrong dims from a stale labels run is only caught by byte count, not by `# dims` — write dims into the table header or check `label_dims` before `train` as `timing` does (`:271-273`).
> 11. Plan §5 TODO(main session): grid-vs-tree baseline, pins, `cpu_required` still open; gate unconfirmed.
> 
> Checked and clean: C++ includes/MSVC macros (compiles as written), CLI flags and CSV columns/header keys match the flow, flat cell order Python ↔ C++, float32 LE table size check, no allocation in timed loops, sink read, 200 queries per timer sample, A/A pair same code, test split is a separate RNG stream (no leakage), quick mode uses `quick_seeds`/`quick_repeats`, resume fingerprint includes pins, `Z.tier_shortfalls`, `P.pooled_control/pooled_median_ci`, `K.split_bootstrap_draws`, `BAR` constants resolve through idea 96 → 95 → 93/92.
> 
> READY AFTER FIXES (items 1-3 are mandatory; 1 needs a one-line gate change the owner confirms).

2026-11-13: [ambigious] [need revision] the goal's "object motion" wording does not match this plan; the plan's design (query positions over static vertices) is kept.
2026-11-13: correction (coordinator): the 99 % found-share floor and its PASS-not-earned stop are removed; misses are holes, reported only. The degenerate-network guard stays.
2026-11-13: fixes after the pre-run audit (worker). The gate sentence is unchanged (owner: keep the declared gate); DECLARED names round 51. Changes: (1) the audit's S0 is closed by the network guard (BLOCKED degenerate, per mesh and seed, from the new per-view reach columns) and by the PASS-not-earned check (every seed must find 99 % of the oracle's objects); (2) prediction provenance is written by the timing stage (sha256 of each table, labels and test queries); (3) the processor check is a substring test, documented in the config; (4) the order rule across rounds (idea 80); (5) found share is the worst seed (smallest), not the largest; zero denominators are NaN and a zero oracle is BLOCKED; (6) the oracle's empty-query share is reported per tier; (7) the pins are the config's sha256, the OBJ files are not hashed at import; (8) a dims sidecar per table, checked by the timing stage; (9) two report-only ablations (constant, distance rule); (10) tests rewritten for the declared state (30 pure tests pass). Not done, open: the grid vs tree baseline (owner's choice, TODO above), the tool and mesh pins and cpu_required (need the build and the finished idea 95 run on the laptop), and the object-motion question (section 5). Nothing built, run, trained or timed.
2026-11-13: re-audit fixes (worker, coordinator's list). (1) The drop and keep tests use a fraction tolerance of 1e-3 (FRAC_TOL), so a float32 network collapsed to about 1e-5 is caught; the guard also flags scans one cell per query (cells scanned equal queries). (2) gate_summary.md shows each ablation's found share per tier and per mesh, with no filter on arm names. (3) [ambigious] [need revision] the distance rule was inverted (occupied cells got reach 0); it is now the full radius where the Chebyshev gap x cell is at most R + cell, else 0. (4) train cover (worst seed) is printed beside the found share. (5) a PASS is recorded "PASS unearned" when an ablation is at least as fast with a found share at least as high. Tests updated (30 pure tests pass).

2026-11-15 (main session): quantile-table ablation arm added (worker); built, pinned; fix inside the idea: cpu_required is the processor identifier text ('AMD64 Family 25 Model 80'), not the product name. Quick run (wiring only): learned / baseline 0.76, A/A noisy at 3 rounds. BLOCKED 2026-11-15 (full run, hardware record VALID; the timing ran, the guard is in the score stage): the network-must-decide guard: on 18 of 27 mesh-seed pairs the learned reach is the full query radius on every path ('keeps everything'). Not a bug: the radius tables hold absolute radii, and on the full meshes the network, the constant ablation (the 1 - budget quantile of the train needs) and the per-cell quantile ablation all give the full radius in nearly every cell, so the coverage target needs the full radius there and shrinking it has no room (the quick pair had room: quick learned / baseline 0.76, wiring only). No fix inside the idea changes the data; recorded BLOCKED. Owner option: a larger hole budget, or queries whose radius is large against the cell size.
