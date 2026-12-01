# Plan: idea 240, winner 145's table against fair live baselines on camera paths

Owner: "Test on a camera path" (2026-11-30), after idea 239 (decision 414).

- Meshes T100k_1, T250k_1, T500k_1. Two paths of 108 consecutive frames per mesh: 0.5 and 2.0 degrees of rotation per frame, on a great-circle arc at the host distance where the table is filled.
- The table answers each frame with idea 132's own lookup (pose to bucket to mask), winner 145's deciding seed, stored table pinned.
- Pre-pass (untimed): the live culler's visible set per frame. Masks: live_prev (previous frame), live_prev2 (union of the last two).
- Holes of live_prev, live_prev2 and the table against the live visible set: reported only.
- Timed arms: full, full_b, live, live16, live_prev, live_prev2, table; winner 145's settings.
- A measurement. Gate: validity only (A/A within 0.25 % of 1, half-width at most 0.5 %), per mesh and path.
- Known limit: live_prev and live_prev2 issue no query in the timed draw and are charged no decision time. A real previous-frame culler issues its queries every frame without waiting. Measuring that needs a new arm in winner 145's tool (a copy in a new folder), which is the next step if the owner wants a verdict.
