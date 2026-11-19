"""
Idea 139: the copied gate, the config, the camera cell (octahedral direction x shell), the build-time samples, the table
classes, the drop risk, the unsure calibration, the fallback rule, the per-instance logistic fit, the MLP export, the binary
files, the tool's CSV contract, the counted ratio, the path shares, the phase sums and the guard. Pure tests only: no binary
is run, nothing is trained, no GPU is used.
Run: python -m pytest -q playground/139_instance_culling_table/tests
"""
from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import instance_table_core as T  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_instance_culling_table.md"
README = IDEA / "README.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x139_instance_table.cpp"
CFG = json.loads((IDEA / "configs" / "instance_table.json").read_text(encoding="utf-8"))
CFG111 = json.loads((IDEA.parent / "111_instance_culling" / "configs" / "instance_culling.json").read_text(encoding="utf-8"))


def _sphere(count: int = 500) -> np.ndarray:
    """Deterministic near-uniform unit directions (Fibonacci sphere)."""
    k = np.arange(count) + 0.5
    z = 1.0 - 2.0 * k / count
    phi = math.pi * (3.0 - math.sqrt(5.0)) * k
    r = np.sqrt(1.0 - z * z)
    return np.column_stack([r * np.cos(phi), r * np.sin(phi), z])


def _planes():
    return T.Q111.pose_planes([0.0, 0.0, 0.0], [0.0, 0.0, -1.0], 45.0, 1.0, 0.1, 100.0)


class TestGate(unittest.TestCase):
    def test_gate_is_idea_111s_verbatim(self):
        self.assertEqual(T.GATE, T.Q111.GATE)

    def test_gate_is_in_the_plan_and_readme(self):
        self.assertIn(T.GATE, PLAN.read_text(encoding="utf-8"))
        self.assertIn(T.GATE, README.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent_and_equal_to_111s(self):
        self.assertEqual(spec_consistency_errors(T.GATE_SPEC.to_dict(), T.GATE), [])
        ours = [(c.metric, c.op, c.threshold) for c in T.GATE_SPEC.criteria]
        theirs = [(c.metric, c.op, c.threshold) for c in T.Q111.GATE_SPEC.criteria]
        self.assertEqual(ours, theirs)
        self.assertEqual(T.GATE_SPEC.min_units, T.Q111.GATE_SPEC.min_units)
        self.assertEqual(T.GATE_SPEC.quantifier, T.Q111.GATE_SPEC.quantifier)

    def test_owner_confirmation_is_marked(self):
        for text in (T.READING, T.DECLARED, README.read_text(encoding="utf-8")):
            self.assertIn("owner", text)


class TestConfig(unittest.TestCase):
    def test_pins_and_tool_digest_empty_or_sha256(self):
        # empty until the main session pins them, then a sha256 (main session 2026-11-16)
        ok = lambda v: v == "" or (len(v) == 64 and set(v) <= set("0123456789abcdef"))
        self.assertTrue(ok(CFG["tool_sha256"]))
        self.assertTrue(all(ok(v) for v in CFG["pins"].values()))
        self.assertTrue(all(ok(r["idea111_state_sha256"]) for r in CFG["source_runs"].values()))

    def test_gate_parameters_are_idea_111s(self):
        for key in ("bootstrap_resamples", "bootstrap_seed", "ci_level", "aa_half_width_max", "aa_ratio_max", "near",
                    "far", "aspect", "warmup", "repeats", "batch", "order_seed", "renderer_required", "allow_battery"):
            self.assertEqual(CFG[key], CFG111[key], key)

    def test_tool_is_its_own_target(self):
        self.assertIn("x139", CFG["tool"])
        self.assertNotIn("x111", (IDEA / "cpp" / "CMakeLists.txt").read_text(encoding="utf-8"))
        self.assertNotIn("x111", (IDEA / "cpp" / "build_tool.bat").read_text(encoding="utf-8"))


class TestCameraCell(unittest.TestCase):
    def test_octa_round_trip(self):
        u = _sphere(800)
        s, t = T.octa_encode(u)
        self.assertTrue(np.all((s >= 0) & (s <= 1) & (t >= 0) & (t <= 1)))
        back = T.octa_decode(s, t)
        self.assertLess(float(np.abs(back - u).max()), 1e-12)

    def test_known_directions(self):
        s, t = T.octa_encode(np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, 0.0, -1.0]]))
        self.assertAlmostEqual(s[0], 1.0)
        self.assertAlmostEqual(t[0], 0.5)
        self.assertAlmostEqual(s[1], 0.5)
        self.assertAlmostEqual(t[1], 0.5)
        self.assertIn(round(float(s[2]), 9), (0.0, 1.0))  # -z folds to a corner
        self.assertEqual(int(T.cell_of(np.array([[1.0, 0.0, 0.0]]), 2)[0]), 3)  # the tool's self-check value

    def test_cells_cover_the_grid(self):
        cells = T.cell_of(_sphere(4000), 8)
        self.assertEqual(cells.min(), 0)
        self.assertEqual(cells.max(), 63)
        self.assertEqual(np.unique(cells).size, 64)

    def test_shells(self):
        radii = [0.4, 0.6, 1.0, 2.0, 4.0, 8.0]
        e = T.shell_edges(radii)
        self.assertEqual(e.size, 7)
        self.assertEqual(T.shell_of(np.asarray(radii), e).tolist(), [0, 1, 2, 3, 4, 5])
        self.assertEqual(T.shell_of(np.array([0.1, 50.0]), e).tolist(), [-1, -1])
        with self.assertRaises(ValueError):
            T.shell_edges([1.0])
        with self.assertRaises(ValueError):
            T.shell_edges([2.0, 1.0])

    def test_distinct_radii(self):
        self.assertEqual(T.distinct_radii(np.array([2.0, 2.0000000001, 4.0, 1.0])).tolist(), [1.0, 2.0, 4.0])

    def test_camera_key(self):
        e = T.shell_edges([1.0, 2.0])
        key, shell = T.camera_key(np.array([[2.0, 0.0, 0.0], [9.0, 0.0, 0.0]]), np.zeros((2, 3)), 1.0, 2, e)
        self.assertEqual(shell.tolist(), [1, -1])
        self.assertEqual(key.tolist(), [3 * 2 + 1, -1])  # cell 3 at shell 1, the tool's self-check key


