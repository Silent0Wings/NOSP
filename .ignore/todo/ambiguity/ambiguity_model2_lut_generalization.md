# Design Ambiguity: Model 2 Learned LUT Trajectory Probe & Capacity Budget

## Problem Statement
Model 2 (`tools/training/model2_learned_lut.py`) is designed as a high-capacity memorized lookup table for discrete camera trajectories, targeting ultra-fast C++ inference (< 0.02 ms).

We need to specify the validation criteria for off-trajectory generalization:
1. **Target Model Size:** What is the strict maximum file size budget for the exported `nosp_model2_lut.onnx` (e.g. 500 KB, 1 MB, or 2 MB)?
2. **Off-Trajectory Probing:** When probing viewpoints slightly perturbed off the memorized orbital path, what threshold of traversal efficiency ratio ($C_{\text{pred}} / C_{\text{best}}$) is acceptable before falling back to standard SAH or Model 1?

=========================
