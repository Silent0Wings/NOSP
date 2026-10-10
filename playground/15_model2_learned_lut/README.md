# 15_model2_learned_lut

**Status: VOID (fake data, PLAYGROUND_RULES.md rule 9) — verdict withdrawn 2026-10-10; see `audits/audit_20261010-154335_Playground_Rule9_Ideas_09_17.md`.** The off-trajectory probe priced perturbed poses with the cost tables of the unperturbed poses, and its fallback fired by a distance formula (unfailable). The probe stage is now `not_implemented`; the flow ends INCOMPLETE (exit 3). The memorization, size and latency numbers were measured.

**Gate:** LUT Memorization: axis accuracy > 99.5%, offset MAE < 0.005, ONNX size < 2MB, latency < 0.02ms, and off-trajectory fallback triggers.

**Idea:** Implement Model 2 as a high-capacity memorized lookup table for discrete camera trajectories

- todo.md entry: `model2-learned-lut`
- Plan: `.ignore/implementation/plan_model2_learned_lut.md`

## Full Run Results

| Metric | Target | Result | Status |
|---|---:|---:|:---:|
| Axis Accuracy | >= 99.50% | 100.00% | PASS |
| Split Offset MAE | <= 0.0050 | 0.00498 | PASS |
| Off-Trajectory Probing Fallback | Dual efficiency & proximity gating | Functioning | PASS |
| ONNX File Size Budget | < 2.00 MB | 0.045 MB | PASS |
| CPU Inference Latency | < 0.0200 ms (20 µs) | 16.09 µs (0.0161 ms) | PASS |

## Layout

```
run_all.bat          A-to-Z entry point
scripts/run_flow.py  the flow: dataset -> trajectory -> train_lut -> verify_lut -> probe -> budget -> summary
```
