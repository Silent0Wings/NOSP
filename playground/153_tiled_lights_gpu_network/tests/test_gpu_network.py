"""Idea 153: the pure rules of gpu_net_core (the exact lists, the network's inputs, file and forward, the calibration, the
tool's files, the estimate, the gate), the trainer on a tiny made-up set (CPU allowed by NOSP_ALLOW_CPU_TRAIN=1, tests only)
and the flow's wiring. The tool is used when it is built: its --self-check, its label mode against Python, and a two-view
smoke of its time mode to check the files the flow reads (its timings are not read as results). No flow stage runs."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import gpu_net_core as C  # noqa: E402

CFG = json.loads((IDEA / "configs" / "tiled_lights_gpu_network.json").read_text(encoding="utf-8"))
TOOL = REPO / CFG["tool"]
Q = C.Q106


def _cameras(rng, count, spread=6.0):
    eye = rng.uniform(-spread, spread, (count, 3))
    eye[:, 2] += 9.0                                   # keep the eyes off the lights' ball
    target = rng.uniform(-0.5, 0.5, (count, 3))
    return np.column_stack([eye, target, rng.uniform(30.0, 80.0, count)])


def _lights(rng, count, spread=2.0, r_lo=0.05, r_hi=0.5):
    return np.column_stack([rng.uniform(-spread, spread, (count, 3)), rng.uniform(r_lo, r_hi, count)])


def _net(rng, hidden, outputs):
    return {"w0": rng.normal(size=(hidden, C.INPUTS)).astype(np.float32), "b0": rng.normal(size=hidden).astype(np.float32),
            "w1": rng.normal(size=(outputs, hidden)).astype(np.float32), "b1": rng.normal(size=outputs).astype(np.float32)}


class ExactListTests(unittest.TestCase):
    def test_separable_rule_equals_idea_106s_per_tile_test(self):
        rng = np.random.default_rng(153)
        kept = total = 0
        for trial in range(9):
            width, height, tile = [(256, 128, 32), (128, 128, 16), (192, 64, 32)][trial % 3]
            cams = _cameras(rng, 1)
            lights = _lights(rng, 24, r_hi=0.4 if trial % 2 else 2.5)
            got = C.exact_masks(cams, np.zeros((1, 3)), lights, width, height, tile)[0]
            want = Q.reference_inside(cams[0], Q.tile_rects(width, height, tile), width, height, lights)
            self.assertTrue(np.array_equal(got, want), f"trial {trial}: {int((got != want).sum())} pairs differ")
            kept += int(want.sum())
            total += want.size
        self.assertGreater(kept, total // 100)
        self.assertLess(kept, total)

    def test_the_offset_moves_the_lights(self):
        rng = np.random.default_rng(1)
        cams = _cameras(rng, 3)
        lights = _lights(rng, 16)
        off = rng.uniform(-0.5, 0.5, (3, 3))
        moved = C.exact_masks(cams, off, lights, 128, 128, 32)
        for v in range(3):
            shifted = lights.copy()
            shifted[:, :3] += off[v]
            self.assertTrue(np.array_equal(moved[v], C.exact_masks(cams[v:v + 1], np.zeros((1, 3)), shifted, 128, 128, 32)[0]))

    def test_bad_grid_is_refused(self):
        with self.assertRaises(ValueError):
            C.exact_masks(_cameras(np.random.default_rng(0), 1), np.zeros((1, 3)), np.ones((2, 4)), 100, 64, 32)


class InputTests(unittest.TestCase):
    def test_view_inputs_of_a_centred_and_an_off_centre_ball(self):
        cam = np.array([[0.0, 0.0, 10.0, 0.0, 0.0, 0.0, 45.0]])
        x = C.view_inputs(cam, np.zeros(3), 2.0, 128, 128)[0]
        self.assertTrue(np.allclose(x, [0.0, 0.0, 1.0, np.log(5.0), 0.0, 0.0], atol=1e-6))
        x = C.view_inputs(cam, np.array([1.0, 0.5, 0.0]), 2.0, 128, 128)[0]
        self.assertGreater(x[4], 0.0)   # the image's right is +x for this view
        self.assertGreater(x[5], 0.0)   # up is +y
        tan = np.tan(np.radians(22.5))
        self.assertAlmostEqual(float(x[4]), 1.0 / (10.0 * tan), places=5)

    def test_view_inputs_are_clamped_and_refuse_a_degenerate_view(self):
        cam = np.array([[0.0, 0.0, 10.0, 0.0, 0.0, 0.0, 45.0]])
        x = C.view_inputs(cam, np.array([500.0, 0.0, 9.0]), 2.0, 128, 128)[0]
        self.assertEqual(float(x[4]), C.NDC_CLAMP)
        with self.assertRaises(ValueError):
            C.view_inputs(cam, cam[0, :3], 2.0, 128, 128)
        with self.assertRaises(ValueError):
            C.view_inputs(cam, np.zeros(3), 0.0, 128, 128)

    def test_tile_uv_is_idea_106s_tile_centre(self):
        uv = C.tile_uv(256, 128, 32)
        feats = Q.tile_features(np.array([[0.0, 0.0, 10.0, 0.0, 0.0, 0.0, 45.0]]), Q.tile_rects(256, 128, 32), 256, 128,
                                np.zeros(3), 1.0)
        self.assertEqual(uv.shape, (32, 2))
        self.assertTrue(np.allclose(uv, feats[0, :, 4:6]))

    def test_log_range(self):
        self.assertEqual(C.log_range([1.0, 3.0, 2.0], 0.5), (0.5, 3.5))
        with self.assertRaises(ValueError):
            C.log_range([])


class NetTests(unittest.TestCase):
    def test_file_round_trip_and_refusals(self):
        rng = np.random.default_rng(2)
        net = _net(rng, 5, 7)
        with tempfile.TemporaryDirectory() as tmp:
            path = C.write_net(Path(tmp) / "n.x153", **net)
            back = C.read_net(path)
            for k in net:
                self.assertTrue(np.array_equal(back[k], net[k]))
            path.write_bytes(path.read_bytes()[:-4])
            with self.assertRaises(ValueError):
                C.read_net(path)
            with self.assertRaises(ValueError):
                C.write_net(Path(tmp) / "bad.x153", net["w0"][:, :7], net["b0"], net["w1"], net["b1"])
            bad = dict(net)
            bad["b1"] = np.full(7, np.nan, np.float32)
            with self.assertRaises(ValueError):
                C.write_net(Path(tmp) / "nan.x153", **bad)

    def test_forward_equals_a_plain_forward(self):
        rng = np.random.default_rng(3)
        net = _net(rng, 6, 9)
        views = rng.normal(size=(4, 6)).astype(np.float32)
        uv = C.tile_uv(64, 64, 16)
        got = C.net_logits(net, views, uv)
        self.assertEqual(got.shape, (4, 16, 9))
        x = np.concatenate([views[2], uv[5]]).astype(np.float64)
        h = np.maximum(net["w0"].astype(np.float64) @ x + net["b0"], 0.0)
        self.assertTrue(np.allclose(got[2, 5], net["w1"].astype(np.float64) @ h + net["b1"], atol=1e-4))

    def test_state_dict_layout(self):
        net = _net(np.random.default_rng(4), 3, 5)
        state = {"0.weight": net["w0"], "0.bias": net["b0"], "2.weight": net["w1"], "2.bias": net["b1"]}
        back = C.net_from_state_dict(state)
        self.assertTrue(all(np.array_equal(back[k], net[k]) for k in net))


class CalibrationTests(unittest.TestCase):
    def test_threshold_keeps_the_budget(self):
        rng = np.random.default_rng(5)
        scores = rng.normal(size=(40, 30)).astype(np.float32)
        visible = rng.random((40, 30)) < 0.3
        scores[visible] += 2.0
        for budget in (0.0, 0.01, 0.1):
            z = C.choose_logit_threshold(scores, visible, budget)
            self.assertLessEqual(C.dropped_share(scores, visible, z), budget + 1e-12)
        self.assertEqual(C.dropped_share(scores, visible, C.choose_logit_threshold(scores, visible, 0.0)), 0.0)
        self.assertGreater(C.choose_logit_threshold(scores, visible, 0.1), C.choose_logit_threshold(scores, visible, 0.0))
        with self.assertRaises(ValueError):
            C.choose_logit_threshold(scores, visible, -0.1)

    def test_threshold_text_round_trips_as_float32(self):
        for z in (0.1, -3.25, 1e-9, C.NEG, C.POS):
            self.assertEqual(np.float32(float(C.threshold_text(z))), np.float32(z))

    def test_candidate_share(self):
        self.assertEqual(C.candidate_share(np.array([0.0, 1.0, 2.0, 3.0]), 2.0), 0.5)


class TrainTests(unittest.TestCase):
    def setUp(self):
        self._saved = os.environ.get("NOSP_ALLOW_CPU_TRAIN")
        os.environ["NOSP_ALLOW_CPU_TRAIN"] = "1"

    def tearDown(self):
        if self._saved is None:
            os.environ.pop("NOSP_ALLOW_CPU_TRAIN", None)
        else:
            os.environ["NOSP_ALLOW_CPU_TRAIN"] = self._saved

    def test_training_learns_made_up_exact_lists_and_the_device_forward_matches(self):
        import gpu_train
        rng = np.random.default_rng(6)
        width = height = 64
        tile = 16
        cams = _cameras(rng, 96, spread=1.5)
        lights = _lights(rng, 6, spread=1.5, r_lo=0.4, r_hi=1.2)
        off = rng.uniform(-0.3, 0.3, (96, 3))
        labels = C.exact_masks(cams, off, lights, width, height, tile).astype(np.uint8)
        views = C.view_inputs(cams, off, 2.0, width, height)
        uv = C.tile_uv(width, height, tile)
        device = gpu_train.resolve_device("cpu")
        self.assertTrue(device["cpu_fallback"])
        fit = C.train_tile_net(views, uv, labels, 7, hidden=8, epochs=30, batch=256, learning_rate=0.01,
                               max_pos_weight=1000.0, device=device)
        self.assertEqual(fit["rows"], 96 * 16 * 30)
        self.assertLess(fit["final_loss"], fit["first_loss"])
        self.assertEqual(fit["net"]["w0"].shape, (8, C.INPUTS))
        self.assertEqual(fit["net"]["w1"].shape, (6, 8))
        again = C.train_tile_net(views, uv, labels, 7, hidden=8, epochs=2, batch=256, learning_rate=0.01,
                                 max_pos_weight=1000.0, device=device)
        twice = C.train_tile_net(views, uv, labels, 7, hidden=8, epochs=2, batch=256, learning_rate=0.01,
                                 max_pos_weight=1000.0, device=device)
        self.assertTrue(np.array_equal(again["net"]["w1"], twice["net"]["w1"]))   # the same seed gives the same network
        cpu = C.net_logits(fit["net"], views, uv)
        dev = C.gpu_logits(fit["net"], views, uv, device, batch_views=40)
        self.assertLess(float(np.abs(cpu - dev).max()), 1e-3)
        z = C.choose_logit_threshold(cpu, labels.astype(bool), 0.001)
        self.assertLessEqual(C.dropped_share(cpu, labels.astype(bool), z), 0.001)

    def test_label_shape_is_checked(self):
        with self.assertRaises(ValueError):
            C.train_tile_net(np.zeros((2, 6), np.float32), np.zeros((4, 2), np.float32), np.zeros((2, 3, 5), np.uint8), 1,
                             hidden=2, epochs=1, batch=4, learning_rate=0.01, max_pos_weight=10.0,
                             device={"device": "cpu", "device_name": "cpu"})


HEADER = ("# nosp_x153_gpu_light_lists v1\n# renderer=NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2\n# vendor=NVIDIA Corporation\n"
          "# gl_major=4 gl_minor=3\n# power_start=1 power_end=1 allow_battery=0\n# order_seed=9\n# adjacent_same_unit=0\n"
          "# warmup=5 repeats=20 picks=64 profile_reps=16 margin=0.001\n# views=2 units=2 seconds=1.0 gpu_cpu_diff_pairs=0 "
          "out_of_range=0 frame_bytes=608 handoff_bytes=133120\n")


def _time_csv(folder: Path, rows) -> Path:
    path = folder / "run_lights.csv"
    path.write_text(HEADER + ",".join(C.COLUMNS) + "\n" + "".join(",".join(str(x) for x in r) + "\n" for r in rows),
                    encoding="utf-8")
    return path


class ToolFileTests(unittest.TestCase):
    ROWS = [(0, "exact", 100, 9, 0, 0, "00000000000000aa", 1000.0, 900.0, 300.0, "exact", 0),
            (1, "exact", 120, 9, 0, 0, "00000000000000ab", 1100.0, 950.0, 310.0, "exact", 0),
            (0, "net_seed7", 98, 9, 2, 0, "00000000000000ba", 800.0, 700.0, 250.0, "net", 1),
            (1, "net_seed7", 120, 9, 0, 0, "00000000000000ab", 1150.0, 990.0, 320.0, "exact", 0)]

    def test_time_csv_header_and_stats(self):
        with tempfile.TemporaryDirectory() as tmp:
            header, rows = C.read_time_csv(_time_csv(Path(tmp), self.ROWS))
        self.assertIn("RTX 3080", header["renderer"])
        self.assertEqual(C.header_problems(header, order_seed=9, warmup=5, repeats=20, inner=64, profile_reps=16), [])
        self.assertTrue(C.header_problems(header, order_seed=9, warmup=5, repeats=20, inner=8, profile_reps=16))
        self.assertTrue(C.header_problems({**header, "gl_minor": "1"}, order_seed=9, warmup=5, repeats=20, inner=64,
                                          profile_reps=16))
        self.assertTrue(C.header_problems({**header, "power_end": "0"}, order_seed=9, warmup=5, repeats=20, inner=64,
                                          profile_reps=16))
        self.assertEqual(C.rows_problems(rows, 2, ["exact", "net_seed7"]), [])
        self.assertTrue(C.rows_problems(rows, 3, ["exact", "net_seed7"]))
        s = C.arm_stats(rows, "net_seed7", 2)
        self.assertEqual(s["kept"].tolist(), [98, 120])
        self.assertEqual(s["missed"].tolist(), [2, 0])
        self.assertEqual(s["path"], ["net", "exact"])
        self.assertEqual(s["gpu"].tolist(), [250.0, 320.0])
        self.assertEqual(C.net_share(s["path"]), 0.5)
        with self.assertRaises(ValueError):
            C.arm_stats(rows, "exact", 3)

    def test_bad_time_csv_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = [(0, "exact", 100, 9, 0, 0, "aa", 1.0, 1.0, 1.0, "table", 0)]
            with self.assertRaises(ValueError):
                C.read_time_csv(_time_csv(Path(tmp), bad))
            path = Path(tmp) / "x.csv"
            path.write_text("view,arm\n0,exact\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                C.read_time_csv(path)

    def test_singles_and_phases(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Path(tmp) / "run_singles.csv"
            s.write_text("arm,calls,p50_ns,p95_ns,p99_ns,mean_ns\nexact,32,10.0,20.0,30.0,12.0\n", encoding="utf-8")
            self.assertEqual(C.read_singles(s)["exact"]["p99_ns"], 30.0)
            p = Path(tmp) / "run_phases_view.csv"
            p.write_text("view,arm,path,reps,submit_ns,single_ns\n0,exact,exact,16,5.0,50.0\n1,exact,exact,16,7.0,70.0\n",
                         encoding="utf-8")
            self.assertEqual(C.phase_means(C.read_phases(p), "exact"), {"submit_ns": 6.0, "single_ns": 60.0})
            self.assertTrue(np.isnan(C.phase_means(C.read_phases(p), "binned")["single_ns"]))

    def test_the_network_must_decide(self):
        exact = {"kept": np.array([100, 120, 90])}
        def arm(kept, hashes, path=("net", "net", "net")):
            return {"kept": np.array(kept), "hash": np.array(hashes, np.uint64), "path": list(path)}
        self.assertEqual(C.undecided_problems({"a": arm([98, 110, 90], [1, 2, 3])}, exact), [])
        self.assertTrue(C.undecided_problems({"a": arm([100, 120, 90], [1, 2, 3])}, exact))      # keeps every exact pair
        self.assertTrue(C.undecided_problems({"a": arm([0, 0, 0], [1, 2, 3])}, exact))            # drops every pair
        self.assertTrue(C.undecided_problems({"a": arm([98, 98, 80], [5, 5, 5])}, exact))         # one list for all views
        self.assertTrue(C.undecided_problems({"a": arm([98, 110, 90], [1, 2, 3], ("exact",) * 3)}, exact))  # never served


class ReportTests(unittest.TestCase):
    def test_estimate(self):
        rows = C.network_rows(meshes=9, seeds=3, tiles=256, train_views=8192, epochs=20, calibrate_views=1024,
                              held_views=108, warmup=5, repeats=20, inner=64, profile_reps=16)
        self.assertEqual(rows["train"], 9 * 3 * 8192 * 256 * 20)
        self.assertEqual(rows["calibrate"], 9 * 3 * 1024 * 256)
        self.assertEqual(rows["time"], 9 * 3 * 108 * 256 * (25 * 64 + 18))
        self.assertEqual(C.scale_seconds(10.0, 100.0, 1000.0), 100.0)
        self.assertTrue(np.isnan(C.scale_seconds(10.0, 0.0, 1000.0)))
        est = C.stage_estimates({"train": 10.0, "time": 5.0}, {"train": 1.0, "time": 1.0, "views": 1.0},
                                {"train": 400.0, "time": 2.0, "views": 3.0})
        self.assertEqual(est["train"], 4000.0)
        self.assertTrue(np.isnan(est["views"]))
        self.assertEqual(len(C.over_budget(est, 30.0)), 1)
        self.assertEqual(C.over_budget(est, 120.0), [])

    def test_room_shares_and_unearned(self):
        self.assertAlmostEqual(C.room(0.9), 0.1)
        self.assertEqual(C.pooled_share([1.0, 2.0], [2.0, 4.0]), 0.5)
        self.assertEqual(C.unearned_reasons(10.0, 20.0, 30.0, 1.0), [])
        self.assertEqual(len(C.unearned_reasons(25.0, 20.0, 30.0, 1.0)), 1)     # slower than the faster baseline
        self.assertEqual(len(C.unearned_reasons(10.0, 20.0, 30.0, 0.2)), 1)     # too few views served
        self.assertEqual(len(C.unearned_reasons(float("nan"), 20.0, 30.0, 0.2)), 2)

    def test_pin_problems(self):
        unpinned, broken = C.pin_problems({"a": "", "b": "x", "c": "y", "d": "z"}, {"a": "1", "b": "x", "c": "", "d": "q"}.get)
        self.assertEqual(len(unpinned), 1)
        self.assertEqual(len(broken), 2)


class GateAndWiringTests(unittest.TestCase):
    def test_gate_spec(self):
        spec = C.GATE_SPEC
        self.assertTrue(spec.model_scored)
        self.assertIn(spec.quantifier_phrase, C.GATE)
        self.assertEqual([c.metric for c in spec.criteria], ["median_ratio_vs_binned", "ci_upper_vs_binned",
                                                           "median_ratio_vs_exact", "ci_upper_vs_exact"])
        good = {"unit": "T", "median_ratio_vs_binned": 0.9, "ci_upper_vs_binned": 0.95, "median_ratio_vs_exact": 0.8,
                "ci_upper_vs_exact": 0.85}
        self.assertTrue(spec.unit_passes(good))
        self.assertFalse(spec.unit_passes({**good, "ci_upper_vs_binned": 1.0}))
        self.assertFalse(spec.unit_passes({**good, "median_ratio_vs_exact": 1.2}))
        self.assertIn("PROPOSED", C.DECLARED)
        for word in ("glFinish", "binned", "exact tile-light pass", "holes", "p50 / p95 / p99", "INCOMPLETE"):
            self.assertIn(word, C.GATE)

    def test_config_is_pinned_and_consistent(self):
        self.assertTrue(all(CFG["pins"].values()))
        for mode in ("full", "quick"):
            run = CFG["source_runs"][mode]
            self.assertTrue(run["state_sha256"])
            self.assertTrue(run["input_pins"] and all(run["input_pins"].values()))
        self.assertEqual(len(CFG["source_runs"]["full"]["input_pins"]), 9 * 3)
        self.assertEqual(CFG["image"], {"width": 1024, "height": 1024, "tile": 64})
        self.assertGreater(CFG["train_views"], CFG["quick_train_views"])
        self.assertEqual(len(CFG["seeds"]), 3)
        self.assertEqual(len({*CFG["view_seeds"].values(), *CFG["offset_seeds"].values()}), 4)

    def test_flow_stages(self):
        proc = subprocess.run([sys.executable, str(IDEA / "scripts" / "run_flow.py"), "--list"], capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 0, proc.stderr[-800:])
        names = [ln.split()[0] for ln in proc.stdout.splitlines() if ln.startswith("  ")]
        self.assertEqual(names, ["source", "tool", "precheck", "estimate", "views", "train", "calibrate", "time", "verify",
                                 "score", "summary"])

    def test_estimate_covers_every_network_stage(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("idea153_flow", IDEA / "scripts" / "run_flow.py")
        flow = importlib.util.module_from_spec(spec)
        sys.modules["idea153_flow"] = flow
        spec.loader.exec_module(flow)
        self.assertEqual(flow.TILES, 256)
        work = flow._work(meshes=9, seeds=3, held_views=9 * 108, train_views=8192, calibrate_views=1024, epochs=20, repeats=20)
        names = [s.name for s in flow.STAGES]
        self.assertEqual(sorted(work), ["calibrate", "time", "train", "views"])
        self.assertTrue(all(names.index("estimate") < names.index(s) for s in work))
        self.assertLess(names.index("precheck"), names.index("train"))       # the room is read before any training
        self.assertEqual(work["train"], 9 * 3 * 8192 * 256 * 20)
        self.assertEqual(work["time"], 3 * 9 * 108 * 256 * (25 * 64 + 18))

    def test_no_cpu_inference_engine_in_the_tool(self):
        text = "".join(p.read_text(encoding="utf-8") for p in (IDEA / "cpp").rglob("*") if p.suffix in (".cpp", ".hpp", ".txt"))
        self.assertNotIn("onnxruntime_cxx_api", text)
        self.assertNotIn("Ort::", text)


@unittest.skipUnless(TOOL.is_file(), "the tool is not built (cpp/build_tool.bat)")
class ToolTests(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run([str(TOOL), *[str(a) for a in args]], capture_output=True, text=True, encoding="utf-8",
                              errors="replace")

    def _scene(self, tmp: Path, views: int):
        rng = np.random.default_rng(8)
        cams = _cameras(rng, views, spread=2.0)
        off = rng.uniform(-0.4, 0.4, (views, 3))
        lights = _lights(rng, 128, spread=2.0, r_lo=0.1, r_hi=0.5)
        return (cams, off, lights, Q.write_cameras(tmp / "cams.csv", cams), Q.write_offsets(tmp / "offs.csv", off),
                Q.write_lights(tmp / "lights.csv", lights))

    def test_self_check(self):
        proc = self._run("--self-check")
        if proc.returncode == 5:
            self.skipTest("no GL 4.3 context on this machine")
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
        self.assertIn("self-check ok", proc.stderr)

    def test_usage_errors(self):
        self.assertEqual(self._run("--mode", "time").returncode, 2)
        self.assertEqual(self._run("--mode", "nothing", "--lights", "a", "--cameras", "b", "--offsets", "c", "--out", "d").returncode, 2)

    def test_label_mode_equals_python(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            cams, off, lights, cam_csv, off_csv, light_csv = self._scene(tmp, 6)
            proc = self._run("--mode", "label", "--lights", light_csv, "--cameras", cam_csv, "--offsets", off_csv, "--out",
                             tmp / "set", "--width", 256, "--height", 256, "--tile", 32)
            self.assertEqual(proc.returncode, 0, proc.stderr[-800:])
            got = np.fromfile(tmp / "set_labels.bin", np.uint8).reshape(6, 64, 128).astype(bool)
            want = C.exact_masks(np.loadtxt(cam_csv, delimiter=",", skiprows=1), np.loadtxt(off_csv, delimiter=",", skiprows=1),
                                 np.loadtxt(light_csv, delimiter=",", skiprows=1), 256, 256, 32)
            self.assertGreater(int(want.sum()), 100)
            self.assertLess(int((got != want).sum()), max(2, want.sum() // 1000))   # float32 against float64, borderline pairs

    def test_time_mode_smoke_writes_the_files_the_flow_reads(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            cams, off, lights, cam_csv, off_csv, light_csv = self._scene(tmp, 2)
            net = _net(np.random.default_rng(9), 8, 128)
            net_path = C.write_net(tmp / "net.x153", **net)
            proc = self._run("--mode", "time", "--lights", light_csv, "--cameras", cam_csv, "--offsets", off_csv, "--centre",
                             "0,0,0", "--region-radius", 2.0, "--out", tmp / "run", "--width", 256, "--height", 256, "--tile",
                             32, "--warmup", 1, "--repeats", 2, "--inner", 2, "--profile-reps", 2, "--order-seed", 3, "--net",
                             f"seed7={net_path}:0.0", "--allow-battery")
            if proc.returncode == 5:
                self.skipTest("no GL 4.3 context on this machine")
            self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
            header, rows = C.read_time_csv(tmp / "run_lights.csv")
            units = ["exact", "binned", "binned_b", "oracle", "net_seed7"]
            self.assertEqual(C.header_problems(header, order_seed=3, warmup=1, repeats=2, inner=2, profile_reps=2,
                                               allow_battery=True), [])
            self.assertEqual(C.rows_problems(rows, 2, units), [])
            exact = C.arm_stats(rows, "exact", 2)
            for u in ("binned", "binned_b", "oracle"):
                self.assertEqual(C.arm_stats(rows, u, 2)["hash"].tolist(), exact["hash"].tolist())
            got = C.arm_stats(rows, "net_seed7", 2)
            self.assertEqual(got["path"], ["net", "net"])
            self.assertEqual(got["extra"].tolist(), [0, 0])
            self.assertEqual(int(got["ref_diff"].sum()), 0)
            x = C.view_inputs(np.loadtxt(cam_csv, delimiter=",", skiprows=1), np.loadtxt(off_csv, delimiter=",", skiprows=1),
                              2.0, 256, 256)
            mask = C.exact_masks(np.loadtxt(cam_csv, delimiter=",", skiprows=1), np.loadtxt(off_csv, delimiter=",", skiprows=1),
                                 np.loadtxt(light_csv, delimiter=",", skiprows=1), 256, 256, 32)
            want = ((C.net_logits(net, x, C.tile_uv(256, 256, 32)) >= 0.0) & mask).reshape(2, -1).sum(axis=1)
            self.assertLess(int(np.abs(got["kept"] - want).sum()), max(3, int(want.sum()) // 100))   # Python's forward agrees
            self.assertEqual(sorted(C.read_singles(tmp / "run_singles.csv")), sorted(units))
            self.assertEqual(len(C.read_phases(tmp / "run_phases_view.csv")), 2 * len(units))
            self.assertEqual(int(header["gpu_cpu_diff_pairs"]), 0)


class CpuNetworkRuleTest(unittest.TestCase):
    """Owner rule 2026-11-18: the flow's guard refuses CPU network work. Called directly with device records; no stage runs."""

    def test_flow_refuses_cpu_network_work(self):
        import cpu_network_rule as CR  # the flow imports the same module
        from pipeline import Incomplete  # type: ignore
        with self.assertRaisesRegex(Incomplete, "not allowed"):
            CR.cpu_network_guard({"device": "cpu", "cpu_fallback": True}, "train")
        with self.assertRaises(Incomplete):
            CR.cpu_network_guard({"device": "cuda", "cpu_fallback": True}, "train")
        self.assertEqual(CR.cpu_network_guard({"device": "cuda", "cpu_fallback": False}, "train")["device"], "cuda")

    def test_flow_start_refuses_the_cpu_switch(self):
        import cpu_network_rule as CR
        with self.assertRaises(SystemExit):
            CR.refuse_cpu_training_env({"NOSP_ALLOW_CPU_TRAIN": "1"})
        CR.refuse_cpu_training_env({"NOSP_ALLOW_CPU_TRAIN": "0"})
        CR.refuse_cpu_training_env({"NOSP_ALLOW_CPU_TRAIN": ""})
        CR.refuse_cpu_training_env({})



if __name__ == "__main__":
    unittest.main()
