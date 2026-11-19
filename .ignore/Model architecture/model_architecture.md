# NOSP Model Architecture Recommendation

> **Source**: Perplexity Consultation Report on Model Architecture for Neural Spatial Splitting  
> **Target**: View-Dependent Spatial Partitioning Neural Network (`Model 1` & `Model 2` Formulations)

---

## 1. Executive Problem Formulation & Core Recommendation

Given a low-dimensional, continuous input (camera position, angle, rotation) mapped to a spatial-split decision (which axis to cut, where to place the plane, and how many sub-boxes) — this is a **small function-approximation problem**, not a sequence-modeling problem. That rules out RNNs as the default choice and points toward an **MLP with Fourier/positional encoding**, optionally extended with a hierarchical or attention component depending on how the output is structured.

### Recommended Core: MLP + Fourier / Positional Encoding

A plain MLP struggles to fit high-frequency, periodic functions of angle (camera orbiting around the target mesh), which is exactly the failure mode NeRF-style networks solved with positional encoding ($\sin/\cos$ features at multiple frequencies) before feeding into the MLP.

```mermaid
flowchart LR
    subgraph Input["Camera Pose Input"]
        Pose["Pos (x, y, z)\nRot (quat / orbit angles)\n[Optional: FOV / Dist]"]
    end

    subgraph Encoding["Positional Encoding"]
        Fourier["Fourier Feature Mapping\n[sin(2^k π x), cos(2^k π x)]\nL frequency bands"]
    end

    subgraph Backbone["MLP Backbone"]
        MLP["4–8 Dense Layers\n128–256 Hidden Units\nActivation: ReLU / GELU\nResidual skips optional"]
    end

    subgraph DualHeads["Dual Output Heads"]
        AxisHead["Classification Head\nSoftmax over {X, Y, Z}\n(3 Candidate Axes)"]
        OffsetHead["Regression Head\nSigmoid Bounded Offset [0, 1]\n(Plane Cut Position)"]
    end

    Input --> Encoding
    Encoding --> Backbone
    Backbone --> AxisHead
    Backbone --> OffsetHead
```

---

## 2. Model Specification

### 2.1. Input Vector & Fourier Feature Mapping
- **Input Parameters**:
  - Camera position: $\mathbf{p} = (x, y, z) \in \mathbb{R}^3$
  - Camera rotation: Quaternion $\mathbf{q} = (w, x, y, z) \in \mathbb{S}^3$ or orbital spherical angles $(\theta, \phi) \in [0, 2\pi) \times [-\frac{\pi}{2}, \frac{\pi}{2}]$
  - Optional: Field of view ($\text{FOV}$), camera distance $d$.
- **Positional / Fourier Encoding**:
  - Expand each periodic component with $\sin$ and $\cos$ at several frequencies:
    $$\gamma(p) = \left( \sin(2^0 \pi p), \cos(2^0 \pi p), \dots, \sin(2^{L-1} \pi p), \cos(2^{L-1} \pi p) \right)$$
  - Similar to the pose-network in continuous camera-pose NeRF architectures (which employed an 8-layer MLP with 256-dimensional hidden units to map time $\to$ pose smoothly).

### 2.2. Network Backbone
- **Depth**: $4 \text{ to } 8$ fully connected layers.
- **Width**: $128 \text{ to } 256$ units per hidden layer.
- **Activation**: $\text{ReLU}$ or $\text{GELU}$.
- **Normalization / Regularization**: Optional LayerNorm / Weight Decay ($\ell_2$).

### 2.3. Dual Output Heads
1. **Classification Head**:
   - Computes logits and applies $\text{Softmax}$ over candidate splitting axes $\{X, Y, Z\}$.
   - Matches the "3 candidate splitting axis" framing standard in learned k-d tree and spatial partition builders.
2. **Regression Head**:
   - Predicts normalized plane offset $t \in [0, 1]$ along the selected axis.
   - Bounded via $\text{Sigmoid}$ activation to constrain the split within the target object's tight bounding box.

### 2.4. Multi-Task Loss Formulation
$$\mathcal{L}_{\text{total}} = \mathcal{L}_{\text{CE}}(\hat{\mathbf{a}}, \mathbf{a}^*) + \lambda \cdot \mathcal{L}_{\text{SmoothL1}}(\hat{t}, t^*)$$
- $\mathcal{L}_{\text{CE}}$: Cross-entropy loss on splitting axis selection.
- $\mathcal{L}_{\text{SmoothL1}}$ or $\mathcal{L}_{\text{MSE}}$: Smooth L1 / MSE loss on normalized plane offset.
- $\lambda$: Loss weighting balancing classification vs. regression gradients.

> **Alignment with Model 1 (Continuous Generalizer):**  
> This directly matches the goal of **Model 1**: generalizing the optimal partition configuration across arbitrary viewpoints along the orbit. The Fourier-encoded MLP interpolates smoothly between sampled camera poses rather than merely memorizing discrete training viewpoints.

> **Implementation note (2026-11-09):** Model 1 is `Model1ResMLP` in `tools/training/nosp_train/model1_architecture.py`: an in-graph Fourier lift, a stem and pre-norm residual blocks. It has four heads, not two: `axis_logits` (3), `split_offset` (1, scaled sigmoid in (0.1, 0.9)), `view_depth_distance` (1) and `mode_logits` (4). It is trained by `tools/training/train_model1.py`, and the ONNX path is whatever you pass with `--out-onnx`. The text above is the original recommendation and is kept as written.

