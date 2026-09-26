# Implementation Plan: Model 1: Continuous Generalizer
> **Component:** `model1-generalizer` | **Difficulty:** Medium | **Effort:** Medium  
> **Source Target:** `tools/training/model1_generalizer.py`  
> **Traceability:**  
> - **Todo Item:** [model1-generalizer](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_models_ml.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.3)  
> **Status:** 🟡 Planned  

---

## 1. Abstracted Goals
- Design and train Model 1 for continuous spatial split generalization across unseen camera trajectories.
- Learn a smooth mapping from 7D camera poses to optimal split axis and continuous offset.

---

## 2. Staged Implementation Plan

### Stage 1: Architecture Design & Loss Formulation
- [ ] **Item 1:** Implement 4-layer Residual MLP with hidden dim 128/256, LayerNorm, and GELU activations.
- [ ] **Item 2:** Formulate multi-task loss $\mathcal{L} = \mathcal{L}_{	ext{CE}}(	ext{axis}) + \lambda \mathcal{L}_{	ext{MSE}}(t)$.

### Stage 2: Training Loop & Validation
- [ ] **Item 3:** Train using AdamW with cosine annealing learning rate scheduler.
- [ ] **Item 4:** Validate interpolation accuracy on novel camera orbit trajectories.

---

## 3. Acceptance Criteria & Verification
- [ ] Axis classification accuracy $> 90\%$ on test set.
- [ ] Offset mean absolute error $< 0.05$ on test set.
- [ ] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