class TestSamples(unittest.TestCase):
    def test_grid_points_belong_to_their_cells(self):
        n = 6
        pts = T.grid_points(n)
        ids = T.cell_sample_ids(n)
        self.assertEqual(pts.shape, ((2 * n + 1) ** 2, 3))
        self.assertTrue(np.allclose(np.linalg.norm(pts, axis=1), 1.0))
        centres = pts[ids[:, 4]]  # the 3 x 3 centre sample lies strictly inside its cell
        self.assertEqual(T.cell_of(centres, n).tolist(), list(range(n * n)))

    def test_key_samples_assigns_grid_and_extras(self):
        n, shells, inst = 2, 2, 3
        m = (2 * n + 1) ** 2
        grid = np.zeros((shells, m, inst), np.float32)
        grid[1] = 1.0
        extra_keys = np.array([5, 5, 0])
        extra = np.array([[0.1, 0.2, 0.3], [0.4, 0.5, 0.6], [0.7, 0.8, 0.9]], np.float32)
        out = T.key_samples(grid, T.cell_sample_ids(n), shells, extra_keys, extra)
        self.assertEqual(len(out), n * n * shells)
        self.assertEqual(out[5].shape, (11, inst))  # 9 grid + 2 extras
        self.assertTrue(np.allclose(out[5][:9], 1.0))
        self.assertEqual(out[0].shape, (10, inst))
        only = T.key_samples(None, T.cell_sample_ids(n), shells, extra_keys, extra)
        self.assertEqual([a.shape[0] for a in only], [1, 0, 0, 0, 0, 2, 0, 0])


