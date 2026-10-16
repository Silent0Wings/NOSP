# Model Specification: Occlusion-aware near/far split predictor

| Field | Value |
|---|---|
| Feature | `occlusion-aware-near-far-split` → model sub-entry `occ-split-predictor` |
| Status | 🟡 Planned (2026-10-16) |
| Document set | [Architecture](plan_occlusion_aware_near_far_split_architecture.md) · **Model (this file)** · [Validation](plan_occlusion_aware_near_far_split_validation.md) · [Implementation plan](plan_occlusion_aware_near_far_split.md) |
| Files | `tools/training/train_occ_split.py`, `tools/training/occ_split_dataset.py`, `tools/training/export_occ_split_onnx.py`, `tools/training/tests/test_occ_split.py`, `include/nosp/neural/OcclusionSplitPredictor.hpp`, `src/neural/OcclusionSplitPredictor.cpp`, `playground/19_.../configs/model.yaml` |
| Spec refs | `architectural_solution.md` §3.3 (ResMLP, ONNX) |

---

## 1. Task

Learn, for **one mesh**, the map `f: pose ∈ ℝ⁷ → plane` whose near-only render skips the most frustum-surviving triangles while losing at most B of the covered pixels. The labels and the loss come from the exact C++ oracle ([Architecture §3](plan_occlusion_aware_near_far_split_architecture.md#3-system-decomposition)). Nothing is synthetic (rule 9).

## 2. Inputs and outputs

| | Stage A | Stage B (only after a Stage A G2 PASS) |
|---|---|---|
| Input | `pose [N,7]` (batched): position + unit quaternion, `PoseTensorEncoder` normalisation, `q_w ≥ 0`, **roll canonicalised to 0** (a depth cut does not depend on roll; FOV and aspect are fixed per dataset and are not inputs) | same, but roll is kept: a tilted normal in camera space depends on roll, so the canonicalisation is turned off and roll jitter is added to training |
| Output | `t̂ = σ(z) ∈ [0,1]`, normalised depth along forward | `t̂` plus `n̂_cam = normalize(u)` with `u_z` forced into the forward hemisphere: `n̂ = normalize([u_x, u_y, −softplus(u_z) − ε])` in camera space (forward = −z) |
| Plane | `n = −forward`, `d` from t̂ through the `CameraToFar` range | n from n̂ in the camera basis, d from t̂ along n |

## 3. Network

- Backbone: the Model 1 ResMLP block (arch §3.3). Input linear 7 → 128, 4 residual blocks (Linear-GELU-Linear, LayerNorm), head(s) 128 → 1 (A) or 128 → 1 + 3 (B).
- Parameters ≈ 135 k (A). Inference target < 0.1 ms on CPU ORT.
- No point-cloud branch (decision D2).

## 4. Loss

Each training record stores the oracle curves `S(t), P(t), J(t)` at 64 stations (`.nospocc`). `Ŝ(t̂)`, `P̂(t̂)` and `Ĵ(t̂)` are **piecewise-linear interpolations** of those curves, which makes them differentiable in t̂ and exact at the stations.

```
L_A = (1 − Ŝ(t̂))                       # skip as many front-facing survivors as possible (S = S_ff)
    + λ_P · relu(P̂(t̂) − B) / B          # hard-ish pixel budget (holes are visible)
    + λ_J · (1 − Ĵ(t̂))                  # paste's visibility objective, default λ_J = 0 (context)
    + λ_sup · |t̂ − t*|                  # anchor to the exact oracle cut
```

| Weight | Default | Reason |
|---|---|---|
| λ_P | 20 | A pixel over budget must cost more than any S gain. Swept {5, 20, 50} on the **train/val** split only. |
| λ_J | 0 | D1: J is reported, not optimised, unless an ablation is run. |
| λ_sup | 1 | Stabilises early training. Ablation with 0. |

Stage B adds the curve family per normal bin: the loss is evaluated at the nearest stored normal with linear interpolation over the 21 icosphere normals, plus `λ_n · (1 − |n̂·n*|)`.

Infeasible views (`feasible = 0`, no t with P ≤ B and S > 0) train toward t̂ = 1 (draw everything, S = 0). Their count is reported.

## 5. Data and splits

- **Prerequisite:** Phase I G1 PASS (Stage A or tilted). No dataset is generated before it.
- Source: `nosp_occ_split datagen`, 2,048 Fibonacci + repulsion views per mesh. **Required: bunny and dragon**; context: beam, plates. R from the resolution sweep, B from the frozen `gate.yaml`. The B-sensitivity smoke seed (9001) is excluded.
- Ring trajectories (4 per mesh, 1° steps, in held-out regions) for the temporal gate G2-4.
- Splits (the owner asked for region holdout, not random): **S1 `cap_holdout`** (existing, unit direction y > 0.7 held out) and **S2 azimuth wedge** (60° wedge held out). Val = 10 % random from the training region.
- Seeds: 3. One model per (mesh, split, seed) gives 18 models.
- Mixed `pose_quat_convention` is refused by the preprocessor guard.

## 6. Training

| Setting | Value |
|---|---|
| Optimiser | AdamW, lr 1e-3, wd 1e-4, cosine decay |
| Batch / epochs | 256 / 300, early stop on val L (patience 30) |
| Determinism | seeded torch/numpy, `torch.use_deterministic_algorithms(True)` |
| Output | `runs/<mesh>_<split>_s<seed>/{model.pt, metrics.json}` under `playground/_output/19_.../full/03_train/` |
| Config | `configs/model.yaml` (frozen with the gate before the full run) |

## 7. Export and runtime

- `export_occ_split_onnx.py`: opset matching the existing exporters, contract in [Architecture §4.3](plan_occlusion_aware_near_far_split_architecture.md#43-onnx-contract-nosp_occ_splitonnx). Metadata keys per `OnnxMetadata.hpp` (mesh SHA-256, split, seed, B, dataset CRC).
- Parity: ONNX equals PyTorch within 1e-5 on 1,000 poses.
- `OcclusionSplitPredictor::Predict(const CameraPoseRecord&, SplitPlane&)` uses the `OnnxRuntimeBridge` binding cache (0 allocations), fixed input/output tensors and a reused classification buffer.
- **Gate numbers come only from this deployed path**, replayed through the C++ scorer, never from PyTorch outputs.

## 7a. The model must beat a lookup

With one mesh and a camera aimed at its centre, Stage A depends on about three degrees of freedom (view direction and distance). A **kNN lookup** of the training t* (k = 1, and k = 8 inverse-distance-weighted over direction + distance) is a G2-3 baseline. If kNN reaches G2-1/G2-2 and the model does not beat it, the outcome is recorded as **"lookup sufficient, ONNX unnecessary"**. That is a useful result, not a failure to hide. A small spline over (direction, distance) is an optional extra baseline.

## 7b. Temporal behaviour

A smoothness penalty is **not** in the default loss, so G2-4 measures raw behaviour: p95 |Δt| per 1° step on ring trajectories ≤ 0.05. An ablation adds `λ_smooth · |t̂(pose) − t̂(pose + δ)|` with finite-difference neighbours, to show whether smoothing trades S for stability.

## 8. Ablations (reported, not gating)

| Ablation | Question |
|---|---|
| λ_sup = 0 | Is the curve loss alone enough? |
| λ_J = 1 | Does optimising the paste's visibility objective help or hurt S at fixed P? |
| hidden 64 / 256 | capacity against latency |
| pure regression to t* (no curve loss) | Is the budget-aware loss worth it? |

## 9. Known limits
- One model per mesh: a feasibility claim only.
- Discontinuities where the best cut flips between two planes. The [Validation](plan_occlusion_aware_near_far_split_validation.md) doc reports P on flip-region views separately.
