# Plan: real scene harness (idea 166)

Date: 2026-11-19. Status: PROPOSED. Parent of 167 to 170 (plan_real_scene_test.md, section 3). Root: a new test set.
Plain English; percentages are % of the frame.

## What it is

The scene, the camera paths, the baselines and the control that every scene variant runs on. It measures the
baselines against each other. It gates nothing about a winner.

## Decisions (owner's answers of 2026-11-19 applied)

- Pool: all nine merged meshes of idea 95, read by path and checked by sha256 from its manifest. Rig centre and unit
  radius from idea 101's recorded source (read only, pinned).
- Sizes: S10, S40, S160 objects (about 2.3, 9.2, 38.1 million triangles).
- Layout: grid 2x5, 4x10, 8x20; cell side 2.6 x R_ref, R_ref the largest pool sphere radius (one cell for all, so
  the grid stays regular); seeded jitter at most 0.25 cell; yaw seeded; geometry assigned seeded, balanced to one.
  Spheres keep a gap of 0.1 R_ref. An object whose draw overlaps an earlier one is drawn again (count recorded).
- Random draws: SHA-256 counter stream (`scripts/seeded.py`), as idea 163. numpy's generator is not used (rule 9 lint).
- Paths: 600 frames, nine per size (4 mix seeds 1-4, 2 slow 5-6, 2 fast 7-8, 1 in-place 9). Eye 1.0 R above the
  ground. Walk area = object box grown by 2.5 R. Every frame at least 0.2 R from every sphere; a teleport at least
  2 R from every sphere.
- Deviation 1: motion blocks are 40 frames, not 100, so the 40 / 40 / 20 % mix is whole blocks (15 blocks: 6 slow, 6
  turn, 3 jump runs).
- Deviation 2: the orbit radius is 1.5 R (the plan does not fix it). A block that breaks a limit is drawn again; after
  200 tries it starts with a teleport (fallback, counted; built scenes: 0 to 1 per mix path, and 0 elsewhere).

## Arms and gate (PROPOSED: measurement only)

Arms: `draw_all`, `obj_frustum`, `obj_frustum_pyr` (strongest baseline: per-object frustum, then a per-object test
against the previous frame's depth pyramid), `aa` (second run of `obj_frustum_pyr`). Timing as idea 149: GPU timer
queries, host time counted, frame = max(GPU, host submit) + host decision, 20 rounds (10 at S160), 5 warm-up,
shuffled arm order per round, 3 seeds for the round order (1337, 2024, 7).

Gate, the measurement form used by ideas 156 and 163: "MEASUREMENT ONLY: the timing is usable when, per scene size,
the A/A control is within 0.25 % of 1 with a half-width of at most 0.5 % and every row is present." It decides
nothing about a winner. It names the strongest baseline per size for the variants to use.

## Pre-check (four failure sources)

- Model fits the data: no model in this idea.
- Data dense and good enough: the scene is the real merged meshes, 9 meshes, 10 / 40 / 160 copies.
- Inference format fast: none (no network).
- No CPU inference for GPU work: none.

Room to win (for the variants, from the pre-check of 2026-11-19): group 1 caches 165 tuned about 9 to 27 %; V3 about
-4 to +11 % on the mix; group 2 tables 16 to 25 %; group 3 shadow tables 7 to 9 %; group 4 structures under 0.2 %
(counted cost only). Model numbers, not a measurement.

## Timing estimate

Not yet made. The estimate needs a measured per-frame rate from the quick run (none exists: no tool is built, no
timed run was made). Until then no full run may start. The method of the estimate: idea 149's stored whole-mesh
microseconds per frame times the triangles drawn, frames = 9 paths x 600 x 2 passes x rounds per arm per seed per size.
A full run over 180 minutes is shrunk (rounds, then paths), S160 first, and the result says so.

## Not built yet

- The native tool (copy of 149's source under a new name: draw_all, obj_frustum, obj_frustum_pyr, aa; selfcheck:
  one object vs 149's whole-mesh arm, 200 random poses for the frustum, the pyramid kept set).
- The flow (`scripts/run_flow.py`): source, tool, scene, paths, estimate, timing, score, summary.
- Until both exist, `run_all.bat` writes NOT_IMPLEMENTED.

## Execution log

- 2026-11-19 (tools/runq/record_verdict.py): full run PASS 3/3: aa_abs_error 0.000727 at S10, 0.000672 at S40, 0.0013 at S160; aa_halfwidth 0.0027 at S10, 0.0015 at S40, 0.0018 at S160. Hardware record VALID. owner_decisions item 166.
