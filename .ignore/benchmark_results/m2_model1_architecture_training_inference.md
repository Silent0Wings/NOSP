# Model 1 — Architecture, Training, and Inference (as run for the 2026-10-09 M2 measurement)

**Scope:** this document describes exactly what was built and run to produce
`m2_gate_bunny_summary.md`. It is a record of what happened, not a design
proposal — for the original design recommendation this implementation follows,
see `.ignore/Model architecture/model_architecture.md`.

**Source files:** `tools/training/nosp_train/model1_architecture.py` (network),
`tools/training/nosp_train/model1.py` (training session / losses),
`tools/training/model1_generalizer.py` (CLI), `tools/training/export_predictions.py`
(offline inference for grading), `src/neural/DynamicPartitionController.cpp`
(a *different* runtime inference path — see §4.2, not exercised this run).

---

## 1. Input

One camera pose → **7 floating-point numbers**:

| # | Field | Meaning |
|---|---|---|
| 0–2 | `p_hat.x, p_hat.y, p_hat.z` | Camera position, normalized: `(position − dataset_center) / radius`, where `center` is the mean camera position over the whole dataset and `radius` is the single largest `‖position − center‖` seen in the dataset (`dataset_preprocessor.compute_norm_stats`). |
| 3–6 | `qw, qx, qy, qz` | Camera orientation as a unit quaternion, canonicalized to `qw >= 0` (`canonicalize_quaternions`). |

This 7D vector is the *only* thing the network sees about the camera. No
field-of-view, no explicit distance scalar, no scene geometry — distance is
implicit in the magnitude of `p_hat`.

**Known weak point (see §5):** `radius` above is ONE number fit over the
*entire* dataset, including every camera-distance shell. On the multi-distance
dataset (shells at 0.4×–8× the auto-fit radius), the innermost shell's
`p_hat` vectors end up ~20× smaller in magnitude than the outermost shell's,
inside the same 3 input dimensions.

## 2. In-graph feature lift (Fourier encoding)

Before the trunk, each of the 7 input numbers `x` is expanded to
`[x, sin(2^0·π·x), cos(2^0·π·x), …, sin(2^5·π·x), cos(2^5·π·x)]`
(`PoseFourierEncoder`, 6 bands, `include_raw=True`):

```
out_dim = 7 × (1 + 2×6) = 7 × 13 = 91
```

This is a standard positional-encoding trick (same family as NeRF) so the
MLP that follows can represent high-frequency / periodic structure in the
pose that a plain MLP struggles to fit directly.

## 3. Network layout (`Model1ResMLP`)

```
pose [7] ── Fourier lift ──► [91] ── Linear(91→128) ──► [128]  (stem)
                                                           │
                              ┌────────────────────────────┘
                              │  × 4 residual blocks:
                              │    h = x + Linear(GELU(Linear(LayerNorm(x))))
                              │    (width 128 throughout)
                              ▼
                        LayerNorm [128]  (trunk_norm)
                              │
            ┌─────────┬───────┼───────┬─────────┐
            ▼         ▼               ▼         ▼
      axis_head   offset_head    depth_head  mode_head
      Linear      Linear          Linear      Linear
      (128→3)     (128→1)         (128→1)     (128→4)
            │         │               │         │
            ▼         ▼               ▼         ▼
      axis_logits  offset        depth_t    mode_logits
        [3]      = 0.1+0.8·σ(·) = 0.05+0.9·σ(·)  [4]
```

- **Trainable parameters:** ~45k (width 128, depth 4 — see `count_parameters`;
  not re-measured for this run, order-of-magnitude from the config).
- **Heads actually graded by M2:** `axis_logits` (argmax → predicted axis,
  0=X/1=Y/2=Z) and `offset` (continuous split position). `depth_t` and
  `mode_logits` belong to a view-aligned split mode this run does not use or
  grade.
- **Why a scaled sigmoid, not a raw linear output, for offset/depth:** it
  mathematically guarantees the prediction can never land on the degenerate
  ends of its range (a split exactly at the box wall, offset 0 or 1), which
  would collapse one child to nothing.

## 4. Training

### 4.1 What was run (this M2 measurement)

```
python model1_generalizer.py --config configs/model1_generalizer.yaml \
    --dataset .ignore/benchmark_results/bunny_dataset_multidist.nospds \
    --seeds 1337,2024,7 --strategy interleaved

python model1_generalizer.py --config configs/model1_cost_aware.yaml \
    --dataset .ignore/benchmark_results/bunny_dataset_multidist.nospds \
    --seeds 1337,2024,7 --strategy cap_holdout
```

Two configs, three seeds each = **6 independent training runs**, each one
training a fresh, randomly-initialized `Model1ResMLP` from scratch (no
pretraining, no shared weights between runs).

| | `model1_generalizer.yaml` (→ interleaved split) | `model1_cost_aware.yaml` (→ cap_holdout split) |
|---|---|---|
| loss | `expected_cost` | `expected_cost` |
| learning rate | 1e-3 | 1e-3 |
| weight decay | 1e-4 | 1e-4 |
| max epochs | 100 | 200 |
| early-stop patience | 20 | 30 |
| early-stop monitor | `val_loss` | `val_expected_cost_ratio` |
| batch size | 64 | 64 |

### 4.2 Data pipeline, in order

1. **Load** `bunny_dataset_multidist.nospds` (6,000 records: 6 camera-distance
   shells × 1,000 poses each, real Stanford Bunny geometry) via
   `dataset_preprocessor.read_dataset` (CRC32 + schema-version checked).
