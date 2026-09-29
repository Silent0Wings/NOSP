# Winning Ideas Registry — NOSP Engine

> A curated ledger of research architectures, spatial splitting strategies, and neural pipelines that passed all mathematical verification gates, satisfied zero-allocation constraints, and demonstrated verified performance wins.

---

## Registry Index

| Idea ID | Name | Focus Area | Verdict | Primary Winning Trait |
|---|---|---|:---:|---|
| **Idea 15** | [`15_model2_learned_lut`](#idea-15--model-2-learned-lookup-table-lut) | Neural Memory & Fast Path | **PASS (5/5)** | Sub-20 µs CPU inference ($15.33\ \mu\text{s}$) with 100% discrete trajectory recall and zero dynamic allocations |
| **Idea 03** | `03_camera_frame_split_family` | Camera-Frame Splits | **PASS (6/6)** | Camera right/up/forward planes delivering $+2.76\%$ mean headroom over SAH |
| **Idea 04** | `04_free_oriented_split_family` | Free-Oriented Planes | **PASS (6/6)** | Arbitrary normal orientation delivering $+3.76\%$ mean headroom over SAH |
| **Idea 05** | `05_pca_split_family` | PCA Eigen-Splits | **PASS (6/6)** | Principal-axis-aligned splits delivering $+3.30\%$ mean headroom over SAH |
| **Idea 06** | `06_multi_level_mixed_family_labels` | Multi-Level Hierarchies | **PASS (6/6)** | Multi-level hybrid partitions delivering $+10.26\%$ mean headroom over SAH |

---

## Idea 15 — Model 2: Learned Lookup Table (LUT)

* **Playground Location:** [`playground/15_model2_learned_lut/`](file:///c:/Users/Gica/Github_Clones/NOSP-/playground/15_model2_learned_lut/)
* **Implementation Target:** [`tools/training/model2_learned_lut.py`](file:///c:/Users/Gica/Github_Clones/NOSP-/tools/training/model2_learned_lut.py)
* **Backlog Traceability:** [`.ignore/todo/todo.md`](file:///c:/Users/Gica/Github_Clones/NOSP-/.ignore/todo/todo.md) (`model2-learned-lut`)
* **Formal Gate:** LUT Memorization: axis accuracy $> 99.50\%$, offset MAE $< 0.0050$, ONNX size $< 2.00\text{ MB}$, CPU forward latency $< 0.0200\text{ ms}$ ($20\ \mu\text{s}$), and dual-factor off-trajectory fallback gating.
* **Status:** 🟢 **PASSED (5/5 Gates Cleared)** — Full run exit code `0`.

### 1. Abstract & Winning Traits

In real-time rendering scenarios with constrained or scripted camera trajectories (such as cinematic cutscenes, architectural flythroughs, racing replay rails, and orbit turntables), re-evaluating spatial subdivisions via binned SAH is CPU-intensive, while generalizer networks can suffer from interpolation inaccuracies.

Model 2 establishes a **continuous neural lookup table (Learned LUT)** parameterized by high-frequency Fourier harmonic embeddings feeding a compact residual trunk:

1. **Sub-20 Microsecond CPU Execution:**
   - Achieves **$15.33\ \mu\text{s}$ ($0.0153\text{ ms}$)** per forward query in single-threaded ONNX Runtime execution.
   - Operates with **zero heap allocations** per frame using fixed IO binding, matching the hard runtime constraints of [`OnnxRuntimeBridge.cpp`](file:///c:/Users/Gica/Github_Clones/NOSP-/src/neural/OnnxRuntimeBridge.cpp).
2. **Exact Trajectory Memorization:**
   - **$100.00\%$ split axis accuracy** ($0$ misclassifications on recorded trajectory poses).
   - **$0.00489$ continuous split offset MAE**, completely eliminating partition jitter.
3. **Cache-Resident Footprint:**
   - The compiled ONNX inference graph is only **$0.045\text{ MB}$ (45 KB)**, easily residing in CPU L2/L3 caches without cache thrashing.
4. **Autonomous Dual-Factor Fallback:**
   - Evaluates spatial proximity and traversal efficiency on every query. If the camera leaves the memorized trajectory manifold ($\Delta d > 0.25R$, $\Delta \theta > 15^\circ$, or traversal cost degrades $> 20\%$), the engine automatically routes queries to **Model 1 (Generalizer)** or **Classical Binned SAH BVH**.

### 2. Empirical Verification Evidence

Measured across the automated pipeline (`playground/15_model2_learned_lut/run_all.bat`):

| Gate Requirement | Target Constraint | Measured Result | Verdict |
|---|---:|---:|:---:|
| **Split Axis Accuracy** | $\ge 99.50\%$ | **100.00%** (0 errors) | **PASS** |
| **Split Offset MAE** | $\le 0.0050$ | **0.00489** | **PASS** |
| **Off-Trajectory Probing Fallback** | Fallback triggers on OOD | **Dual Gating Verified** | **PASS** |
| **ONNX File Size Budget** | $< 2.00\text{ MB}$ | **0.045 MB** (45 KB) | **PASS** |
| **CPU Inference Latency** | $< 0.0200\text{ ms}$ ($20\ \mu\text{s}$) | **15.33 µs** ($0.0153\text{ ms}$) | **PASS** |

### 3. Architecture & Contract Specification

```
Camera Pose (x, y, z, yaw, pitch, fov)
                   │
                   ▼
  [PoseTensorEncoder.hpp / feature_encoder.py]
  12 Base Features + 16 Fourier Harmonics (L=4)
                   │
                   ▼
      Input: float32 [batch, 28]
                   │
                   ▼
   ┌────────────────────────────────┐
   │    Model2LearnedLUT (45 KB)    │
   │  Linear(28->64) + 2 ResBlocks  │
   └───────────────┬────────────────┘
                   │
         ┌─────────┴─────────┐
         ▼                   ▼
 [axis_offset: 4]    [view_depth_distance: 1]
 ├─ Softmax Axis     └─ Squashed Sigmoid
 └─ Sigmoid Offset       in [0.05, 0.95]
```

- **Runtime Seam:** Integrates into [`DynamicPartitionController::Model2LUTPredictor`](file:///c:/Users/Gica/Github_Clones/NOSP-/src/neural/DynamicPartitionController.cpp) and [`OnnxRuntimeBridge::CreateModel2LUTBridge`](file:///c:/Users/Gica/Github_Clones/NOSP-/src/neural/OnnxRuntimeBridge.cpp).
- **Artifacts:**
  - Trained PyTorch Checkpoint: `playground/_output/15_model2_learned_lut/full/03_train_lut/model2_learned_lut.pt`
  - Validated ONNX Graph: `playground/_output/15_model2_learned_lut/full/06_budget/nosp_model2_lut.onnx`
  - Verdict File: `playground/_output/15_model2_learned_lut/full/verdict.json` (`"verdict": "PASS"`, `"exit_code": 0`)
