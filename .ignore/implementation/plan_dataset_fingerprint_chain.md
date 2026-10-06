# Implementation Plan: End-to-End Artifact Fingerprint Chain

**Feature Name:** `dataset-fingerprint-chain`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry A2
**Depends on:** `bunny-ground-truth-dataset` (provides the dataset sidecar that the chain starts from)
**Target Files:**
- `tools/training/nosp_train/experiment.py` (manifest path resolution + fingerprint fields)
- `tools/training/export_predictions.py` (refuse a mismatched checkpoint/dataset pair; write fingerprints into the CSV header)
- `tools/training/train_model1.py`, `tools/training/export_model2_onnx.py` (ONNX metadata_props carry the checkpoint fingerprint)
- `src/tools/HeadroomEvaluator.cpp`, `src/spatial/HeadroomEvaluator.cpp` (`nosp_eval`: parse and verify the CSV's `dataset_crc32` / `dataset_sha256`)
- `tools/training/tests/test_fingerprint_chain.py` (new), `tests/spatial/test_headroom_evaluator.cpp`

---

## 1. Problem Statement & Scope

### 1.1 Problem
M2 graded a checkpoint against a dataset it was not trained on, and nothing stopped it:
- Checkpoint `.ignore/training_runs/model1_generalizer_20261002-211128` was created 2026-10-02T21:11. At that time the dataset path held the **v1, 64-triangle** synthetic file (CRC `0x3A9793EA`; `m1_dataset_5000_provenance.md` §"Known drift").
- The file was regenerated 2026-10-06 03:55 as **v2, 600-triangle** (CRC `0xA184FB77`), and M2 predictions were scored against the v2 labels.
- The run's `manifest.json` records `"dataset": {"path": ..., "exists": false}` with no hash. Cause: `experiment.py:224-235` checks `Path(path).is_file()` relative to the **current working directory** (the run was launched from `tools/training`, see `acceptance.json` `run_dir: "..\\..\\.ignore\\..."`), while the data loader resolves the same relative path against the repo root. So the manifest silently recorded nothing.
- `export_predictions.py` writes `dataset=... crc32=0xa184fb77` into the CSV header, which is the *evaluation* dataset's CRC, not the *training* dataset's. Nothing compares the two.

The measured "systematic −0.019 offset bias" (`model1-offset-head-systematic-low-bias`) may be exactly this train/eval drift.

### 1.2 Scope
A chain in which each artifact records its parent's fingerprint, and each consumer verifies it:
```
mesh sha256 ─► dataset (.nospds + provenance.json: payload_crc32, file sha256)
            ─► training run manifest.json (dataset sha256, crc32, mesh sha256)
            ─► checkpoint meta (manifest sha256 — already attached via CheckpointStore.attach)
            ─► ONNX metadata_props (checkpoint sha256, dataset sha256)
            ─► predictions CSV header (checkpoint dataset sha256 AND eval dataset sha256)
            ─► nosp_eval report (both, plus verdict "fingerprint: MATCH/MISMATCH")
```

### 1.3 Non-Goals
- No content-addressed artifact store; paths stay as they are.
- No retroactive re-signing of the 22 historical runs. They are marked **unbound** (they have no dataset hash) and cannot be used for gated evaluation without `--allow-unbound-forensics`, which also stamps the report "FORENSIC — NOT A GATE RESULT".

## 2. Golden Rules
1. **Resolve every relative path against the repo root**, never against the cwd. Use one helper (`repo_path(p)`) shared by the loader and the manifest, so they cannot disagree again.
2. **Missing is failure.** `exists: false` in a manifest is a hard training error ("dataset not found at resolved path X"), not a recorded fact.
3. **The consumer verifies.** `export_predictions` and `nosp_eval` both refuse a mismatch (exit code 4, distinct from gate-fail 1) unless the explicit forensic flag is set.
4. **The gate never runs on forensic input.** `--allow-unbound-forensics` forces the report verdict to `FORENSIC` and exit code 3, never 0.

## 3. Baseline State (verified 2026-10-06)
- `experiment.py:18` already documents "dataset manifest (manifest.json: sha256 + size + record count)". The implementation computes sha256 only when `is_file()` is true (`:228-235`), so the design is right and the resolution is wrong.
- `CheckpointStore.attach(config_sha256, manifest_sha256)` (`experiment.py:333-349`) already ties a checkpoint to its manifest hash.
- `export_predictions.py:112-166` loads `best.npz` and its meta, but does not read the run's manifest.
- `nosp_eval` reads the `#`-comment header lines of the CSV (`m2_predictions_*.csv:1-8`) but only for display.

## 4. Implementation Stages
1. `repo_path()` helper in `nosp_train/experiment.py`. Use it in `dataset manifest` and in `dataset_preprocessor.read_dataset` callers. Unit test: launched from `tools/training` and from the repo root gives the same absolute path and the same sha.
2. Manifest gains `crc32` (from the header), `mesh_sha256` and `provenance_sha256` (from the sidecar). If `exists` is false, training raises.
3. `export_predictions.py`: load `run_dir/manifest.json`, compare `dataset.sha256` with the sha of `--dataset`. Mismatch → exit 4 with a two-line diff (trained-on vs evaluating-on). Write both into the CSV header as `train_dataset_sha256=` / `eval_dataset_sha256=`.
4. ONNX exporters: add `metadata_props` `nosp.checkpoint_sha256`, `nosp.dataset_sha256`, `nosp.mesh_sha256`.
5. `nosp_eval`: parse the two header keys. If either is missing or they differ → exit 4 and write the report with verdict `FINGERPRINT MISMATCH`. Add a "Provenance" table to the report.
6. Mark the 22 historical runs: write `.ignore/training_runs/UNBOUND_RUNS.md` listing each run dir and the reason ("manifest dataset.exists=false; no dataset hash recorded").

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_fingerprint_chain.py :: repo_path_cwd_independent` | `os.chdir(tools/training)` and `os.chdir(repo)` → same resolved path and same sha256 |
| U | `... :: manifest_records_hash` | training a 1-epoch run on a 64-record fixture writes `exists: true`, sha256, crc32, mesh_sha256 |
| N | `... :: manifest_missing_dataset_raises` | nonexistent dataset → training raises before epoch 1, and no run dir is left behind |
| N | `... :: export_refuses_mismatch` | **the exact M2 failure, reproduced**: train on fixture A, export against fixture B → exit 4, stderr names both shas |
| N | `test_headroom_evaluator.cpp :: eval_refuses_missing_fingerprint` | a CSV without `train_dataset_sha256` → exit 4, report verdict `FINGERPRINT MISMATCH` |
| N | `... :: eval_refuses_mismatched_fingerprint` | train ≠ eval sha → exit 4 |
| G | `... :: forensic_flag_never_passes` | `--allow-unbound-forensics` with predictions that would pass → exit 3, verdict `FORENSIC` |
| D | `test_fingerprint_chain.py :: chain_stable_across_reruns` | rerunning export on the same checkpoint and dataset → identical header lines except `generated_utc` |
| I | `... :: full_chain_on_fixture` | dataset → train (1 epoch) → export ONNX → export predictions → `nosp_eval`: every artifact names the same dataset sha and the report says `MATCH` |
| E | `.ignore/training_runs/UNBOUND_RUNS.md` | lists all 22 historical runs with the reason |

## 6. Risks & Mitigations
- **Breaking existing scripts that call `export_predictions` with defaults.** The defaults point at the 2026-10-02 runs, which become unbound, so they will now fail loudly. That is intended: update the defaults in `m2-rerun-on-bunny`.
- **Hashing a large dataset each time.** It is 3.4 MB, so this is negligible.

## 7. Verification Commands
```
tools\training\.venv\Scripts\python -m pytest tools/training/tests/test_fingerprint_chain.py -q
ctest --test-dir build -C Release -R headroom --output-on-failure
```

## 8. Done When
- Reproducing the M2 situation (checkpoint trained on dataset A, evaluated on dataset B) fails at export **and** at eval with exit 4.
- Every gated `nosp_eval` report carries a Provenance table that ends in `MATCH`.
