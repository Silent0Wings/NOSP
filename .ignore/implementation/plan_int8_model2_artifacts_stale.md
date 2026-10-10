# Implementation Plan: Refresh or Remove Stale INT8 Model 2 Artifacts

**Feature Name:** `int8-model2-artifacts-stale`
**Plan Status:** 🟡 Planned
**Target Files:**
- `assets/neural/int8/` (`nosp_model2_lut_int8.onnx`, `nosp_model2_lut_int8_static.onnx`, `quantization_report.json`)
- `tools/training/quantize_onnx.py` (read-only unless a spec-path bug blocks the refresh)
- `assets/neural/nosp_model2_lut.onnx` (current fp32 reference — read-only)
**Architectural References:**
- Backlog entries: `int8-model2-artifacts-stale` in `.ignore/todo/todo.md` and mirrored in `.ignore/todo/todo_models_ml.md` (Follow-ups 2026-10-06 block)
- `.agents/AGENTS.md` — "Directory Roles & Boundaries" item 3: `assets/neural/` holds trained `.onnx` inference graph artifacts

---

## 1. Problem Statement & Scope

### 1.1 Problem
The quantized derivatives in `assets/neural/int8/` were produced from the OLD 1-output Model 2 graph (files dated 2026-10-02: `nosp_model2_lut_int8.onnx` 5,215 B, `nosp_model2_lut_int8_static.onnx` 8,243 B, `quantization_report.json`), while the fp32 `assets/neural/nosp_model2_lut.onnx` was regenerated on 2026-10-06 as the 2-output graph (`axis_offset`, `view_depth_distance`) at 154,365 B. The int8 files therefore do not structurally match the current contract. The stored report is also stale evidence: `exit_code: 1` with a FAIL verdict (rel_err 0.1986% against `--accuracy-tol 0.0`) and model1 skipped ("no model matched" — no `nosp_model1_general.onnx` exists under `assets/neural/` today). Nothing loads the int8 artifacts at runtime (only the quantizer's own report references them), so this is contract hygiene, not a runtime defect.

### 1.2 Scope
- Decide refresh vs delete, then either regenerate `assets/neural/int8/*` from the current fp32 graphs with a fresh accuracy report, or remove the directory.
- Verify object staleness is detectable (timestamps/report match the current fp32 artifact).
- Confirm and record that no runtime consumer exists.

### 1.3 Non-Goals
- No change to the fp32 graphs, no retraining, no quantization-algorithm work.
- No runtime integration of int8 artifacts (nothing loads them; that is a future feature, not this entry).
- No `CMakeLists.txt` or C++ changes — planning mode.

## 2. Architectural Principles & Golden Rules
- **Artifacts match their sources:** every committed derived graph must be reproducible from the current fp32 artifact with its report.
- **Gate honesty:** the quantizer's exit-code contract (0 = processed/skipped cleanly, 1 = LUT accuracy gate / structural parity / crash) must be respected; never ship a FAIL report as the fresh state.
- **Structural parity first:** io count/name/dtype and dynamic batch dim must match the 2-output contract before accuracy numbers mean anything.
- **Hygiene, not behavior:** nothing consumes these files at runtime — do not create the first consumer in this entry.
- **Reference hygiene:** never cite a path that does not exist — the reference checker counts it as broken.

## 3. Already-Implemented / Baseline State
- `assets/neural/int8/` contains exactly: `nosp_model2_lut_int8.onnx` (5,215 B, 2026-10-02), `nosp_model2_lut_int8_static.onnx` (8,243 B, 2026-10-02), `quantization_report.json` (2026-10-02) — all predating the 2026-10-06 fp32 regeneration.
- `assets/neural/nosp_model2_lut.onnx` (154,365 B, 2026-10-06) is the only fp32 graph present under `assets/neural/`; the report shows `nosp_model1_general.onnx` was skipped as missing.
- `tools/training/quantize_onnx.py`: defaults `DEFAULT_MODELS_DIR = assets/neural`, `DEFAULT_OUT_DIR = assets/neural/int8`, specs `model1/nosp_model1_general.onnx` + `model2/nosp_model2_lut.onnx`; supports `--mode dynamic|static|both`, `--accuracy-tol`, `--quiet`; verifies structural parity and numerical parity (32 deterministic samples) and writes the JSON report plus a table; module docstring documents the exit-code contract.
- The stale report records: model2 dynamic variant rel_err 0.1986% (FAIL at tol 0), speedup_mean 0.908, structural_ok true — but for the OLD graph.
- No runtime loader references `assets/neural/int8/` (entry note; re-verified by grep as Stage 1, Item 1).

## 4. Staged Implementation Breakdown

### Stage 1: Decide Refresh vs Delete
- **Stage 1, Item 1:** Confirm the current fp32 graph's output contract (exactly `axis_logits`-analog outputs `axis_offset` and `view_depth_distance` per the 2-output regeneration) and grep `src/`, `include/nosp/`, `tests/`, and `CMakeLists.txt` for any reference to `assets/neural/int8` — re-verifying the "nothing loads it" baseline before touching files.
- **Stage 1, Item 2:** Make the refresh-vs-delete decision. Scoped default: REFRESH — the quantizer and report machinery exist and the entry's `Done when` prefers "matches the current fp32 graphs (with a fresh accuracy report)"; fall back to DELETE only if the current graph cannot pass the quantizer's structural-parity or accuracy gate.
- **Stage 1, Item 3:** Choose and record the accuracy tolerance for the fresh report (the stale run used `--accuracy-tol 0.0` and therefore FAILed at 0.1986% rel_err): pick a deliberate tolerance that accepts the measured LUT error with margin, and prove the gate still fires by a separate `--accuracy-tol 0` run.

### Stage 2: Regenerate the Artifacts (refresh path)
- **Stage 2, Item 1:** Run `python tools/training/quantize_onnx.py --mode both` to overwrite `assets/neural/int8/nosp_model2_lut_int8.onnx`, `assets/neural/int8/nosp_model2_lut_int8_static.onnx`, and `assets/neural/int8/quantization_report.json` with variants of the CURRENT fp32 graph.
- **Stage 2, Item 2:** Inspect the fresh report: model2 `status: processed`, structural parity OK against the 2-output graph (io count/name/dtype, dynamic batch preserved), and `size_bytes_before` equal to the current fp32 file size (154,365 B) — the objective staleness detector.
- **Stage 2, Item 3:** Record the verdict numbers (max/mean/rel error, latency) in the report; model1 continues to skip cleanly (its fp32 artifact is absent) per the exit-code contract.

### Stage 3: Verification
- **Stage 3, Item 1:** Fresh `quantization_report.json` shows `exit_code: 0`, and both int8 files have modification times strictly newer than `assets/neural/nosp_model2_lut.onnx`.
- **Stage 3, Item 2:** Re-run the consumer grep from Stage 1, Item 1 — still zero runtime references — and note in the report/plan Execution Status that these artifacts remain non-load-bearing hygiene.
- **Stage 3, Item 3:** If the DELETE path was chosen instead: `assets/neural/int8/` removed, no file anywhere references the deleted paths, and the regeneration command is documented so the artifacts can be produced on demand.

## 5. Definite Acceptance Criteria
1. `assets/neural/int8/` matches the current fp32 Model 2 graph with a fresh accuracy report, OR the directory is deleted (`Done when`).
2. Fresh report passes: `exit_code: 0`, structural parity OK against the 2-output graph, model2 variant verdict not FAIL at the chosen tolerance.
3. Both int8 artifacts are newer than `assets/neural/nosp_model2_lut.onnx`, and `size_bytes_before` in the report equals the current fp32 file size — staleness is objectively eliminated.
4. The "nothing loads the int8 artifacts at runtime" claim is re-verified by grep and recorded; no new consumer is introduced.
5. No files outside `assets/neural/int8/` are modified (unless a blocking spec-path bug forces a minimal `tools/training/quantize_onnx.py` fix, which must be noted); no C++ or CMake changes.


---

## 6. Validity review (2026-10-10)

1. **Baseline drifted again.** `assets/neural/nosp_model2_lut.onnx` is now 46,804 B dated 2026-10-09 (the plan cites 154,365 B / 2026-10-06), input `camera_pose [1, 28]` (fixed batch of 1, not dynamic), outputs `axis_offset`, `view_depth_distance`, and **no `metadata_props`** (unbound: no `nosp.dataset_sha256`; see `dataset-fingerprint-chain` "Gap"). Acceptance criterion 3 must read "`size_bytes_before` equals the fp32 file's size at run time", and the structural-parity criterion must read "batch dimension equal to the fp32 graph's" (fixed 1), not "dynamic batch preserved".
2. **Provenance must propagate.** A quantized derivative of an unbound graph is itself unbound. Stage 2 gains Item 4: `quantize_onnx.py` copies the fp32 `metadata_props` into both int8 graphs and adds `nosp.quantized_from_sha256`; until `export_model2_onnx.py` stamps provenance, the fresh report must state `binding: UNBOUND` so the artifacts cannot be mistaken for gate-grade. Prefer sequencing this entry after the Model 2 exporter is bound, otherwise the refresh produces a second unbound artifact set.
3. **Tolerance choice (Stage 1, Item 3) must be measured, not picked:** derive it from the LUT's own grid. An int8 error that moves `round(offset·50)` by one step on any of the 32 samples is a structural failure for a memorized LUT; set `--accuracy-tol` to the largest value that keeps the decoded `(axis, step)` identical to fp32 on all samples, and record the decoded-identity check in the report.
