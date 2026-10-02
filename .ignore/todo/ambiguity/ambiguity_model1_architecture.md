# Design Ambiguity: Model 1 Generalizer Loss Function & Output Head Layout

## Problem Statement
Model 1 generalizes optimal split prediction across unseen camera trajectories (`tools/training/model1_generalizer.py`). 

Two key architectural choices require alignment:
1. **Loss Formulation:** Should Model 1 be trained with a multi-task loss ($\text{CE}(\text{axis}) + \lambda \cdot \text{SmoothL1}(t)$) or with a **cost-aware loss** ($\mathbb{E}[C] = \sum p_k \cdot c_k$ over the 153 candidate grid)? The cost-aware loss natively handles near-tie candidate splits where multiple axes yield virtually identical traversal costs.
2. **Offset Head Layout:** Should the regression head output a single global split offset $t \in [0, 1]$ shared across all axes, or 3 separate per-axis offsets $(t_X, t_Y, t_Z)$ conditioned on the chosen split axis?

=========================
