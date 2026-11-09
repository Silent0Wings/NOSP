# Neural Optimal Spatial Partitioning (NOSP)
## Architecture & Engineering Specification (Raylib & C++20 High-Performance Engine)

> **Design intent authority:** [design_intent.md](design_intent.md). This specification implements the author's model/view figure. Where this document conflicts with the *concept or flow* of a figure panel, the figure wins. **Exception:** viewpoint sampling uses the Fibonacci lattice + repulsion relaxation (§3.1), which supersedes the figure's latitude-ring sketch. Target mesh: Stanford Bunny at `external/3d/bunny.obj.txt` (2,503 vertices / 4,968 triangles, Y-up).

> **Frozen contracts (owner decision 2026-11-05).** Where this document differs, these win. They match the code, so nothing had to change to meet them.
>
> | Contract | Frozen value |
> |---|---|
> | Pose record | 36-byte packed little-endian: position, rotation, fov, viewpoint id |
> | Split offset | Domain [0, 1], step 0.02, runtime clamp [0.05, 0.95] (section 3.1 says [0.1, 0.9]) |
> | Network input | Model 1: raw pose with in-graph Fourier encoding (L = 6). Model 2: C++ encoder, 28 features |
> | Rotation | Camera-to-world quaternion with q_w >= 0; existing datasets stay labelled by their recorded convention |
> | Polar axis | Y-up (the formula in section 3.1 is written Z-up) |
> | Ground truth cost | Ct * box tests + Ci * triangle tests, Ct = 1, Ci = 1.2; other terms are auxiliary |
> | Partition levels | Mesh level for labels and ray cost; instance level measured on culling only. A ray gain isn't assumed to carry over to instances |
> | Artifacts | `nosp_model1_general.onnx`, `nosp_model2_lut.onnx`; tensors `camera_pose`, `axis_offset` |

---

## 1. Executive Summary & Core Concept

Traditional spatial partitioning techniques (such as Bounding Volume Hierarchies (BVH), k-d Trees, Octrees, and Uniform Grids) partition 3D geometry using static geometric heuristics (e.g., Surface Area Heuristic (SAH), spatial median, or bounding box midpoints). While effective for generic scenes, static partitions are **view-agnostic**: a partition that is optimal for a front-facing camera can be severely suboptimal for a top-down or profile camera view.

**NOSP (Neural Optimal Spatial Partitioning)** introduces a data-driven, view-dependent spatial partitioning pipeline built on a lightweight, high-performance C++20 engine powered by **Raylib** for rendering and **ONNX Runtime** for real-time neural inference:
1. **Multi-View Profiling:** Discretizes the viewing sphere around a 3D target using an orbital Raylib camera rig.
2. **Ground Truth Slicing:** Evaluates and selects the optimal spatial split ($slice_i$) for each camera viewpoint based on measured view metrics (traversal depth, occlusion, overdraw, and ray intersections).
3. **Neural Ingestion & Learning:** Trains a lightweight neural network ($NN$) to learn the mapping from camera pose parameters $(\text{Position}, \text{Rotation}, \text{Angle})$ to optimal spatial split parameters.
4. **Real-time Inference & Caching:** Dynamically predicts optimal partition splits during runtime via ONNX Runtime C++ with sub-millisecond latency.
5. **System Validation & Fair Comparison:** Directly benchmarks neural-driven partitioning against baseline spatial partition structures (Brute Force baseline, Uniform Grid via `sparse_spatial_hash`, Octree via `attcs/Octree`, and BVH via `madmann91/bvh`) using **Google Benchmark**, **Tracy**, and **RenderDoc**.

---

## 2. End-to-End System Architecture

