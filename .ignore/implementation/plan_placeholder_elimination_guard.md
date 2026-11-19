# Implementation Plan: Placeholder Elimination + Regression Guard

**Feature Name:** `placeholder-elimination-guard`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry E17
**Depends on:** `bunny-loader-duplication-in-demos` (existing open entry: the eight private loaders), `bunny-ground-truth-dataset` (datagen), `runtime-inference-replay-runner` (stub predictor)
**Target Files:**
- `tests/lint/test_no_placeholders.py` (new; registered in CTest via the Python venv) and `tests/lint/placeholder_allowlist.txt` (new)
- `src/spatial/HeadroomEvaluatorDemo.cpp` (replace synthetic mode with dataset mode)
- `src/spatial/NOSPNeuralIndexDemo.cpp` (bunny instances instead of 500 random boxes; see `neural-index-real-predictor`)
- Repository root: `generate_dummy_onnx.py`, `create_simple_onnx.py`, `create_valid_onnx.py`, `create_correct_onnx.py`, `create_torch_onnx.py`, `test_onnx_validation.py` (move under `tools/training/legacy/` or delete, after checking what produced `assets/neural/nosp_model2_lut.onnx`)
- `scripts/train_models.ps1` (handled by `pipeline-runner-orchestrator`; the guard asserts it)

---

## 1. Problem Statement & Scope

### 1.1 Problem
Placeholders are spread through the code paths the user runs, and several fail silently:

> **Historical table (owner ruling 2026-11-06, owner_decisions.md round 5).** This is the 2026-10-06 inventory and lists items removed since. The current inventory is the 6-entry `tests/lint/placeholder_allowlist.txt`, which `placeholder_guard_lint` enforces in CI; the table is not refreshed.

| Placeholder | Where (verified 2026-10-06) | Effect |
|---|---|---|
| Synthetic two-cluster scene in the dataset CLI | `DatagenMain.cpp:223-224` | The M1 dataset is not the bunny |
| `LoadBunnyOrSyntheticScene()`, 8 private copies with synthetic fallback | `OrbitRigDemo`, `ViewpointProfilerDemo`, `NeuralRuntimeDemo`, `PartitionGizmoDemo`, `TelemetryHudDemo`, `MeshSplitterDemo`, `OptimalSliceEvaluatorDemo`, `OrientedSplitDemo` | A missing asset silently shows other geometry (`bunny-loader-duplication-in-demos`) |
| `StubPredictor` (sin/hash) | `NeuralRuntimeDemo.cpp:92-115` | The "neural" runtime demo has no model |
| Dominant-axis heuristic inside a class named Neural | `NOSPNeuralIndex.cpp:135-163` | Labeled neural, contains no network |
| 500 random boxes | `NOSPNeuralIndexDemo.cpp:34-50` | Instance culling never shown on the bunny |
| `SynthesizeData` "Synthetic Data Mode" | `HeadroomEvaluatorDemo.cpp:27-60` | The headroom demo never shows real labels |
| Dummy-ONNX generators at the repo root | `generate_dummy_onnx.py`, `create_*_onnx.py` | Unknown whether `assets/neural/nosp_model2_lut.onnx` is trained or a dummy |
| Silent-success training script | `scripts/train_models.ps1` (missing `export_onnx.py` → exit 0) | "Training" reports success without running |
| Silent synthetic-training default (added 2026-10-10) | `tools/training/train_model1.py` CLI + `train()` (`synthetic or not dataset_path`) | A missing `--dataset` trained on `generate_synthetic_dataset(600)`. **Resolved** by `train-model1-silent-synthetic-default` (exclusive required `--dataset`/`--synthetic`, synthetic barred from `assets/neural/`) |

### 1.2 Scope
1. **Inventory and fix each row** (directly, or by pointing to the owning entry), so that at closure no runtime, demo or CLI path uses a placeholder.
2. **A lint test** (`test_no_placeholders.py`, CTest label `lint`) that scans `src/`, `include/`, `scripts/`, `tools/` (excluding `tests/`, `.venv`, `external/`) for:
   - identifiers `GenerateSyntheticScene`, `BuildSyntheticScene`, `SynthesizeData`, `StubPredictor`, `LoadBunnyOrSyntheticScene`, `Dummy`, `dummy_onnx`;
   - strings `not yet scaffolded`, `Synthetic Data Mode`, `placeholder`, `TODO: real model`;
   - the silent synthetic default `synthetic=args.synthetic or` / `synthetic or not dataset_path` (resolved 2026-10-10; the pattern guards against regressions);
   - private OBJ parsers: a regex for `sscanf\(.*"%f %f %f"` outside `src/render/MeshAsset.cpp`.

   Every hit must be listed in `placeholder_allowlist.txt` as `path:identifier — justification — owning entry`. Unlisted hits fail; allowlisted lines whose hit is gone also fail (stale allowlist).
