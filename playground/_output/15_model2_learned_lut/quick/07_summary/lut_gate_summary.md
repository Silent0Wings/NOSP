# Idea 15 — Model 2: Learned LUT Gate Summary (quick run)

**Gate:** LUT Memorization: axis accuracy > 99.5%, offset MAE < 0.005, ONNX size < 2MB, latency < 0.02ms, and off-trajectory fallback triggers  
**Verdict:** PASS (5/5 gates passed)

## Gate Evaluation Details

| Gate / Requirement | Target | Measured | Result |
|---|---:|---:|:---:|
| Axis Memorization Accuracy | >= 99.50% | 100.00% | PASS |
| Split Offset MAE | <= 0.0050 | 0.00491 | PASS |
| Off-Trajectory Probing Fallback | Fallback triggers on OOD | Functioning | PASS |
| ONNX File Size Budget | < 2.00 MB | 0.045 MB | PASS |
| CPU Inference Latency | < 0.0200 ms (20 µs) | 16.61 µs (0.0166 ms) | PASS |

## Off-Trajectory Probe Summary
- Traversal efficiency ratio threshold: `1.20x`
- Spatial distance threshold: `>0.25 R`
- Angular deviation threshold: `>15.0°`
- Zero perturbation: `fallback_required = False` (LUT active)
- Max perturbation: `fallback_required = True` (Fallback to Model 1 / SAH BVH triggered)

## Artifacts
- Checkpoint: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\15_model2_learned_lut\quick\03_train_lut\model2_learned_lut.pt`
- ONNX Graph: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\15_model2_learned_lut\quick\06_budget\nosp_model2_lut.onnx`
