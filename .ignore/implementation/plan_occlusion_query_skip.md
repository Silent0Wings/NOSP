# Plan: learned skipping of GPU occlusion queries (idea 101)

**Plan Status:** DONE 2026-11-13: PASS by the gate but unearned (the learned arm skipped every query and drew the whole mesh; owner round 50). Was PLANNED 2026-11-13. Implementation only (owner, 2026-11-13: "no running, just coding"). The gate in section 2 was declared by the owner in round 50. Backlog: `occlusion-query-skip`. Folder: `playground/101_occlusion_query_skip/`.

**Source:** the owner's request of 2026-11-13: ideas that use spatial-partition data plus views from the camera to optimise X (occlusion queries, level of detail, ray tracing, draw order, streaming); "same flow, new sub agents, wire the new ideas, no running, just coding".

## 1. Why

Engines test tree nodes for occlusion with GPU queries (GL_ANY_SAMPLES_PASSED on a node's box against the depth buffer); the queries cost GPU and CPU time and stall the pipeline. A network that reads the camera position says a node is surely visible or surely hidden; only the unsure nodes are queried.

## 2. Gate (declared by the owner in the goal of 2026-11-13, round 50, before any run)

Declared word for word by the owner (round 50); first written by the main session.

> for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the GPU plus CPU time of the occlusion pass (a depth pre-pass of the previous view's visible groups, then one GL_ANY_SAMPLES_PASSED query per tested node box, read back level by level, then the kept groups drawn) with the learned skip (nodes with keep_prob above tau_hi taken as visible and below tau_lo as hidden, not queried) / the same pass querying every node the walk reaches < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the full query pass timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. Holes (visible groups taken as hidden) are reported only.

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their poses through idea 96's flow, loaded by path as idea 97 does; idea 100's tree over idea 79's groups (`playground/100_occlusion_node_pruning/scripts/node_core.py`: `build_tree`, `node_labels`, `walk`, `camera_features`) and its per-pose ray-visibility labels (its tool's `--mode labels`); idea 93's pooled_core for the per-tier pooled median and joint CI; the RTX 3080 with idea 92's power, renderer and order-rule checks. Holes are reported only.

- The network is idea 100's (trained by its `train_nodes.py`; ONNX input "camera" (batch, 5), output "keep_prob" (batch, N)); not retrained here. Two thresholds per seed on idea 100's calibration poses by a pure `choose_band(probs, labels, tree, budget_hidden=0.001, budget_visible=0.01)`: tau_lo so that at most 0.1 % of visible nodes fall below it, tau_hi so that at most 1 % of hidden nodes rise above it.
- Tool `nosp_x101_query_skip` (a copy of idea 92's tool): per view, (1) a depth pre-pass of the groups the previous view found visible (the first view: all), (2) a breadth-first walk of idea 100's tree: above tau_hi kept unqueried, below tau_lo dropped unqueried, else the node box is drawn with depth test on and colour and depth writes off inside a GL_ANY_SAMPLES_PASSED query; one level's queries are issued together and read back (glGetQueryObjectuiv) before the next level; (3) the kept groups drawn. Arms `allquery`, `allquery_b` (A/A), `learned_seedS`. Node probabilities per view come from the flow (ONNX, offline) as a (views, N) float32 file per seed (`--probs NAME=PATH`); the tree arrays as a binary file written by the flow (`--tree PATH`: N, then left, right, group as int32, box_min, box_max as float32).
- Output `PREFIX_query.csv`: view, arm, queries, kept_triangles, gpu_ns_median, gpu_ns_min, cpu_ns_median (GL_TIME_ELAPSED around the whole pass, steady_clock for the CPU, warmup and repeats with idea 80's order rule).
- Flow (`scripts/run_flow.py`): stages `source` (pins), `tool` (pin, `--self-check`), the idea's data stages, `train` where a network is trained (seeds 1337, 2024, 7, idea 100's trainer style), the timing stage, `score` (per tier, idea 93's pooled_core), `summary` (GateSpec decide). Config `configs/query_skip.json` with empty pins. Pure tests only in `tests/`.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/101_occlusion_query_skip/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x101_query_skip.cpp` (plus any `cpp/src/x101_*.hpp/.cpp` it needs), `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/query_core.py`, `scripts/run_flow.py`, `configs/query_skip.json`, `tests/test_query_skip.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Execution log

2026-11-13: implemented by two haiku workers (C++ and Python); nothing built, run or tested. The main session fixes every TODO(main session) and assumption below before any build (round 50).

Worker report (verbatim):

> Worker B (Python) for idea 101 is written. Nothing was built, run or tested.
> 
> **Files** (all in `playground/101_occlusion_query_skip/`): `scripts/query_core.py`, `scripts/run_flow.py`, `configs/query_skip.json`, `tests/test_query_skip.py`, `run_all.bat`, `README.md`.
> 
> **Stages:** source, tool, tree, train, probs, timing, score, summary.
> 
> **Assumptions I could not confirm:**
> - The threshold flag is `--tau NAME=LO,HI`. The plan names only `--probs` and `--tree`. Marked TODO(main session) in `query_core.tau_tokens`.
> - The plan's `choose_band` signature has its budget names reversed relative to its text. I followed the text (0.1 % visible, 1 % hidden).
> - `order_seed` is null, so the tool stage stops INCOMPLETE until it is set. Warmup 5 and repeats 20 are copied from idea 97.
> - Idea 100's `run_flow.py` is not written yet. I read its outputs from its state file layout, which is assumed.
> - The C++ tool's arm syntax (`learned:seedS`) is my guess. I could not read the C++ worker's output, so the worker must confirm it.
> - Source pins and idea 100's output root are empty or assumed.
> - The README has no generated idea card block.

Worker report (verbatim):

> Worker A is done: the idea 101 C++ tool is written, but nothing is built or run.
> 
> **Files** (all under `playground/101_occlusion_query_skip/cpp/`)
> - `src/nosp_x101_query_skip.cpp` (main tool, self-check)
> - `src/x101_gl_timer.hpp/.cpp` (timer plus occlusion queries)
> - `src/x101_tree.hpp/.cpp` (tree and probability parsers)
> - `src/x101_walk.hpp` (walk, header-only)
> - `CMakeLists.txt`, `build_tool.bat`
> 
> **CLI flags:** `--self-check`, `--mesh OBJ`, `--max-group N`, `--tree FILE`, `--poses CSV`, `--view-rows FILE`, `--out PREFIX`, `--width W`, `--height H`, `--fovy F`, `--warmup W`, `--repeats R`, `--order-seed S`, `--probs NAME=PATH` (repeatable), `--arm NAME=allquery` or `--arm NAME=learned:PROBSNAME:TAULO:TAUHI` (repeatable), `--no-discrete`, `--allow-battery`. Exit codes 0, 1, 2, 3 as idea 92.
> 
> **Inputs:** tree is int32 N, then left[N], right[N], group[N], then float32 box_min[3N], box_max[3N]. Probabilities are float32 views×N, row-major.
> 
> **Outputs:** `PREFIX_query.csv` with columns `view,arm,queries,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median` (per pass, `#` header lines). Also `PREFIX_kept_NAME.bin`, uint8 views×groups, for the hole report.
> 
> **TODOs for the main session**
> - Flow must cast idea 100's int64/float64 tree to the int32/float32 layout.
> - Node boxes are rebuilt from triangle bounds, not the file's centroid boxes. Confirm.
> - Passes draw kept groups without back-face culling; the plan names none. Confirm.
> - The `PREFIX_kept_NAME.bin` output is my addition, not in the plan.
> - Compile and run pending.

2026-11-13: planned; workers started on implementation only (no build, no run, no training).

2026-11-13 (main session): the flow's tool call rebuilt with exactly the tool's flags (idea 92's tool_arguments passed bucket flags the tool rejects); the thresholds now ride in the learned arms' --arm NAME=learned:seedS:LO:HI tokens (the flow's proposed --tau does not exist); order seed set to 20261301.

2026-11-13 (main session, round 50): built clean; self-check passes; pins filled (idea 96, 95 and 100 states, 9 groups.csv, 63 idea 100 label and ONNX files); the core's GATE had gained "(cap_holdout at distance shells 2, 4 and 8)" against the plan's declared sentence and was set back to the plan's words; tests updated (25 pass). Inherited rules that can drop meshes or stop the run: pin mismatches, no AC power, the renderer, the free-disk limit, a tier with fewer than 3 meshes, a failed A/A, a missing idea 100 network or label file (all INCOMPLETE or StepFailed); none enforces holes.

2026-11-13: audit (fable, read-only): no S0. S1 fixed: the tool wrote no adjacent_same_mesh header key, so every mesh failed the header check (the first quick run ended ERROR there); the tool now keeps idea 80's rule across rounds and views (a reshuffle when the first arm would repeat the last) and writes the count. S2 fixed: a crossed band now lowers tau_lo (both budgets hold) instead of raising tau_hi; the band is calibrated on idea 100's own split (its pinned val_fraction) and far-shell held rows, as idea 100 chose its tau; this idea's scripts and idea 100's code and config are pinned. Noted, not changed: the hole report reads the walk's reached groups, not the tool's kept bins (reported only); GPU and CPU medians are summed and the query read-back stall appears in both, the same in both arms (a conservative ratio); the kept draws are back-face culled (the tool re-enables culling), not unculled as the worker's report said.

2026-11-13, full run: **PASS (unearned, degenerate learned arm)**. Full run 2026-11-13 PASS by the gate, 3/3 tiers, but UNEARNED: pooled learned pass / query-every-node pass 0.4506 (CI upper 0.4560) at T100k, 0.4958 (0.5022) at T250k, 0.5662 (0.5731) at T500k; pooled A/A 0.9990-0.9997 (hardware record VALID). The learned arm issued 0 queries and drew 100 % of the triangles on every mesh: the tool keeps a node above tau_hi with its whole subtree unqueried, and the root is above tau_hi on every view, so the learned pass is 'draw the full mesh, no queries'. What passed is that skipping every occlusion query and drawing everything is cheaper than querying every node on these meshes, not that the network helps. The flow's hole report (0.1-0.8 %) comes from the tau_lo walk and does not describe what the tool drew. [ambigious] [need revision]: a PASS is final under round 50 item 3, so it is recorded; a corrected test (a node above tau_hi keeps descending, only its own query skipped) is a new backlog entry.
