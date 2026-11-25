# Plan: idea 180, two-layer inference: answer now + prefetch for the next view (variant of winners 160 / 165)

Date: 2026-11-24. Status: PLAN ONLY. Nothing built, nothing run. Gate PROPOSED, not confirmed.
Folder (to create at build time): `playground/180_two_layer_prefetch_onion/`. Outputs: `playground/_output/180_two_layer_prefetch_onion/`.
Tool: `nosp_x180_two_layer_onion`, built into `build-variants/x180/`. Parents: winners 160 and 165 (untouched).
Plain English. Every time below is an estimate until the quick run measures it.

## Goal

Layer 1 answers the frame as the winners do today. Layer 2 uses the camera's velocity to prepare the answer for the zone
the camera is heading to, off the critical path, so the frame finds it ready. Judged on whole frame time, prefetch counted.

## What exists today (checked in the repo)

- No winner prefetches. 125, 149, 160 and 165 compute on a miss only. 160: one stored answer, 2-degree zone, hit rate 87.5 %
  on its own path (163's full run). 165: 4 anchors, 4-degree zone. A miss runs the network on the GPU (about 27 microseconds).
- The idea was coded three times and never fully run:
  - 126: pose predicted 4 frames ahead from the last 3 poses; the predicted pose was within tolerance on about 0.2 % of
    frames (median error 0.45 radii against a limit of 0.05). Quick run only.
  - 158: arm `onion_pf1` prefetches the anchor reached by `p + 3 x (p - p_last)` (tool lines 788-800). Quick run INCOMPLETE.
  - 131: prefetch on a miss; rested on quick hit rates of 41 %, 4 % and 0 %.
- 163 (full run, measurement only): the gain shrinks fast with turn speed. 160's setting against the whole mesh, T100k /
  T250k / T500k: +11 % / +28 % / +39 % at 0.125 degrees per frame; -67 % / -2 % / +17 % at 0.5; -202 % / -77 % / -24 % at 2.
  Network runs per frame: 0.125, about 0.39, and 1.0.

## Why 126's predictor missed (from reading its code; step 1 confirms by replay)

1. The test path had no momentum. `split_free_paths` (free_view_core.py:331-345) draws a NEW random direction every frame
   for the 0.03-radian step. The last velocity says nothing about the next step. Extrapolating it 4 frames ahead adds
   error: about 3.5 steps off, against 2 steps for "assume the camera stays put". The predictor was worse than no predictor.
2. The tolerance asked for an exact pose: 0.05 radii. One step of 0.03 radians is larger than that as soon as the camera is
   more than 1.7 radii from the centre. Even a perfect one-frame-old pose would fail.
3. The answer was tied to one target frame (horizon 4, one slot per frame). A right answer one frame early or late was unusable.
No units fault found: both sides of the test are in unit radii (free_view_core.py:1007-1014).
The measured 0.45 radii fits cause 1 (3 to 4 steps of 0.1 to 0.15 radii).

## Design

Predict a ZONE, not a pose. An onion answer is valid anywhere in its zone, so the tolerance becomes the zone itself.

Predictor (host, CPU, a few dozen operations, estimate under 0.1 microsecond, counted in the frame):
- From the last 3 eyes in the object frame: direction on the sphere, angular velocity (axis and degrees per frame), its
  change (angular acceleration), and the log-distance velocity.
- March the arc ahead until it leaves the current zone: this gives the frames left before the edge.
- A confidence test: the last two angular velocities agree within a set share (tuned; start 25 %). After a jump or a
  reversal the test fails and layer 2 stays quiet for that frame.

Layer 2 (GPU, same network, same compute shader as layer 1):
- When the edge is at most L frames away (L tuned, 2 to 8), issue ONE network run for an anchor placed AHEAD of the edge on
  the predicted arc, so the camera crosses the whole zone and not only the half in front of a miss point.
- The result goes into a spare anchor slot (165's ring store). The frame that enters the zone finds it by the normal zone
  test: a hit, no work.
- Cap: at most one prefetch run per frame, none in a frame where layer 1 already ran the network, and an optional split of
  the run over C frames by part ranges (C tuned, 1 to 4) so the added time per frame stays under the cap.
- Second candidate (an anchor to the side the turn is bending towards): only if tuning shows a gain. One more run costs about
  20 microseconds (126's self-check: 10 at 1,372 cells, 27 at 8,192, so about 7 fixed), so it is not cheap. Default: off.
- Self-switch-off: when more than half of the last 64 prefetches were never used, layer 2 sleeps for 64 frames.

Layer 1: the winners' miss path, byte for byte. If the prefetch is missing, late or wrong, the frame behaves exactly as 160 /
165. A prefetched anchor is used inside the same zone radius as a miss anchor, so the reuse error is the same.

Two possible gains, both measured:
- Fewer network runs: an anchor centred ahead serves the full zone width. Hypothesis: up to half the runs on steady motion.
- No miss spike: the run moves from the frame that needs it to an earlier, cheaper frame (p95 / p99 frame time).
Honest limit: prefetch never removes a run that the camera truly needs. When one frame's step is wider than the zone (160 at
2 degrees per frame) every frame needs a new answer; only the spike can move, the average cannot improve.

## What is reused

By copy into the new folder:
- Winner 165's tool source and shaders (`winning_ideas/165_configurable_onion_cache/cpp/`): anchors, ring store, zone test,
  arms `whole`, `live`, `V2` (= winner 160's setting) and `onion` (165's tuned setting). These arms stay unchanged.
- Idea 163's `--path-file` reader (from `nosp_x163_gpu_visibility.cpp`), so every arm replays the same recorded path.
- Idea 158's prefetch rule (tool lines 788-800 and `onion_lowlat_core.prefetch_point`) as the arm `pf158` (reported).
- Idea 126's `extrapolate_pose` (free_view_core.py:988) as the arm `pred126` in the step-1 replay only (diagnosis).
- 165's `onion_rule.py`, `tool_replay.py`, `gate_math.py` as the base of the new rule, replay and gate files.
By call or read only (pinned sha256, never edited):
- Idea 149's 27 trained networks (9 meshes x 3 seeds) and `held_rows.txt`; the 9 tier meshes of idea 95; no retraining.
- Idea 163's `jumpy_core.py` (loaded by path) to write the fast-turn and jump paths; 126's recorded paths for the replay.
- The winners' own binaries `build-variants/x149` (160) and `x165`, for a same-as-winner count check on one mesh.

## New files (all inside `playground/180_two_layer_prefetch_onion/`)

- `README.md`, `run_all.bat`, `configs/gate.yaml` (status: PROPOSED), `configs/two_layer.json` (settings, pins)
- `scripts/run_flow.py`, `scripts/predict_rule.py` (the predictor, pure Python mirror of the tool), `scripts/two_layer_rule.py`
  (cache + prefetch simulation), `scripts/tool_replay.py`, `scripts/paths.py` (momentum paths), `scripts/gate_math.py`
- `cpp/` (the copied tool with arms `two160` and `two165`, the predictor, the prefetch slot, per-frame timer mode)
- `tests/` (predictor on known arcs, rule against tool replay, cap never exceeded, fallback equals the winner, gate maths, pins)

## Steps

1. Rule simulation, no GPU, minutes of CPU (pure Python, not a learned model): replay 126's paths, 160's path and 163's six
   settings through `pred126`, `pf158` and the new rule. Output: zone-prediction hit rate, runs per frame, wasted
   prefetches. This confirms the diagnosis and says whether the average can improve at all. Early stop lives here.
2. Copy 165's tool, rename, build; all copied self-checks pass unchanged; same-as-winner counts equal on T100k_1.
3. Add the predictor and layer 2 (slot, cap, split, switch-off). Check: tool counts equal the rule on 3 views.
4. Per-frame timer mode (one GPU timer query per frame, a separate profile pass, as 126 had) for p50 / p95 / p99.
5. Tuning on separate tuning views (165's `split_tuning_directions`): L, C, confidence share. Frozen before held-out timing.
6. Flow, tests, pins, README, integrity static, screenshots stage. Stop: runs are queued for the owner's OK.

## Paths and data sizes

- Meshes: the 9 tier meshes (T100k, T250k, T500k). Views: 149's 108 held-out views per mesh; 24 tuning views.
- Paths per view, 64 frames per pass, cold then warm: (a) 160's own path, 0.125 degrees per frame; (b) 163's six settings
  (0.125, 0.5, 2 degrees per frame; 0.125 and 0.5 with a jump every 16 frames; 0.125 with a jump every 4);
  (c) a momentum walk: the heading changes slowly (bounded angular acceleration), the realistic non-constant case;
  (d) 126's no-momentum walk, reported only as the worst case.
- Arms: `whole`, `live`, `live_b` (A/A), `V2` (160), `onion` (165), `two160`, `two165`, `pf158`.
- Rows: 9 meshes x 108 views x 9 paths x 2 passes x 64 frames, about 1.1 million frames per arm and seed.

## Training and inference: where, and time estimates

| piece | device | estimate |
|---|---|---|
| training | none (149's networks, read only) | 0 |
| predictor and zone test | CPU (host); its answer is used by the host | under 0.1 microsecond per frame, counted |
| layer 1 network (miss) | GPU compute, as the winners | about 27 microseconds per run |
| layer 2 network (prefetch) | GPU compute, same shader, between the cache test and the draw | about 27 per run, or 27 / C per frame when split |
| read-back | none in a timed path | checks only, untimed |

All layer 2 time sits inside the timed frame that issues it. A wasted prefetch is paid in full.

## Quick and full runs (not started; queued for the owner)

- Quick (`run_all.bat --quick`, about 15 min, timeout 30 min, stall watch 5 min): T100k_1, 12 views, seed 1337, paths (a)
  and 163's 0.5 setting, all arms, 5 warm-up and 20 timed rounds, screenshots. Wiring and the full-run estimate. Never a verdict.
- Full (`run_all.bat`, rough estimate 2.5 to 3.5 h from 163's projection of 1 h 45 min for 6 settings and one seed; timeout 2x
  the quick run's estimate, stall watch 10 min): 9 meshes, 108 views, all paths. Seeds 1337, 2024 and 7 on paths (a) and 0.5;
  seed 1337 alone on the rest if three seeds would pass 3 h. One 50-minute cooldown after about 2 h unless the GPU is below 47 C.
- Screenshots: every arm on 3 views per tier, at a hit frame and at the frame after a zone change; read before accepting.

## Proposed gate (PROPOSED; the owner picks one)

Common: per tier, 9 tier meshes, worst of 3 seeds per mesh, median over meshes below 1 and 95 % bootstrap upper end below 1;
every cost counted, prefetch included; A/A within 0.25 % of 1, half-width at most 0.5 %, else INCOMPLETE; RTX 3080, else
INCOMPLETE; holes reported only. Hit rate, runs per frame, wasted prefetches and p50 / p95 / p99 are always reported.

- (A) RECOMMENDED: "Faster on average than winner 160". On 160's own path AND on 163's 0.5 degrees per frame path, `two160`'s
  average whole frame time is below `V2` in the same tool; on 160's own path it is also below the whole-mesh draw. `two165`
  against 165, the 2-degree setting, the jump settings and the spike numbers are reported, not gated.
- (B) "Smoother, not slower". On the same two paths, `two160`'s p99 frame time is below `V2`'s and its average is at most
  2 % above `V2`'s.
- (C) "Beat both winners". (A), and `two165` below `onion` (165) on both paths.
- (D) "Measurement only", as idea 163: no pass or fail.

Why (A): it is the standard gate against the parent winner, with the fast-turn path where 163 found the weakness. If step 1
shows the average cannot improve, I will say so and recommend (B) before anything is timed.

## Risks

- Wrong model (source 1): no new network. The predictor is plain arithmetic; its fit to each path type is measured in step 1.
- Thin data (source 2): none trained. 163's paths are synthetic (constant turn plus jumps); the momentum walk is added for that.
- Slow format (source 3): one more dispatch per prefetch has a fixed cost (about 7 microseconds); the cap and split bound it.
- CPU inference for GPU work (source 4): none. The network stays in the compute shader; the host only decides.
- The average may not move: prefetch shifts a run, it does not remove it. The only average gain is the ahead-centred anchor.
- Timing in 64-frame pooled samples hides spikes; the per-frame timer pass may itself add overhead (reported, not gated).
- Jumps cannot be predicted. After a jump layer 2 must cost almost nothing (confidence test, switch-off).

## What would make me stop early

- Step 1: the new rule cuts network runs by less than 10 % on both 160's path and the 0.5 path. The average gate cannot
  pass; ask the owner: gate (B), measurement only, or rest.
- Step 1: zone-prediction hit rate under 80 % on constant-turn paths: a fault in the predictor, fix before any build.
- Step 3: tool counts differ from the rule beyond zone-edge rounding.
- Quick run: `two160` slower than `V2` on both paths at T100k_1 with wasted prefetches above 30 %.

## Later use on ideas 111 and 99 (note only, nothing planned here)

- 111 (instance culling): its answer (sure in / sure out / unsure per instance) is used by the CPU frustum tests, so a second
  layer there would be a CPU-side precompute for the predicted next camera cell, on a spare thread, not a GPU prefetch.
- The frustum depends on where the camera LOOKS, not only where it is. View rotation is harder to predict than position
  (126's rotation walk), so the predictor would need the view's angular velocity and a wider safety margin.
- Worth it only if 111's stored full run shows the network as a visible share of its frame; check that record first.
- 99 (live onion cache, FAIL): its miss is the heaviest of all (CPU features, inference, and an index upload), so moving it
  off the critical frame would help its spikes most.
- But 99 failed on average cost against the full mesh, and 160 replaced it on the GPU. Prefetch alone would not turn that
  verdict; it would be a new variant only after 180 passes.
- 99's paths use the same no-momentum walk as 126, so it would need the momentum paths of this plan to be a fair test.

## Build effort

About 1.5 worker days: rule simulation and predictor (half a day), tool copy with layer 2, cap, per-frame timer and checks
(half to one day), flow, tests, pins, README (half a day). Then the quick run (15 min) and, on the owner's OK, the full run
(about 2.5 to 3.5 h).
