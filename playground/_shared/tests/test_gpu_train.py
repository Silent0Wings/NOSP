"""playground/_shared/gpu_train.py: device choice, numeric flags, the device-side early stop and the stacked trainer.
Pure CPU tests, tiny problems (seconds). No training runs on the GPU: the GPU test runs only with CUDA available AND the
env NOSP_GPU_TESTS=1 (a timed run may be using the card).
Run: PYTHONDONTWRITEBYTECODE=1 tools/training/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider <this file>
"""
from __future__ import annotations

import importlib.util
import math
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

SHARED = Path(__file__).resolve().parents[1]


def _load():
    name = "nosp_shared_gpu_train"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SHARED / "gpu_train.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


G = _load()

try:
    import torch
    from torch.nn import functional as F
except ImportError:  # pragma: no cover
    torch = None

CPU_ENV = {"NOSP_ALLOW_CPU_TRAIN": "1", "NOSP_TRAIN_DEVICE": "cpu"}


def _problem(p=48, n_in=3, n_out=4, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(p, n_in)).astype(np.float32)
    w = rng.normal(size=(n_in, n_out))
    y = ((x @ w + 0.3 * rng.normal(size=(p, n_out))) > 0).astype(np.float32)
    return x, y


def _separate_run(x, y, fit, held, seed, hidden, lr, max_steps, patience, pos_weight):
    """One model the plain way: build_mlp under torch.manual_seed, nn.Linear forward, per-step host early stop."""
    torch.manual_seed(int(seed))
    net = G.build_mlp(x.shape[1], hidden, y.shape[1])
    xf, yf = torch.from_numpy(x[fit]), torch.from_numpy(y[fit])
    xh, yh = torch.from_numpy(x[held]), torch.from_numpy(y[held])
    pw = torch.from_numpy(pos_weight)
    opt = torch.optim.Adam(net.parameters(), lr=lr)
    best, best_step, stale, steps, state = float("inf"), 0, 0, 0, None
    for step in range(1, max_steps + 1):
        loss = F.binary_cross_entropy_with_logits(net(xf), yf, pos_weight=pw)
        opt.zero_grad()
        loss.backward()
        opt.step()
        steps = step
        with torch.no_grad():
            val = float(F.binary_cross_entropy_with_logits(net(xh), yh, pos_weight=pw))
        if val < best:
            best, best_step, stale = val, step, 0
            state = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            stale += 1
            if stale >= patience:
                break
    return {"best_step": best_step, "steps_run": steps, "val_loss": best, "state": state}


@unittest.skipIf(torch is None, "torch missing")
class TestResolveDevice(unittest.TestCase):
    def test_refuses_cpu_without_env(self):
        with mock.patch.dict(os.environ, {}, clear=False), mock.patch("torch.cuda.is_available", return_value=False):
            os.environ.pop("NOSP_ALLOW_CPU_TRAIN", None)
            os.environ.pop("NOSP_TRAIN_DEVICE", None)
            with self.assertRaises(RuntimeError) as ctx:
                G.resolve_device()
            self.assertIn("NOSP_ALLOW_CPU_TRAIN=1", str(ctx.exception))

    def test_cpu_fallback_with_env_is_recorded(self):
        with mock.patch.dict(os.environ, {"NOSP_ALLOW_CPU_TRAIN": "1"}), \
                mock.patch("torch.cuda.is_available", return_value=False):
            os.environ.pop("NOSP_TRAIN_DEVICE", None)
            rec = G.resolve_device()
        self.assertEqual(rec["device"], "cpu")
        self.assertTrue(rec["cpu_fallback"])
        self.assertTrue(rec["allow_cpu_env"])
        self.assertIn(torch.__version__, rec["torch_build"])

    def test_forced_cpu_needs_env(self):
        with mock.patch.dict(os.environ, {"NOSP_TRAIN_DEVICE": "cpu"}):
            os.environ.pop("NOSP_ALLOW_CPU_TRAIN", None)
            with self.assertRaises(RuntimeError):
                G.resolve_device()

    def test_cuda_record_without_touching_the_gpu(self):
        with mock.patch.dict(os.environ, {}), mock.patch("torch.cuda.is_available", return_value=True), \
                mock.patch("torch.cuda.get_device_name", return_value="Fake RTX"):
            os.environ.pop("NOSP_TRAIN_DEVICE", None)
            os.environ.pop("CUBLAS_WORKSPACE_CONFIG", None)
            rec = G.resolve_device()
            self.assertEqual(os.environ.get("CUBLAS_WORKSPACE_CONFIG"), ":4096:8")
        self.assertEqual((rec["device"], rec["device_name"], rec["cpu_fallback"]), ("cuda", "Fake RTX", False))

    def test_bad_device_name(self):
        with self.assertRaises(ValueError):
            G.resolve_device("tpu")


