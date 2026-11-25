"""Pure tests of the margins, the teleport partner, the pose table, the pinball loss and the fit selection.
numpy only; the torch test is skipped when torch is absent (pytest.importorskip)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import baselines as BL  # noqa: E402
import calibrate as CB  # noqa: E402
import train_pinball as TP  # noqa: E402


def test_conformal_index_is_finite_sample():
    # n = 10, level 0.9: ceil(11 * 0.9) - 1 = 9, the largest residual.
    assert CB.conformal_index(10, 0.9) == 9
    r = np.arange(10, dtype=float)
    assert CB.conformal_margin(r, 0.9) == 9.0


def test_margin_is_the_largest_residual_at_309_views_and_995():
    # n = 309, level 0.995: ceil(310 * 0.995) - 1 = 308, the last index. One outlier sets the margin.
    assert CB.conformal_index(309, 0.995) == 308
    r = np.linspace(-0.5, 0.1, 309)
    r[17] = 0.4
    assert CB.conformal_margin(r, 0.995) == 0.4


def test_margin_never_negative():
    assert CB.conformal_margin(np.array([-0.5, -0.2, -0.1]), 0.99) == 0.0


def test_grid_residual_is_the_per_view_max():
    t = np.array([[0.5, 0.9], [0.1, 0.2]])
    p = np.array([[0.4, 0.3], [0.1, 0.5]])
    assert np.allclose(CB.view_residuals_grid(t, p), [0.6, 0.0])


def test_margin_applied_and_clipped():
    out = CB.apply_margin(np.array([0.95, 0.2]), 0.1)
    assert np.allclose(out, [1.0, 0.3])


def test_teleport_never_its_own_view_and_deterministic():
    rows = np.array([3, 7, 9, 11])
    t = np.arange(12, dtype=float) / 12.0
    a = BL.teleport_pred(t, rows)
    b = BL.teleport_pred(t, rows)
    assert np.array_equal(a, b)
    assert np.all(a != t[rows])


def test_pose_table_reads_train_rows_only():
    n = 8
    shell = np.zeros(n, dtype=np.int64)
    unit = np.zeros((n, 3))
    unit[:, 0] = 1.0
    t = np.full(n, 0.1)
    t[5] = 0.99           # a huge value on a NON-train row must not reach the table
    train = np.array([0, 1, 2, 3])
    t[0:4] = [0.2, 0.3, 0.25, 0.22]
    pred = BL.table_pred(t, unit, shell, train, np.array([5]), k=3)
    assert abs(float(pred[0]) - 0.3) < 1e-12


def test_pose_table_refuses_too_few_neighbours():
    shell = np.zeros(3, dtype=np.int64)
    unit = np.eye(3)
    with pytest.raises(ValueError):
        BL.table_neighbours(unit, shell, np.array([0, 1]), np.array([2]), k=3)


def _arrays(n: int = 12):
    rng = np.random.default_rng(4)
    t = rng.uniform(0.1, 0.5, size=n)
    unit = rng.normal(size=(n, 3))
    unit /= np.linalg.norm(unit, axis=1, keepdims=True)
    return {"t_scalar": t, "shell_code": np.zeros(n, dtype=np.int64), "unit_dir": unit,
            "idx_train": np.arange(0, 6), "idx_calibration": np.arange(6, 9), "idx_test": np.arange(9, 12)}


def test_build_arms_margin_uses_calibration_rows_only():
    arrs = _arrays()
    a1 = BL.build_arms(arrs, 0.9)
    # Change only the TEST rows' oracle values: no margin may move.
    t2 = arrs["t_scalar"].copy()
    t2[9:12] = 0.99
    a2 = BL.build_arms(dict(arrs, t_scalar=t2), 0.9)
    for name in BL.ARM_NAMES:
        assert a1[name]["margin"] == a2[name]["margin"], name
    # And the constant arm's margin is exactly the conformal margin of the calibration residuals.
    t = arrs["t_scalar"]
    med = float(np.median(t[arrs["idx_train"]]))
    expected = CB.conformal_margin(t[arrs["idx_calibration"]] - med, 0.9)
    assert abs(a1["base_const"]["margin"] - expected) < 1e-12


def test_head_loss_is_the_training_loss():
    torch = pytest.importorskip("torch")
    rng = np.random.default_rng(2)
    y = rng.uniform(0, 1, size=(20, 65)).astype(np.float32)
    logits = rng.normal(size=(20, 65)).astype(np.float32)
    tau = 0.9
    got = float(TP.head_loss(torch.from_numpy(y), torch.from_numpy(logits), tau))
    p = 1.0 / (1.0 + np.exp(-logits.astype(np.float64)))
    want = float(TP.pinball(y[:, 0], p[:, 0], tau).mean() + TP.pinball(y[:, 1:], p[:, 1:], tau).mean())
    assert abs(got - want) < 1e-5


def test_pinball_value_and_gradient_sign():
    # y above the prediction: loss = tau * (y - p); below: loss = (tau - 1) * (y - p).
    assert abs(float(TP.pinball(np.array(1.0), np.array(0.5), 0.9)) - 0.45) < 1e-12
    assert abs(float(TP.pinball(np.array(0.0), np.array(0.5), 0.9)) - 0.05) < 1e-12
    eps = 1e-6
    tau = 0.9
    up = (TP.pinball(np.array(1.0), np.array(0.5 + eps), tau) - TP.pinball(np.array(1.0), np.array(0.5), tau)) / eps
    assert up < 0
    dn = (TP.pinball(np.array(0.0), np.array(0.5 + eps), tau) - TP.pinball(np.array(0.0), np.array(0.5), tau)) / eps
    assert dn > 0


def test_select_fit_lowest_score_with_tie_rule():
    scores = [
        {"tau": 0.6, "seed": 1, "sel_score": 0.5},
        {"tau": 0.9, "seed": 2, "sel_score": 0.4},
        {"tau": 0.9, "seed": 1, "sel_score": 0.4},
        {"tau": 0.99, "seed": 1, "sel_score": 0.45},
    ]
    chosen = TP.select_fit(scores)
    assert chosen["tau"] == 0.9 and chosen["seed"] == 1
