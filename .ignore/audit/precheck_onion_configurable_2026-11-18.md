# Pre-check: configurable onion cache (idea 160 V2), 2026-11-18

Read-only. Stored data of idea 160 (full run, 9 meshes, 108 held views each, 3 seeds, 20 rounds) and idea 149's rule
code (imported, not edited). Scratch: `.ignore/audit/scratch_precheck_onion_configurable/`. Timings are the stored
samples; no new timed runs. Sample sizes are given per step.

## 1. What 160's cache is today
- One stored entry (K = 1), reset at the start of each view's cold pass; the warm pass continues from it.
- Zone: a ball around the stored eye, measured from the rig centre. Reuse while the angle is at most zone/2 = 1 deg
  AND |log2(distance ratio)| is at most 0.5/2 (two shells per octave). Source: `visibility_core.inside_ball`.
- A "layer" is not in the tool. Nothing stores more than one list.
- Per-frame costs (stored, T100k_1): V2 cold 9.9 us, warm 9.5 us, 0.105 / 0.097 network runs per frame.
  Whole mesh 11.9 us, V1 (network every frame) 38.0 us.

## 2. Room in V2's frame (stored samples: 108 views x 3 seeds x 20 rounds per arm)
Network share estimated as (V1 - V2) / (1 - runs), the two arms having the same drawn share (42 %):

| tier | V2 us | whole us | network us per run | network share of V2 | (a) 100 % hit, % of V2 | % of whole |
|---|---|---|---|---|---|---|
| T100k (mean of 3) | 10.9 | 12.8 | 32.1 | 23-46 % | 23-46 % | 9-31 % |
| T250k | 19.0 | 28.0 | 36.4 | 19 % | 19 % | 13 % |
| T500k | 33.8 | 57.9 | 50.6 | 14-16 % | 14-16 % | 9 % |

(b) Tight lists: V1 and V2 drawn shares are equal, so the mean gain is about 0. Proxy wasted parts at zone 2 are
0.15 % of visible, about 0.3 % of V2 at most. Under 2 %: no room for (b).

## 3. Simulation (TEST half = odd view ids; TUNE half reported in grid.json, not used to pick)
Proxy faults: CPU frustum and back-face list of the fresh frame against the reused anchor's list. Proxy only (see 5).

| setting | TEST hit | runs/frame | missed proxy parts (% of visible) |
|---|---|---|---|
| per view, K=1, zone 1 / 2 / 4 / 8 deg | 79.0 / 89.8 / 95.8 / 98.0 % | 0.21 / 0.10 / 0.04 / 0.02 | 0.08 / 0.15 / 0.30 / 0.61 |
| per view, layered (inner 2, outer 4 or 8, refresh 8/16/32) | 87.5 to 96.9 % | | 0.15 to 0.62 (no gain over one zone at equal missed share) |
| tour (cache kept across views), K=4, zone 2 | 96.0 % | 0.040 | 0.14 |
| tour, K=16 / 64, zone 2 | 96.7 % | 0.033 | 0.14 |
| tour, K=64, zone 4 | 98.2 % | 0.018 | 0.28 |
| adaptive zone per anchor, per view, c=2 / c=4 (zone from stored training labels) | 93.6 / 97.2 % | | 0.22 / 0.39 |
| adaptive zone, tour, K=64, c=2 | 97.4 % | | 0.20 |

Per mesh, zone 2, per view: hit 89.5 to 90.0 % on all 9 meshes; missed 0.12 to 0.17 %.

Note: the 1 deg ball edge falls on exact 0.125 deg path steps, so run counts depend on floating-point order (a
0.2 % hit difference was found and fixed by using the rule's own arithmetic).

## 4. Search cost (comparisons per frame counted in the simulation; ns per test is an ASSUMPTION of 3 ns, not timed)

| K | linear comparisons | bucket comparisons (24 cells x distance shell) | linear cost, % of T100k_1 V2 frame | bucket cost |
|---|---|---|---|---|
| 4 | 2.8 | not run | 0.1 % | |
| 16 | 14.6 | 5.2 | 0.4 % | 0.2 % |
| 64 | 58.7 | 16.1 | 1.8 % | 0.5 % |

Buckets start to matter near K = 64: linear search then costs more than 1 % of the smallest frame.

## 5. Faults
- Proxy agreement with the stored geometric flags (frustum and back-face, held views, frame 0): 77 to 92 % of
  parts (`check_proxy.json`). The proxy is a rough stand-in; fault numbers are indicative only.
- Distance changes: not in the stored paths (the path only rotates about the target).
- Fast turns (same paths at 2x speed, TEST hit): zone 2 89.8 -> 79.6 %; zone 4 95.8 -> 91.7 %; adaptive c=2 93.6 -> 87.1 %. Missed share unchanged. Faster turns cost hits, not faults, in this proxy.

## 6. Can 149's tool express this? (read of `cpp/src/nosp_x149_gpu_visibility.cpp`)
- Command line: `--zone-deg`, `--shells-per-octave`, `--slots` exist. `--slots` only applies to V3 and V4 (cell hash).
- V2 keeps ONE stored list (`haveLast`, `lastEye`). It cannot hold K anchors, layers, a refresh, adaptive zones, or buckets.
- Conclusion: multi-anchor, layers and buckets need a NEW tool in a new variant folder (called by pinned sha256).

## 7. Status and verdict
- Adaptive and fast-turn rerun: finished (sections 3 and 5). No background shell left running.
- Tour gain, whole-frame (K 1 to 16 or 64, zone 2; 0.069 fewer runs per frame x network cost per run):
  T100k about 17 % of whole, T250k about 9 %, T500k about 6 %; K=64 bucketed search costs 0.4 / 0.2 / 0.1 % of whole.
  Valid only if the camera travels between views; the held-view order is the source's id order, not a real path.
  Under the stored protocol (reset per view) K gives 0 %.
- Candidates for a new variant (each measured on TEST only, proxy faults):
  1. Tour cache, K=16, bucketed, zone 2: hit 96.7 %, missed unchanged (0.14 %). Gain about 17 / 9 / 6 % of whole
     (T100k / T250k / T500k) if the camera travels. Needs a new tool.
  2. Single anchor, zone 4 (per view, the current protocol): hit 95.8 %, runs down 0.060 per frame, about 15 / 8 / 5 %
     of whole. Missed share doubles (0.15 to 0.30 %). Tool already expresses this with `--zone-deg 4`.
  3. Adaptive zone (c=2, per anchor from stored training labels): hit 93.6 % (TEST), missed 0.22 %, runs down 0.03 per frame vs zone 2, about 6 % of whole on T100k. Weaker than zone 4 on hits; not worth a new tool on this data.
- Under 2 %: layers (no gain over one zone at equal fault). Gains above are upper bounds before any network cost check.
- Gate note: none of this is a verdict; no gate declared. Holes stay reported only.
