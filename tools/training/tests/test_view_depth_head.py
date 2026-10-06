"""
View-aligned depth head coverage (view-aligned-depth-slicing, plan stage 3).

Three properties are pinned here because each fails SILENTLY if it breaks:

  1. The depth head can only emit the admissible slider band [0.05, 0.95] --
     a split at either extreme collapses the partition to one side, so the head
     must be squashed into the band rather than trusted to stay there.
  2. The depth loss MASKS unlabelled rows instead of regressing against the
     field's zero default, so a sparsely labelled dataset cannot teach the head
     to emit a constant.
  3. view_depth_mode_label() derives the axis-vs-view-aligned winner WITHOUT
     ever widening bestAxis past 0/1/2, which is the axis head's ONNX contract.

Extended by `view-depth-mode-classification-head` (plan stage 3, item 1,
head A): the mode head's class domain is pinned to that derived label's range
(0..3) and `forward_with_mode` is pinned to extend — never alter — the frozen
3-tuple forward. Mode-head loss/export/evaluation coverage lives in
test_mode_head.py.

Kept deliberately separate from test_model1_generalizer.py so these can be
read and run in isolation from that file's dataset fixtures.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from nosp_schema import DATASET_RECORD_DTYPE  # noqa: E402
from nosp_train import losses, model1  # noqa: E402


def _model(bands: int = 2, hidden: int = 32, depth: int = 2):
    return model1.SplitResMLP(in_dim=model1.POSE_DIM, hidden_width=hidden,
                              depth=depth, bands=bands)


def _batch(n: int = 8, depth_labels=None):
    g = torch.Generator().manual_seed(11)
    depth = (torch.rand(n, generator=g) if depth_labels is None
             else torch.tensor(depth_labels, dtype=torch.float32))
    return {
        "pose": torch.randn(n, model1.POSE_DIM, generator=g),
        "axis": torch.zeros(n, dtype=torch.long),
        "offset": torch.rand(n, 1, generator=g),
        "costs": torch.rand(n, 153, generator=g) * 100.0 + 1.0,
        "best_cost": torch.full((n,), 50.0),
        "depth": depth,
    }


_T_GRID = torch.linspace(0.0, 1.0, 51)


# ---------------------------------------------------------------------------
# 1. The depth head cannot leave the slider band
# ---------------------------------------------------------------------------

def test_depth_head_stays_inside_slider_band():
    m = _model().eval()
    with torch.no_grad():
        for scale in (1.0, 1e3, 1e6):
            poses = torch.randn(64, model1.POSE_DIM) * scale
            _, _, depth_t = m(poses)
            assert depth_t.shape == (64, 1)
            assert bool(torch.isfinite(depth_t).all())
            assert float(depth_t.min()) >= model1.VIEW_DEPTH_T_MIN
            assert float(depth_t.max()) <= model1.VIEW_DEPTH_T_MAX


def test_depth_head_band_holds_for_saturated_logits():
    """Extreme weights, not just extreme inputs: the squash is what enforces it."""
    m = _model().eval()
    with torch.no_grad():
        m.depth_head.weight.fill_(1e6)
        m.depth_head.bias.fill_(1e6)
        _, _, hi = m(torch.zeros(8, model1.POSE_DIM))
        m.depth_head.weight.fill_(-1e6)
        m.depth_head.bias.fill_(-1e6)
        _, _, lo = m(torch.zeros(8, model1.POSE_DIM))

    assert float(hi.min()) >= model1.VIEW_DEPTH_T_MIN
    assert float(hi.max()) <= model1.VIEW_DEPTH_T_MAX
    assert float(lo.min()) >= model1.VIEW_DEPTH_T_MIN
    assert float(lo.max()) <= model1.VIEW_DEPTH_T_MAX
    # Saturating at the band ends, not clamped somewhere in the middle.
    assert float(hi.min()) > 0.5
    assert float(lo.max()) < 0.5


def test_predict_exposes_depth_t_and_axis_head_stays_three_wide():
    m = _model().eval()
    with torch.no_grad():
        out = m.predict(torch.randn(5, model1.POSE_DIM))
    assert {"axis_logits", "axis_probs", "axis", "offset", "depth_t"} <= set(out)
    assert out["axis_logits"].shape == (5, 3)  # existing ONNX contract
    assert out["depth_t"].shape == (5, 1)


# ---------------------------------------------------------------------------
# 2. The depth loss masks instead of defaulting
# ---------------------------------------------------------------------------

def test_masked_smooth_l1_numpy_ignores_non_finite_targets():
    pred = np.array([0.0, 0.0, 0.0], dtype=np.float64)
    target = np.array([1.0, np.nan, np.inf], dtype=np.float64)
    # Only the finite row counts: SmoothL1(0, 1) at beta=1 is 0.5.
    assert losses.masked_smooth_l1_numpy(pred, target, beta=1.0) == pytest.approx(0.5)


def test_masked_smooth_l1_numpy_all_masked_is_zero():
    pred = np.array([1.0, 2.0], dtype=np.float64)
    target = np.array([np.nan, np.inf], dtype=np.float64)
    assert losses.masked_smooth_l1_numpy(pred, target) == 0.0


def test_masked_smooth_l1_torch_matches_numpy_twin():
    rng = np.random.default_rng(7)
    pred = rng.normal(size=16).astype(np.float32)
    target = rng.normal(size=16).astype(np.float32)
    target[[2, 5, 11]] = np.nan
    expected = losses.masked_smooth_l1_numpy(pred, target, beta=1.0)
    got = losses.masked_smooth_l1(torch.tensor(pred), torch.tensor(target), beta=1.0)
    assert float(got) == pytest.approx(expected, rel=1e-5)


def test_masked_smooth_l1_all_masked_still_backprops():
    pred = torch.tensor([1.0, 2.0], requires_grad=True)
    target = torch.tensor([float("nan"), float("inf")])
    loss = losses.masked_smooth_l1(pred, target)
    assert float(loss) == 0.0
    loss.backward()  # must not raise on an all-masked batch
    assert pred.grad is not None
    assert bool(torch.isfinite(pred.grad).all())


def test_masked_smooth_l1_gives_masked_rows_no_gradient():
    pred = torch.tensor([1.0, 1.0], requires_grad=True)
    target = torch.tensor([0.0, float("nan")])
    losses.masked_smooth_l1(pred, target).backward()
    assert float(pred.grad[0]) != 0.0
    assert float(pred.grad[1]) == 0.0


def test_compute_loss_depth_term_is_optional_and_logged():
    m = _model()
    b = _batch()
    logits, offset, depth_t = m(b["pose"])
    _, parts = model1.compute_loss("hard_ce", logits, offset, b, _T_GRID,
                                   depth=depth_t, lambda_depth=1.0)
    total_wo, parts_wo = model1.compute_loss("hard_ce", logits, offset, b,
                                             _T_GRID)
    assert parts["depth"] > 0.0
    assert parts_wo["depth"] == 0.0
    # lambda_depth = 0 must reproduce the depth-free total exactly.
    zeroed, _ = model1.compute_loss("hard_ce", logits, offset, b, _T_GRID,
                                    depth=depth_t, lambda_depth=0.0)
    assert torch.allclose(zeroed, total_wo)


def test_compute_loss_drops_unlabelled_depth_rows():
    m = _model()
    b = _batch(n=2, depth_labels=[0.30, 0.70])
    logits, offset, depth_t = m(b["pose"])
    _, parts_full = model1.compute_loss("hard_ce", logits, offset, b, _T_GRID,
                                        depth=depth_t)

    partial = dict(b)
    partial["depth"] = torch.tensor([0.30, float("nan")])
    _, parts_part = model1.compute_loss("hard_ce", logits, offset, partial,
                                        _T_GRID, depth=depth_t)

    # Row 1 is gone entirely, so the mean runs over one row, not two.
    expected = losses.masked_smooth_l1_numpy(
        depth_t.reshape(-1)[:1].detach().numpy(),
        np.array([0.30], dtype=np.float32))
    assert parts_part["depth"] == pytest.approx(expected, rel=1e-5)
    assert parts_part["depth"] != pytest.approx(parts_full["depth"], rel=1e-3)


def test_dataset_carries_depth_label_unmasked():
    """The loader must pass NaN through: masking is the loss's job, not its."""
    records = np.zeros(4, dtype=DATASET_RECORD_DTYPE)
    records["bestAxis"] = [0, 1, 2, 0]
    records["bestT"] = 0.5
    records["viewDepthBestT"] = [0.10, 0.25, float("nan"), 0.90]
    poses = np.zeros((4, model1.POSE_DIM), dtype=np.float32)
    costs = np.ones((4, 153), dtype=np.float32)
    t_grid = np.linspace(0.0, 1.0, 51, dtype=np.float32)

    ds = model1.NospSplitDataset(records, poses, costs, t_grid, [0, 1, 2, 3])
    got = [float(ds[i]["depth"]) for i in range(4)]
    assert got[0] == pytest.approx(0.10)
    assert got[3] == pytest.approx(0.90)
    assert math.isnan(got[2])


