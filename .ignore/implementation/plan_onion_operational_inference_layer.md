# Implementation Plan: Onion Operational Inference Layer (v2 Operational Engine)

**Feature Name:** `onion-operational-inference-layer`  
**Plan Status:** 🔵 In Progress  
**Backlog Entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, Section D; mirrored in `.ignore/todo/todo_raylib_integration.md` and `.ignore/todo/todo_spatial_splitting.md`  
**Depends On:**  
- `plane-validity-radius-heatmap` (base retention probe, gain retention $\rho \ge 0.97$, `.nospvrm` map structure)  
- `runtime-inference-replay-runner` (camera path scripts, replay harness)  
- `OnnxRuntimeBridge` & `DynamicPartitionController` (inference execution, plane update dispatch)  
**Calibrates & Replaces:** `pose-delta-hysteresis`, `split-temporal-stabilizer`, simple scalar `RadiusMapGate`  
**Target Files:**  
- `include/nosp/neural/OperationalInferenceLayer.hpp`, `src/neural/OperationalInferenceLayer.cpp` (operational runtime orchestrator)  
- `include/nosp/neural/AnisotropicRadiusMap.hpp`, `src/neural/AnisotropicRadiusMap.cpp` (directional radii, conformal quantiles, Lipschitz interpolation)  
- `include/nosp/neural/SpeculativeInferenceQueue.hpp`, `src/neural/SpeculativeInferenceQueue.cpp` (asynchronous, zero-alloc worker queue with pose anticipation)  
- `include/nosp/spatial/TieredRefitEngine.hpp`, `src/spatial/TieredRefitEngine.cpp` (Tier 1 fast local plane refit with 60% recovery gate)  
- `src/tools/OperationalLayerBenchmark.cpp` (new executable `nosp_operational_benchmark` for Phase 0)  
- `tools/dashboard/onion_dashboard.html` (enhanced: path replay trace, directional radar visualizer, noise-floor confidence overlay, map diff)  
- `tests/neural/test_operational_inference_layer.cpp`, `tests/neural/test_anisotropic_radius_map.cpp` (GoogleTest suites)  
- `tools/training/evaluate_operational_gate.py` (offline path metrics, Pareto knee analysis, pinball loss evaluation)  
- `CMakeLists.txt`

---

## 1. Executive Summary & Philosophy

The initial "Onion Solution" ([`plane-validity-radius-heatmap`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_plane_validity_radius_heatmap.md)) proved that spatial partition planes remain near-optimal ($\rho \ge 0.97$) over substantial camera neighborhoods on concentric spherical orbit shells.

However, the baseline implementation is a **passive offline diagnostic tool** using a single scalar radius per anchor, synchronous main-thread gating, and isotropic thresholds.

This plan matures the Onion Solution into an **Operational Inference Layer** governed by five design axioms:
1. **Phase 0 First:** Establish a ground-truth path-replay benchmark *before* modifying the gate, so every subsequent optimization has a concrete number to beat.
2. **Conservative Rigor:** Replace empirical minimums with 5th-percentile conformal quantile bounds and a continuous Lipschitz lower envelope, guaranteeing $\rho \ge 0.97$ with $\ge 95\%$ confidence.
3. **Zero Main-Thread Stall:** Predict boundary departure time ($t_{\text{exit}}$) from camera velocity and forward-extrapolate poses to background threads, performing double-buffered plane swaps at frame boundaries.
4. **Tiered Execution:** Execute a 3-tier cascade (Hold $\rightarrow$ Local Refit $\rightarrow$ Full Neural Inference) guarded by switching hysteresis penalties and empirical recovery thresholds.
5. **Non-Destructive Self-Correction:** Self-heal against occlusion drift using an in-memory overlay array with temporal decay and suggested rebake exports.

```
                                  [ Camera Frame Update ]
                                             │
                       Object-Space Pose & Velocity (p_obj, v_obj)
                                             │
                       ┌─────────────────────┴─────────────────────┐
                       ▼                                           ▼
             [ Active Zone Check ]                     [ Velocity Extrapolation ]
         Anisotropic Map r*(θ, φ, d)                   Projected outward speed -> t_exit
                       │                                           │
         ┌─────────────┴─────────────┐                 ┌───────────┴───────────┐
      Inside r*                  Outside r*       t_exit > 1.5 * t_infer    t_exit <= 1.5 * t_infer
         │                           │                 │                       │
      Tier 0                      Tier 2            Normal Hold           PREFETCH ASYNC
    HOLD PLANE               FULL INFERENCE                         (Worker infers at p + v*t)
    (0 alloc, 0 µs)          (ONNX worker)                               (Zero Main Stall)
                                     ▲
                       ┌─────────────┴─────────────┐
                    Marginal Decay (0.85 <= ρ < 0.97)
                                     ▼
                                  Tier 1
                             CHEAP LOCAL REFIT
                          (1D Golden-Section/SAH)
                       (Active only if recovery >= 60%)
```