2. **Normalize** every pose to the 7D vector of §1 (`compute_norm_stats` →
   `normalize_poses`), fit once over the *entire* dataset (train+val+test
   together — a potential source of the shell-squashing problem in §5).
3. **Split** into train/val/test:
   - `interleaved`: every 5th view held out, alternating val/test → 4,800 / 600 / 600.
   - `cap_holdout`: test = every camera whose direction from the scene center
     has `y > 0.7` (a "looking from above" cone — an extrapolation test, not
     interpolation); val = an interleaved slice of what's left → 4,080 / 1,020 / 900.
4. **Label** each pose with its measured `bestAxis` / `bestT` (from the
   brute-force 153-candidate sweep already baked into the dataset) and a
   soft probability distribution over all 153 candidates (`build_soft_labels`,
   softmax of `-cost/tau`) for the `expected_cost` loss to weight against.
5. **Loss** (`expected_cost`, both configs): for each training example, take
   the model's predicted axis distribution and predicted offset, look up (by
   interpolation) what that choice would have cost on the real 153-candidate
   grid, and minimize `E[cost] / cost_of_best_candidate` — i.e. the network is
   trained directly against the deployment objective (cheap traversal), not
   against matching the label's axis/offset as a classification/regression
   target.
6. **Optimize** with Adam (lr/weight-decay above), tracking the monitor metric
   on the validation split each epoch; keep the best-epoch checkpoint; stop
   early if the monitor hasn't improved for `patience` epochs.
7. **Checkpoint + manifest**: `nosp_train.experiment.CheckpointStore` writes
   `checkpoints/best.npz` (the state dict) plus a `manifest.json` recording
   the training dataset's SHA-256 — this is the "fingerprint" that
   `export_predictions.py` / `nosp_eval` later verify against, so a prediction
   can never silently be graded against a dataset the checkpoint didn't
   actually train on.

### 4.3 What happened (measured, not assumed)

All 6 runs stopped early (23–154 epochs, well under the configured max) and
all 6 **failed their own training-time acceptance gates** (axis accuracy
> 0.90, offset MAE < 0.05) — see `m2_gate_bunny_summary.md` for the full table.
Axis accuracy landed at 0.35–0.69 instead of the ~0.95 historically seen on
single-distance data.

## 5. Inference

There are **two separate inference paths** in this codebase. Only the first
one was exercised for this M2 measurement.

### 5.1 Offline evaluation inference (what this run used)

`export_predictions.py`:

1. Re-derive the exact same 7D normalization stats from the dataset (must
   match training bit-for-bit, or the model sees distribution-shifted input).
2. Load the trained weights from `checkpoints/best.npz` into a freshly
   constructed `Model1ResMLP` (via the shared `model_from_config`, so the
   architecture is reconstructed identically, not deserialized as an object).
3. Run the test-split poses through the network **once**, in batches of 512,
   under `torch.no_grad()` (no gradient tracking — this is pure forward-pass
   inference): `axis_logits, offset, _ = model(poses)`.
4. Decode: `axis = argmax(axis_logits)`, `offset` is used as-is (already
   sigmoid-bounded).
5. Write `(viewId, axis, offset)` rows to a headerless CSV, stamped with both
   the training dataset's SHA-256 and the evaluation dataset's SHA-256 so a
   mismatch is detectable later.
6. `nosp_eval` (C++) reads that CSV plus the ground-truth dataset, looks up
   each predicted `(axis, offset)` on the real 153-candidate cost grid
   (nearest grid cell: `axis*51 + round(offset*50)`, clamped to [0,50]), and
   computes η — the actual M2 gate metric — from the real measured costs. No
   model runs inside `nosp_eval` at all; it is grading pre-computed
   predictions against ground truth, not re-inferring anything.

This path never touches a GPU, raylib, or the render loop — it's a batch
script over a static dataset, which is why it's "offline."

### 5.2 Runtime inference (NOT used this run — context only)

The live engine path (`DynamicPartitionController::Refit`) is architecturally
unrelated to §5.1 for feature encoding:

- It calls `nosp::neural::PoseTensorEncoder::Encode(camera, config_.bounds, …)`
  — a **12D or 28D** spherical-angle + Fourier feature vector, parameterized
  by a runtime `BoundingSphere`, not the 7D `[p_hat, quat]` vector trained on
  here.
- It runs through ONNX Runtime (`OnnxRuntimeBridge`), not a live PyTorch
  module, expecting an exported graph whose input tensor is named
  `"camera_pose"` with that 12D/28D shape.
- No ONNX export of the 7D-input `Model1ResMLP` exists yet, and no code path
  connects §5.1's training convention to this runtime encoder. This gap was
  investigated during the multi-distance-orbit-sampling work and explicitly
  deferred to M3 ("real-time engine integration") rather than assumed solved
  — see `plan_multi_distance_orbit_sampling.md`'s Stage 5 note.

**In short: this M2 run measures whether Model 1 CAN learn the right answer
offline. Whether a trained Model 1 can be wired into the live renderer at all
is a separate, not-yet-done piece of work (M3).**

## 6. Result

See `.ignore/benchmark_results/m2_gate_bunny_summary.md` for full numbers.
Headline: 0/6 runs pass; the model is worse than a fixed, pose-independent
split on every run; the leading suspect is the single global normalization
radius described as a known weak point in §1.
