# Plan: idea 160, GPU visibility with the onion cache (the V2 twin of idea 149)

Folder: `playground/160_gpu_visibility_onion_cache/`. Built 2026-11-18 under the owner's split decision (multiple choice,
2026-11-18). Parent: idea 149 (`playground/149_gpu_resident_visibility/`, plan `plan_gpu_resident_visibility.md`).
Status: built, NOT RUN (no quick run, no full run, no timing). Tests and static integrity only.

## 1. What it is

The network answers which parts of a mesh are visible, as a compute shader on the GPU, with its weights in a GPU buffer.
Its answer feeds an indirect draw. Idea 149 measures four variants (V1 to V4). This idea judges one of them: V2, the
network with the onion cache. Inside the validity zone of a stored answer the last visible list is drawn again with no
network run. The network runs only when the camera leaves the zone.

The two ideas use the same tool, the same camera paths and the same measurements. They differ only in the arm the gate
judges. The owner split the single verdict of 149 (best of V1 to V4) into two ideas: 149 keeps the best-of verdict, this
idea carries the verdict on V2 alone.

## 2. Route: import for the rules, copy for the flow, the tool is not copied

- The tool: not copied, not built here. `configs/gpu_visibility_onion_cache.json` points at
  `build-variants/x149/bin/nosp_x149_gpu_visibility.exe` and pins it (`tool_sha256`, the same value 149 pins). The flow's
  tool stage checks the pin, then runs the tool's self-check. A rebuild of 149's tool needs a re-pin here.
