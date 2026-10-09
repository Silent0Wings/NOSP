# 01 — Axis-split Model 1

**Status: CLOSED 2026-10-09 — M2 FAIL. Frozen: do not modify; re-run to reproduce.**

**Idea:** from a camera pose, predict ONE root split plane: which world axis
(X/Y/Z) and where along it. SAH builds everything below that plane.

## Run

```
run_all.bat                 full flow (~1 h): 6,000-view dataset, 3 seeds x 2 splits
run_all.bat --quick         smoke run (~2 min) on a 240-view dataset, 2 seeds, 3 epochs
run_all.bat --dataset P     skip generation, use an existing .nospds
                            (e.g. ..\..\.ignore\benchmark_results\bunny_dataset_multidist.nospds)
```

Steps: dataset → headroom audit → train → export predictions → `nosp_eval`
(M2 gate) → summary → diagnostics (kNN baseline, alternative encoding).
Results: `reports/m2_gate_summary.md` and `reports/verdict.json`. Everything is written inside this folder.

**Gate:** M2, mean eta >= 0.85 (`nosp_eval`) on every seed x split.
Exit code: **0 PASS / 4 FAIL / 1 ERROR** (see `../PLAYGROUND_RULES.md`). The
2026-10-09 full run would exit 4.

## Result (full run, 2026-10-09)

| | |
|---|---|
| M2 gate | **FAIL, 0/6 runs** (mean eta −3.88 interleaved, −2.84 cap-holdout; gate ≥ 0.85) |
| Axis accuracy ceiling | ~0.82-0.85 single-distance, ~0.69-0.74 multi-distance |
| Why closed | 6 interventions (3 loss kinds, Fourier bands, new input encoding, no early stopping) all stagnated; a kNN baseline with zero trained weights hits the same ceiling, so the limit is in the labels (96-99 % near-tie views), not the model |

## Layout

| Path | What |
|---|---|
| `run_all.bat` | A-to-Z entry point |
| `scripts/run_flow.py` | the flow |
| `scripts/knn_baseline.py` | learnability baseline (kNN / constant) |
| `scripts/experiment_direction_encoding.py` | direction + log-distance + rotation-6D encoding experiment |
| `configs/` | frozen snapshot of the two training configs used |
| `docs/` | snapshot copies of the two plans (originals in `.ignore/implementation/`) |
| `docs/reference_2026-10-09/` | the original full-run results, architecture write-up, run manifest |
| `data/`, `runs/` | generated, git-ignored |
| `reports/` | generated results |

Shared engine code (`tools/training/nosp_train/`, `dataset_preprocessor.py`,
the C++ tools in `build/bin/`) is used in place, not copied: it is shared by
every idea.
