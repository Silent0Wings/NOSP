# Graduation record: 168_scene_stored_tables

- **Graduated:** 2026-11-19, from commit `c54310364ffa3f6036a9758ead97d7d0e4e7f704`
- **Verdict:** PASS 1/2, full run finished 2026-11-20T01:51:43+00:00
- **verdict.json sha256:** `6c744c0f26eeabe5deab62058ccd0c78ed4e695b18afae4059385bdbca40cbcb`
- **Integrity at graduation:** OK
- **Evidence:** full run PASS 1/2: at least one table arm must satisfy med_draw_all < 1 and hi_draw_all < 1 and med_obj_frustum < 1 and hi_obj_frustum < 1: 1/2 pass; DECLARED by the owner's scene-test answers (owner_decisions items 159 (o), 161-167, 172): each table arm is its own verdict unit; at least one tabl...
- **Runs with:** none (tools or outputs this idea reads; they stay in playground/)

**Gate:** DECLARED by the owner's scene-test answers (owner_decisions items 159 (o), 161-167, 172). Each table arm (t145, t147) is its own verdict unit; an arm passes when, at S10, S40 and S160, on the walk-through mix, its whole frame time (every cost inside) is below obj_frustum AND below draw_all: median over the paths below 1 and the 95 % bootstrap upper end below 1 against each, worst of the seeds 1337, 2024, 7. The A/A twin (obj_frustum_b) must be within 0.25 % of 1 with half-width at most 0.5 %, else INCOMPLETE. The renderer must be the RTX 3080, else ERROR. Not model-scored: the table arms and the bin test are a stored table and a geometric test. Wrongly hidden groups and pixels are reported only. At least one table arm passes at every size, and then the verdict is PASS.

**Detail:** at least one table arm must satisfy med_draw_all < 1 and hi_draw_all < 1 and med_obj_frustum < 1 and hi_obj_frustum < 1: 1/2 pass; DECLARED by the owner's scene-test answers (owner_decisions items 159 (o), 161-167, 172): each table arm is its own verdict unit; at least one table arm passes. Holes are reported only.

## This is a frozen record

`winning_ideas/168_scene_stored_tables/` and `winning_ideas/_output/168_scene_stored_tables/full/` are byte copies of `playground/168_scene_stored_tables/` and `playground/_output/168_scene_stored_tables/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/168_scene_stored_tables/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
