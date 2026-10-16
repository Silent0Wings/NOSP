# Plan: Onion kNN prototype solver (condensed outcome-space prototypes → Voronoi plane-bin lookup in front of ONNX)

**Feature Name:** `onion-knn-prototype-solver`
**Plan Status:** 🟢 Completed (implementation; 2026-10-16, session f97bddd2-77ec-48f0-8ffb-f204299b2706) — playground run still pending: built, unit-tested (CTests `plane_bin_codec`, `outcome_condenser`, `knn_prototype_solver`, `onion_knn_prototype_solver_py` green, 0 /W4 warnings), audited (opus, REVISE → fixed); full run pending owner gate confirmation (`knn-proto-run-and-validate` in `todo.md`). Deviations: `.ignore/implementation/idea32_interfaces.md` (dense cost vectors in `.nospknn`; hit rule = `KnnConfidenceGate`; path replay in `nosp_knn_prototype paths`, `RuntimeReplay` untouched; `CondenseResult::unserved`; phase-1 fallback for k > 1).
**Playground:** `playground/32_onion_knn_prototype_solver/` (governed by `playground/PLAYGROUND_RULES.md`, rule 9 from day one)
**Family:** kNN variant **A (lookup)** (A lookup · B `knn-warm-start-split-search` · C `knn-confidence-gate` · D `knn-active-labelling` · E `knn-cross-mesh-transfer`). Independent entry: it carries its own hit rule and does not need C to land. If C lands first, its `KnnConfidenceGate` is a drop-in hit rule (§4.4).
**Target Files:**
- `include/nosp/neural/PoseKnnIndex.hpp`, `src/neural/PoseKnnIndex.cpp` (shared contract, `plan_knn_warm_start_split_search.md` §4.2)
- `include/nosp/spatial/PlaneBinCodec.hpp`, `src/spatial/PlaneBinCodec.cpp`
- `include/nosp/spatial/OutcomeCondenser.hpp`, `src/spatial/OutcomeCondenser.cpp`
- `include/nosp/neural/KnnPrototypeSolver.hpp`, `src/neural/KnnPrototypeSolver.cpp` (`.nospknn` file + runtime lookup)
- `include/nosp/neural/RuntimeReplay.hpp`, `src/neural/RuntimeReplay.cpp` (`--predictor knn-proto`)
- `src/tools/KnnPrototypeMain.cpp` → `build/bin/nosp_knn_prototype.exe`
- `tests/spatial/test_plane_bin_codec.cpp`, `tests/spatial/test_outcome_condenser.cpp`, `tests/neural/test_knn_prototype_solver.cpp`
- `playground/32_onion_knn_prototype_solver/{run_all.bat, README.md, scripts/run_flow.py, scripts/calibrate_hit.py, configs/gate.yaml}`
- `CMakeLists.txt` (1 tool, 3 CTests)

**Architectural References:** `architectural_solution.md` §3.3 (runtime inference flow), §3.5 (submission pipeline); `design_intent.md` §1.2 (Model 2 gap-filling must be measured: a prototype lookup is the non-neural version of that promise).

---

## 0. Owner decisions (2026-10-11)

| # | Decision |
|---|---|
| D1 | Label = **discrete plane bin** (axis × offset index of the 153-candidate sweep; octahedral normal bin once oriented families are added). |
| D2 | Similarity = **outcome space**: anchors a, b are similar when swapping their planes keeps ρ ≥ 0.97 at both poses. |
| D3 | Reduction = **lossless at ρ ≥ 0.97**: an anchor is dropped only if every training anchor is still served; the size is whatever falls out. |
| D4 | Role = **Tier 0.5 cache in front of ONNX**; regions = **Voronoi cells** of the kept prototypes in object-space pose. |
| D5 | The gate is decided on **non-flat** held-out views only (headroom > 0.5 %); all-view numbers are reported beside it. |
| D6 | The **multi-shell** dataset (shells `0.4,1,4`) is primary; the cached single-radius v1000 serves quick runs only. |
| D7 | Planned as its own playground idea (32), independent of C. |

## 1. Problem statement and scope

