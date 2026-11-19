# Plan: kNN confidence gate (neighbour agreement decides when a cached split can be trusted)

**Feature Name:** `knn-confidence-gate`
**Plan Status:** 🔵 Code complete, not run (2026-10-16, session 549681b1): built, unit-tested, audited; data collection / full run pending owner gate confirmation (`knn-cg-run-and-validate` in `todo.md`). Deviations: path replay lives in `nosp_knn_confidence paths` (CameraPathScript paths; `RuntimeReplay` untouched); `PoseKnnIndex` is brute force at every size; ρ is against the axis-family optimum; G2 borrows G1's thresholds until a `g2` arm is calibrated.
**Playground:** `playground/29_knn_confidence_gate/` (governed by `playground/PLAYGROUND_RULES.md`, rule 9 from day one)
**Family:** kNN variant C (A lookup · B warm-start · **C confidence gate** · D active labelling · E cross-mesh). Independent entry.
**Target Files:**
- `include/nosp/neural/PoseKnnIndex.hpp`, `src/neural/PoseKnnIndex.cpp` (shared contract; see `plan_knn_warm_start_split_search.md` §4.2)
- `include/nosp/neural/KnnConfidenceGate.hpp`, `src/neural/KnnConfidenceGate.cpp`
- `include/nosp/neural/RuntimeReplay.hpp`, `src/neural/RuntimeReplay.cpp` (new `--refit-gate knn-confidence` option)
- `src/tools/KnnConfidenceMain.cpp` → `build/bin/nosp_knn_confidence.exe`
- `tests/neural/test_knn_confidence_gate.cpp`
- `playground/29_knn_confidence_gate/{run_all.bat, README.md, scripts/run_flow.py, scripts/fit_gate.py, configs/gate.yaml}`
- `CMakeLists.txt` (1 tool, 1 CTest)

**Architectural References:** `architectural_solution.md` §3.3 (dual model, runtime inference), §3.5 (submission pipeline); `design_intent.md` §1.2 (non-unique optima, so near-ties must be tolerated).

---

## 0. Owner decisions (2026-10-11)

