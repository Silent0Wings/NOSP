# Idea 149 - pre-check (indicative)

Measured by `scripts/precheck.py` with the tool's `precheck` mode: no network, one mesh per tier, 12 held-out views, each a camera path of 64 frames out and back, 8 timed rounds after 2 warm-up, repeated 3 times. GPU time by timer queries, microseconds per frame, median of the runs. The main session re-measures on a quiet machine; these numbers only show the order of magnitude.

| tier (mesh) | parts | frustum | back-face | occlusion (test + pyramid) | all three culls | pyramid alone | draw after culling | live baseline frame | whole mesh, one draw | ours, empty model | ours, 100 % hit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k (T100k_1) | 1464 | 5.65 | 5.56 | 18.45 | 18.63 | 10.61 | 10.28 | 43.11 | 12.03 | 29.32 | 29.96 |
| T250k (T250k_1) | 3315 | 5.87 | 5.69 | 18.55 | 18.79 | 10.69 | 24.2 | 56.52 | 29.46 | 46.34 | 42.42 |
| T500k (T500k_1) | 6318 | 5.91 | 5.85 | 18.71 | 18.94 | 10.72 | 42.57 | 78.77 | 60.22 | 77.45 | 62.65 |

| tier | cull share of the baseline frame | room with a stored list (V2, V3 on a hit) | room for V4 on a 100 % hit | whole mesh against the baseline | baseline spread over the runs | A/A (live_b / live) per run |
|---|---:|---:|---:|---|---:|---|
| T100k | 76.2 % | 76.2 % | 30.5 % | whole mesh 72.1 % faster | 2.9 % | 0.9852, 0.9985, 1.0048 |
| T250k | 57.2 % | 57.2 % | 24.9 % | whole mesh 47.9 % faster | 1.0 % | 0.9999, 1.0007, 0.9994 |
| T500k | 46.0 % | 46.0 % | 20.5 % | whole mesh 23.6 % faster | 0.3 % | 0.9992, 0.999, 0.998 |

| tier | parts the baseline draws | parts in a stored list (the baseline answer at the path start) | parts truly visible (exact, by pixels) | baseline holes |
|---|---:|---:|---:|---:|
| T100k | 78.0 % | 78.1 % | 20.8 % | 42 |
| T250k | 75.6 % | 75.7 % | 26.8 % | 21 |
| T500k | 67.8 % | 67.7 % | 18.1 % | 33 |

How to read it:

- Room = how much faster than the live baseline a frame is when the cull work is gone and the same list is drawn. A network that hides more parts than the exact tests can go below it; a wrong network costs holes.
- "Ours, empty model" draws every part through the indirect list, so it shows the fixed cost of the pass plus the cost of an indirect draw with one command per part.
- A tier where the room is below the baseline spread cannot be decided by this measurement.
- Whole run: 80.3 s.