class TestTable(unittest.TestCase):
    def test_interval_classes(self):
        p = np.array([[0.99, 0.001, 0.5, 0.99], [0.95, 0.002, 0.5, 0.2]])
        self.assertEqual(T.classes_from_samples(p, 0.01, 0.9).tolist(), [T.KEEP, T.DROP, T.TEST, T.TEST])
        self.assertEqual(T.classes_from_samples(np.zeros((0, 2)), 0.01, 0.9).tolist(), [T.TEST, T.TEST])

    def test_drop_risk(self):
        # Instance 0: only sample 1 keeps it out of the drop class; instance 1 is above tau_lo on two samples.
        p = np.array([[0.0, 0.5, 0.0, 0.0], [0.5, 0.5, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0]])
        self.assertAlmostEqual(T.drop_risk(p, 0.1), 0.25)
        self.assertEqual(T.drop_risk(p[:1], 0.1), 0.0)

    def test_paths(self):
        paths = T.paths_for(np.array([0, 5, 5]), np.array([0.0, 0.3, 0.0]), 0.1)
        self.assertEqual(paths.tolist(), [T.EMPTY, T.UNSURE, T.HIT])

    def test_table_draw_and_fallback(self):
        planes = _planes()
        centres = np.array([[0.0, 0.0, -10.0], [0.0, 0.0, -10.0], [0.0, 0.0, 10.0], [50.0, 0.0, -10.0]])
        radii = np.full(4, 0.5)
        cls = np.array([T.KEEP, T.TEST, T.TEST, T.DROP], np.uint8)
        drawn, tests = T.table_draw(cls, T.HIT, planes, centres, radii)
        self.assertEqual((drawn.tolist(), tests), ([True, True, False, False], 2))
        exact = T.Q111.sphere_visible(planes, centres, radii)
        for path in (T.EMPTY, T.UNSURE, T.OUT):
            drawn, tests = T.table_draw(cls, path, planes, centres, radii)
            self.assertEqual(drawn.tolist(), exact.tolist())
            self.assertEqual(tests, 4)

    def test_table_reference_counts_wrong_drops(self):
        planes = _planes()
        centres = np.array([[0.0, 0.0, -10.0], [0.0, 0.0, -10.0]])
        radii = np.full(2, 0.5)
        table = {"classes": np.array([[T.DROP, T.KEEP], [T.TEST, T.TEST]], np.uint8),
                 "paths": np.array([T.HIT, T.UNSURE], np.uint8)}
        ref = T.table_reference(table, np.array([0, 1, -1]), [planes] * 3, centres, radii)
        self.assertEqual(ref["path"].tolist(), [T.HIT, T.UNSURE, T.OUT])
        self.assertEqual(ref["wrong"].tolist(), [1, 0, 0])
        self.assertEqual(ref["tests"].tolist(), [0, 2, 2])

    def test_calibrate_unsure_meets_the_target(self):
        classes = np.array([[T.DROP, T.KEEP, T.TEST], [T.KEEP, T.KEEP, T.KEEP]], np.uint8)
        counts = np.array([9, 9])
        risk = np.array([0.5, 0.1])
        keys = np.array([0, 1])
        visible = np.array([[True, True, False], [True, False, False]])
        thr, share = T.calibrate_unsure(classes, counts, risk, keys, visible, target=0.0)
        self.assertEqual((thr, share), (0.1, 0.0))
        self.assertEqual(T.paths_for(counts, risk, thr).tolist(), [T.UNSURE, T.HIT])
        thr2, share2 = T.calibrate_unsure(classes, counts, risk, keys, visible, target=0.5)
        self.assertEqual(thr2, 0.5)  # one wrong drop of 3 visible is allowed: no key needs the fallback
        self.assertAlmostEqual(share2, 1.0 / 3.0)

    def test_build_table(self):
        samples = [np.array([[0.99, 0.0], [0.95, 0.0]]), np.zeros((0, 2))]
        tab = T.build_table(samples, 0.01, 0.9)
        self.assertEqual(tab["classes"].tolist(), [[T.KEEP, T.DROP], [T.TEST, T.TEST]])
        self.assertEqual(tab["counts"].tolist(), [2, 0])
        shares = T.class_shares(tab["classes"], T.paths_for(tab["counts"], tab["risk"], 1.0))
        self.assertEqual(shares["hit_keys"], 0.5)
        self.assertEqual(shares["keep"], 0.5)


