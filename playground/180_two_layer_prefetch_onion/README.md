# Idea 180: two-layer inference on the onion cache (answer now + prefetch for the next zone)

**Parents:** winners 160 (GPU visibility onion cache) and 165 (configurable onion cache). Both are untouched; this idea
works on a copy of their logic.
**Family:** culling. **Status:** BUILT, NOT RUN. Step 1 (rule simulation, CPU only) is done. No quick run, no full run,
no verdict.
**Plan:** `.ignore/implementation/plan_180_two_layer_prefetch_onion.md`.
**Gate:** `configs/gate.yaml`, option A, CONFIRMED by the owner 2026-11-24.

## The idea in plain words

The winners keep the list of visible parts they computed for one camera position and reuse it while the camera stays
inside a small zone around that position. When the camera leaves the zone, that frame pays for a network run.

- Layer 1 is the winners' rule, unchanged: zone test, and the network on a miss.
- Layer 2 watches the camera's motion. When the camera is about to leave its zone, it runs the network once, ahead of
  time, for a zone placed AHEAD of the edge, and keeps the result in one spare list. The frame that changes zone finds
  its answer ready.

It predicts a zone, not a pose. Idea 126 predicted an exact pose 4 frames ahead and almost never hit it.

Two gains are possible, and both are measured:
- fewer network runs: a zone placed ahead serves almost its whole width (1.9 degrees of travel instead of 1);
- no miss spike: the run moves to an earlier frame.

## Step 1: rule simulation (done, CPU only, about 3 minutes, no GPU, no timing)

Record: `playground/_output/180_two_layer_prefetch_onion/step1_rule_sim/rule_sim.md` (and `.json`).
9 meshes, 108 held-out views each, cold pass then warm pass, 64 frames per pass. Counts only.

| path | network runs per frame, V2 (winner 160) | two160 | cut |
|---|---|---|---|
| winner 160's own path (4 degrees out and back) | 0.0976 | 0.0469 | 52 % |
| constant turn, 0.125 degrees per frame | 0.1250 | 0.0781 | 37.5 % |
| constant turn, 0.5 degrees per frame | 0.3925 | 0.2892 | 26 % |
| constant turn, 2 degrees per frame | 1.0000 | 1.0000 | 0 % |
| 0.125 degrees per frame, jump every 16 frames | 0.1170 | 0.1182 | 1 % more |
| 0.5 degrees per frame, jump every 16 frames | 0.3520 | 0.2894 | 18 % |
| 0.125 degrees per frame, jump every 4 frames | 0.2500 | 0.2500 | 0 % |
| momentum walk, 0.5 degrees per frame | 0.3438 | 0.2812 | 18 % |
| no-momentum walk (idea 126's kind) | 0.9999 | 0.9999 | 0 % |

- Prefetch runs are counted in every two160 number.
- Zone-prediction hit rate on constant turns: 100 % at 0.125 and at 0.5 degrees per frame. At 2 degrees per frame no
  prefetch can start: every frame is a miss, and layer 2 never runs in a frame where layer 1 ran.
- On winner 160's own path about half of the 52 % comes from keeping a second list: the control `V2_k2` (two lists, no
  prefetch) cuts 24.5 %. On constant turns the second list alone cuts nothing; the whole cut is the zone placed ahead.
- Idea 158's rule (`pf158`) cuts nothing or costs more on every path.
- The plan's early stops did not trigger (cut under 10 % on both gate paths; hit rate under 80 %).

Why idea 126's predictor missed, confirmed by replaying its recorded paths (16,848 frames):
- its predicted pose was within tolerance on 0.14 % of frames;
- its paths have no momentum: the mean cosine between successive steps is -0.01, so the last step says nothing about the
  next one; extrapolating was worse than assuming the camera stays put (median error 0.47 radii against 0.27);
- its tolerance (0.05 radii) was smaller than one step: a one-frame-old pose is already outside it on 100 % of frames;
- on a constant turn the same predictor is within tolerance on 100 % of frames: the fault was the test path and the
  tolerance, not the units.

## What is built