@unittest.skipIf(torch is None, "torch missing")
class TestNumericMode(unittest.TestCase):
    def test_flags_set_and_restored(self):
        before = (torch.backends.cuda.matmul.allow_tf32, torch.backends.cudnn.allow_tf32,
                  torch.get_float32_matmul_precision(), torch.are_deterministic_algorithms_enabled())
        torch.backends.cuda.matmul.allow_tf32 = True
        try:
            with G.numeric_mode("cuda"):
                self.assertFalse(torch.backends.cuda.matmul.allow_tf32)
                self.assertFalse(torch.backends.cudnn.allow_tf32)
                self.assertEqual(torch.get_float32_matmul_precision(), "highest")
                self.assertTrue(torch.are_deterministic_algorithms_enabled())
            self.assertTrue(torch.backends.cuda.matmul.allow_tf32)
            self.assertEqual(torch.are_deterministic_algorithms_enabled(), before[3])
        finally:
            torch.backends.cuda.matmul.allow_tf32 = before[0]

    def test_autocast_choice(self):
        with G.autocast("cpu", "bf16"):
            out = torch.ones(2, 2) @ torch.ones(2, 2)
        self.assertEqual(out.dtype, torch.bfloat16)
        with G.autocast("cpu", "fp32"):
            self.assertEqual((torch.ones(2, 2) @ torch.ones(2, 2)).dtype, torch.float32)
        with self.assertRaises(ValueError):
            G.autocast("cpu", "fp16")

    def test_seed_everything(self):
        G.train_seed_everything(5)
        a = (torch.rand(3).tolist(), np.random.rand(3).tolist())
        G.train_seed_everything(5)
        self.assertEqual(a, (torch.rand(3).tolist(), np.random.rand(3).tolist()))


@unittest.skipIf(torch is None, "torch missing")
class TestDeviceEarlyStop(unittest.TestCase):
    def _reference(self, vals, patience):
        best, best_step, stale, steps, stopped = math.inf, 0, 0, 0, False
        for step, v in enumerate(vals, 1):
            steps = step
            if v < best:
                best, best_step, stale = v, step, 0
            else:
                stale += 1
                if stale >= patience:
                    stopped = True
                    break
        return best, best_step, steps, stopped

    def test_matches_sequential_rule_per_model(self):
        rng = np.random.default_rng(3)
        seqs = rng.uniform(size=(3, 40)).astype(np.float32)
        seqs[1] = np.linspace(1, 0, 40)            # always improving: never stops
        seqs[2, 5:] = 2.0                           # stops at step 5 + patience
        param = torch.zeros(3, 2)
        stop = G.DeviceEarlyStop([param], 3, patience=4, stacked=True, device=torch.device("cpu"))
        for t in range(40):
            param.fill_(float(t + 1))
            stop.update(torch.from_numpy(seqs[:, t]))
        for i in range(3):
            best, best_step, steps, stopped = self._reference(seqs[i].tolist(), 4)
            self.assertEqual(bool(stop.done[i]), stopped)
            self.assertAlmostEqual(float(stop.best[i]), best, places=6)
            self.assertEqual(int(stop.best_step[i]), best_step)
            self.assertEqual(int(stop.steps_run[i]), steps)
            self.assertTrue(torch.all(stop.snap[0][i] == float(best_step)))

    def test_nan_never_improves(self):
        p = torch.zeros(1)
        stop = G.DeviceEarlyStop([p], 1, patience=2, stacked=False, device=torch.device("cpu"))
        for _ in range(3):
            stop.update(torch.tensor([float("nan")]))
        self.assertEqual((int(stop.best_step[0]), int(stop.steps_run[0]), bool(stop.done[0])), (0, 2, True))

    def test_state_round_trip(self):
        p = torch.zeros(1, 2)
        a = G.DeviceEarlyStop([p], 1, 3, stacked=True, device=torch.device("cpu"))
        a.update(torch.tensor([0.5]))
        b = G.DeviceEarlyStop([p], 1, 3, stacked=True, device=torch.device("cpu"))
        b.load_state_dict(a.state_dict())
        self.assertEqual((float(b.best[0]), int(b.step)), (0.5, 1))


