# Plan: idea 223, shadow rays with the learned surface on small statues

Owner's picks, decision 363 (2026-11-28). Todo and queue id: `idea-216-small-statues`.

## 1. Why

Idea 216 failed 3 of 5. The three statues up to 1.1 million triangles passed surely (5.2 to 10.8 % faster than plain
any-hit shadow rays, upper ends below 1); the two at 2.5 million did not (2.2 % faster at the median, upper ends
1.0251 and 1.0364), because the scoring pass run on every frame grows with the statue (440 to 453 microseconds, 10.7
and 15.8 % of the frame). Idea 216's record stays a fail; its gate is not touched. This idea states the size limit
before its run: statues up to about 1.1 million triangles.

## 2. Statues (the owner's pick)

Armadillo (0.35 million), dragon_res1 (0.87 million), happy_buddha (1.09 million): surfaces reused from winner 183,
pinned. `lucy_1m` and `thai_statue_1m` (about 1 million triangles each, files already in `external/3d/stanford/
converted/`): new. They tell size apart from shape: the same two shapes that lost at 2.5 million.

## 3. Gate (the owner's pick, fixed before any run)

PASS when on at least 4 of the 5 statues the surface arm is faster than plain any-hit shadow rays per frame of 3
lights: median ratio and 95 % upper end below 1, worst seed. Lights move every frame (one scoring pass per frame), as
in idea 216. Wrongly shadowed lit points are reported only.

## 4. What is built

- New folder `playground/223_shadow_rays_small_statues/`. Ideas 216, 197 and winner 183 are not edited.
- Idea 216's tool and flow code reused by path, pinned. Fresh views and lights (new seeds), each checked apart from
  idea 216's and winner 183's.
- Training, GPU only: the surface of the two new statues, through winner 183's own training function and settings,
  by path (labels on the GPU tool as winner 183 made them). Three seeds each. No training for the other three.
- Arms: any_hit, any_hit_b (control), surface (gated), surface_static and best_possible (reported). Dropped (read in
  idea 216, not needed here): surface_per_light, stored_mask, the three shadow maps, the far-camera load.

## 5. Inference

The scoring pass on the GPU inside the timed frame (the answer is used on the GPU). Idea 216 measured the CPU at 135
microseconds per light against 55 for a frame's 3 lights on the GPU. Reported again by the profile stage.

## 6. Stages and time (to be checked against the quick run)

| stage | estimate |
|---|---:|
| source, pins | 1 min |
| labels and training of the two new statues (winner 183's times to be read from its record) | to measure in the plan step |
| views, truth, verify (idea 216: 8.5 min for 5 statues) | 8 min |
| timing, 5 arms instead of 10 (idea 216: 21 min) | 12 min |
| profile, shots, summary | 1 min |

## 7. Open before the build (read from the records, not the owner's)

How winner 183 trained a statue (labels, time per statue), and whether its training function can be called by path
for a new mesh without editing its folder.

## 8. Not covered

Statues above 1.1 million triangles (idea 216: no sure gain); lights outside 3 to 12 radii; one statue per run; the
1-million copies are decimated copies of the same shapes.

## Settled before the build (2026-11-28, read from the records)

- **Training is short and by path.** Winner 183 trains nothing itself: it runs winner 179's stage functions (source,
  tool, labels, headroom, train, check) by import. Both 1-million copies are already in winner 183's
  `configs/statues.yaml`, and its earlier skip-share check trained them once (seed 1337, another folder layout), so
  the path is proven. Idea 223 runs the same six stages for `lucy_1m` and `thai_statue_1m`, three seeds, into its own
  output folder in winner 183's full-run layout, with winner 183's view seed offset and time limits. GPU only (the
  code refuses the CPU). Measured: labels 14 to 16 s, one atlas fit about 8 s. About 4 minutes for both statues.
- **The tool is idea 216's, unchanged, pinned.** It always times its 10 arms; there is no switch. So nothing is
  dropped from the timing; the summary leads with the gated arm and reports the rest as idea 216 did. Section 4's
  "dropped arms" is withdrawn.
- **Cut for run time:** only the gated light set (`on_range`) is timed, and the far-camera load is left out (both
  were reported only in idea 216).
- **Idea 197's check** (the count of skipped tests against idea 197's record) exists only for the three reused
  statues; for the two new ones the same count is reported without a comparison.
- **Order inside the run:** train the two new statues, hash their files into the run's record (they cannot be pinned
  before they exist; their hashes are written by the train stage and checked by every later stage), then views,
  truth, verify, timing, profile, shots, summary.
- **Expected run time:** about 20 minutes (training 4, views to verify 8, timing 6, the rest 2).
- **Cells:** the two new statues have 15,578 and 15,909 cells, between the dragon (13,616) and Happy Buddha (16,992);
  the two that lost had 38,276 and 38,750.
