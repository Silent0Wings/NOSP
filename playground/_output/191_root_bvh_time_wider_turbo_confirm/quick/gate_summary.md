# Idea 191: winner 81 re-timed in Turbo (quick run)

Verdict: INCOMPLETE. quick run: wiring and rates only, never a verdict
Power plan read by the flow: Turbo. 81's record was read in Performance.
Gate: for every mesh in the pre-listed set of 26 meshes (the meshes of ideas 75 and 78, other than idea 80's four, whose recorded counted pick / default SAH is below 0.98), on the held-out unseen directions (cap_holdout): pooled median traversal time of the per-view pick / pooled median traversal time of the default SAH tree < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

## Turbo against 81's record, per mesh

| mesh | triangles | Turbo pick / SAH | Turbo faster by | Turbo 95 % upper end | mesh passes | record pick / SAH (Performance) | record 95 % upper end | kNN fit and predict per view, ms (81's record, Performance; reported, never gated) |
|---|---:|---:|---:|---:|---|---:|---:|---:|
| high_depth_complexity | 192 | 0.9577 | 4.2 % faster | 0.9641 | yes | 0.9574 | 0.9636 | 0.0905 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 576 | 0.9794 | 2.1 % faster | 0.9852 | yes | 0.9774 | 0.9834 | 0.0845 |

## A/A control (sah_b against sah)

| mesh | ratio | error from 1 | half-width | ok |
|---|---:|---:|---:|---|
| high_depth_complexity | 0.99975 | 0.00025 | 0.00139 | yes |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 1.00045 | 0.00045 | 0.00138 | yes |

## Incomplete reasons

- none

Traversal only, one thread, one laptop. Trees are prebuilt and builds are outside every timed loop.
