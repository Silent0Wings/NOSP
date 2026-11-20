# Graduation record: 171_scene_visibility_caches_fixed

- **Graduated:** 2026-11-19, from commit `36078a4921ce74745a4866392dda18149a8fa790`
- **Verdict:** PASS 3/3, full run finished 2026-11-20T01:24:03+00:00
- **verdict.json sha256:** `15c5c7388408a5e4779a0c96533587f29bf303edfc392cc305144c1974d63c5c`
- **Integrity at graduation:** OK
- **Evidence:** full run PASS 3/3: at least one cache arm must satisfy med_draw_all < 1 and hi_draw_all < 1 and med_obj_frustum < 1 and hi_obj_frustum < 1: 3/3 pass; DECLARED by the owner's scene-test answers (owner_decisions items 159 (o) and 161-167): each cache arm is its own verdict unit; at least one cache ...
- **Runs with:** none (tools or outputs this idea reads; they stay in playground/)

**Gate:** DECLARED by the owner's scene-test answers (owner_decisions items 159 (o) and 161-167). At least one cache arm passes; each cache arm (v3, v2, onion4) judged apart: an arm passes when, at S10, S40 and S160, on the walk-through mix, its whole frame time is below obj_frustum AND below draw_all (median over paths below 1 and the 95 % bootstrap upper end below 1 against each, worst of the 3 seeds 1337, 2024, 7). The A/A twin must be within 0.25 % of 1 with a half-width of at most 0.5 % at every size, else INCOMPLETE. The renderer must be the RTX 3080, else ERROR. Holes (wrongly hidden parts) are reported only.

**Detail:** at least one cache arm must satisfy med_draw_all < 1 and hi_draw_all < 1 and med_obj_frustum < 1 and hi_obj_frustum < 1: 3/3 pass; DECLARED by the owner's scene-test answers (owner_decisions items 159 (o) and 161-167): each cache arm is its own verdict unit; at least one cache arm passes. Holes are reported only.

## This is a frozen record

`winning_ideas/171_scene_visibility_caches_fixed/` and `winning_ideas/_output/171_scene_visibility_caches_fixed/full/` are byte copies of `playground/171_scene_visibility_caches_fixed/` and `playground/_output/171_scene_visibility_caches_fixed/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/171_scene_visibility_caches_fixed/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
