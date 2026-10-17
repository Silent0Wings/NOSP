# 10_partitioner_gradient_whole_view — Gate 1 tournament (whole-view_both)

collection: `C:\Users\silent\Github\NOSP-\playground\_output\10_partitioner_gradient_whole_view\quick\01_collect\whole-view_both`  
variant under test: **whole-view** (variant A: the cell is the whole view)  
cell rows: 64, cost rows: 384, slots: [0, 1, 2, 3, 4, 5]  
runtime memory (summed bucket memory): 518112 bytes

**Gate:** Gate 1: variant A (whole-view) has complete rows for both workloads (W_ray, W_cull) and its net oracle gain 1 - C_oracle(with overhead)/C_globalBest >= 1% on at least one depth level in at least one workload; otherwise the pair is NOTHING TO LEARN and the idea is a recorded FAIL (exit 4), never an ERROR

## The flow's recomputation (cells.csv + costs.csv + bucket_table.json)

| workload | depth level | cells | net oracle gain % | view-dependence index | flat share (<0.5%) | winner slots |
|---|---|---:|---:|---:|---:|---|
| whole-view | W_cull | 0 | 5.091568 | 0.625000 | 0.375000 | [0, 3] |
| whole-view | W_cull | 1 | 0.000000 | 0.000000 | 1.000000 | [0] |
| whole-view | W_ray | 0 | 0.000000 | 0.000000 | 1.000000 | [1] |
| whole-view | W_ray | 1 | 0.237982 | 0.625000 | 0.687500 | [0, 1, 4] |

| workload | pooled net oracle gain % | pooled view-dependence | pooled flat share | global-best slot |
|---|---:|---:|---:|---:|
| W_ray | 0.006242 | 0.312500 | 0.843750 | 1 |
| W_cull | 2.545784 | 0.312500 | 0.687500 | 0 |

## Computed rules

Source: **the tournament's own computed rules** (`tournament.json`) — verified below by the flow's recomputation.

| variant | workload | pooled net gain % | nothing to learn | dropped |
|---|---|---:|---|---|
| whole-view_both | W_ray | 0.006242 | True | False |
| whole-view_both | W_cull | 2.545784 | False | False |
- recommendation: **W_cull**
- all pairs nothing to learn: False

The same five rules, recomputed by the flow:

1. NOTHING TO LEARN (net oracle gain < 1% on every level): W_cull: no, W_ray: yes — a workload with no rows counts as NOTHING TO LEARN
2. lowest pooled net oracle gain dropped per workload: not applicable (single entrant: whole-view)
3. closed with its numbers recorded: no
4. recommended workload: W_cull (2.545784 % pooled)
5. all pairs nothing to learn: no

## Row completeness: complete

## Bucket (the entrants the tournament could use)

| slot | entrant | name | status | memory (bytes) |
|---:|---:|---|---|---:|
| 0 | 0 | bruteforce | - | ? |
| 1 | 3 | flatbvh-sah-leaf4 | - | ? |
| 2 | 3 | flatbvh-sah-leaf8 | - | ? |
| 3 | 3 | flatbvh-sah-leaf16 | - | ? |
| 4 | 8 | pca-oriented | - | ? |
| 5 | 8 | pca-oriented | - | ? |

## Agreement with the C++ tournament: match
- pairs: 16
- maxAbsDiff: 3e-09
- worst: W_cull d0 netgainpct
- note: per-level rows are compared on net gain and global-best slot; the tool repeats the workload-wide view-dependence index and flat share in every level row, so those are compared on the pooled row
- W_cull d0 globalbestslot: 0.0
- W_cull d0 netgainpct: 3e-09
- W_cull d1 globalbestslot: 0.0
- W_cull d1 netgainpct: 0.0
- W_cull pooled flatshare: 0.0
- W_cull pooled memorybytes: 0.0
- W_cull pooled netgainpct: 1e-09
- W_cull pooled viewdependenceindex: 0.0
- W_ray d0 globalbestslot: 0.0
- W_ray d0 netgainpct: 0.0
- W_ray d1 globalbestslot: 0.0
- W_ray d1 netgainpct: 1e-09
- W_ray pooled flatshare: 0.0
- W_ray pooled memorybytes: 0.0
- W_ray pooled netgainpct: 2e-09
- W_ray pooled viewdependenceindex: 0.0

