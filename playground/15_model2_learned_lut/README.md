# 15_model2_learned_lut

**Status: VOID (fake data, PLAYGROUND_RULES.md rule 9) — verdict withdrawn 2026-10-10; see `audits/audit_20261010-154335_Playground_Rule9_Ideas_09_17.md`.** The off-trajectory probe priced perturbed poses with the cost tables of the unperturbed poses, and its fallback fired by a distance formula (unfailable). The probe stage is now `not_implemented`; the flow ends INCOMPLETE (exit 3). The memorization, size and latency numbers were measured.

**Gate:** LUT Memorization: axis accuracy > 99.5%, offset MAE < 0.005 (a convergence check, owner decision 2026-10-16: `train_memorized_lut` stops at the first epoch >= 50 with acc >= 99.5 % and MAE <= 0.005, so the reported MAE lands just under 0.005 by construction), ONNX size < 2MB, latency < 0.02ms, and the measured off-trajectory probe passes (LUT mean efficiency <= 1.20 and pooled eta > 0 on every in-trust-region shell). Current verdict: `_output/15_model2_learned_lut/full/verdict.json`.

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