# ---------------------------------------------------------------------------
# 3. Mode label derives the winner without widening bestAxis
# ---------------------------------------------------------------------------

def test_view_depth_mode_label_picks_higher_headroom():
    records = np.zeros(4, dtype=DATASET_RECORD_DTYPE)
    records["bestAxis"] = [0, 1, 2, 0]
    records["headroomPct"] = [5.0, 5.0, 5.0, 5.0]
    # ties lose, and a non-finite headroom can never win
    records["viewDepthHeadroomPct"] = [1.0, 9.0, 5.0, np.nan]
    out = model1.view_depth_mode_label(records)
    assert out.tolist() == [0, model1.VIEW_DEPTH_MODE, 2, 0]


def test_view_depth_mode_label_never_widens_best_axis():
    rng = np.random.default_rng(3)
    records = np.zeros(20, dtype=DATASET_RECORD_DTYPE)
    records["bestAxis"] = rng.integers(0, 3, size=20)
    records["headroomPct"] = rng.normal(size=20)
    records["viewDepthHeadroomPct"] = rng.normal(size=20)
    records["viewDepthHeadroomPct"][[4, 9]] = np.inf

    out = model1.view_depth_mode_label(records)
    assert set(np.unique(out)).issubset({0, 1, 2, model1.VIEW_DEPTH_MODE})
    not_winner = out != model1.VIEW_DEPTH_MODE
    assert np.array_equal(out[not_winner], records["bestAxis"][not_winner])
    assert model1.VIEW_DEPTH_MODE == 3


