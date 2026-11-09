# Supervised Brute-Force Search & Training Pipeline
## Generating Ground-Truth Spatial Split Labels via Measured View Traversal

> **Core Workflow**: Run an exhaustive brute-force search over candidate split parameters for a single 3D model and fixed camera view, measure actual ray traversal performance, extract the winning configuration as a ground-truth label, and train a supervised neural model to predict optimal split parameters directly from camera view descriptors.

```mermaid
flowchart TD
    subgraph Step1["Step 1: Search Space Discretization"]
        Mesh["Target 3D Mesh\n(e.g., Stanford Bunny)"]
        Cam["Fixed Camera Pose\n(p, yaw, pitch, fov)"]
        Candidates["Generate ~150 Split Candidates\n- Axis ∈ {X, Y, Z}\n- Position t ∈ [0.0, 1.0] (step 0.02)\n- Leaf size & bin count"]
    end

    subgraph Step2["Step 2: Candidate Ray Tracing & Measurement"]
        Rays["Generate & Cache View Rays\n(Cached once per view)"]
        Loop["For each SplitCandidate:\n1. Build BVH/KD with split\n2. Trace cached view rays\n3. Record box & triangle tests\n4. Cost = Ct*boxTests + Ci*triTests"]
        Winner["Sort & Extract Best Candidate\nBest = argmin(Cost)\nAlso record Default SAH Cost"]
    end

    subgraph Step3["Step 3: Multi-View Orbit Iteration"]
        Dataset["Repeat across N Views\n(Fibonacci + Relaxation)\nExport CSV / Binary Dataset"]
    end

    subgraph Step4["Step 4: Supervised MLP Training"]
        MLP["Train 4-Layer ResMLP (GELU)\nInput: [pos, sin/cos(angles), fov]\nHead 1: Softmax(Axis)\nHead 2: Sigmoid(Position)"]
    end

    subgraph Step5["Step 5: Held-Out Validation"]
        Compare["Compare on Unseen Views:\nPredicted Cost vs.\nBrute-Force Best vs.\nDefault Static SAH"]
    end

    Mesh & Cam --> Candidates
    Cam --> Rays
    Candidates & Rays --> Loop
    Loop --> Winner
    Winner --> Dataset
    Dataset --> MLP
    MLP --> Compare
```

> **Implementation note (2026-11-09):** the C++ below is a sketch, and the helper names in it (`GenerateCandidateSplits`, `EvaluateViewCandidates`, `BuildWithSplit`, `TraceRaySet`) are not in the repo. The real code is `OptimalSliceEvaluator` (`include/nosp/spatial/OptimalSliceEvaluator.hpp`, with `CandidateSplit` and `EvaluationResult`), the dataset writer `BatchDataCollector` (`BatchDataCollector.hpp`), and `HeadroomEvaluator.hpp` for the default-SAH headroom. The cost `Ct*boxTests + Ci*triTests` with Ct = 1, Ci = 1.2 and the 0.02 offset step match the frozen contracts in `.ignore/architectural_solution.md`. The frozen network input is the raw pose with an in-graph Fourier encoding, not the yaw/pitch features in Step 4, and the dataset is a binary pose record, not the CSV in Step 3.

---

## 1. Step 1: Define Search Space for One View

For a single mesh and a fixed camera pose, generate an exhaustive grid of candidate spatial split configurations across all three coordinate axes.

```cpp
#include <vector>

struct SplitCandidate {
    int axis;           // 0: X, 1: Y, 2: Z (or continuous angle for BSP)
    float position;     // Normalized [0.0, 1.0] along bounding box extent
    int leafSize = 4;   // Primitives per leaf
    int binCount = 16;  // SAH evaluation bins
    
    // Performance metrics
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    double buildTimeMs = 0.0;
    double traceTimeMs = 0.0;
    float cost = 0.0f;
};

std::vector<SplitCandidate> GenerateCandidateSplits(float stepSize = 0.02f) {
    std::vector<SplitCandidate> candidates;
    candidates.reserve(static_cast<std::size_t>(3 * (1.0f / stepSize + 1)));

    for (int axis = 0; axis < 3; ++axis) {
        for (float t = 0.0f; t <= 1.0f; t += stepSize) {
            SplitCandidate c;
            c.axis = axis;
            c.position = t;
            candidates.push_back(c);
        }
    }
    return candidates; // ~153 candidates per view sweep
}
```

---

## 2. Step 2: Evaluate Every Candidate Against the Cached View Rays

To avoid wasting cycles regenerating rays for every candidate split, **generate the camera ray grid once per viewpoint and cache it**:

```cpp
#include "raylib.h"
#include <algorithm>

struct TraversalStats {
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    double traceTimeMs = 0.0;
};

// Evaluate candidate splits against a fixed viewpoint
SplitCandidate EvaluateViewCandidates(
    const Mesh& mesh,
    const Camera3D& camera,
    int screenWidth,
    int screenHeight,
    std::vector<SplitCandidate>& candidates,
    float Ct = 1.0f,  // Cost of node box test
    float Ci = 1.2f,  // Cost of triangle intersection
    float* outDefaultSahCost = nullptr)
{
    // 1. Generate & cache ray set once for this camera view
    std::vector<Ray> viewRays = GenerateCameraRayGrid(camera, screenWidth, screenHeight);

    // 2. Measure default SAH baseline for headroom tracking
    if (outDefaultSahCost) {
        auto defaultBvh = BuildDefaultSAHBVH(mesh);
        TraversalStats defStats = TraceRaySet(defaultBvh, viewRays);
        *outDefaultSahCost = defStats.boxTests * Ct + defStats.triTests * Ci;
    }

    // 3. Evaluate each candidate split
    for (auto& c : candidates) {
        // Construct partitioned structure overriding root split with candidate parameters
        auto bvh = BuildWithSplit(mesh, c.axis, c.position, c.leafSize, c.binCount);
        
        // Trace cached rays and record exact execution metrics
        TraversalStats stats = TraceRaySet(bvh, viewRays);
        c.boxTests = stats.boxTests;
        c.triTests = stats.triTests;
        c.traceTimeMs = stats.traceTimeMs;
        c.cost = stats.boxTests * Ct + stats.triTests * Ci;
    }

    // 4. Extract ground-truth minimum-cost configuration
    SplitCandidate best = *std::min_element(
        candidates.begin(), candidates.end(),
        [](const SplitCandidate& a, const SplitCandidate& b) {
            return a.cost < b.cost;
        }
    );

    return best;
}
```

---

## 3. Step 3: Multi-View Orbit Dataset Generation

Iterate across $N$ camera viewpoints distributed evenly across the bounding sphere (using Fibonacci sampling + Thomson repulsion relaxation):

```cpp
void GenerateSupervisedDataset(
    const Mesh& mesh,
    const std::vector<Camera3D>& orbitCameras,
    const std::string& outputCsvPath)
{
    std::ofstream csv(outputCsvPath);
    csv << "cam_x,cam_y,cam_z,cam_yaw,cam_pitch,fov,best_axis,best_pos,best_cost,sah_cost,headroom_pct\n";

    for (std::size_t i = 0; i < orbitCameras.size(); ++i) {
        const auto& cam = orbitCameras[i];
        auto candidates = GenerateCandidateSplits(0.02f);
        
        float sahCost = 0.0f;
        SplitCandidate best = EvaluateViewCandidates(mesh, cam, 64, 64, candidates, 1.0f, 1.2f, &sahCost);

        float headroomPct = (sahCost > 0.0f) ? ((sahCost - best.cost) / sahCost) * 100.0f : 0.0f;

        // Compute Euler angles
        Vector3 dir = Vector3Normalize(Vector3Subtract(cam.target, cam.position));
        float yaw = std::atan2(dir.z, dir.x);
        float pitch = std::asin(dir.y);

        csv << cam.position.x << "," << cam.position.y << "," << cam.position.z << ","
            << yaw << "," << pitch << "," << cam.fovy << ","
            << best.axis << "," << best.position << ","
            << best.cost << "," << sahCost << "," << headroomPct << "\n";
    }
}
```

---

## 4. Step 4: Supervised MLP Training (Imitation Learning)

Because every training label represents an empirically verified optimal split rather than an ungrounded heuristic, training the network is a straightforward supervised imitation regression task:

### Input Feature Vector:
$$\mathbf{x} = \left[ p_x, p_y, p_z, \sin(\text{yaw}), \cos(\text{yaw}), \sin(\text{pitch}), \cos(\text{pitch}), \text{FOV} \right]$$

### Model Architecture:
- Backbone: 4 Fully-Connected Layers (128 units, GELU activation, LayerNorm).
- **Head 1 (Axis Selection)**: Softmax over $\{X, Y, Z\}$ ($3$ logits).
- **Head 2 (Split Position)**: Sigmoid-bounded offset $\hat{t} \in [0, 1]$.

### Multi-Task Loss:
$$\mathcal{L} = \lambda_{\text{axis}} \cdot \mathcal{L}_{\text{CE}}(\hat{\mathbf{a}}, \mathbf{a}^*) + \lambda_{\text{pos}} \cdot \mathcal{L}_{\text{SmoothL1}}(\hat{t}, t^*)$$

---

## 5. Step 5: Held-Out Viewpoint Validation Protocol

For unseen camera angles on the validation sphere, measure three metrics:
1. $\text{Cost}_{\text{Predicted}}$: Traversal cost of the split predicted by the neural forward pass ($< 0.05\text{ ms}$).
2. $\text{Cost}_{\text{Best}}$: True empirical minimum from brute-force candidate sweep ($\sim 15\text{ ms}$ search).
3. $\text{Cost}_{\text{SAH}}$: Standard view-agnostic static SAH split.

### Verification Criteria:
$$\text{Cost}_{\text{Best}} \le \text{Cost}_{\text{Predicted}} < \text{Cost}_{\text{SAH}}$$
$$\text{Efficiency Ratio} = \frac{\text{Cost}_{\text{SAH}} - \text{Cost}_{\text{Predicted}}}{\text{Cost}_{\text{SAH}} - \text{Cost}_{\text{Best}}} \ge 85\%$$

If the predicted split recovers $> 85\%$ of the headroom between static SAH and the brute-force optimum in microseconds, the model successfully replaces the expensive per-view search with instantaneous inference.