---

## 3. Comparative Architecture Analysis

| Architecture | Fit for NOSP | Technical Reasoning |
|---|---|---|
| **Plain MLP (No Encoding)** | **Weak** | Struggles with periodic and high-frequency angle dependence; acts like "Model 2" (overfits, poor generalization to unseen viewpoints). |
| **MLP + Fourier Encoding** | **Best Default** | Smooth interpolation across the orbital camera sphere, compact parameter count ($< 500\text{KB}$), ultra-fast CPU/GPU inference ($< 0.1\text{ms}$), proven in pose-conditioned neural fields. |
| **RNN / GRU / LSTM** | **Not Suited** | No inherent sequential or temporal dependency between i.i.d. camera samples, unless streaming poses strictly along continuous paths for temporal smoothing. |
| **Transformer (Small, over camera poses)** | **Optional Upgrade** | Useful only if jointly conditioning the spatial partition on multiple simultaneous camera viewpoints (e.g., dual-camera frustum sharing). Self-attention fuses multi-view metrics into a single partition decision. |
| **Recursive / Hierarchical Net (Tree-Structured)** | **Needed for Multi-Level Trees** | If outputting a complete k-d tree hierarchy (rather than a single primary split), use a top-down recursive network that predicts one split, then recurses into child nodes. This follows the unsupervised neural k-d tree paradigm, inferring fixed-depth trees from cost functions like SAH in constant time. |
| **GNN over Mesh Vertices** | **Overkill** | Only necessary if the partition split must dynamically depend on varying arbitrary mesh geometry/topology rather than fixed mesh geometry conditioned on camera pose. |
| **Hypernetwork (Pose $\to$ Partition Weights)** | **Advanced Option** | Predicts weights of an internal partition function per viewpoint. More complex to train and unnecessary at low input dimensionality. |

---

## 4. Handling Multi-Level Hierarchies & Non-Unique Ground Truth

### 4.1. Non-Unique Ground Truth & Cost-Based Loss
As illustrated in the Stanford Bunny 3-slice example (where horizontal and vertical cuts can produce comparable traversal savings), ground truth optimal splits are often **non-unique**:
- Multiple candidate cuts achieve virtually identical bounding volume costs.
- **Strategy**: Train with a **cost-based surrogate loss** (e.g., Surface Area Heuristic / raycast traversal cost) rather than strict supervised matching to an arbitrary single "correct" split.

### 4.2. Top-Down Recursive Partitioning for Full Trees
To extend beyond a single split ($slice_1 \dots slice_N$):
1. Evaluate candidate splits across all 3 axes simultaneously at depth $d$.
2. Select optimal axis and offset.
3. Partition bounding geometry and recurse into child bounding boxes until reaching maximum tree depth $D_{\max}$ or minimum leaf triangle threshold.

---

## 5. Summary & Bottom Line

1. **Production Recommendation**: Deploy a **Fourier-encoded MLP with dual (classification + regression) heads** predicting splitting axis + plane offset per camera pose.
2. **Avoid Pitfalls**: Plain MLPs fail to interpolate angles; RNNs add unjustified recurrent overhead for independent viewpoint queries.
3. **Hierarchy Extension**: If a full tree is required, wrap the Fourier-MLP inside a recursive top-down inference loop up to depth $K$.

---

## 6. Academic References & Citations

1. [Continuous Pose for Monocular Cameras in Neural Implicit Representation (CVPR 2024)](https://openaccess.thecvf.com/content/CVPR2024/papers/Ma_Continuous_Pose_for_Monocular_Cameras_in_Neural_Implicit_Representation_CVPR_2024_paper.pdf)
2. [Continuous-Pose-in-NeRF (arXiv:2311.17119)](https://arxiv.org/abs/2311.17119) / [GitHub Repo](https://github.com/qimaqi/Continuous-Pose-in-NeRF)
3. [A Neural Builder for Spatial Subdivision Hierarchies (Springer / Visual Computer)](https://link.springer.com/article/10.1007/s00371-023-02975-y)
4. [Spatial Bounding Volume Hierarchies (SBVH) - NVIDIA Research](https://www.nvidia.in/docs/IO/77714/sbvh.pdf)
5. [ELF: Supervised Learning of Neural Implicit Feature Fields for Camera Pose Refinement (arXiv:2310.03112)](https://arxiv.org/html/2310.03112)
6. [MDPI Applied Sciences: Neural Spatial Partitioning](https://www.mdpi.com/2504-4990/7/4/117)
7. [N-BVH: Neural Ray Queries with Bounding Volume Hierarchies](https://www.themoonlight.io/en/review/n-bvh-neural-ray-queries-with-bounding-volume-hierarchies)
8. [Spatial Partitioning from Scratch Tutorial](https://mightyprofessionalgaming.com/tutorials/spatial-partitioning-from-scratch)
9. [Learned Tree Subdivision Hierarchies (arXiv:2405.16237)](https://arxiv.org/html/2405.16237v1)
10. [Wikipedia: K-d Tree](https://en.wikipedia.org/wiki/K-d_tree)
11. [Wikipedia: Octree](https://en.wikipedia.org/wiki/Octree)
