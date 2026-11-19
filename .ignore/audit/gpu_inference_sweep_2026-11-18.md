# GPU inference sweep, 2026-11-18

Question: which ideas would have benefited from the rule "inference on the GPU when the answer feeds GPU work, when it is live, or when it is expensive; training always on the GPU"? Table: `gpu_inference_sweep_2026-11-18.tsv`, one row per learned idea. Read-only; nothing was run.

## Counts (verified against the catalog)

- 146 ideas in the catalog, 130 use something learned. The 16 left out have no model (07, 10-14, 25, 37, 57, 65, 72, 73, 86, 128, 143, 146).
- Would GPU-side inference have changed the verdict? **YES-likely: 0. MAYBE: 7. NO: 123.**

## YES-likely

None. No recorded failure is explained by the inference device alone.

## MAYBE (numbers from the audits; the judgement is mine)

- **140** tiled lights: counted inference 179 us against a 61 us exact build. It must fall about 83 %. But the baseline is brute force; a binned one would likely remove the room (not measured; idea 148 tests it).
- **109** shadow casters: also needs its keep list combined with the light frustum. Then the saving is about 13.6 us against 26.9 us of CPU inference.
- **121** one-mesh mask: no against its recorded gate. Against the whole mesh the draw wins by about 20 % (6 us); inference is 113 us.
- **124** part level of detail: fails on image quality first. Fixed, the room is about 55 % (estimate); inference is 0.79 ms against a 0.14 ms draw.
- **123, 126, 131**: not run, so unknown. 123 is the rule itself, never built.

## NO, and why

- **The rule does not apply (answer used on the CPU): 74 ideas.** Tree building, ray traversal, structure choice, collision, picking.
- **No room even with free inference:** 120 (fails 2 of 3 tiers with inference free), 102 (draws the same as the distance rule on 67-100 % of views), 127 (0 % of frames reusable), 132, 104, 112, 122, 99 (the rebuild was 97 % of the cost, not the inference). **Note: re-runs are staged for 120 and 102; the audits show no room for either.**
- **Already PASS with inference left out:** 100, 134, 135, 136, 106, 111. The verdict would not change, but as live systems they lose on the CPU (100: 113-147 us of inference against an 11-65 us draw; 111: inference 14 times the saving). These are the ideas where the rule matters most for honest live use, in a new variant.
- **No inference at run time (baked or table):** 79, 87, 89, 91-98, 139, 145, 147.

## Training on the CPU

- Verified: 130 trained on the GPU (32 s). 126's quick run too. Eleven ideas record "cpu".
- Sum of the training stages of the last full runs: about **21.5 hours** over 66 ideas (77 304 s). The device is recorded for 11 of them; for the rest it is my reading of the code (no GPU path). Re-runs and quick runs are not in the sum.
- Largest: 124 (2.8 h), 64 (2.3 h), 102 and 104 (1.6 h each), 89 (1.4 h).
- Separately, 131 spent 5 h 10 min on CPU build-time inference before it was stopped (verified, item 123).
- GPU training would have saved time only. No verdict depends on it.

## Winners

09, 47, 56, 59, 61, 62, 75, 81, 125 and 145 are listed, all NO. They must not be changed. Only 125 runs a network live (0.6 % of frames; all CPU work is 4.7-7.3 % of the draw). A GPU version of it would be a new idea.

## Limits

Ideas 95 and later were read closely. For most ideas before 95, the run-time location comes from the catalog text and a code search, marked "I" in the table.
