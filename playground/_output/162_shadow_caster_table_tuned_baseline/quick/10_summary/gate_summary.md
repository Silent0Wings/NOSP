# 162_shadow_caster_table_tuned_baseline - gate summary (quick run)

gate: for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 109's held-out light poses (split_light_poses, seed 20261114, 64 directions at distance shells 1.25 and 1.75 times the mesh's bounding radius R about its rig centre, field of view 30 degrees), taking each mesh's worst of 3 seeds (a seed draws the training light poses its table is built from): the median over the tier's meshes of the pooled sum over light poses of the frame cost of the table arm (the cell of the light position in a precomputed table lists the groups that own a shadow texel from any training pose of the cell; the listed groups' boxes are tested against the light frustum with the tuned test, so the kept list is the table's answer AND the light frustum's; an empty cell or a pose outside the table runs the tuned test over every group) is below the same sum for the tuned flat light-frustum culling (the same tuned test over every group's box at the pose) AND below the same sum for the plain whole-mesh draw, with the upper end of each ratio's 95 % bootstrap CI over whole light directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, below 1. Every cost of a pose is inside the timed number on both sides: the GPU time of one depth-only pass with one multi-draw call, plus the CPU time of the whole decision and the CPU time of the hand-off, all measured natively in the same rounds; no network runs on either side. Per tier, a pooled A/A control (the tuned flat arm drawn twice, in the same rounds) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE. The light-visible groups the table drops on the held-out poses (holes), the table's hit rate, the kept shares, the oracle, idea 146's scalar flat loop and its box tree, and the split of the frame cost are reported only, never a reason to stop the run.

DECLARED under the owner's standard-gate authorisation (PLAYGROUND_RULES sections 16 and 17, owner_decisions items 138 and 140): the table must beat the tuned flat frustum AND the whole-mesh draw, per tier. The tuned loop has no data-dependent setting; it is frozen before any verdict run and tuned on no held-out pose. Declared before any run (plan_shadow_caster_table_tuned_baseline.md).

Seeds of this run (each draws the training light poses of one table): 4242. Training light poses per seed: 4096 directions x 2 shells; table: 4 x 4 direction bins x 2 shell bins, at least 4 poses per filled cell; miss path: the tuned light-frustum test alone.

Decision: PASS, 1/1 tiers pass (every tier must satisfy median_ratio_vs_frustum_tuned < 1 and ci_upper_vs_frustum_tuned < 1 and median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 1/1 pass).

| tier | meshes | table / tuned flat | table / whole mesh | CI upper: table / tuned flat | CI upper: table / whole mesh | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| T100k | 1 | 0.8080 | 0.5662 | 0.8896 | 0.6704 | 0.9999 | 0.141 % | pass |

In plain words, per tier:

- T100k: the table is 19.2 % faster than the tuned flat frustum and 43.4 % faster than the whole-mesh draw.

CI: 95 % percentile bootstrap, the shared light direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Order seed 20261309, 64 frames per timed slot. Frame cost = GPU pass + CPU decision + CPU hand-off, per frame.

## Room pre-check (timed before the long stages, reported)

| tier | room: oracle cheaper than the tuned flat frustum by | oracle / tuned flat | idea 146's scalar flat / tuned flat (reported) |
|---|---:|---:|---:|
| T100k | 49.69 % | 0.5031 | 1.4006 |

## Per tier, reported with the gate (never gated)

| tier | oracle vs tuned flat | tuned flat vs whole mesh | idea 146 scalar flat vs tuned flat | idea 146 box tree vs tuned flat | table vs idea 146 scalar flat | table vs tuned flat, GPU pass only | table vs whole mesh, GPU pass only |
|---|---|---|---|---|---|---|---|
| T100k | 49.4 % faster | 29.9 % faster | 44.0 % slower | 122.1 % slower | 43.9 % faster | 31.6 % faster | 62.8 % faster |

## Per mesh: the frame cost split, microseconds per frame (mean over the held-out poses)

| mesh | groups | tuned flat: GPU + decision + hand-off = frame | whole mesh: frame | table (seed 4242): GPU + decision + hand-off = frame | table decision p95 | oracle frame | worst-seed table / tuned | worst-seed table / whole mesh |
|---|---:|---|---:|---|---:|---:|---:|---:|
| T100k_1 | 1464 | 9.76 + 2.52 + 0.38 = 12.66 | 18.07 | 6.67 + 3.10 + 0.46 = 10.23 | 3.38 | 6.40 | 0.8080 | 0.5662 |

## Per mesh: what the table keeps (reported, never gated; per seed)

| mesh | tuned flat keeps | oracle keeps | table keeps | held-out hit rate | holes: share of visible groups dropped | holes: groups per pose | table bytes |
|---|---:|---:|---|---|---|---|---|
| T100k_1 | 53.9 % | 13.3 % | 31.0 % | 100.0 % | 0.016 % | 0.03 | 79356 |

## What this does not say

- The light poses are synthetic (idea 109's split_light_poses) on two distance shells; the table covers those shells only. A light elsewhere is a miss and costs what the tuned light frustum costs.
- Holes are reported, not gated (owner): a hole is a light-visible group the table drops, so a shadow would be missing there. Read the holes columns beside any PASS.
- The tuned flat test has no data-dependent setting: it was written once, checked against its scalar twin, and not tuned on any held-out pose.
- The training labels were read from idea 146's full run (pinned, read only); the held-out labels were re-made by this tool and agree with idea 109's.
- Each timed slot repeats one light pose 64 times, hot caches; a light that jumps between cells every frame would pay more for the lookup than measured.
- Quick runs time one real tier mesh (T100k_1, idea 109's full run), 32 held-out poses, one seed and 12 timed rounds, and are never a verdict.
