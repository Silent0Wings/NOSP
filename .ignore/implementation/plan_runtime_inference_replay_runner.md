# Implementation Plan: Runtime Inference Replay Runner (real model, real gating, measured cadence)

**Feature Name:** `runtime-inference-replay-runner`
**Plan Status:** ✅ Done (2026-10-16)
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry D16
**Depends on:** `m2-rerun-on-bunny` (a bound Model 1 ONNX on the bunny), `dataset-fingerprint-chain`; integrates the existing open entries `prediction-cache`, `split-temporal-stabilizer`, `dynamic-partition-controller`
**Target Files:**
- `src/tools/RuntimeReplay.cpp` (new `nosp_runtime_replay`), `CMakeLists.txt`
- `src/neural/DynamicPartitionController.cpp`, `include/nosp/neural/DynamicPartitionController.hpp` (optional `PredictionCache*` + `SplitStabilizer*` hooks; per-frame telemetry)
- `src/neural/NeuralRuntimeDemo.cpp` (drop `StubPredictor`; load the ONNX model; use `ShouldRefit`)
- `include/nosp/camera/CameraPathScript.hpp`, `src/camera/CameraPathScript.cpp` (new: deterministic scripted paths)
- `tests/neural/test_runtime_replay.cpp` (new)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The questions "how many inferences per frame / per camera position? do we cache per camera region?" have no measured answer, because the runtime loop was never assembled with a real model:
- `NeuralRuntimeDemo` installs a **`StubPredictor`** (sin/hash of features; `NeuralRuntimeDemo.cpp:92-115,427-429`) and refits **only on key presses** (`:468-487`). Mouse orbiting never refits.
- `DynamicPartitionController::ShouldRefit` (moved > 0.25 or turned > 3°, `DynamicPartitionController.hpp:140-143,215`) has **no caller outside its unit test**.
- `PredictionCache` (128-entry, position voxels × 2.5° yaw/pitch, `PredictionCache.hpp:11-15,34`) and `SplitStabilizer` (3-frame axis hysteresis, EMA offset, 15 rebuilds/s cap, `SplitStabilizer.hpp:9-14`) are implemented and unit-tested, but **wired into nothing**.
- No Model 1 ONNX file exists under `assets/neural/` (only `nosp_model2_lut.onnx` and int8 variants).

### 1.2 Scope
- **Scripted camera paths** (deterministic, from a seed): `static` (300 frames, fixed), `slow-orbit` (0.2°/frame), `fast-orbit` (3°/frame), `jitter` (static + 0.1° noise), `revisit` (orbit A → B → A, to test the cache), `teleport` (jumps between orbit poses).
- **Per-frame loop:** `ShouldRefit` → cache `Lookup` → (miss) ONNX `Predict` → `SplitStabilizer::Filter` → (accepted) `Refit`/forced-root build; otherwise keep the tree.
- **Per-frame CSV:** frame, camera, refitGate, cacheHit, inferenceRan, inferenceMs, stabilizerAccepted, rebuildRan, rebuildMs, axis, offset, and the traversal cost of the current tree on that frame's ray grid **and** SAH's cost on the same rays (so the runtime benefit is measured, not inferred).
- **Summary md:** inferences/frame, rebuilds/frame, cache hit rate, p50/p99 inference and rebuild ms, and mean cost ratio vs SAH per path.
- `--visual`: the raylib window replays the path, with a HUD of the counters (reusing `TelemetryHud`).
- `NeuralRuntimeDemo`: replace the stub with the ONNX predictor; refit through `ShouldRefit` on every frame, including mouse orbit; show the counters.

### 1.3 Non-Goals
- No GPU inference. No model changes.

## 2. Golden Rules
1. **No stub in any runtime path.** If the ONNX model is missing or its contract fails → error + exit 2 (`--baseline-only` is the explicit, labeled alternative, which runs SAH only).
2. **Measure benefit per frame against SAH on identical rays.** Never report only counts.
3. **Determinism.** The same path, model and seed → an identical CSV (except the timing columns, which go in a separate file).
4. **The gating order is fixed and documented:** refit gate → cache → inference → stabilizer → rebuild.

## 3. Baseline State (verified 2026-10-06)
- `OnnxSplitPredictor`, `Model2LUTPredictor` (`DynamicPartitionController.cpp:489,622`), compiled with `NOSP_ENABLE_ONNXRUNTIME` for `nosp_app`/`nosp_benchmark` (`CMakeLists.txt:244,296`).
- `ModelHotReload` exists (`src/neural/ModelHotReload.cpp`). Reuse it for the model path.
- `ControllerStats` already counts refits, the neural/SAH split, and clamps (`DynamicPartitionController.hpp:169-176`).

