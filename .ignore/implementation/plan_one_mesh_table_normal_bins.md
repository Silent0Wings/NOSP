# Plan: idea 147, one mesh, table mask + normal-bin ranges (owner order 2026-11-17)

A fixed variant of idea 121 (`playground/121_occlusion_cell_mask_one_mesh/`, FAIL 0/3), built on idea 145's table draw
(`playground/145_table_vs_live_occlusion/`, a win, frozen: read and copied from, never edited). Not a root: parents 121 and 145.
Folder `playground/147_one_mesh_table_normal_bins/`, tool `build-variants/x147`.

## 0. Why 121 failed, and what changes

| 121's problem | fix here |
|---|---|
| Its baseline removed the back faces exactly on the CPU before the timer: the baseline's work cost nothing. | Baseline = the whole mesh, one draw, the GPU's hardware back-face culling (`full`). 121's CPU back-face arm stays as a reported arm with its CPU build + index upload now timed and counted. |
| Inside each kept cell it still sent the back-facing triangles to the GPU. | Normal bins: each group's triangles are sorted by normal direction at build time; per frame the bins that are wholly back-facing for the camera are not sent. |
| Its mask came from a network on ONNX CPU, 60-115 us per view. | The decision is idea 132's bucket table as idea 145 reads it (a lookup, about 55 ns, recorded). No network on the per-frame path. |

Against the whole mesh, 121's own draw was 19-31 % faster and idea 145's table arm 15.5-28.6 % faster; this idea asks
whether the bins add to that after their per-frame CPU cost is counted.

## 1. What is compared (idea 96's 9 merged meshes, idea 145's views, idea 79's groups, max_group 64)

| arm | per frame | role |
|---|---|---|
| `full`, `full_b` | the whole mesh, one draw, two uploads, hardware back-face culling | A/A control; `full` is the GATED BASELINE |
| `table_seed<S>` | idea 145's arm, unchanged: 132's bucket answer for the view, merged ranges of the resident buffer, one glMultiDrawElements; + 132's recorded lookup time | reported (the variant is compared with 145) |
| `table_bins_seed<S>` | the same mask; per frame, inside the timed region: class every group from its normal cone, walk the kept groups, keep the bins that are not wholly back-facing, merge adjacent ranges, one glMultiDrawElements over the binned resident index buffer; + 132's lookup time | OURS (gated) |
| `cpu_backface` | idea 121's baseline (`backface_point`): the whole mesh, back faces removed exactly on the CPU for the camera, index upload; its CPU build + upload per view now measured (`prep_ns`) and added | reported |

Frame cost of an arm on a view = max(GPU ns per draw, CPU ns per draw on the render thread) + the recorded lookup time
(table arms) + the per-view preparation time (`cpu_backface`). Every draw iteration starts with a depth clear inside the
timed region. Everything is counted; nothing is prepared before the timer for the gated arm except the table's answer,
whose cost is the recorded lookup time.

### The normal bins (build time)

- Bin of a triangle from its unit normal n = cross(v1 - v0, v2 - v0): `bins` = 6 (dominant axis and sign), 8 (octant) or 1
  (the whole group is one bin). Config value, default 6.
- Always-drawn tail per group: degenerate triangles, and (`bins_open_always` = 1, default) the triangles of open components.
- The binned index buffer holds the groups in idea 145's order; inside a group: bin 0, bin 1, ..., then the tail. One extra
  resident index buffer (12 bytes per triangle) on the same vertex buffer. No index upload per frame.
- Per bin and per group: a normal cone (axis = normalised sum of the unit normals; half-angle = the largest angle to a
  normal + 1e-3 rad) and a bounding sphere of its vertices (radius + 1e-5 of itself). A padded cone wider than about 88.9
  degrees can never be skipped.

### The per-frame test (conservative)

With d = eye - sphere centre, x = dot(axis, d), y = |d - x axis|: a bin is all-back when
x cos T + y sin T + r < -1e-5 (|x| + y + r). Then dot(n, eye - p) < 0 for every normal in the cone and every point in the
sphere, so every triangle of the bin is back-facing: no front-facing triangle is ever dropped. Hardware back-face culling
stays on in every arm, so the bins change what is sent, never the picture.