---

## 2. Gaps & Mathematical Remediation

### 2.1 Anisotropy: Directional Radii ($r^*(\mathbf{d})$)
* **Gap:** A scalar $(r^*, \beta^*)$ enforces a spherical bound constrained by the *worst-case* direction, prematurely forcing re-inference when moving along an ultra-stable trajectory.
* **Remediation:**
  - Per anchor, store $N = 16$ direction bins mapped via an octahedral projection on $S^2$ ($4 \times 4$ texels).
  - The displacement vector $\boldsymbol{\delta} = \mathbf{p}_{\text{cam}} - \mathbf{p}_{\text{anchor}}$ is projected onto the octahedral grid to retrieve the bin index $b(\boldsymbol{\delta})$.
  - Quantize $r^*$ to `uint8_t` on a log scale:
    $$r = r_{\min} \cdot \left(\frac{r_{\max}}{r_{\min}}\right)^{\frac{q}{255}}$$
  - Storage footprint: 16 bytes (directional $r^*$) + 1–2 bytes ($\beta^*$) = **18 bytes per anchor**. A dense map of 10,000 anchors occupies **$< 200\,\text{KB}$** (fits entirely in L2/L3 CPU cache).

### 2.2 Statistical Guarantee: Conformal & Quantile Calibration
* **Gap:** Relying on the absolute minimum over probed points leaves the gate vulnerable to probe sparsity and unmodeled outliers.
* **Remediation:**
  - Sample $K$ probes per (anchor, direction bin, radius step) with sub-pixel jittered ray grids.
  - Define $r^*_{\text{dir}}$ as the largest radius at which the **5th-percentile** $\rho$ satisfies $q_{0.05}(\rho) \ge 0.97$.
  - Split-Conformal Calibration: Hold out $20\%$ of neighborhood probes and verify the empirical violation rate is $\le 5\%$. If not, apply calibration shrinkage factor $\gamma_{\text{conf}}$ until the bound holds.
  - Guarantees **$\rho \ge 0.97$ with $\ge 95\%$ confidence**.

### 2.3 Conservative Interpolation: Lipschitz Lower Envelope
* **Gap:** Nearest-neighbor snapping causes severe boundary chatter when stepping from a stable anchor into a fragile neighbor.
* **Remediation:**
  - Interpolate using a conservative Lipschitz lower envelope over the $k = 4\dots 8$ nearest anchors:
    ```cpp
    float RadiusAt(const Pose& x) const {
        float r = FLT_MAX;
        for (int i : KNearest(x, k)) {
            float d = Dist(x, anchor[i]); // object-space metric
            r = std::min(r, anchor[i].rStar[bin(x, i)] - L * d);
        }
        return std::max(r, 0.0f); // <= 0 forces inference
    }
    ```
  - Estimate the Lipschitz constant $L$ offline across adjacent anchor pairs:
    $$L = \text{Percentile}_{95}\left( \frac{|r^*_i - r^*_j|}{\|\mathbf{a}_i - \mathbf{a}_j\|} \right)$$
  - Subtracting $L \cdot d$ guarantees the continuous field **never overstates stability between anchors**.

### 2.4 Pose & Header Hygiene
* **Object-Space Keying:**
  $$\mathbf{p}_{\text{obj}} = M_{\text{obj}}^{-1} \cdot \mathbf{p}_{\text{cam}}, \quad \mathbf{d}_{\text{obj}} = \text{normalize}\left((M_{\text{obj}}^{-1})_0 \cdot \mathbf{d}_{\text{cam}}\right)$$
  Normalized by model bounding radius $R_0$ so instanced objects share identical `.nospvrm` maps.
* **Workload & Ray Header Hash:**
  Embed a 64-bit fingerprint: format version, mesh SHA256, ray distribution hash (primary/secondary), SAH parameters, $\rho$ threshold, quantile, and calibration violation rate.
  *On hash mismatch, fall back gracefully to adaptive fixed thresholds and log a diagnostic warning.*

---

## 3. Operational Runtime Engine