The onion today stores anchors with a scalar validity radius (`ValidityRadiusMap`, min r* over 3 nearest). This idea replaces "point + radius" with a condensed set of prototypes. Each prototype owns a Voronoi cell and a plane bin. A query either hits (the cell's plane is reused, no inference) or misses (fall through to ONNX).

**Pre-plan probe (2026-10-11, bunny v1000 cost vectors, interleaved 10 % test, not a verdict):** 5-NN vote keeps ρ ≥ 0.97 on 66 % of held-out views (constant 43 %, 1-NN 57 %); 44 distinct winners, and greedy plane cover at 0.97 needs 38. So: (a) an unconditional lookup is not good enough, and the hit rule is the core of the idea; (b) plane-level reduction is modest, and the measured result is the pose-level prototype count.

**Goals.** (1) Lossless condensed prototype set with its reduction ratio. (2) A calibrated hit rule: precision ≥ 0.97 on hits. (3) Hit rate and inferences saved on scripted paths against the radius-map gate, `cached-partition-buckets` and the constant baseline.

**Non-goals.** No neural model; no generalisation to unseen meshes (that is variant E).

## 2. Golden rules
- Rule 9: every ρ is from measured costs (`costVector` from `nosp_datagen`, or `PlaneRetentionProbe::ScorePose` on the real mesh for held-out hits).
- Lossless invariant: after condensing, every training anchor's kNN vote over the kept set has ρ ≥ 0.97 at that anchor (checked after every removal and in a unit test).
- `KnnPrototypeSolver::Lookup` is allocation-free, < 5 µs p99 at ≤ 4,096 prototypes, k ≤ 8.
- Oracle parity: the Voronoi lookup equals a brute-force nearest scan; `PoseKnnIndex` equals brute force.
- `.nospknn` carries CRC, mesh hash (`ComputeMeshHash`) and provenance hash; a mismatch is refused.

## 3. Baseline state (audited 2026-10-11)
- `ValidityRadiusMap` (`.nospvrm` v2) and `RadiusAt`: code exists; `plane-validity-radius-heatmap` is 🔵 in progress.
- `PlaneRetentionProbe::ComputeRetentionVerdict` / `ScorePose`: shared ρ and flat rule.
- `RuntimeReplay`: `--refit-gate every-frame|fixed|radius-map`, `--predictor oracle|model`.
- `cached-partition-buckets` (🟡 planned) owns the pose × candidate retention matrix (`.nosprm`). This idea needs only the per-pose 153-candidate cost vectors already in `.nospds`, so it does not wait for it.

## 4. Definitions

### 4.1 Keys and labels
Pose key `x = (û, log r/R)` (shared `PoseKey`). Plane bin `b = axis·51 + offsetIndex`.

### 4.2 Codec
```cpp
namespace nosp::spatial {
struct PlaneBin { std::uint16_t id; };
[[nodiscard]] PlaneBin EncodeAxisPlane(std::uint8_t axis, std::uint8_t offsetIndex) noexcept;
[[nodiscard]] Plane DecodePlaneBin(PlaneBin b, const AABB& root) noexcept;   // bin-centre plane
}
```
Acceptance: the bin-centre plane equals the evaluator's candidate plane exactly for axis bins (identity today; the octahedral extension is a follow-up).

### 4.3 Outcome condenser
```cpp
namespace nosp::spatial {
struct CondenseConfig { float rhoMin = 0.97f; float epsilonFlat = 0.005f; std::uint32_t k = 1; std::uint64_t orderSeed = 0; };
struct CondenseResult { std::vector<std::uint32_t> kept; std::vector<std::uint32_t> unremovable; std::uint32_t passes; };
[[nodiscard]] CondenseResult CondenseOutcome(std::span<const PoseKey> keys,
                                             std::span<const std::array<float,153>> costs,
                                             std::span<const float> sah, const CondenseConfig& cfg);
}
```
Algorithm: Hart CNN (add an anchor when the kept set's vote fails it), then a reduced-NN pass (drop a kept anchor if the invariant still holds without it). Deterministic for a fixed `orderSeed`; the report covers 5 seeds.

### 4.4 Hit rule (own, C-compatible)
Hit iff the k-NN vote over prototypes is unanimous within margin τ_m, **and** outcome agreement `min_j ρ_j(b̂) ≥ τ_a` (prototypes keep their cost vectors), **and** distance to the nearest prototype ≤ τ_d. Thresholds are split-conformal: the maximum-hit-rate triple whose Clopper–Pearson 95 % lower bound on non-flat precision is ≥ 0.97 (calibration fold). Same signals as C, so `KnnConfidenceGate` can replace the rule bit for bit when it exists.

```cpp
namespace nosp::neural {
struct KnnLookup { bool hit; std::uint16_t planeBin; std::uint32_t prototype; };
class KnnPrototypeSolver {
public:
    [[nodiscard]] static KnnPrototypeSolver Load(const std::filesystem::path& p, std::uint64_t meshHash);
    void Save(const std::filesystem::path& p) const;
    [[nodiscard]] KnnLookup Lookup(const PoseKey& q, std::span<KnnHit> scratch) const noexcept;
};
}
```

## 5. Staged implementation

### Stage 0: Gate freeze
- **Item 1:** Proposed gate: *"for every seed × split of the multi-shell dataset, the condensed solver satisfies the lossless invariant on all training anchors, its hits keep ρ ≥ 0.97 on ≥ 97 % of non-flat held-out views with a non-flat hit rate ≥ 35 %, and on the scripted paths it skips ≥ 10 pp more inferences than the radius-map gate at equal or better % frames with ρ ≥ 0.97."* **Owner confirms** before the first full run.
- **Item 2:** `GateSpec(quantifier="every", unit="seed x split", min_units=6, baseline="radius-map gate and constant plane bin")`.

### Stage 1: Header contracts
- **Item 1:** `PoseKnnIndex` (shared). **Item 2:** `PlaneBinCodec`. **Item 3:** `OutcomeCondenser`. **Item 4:** `KnnPrototypeSolver` + `.nospknn` v1 (magic `NOSPKNN\0`, u32 version, u64 meshHash, u64 provenanceHash, u32 count, keys, bins, sparse top-16 costs, CRC32).

### Stage 2: Core algorithms and flow
- **Item 1:** `nosp_knn_prototype condense|eval`: condense from `.nospds`, write `.nospknn`; eval re-scores every held-out hit with `ScorePose` on the real mesh.
- **Item 2:** `calibrate_hit.py`: conformal thresholds from the calibration fold only.
- **Item 3:** Flow: `01_dataset` (3 seeds, shells `0.4,1,4`; quick = cached v1000) → `02_condense` (5 order seeds) → `03_calibrate` → `04_heldout_cpp` → `05_paths` (`nosp_runtime_replay --predictor knn-proto` vs every-frame, radius-map, buckets when available, constant) → `06_gate`.
- **Item 4:** Report `reports/knn_prototype_summary.md`: reduction ratio, unremovable prototypes, Voronoi label map (equirect per shell), precision–hit-rate curve, path table; copy to `.ignore/benchmark_results/onion_knn_prototype_solver/`.

### Stage 3: Verification
- **Item 1:** `test_plane_bin_codec.cpp`: round-trip on all 153 bins; decoded plane equals the evaluator candidate.
- **Item 2:** `test_outcome_condenser.cpp`: invariant after every removal on a fixture; never drops an unremovable anchor; deterministic for a fixed seed; flat rule.
- **Item 3:** `test_knn_prototype_solver.cpp`: lookup = brute-force nearest; out-of-band → miss; `NOSP_EXPECT_NO_ALLOC` on `Lookup`; `.nospknn` CRC / mesh mismatch refused; save/load round-trip bit-identical.

## 6. Acceptance criteria
- 3 CTests green, 0 `/W4` warnings; `Lookup` p99 < 5 µs.
- Idea 32 full ends with exit 0 or 4, and integrity is OK.
- Evidence: `.ignore/benchmark_results/onion_knn_prototype_solver/`.

## 7. Risks
- **Weak reduction:** the 38/44 plane cover suggests the lossless set may stay large. That is a valid finding (reported, not hidden), and the hit rule still decides the runtime value.
- **Hit rule overlaps C:** kept identical on purpose, so C and A results compare directly.

## 8. Follow-ups
- Octahedral normal bins once oriented split families are labelled.
- Replace Tier 0 Hold in `onion-operational-inference-layer` if the path table wins.
