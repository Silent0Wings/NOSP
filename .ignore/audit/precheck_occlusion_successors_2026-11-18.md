# Pre-check: successors of the failed occlusion ideas (2026-11-18)

Read-only. No flow, tool, timing or training run was started. All numbers come from stored outputs in `playground/_output/<idea>/full/` (verdict.json, gate summaries, scores.json) and from the audit `.ignore/audit/audit_2026-11-15_050502.md`. Timing numbers are quoted as recorded, not re-measured.

Sample sizes: every gate in these ideas used 9 meshes (3 per tier: T100k, T250k, T500k), the worst of 3 seeds, and held-out far cap directions (idea 89). Idea 101 used 20 timed rounds per query arm.

Caveat for every "room" below: none of these six folders stores a whole-frame time. Room is therefore given against the whole-mesh draw (the brief's 12 us per frame on a 100k-triangle mesh; live culls at about 45 us) or against the parent's own baseline. Whole-frame % is marked "not stored".

## Parent results at a glance

| Parent | Recorded verdict | Measured against | Result |
|---|---|---|---|
| 101 occlusion_query_skip | PASS 3/3 (gate of 2026-11-13) | all-query pass (every node queried) | learned / all-query 0.45 (T100k), 0.50 (T250k), 0.57 (T500k) |
| 104 occlusion_draw_order | FAIL 0/3 | front-to-back draw order | learned / front-to-back 1.0003, 1.0003, 1.0001 |
| 105 occlusion_streaming_prefetch | INCOMPLETE (A/A failed on T250k) | load on demand + LRU | learned / on-demand 1.50 (T100k), 1.92 (T250k), 1.75 (T500k) |
| 108 adaptive_froxels | PASS 3/3, unearned (PASS frozen; variant only) | fixed 160 x 90 x 64 grid | learned / fixed 0.797 (T100k), 0.798, 0.800; best constant 0.772 |
| 111 instance_culling | PASS, unearned as a saving | CPU sphere test of every instance | learned cull 0.39 of baseline, but inference 4.36 ms per pass vs 0.31 ms gap |
| 112 state_sort_order | FAIL (1.13 to 1.36 times the state sort) | state sort | every arm slower; constant key 1.26 to 1.34; distance order 1.08 to 1.32 |
| 139 instance_culling_table (table arm of 111) | PASS 3/3 | CPU sphere test | table 0.49 of baseline, no network at run time |
| 155 pooled_mask_vs_whole_mesh (replaces 122) | quick smoke only | whole mesh | no verdict |

## Per successor

### 101b-descend-walk (parent 101)

- Parent: passed its own gate, but the pass is against a blocking all-query strawman. The learned arm queries 0 nodes and keeps 100 % of triangles on every mesh, so it draws the whole mesh and adds ONNX inference (70 to 437 us per view). Against a whole-mesh draw it is a loss, not a win. The audit found Python and C++ walks disagree.
- Successor: a node above tau_hi still descends, so more nodes get live queries.
- Room: the perfect cull would keep only the kept share of triangles. The all-query kept share is 40 % (T100k_3), 66 % (T100k_1), 82 % (T100k_2). So the ceiling is 18 to 60 % of the whole-mesh draw, before any query cost. Each query costs about 4 us GPU plus 4 us CPU, and T100k queries 1258 to 3600 nodes per view. One query alone costs about two-thirds of a 12 us whole-mesh draw.
- Live per-frame work: yes. This is exactly the class that loses (live culls 45 us vs 12 us whole mesh).
- A table variant covers the goal better: idea 155 (pooled per-camera-region mask, no live query).
- **Verdict: already covered by idea 155: close.**

### 104b-fragment-bound (parent 104)

- Parent: FAIL with no difference. Audit: the pass is vertex-bound (0.20 ns per triangle); fragments are 2 to 5 % of the target; `clear_share` was reported 512 times too high. Learned and front-to-back differ by about 0.03 %.
- Successor: near views filling the target, heavier shader, so fragments matter.
- Room on the far views the parent used: front-to-back overdraw is 3.1 to 3.4 % below the learned order (e.g. T100k_3: 1.477 vs 1.528; T500k_3: 1.331 vs 1.371). Since fragments are 2 to 5 % of the target, the draw-order room is well under 1 % of the whole-mesh draw.
- Near views are not in the stored data. Their fragment share is unknown.
- Live per-frame work: order is a sort; a fixed order from the mesh is a table-like answer, so no live network is needed.
- **Verdict: cannot tell: one probe on one mesh at near views (fragment share and front-to-back vs node order, timed once, indicative only). If fragments stay under about 10 % of the draw, close.**

### 105b-prefetch-policy (parent 105)

- Parent: the prefetch was unconditional (full cap every frame), and LRU stamped prefetches as used (cache churn). Its prefetch upload was never timed (`prefetch_ns` 0). The A/A spans 1 to 2 us, below clock resolution. It ended INCOMPLETE on T250k. Its learned arm was 50 % (T100k) to 92 % (T250k) slower than on-demand LRU; a random arm was 4.6 times slower.
- Successor: thresholded prefetch with predicted-need eviction; simulation first.
- Room: the most a prefetch can cut is the on-demand critical upload. That number is stored only as upload time, not as a share of frame time. No oracle (perfect-prefetch) arm exists.
- Live per-frame work: a per-frame predictor is small CPU work; no GPU network. Not decisive.
- Table variant: a precomputed per-region load order would cover it.
- **Verdict: cannot tell: one simulation, no timing: count the on-demand critical bytes per frame and compare with the mesh's draw bytes, plus a perfect-prefetch oracle arm. Build only if the critical share is above 2 %.**

### 108b-single-dispatch (parent 108; frozen, variant only)

- Parent: PASS but unearned. The constant level and the distance rule are at least as fast in all six tier arms. The audit says about 0.5 ms per pass is fixed cost (64 slice binds and draws), about 65 % of the fixed pass.
- Successor: one compute dispatch so time follows froxel count.
- Room: learned / fixed is 0.797; best constant is 0.772. The learned level is therefore 3.2 % slower than the strongest baseline (constant). Room of the learned part over that baseline: zero or negative.
- The dispatch overhead also sits in the fixed-grid baseline. A single-dispatch fixed grid must be the strong baseline. That room is not stored (frame share not stored).
- Table variant: the constant level is already the table answer.
- **Verdict: under 2 % (learned part): close. The single-dispatch change itself is an engineering check on the fixed grid, not a new learned idea.**

### 111b-expensive-target (parent 111)

- Parent: PASS, unearned as a saving. The network cut CPU cull to 0.39 of baseline, but inference (4.36 ms per pass) is 14 times the 0.31 ms gap.
- Table arm, idea 139: cull 0.49 of baseline (T100k, T250k, T500k 0.49), no network at run time, PASS 3/3 (owner's gate copied from 111, reading to be confirmed).
- Successor: aim at an expensive per-instance test (occlusion or Hi-Z) on 100k to 1M instances.
- Room: an expensive per-instance query costs about 8 us each (idea 101). The sphere test costs about 3.3 ns per instance. The expensive test is worth it only if a table holds its answer, which is 139's form.
- Live per-frame work: yes, any live per-instance query. That loses.
- **Verdict: already covered by idea 139 (table form): close.**

### 112b-cost-aware-split (parent 112)

- Parent: FAIL. 72 draw calls vs 24 (fixed 3 x 24 bucketing); about 0.5 us per extra run. Learned order is 13 to 36 % slower than state sort.
- Successor: split only where the overdraw saved beats 0.5 us per switch.
- Room: state sort is the strongest recorded arm (ratio 1). Every split arm is slower: constant key 1.26 to 1.34; distance order 1.08 to 1.32 (T500k distance is the closest at 1.08). Buckets = 1 equals the state sort. A cost-aware split can only match it.
- Room vs state sort: zero or negative.
- **Verdict: under 2 %: close.**

### 122b-precomputed-ranges

- Owner's topic 5 already closes it: replaced by idea 155 (pooled mask, whole-mesh gate).
- **Verdict: already covered by idea 155: close.**

## Ranked list: what is worth building

None of the six clears the 2 % room bar on stored numbers. Three remain open and need one cheap measurement first. Build only after the probe.

1. **105b probe (simulation, no timing).** New folder `playground/<next free id>_prefetch_policy_sim/`. Calls: the existing 105 tree and paths, on-demand LRU versus thresholded prefetch, with a perfect-prefetch oracle arm. Gate for any later timed run: the standard gate (whole frame below strongest baseline and whole-mesh draw, T100k/250k/500k, worst of 3 seeds, CI upper below 1, all costs inside the timed number, holes reported only).
2. **104b near-view probe (one mesh, one timing, indicative only).** New folder `playground/<next free id>_fragment_bound_probe/`. Calls: a fixed heavy shader on one T100k mesh at near shells; front-to-back vs node order. Gate: none for the probe; a build needs the standard gate.
3. **108b dispatch check (engineering, on a fixed grid).** Not a learned idea. Measure one fixed-grid single-dispatch pass against the current 64-dispatch pass. Only the constant level is the learned baseline. Standard gate for any build.

Nothing else is worth building now: 101b, 111b, 122b are covered by 155 or 139; 108b learned part, 112b are under 2 %; 104b far-view room is well under 1 %.

## Notes

- 111 numbers as recorded: 4.36 ms inference per pass (gate_summary) vs the audit's 40 us per view; these are different units (per pass over views vs per view). Not reconciled here.
- 105 T250k A/A failed, so its ratio is reported only.
- Idea 108 is frozen; any 108b work is a new variant folder calling its tool by pinned sha256.
- No timing was taken. "Indicative only" applies to every number that was not stored.
