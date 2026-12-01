# Plan: idea 210, winner 81 with denser stored views

Owner: decisions 411 (i) and 412 (b), 2026-11-30. A variant of winner 81 with no new method.

- Reuse idea 208's stored views and labels (pinned by sha256); no new collection.
- Meshes: the three that are both in winner 81's gate and in idea 208's denser store (high_depth_complexity, curved_torus, suzane_lvl_1).
- Arms on idea 80's timing tool: sah, sah_b (A/A control), plain, w81 (winner 81's pick), dense (the denser table's pick), forest (idea 207's forest at that density). Six arms so the tool's order rule (no two arms of one tree adjacent, also across rounds) can always be met.
- Gate, fixed before any run: faster or equal. On every mesh the dense arm's pooled median time ratio against w81 and the upper end of its 95 % range at or below 1.015, pick or lookup time inside the timed number. The forest arm is judged with the same function and reported. Store size and build cost are stated.
- Run length: about 17 minutes; no full run when the measured estimate exceeds 45 minutes.
- Open before a full run: time the table lookups in native code. The Python lookup (83 and 284 microseconds per view in the quick run) is not winner 81's lookup (about 7 microseconds).
