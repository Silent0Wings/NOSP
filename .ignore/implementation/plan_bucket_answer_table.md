# Plan: idea 73's direction-distance table as an answer cache in front of the networks, no inference at frame time (idea 132)

**Plan Status:** PLANNED 2026-11-15 (owner request: build the bucket solution as an idea). Gate in section 2 PROPOSED, [ambigious] [need revision]: the owner confirms it by multiple choice before any run. Folder: `playground/132_bucket_answer_table/`. Backlog: `bucket-answer-table`. Lineage: a variant of idea 73 (direction x distance-band table, 8 of 9 meshes against SAH); it builds on ideas 34, 57, 65, 66 and 79 (the bucket family), on idea 15 (Model 2's memorising LUT, `doc/repport/repport_1.tex:165-166,509-531`) and on ideas 56, 100 and 106 (their networks). Sibling of ideas 127 and 131.

## 1. Idea

The bucket solution never runs a network at frame time. Offline, the camera space is cut into buckets keyed by view direction (a sphere cell) and distance band (idea 73's keying: the audit found direction-only keying (65) loses information that distance bands keep, and k-means on position (71) mixes the two). Each bucket stores one answer: the answer that is best on average over the bucket's training views, chosen from the network's answers at those views (the bucket's medoid answer under the task's own cost). At frame time the camera's bucket is a constant-time lookup and its answer is served; for GPU answers (masks, lists) every bucket's answer is resident (precomputed range lists, as idea 126's buckets).

Compared with the onion (131): no validity envelope and no miss path, so the frame cost is a fixed lookup and the risk is quality (a bucket answer can be wrong inside its bucket); the onion keeps the network for the frames its envelopes do not cover.

## 2. Gate (PROPOSED, [ambigious] [need revision])

> for each of the three networks (idea 56's classifier on its three meshes, idea 100's network on idea 96's 9 merged meshes, idea 106's network on its 9 meshes), on the held-out views those ideas gated on and on held-out camera paths (8 per mesh, 240 frames), taking each mesh's worst of 3 seeds: the task metric of the bucket arm is within 0.5 % of the every-frame network's (idea 56: traversal cost ratio vs SAH; idea 100: pooled GPU draw time vs exact back-face; idea 106: pooled light-list build time vs the exact build), with the upper end of the 95 % bootstrap CI of (bucket / every-frame network) at most 1.005 (10000 resamples, seed 20261109), while the per-frame decision time (lookup) is at most 10 % of the network's inference time. An A/A control on the timed metric must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE. The bucket count and keying are fixed on training views before the run. Fidelity to the every-frame answer per frame, the share of buckets that store a non-constant answer, the oracle-bucket arm (the best answer per bucket chosen on the test views, reported as headroom only) and memory are reported only.

## 3. Design and stages

| Stage | What | Outputs |
|---|---|---|
| `source` | pins: ideas 56, 100, 106 networks, states and gated views; idea 73's keying code (by path) | checked pins |
| `buckets` | `split_bucket_keys`: direction cells (idea 73's sphere cells) x distance bands, counts fixed from the training views | `keys.json` |
| `fill` | per bucket, the network's answers at the bucket's training views; the bucket answer = the one with the best mean task cost over them | `bucket_answers_*.bin` |
| `guard` | buckets must not all hold the same answer (else the constant arm is the result), every mesh collected first | `guard_report.json` |
| `measure` | the task metric of the bucket arm, the every-frame network and the constant arm on the gated views and paths (reusing each source idea's own measurement: idea 56's counted cost; ideas 100 and 106 through this idea's tool for the timed metrics) | `measure_*.csv` |
| `timing` | the lookup's decision time against the network's inference, `phases.csv` | `phases.csv` |
| `score` / `summary` | ratios, CI, unearned mark (the constant answer at least as good), the failure breakdown | verdict |

## 4. Cost

Filling: one network call per training view (already recorded by the source ideas for 56 and 100). Measurement: idea 56 counted cost (minutes); 100 and 106 one timed pass each (about 1-2 h together). Memory: masks up to 7k bits x a few hundred buckets: under 1 MB per mesh.

## 5. What this does not say

- A bucket answer chosen by mean cost can be wrong for single views inside the bucket; fidelity per frame is reported.
- The keying (cells, bands) decides the result; it is fixed before the run and the oracle-bucket arm shows its ceiling.

## 6. Conditional follow-up

If 127, 131 or 132 passes, the backlog entry `onion-adoption-candidates` becomes active (see `.ignore/todo/todo.md`).

## 7. Execution log

2026-11-15: planned at the owner's request (bucket solution); not coded.
2026-11-16: the three gaps of the 2026-11-15 record closed in code, unbuilt and unrun (the main session builds and runs). (1) Timing
inputs: the exports write `<mesh>__seed<S>__timing.json` and the held-out features (idea 56 encoded features with its ONNX; idea
100 camera features with its ONNX; idea 106 tile features with its MLP exported to ONNX, `_export_mlp_onnx`). (2) Mask lookup:
the lookup tool has a masktable arm (row numbers, --mask-rows, --mask-width) and a prob:<tau> decode; timing_stage uses it for
mask units. (3) Mask CI: the host tools' per-view medians (timed_views_100 / timed_views_106) feed the same whole-direction bootstrap
as the column rows (split_bootstrap_ci, 10000 resamples, seed 20261109). Host fields checked read-only on nine meshes (idea 56
names and files, idea 100 fovy 45.0, idea 106 train views 1024 and held-out 108): none wrong. The gate is unchanged. Pure tests:
52 pass (folder tests). Pins of changed files: empty, the main session re-pins after the builds.
2026-11-16 (owner request, rework: fast, honest and robust inference; code only, unbuilt, unrun). (1) The idea 100 unit reads
idea 136's networks (`playground/_output/136_occlusion_node_pruning_cap_usable/full`, idea 100's layout), so the degenerate
seed-1337 network is gone; idea 136's recorded train_seed (T100k_1 seed 1337: 1340) is kept per table and timing json, and no
split is recomputed from a seed. Training views fill the table on the far shells only; warm-up samples (the network's
build-time answers on a 4 x 4 grid inside every cube cell at the host's distances, batched) fill the buckets the held-out
directions fall in. (2) The bucket arm of idea 100 units is the per-frame path: an O(1) key lookup serves the bucket's resident
row when the bucket is sure; an unsure bucket uses a 64 x 64-per-face view cache, else a miss (native features, inference,
walk) when the measured miss cost fits the 5 us budget, else its row (fallback). Sure / unsure is calibrated on build-time
samples only: slack triangles x the host's ns per triangle against the measured miss cost. The summary reports, beside the
gate, lookup + miss inference + draw per frame against back-face (and the network's inference + draw against back-face), per
unit and per tier, with the table / cache / miss / fallback shares. Timing now runs before measure (the host draws the served
masks). (3) x132: ONNX Runtime C++ with explicit intra-op threads swept over 1, 4, 8 (picked by measurement, logged), INT8
dynamic quantisation used only when its held-out holes are no worse than fp32's, ORT_ENABLE_ALL, fixed batch-1 shapes,
pre-allocated I/O, warm sessions; native features and walk; per-phase times (features, key, lookup, infer, walk, pack) and
per-frame paths in CSVs; `--self-check` covers the new paths. The gate is unchanged (thresholds, arms, seeds, A/A).
Owner note (not a gate change, for confirmation): the gate names "idea 100's network"; the rework reads idea 136's retrained
networks of the same architecture, at the main session's request. Proposal for the owner, not applied: a finer keying (8 x 8
cells per face) would shrink the any-view masks' slack against the every-frame network; the keying stays fixed as declared.
Pure tests: 81 pass. Pins of changed files: empty (idea 136's state.json, the x132 tool).
- 2026-11-17 (tools/runq/record_verdict.py): full run INCOMPLETE (timed metrics missing or out of limits: idea100/T100k_1/seed1337: A/A ratio 0.98833 outside 1 +- 0.0025): numbers unknown. Hardware record VALID. owner_decisions item 85.
