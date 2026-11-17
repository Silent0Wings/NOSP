"""Idea 100's trainer on the GPU path (train_nodes.py): device refusal, unchanged CPU results, resume and pre-check,
warm-started retries, several seeds in one pass. Pure CPU tests on tiny problems: every test forces the CPU
(NOSP_TRAIN_DEVICE=cpu, NOSP_ALLOW_CPU_TRAIN=1). The GPU test runs only with CUDA available AND NOSP_GPU_TESTS=1.
Run: PYTHONDONTWRITEBYTECODE=1 tools/training/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider <this file>
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import train_nodes as TN  # noqa: E402

try:
    import torch
    from torch import nn
    from torch.nn import functional as F
except ImportError:  # pragma: no cover
    torch = None

CPU_ENV = {"NOSP_ALLOW_CPU_TRAIN": "1", "NOSP_TRAIN_DEVICE": "cpu"}
CFG = {"hidden": [16, 16], "learning_rate": 0.01, "max_steps": 80, "patience": 10, "val_fraction": 0.1, "threads": 1}


def _problem(p=60, n=6, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(p, TN.N_FEATURES)).astype(np.float32)
    w = rng.normal(size=(TN.N_FEATURES, n))
    y = (x @ w + 0.5 * rng.normal(size=(p, n))) > 0
    y[:, 0] = True  # a root-like node seen everywhere
    return x, y


def _old_trainer(x_np, y_np, seed, cfg):
    """The CPU loop of train_nodes.py before the GPU change (2311873a), kept here as the reference."""
    fit, held = TN.split_holdout(x_np.shape[0], seed, float(cfg["val_fraction"]))
    torch.set_num_threads(int(cfg["threads"]))
    torch.manual_seed(int(seed))
    layers, prev = [], TN.N_FEATURES
    for width in cfg["hidden"]:
        layers += [nn.Linear(prev, int(width)), nn.ReLU()]
        prev = int(width)
    layers.append(nn.Linear(prev, int(y_np.shape[1])))
    net = nn.Sequential(*layers)
    y_fit = y_np[fit].astype(np.float32)
    pos = y_fit.sum(axis=0)
    neg = float(fit.size) - pos
    pw = torch.from_numpy(np.clip(neg / np.maximum(pos, 1.0), 1.0, TN.POS_WEIGHT_MAX).astype(np.float32))
    x_fit, x_held = torch.from_numpy(x_np[fit]), torch.from_numpy(x_np[held])
    y_fit_t, y_held_t = torch.from_numpy(y_fit), torch.from_numpy(y_np[held].astype(np.float32))
    opt = torch.optim.Adam(net.parameters(), lr=float(cfg["learning_rate"]))
    best_state, best_loss, best_step, stale, losses, steps_run = None, float("inf"), 0, 0, [], 0
    for step in range(1, int(cfg["max_steps"]) + 1):
        net.train()
        loss = F.binary_cross_entropy_with_logits(net(x_fit), y_fit_t, pos_weight=pw)
        opt.zero_grad()
        loss.backward()
        opt.step()
        losses.append(float(loss.item()))
        steps_run = step
        net.eval()
        with torch.no_grad():
            val = float(F.binary_cross_entropy_with_logits(net(x_held), y_held_t, pos_weight=pw).item())
        if val < best_loss:
            best_loss, best_step, stale = val, step, 0
            best_state = copy.deepcopy(net.state_dict())
        else:
            stale += 1
            if stale >= int(cfg["patience"]):
                break
    return {"state": best_state, "first_loss": losses[0], "final_loss": losses[-1], "best_step": best_step,
            "steps_run": steps_run, "val_loss": best_loss}


@unittest.skipIf(torch is None, "torch missing")
class CpuCase(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, CPU_ENV)
        self.env.start()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()
        self.env.stop()


class TestDevice(CpuCase):
    def test_refuses_without_cuda_and_env(self):
        x, y = _problem()
        os.environ.pop("NOSP_ALLOW_CPU_TRAIN", None)
        os.environ.pop("NOSP_TRAIN_DEVICE", None)
        with mock.patch("torch.cuda.is_available", return_value=False):
            with self.assertRaises(RuntimeError):
                TN.train_node_net(x, y, seed=1, cfg=CFG, out_dir=self.dir)
        self.assertFalse(list(self.dir.glob("*.onnx")))

    def test_record_keys(self):
        x, y = _problem()
        res = TN.train_node_net(x, y, seed=1, cfg=CFG, out_dir=self.dir)
        for key in ("onnx", "parameters", "first_loss", "final_loss", "best_step", "steps_run", "val_loss",
                    "fit_rows", "held_rows", "threads", "torch_version"):
            self.assertIn(key, res)  # the keys callers read are all still there
        self.assertEqual((res["device"], res["precision"], res["tf32"], res["cpu_fallback"]),
                         ("cpu", "fp32", False, True))
        self.assertIn("torch", res["torch_build"])
        self.assertGreater(res["seconds"], 0.0)
        self.assertIsNone(res["bf16_check"])
        self.assertTrue(Path(res["onnx"]).name == "node_net_seed1.onnx" and Path(res["onnx"]).is_file())


class TestUnchangedOnCpu(CpuCase):
    def test_matches_the_old_trainer_exactly(self):
        x, y = _problem()
        for seed in (3, 1337):
            ref = _old_trainer(x, y, seed, CFG)
            res = TN.train_node_net(x, y, seed=seed, cfg=CFG, out_dir=self.dir)
            for key in ("best_step", "steps_run", "val_loss", "first_loss", "final_loss"):
                self.assertEqual(res[key], ref[key], key)
            probs = TN.predict_keep(res["onnx"], x)
            with torch.no_grad():
                net = nn.Sequential(*[m for m in TN._gpu().build_mlp(TN.N_FEATURES, CFG["hidden"], y.shape[1])])
                net.load_state_dict(ref["state"])
                want = torch.sigmoid(net(torch.from_numpy(x))).numpy()
            np.testing.assert_allclose(probs, want, atol=1e-6)

    def test_export_draws_no_random_numbers(self):
        x, y = _problem()
        run = TN.NodeNetRun(x, y, seed=1, cfg=CFG)
        run.advance(3)
        before = torch.get_rng_state()
        run.export(self.dir)
        self.assertTrue(torch.equal(before, torch.get_rng_state()))

    def test_sync_window_does_not_change_the_result(self):
        x, y = _problem()
        a = TN.train_node_net(x, y, seed=5, cfg={**CFG, "sync_every": 1}, out_dir=self.dir / "a")
        b = TN.train_node_net(x, y, seed=5, cfg={**CFG, "sync_every": 37}, out_dir=self.dir / "b")
        for key in ("best_step", "steps_run", "val_loss", "final_loss"):
            self.assertEqual(a[key], b[key])

    def test_feature_width_is_read_at_call_time(self):
        x, y = _problem()
        x8 = np.concatenate([x, x[:, :3]], axis=1)
        with mock.patch.object(TN, "N_FEATURES", 8):  # idea 120 overrides the module global
            res = TN.train_node_net(x8, y, seed=2, cfg=CFG, out_dir=self.dir)
            self.assertEqual(TN.predict_keep(res["onnx"], x8).shape, (x8.shape[0], y.shape[1]))


class TestResume(CpuCase):
    def test_pieces_and_checkpoint_resume_equal_one_run(self):
        x, y = _problem()
        cfg = {**CFG, "patience": 200, "max_steps": 60}
        whole = TN.NodeNetRun(x, y, seed=4, cfg=cfg)
        whole.advance()
        pieces = TN.NodeNetRun(x, y, seed=4, cfg=cfg, checkpoint_path=self.dir / "ck.pt", checkpoint_every=5)
        pieces.advance(17)
        self.assertGreaterEqual(pieces.checkpoints_written, 1)
        resumed = TN.NodeNetRun.from_checkpoint(self.dir / "ck.pt", x, y, cfg=cfg)
        self.assertEqual(resumed.step, 17)
        resumed.advance()
        pieces.advance()
        for run in (pieces, resumed):
            self.assertEqual((run.best_step(), run.steps_run(), run.best_val()),
                             (whole.best_step(), whole.steps_run(), whole.best_val()))
            for k, v in whole.best_state().items():
                self.assertTrue(torch.equal(run.best_state()[k], v), k)
            np.testing.assert_array_equal(run.fit_losses[:run.step].numpy(), whole.fit_losses[:whole.step].numpy())

    def test_minibatch_mode_is_seeded_and_resumable(self):
        x, y = _problem()
        cfg = {**CFG, "batch_size": 16, "max_steps": 12, "patience": 50}
        a = TN.NodeNetRun(x, y, seed=9, cfg=cfg)
        a.advance()
        b = TN.NodeNetRun(x, y, seed=9, cfg=cfg, checkpoint_path=self.dir / "mb.pt")
        b.advance(5)
        c = TN.NodeNetRun.from_checkpoint(self.dir / "mb.pt", x, y, cfg=cfg)
        c.advance()
        self.assertEqual(a.batch_size, 16)
        self.assertEqual((c.best_step(), c.best_val()), (a.best_step(), a.best_val()))

    def test_bad_checkpoint_shape(self):
        x, y = _problem()
        run = TN.NodeNetRun(x, y, seed=1, cfg=CFG, checkpoint_path=self.dir / "c.pt")
        run.advance(3)
        with self.assertRaises(ValueError):
            TN.NodeNetRun.from_checkpoint(self.dir / "c.pt", x, y[:, :4], cfg=CFG)


class TestBf16(CpuCase):
    def test_bf16_flag_runs_its_quality_check(self):
        x, y = _problem()
        res = TN.train_node_net(x, y, seed=1, cfg={**CFG, "precision": "bf16", "bf16_check_steps": 10},
                                out_dir=self.dir)
        check = res["bf16_check"]
        self.assertEqual(check["steps"], 10)
        self.assertEqual(res["precision"], "bf16" if check["accepted"] else "fp32")
        rejected = TN.train_node_net(x, y, seed=1, cfg={**CFG, "precision": "bf16", "bf16_check_steps": 10,
                                                        "bf16_tolerance": -1.0}, out_dir=self.dir / "r")
        self.assertFalse(rejected["bf16_check"]["accepted"])
        self.assertEqual(rejected["precision"], "fp32")
        with self.assertRaises(ValueError):
            TN.train_node_net(x, y, seed=1, cfg={**CFG, "precision": "fp16"}, out_dir=self.dir)


class TestRetrying(CpuCase):
    def _cfg(self):
        return {**CFG, "max_steps": 40, "patience": 40}

    def test_first_attempt_usable(self):
        x, y = _problem()
        out = TN.fit_node_net_with_retries(x, y, attempt_seeds=[1, 2, 3], cfg=self._cfg(), out_dir=self.dir,
                                         usable=lambda r: "", retry={"precheck_steps": 10}, log=None)
        self.assertTrue(out["usable"])
        self.assertEqual(out["kept_attempt"], 0)
        ref = TN.train_node_net(x, y, seed=1, cfg=self._cfg(), out_dir=self.dir / "ref")
        for key in ("best_step", "steps_run", "val_loss"):  # pre-check + continue == one uninterrupted train
            self.assertEqual(out["result"][key], ref[key])
        lines = (self.dir / "retry_log.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual([json.loads(s)["stage"] for s in lines], ["full"])

    def test_lower_lr_warm_start(self):
        x, y = _problem()
        calls = []

        def usable(res):
            calls.append(res)
            return "decides nothing" if len(calls) == 1 else ""

        out = TN.fit_node_net_with_retries(x, y, attempt_seeds=[1, 2, 3], cfg=self._cfg(), out_dir=self.dir,
                                         usable=usable, retry={"precheck_steps": 10}, log=None)
        self.assertTrue(out["usable"])
        a0, a1 = out["attempts"]
        self.assertEqual((a1["seed"], a1["split_seed"]), (1, 1))
        self.assertAlmostEqual(a1["learning_rate"], 0.005)
        self.assertTrue(a1["warm_start"].startswith("lower_lr from attempt0"))
        # warm start: the retry's first held-out loss is close to the previous attempt's best, not a fresh start's
        self.assertLessEqual(out["result"]["val_loss"], a0["val_loss"] + 1e-6)

    def test_next_seed_keeps_the_first_split_and_fresh_does_not(self):
        x, y = _problem()
        first = {"n": 0}

        def usable(res):
            first["n"] += 1
            return "no" if first["n"] == 1 else ""

        nxt = TN.fit_node_net_with_retries(x, y, attempt_seeds=[1, 2], cfg=self._cfg(), out_dir=self.dir / "n",
                                         usable=usable, retry={"precheck_steps": 5, "warm_start": "next_seed"},
                                         log=None)
        self.assertEqual((nxt["result"]["seed"], nxt["result"]["split_seed"]), (2, 1))
        first["n"] = 0
        fresh = TN.fit_node_net_with_retries(x, y, attempt_seeds=[1, 2], cfg=self._cfg(), out_dir=self.dir / "f",
                                           usable=usable, retry={"precheck_steps": 5, "warm_start": "fresh"},
                                           log=None)
        self.assertEqual((fresh["result"]["seed"], fresh["result"]["split_seed"]), (2, 2))
        self.assertEqual(fresh["attempts"][1]["warm_start"], "none")

    def test_precheck_failure_and_cap(self):
        x, y = _problem()
        out = TN.fit_node_net_with_retries(x, y, attempt_seeds=[1, 2, 3, 4], cfg={**self._cfg(), "learning_rate": 0.0},
                                         out_dir=self.dir, usable=lambda r: "", log=None,
                                         retry={"precheck_steps": 6, "max_retries": 2})
        self.assertFalse(out["usable"])
        self.assertEqual(len(out["attempts"]), 3)  # 1 + max_retries
        self.assertTrue(all(a["stage"] == "precheck" for a in out["attempts"]))
        self.assertTrue(all("never improved" in a["reason"] for a in out["attempts"]))

    def test_precheck_usable_option(self):
        x, y = _problem()
        seen = []

        def usable(res):
            seen.append(Path(res["onnx"]).parent.name)
            return ""

        TN.fit_node_net_with_retries(x, y, attempt_seeds=[1], cfg=self._cfg(), out_dir=self.dir, usable=usable,
                                   retry={"precheck_steps": 8, "precheck_usable": True}, log=None)
        self.assertEqual(seen, ["precheck", "attempt0_seed1"])


class TestStacked(CpuCase):
    def test_stacked_seeds_equal_separate_runs(self):
        x, y = _problem()
        seeds = [1337, 2024, 7]
        many = TN.train_node_nets_stacked(x, y, seeds=seeds, cfg=CFG, out_dir=self.dir / "s")
        for seed, got in zip(seeds, many):
            one = TN.train_node_net(x, y, seed=seed, cfg=CFG, out_dir=self.dir / f"one{seed}")
            self.assertEqual((got["best_step"], got["steps_run"]), (one["best_step"], one["steps_run"]))
            self.assertAlmostEqual(got["val_loss"], one["val_loss"], places=5)
            self.assertEqual(Path(got["onnx"]).name, f"node_net_seed{seed}.onnx")
            np.testing.assert_allclose(TN.predict_keep(got["onnx"], x), TN.predict_keep(one["onnx"], x), atol=1e-4)
            self.assertEqual(got["stacked_models"], 3)


@unittest.skipUnless(torch is not None and torch.cuda.is_available() and os.environ.get("NOSP_GPU_TESTS") == "1",
                     "GPU test: needs CUDA and NOSP_GPU_TESTS=1 (kept off while timed runs may use the card)")
class TestGpu(unittest.TestCase):
    def test_cuda_train_and_cpu_export(self):
        x, y = _problem()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"NOSP_TRAIN_DEVICE": "cuda"}):
            res = TN.train_node_net(x, y, seed=1, cfg=CFG, out_dir=tmp)
            self.assertEqual(res["device"], "cuda")
            self.assertTrue(res["deterministic"])
            again = TN.train_node_net(x, y, seed=1, cfg=CFG, out_dir=Path(tmp) / "b")
            self.assertEqual(res["val_loss"], again["val_loss"])  # run-to-run deterministic on one GPU
            self.assertEqual(TN.predict_keep(res["onnx"], x).shape, (x.shape[0], y.shape[1]))


if __name__ == "__main__":
    unittest.main()