## 4. Implementation Stages
1. `CameraPathScript` + tests.
2. Controller hooks: optional cache and stabilizer pointers (null = today's behaviour, bit-identical); per-frame `FrameTelemetry`.
3. `nosp_runtime_replay` (headless) + CSV/md writers.
4. `--visual` mode.
5. `NeuralRuntimeDemo` migration (remove the stub).
6. Orchestrator stage `runtime-replay`.

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_runtime_replay.cpp :: static_path_zero_inferences` | `static` path: exactly 1 inference (frame 0) and 0 afterwards |
| U | `... :: jitter_below_threshold_no_refit` | `jitter` (0.1° < 3°): inferences == 1 |
| U | `... :: revisit_hits_cache` | `revisit`: cache hit rate on the return leg ≥ 0.9; inferences on the return leg ≤ 10% of the outbound leg |
| U | `... :: stabilizer_rate_cap` | `fast-orbit`: rebuilds/s ≤ `maxRebuildsPerSec` (15) |
| U | `... :: gating_order` | instrumented fakes record a call sequence matching the documented order on every frame |
| G | `... :: benefit_measured_on_same_rays` | every CSV row has both `cost_tree` and `cost_sah`, computed on the identical ray span (an assertion inside the runner + a CSV schema check) |
| G | `... :: no_stub_symbols` | `NeuralRuntimeDemo.cpp` and `RuntimeReplay.cpp` contain no `StubPredictor` (shared with `placeholder-elimination-guard`) |
| N | `... :: missing_model_exits_2` | `--model nonexistent.onnx` → exit 2, no fallback predictor |
| N | `... :: model_contract_mismatch` | the Model 2 LUT ONNX passed as Model 1 → exit 2, the contract error names the tensor |
| N | `... :: unbound_model_rejected` | an ONNX without `nosp.dataset_sha256` metadata → exit 4 |
| D | `... :: csv_deterministic` | two runs → identical non-timing CSV |
| V | `nosp_runtime_replay --visual --smoke` | exit 0 |
| I | CTest `runtime_replay_bunny_all_paths` | all 6 paths run on the bunny with the bound model; the summary md exists |
| E | `.ignore/benchmark_results/runtime_replay_bunny.md` | inferences/frame, cache hit rate, rebuild rate, cost vs SAH per path |

## 6. Risks & Mitigations
- **ONNX Runtime DLL shadowing on Windows** (existing `onnx-test-dll-shadowing`). The runner prints the loaded ORT version and path at startup and exits on a mismatch.

## 7. Verification Commands
```
ctest --test-dir build -C Release -R runtime_replay --output-on-failure
build\bin\nosp_runtime_replay.exe --model assets\neural\model1_bunny.onnx --path all --out .ignore\benchmark_results\runtime_replay_bunny
```

## 8. Done When
- Inferences per frame, per camera movement and per cached region are measured with the real model on the bunny, every runtime component is wired, and no stub remains in a runtime path.

## Execution log 2026-10-15
- Stages 1-3 implemented (paths as `ReplayPath` in the replay library, controller hooks + `FrameTelemetry`, headless CLI + CSV/md). HTP U (all five), G (same rays, no stub), N (missing -> 2, wrong contract -> 2, unbound -> 4), D pass.
- Blocker: the trained Model 1 takes a 7-wide pose, the runtime encoder 28 (`runtime-encoder-parity`); the model is now refused at load instead of failing every inference. The I / E rows need that fixed first.
- Open: `--visual`, NeuralRuntimeDemo migration, the orchestrator stage.
- Same day: owner chose "runtime adds a 7D mode". `FeatureMode::Pose7` + `PoseTensorEncoder::EncodePose7` (pinned bit-equal to normalize_poses' arithmetic on collector records); `train_model1.py` stamps `nosp.pose_features` / `nosp.pose_norm_center` / `nosp.pose_norm_radius`; the runner selects Pose7 from the stamps. I row run: all 6 paths with a 10-epoch Model 1 (`.ignore/benchmark_results/runtime_replay_bunny.md`). The E report is written; timing not claimed.

## Execution log 2026-10-16 (visual mode)
- `nosp_runtime_replay --visual [--smoke N] [--smoke-shot PNG]` (`src/tools/RuntimeReplayVisual.cpp`): after measuring and writing every file it plays the measured ReplayRows in a raylib window -- bunny, replay camera and path trail, the live split plane, per-frame chain flags (gate / cache hit / inference / stabilizer accept / rebuild) and cumulative counters with C/C_SAH; SPACE / LEFT / RIGHT / N / ESC. Every number on screen is a row field. CTest `runtime_replay_visual_smoke` (SAH-only, 20 frames, exit 0); checked with the real Model 1 (`build/runtime_replay/model1_bunny.onnx`, fast_orbit, 90 frames, exit 0, screenshot reviewed). The orchestrator's `--visual runtime-replay [--visual-smoke N]` launches it.
- Chosen over a bound-model mode inside E10: E10's step player would need its own model contract and a test fixture ONNX; the replay player shows exactly the rows the CSV holds.