- Pure rules: imported from idea 149 by path (`_load`, as idea 147 imports idea 101's flow): `scripts/visibility_core.py`
  and `scripts/cpu_network_rule.py`. Both are pinned in `imported_pins` and checked by the source stage, because this
  idea's own code hash does not cover them. A change in 149's files stops the run until re-pinned here.
- Flow: copied from 149's `scripts/run_flow.py`, stage for stage. The stages are bound at import to their own folder,
  config and verdict (`IDEA`, `CFG`, `PIPE`), so 149's module cannot be imported without writing 149's outputs. Changed
  only where it differs: the config name, the gate import (`onion_gate.py`), the decision (V2 alone), the V2 hit-rate
  section, the zone sensitivity, the host-side caveat. A fix to 149's stage bodies must be ported here by hand.
- Gate: new file `scripts/onion_gate.py` (pure rules, no GPU).

## 3. The gate (DECLARED on 2026-11-18, standard-gate authorisation and the owner's split decision)

Per tier (T100k, T250k, T500k), V2's whole frame time (decision + draw, GPU timer query) is below the three live GPU
culls AND below the plain whole-mesh draw; worst of 3 seeds; median over the tier's meshes of the pooled sum over views;
the upper end of the 95 % bootstrap CI (10000 resamples, seed 20261109) below 1 against each baseline. A/A control (live
run twice) within 0.25 % of 1 and half-width at most 0.5 %, else INCOMPLETE. Holes reported only. V1, V3, V4 reported
beside it; a reported variant faster than V2 on a tier is named "not a clean pass".

The text is `onion_gate.GATE`; `gate.declared = true`, `gate.gated_variant = "v2"` in the config.

Known gap, written into the summary and the README: the V2 validity test and the decision to run the network run on the
host in idea 149's tool (its frame loop, the V2 branch). They sit outside the GPU timer query. Their CPU time is
`cpu_submit_us` in `scores.json`. So the declared text ("every cost inside") is not met by the tool as it is. Fix: the
test and the network dispatch move into the GPU (an indirect dispatch decided on the device). That is an edit of idea
149's tool, not of this idea; until then a PASS is reported with this caveat.

## 4. Baselines

- Live GPU culls (frustum, back-face cone, depth pyramid per part, one indirect multi-draw, the pyramid of the frame), run
  twice (the A/A control).
- The plain whole-mesh draw (one call, hardware back-face culling).

Both on the same camera paths, timed in the same rounds, in one tool, with warm-up 5 and 20 rounds (as idea 145).

## 5. What is counted

Every arm, per view: cold pass (caches empty) and warm pass, GPU timer query per sample. Timing settings: `fast` (64
frames per sample) first; `middle` (256) as the confirmation only if `fast` passes. Per arm also: network runs per frame
(cold and warm), parts drawn, holes (reported only), CPU submit time (reported, see the gap in section 3).

## 6. Pre-check of the four failure sources

1. Model fits the data? V2 uses the same 'all' network as V1 for each network run. Its hits draw a list that is already
   computed, so the model's quality shows only in the list built at a miss. Unknown until a quick run; the guard and the
   calibrated cut of idea 149 apply unchanged.
2. Data dense and good enough? Same training data and held views as 149 (idea 96's merged meshes, held far cap views of
   ideas 101 and 95). Unknown until the quick run; the guard reports "not trained" and "hides nothing" separately.
3. Inference format fast? FP32 compute shader, weights in a GPU buffer, no ONNX Runtime. Yes by construction.
4. No CPU inference for GPU work, hand-off included? The network runs on the GPU. The hand-off is not clean: V2's validity
   test and the network decision run on the host (section 3, the gap). This is the open point of this idea.

## 7. Room to win (numbers from idea 149's recorded pre-check, `precheck/precheck.md`, indicative, GPU microseconds per frame)

| tier | live culls alone | live frame | whole mesh | V2 on a stored list (draw after culling) | room against live | against whole |
|---|---:|---:|---:|---:|---:|---:|
| T100k | 18.6 | 43.1 | 12.0 | 10.3 | 76 % | 14 % |
| T250k | 18.8 | 56.5 | 29.5 | 24.2 | 57 % | 18 % |
| T500k | 18.9 | 78.8 | 60.2 | 42.6 | 46 % | 29 % |

Reading: the stored list is faster than the live culls on every tier, and faster than the whole mesh by 14 to 29 %. The
gate also needs the miss cost: the warm and cold passes of the camera path, and the share of frames that miss. These are
measured by the flow, not known yet. The pre-check did not time V2 along a camera path.

## 8. Camera path and zone (what V2 depends on)

- Camera path: 4 degrees out and back about the target, 0.125 degrees per frame, 64 frames per pass (`path_amp_deg`,
  `frames`). Cold pass then warm pass.
- Zone (validity ball): 2 degrees of angle, two shells per distance doubling (`zone_deg`, `shells_per_octave`).
- Reported per tier: V2 hit rate per path (cold, warm), measured from the tool's counts and expected from the cache rule
  on the recorded paths; and the same rule at zone 1 and 4 degrees (`zone_sensitivity_deg`, half and double). The
  sensitivity numbers are re-computed by the rule, not timed.

## 9. Runs and time

Two full runs are needed (149's and this idea's), each with its own outputs. Their timing numbers are independent repeats
of the same measurement: a useful check, the two must agree within the A/A limits. The quick run must come first; the
estimate stage scales the full run from it and stops the full run otherwise.

Commands (not run yet):

    playground\160_gpu_visibility_onion_cache\run_all.bat --quick
    playground\160_gpu_visibility_onion_cache\run_all.bat

## 10. Tests and checks

- `tests/test_onion_cache.py`: gate on synthetic numbers (V2 passes, V2 fails on the whole-mesh median and on the CI
  upper end, a reported variant faster than V2 changes nothing but is named, a missing tier and a NaN are FAIL), config
  pins against 149 (the tool, the measurement settings, the imported files), the tool pin and the tool's self-check
  (when built), the zone-size direction of the cache rule.
- Integrity static: `playground/_shared/integrity.py --static 160_gpu_visibility_onion_cache`.
- CPU-network-work scanner: `tests/lint/test_no_cpu_network_work.py`.

## 11. Not verified

- No flow run, no timing, no GPU measurement of V2 on this idea. Every number above from 149 is indicative (pre-check).
- The host-side validity test (section 3). Until moved to the GPU, a PASS is not a clean standard pass.
- Whether the calibrated networks hide enough, and the A/A spread under the limits (both are 149's open questions too).

Correction, 2026-11-18 (main session): the caveat about host-side work no longer holds. Idea 149's tool now times the host-side validity test and decision for every arm, baselines included, and the flow gates on frame = max(GPU, host submit) + host decide (the rule of idea 145). In a probe the correction was 0.2 to 1.3 % of a frame and changed no ranking. Moving the test onto the GPU itself stays a possible next step.

## Execution log

- 2026-11-18 (tools/runq/record_verdict.py): full run PASS 3/3: pooled A/A ratio 0.9995-1.0002. Hardware record VALID. owner_decisions item 135.
