# Playground idea 117 - a learned search radius per cell for nearby-object queries

**Status: PLANNED, implementation only; gate proposed; not built, not run.** The gate is PROPOSED 2026-11-13 and must be confirmed by the owner (multiple choice) before any run. Nothing here has been compiled, trained or timed.

Plan: `.ignore/implementation/plan_proximity_query_radius.md` (sections 2 to 4 hold the proposed gate, the frozen interfaces and the work split).

## What it asks

A uniform grid answers "which objects lie within radius R of p" by visiting every cell whose box lies within R. Does a small network, reading each cell, predict a shorter search radius per cell, so the query visits fewer cells and runs faster on CPU, with the misses it causes counted and reported? Per size tier, on idea 96's 9 merged meshes (their vertices are the objects), against the same grid's exact query.

## How

- `cpp/` builds `build-variants/x117/bin/nosp_x117_proximity_query_radius.exe`: a standalone CPU tool (no engine library). It builds the grid, writes the labels of the train query paths, and times the exact query (twice, the A/A pair) and the learned queries (one table per seed) on the test paths.
- `scripts/proximity_query_radius_core.py`: the gate, the grid geometry, the synthetic query paths (`split_query_paths`), the network inputs and the pinball loss. Numbers in, numbers out.
- `scripts/run_flow.py`: the flow (source, tool, queries, labels, train, timing, score, summary). It loads idea 96's flow by path for idea 93's pooled statistic, idea 56's draws and idea 73's constants.
- `configs/proximity_query_radius.json`: the settings and the pins (empty: nothing is pinned yet).
- `tests/test_proximity_query_radius.py`: pure tests (gate text, grid, query paths, loss, tables, config, stage order). They run no binary and import no torch.
- `run_all.bat`: the entry point (`--quick`, `--from`, `--only`, `--list`, `--describe-gate`).

## Before any run

1. The owner confirms or changes the gate (plan section 2).
2. The main session builds the tool (`cpp/build_tool.bat`) and pins its sha256 in the config.
3. The finished idea 95 merged meshes are pinned by sha256 in the config; `cpu_required` names the laptop's processor.
4. The main session reviews, runs the audit and only then runs `run_all.bat --quick`, then the full run.

## Files

- `cpp/src/nosp_x117_proximity_query_radius.cpp` - the tool (`--self-check`, `--mode labels`, `--mode timing`).
- `cpp/CMakeLists.txt`, `cpp/build_tool.bat` - the standalone build into `build-variants/x117`.
- `scripts/proximity_query_radius_core.py`, `scripts/run_flow.py` - as above.
- `configs/proximity_query_radius.json`, `tests/test_proximity_query_radius.py`, `run_all.bat` - as above.