```mermaid
flowchart TB
    subgraph DataGen["1. Viewpoint Sampling & Data Engine (Raylib / C++20)"]
        Mesh["3D Mesh / Target Geometry (.obj / .gltf)"]
        Rig["Raylib Spherical Orbit Camera Rig\n(N Camera Viewpoints)"]
        Metrics["Viewpoint Metric Profiler\n(Overdraw, Ray Intersections, Traversal)"]
        GroundTruth["N Optimal Slices\n(slice_1, slice_2, ..., slice_n)"]
        
        Mesh --> Rig
        Rig --> Metrics
        Metrics --> GroundTruth
    end

    subgraph Baselines["2. Classical Spatial Partition Suite (C++20 Header-Only)"]
        BF["Brute Force Oracle\n(Full Frustum Test)"]
        Grid["Uniform Grid\n(queelius/sparse_spatial_hash)"]
        Octree["Octree\n(attcs/Octree - OrthoTree)"]
        BVH["Bounding Volume Hierarchy\n(madmann91/bvh)"]
    end

    subgraph NeuralSol["3. NOSP Neural Pipeline (PyTorch -> ONNX)"]
        GT_Data["Pose & Slice Pairs\n(Camera Pose -> Optimal Split)"]
        Train["PyTorch Training Stage"]
        
        subgraph Models["Model Architectures"]
            M1["Model 1: Continuous Generalizer\n(Predicts continuous split plane & offset)"]
            M2["Model 2: Learned Lookup Table\n(High-capacity memorized/quantized LUT)"]
        end
        
        ONNX["ONNX Export & Validation\n(nosp_model1_general.onnx / nosp_model2_lut.onnx)"]
        
        GT_Data --> Train
        Train --> M1 & M2
        M1 & M2 --> ONNX
    end

    subgraph Runtime["4. Raylib Runtime & Inference Engine"]
        Camera["Active Raylib Camera3D"]
        Encoder["Pose Tensor Encoder"]
        ORT["ONNX Runtime C++ Engine\n(Ort::Session CPU/DirectML)"]
        Controller["Dynamic Partition Controller"]
        FrustumExtract["Shared 6-Plane Frustum Extractor"]
        ExactTest["Common Exact AABB-Frustum Test"]
        InstancedRender["Raylib DrawMeshInstanced Submission"]
        
        Camera --> Encoder
        Encoder --> ORT
        ORT --> Controller
        Controller --> ExactTest
        Camera --> FrustumExtract
        FrustumExtract --> ExactTest
        ExactTest --> InstancedRender
    end

    subgraph Telemetry["5. Comparative Benchmarking & Profiling"]
        GBench["Google Benchmark Suite\n(Build, Update, Query microbenchmarks)"]
        TracyProf["Tracy Frame Profiler\n(CPU/GPU Zones: Query, Submission, GPU Time)"]
        RDoc["RenderDoc\n(Draw call & instance validation)"]
        Reporter["Automated CSV/Markdown Report Exporter"]
    end

    GroundTruth --> GT_Data
    ONNX --> ORT
    Baselines --> ExactTest
    Runtime --> GBench & TracyProf & RDoc
    GBench & TracyProf --> Reporter
```

---

## 3. Detailed Component Breakdown

### 3.1. Orbit Camera Rig & Ground Truth Collector (Raylib C++20)
#### Sampling Geometry
- **Fibonacci Spiral / Spherical Coordinates:** Distributes camera positions evenly on a bounding sphere of radius $R$ centered at the target object's centroid: *(Implementation note 2026-10-15, `orbit-generator-reconciliation` R2: poles on +-Y; the seed uses `(i+0.5)/N` == `(2i+1)/(2N)` in sin-elevation; the radius is the R1 auto-fit. See `Camera sampling/camera_viewpoint_sampling.md` §7.)*
  $$\theta_i = \arccos\left(1 - \frac{2i + 1}{N}\right), \quad \phi_i = \pi (1 + \sqrt{5}) i$$
  $$\mathbf{p}_i = \mathbf{c} + R \cdot \begin{pmatrix} \sin\theta_i \cos\phi_i \\ \sin\theta_i \sin\phi_i \\ \cos\theta_i \end{pmatrix}$$
- **Camera Pose Specification:** Each camera viewpoint is captured as an unconstrained 7D vector:
  $$\mathbf{v}_{\text{pose}} = [p_x, p_y, p_z, q_w, q_x, q_y, q_z]^T$$
  along with target view vector $\vec{d}_{\text{view}} = \text{normalize}(\mathbf{c} - \mathbf{p}_i)$ and field of view ($FOV$).

