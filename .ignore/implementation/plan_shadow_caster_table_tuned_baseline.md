# Plan: idea 162, idea 146's pose table against a tuned flat frustum and the whole mesh (2026-11-18)

Folder: `playground/162_shadow_caster_table_tuned_baseline/`. Parent: idea 146 (`playground/146_shadow_caster_table_frustum/`,
PASS 2026-11-18, graduated; frozen: read and copied only, never edited, never re-run). Not a root: a variant.

## 1. What it is

Idea 146 showed a pose table (per light-pose cell, the groups that own a shadow texel, intersected with the light frustum) beats
plain light-frustum culling by about 49 % to 55 % in frame cost. The audit of 2026-11-18
(`.ignore/audit/audit_146_baseline_2026-11-18.md`) found that 146's flat baseline is moderately weak: a scalar, branchy loop over
array-of-structures boxes, no AVX2 (about 5.4 ns per box). A plain structure-of-arrays loop looked 2 to 3 times faster in an
indicative test.

This variant re-tests the same table against:
- a TUNED flat light-frustum test (the gated baseline), and
- the whole mesh drawn with no decision (the plain draw).

The owner's decision (multiple choice, 2026-11-18): a new variant re-tests the same table against the tuned baseline and the
whole mesh under the standard gate. Idea 146 stays untouched.

## 2. The method (what is built)

- **Tuned flat test** (`cpp/src/x162_tuned.hpp`): boxes as centre and half extent (six float arrays, padded to 8). Plane-outer:
  for each of six planes, one straight loop over all boxes. The positive vertex on an axis is centre + sign * half, with the
  sign fixed per plane. One keep bit per box (8 per byte); kept groups are emitted in index order, so no sort. Branch-free per
  box. AVX2 kernel: 8 boxes per step, separate multiply and add (no fused multiply-add), the same operations in the same order
  as the scalar reference kernel.
- **Table arm**: the same tuned test on the cell's listed groups, gathered into the same arrays. A miss (empty cell or pose
  outside the shells) runs the tuned test over every group.
- **Reported arms** (not gated): idea 146's scalar flat loop (`frustum`), idea 146's box tree (`frustum_tree`), the oracle (the
  exact visible groups).
- **A/A control**: the tuned flat arm twice (`frustum_tuned`, `frustum_tuned_b`, the second on its own upload), adjacent and
  alternating per round, as idea 146 does.
- **Equality**: the tool's self-check proves the AVX2 and scalar kernels keep the same boxes on random frusta, at every tail
  size, with a NaN box, and that the table arm keeps exactly (cell list AND tuned frustum). Each draw re-checks the AVX2 ranges
  against the scalar ones on every pose.
- **No tuning on held-out poses.** The tuned loop has no data-dependent setting. It was written once and checked against its
  scalar twin. Nothing is tuned on any held-out pose; nothing is tuned at all beyond the choice of layout.

## 3. Gate (DECLARED under the owner's standard-gate authorisation)

Declared under PLAYGROUND_RULES sections 16 and 17 (owner_decisions items 138 and 140). The gate sentence, verbatim (also in `scripts/shadow_table_core.py`, GATE):

> for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 109's held-out light poses (split_light_poses, seed 20261114, 64 directions at distance shells 1.25 and 1.75 times the mesh's bounding radius R about its rig centre, field of view 30 degrees), taking each mesh's worst of 3 seeds (a seed draws the training light poses its table is built from): the median over the tier's meshes of the pooled sum over light poses of the frame cost of the table arm (the cell of the light position in a precomputed table lists the groups that own a shadow texel from any training pose of the cell; the listed groups' boxes are tested against the light frustum with the tuned test, so the kept list is the table's answer AND the light frustum's; an empty cell or a pose outside the table runs the tuned test over every group) is below the same sum for the tuned flat light-frustum culling (the same tuned test over every group's box at the pose) AND below the same sum for the plain whole-mesh draw, with the upper end of each ratio's 95 % bootstrap CI over whole light directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, below 1. Every cost of a pose is inside the timed number on both sides: the GPU time of one depth-only pass with one multi-draw call, plus the CPU time of the whole decision and the CPU time of the hand-off, all measured natively in the same rounds; no network runs on either side. Per tier, a pooled A/A control (the tuned flat arm drawn twice, in the same rounds) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE. The light-visible groups the table drops on the held-out poses (holes), the table's hit rate, the kept shares, the oracle, idea 146's scalar flat loop and its box tree, and the split of the frame cost are reported only, never a reason to stop the run.

