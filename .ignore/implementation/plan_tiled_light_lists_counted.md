# Plan: idea 106's learned tile light lists, with the inference counted (idea 140)

**Plan Status:** IMPLEMENTED 2026-11-16 (owner request), implementation only: not built, pinned, trained, timed or run. Folder: `playground/140_tiled_light_lists_counted/`. The gate in section 2 is idea 106's, copied word for word, and is the owner's to confirm. Parent: idea 106 (`plan_tiled_light_lists.md`). Backlog key: `tiled-light-lists-counted` (the main session adds it).

## 1. Why

Idea 106 PASSED, earned (pooled learned / exact build 0.3835 at T100k, 0.4030 at T250k, 0.4094 at T500k; the learned build about 30 us against the exact build about 70 us per view). Its network ran offline in PyTorch (`playground/106_tiled_light_lists/scripts/run_flow.py`, `_infer` and `probs_stage`) and its inference was never timed, so the PASS proves "the network's output makes the build faster", not "the method is faster". The inference audit (`inference_audit_2026-11-16.md`) estimates about 8.6 M multiply-adds per view (7 -> 128 -> 128 -> 128 per tile row, 256 tiles, 128 lights), likely 0.3 to 1 ms, 5 to 13 times the exact build. Idea 140 asks whether idea 106's gate survives with the inference counted, and what it takes to make it survive.

## 2. Gate

### 2.1 The gate (idea 106's, copied word for word; the owner's to confirm)

> for every size tier of idea 95 (T100k, T250k, T500k), on each of idea 96's 9 merged meshes, each with its own synthetic light set (128 point lights in a ball of the mesh's extent around its rig centre, drawn by a fixed seed) and its own networks (one per seed, trained on that mesh's synthetic views on its own far shells), on that mesh's held-out far cap views (idea 96's cap_far_rows, from idea 95's poses), where each view moves the light ball by a seeded offset within half the mesh's extent, so the lit tiles vary across the screen, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the tiled light list build (for each of the 256 screen tiles of 64 px on the 1024 x 1024 image, the learned list: the lights with keep_prob at or above the mesh's calibrated tau tested exactly against the tile's frustum) / the same build by the exact per-tile frustum test of every light (the usual tiled light culling pass, on the same tile frusta) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the exact baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. A run is BLOCKED, never a verdict, when on any mesh and seed the learned list is the same on every held-out view, keeps or drops every pair on every view, or skips no pair on any view, or when the exact list keeps less than 0.1 % or more than 50 % of the pairs on average. A PASS is recorded unearned when a tier's constant list or distance-rule list, each calibrated the same way, is at least as fast as the learned list. The holes (lights the exact test keeps that the learned list skips), the lit tiles and the exact kept share per shell are reported only, never gated.

Unchanged from idea 106: thresholds, units, seeds (1337, 2024, 7), the A/A control and its limits, the guard, the unearned rule, the budget 0.001, warm-up 5, repeats 20, 64 builds per sample, order seed 20261113. The gate's "networks" are idea 106's own networks, read from its finished run. Two readings, tagged for the owner:

- keep_prob >= tau is applied as logit >= z, with z calibrated on the logits by the same rule (largest threshold dropping at most 0.1 % of the calibration views' visible pairs). The sigmoid is monotone, so the list is the same (a test checks it against idea 106's `choose_tau`); the tool skips 32 768 exponentials per view.
- The gated learned build reads logits that the tool computes with ONNX Runtime (untimed, once per view), not idea 106's PyTorch probability files. Same weights; the verify stage checks the tool's logits against Python's ONNX Runtime.

### 2.2 Reported beside the gate, never gated; and a proposal for the owner

Per tier and arm family (`fp32`, `fp16`, `int8`, `table`, `small`): the counted ratio = pooled worst-seed sum of the counted unit's per-view time (view inputs + inference or table lookup + fallback decision + learned build) / the exact build, with the same joint whole-direction CI; "survives" = its CI upper < 1. Also the hole share and a quality flag (at most idea 106's FP32 hole share + 0.5 %), the path shares (model, table, exact), the phase split, the thread count chosen.

