# 12_partitioner_gradient_frustum_cells

**Status: IMPLEMENTED — awaiting the full run.** `run_all.bat` runs the whole flow;
the verdict below is filled in from the first `full` run only (quick runs are wiring
checks, never results).

**Idea:** Variant C of the partitioner gradient. A cell is a piece of the current view:
the screen is cut into T × T tiles and the view depth into S slices (T ∈ {2, 4},
S ∈ {2, 3, 4}, uniform or log spacing: 12 configurations). Every cell queries one
global bucket of structures and may pick its own. The price of the decomposition is
charged to C: a ray that crosses into a later slice restarts at the root, every cell
query after the first re-tests the root, and an object visible in several cells is
tested in each of them.

- todo.md entry: `partitioner-gradient-frustum-cells`
- Plan: `.ignore/implementation/plan_partitioner_gradient_frustum_cells.md`
- Parent (shared contracts, tournament rules): `.ignore/implementation/plan_partitioner_gradient.md`

## Gate (declared before any full result)

> **Gate 1, variant C rows.** Tournament rows (pooled and every depth level) exist for
> all 12 configurations × both workloads (W_ray triangle traversal, W_cull frustum
> culling). The global best is taken from a **whole-view baseline over the same poses
> and the same bucket**: one structure, whole bunny, no layout overhead (parent plan
> §1.3). **PASS** when, in addition, at least one (configuration, workload) has a net
> oracle gain `1 − C_oracle(restart + duplicate overhead charged) / C_globalBest`
> ≥ 1 % on at least one depth level. A W_cull row of a configuration whose cell union
> misses objects of the full-frustum query is flagged `conservative-test mismatch`
> and not ranked (plan §2 rule 2b). Otherwise **FAIL** (exit 4): every configuration
> is NOTHING TO LEARN. Missing rows: INCOMPLETE (exit 3).

Keep or drop of variant C against A and B is the parent's Gate 1 rule 2. This folder
supplies C's rows.

## What is implemented

| File | What it is |
|---|---|
| `include/nosp/spatial/FrustumCellLayout.hpp`, `src/spatial/FrustumCellLayout.cpp` | the layout: tile × slice indexing, slice boundaries (uniform / log), ray segments cut at the slice planes, cell sub-frusta built like the shared extractor's |
| `tests/spatial/test_frustum_cell_layout.cpp` | the plan's Stage 3 table (target `nosp_frustum_cell_layout_tests`, CTest `frustum_cell_layout`) |
| `src/spatial/PartitionerGradientLabeler.cpp` (shared) | W_ray stops at the slice of the first hit; restarts and duplicates booked as overhead for C; union-vs-full diagnostics per pose |
| `src/spatial/GradientTournament.cpp`, `src/tools/PartitionerGradientMain.cpp` (shared) | `--variant frustum-cells --tiles --slices --spacing`, `--threads`, and `--baseline DIR` for the whole-view global best |
| `scripts/run_flow.py` | layout suite → baseline + 12 collections → tournament → decision |

## Flow

```
01_layout_tests    nosp_frustum_cell_layout_tests
02_collect         baseline_whole-view/ + C_T{2,4}_S{2,3,4}_{uniform,log}/ (same poses, same bucket)
03_tournament      nosp_partitioner_gradient --tournament <12 dirs> --baseline <whole-view>
04_gate1_decision  gate1_summary.md, gate1_rows.json, cell_maps.md (T x T x S winner maps)
```

Outputs: `playground/_output/12_partitioner_gradient_frustum_cells/<mode>/`.

## Latest result

(none yet from a full run)