3. **An ONNX provenance check:** every `.onnx` under `assets/neural/` must carry `nosp.checkpoint_sha256` + `nosp.dataset_sha256` metadata (from `dataset-fingerprint-chain`), or be listed in the allowlist as legacy, with a pointer to a deletion entry.
4. **Retire the root-level ONNX scripts.** Determine which one produced `nosp_model2_lut.onnx` (compare its graph/initializer shapes with each script's output); record the finding in the entry's evidence; move the scripts to `tools/training/legacy/` with a README, or delete them.

### 1.3 Non-Goals
- `GenerateSyntheticScene` stays as a library function **for unit tests** (allowlisted under `src/spatial/BatchDataCollector.cpp` with the justification "unit-test fixture; not reachable from any CLI or demo"). The lint asserts it has no caller outside `tests/`.

## 2. Golden Rules
1. **Fail loudly.** A missing real asset is an error screen and a non-zero exit, never a substitution.
2. **The allowlist is the exception register.** Each line names an owning entry, so placeholders are tracked work rather than forgotten debris.
3. **A "neural" name implies a model.** A class or demo whose name says neural must either run a model or be renamed (`neural-index-real-predictor`).

## 3. Baseline State (verified 2026-10-06)
- `MeshAsset::LoadBunnyMesh()` (`include/nosp/render/MeshAsset.hpp:143`) is the canonical loader that demos should use.
- No lint suite exists under `tests/`.

## 4. Implementation Stages
1. Write the lint + the initial allowlist (every current hit, each mapped to its owning entry). The test passes on day one only because everything is allowlisted. This makes the debt visible and versioned.
2. Burn down the allowlist row by row as the owning entries close; the HeadroomEvaluatorDemo and root-script rows are owned here.
3. `HeadroomEvaluatorDemo`: replace `SynthesizeData` with `--dataset` + `--predictions` loading (the same files `nosp_eval` reads); without them → an error screen.
4. The ONNX provenance check + root-script retirement.
5. Closure: the allowlist contains only the justified unit-test fixture line(s).

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_no_placeholders.py :: detects_seeded_violation` | a temp file containing `StubPredictor` inside a scanned dir → the scan reports it |
| U | `... :: ignores_tests_dir` | the same identifier under `tests/` → not reported |
| N | `... :: unlisted_hit_fails` | a hit absent from the allowlist → test failure naming file:line |
| N | `... :: stale_allowlist_fails` | an allowlist line with no matching hit → failure ("stale exception") |
| N | `... :: allowlist_requires_owner` | an allowlist line without an owning entry id → failure |
| G | `... :: generate_synthetic_scene_test_only` | no caller of `GenerateSyntheticScene` outside `tests/` |
| G | `... :: no_private_obj_parsers` | the `sscanf "%f %f %f"` pattern only in `MeshAsset.cpp` |
| G | `... :: onnx_assets_have_provenance` | every `assets/neural/**/*.onnx` has both metadata keys or a legacy allowlist line |
| N | `HeadroomEvaluatorDemo --smoke` without `--dataset` | exit 2 with a message (was: rendered synthetic data) |
| V | the `--smoke` CTest for every demo touched | exit 0 when the bunny is present |
| E | the entry's evidence line | the allowlist size at open vs at close, and the ONNX-provenance finding for `nosp_model2_lut.onnx` |

## 6. Risks & Mitigations
- **False positives on the word "placeholder" in comments.** Match comments too; the allowlist absorbs legitimate uses with justifications (that is the point of a register).

## 7. Verification Commands
```
ctest --test-dir build -C Release -L lint --output-on-failure
tools\training\.venv\Scripts\python -m pytest tests/lint -q
```

## 8. Done When
- No runtime, demo, CLI or script path uses synthetic geometry, a stub model, or silent success. The lint enforces this, and its allowlist contains only justified unit-test fixtures.
