# Plan: idea 209, many copies of one mesh with one shared cache: the timed step of idea 200

Status: PLAN, 2026-11-26. Folder `playground/209_many_copies_shared_cache_timed/`. Ideas 200, 171, 166, 168 and 149 are
read, never edited. Nothing built, nothing run.

**OWNER'S CHOICES (multiple choice, 2026-11-26):** gate "Plain drawing and live culling"; "Yes, retrain first".

## 1. What idea 200's counts showed

- With 640 copies of one mesh and about 172 in view, a cache of hide masks leaves 1.6 to 4.8 network calls per frame.
- One shared cache per mesh needs 34 to 55 % fewer calls than a cache per copy at 640 copies, nothing at 10 to 40.
- A zone that widens with distance (2 degrees near, up to 32 far) halves the calls (3.17 to 1.62 at 640 copies) with
  screen-weighted wrongly hidden pixels at 0.7 % against 0.6 %.
- A budget of 16 answers per frame, largest on screen first, is close to free; near copies never wait.
- A stale mask reused after a copy re-enters the view is on average 80 degrees off: it must be dropped.
- 95 % of the copies sit farther than the network's trained range (1.6 to 9.5 units); wrongly hidden pixels are about
  1 % there against 0.1 to 0.2 % inside.

## 2. The method timed here (arm `shared`)

One mesh buffer on the GPU, one network, one shared cache per unique mesh. Per frame, for every copy in view: the camera
in the copy's frame; the zone key with the distance-aware zone (2 degrees at the nearest shell, doubling with distance,
ceiling 32; shells per octave 2; leave scale 1.0); a hit serves the stored cell mask; the frame's distinct missing keys
are ranked by the copy's screen size and the 16 largest go to the network in ONE batched GPU call; their masks are stored
and used the same frame; a copy whose miss is not answered is drawn whole (never a stale mask); a copy whose held entry
is more than its zone away is treated as a miss. The kept cells of all copies are drawn with one multi-draw indirect.

## 3. Retraining first (the owner's choice)

A new network per mesh trained on the GPU over the distances copies really have in the scene (the distribution of
object-frame camera distances over idea 166's paths and this idea's single-mesh scenes, up to the far shell), with the
labels rendered by idea 149's tool at those poses and idea 149's training recipe and hide threshold rule (at most 1 % of
visible parts wrongly hidden on validation views). Idea 149's original network is timed beside it as a reported arm.

## 4. Arms

- `whole`: every copy in view drawn whole (the driver's path). Baseline 1.
- `live`: idea 166's per-object frustum and depth-pyramid culling. Baseline 2.
- `shared` (gated): section 2, with the retrained network.
- Reported only: `per_copy` (one cache per copy, the same rule: what sharing adds), `shared_old_net` (idea 149's
  network), `tables_168` (winner 168's stored tables in the same scene), `shared_fixed2` (fixed 2 degree zone: what the
  distance-aware zone adds), an A/A twin of `whole`.

## 5. Gate (the owner's choice) and what in it is mine

For every scene size timed (single-mesh scenes of 160 and 640 copies; idea 166's own mixed scene at 160 objects is
reported), the whole frame time of `shared` (decision, batched inference with transfer, draw-list build and draw) over
`whole` is below 1 and over `live` is below 1, each with the upper end of its 95 % bootstrap CI over whole camera paths
below 1; worst of 3 model seeds.

My additions, named: new camera paths (new seeds; idea 200's counts read idea 166's paths); the A/A control of `whole`
within 1.5 % on the ratio and the half-width (the owner's limits for 192); Turbo with the power guard; the run alone.
INCOMPLETE on a failed control, a power plan other than Turbo, an empty pin, or a tool self-check failure.

Reported, never gated: wrongly hidden cells weighted by screen pixels (near, middle, far) against an id-buffer
reference; network calls and batch size per frame; cache hit rate; time by part with shares; inference on the GPU
batched (the method) and, for the record, one call per miss and the CPU.

Scope sentence: copies moved and rotated; no stretch, no deformation; a copy hidden behind a different object is left
to the scene's depth test and is not part of the claim.

## 6. Code

A copy of idea 171's corrected scene tool in this folder (x209) with the shared cache, the distance-aware zone, the
screen-size budget and the batched network call added as new arms; its existing arms kept for the reported comparisons.
Flow: source (pins) -> scenes (single-mesh layouts and new paths, built with idea 166's functions) -> retrain (GPU) ->
export -> self-check and parity (the tool's masks for a sample equal the Python cache replay of idea 200) -> timing ->
score -> summary. Every stage with an estimate and a timeout of twice that.

## 7. What a result means

PASS: a winner for scenes with many copies of a mesh; it graduates. FAIL against `live` or `whole`: the per-part
breakdown says whether the decision, the inference batch or the draw decided, and whether `tables_168` (no network)
already covers the case.

## 8. OWNER'S DECISION ON THE GATE (multiple choice, 2026-11-26; this section replaces section 5 where they differ)

- **Optimised for:** the whole frame time (decision, network call with its transfer, draw-list build, draw; nothing
  left out).
- **Baselines:** all four are judged, in the same run, on the same camera paths: `whole` (every copy drawn whole),
  `live` (the scene's per-object frustum and depth culling), `per_copy` (the same method with one cache per copy) and
  `tables_168` (winner 168's stored tables). The owner added: "Evaluate on many, we decide after".
- **Pass rule, fixed before the run, applied to EACH baseline separately:** `shared` is faster than that baseline at 160
  AND at 640 copies (frame-time ratio below 1 with the upper end of its 95 % CI below 1, worst of 3 model seeds).
- **How the verdict is written (my reading of "we decide after", stated to the owner):** the flow's own gate is the two
  baselines of section 5 (`whole` and `live`), so the run has a verdict; the report then carries four lines, one per
  baseline, each "beaten at both sizes: yes or no" with its numbers; which of the four the idea's standing rests on is
  the owner's call after the run, by multiple choice. No rule is loosened after the run: the per-baseline rule above is
  the only rule, and it is written here first.
- Unchanged: the stopwatch check (control within 1.5 %), Turbo, the run alone; holes reported weighted by screen pixels,
  never gated; copies moved and rotated only.