Speed (ml-inference-speed pass, as far as it applies to a table and a geometric test): no model at run time; the group cones
are nine float arrays tested 4 at a time with SSE2 (scalar fallback elsewhere, same classes); a group that is all-front is
one range without bin tests, all-back is skipped whole, only mixed groups test their bins (a single-bin group is not tested
twice); nothing is allocated per frame; adjacent ranges are merged while they are written. Budget to beat: the whole mesh
costs 11-65 us per frame (idea 145's record), so the per-frame CPU work must stay under the GPU time of the reduced draw;
the flow reports CPU and GPU ns of the arm and the share of views where the CPU bounds the frame.

## 2. Gate (declared before any run)

For each size tier (T100k, T250k, T500k: idea 96's 3 meshes each), pooled over its meshes with idea 93's pooled median and
joint CI (10000 resamples over whole directions, seed 20261109), taking each mesh's worst of 3 seeds: table_bins frame cost /
whole-mesh frame cost < 1 and the upper end of its 95 % CI < 1. Every tier must pass. The pooled A/A (full_b / full) within
0.25 % of 1 with a half-width of at most 0.5 % (idea 145's limits), else INCOMPLETE; INCOMPLETE if the renderer is not the
RTX 3080.

GateSpec: every `tier`, minimum 3 units, criteria `median_ratio_vs_full < 1` and `ci_upper_vs_full < 1`, baseline "the whole
mesh, one draw call, the GPU's hardware back-face culling", `model_scored = False` (the gated arm is a table and a geometric
test, not a model).

Reported, never gated: table_bins / table per seed, worst seed shown ("is the new part worth it": bins earn their cost in a
tier only when its CI upper < 1); table / whole mesh; cpu_backface / whole mesh with and without its preparation;
table_bins / cpu_backface; triangles sent per arm; ranges; CPU and GPU ns; holes per view from idea 132's records (owner:
holes are not a pass/fail criterion).

## 3. Tool `nosp_x147_table_normal_bins` (idea 145's tool source, copied and renamed)

- New arm `--arm NAME=bins:PATH` (the mask file of the table arm); flags `--bins 1|6|8`, `--bins-open-always 0|1`,
  `--prep-repeats N`. The arms `mask`, `backface_point`, `cells`, `live`, `copies` are 145's / 121's, unchanged, except that
  the two back-face arms' per-view CPU build + upload is timed.
- draw.csv columns: `view,entry,arm,kept_triangles,median_ns,min_ns,ranges,cpu_ns,queries,visible_groups,prep_ns`
  (kept_triangles of a bins arm = triangles sent). Header adds `bins`, `bins_open_always`, `prep_repeats`, `bin_ranges`,
  `always_triangles`.
- `--self-check` (no window): 145's checks, plus the bins arm parser and flags, the bin of a normal for 6 and 8 bins, the
  cone test by hand, and on a built-in mesh (a closed 528-triangle sphere, an open patch, a degenerate triangle; idea 79's
  groups of 8; 605 eyes far, near, grazing and inside; bins 1, 6, 8; tail rule on and off): every skipped triangle is
  back-facing by the exact double test, the tail is always sent, no triangle of a dropped group is sent, none twice, adjacent
  ranges are merged, the SSE2 classes equal the scalar ones, and a real share is skipped.
- Built by `cpp/build_tool.bat` into `build-variants/x147`; pinned by sha256 in the config.

## 4. Inputs (read, never re-run; pinned to the values idea 145 pins)

Idea 132's full run (state.json, 08_measure/measure.json, bucket_viewmask.bin and view_rows.txt per mesh and seed), idea
101's full run (state.json: mesh args, cap_far_rows, fovy, direction ids, tiers), idea 95's merged meshes and poses (through
idea 101's flow helpers, loaded by path). Idea 100's network masks are not an input.

## 5. Budget

Quick: T100k_1, seed 1337, 12 views, 3 timed rounds: about 1-2 minutes. Full: 9 meshes x 108 views x 25 rounds x 9 units
(512 draws per timer query): estimated 1-1.5 h (idea 121's draw stage, a similar set, took 74 minutes).

## 6. Not verified without a run

The bins arm's GL path (the binned buffer upload, BinsUnit) compiles but has not been executed; the per-frame CPU cost and
the share of triangles skipped on the real meshes are unknown (idea 79's groups are already sorted by a 20-face normal bin,
so their cones are narrow, which should help); whether 6 bins or 8 is better is not measured; the flow's stages have not run.

## Execution log

- 2026-11-17: built (folder, config with pins, flow, core, tool compiled and pinned, --self-check ok, 20 unit tests pass,
  static integrity OK). No run.
- 2026-11-18 (tools/runq/record_verdict.py): full run PASS 3/3: median_ratio_vs_full 0.8180 at T100k, 0.7760 at T250k, 0.6664 at T500k; ci_upper_vs_full 0.8318 at T100k, 0.7877 at T250k, 0.6710 at T500k; pooled A/A ratio 1.0000-1.0001, half-width 0.0001944-0.0002935. Hardware record VALID. owner_decisions item 128.
