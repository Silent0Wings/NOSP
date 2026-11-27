"""Idea 204: the sine network core and the planar term. Pure numpy, deterministic, no training, no GPU. The CPU-refusal
check raises before any torch import, so it runs without CUDA or torch."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import sine_core as SC  # noqa: E402


def test_forward_matches_a_hand_written_one_hidden_layer_network():
    w0 = 2.5
    layers = SC.train_init_layers([3], w0, seed=11)
    (W0, b0), (W1, b1) = layers
    x = np.array([[0.2, -0.4, 0.1, 0.5, -0.3, 0.7, 0.05],
                  [-0.9, 0.3, 0.6, 0.0, 1.0, -0.5, -0.2]])
    got = SC.forward_np(layers, x, w0)
    want = []
    for row in x:
        h = []
        for j in range(3):
            z = sum(float(W0[j, i]) * row[i] for i in range(7)) + float(b0[j])
            h.append(math.sin(w0 * z))
        want.append(sum(float(W1[0, j]) * h[j] for j in range(3)) + float(b1[0]))
    assert np.allclose(got, np.array(want), atol=1e-9)


def test_the_planar_term_is_the_one_of_idea_179():
    # field_core.scores: a * (omega @ xn.T) + b0. The planar term here must be the same product.
    xn = np.array([[0.5, 0.0, -0.5], [0.0, 1.0, 0.0]])
    omega = np.array([[0.0, 0.0, 1.0]])
    eta = SC.planar_eta(xn, omega)
    assert eta.shape == (1, 2)
    assert np.allclose(eta, [[-0.5, 0.0]])


def test_with_the_network_zeroed_the_field_equals_the_planar_term_on_hand_values():
    hidden = [3]
    layers = SC.train_init_layers(hidden, 10.0, seed=3)
    W_last, b_last = layers[-1]
    layers[-1] = (np.zeros_like(W_last), np.zeros_like(b_last))   # the network outputs exactly 0
    X = SC.build_inputs(np.array([[0.5, 0.0, -0.5], [0.0, 1.0, 0.0]]), np.array([[0.0, 0.0, 1.0]]), np.array([math.log(6.0)]))
    o = SC.forward_np(layers, X, 10.0)
    assert np.allclose(o, 0.0)
    eta = SC.planar_eta(np.array([[0.5, 0.0, -0.5], [0.0, 1.0, 0.0]]), np.array([[0.0, 0.0, 1.0]]))
    # the start values a = 1, b0 = 0: f = eta
    assert np.allclose(SC.field_f(o, eta, 1.0, 0.0), [[-0.5, 0.0]])
    # other scalars: f = a * eta + b0
    assert np.allclose(SC.field_f(o, eta, 2.0, 0.25), [[2.0 * -0.5 + 0.25, 0.25]])


def test_the_network_enters_with_a_minus_sign():
    eta = np.array([[0.0]])
    assert np.allclose(SC.field_f(np.array([[3.0]]), eta, 1.0, 0.0), [[-3.0]])


def test_the_cosine_schedule_of_179():
    assert abs(SC.cosine_lr(3e-4, 0, 100) - 3e-4) < 1e-12              # starts at lr
    assert abs(SC.cosine_lr(3e-4, 99, 100) - 0.05 * 3e-4) < 1e-12       # ends at 5 % of lr
    mid = SC.cosine_lr(1.0, 50, 101)
    assert 0.4 < mid < 0.6


def test_same_seed_gives_the_same_initial_weights_twice():
    a = SC.train_init_layers([32, 32], 10.0, seed=1337)
    b = SC.train_init_layers([32, 32], 10.0, seed=1337)
    assert len(a) == len(b) == 3
    for (Wa, ba), (Wb, bb) in zip(a, b):
        assert np.array_equal(Wa, Wb) and np.array_equal(ba, bb)


def test_another_seed_gives_other_weights():
    a = SC.train_init_layers([32, 32], 10.0, seed=1337)
    b = SC.train_init_layers([32, 32], 10.0, seed=2024)
    assert not np.array_equal(a[0][0], b[0][0])


def test_first_layer_and_hidden_layer_bounds_follow_siren():
    w0 = 30.0
    layers = SC.train_init_layers([32, 32], w0, seed=7)
    assert np.abs(layers[0][0]).max() <= 1.0 / 7.0 + 1e-7
    bound = math.sqrt(6.0 / 32.0) / w0
    assert np.abs(layers[1][0]).max() <= bound + 1e-7
    assert np.abs(layers[2][0]).max() <= bound + 1e-7   # the linear output uses the same bound


def test_sizes_of_the_three_candidates():
    assert SC.layer_sizes([32, 32]) == [7, 32, 32, 1]
    assert SC.layer_sizes([64, 64]) == [7, 64, 64, 1]
    assert SC.layer_sizes([32, 32, 32]) == [7, 32, 32, 32, 1]
    assert SC.n_params(SC.train_init_layers([32, 32], 10.0, 1)) == (7 * 32 + 32) + (32 * 32 + 32) + (32 + 1)


def test_build_inputs_centres_the_log_distance_on_the_middle_shell():
    xn = np.zeros((4, 3))
    omega = np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 0.0]])
    rho = np.array([math.log(6.0), math.log(3.0)])
    X = SC.build_inputs(xn, omega, rho)
    assert X.shape == (2, 4, 7) and X.dtype == np.float32
    assert np.allclose(X[0, :, 6], 0.0, atol=1e-6)
    assert np.allclose(X[1, :, 6], math.log(0.5), atol=1e-6)
    assert np.allclose(X[1, :, 3:6], [1.0, 0.0, 0.0])


def test_training_on_a_cpu_device_is_an_error_before_anything_runs():
    dummy = np.zeros((2, 3))
    with pytest.raises(RuntimeError, match="CUDA only"):
        SC.train_sine(dummy, dummy, dummy[:, 0], dummy, dummy, dummy, dummy[:, 0], dummy, dummy,
                      hidden=[4], w0=10.0, seed=1, lr=1e-3, max_epochs=1, patience=1, batch_views=1,
                      device_info={"device": "cpu"})


def test_the_device_check_accepts_only_cuda():
    SC.require_cuda({"device": "cuda"})
    for bad in ({"device": "cpu"}, {"device": "cpu", "cpu_fallback": True}, "cuda", None):
        with pytest.raises(RuntimeError):
            SC.require_cuda(bad)


def test_the_cpu_switch_refuses_the_flow():
    with pytest.raises(SystemExit):
        SC.refuse_cpu_training_env({"NOSP_ALLOW_CPU_TRAIN": "1"})
    SC.refuse_cpu_training_env({"NOSP_ALLOW_CPU_TRAIN": "0"})
    SC.refuse_cpu_training_env({})


def test_hidden_targets_follow_the_pixel_rule():
    pixels = np.array([[4, 0, 2, 0]], np.uint32)
    flags = np.array([[1, 0, 0, 1]], np.uint8)
    y, c, two = SC.hidden_targets(pixels, flags, kappa=1.0)
    assert bool(two[0])
    assert y.tolist() == [[1.0, -1.0, 1.0, -1.0]]
    assert abs(float(c.sum()) - 1.0) < 1e-6
    assert c[0, 0] > c[0, 2] > 0.0     # visible units weigh by their pixels (max(1, pixels / mean visible))