| # | Decision |
|---|---|
| D1 | kNN is used **as a validity / confidence signal**: it does not choose the plane. It decides *accept the proposed plane* or *re-infer / re-label*. |
| D2 | The proposed plane is the kNN vote (variant A's lookup) in arm G1 and the currently held plane in arm G2 (the onion "hold" case). |
| D3 | Thresholds are calibrated with split-conformal quantiles on a calibration fold, so the precision claim carries ≥ 95 % confidence (same discipline as `onion-operational-inference-layer` decision 2). |
| D4 | Independent backlog entry and playground idea 29. |
| D5 | Precision and coverage in the gate are measured on **non-flat** test views only (headroom > 0.5 %); all-view numbers are reported beside them. |
| D6 | The **multi-shell** dataset (shells `0.4,1,4`) is primary; the cached single-radius v1000 serves quick runs only. |

## 1. Problem statement and scope

Pre-plan probe (§3): plain 5-NN lookup keeps ρ ≥ 0.97 on only 66 % of held-out poses. A lookup is useless unless the system knows *which* 66 %. The current gate (`ValidityRadiusMap::RadiusAt`, min r* over 3 nearest anchors) uses one scalar per anchor and ignores whether neighbours agree. This idea learns nothing. It measures how well three cheap kNN signals separate safe poses from unsafe ones:

- `s_dist` — normalised distance to the k-th neighbour (sampling density);
- `s_margin` — vote margin (top-1 share − top-2 share among k);
- `s_agree` — **outcome agreement**: min over the k neighbours of ρ_j(proposed plane), from the neighbours' measured cost vectors. This is the outcome-space similarity of the onion kNN set.

**Goals.** At a fixed precision target (accepted poses at ρ ≥ 0.97 for ≥ 97 % of them), maximise coverage (accept rate = inferences saved). Compare against the distance-only gate and the existing radius-map gate.

**Non-goals.** No neural confidence head. No change to the ONNX model.

## 2. Golden rules
- Rule 9: ρ for both the accepted poses and the neighbours comes from measured cost vectors or `PlaneRetentionProbe::ScorePose`.
- Conformal split: train (index), calibration (thresholds), test (verdict) are disjoint and fixed by seed.
- `KnnConfidenceGate::Decide` is allocation-free and < 5 µs p99 at 4,096 keys, k ≤ 8 (Google Benchmark, headless).
- Determinism: same keys + seed give bit-identical decisions across thread counts.

## 3. Baseline state (audited 2026-10-11)
- `ValidityRadiusMap` (`include/nosp/neural/ValidityRadiusMap.hpp`): `.nospvrm` v2, `RadiusAt(dir, k=3)`, `LookToleranceAt`, `NearestDirectionCos`. Code exists; backlog `plane-validity-radius-heatmap` is 🔵 in progress (sub-task boxes still open).
- `RuntimeReplay` exposes `--refit-gate every-frame|fixed|radius-map` (plan `plane_validity_radius_heatmap`).
- **Pre-plan probe (2026-10-11, bunny v1000 cost vectors, interleaved 10 % test, not a verdict):** 5-NN vote: exact 48 %, ρ ≥ 0.97 on 66 %, p05 ρ = 0.00; constant: 43 %. Base rate to beat = 66 % precision at 100 % coverage.

## 4. Definitions

### 4.1 Signals (k = 5 default, swept in {3, 5, 8})
- `s_dist = ‖x_q − x_(k)‖ / median_train(‖x − x_(k)‖)`.
- `s_margin = (n_top1 − n_top2)/k`.
- `s_agree = min_{j∈kNN} ρ_j(b̂)`, with ρ_j(b̂) from neighbour j's stored cost vector (flat rule included). Stored per key: the 153-float cost vector and SAH (≈ 616 B/key, 2.5 MB at 4,096 keys).

### 4.2 Decision rule
Accept iff `s_agree ≥ τ_a ∧ s_margin ≥ τ_m ∧ s_dist ≤ τ_d`. The thresholds are chosen on the calibration fold as the maximum-coverage triple whose **one-sided Clopper–Pearson 95 % lower bound** of precision is ≥ 0.97 (grid 20 × 6 × 20).

```cpp
namespace nosp::neural {
struct KnnGateThresholds { float agreeMin; float marginMin; float distMax; std::uint32_t k; };
struct KnnGateDecision  { bool accept; std::uint16_t plane; float sAgree, sMargin, sDist; };
class KnnConfidenceGate {
public:
    KnnConfidenceGate(const PoseKnnIndex& index, std::span<const std::array<float,153>> costs,
                      std::span<const float> sah, KnnGateThresholds t);
    [[nodiscard]] KnnGateDecision Decide(const PoseKey& q, std::optional<std::uint16_t> heldPlane,
                                         std::span<KnnHit> scratch) const noexcept;
};
}
```

### 4.3 Arms
- **G1 lookup:** the proposed plane is the kNN vote.
- **G2 hold:** the proposed plane is the held plane from the previous frame (scripted paths only).
- **Baselines:** distance-only (`s_dist` threshold, calibrated the same way); radius-map gate (`ValidityRadiusMap`); every-frame (coverage 0).

## 5. Staged implementation

### Stage 0: Gate freeze
- **Item 1:** Proposed gate: *"for every seed × split of the multi-shell dataset, the calibrated G1 gate keeps ρ ≥ 0.97 on ≥ 97 % of accepted non-flat test poses with non-flat coverage ≥ 35 %, and its coverage is ≥ 10 pp above the distance-only gate calibrated to the same precision."* Owner confirms the numbers before the full run.
- **Item 2:** `GateSpec(quantifier="every", unit="seed x split", min_units=6, baseline="distance-only kNN gate at equal precision")`.

### Stage 1: Header contracts
- **Item 1:** `PoseKnnIndex` (shared).
- **Item 2:** `KnnConfidenceGate` (§4.2).

### Stage 2: Core algorithms and flow
- **Item 1:** `fit_gate.py`: computes signals from cost vectors, runs the conformal grid search, and writes `thresholds.json` (calibration fold only).
- **Item 2:** `nosp_knn_confidence`: loads pool + thresholds, then (a) scores the held-out set by re-scoring each accepted pose with `PlaneRetentionProbe::ScorePose` on the real mesh (measured, independent of the stored vectors), and (b) runs path replay through `nosp_runtime_replay --refit-gate knn-confidence` on `slow_orbit`, `fast_flick`, `fly_through`, `subpixel_jitter`.
- **Item 3:** Flow: `01_dataset` (3 seeds, shells `0.4,1,4`; quick = cached single-radius v1000) → `02_signals` → `03_calibrate` → `04_heldout_cpp` → `05_paths` (G1, G2, radius-map, distance-only, every-frame) → `06_gate`.
- **Item 4:** Report: precision–coverage curves per arm, signal ablation (each signal alone, pairs, all three), and the path table (skip rate, mean/min ρ, % frames ρ ≥ 0.97).

### Stage 3: Verification
- **Item 1:** `test_knn_confidence_gate.cpp`: `s_agree` equals a hand-computed ρ on a fixture; the flat rule passes; monotone (raising τ never increases coverage); allocation-free `Decide`; thread-invariant decisions.
- **Item 2:** Conformal check (Python test in the flow): over 200 random calibration/test re-splits, empirical precision ≥ 0.97 in ≥ 95 % of them.
- **Item 3:** Google Benchmark `BM_KnnConfidenceGateDecide` (headless).

## 6. Acceptance criteria
- CTest green, 0 `/W4` warnings, `Decide` p99 < 5 µs.
- Idea 29 full ends with exit 0 or 4, and integrity is OK.
- Evidence: `.ignore/benchmark_results/knn_confidence_gate/`.

## 7. Risks
- **Flat-pose inflation:** with 72 % of poses below 1 % headroom, precision can look high only because flat poses pass trivially. The gate therefore uses non-flat poses only (D5), and all-pose numbers are reported for context.
- **Memory:** storing cost vectors per key costs 616 B. That is fine at ≤ 4,096 keys; beyond that, store a top-16 sparse cost list (follow-up).

## 8. Follow-ups
- Replace the scalar radius in `onion-operational-inference-layer` Tier 0 if G2 beats the radius-map gate.
- Feed rejected (uncertain) poses to `knn-active-labelling` as its acquisition signal.