@unittest.skipIf(torch is None, "torch missing")
class TestStackedEqualsSeparate(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, CPU_ENV)
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def _check(self, seeds):
        x, y = _problem()
        rows = x.shape[0]
        fits, helds = [], []
        for s in seeds:
            perm = np.random.default_rng(s).permutation(rows)
            helds.append(np.sort(perm[:6]))
            fits.append(np.sort(perm[6:]))
        pw = np.stack([np.clip((len(f) - y[f].sum(0)) / np.maximum(y[f].sum(0), 1), 1, 100).astype(np.float32)
                       for f in fits])
        hidden, lr, steps, patience = [8, 8], 0.01, 60, 8
        out = G.train_stacked_mlps(x, y, np.stack(fits), np.stack(helds), seeds=seeds, hidden=hidden,
                                   learning_rate=lr, max_steps=steps, patience=patience, pos_weight=pw,
                                   sync_every=7)
        self.assertEqual(out["device"], "cpu")
        self.assertEqual(out["models_per_pass"], len(seeds))
        for i, s in enumerate(seeds):
            ref = _separate_run(x, y, fits[i], helds[i], s, hidden, lr, steps, patience, pw[i])
            got = out["models"][i]
            self.assertEqual(got["best_step"], ref["best_step"])
            self.assertEqual(got["steps_run"], ref["steps_run"])
            self.assertAlmostEqual(got["val_loss"], ref["val_loss"], places=5)
            self.assertEqual(sorted(got["state_dict"]), sorted(ref["state"]))
            for k, v in ref["state"].items():
                np.testing.assert_allclose(got["state_dict"][k].numpy(), v.numpy(), atol=1e-5, rtol=1e-4)
            net = G.build_mlp(x.shape[1], hidden, y.shape[1])
            net.load_state_dict(got["state_dict"])  # same structure as a separate run

    def test_one_model_equals_a_separate_run(self):
        self._check([11])

    def test_three_models_equal_three_separate_runs(self):
        self._check([11, 12, 13])

    def test_mse_and_bad_shapes(self):
        x, y = _problem(p=20)
        out = G.train_stacked_mlps(x, y, np.arange(2, 20)[None], np.arange(2)[None], seeds=[1], hidden=[4],
                                   learning_rate=0.01, max_steps=5, patience=3, loss="mse")
        self.assertEqual(out["models"][0]["steps_run"], 5)
        with self.assertRaises(ValueError):
            G.train_stacked_mlps(x, y, np.arange(2, 20)[None], np.arange(2)[None], seeds=[1, 2], hidden=[4],
                                 learning_rate=0.01, max_steps=5, patience=3)


@unittest.skipUnless(torch is not None and torch.cuda.is_available() and os.environ.get("NOSP_GPU_TESTS") == "1",
                     "GPU test: needs CUDA and NOSP_GPU_TESTS=1 (kept off while timed runs may use the card)")
class TestGpu(unittest.TestCase):
    def test_stacked_on_cuda_matches_cpu_loosely(self):
        x, y = _problem()
        fit, held = np.arange(6, 48)[None], np.arange(6)[None]
        kw = dict(seeds=[3], hidden=[8], learning_rate=0.01, max_steps=30, patience=30)
        with mock.patch.dict(os.environ, {"NOSP_TRAIN_DEVICE": "cuda"}):
            gpu = G.train_stacked_mlps(x, y, fit, held, **kw)
        with mock.patch.dict(os.environ, CPU_ENV):
            cpu = G.train_stacked_mlps(x, y, fit, held, **kw)
        self.assertEqual(gpu["device"], "cuda")
        self.assertAlmostEqual(gpu["models"][0]["val_loss"], cpu["models"][0]["val_loss"], places=4)


if __name__ == "__main__":
    unittest.main()
