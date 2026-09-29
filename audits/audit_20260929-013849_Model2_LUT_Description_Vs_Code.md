# Audit: Model 2 Learned LUT — Description vs Code

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 4: Verdict BAD (Broken or Misaligned Implementation)** applies to the **runtime fallback** and the **shipped ONNX asset** described below.
>   - *Action*: Implementation contradicts the stated spec in the places listed. **Halt dependent work** (Model 2 deployment claims). Resolve critical items in **Prioritized Action List** immediately.
> - The offline Python pipeline (training, accuracy, size, latency) is **Case 2**: the core works, but the claims need correcting.

- **Date:** 2026-09-29 01:38:49 EDT
- **Scope:** `include/nosp/neural/PoseTensorEncoder.hpp`, `src/neural/PoseTensorEncoder.cpp`, `include/nosp/camera/PoseTensorEncoder.hpp`, `tools/training/model2_learned_lut.py`, `src/neural/DynamicPartitionController.cpp` (`ShouldRefit`, `ActivePredictor`, fallback), `include/nosp/neural/DynamicPartitionController.hpp` (Config), `src/neural/OnnxRuntimeBridge.cpp` (`RunModel2Inference`), `include/nosp/benchmark/MetricsCollector.hpp`, `playground/15_model2_learned_lut/scripts/run_flow.py`, artifacts under `playground/_output/15_model2_learned_lut/full/`, `assets/neural/nosp_model2_lut.onnx`, `assets/neural/int8/`.
- **Target/Oracle:** The user's description of Model 2 (pasted in chat): 28-feature Fourier encoding (12 base + 16 harmonics); 2-block residual trunk; heads `axis_offset[4]` and `view_depth_distance[1]` clamped to [0.05, 0.95]; file ≈ 45 KB; latency 15.33 µs; 100% axis accuracy; MAE 0.00489; runtime fallback to Model 1, then SAH, when (a) Δd > 0.25·R, (b) Δθ > 15°, or (c) C_pred / C_best > 1.20.
- **Method:** Static read of the cited files. Artifact sizes read from disk. The playground gate summary and `run_flow.py` read. The playground pipeline was **not re-run**. The C++ build was **not** linked against ONNX Runtime (configure log: "ONNX Runtime not detected ... mock fallback enabled"), so C++ inference was not executed.
- **Overall verdict:** BAD (the runtime fallback and the shipped asset contradict the description; the offline model meets its own gates)
- **Alignment score:** 71% (6 met, 5 partial, 1 missed of 12). Partial items count as 0.5: (6 + 0.5 × 5) / 12 = 70.8%.

