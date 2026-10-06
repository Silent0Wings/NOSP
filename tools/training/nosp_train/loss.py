"""
Hybrid Multi-Task & Cost-Aware Loss Module for Model 1 Generalizer
(tools/training/nosp_train/loss.py)

Implements the two-stage curriculum loss:
  Stage 1 (Warmup):
    L_warmup = CrossEntropy(axis_logits, bestAxis) + lambda_offset * SmoothL1(offset_pred, bestOffset)

  Stage 2 (Cost-Aware):
    L_cost = ExpectedCost(prob_grid, candidate_costs) = sum_k p_k * c_k

  Hybrid Curriculum:
    L_total = (1 - alpha) * L_warmup + alpha * L_cost
    where alpha advances smoothly from 0.0 to 1.0 across the training schedule.
"""

from __future__ import annotations

from typing import Optional, Tuple
import torch
import torch.nn as nn
import torch.nn.functional as F

CANDIDATE_COUNT = 153  # 3 axes x 51 offsets
STEPS_PER_AXIS = 51


class HybridMultiTaskLoss(nn.Module):
    """
    Two-stage curriculum loss blending supervised multi-task classification/regression
    with expected cost minimization over continuous spatial partition candidates.
    """

    def __init__(
        self,
        lambda_offset: float = 1.0,
        warmup_epochs: int = 5,
        total_epochs: int = 30,
        temperature: float = 1.0,
        lambda_depth: float = 1.0,
    ) -> None:
        super().__init__()
        self.lambda_offset = float(lambda_offset)
        self.warmup_epochs = int(warmup_epochs)
        self.total_epochs = int(total_epochs)
        self.temperature = float(temperature)
        self.lambda_depth = float(lambda_depth)

    def get_alpha(self, current_epoch: int) -> float:
        """
        Compute blend factor alpha in [0.0, 1.0] for the current epoch.
        0.0 = Pure supervised warmup; 1.0 = Pure cost-aware optimization.
        """
        if current_epoch <= self.warmup_epochs:
            return 0.0
        transition_span = max(1, self.total_epochs - self.warmup_epochs)
        alpha = float(current_epoch - self.warmup_epochs) / float(transition_span)
        return float(min(1.0, max(0.0, alpha)))

    def compute_warmup_loss(
        self,
        axis_logits: torch.Tensor,
        offset_pred: torch.Tensor,
        target_axis: torch.Tensor,
        target_offset: torch.Tensor,
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """
        Compute Stage 1 supervised loss.
        """
        ce_loss = F.cross_entropy(axis_logits, target_axis)
        l1_loss = F.smooth_l1_loss(offset_pred.squeeze(-1), target_offset)
        total_warmup = ce_loss + self.lambda_offset * l1_loss
        return total_warmup, ce_loss, l1_loss

    def compute_cost_aware_loss(
        self,
        axis_logits: torch.Tensor,
        offset_pred: torch.Tensor,
        candidate_costs: torch.Tensor,
    ) -> torch.Tensor:
        """
        Compute Stage 2 cost-aware loss over full candidate grid (K = 153).
        """
        batch_size = axis_logits.shape[0]
        axis_probs = F.softmax(axis_logits, dim=-1)  # (B, 3)

        # Discretize predicted offset into 51-step soft distribution
        t_clamped = torch.clamp(offset_pred.squeeze(-1), 0.0, 1.0)  # (B,)
        t_indices = t_clamped * float(STEPS_PER_AXIS - 1)  # [0, 50]
        i0 = torch.clamp(t_indices.floor().long(), 0, STEPS_PER_AXIS - 1)
        i1 = torch.clamp(i0 + 1, 0, STEPS_PER_AXIS - 1)
        w1 = t_indices - i0.float()
        w0 = 1.0 - w1

        t_probs = torch.zeros(batch_size, STEPS_PER_AXIS, device=axis_logits.device)
        t_probs.scatter_add_(1, i0.unsqueeze(1), w0.unsqueeze(1))
        t_probs.scatter_add_(1, i1.unsqueeze(1), w1.unsqueeze(1))  # (B, 51)

        # Outer product of axis probabilities and offset distribution -> (B, 3, 51) -> (B, 153)
        grid_probs = torch.bmm(axis_probs.unsqueeze(2), t_probs.unsqueeze(1)).view(batch_size, -1)

        # Expected cost = sum_k p_k * c_k
        expected_cost = torch.sum(grid_probs * candidate_costs, dim=-1)
        return torch.mean(expected_cost)

    def forward(
        self,
        axis_logits: torch.Tensor,
        offset_pred: torch.Tensor,
        target_axis: torch.Tensor,
        target_offset: torch.Tensor,
        candidate_costs: Optional[torch.Tensor] = None,
        current_epoch: int = 0,
        depth_pred: Optional[torch.Tensor] = None,
        target_depth: Optional[torch.Tensor] = None,
    ) -> Tuple[torch.Tensor, dict]:
        """
        Compute total loss with dynamic curriculum blending.

        The view-aligned depth term is ADDED to the blended total rather than
        folded into it: it is a supervised label with no cost-aware analogue on
        this grid, so it must keep training through the cost-aware phase at a
        weight that does not move with `alpha`. Both depth arguments are
        optional, so the axis/offset-only callers keep working unchanged.
        """
        warmup_loss, ce_loss, l1_loss = self.compute_warmup_loss(
            axis_logits, offset_pred, target_axis, target_offset
        )

        alpha = self.get_alpha(current_epoch)

        if candidate_costs is not None and alpha > 0.0:
            cost_loss = self.compute_cost_aware_loss(axis_logits, offset_pred, candidate_costs)
            total_loss = (1.0 - alpha) * warmup_loss + alpha * cost_loss
        else:
            cost_loss = torch.tensor(0.0, device=axis_logits.device)
            total_loss = warmup_loss

        # Imported lazily: `losses` is the shared primitive module and must not
        # form an import cycle with this older loss class.
        if depth_pred is not None and target_depth is not None:
            from nosp_train.losses import masked_smooth_l1
            depth_loss = masked_smooth_l1(depth_pred.reshape(-1),
                                          target_depth.reshape(-1))
            total_loss = total_loss + self.lambda_depth * depth_loss
        else:
            depth_loss = torch.tensor(0.0, device=axis_logits.device)

        metrics = {
            "loss_total": total_loss.item(),
            "loss_ce": ce_loss.item(),
            "loss_smooth_l1": l1_loss.item(),
            "loss_cost": cost_loss.item() if isinstance(cost_loss, torch.Tensor) else 0.0,
            "loss_depth": depth_loss.item() if isinstance(depth_loss, torch.Tensor) else 0.0,
            "alpha": alpha,
        }
        return total_loss, metrics