**Proposal (owner's choice, not applied):** a counted gate, "the same sentence with 'the CPU time per view of the tiled light list build' replaced by 'the CPU time per view of the view inputs, the inference or table lookup, the fallback decision and the tiled light list build', taking each tier's best arm family chosen on the calibration views before the held-out timing". It would need a pre-declared arm choice (calibration-view timing) to stay fair; the code already measures everything it needs (`counted_ratio_<family>_<tier>` metrics).

## 3. Design

### 3.1 Reuse (read-only)

- Idea 106's flow, loaded by path (`idea106_flow`): its core (Q106: `tile_features`, `tile_rects`, `choose_tau`, `header_problems`, `rows_problems`, `arm_stats`, `degenerate_problems`, `kept_share_problems`), and through it idea 93's pooled statistic, idea 56's draws, idea 73's CI constants, idea 95's tiers and idea 92's renderer and disk checks.
- Idea 106's finished run of the same mode (`playground/_output/106_tiled_light_lists/{full,quick}`): scene (lights, calibration / training / held-out cameras and offsets), labels (calibration, training), networks (`net_seedS.pt`), ablation thresholds and probability files. Every file read is pinned (`source_runs.<mode>.input_pins`).
- Idea 106's `x106_tiles.cpp` (frusta, `CullBaseline`, `CullLearned`, `ListHash`, ...) compiled by path into this tool; idea 97's `x97_gl_timer.cpp` and `src/tools/PowerStatusWin.cpp` as idea 106 does.

### 3.2 Inputs and engines (C++ `x140_infer`)

- Per (view, tile) 7 floats, exactly idea 106's `tile_features` (computed in double, cast to float). Only the 4 view inputs change per view; the tile columns are written once.
- `OrtNet`: ONNX Runtime C++ API, CPU, input `x` (256, 7), output `logits` (256, 128), fixed shapes, tensors over pre-allocated buffers bound once, `SetIntraOpNumThreads(T)`, `SetInterOpNumThreads(1)`, ORT_SEQUENTIAL, ORT_ENABLE_ALL, `session.intra_op.allow_spinning` 0 by default (spinning pool threads would disturb the single-thread exact units), one warm session per model built before anything is timed.
- `Mlp`: hand-written float32 MLP, AVX2 + FMA intrinsics chosen at run time by cpuid (scalar fallback, recorded). The first layer's tile part (u, v, 1 and the bias) is folded into one vector per tile at load, so a view costs 4 x H0 multiply-adds for the first layer plus the per-tile layers. Widths padded to 8.
- Networks as weights: the ONNX graph is built from the state dict directly (MatMul + Add + Relu, opset 17, no exporter), so dynamic INT8 quantisation (`quantize_dynamic`, MatMul only) covers every layer. FP16: `convert_float_to_float16(keep_io_types=True)`. A variant ONNX Runtime cannot load is recorded unavailable (not a crash); FP32 must load and match the numpy forward (1e-4).
- Thresholds: per mesh and model, `choose_logit_threshold` on the calibration views (budget 0.001); each variant has its own (the quality check is re-done per precision).
- Range rule (counted network arms): a view whose log distance about its light ball is outside the training views' range takes the exact build (path `exact`, share reported).

### 3.3 The keep-mask table (`x140_table`, `counted_core`)

- Key: cube-map cell of unit(eye - light ball centre) (idea 65's formula, `per_side` 4 -> 96 cells) x distance band (3 equal bands of the training views' log distance range): 288 entries; a miss (outside the range) is -1. The tool and Python share test vectors.
- Entry: 256 tiles x 128 lights = 32 768 bits (4 KB); the table is 288 x 4 KB = 1.2 MB per mesh and seed.
- Fill (build time, batched): idea 106's FP32 network at 27 fixed sample points per bucket (3 per axis of the face cell and of the band; no draws); per pair the max and min logit over the samples. The table's threshold z is calibrated on the calibration views it serves (max logit of their bucket vs their exact lists, budget 0.001); keep = max >= z.
- Confidence: a bucket's unsure share = the share of its kept pairs on which its samples disagree (min < z). The unsure threshold is calibrated: the largest value such that the 95th percentile of the per-view hole share over the calibration views the table would serve is at most 1 % (`hole_view_p95_max`). Status: empty (fewer than `min_views` training views in the bucket), unsure (above the threshold), confident.
- Fallback: a miss, an empty or an unsure entry takes the exact build. The shares of each path are reported per arm.

### 3.4 The timed pass (C++ tool `nosp_x140_counted_light_lists`)

- `--mode threads`: per ONNX model and thread count (1, 4, 8), 20 warm-up and 200 timed Run calls cycling the held-out views; the fastest median per model is kept by the flow (tie to fewer threads) and logged in the summary.
- `--mode time`: per held-out view, the frusta are built (untimed), every model's logits are computed once (untimed; the build units read them, the dumps record the first views), then the untimed counts (tests, kept, holes, hash, path, key) of every unit, then the gated rounds (idea 80's order rule, warm-up dropped) over:
  `full`, `full_b`, `net_seedS` (gated: build from FP32 logits), `const`, `dist` (idea 106's probability files and taus), and the counted units `cnt_fp32_seedS`, `cnt_fp16_seedS`, `cnt_int8_seedS`, `cnt_table_seedS`, `cnt_small_seedS`.
  Build units: 64 calls per sample; counted units: 8 calls per sample (`inner_counted`). Per-call median and minimum.
- Profile pass, after each view's gated rounds, on the same inputs: every counted unit 8 more calls with steady_clock stamps between phases (features, lookup, infer, traverse); mean ns per call to `PREFIX_phases_view.csv`. The flow sums these per mesh, seed, arm and event (hit = model or table path, miss = exact) into the shared `phases.csv` and checks the 5 % consistency against the gated per-call times (reported).
- Zero allocation in the timed body (pre-allocated buffers; ONNX Runtime's own arena aside).

### 3.5 Files (frozen)

- Table file: `X140`, version 1, per_side, bands, lo, hi (float64), tiles, lights, K, K status bytes, K rows of tiles x lights / 8 bytes (pair p = t x lights + l is bit p & 7 of byte p >> 3).
- MLP file: `X14M`, version 1, layer count, per layer out, in, W (out x in), b (float32).
- `PREFIX_lights.csv`: idea 106's columns plus `path,key`; header adds `picks_counted`, `profile_reps`, `allow_spinning`, `range_lo/hi`, `model_<id>=ort:T|mlp:avx2`.
- `PREFIX_threads.csv`: `model,threads,median_ns,min_ns,calls`. `PREFIX_phases_view.csv`: `view,arm,path,reps,features_ns,lookup_ns,infer_ns,traverse_ns,total_ns`. `PREFIX_dump_<model>.bin`: float32 (D, 256, 128).

### 3.6 The flow

`source` (pins; idea 106's run read) -> `tool` (pin, self-check) -> `train` (small networks, torch CPU, idea 106's recipe and labels) -> `export` (ONNX FP32 / FP16 / INT8, small ONNX + MLP) -> `calibrate` (logit thresholds; the trained range) -> `table` (fill, threshold, unsure rule, status, file) -> `threads` (tool) -> `time` (tool) -> `verify` (logits and keys vs Python) -> `score` (idea 106's guard, A/A, gate; counted ratios, shares, phases.csv) -> `summary` (GateSpec decide; counted section).

## 4. Before a run (main session)

1. Build: `playground/140_tiled_light_lists_counted/cpp/build_tool.bat` (needs `build/_deps/raylib-build/raylib/raylib.lib` and `external/onnxruntime/lib/onnxruntime.lib`; copies the ORT DLLs beside the exe). Run `--self-check`.
2. Pins: `tool_sha256`; `pins` (idea 106's code, config and tile sources); `source_runs.full/quick.state_sha256`; `source_runs.*.input_pins` (a first `run_all.bat --quick` stops INCOMPLETE at `source` and writes every needed digest to `01_source/pins_needed.json`).
3. Owner: confirm the copied gate, or choose the counted-gate proposal (2.2). Catalog entry, lineage (parent 106), backlog.
4. A quick run first (wiring), then the full run.

## 5. Limits

- The baseline is a CPU stand-in for GPU tiled light culling; the GPU pass is not timed.
- A counted sample repeats one view's path 8 times; a real frame calls it once, so caches are warmer here.
- ONNX Runtime above 1 thread uses more cores than the single-thread exact build (the count is reported).
- The tool is synchronous, so "late" answers do not occur; the fallback covers out-of-range, empty and unsure views.
- FP16 on an x86 CPU may be unsupported or slower in ONNX Runtime; it is recorded as such.

## 6. Cost estimate (full run, this laptop)

- train: 27 small networks (hidden 32) on 262 144 rows x 20 epochs, about 3 to 6 min.
- export, calibrate: about 2 min (INT8 calibration 256 calls per model).
- table: 27 fills of 288 x 27 x 256 = 2.0 M rows through the FP32 network (about 6.7e10 multiply-adds each), about 5 to 15 min.
- threads: 9 meshes x 9 models x 3 counts x 220 calls x up to 1 ms, about 1 min.
- time: per view and round about 7 build units x 64 x 60 us (27 ms) + 15 counted units x 8 x 0.05 to 1 ms (up to 60 ms); x 25 rounds x 108 views x 9 meshes, about 30 to 60 min, plus the profile pass (under 5 %).
- Total about 1 to 1.5 h of CPU, no GPU memory beyond the hidden window. The thermal cooldown rule applies.

## 7. Expected effect on the counted ratio (estimate, to be measured)

- `fp32` (idea 106's network in ONNX Runtime): 8.6 M multiply-adds per view; single-thread MLAS at roughly 40 to 80 GFLOP/s gives 0.2 to 0.45 ms, plus about 30 us of build: counted ratio about 3 to 7. Threads (4 to 8) may halve the Run time at most for a 256-row batch. Expected: fails.
- `int8`: dynamic quantisation roughly halves the MatMul time on AVX2 (VNNI absent on Zen 3): about 1.5 to 3.5. Expected: fails. `fp16`: likely unsupported or slower on this CPU.
- `table`: lookup under 1 us; the bucket keep mask (max over 27 samples) tests more pairs than the per-view network (perhaps 15 to 25 % of the 32 768 against 11 %), so the build is about 35 to 55 us, plus the exact share of misses, empty and unsure buckets: about 0.5 to 0.9. Expected: survives if the fallback share stays under about 30 %.
- `small` (7 -> 32 -> 128): 1.1 M multiply-adds per view, about 15 to 40 us with AVX2 FMA, plus a build that tests more pairs than idea 106's network: about 0.7 to 1.2. Borderline; its quality flag decides whether a pass would count.

## 8. Execution log

2026-11-16, owner request: idea 140 created (implementation only; no build, no run, no training). The brief asked for a performance-grade rework that counts idea 106's inference: ONNX Runtime C++ API in the tool with measured and recorded threads (1, 4, 8), ORT_ENABLE_ALL, fixed shapes, pre-bound I/O and a warm session; FP16 and INT8 copies with the thresholds re-calibrated and holes re-measured; a build-time direction x distance keep-mask table (32 768 bits per entry) with O(1) lookup and the exact build as the fallback for a miss, an empty or an unsure bucket (unsure threshold calibrated on the per-view hole tail), with the path shares; a small native AVX2 MLP; per-phase timing into the shared phases.csv; batched build-time inference; idea 106's gate copied unchanged (the owner's to confirm) and a counted-gate proposal (2.2). Pure tests in `tests/test_counted.py`; the tool's `--self-check` covers the new parsers, the key vectors, the table parser, the bitmask build, the counted table and network paths and their fallbacks, and the AVX2 and scalar MLP against a plain forward.
- 2026-11-17 (tools/runq/record_verdict.py): full run PASS 3/3: median_ratio_vs_full 0.3860 at T100k, 0.3986 at T250k, 0.4026 at T500k; ci_upper_vs_full 0.3869 at T100k, 0.3998 at T250k, 0.4038 at T500k; pooled A/A ratio 0.9997-1.0002, half-width 0.0005561-0.0007402. Hardware record VALID. owner_decisions item 95.