| Part | State |
|---|---|
| `scripts/predict_rule.py` | The zone predictor (pure Python floats). Idea 126's predictor and idea 158's rule are copied in for the diagnosis and the `pf158` arm. |
| `scripts/two_layer_rule.py` | The two-layer cache rule. Layer 1 is copied from idea 165's `onion_rule.py`. |
| `scripts/rule_sim.py` | Step 1. Run: `tools\training\.venv\Scripts\python.exe playground\180_two_layer_prefetch_onion\scripts\rule_sim.py` (CPU only, about 3 minutes). |
| `scripts/paths.py` | Camera paths: winner 160's own path, idea 163's settings (its `jumpy_core.py`, loaded by path), a momentum walk, idea 126's kind of walk. |
| `cpp/` | The tool, built into `build-variants/x180` (`cpp\build_tool.bat`, 0 warnings). A copy of winner 165's tool source with the arms `two`, `pf158`, `two_off`, idea 163's `--path-file` reader, `--mode frames` and `--mode shots`. New files: `x180_predict.hpp`, `x180_two_layer.hpp`, `x180_shots.*`, `x180_rule_check.cpp`. |
| `nosp_x180_rule_check.exe` | The tool's host decisions without a GPU. The tests compare it with the Python rule frame by frame. |
| `scripts/tool_replay.py` | Replays the tool's recorded eyes through the rule and compares the counts. |
| `scripts/gate_math.py` | Gate A's arithmetic (base: idea 165's). |
| `scripts/tuning.py` | Tuning views and frozen settings (copied from idea 165). |
| `scripts/run_flow.py`, `run_all.bat` | The flow: source, rule, tool, split, paths, tune, estimate, timing, profile, shots, score, summary. `--list` and `--describe-gate` work. NOT RUN. |
| `configs/two_layer.json` | Settings and pins (`pin_config.py --check`: 135 pins, 0 problems). |
| `configs/gate.yaml` | The gate, CONFIRMED by the owner 2026-11-24. |
| `tests/` | 80 tests pass (about 30 s). |

Checks done at build time (small, no timing):
- The tool's self-check passes on the RTX 3080: every copied check, plus: layer 2 off gives the onion arm's counts; every
  list a two-layer arm draws is the network's list for the anchor that serves the frame (also when a prefetch is split
  over 2 frames); on a constant turn only the first frame misses.
- `nosp_x180_rule_check` equals the Python rule on every frame of 8 paths for 11 settings (decisions, zone tests and the
  prefetch anchors to 1e-9).
- The same-as-winner check and the rule-against-tool check on 3 held views are PREPARED in the flow's `tool` stage; they
  have not been run (they need the GPU tool on real meshes).

## Layer 2's rules

- Predictor: from the last 3 eyes, the direction on the sphere, the angular velocity, its change, and the log-distance
  velocity. It marches the arc ahead until it leaves the current zone.
- Confidence: the last two steps must agree within a share (start 25 %). After a jump or a reversal layer 2 is quiet.
- Prefetch: when the edge is at most `lead` frames away, ONE network run for an anchor placed ahead of the edge. The
  edge crossing sits a `margin` (10 %) of half a zone inside the new zone.
- Cap: at most one prefetch run per frame, and none in a frame where layer 1 ran the network. A prefetch can be split
  over `split` frames by part ranges.
- Cover test: no prefetch when the first frame outside the zone is already inside a stored anchor.
- Promotion: when the spare serves a frame, it takes the slot the winners' store rule would have filled. The list it
  replaces stays usable in the spare (a "retired" anchor) until the next prefetch overwrites it.
- Switch-off: when more than half of the last 64 finished prefetches (at least 8) were never used, layer 2 sleeps for
  64 frames.
- Fallback: if a prefetch is missing, late or wrong, the frame is the winners' miss, unchanged.

## Where and when a network runs

Only idea 149's networks, read as pinned files; nothing is trained here.

| piece | device | cost |
|---|---|---|
| predictor, zone tests, cover test | CPU (host); the host uses the answer | a few dozen operations per frame; inside the timed host decision |
| layer 1 network (miss) | GPU compute shader, as the winners | about 27 microseconds per run (estimate from idea 126) |
| layer 2 network (prefetch) | GPU compute shader, the same program | the same; submitted inside the timed frame that issues it |
| read-back | none in a timed path | checks and screenshots only |

A wasted prefetch is paid in full.

## Gate (CONFIRMED by the owner 2026-11-24, option A; no verdict yet)

Per tier (T100k, T250k, T500k), on the 9 tier meshes and idea 149's held-out views, worst of 3 seeds per mesh, median
over the tier's meshes below 1 and the 95 % bootstrap upper end below 1, for each of:
- two160 against V2 on winner 160's own path;
- two160 against the whole-mesh draw on winner 160's own path;
- two160 against V2 on idea 163's 0.5 degrees per frame path.

V2 and two160 are timed in the same tool and the same run. Every cost is counted, prefetch work included.
INCOMPLETE when the A/A control (live baseline twice) is not within 0.25 % of 1 (half-width at most 0.5 %), or the
renderer is not the RTX 3080. Reported only: holes, spikes (p50, p95, p99), two165 against winner 165, the 2 degrees
per frame path, the jump settings, the walks, pf158.

