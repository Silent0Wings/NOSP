# Implementation Plan: NOSPNeuralIndex Driven by a Real Predictor (instance culling on bunny instances)

**Feature Name:** `neural-index-real-predictor`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry E18
**Depends on:** `test-scene-generator` (existing open entry: bunny-instance scenes), `runtime-inference-replay-runner` (wired predictor + gating), `partition-target-clarification` (in `spec-contract-reconciliation`)
**Target Files:**
- `include/nosp/spatial/NOSPNeuralIndex.hpp`, `src/spatial/NOSPNeuralIndex.cpp`
- `include/nosp/spatial/DominantAxisIndex.hpp`, `src/spatial/DominantAxisIndex.cpp` (new: the current heuristic, renamed and kept as a baseline)
- `src/spatial/NOSPNeuralIndexDemo.cpp`
- `src/benchmark/BenchmarkMain.cpp` (register both)
- `tests/spatial/test_nosp_neural_index.cpp`, `tests/spatial/test_dominant_axis_index.cpp` (new)

---

## 1. Problem Statement & Scope

### 1.1 Problem
- `NOSPNeuralIndex::SetView` (`src/spatial/NOSPNeuralIndex.cpp:135-163`) picks the dominant component of the view direction and sets `offset = 0.5`. There is no model, no `SplitPredictor` and no controller anywhere in the class.
- The benchmark excludes it (`BenchmarkMain.cpp:18-19`: "deliberately absent: it needs ONNX model files at runtime"). That reason is false today, because the class never loads a model.
- Its demo uses 500 random boxes (`NOSPNeuralIndexDemo.cpp:34-50`).
- **Instance frustum culling, which is the engine's real workload (`partition-target-clarification`), has therefore never been measured with a learned split, or even with the bunny.** The earlier M2 conclusion ("ceiling 0.28%") is about the triangle ray-traversal labeler and does not transfer.

### 1.2 Scope
1. **Rename and preserve the heuristic** as `DominantAxisIndex`, a named baseline in the benchmark.
2. **`NOSPNeuralIndex` takes an injected `SplitPredictor*`** (borrowed, like the controller) plus optional cache/stabilizer. `SetView` encodes the pose → predicts → stabilizes → recomputes the sub-volumes. No predictor installed → `Query` throws `std::logic_error("NOSPNeuralIndex: no predictor installed")` on first use. **No silent heuristic fallback.**
3. **Instance-level labels:** a culling-cost labeler for instance scenes. For each pose and candidate split (axis family to start), cost = number of AABB-frustum tests + number of instances returned per query (the culling analogue of Ct·box + Ci·tri). Write an `.nospinst` dataset so a culling model can be trained. That training is in a follow-up entry; this entry provides the labels and the oracle.
4. **Benchmark:** register `DominantAxisIndex`, `NOSPNeuralIndex` (with the oracle predictor from the labels, then with the trained model when available), and the existing baselines, on bunny-instance scenes from `test-scene-generator` (1k / 10k instances).
5. **Demo:** bunny instances (`test-scene-generator`), with a predictor switch (oracle / model / dominant-axis) and culled-count telemetry.

### 1.3 Non-Goals
- No training of the culling model (a follow-up, created once the labels show headroom).

## 2. Golden Rules
1. **Oracle parity:** the visible set equals `BruteForceIndex` for every predictor (the existing invariant, kept).
2. **Measure the oracle first.** Report the instance-culling oracle headroom vs the dominant-axis and SAH-style baselines before any model is trained. This is the headroom pre-check applied to the culling problem.
3. **The name matches the behaviour.**

## 3. Baseline State (verified 2026-10-06)
- `IViewDependent { SetView, SetSplit }`, the view-depth mode, and generation-stamp dedup are already in place (`NOSPNeuralIndex.hpp:15-24,36-136`).
- `tests/spatial/test_nosp_neural_index.cpp` asserts BruteForce parity.

## 4. Implementation Stages
1. Extract `DominantAxisIndex` (behaviour bit-identical to today's `SetView`).
2. Predictor injection + the no-predictor error.
3. The instance culling-cost labeler + `.nospinst` writer.
4. An oracle predictor reading `.nospinst`; benchmark registration.
5. Demo migration to bunny instances.

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| G | `test_dominant_axis_index.cpp :: identical_to_legacy_setview` | for 64 poses, the split and query results are identical to the pre-change `NOSPNeuralIndex` |
| U | `test_nosp_neural_index.cpp :: uses_injected_predictor` | a fake predictor returning (axis 2, 0.3) → `GetActiveSplit()` == (2, 0.3) after `SetView` |
| N | `... :: no_predictor_throws` | `Query` without a predictor → `std::logic_error` |
| G | `... :: parity_all_predictors` | oracle/fake/dominant: the visible set equals `BruteForceIndex` on 1k bunny instances × 64 frusta |
| U | `test_instance_labeler.cpp :: culling_cost_counts` | hand-built 8-instance scene → exact AABB-test and returned counts per candidate |
| U | `... :: oracle_le_all_candidates` | the oracle cost ≤ every candidate cost per pose |
| D | `... :: nospinst_thread_invariant` | 1 vs N threads → identical bytes |
| I | benchmark run (`nosp_benchmark --scenario bunny_instances_10k`) | the report contains DominantAxis, NOSP-oracle and the baselines |
| E | `.ignore/benchmark_results/instance_culling_headroom_bunny.md` | the oracle vs dominant-axis vs baselines culling cost |

## 6. Risks & Mitigations
- **API break for callers relying on `SetView`'s heuristic.** They move to `DominantAxisIndex`; grep the callers (demo, tests) and migrate them in the same change.

## 7. Verification Commands
```
ctest --test-dir build -C Release -R "neural_index|dominant_axis|instance_labeler" --output-on-failure
```

## 8. Done When
- `NOSPNeuralIndex` contains a predictor or refuses to run, the heuristic is an honestly named baseline, and the instance-culling oracle headroom on bunny instances is measured and published.
