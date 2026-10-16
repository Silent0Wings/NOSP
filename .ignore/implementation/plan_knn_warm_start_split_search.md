# Plan: kNN warm-start split search (neighbour planes narrow the optimal-slice sweep)

**Feature Name:** `knn-warm-start-split-search`
**Plan Status:** 🔵 Code complete, not run (2026-10-16, session 55ab5ad8-d802-4845-9a3b-9674bed251a4): built, unit-tested, audited (opus conformity audit, REVISE → fixed); data collection / full run pending owner gate confirmation (the second split is decided: D6, spatial cap holdout, implemented) (`knn-ws-run-and-validate` in `todo.md`). Deviations: `PoseKnnIndex` reused from idea 29 (brute force at every size); `EvaluateMasked` takes the cached-rays signature of `EvaluateViewpointWithCachedRays` plus the mask and sweeps the axis family only (view-depth fields stay default); `EvaluationResult::evaluatedCount` added (153 on the full sweep); `BuildCandidateWindow` returns the set count and takes an optional `globalTop` span; global-top-m is not padded past the distinct pool winners (C++ and offline agree); the timed full-sweep reference is the axis-only 153-candidate sweep (`EvaluateMasked` with a full mask), the collector's full evaluation runs untimed for record parity; tool smoke (5 held-out poses of the cached v1000, not a verdict): parity_mismatches = 0.
**Playground:** `playground/28_knn_warm_start_split_search/` (governed by `playground/PLAYGROUND_RULES.md`, rule 9 from day one)
**Family:** kNN variant B of the onion kNN set (A `onion-knn-prototype-solver` lookup · **B warm-start** · C `knn-confidence-gate` · D `knn-active-labelling` · E `knn-cross-mesh-transfer`). Independent entry: it does not need A, C, D or E to land.
**Target Files:**
- `include/nosp/neural/PoseKnnIndex.hpp`, `src/neural/PoseKnnIndex.cpp` (shared kNN contract, §4.2; created by whichever kNN entry executes first)
- `include/nosp/spatial/CandidateWindow.hpp`, `src/spatial/CandidateWindow.cpp`
- `include/nosp/spatial/OptimalSliceEvaluator.hpp`, `src/spatial/OptimalSliceEvaluator.cpp` (add a masked entry point, bit-identical on the full mask)
- `src/tools/KnnWarmStartMain.cpp` → `build/bin/nosp_knn_warm_start.exe`
- `tests/neural/test_pose_knn_index.cpp`, `tests/spatial/test_candidate_window.cpp`, `tests/spatial/test_masked_slice_evaluator.cpp`
- `playground/28_knn_warm_start_split_search/{run_all.bat, README.md, scripts/run_flow.py, scripts/offline_window.py, configs/gate.yaml}`
- `CMakeLists.txt` (1 tool, 3 CTests)

**Architectural References:** `architectural_solution.md` §3.1 (optimal split metric extraction), §3.2 (slicing mechanics), §3.4 (comparison suite); `design_intent.md` §1.2 (one slice per viewpoint, by measurement; non-unique optima).

---

## 0. Owner decisions (2026-10-11)

| # | Decision |
|---|---|
| D1 | kNN is used **for optimisation**: the k nearest labelled poses propose candidate windows, and the exact evaluator scores only those windows. The result is always a *measured* winner inside the window, never a copied label. |
| D2 | Similarity follows the onion kNN set: outcome space (ρ ≥ 0.97 against the measured cost vector), labels = discrete plane bin (axis × offset index of the 153-candidate sweep). |
| D3 | Independent backlog entry and playground idea 28. |
| D4 | The gate is decided on **non-flat** held-out views only (headroom > ε_flat = 0.5 %); all-view numbers are reported beside it. |
| D6 (2026-10-16) | The second gate split is a **spatial cap holdout** (`--holdout-cap 30 --cap-axis 0,0,1`: poses within the cap are queries and are excluded from the index), replacing `held_out_seed`, which was void because the datagen seed does not change the poses. |
| D5 | The **multi-shell** dataset (shells `0.4,1,4`) is primary for full runs; the cached single-radius v1000 serves only quick runs and the pre-plan probe. |

## 1. Problem statement and scope

Labelling a pose (datagen, `collection-campaign-runner`, Tier 1 refit in `onion-operational-inference-layer`) evaluates all 153 axis candidates (3 axes × 51 offsets) and builds one tree per candidate. Neighbouring poses usually share winners. If the k nearest labelled neighbours' winners ± W offsets contain a near-optimal candidate, the sweep can shrink by close to 10× with almost no loss in ρ.

**Goals.** (1) Measure the evaluated-candidate fraction against ρ retention for windows W ∈ {1, 2, 3, 5, 8, 10} and k ∈ {1, 3, 5}. (2) Measure wall-clock labelling speed-up with a masked C++ evaluator. (3) Report against a same-budget non-kNN baseline (global top-frequency candidates).

