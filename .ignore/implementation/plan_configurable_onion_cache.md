# Plan: configurable onion cache (idea 165), 2026-11-18

Status: build in progress. Folder `playground/165_configurable_onion_cache/`. Parent: winner 160 (V2 of idea 149's tool). Family: culling. Not a root: it names 160 in its one-line description.

## What it is
A configurable version of winner 160's one-anchor cache. Settings: K stored anchors (ring or LRU store of GPU lists), zone in degrees and distance shells, an optional outer layer (the same list, a refresh age), search linear or bucketed (cube-map cell x distance shell, one hop of neighbours), and protocol per-view reset (as 160) or tour (cache kept across views, seeded order, a short connecting path). All on the GPU side as 149 does it; the host decision time is counted in the frame.

## Gate (PROPOSED, standard gate; the owner confirms)
Standard gate of owner_decisions 138 and 140 and PLAYGROUND_RULES section 16. Per tier (T100k, T250k, T500k), idea 96's 9 merged meshes, held-out views of idea 149, worst of 3 seeds, the tuned onion's whole frame time below winner 160's V2 setting (same tool, same protocol) AND below the whole-mesh draw; median over meshes below 1 and the upper end of the 95 % bootstrap (10000 resamples, seed 20261109) below 1 against each. A/A control and RTX 3080 check: INCOMPLETE when they fail. Holes: reported only. The gated unit is the per-view-reset protocol; the tour protocol is reported beside it as a new result with no earlier baseline record.

## Baselines
1. Winner 160's V2 setting (K=1, zone 2, linear, per view), run in the same tool and protocol. The strongest baseline.
2. The plain whole-mesh draw.
Reported arms: the other grid points (K 1/4/16/64, zone 1/2/4, linear/bucketed), and a two-layer arm (inner 2, outer 4, refresh 16 frames).

## What is counted (inside every timed frame)
Network runs (GPU compute, on a cache miss only), lookup and bucket search, the cache upkeep (store, eviction), the hand-off to the GPU, the draw. Frame = max(GPU timer, host submit) + host decision, as idea 149 / 145.

## Tuning
- Tuning views: 24 uniform random unit directions from the rig, seed 165, each at least 5 degrees from every held-out direction (`split_tuning_directions`). Tuning reads views through `HeldOutGuard`.
- Grid: K {1, 4, 16, 64} x zone {1, 2, 4} x search {linear, bucketed}, per protocol (24 points each).
- Target: whole frame time, every cost counted. One setting per protocol is chosen and frozen (sha256) before any held-out timing.
- Quick mode: 2 grid points, one real mesh (T100k_1), real timing.

## Pre-check of the four failure sources
1. Model fits the data? The network is 149's (pinned, read only). No new model is trained here.
2. Data dense and good enough? Held views and training data are 149's (1024 training poses; 108 held views per mesh). The cache's fault (reused lists that differ from a fresh answer) is reported only.
3. Inference format fast? Same network format as 149 (about 27 to 32 microseconds per run, measured there). The cache adds only host comparisons (about 0.1 to 1.8 % of the smallest frame at K=64 linear, pre-check, assumed 3 ns per test).
4. No CPU inference for GPU work? The network runs on the GPU in the planned tool. The host does only the zone test and bucket lookup, and that cost is counted.

## Room to win (numbers from the pre-check and 160's record)
- Winner 160's V2 warm frame: 9.5 us at T100k_1 (stored); network runs 0.097 per frame; 14 to 46 % of V2's frame is network.
- Tour cache, K=16, zone 2, bucketed: upper bound about 17 % / 9 % / 6 % of the whole frame (T100k / T250k / T500k), valid only if the camera travels between views; under per-view reset extra anchors give 0 %.
- Single anchor, zone 4, per view: about 15 % / 8 % / 5 % of whole; wrongly reused parts double (0.15 to 0.30 % of visible; reported only).
- Layers and adaptive zones: under 2 % over one zone at equal fault. Not gated; the two-layer arm is reported only.
Sample sizes: 9 meshes x 108 views x 3 seeds x 20 rounds (160's record); pre-check simulation on 9 meshes, TEST half of views.

## Not done yet (as of this plan)
Tool (cpp/), same-as-149 selfcheck, flow (run_flow.py, run_all.bat), frozen tuning file, quick run, estimate, full run. Integrity static check: see the idea README.

## Execution log

- 2026-11-19 (tools/runq/record_verdict.py): full run PASS 3/3: numbers unknown. Hardware record INVALID: measured under foreign load (load samples #26 over the 8 % limit (8.5 %, during stage timing); worst sample during #26 8.5 % at 2026-11-19T07:28:00Z: OneDrive.Sync.Service 130.4 % of a core, OVRServer_x64 1.6 % of a core, claude 1.6 % of a core). owner_decisions item 144.