class TestBinaryFiles(unittest.TestCase):
    def test_table_round_trip(self):
        n, edges, inst = 2, np.array([0.5, 1.5, 3.0]), 5
        keys = n * n * 2
        classes = np.zeros((keys, inst), np.uint8)
        classes[7] = [T.KEEP, T.TEST, T.DROP, T.TEST, T.KEEP]
        classes[2] = [T.TEST] * inst
        paths = np.full(keys, T.HIT, np.uint8)
        paths[3] = T.EMPTY
        paths[4] = T.UNSURE
        with tempfile.TemporaryDirectory() as tmp:
            path = T.write_table_bin(Path(tmp) / "t.bin", n, edges, classes, paths)
            back = T.read_table_bin(path)
        self.assertEqual((back["n"], back["shells"], back["instances"]), (2, 2, 5))
        self.assertEqual(back["paths"].tolist(), paths.tolist())
        self.assertTrue(np.array_equal(back["edges"], edges))
        hit = paths == T.HIT
        self.assertTrue(np.array_equal(back["classes"][hit], classes[hit]))
        self.assertTrue(np.all(back["classes"][~hit] == T.TEST))

    def test_logistic_round_trip(self):
        w = np.arange(15, dtype=np.float64).reshape(3, 5) / 7.0
        with tempfile.TemporaryDirectory() as tmp:
            back = T.read_logistic_bin(T.write_logistic_bin(Path(tmp) / "l.bin", w, -2.0, 3.0))
        self.assertTrue(np.allclose(back["W"], w.astype(np.float32)))
        self.assertEqual((back["zlo"], back["zhi"]), (-2.0, 3.0))

    def test_mlp_round_trip(self):
        layers = [(np.arange(10, dtype=np.float32).reshape(2, 5), np.array([1.0, 2.0], np.float32)),
                  (np.arange(6, dtype=np.float32).reshape(3, 2), np.zeros(3, np.float32))]
        with tempfile.TemporaryDirectory() as tmp:
            back = T.read_mlp_bin(T.write_mlp_bin(Path(tmp) / "m.bin", layers, -1.0, 1.0))
        self.assertEqual(back["dims"], [5, 2, 3])
        for (w, b), (w2, b2) in zip(layers, back["layers"]):
            self.assertTrue(np.array_equal(w, w2))
            self.assertTrue(np.array_equal(b, b2))
        with self.assertRaises(ValueError):
            T.write_mlp_bin(Path(tempfile.gettempdir()) / "never.bin", [(np.zeros((2, 5)), np.zeros(3))], 0, 1)


class TestLogistic(unittest.TestCase):
    def _data(self):
        u = _sphere(400)
        r = np.linspace(0.0, 2.0, 400)
        x = np.column_stack([u, r, np.ones(400)])
        y = np.column_stack([(u[:, 0] > 0.1), (u[:, 2] + 0.3 * r > 0.5), (u[:, 1] < -0.2)]).astype(float)
        return x, y

    def test_fit_recovers_linear_rules(self):
        x, y = self._data()
        fit = T.fit_logistic(x, y, ridge=1e-3, iters=50)
        p = T.logistic_probs(x, fit["W"])
        self.assertGreater(float(((p > 0.5) == (y > 0.5)).mean()), 0.97)
        self.assertEqual(fit["W"].shape, (3, 5))

    def test_float32_logits_match(self):
        x, y = self._data()
        w = T.fit_logistic(x, y, ridge=1e-2, iters=20)["W"]
        z32 = T.logistic_logits_f32(x, w)
        self.assertEqual(z32.dtype, np.float32)
        self.assertLess(float(np.abs(z32 - x @ w.T).max()), 1e-3)

    def test_logit_thresholds(self):
        self.assertEqual(T.logit(0.0), float("-inf"))
        self.assertEqual(T.logit(1.0), float("inf"))
        p = np.linspace(0.001, 0.999, 997)
        z = np.log(p / (1.0 - p))
        keep, drop, test = T.logit_split(z, T.logit(0.0123), T.logit(0.9345))
        self.assertTrue(np.array_equal(keep, p >= 0.9345))
        self.assertTrue(np.array_equal(drop, p < 0.0123))
        self.assertTrue(np.array_equal(keep | drop | test, np.ones_like(keep)))

    def test_bad_shapes(self):
        with self.assertRaises(ValueError):
            T.fit_logistic(np.zeros((1, 5)), np.zeros((1, 2)))