#### Optimal Split Metric Extraction
For each viewpoint $i$, the engine evaluates candidate planar splits across axes $\{X, Y, Z\}$ at discrete offsets $t \in [0.1, 0.9]$:
1. **Ray Intersection & Traversal Depth:** Casts a grid of $M \times M$ camera rays through the viewing frustum into the divided bounding volumes. Counts total Ray-AABB intersection tests.
2. **Overdraw / Fragment Occlusion:** Evaluates front-to-back sorting efficiency. If sub-volume 1 completely occludes sub-volume 2, all geometry in volume 2 is culled immediately.
3. **Cost Objective Function:**
   $$C(slice_k \mid pose_i) = w_1 \cdot N_{\text{traversal}} + w_2 \cdot N_{\text{tested\_tris}} + w_3 \cdot A_{\text{overlap}} + w_4 \cdot \text{BalancePen}$$
   The candidate minimizing $C$ is recorded as the Ground Truth $slice_i^* = (\text{axis}^*, \text{offset}^*)$.

---

### 3.2. Spatial Splitting Mechanics (C++ Mesh Slicing)
- **Splitting Plane Definition:** An axis-aligned plane defined by unit normal $\vec{n} \in \{ (1,0,0), (0,1,0), (0,0,1) \}$ and world-space scalar offset $d$:
  $$\vec{n} \cdot \mathbf{x} - d = 0, \quad d = b_{\min,\text{axis}} + t \cdot (b_{\max,\text{axis}} - b_{\min,\text{axis}})$$
- **Triangle Classification:**
  - Triangle centroid $\mathbf{c}_\Delta = \frac{1}{3}(\mathbf{v}_1 + \mathbf{v}_2 + \mathbf{v}_3)$.
  - Signed distance $h = \vec{n} \cdot \mathbf{c}_\Delta - d$.
  - Assigns triangle to Sub-AABB 1 ($h \ge 0$) or Sub-AABB 2 ($h < 0$).
  - Recomputes tight child bounding boxes $\mathbf{B}_1 = [\mathbf{b}_{\min}^{(1)}, \mathbf{b}_{\max}^{(1)}]$ and $\mathbf{B}_2 = [\mathbf{b}_{\min}^{(2)}, \mathbf{b}_{\max}^{(2)}]$.

> **Implementation note (2026-11-09):** this section still matches `MeshSplitter` (`include/nosp/spatial/MeshSplitter.hpp`, `src/spatial/MeshSplitter.cpp`). `h >= 0` is child 1, `h < 0` is child 2, and a NaN distance goes to child 2. The code adds a `SplitPlane` type, `SplitReject` reasons (an empty or too-small side is rejected) and a `minTriangleRatio` check. Splitters beyond the axis-aligned plane also exist, such as `BinnedSAHSplitter.hpp` and `HierarchicalSplitter.hpp`.

---

### 3.3. Dual Model Exploration (PyTorch -> ONNX)

```
                       ┌───────────────────────────────┐
                       │ Camera Pose [p_x..p_z, q_w..] │
                       └──────────────┬────────────────┘
                                      │
              ┌───────────────────────┴───────────────────────┐
              ▼                                               ▼
   ┌───────────────────────┐                       ┌───────────────────────┐
   │ Model 1: Generalizer  │                       │  Model 2: Learned LUT │
   │ 4-Layer ResMLP (GELU) │                       │ High-Capacity / Hash  │
   │ Continuous Inference  │                       │ Exact Memorization    │
   └──────────┬────────────┘                       └──────────┬────────────┘
              │                                               │
              ├───────────────┬───────────────┐               │
              ▼               ▼               ▼               ▼
        Axis Logits      Offset (t)      Confidence      Axis & Offset
         [x, y, z]        [0.0, 1.0]      [0.0, 1.0]     (Discrete LUT)
```

1. **Model 1: Continuous Generalizer (ResMLP)**
   - Input: 7D normalized camera pose.
   - Architecture: 4-layer Residual MLP with hidden dimension 128/256 and GELU activations.
   - Outputs: Multi-task heads for classification (`axis_logits`: 3D softmax) and regression (`split_offset`: Sigmoid $[0, 1]$).
   - Target: Smooth interpolation over novel camera angles and dynamic orbital paths.
