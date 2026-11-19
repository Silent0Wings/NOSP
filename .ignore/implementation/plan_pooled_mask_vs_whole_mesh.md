# Plan: idea 155, idea 122's pooled mask alone against the whole mesh (owner choice 2026-11-18)

A variant of idea 122 (`playground/122_occlusion_pooled_masks_async/`, FAIL 0/3, read only). Not a root: parent 122.
Owner, multiple choice, 2026-11-18: "Yes, pooled-only variant" (todo `pooled-masks-whole-mesh-variant`; result and audit of
122: owner_decisions items 110 and 111). Folder `playground/155_pooled_mask_vs_whole_mesh/`, tool `build-variants/x155/`.
Built 2026-11-18 by a build worker. NOT RUN: no quick run, no full run.

## 0. Why 122 failed, and what this idea keeps

| idea 122 | here |
|---|---|
| Gated arm: the pooled mask until a network's exact mask is ready on a second thread. | Gated arm: the pooled mask ALONE. No network at run time, no second thread. |
| Baseline: back faces removed exactly on the CPU before the timer, so its decision cost nothing. | Baseline: the whole mesh, one draw call, the GPU's hardware back-face culling. |
| The pooled arm copied a mask and rebuilt its draw ranges every frame (6-39 us of CPU per frame). | The draw ranges of all 100 regions are built once at start; a frame does one lookup and one multi-draw. |
| 64 draws per timer query with one depth clear: draws 2 to 64 hit a full depth buffer. | Every draw iteration starts with a depth clear, inside the timed region (idea 147's rule). |
| Holes not measured. | Holes of the pooled mask and of the fixed mask counted on held-out views (reported only). |
| Pool built with the network on the CPU. | Pool built with the network on the GPU, checked equal to the CPU session (rule section 14). |

## 1. What is compared (idea 96's 9 merged meshes, idea 79's groups with max_group 64, idea 99's 8 camera paths of 240 frames)

| arm | per frame | role |
|---|---|---|
| `full`, `full_b` | the whole mesh, one glDrawElements, two uploads | A/A control; `full` is the GATED BASELINE |
| `pooled_seed<S>` | the lookup of the camera's region among the 100 pooled regions (nearest ball that holds the camera, else the nearest centre: one pass over 100 centres), then one glMultiDrawElements over that region's stored ranges of the resident index buffer | GATED |
| `fixed_mask` | idea 125's one fixed mask (a cell is drawn when at least half of idea 100's training poses see it), its ranges stored, one glMultiDrawElements | reported |
| `gpu_cull` | a live cull on the GPU: one compute pass tests every group (bounding sphere against the six frustum planes; normal cone against the camera, so a group whose triangles all face away is skipped) and writes the indirect draw commands into a GPU buffer; one indirect multi-draw reads them; nothing returns to the CPU | reported |

Every arm is drawn with the GPU's hardware back-face culling on. One timer query holds 64 iterations; each iteration is a
depth clear, the arm's whole per-frame work (the lookup; for `gpu_cull` the planes, the uniforms and the compute pass) and
its draw. So every cost is inside both clocks. Frame cost = max(CPU ns, GPU ns) per iteration.

## 2. The gate, DECLARED 2026-11-18

DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138): the standard gate. Against every real baseline
of the idea (the whole mesh, idea 125's fixed mask, the live GPU cull), each on every tier.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on 8 camera paths per mesh of 240 frames (idea 99's split_camera_paths, seed 20261299), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over frames of the frame cost of the pooled arm (idea 122's pooled region masks, 100 per mesh and seed, built ahead of time; per frame the lookup of the camera's region and one multi-draw of that region's stored ranges of one resident index buffer; no network at run time; the lookup and the submission run every frame inside the timed region) is below each of the same sums for (a) the whole mesh drawn with one call and the GPU's hardware back-face culling, (b) idea 125's fixed mask, and (c) a live back-face and frustum cull done on the GPU (its compute pass and indirect draw inside the timed region), each as its median over the tier's meshes, and the upper end of each comparison's 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, is below 1 as well: every ratio < 1 and every CI upper end < 1. Every arm uses the GPU's hardware back-face culling; the frame cost is max(GPU time, CPU time on the render thread) per draw, every draw starting with a depth clear. Per tier, a pooled A/A control (the whole mesh drawn from two uploads) must be within 0.25 % of 1 with a CI half-width of at most 0.5 %, else INCOMPLETE; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. Holes of the pooled mask and of the fixed mask on idea 96's held-out far cap views are counted and reported only; holes are not a pass/fail criterion. Reported only, never gated: the triangles sent, the time per decision (p50 / p95 / p99), and a pool that hides nothing.

GateSpec: `every` `tier`, minimum 3 units; six criteria, each `< 1`: `median_ratio_vs_full`, `ci_upper_vs_full`,
`median_ratio_vs_fixed_mask`, `ci_upper_vs_fixed_mask`, `median_ratio_vs_gpu_cull`, `ci_upper_vs_gpu_cull`; NOT model-scored
(the gated arm is a stored mask and a lookup, not a model's prediction at run time; as idea 147). Baselines: the whole mesh
(one draw call, hardware back-face culling), idea 125's fixed mask and the live GPU cull, same paths, same rounds.

Points for the owner to confirm or change:

1. A pool that hides nothing is reported, not a block. Idea 122 ended INCOMPLETE when a network decided nothing; here such a
   mesh simply cannot win and the tier's median over its 3 meshes decides. (T100k_1 is such a mesh: section 5.)
2. Holes are counted on idea 96's held-out far cap views (108 per mesh), where ray labels exist, not on the path frames.
3. A PASS will not be clean (rule section 11): the fixed mask is expected to be faster than the pooled arm in every tier
   (section 6). The summary marks it; nothing graduates without the owner.

## 3. How the pooled mask relates to idea 125's fixed mask, and what this idea adds

Plainly: on time, nothing. The fixed mask is expected to stay about 3 to 8 times faster than the pooled mask.

| | fixed mask (idea 125's `constant` arm) | pooled mask (idea 122's, here) |
|---|---|---|
| what it is | ONE mask per mesh: a cell is drawn when at least half of the training poses see it | 100 masks per mesh and seed: each the union of the network's answers at 7 camera points of a region |
| depends on the camera | no | yes (the region of the camera) |
| recorded draw time against the whole mesh | 0.25 / 0.10 / 0.20 at T100k / T250k / T500k, 75-90 % faster (idea 125's full run) | 14 % / 13 % / 18 % faster (idea 122's full run, owner_decisions item 111) |
| triangles drawn, share of the mesh (pre-check below) | 8-28 % | 44-100 % |
| visible groups it hides on held-out views (pre-check below) | 21-84 %, a hole on every view | 0.00-0.13 % (worst seed), a hole on 1-59 % of the views |

Pre-check, computed by the build worker from recorded files only (idea 122's full-run pools, idea 125's recorded fixed
masks, idea 136's ray labels of the 108 held-out far cap views per mesh; no run; to be confirmed by this idea's `holes`
stage):

| mesh | triangles the rays see | fixed: triangles drawn | fixed: visible groups hidden | pooled: triangles drawn (largest seed) | pooled: visible groups hidden (worst seed) | pooled: views with a hole (worst seed) |
|---|---:|---:|---:|---:|---:|---:|
| T100k_1 | 17 % | 26 % | 21 % | 100 % | 0.00 % | 1 % |
| T100k_2 | 33 % | 15 % | 83 % | 79 % | 0.13 % | 43 % |
| T100k_3 | 7 % | 23 % | 55 % | 49 % | 0.09 % | 9 % |
| T250k_1 | 21 % | 9 % | 81 % | 85 % | 0.07 % | 42 % |
| T250k_2 | 13 % | 16 % | 60 % | 84 % | 0.07 % | 26 % |
| T250k_3 | 13 % | 8 % | 78 % | 86 % | 0.03 % | 12 % |
| T500k_1 | 12 % | 16 % | 73 % | 74 % | 0.11 % | 59 % |
| T500k_2 | 12 % | 20 % | 66 % | 83 % | 0.08 % | 46 % |
| T500k_3 | 9 % | 28 % | 53 % | 66 % | 0.07 % | 31 % |

What the idea adds over the fixed mask:

- A mask that almost never hides what the rays see, where the fixed mask hides most of it. The fixed mask's speed comes
  largely from not drawing visible geometry; that was not measured before.
- The first hole count of both masks, on the same views.
- A fair record of idea 122's pooled arm: whole-mesh baseline with hardware culling, every cost inside the timed region.

What it does not add: speed over the fixed mask; anything over winner 145's table (the pooled mask is a coarser table of
the same network: 100 regions against 145's view buckets; 145 is frozen and its views are other views, so it is not drawn
here). The rays see 7-33 % of the triangles and the pooled mask draws 44-100 %: most of the room is left on the table.

## 4. The tool and the flow

Tool `nosp_x155_pooled_whole` (`cpp/`, built by `cpp/build_tool.bat` into `build-variants/x155`; raylib built there at
OpenGL 4.3, as idea 123):

- `nosp_x155_pooled_whole.cpp`: idea 122's tool (arguments, path file, layout, welding, ranges, round order) with every
  network removed; the units of section 1; `--self-check` (no window), `--gl-check` (hidden window, untimed: GL 4.3, the
  compute program, the GPU cull against its CPU reference on 64 cameras, the picture of every draw path compared with the
  whole mesh's), `--print-groups`.
- `x155_pool.{hpp,cpp}`: the pool parser and lookup (idea 122's), the group cone and sphere, the frustum planes, the CPU
  reference of the cull, their self-checks (the cone never removes a group with a front-facing triangle: checked against the
  exact per-triangle test on a built-in sphere, 400 eyes).
- `x155_gl.{hpp,cpp}`: idea 123's GL helpers (compute, storage buffers, indirect draws), plus glMultiDrawElements and the
  depth clear.
- The tool links no network code path of its own; `network_at_run_time=0` is written in every frame file's header.
- `decision_ns`: the lookup alone, the mean of 256 lookups timed in one block per frame (a single lookup is below the
  clock's 100 ns tick); reported as p50 / p95 / p99 over the frames. The same lookup also runs inside every timed iteration.

Flow (`scripts/run_flow.py`, shared pipeline), stages: `source` (pins; ideas 96, 95, 136 read), `tool` (pin, self-check,
gl-check), `estimate`, `tree`, `pool`, `fixed`, `holes`, `paths`, `timing`, `score`, `summary`.

Where and when a network runs:

| stage | network | device | rows |
|---|---|---|---|
| `pool` (ahead of time) | idea 100's camera network (idea 136's files), one row per camera point | GPU (torch CUDA, FP32, one batch per mesh and seed); `playground/_shared/gpu_train.resolve_device()`: CUDA or a loud error | 100 regions x 7 points = 700 per mesh and seed; 18 900 in the full run (9 x 3), 700 in the quick run |
| every other stage, and the tool | none | - | 0 |

Equal answers: a row with an output within 1e-4 (pre-sigmoid) or 2e-6 (probability) of the walk's threshold is redone with
the CPU session (ONNX Runtime; its float32 sigmoid is only good to about 1e-7, which matters when tau is 2e-5), and 128 other
rows per unit are compared with it; a differing keep decision stops the stage. Measured while building (not a flow run): on
all 27 networks the 700 rows gave 0 differing decisions after the recheck (all rows compared), 36 to 413 rows per unit were
redone on the CPU, and the GPU pass took 4-13 ms per unit. The walk and the union are numpy (700 rows: milliseconds).

`estimate` stage (updated 2026-11-18): quick run = the planned seconds of `pool` and `timing` before the run (quick sizes x
the config's quick_planning rates; not measured). Full run = the seconds of a completed quick run's `pool` and `timing`
stages, scaled to the full sizes (pool by network rows; timing by its iterations, meshes x arms x frames x rounds x draws,
plus 0.16 ns per extra triangle drawn, the whole mesh's recorded draw cost per triangle in idea 122's full run; every arm
counted as the whole mesh). No completed quick run: no number is printed and the full run stops with a message. Limits:
30 min for the network stage, 6 h for the timing stage. The quick run now draws T100k_1 (92,507 triangles), not the
1,160-triangle pair; the old 2.2 to 2.7 h figure came from the tiny mesh and is withdrawn (not measured).

## 5. Pre-check of the four failure sources (owner_decisions item 114)

1. Model fits the data? No model runs at run time. The masks come from idea 100's network (idea 136's usable networks). On
   T100k_1 that network removes almost nothing (the pooled mask draws 98.9-100 % of the triangles), so that mesh cannot
   win; the T100k tier then needs both other meshes below 1 for its median, and its interval is wider.
2. Data dense and good enough? 100 regions per mesh; 99 % of the held-out far cap views fall inside a region ball. Holes in
   the pre-check: at most 0.13 % of the visible groups, but 1-59 % of the views have at least one.
3. Inference format fast? There is no inference per frame. The decision is a pass over 100 centres (expected 0.1-0.3 us;
   measured by the run as p50 / p95 / p99). Build time: 18 900 network rows, milliseconds on the GPU.
4. CPU inference for GPU work, hand-off included? No inference. The hand-off that remains is the draw itself: the pooled
   arm submits one multi-draw whose ranges are CPU arrays. CORRECTED 2026-11-18 (audit): per frame the pooled arm issues
   about 2 draw ranges (max 4), not 60-495. The stored ranges of a region on idea 122's recorded pools (56-86 at T100k,
   160-200 at T250k, 300-495 at T500k) are the list of one multi-draw, not separate draw calls; the fixed mask needs 1-48. Idea 122's pooled arm spent
   6-39 us of CPU per frame against 5-55 us of GPU time, and was CPU-bound on every frame of T100k_3; part of that was the
   range rebuild that is gone here, the rest is this submission. If the run shows CPU-bound frames (reported per mesh),
   two next steps exist, neither built: draw a hidden group that sits between two kept ones (fewer ranges, a few more
   triangles, no hole), or keep the regions' commands in a GPU buffer and draw indirect, as the `gpu_cull` arm does.

## 6. The room to win (numbers from idea 122's recorded full run)

- owner_decisions item 111: pooled only against the whole mesh 14 % / 13 % / 18 % faster at T100k / T250k / T500k.
- From the same frame files, per mesh, pooled-only / whole mesh, worst seed (frame time = max(CPU, GPU)): T100k 1.00, 0.85,
  0.64; T250k 0.87, 0.85, 0.88; T500k 0.74, 0.84, 0.72. Medians per tier: 0.85, 0.87, 0.74.
- Not known: the effect of the depth clear per iteration (it adds the same fill work to every arm, so the relative gain may
  shrink), the CPU cost of the multi-draw submission without the range rebuild, and the width of the interval over 8 paths.
- Expected from the reported arms: `fixed_mask` far below the pooled arm (125's run: 0.10-0.25 of the whole mesh);
  `gpu_cull` unknown (it removes back-facing and out-of-view groups only, which the hardware already rejects per triangle;
  it saves vertex work, at the price of one compute pass per frame).

## 7. What is not done or not verified

- No quick run, no full run: the pooled arm's real frame cost, the lookup's time, the GPU cull's time and the holes on this
  idea's own pools are not measured. The draw paths were executed only in `--gl-check` and in a 6-frame test on the bunny.
- The gate is declared (2026-11-18, standard gate, item 138); nothing is run yet.
- Catalog, idea graph, todo and queue entries are the main session's.

## 8. Quick mesh changed (2026-11-18, owner: one quick run on another mesh, then decide)

- The first quick run (T100k_1, 92,507 triangles) tied the whole mesh exactly: ratio 1.0000. On that mesh the pooled mask
  removes 0.2 % of the triangles (idea 122's full run, pooled-only arm, read only).
- Removed share per T100k mesh: T100k_2 22.9 %, T100k_3 53.7 %. The largest is T100k_3, so `quick_mesh` = T100k_3
  (86,431 triangles, 6.6 % fewer than T100k_1). Full table: `playground/155_pooled_mask_vs_whole_mesh/README.md`.
- Gate: DECLARED 2026-11-18 (standard gate against every real baseline; item 138). The conflict below is the reason the
  fixed-mask comparison is expected to FAIL; the declaration keeps it. Conflict: the pooled arm draws 46 % of the triangles on T100k_3 (65 % to 100 %
  elsewhere), the fixed mask 8 to 28 %, so the pooled arm cannot beat the fixed mask under the standard template. Owner
  options: (1) gate against the whole mesh only, a PASS then being "not clean"; (2) gate against the fixed mask, an
  expected FAIL in every tier.

## Execution log

- 2026-11-19 (tools/runq/record_verdict.py): full run FAIL 0/3: median_ratio_vs_full 0.8506 at T100k, 0.8612 at T250k, 0.7362 at T500k; ci_upper_vs_full 0.8575 at T100k, 0.8738 at T250k, 0.7435 at T500k; median_ratio_vs_fixed_mask 3.3336 at T100k, 8.6398 at T250k, 4.2899 at T500k; ci_upper_vs_fixed_mask 3.4703 at T100k, 8.9017 at T250k, 4.3187 at T500k; median_ratio_vs_gpu_cull 0.4178 at T100k, 0.5866 at T250k, 0.7130 at T500k; ci_upper_vs_gpu_cull 0.4251 at T100k, 0.5917 at T250k, 0.7233 at T500k; pooled A/A ratio 1.0001-1.0003, half-width 3.142e-05-6.992e-05. Hardware record VALID. owner_decisions item 158.