### 3.1 Velocity-Aware Gating & Exit-Time Estimation
* Track instantaneous linear velocity $\mathbf{v}$ and angular velocity $\boldsymbol{\omega}$ in object space.
* Calculate remaining radial margin $m = r^*(\mathbf{d}) - \|\mathbf{p}_{\text{cam}} - \mathbf{p}_{\text{anchor}}\|$.
* Project outward velocity along displacement vector:
  $$s_{\text{out}} = \max\left(0.0, \mathbf{v} \cdot \frac{\mathbf{p}_{\text{cam}} - \mathbf{p}_{\text{anchor}}}{\|\mathbf{p}_{\text{cam}} - \mathbf{p}_{\text{anchor}}\|}\right)$$
* Estimate boundary exit time:
  $$t_{\text{exit}} = \begin{cases} \frac{m}{s_{\text{out}}} & \text{if } s_{\text{out}} > \epsilon \\ \infty & \text{otherwise} \end{cases}$$
* If $m \le 0 \implies \textbf{Infer Immediate}$.
* If $t_{\text{exit}} < 1.5 \cdot t_{\text{infer\_latency}} \implies \textbf{Prefetch Async}$ (dispatches to worker thread in advance).

### 3.2 Asynchronous Inference with Pose-Forward Anticipation
* Worker thread runs inference via non-blocking `SpeculativeInferenceQueue`.
* **Future-Pose Anticipation:** Rather than evaluating the stale request pose, evaluate the projected arrival pose:
  $$\mathbf{p}_{\text{future}} = \mathbf{p}_{\text{req}} + \mathbf{v} \cdot t_{\text{infer\_latency}}$$
* **Double-Buffered Atomic Exchange:**
  - Published via pointer swap at the start of the frame boundary.
  - Zero locks, zero heap allocations, $< 0.5\,\mu\text{s}$ swap latency.
  - Validity re-check upon arrival: if actual camera has diverged past the new plane's $r^*$, discard and re-request.

### 3.3 Tiered Response Cascade & Recovery Gate
Avoid full ONNX model evaluation when micro-adjustments suffice:

| Band | Action | Cost | Validation Gate |
|---|---|---|---|
| $\hat{\rho} \ge 0.97$ | **Tier 0:** Hold Plane | $0.0\,\mu\text{s}$ | Always active inside $r^*$ |
| $0.85 \le \hat{\rho} < 0.97$ | **Tier 1:** Local Plane Refit | $< 2.0\,\mu\text{s}$ | **Drop if recovery rate $< 60\%$** |
| $\hat{\rho} < 0.85$ | **Tier 2:** Full Neural Inference | $20\text{--}80\,\mu\text{s}$ | Invokes ONNX / Learned LUT |

* **Tier 1 Implementation:** Bounded 1D golden-section search along existing plane normal ($[-0.05R, +0.05R]$ offset adjustment). If empirical validation shows it recovers $\rho \ge 0.97$ in $< 60\%$ of borderline cases, the tier is automatically disabled.

### 3.4 Switch-Cost Regularization & Anti-Chatter
Re-infer only when the expected traversal benefit over horizon $H$ offsets inference and BVH rebuild costs:
$$\mathbb{E}\left[\text{Gain over horizon } H\right] > C_{\text{infer}} + C_{\text{switch}}$$
where:
$$\text{Gain} = (\rho_{\text{new}} - \hat{\rho}_{\text{held}}) \cdot (C_{\text{SAH}} - C_{\text{opt}}) \cdot H \cdot N_{\text{rays}}$$
* $C_{\text{switch}}$ captures BVH rebuild time and L1/L2 cache line invalidations.
* Calibrate dwell horizon $H$ from Phase 0 path statistics.

### 3.5 Online Self-Healing: In-Memory Overlay & Rebake Export
* Sample $1\text{--}2\%$ of held frames via non-periodic pseudo-random sampling.
* Evaluate ground truth $\rho$ against a lightweight 16×16 sparse ray grid.
* On violation ($\rho < 0.95$):
  - Multiplicatively contract local radius: $r^* \leftarrow 0.8 \cdot r^*$.
  - Store update in an **in-memory runtime overlay array** (never mutating the baked file during execution).
  - Apply slow temporal decay back toward the baked value in the absence of further violations.
  - On application shutdown, serialize the overlay to `suggested_rebake.json` to guide targeted offline re-probing.

---

## 4. Phased Implementation Plan

```
[Phase 0] ────────► [Phase 1] ────────► [Phase 2] ────────► [Phase 3] ────────► [Phase 4]
Benchmark           Safety &            Gate               Self-Correction      Tooling &
Harness (First!)    Correctness         Intelligence       & Learning           Dashboard
```