## Summary
The Python Model 2 network matches the description: 28 inputs, a residual 2-block trunk, a softmax axis head, and a sigmoid-bounded depth head. The C++ side enforces the same [1, 28] input and two-output contract. The offline playground implements all three fallback gates with the stated numbers (0.25·R, 15°, 1.20), and its gate summary reports PASS. The problems are at runtime and in the shipped artifacts. The runtime refit gate uses an absolute 0.25 (not 0.25·R, which is roughly 2R on the bunny) and a 3° angle (not 15°). It has no 1.20 efficiency fallback and no Model 1 step before SAH. The asset in `assets/neural/` is 154 KB, not 45 KB, and its quantization report says FAIL. The 15.33 µs latency comes from Python ONNX Runtime on a dummy input, not from the C++ engine.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | 28 features = 12 base + 16 Fourier | Explicit | MET | `include/nosp/neural/PoseTensorEncoder.hpp:29`; `src/neural/PoseTensorEncoder.cpp:58-84`; `tools/training/model2_learned_lut.py:65` | Static. The harmonics are applied to direction angles θ, φ, not to the (x, y, z, yaw, pitch, fov) inputs the description lists. |
| R2 | Fourier bands sin/cos(2^k·π·p), k = 0..3 | Explicit | MET | `src/neural/PoseTensorEncoder.cpp:76-83` | Static |
| R3 | Linear stem → 2 residual blocks → heads | Explicit | MET | `tools/training/model2_learned_lut.py:112-125` (`h = h + block(h)`) | Static |
| R4 | Outputs `axis_offset[4]`, `view_depth_distance[1]` clamped to [0.05, 0.95] | Explicit | MET | `model2_learned_lut.py:118-132`; C++ contract `src/neural/OnnxRuntimeBridge.cpp:855-889` | Static |
| R5 | ONNX ≈ 45 KB | Explicit | PARTIAL | Playground artifact `playground/_output/15_model2_learned_lut/full/06_budget/nosp_model2_lut.onnx` = 46,804 B (matches). `assets/neural/nosp_model2_lut.onnx` = 154,365 B (does not). | Verified by file sizes. Which file the runtime loads is **Suspected** to be the asset. |
| R6 | Latency 15.33 µs, below 20 µs | Explicit | PARTIAL | `playground/15_model2_learned_lut/scripts/run_flow.py:188-194` (Python ORT, 1000 runs, dummy input). Stale `assets/neural/int8/quantization_report.json` records fp32 mean 21.36 µs for the older asset. | Measured in Python, not in the C++ engine. The C++ build reports ONNX Runtime not detected (mock). |
| R7 | 100% axis accuracy, MAE 0.00489 on the training trajectory | Explicit | MET | `playground/_output/15_model2_learned_lut/full/07_summary/lut_gate_summary.md` (PASS); `run_flow.py:153-154` | Static (artifact read). Measures memorization on the training trajectory, as the description intends. Not re-run. |
| R8 | Offline probe gates: Δd > 0.25·R, Δθ > 15°, ratio > 1.20 | Explicit | MET | `tools/training/model2_learned_lut.py:76-78, 486-487, 532-533` | Static. Python only. |
| R9 | Runtime spatial gate Δd > 0.25·R | Explicit | PARTIAL | `include/nosp/neural/DynamicPartitionController.hpp:142` (`maxPositionDelta = 0.25f`); `src/neural/DynamicPartitionController.cpp:123` compares absolute world distance | Units are wrong. See B1. |
| R10 | Runtime angle gate Δθ > 15° | Explicit | PARTIAL | `DynamicPartitionController.hpp:143` (`maxDirectionAngleDeg = 3.0f`) | Value differs. See M1. |
| R11 | Runtime efficiency gate C_pred / C_best > 1.20 | Explicit | MISSED | Only a metric threshold: `include/nosp/benchmark/MetricsCollector.hpp:22`. No controller call (no use outside metrics and tests). | See N1. |
| R12 | Fallback chain Model 2 → Model 1 → Binned SAH | Explicit | PARTIAL | `src/neural/DynamicPartitionController.cpp:108-113` (`ActivePredictor` returns only the selected model); SAH fallback at `cpp:262-269` | No Model 1 step. See N2. |

## Findings

### Bugs

#### B1 [High] Runtime position gate is absolute, not R-relative — `src/neural/DynamicPartitionController.cpp:123` — Static
- **What:** `ShouldRefit` compares `Length3(camera.position − lastRefit.position)` against `config_.maxPositionDelta = 0.25f` (`DynamicPartitionController.hpp:142`). The threshold is in world units, but the description and the playground define it as 0.25·R.
- **Trigger/Impact:** On the bunny, R ≈ 0.1247 (`include/nosp/render/MeshAsset.hpp:52`), so the effective threshold is ≈ 2.0·R. Refits are skipped for camera moves about eight times larger than specified. The gate is shared, so Model 1 is affected too.
- **Fix:** Normalize by the scene radius:
  ```cpp
  const float posDelta = Length3(dp) / sceneRadius_;   // same radius that feeds PoseTensorEncoder
  ```
  Keep the config in R units and rename it `maxPositionDeltaR`.

### Needs Work

#### N1 [High] No runtime efficiency-ratio fallback — `include/nosp/benchmark/MetricsCollector.hpp:22`
- **Gap:** The 1.20 threshold exists only as a metric constant. The controller never compares predicted cost with best cost, so the description's third fallback trigger does not exist at runtime.
- **Work required:** 1. Compute C_pred for the predicted root split (the evaluator already produces the costs). 2. Compare C_pred / C_best against 1.20 in `Refit`. 3. On violation, count it, fall back, and add a test in `tests/neural/test_dynamic_partition_controller.cpp`.

#### N2 [Medium] No Model 1 step in the fallback chain — `src/neural/DynamicPartitionController.cpp:108-113, 262-269`
- **Gap:** When Model 2 is out of domain, the controller drops straight to SAH. `ActivePredictor` never consults `model1_` as a fallback.
- **Work required:** 1. When the active model rejects its input, try the other model before SAH. 2. Add a counter for each step in `stats_` so the chain is observable. 3. Test the three-step order.

#### N3 [Medium] Shipped asset and quantization report are stale — `assets/neural/nosp_model2_lut.onnx`, `assets/neural/int8/quantization_report.json`
- **Gap:** The asset is 154,365 B; the 45 KB claim matches only the playground artifact. The quant report records `size_bytes_before: 6425` (a different file) and verdict FAIL (relative error 0.199% against tolerance 0). The int8 model is 5,215 B, which is smaller than the roughly 37k weights the architecture implies (about 37 KB at int8). That suggests the int8 file is not a full model. **Suspected**; confirm by loading it and counting initializers.
- **Work required:** 1. Decide which ONNX the runtime should load and point `assets/neural/` at it. 2. Re-run `quantize_onnx.py` on that file. 3. Check the int8 file's initializer count before using it.