2. **Model 2: Learned Lookup Table (Memorized LUT)**
   - Target: Instantaneous, exact lookup of optimal partition parameters for predefined camera orbits (e.g. cinematic tracks or fixed surveillance/game cameras).
   - Format: Exported to ONNX with minimal operator set for near-zero execution overhead.

---

### 3.4. Spatial Partitioning Comparison Suite
To ensure a scientific, defensible comparison, all backends implement the unified `SpatialIndex` interface:

```cpp
namespace nosp::spatial {

struct FrustumPlane {
    Vector3 normal;
    float distance;
};

struct Frustum {
    FrustumPlane planes[6];
};

class SpatialIndex {
public:
    virtual void Build(std::span<const BoundingBox> objects) = 0;
    virtual void Update(std::size_t id, const BoundingBox& bounds) = 0;
    virtual void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const = 0;
    virtual std::size_t MemoryUsage() const = 0;
    virtual const char* Name() const = 0;
    virtual ~SpatialIndex() = default;
};

} // namespace nosp::spatial
```

The comparison includes:
1. **`BruteForceIndex` (Baseline / Oracle):** Iterates every object and tests against the 6 frustum planes. Serves as ground truth correctness validator.
2. **`UniformGridIndex` (`sparse_spatial_hash`):** C++20 header-only sparse spatial grid by queelius. Retrieves candidate cells and tests unique object IDs.
3. **`OctreeIndex` (`attcs/Octree` / OrthoTree):** C++20 header-only bounding-box octree with built-in range queries and frustum traversal.
4. **`BVHIndex` (`madmann91/bvh`):** C++20 high-performance BVH with SAH builder. Custom iterative frustum-versus-node-AABB visitor.
5. **`NOSPNeuralIndex`:** Dynamic view-dependent partitioner using ONNX Runtime C++ predictions to position split planes and prune sub-trees based on camera pose.

> **Implementation note (2026-11-09):** the interface in `include/nosp/spatial/SpatialIndex.hpp` differs from the sketch in three ways. `Frustum` and `FrustumPlane` now live in `nosp::math` (`include/nosp/math/Frustum.hpp`) and are re-exported into `nosp::spatial`. `Query` returns the correct SET of ids in an unspecified order (callers use `QuerySorted` or sort both sides), and there are scratch-taking overloads for concurrent queries. `Name()` is `noexcept`. The five backends exist: the first four are declared in `SpatialIndex.hpp`, and `NOSPNeuralIndex` (`NOSPNeuralIndex.hpp`) derives from `SpatialIndex` and `IViewDependent`. More backends were added: `TinyBVHIndex`, `IndexiconAdapters.hpp`, `PCAOrientedIndex`, `DominantAxisIndex`, `GradientSwitchIndex` and `RefittingPCAIndex`.

---

### 3.5. Raylib Rendering & Submission Pipeline
Raylib provides direct, low-overhead OpenGL rendering without hidden engine culling:
1. **Camera Frustum Extraction:** Computes 6 clipping planes from Raylib's `Camera3D` view and projection matrices via standard Gribb-Hartmann extraction.
2. **Standardized AABB-Frustum Test:** Shared across all backends to ensure visibility count differences arise exclusively from partition efficiency, not intersection math:
   $$d = \vec{n} \cdot \mathbf{c}_{\text{box}} + \sum_{j=1}^3 |n_j| e_j + D \ge 0$$
3. **Instanced Mesh Drawing:** Visible instance transform matrices are gathered into a contiguous array and submitted in a single call via `DrawMeshInstanced(mesh, material, transforms, count)`, eliminating CPU draw-call bottlenecks.
4. **Debug Visualization:** Raylib wireframe rendering for bounding boxes (`DrawBoundingBox`), split planes (`DrawCubeWires`), camera frustum wireframes, and live 2D telemetry overlays.

---

## 4. Technical Implementation Plan in C++20 & Raylib

### Directory Structure & Responsibilities

