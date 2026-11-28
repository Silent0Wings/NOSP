# Graduation record: 222_sine_field_small_file

- **Graduated:** 2026-11-28, from commit `8465f7335ea29935d965c2ebbaa3bb3ca798cdd2`
- **Verdict:** PASS 4/5, full run finished 2026-11-28T21:47:28+00:00
- **verdict.json sha256:** `57b545b7581b018afddb4161d0652a0ce04898efd9702f24dbfb41933113e0c8`
- **Integrity at graduation:** OK
- **Not copied:** `02_views/` of the full run (65 files); they stay in `playground/_output/222_sine_field_small_file/full/` on the machine that ran it, their sha256 are in `SKIPPED.sha256`
- **Evidence:** Full run 2026-11-28, PASS 4 of 5 statues on the owner's gate (decision 360): on fresh views, worst seed, the 2 x 32 sine field is faster or equal to winner 183's atlas in frame time (sine / field 0.9894, 0.9577, 0.9745, 0.9980 on happy_buddha, lucy, the thai statue and the dragon, upper ends 0.9994, 0.9732, 0.9866, 1.0121; armadillo 1.0091 with upper end 1.0220 fails), 13.8 to 22.9 % faster than the whole draw, with a model file of 5448 bytes against 1879140 (345 times smaller). Inference on the GPU inside the timed frame. It skips up to 3.4 points fewer triangles than the atlas on three statues (reported, not gated).
- **Runs with:** `playground/218_sine_field_timed/`, `playground/183_curved_occlusion_statues/` (tools or outputs this idea reads; they stay in playground/)

**Gate:** at least 4 of the 5 statues: on the fresh views, worst seed, the small sine field (idea 218's 2 x 32 network file), timed in winner 183's frame (idea 218's tool, shuffled rounds, GPU timer, the network scored on the GPU inside the frame), is faster or equal to winner 183's atlas field, with the sine / field frame-time ratio at most 1.015 (its 95 % bootstrap upper end too), is faster than the whole statue's draw, with the sine / whole ratio below 1 (its upper end too), and its model file is smaller in bytes than the atlas file; skipped triangles, the wrong-pixel match and wrongly hidden cells are reported and never decide

**Detail:** at least 4 statue must satisfy ratio_median <= 1.015 and ratio_upper <= 1.015 and whole_ratio_median < 1 and whole_ratio_upper < 1 and file_ratio < 1: 4/5 pass; reported, not deciding: the wrong-pixel match holds on the fresh views for every statue and seed

## This is a frozen record

`winning_ideas/222_sine_field_small_file/` and `winning_ideas/_output/222_sine_field_small_file/full/` are byte copies of `playground/222_sine_field_small_file/` and `playground/_output/222_sine_field_small_file/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/222_sine_field_small_file/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