Early stops kept from the plan: step 1 (done, no stop); the tool's counts against the rule (flow, `tool` stage); the
quick run (two160 slower than V2 on both gate paths with wasted prefetches above 30 %).

## Commands (owner-run; nothing below has been run)

Both runs need a quiet machine on mains power and the RTX 3080. They wait for the owner's OK.

- Quick: `playground\180_two_layer_prefetch_onion\run_all.bat --quick`
  T100k_1, 12 views, seed 1337, the two gate paths, all arms, screenshots. About 10 to 15 minutes; timeout 30 minutes;
  stall watch 5 minutes. Wiring and the full-run estimate. Never a verdict (ends INCOMPLETE by design).
- Full: `playground\180_two_layer_prefetch_onion\run_all.bat`
  Needs a completed quick run. About 3 to 3.5 hours (timing stage about 3 hours at the rate idea 165 measured; the
  estimate stage prints the real number from the tuning rounds and stops above 4.5 hours). Timeout 2 x the estimate;
  stall watch 10 minutes; one 50-minute cooldown after about 2 hours unless the GPU is below 47 C.
- Screenshots: `playground\_output\180_two_layer_prefetch_onion\<mode>\10_shots\`, listed in `screenshots.json`.
  Read them before accepting a run.

Other commands:
- Build: `playground\180_two_layer_prefetch_onion\cpp\build_tool.bat` (then re-pin: `python .ignore/context/tools/pin_config.py playground/180_two_layer_prefetch_onion/configs/two_layer.json`)
- Tests: `tools/training/.venv/Scripts/python.exe -m pytest playground/180_two_layer_prefetch_onion/tests -q`
- Static integrity: `tools/training/.venv/Scripts/python.exe playground/_shared/integrity.py --static 180_two_layer_prefetch_onion`

## What the full run times

- Gate paths (winner 160's own path, 0.5 degrees per frame): 9 meshes, 108 views, seeds 1337, 2024, 7. Arms: whole,
  live, live_b (A/A), V2, two160; pf158 with seed 1337; the onion (winner 165's setting) and two165 with seed 1337.
- Reported paths (0.125 and 2 degrees per frame, the three jump settings, the momentum walk, the no-momentum walk): the
  first mesh of each tier, 108 views, seed 1337. Arms: whole, V2, two160, pf158, onion, two165.
- Tuning: 24 tuning views per tuning mesh (never a held-out view); lead (1, 2, 4) x split (1, 2) x share (0.25, 0.5);
  frozen before any held-out timing.
- Profile: one GPU timer query per frame on the gate paths, 24 views per mesh (spikes; reported only).

## Differences from the plan

- Reported paths run on the first mesh of each tier, not on all 9 meshes. With all 9 meshes on all 9 paths the timing
  stage alone is about 6 hours at idea 165's measured rate; the plan's 2.5 to 3.5 hours could not hold. The two gate
  paths are complete (9 meshes, 3 seeds, 108 views).
- The prefetch anchor is placed from the point where the arc crosses the zone edge, not from the first frame outside
  it. The first version (from the first outside frame) missed 2 to 4 % of zone changes on paths whose frames land
  exactly on an edge.
- Retired anchors (see "Promotion") are an addition. They cost nothing and give about half of the cut on winner 160's
  own path. The simulation reports the control `V2_k2` so the two effects can be told apart. Switch: `keep_retired`.
- Switch-off: evaluated from 8 finished prefetches on, over the last 64 (the plan says "the last 64"). A view has
  128 frames and the cache is reset per view, so a rule that waits for 64 prefetches would never act.
- The confidence test also checks the log-distance velocity (with a small slack), so a camera that only moves in or
  out is predicted too.
- The second candidate (a side anchor) is not built; the plan has it off by default.
- The tool is a standalone project built into `build-variants/x180`, as ideas 149, 163, 165 and 176 do. Nothing was
  added to the root `CMakeLists.txt`.
- Two-layer arms use linear search, one layer and the per-view reset only (winner 165's tuned setting is linear).
- Float32 rounding at a zone edge can make the tool and the Python rule differ on a frame that sits exactly on the
  edge (idea 165 saw the same). The flow reports such views and fails only on a difference that the double-precision
  rule shares.

## Not done

- No quick run, no full run, no timing of any kind. Every time in this file is an estimate.
- The same-as-winner counts and the rule-against-tool counts on real meshes (prepared in the flow, not run).
- No entry in `doc/ideas/catalog.json` (shared file; left to the main session).
