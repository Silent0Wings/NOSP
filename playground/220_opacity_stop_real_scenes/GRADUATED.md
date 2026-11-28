# Graduated: 220_opacity_stop_real_scenes

This idea graduated to the winning ideas on 2026-11-28 (commit `5210b7085989d6b40364a0daff712f90451e12e6`).

- **Frozen copy:** [`winning_ideas/220_opacity_stop_real_scenes/`](../../winning_ideas/220_opacity_stop_real_scenes/GRADUATION.md), with its full-run data in `winning_ideas/_output/220_opacity_stop_real_scenes/full/`
- **Verdict:** PASS 4/4; integrity REVIEW
- **Evidence:** Full run 2026-11-28, PASS 4 of 4 real scenes on the owner's gate (decision 358): the opacity stop at 0.03 is 25.46 / 32.25 / 30.40 / 28.61 % faster than the full sort on bonsai, truck, garden, stump (95 % range ends 0.7486 / 0.6898 / 0.7061 / 0.7220), with 96 of 96 fresh judged views per scene at 35 dB or more (worst 37.00 dB); controls 0.9987 to 1.0017. A known renderer knob, measured and gated here; CPU reference renderer only. After the run the launcher got its missing-flow branch (exit 3 through the shared stub), which the integrity check requires; the flow, config and result are unchanged.

This folder stays the runnable one: re-run the idea here. Nothing was removed.
