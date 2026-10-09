# ARCHIVED — Model 1 Axis-Split Approach (frozen 2026-10-09)

**Status: closed, do not modify.** This folder is a snapshot of the
root-axis-split prediction approach (predict which of X/Y/Z to split on, plus
an offset along that axis) as it stood when this investigation concluded. The
live code it was built from (`tools/training/nosp_train/model1_architecture.py`,
`model1.py`, `losses.py`) is NOT moved or frozen — it's shared trunk
infrastructure other models (including the view-aligned depth model that
superseded this effort) also use. What's frozen here is the axis-split
**configuration, results, and diagnosis**, so they can be compared against or
revisited without re-deriving them.

## Why this was closed

Axis-split Model 1 plateaus at:
- **~0.82-0.85 axis accuracy** on single-camera-distance data (the historical
  "0.9507" claim was measured on deleted, pre-bugfix labels — see
  `plan_model1_multidistance_accuracy_collapse.md` §8 for the full trace).
- **~0.69-0.74** on multi-camera-distance data.

Both ceilings were confirmed to be properties of the labels (96-99% near-tie
views) and the task, not fixable bugs — six different interventions (3 loss
kinds, Fourier band count, a new input encoding, disabled early stopping, a
second dataset) all converged on the same numbers, and a zero-trained-
parameter kNN baseline matched Model 1 almost exactly every time.

The M2 gate result on the real multi-distance bunny dataset: **FAIL, 0/6
runs** (3 seeds x {interleaved, cap_holdout}), worse than a fixed
pose-independent split on every run.

## Files in this snapshot

| File | What it is |
|---|---|
| `model1_generalizer.yaml`, `model1_cost_aware.yaml` | Snapshot copies of the exact configs used (live configs at `tools/training/configs/` may change later) |
| `m2_gate_bunny_summary.md` | The full 3-seed x 2-split M2 gate measurement |
| `m2_model1_architecture_training_inference.md` | Formal description of the input/architecture/training/inference as run |
| `plan_m2_rerun_on_bunny.md` | The plan that produced the M2 FAIL measurement |
| `plan_model1_multidistance_accuracy_collapse.md` | The full diagnostic trace: 11 measured experiments, the resolved 0.9507 discrepancy, the kNN comparisons |
| `experiment_direction_encoding.py` | Standalone script for the direction+log-distance+rotation-6D encoding experiment (not wired into the frozen CLI) |
| `run_manifest.md` | Paths to every training run directory referenced above (checkpoints left in place, not copied — this is a pointer list) |

## If you revisit this

Read `plan_model1_multidistance_accuracy_collapse.md` §8 first — it has the
full chain of evidence, including what was ruled out and why, so a future
attempt doesn't re-run experiments that already have a conclusive answer
here.
