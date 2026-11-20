# Graduation record: 169_scene_shadow_tables

- **Graduated:** 2026-11-19, from commit `5d3c26e8b9480e1f586803a17ab74c82b3741800`
- **Verdict:** PASS 3/3, full run finished 2026-11-20T04:31:13+00:00
- **verdict.json sha256:** `4f2f087949ac79bdff7b13eeff6835b5deb8ef5db125d78ffb0b4e77f7c647ab`
- **Integrity at graduation:** OK
- **Evidence:** full run PASS 3/3: every scene size must satisfy med_shadow_all < 1 and hi_shadow_all < 1 and med_grp_frustum_tuned < 1 and hi_grp_frustum_tuned < 1: 3/3 pass; DECLARED by the owner's scene-test answers (owner_decisions items 159 (o), 184 (2), 187, 190): one verdict unit per scene size; the table...
- **Runs with:** none (tools or outputs this idea reads; they stay in playground/)

**Gate:** DECLARED by the owner's scene-test answers (owner_decisions items 159 (o), 184 (2), 187, 190): the table arm t_sun passes at every scene size (S10, S40, S160) when, with a fixed sun, its whole shadow-pass time (every cost inside) is below grp_frustum_tuned AND below shadow_all: median over the timed rounds below 1 and the 95 % bootstrap upper end below 1 against each, worst of the three suns (seeds 1337, 2024, 7). The A/A twin grp_frustum_tuned_b must be within 0.25 % of 1 with half-width at most 0.5 %, else INCOMPLETE. The renderer must be the RTX 3080, else ERROR. Not model-scored. Wrongly dropped casters and differing shadow texels are reported only. One verdict unit per scene size; PASS needs all three.

**Detail:** every scene size must satisfy med_shadow_all < 1 and hi_shadow_all < 1 and med_grp_frustum_tuned < 1 and hi_grp_frustum_tuned < 1: 3/3 pass; DECLARED by the owner's scene-test answers (owner_decisions items 159 (o), 184 (2), 187, 190): one verdict unit per scene size; the table arm t_sun passes at every size. Wrongly dropped casters and texels are reported only.

## This is a frozen record

`winning_ideas/169_scene_shadow_tables/` and `winning_ideas/_output/169_scene_shadow_tables/full/` are byte copies of `playground/169_scene_shadow_tables/` and `playground/_output/169_scene_shadow_tables/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/169_scene_shadow_tables/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
