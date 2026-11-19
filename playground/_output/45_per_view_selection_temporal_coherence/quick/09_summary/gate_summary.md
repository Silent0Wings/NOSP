# 45_per_view_selection_temporal_coherence - gate summary (quick run)

selector: idea 46's `ce` arm, trained here on every orbit view  
seeds: [1337, 7], frames per nominal path: 48, held-out runs per path: 2 (seeds 20000..20001), rays: 32 x 32, epochs: 2  
gate: for every path: hysteresis switch count / raw selector switch count <= 0.5, and pooled hysteresis trace cost / pooled raw selector trace cost <= 1.005  
PROVISIONAL: the gate's thresholds await owner confirmation.  
Pooling: a path's two ratios pool its held-out runs and all seeds (implementer's reading: the gate names paths as its only unit); a path with no raw switch has nothing to remove, so its switch_ratio is NaN and it fails.  
Pre-check: pre-check reading (implementer's choice): switches / frames over the held-out perturbed runs, pooled over paths and seeds, because the gate's raw switch counts are measured there; a rate depends on the frames per path, here idea 26's. See `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\45_per_view_selection_temporal_coherence\quick\07_precheck\precheck.md`.  
Perturbed runs: perturbed runs move and tilt the camera off the orbit's centred views: the selector only sees eye minus target, so the lateral offset is invisible to it and the look jitter reads as a change of direction.

**Verdict: FAIL - 0/3 paths pass**

| path | held-out frames | runs | raw switches, mean over seeds | hysteresis switches | switch ratio | cost ratio | raw / global best | hysteresis / global best | oracle / global best | global best | cost added per switch removed | views won outside the four entrants |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| great_circle | 86 | 2 | 2.0 | 2.0 | 1.00000 | 1.00000 | 0.99573 | 0.99573 | 0.97316 | `uniform-grid` | n/a | 0 |
| front_arc | 86 | 2 | 1.0 | 1.0 | 1.00000 | 1.00000 | 0.99204 | 0.99204 | 0.96892 | `uniform-grid` | n/a | 0 |
| revisit | 181 | 2 | 2.0 | 2.0 | 1.00000 | 1.00000 | 0.99157 | 0.99157 | 0.96825 | `uniform-grid` | n/a | 0 |

Only the switch ratio and the cost ratio decide, both pooled over a path's runs and seeds. A frame with no measured cost makes its pooled cost NaN, and that path fails.

## Per seed (reported, not gated)

| path | seed | tuned margin | raw switches | hysteresis switches | switch ratio | cost ratio | unmeasured raw / hysteresis | raw picks the measured winner |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| great_circle | 1337 | 0.0 | 0 | 0 | n/a | 1.00000 | 0 / 0 | 0.512 |
| great_circle | 7 | 0.0 | 4 | 4 | 1.00000 | 1.00000 | 0 / 0 | 0.488 |
| front_arc | 1337 | 0.0 | 0 | 0 | n/a | 1.00000 | 0 / 0 | 0.512 |
| front_arc | 7 | 0.0 | 2 | 2 | 1.00000 | 1.00000 | 0 / 0 | 0.581 |
| revisit | 1337 | 0.0 | 0 | 0 | n/a | 1.00000 | 0 / 0 | 0.464 |
| revisit | 7 | 0.0 | 4 | 4 | 1.00000 | 1.00000 | 0 / 0 | 0.541 |

## Every margin on the held-out runs, mean over seeds (reported, not gated)

Tuning read the nominal paths only, so this table cannot change the tuned margin.

| path | margin, logits | switches | switch ratio | cost ratio |
|---|---:|---:|---:|---:|
| great_circle | 0.0 | 2.0 | 1.00000 | 1.00000 |
| great_circle | 0.25 | 0.0 | 0.00000 | 1.01821 |
| great_circle | 0.5 | 0.0 | 0.00000 | 1.01821 |
| great_circle | 1.0 | 0.0 | 0.00000 | 1.01821 |
| great_circle | 2.0 | 0.0 | 0.00000 | 1.01821 |
| great_circle | 4.0 | 0.0 | 0.00000 | 1.01821 |
| great_circle | 8.0 | 0.0 | 0.00000 | 1.01821 |
| great_circle | 16.0 | 0.0 | 0.00000 | 1.01821 |
| front_arc | 0.0 | 1.0 | 1.00000 | 1.00000 |
| front_arc | 0.25 | 0.0 | 0.00000 | 1.03227 |
| front_arc | 0.5 | 0.0 | 0.00000 | 1.03227 |
| front_arc | 1.0 | 0.0 | 0.00000 | 1.03227 |
| front_arc | 2.0 | 0.0 | 0.00000 | 1.03227 |
| front_arc | 4.0 | 0.0 | 0.00000 | 1.03227 |
| front_arc | 8.0 | 0.0 | 0.00000 | 1.03227 |
| front_arc | 16.0 | 0.0 | 0.00000 | 1.03227 |
| revisit | 0.0 | 2.0 | 1.00000 | 1.00000 |
| revisit | 0.25 | 0.0 | 0.00000 | 1.02997 |
| revisit | 0.5 | 0.0 | 0.00000 | 1.02997 |
| revisit | 1.0 | 0.0 | 0.00000 | 1.02997 |
| revisit | 2.0 | 0.0 | 0.00000 | 1.02997 |
| revisit | 4.0 | 0.0 | 0.00000 | 1.02997 |
| revisit | 8.0 | 0.0 | 0.00000 | 1.02997 |
| revisit | 16.0 | 0.0 | 0.00000 | 1.02997 |

## Penalty sweep: mean cost per frame + penalty x switches per frame (reported, not gated)

switch penalties are declared multipliers, not measured prices: nosp_structsel keeps all structures resident and records no swap or rebuild time, so they reach this table and never the gate. A multiplier's unit is the median per-frame cost of the path's global best on its nominal path. Viterbi reads every measured cost of a run, so it is a bound no online policy reaches, and the flow stops if any schedule beats it. The constant column is the path's global best, which never switches.

| path | multiplier | penalty | raw | hysteresis | Viterbi bound | constant | Viterbi switches | Viterbi switch ratio | Viterbi cost ratio |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| great_circle | 0.0 | 0.0 | 9776.9 | 9776.9 | 9555.2 | 9818.8 | 22 | 11.00000 | 0.97733 |
| great_circle | 0.25 | 2477.8 | 9834.5 | 9834.5 | 9726.3 | 9818.8 | 4 | 2.00000 | 0.98304 |
| great_circle | 1.0 | 9911.3 | 10007.4 | 10007.4 | 9818.8 | 9818.8 | 0 | 0.00000 | 1.00428 |
| great_circle | 4.0 | 39645.2 | 10698.9 | 10698.9 | 9818.8 | 9818.8 | 0 | 0.00000 | 1.00428 |
| great_circle | 16.0 | 158580.8 | 13464.8 | 13464.8 | 9818.8 | 9818.8 | 0 | 0.00000 | 1.00428 |
| front_arc | 0.0 | 0.0 | 9591.7 | 9591.7 | 9368.1 | 9668.7 | 13 | 13.00000 | 0.97669 |
| front_arc | 0.25 | 2442.0 | 9620.1 | 9620.1 | 9440.0 | 9668.7 | 2 | 2.00000 | 0.97826 |
| front_arc | 1.0 | 9767.9 | 9705.3 | 9705.3 | 9605.8 | 9668.7 | 1 | 1.00000 | 0.98962 |
| front_arc | 4.0 | 39071.6 | 10046.0 | 10046.0 | 9668.7 | 9668.7 | 0 | 0.00000 | 1.00802 |
| front_arc | 16.0 | 156286.4 | 11409.0 | 11409.0 | 9668.7 | 9668.7 | 0 | 0.00000 | 1.00802 |
| revisit | 0.0 | 0.0 | 9555.4 | 9555.4 | 9330.6 | 9636.7 | 29 | 14.50000 | 0.97648 |
| revisit | 0.25 | 2422.5 | 9582.2 | 9582.2 | 9397.7 | 9636.7 | 4 | 2.00000 | 0.97789 |
| revisit | 1.0 | 9690.0 | 9662.5 | 9662.5 | 9558.3 | 9636.7 | 4 | 2.00000 | 0.97789 |
| revisit | 4.0 | 38760.0 | 9983.7 | 9983.7 | 9636.7 | 9636.7 | 0 | 0.00000 | 1.00850 |
| revisit | 16.0 | 155040.0 | 11268.6 | 11268.6 | 9636.7 | 9636.7 | 0 | 0.00000 | 1.00850 |

## Not measured

The real price of a switch: nosp_structsel records no swap, rebuild or memory cost, and no number stands in for it (rule 9). Flicker is not measured either; the switch count is its only proxy (plan 1.2).

## Pinned imports

- `playground/46_per_view_selection_regret_loss/scripts/selector_core.py`: `bc07c09aa1c724d2f489397cc33a105febe79c06139361b1302cf61ac87bf547`
- `playground/46_per_view_selection_regret_loss/scripts/train_selector.py`: `39b07e21812f3b1ac6d492356163883479dd81d9c1268921dd96b4f371931e65`
- `tools/training/nosp_struct_schema.py`: `fada2af9c297b5420de155f9e8ad2db35fb0566dc9130e73fb8f52aadc38caf0`
- `tools/training/dataset_preprocessor.py`: `1da4ea898bec2118433b2dd09d20f2c0e66bd138a79e3f6fe26dff7de2ef2011`
- `tools/training/onnx_provenance.py`: `11f699af2323b1e19f5441bb0b12eea45961380bf69e7267ae930e050cb8b56a`
- `src/spatial/PathPerturber.cpp`: `d5d141cbb4b056b242a18101e5e7750f4a9bf74e43b568164437b96de9b8b14c`
- `include/nosp/spatial/PathPerturber.hpp`: `478b83ebd96c1f7b6ec6fdcf27103228f4cd637e769faf3dad8564bb668452cf`
