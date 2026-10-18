# 25_partitioner_gradient_frustum_cells_exact_depth

**What:** idea 12 (variant C: screen tile x view-depth slice, Gate 1) with one change. The frustum cells' depth slices span the mesh's **exact vertex-depth extent** along the view axis (`--slice-range exact`), not its bounding sphere's entry and exit.

**Why:** measured before this run (findings §6.48): on the bunny, the mesh fills a median 72 % of the bounding-sphere depth range over 200 view directions (min 50 %). Idea 12's slices therefore spend about 28 % of their depth on empty space. The question is whether tight slices turn idea 12's NOTHING TO LEARN into a measurable net gain. Owner decision 2026-10-18 (oracle-integrity `tight-obb-depth-intervals`).

**Unchanged:** configurations, poses, bucket, the whole-view baseline (it does not slice) and the gate below, which is idea 12's, declared before idea 12's first full run. Idea 12 and its verdict are untouched.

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

## Latest result (full, 2026-10-09)

Parameters: radius scales 0.4, 0.6, 1, 2, 4, 8 × 1024 directions = 6144 poses, 64 × 64 rays,
look offset 0, bucket of 6 slots (bruteforce, flatbvh-sah-leaf4/8/16, pca-oriented ×2 — the
duplicate pca row comes from the shared default spec table). Whole-view baseline over the same
poses. Collection: ~1 h wall on 12 threads (Σ 3388 s over the 12 configurations + baseline).

**FAIL (exit 4): 0 / 24 (configuration, workload) rows clear 1 % on any level.**

| | best configuration | pooled net gain | best level net gain |
|---|---|---:|---:|
| W_ray | T4 S2 uniform | −14.0 % | −8.2 % (level 0) |
| W_cull | T2 S2 log | −77.2 % | −45.1 % (level 0) |

- Every configuration is negative at every level, and gain worsens monotonically with S and
  with distance (W_ray at the farthest shell: −90 % at S = 2, −269 % at S = 4). More
  slices mean more restarts; far shells mean more rays that cross every slice and miss.
- Gross gain (the booked restart and duplicate tests removed) is also negative everywhere
  (best −8.0 % / −62.4 %). Overhead is not the only cost: each cell query re-walks the
  tree and re-tests boxes that a single whole-view query tests once.
- The cell choice IS view-dependent (W_ray view-dependence index up to 0.58 at T = 4;
  `cell_maps.md` shows sah-leaf4 in the screen centre and bruteforce at the edges and in
  empty slices), but the per-cell gain is far smaller than the decomposition's price.
- Union vs full frustum: **0 missing, 0 extra** objects over all 12 × 6144 poses, so no
  W_cull row is flagged. Slots never disagreed on a closest hit (0 mismatches).
- Layout suite: 444,400 checks, 0 failures.

Report: `playground/_output/12_partitioner_gradient_frustum_cells/full/04_gate1_decision/gate1_summary.md`
(+ `gate1_rows.json`, `cell_maps.md`, `03_tournament/tournament.md`).