```
NOSP-/                                  # abridged; each folder holds many more files than listed
├── include/nosp/
│   ├── camera/
│   │   ├── OrbitRig.hpp                # Spherical orbit trajectory & sampler
│   │   └── PoseSerializer.hpp          # Poses <-> JSON/CSV/binary serialization
│   ├── spatial/
│   │   ├── SpatialIndex.hpp            # Common interface plus BruteForceIndex (oracle), UniformGridIndex (sparse_spatial_hash),
│   │   │                               #   OctreeIndex (OrthoTree) and BVHIndex (madmann91/bvh); sources in src/spatial/
│   │   ├── TinyBVHIndex.hpp            # tinybvh adapter; also IndexiconAdapters.hpp, NOSPNeuralIndex.hpp
│   │   ├── MeshSplitter.hpp            # Geometric slicing & child AABB builder
│   │   └── OptimalSliceEvaluator.hpp   # Ground truth metric evaluator
│   ├── neural/
│   │   ├── OnnxRuntimeBridge.hpp       # ONNX Runtime C++ execution engine
│   │   ├── PoseTensorEncoder.hpp       # Camera3D -> Ort::Value tensor encoder
│   │   └── DynamicPartitionController.hpp # Inferred split plane manager
│   ├── render/
│   │   ├── FrustumExtractor.hpp        # Gribb-Hartmann 6-plane extraction
│   │   ├── InstancedRenderer.hpp       # Raylib DrawMeshInstanced submission
│   │   ├── PartitionGizmo.hpp          # Full gizmo: hierarchy tiers, OBBs, view-depth plane
│   │   ├── PartitionGizmoVisualizer.hpp# Wireframe 3D bounds & plane rendering
│   │   └── TelemetryOverlayHUD.hpp     # Raylib 2D on-screen metrics HUD
│   └── benchmark/
│       ├── ComparisonHarness.hpp       # Unified runner for all spatial backends
│       ├── MetricsCollector.hpp        # Latency, memory, and traversal telemetry
│       └── AutomatedReportExporter.hpp # CSV & Markdown automated reports
├── src/
│   ├── main.cpp                        # Interactive Raylib visualizer application
│   ├── camera/                         # Camera rig implementations
│   ├── spatial/                        # Spatial indices implementations
│   ├── neural/                         # ONNX bridge & controllers
│   ├── render/                         # Rendering, frustum, and gizmos
│   └── benchmark/                      # Harness, telemetry, and Google Benchmark main
├── tools/training/
│   ├── dataset_preprocessor.py         # Formats poses & ground-truth slices
│   ├── model1_generalizer.py           # PyTorch 4-layer ResMLP training script
│   ├── model2_learned_lut.py           # PyTorch learned LUT training script
│   ├── export_model2_onnx.py (and other export_*.py) # ONNX export; onnx_validation.py checks shape and numerics
│   └── nosp_train/                     # Shared training library (see tools/training/README.md)
├── assets/
│   ├── models/                         # Additional 3D meshes (see assets/models/README); canonical bunny: assets/canonical/ and external/3d/bunny.obj.txt
│   └── neural/                         # Committed ONNX models (nosp_model2_lut.onnx, nosp_view_param_predictor.onnx); nosp_model1_general.onnx is produced by training
├── external/                           # Octree, sparse_spatial_hash, bvh, tinybvh, Indexicon, onnxruntime (raylib comes via CMake FetchContent; see external/dependency.md)
├── .agents/
│   └── AGENTS.md                       # Raylib C++20 development rules
├── .ignore/
│   ├── architectural_solution.md       # This specification
│   ├── WORKFLOW_PROMPTS.md             # Planning & execution prompt templates
│   ├── todo/                           # Master & sub-category task trackers
│   └── implementation/                 # Staged engineering implementation plans
├── CMakeLists.txt                      # C++20 CMake build configuration
└── .gitignore                          # C++, CMake, Raylib, Python ignore patterns
```

### Inference Execution Flow (C++20 with ONNX Runtime)

