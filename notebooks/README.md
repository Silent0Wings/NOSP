# Neural Optimal Spatial Partitioning (NOSP) — Notebooks

This directory contains standalone, reproducible PyTorch Jupyter notebooks implementing the three neural partition architectures specified in [.ignore/Model architecture/model_architecture.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Model%20architecture/model_architecture.md) and [.ignore/architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md).

---

## 📓 Notebook Catalog

| Notebook | Model Architecture | Inputs | Outputs | C++ Bridge Consumer |
|---|---|---|---|---|
| **[`model1_continuous_generalizer.ipynb`](file:///c:/Users/silent/Github/NOSP-/notebooks/model1_continuous_generalizer.ipynb)** | 4-to-8 Block ResMLP + Fourier Positional Encoding ($L=4\dots6$ bands) | `camera_pose` `[batch, 28]` | `axis_logits` `[batch, 3]`<br>`split_offset` `[batch, 1]` | `nosp::neural::CreateModel1Bridge()` in [`OnnxRuntimeBridge.cpp`](file:///c:/Users/silent/Github/NOSP-/src/neural/OnnxRuntimeBridge.cpp) |
| **[`model2_learned_lut.ipynb`](file:///c:/Users/silent/Github/NOSP-/notebooks/model2_learned_lut.ipynb)** | Compact 2-Block ResTrunk with Fused 4D Head (Sub-50µs CPU target) | `camera_pose` `[batch, 28]` | `axis_offset` `[batch, 4]` (concatenated `[axis_x, axis_y, axis_z, offset]`) | `nosp::neural::CreateModel2Bridge()` / `CreateModel2LUTBridge()` in [`OnnxRuntimeBridge.cpp`](file:///c:/Users/silent/Github/NOSP-/src/neural/OnnxRuntimeBridge.cpp) & [`export_model2_onnx.py`](file:///c:/Users/silent/Github/NOSP-/tools/training/export_model2_onnx.py) |
| **[`model3_recursive_tree_net.ipynb`](file:///c:/Users/silent/Github/NOSP-/notebooks/model3_recursive_tree_net.ipynb)** | Pose + Geometry-Conditioned Recursive Splitter with 4 Heads | `pose_bounds_depth` `[batch, 35]` (28-dim Pose + 6-dim AABB Bounds + 1-dim Depth) | `axis` `[batch, 3]`<br>`offset` `[batch, 1]`<br>`stop_prob` `[batch, 1]`<br>`cost` `[batch, 1]` | Recursive Top-Down Neural k-d Tree / BVH Partition Builder |

---

## 🚀 Execution & Environment

To launch and run these notebooks:

```powershell
# Activate training environment (Python 3.10+ with torch, onnx, onnxruntime)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install torch onnx onnxruntime numpy matplotlib jupyterlab

# Start Jupyter Lab
jupyter lab notebooks/
```

### Export Targets
When exporting `.onnx` models from the notebooks, save the resulting graphs directly to:
- `assets/neural/nosp_model1_general.onnx`
- `assets/neural/nosp_model2_lut.onnx`
- `assets/neural/nosp_model3_tree.onnx`
