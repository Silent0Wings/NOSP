# Plan: idea 145, table strip vs live occlusion culling (owner request 2026-11-17)

Owner's goal for idea 132, which 132 never tested: a precomputed strip of the hidden parts of the mesh, read from a table
each frame, against **live** occlusion culling + back-face culling run every frame. Whole frame time; faster = win.
Owner choices (multiple choice, 2026-11-17): live baseline = GPU occlusion queries as in idea 101 (no download); back faces =
the GPU's hardware back-face culling on both sides, the table strips only hidden groups.

## 1. What is compared (idea 96's 9 merged meshes, idea 96's held-out far cap views, idea 79's groups, max_group 64)

| arm | per frame | role |
|---|---|---|
| `table_seed<S>` | 132's bucket answer for the view (any-view-keeps group mask, `08_measure/idea100__<mesh>__seed<S>/bucket_viewmask.bin`, 1 = remove), drawn as merged ranges of one resident buffer with one glMultiDrawElements; + 132's recorded lookup time | ours (gated) |
| `live`, `live16` | depth pre-pass of the previous view's visible groups; one GL_ANY_SAMPLES_PASSED box query per group (`live`) or per cluster of 16 consecutive groups (`live16`), front to back; each drawn under glBeginConditionalRender(QUERY_WAIT); no CPU read-back | baseline (gated: per mesh the faster of the two by pooled sum) |
| `full`, `full_b` | the whole mesh, one draw, two uploads | A/A control; plain hardware back-face, no occlusion (reported) |
| `net_seed<S>` | idea 100's every-frame network mask (`06_masks/<mesh>/viewmask_seed<S>.bin`), drawn as `table`; + idea 100's recorded inference time | reported |

Idea 101's own query pass (about 20 ms per view: level-by-level read-back, one raylib draw per group) is reported from 101's
records as context only; it is far slower than `live` would be in an engine, so it is not the gate's baseline.

Frame cost of a unit on a view = max(GPU ns per draw, CPU ns per draw) (the slower side bounds a pipelined frame), plus the
recorded decision time (table: 132's `decision_ns_per_frame`; net: idea 100's `inference_us_median`). Every draw iteration of
every unit starts with a depth clear inside the timed region (the live queries must test this frame's depth only; all units
pay it).

## 2. Gate (declared before any run)

For each size tier (T100k, T250k, T500k: idea 96's 3 meshes each), pooled over its meshes with idea 93's pooled median and
joint CI (10000 resamples over whole directions, seed 20261109), taking the worst of the 3 seeds: the table arm's frame cost
over the live arm's is below 1 and its 95 % CI upper end is below 1. The pooled A/A (full_b / full) is within 0.25 % of 1
with a half-width of at most 0.5 % (idea 101's limits), else INCOMPLETE. Every tier must pass. Reported: each arm's frame
cost in ns and in % against live and against full, the table's holes per view (132's `holes_per_view_bucket`) and the share
of groups each arm draws. A PASS with holes per view above 0 is marked "PASS by the rule, not a win" in the record.

## 3. Tool `nosp_x145_table_vs_live` (idea 121's tool, copied and renamed; 101's query code copied)

- Arms: `full`, `full_b` built in; `--arm NAME=mask:PATH` (121's, 1 = draw the group); `--arm NAME=live` (new);
  full_copy dropped. `--live-draws N` draws per timer query for live arms (default --draws).
- draw.csv columns: `view,entry,arm,kept_triangles,median_ns,min_ns,ranges,cpu_ns,queries,visible_groups` (per draw).
- `PREFIX_visible_NAME.bin` per live arm: views x groups uint8, 1 = its query passed on the view's last frame.
- Built by `cpp/build_tool.bat` into `build-variants/x145`; `--self-check` covers the new parsing, the front-to-back order and
  the box index layout.

## 4. Inputs (read, never re-run; pinned)

132's full run (`playground/_output/132_bucket_answer_table/full`: state.json, bucket_viewmask.bin per mesh and seed,
08_measure/measure.json), idea 100's full run (state.json, viewmask_seed*.bin), idea 101's full run (state.json: mesh args,
cap_far_rows, fovy, direction ids, tiers; 06_timing query.csv for the context line).

## 5. Budget

Quick: T100k_1, seed 1337, 12 views, 3 repeats. Full: 9 meshes x 108 views x 25 rounds; estimated 1-2 h.

## Execution log

- 2026-11-17 (tools/runq/record_verdict.py): full run PASS 3/3: median_ratio_vs_live 0.0105 at T100k, 0.0102 at T250k, 0.0097 at T500k; ci_upper_vs_live 0.0111 at T100k, 0.0107 at T250k, 0.0103 at T500k; pooled A/A ratio 0.9998-1.0001, half-width 6.656e-05-0.0006624. Hardware record VALID. owner_decisions item 90.
