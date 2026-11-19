# Pre-check: idea 149 with a jumpy camera (2026-11-18)

Read-only pre-check. No flow run, no GPU tool run, no timed benchmark. All timings below come from idea 149's stored full run. Scratch scripts and JSON: `.ignore/audit/scratch_precheck_149_jumpy_camera/` (sim.py, fit2.py, sweep.py, sweep.json, fit.json, validate.json).

## 1. Can the frozen tool take arbitrary camera paths?

No. The path is fixed inside the tool (`cpp/src/nosp_x149_gpu_visibility.cpp`, `MakePath`): `frames` cameras, the pose turned about its own up axis through the target, out to `--path-amp` degrees and back (triangle wave). The tool's known arguments are `mode, mesh, max-group, poses, rows, rig, unit, out, weights, frames, path-amp, warmup, repeats, order-seed, zone-deg, shells-per-octave, slots, verify-every, verify-mod, fallback-limit, hide-threshold, audit-stride, warm-cycles, width, height, hiz-base, hiz-levels`, plus `--arm` and `--allow-battery`. There is no path file, no step size, no seed, no teleport.

Options:
- (a) Frozen tool, pinned sha256 `97aff228...`, unchanged. Only the step can be changed: a triangle wave with `--frames 64 --path-amp A` moves 2A/64 deg per frame (0.5 deg/frame needs A = 16). Teleports cannot be expressed: each view's pass starts with `Init`, which clears the caches, and the path is one continuous wave. Steps above about 4 deg/frame need amplitudes above 128 deg and stop being a sweep.
- (b) New tool: a copy of the 149 source in the new folder with a `--path-file` option (CSV view, frame, eye x y z). Teleports and constant sweeps then both work. Needs its own build and pin. The frozen 149 tool stays untouched. This is the only way to test teleports. Decision for the main session: the brief's rule asks for calls by pinned sha256, and option (b) builds a derived tool.

Caveat: the caches key on the eye position only (`ZoneKey`, `InsideBall`). A turn with the eye fixed never misses in V2 or V3, and the tool's path always orbits the target. So a pure turn in place cannot be tested with these caches. The "fast turn" here is an eye orbit about the rig.

## 2. Path definitions (exact) and hit-rate simulation

Views: the 108 held-out far cap views of each of the 9 meshes (idea 101 `cap_far_rows`, idea 95 poses), 972 views in total. Rig = target. Unit = idea 101 `unit_radius`. Up = (0,1,0).

