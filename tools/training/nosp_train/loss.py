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
    where L_cost is E[C]/C_best under the chosen cost_scale="c_best" (see
    HybridMultiTaskLoss for the measured choice) or the raw E[C].
    where alpha advances smoothly from 0.0 to 1.0 across the training schedule.

CONSOLIDATION (backlog `consolidate-loss-and-architecture-duplication`, sub-task
`single-composite-loss`): every shared term (axis CE, offset SmoothL1, masked
depth SmoothL1, mode CE, expected cost) is implemented EXACTLY ONCE in
`nosp_train.losses.composite_model1_loss` / `expected_cost_at_offset`. This
class is a CURRICULUM ADAPTER over that single definition: it owns only the
alpha schedule and the term weights (lambda_axis = lambda_offset' = 1-alpha,
lambda_cost = alpha), never the math. The same holds for `model1.compute_loss`
and `nosp_train.train_model1.compute_loss`, so a change to any shared term
lands in every training stack at once.
"""

from __future__ import annotations

from typing import Optional, Tuple
import torch
import torch.nn as nn
import torch.nn.functional as F  # used by Model2LUTLoss below

CANDIDATE_COUNT = 153  # 3 axes x 51 offsets
# Scale of the stage-2 expected-cost term (see HybridMultiTaskLoss.cost_scale).
COST_SCALES = ("raw", "c_best")


def row_best_cost(candidate_costs: torch.Tensor) -> torch.Tensor:
    """Per-row C_best: the minimum finite candidate cost.

    Equals the record's `bestCost` field on every row of the canonical bunny
    datasets (checked exactly on all 5,000 rows of bunny_dataset_5000), so the
    normalization needs no extra column. A row with no finite candidate gets 1.0;
    the expected-cost term already scores such a row 0 (`fully_masked_rows`).
    """
    finite = torch.isfinite(candidate_costs)
    best = torch.where(finite, candidate_costs,
                       torch.full_like(candidate_costs, float("inf"))).min(dim=-1).values
    return torch.where(torch.isfinite(best), best, torch.ones_like(best))
STEPS_PER_AXIS = 51


class HybridMultiTaskLoss(nn.Module):
    """
    Two-stage curriculum loss blending supervised multi-task classification/regression
    with expected cost minimization over continuous spatial partition candidates.

    Thin adapter over `nosp_train.losses.composite_model1_loss` (see this
    module's docstring): the shared terms live there, the curriculum lives
    here.

    STAGE-2 COST SCALE (`cost_scale`, backlog `hybrid-curriculum-raw-cost-objective`):
      * "c_best": E[C] / C_best per row (>= 1; C_best = the row's minimum finite
        candidate cost, identical to the record's `bestCost`). This is the CHOSEN
        training scale: `train_model1.py` uses it by default, and it is the same
        objective `model1.compute_loss` deploys.
      * "raw": the raw expectation, ~4e4 on the bunny. Kept for reproduction
        only; the parity tests that pin it pass cost_scale="raw" explicitly
        (test_composite_loss.py). This constructor's default is "c_best", the
        same scale train_model1.py uses (backlog
        `hybrid-loss-default-scale-ambiguity`; the default is a decision
        recorded for owner revision).
    Evidence (bunny_dataset_5000, 8 epochs, warmup 5, so alpha = 1/3, 2/3, 1 on
    epochs 6-8; seeds 42 / 1337 / 2024; values at alpha = 1):
      raw:    val loss 39744 / 39839 / 39761 (= alpha * E[C]: the order-1
              supervised terms are numerically switched off); E[C]/C_best
              1.0096 / 1.0098 / 1.0090; offset MAE 0.087 / 0.149 / 0.098;
              axis accuracy 82.9 / 75.5 / 82.0 %.
      c_best: val loss 1.413 / 1.364 / 1.375; E[C]/C_best 1.0133 / 1.0141 /
              1.0138; offset MAE 0.084 / 0.082 / 0.084; axis accuracy
              82.4 / 84.6 / 84.4 %.
    Raw buys ~0.4 pp lower cost regret by giving up label fidelity (MAE +34 %
    on average, up to -9 pp axis accuracy), which is the silent trade the
    decision criteria rule out. c_best keeps the loss readable and the
    supervised terms active. Neither scale put a prediction on a degenerate
    span (0.00 % on every run). Both scales are reported as `loss_cost` /
    `loss_cost_norm` whenever the cost stage is active.
    """

    def __init__(
        self,
        lambda_offset: float = 1.0,
        warmup_epochs: int = 5,
        total_epochs: int = 30,
        temperature: float = 1.0,
        lambda_depth: float = 1.0,
        lambda_mode: float = 1.0,
        cost_scale: str = "c_best",
    ) -> None:
        super().__init__()
        if cost_scale not in COST_SCALES:
            raise ValueError(f"cost_scale must be one of {COST_SCALES}, got {cost_scale!r}")
        self.cost_scale = cost_scale
        self.lambda_offset = float(lambda_offset)
        self.warmup_epochs = int(warmup_epochs)
        self.total_epochs = int(total_epochs)
        self.temperature = float(temperature)
        self.lambda_depth = float(lambda_depth)
        self.lambda_mode = float(lambda_mode)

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
        Compute Stage 1 supervised loss (a two-term view of the shared composite).
        """
        from nosp_train.losses import composite_model1_loss
        total_warmup, terms = composite_model1_loss(
            axis_logits, offset_pred,
            axis_hard_target=target_axis,
            offset_target=target_offset,
            lambda_offset=self.lambda_offset,
        )
        return total_warmup, terms["axis_ce"], terms["offset"]

    def compute_cost_aware_loss(
        self,
        axis_logits: torch.Tensor,
        offset_pred: torch.Tensor,
        candidate_costs: torch.Tensor,
    ) -> torch.Tensor:
        """
        Compute Stage 2 cost-aware loss over full candidate grid (K = 153).

        Delegates to the shared expected-cost term `expected_cost_at_offset`
        (raw E[C], no C_best normalization — that normalized variant is
        `model1.compute_loss`'s configuration of the same term). Non-finite
        (unscoreable) candidates are MASKED out by that helper — zero value,
        zero gradient — so a real dataset's costVectors with degenerate
        candidates can never NaN-poison the weights (the guarded fix of
        `single-composite-loss`).
        """
        from nosp_train.losses import expected_cost_at_offset
        return expected_cost_at_offset(
            torch.softmax(axis_logits, dim=-1), candidate_costs, offset_pred,
            c_best=None)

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
        mode_logits: Optional[torch.Tensor] = None,
        target_mode: Optional[torch.Tensor] = None,
    ) -> Tuple[torch.Tensor, dict]:
        """
        Compute total loss with dynamic curriculum blending.

        The curriculum is expressed PURELY as weights on the shared composite
        (`nosp_train.losses.composite_model1_loss`):

            L = (1 - alpha) * (CE + lambda_offset * SmoothL1)
              + alpha * E[C]
              + lambda_depth * masked_depth + lambda_mode * L_mode

        The view-aligned depth term is ADDED to the blended total rather than
        folded into it: it is a supervised label with no cost-aware analogue on
        this grid, so it must keep training through the cost-aware phase at a
        weight that does not move with `alpha`. Both depth arguments are
        optional, so the axis/offset-only callers keep working unchanged.

        The split-mode term (plan stage 3, item 1, head A) is added on the same
        principle: L_mode = CrossEntropy(mode_logits, target_mode), where the
        target is the `view_depth_mode_label` class (0=X, 1=Y, 2=Z,
        3=VIEW_DEPTH_MODE). `lambda_mode` weights it (the plan's formula uses
        weight 1); both mode arguments are optional like the depth pair.
        """
        from nosp_train.losses import composite_model1_loss, expected_cost_at_offset

        alpha = self.get_alpha(current_epoch)
        cost_active = candidate_costs is not None and alpha > 0.0
        c_best = row_best_cost(candidate_costs) if cost_active else None

        total_loss, terms = composite_model1_loss(
            axis_logits, offset_pred,
            axis_hard_target=target_axis,
            offset_target=target_offset,
            depth_pred=depth_pred,
            depth_target=target_depth,
            mode_logits=mode_logits,
            mode_target=target_mode,
            costs=candidate_costs if cost_active else None,
            # cost_scale="raw": the raw expectation (~3e4 on the bunny), which
            # swamps the order-1 supervised terms; "c_best": E[C]/C_best (>= 1),
            # model1.compute_loss's deployment objective. See the class docstring.
            c_best=c_best if self.cost_scale == "c_best" else None,
            lambda_axis=1.0 - alpha,
            lambda_offset=(1.0 - alpha) * self.lambda_offset,
            lambda_cost=alpha if cost_active else 0.0,
            lambda_depth=self.lambda_depth,
            lambda_mode=self.lambda_mode,
        )

        metrics = {
            "loss_total": total_loss.item(),
            "loss_ce": float(terms["axis_ce"].detach()),
            "loss_smooth_l1": float(terms["offset"].detach()),
            "loss_cost": float(terms["expected_cost"].detach()),
            "loss_depth": float(terms["depth"].detach()),
            "loss_mode": float(terms["mode"].detach()),
            "alpha": alpha,
        }
        if cost_active:
            # Report BOTH scales whichever one trains, so training health stays
            # readable at alpha > 0: loss_cost is the raw E[C], loss_cost_norm the
            # mean E[C]/C_best (>= 1; 1.0 = the record's own optimum).
            with torch.no_grad():
                probs = torch.softmax(axis_logits.detach(), dim=-1)
                metrics["loss_cost"] = float(expected_cost_at_offset(
                    probs, candidate_costs, offset_pred.detach(), c_best=None))
                metrics["loss_cost_norm"] = float(expected_cost_at_offset(
                    probs, candidate_costs, offset_pred.detach(), c_best=c_best))
        return total_loss, metrics


# ---------------------------------------------------------------------------
# Model 2 (Learned LUT) composite objective
# ---------------------------------------------------------------------------

class Model2LUTLoss(nn.Module):
    """
    Composite objective for the Model 2 learned-LUT head
    (backlog `model2-lut-view-depth-output`, item `model2-depth-loss`):

        L = CE(axis_offset[:, :3], bestAxis)
            + lambda_offset * SmoothL1(axis_offset[:, 3:4], bestT)
            + lambda_depth * masked_smooth_l1(view_depth_distance, depth_gt)

    It consumes the two tensors the exported Model 2 graph emits
    (`export_model2_onnx.Model2LUT.forward` -> the frozen ONNX outputs
    "axis_offset" [B, 4] and "view_depth_distance" [B, 1]) plus the dataset
    labels. Model 2 has no real trainer yet — only the reference `Model2LUT`
    architecture — so this class is the owner of Model 2's objective and the
    place its depth term is wired until `model2_learned_lut` lands.

    The depth term is the SAME masked SmoothL1 Model 1 uses
    (`nosp_train.losses.masked_smooth_l1`): rows whose target is non-finite
    are dropped and contribute EXACTLY zero gradient to the depth head, instead
    of being regressed against the field's zero default and teaching the head
    to emit a constant. `target_depth` therefore carries NaN/inf for unlabelled
    viewpoints; an all-masked batch yields a graph-connected zero so backward()
    stays safe. When `target_depth` is omitted the depth term contributes zero
    and the objective reduces to the axis/offset pair.
    """

    def __init__(
        self,
        lambda_offset: float = 1.0,
        lambda_depth: float = 1.0,
    ) -> None:
        super().__init__()
        self.lambda_offset = float(lambda_offset)
        self.lambda_depth = float(lambda_depth)

    def forward(
        self,
        axis_offset: torch.Tensor,
        view_depth_distance: torch.Tensor,
        target_axis: torch.Tensor,
        target_offset: torch.Tensor,
        target_depth: Optional[torch.Tensor] = None,
    ) -> Tuple[torch.Tensor, dict]:
        # "axis_offset" is [B, 4] = [axis softmax (3) | sigmoid offset (1)];
        # the axis head emits probabilities, so the classification term is the
        # negative log-likelihood of the labelled axis under those probs.
        axis_probs = axis_offset[:, :3]
        offset_pred = axis_offset[:, 3:4]
        ce_loss = F.nll_loss(
            torch.log(axis_probs.clamp_min(1e-12)),
            target_axis.reshape(-1).long(),
        )
        l1_loss = F.smooth_l1_loss(offset_pred, target_offset.reshape(-1, 1))

        # View-aligned depth term. MASKED, never defaulted: a viewpoint with no
        # usable depth label contributes zero gradient to the depth head rather
        # than teaching it to emit the field's zero default. Imported lazily:
        # `losses` is the shared primitive module and must not form an import
        # cycle with this loss module.
        if target_depth is not None:
            from nosp_train.losses import masked_smooth_l1
            depth_loss = masked_smooth_l1(
                view_depth_distance.reshape(-1), target_depth.reshape(-1)
            )
        else:
            depth_loss = view_depth_distance.sum() * 0.0

        total_loss = (
            ce_loss
            + self.lambda_offset * l1_loss
            + self.lambda_depth * depth_loss
        )
        metrics = {
            "loss_total": total_loss.item(),
            "loss_ce": ce_loss.item(),
            "loss_smooth_l1": l1_loss.item(),
            "loss_depth": depth_loss.item(),
        }
        return total_loss, metrics
