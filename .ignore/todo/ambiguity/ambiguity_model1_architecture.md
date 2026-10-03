# Design Decision: Model 1 Generalizer Loss Function & Output Head Layout

> **Status:** ✅ RESOLVED  
> **Topic:** Model 1 loss formulation (multi-task vs. cost-aware) and regression head topology.

---

## 1. Problem Statement
Model 1 generalizes optimal split prediction across unseen camera trajectories (`tools/training/model1_generalizer.py` & `notebooks/model1_continuous_generalizer.ipynb`).

Two key architectural choices addressed:
1. **Loss Formulation:** Multi-task loss ($\text{CE}(\text{axis}) + \lambda \cdot \text{SmoothL1}(t)$) vs. Cost-aware loss ($\mathbb{E}[C] = \sum p_k \cdot c_k$ over the 153-candidate grid)?
2. **Offset Head Layout:** Single global split offset $t \in [0, 1]$ vs. 3 per-axis offsets $(t_X, t_Y, t_Z)$?

---

## 2. Resolved Decisions

### 1. Hybrid Training Strategy (Warmup CE/L1 $\to$ Cost-Aware Fine-Tuning)
- **Decision:** Adopt a two-stage hybrid training scheme:
  - **Stage 1 (Warmup):** Train with standard multi-task loss for rapid, stable convergence:
    $$\mathcal{L}_{\text{warmup}} = \mathcal{L}_{\text{CE}}(\hat{\mathbf{a}}, \mathbf{a}^*) + \lambda \cdot \mathcal{L}_{\text{SmoothL1}}(\hat{t}, t^*)$$
  - **Stage 2 (Fine-tuning):** Transition to **Cost-Aware Loss** over candidate partition evaluations:
    $$\mathcal{L}_{\text{cost}} = \sum_{k=1}^{153} p_k \cdot C_k$$
- **Rationale:** Captures the continuous optimization landscape where multiple candidate cutting planes achieve near-identical traversal costs (e.g. horizontal vs. vertical cuts on the bunny torso), avoiding harsh penalties on near-optimal alternative splits.

### 2. Single Global Offset Head ($t \in [0.0, 1.0]$)
- **Decision:** The network uses a single global regression head bounded via Sigmoid:
  $$\hat{t} = \sigma(\mathbf{W}_{\text{offset}} \mathbf{h} + b_{\text{offset}}) \in [0.0, 1.0]$$
- **Architecture Signature:**
  - Input: `camera_pose [batch, 28]` (Fourier encoded).
  - Dual Heads:
    - `axis_logits [batch, 3]`: Softmax over $\{X, Y, Z\}$.
    - `split_offset [batch, 1]`: Sigmoid normalized plane cut position.
- **Rationale:** Matches the frozen C++ `OnnxRuntimeBridge.cpp::CreateModel1Bridge` contract. The Fourier-encoded ResMLP backbone already provides sufficient capacity to condition the offset on full camera pose without needing a 3× larger output head.