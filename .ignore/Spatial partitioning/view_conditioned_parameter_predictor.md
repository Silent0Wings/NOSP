# View-Conditioned Parameter Predictor for Spatial Partitioning
## Neural Parameter Proposal Mechanism Wrapped Around Deterministic BSP / BVH Builders

> **Core Philosophy**: **"The best design is not a neural network predicting an arbitrary tree. It is a view-conditioned parameter predictor wrapped around a deterministic, parameterized partition builder."**

> **Implementation note (2026-11-09):** this is a design document. The nearest code is `ViewParameterPredictor` (`include/nosp/neural/ViewParameterPredictor.hpp`, trained by `tools/training/view_parameter_predictor.py`, model file `assets/neural/nosp_view_param_predictor.onnx`) and the recursive node-wise predictor `RecursivePredictor` (`include/nosp/neural/RecursivePredictor.hpp`; training in `tools/training/train_recursive_predictor.py`, model code in `tools/training/nosp_train/models_recursive.py`). The sizes and loss weights below are the design values, not the values the code uses; check those files before quoting them.

---

## 1. System Paradigm: Parameter Proposal vs. Direct Topology Prediction

Directly generating pointer-based tree graphs or meshes with neural networks is unstable, memory-inefficient, and prone to degenerate topology. In contrast, wrapping a neural predictor around a deterministic builder ensures strict mathematical and rendering guarantees:

```mermaid
flowchart TD
    subgraph InputState["1. Inputs"]
        Geo["Target Geometry G\n- Centroid & Bounds\n- Covariance Matrix\n- PCA Direction"]
        Cam["Camera Descriptor v\n- Position & Direction\n- Up Vector & Distance\n- FOV & Projected Size"]
    end

    subgraph NeuralNet["2. Parameter Proposal Network (MLP)"]
        FE["Feature Normalizer &\nPositional Encoder"]
        MLP["MLP Backbone\n(4 Dense Layers, 128 Units, SiLU/GELU)"]
        Heads["Output Heads:\n- Normal Vector n (nx, ny, nz)\n- Plane Offset d (Sigmoid)\n- Split/Stop Prob p_split\n- Leaf Capacity t"]
    end

    subgraph DeterministicEngine["3. Deterministic C++ Partition Engine"]
        Builder["Oriented BSP / BVH Builder\nEnforces:\n- Valid Split Positions\n- Non-Empty Children\n- Max Depth & Memory Caps\n- Conservative AABBs"]
    end

    subgraph Evaluation["4. View-Dependent Telemetry"]
        Query["Camera Frustum Query /\nRay Traversal Benchmarking"]
        Cost["View-Dependent Cost:\nL_view = ct * N_nodes + ci * N_prims\n+ L_memory + L_duplication"]
    end

    Geo --> FE
    Cam --> FE
    FE --> MLP
    MLP --> Heads
    Heads --> Builder
    Builder --> Query
    Query --> Cost
```

### Guarantees Enforced by the Deterministic C++ Builder:
1. **Valid Split Positions**: Prevents planes from lying outside the bounding volume.
2. **Non-Empty Child Nodes**: Primitives are strictly assigned to half-spaces or bounding groups.
3. **Strict Memory and Depth Ceilings**: Pre-allocated node pools prevent out-of-memory crashes.
4. **Conservative Bounds**: Sub-bounding volumes always conservatively enclose all enclosed geometry.

---

## 2. Mathematical Split Parameterization

At each internal tree node $i$, the neural network outputs:
$$\hat{\Theta}_i = \left( \hat{\mathbf{n}}_i, \hat{d}_i, \hat{t}_i, \hat{p}_{\text{split}, i} \right)$$

