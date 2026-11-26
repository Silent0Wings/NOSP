# Plan: idea 197, traversal cutoff behind the curved occlusion surface

Status: PLAN DRAFT, 2026-11-26, from the owner's chat of that day. Nothing built, nothing run. The gate is NOT decided: it goes to the owner as a multiple choice before any timed build. Count first.

## Owner's idea
A curved surface (the SVM-style field of ideas 27, 179, 183) splits the mesh into a likely-visible front and a
likely-hidden back; the spatial cells behind it are switched off and skipped; a depth cutoff lets traversal go only as
far as needed.

## What exists
- 27: the original curved split. 179: large meshes, not a winner. 183: four statues, winner (drawing: hidden groups are
  not sent to the GPU), confirmed in Turbo by 190.
- 100: a network switching tree nodes on or off per camera position; not a winner (read why before building).
- New here: using the surface for ray traversal (cells off, depth cutoff).

## My judgement, recorded
For closest-hit rays an ordered walk already stops after the first hit, so truly hidden cells are mostly never opened.
The work a cutoff can remove: box tests of hidden cells for rays that miss the front (background, silhouette), and
overlapping boxes opened before the hit is found. Expect a small gain on closed statues, more with a lot of background.

## Design
1. Reuse 183's fitted surfaces unchanged (pinned); no training.
2. The cutoff is a depth limit per screen tile with a safety margin, not a hard on/off per cell, so a slightly wrong
   surface costs time, not a hole.
3. Hiding unit: spatial-partition cells (the owner's standard). Wrongly skipped parts are reported, never gated.

## Step 1: the count
On 183's statues and views: box tests and triangle tests per ray with and without the cutoff, split by ray kind (hit,
miss); share of visible cells wrongly skipped. Measurement only.
Stop rule (my addition): a timed build only if the count shows at least a few percent fewer tests (the threshold is put
to the owner with the gate).