### Phase 0: Benchmark Harness (Do First)
* **Goal:** Establish baseline numbers so every subsequent change is measurably validated.
* Record/synthesize binary pose streams (`t, pos, quat` at 60 Hz / 120 Hz):
  - `slow_orbit`: Inspection turntable.
  - `fly_through`: Radial zoom traversing multiple concentric shells.
  - `subpixel_jitter`: Camera resting at noise floor.
  - `fast_flick`: High-velocity sudden pans.
* Compute ground truth $\rho_{\text{actual}}$ offline for every frame using the oracle.
* Tool: `nosp_operational_benchmark` emitting CSV reports:
  `{frame, decision, inferred_ms, rho_actual, switch_cost, frame_ms}`.

### Phase 1: Safety, Correctness & Formatting
1. Implement 5th-percentile quantile extraction and split-conformal calibration in [`PlaneRetentionProbe`](file:///c:/Users/silent/Github/NOSP-/include/nosp/spatial/PlaneRetentionProbe.hpp).
2. Implement continuous Lipschitz lower envelope interpolation in [`ValidityRadiusMap`](file:///c:/Users/silent/Github/NOSP-/include/nosp/neural/ValidityRadiusMap.hpp).
3. Add object-space normalization ($M_{\text{obj}}^{-1}$) and 64-bit workload hash validation.
* **Gate:** Path violation rate ($\rho < 0.97$) strictly $\le 5\%$ across all Phase 0 paths.

### Phase 2: Gate Intelligence & Async Execution
1. Implement 16-bin octahedral anisotropic radii with 8-bit log quantization.
2. Implement velocity-aware exit time extrapolation ($t_{\text{exit}}$).
3. Implement `SpeculativeInferenceQueue` worker thread with forward-pose extrapolation and atomic frame-boundary swap.
4. Implement Tier 1 micro-refit engine and evaluate the $60\%$ recovery threshold.
5. Integrate switch-cost regularization into decision policy.
* **Gate:** Zero frame drops ($> 8\,\text{ms}$) on `fast_flick` path; $\ge 92\%$ skip rate on `slow_orbit`.

### Phase 3: Self-Correction & Learning
1. Implement $1\text{--}2\%$ online verification sampling and the in-memory overlay array with `suggested_rebake.json` export.
2. Implement adaptive anchor placement (subdivide fragile boundary seams, merge uniform flat zones).
3. Conduct Leave-One-Mesh-Out learned field experiment: train compact 3-layer MLP / hash-grid with **pinball loss ($q = 0.05$)**. Adopt only if unseen mesh violation rate $< 5\%$.

### Phase 4: Tooling & Dashboard Integration
1. Enhance [`onion_dashboard.html`](file:///c:/Users/silent/Github/NOSP-/tools/dashboard/onion_dashboard.html):
   - Path replay tab with timeline scrubber, live $\rho$ trace, and color-coded decisions.
   - Directional polar radar overlay comparing isotropic scalar vs 16-bin polygon.
   - Confidence overlay with quantile violation shading.
   - Map diff visualizer comparing baked maps against online overlay suggestions.
2. CI Regression Gate: automated CTest checking Phase 0 paths for violation rate $\le 5\%$ and skip rate regressions.

---

## 5. Verification Protocol & Acceptance Criteria (HTP Protocol)

* **Honor (G):** Zero heap allocations inside `EvaluateFrame` (`NOSP_EXPECT_NO_ALLOC`); atomic plane swap latency strictly $< 0.5\,\mu\text{s}$.
* **Unit (U):** Octahedral direction binning exact within $\pm 0.5^\circ$; log-scale quantization error $< 1.5\%$; Lipschitz continuity $|r^*(x_1) - r^*(x_2)| \le L\|x_1 - x_2\|$; velocity exit time matches analytical projectile.
* **Negative (N):** Stale mesh SHA256 or workload hash mismatch triggers graceful adaptive fallback; never crashes.
* **Deterministic (D):** Identical pose stream inputs produce bit-identical telemetry counts across thread configurations.
* **Visual & Integration (V, I):** Live path trace animated in WebGL dashboard; tested across Stanford Bunny, Sponza, and held-out test models.
* **Evaluation Gate (E):**
  - Skip rate $\ge 92\%$ on `slow_orbit` with mean $\rho \ge 0.985$.
  - Violation rate ($\rho < 0.97$) strictly $\le 5\%$ across all paths.
  - Zero inference-induced frame stalls ($> 8\,\text{ms}$) under high-speed camera flicks.
