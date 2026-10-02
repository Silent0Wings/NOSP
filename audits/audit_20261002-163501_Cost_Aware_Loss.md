# Audit: Cost-Aware Loss Functions

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**
>   - *Action*: Task is fully complete and verified. **Do not modify audited code.** Proceed to the next task in the roadmap (`model1-generalizer` and `training-experiment-infrastructure`).

- **Date:** 2026-10-02 16:35:01
- **Scope:**
  - Package: [`tools/training/nosp_train/__init__.py`](file:///c:/Users/silent/Github/NOSP-/tools/training/nosp_train/__init__.py), [`tools/training/nosp_train/losses.py`](file:///c:/Users/silent/Github/NOSP-/tools/training/nosp_train/losses.py)
  - Test Suite: [`tools/training/tests/test_losses.py`](file:///c:/Users/silent/Github/NOSP-/tools/training/tests/test_losses.py)
- **Target/Oracle:**
  - Model Architecture Spec: [`.ignore/Model architecture/model_architecture.md:section 4.1`](file:///c:/Users/silent/Github/NOSP-/.ignore/Model%20architecture/model_architecture.md)
  - Todo Item: [`.ignore/todo/todo.md:514-524`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md#L514-L524)
- **Method:** Static code audit, mathematical invariance checking, PyTest execution (`test_losses.py`), CTest verification.
- **Overall verdict:** GOOD
- **Alignment score:** 100% (6 met, 0 partial, 0 missed of 6 requirements)

## Summary
The `cost-aware-loss` component introduces non-strict, cost-surrogate training loss functions into the PyTorch ML pipeline via the `nosp_train.losses` package. It implements cross-entropy against temperature-scaled target distributions ($\text{softmax}(-\mathbf{c}/\tau)$), normalized expected traversal cost $\mathbb{E}[C]/C_{\text{best}}$, and continuous piecewise-linear cost interpolation over candidate offset grids ($t \in [0, 1]$). Mathematical tie-permutation invariance and near-tie tolerance (preventing the $>50$ nat penalty of hard cross-entropy when selecting tied candidate splits) are proven across 18 passing PyTest assertions.

## Requirements Traceability

| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | Soft-Label Cross-Entropy Loss | `todo.md` L518, Spec §4.1 | GOOD | [losses.py:87-106](file:///c:/Users/silent/Github/NOSP-/tools/training/nosp_train/losses.py#L87-L106) | Evaluates cross-entropy against `build_soft_labels` targets; handles single-source-of-truth target generation. |
| R2 | Expected Cost Loss ($\mathbb{E}[C]/C_{\text{best}}$) | `todo.md` L519, Spec §4.1 | GOOD | [losses.py:109-142](file:///c:/Users/silent/Github/NOSP-/tools/training/nosp_train/losses.py#L109-L142) | Computes expected candidate cost normalized by per-sample optimal cost $C_{\text{best}}$; caps $+\infty$ degenerate candidates safely. |
| R3 | Continuous Offset Interpolation | `todo.md` L520, Spec §4.1 | GOOD | [losses.py:145-194](file:///c:/Users/silent/Github/NOSP-/tools/training/nosp_train/losses.py#L145-L194) | Piecewise-linear cost interpolation at continuous offset $\hat{t} \in [0, 1]$ providing continuous cost gradients for regression heads. |
| R4 | Argmin Minimization & Tie Permutation Invariance | `todo.md` L521 | GOOD | [test_losses.py:78-150](file:///c:/Users/silent/Github/NOSP-/tools/training/tests/test_losses.py#L78-L150) | Proves losses achieve exact minimum (expected cost $= 1.0$) at the optimal candidate and remain strictly invariant under candidate tie permutations. |
| R5 | Near-Tie Tolerance Proof | Spec §4.1 | GOOD | [test_losses.py:151-178](file:///c:/Users/silent/Github/NOSP-/tools/training/tests/test_losses.py#L151-L178) | Demonstrates that choosing a near-tie candidate incurs $<1\%$ cost-aware penalty versus $>50$ nats for hard cross-entropy. |
| R6 | Dual Backend Architecture & Torch Autograd | Architecture Rule | GOOD | [losses.py:18-40](file:///c:/Users/silent/Github/NOSP-/tools/training/nosp_train/losses.py#L18-L40) | Provides pure NumPy reference implementations alongside autograd-differentiable PyTorch twins gated cleanly by `importorskip`. |

## Findings

### Bugs
None found.

### Needs Work
None found.

### Out of Scope / Misaligned
None found.

### Good
- **Single Source of Truth:** Reuses `build_soft_labels` from `dataset_preprocessor` to maintain target distribution parity.
- **Degenerate Candidate Handling:** Caps infinite costs at $10\times$ the maximum finite cost, preventing NaN propagation while guaranteeing heavy penalties for invalid candidates.
- **Near-Tie Robustness:** Eliminates optimization instability when multiple split axes yield identical ray traversal performance.

## Prioritized Action List
1. Preserve `nosp_train/losses.py` (Case 1: 100% Alignment, 0 Open Items).
2. Unblock and implement `training-experiment-infrastructure` and `model1-generalizer`.

## Assumptions & Limits
- Costs follow axis-major layout ($K = 153 = 3 \text{ axes} \times 51 \text{ steps}$) matching Dataset Schema v1.
