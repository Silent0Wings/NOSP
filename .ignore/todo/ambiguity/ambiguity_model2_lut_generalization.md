# Design Decision: Model 2 Learned LUT Trajectory Probe & Capacity Budget

> **Status:** ✅ RESOLVED  
> **Topic:** Model 2 (Learned LUT) file size budget, off-trajectory probing, and fallback criteria.

---

## 1. Problem Statement
Model 2 (`tools/training/export_model2_onnx.py` & `notebooks/model2_learned_lut.ipynb`) is designed as a high-capacity memorized lookup table for discrete camera trajectories, targeting ultra-fast C++ inference ($< 0.02\text{ ms}$).

Key design decisions addressed:
1. **Target Model Size:** What is the strict maximum file size budget for the exported `nosp_model2_lut.onnx`?
2. **Off-Trajectory Probing:** When probing viewpoints slightly perturbed off the memorized orbital path, what threshold of traversal efficiency ratio ($C_{\text{pred}} / C_{\text{best}}$) triggers fallback to Model 1 or classical SAH?

---

## 2. Resolved Decisions

### 1. Target Model Size Budget: Dynamic Uncapped with $\le 2\text{ MB}$ Monitoring Threshold
- **Decision:** No rigid artificial size clamp initially; allow full capacity to achieve exact memorization along the orbital path.
- **Monitoring & Pruning Threshold:**
  - Keep model under continuous size observation with an upper guardrail of **$2\text{ MB}$**.
  - If parameter scaling pushes the ONNX graph beyond $2\text{ MB}$, trigger 8-bit dynamic quantization (INT8) or weight pruning to preserve cache locality in L2/L3 CPU caches.
  - Baseline reference model (`Model2LUT` with 2 ResBlocks @ 128 hidden width) currently compiles to $< 250\text{ KB}$, well within safety margins.

### 2. Off-Trajectory Probing: Dual Traversal Ratio & Spatial Proximity Fallback
- **Decision:** Employ a two-factor fallback evaluation when the camera leaves the trained path:
  1. **Traversal Efficiency Ratio Threshold:**
     $$\frac{C_{\text{pred}}}{C_{\text{best}}} \le 1.20$$
     - Allow up to **20% overhead** over ground truth optimal before triggering fallback.
  2. **Spatial Proximity Activation Gate:**
     - If Euclidean distance from the nearest memorized trajectory waypoint $\Delta d > 0.25 \cdot R$ or angular deviation $\Delta \theta > 15^\circ$:
       - Deem Model 2 out-of-domain.
       - Automatically route partition queries to **Model 1 (Continuous Generalizer)** for smooth interpolation, or fall back to classical **Binned SAH BVH**.