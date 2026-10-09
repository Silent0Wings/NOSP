# 10_partitioner_gradient_whole_view — Gate 1 tournament (nothing)

collection: `C:\Users\silent\Github\NOSP-\playground\_output\10_partitioner_gradient_whole_view\_selftest\nothing`  
variant under test: **whole-view** (variant A: the cell is the whole view)  
cells: 32 rows, cost rows: 128, slots: [0, 1, 2, 3]  
runtime memory (summed bucket memory): 10485760 bytes

**Gate:** Gate 1: variant A (whole-view) has complete rows for both workloads (W_ray, W_cull) and its net oracle gain 1 - C_oracle(with overhead)/C_globalBest >= 1% on at least one depth level in at least one workload; otherwise the pair is NOTHING TO LEARN and the idea is a recorded FAIL (exit 4), never an ERROR

## Tournament table

| variant | workload | depth level | net oracle gain % | view-dependence index | flat share (<0.5%) | winner slots |
|---|---|---:|---:|---:|---:|---|
| whole-view | W_cull | 0 | 0.0000 | 0.0000 | 1.0000 | [0] |
| whole-view | W_cull | 1 | 0.0000 | 0.0000 | 1.0000 | [0] |
| whole-view | W_ray | 0 | 0.0000 | 0.0000 | 1.0000 | [1] |
| whole-view | W_ray | 1 | 0.0000 | 1.0000 | 1.0000 | [0] |

| variant | workload | pooled net oracle gain % | pooled view-dependence | pooled flat share | global-best slot |
|---|---|---:|---:|---:|---:|
| whole-view | W_ray | 0.0000 | 0.5000 | 1.0000 | 1 |
| whole-view | W_cull | 0.0000 | 0.0000 | 1.0000 | 0 |

## Computed rules

1. NOTHING TO LEARN (net oracle gain < 1% on every level): W_cull: yes, W_ray: yes — a workload with no rows counts as NOTHING TO LEARN
2. lowest pooled net oracle gain dropped per workload: not applicable (single entrant: whole-view)
3. closed with its numbers recorded: yes — nothing to learn under both workloads
4. recommended workload: none (no surviving pair)
5. all pairs nothing to learn: yes

## Row completeness: complete

## Cross-check against tournament.json: mismatch
- pairs: 1
- maxAbsDiff: 0.99
- worstPair: W_ray d0
- W_ray d0: 0.99

