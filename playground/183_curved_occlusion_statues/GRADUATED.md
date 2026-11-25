# Graduated: 183_curved_occlusion_statues

This idea graduated to the winning ideas on 2026-11-25 (commit `ff748916099332c79f02b3c0c0c4f3757a60d0e6`).

- **Frozen copy:** [`winning_ideas/183_curved_occlusion_statues/`](../../winning_ideas/183_curved_occlusion_statues/GRADUATION.md), with its full-run data in `winning_ideas/_output/183_curved_occlusion_statues/full/`
- **Verdict:** PASS 5/5; integrity REVIEW
- **Evidence:** LIMITS FIRST: (1) helps only on large meshes that hide much of themselves; on meshes with little self-hiding it does not help (idea 179: 3.0 % of T500k_1 skipped, below break-even); (2) Lucy and the Thai Statue were run as simplified copies of about 2.5 million triangles, not at full size; (3) a stored mask widened to the field's wrong pixels was timed beside it and is faster than the field on all five meshes (frame time 53 to 63 % of the whole-mesh draw, against the field's 76 to 83 %). RESULT: full run 2026-11-25, PASS on gate option A (owner-confirmed): the field is faster than the whole-mesh draw on 5 of 5 large self-hiding meshes, worst seed of three, scoring cost counted: armadillo 20 % faster, happy_buddha 24 %, lucy_2m5 17 %, thai_statue_2m5 19 %, dragon_res1 20 %; upper ends 0.78 to 0.85; A/A twin within 0.1 %; wrong pixels 0.09 to 0.14 % (reported only)

This folder stays the runnable one: re-run the idea here. Nothing was removed.
