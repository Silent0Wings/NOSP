# Implementation Plan: End-to-End Pipeline Acceptance Suite (`pipeline_e2e`)

**Feature Name:** `pipeline-e2e-acceptance-suite`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry F19
**Depends on:** `pipeline-runner-orchestrator` (drives it); extends as A1–E18 land (each new stage adds its rows)
**Target Files:**
- `tools/pipeline/tests/test_e2e.py` (new), `CMakeLists.txt` (CTest label `pipeline_e2e`, opt-in via `-DNOSP_E2E=ON` because it needs the venv + bunny)
- `tools/pipeline/tests/fixtures/` (tiny tampered artifacts are generated at test time, not committed)

---

## 1. Problem Statement & Scope

### 1.1 Problem
Every failure found on 2026-10-06 sat **between** components, and every unit suite was green:
- the CLI used a different scene from the one the M1 gate names;
- the training manifest silently recorded `exists: false`;
- a checkpoint was evaluated against a dataset it was not trained on;
- a training script exited 0 without training;
- runtime gating components were never connected.

Unit tests cannot catch this class of defect. A suite that runs the real chain on the real mesh at small scale can.

### 1.2 Scope
`pytest tools/pipeline/tests/test_e2e.py` (≈ 5–10 min in Release) executes the orchestrator on the **bunny** at a tiny scale (32 views, 16×16 rays, families axis + view_depth + camera_frame, 1 seed, 3 epochs) and asserts the following.

**Positive chain**
1. Every stage exits 0; `pipeline_manifest.json` lists stages 1–10.
2. The mesh sha equals `kBunnyAssetSha256` at stage 1 **and** inside the dataset provenance **and** inside the training manifest **and** in the ONNX metadata **and** in the eval report's Provenance table.
3. The dataset record count is 32; the `.nospfam` family table lists the 3 requested families.
4. `nosp_collection_viewer --verify-all` on the produced dataset: all MATCH.
5. The eval report has baseline rows and fingerprint MATCH.
6. The runtime replay `static` path: 1 inference total.

**Determinism**

7. Running the pipeline twice into two run dirs gives byte-identical dataset, `.nospfam`, audit CSV and family-compare CSV. Training artifacts are compared on metrics within tolerance, because torch CPU determinism is enforced but the comparison is done on numbers, not bytes.

**Negative (each must fail with its designed exit code and message)**

8. Missing mesh → `verify-mesh` fails (exit 2), and no later stage runs.
9. A tampered dataset (1 byte) between `collect` and `train` → the orchestrator detects the hash break.
10. A checkpoint from run A + a dataset from run B → `predict` exits 4.
11. An audit fixture with `NOTHING TO LEARN` → the pipeline stops before `train`.
12. The ONNX file replaced by a Model 2 LUT file → `runtime-replay` exits 2 (contract).
13. Placeholder lint: injecting `StubPredictor` into a scanned temp source → the lint fails.

**Anti-gaming**

14. Grep of the produced eval report: no "FORENSIC" verdict; and no additive offset correction in the prediction path (shared check with `m2-rerun-on-bunny`).

### 1.3 Non-Goals
- Not a performance benchmark. Timings are recorded, not gated.

## 2. Golden Rules
1. **Real mesh, real tools.** No mocks in this suite. The point is the seams.
2. **Every negative case asserts the specific exit code and a message substring**, so a different failure cannot satisfy the test.
3. **Opt-in but mandatory before ticking.** No entry in this section may be ticked unless `pipeline_e2e` passes on the closing commit (recorded in the entry's evidence line).

## 3. Baseline State (verified 2026-10-06)
- CTest has 57 suites (`todo.md`, "Full suite 57/57 CTest green"), all unit/integration per module. No cross-tool suite exists.

## 4. Implementation Stages
1. The harness: temp run dirs, an orchestrator invocation helper, artifact hashing.
2. The positive chain (assertions 1–6), growing as the stages land (each assertion is skipped **with the owning entry id** until that entry closes; the skip list must shrink to zero).
3. Determinism (7).
4. Negative and anti-gaming (8–14).
5. CMake registration under `NOSP_E2E`; documented in `scripts/README.md`.

## 5. Heightened Test Protocol (meta: the suite tests itself)
| HTP | Test | Exact assertion |
|---|---|---|
| U | `test_e2e.py :: skip_list_names_owners` | every skipped assertion carries an entry id that exists in `todo.md` and is still open |
| N | `... :: closed_entry_cannot_skip` | if the owning entry is ticked `[x]`, its assertion may not be skipped (the test fails) |
| G | `... :: no_mocks_in_suite` | static check: the file imports no `unittest.mock` / `pytest-mock` |
| D | assertion 7 | as above |
| E | the evidence line in each A1–E18 entry | "pipeline_e2e PASS at <commit>" |

## 6. Risks & Mitigations
- **Runtime of 5–10 min.** Opt-in label; run before ticking entries and nightly, not on every build.
- **Environment drift (venv, ORT DLLs).** The suite prints the tool versions and fails on missing tools rather than skipping.

## 7. Verification Commands
```
cmake -B build -DNOSP_E2E=ON
ctest --test-dir build -C Release -L pipeline_e2e --output-on-failure
```

## 8. Done When
- All 14 assertions run (no skips) and pass on the bunny; the suite is the required closing check for every entry in this section.

## 9. Plan Review (2026-10-10, planning pass; no code changed)
- **RESOLVED 2026-10-16** (probe: `ls tools/pipeline/run.py scripts/nosp_pipeline.ps1` -> both exist; CTest `pipeline_orchestrator`). Was: **Blocked:** `pipeline-runner-orchestrator` is open; `tools/pipeline/` and `scripts/nosp_pipeline.ps1` do not exist. Record the orchestrator's run-dir layout and artifact names before writing any assertion.
- **Gate corrections:** assertion 4 must use the real flag `--verify-all-levels` (`src/render/example/ExampleShell.cpp`); assertion 7's training comparison is exact byte equality of the metrics JSON on CPU with deterministic algorithms, and any tolerance is declared with its reason before the run; assertion 5 records the eval quality verdict as data and never gates on it (3 epochs may legitimately FAIL).
- **No fabricated inputs:** `NOTHING TO LEARN` is produced by running the real audit on the real bunny dataset with an extreme threshold override, not a hand-written CSV; the wrong-ONNX-contract case uses the provenance-stamped Model 2 from `m2-rerun-on-bunny`, not the repo-root LUT file of unknown origin; the tamper byte is inside a CRC-covered payload region.
- **Unmeasured:** the 5–10 min runtime; measure one tiny run and set `TIMEOUT` from it.
- Verified: `DatasetProvenance` carries no timestamp (`DatasetProvenance.hpp:17`), so byte-identical datasets are achievable. The nested sub-tasks live in `todo_benchmarking.md`.
