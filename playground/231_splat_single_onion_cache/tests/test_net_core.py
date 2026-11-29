"""Idea 231 -- small deterministic tests of scripts/net_core.py (numpy only; no GPU, no training, no random draws).
They prove the parameter count of plan 2.D, the forward arithmetic of plan 3.3 on a hand-made net, and the net.bin
round trip and its refusals.

Run with pytest from the idea folder, or with `python tests/test_net_core.py`.
"""
from __future__ import annotations

import hashlib
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_SCRIPTS = IDEA / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import net_core as NC  # noqa: E402


def _hand_net():
    """Two cells (three outputs), one hidden unit per layer. The first input is standardised with mean 1 and
    deviation 2; the other inputs have mean 0 and deviation 1 and no weight."""
    return {"cells": 2, "h1": 1, "h2": 1,
            "mean": np.array([1, 0, 0, 0, 0, 0, 0, 0], dtype=np.float32),
            "std": np.array([2, 1, 1, 1, 1, 1, 1, 1], dtype=np.float32),
            "w1": np.array([[1, 0, 0, 0, 0, 0, 0, 0]], dtype=np.float32),
            "b1": np.array([0], dtype=np.float32),
            "w2": np.array([[1]], dtype=np.float32),
            "b2": np.array([0], dtype=np.float32),
            "w3": np.array([[1], [-1], [0.5]], dtype=np.float32),
            "b3": np.array([0, 0.25, 0], dtype=np.float32)}


def test_param_count_of_the_plan():
    """64 and 32 hidden units with 4096 cells plus the level (4097 outputs) give 137,857 trained parameters."""
    assert NC.param_count(64, 32, 4097) == 137857
    assert NC.param_count(1, 1, 3) == (8 + 1) + (1 + 1) + (3 + 3)


def test_forward_on_a_hand_made_net():
    """Standardise, two ReLU layers, the outputs; a negative first layer value is cut to 0 by the first ReLU."""
    net = _hand_net()
    f = np.zeros(8, dtype=np.float32)
    f[0] = 5.0          # z0 = (5 - 1) / 2 = 2; h1 = 2; h2 = 2; outputs 2, -2 + 0.25, 1
    assert np.allclose(NC.forward(net, f), [2.0, -1.75, 1.0])
    f[0] = -3.0         # z0 = -2; h1 = 0; outputs are the biases
    assert np.allclose(NC.forward(net, f), [0.0, 0.25, 0.0])
    two = np.stack([np.array([5.0] + [0.0] * 7, dtype=np.float32), f])
    out = NC.forward(net, two)
    assert out.shape == (2, 3) and np.allclose(out[0], [2.0, -1.75, 1.0]) and np.allclose(out[1], [0.0, 0.25, 0.0])


def test_write_read_round_trip_and_refusals():
    """net.bin: its head word, its size, the sha256, the same forward pass after reading, and the refusals of wrong
    cell counts, a std that is not above 0, a truncated file and a wrong magic."""
    net = _hand_net()
    f = np.array([5.0] + [0.0] * 7, dtype=np.float32)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "net.bin"
        sha = NC.write_net(path, net)
        data = path.read_bytes()
        assert struct.unpack("<i", data[:4])[0] == NC.NET_MAGIC
        assert struct.unpack("<8i", data[:32]) == (2312, 1, 8, 1, 1, 3, 2, 0)
        assert len(data) == 4 * 8 + 4 * (8 + 8 + 8 + 1 + 1 + 1 + 3 + 3)   # head, mean, std, w1, b1, w2, b2, w3, b3
        assert hashlib.sha256(data).hexdigest() == sha
        back = NC.read_net(path)
        assert back["cells"] == 2 and back["h1"] == 1 and back["h2"] == 1
        assert np.allclose(NC.forward(back, f), NC.forward(net, f))
        assert NC.read_net(path, cells=2)["cells"] == 2
        try:
            NC.read_net(path, cells=5)
        except ValueError:
            pass
        else:
            raise AssertionError("a net with another cell count was read")
        flat = dict(net, std=np.array([2, 0, 1, 1, 1, 1, 1, 1], dtype=np.float32))
        try:
            NC.write_net(Path(tmp) / "bad.bin", flat)
        except ValueError:
            pass
        else:
            raise AssertionError("a std of 0 was written")
        (Path(tmp) / "short.bin").write_bytes(data[:-4])
        try:
            NC.read_net(Path(tmp) / "short.bin")
        except ValueError:
            pass
        else:
            raise AssertionError("a truncated net file was read")
        (Path(tmp) / "magic.bin").write_bytes(b"\x00" * len(data))
        try:
            NC.read_net(Path(tmp) / "magic.bin")
        except ValueError:
            pass
        else:
            raise AssertionError("a file with a wrong magic was read")


def main() -> None:
    """Run every test_ function in this file."""
    names = [n for n in sorted(globals()) if n.startswith("test_")]
    for n in names:
        globals()[n]()
        print(f"ok {n}")
    print(f"{len(names)} tests passed")


if __name__ == "__main__":
    main()