# ---------------------------------------------------------------------------
# 4. The mode head extends (never alters) the frozen forward contract
# ---------------------------------------------------------------------------

def test_forward_with_mode_adds_mode_head_beside_frozen_three_tuple():
    m = _model()
    pose = torch.randn(5, model1.POSE_DIM)
    with torch.no_grad():
        frozen = m(pose)
        extended = m.forward_with_mode(pose)
    # forward keeps its historical 3-tuple: existing callers unpack 3 values.
    assert len(frozen) == 3
    assert len(extended) == 4
    for frozen_out, extended_out in zip(frozen, extended[:3]):
        assert torch.equal(frozen_out, extended_out)
    mode_logits = extended[3]
    assert mode_logits.shape == (5, model1.MODE_CLASS_COUNT)
    assert model1.MODE_CLASS_COUNT == 4 == model1.VIEW_DEPTH_MODE + 1


def test_mode_head_class_domain_is_the_mode_label_range():
    """The 4-way head must cover exactly the derived target's range (0..3)."""
    records = np.zeros(4, dtype=DATASET_RECORD_DTYPE)
    records["bestAxis"] = [0, 1, 2, 2]
    records["headroomPct"] = 5.0
    records["viewDepthHeadroomPct"] = [1.0, 9.0, 5.0, 12.0]
    target = model1.view_depth_mode_label(records)
    assert target.tolist() == [0, model1.VIEW_DEPTH_MODE, 2,
                               model1.VIEW_DEPTH_MODE]
    assert int(target.min()) >= 0
    assert int(target.max()) < model1.MODE_CLASS_COUNT