In short:

- per size tier (T100k, T250k, T500k), on idea 96's 9 merged meshes and idea 109's held-out light poses, as idea 146 uses them;
- each mesh's worst of 3 seeds;
- the median over the tier's meshes of the pooled frame cost of the table arm is below the tuned flat frustum AND below the whole
  mesh draw;
- the upper end of each ratio's 95 % bootstrap CI below 1 (10000 resamples, seed 20261109), resampled jointly across the tier;
- every cost inside the timed number (GPU pass, CPU decision, CPU hand-off), both sides on the same device path;
- A/A and the RTX 3080 renderer check give INCOMPLETE when they fail;
- holes reported only.

## 4. Counted and reported

Counted (inside the gated number): the GPU time of one depth-only pass with one multi-draw call; the CPU time of the whole
decision (frustum planes, lookup, gather of the cell's boxes, the tuned test, merging into ranges); the CPU time of the
hand-off. Not counted: the table build and the label collection (offline, idea 146's). The table's memory is reported
(`table_bytes`).

Reported only: holes (light-visible groups the table drops), hit rate, kept shares, the oracle, idea 146's scalar loop, idea 146's
box tree, the one-cell table is NOT run in this idea.

## 5. Pre-check of the four failure sources

1. **Model fits the data?** No model. The table is measured labels. Not applicable.
2. **Data dense and good enough?** Idea 146's full run recorded its table hit rates and holes (about 6.6 % of visible groups
   dropped on the held-out poses; the holes are reported, never gated). The table is built from idea 146's training labels,
   read and pinned.
3. **Inference format fast?** No inference. The lookup is a cell index from a few float operations plus a list walk.
4. **No CPU inference for GPU work?** No network on either side. The decision runs on the CPU and is counted in the gate, as it
   is for idea 146. Nothing is moved to the GPU.

## 6. Room to win (numbers taken from the parent)

From idea 146's recorded full run (`playground/_output/146_shadow_caster_table_frustum/full/verdict.json`, read only), the table
against the scalar flat loop: median ratios 0.5133 (T100k), 0.4931 (T250k), 0.4535 (T500k), i.e. 48.7 %, 50.7 %, 54.7 % faster
(worst seed; the gate's rounding is in the verdict).

From the audit (indicative, not a measurement): if the flat decision is made about 2 times faster and the table's own loop too,
the table's win over the flat frustum stays at about 45.6 % (T100k), 47.3 % (T250k), 55.7 % (T500k). The decision is about 42 %
to 43 % of the flat frame. Roughly 57 % of the T100k win is the decision; the rest is the GPU pass, which the tuned test does not
change. The room against the tuned baseline is therefore expected to be well above the 2 % line; the measured number comes from
the room stage of the first run.

## 7. Gate-related limits

- Synthetic light poses on two shells; the table covers those shells only.
- The tuned baseline is one tuned loop. An engine's hierarchy tuned further would be a harder baseline still; the reported
  box tree is idea 146's untuned median-split tree.
- The gate compares frame cost under one timer and one device path; no other device is measured.

## 8. Run plan (not started)

- Build: `playground/162_shadow_caster_table_tuned_baseline/cpp/build_tool.bat` (done 2026-11-18; the self-check passes).
- Quick run: `playground/162_shadow_caster_table_tuned_baseline/run_all.bat --quick` (T100k_1, the held-out check, the draw
  timed with few rounds). Quick is a wiring check, never a verdict.
- Full run: `playground/162_shadow_caster_table_tuned_baseline/run_all.bat` after the quick run is audited and the estimate
  (draw time, labels reused) is 3 h or less. Nothing starts without the owner's go-ahead in the queue.

## Execution log

- 2026-11-19 (tools/runq/record_verdict.py): full run PASS 3/3: median_ratio_vs_frustum_tuned 0.6726 at T100k, 0.6132 at T250k, 0.5368 at T500k; ci_upper_vs_frustum_tuned 0.7066 at T100k, 0.6414 at T250k, 0.5536 at T500k; median_ratio_vs_full 0.5419 at T100k, 0.4936 at T250k, 0.4167 at T500k; ci_upper_vs_full 0.5681 at T100k, 0.5235 at T250k, 0.4387 at T500k; pooled A/A ratio 0.9994-1.0000, half-width 0.0001633-0.000402. Hardware record VALID. owner_decisions item 146.
