# Graduation record: 183_curved_occlusion_statues

- **Graduated:** 2026-11-25, from commit `ff748916099332c79f02b3c0c0c4f3757a60d0e6`
- **Verdict:** PASS 5/5, full run finished 2026-11-25T11:20:59+00:00
- **verdict.json sha256:** `0457f81b07f9c00d67d55d195fb3019d5977db1d924d2a8aecd16c580686e1f6`
- **Integrity at graduation:** REVIEW: stage-dirs-match-flow: 6 stage folder(s) match no stage of the current flow (full/logs, full/pictures, full/timing, quick/logs, quick/pictures, quick/timing); stale output of an older flow, delete by hand
- **Not copied:** `04_labels/` of the full run (50 files); they stay in `playground/_output/183_curved_occlusion_statues/full/` on the machine that ran it, their sha256 are in `SKIPPED.sha256`
- **Evidence:** LIMITS FIRST: (1) helps only on large meshes that hide much of themselves; on meshes with little self-hiding it does not help (idea 179: 3.0 % of T500k_1 skipped, below break-even); (2) Lucy and the Thai Statue were run as simplified copies of about 2.5 million triangles, not at full size; (3) a stored mask widened to the field's wrong pixels was timed beside it and is faster than the field on all five meshes (frame time 53 to 63 % of the whole-mesh draw, against the field's 76 to 83 %). RESULT: full run 2026-11-25, PASS on gate option A (owner-confirmed): the field is faster than the whole-mesh draw on 5 of 5 large self-hiding meshes, worst seed of three, scoring cost counted: armadillo 20 % faster, happy_buddha 24 %, lucy_2m5 17 %, thai_statue_2m5 19 %, dragon_res1 20 %; upper ends 0.78 to 0.85; A/A twin within 0.1 %; wrong pixels 0.09 to 0.14 % (reported only)
- **Runs with:** `playground/179_curved_occlusion_large_meshes/` (tools or outputs this idea reads; they stay in playground/)

**Gate:** option A: field faster than the whole-mesh draw on at least 4 of 5 large self-hiding meshes

**Detail:** field faster than the whole mesh on 5 of 5 large meshes

## This is a frozen record

`winning_ideas/183_curved_occlusion_statues/` and `winning_ideas/_output/183_curved_occlusion_statues/full/` are byte copies of `playground/183_curved_occlusion_statues/` and `playground/_output/183_curved_occlusion_statues/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/183_curved_occlusion_statues/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
