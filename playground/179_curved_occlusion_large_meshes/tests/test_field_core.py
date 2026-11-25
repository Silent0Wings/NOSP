"""Idea 179: the field maths against idea 27's formulas (tools/training/train_svm_surface.py, read only), the blend,
the thresholds, the half-float table and the file formats. Tiny synthetic data; no GPU."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import field_core as FC  # noqa: E402


def _idea27():
    path = REPO / "tools" / "training" / "train_svm_surface.py"
    spec = importlib.util.spec_from_file_location("idea27_train_svm_surface", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _toy(units=40, views=9, D=24, seed=3):
    rng = np.random.default_rng(seed)
    xn = rng.normal(size=(units, 3)) * 0.4
    eyes = FC.fibonacci_dirs(views) * rng.uniform(2.0, 4.0, views)[:, None]
    rff = FC.train_sample_rff(D, 0.15, 0.35, 0.5, 2026)
    W = np.concatenate([rng.normal(1.0, 0.1, (views, 1)), rng.normal(0.0, 0.1, (views, 1)),
                        rng.normal(0.0, 0.3, (views, D))], axis=1)
    return xn, eyes, rff, W


def test_the_random_features_are_idea_27s_draw():
    ref = _idea27().sample_rff(32, 0.15, 0.35, 0.5, 2026)
    rff = FC.train_sample_rff(32, 0.15, 0.35, 0.5, 2026)
    for mine, theirs in zip((rff.G, rff.H, rff.S, rff.Phi), ref):
        assert np.array_equal(mine, theirs)


def test_the_direct_evaluation_is_idea_27s_eval_field():
    m27 = _idea27()
    xn, eyes, rff, W = _toy()
    omega, rho = FC.view_terms(eyes, (0, 0, 0), 1.0)
    ff = m27.FieldFile(rff.D, 0.15, 0.35, 0.5, 2026, 0.0, np.zeros(3), 1.0, rff.G, rff.H, rff.S, rff.Phi, W)
    for v in range(len(eyes)):
        ref = m27.eval_field(ff, W[v], xn, omega[v], float(rho[v]))
        assert np.allclose(FC.eval_direct(xn, rff, W[v], omega[v], float(rho[v])), ref, atol=1e-12)
        assert np.allclose(m27.phase(ff, omega[v], float(rho[v])), FC.phase(rff, omega[v], rho[v:v + 1])[0], atol=1e-12)


def test_the_factorised_scores_equal_the_direct_evaluation():
    xn, eyes, rff, W = _toy()
    omega, rho = FC.view_terms(eyes, (0, 0, 0), 1.0)
    cos_a, sin_a = FC.unit_table(xn, rff)
    f = FC.scores(xn, cos_a, sin_a, W, omega, FC.phase(rff, omega, rho))
    for v in range(len(eyes)):
        assert np.allclose(f[v], FC.eval_direct(xn, rff, W[v], omega[v], float(rho[v])), atol=1e-10)


def test_view_terms_of_a_camera_at_the_centre_fall_back_to_plus_z():
    omega, rho = FC.view_terms(np.array([[1.0, 2.0, 3.0], [4.0, 2.0, 3.0]]), (1.0, 2.0, 3.0), 2.0)
    assert np.array_equal(omega[0], [0.0, 0.0, 1.0]) and rho[0] == 0.0
    assert np.allclose(omega[1], [1.0, 0.0, 0.0]) and np.isclose(rho[1], np.log(1.5))


def test_the_half_table_round_trips_and_stays_within_half_precision():
    xn, _, rff, _ = _toy()
    cos_a, sin_a = FC.unit_table(xn, rff)
    packed = FC.pack_half_table(cos_a, sin_a)
    assert packed.dtype == np.uint32 and packed.shape == cos_a.shape
    c, s = FC.unpack_half_table(packed)
    assert np.abs(c - cos_a).max() <= 2.0 ** -11 and np.abs(s - sin_a).max() <= 2.0 ** -11
    one = FC.pack_half_table(np.array([[1.0]]), np.array([[-0.5]]))
    assert int(one[0, 0]) == 0x3C00 | (0xB800 << 16)  # IEEE half 1.0 low, -0.5 high (GLSL unpackHalf2x16 order)


# -- the blend ------------------------------------------------------------------------------------------------

def test_the_blend_at_an_anchor_is_that_anchor_and_the_shares_sum_to_one():
    xn, eyes, rff, W = _toy(views=12)
    ao, ar = FC.view_terms(eyes, (0, 0, 0), 1.0)
    idx, lam = FC.blend_weights(ao, ar, ao[5], float(ar[5]), 0.25)
    assert len(idx) == 3 and idx[0] == 5 and lam[0] > 0.999999 and np.isclose(lam.sum(), 1.0)
    assert np.allclose(FC.blend(W, ao, ar, ao[5:6], ar[5:6], 0.25)[0], W[5], atol=1e-6)


def test_the_blend_takes_the_three_nearest_and_ties_go_to_the_lower_index():
    ao = np.array([[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0], [-1.0, 0, 0], [0, 1.0, 0]])
    ar = np.zeros(5)
    q = np.array([0.6, 0.8, 0.0])
    idx, lam = FC.blend_weights(ao, ar, q, 0.0, 0.25)
    assert list(idx) == [1, 4, 0]  # anchors 1 and 4 are the same direction: the lower index first
    assert lam[0] == lam[1] and lam[2] < lam[0]
    assert len(FC.blend_weights(ao[:2], ar[:2], q, 0.0, 0.25)[0]) == 2  # fewer than three anchors: all of them


def test_the_log_distance_counts_in_the_nearest_rule():
    ao = np.array([[1.0, 0, 0], [1.0, 0, 0]])
    ar = np.array([np.log(2.0), np.log(8.0)])
    assert FC.nearest_anchor(ao, ar, np.array([1.0, 0, 0]), float(np.log(7.0)), 0.25)[0] == 1
    assert FC.nearest_anchor(ao, ar, np.array([1.0, 0, 0]), float(np.log(2.5)), 0.25)[0] == 0


def test_inside_shells_has_a_small_margin_and_nothing_more():
    assert FC.inside_shells(1.0, 1.0, 2.0) and FC.inside_shells(0.96, 1.0, 2.0) and FC.inside_shells(2.04, 1.0, 2.0)
    assert not FC.inside_shells(0.9, 1.0, 2.0) and not FC.inside_shells(2.2, 1.0, 2.0)


# -- thresholds -----------------------------------------------------------------------------------------------

def test_the_global_threshold_is_idea_27s_select_tau():
    m27 = _idea27()
    rng = np.random.default_rng(11)
    fs = [rng.normal(size=60) for _ in range(20)]
    px = [rng.integers(0, 50, 60).astype(np.float64) for _ in range(20)]
    mine = FC.select_tau(fs, px, 0.05, 0.2, 0.3)
    theirs = m27.select_tau(fs, px, 0.05, 0.2, 0.3)
    assert mine[0] == theirs[0] and mine[1] == theirs[1]


def test_the_per_view_threshold_keeps_the_hidden_pixels_within_the_budget_and_is_the_largest_such_cut():
    rng = np.random.default_rng(5)
    f = rng.normal(size=200)
    px = rng.integers(0, 30, 200).astype(np.uint32)
    ff = np.ones(200, bool)
    for budget in (0.0, 0.01, 0.1, 0.5):
        tau = FC.per_view_tau(f, px, budget)
        p, s = FC.pixel_loss_and_skip(f, px, ff, tau)
        assert p <= budget + 1e-12
        above = np.sort(f[f >= tau])
        if len(above) > 1:  # hiding one more unit would break the budget (or that unit has no pixel to lose)
            p_next, _ = FC.pixel_loss_and_skip(f, px, ff, float(above[1]))
            assert p_next > budget or px[np.argmin(np.abs(f - above[0]))] == 0
    assert FC.pixel_loss_and_skip(f, px, ff, FC.per_view_tau(f, px, 1.0))[1] == 1.0  # the whole budget: everything hidden


def test_pixel_loss_and_skip_counts_pixels_and_facing_units():
    f = np.array([0.1, 0.9, 0.5, 0.2])
    px = np.array([10, 30, 0, 60], np.uint32)
    ff = np.array([True, True, True, False])
    p, s = FC.pixel_loss_and_skip(f, px, ff, 0.3)
    assert np.isclose(p, 70 / 100) and np.isclose(s, 1 / 3)


def test_sample_weights_are_idea_27s():
    m27 = _idea27()
    px = np.array([0.0, 5.0, 40.0, 0.0, 15.0])
    vis = px > 0
    assert np.array_equal(FC.sample_weights(px, vis, 0.7), m27.sample_weights(px, vis, 0.7))


def test_view_auc_is_one_for_a_perfect_order_and_nan_for_one_class():
    y = np.array([False, False, True, True])
    assert FC.view_auc(np.array([0.1, 0.2, 0.8, 0.9]), y) == 1.0
    assert FC.view_auc(np.array([0.9, 0.8, 0.2, 0.1]), y) == 0.0
    assert np.isnan(FC.view_auc(np.array([0.1, 0.2]), np.array([True, True])))


# -- views ----------------------------------------------------------------------------------------------------

def test_the_view_sets_are_seeded_unit_directions_on_their_shells():
    a = FC.split_shell_views(100, [2.0, 4.0, 8.0], (1.0, 0.0, 0.0), 0.5, 7)
    b = FC.split_shell_views(100, [2.0, 4.0, 8.0], (1.0, 0.0, 0.0), 0.5, 7)
    c = FC.split_shell_views(100, [2.0, 4.0, 8.0], (1.0, 0.0, 0.0), 0.5, 8)
    assert np.array_equal(a, b) and not np.allclose(a, c)
    dist = np.linalg.norm(a - np.array([1.0, 0.0, 0.0]), axis=1)
    assert np.allclose(np.sort(np.unique(np.round(dist, 9))), [1.0, 2.0, 4.0])
    assert [int((np.round(dist, 9) == d).sum()) for d in (1.0, 2.0, 4.0)] == [34, 33, 33]


def test_anchors_and_validation_views_are_disjoint_and_cover_every_view():
    anchors, val = FC.split_anchor_validation(50, 8, 1337)
    assert len(val) == 8 and len(anchors) == 42 and not set(anchors) & set(val)
    assert sorted(list(anchors) + list(val)) == list(range(50))
    assert not np.array_equal(val, FC.split_anchor_validation(50, 8, 2024)[1])
    with pytest.raises(ValueError):
        FC.split_anchor_validation(10, 10, 1)


def test_the_views_file_round_trips(tmp_path):
    eyes = FC.split_shell_views(9, [2.0, 4.0], (0.5, 0.25, 0.0), 1.0, 3)
    path = FC.write_views_csv(tmp_path / "v.csv", eyes, (0.5, 0.25, 0.0), 45.0)
    assert np.allclose(FC.read_views_csv(path), eyes, rtol=1e-8)
    assert np.allclose(FC.read_views_csv(path, rows=[4, 1]), eyes[[4, 1]], rtol=1e-8)


# -- files ----------------------------------------------------------------------------------------------------

def _model(kind, D=16, K=5, U=40):
    rng = np.random.default_rng(1)
    rff = FC.train_sample_rff(D, 0.15, 0.35, 0.5, 2026)
    m = FC.FieldModel(kind, rff, 0.125, np.array([0.5, -0.25, 1.0]), 2.0, U, 0xDEADBEEF, 0.25, 0.5, 1.5)
    if kind == FC.KIND_HYPER:
        m.layers = [(rng.normal(size=(8, 4)).astype(np.float32), rng.normal(size=8).astype(np.float32)),
                    (rng.normal(size=(8, 8)).astype(np.float32), rng.normal(size=8).astype(np.float32)),
                    (rng.normal(size=(D + 2, 8)).astype(np.float32), rng.normal(size=D + 2).astype(np.float32))]
    else:
        k = 1 if kind == FC.KIND_ONE_SET else K
        m.anchors = (rng.normal(size=(k, 3)) * 5).astype(np.float32)
        m.weights = rng.normal(size=(k, D + 2)).astype(np.float32)
    return m


@pytest.mark.parametrize("kind", [FC.KIND_ATLAS, FC.KIND_ONE_SET, FC.KIND_HYPER])
def test_the_model_file_round_trips(tmp_path, kind):
    m = _model(kind)
    back = FC.read_field(FC.write_field(tmp_path / "m.x179f.bin", m))
    assert back.kind == kind and back.D == m.D and back.units == m.units and back.units_crc == m.units_crc
    assert back.tau == np.float32(m.tau) and np.allclose(back.centre, m.centre) and back.radius == m.radius
    assert (back.rho_weight, back.rho_min, back.rho_max) == (0.25, 0.5, 1.5)
    for a, b in ((back.rff.G, m.rff.G), (back.rff.H, m.rff.H), (back.rff.S, m.rff.S), (back.rff.Phi, m.rff.Phi),
                 (back.anchors, m.anchors), (back.weights, m.weights)):
        assert np.array_equal(a, b)
    assert len(back.layers) == len(m.layers)
    for (w0, b0), (w1, b1) in zip(back.layers, m.layers):
        assert np.array_equal(w0, w1) and np.array_equal(b0, b1)
    eyes = np.array([[3.0, 1.0, 2.0], [-2.0, 4.0, 0.5]])
    assert np.allclose(back.weights_for(eyes), m.weights_for(eyes))


def test_a_damaged_model_file_is_refused(tmp_path):
    path = FC.write_field(tmp_path / "m.x179f.bin", _model(FC.KIND_ATLAS))
    raw = bytearray(path.read_bytes())
    raw[200] ^= 0xFF
    path.write_bytes(bytes(raw))
    with pytest.raises(ValueError, match="CRC"):
        FC.read_field(path)
    with pytest.raises(ValueError):
        bad = _model(FC.KIND_ONE_SET)
        bad.weights = np.zeros((2, bad.D + 2), np.float32)
        bad.anchors = np.zeros((2, 3), np.float32)
        FC.write_field(tmp_path / "bad.bin", bad)


def test_the_mask_file_round_trips_and_packs_bit_u_of_word_u_over_32(tmp_path):
    rng = np.random.default_rng(2)
    draw = rng.random((4, 70)) > 0.5
    anchors = rng.normal(size=(4, 3)).astype(np.float32)
    back = FC.read_mask(FC.write_mask(tmp_path / "m.x179m.bin", anchors, draw, (0.0, 1.0, 2.0), 3.0, 0.25))
    assert np.array_equal(back["draw"], draw) and np.array_equal(back["anchors"], anchors)
    assert back["units"] == 70 and back["radius"] == 3.0 and back["rho_weight"] == 0.25
    bits = FC.pack_mask_rows(draw)
    assert bits.shape == (4, 3)
    for u in (0, 31, 32, 69):
        assert bool((int(bits[2, u >> 5]) >> (u & 31)) & 1) == bool(draw[2, u])


def test_the_units_hash_is_the_crc32_of_the_float32_centroids():
    import zlib

    pts = np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])
    assert FC.units_hash(pts) == zlib.crc32(pts.astype("<f4").tobytes())
    assert FC.UNIT_DTYPE.itemsize == 32 and FC.UNIT_DTYPE.fields["first_tri"][1] == 16
