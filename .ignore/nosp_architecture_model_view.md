# Neural Optimal Spatial Partitioning (NOSP)
## Architecture, Model & View Specification

> **Design intent authority:** this document is the specification-level reading of the author's model/view figure. The figure and its panel descriptions are authoritative; see [design_intent.md](file:///c:/Users/silent/Github/NOSP-/.ignore/design_intent.md). **Exception:** the figure's latitude-ring viewpoint layout is superseded by the Fibonacci lattice + repulsion relaxation (§3.1 below and `Camera sampling/camera_viewpoint_sampling.md`).

> **Source Origin:** Abstracted from the core blueprints and specifications in [C:\Users\silent\Github\NOSP](file:///c:/Users/silent/Github/NOSP/.ignore/architectural_solution.md).  
> **Core Premise:** Traditional spatial partitions (BVH, Octrees, k-d Trees, Uniform Grids) use static geometric heuristics (SAH, spatial median) that are **view-agnostic**. NOSP replaces or augments static splitting with a **data-driven, view-dependent** neural partitioning engine.

---

## 1. System Architecture (The End-to-End Pipeline)

The NOSP architecture operates across four coupled subsystems: Offline Viewpoint Profiling, Ground Truth Data Generation, Neural Model Training, and Real-Time View-Dependent Inference with Comparative Benchmarking.

```mermaid
flowchart TB
    subgraph DataGen["1. Viewpoint Sampling & Data Rig"]
        Mesh["3D Target Mesh\n(e.g., Stanford Bunny)"]
        Rig["Spherical Orbit Camera Rig\n(N Camera Viewpoints v_1 ... v_N)"]
        Profiler["Viewpoint Metric Profiler\n(Raycasts, Traversal, Overdraw)"]
        Slices["N Ground Truth Optimal Slices\n(slice_1 ... slice_N)"]
        
        Mesh --> Rig
        Rig --> Profiler
        Profiler --> Slices
    end

    subgraph Baselines["2. Baseline Spatial Partitioning (Oracle)"]
        B_Mesh["3D Object"] --> B_Split["Static Split Algorithm\n(SAH / Median / Midpoint)"]
        B_Split --> B_Bench["Baseline Benchmark Engine"]
    end

    subgraph NeuralPipeline["3. Neural Model Pipeline"]
        Dataset["(Pose_i -> Slice_i) Dataset\n(Position, Rotation, FOV)"]
        Train["Offline Training Stage (PyTorch)"]
        M1["Model 1: Continuous Generalizer\n(ResMLP for unseen angles)"]
        M2["Model 2: Learned Lookup Table\n(High-capacity exact memorization)"]
        ONNX["Validated ONNX Artifacts\n(nosp_model1.onnx / nosp_model2.onnx)"]
        
        Slices --> Dataset
        Dataset --> Train
        Train --> M1 & M2
        M1 & M2 --> ONNX
    end

    subgraph RuntimeEngine["4. Runtime View-Dependent Engine & Benchmark"]
        Cam["Active Runtime Camera View"]
        Inference["Inference Bridge (< 0.1ms)\n(Ort::Session / Native Worker)"]
        Controller["Dynamic Partition Controller\n(Dynamic Bounding Volume Rebuild)"]
        CullHook["View-Dependent Culling Hook\n(Frustum-AABB Test & Submission)"]
        Compare["Comparative Harness ('compare')\n(NOSP vs Static Baseline vs Oracle)"]

        Cam --> Inference
        ONNX --> Inference
        Inference --> Controller
        Controller --> CullHook
        CullHook --> Compare
        B_Bench --> Compare
    end
```

---

## 2. Model Architecture (The Dual Neural Formulations)

NOSP formulates spatial partitioning as a supervised learning task mapping camera pose vectors to optimal partition plane parameters:
$$\mathbf{x}_{\text{pose}} \in \mathbb{R}^7 \text{ or } \mathbb{R}^8 \longrightarrow \mathbf{y}_{\text{split}} \in \mathbb{R}^4$$

Two complementary neural formulations address distinct operational profiles:

```
                          ┌───────────────────────────────────────────────┐
                          │   Camera Pose Vector                          │
                          │   x = [p_x, p_y, p_z, q_w, q_x, q_y, q_z, (FOV)] │
                          └───────────────────────┬───────────────────────┘
                                                  │
                 ┌────────────────────────────────┴────────────────────────────────┐
                 ▼                                                                 ▼
      ┌─────────────────────────────┐                               ┌─────────────────────────────┐
      │  Model 1: Generalizer       │                               │  Model 2: Learned LUT       │
      │  3-4 Layer ResMLP           │                               │  High-Capacity / Hash-Grid  │
      │  GELU / LayerNorm           │                               │  Exact Memorization         │
      └──────────────┬──────────────┘                               └──────────────┬──────────────┘
                     │                                                             │
                     ├──────────────────────────────┬──────────────┐               │
                     ▼                              ▼              ▼               ▼
               Axis Logits                    Split Offset    Confidence      Axis & Offset
        [Prob_x, Prob_y, Prob_z]               t in [0, 1]      [0, 1]        (Exact Recall)
```

### 2.1. Model Comparison Matrix

| Specification | Model 1: Continuous Generalizer | Model 2: Learned Lookup Table (LUT) |
|---|---|---|
| **Primary Objective** | Smoothly interpolate and generalize optimal spatial partition splits across continuous, arbitrary camera trajectories. | Overfit directly on $N$ pre-profiled viewpoints to serve as a zero-error, ultra-compact learned lookup table. |
| **Network Architecture** | 3–4 Layer Residual Feedforward MLP with LayerNorm and GELU activations (hidden dim: 128/256). | High-capacity MLP, Tiny Neural Field, or Multi-Resolution Hash-Grid encoding. |
| **Input Representation ($\mathbf{x}$)** | $\mathbf{x} = [\mathbf{p}_x, \mathbf{p}_y, \mathbf{p}_z, \mathbf{q}_w, \mathbf{q}_x, \mathbf{q}_y, \mathbf{q}_z, \text{FOV}]$ | $\mathbf{x} = [\mathbf{p}_x, \mathbf{p}_y, \mathbf{p}_z, \mathbf{q}_w, \mathbf{q}_x, \mathbf{q}_y, \mathbf{q}_z]$ |
| **Output Representation ($\mathbf{y}$)** | $\mathbf{y} = [\text{Logit}_x, \text{Logit}_y, \text{Logit}_z, \text{Offset}_t]$ | $\mathbf{y} = [\text{Prob}_x, \text{Prob}_y, \text{Prob}_z, \text{Offset}_t]$ |
| **Optimization Loss Function** | $\mathcal{L} = \mathcal{L}_{\text{CE}}(\text{axis}) + \lambda \mathcal{L}_{\text{SmoothL1}}(t) + \mu \mathcal{L}_{\text{cost}}$ | $\mathcal{L} = \mathcal{L}_{\text{MSE}}(\mathbf{y}_{\text{pred}}, \mathbf{y}_{\text{gt}}) + \epsilon \|\mathbf{W}\|^2$ |
| **Primary Strength** | High generalization capacity on novel, unvisited camera angles. | Near-instantaneous exact recall of ground truth optimal points without storing full tree hierarchies. |
| **Operational Trade-off** | Potential minor suboptimality near boundary transition angles. | Reduced interpolation quality far outside the training orbit sphere. |
| **Target Inference Latency** | $< 0.05\,\text{ms}$ (GPU) / $< 0.1\,\text{ms}$ (CPU SIMD) | $< 0.02\,\text{ms}$ (Near-zero lookup overhead) |

---

## 3. View Architecture (Viewpoint Profiling & View-Dependent Partitioning)

The "View" subsystem governs how spatial decomposition adapts dynamically to camera perspective.

### 3.1. Spherical Orbit Camera Rig & Viewpoint Sampling
To ensure unbiased spherical coverage around the target 3D object:
1. **Bounding Geometry:** Calculates target centroid $\mathbf{c}$ and bounding radius $R = \frac{1}{2} \|\mathbf{b}_{\max} - \mathbf{b}_{\min}\|$.
2. **Fibonacci Lattice Sampling:** Places $N$ viewpoints evenly on the viewing sphere:
   $$\theta_i = \arccos\left(1 - \frac{2i + 1}{N}\right), \quad \phi_i = \pi (1 + \sqrt{5}) i$$
   $$\mathbf{p}_i = \mathbf{c} + (R \cdot \text{distance}) \cdot \begin{pmatrix} \sin\theta_i \cos\phi_i \\ \sin\theta_i \sin\phi_i \\ \cos\theta_i \end{pmatrix}$$
3. **Camera Orientation:** Centers target at $\mathbf{c}$ and extracts orientation quaternion $\mathbf{q} = (q_w, q_x, q_y, q_z)$ from the look-at view matrix.

### 3.2. View-Dependent Ground Truth Metric Profiling
For each viewpoint $v_i$, candidate splitting planes are evaluated across axes $\{X, Y, Z\}$ and normalized offsets $t \in [0.1, 0.9]$. The optimal partition minimizes a compound view-dependent cost function:

$$\text{Cost}(v_i, \text{split}) = w_1 \cdot \text{RayIntersections} + w_2 \cdot \text{BVHTraversalDepth} + w_3 \cdot \text{OverdrawRatio} + w_4 \cdot \text{ScreenAreaRatio}$$

The winning split configuration is labeled as the ground truth slice:
$$\text{slice}_i^* = \arg\min_{\text{split}} \text{Cost}(v_i, \text{split})$$

### 3.3. Spatial Splitting Mechanics (The Stanford Bunny Principle)
The core insight of NOSP is that **the same 3D mesh produces entirely different optimal partitions depending on the viewing perspective**:

```
     Split A: Horizontal (XZ Plane, normal +Y)     Split B: Vertical (YZ Plane, normal +X)
      Optimal for Vertical Camera View            Optimal for Lateral Camera View
       
              +---------------+                         +-------+-------+
              | Sub-Box 1     |                         | Sub-  | Sub-  |
              | (Top, Orange) |                         | Box 1 | Box 2 |
       =======|===============|======= [XZ Plane]       | (Left)| (Rt)  |
              | Sub-Box 2     |                         | (Blue)| (Org) |
              | (Bottom, Cyan)|                         |       |       |
              +---------------+                         +-------+-------+
                                                                |
                                                           [YZ Plane]
```

> Axis naming follows Raylib's Y-up frame, which is also the frame of the target mesh `external/3d/bunny.obj.txt` (+Y up; head-to-tail along X). Earlier revisions called the horizontal cut the "XY plane"; that was an error.

- **Vertical Camera Movement:** Slicing along the horizontal XZ plane allows early-out culling of either the top or bottom half of the mesh depending on camera pitch.
- **Lateral Camera Movement:** Slicing along the vertical YZ plane enables culling of the left or right sub-volume as the camera orbits laterally.

### 3.4. Real-Time View-Dependent Culling Hook
During runtime, the active camera pose feeds the neural inference engine to select and adjust the partition in real time:
1. **Pose Encoding:** Current camera $(pos, rot)$ is encoded into a normalized tensor in $< 1\,\mu\text{s}$.
2. **Inference Forward Pass:** Model outputs predicted axis $\in \{0, 1, 2\}$ and continuous split offset $t \in [0.05, 0.95]$.
3. **Dynamic AABB Rebuild:** Child bounding volumes $\mathbf{B}_1$ and $\mathbf{B}_2$ are reconstructed on the fly.
4. **Frustum Culling:** Sub-volumes are tested against camera frustum planes. If Sub-Box 2 is outside the frustum or completely occluded, all its geometry is culled before draw submission.

---

## 4. Comparative Benchmarking Engine (`compare`)

To objectively measure NOSP against traditional spatial heuristics, both pipelines feed into the unified `compare` evaluation harness:

```mermaid
flowchart LR
    Orbit["Recorded Camera Trajectory (N Viewpoints)"] --> Baseline["Static Baseline (SAH / Octree / BVH)"]
    Orbit --> NOSP["NOSP Dynamic Neural Partition"]

    subgraph Metrics["Telemetry & Comparison Metrics"]
        T1["Traversal & Intersection Count"]
        T2["Rasterization Overdraw Ratio"]
        T3["Draw Calls & Culled Vertices"]
        T4["Frame Time Delta (ms)"]
        T5["Inference Overhead Latency (ms)"]
        T6["Memory Footprint (Model vs. Static Tree)"]
    end

    Baseline --> Metrics
    NOSP --> Metrics
```

### Key Performance Targets:
- **Traversal Reduction:** $\ge 20\%$ reduction in ray-box intersection tests compared to static SAH BVH on complex viewpoints.
- **Inference Budget:** Total forward pass latency strictly capped at $< 0.1\,\text{ms}$ on GPU or $< 0.5\,\text{ms}$ on CPU SIMD.
- **Visual Parity:** Zero visual artifacts or missing geometry compared to the brute force ground truth oracle.
