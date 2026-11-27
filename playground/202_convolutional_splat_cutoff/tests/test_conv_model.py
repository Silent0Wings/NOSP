"""Small deterministic tests of idea 202's torch head and loss. CPU only; no training, no file writes (no bytecode).
Skipped when torch is absent. The pinball check uses train_conv's numpy function, which needs no torch."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import train_conv as TC  # noqa: E402  (numpy only at import)


def test_pinball_on_hand_values():
    # tau * (y - p) when y >= p; (tau - 1) * (y - p) when y < p
    assert abs(float(TC.pinball(1.0, 0.5, 0.9)) - 0.45) < 1e-12   # d = 0.5 -> max(0.45, -0.05)
    assert abs(float(TC.pinball(0.2, 0.5, 0.9)) - 0.03) < 1e-12   # d = -0.3 -> max(-0.27, 0.03)
    assert abs(float(TC.pinball(0.5, 0.5, 0.99))) < 1e-12         # exact hit costs nothing


def test_pinball_is_asymmetric_toward_the_quantile():
    # at tau = 0.99 an under-prediction costs 99 times an over-prediction of the same size
    under = float(TC.pinball(1.0, 0.0, 0.99))
    over = float(TC.pinball(0.0, 1.0, 0.99))
    assert abs(under / over - 99.0) < 1e-9


torch = pytest.importorskip("torch")
import conv_model as CM  # noqa: E402


def test_output_shape_and_margin_is_non_negative():
    torch.manual_seed(0)
    net = CM.ConvCutoffHead().eval()
    x = torch.randn(5, 30)
    with torch.no_grad():
        out = net(x)
    assert tuple(out.shape) == (5, 2, 8, 8)
    assert bool((out[:, 1] >= 0).all())
    assert bool(((out[:, 0] >= 0) & (out[:, 0] <= 1)).all())


def test_head_loss_on_hand_values():
    # cutoff 0 and margin 0 everywhere, target 1: cutoff term 0.99 * 1, sum term 0.995 * 1
    y = torch.ones(2, 64)
    out = torch.zeros(2, 2, 8, 8)
    val = float(TC.head_loss(y, out, 0.99, 0.995))
    assert abs(val - 1.985) < 1e-6


def test_margin_channel_starts_small():
    torch.manual_seed(0)
    net = CM.ConvCutoffHead()
    bias = float(net.head.bias[1].detach())
    assert bias == -4.0 == CM.MARGIN_BIAS_START
    assert float(torch.nn.functional.softplus(torch.tensor(bias))) < 0.05


def _init_hash(seed: int) -> str:
    torch.manual_seed(seed)
    return CM.weights_hash(CM.ConvCutoffHead().state_dict())


def test_same_seed_gives_the_same_initial_weights():
    assert _init_hash(7) == _init_hash(7)
    assert _init_hash(7) != _init_hash(8)
