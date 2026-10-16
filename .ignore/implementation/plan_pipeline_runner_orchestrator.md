# Implementation Plan: Pipeline Runner Orchestrator (one command, staged, manifest-chained)

**Feature Name:** `pipeline-runner-orchestrator`
**Plan Status:** 🟡 Implemented and tested (2026-10-16); open: the full-size bunny run
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry D13
**Depends on:** `bunny-ground-truth-dataset`, `dataset-fingerprint-chain`, `headroom-ceiling-precheck` (stages they own); viewers D14–D16 for `--visual`
**Target Files:**
- `tools/pipeline/run.py`, `tools/pipeline/stages.py`, `tools/pipeline/manifest.py` (new)
- `scripts/nosp_pipeline.ps1`, `scripts/nosp_pipeline.bat` (new thin wrappers)
- `scripts/train_models.ps1` (replace with a deprecation shim that forwards to the orchestrator)
- `tools/pipeline/tests/test_orchestrator.py` (new)
- `scripts/README.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
There is no runner that executes the research pipeline end to end. Each step is a separately invoked executable or script, with hand-copied paths, and the existing script is a placeholder that reports success:
- `scripts/train_models.ps1` looks for `tools\training\export_onnx.py`. That file does not exist, so the script prints "not yet scaffolded" and **exits 0**. It also calls `model2_learned_lut.py`, which does not exist either (verified 2026-10-06: `ls tools/training`).
- The M2 evaluation was assembled by hand from `nosp_datagen`, `model1_generalizer.py`, `export_predictions.py` and `nosp_eval`, plus four ad-hoc scripts left in `build/` (`m2_rescope_metrics.py`, `m2_gap_decomposition.py`, `m2_cost_surface.py`, `m2_bias_test.py`). The train/eval dataset mismatch went unnoticed because no runner owned the chain.
- The user needs to run each stage, see it, and confirm it visually.

### 1.2 Scope
`scripts\nosp_pipeline.ps1 [-Stages a,b,..] [-Views N] [-Rays M] [-Families ...] [-Visual <stage>] [-RunDir path] [-Resume] [-ForceTrain]`, implemented in `tools/pipeline/run.py`:

| # | Stage | Runs | Produces | Gate |
|---|---|---|---|---|
| 1 | `verify-mesh` | `nosp_datagen --check-mesh` | `mesh.json` (sha, counts, bounds) | the sha equals `kBunnyAssetSha256` or the `--mesh` file's recorded sha |
| 2 | `orbit` | `nosp_orbit_dump` (small new CLI mode, or `nosp_datagen --dump-poses`) | `poses.csv` | count == N; relaxation stats recorded |
| 3 | `collect` | `nosp_datagen` | `dataset.nospds`, `.provenance.json`, `.nospfam` | provenance mesh sha == stage-1 sha |
| 4 | `audit-headroom` | `nosp_headroom_audit` | `audit.md/.csv` | exit 5 stops the pipeline unless `-ForceTrain` |
| 5 | `compare-families` | `nosp_family_compare` | `families.md/.csv` | informational |
| 6 | `train` | `model1_generalizer.py` (3 seeds) | run dirs (bound manifests) | the manifest dataset sha == stage-3 sha |
| 7 | `export` | ONNX export + `onnx_contract` validation | `model1.onnx` | metadata_props carry the checkpoint and dataset shas |
| 8 | `predict` | `export_predictions.py` | `predictions_<split>.csv` | header shas match |
| 9 | `eval` | `nosp_eval` | `m2_gate_<split>.md` | fingerprint MATCH; the gate verdict is recorded (FAIL is a valid outcome, not a pipeline error) |
| 10 | `runtime-replay` | `nosp_runtime_replay` | `replay.csv`, `replay.md` | 0 inferences on the static segment; telemetry present |

- **Run directory** `.ignore/pipeline_runs/<UTC stamp>/` with `pipeline_manifest.json`: per stage {command line, start/end, exit code, input artifact shas, output artifact shas, tool versions (git sha, python, torch, onnxruntime)}.
- **Skip by hash:** with `-Resume`, a stage is skipped only if its inputs' shas and its command line are identical to the recorded ones **and** its outputs still hash to the recorded values.
- **`-Visual <stage>`** launches the matching viewer on that stage's outputs: `orbit|collect` → `nosp_collection_viewer --dataset ...`, `compare-families` → `nosp_split_gallery --dataset ...`, `runtime-replay` → `nosp_runtime_replay --visual`.
- **Retire** `scripts/train_models.ps1`: it now prints a deprecation notice and forwards to `nosp_pipeline.ps1 -Stages train,export`, and it **exits non-zero** if anything it needs is missing.

### 1.3 Non-Goals
- No distributed or cluster execution.
- No new ML. The stages call existing tools.

## 2. Golden Rules
1. **No silent success.** A missing tool, a missing input, or a skipped stage without a recorded reason is a non-zero exit. The orchestrator never prints "not yet scaffolded" and exits 0.
2. **Every stage verifies its inputs' fingerprints** against the upstream stage's recorded outputs, independently of the tools' own checks (defence in depth).
3. **A gate FAIL is data, not an error.** `eval` FAIL exits the pipeline 0 with `"verdict": "FAIL"` recorded. Exit codes ≠ 0 are reserved for pipeline integrity failures.
4. **Reproducible command lines.** Every command is recorded fully expanded, so a stage can be rerun by copy-paste.

## 3. Baseline State (verified 2026-10-06)
- Executables exist: `nosp_datagen`, `nosp_eval` (`CMakeLists.txt:1064,1094`), `nosp_orbit_demo`, `nosp_evaluator_demo`, `nosp_partition_gizmo_demo`, `nosp_neural_runtime_demo`, `nosp_oriented_split_demo`, etc.
- Python env at `tools/training/.venv`.
- `scripts/*.ps1` patterns (build, run_app, run_benchmarks) can be mirrored for the wrapper style.

## 4. Implementation Stages
1. `manifest.py` (sha256 helpers, stage records, atomic JSON write).
2. `stages.py`: one class per stage with `inputs()`, `outputs()`, `command()`, `verify()`.
3. `run.py`: CLI, the stage graph, resume logic, visual launch.
4. PowerShell/batch wrappers; README.
5. `train_models.ps1` deprecation shim.

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_orchestrator.py :: manifest_roundtrip` | write/read stage records; atomic write survives a simulated crash (a temp file is never left as the manifest) |
| U | `... :: stage_graph_order` | `-Stages eval` without upstream outputs → error naming the missing upstream stage |
| N | `... :: missing_tool_is_failure` | PATH without `nosp_datagen` → exit ≠ 0, message names the tool |
| N | `... :: tampered_artifact_detected_on_resume` | flip 1 byte in `dataset.nospds` after a run → `-Resume` re-runs `collect` and invalidates all downstream stages, and the manifest records why |
| N | `... :: fingerprint_break_between_stages` | replace the stage-3 dataset with another valid dataset → the `train` stage refuses (exit 4) |
| N | `... :: legacy_train_script_not_silent` | `scripts/train_models.ps1` in an environment missing the training tools → exit ≠ 0 (was 0) |
| G | `... :: headroom_gate_blocks_training` | a fixture dataset with `NOTHING TO LEARN` → the pipeline stops before `train` unless `-ForceTrain`; when forced, the manifest records the override |
| G | `... :: eval_fail_is_not_pipeline_error` | a failing-gate fixture → pipeline exit 0, manifest verdict FAIL |
| D | `... :: resume_is_noop_when_unchanged` | run twice with `-Resume` → the second run executes 0 stages, and all hashes are equal |
| I | `... :: tiny_bunny_pipeline` | 32 views, 16×16 rays, 1 seed, 2 epochs: stages 1–9 complete and the manifest chain is consistent (shared with `pipeline-e2e-acceptance-suite`) |
| V | `-Visual collect` with `--smoke` passed through | the viewer starts and exits 0 headless |
| E | `scripts/README.md` | documents every stage, its command and its outputs |

## 6. Risks & Mitigations
- **Long stages (collect, at minutes to hours on the bunny).** The resume + checkpoint semantics of `nosp_datagen` are reused; the orchestrator streams progress lines.
- **Windows path quoting.** All commands are built as argument lists (`subprocess.run([...])`), never as shell strings.

## 7. Verification Commands
```
tools\training\.venv\Scripts\python -m pytest tools/pipeline/tests -q
scripts\nosp_pipeline.ps1 -Views 32 -Rays 16 -Stages verify-mesh,orbit,collect,audit-headroom
scripts\nosp_pipeline.ps1 -Visual collect
```

## 8. Done When
- One command runs the full pipeline on the bunny with a hash-chained manifest; any stage can be inspected visually; the placeholder training script can no longer report false success.

## Execution log 2026-10-16
- Implemented `tools/pipeline/{manifest,stages,run}.py`, `scripts/nosp_pipeline.ps1/.bat`, the `train_models.ps1/.bat` shim, the README stage table, and CTest `pipeline_orchestrator` (`tools/pipeline/tests/test_orchestrator.py`, all cases pass, about 60 s measured).
- C++: `BatchDataCollector::GeneratePoses` (hoisted from `Collect`, plus `OrbitParamsFor`) and `nosp_datagen --dump-poses PATH` for the `orbit` stage. Byte identity: a re-collected 40-direction x 6-shell free_oriented dataset and its `.nospfam` hash the same as the cached copies; provenance equal apart from paths and times.
- Deviations from this plan, each measured or decided:
  - Exit codes follow PLAYGROUND_RULES (plan audit 2026-10-10): gate FAIL 4, integrity 1 (Golden Rule 3's "exit 0 on FAIL" and HTP N's "exit 4 on a swapped dataset" are replaced).
  - Fingerprints include the tools' sha256 and the orchestrator's own code (an edited gate re-runs its stage; found when an edited replay gate was resumed with the stale verdict).
  - `export` = `train_model1.py` (it trains and stamps the deployable ONNX); `model1_generalizer.py` has no ONNX exporter, so the gate runs (train / predict / eval) and the runtime model are two trainings on the same dataset, both bound to its sha.
  - `runtime-replay` gate: no inference after frame 0 on the static path (frame 0 is the cold start; measured: exactly 1 inference, at frame 0).
  - HTP N tamper: a flipped dataset byte re-runs `collect`, which regenerates the identical bytes (deterministic), so downstream stages are correctly resumed (their input shas are unchanged); a changed command line re-runs the stage.
  - HTP G uses the real `nosp_headroom_audit --min-headroom-pct 99` (no fixture dataset needed).
- Open: `-Visual` (exits 2 naming the viewer until `collection-flow-viewer`, `split-gallery-viewer` and `nosp_runtime_replay --visual` exist); the full-size bunny run (1000 views, 64 rays, 200 epochs; hours, not measured; ask first).
- 2026-10-16 (later): `--visual runtime-replay [--visual-smoke N]` launches `nosp_runtime_replay --visual` on the run's ONNX and records the command and exit code in the manifest (`visual`); tested in `pipeline_orchestrator`. The other stages' viewers are still unbuilt (exit 2).
- 2026-10-16 (later): `--visual orbit|collect` -> `nosp_collection_viewer`, `--visual compare-families` -> `nosp_split_gallery`; every planned viewer exists and is exercised in `pipeline_orchestrator`. Status: open only for the full-size bunny run.
