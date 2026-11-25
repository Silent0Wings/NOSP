"""Idea 183: the stored mask widened to the field's wrong-pixel level (pure rules)."""
import numpy as np
import pytest

import equal_quality as EQ


def test_nearest_order_uses_direction_and_distance():
    a_om = np.array([[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]])
    a_rho = np.array([0.0, 0.0, 4.0])
    order = EQ.nearest_order(a_om, a_rho, np.array([[0.9, 0.1, 0.0]]), np.array([0.0]), 0.25, 3)
    assert order.tolist() == [[0, 1, 2]]
    far = EQ.nearest_order(a_om, a_rho, np.array([[0.0, 0.0, 1.0]]), np.array([4.0]), 0.25, 1)
    assert far.tolist() == [[2]]
    assert EQ.nearest_order(a_om, a_rho, a_om[:1], a_rho[:1], 0.25, 99).shape == (1, 3)


def test_view_numbers():
    r = EQ.view_numbers(np.array([True, False, False]), np.array([10, 5, 0]), np.array([64, 64, 32]))
    assert r["tri_share"] == pytest.approx(96 / 160) and r["hidden_px"] == pytest.approx(5 / 15)
    assert EQ.view_numbers(np.array([False]), np.array([0]), np.array([64]))["hidden_px"] == 0.0


def test_mask_curve_widens_monotonically_and_pick_k():
    rng = np.random.default_rng(1)
    draw = rng.random((16, 50)) < 0.4
    order = np.stack([rng.permutation(16) for _ in range(5)])
    pixels = rng.integers(0, 20, (5, 50))
    tri = np.full(50, 64)
    curve = EQ.mask_curve(draw, order, pixels, tri, ks=(1, 2, 4, 8, 16, 64))
    assert sorted(curve) == [1, 2, 4, 8, 16]                 # 64 is beyond the stored views
    for v in range(5):
        skips = [curve[k][v]["tri_share"] for k in sorted(curve)]
        holes = [curve[k][v]["hidden_px"] for k in sorted(curve)]
        assert skips == sorted(skips, reverse=True) and holes == sorted(holes, reverse=True)
        assert curve[4][v] == EQ.view_numbers(draw[order[v, :4]].any(axis=0), pixels[v], tri)
    by_k = {k: m["hidden_px_median"] for k, m in EQ.medians(curve).items()}
    assert EQ.pick_k(by_k, by_k[4]) <= 4
    assert EQ.pick_k(by_k, 1.0) == 1
    assert EQ.pick_k({1: 0.5, 2: 0.2}, 0.1) is None


def test_cut_at_hidden_px():
    f = np.array([-3.0, -2.0, -1.0, 0.0, 1.0])
    px = np.array([0, 1, 1, 4, 4])
    tri = np.full(5, 64)
    r = EQ.cut_at_hidden_px(f, px, tri, 0.1)              # the first two units fit (1 of 10 pixels)
    assert r["tri_share"] == pytest.approx(0.4) and r["hidden_px"] == pytest.approx(0.1)
    assert EQ.cut_at_hidden_px(f, px, tri, 0.0)["tri_share"] == pytest.approx(0.2)
    tied = EQ.cut_at_hidden_px(np.array([0.0, 0.0, 1.0]), np.array([0, 5, 5]), np.full(3, 64), 0.0)
    assert tied["tri_share"] == 0.0                       # never cut inside a run of equal scores
    fold = EQ.fold([{"tri_share": 0.2, "hidden_px": 0.0}, {"tri_share": 0.4, "hidden_px": 0.1}])
    assert fold["tri_share"]["median"] == pytest.approx(0.3) and fold["views"] == 2
