# 10_partitioner_gradient_whole_view — Gate 1 tournament (whole-view_both)

collection: `C:\Users\silent\Github\NOSP-\playground\_output\10_partitioner_gradient_whole_view\full\01_collect\whole-view_both`  
variant under test: **whole-view** (variant A: the cell is the whole view)  
cell rows: 12288, cost rows: 73728, slots: [0, 1, 2, 3, 4, 5]  
runtime memory (summed bucket memory): 518112 bytes

**Gate:** Gate 1: variant A (whole-view) has complete rows for both workloads (W_ray, W_cull) and its net oracle gain 1 - C_oracle(with overhead)/C_globalBest >= 1% on at least one depth level in at least one workload; otherwise the pair is NOTHING TO LEARN and the idea is a recorded FAIL (exit 4), never an ERROR

## The flow's recomputation (cells.csv + costs.csv + bucket_table.json)

| workload | depth level | cells | net oracle gain % | view-dependence index | flat share (<0.5%) | winner slots |
|---|---|---:|---:|---:|---:|---|
| whole-view | W_cull | 0 | 5.017240 | 0.625977 | 0.394531 | [0, 3] |
| whole-view | W_cull | 1 | 0.000000 | 0.000000 | 1.000000 | [0] |
| whole-view | W_cull | 2 | 0.000000 | 0.000000 | 1.000000 | [0] |
| whole-view | W_cull | 3 | 0.000000 | 0.000000 | 1.000000 | [0] |
| whole-view | W_cull | 4 | 0.000000 | 0.000000 | 1.000000 | [0] |
| whole-view | W_cull | 5 | 0.000000 | 0.000000 | 1.000000 | [0] |
| whole-view | W_ray | 0 | 0.000000 | 0.000000 | 1.000000 | [1] |
| whole-view | W_ray | 1 | 0.000000 | 0.000000 | 1.000000 | [1] |
| whole-view | W_ray | 2 | 0.000000 | 0.000000 | 1.000000 | [1] |
| whole-view | W_ray | 3 | 0.000000 | 0.000000 | 1.000000 | [1] |
| whole-view | W_ray | 4 | 0.000000 | 0.000000 | 1.000000 | [1] |
| whole-view | W_ray | 5 | 0.000000 | 0.000000 | 1.000000 | [1] |

| workload | pooled net oracle gain % | pooled view-dependence | pooled flat share | global-best slot |
|---|---:|---:|---:|---:|
| W_ray | 0.000000 | 0.000000 | 1.000000 | 1 |
| W_cull | 0.836207 | 0.104329 | 0.899089 | 0 |

## Computed rules

Source: **the tournament's own computed rules** (`tournament.json`) — verified below by the flow's recomputation.

| variant | workload | pooled net gain % | nothing to learn | dropped |
|---|---|---:|---|---|
| whole-view_both | W_ray | 0.000000 | True | False |
| whole-view_both | W_cull | 0.836207 | False | False |
- recommendation: **W_cull**
- all pairs nothing to learn: False

The same five rules, recomputed by the flow:

1. NOTHING TO LEARN (net oracle gain < 1% on every level): W_cull: no, W_ray: yes — a workload with no rows counts as NOTHING TO LEARN
2. lowest pooled net oracle gain dropped per workload: not applicable (single entrant: whole-view)
3. closed with its numbers recorded: no
4. recommended workload: W_cull (0.836207 % pooled)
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
- pairs: 32
- maxAbsDiff: 4.58e-07
- worst: W_cull pooled flatshare
- note: per-level rows are compared on net gain and global-best slot; the tool repeats the workload-wide view-dependence index and flat share in every level row, so those are compared on the pooled row
- W_cull d0 globalbestslot: 0.0
- W_cull d0 netgainpct: 3e-09
- W_cull d1 globalbestslot: 0.0
- W_cull d1 netgainpct: 0.0
- W_cull d2 globalbestslot: 0.0
- W_cull d2 netgainpct: 0.0
- W_cull d3 globalbestslot: 0.0
- W_cull d3 netgainpct: 0.0
- W_cull d4 globalbestslot: 0.0
- W_cull d4 netgainpct: 0.0
- W_cull d5 globalbestslot: 0.0
- W_cull d5 netgainpct: 0.0
- W_cull pooled flatshare: 4.58e-07
- W_cull pooled memorybytes: 0.0
- W_cull pooled netgainpct: 4e-09
- W_cull pooled viewdependenceindex: 4.27e-07
- W_ray d0 globalbestslot: 0.0
- W_ray d0 netgainpct: 0.0
- W_ray d1 globalbestslot: 0.0
- W_ray d1 netgainpct: 0.0
- W_ray d2 globalbestslot: 0.0
- W_ray d2 netgainpct: 0.0
- W_ray d3 globalbestslot: 0.0
- W_ray d3 netgainpct: 0.0
- W_ray d4 globalbestslot: 0.0
- W_ray d4 netgainpct: 0.0
- W_ray d5 globalbestslot: 0.0
- W_ray d5 netgainpct: 0.0
- W_ray pooled flatshare: 0.0
- W_ray pooled memorybytes: 0.0
- W_ray pooled netgainpct: 0.0
- W_ray pooled viewdependenceindex: 0.0

