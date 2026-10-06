# Camera-distance sweep: headroom of the world-axis root split vs distance (Stanford Bunny)

**Date:** 2026-10-06. **Why:** the canonical dataset uses ONE camera distance (auto-fit 0.3747); the "nothing to learn" verdict was only valid there. This sweep tests other distances instead of assuming them.

## Method
- 6 shells at 0.4× / 0.6× / 1× / 2× / 4× / 8× the auto-fit radius 0.374699503, 1,000 views each, **same seed**, so the same 1,000 directions appear in every shell and only the distance changes.
- Per shell: `nosp_datagen --views 1000 --rays 64 --steps 50 --seed 1337 --radius R`, then `nosp_headroom_audit` (threshold 1 %).
- Fixed-builder labels (after the forced-root child-order fix). Files: `shell_<s>x.nospds` (+ provenance, audit md/csv).

## Results (mean C / C_SAH; 1.0 = SAH; lower is better)
| shell | radius | mean SAH cost | oracle (perfect per-view choice) | best constant cell | random | views with oracle ≤ 0.99 | oracle gain vs constant | audit verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 0.4× | 0.1499 | 156,339 | **0.97803** | 1.00073 (Y, 0.44) | 1.03237 | 65.5 % | **2.27 %** | LEARNABLE |
| 0.6× | 0.2248 | 108,219 | 0.99171 | 1.00018 (Y, 0.44) | 1.03614 | 32.4 % | 0.85 % | nothing to learn |
| 1.0× | 0.3747 | 39,724 | 0.99321 | 1.00010 (Y, 0.44) | 1.03414 | 28.4 % | 0.69 % | nothing to learn |
| 2.0× | 0.7494 | 12,632 | 0.98968 | 0.99991 (Y, 0.44) | 1.02648 | 46.9 % | 1.02 % | LEARNABLE |
| 4.0× | 1.4988 | 6,195 | **0.98431** | 1.00011 (Y, 0.44) | 1.01207 | 65.4 % | **1.58 %** | LEARNABLE |
| 8.0× | 2.9976 | 4,626 | 0.98920 | 0.99988 (Y, 0.44) | 1.00394 | 51.7 % | 1.07 % | LEARNABLE |

**Does the best split depend on distance?** These are the same 1,000 directions in every shell. The per-view best cell equals the 1× shell's choice on only 10.4 % (0.4×), 39.1 % (0.6×), 16.0 % (2×), 8.8 % (4×) and 3.0 % (8×) of views.

**Pooled over all 6,000 (direction, distance) views:** oracle **0.98769** vs the single best constant **1.00015** (Y, 0.44) → **1.25 %** gain ceiling, above the 1 % threshold. Choosing the best constant separately per distance does not help (1.00015): the fixed split is the same Y-0.44 cell at every distance.

## What is proven, and what is not
**Proven, by measurement:**
1. The earlier verdict "nothing to learn" holds at 0.6× and 1× only. **The canonical distance happens to be the worst shell measured.**
2. Headroom is distance-dependent: up to 2.27 % close up, 1.0–1.6 % far away.
3. The best split depends on distance, not only on direction. A model must see distance, and the dataset must contain many distances.
4. A distance-aware oracle beats every fixed split by 1.25 % over the pooled range.

**Not proven:**
- These are oracle ceilings. No trained model has reached them yet, and wrong guesses cost +0.4–3.6 % (random row).
- The metric is offline primary-ray box/triangle counts (64×64 rays) for one root split, not frame time, and it ignores rebuild and inference cost.
- One mesh (the bunny), 1,000 views per shell, axis-root family only.
- At 4–8× the bunny covers few pixels and the absolute SAH cost is small (4.6–6.2k), so a 1.5 % relative gain is a small absolute saving.
