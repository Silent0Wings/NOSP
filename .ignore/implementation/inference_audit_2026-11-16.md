# Inference-speed audit (2026-11-16)

Owner request: 15 read-only agents, skill `ml-inference-speed`, every idea 01-136 checked for "would it have gained from faster inference, or did inference overhead sink it". Owner reading: "the ideas look very good, the implementation is not: no optimisation, no speed-up, no fallback behaviours" (2026-11-16).

## The common faults

- The network runs on the CPU, 1 thread, from Python, one view per call (ONNX Runtime default; idea 106 even uses PyTorch).
- Nothing is cached: the same view direction is inferred again every time.
- The one GPU version (idea 123) runs one compute dispatch per layer with a barrier after each.
- No fallback when the answer is late or the network is unsure.
- Most speed gates leave inference out, so several PASS verdicts prove "the model's output is faster", not "the method is faster".

Measured costs that set the scale: idea 100-family network 0.2-1 ms per call in C++ ORT (idea 122 scores), 70-367 us per view from Python, against a full-mesh GPU draw of about 21 / 50 / 93 us at T100k / T250k / T500k.

## PASS verdicts that would not survive counting inference (claim wording)

| idea | inference | what it saves | fix |
|---|---|---|---|
| 75, 77, 80, 81, 83, 84 (root per view) | kNN in numpy, about 90 us per view (C++: 3-5 us, idea 83) | about 11 us per 4096-ray view | build-time direction x shell -> root table (O(1), under 1 us); skip the tree swap when the pick is unchanged |
| 100, 134, 135, 136 (node pruning) | 60-367 us per view (median 215) | 0-8 us of draw per frame | cache the mask per view bucket (ideas 131, 132); C++ ORT + INT8/FP16; smaller output layer (256 x N dominates) |
| 106 (tiled lights) | PyTorch, never measured; about 8.6 M multiply-adds per view (estimate 0.5-1 ms) | exact build 70 us -> 30 us | build-time keep mask per view-direction bucket (4 KB lookup); at minimum time it and report learned + inference |
| 111 (instance culling, already "unearned") | about 40 us per view | about 2.9 us per view | direction-keyed keep table, or a per-instance linear model in C++ |
| 69 (classifier + onion cache) | about 16 us per pick on 86-100 % of views | 0.2-2.7 % | ORT C API in the tool (about 1 us), or the direction table |
| 56 / 62 (classifier vs SAH) | 16 us per pick = 2.5-2.9 % of traversal | 0.2-0.5 % | closed by idea 58 (fails even without inference) |

## FAIL / BLOCKED where inference was a real cause

- **99 live onion cache (FAIL, 17x):** 6 % misses, each 5-28 ms; the network is 65-73 % of a miss (1 CPU thread, 137-687 M multiply-adds). Even with free inference the miss path (per-triangle mask, index rebuild, upload + glFinish) leaves 5.5-6.5x. Needs a redesign: groups drawn as fixed index ranges (glMultiDrawElements, no rebuild), group-level back-face cones, a cheap model (tree / small MLP / GPU compute), then re-time.
- **120 frustum early stop:** fails without inference too; no inference fix flips it.

## Queued ideas: fix BEFORE their run

- **123 GPU-driven culling:** the compute network costs about 200 us per frame (2-10x a full draw) and the gate counts it. Fuse the 4 layers into one dispatch (shared memory), FP16 weights, profile per pass; or a baked direction x shell mask table on the GPU.
- **125 live cache rebuilt:** miss inference is 55-100 % of the time budget. INT8/FP16 output layer with native AVX2 matrix-vector code; evaluate only the nodes the walk tests.
- **124 visible part LOD, 126 free view, 121, 122, 109:** report "draw + inference per frame" beside the gate; cache by view; 126 must fit inference inside its 4-frame lead (check the fallback share in the quick run).
- **131 onion anchor gating:** its per-frame `Locate` (6 logs + 32 dot products + a division) must be cheaper than the inference it skips: precompute log(shells), drop the division, or a direction -> cell table. Give its untimed probe stages about 8 threads (build time only).
- **09 / 59 latency sub-task (PASS, open):** depth-4 p99 304-382 us against 200 us: one ORT run instead of 4 (each may compute all 4 levels), or a hand-written C++ MLP.

## Not inference, but found on the way

- Idea 40: the network alone reached 0.944 of the global best on interleaved views; the confidence thresholds were infeasible, so the fallback threw it away (a calibration problem).
- Ideas 01-70 except those above: every FAIL is model quality or headroom; their gates count traversal work, not time.

## Proposed fix track (owner to choose)

A shared, tested fast-inference kit used by every idea: C++ ONNX Runtime with thread and INT8/FP16 options; a fused GPU compute-shader MLP; a direction x shell lookup table with a view cache; a fallback rule (late or unsure -> table or baseline); and the rule that every speed gate reports learned + inference. Then re-run the candidates above with inference counted.

## Cross-check over the records (agent 15)

- Faster inference alone flips none of the recorded FAIL / BLOCKED verdicts: each fails without inference too, or is blocked by a guard or the A/A control (99, 120, 116, 122, 105, 118, 110, 112, 58, 102, 104).
- Inference decides two recorded PASSes, and probably a third: 100 / 134-136 (inference 15-35x the saving, about 5x the whole back-face draw; needs a lookup under about 5 us), 111 (about 14x the saving), and 106 (never measured; estimate 5-13x the exact build).
- Top re-test candidates, in order: (1) idea 136's networks behind a table (132) or onion hysteresis (127 / 131), reporting learned + lookup + miss inference; (2) 111 with batching, C++ or a camera-cell table; (3) 125 with per-phase timing first, then threads and INT8; (4) 106 with inference measured and counted (GPU / FP16, or a much smaller model); (5) 120, only for its reported 'saving' mark at T100k.
- Not worth a faster-inference re-test: 99 (the rebuild dominates), 122 (inference already async), 116, 112, 105, 110, 58, 102, 104.
