# Graduation record: 174_scene_table_gpu_bins_pass

- **Graduated:** 2026-11-20, from commit `72995420a2b0c1410d534839ce0dba5ed16d0554`
- **Verdict:** PASS 3/3, full run finished 2026-11-20T05:38:35+00:00
- **verdict.json sha256:** `71b26b10bc7d7c43f6dc6f2935101b07663cd3988dca1a43449c5ab61dc8ab4d`
- **Integrity at graduation:** OK
- **Evidence:** full run PASS 3/3: every scene size must satisfy med_draw_all < 1 and hi_draw_all < 1 and med_obj_frustum < 1 and hi_obj_frustum < 1: 3/3 pass
- **Runs with:** none (tools or outputs this idea reads; they stay in playground/)

**Gate:** GATE (declared by the owner's scene-test answers, owner_decisions items 159 (o), 184 (1), 186, 196): Every scene size passes when arm t147_gpu (winner 145's stored table with winner 147's normal bins, the bin test in one GPU compute pass per frame) has its whole frame time below obj_frustum AND below draw_all, on the walk-through mix (paths mix_1 to mix_4), every cost inside the timed number: median below 1 and 95 % bootstrap upper end below 1 against each, worst of seeds 1337, 2024, 7. One verdict unit per scene size (10, 40, 160 objects); PASS needs all three. The A/A twin must hold within 0.25 % of 1 with half-width at most 0.5 %, else INCOMPLETE. The renderer must be the RTX 3080, else ERROR. Wrongly hidden groups and pixels are reported only, never a criterion. Not model-scored.

**Detail:** every scene size must satisfy med_draw_all < 1 and hi_draw_all < 1 and med_obj_frustum < 1 and hi_obj_frustum < 1: 3/3 pass

## This is a frozen record

`winning_ideas/174_scene_table_gpu_bins_pass/` and `winning_ideas/_output/174_scene_table_gpu_bins_pass/full/` are byte copies of `playground/174_scene_table_gpu_bins_pass/` and `playground/_output/174_scene_table_gpu_bins_pass/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/174_scene_table_gpu_bins_pass/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