1. **Direction Normal Vector ($\hat{\mathbf{n}}$)**:
   - *Never predict angles $\phi$ directly* due to boundary wraparound discontinuity at $0 \leftrightarrow 2\pi$.
   - Predict unnormalized vector $(\hat{n}_x, \hat{n}_y, \hat{n}_z)$ and normalize:
     $$\mathbf{n} = \frac{(\hat{n}_x, \hat{n}_y, \hat{n}_z)}{\sqrt{\hat{n}_x^2 + \hat{n}_y^2 + \hat{n}_z^2 + \epsilon}}$$
   - For line/plane splits, $\mathbf{n}$ and $-\mathbf{n}$ represent the same hyperplane; the network is conditioned or regularized with double-angle symmetries.
2. **Normalized Plane Offset ($\hat{d}$)**:
   - Position within the bounding volume:
     $$\hat{d} = \text{sigmoid}(z_d) \in (0, 1)$$
3. **Split / Stop Probability ($\hat{p}_{\text{split}}$)**:
   - Controls variable-depth tree construction:
     $$\hat{p}_{\text{split}} = \sigma(z_{\text{split}}) \in [0, 1]$$
   - If $\hat{p}_{\text{split}} < \tau_{\text{stop}}$ (e.g., $0.5$), the builder halts subdivision and creates a leaf node.

---

## 3. Structural Comparison: Oriented BSP vs. Oriented BVH

| Dimension | Oriented BSP Tree | Oriented BVH (OBVH) |
|---|---|---|
| **What is Split?** | **Space** into two disjoint half-spaces ($\mathbf{n}\cdot\mathbf{x} - d \gtrless 0$) | **Primitives** into two bounding volume subgroups |
| **Orientation** | Fully controllable (any continuous normal $\mathbf{n}$) | Controllable via oriented bounding boxes (OBBs) |
| **Primitive Duplication** | Primitives crossing the split plane must be clipped or duplicated | **Zero duplication** (primitives assigned exclusively to one child) |
| **Best Application** | Exact view-dependent occlusion culling, visibility sorting | High-throughput ray traversal and hardware rendering |

---

## 4. Model Architectures

### 4.1. Version 1: Global Tree Predictor
Predicts all candidate split parameters up to maximum depth $D$ in a single forward pass.
- Maximum internal nodes: $N_{\text{nodes}} = 2^D - 1$ (e.g., depth $D=4 \implies 15$ nodes; depth $D=5 \implies 31$ nodes).
- **Input Vector $\mathbf{x}$**:
  $$\mathbf{x} = \left[ \mathbf{p}_{\text{cam}}, \mathbf{d}_{\text{cam}}, \mathbf{u}_{\text{cam}}, r_{\text{cam}}, \text{FOV}, \text{Extents}_{\text{obj}}, \sin\theta, \cos\theta, \sin 2\theta, \cos 2\theta \right]$$
- **Network Backbone**:
  - Linear(64) $\to$ SiLU $\to$ Linear(128) $\to$ SiLU $\to$ Linear(128) $\to$ SiLU $\to$ Linear(128)
  - Separate output heads for $[\hat{\mathbf{n}}, \hat{d}, \hat{p}_{\text{split}}]$ per node.

### 4.2. Version 2: Recursive Node-Wise Predictor
A shared, lightweight node model evaluated recursively down the hierarchy:
$$h_{\text{child}} = f_\psi(h_{\text{parent}}, g_{\text{local}}, v_{\text{camera}})$$
- **Local Geometry Features ($g_{\text{local}}$)**:
  - Local bounding box min/max extents
  - Primitive count & centroid
  - **Local Covariance Matrix**:
    $$\mathbf{C} = \frac{1}{N} \sum_{k=1}^N (\mathbf{p}_k - \bar{\mathbf{p}})(\mathbf{p}_k - \bar{\mathbf{p}})^T$$
  - Dominant PCA eigenvector (serves as the non-neural orientation baseline)
  - Projected screen-space size of the node from camera viewpoint

---

## 5. View-Dependent Loss & Training Progression

