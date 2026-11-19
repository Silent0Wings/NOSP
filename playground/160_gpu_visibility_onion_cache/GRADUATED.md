# Graduated: 160_gpu_visibility_onion_cache

This idea graduated to the winning ideas on 2026-11-18 (commit `f84e2bd44e6accb6e2e4e910128d3d0dde0bb86d`).

- **Frozen copy:** [`winning_ideas/160_gpu_visibility_onion_cache/`](../../winning_ideas/160_gpu_visibility_onion_cache/GRADUATION.md), with its full-run data in `winning_ideas/_output/160_gpu_visibility_onion_cache/full/`
- **Verdict:** PASS 3/3; integrity REVIEW
- **Evidence:** Full run 2026-11-18 PASS 3/3 under the standard gate (hardware record VALID, quiet machine, A/A control within 0.05 %): V2, the network with the onion cache on the GPU, is 77.3 % / 64.1 % / 62.3 % faster than the three live GPU culls and 15.4 % / 28.9 % / 44.5 % faster than the plain whole-mesh draw at T100k / T250k / T500k (CI upper against the whole mesh 0.861 / 0.718 / 0.565); cache hit rate about 90 %; 9 meshes, 108 views per mesh, 3 seeds, host decision time counted. Not a clean pass by the rule: the reported sibling V3 (idea 149's best) is faster at every size. Graduated by the owner's decision of 2026-11-18 (multiple choice: 'Graduate it'; owner_decisions items 135, 137, 138). Holes about 0.9 % of visible parts, reported only.

This folder stays the runnable one: re-run the idea here. Nothing was removed.
