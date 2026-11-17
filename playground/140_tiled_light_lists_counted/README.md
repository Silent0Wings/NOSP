# Idea 140 - idea 106's learned tile light lists, with the inference counted

**Status:** implementation only (2026-11-16, owner request). Nothing here has been built, pinned, trained, timed or run. The gate is idea 106's, copied word for word, and is **the owner's to confirm** (plan section 2).

Plan: [`plan_tiled_light_lists_counted.md`](../../.ignore/implementation/plan_tiled_light_lists_counted.md).

## What it asks

Idea 106 PASSED and earned it: the learned light-list build took about 30 us against about 70 us for the exact per-tile frustum test (ratios 0.384 to 0.409). But its network ran offline in PyTorch (`scripts/run_flow.py`, `_infer` and `probs_stage`), so the timed number never held the inference. The audit (`.ignore/implementation/inference_audit_2026-11-16.md`) estimates about 8.6 M multiply-adds per view (7 -> 128 -> 128 -> 128 per tile row, 256 tiles, 128 lights): likely 0.3 to 1 ms, 5 to 13 times the exact build.

Idea 140 keeps idea 106's gate and asks: **does it survive with the inference counted?** Beside the gate, per tier, it reports the counted line "inference (or lookup) + learned build vs exact build" for three arms, each timed in the same interleaved rounds as idea 106's units.

## Gate (idea 106's, copied; the owner's to confirm)

> for every size tier of idea 95 (T100k, T250k, T500k), on each of idea 96's 9 merged meshes, each with its own synthetic light set (128 point lights in a ball of the mesh's extent around its rig centre, drawn by a fixed seed) and its own networks (one per seed, trained on that mesh's synthetic views on its own far shells), on that mesh's held-out far cap views (idea 96's cap_far_rows, from idea 95's poses), where each view moves the light ball by a seeded offset within half the mesh's extent, so the lit tiles vary across the screen, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the tiled light list build (for each of the 256 screen tiles of 64 px on the 1024 x 1024 image, the learned list: the lights with keep_prob at or above the mesh's calibrated tau tested exactly against the tile's frustum) / the same build by the exact per-tile frustum test of every light (the usual tiled light culling pass, on the same tile frusta) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the exact baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. A run is BLOCKED, never a verdict, when on any mesh and seed the learned list is the same on every held-out view, keeps or drops every pair on every view, or skips no pair on any view, or when the exact list keeps less than 0.1 % or more than 50 % of the pairs on average. A PASS is recorded unearned when a tier's constant list or distance-rule list, each calibrated the same way, is at least as fast as the learned list. The holes (lights the exact test keeps that the learned list skips), the lit tiles and the exact kept share per shell are reported only, never gated.

The gated learned list is idea 106's own networks (read from its finished run), run here by ONNX Runtime inside the tool; keep_prob >= tau is applied as logit >= logit threshold (the same list, no sigmoid). A gate on the counted ratio is a proposal for the owner (plan section 2.2), not this gate.

## The arms (reported beside the gate)

| arm | what runs per view on the timed path | fallback (share reported) |
|---|---|---|
| `fp32` / `fp16` / `int8` | idea 106's network, ONNX Runtime C++ API: fixed shape (256, 7), pre-bound input and output, ORT_ENABLE_ALL, inter-op 1, intra-op threads measured at 1, 4 and 8 and the fastest kept (logged); FP16 and INT8 copies with their thresholds re-calibrated and their holes re-measured | exact build when the view is outside the trained log-distance range |
| `table` | key (cube-map cell of the view direction x distance band, 288 entries by default) and status lookup, then the build over the entry's 32 768-bit keep mask | exact build on a miss, an empty bucket or an unsure bucket (unsure share calibrated on the per-view hole tail) |
| `small` | a much smaller network (hidden 32 by default, idea 106's recipe and labels), run by a hand-written float32 AVX2 + FMA MLP whose first layer's tile part is folded in at load | exact build outside the trained range |

Each counted unit is timed as the whole path (view inputs, inference or lookup, fallback decision, build). A profile pass after each view's gated rounds splits it into `features`, `lookup`, `infer` and `traverse` (the build), written to the shared `phases.csv` contract (`playground/_shared/phase_timing.py`) with its 5 % consistency check.

## How

- **Reuse.** Idea 106's flow is loaded by path; its finished run of the same mode is read and pinned, never re-run (scene, labels, networks, ablation thresholds and probabilities). The tool compiles idea 106's `x106_tiles.cpp` by path.
- **Build time, batched.** Calibration and the table fill run ONNX Runtime in Python over large batches (one call per chunk of up to 262 144 rows, 8 threads). INT8 is the one exception: its activations are quantised per call over the whole input, so only the deployed shape (one view of 256 rows) gives the deployed answer, and it runs one call per view.
- **Checks.** Every FP32 export must match the numpy forward of the same weights (1e-4); the tool's logits of the first views must match Python's ONNX Runtime (1e-3, FP32 and the small MLP; FP16 and INT8 reported); the tool's table keys are compared with Python's (mismatches reported).
- **Scores.** Idea 106's guard and baseline-share check, its pooled A/A control and gate; then, per tier and arm family, the counted pooled worst-seed ratio with the same joint CI, the hole share and a quality flag (holes at most idea 106's FP32 hole share + 0.5 %), the path shares and the phase split.

## Files

- `scripts/run_flow.py` - the flow (source, tool, train, export, calibrate, table, threads, time, verify, score, summary).
- `scripts/counted_core.py` - the pure parts: the gate copy, the logit threshold, the table key, bucket samples, confidence rule and file, the ONNX / MLP exports, the tool's CSV readers, the thread pick, the phase rows and the report helpers.
- `cpp/` - the tool `nosp_x140_counted_light_lists` (own target, `build-variants/x140`): `x140_infer` (view inputs, ONNX Runtime runner, native MLP), `x140_table` (key, table parser, bitmask build), the main file (threads mode, time mode, profile pass, dumps, `--self-check`) and `build_tool.bat`.
- `configs/tiled_light_lists_counted.json` - settings and pins (all empty).
- `tests/test_counted.py` - pure tests (no binary, no training).
- `run_all.bat` - the entry point.

## Open items (TODO main session)

- Build the tool with `cpp/build_tool.bat` (links `external/onnxruntime`, copies its DLLs beside the exe), then pin `tool_sha256`.
- Fill the pins: idea 106's code and config (`pins`), its run's `state_sha256` (full and quick) and `input_pins` (every file the flow reads; the source stage writes their current digests to `01_source/pins_needed.json` on its first INCOMPLETE run).
- The owner confirms the gate (copied from idea 106) or picks the counted-gate proposal (plan section 2.2).
- Add the idea to the catalog, the lineage graph (parent: idea 106) and the backlog.

## Log

- 2026-11-16, owner request: idea created to count idea 106's inference (performance-grade rework of the brief `brief_optimise.md`): ONNX Runtime in the tool with measured threads and FP16 / INT8, a direction x distance keep-mask table with an exact fallback, a small native MLP, per-phase timing and the counted line beside the copied gate. Implementation only.