class TestMlpExport(unittest.TestCase):
    def test_export_and_forward(self):
        import onnx
        from onnx import TensorProto, helper, numpy_helper

        w0 = np.arange(15, dtype=np.float32).reshape(3, 5) / 10.0 - 0.5
        b0 = np.array([0.1, -5.0, 0.2], np.float32)
        w1 = np.arange(6, dtype=np.float32).reshape(2, 3) / 3.0
        b1 = np.array([0.0, -1.0], np.float32)
        nodes = [helper.make_node("Gemm", ["x", "w0", "b0"], ["h0"], transB=1), helper.make_node("Relu", ["h0"], ["r0"]),
                 helper.make_node("Gemm", ["r0", "w1", "b1"], ["h1"], transB=1), helper.make_node("Sigmoid", ["h1"], ["y"])]
        graph = helper.make_graph(nodes, "g", [helper.make_tensor_value_info("x", TensorProto.FLOAT, [None, 5])],
                                  [helper.make_tensor_value_info("y", TensorProto.FLOAT, [None, 2])],
                                  [numpy_helper.from_array(a, n) for a, n in ((w0, "w0"), (b0, "b0"), (w1, "w1"), (b1, "b1"))])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "net.onnx"
            onnx.save(helper.make_model(graph), str(path))
            layers = T.export_mlp_layers(path)
        self.assertEqual(len(layers), 2)
        self.assertEqual(T.mlp_macs(layers), 15 + 6)
        x = np.array([[1.0, 0.5, -0.5, 2.0, 1.0]], np.float32)
        h = np.maximum(x @ w0.T + b0, 0.0)
        want = h @ w1.T + b1
        self.assertTrue(np.allclose(T.mlp_logits(x, layers), want, atol=1e-6))