### 5.1. Measured View Cost Function
Traditional SAH assumes a uniform, isotropic ray distribution. In contrast, NOSP evaluates partitions directly against the camera's actual ray frustum $\mathcal{R}(v)$:
$$\mathcal{L}_{\text{view}} = \frac{1}{|\mathcal{R}(v)|} \sum_{r \in \mathcal{R}(v)} \left( c_t N_{\text{node-tests}}(r) + c_i N_{\text{prim-tests}}(r) \right) + \lambda_m N_{\text{nodes}} + \lambda_d N_{\text{dup}}$$

### 5.2. View-Smoothness Regularization
To prevent violent partition flipping and costly GPU rebuilds as the camera orbits continuously:
$$\mathcal{L}_{\text{smooth}} = \|\hat{\Theta}(v_1) - \hat{\Theta}(v_2)\|^2 \quad \text{for } \|v_1 - v_2\| < \delta$$

### 5.3. Two-Stage Training Strategy
1. **Stage 1 (Supervised Imitation)**:
   - Run an offline angle-and-position grid search to discover the ground-truth optimal partition $\Theta^*(v)$.
   - Train the MLP via supervised regression:
     $$\mathcal{L}_{\text{sup}} = \lambda_n \|\hat{\mathbf{n}} - \mathbf{n}^*\|^2 + \lambda_d |\hat{d} - d^*| + \lambda_s \text{BCE}(\hat{p}_{\text{split}}, p^*)$$
2. **Stage 2 (Cost-Based Fine-Tuning & Differentiable Relaxation)**:
   - Fine-tune against measured traversal cost using soft partition relaxation:
     $$w_{\text{left}}(\mathbf{x}) = \sigma(-k(\mathbf{n}\cdot\mathbf{x} - d)), \quad w_{\text{right}}(\mathbf{x}) = 1 - w_{\text{left}}(\mathbf{x})$$
   - Anneal $k \to \infty$ to transition smoothly from soft assignments to discrete cuts.

---

## 6. Systematic Benchmarking Protocol

To validate whether neural partition prediction provides measurable speedups, compare against 5 progressive baselines:
1. **Axis-Aligned KD-Tree / BVH** (Standard static SAH baseline)
2. **Median Oriented Split** (Geometric center cut)
3. **PCA-Oriented Split** (Eigenvector aligned cut, fast $\mathcal{O}(N)$ non-neural)
4. **Exhaustive SAH Angular Search** (Offline oracle search over candidate angles)
5. **NOSP Neural Predicted Split** (Real-time inference in $< 0.1\text{ ms}$)

---

## 7. Key Literature & References

1. [Thiago et al. - Ray Tracing with BSP Trees (Univ. of Utah)](https://www.sci.utah.edu/~thiago/papers/BSP_RT08.pdf)
2. [Vinkler et al. - View-Dependent Bounding Volume Hierarchies (VDBVH)](https://dcgi.fel.cvut.cz/wp-content/wpallimport-dist/publications/pdf/publications-2012-vinkler-cag-vdbvh-paper.pdf)
3. [Jacco Bikker - BVH Quality Beyond SBVH](https://jacco.ompf2.com/2025/05/20/bvh-quality-beyond-sbvh/)
4. [PBRT 4th Edition - Primitives and Intersection Acceleration](https://pbr-book.org/4ed/Primitives_and_Intersection_Acceleration/Further_Reading)
5. [Traverse Research - Beyond SAH: Building Optimal BVHs](https://blog.traverseresearch.nl/beyond-sah-building-optimal-bvhs-fdef1878d6ed)
6. [Havran - Heuristic Ray Shooting Algorithms](https://www.cg.tuwien.ac.at/sites/default/files/course/4854/attachments/05_spatial_acceleration.pdf)
7. [Vulkan Specification - Acceleration Structures](https://docs.vulkan.org/spec/latest/chapters/accelstructures.html)