**Non-goals.** No neural model. No view-depth family (axis family only, as in the dataset's `costVector`). No runtime hot path (this is a labelling/refit accelerator; the Tier 1 runtime hookup is a follow-up).

## 2. Golden rules

- Rule 9: every ρ comes from a measured cost (dataset `costVector` from `nosp_datagen`, or the masked evaluator itself). No formula labels.
- Bit-identical: the masked evaluator with the full mask equals `OptimalSliceEvaluator::Evaluate` exactly (cost vector, winner, ties).
- Zero allocation in `PoseKnnIndex::Query` and `CandidateWindow::Build` (caller-owned scratch; `NOSP_EXPECT_NO_ALLOC`).
- Oracle parity: kNN query results equal a brute-force nearest scan; the masked winner is the brute-force argmin over the mask.
- Namespaces: `nosp::neural` (index), `nosp::spatial` (window, evaluator).

## 3. Baseline state (audited 2026-10-11)

- `OptimalSliceEvaluator` (`include/nosp/spatial/OptimalSliceEvaluator.hpp`): full sweep, `costVector` of size `3 × (stepCount + 1)` = 153, +inf = rejected. No masked entry point.
- `PlaneRetentionProbe.hpp`: `ComputeRetentionVerdict(cHeld, cOptRaw, cSah, …)` is the shared ρ / flat rule (ε_flat = 0.5 %). Reused unchanged.
- Dataset `playground/_cache/datasets/bunny_v1000_r64_seed1337_fixed.nospds` (1,000 views, one orbit radius ≈ 0.3747, 64² rays) carries `costVector[153]`, `sahCost`, `bestCost` per record (`DatasetSchema.hpp`, reader `tools/training/nosp_schema.load_nosp_dataset`).
- **Pre-plan probe (2026-10-11, measured from the cached dataset's cost vectors, interleaved 10 % test split; not a verdict).** These numbers set the gate ranges; stage `02_offline_window` reproduces them inside the flow.

| arm | evaluated / 153 (mean) | mean ρ | ρ ≥ 0.97 |
|---|---:|---:|---:|
| 3-NN windows, W = 2 | 9.2 | 0.944 | 89.0 % |
| 3-NN windows, W = 5 | 17.8 | 0.969 | 94.0 % |
| 3-NN windows, W = 10 | 31.1 | 0.987 | 97.0 % |
| 5-NN direct lookup (variant A reference) | 0 | 0.785 | 66.0 % |
| constant majority plane | 0 | 0.449 | 43.0 % |

  Context: 44 distinct winners over 1,000 poses, Z never wins (X 438 / Y 562), top winner share 23.4 %, median headroom 0.56 % (72 % of poses below 1 %): the flat rule matters.

## 4. Definitions

### 4.1 Poses, labels, ρ
- Pose feature `x = (û, log‖p − c‖/R)`: unit direction from the mesh centre plus log normalised distance (object space; distance is constant on the current dataset, so it is kept for the multi-shell dataset of Stage 3).
- Label `b ∈ {0…152}` = `axis · 51 + offsetIndex`. Winner `b*(i) = argmin costVector_i` (ties: lowest index, as the evaluator).
- `ρ_i(b)` = `ComputeRetentionVerdict(cost_i[b], cost_i[b*], sah_i)`; flat poses pass when `cost ≤ cOpt·(1+ε_flat)`.

### 4.2 Shared contract `PoseKnnIndex` (identical in plans A–E)
```cpp
namespace nosp::neural {
struct PoseKey { std::array<float, 4> x; };              // (û, log r/R)
struct KnnHit  { std::uint32_t id; float dist2; };
class PoseKnnIndex {
public:
    explicit PoseKnnIndex(std::span<const PoseKey> keys);  // brute force ≤ 4096 keys, else KD-tree; build allocates
    void Query(const PoseKey& q, std::uint32_t k, std::span<KnnHit> out) const noexcept; // sorted by dist2, ties by id
    [[nodiscard]] std::size_t Size() const noexcept;
};
}
```

### 4.3 Candidate window
```cpp
namespace nosp::spatial {
struct WindowConfig { std::uint32_t k = 3; std::uint32_t halfWidth = 5; bool includeGlobalTop = false; std::uint32_t globalTopCount = 0; };
// mask[c] = 1 when c lies within ±halfWidth offsets (same axis) of a neighbour winner.
void BuildCandidateWindow(std::span<const std::uint16_t> neighbourWinners, const WindowConfig& cfg,
                          std::span<std::uint8_t, 153> mask) noexcept;
}
```
Masked evaluator: `EvaluationResult OptimalSliceEvaluator::EvaluateMasked(..., std::span<const std::uint8_t> mask)`, which leaves non-masked entries at +inf and records `evaluatedCount`.

### 4.4 Baselines (same evaluated budget m per pose)
- **Global-top-m:** the m most frequent training winners.
- **Uniform stride:** every ⌈153/m⌉-th candidate.
- **Full sweep:** ρ = 1 by definition, cost = 153 evaluations (speed reference).

## 5. Staged implementation

### Stage 0: Gate freeze (owner confirms before the first full run)
- **Item 1:** `configs/gate.yaml`. Proposed gate: *"for every seed × held-out split of the multi-shell dataset, the 3-NN window at the frozen W evaluates ≤ 15 % of candidates on average, keeps ρ ≥ 0.97 on ≥ 95 % of non-flat held-out poses, and beats global-top-m at the same budget by ≥ 10 pp; the masked C++ labeller is ≥ 4× faster (p50 wall time per pose) than the full sweep."* W is chosen on the training fold only (the smallest W with ≥ 95 % on training-fold leave-one-out), then frozen.
- **Item 2:** units = 3 datagen seeds (1337, 7331, 9101) × 2 splits (interleaved 10 %, spatial cap holdout D6). `GateSpec(quantifier="every", unit="seed x split", min_units=6, baseline="global-top-m at equal budget", baseline_nested=False, model_scored=False)`.

### Stage 1: Header contracts
- **Item 1:** `PoseKnnIndex` (§4.2), with brute force + KD-tree behind one interface.
- **Item 2:** `CandidateWindow` (§4.3).
- **Item 3:** `OptimalSliceEvaluator::EvaluateMasked` (full mask is bit-identical to `Evaluate`).

### Stage 2: Core algorithms and flow
- **Item 1:** `nosp_knn_warm_start` tool: loads a reference `.nospds` (labelled pool) and a query `.nospds`, builds the index on the pool, then for each query pose builds the window, runs `EvaluateMasked` on the real mesh and rays, and writes CSV `(id, evaluated, cost_masked, cost_full, sah, rho, t_masked_us, t_full_us)`. `--full-reference` also runs the full sweep for parity and timing.
- **Item 2:** Playground flow (`run_flow.py`):
  `01_dataset` (`S.datagen`, 3 seeds, shells `0.4,1,4`; quick = cached single-radius v1000) → `02_offline_window` (`run_script offline_window.py`: W × k sweep from cost vectors, which reproduces the §3 probe) → `03_freeze_w` (W from the training fold) → `04_masked_cpp` (`nosp_knn_warm_start`, held-out split) → `05_baselines` (global-top-m, stride at the same m) → `06_gate` (`ctx.decide_gate(GATE_SPEC.evaluate(rows))`).
- **Item 3:** Report `reports/warm_start_summary.md`: Pareto curve (evaluated fraction against ρ ≥ 0.97 fraction), per-seed table, timing histogram; a copy goes to `.ignore/benchmark_results/knn_warm_start_split_search/`.

### Stage 3: Verification, parity and benchmarking
- **Item 1:** `test_pose_knn_index.cpp`: brute-force parity on 10⁴ random queries; deterministic tie order; `NOSP_EXPECT_NO_ALLOC` on `Query`.
- **Item 2:** `test_candidate_window.cpp`: window clipping at offsets 0 and 50; same-axis only; union of overlapping windows; `globalTopCount` merge.
- **Item 3:** `test_masked_slice_evaluator.cpp`: full mask is bit-identical to `Evaluate` (cost vector and winner); single-candidate mask returns that candidate's exact cost; empty mask reports `evaluatedCount = 0` and +inf.
- **Item 4:** Single-radius cross-check: rerun Stage 2 on the cached v1000 dataset and confirm it reproduces the §3 probe (report only).

## 6. Acceptance criteria
- 3 CTests green, 0 `/W4` warnings; full-mask parity exact.
- Idea 28 `run_all.bat` full ends with exit 0 or 4 (never 3), and integrity is OK.
- Evidence under `.ignore/benchmark_results/knn_warm_start_split_search/` (CSV, summary md, verdict copy).

## 7. Risks
- **Small headroom:** with a 0.56 % median headroom, many poses are flat and pass trivially. That is why the gate counts non-flat poses only (D4); the report shows both.
- **Probe vs gate dataset:** the §3 probe used a single orbit radius, while the gate runs on multi-shell data (D5). The W chosen there may differ from the probe's.
- **Timing noise:** report p50/p95 over ≥ 3 repetitions and record AC power (as other timed ideas do).

## 8. Follow-ups
- Tier 1 of `onion-operational-inference-layer`: replace golden-section refit with a kNN window search.
- Use the warm-start labeller inside `collection-campaign-runner` to cut campaign time.