class TestCsv(unittest.TestCase):
    HEADER = ("# ac_power=1 cpu=x order_seed=1 warmup=5 repeats=20 batch=64 profile_batch=256 profile_repeats=9 threads=1 "
              "near=0.1 far=500 aspect=1 instances=4 views=2 unit_radius=1.5")

    def _text(self, rows):
        return "\n".join([self.HEADER, ",".join(T.CSV_COLUMNS)] + rows)

    def test_read_rows(self):
        text = self._text(["0,baseline,2,4,none,-1,100.0,90.0,0.0,0.0,0.0,99.0",
                           "1,baseline,1,4,none,-1,110.0,95.0,0.0,0.0,0.0,105.0",
                           "0,table_7,2,1,hit,13,40.0,38.0,3.0,1.0,0.0,35.0",
                           "1,table_7,1,4,unsure,14,105.0,100.0,3.0,1.0,0.0,99.0"])
        header, arms, n = T.read_tool_rows(text, 4)
        self.assertEqual((header["unit_radius"], n), ("1.5", 2))
        self.assertEqual(arms["table_7"]["path"].tolist(), [T.HIT, T.UNSURE])
        self.assertEqual(arms["baseline"]["path"].tolist(), [-1, -1])
        sums = T.phase_sums(arms["table_7"])
        self.assertEqual(sums["phase_total_ns"], 3.0 + 1.0 + 35.0 + 3.0 + 1.0 + 99.0)
        self.assertEqual(sums["timed_total_ns"], 145.0)
        self.assertAlmostEqual(T.counted_ratio(arms["table_7"]["median"], arms["baseline"]["median"]), 145.0 / 210.0)

    def test_checks(self):
        bad = [
            "0,baseline,2,3,none,-1,100.0,90.0,0,0,0,99",      # baseline must test every instance
            "0,table_7,2,1,empty,3,100.0,90.0,0,0,0,99",       # a fallback view must test every instance
            "0,table_7,2,1,hit,3,100.0,120.0,0,0,0,99",        # min above median
            "0,table_7,2,1,maybe,3,100.0,90.0,0,0,0,99",       # unknown path
            "0,table_7,2,1,hit,3,100.0,90.0,-1,0,0,99",        # negative phase
            "0,table_7,9,1,hit,3,100.0,90.0,0,0,0,99",         # count above I
        ]
        for row in bad:
            with self.assertRaises(ValueError, msg=row):
                T.read_tool_rows(self._text([row]), 4)
        with self.assertRaises(ValueError):
            T.parse_header("# ac_power=1")
        with self.assertRaises(ValueError):
            T.read_tool_rows(self._text(["1,baseline,2,4,none,-1,100.0,90.0,0,0,0,99"]), 4)  # views not 0..V-1

    def test_counted_ratio_with_extra(self):
        self.assertAlmostEqual(T.counted_ratio([1.0, 1.0], [2.0, 2.0], extra_ns=4.0), 1.5)
        self.assertTrue(math.isnan(T.counted_ratio([1.0], [0.0])))

    def test_path_shares(self):
        s = T.path_shares([T.HIT, T.HIT, T.EMPTY, T.OUT])
        self.assertEqual((s["hit"], s["empty"], s["out"], s["unsure"]), (0.5, 0.25, 0.25, 0.0))
        self.assertEqual(s["fallback"], 0.5)

    def test_guard(self):
        self.assertEqual(T.table_guard([T.HIT, T.EMPTY], [3, 2], [1, 4], 4, 0.01, 0.9), [])
        reasons = T.table_guard([T.EMPTY, T.OUT], [4, 0], [4, 4], 4, 0.5, 0.5)
        self.assertEqual(len(reasons), 4)


class TestToolContract(unittest.TestCase):
    def setUp(self):
        self.src = TOOL_SRC.read_text(encoding="utf-8")

    def test_csv_header_and_keys_match_the_core(self):
        self.assertIn(",".join(T.CSV_COLUMNS), self.src.replace('"\n                    "', ""))
        for key in T.HEADER_KEYS:
            self.assertIn(f"{key}=", self.src)

    def test_magics_and_path_names(self):
        for magic in (T.TABLE_MAGIC, T.LOGISTIC_MAGIC, T.MLP_MAGIC):
            self.assertIn(magic.decode(), self.src)
        for name in T.PATH_TOKENS:
            self.assertIn(f'"{name}"', self.src)
        self.assertIn("kHit = 0, kEmpty = 1, kUnsure = 2, kOut = 3", self.src)
        self.assertEqual((T.HIT, T.EMPTY, T.UNSURE, T.OUT), (0, 1, 2, 3))

    def test_no_windows_macro_identifiers(self):
        import re
        code = "\n".join(line.split("//")[0] for line in self.src.splitlines())
        code = re.sub(r'"[^"\n]*"', '""', code)
        self.assertIsNone(re.search(r"\b(near|far)\b", code))

    def test_self_check_and_fallback_present(self):
        self.assertIn("--self-check", self.src)
        self.assertIn("if (f.path != kHit)", self.src)

    def test_flow_gates_the_table_arm(self):
        flow = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('GATED = "table"', flow)
        self.assertIn("predict_keep(onnx, grid_feats)", flow)  # one batched call over all samples


if __name__ == "__main__":
    unittest.main()
