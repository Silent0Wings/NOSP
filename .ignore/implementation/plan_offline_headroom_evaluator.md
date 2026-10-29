# Implementation Plan: Offline headroom evaluator (`nosp_eval`)

**Feature Name:** `offline-headroom-evaluator`
**Plan Status:** 🟡 Built, two sub-tasks open (backfilled 2026-10-28; this plan records what ALREADY exists in code and what the backlog entry itself records, it invents no results)
**Backlog entry:** `.ignore/todo/todo.md` (`offline-headroom-evaluator`, line ~1662; Difficulty: Medium, Effort: Medium)
**Depends on:** `split-constrained-bvh-builder`, `viewpoint-metric-profiler`, `model1-generalizer`
**Spec:** `.ignore/Spatial partitioning/supervised_brute_force_search_pipeline.md` section 5
**Target Files (all exist):**
- `include/nosp/spatial/HeadroomEvaluator.hpp`, `src/spatial/HeadroomEvaluator.cpp` (library)
- `src/tools/HeadroomEvaluator.cpp` (the `nosp_eval` CLI, `main` at `:375`)
- `include/nosp/spatial/HeadroomAudit.hpp`, `src/spatial/HeadroomAudit.cpp` (dataset-level headroom audit used by the CLI)
- `tests/spatial/test_headroom_evaluator.cpp` (CTest `headroom_evaluator`, `CMakeLists.txt:4229-4241`)
- CMake target `nosp_eval` (`CMakeLists.txt:3400-3416`)

---

## 1. Problem Statement & Scope
### 1.1 Problem
Decide offline, without ONNX Runtime in the loop, whether a predicted split recovers at least 85 percent of the SAH-to-optimum headroom on held-out views: eta = (C_SAH - C_pred) / (C_SAH - C_opt).

### 1.2 Scope
In: predictions CSV ingest, join with the dataset by `viewId`, eta metrics, gate verdict, markdown report, exit codes. Out: producing predictions (`tools/training/export_predictions.py`), the dataset itself (`plan_dataset_schema_contract.md`), fingerprint chain internals (`plan_dataset_fingerprint_chain.md`).

## 2. Architectural Principles & Golden Rules
1. **Python keeps ORT out of the loop.** Input is a HEADERLESS CSV `viewId,axis,offset` (`src/tools/HeadroomEvaluator.cpp:77-82`; parsed by `HeadroomEvaluator::ParsePredictionsCsv`, `src/spatial/HeadroomEvaluator.cpp:266`).
2. **Two reported populations, no silent filter:** (a) every matched held-out view = the gate population; (b) views with headroom >= `--min-headroom-pct` (header comment `src/tools/HeadroomEvaluator.cpp:7-14`).
3. **The report is written even when the gate fails** (exit 1), and a refused dataset is never gated (exit 3).

## 3. Already-Implemented / Baseline State (read from code 2026-10-28)
| Item | Where |
|---|---|
| Data types | `PredictionRecord` (`HeadroomEvaluator.hpp:14`), `GroundTruthViewRecord` with `candidateCosts[153]` (`:21`), `HeadroomMetrics` incl. `etaPooled`, `costRatio`, `meanEta`, `medianEta`, `p10Eta`, `p90Eta`, `regressionCount`, `flatGuardedCount`, `passesGate` (`:31`) |
| Per-view eta | `HeadroomEvaluator::ComputeEta` (`src/spatial/HeadroomEvaluator.cpp:21`, with flat-view guard overload `:33`) |
| Prediction cost | `LookupCandidateCost` snaps (axis, offset) to the precomputed 153-slot cost vector (`src/spatial/HeadroomEvaluator.cpp:42`); used in `Evaluate` at `:82` |
| Aggregation and gate | `HeadroomEvaluator::Evaluate` (`src/spatial/HeadroomEvaluator.cpp:50`) |
| Eta conditioning table | `ComputeEtaConditioning` (`src/spatial/HeadroomEvaluator.cpp:194`) |
| CLI exit codes | 0 gate passes, 1 gate fails, 2 usage, 3 I/O / parse / refused dataset / zero matched views (header comment `src/tools/HeadroomEvaluator.cpp:16-21`); 4 fingerprint mismatch and 6 forensic run per usage text (`:98-99`) |
| Dataset refusal | `DatasetFile::Read` failure returns 3 (`src/tools/HeadroomEvaluator.cpp:382-389`) |
| Fingerprint binding | `CheckBinding` (`:338`), `--allow-unbound-forensics` stamps the report FORENSIC |
| Headroom audit | `AuditHeadroom` (`HeadroomAudit.hpp:91`), `OracleRatioStats` (`:82`), `FixedCellProfile` (`:88`) |
| Tests | `tests/spatial/test_headroom_evaluator.cpp`: `TestEtaComputation:40`, `TestCandidateCostLookup:57`, `TestStatisticalAggregationAndGate:76`, `TestCsvParsing:122`, `TestMarkdownReportFormatting:146`, `TestEtaConditioningFixture:172` |

### 3.1 Backlog sub-task status as recorded in the entry (not re-measured here)
- `prediction-ingest`, `efficiency-ratio`, `distribution-report`: ticked.
- `re-scoring`: open by design. The CLI does a table lookup (`LookupCandidateCost`), not `BuildWithSplit` + `TraceRaySet` with the continuous `t`; the lookup is exact for the stored grid but snaps to the 0.02 grid.
- `baseline-rows`: open in the entry; the CLI carries a "Baseline rows on the SAME views" block (`src/tools/HeadroomEvaluator.cpp:500`) whose coverage should be compared with the entry (owner: `headroom-ceiling-precheck`).
- The M2 verdict (FAIL on both splits) is recorded in the entry's Result block dated 2026-10-06; this plan neither repeats nor refreshes those numbers.

## 4. Staged Implementation Breakdown
Open work only: (1) decide whether continuous-`t` re-scoring is required; if so add a path that calls `BuildWithSplit` + `TraceRaySet` and keep the lookup as the fast path. (2) Reconcile `baseline-rows` with the existing block at `:500`.

## 5. HTP Test Matrix (existing coverage only)
| Cat | Test | Assertion |
|---|---|---|
| I | `headroom_evaluator` / `TestStatisticalAggregationAndGate` | pooled eta and gate verdict on a fixed fixture |
| I | `TestEtaConditioningFixture` | conditioning rows on a fixed fixture |
| N | `TestCsvParsing` | malformed / headerless CSV handling |
| E | `TestMarkdownReportFormatting` | report text |

## 6. Risks
1. Snap-to-grid scoring can differ from continuous-`t` scoring for off-grid predictions.
2. Exit code 1 (gate fail) and 3 (refused input) must stay distinct for scripts that branch on them.

## 7. Verification Commands
```bash
ctest --test-dir build -R headroom_evaluator --output-on-failure
build/bin/nosp_eval.exe --dataset <set.nospds> --predictions <preds.csv> --out <report.md>
```

## 8. Definite Acceptance Criteria
- The M2 gate is evaluated on the interleaved and cap-holdout splits and the result is recorded even when it fails (recorded as satisfied in the entry, 2026-10-06).
