# NOSPNeuralIndexDemo on bunny instances: measured frame times

Evidence for `neural-index-demo-frame-time-evidence`, re-measured on 2026-10-07 after audit `audits/audit_20261007-222345_NeuralIndexDemo_Frame_Time_Evidence.md`. **This replaces the earlier version of this file**, whose "Query" phase included the oracle and whose conclusions went beyond its data.

## Setup
- **Machine:** Intel Core Ultra 7 155U; Intel Graphics, driver 32.0.101.6881; Windows 11 Home 10.0.26200 (queried with `Get-CimInstance`).
- **Binary:** `build/examples/spatial_indexing/nosp_neural_index_demo.exe` (Release, -O3), run from the repository root.
- **Bench mode:** 60 warm-up frames, then N timed frames with vsync off (`SetTargetFPS(0)`), on a fixed orbit pose path that advances one pose per frame.
- **Repeats:** 3 per configuration. Each table gives the **median of the 3 run means**, the **spread** (max − min of those means) and the median p95. All values are in ms.
- **Data:** 35 runs; the full reports are in `neural_index_demo_bunny_instances_raw.txt`. One run was discarded: the first repeat of "10k, view-depth off". A keystroke reached the demo window and changed the scene; it shows 8,425 visible instances, against 10,000 in every other 10k run. That configuration therefore rests on 2 repeats. The demo now ignores the keyboard in bench, smoke and shot runs.

**Phases:**
- **Set View:** `NOSPNeuralIndex::SetView`, the per-frame view-dependent re-partition.
- **Index Query:** `NOSPNeuralIndex::Query` only.
- **Oracle Query:** `BruteForceIndex::Query`, the parity reference, not part of the index's cost.
- **Compare:** sorting both sets and the set-exact parity check.
- **Draw Submit:** CPU time of the bunny `DrawMesh` loop.
- **GPU Draw:** only with `--bench-gpu on`; the bunny draws bracketed by `glFinish`.
- **Present:** `EndDrawing`.
- **Total Frame:** from the top of the loop to after `EndDrawing`.

**Commands:**
```
nosp_neural_index_demo.exe --bench-frames 120 --instances {1000|10000} --view-depth {off|on}
nosp_neural_index_demo.exe --bench-frames 120 --instances 10000 --draw-cap {500|1000|all}
nosp_neural_index_demo.exe --bench-frames 60  --instances 10000 --draw-cap {500|1000|2000|all} --bench-gpu on
nosp_neural_index_demo.exe --bench-frames 60  --instances 1000 --bench-gpu on
```

## 1. The four configurations (draw cap 2000, no GPU sync)

| Phase | 1k off | 1k on | 10k off (2 rep.) | 10k on |
|---|---|---|---|---|
| Set View | 0.025 | 0.071 | 0.132 | 0.635 |
| Index Query | 0.096 | 0.022 | 0.635 | 0.244 |
| Oracle Query | 0.029 | 0.029 | 0.345 | 0.342 |
| Compare | 0.034 | 0.061 | 0.279 | 0.331 |
| Draw Submit | 1.205 | 1.028 | 1.877 | 1.791 |
| Present | 1.847 | 2.647 | 0.340 | 0.409 |
| **Total Frame** | **36.6** (spread 22.2) | **46.0** (spread 42.5) | **17.3** (spread 1.6) | **17.9** (spread 32.0) |
| visible / drawn per frame | 1000 / 1000 | 1000 / 1000 | 10000 / 2000 | 10000 / 2000 |

## 2. Draw-cap sweep at 10k (no GPU sync)

| Draw cap | drawn / frame | Draw Submit | Total Frame (median of means) | Total spread |
|---|---|---|---|---|
| 500 | 500 | 0.894 | 17.8 | 3.8 |
| 1000 | 1000 | 1.231 | 19.3 | 12.8 |
| 2000 | 2000 | 1.791 | 17.9 | 32.0 |
| all | 10000 | 10.952 | 74.9 | 142.4 (one run at 214.4; the other two 72.1 and 74.9) |

## 3. GPU-synchronised runs (`--bench-gpu on`)

| Config | drawn / frame | GPU Draw | Total Frame |
|---|---|---|---|
| 10k, cap 500 | 500 | 25.9 | 36.2 |
| 10k, cap 1000 | 1000 | 62.1 | 79.0 |
| 10k, cap 2000 | 2000 | 196.1 | 215.7 |
| 10k, cap all | 10000 | 533.7 | 544.7 |
| 1k, cap 2000 | 1000 | 50.5 (spread 77.0) | 60.6 |

## What the data supports
1. **The index's own query cost** is 0.096 ms at 1k and 0.635 ms at 10k with view-depth off, and 0.022 / 0.244 ms with view-depth on. The oracle costs about 0.03 ms (1k) and 0.34 ms (10k), the same in both modes. **The old "Query" figures included this oracle cost.**
2. **View-depth moves cost from the query into `SetView`.** Index Query + Set View:
   - 1k: 0.121 ms (off) vs 0.093 ms (on), a small gain;
   - 10k: 0.767 ms (off) vs 0.879 ms (on), **a net loss**.

   The spreads are large relative to these differences, so the 10k result is not established beyond these runs.
3. **The draw cap matters only against no cap at all.** At 10k, caps of 500, 1,000 and 2,000 all give a Total Frame of about 17.8–19.3 ms. Drawing all 10,000 bunnies gives 72–75 ms in 2 of 3 runs. Within the 500–2,000 range, Total Frame does not follow the number of draws.
4. **GPU-sync numbers are not the per-frame GPU cost.** With `glFinish` around the draws, 2,000 bunnies measure 196 ms, yet unsynchronised frames drawing the same 2,000 bunnies complete in 17.9 ms. Forcing a full GPU drain twice per frame changes the cost being measured, so section 3 is an upper bound for a serialised GPU only. The per-frame GPU cost of normal, pipelined rendering is **not measured** here; that would need GL timer queries.
5. **This demo does not exercise culling.** In every 10k run, all 10,000 instances are visible on every frame (and all 1,000 at 1k): the auto-fitted orbit keeps the whole scene inside the frustum. The query timings are therefore the cost of returning everything.
6. **Total Frame at 1k is noisy and higher than at 10k:** 25–68 ms per-run means at 1k, against 16.5–18.1 ms at 10k (cap 2000). The measured phases sum to under 5 ms at 1k. The rest of the frame is not attributed by this instrumentation and is **unexplained**; it is not a statement about 1k vs 10k scene cost.

## What the data does not support
- "The draw cap effectively limits rendering cost": only the cap-vs-no-cap difference is measured (finding 3).
- "10k remains interactive (~20 ms)" as a general claim: on this machine the 10k cap-2000 frames ran at 16.5–18.1 ms means in 4 of 5 clean runs (one run at 49.6 ms). Nothing here predicts other machines or loads.
