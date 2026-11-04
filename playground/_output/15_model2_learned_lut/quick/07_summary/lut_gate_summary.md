# Idea 15 — Model 2: Learned LUT Gate Summary (quick run)

**Gate:** LUT Memorization: axis accuracy > 99.5%, offset MAE < 0.005 (a convergence check: the trainer stops at the first epoch reaching it), ONNX size < 2MB, latency < 0.02ms, and the off-trajectory probe passes (measured: LUT mean efficiency <= 1.20 and pooled eta > 0 on every in-trust-region shell)  
**Verdict:** FAIL (4/5 gates passed)

## Gate Evaluation Details

| Gate / Requirement | Target | Measured | Result |
|---|---:|---:|:---:|
| Axis Memorization Accuracy | >= 99.50% | 100.00% | PASS |
| Split Offset MAE (convergence: training stops at the first epoch <= 0.005) | <= 0.0050 | 0.00495 | PASS |
| Off-Trajectory Probe (measured) | efficiency <= 1.20 and pooled eta > 0 per in-trust-region shell | failed (see 05_probe/probe.md) | FAIL |
| ONNX File Size Budget | < 2.00 MB | 0.045 MB | PASS |
| CPU Inference Latency | < 0.0200 ms (20 µs) | 14.45 µs (0.0145 ms) | PASS |

## Off-Trajectory Probe Summary
- Traversal efficiency ratio threshold: `1.20x`
- Spatial distance threshold: `>0.25 R`
- Angular deviation threshold: `>15.0°`
- probe_passed: `False` (per-shell table: `05_probe/probe.md`)

## Artifacts
- Checkpoint: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\15_model2_learned_lut\quick\03_train_lut\model2_learned_lut.pt`
- ONNX Graph: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\15_model2_learned_lut\quick\06_budget\nosp_model2_lut.onnx`
