# 160_gpu_visibility_onion_cache

**Abstract:** The V2 twin of idea 149. Idea 149 measures four ways to answer mesh-part visibility on the GPU (V1 to V4)
and judges the best of them. This idea runs the same tool, the same camera paths and the same measurements, and judges
one arm alone: V2, the network with the onion cache. Inside the validity zone of a stored answer the last visible list
is drawn again with no work; the network runs only when the camera leaves the zone. Judged per size tier against the
three live GPU culls and the plain whole-mesh draw.

**Current status:** built 2026-11-18, **not run** (no quick run, no full run, no timing). Gate DECLARED on 2026-11-18
(standard-gate authorisation and the owner's split decision). Static integrity and unit tests only.

**Parent:** `playground/149_gpu_resident_visibility/` (its plan: `.ignore/implementation/plan_gpu_resident_visibility.md`).
**Plan:** `.ignore/implementation/plan_gpu_visibility_onion_cache.md`.

## Network at run time

**The network runs on the GPU, and only when the camera leaves a zone.** Inside a stored answer's zone (2 degrees of
angle, two shells per distance doubling) the stored visible list is drawn with no network run. The network is FP32, a
compute shader in idea 149's tool, weights in a GPU buffer. Nothing is read back while timing.

Caveat (open): the zone test and the decision to run the network are on the host in idea 149's tool (its V2 branch),
outside the GPU timer query. Their CPU time is `cpu_submit_us` in `scores.json`, not in the gated number. The declared
text says every cost is inside the timed number; a PASS does not meet that until the test runs on the GPU.

## Where the tool comes from

- The tool is idea 149's build: `build-variants/x149/bin/nosp_x149_gpu_visibility.exe`. It is not copied and not built
  here. This config pins its sha256 (`tool_sha256`, the same value as 149's). The tool stage checks the pin, then runs
  the tool's self-check, and stops with a clear message if the file is missing or different.
- **A rebuild of idea 149's tool needs a re-pin here**: run `.ignore/context/tools/pin_config.py` on this config after
  checking the new binary, then re-run the tests.
- Idea 149's pure rules (`visibility_core.py`, `cpu_network_rule.py`) are imported from idea 149, not copied, and pinned
  (`imported_pins`). A change in those files also stops the run until re-pinned.
- The flow (`scripts/run_flow.py`) is a copy of idea 149's flow, stage for stage, changed only where the gate and
  outputs differ (see the plan, section 2). A fix to idea 149's stage bodies must be ported here by hand.

## Gate (DECLARED 2026-11-18)

> Per size tier (T100k, T250k, T500k), on idea 96's 9 merged meshes and the held-out far cap views: V2's whole frame time
> (decision + draw, GPU timer query) below the three live GPU culls AND below the plain whole-mesh draw; worst of 3
> seeds; median over the tier's meshes of the pooled sum over views; the upper end of the 95 % bootstrap CI below 1
> against each baseline. A/A control (live run twice) within 0.25 % of 1, half-width at most 0.5 %, else INCOMPLETE.
> Holes reported only. V1, V3, V4 reported beside it; a reported variant faster than V2 on a tier is named "not a clean
> pass". The full sentence is `GATE` in `scripts/onion_gate.py`.

## Numbers that matter for V2

- Camera path: 4 degrees out and back, 0.125 degrees per frame, 64 frames per pass; cold pass then warm pass.
- Zone: 2 degrees. The summary reports V2's hit rate per tier and path (measured from the tool's counts; expected from the
  cache rule on the recorded paths), and the same rule at 1 and 4 degrees (half and double). The sensitivity values are
  computed by the rule, not timed.
- Pre-check of idea 149 (indicative): a stored list draws in 10.3 / 24.2 / 42.6 us per frame (T100k / T250k / T500k), the
  whole mesh in 12.0 / 29.5 / 60.2 us, the live culls' frame in 43.1 / 56.5 / 78.8 us.

## Files

- `configs/gpu_visibility_onion_cache.json`: settings, the declared gate, the tool pin, 19 input pins, 2 imported pins.
- `scripts/onion_gate.py`: the gate (V2 alone), the rows for it, the faster-variant check.
- `scripts/run_flow.py`: the pipeline (source, tool, labels, train, export, guard, estimate, timing, score, summary).
- `tests/test_onion_cache.py`: gate on synthetic numbers, config and import pins, tool pin, tool self-check (when built),
  cache rule direction.
- `run_all.bat`: the entry point (integrity check first, then the flow).
- No `cpp/`: the tool is idea 149's.

## Commands (not run yet)

    playground\160_gpu_visibility_onion_cache\run_all.bat --quick    one real tier mesh (T100k_1), 108 views, 20 rounds, real training; never a verdict; writes the rates for the full estimate
    playground\160_gpu_visibility_onion_cache\run_all.bat            full run: 9 meshes, 3 seeds, 108 views each; stops if the quick run is missing

Timing setting: `fast` (64 frames per sample) first. If it passes, `middle` (256) as the confirmation (change
`frames_per_sample` in the config; this re-runs the timing).

## Tests and checks

    tools\training\.venv\Scripts\python.exe -m pytest playground\160_gpu_visibility_onion_cache\tests -q
    tools\training\.venv\Scripts\python.exe playground\_shared\integrity.py --static 160_gpu_visibility_onion_cache

## Not verified

No stage has run. Unknown until a run: whether the calibrated networks hide enough on the held views, the A/A spread
against the limits, the V2 hit rate on the real paths, the cost of the host-side zone test, and the full run time (the
estimate comes from a completed quick run only).