- Sweep at s deg/frame: eye_0 = the view's eye. For k >= 1, eye_k = rig + R(up, s) (eye_{k-1} - rig), a constant turn about the up axis through the rig. The sweep keeps going (no reversal).
- Teleports every N frames: at k > 0 with k mod N = 0 the eye is replaced by rig + d x |eye_0 - rig|, with d uniform on the sphere (seeded per view and setting). N = 64 means no teleport inside a 64-frame pass.
- Cold pass = frames 0..63. Warm pass = the same 64 frames again, cache state carried over (as the tool's warm pass does).
- Cache rules: V2 = validity ball (1 deg half-angle, half a distance shell), reset at pass start. V3 = direct-mapped table of 64 slots keyed by the 2 deg cell (float32, as the tool). A miss costs one network run.
- Settings: s in {0.125, 0.5, 1, 2, 4, 8, 16}; N in {64, 16, 4, 1}. The 0.125 row is the frozen tool's own step (about 8 deg over a pass).

Validation on the frozen tool's own triangle path (same views, `validate.json`): V2 simulated 6.5-6.8 cold and 6.2-6.6 warm network runs per 64 frames; measured 6.1-7.0 and 6.0-6.5. V3 cold: within 25 % on 7 of 9 meshes (T100k_2 is 46 % high, T250k_1 33 % low). V3 warm: 0.06-0.54 simulated against 0.06-0.50 measured.

## 3. Cost model

Fit to the stored per-mesh rows (`scores.json`, 9 meshes x 3 seeds x V1, V2, V3; `fit2.py`):

frame = 1.159 x whole_us x drawn_share + runs_per_frame x (26.9 + 0.00357 x parts) + f_v, with f2 = 0.85 us and f3 = 0.83 us (V1 has no cache term).

Fit error: V1 3.9 % mean, V2 2.6 %, V3 3.1 %. Worst case 12 % (T100k_3). Stored seed 1337 check: V2 within 3 % on 7 of 9 meshes, V3 within 5 % on 7 of 9; T100k_3 about -10 % on both.

Finding: one network run costs about 27 us almost regardless of mesh size. Per part it adds only about 3.6 ns. A whole-mesh draw of a 100k tier mesh costs 11-16 us, so one network run already costs more than the whole draw.

Drawn share is held at the stored value per mesh (V2 and V3 measured shares). Under jumps this is an assumption.

## 4. Gain against the whole mesh (tier mean of 3 meshes; positive = faster than whole)

Measured on the frozen path, for reference: V2 15.8 % / 29.9 % / 44.8 % and V3 36.5 % / 37.2 % / 51.8 % (T100k / T250k / T500k, gate summary).

| jump setting (deg/frame, teleport every N frames) | T100k V2 | T100k V3 | T250k V2 | T250k V3 | T500k V2 | T500k V3 | runs/frame V2 / V3 (T100k, T250k, T500k) |
|---|---:|---:|---:|---:|---:|---:|---|
| 0.125 / N=64 (no teleport) | +30.8 % | +41.6 % | +34.0 % | +41.7 % | +44.8 % | +50.3 % | 0.07 / 0.03, 0.07 / 0.03, 0.07 / 0.03 |
| 0.5 / N=64 (no teleport) | -9.4 % | +24.1 % | +12.7 % | +33.7 % | +31.4 % | +45.2 % | 0.22 / 0.10, 0.22 / 0.08, 0.22 / 0.08 |
| 2 / N=64 (no teleport) | -145.6 % | -51.8 % | -59.4 % | -5.2 % | -14.1 % | +20.6 % | 0.74 / 0.39, 0.74 / 0.37, 0.74 / 0.37 |
| 0.125 / N=16 | +19.5 % | +28.6 % | +28.0 % | +35.6 % | +41.1 % | +46.5 % | 0.11 / 0.08, 0.11 / 0.07, 0.11 / 0.07 |
| 0.5 / N=16 | -32.7 % | +2.5 % | +0.4 % | +23.6 % | +23.6 % | +38.9 % | 0.31 / 0.18, 0.31 / 0.16, 0.31 / 0.16 |
| 0.125 / N=4 | -17.2 % | -11.5 % | +8.6 % | +16.7 % | +28.8 % | +34.5 % | 0.25 / 0.24, 0.25 / 0.21, 0.25 / 0.21 |

Other settings (all in `sweep.json`): every N = 1 setting is negative for every tier (V2 -36 % to -212 %, V3 -18 % to -162 %). Speeds of 4 deg/frame or more are negative for V2 at every N, and for V3 on every tier.

Break-even, the zero-gain point (no teleports, interpolated in speed):
- V2 at 0.36 / 0.71 / 1.44 deg/frame (T100k / T250k / T500k). V3 at 0.99 / 1.75 / 3.38 deg/frame.
- At teleports every 16 frames: V2 at 0.21 / 0.51 / 1.23 deg/frame; V3 at 0.53 / 1.13 / 2.26 deg/frame.

Break-even in network runs per frame (T = whole), per mesh:

| mesh | parts | whole us/frame | V2 break-even runs/frame | V3 break-even runs/frame |
|---|---:|---:|---:|---:|
| T100k_1 | 1464 | 12.0 | 0.162 | 0.170 |
| T100k_2 | 1902 | 15.9 | 0.145 | 0.154 |
| T100k_3 | 1372 | 10.6 | 0.231 | 0.234 |
| T250k_1 | 3315 | 29.1 | 0.313 | 0.324 |
| T250k_2 | 3284 | 27.7 | 0.338 | 0.358 |
| T250k_3 | 3177 | 27.3 | 0.287 | 0.307 |
| T500k_1 | 6318 | 59.1 | 0.621 | 0.648 |
| T500k_2 | 6889 | 62.7 | 0.525 | 0.550 |
| T500k_3 | 6308 | 52.2 | 0.597 | 0.615 |

Sample size: 972 views x 2 passes x 64 frames per setting. The simulated hit rates use the rule only. The rule matches V2 well. For V3 the tool's cold count differs from the rule by up to 46 % on one mesh; cell-level float differences are the likely cause. Estimates, not timings.

## 5. Build plan: playground/162_gpu_visibility_jumpy_camera (measurement only, no gate)

- Calls: a copy of the 149 tool source with `--path-file` (new tool, own build folder `build-variants/x162/`, own sha256 pin). Weights read-only from 149's export, pinned: `playground/_output/149_gpu_resident_visibility/full/05_export/<mesh>/seed1337_all.x149net` (T100k_1 sha256 bff7b456...). Labels, train and guard are not re-run; the guard result of 149 applies to the same weights. Arms: whole, live, V2 and V3 (seed 1337; one seed is enough for a measurement).
- Jump settings (6 points): 0.125/N=64, 0.5/N=64, 2/N=64, 0.125/N=16, 0.5/N=16, 0.125/N=4.
- Reports per setting and mesh size: gain against whole (median and spread across meshes), hit rate and network runs per frame (cold and warm), the rule's expected count as a cross-check, p50 / p95 / p99 per frame. Network cost is inside the frame time.
- Run time: 149's full timing was 5286 s at 'middle' (256-frame samples). At 'fast' (64 frames) about 44 min for 15 arms, as the owner states. 162 has 4 arms x 6 settings: about 1 h (lower bound). 3 seeds would be about 2 h. A quick run must finish first (rule 14).
- README card text: "Measurement only, no pass or fail. Network on the GPU in the compute shader, FP32, weights from idea 149. Synthetic camera paths: constant sweep plus random teleports on the 108 held-out views of each mesh. Shows how the gain of V2 and V3 against the whole mesh shrinks as the camera jumps more and turns faster."
- Catalog entry: id `162_gpu_visibility_jumpy_camera`, family culling, one line: "149's caches under jumpy cameras: how the gain against the whole mesh shrinks with jump rate and turn speed (measurement only)", parent 149.
- Todo / queue line: "162 jumpy-camera measurement: new tool with path file, quick run, then full run (about 1 h); no gate."

## 6. Not done

No flow run, no GPU or timed run. Simulated hit rates are estimates. The model holds drawn share fixed. The new tool is not built.
