# Graduation record: 175_scene_combined

- **Graduated:** 2026-11-20, from commit `d036b12b34965a895b2533115800352d1078b549`
- **Verdict:** PASS 2/2, full run finished 2026-11-21T03:12:16+00:00
- **verdict.json sha256:** `08c2ed72ef00e0226e15cb0fe367bfde110a51a2d4093f2f70b5dbc835908d35`
- **Integrity at graduation:** OK
- **Evidence:** full run PASS 2/2: at least one combined arm must satisfy med_plain < 1 and hi_plain < 1 and med_all_all < 1 and hi_all_all < 1: 2/2 pass; DECLARED by the owner's answers (owner_decisions items 159 (o), 184 (9), 199): each combined arm is its own verdict unit; an arm passes when, at S10, S40 and ...
- **Runs with:** none (tools or outputs this idea reads; they stay in playground/)

**Gate:** DECLARED by the owner's answers (owner_decisions items 159 (o), 184 (9), 199): each combined arm (comb_a, comb_b) is its own verdict unit. An arm passes when, at S10, S40 and S160, on the walk-through mix with a fixed sun (one sun per seed, idea 169's seeded rule), its WHOLE frame time (shadow pass plus shaded camera pass, every cost inside) is below plain AND below all_all: median over the four walk-through paths below 1 and the 95 % bootstrap upper end below 1 against each, worst of the 3 seeds (1337, 2024, 7). The A/A twin plain_b against plain must be within 0.25 % of 1 with half-width at most 0.5 % at every size, else INCOMPLETE. The renderer must be the RTX 3080, else ERROR. Wrongly hidden parts, pixels and dropped casters are reported only. Overall PASS when at least one combined arm passes.

**Detail:** at least one combined arm must satisfy med_plain < 1 and hi_plain < 1 and med_all_all < 1 and hi_all_all < 1: 2/2 pass; DECLARED by the owner's answers (owner_decisions items 159 (o), 184 (9), 199): each combined arm is its own verdict unit; an arm passes when, at S10, S40 and S160, its whole frame time is below plain AND below all_all on the walk-through mix with a fixed sun, worst of the 3 seeds. Holes are reported only.

## This is a frozen record

`winning_ideas/175_scene_combined/` and `winning_ideas/_output/175_scene_combined/full/` are byte copies of `playground/175_scene_combined/` and `playground/_output/175_scene_combined/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/175_scene_combined/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
