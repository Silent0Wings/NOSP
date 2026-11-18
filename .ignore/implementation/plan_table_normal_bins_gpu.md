# Plan: idea 161, table plus normal bins with everything per frame on the GPU

Status 2026-11-18: opened on the owner's order ("add it to the queue as a new variant to be built and create an index
folder for it in playground"). Nothing built or run. Todo entry: `table-normal-bins-all-gpu`.

## 1. The idea

A variant of idea 147 (winner 145's table plus per-group normal bins; read and copy only). The table row lookup from
the camera position, the test of which normal bins face away, and the writing of the draw commands move into one
GPU compute pass. The draw reads the commands through indirect draws. The CPU only starts the frame. No network at
run time.

## 2. Why

Idea 147's full run (owner_decisions item 128): 18.2 %, 22.4 % and 33.4 % faster than the whole mesh. Its bin test
runs on the CPU and was the limiting step on 67 % of its quick-run views (about 12.4 us of CPU work against 11.9 us
of GPU drawing at T100k). It passes under "the longer of GPU and CPU time" and would lose by 77 % under the sum.

## 3. Steps

1. Pre-check from idea 147's recorded full run: the GPU-only ceiling per tier, the expected cost of the compute
   pass, the room in %. Under about 2 % it rests.
2. Build: tool (147's, with the compute pass; self-check: the GPU test keeps exactly the bins the CPU test keeps),
   flow on the shared pipeline, tests, quick mode on T100k_1, estimate from a completed quick run.
3. Quick run, audit, full run if estimated at 3 hours or less.

## 4. Gate (to be declared with the build)

The owner's standard gate (`playground/PLAYGROUND_RULES.md` section 16): whole frame time below the strongest
baseline and below the plain whole-mesh draw, every mesh size, worst of 3 seeds, upper CI end below 1, every cost
counted, holes reported only. Reported arms: winner 145's plain table, idea 147's CPU-bins arm. Frame time reported
both ways (the longer of GPU and CPU; their sum).

## 5. Pre-check (2026-11-18, from recorded files only; nothing built, run or timed)

Scratch scripts: `C:\Users\Gica\AppData\Local\Temp\claude\a6b8ec732ca27106\ee711c67-63be-4980-a173-79cb51cd70d4\scratchpad\precheck161\` (`analyse147.py`, `tiers.py`).
Inputs: idea 147's full run (`playground/_output/147_one_mesh_table_normal_bins/full/04_timing`, `05_score/scores.json` for the per-seed lookup), winner 145's full run (`winning_ideas/_output/145_table_vs_live_occlusion/full/04_timing`), idea 149's precheck and quick run (compute pass and indirect costs).
Means: 3 meshes per tier, all 108 views (36 per mesh), 3 seeds, microseconds per frame. The gate uses each mesh's worst seed, so gate numbers can differ a little.

Labels: **verified** = read from a recorded file; **inferred** = a model or estimate on top of recorded numbers.

### 5.1 Achieved frames (verified: 147's full run; 145's table arm reproduced)

| tier | arm | GPU | CPU (bin test + submit) | lookup | frame, max rule | frame, sum rule |
|---|---|---:|---:|---:|---:|---:|
| T100k | whole mesh (`full`) | 13.0 | 0.5 | 0 | 13.0 | 13.6 |
| T100k | winner 145 table (147's `table_seed`, same arm: reproduced 10.2 vs 10.2) | 10.1 | 1.2 | 0.04 | 10.2 | 11.4 |
| T100k | 147 table_bins (CPU bin test) | 9.4 | 10.5 | 0.04 | 10.7 | 19.9 |
| T100k | 147 CPU back-face (`cpu_backface`, build + upload counted) | 9.6 | 0.5 + build | 0 | 1 552 | 1 552 |
| T250k | whole mesh | 28.3 | 0.5 | 0 | 28.3 | 28.8 |
| T250k | 145 table | 23.6 | 3.1 | 0.05 | 23.7 | 26.7 |
| T250k | 147 table_bins | 20.7 | 22.4 | 0.05 | 22.6 | 43.1 |
| T250k | 147 CPU back-face (counted) | 19.7 | 0.5 + build | 0 | 3 365 | 3 365 |
| T500k | whole mesh | 60.4 | 0.5 | 0 | 60.4 | 61.0 |
| T500k | 145 table | 44.4 | 6.2 | 0.06 | 44.5 | 50.2 |
| T500k | 147 table_bins | 38.8 | 41.6 | 0.06 | 41.8 | 80.5 |
| T500k | 147 CPU back-face (counted) | 40.8 | 0.5 + build | 0 | 6 874 | 6 874 |

The lookup is 147's recorded `decision_ns_per_frame` (verified: about 43 ns at T100k, 47 to 89 ns across seeds). The CPU back-face frame is dominated by its build and upload (1.4 to 7 ms per view): not a fair competitor, reported only.

Share of views where the CPU bin test is the limit (CPU time > GPU time, verified): 79 % (T100k), 82 % (T250k), 88 % (T500k).
The bins CPU time per frame is 10.5 / 22.4 / 41.6 us against 9.4 / 20.7 / 38.8 us of GPU draw.
Draws per view of 147's bins arm (merged ranges, verified, mean over meshes): about 160 (T100k), 420 (T250k), 680 (T500k).

### 5.2 GPU-only ceiling (verified inputs; CPU bin test free: frame = bins GPU + lookup)

| tier | ceiling, us | vs whole mesh, max | vs 145 table, max | vs 147 achieved, max | vs whole, sum | vs 145, sum | vs 147, sum |
|---|---:|---:|---:|---:|---:|---:|---:|
| T100k | 9.4 | 27.7 % faster | 7.3 % faster | 11.7 % faster | 30.5 % faster | 17.2 % faster | 52.6 % faster |
| T250k | 20.8 | 26.6 % faster | 12.4 % faster | 8.0 % faster | 27.9 % faster | 22.3 % faster | 51.9 % faster |
| T500k | 38.9 | 35.7 % faster | 12.6 % faster | 6.9 % faster | 36.3 % faster | 22.6 % faster | 51.7 % faster |

Reading: a free, perfect bin test would leave 7 to 13 % against the table under the max rule (the gate's rule). Under the sum rule the room against 147 is about 52 %, but 147 itself loses to the whole mesh under that rule, so that number says little.

### 5.3 Realistic estimate for 161 (inferred: model below)

Model: 161 frame = bins GPU (verified 9.4 / 20.7 / 38.8 us: same triangles, same ranges) + compute pass C + lookup on the GPU (about 0). CPU per frame about 1 us (uniform update, counter reset, dispatch, one indirect draw call; inferred from the 0.5 us of one draw call in 147's full arm).
Max rule: max(GPU, CPU) = GPU + C. Sum rule: GPU + C + 1 us. C is the open number. Two anchors from idea 149's precheck (verified there; one mesh per tier, 12 views):
- 6 us: one cull pass alone (back-face row: 5.6 / 5.7 / 5.9 us, nearly flat from 1 464 to 6 318 parts). Lower bound.
- 17 us: idea 149's empty model minus its whole mesh (17.3 / 16.9 / 17.2 us, flat across tiers): one compute pass plus an indirect draw with one command per part. Central case for 161, which also uses an indirect draw.
- 149's three-cull pass with the pyramid is 18.6 to 18.9 us, the pyramid alone 10.6 us: 161 needs no pyramid, so it is not used.

| tier | rule | 161 frame, C = 6 us | vs whole | vs 145 table | vs 147 | 161 frame, C = 17 us | vs whole | vs 145 table | vs 147 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | max | 15.4 | 18.3 % slower | 51.7 % slower | 44.6 % slower | 26.4 | 102.7 % slower | 160 % slower | 147.7 % slower |
| T250k | max | 26.8 | 5.4 % faster | 12.9 % slower | 18.6 % slower | 37.8 | 33.5 % slower | 59.4 % slower | 67.4 % slower |
| T500k | max | 44.9 | 25.7 % faster | 0.8 % slower | 7.4 % slower | 55.9 | 7.5 % faster | 25.6 % slower | 33.8 % slower |
| T100k | sum | 16.4 | 21.1 % slower | 44.4 % slower | 17.4 % faster | 27.4 | 102.2 % slower | 141 % slower | 37.9 % slower |
| T250k | sum | 27.8 | 3.6 % faster | 3.9 % slower | 35.6 % faster | 38.8 | 34.6 % slower | 45.1 % slower | 10.1 % faster |
| T500k | sum | 45.9 | 24.8 % faster | 8.7 % faster | 43.0 % faster | 56.9 | 6.7 % faster | 13.3 % slower | 29.3 % faster |

Break-even compute-pass cost C (inferred; the most useful number):
- max rule, to beat the whole mesh AND 145's table: C below 0.7 us (T100k), 2.9 us (T250k), 5.6 us (T500k). To beat 147 alone: below 1.2, 1.8, 2.9 us.
- sum rule, to beat the whole mesh: C below 3.1, 7.1, 21.1 us. To beat 145's table: C below 1.0, 5.0, 10.4 us.

So 161 beats 147 clearly only under the sum rule (17 to 43 %), as the owner expected. Against the gate's strongest baselines it fails under the max rule at every tier at any cost measured so far (149's cheapest pass is 5.6 us, which only ties 145 at T500k). Under the sum rule it fails at T100k (even the 6 us case is 21 % slower than the whole mesh) and is marginal at T250k.

### 5.4 Do the triangles change? (inferred from the design)

No: same table row, same groups, same normal bins, same back-face culling. So the GPU draw time stays at 147's bins GPU (9.4 / 20.7 / 38.8 us). The whole gain is the CPU bin-test time removed (10.5 / 22.4 / 41.6 us, minus about 1 us of CPU for 161) minus the compute pass C. Under the max rule the removed CPU time is hidden under the GPU in about 21 % of views (the other 79 % are CPU-bound), so the gain is small before C; C is added in full. That is why the max rule leaves no room.

### 5.5 Room and verdict

- Room, ceiling (5.2): 7 to 13 % against 145's table under the max rule (arithmetic on verified numbers, zero cost assumed).
- Room after the compute pass (5.3): negative at T100k and T250k under the max rule, about zero at T500k (inferred).
- The README's no-room rule ("under about 2 % of possible gain: rest"): the ceiling alone (7 to 13 %) does not trigger it. The realistic net does: after a measured compute-pass cost, the max-rule room is below 0 % at T100k and T250k and about 0 % at T500k. Under the sum rule the room against 147 is positive, but the whole-mesh gate fails at T100k.

**Verdict: REST (do not build yet).** Under the max rule (the gate's rule) 161 does not beat 145's table at any tier with any compute-pass cost measured in this repo. Under the sum rule it beats 147 by 17 to 43 %, but still fails the whole mesh at T100k. The verdict would change only with a measured compute pass plus indirect draw below 0.7 us at T100k, 2.9 us at T250k and 5.6 us at T500k (max rule). Nothing recorded supports that; the cheapest measured pass is 5.6 us.

Caveats: one run of 147 (3 seeds, 9 meshes); idea 149's pass costs come from one mesh per tier, 12 views, a quick run (not a full run); 161's CPU submit and lookup costs are modelled; the GL indirect path is not measured here. Pre-check numbers are not gate numbers.

## 6. Design (only if the owner overrides the rest; nothing here is built)

Buffers (static, uploaded once at build time; no network at run time):
- table rows: idea 145's bucket table as 147 reads it (group keep flags per bucket row); the row index is computed in the shader from the camera position with the same bucket rule.
- group normal bins: per group and bin, a normal cone (axis, cosine and sine of the half-angle), a bounding sphere, the bin's element range (offset, count). About 40 bytes per bin; G x 6 slots (8.8k, 19.9k, 37.9k at the three tiers).
- per-frame uniform: camera position (12 bytes) and the frame's counter reset (4 bytes).
- output: an indirect command buffer (5 ints per command), one slot per bin (zero count if skipped), or a compacted list with an atomic counter.

Compute pass: one invocation per (group, bin) slot, workgroups of 64. Each workgroup reads the table row once (into shared memory), checks the group's keep flag, runs the same cone test as 147's CPU code (same constants, same 1e-5 margin), and writes its command (count = bin range, or 0). Compaction: atomic append into a counter (cheap; order does not change the picture); zero-count commands are the fallback. Then one memory barrier and one indirect multi-draw over the compacted list, with the count read from the counter (GL 4.6 `glMultiDrawElementsIndirectCount`; on a 4.3 to 4.5 context, use the upper bound G x 6 with zero-count commands).

CPU per frame: write the uniform, reset the counter, dispatch, barrier, one multi-draw-indirect call (about 16 bytes to the GPU).

Check that the GPU test equals 147's CPU test: on the built-in self-check mesh and on the recorded views, read back (outside the timed path only) the kept-bin set of the GPU pass and compare it with 147's CPU list. The GPU's skipped set must equal the CPU's (same constants, conservative), and the drawn triangle count must be identical. Any difference is a failure, not a hole.

## 7. Arms and gate (when built)

Gate: the owner's standard, as the README states it: for every tier, worst of 3 seeds, the max-rule frame of 161 below both the whole mesh and 145's table; the upper end of the 95 % CI below 1; A/A limits (within 0.25 % of 1, half-width at most 0.5 %); every cost counted; holes reported only. Reported beside it: 145's table, 147's CPU-bins arm, and the sum rule. A pass where 147 or 145 is faster on a tier is not clean.

Arms per run: `full`, `full_b` (A/A); `table_seed<S>` (145's arm, reported); `table_bins_cpu_seed<S>` (147's arm, reported, same run); `table_bins_gpu_seed<S>` (gated); `compute_only_seed<S>` (compute pass, no draw: reported, to split the cost); `indirect_empty` (one indirect draw of an empty list: reported, to split the indirect overhead).

## 8. Risks

1. The compute pass costs more than the room. This is the main risk, and it is already the verdict: at least 6 us measured, while the room in the max rule is 1 to 3 us.
2. Zero-count commands: up to G x 6 slots per frame (38k at T500k). Driver cost per command is not measured. Idea 149 measured about 17 us flat for 1.5k to 6.3k indirect commands, so it is unclear whether 38k costs more. Compaction adds a pass (about C again).
3. Multi-draw-indirect with thousands of commands: the driver may validate each command; not measured here.
4. Merged ranges are lost: 147's 160 to 680 merged ranges per view become per-bin commands; the GPU draw may get slower on the same triangles (inferred, not measured).
5. Atomic append order is not fixed: draws are order-independent for the depth test, but the self-check must compare sets, not lists.
6. Moving the lookup to the GPU saves about 43 ns per frame (verified). Negligible against the costs above.
7. GL version: indirect count needs GL 4.6, and the gate is blocked below 4.3. The RTX 3080 context in 147's run was accepted by its gate (4.3 or above); 4.6 is not verified here.

## 9. What must be measured in the quick run (only if the owner orders a build anyway)

- GPU time of the compute pass alone (GL_TIME_ELAPSED around the dispatch): the real C per tier, with and without the atomic.
- GPU time of the indirect multi-draw of the compacted list and of an empty list: the indirect overhead.
- CPU time per frame of the submit (uniform, reset, dispatch, one call): about 1 us expected; if more, the sum rule gets worse.
- Number of skipped bins on the GPU and on the CPU: equal (the check in section 6).
- The GL version of the context.
- Then the max-rule and sum-rule frames per tier against the break-even values in 5.3. Build only if C is under 0.7 / 2.9 / 5.6 us.