### Out of Scope / Misaligned

#### M1 [Medium] Runtime angle gate is 3°, not 15° — `include/nosp/neural/DynamicPartitionController.hpp:143`
- **Why misaligned:** The description, the playground summary, and `run_flow.py:8` all say 15°. The runtime uses 3°.
- **Action:** FIX
- **Details:** Set `maxDirectionAngleDeg = 15.0f` if the 15° spec holds. If 3° was chosen on purpose, record that decision in the plan and change the description instead. Either way the two must match.

#### M2 Second, incompatible pose encoder — `include/nosp/camera/PoseTensorEncoder.hpp:50-54`
- **Why misaligned:** This encoder produces 6 base + 54 Fourier features (`kFourierFeatureDim = 6·(1 + 2·4) = 54`), with a different convention. Model 2 expects 28 (`include/nosp/neural/PoseTensorEncoder.hpp:29`). Two encoders with near-identical names invite the wrong one being fed to a model.
- **Action:** DELETE or FIX
- **Details:** Find callers. If none feed a model, delete it. If one does, make it the single source of truth with the 28-dim layout. **Suspected** unused; not checked in this audit.

### Good
- The 28-feature layout matches between C++ (`include/nosp/neural/PoseTensorEncoder.hpp:29`, `kPoseFeatureCount` in `src/neural/OnnxRuntimeBridge.cpp:843`) and Python (`tools/training/model2_learned_lut.py:65`).
- The two-output contract is enforced by name and shape (`src/neural/OnnxRuntimeBridge.cpp:855-889`).
- The depth head is bounded by sigmoid into [0.05, 0.95] (`tools/training/model2_learned_lut.py:130`).
- The playground runs the off-trajectory probe with the stated thresholds (`tools/training/model2_learned_lut.py:76-78`).

## Prioritized Action List
1. **B1** (High): normalize the refit position gate by R; rename the config to `maxPositionDeltaR`.
2. **N1** (High): add the runtime 1.20 efficiency fallback, with a test.
3. **M1** (Medium): decide 3° vs 15°, then make the code and the description agree.
4. **N2** (Medium): add the Model 1 step to the fallback chain, with counters and a test.
5. **N3** (Medium): choose the shipped ONNX, re-quantize it, and check the int8 file's initializers.
6. **M2** (Medium): remove or unify the second pose encoder.
7. Re-run `playground/15_model2_learned_lut/run_all.bat` after the changes. Label the 15.33 µs figure as a Python ORT measurement, not a C++ one.

## Assumptions & Limits
- The playground pipeline was **not re-run**. Its numbers come from the committed gate summary and `verdict.json`.
- C++ inference and latency were **not measured**: ONNX Runtime is not detected in this build (mock).
- Encoder feature values were checked by reading, not by a numerical comparison with `feature_encoder.py`.
- The description's "Fourier on (x, y, z, yaw, pitch, fov)" was read as "Fourier on direction angles", which is the implemented behavior.

## Resolution (2026-09-29, follow-up pass)
| ID | Status | What changed |
|----|--------|--------------|
| B1 | FIXED | `ShouldRefit` now measures camera movement in scene radii (`posDeltaR = |dp| / bounds.radius`). Config field renamed `maxPositionDeltaR` (default 0.25). Test: `TestModel1FallbackAndPositionUnits`. |
| N1 | NOT CHANGED (spec decision needed) | The 1.20 ratio needs the oracle's best cost, which the runtime never computes, so a runtime version cannot be built as specified. The header now states the gate is offline-only. Either accept that and correct the description, or give the runtime a cost source. |
| N2 | FIXED | Refit tries Model 1 after a rejected Model 2 prediction, then SAH. Counted in `model1FallbackCount`. `RunPredictor` holds the shared encode/sanitize path. Test covers the retry and the no-retry rule for Model 1. |
| N3 | FIXED (asset) / OPEN (int8) | `assets/neural/nosp_model2_lut.onnx` replaced with the validated playground artifact (46,804 B, fixed `[1, 28]` input, same two outputs). Old file is in git history. The int8 artifacts and their quantization report are still stale and FAIL; not used at runtime. |
| M1 | FIXED (default) | `maxDirectionAngleDeg` default is 15°. `InferenceRebuildModel` still sets its own 3° for its demo; that is deliberate and left alone. |
| M2 | FIXED | `include/nosp/camera/PoseTensorEncoder.hpp` and `src/camera/PoseTensorEncoder.cpp` deleted. They had no callers. Recoverable from git. |
