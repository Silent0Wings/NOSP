# Graduated: 222_sine_field_small_file

This idea graduated to the winning ideas on 2026-11-28 (commit `8465f7335ea29935d965c2ebbaa3bb3ca798cdd2`).

- **Frozen copy:** [`winning_ideas/222_sine_field_small_file/`](../../winning_ideas/222_sine_field_small_file/GRADUATION.md), with its full-run data in `winning_ideas/_output/222_sine_field_small_file/full/`
- **Verdict:** PASS 4/5; integrity OK
- **Evidence:** Full run 2026-11-28, PASS 4 of 5 statues on the owner's gate (decision 360): on fresh views, worst seed, the 2 x 32 sine field is faster or equal to winner 183's atlas in frame time (sine / field 0.9894, 0.9577, 0.9745, 0.9980 on happy_buddha, lucy, the thai statue and the dragon, upper ends 0.9994, 0.9732, 0.9866, 1.0121; armadillo 1.0091 with upper end 1.0220 fails), 13.8 to 22.9 % faster than the whole draw, with a model file of 5448 bytes against 1879140 (345 times smaller). Inference on the GPU inside the timed frame. It skips up to 3.4 points fewer triangles than the atlas on three statues (reported, not gated).

This folder stays the runnable one: re-run the idea here. Nothing was removed.
