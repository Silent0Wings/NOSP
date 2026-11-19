# Plan: scene visibility caches (idea 167)

Date: 2026-11-19. Status: PROPOSED, partly built (tool and selfchecks, steps a to d). The flow is not built and not run.
Folder: `playground/167_scene_visibility_caches/`. Card and pins: its README and `configs/scene_visibility_caches.json`.
Plain English. Percentages are % of the frame.

## What it is

The real scene test the owner ordered (plan `plan_real_scene_test.md`, group 1): the three per-mesh caches that won on
one object, now per object of the idea 166 scene (10, 40 and 160 objects, about 2.3, 9.2 and 38 million triangles):

- `v3`: idea 149's table by camera cell, the network on a miss (zone 2 degrees);
- `v2`: idea 160's onion, one stored answer, zone 2 degrees;
- `onion4`: idea 165's tuned setting, 4 anchors, a 4-degree zone, linear search, ring store.

Each object decides its visible parts with the camera in ITS OWN frame (eye_o = R^T (eye - t), and the same for the
target and up). The mesh's network and table are shared and read only (149's trained files). The cache state is per
object. A miss runs the network on the GPU, one dispatch per missing object.

## Gate (PROPOSED; the owner confirms it; not declared)

Per arm, at S10, S40 and S160, on the walk-through mix (4 paths): the whole frame time (every cost inside: cull,
decision, lookup, network, upkeep, hand-off, draw) is below the strongest baseline `obj_frustum` AND below `draw_all`;
median over paths below 1 and the 95 % bootstrap upper end below 1 against each; worst of 3 seeds (1337, 2024, 7). The
A/A twin within 0.25 % of 1, half-width at most 0.5 %, else INCOMPLETE. The renderer must be the RTX 3080. Holes
(wrongly hidden parts) reported only. Slow, fast and in-place paths are reported beside the mix, and a "Conditional
results" table names the path sets and sizes where an arm beats both baselines. That table decides nothing.

Each arm is its own verdict unit (the three winners are judged separately).

## Baselines (real methods, on the same device path, timed the same way)

- `draw_all`: every object, one draw each.
- `obj_frustum`: per-object frustum test on the CPU, kept objects drawn whole (the strongest of the harness at every size:
  132, 477 and 1,222 microseconds per frame at S10, S40, S160, against 217, 885 and 3,420 for `draw_all`; the harness's
  recorded numbers, indicative).
- `obj_frustum_b`: the A/A twin of `obj_frustum`, adjacent and alternating per round.

## What is counted

Inside the timed frame: the object-frame transform (a few multiplies per object), the zone test or table key, the
anchor search, the upkeep of the cache, the network dispatch on a miss, the draw, and the host decision time (frame =
max(GPU, host submit) + host decide, as idea 149 counts it).

Reported, never gated: parts and triangles drawn per arm; network runs per frame and per object; hit rate; wrongly
hidden parts against the tool's exact reference; dispatches per frame (one per missing object in this build).

## Pre-check: the four failure sources

1. Model fits the data: the networks are 149's, trained per mesh on 149's training poses and not retrained here. An object placed in the
   scene is seen from cameras in its own frame that the mesh's training may not cover; the holes that result are
   reported against the exact reference, not gated. Measured in the tool: the object-frame camera gives the same part
   list as the transformed camera (0 differing frames).
2. Data dense and good enough: 149 trained on 1,024 poses per mesh; not retrained here.
3. Inference format fast: one compute dispatch per miss (about 27 microseconds per network run, from idea 163's
   measurement). Batched misses are not built; a per-object dispatch is the cost counted.
4. No CPU inference for GPU work: the network runs on the GPU in the cull compute pass; the cache decisions are host
   work and are counted. Nothing is read back in the timed path.

## Room to win (from the parent ideas' recorded numbers)

- Idea 149 (one mesh, one object): a stored list on a hit beats the whole mesh by 14 % to 29 %; the live culls cost
  46 % to 76 % more than the stored list would. On a single object the room is large; in a scene the baseline already
  removes most objects, so the room is the drawn share inside the kept objects.
- Idea 163: V3 loses above about 0.3 / 0.7 / 1.8 degrees per frame at 100k / 250k / 500k triangles; a network run costs
  about 27 microseconds. The walk-through mix is designed to be mostly slow (the owner's point); fast paths are reported.
- Not measured yet: the room inside the scene at S10, S40 and S160. The first number is the quick run of the flow
  (not built). Until then the room is "unknown", not "some".

## What is not done

Built in step e (2026-11-19): the timed scene mode of the tool (six arms), the flow (stages source, tool, estimate,
timing, score, summary), the gate as declared by owner items 159 (o) and 161-167, the bootstrap, the A/A control,
the conditional table, `reported_arms.json`, `breakdown.json`, the guard report, the estimate with the 150 minute target
and the 180 minute refusal, the shrink order, 23 tests, the static integrity check (OK).

Not done: the quick run and the full run (no timing in this step, so no measured projection yet); the holes check
against idea 149's own hole numbers (the smoke shows 25 % to 38 % of visible parts hidden: unexplained, reported only);
per-decision p50 / p95 / p99 (the flow gives per-frame percentiles); batched miss dispatch; a float64 object-frame
transform; the catalog entry, the todo and queue lines (main session).

## Execution log

- 2026-11-19 (tools/runq/record_verdict.py): full run PASS 3/3: aa_abs_error_max 0.000603, aa_halfwidth_max 0.0025, v3_med_draw_all 0.4163, v3_med_obj_frustum 0.6086, v2_med_draw_all 0.4196, v2_med_obj_frustum 0.6401. Hardware record VALID. owner_decisions item 170.
