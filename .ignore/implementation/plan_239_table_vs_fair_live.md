# Plan: idea 239, winner 145's table against a fair live baseline

Owner: decision 412 (a), 2026-11-30 (only if build plus run fit in under 2 hours). Findings of the tool read: decision 413 (a).

- Winner 145's live arms wait on an occlusion query per cluster in the same frame. The fair arm live_prev reuses the previous view's visible set and one multi-draw. No tool change: a mask arm fed with the stored visible sets of winner 145's full run.
- Meshes T100k_1, T250k_1, T500k_1; winner 145's 108 views, seeds, warm-up, repeats and draws; arms full, full_b, live, live16, live_prev, table.
- A measurement. Gate: validity only (A/A within 0.25 % of 1, half-width at most 0.5 %, pins and stages hold). The ratios are the result.
- Holes of live_prev (groups visible now but missing from the previous view's set) are counted and reported, never a criterion.
- Known limit, stated in the summary: the views are scattered held-out views, not consecutive frames, and live_prev is charged no decision time. Both favour live_prev.
- Winners 149 and 160 are not re-timed: their live arm already uses the last frame's depth pyramid and one indirect multi-draw.
