# Plan: idea 183, idea 179's curved occlusion field on large statues with complex, self-hiding features

Date: 2026-11-25. Status: STEP 1 DONE (skip-share check, no frame timed). Gate PROPOSED, not confirmed. No timed run.
Folder: `playground/183_curved_occlusion_statues/`. Outputs: `playground/_output/183_curved_occlusion_statues/`.
Parent: idea 179 (`playground/179_curved_occlusion_large_meshes/`), called unchanged, never edited.

## Goal

Owner, 2026-11-25, verbatim: "so simply try large meshes with complexe feates =[(Lucy, Happy Buddha, Armadillo, Thai
Statue] and see if the pattern hold , if they win we gradute with a limitation disclaimer".

Idea 179 rests on its 12-mesh gate and is conditionally good: its field skips 30.5 % of the triangles on dragon_res1
(strongly self-hiding) and 3.0 % on T500k_1. The question here: does the dragon pattern hold on other large meshes with
complex, self-hiding features? If it does, a timed run on those meshes can graduate the method with a stated limit
(meshes with little self-hiding).

## Step 1 (done): the skip-share check, no frame timed

1. Download the four models from the Stanford 3D Scanning Repository (the owner approved the downloads). Each archive in
   its own folder under `external/3d/stanford/`. Never committed (`external/` is git-ignored).
2. Convert PLY to the repo's OBJ form with `scripts/mesh_prep.py` (own script, `python -I`, nothing unpacked to disk,
   nothing from the archives executed). Check the triangle counts against the published ones.
3. Lucy (28 million triangles) and the Thai Statue (10 million) are far above anything run here (871 thousand). Make
   simplified copies of about 1 and 2.5 million triangles. No quality-preserving decimator is installed, and none is
   installed for this: uniform vertex clustering, written here.
4. Per mesh, at the largest size that runs: idea 179's skip-share check, unchanged (2048 training views, 1792 anchors,
   108 held-out views, seed 1337, CUDA only). Read the share of the triangles the trained field skips, the per-view-fit
   ceiling, the nearest-view stored mask, the wrongly hidden pixels of each (reported only), break-even and the
   projected saving (a projection from idea 179's quick-run rates).
5. Added comparison (a fair claim needs it): the stored mask widened until its wrong pixels are at the field's level
   (`scripts/equal_quality.py`).
6. Pictures per mesh (whole, field, stored mask at 3 views), read before the numbers are accepted.

## Step 2 (waits for the owner): the timed full run

The owner picks a gate from `configs/gate.yaml` (PROPOSED). Then: a flow that calls idea 179's timed stages on the
chosen statues (3 seeds, 108 held-out views, 5 warm-up and 20 timed rounds, A/A twin, RTX 3080), with `field` against
the whole-mesh draw, every cost inside, and the stored mask timed beside it. A quiet machine is needed.

## Honest expectation

The skip-share check says the field skips enough on these meshes for a projected saving. It also says a plain stored
mask skips more, also at the field's wrong-pixel level. So a timed run can show "field faster than the whole mesh"; it
is unlikely to show "field better than a stored mask". The gate options say which of the two the owner wants to claim.

## What would make me stop early

- The quick timed run shows `field` slower than the whole mesh on every statue by more than 10 % (idea 179's stop 4).
- The pictures show visible holes at the near views that the wrong-pixel numbers did not warn about.