```cpp
// Pseudocode: Zero-Allocation Runtime View-Dependent Split
#include <onnxruntime_cxx_api.h>
#include "raylib.h"
#include "nosp/spatial/SpatialIndex.hpp"

class DynamicPartitionController {
private:
    Ort::Env env_;
    Ort::Session session_;
    Ort::MemoryInfo memoryInfo_;
    std::array<float, 7> inputPoseBuffer_;
    std::array<float, 3> outputLogitsBuffer_;
    float outputOffsetBuffer_[1];
    
public:
    DynamicPartitionController(const wchar_t* modelPath)
        : env_(ORT_LOGGING_LEVEL_WARNING, "NOSP"),
          session_(env_, modelPath, Ort::SessionOptions{}),
          memoryInfo_(Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault)) {}

    nosp::spatial::SpatialSplit PredictSplit(const Camera3D& camera) {
        // 1. Encode Camera3D to normalized 7D pose buffer (Zero heap allocation)
        Vector3 pos = camera.position;
        Vector3 dir = Vector3Normalize(Vector3Subtract(camera.target, camera.position));
        // Compute orientation quaternion from forward/up
        Quaternion rot = QuaternionFromMatrix(MatrixLookAt(camera.position, camera.target, camera.up));
        
        inputPoseBuffer_ = { pos.x, pos.y, pos.z, rot.w, rot.x, rot.y, rot.z };
        
        // 2. Create tensor views referencing persistent buffers
        int64_t inputShape[] = { 1, 7 };
        Ort::Value inputTensor = Ort::Value::CreateTensor<float>(
            memoryInfo_, inputPoseBuffer_.data(), inputPoseBuffer_.size(), inputShape, 2);

        // 3. Execute inference forward pass (< 0.05ms on CPU)
        const char* inputNames[] = { "camera_pose" };
        const char* outputNames[] = { "axis_logits", "split_offset" };
        
        auto outputTensors = session_.Run(
            Ort::RunOptions{nullptr}, inputNames, &inputTensor, 1, outputNames, 2);

        // 4. Decode optimal split parameters
        const float* logits = outputTensors[0].GetTensorData<float>();
        const float* offset = outputTensors[1].GetTensorData<float>();
        
        int bestAxis = 0;
        if (logits[1] > logits[0] && logits[1] > logits[2]) bestAxis = 1;
        else if (logits[2] > logits[0] && logits[2] > logits[1]) bestAxis = 2;
        
        float splitOffset = std::clamp(offset[0], 0.05f, 0.95f);
        return { bestAxis, splitOffset };
    }
};
```

---

## 5. Development Milestones & Roadmap

1. **Phase 0: C++20 CMake Scaffolding & Dependencies**
   - Initialize CMake configuration with C++20 standard.
   - Configure Raylib (source/FetchContent), ONNX Runtime C++, and external spatial libraries (`attcs/Octree`, `queelius/sparse_spatial_hash`, `madmann91/bvh`).
   - Setup project namespaces and modular directory structure.

2. **Phase 1: Orbit Camera Rig & Viewpoint Sampling Engine**
   - Implement spherical camera orbit generator and viewpoint sampling.
   - Build C++ mesh slicing engine and ray-AABB traversal metric profiler.
   - Extract ground truth optimal splits across camera poses and export dataset (`(pose, slice)` pairs).

3. **Phase 2: Machine Learning & Model Training Pipeline**
   - Implement PyTorch training scripts for Model 1 (Continuous ResMLP) and Model 2 (Learned LUT).
   - Export models to ONNX and validate operator compatibility and numerical consistency.

4. **Phase 3: Raylib Runtime Integration & Inference Engine**
   - Implement ONNX Runtime C++ bridge and pose tensor encoder.
   - Implement dynamic partition controller and wire into Raylib's `DrawMeshInstanced` pipeline.
   - Build 3D partition gizmo visualizer and 2D live telemetry HUD.

5. **Phase 4: Comparative Benchmarking & Telemetry**
   - Integrate Google Benchmark for headless isolated microbenchmarks (Build, Update, Query).
   - Instrument interactive application with Tracy profiler zones.
   - Verify draw calls and pipeline states via RenderDoc.
   - Generate automated CSV/Markdown comparative performance reports.
