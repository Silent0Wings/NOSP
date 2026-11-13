# Idea 101 - learned skipping of GPU occlusion queries

**Status:** PLANNED, implementation only; gate proposed, not confirmed; not built, not run.

The gate in the plan is a proposal (plan section 2). The owner confirms or changes it by multiple choice before any run.

## What it asks

Engines test tree nodes for occlusion with GPU queries, and each query costs GPU and CPU time and stalls the pipeline.
Idea 100's network reads the camera position and says a node is surely visible or surely hidden. Does skipping the
queries for those nodes make the occlusion pass cheaper than querying every node the walk reaches? Per size tier, on
idea 96's 9 merged meshes, with idea 89's held-out far cap views.

## How

- Idea 100's trained networks, its tree over idea 79's groups and its visibility labels are read from its finished run, never retrained.
- Two thresholds per seed, chosen on idea 100's held-out calibration poses: tau_lo (at most 0.1 % of visible nodes below it) and tau_hi (at most 1 % of hidden nodes above it).
- The tool (`cpp/`, `build-variants/x101/bin/nosp_x101_query_skip.exe`, a copy of idea 92's tool) times, per view, a depth pre-pass, the breadth-first query walk and the kept draw. Arms: `allquery`, `allquery_b` (A/A), `learned_seedS`.
- The gate compares the pooled CPU plus GPU time of the learned pass with the same pass querying every node; idea 93's pooled_core gives the per-tier median and joint CI.

## Files

- `scripts/run_flow.py` - the flow (source, tool, tree, train, probs, timing, score, summary).
- `scripts/query_core.py` - the gate sentence, its `GateSpec`, the thresholds, the band walk, the arguments and the binary layouts.
- `configs/query_skip.json` - the settings and the pins (empty until the files are final).
- `tests/test_query_skip.py` - the gate, the thresholds, the walk, the layouts and the stage list. They run no binaries and import no torch.
- `run_all.bat` - the entry point.
- `cpp/` - the tool's sources and `build_tool.bat` (written by the C++ worker).

## Gate (verbatim from the plan, proposed)

for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the GPU plus CPU time of the occlusion pass (a depth pre-pass of the previous view's visible groups, then one GL_ANY_SAMPLES_PASSED query per tested node box, read back level by level, then the kept groups drawn) with the learned skip (nodes with keep_prob above tau_hi taken as visible and below tau_lo as hidden, not queried) / the same pass querying every node the walk reaches < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the full query pass timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. Holes (visible groups taken as hidden) are reported only.

## Open items (main session)

- `order_seed` is null in the config; the plan names none.
- `warmup` and `repeats` are copied from idea 97's pick_cost config.
- The threshold flag `--tau NAME=LO,HI` is proposed here; the plan names only `--probs` and `--tree`.
- The plan's `choose_band` signature names its budgets in the reverse of its text; the code follows the text.
- Tool, pins and source runs (idea 96, 95, 100) are not yet recorded.

## Run

    playground\101_occlusion_query_skip\cpp\build_tool.bat
    playground\101_occlusion_query_skip\run_all.bat --quick
