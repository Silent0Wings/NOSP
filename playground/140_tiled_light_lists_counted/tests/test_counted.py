"""
Idea 140: pure tests of the gate copy, the config, the logit threshold, the table key (the same vectors as the tool's
self-check), the bucket samples, the table confidence rule and file, the network exports (ONNX FP32 / INT8 / FP16 and the
MLP file, run on tiny hand-made weights), the tool's CSV readers, the thread pick, the phase rows (the shared phases.csv
contract), the counted report helpers, the rule-9 lint, and the text of the flow and the tool. No binary is run, nothing
is trained, the only files written are small temporary files (tempfile, removed after use).
Run: tools/training/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider playground/140_tiled_light_lists_counted/tests
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import counted_core as C  # noqa: E402
import phase_timing as PT  # type: ignore # noqa: E402
import rule9_patterns as R9  # type: ignore # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

Q106 = C.Q106
PLAN = REPO / ".ignore" / "implementation" / "plan_tiled_light_lists_counted.md"
README = IDEA / "README.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x140_counted_light_lists.cpp"
CMAKE = IDEA / "cpp" / "CMakeLists.txt"
CFG = json.loads((IDEA / "configs" / "tiled_light_lists_counted.json").read_text(encoding="utf-8"))
CFG106 = json.loads((REPO / "playground" / "106_tiled_light_lists" / "configs" / "tiled_light_lists.json")
                    .read_text(encoding="utf-8"))
HEX64 = re.compile(r"^[0-9a-f]{64}$")

# The key vectors shared with the tool's --self-check (RunToolSelfCheck): direction -> cell at 4 and 6 per side.
KEY_VECTORS = [((1.0, 0.0, 0.0), 10, 21), ((-0.2, 0.9, 0.3), 41, 98), ((0.3, -0.5, -0.8), 88, 205),
               ((0.5, 0.5, 0.1), 14, 33), ((-1.0, -1.0, 1.0), 19, 41)]


def _layers(dims, scale=0.3):
    """Fixed tiny weights (sin / cos, no draws), the same recipe as the tool's self-check."""
    out = []
    for k in range(len(dims) - 1):
        w = (scale * np.sin(0.7 * (np.arange(dims[k] * dims[k + 1]) + 13 * k))).reshape(dims[k + 1], dims[k])
        b = 0.1 * np.cos(1.3 * (np.arange(dims[k + 1]) + k))
        out.append((w.astype(np.float32), b.astype(np.float32)))
    return out


class TestGate(unittest.TestCase):
    def test_gate_is_idea_106s_word_for_word(self):
        self.assertEqual(C.GATE, Q106.GATE)

    def test_gate_is_verbatim_in_the_plan_and_the_readme(self):
        self.assertIn(C.GATE, PLAN.read_text(encoding="utf-8"))
        self.assertIn(C.GATE, README.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent_and_has_106s_criteria(self):
        self.assertEqual(spec_consistency_errors(C.GATE_SPEC.to_dict(), C.GATE), [])
        self.assertEqual({(c.metric, c.op, c.threshold) for c in C.GATE_SPEC.criteria},
                         {(c.metric, c.op, c.threshold) for c in Q106.GATE_SPEC.criteria})
        self.assertEqual(C.GATE_SPEC.min_units, Q106.GATE_SPEC.min_units)
        self.assertEqual(C.GATE_SPEC.quantifier, Q106.GATE_SPEC.quantifier)

    def test_declared_marks_the_copy_for_the_owner(self):
        self.assertIn("COPIED from idea 106", C.DECLARED)
        self.assertIn("the owner's to confirm", C.DECLARED)
        self.assertIn("never gated", C.DECLARED)


class TestConfig(unittest.TestCase):
    def test_pins_are_empty_or_a_sha256(self):
        values = [CFG["tool_sha256"], *CFG["pins"].values()]
        for run in CFG["source_runs"].values():
            values += [run["state_sha256"], *run["input_pins"].values()]
        for value in values:
            self.assertTrue(value == "" or HEX64.match(value), value)

    def test_gate_settings_are_idea_106s(self):
        for key in ("image", "budget", "seeds", "quick_seeds", "ablations", "kept_share_min", "kept_share_max", "inner",
                    "warmup", "repeats", "quick_repeats", "order_seed", "aa_half_width_max", "aa_ratio_max",
                    "renderer_required", "allow_battery"):
            self.assertEqual(CFG[key], CFG106[key], key)

    def test_own_tool_and_source_runs(self):
        self.assertEqual(CFG["tool"], "build-variants/x140/bin/nosp_x140_counted_light_lists.exe")
        self.assertEqual(CFG["source_runs"]["full"]["root"], "playground/_output/106_tiled_light_lists/full")
        self.assertEqual(CFG["source_runs"]["quick"]["root"], "playground/_output/106_tiled_light_lists/quick")
        self.assertEqual(CFG["threads"], [1, 4, 8])
        self.assertEqual(CFG["big_variants"][0], "fp32")

    def test_table_entry_is_32768_bits(self):
        across, down = Q106.grid_shape(CFG["image"]["width"], CFG["image"]["height"], CFG["image"]["tile"])
        self.assertEqual(across * down * Q106.LIGHTS, 32768)


class TestThreshold(unittest.TestCase):
    def test_hand_case(self):
        scores = np.array([[-2.0, -1.0, 0.5, 3.0]])
        visible = np.array([[True, False, True, True]])
        self.assertEqual(C.choose_logit_threshold(scores, visible, 0.0), -2.0)
        self.assertEqual(C.choose_logit_threshold(scores, visible, 1.0 / 3.0), 0.5)
        self.assertEqual(C.choose_logit_threshold(scores, visible, 2.0 / 3.0), 3.0)

    def test_keep_everything_always_qualifies(self):
        self.assertEqual(C.choose_logit_threshold(np.array([5.0, -5.0]), np.array([True, True]), 0.0), -5.0)
        self.assertLessEqual(C.NEG, -1e38)

    def test_same_list_as_idea_106s_probability_threshold(self):
        z = np.linspace(-6.0, 6.0, 240).reshape(2, 4, 30)
        vis = (np.sin(7.0 * z) + 0.3 * z) > 0.2
        p = 1.0 / (1.0 + np.exp(-z))
        tau = Q106.choose_tau(p, vis, 0.05)
        zt = C.choose_logit_threshold(z, vis, 0.05)
        np.testing.assert_array_equal(z >= zt, p >= tau)

    def test_dropped_share_and_text(self):
        scores = np.array([-1.0, 0.0, 1.0, 2.0])
        vis = np.array([True, True, False, True])
        self.assertAlmostEqual(C.dropped_share(scores, vis, 0.5), 2.0 / 3.0)
        self.assertEqual(float(np.float32(float(C.threshold_text(0.1)))), float(np.float32(0.1)))
        self.assertEqual(float(C.threshold_text(-1e300)), float(np.float32(C.NEG)))

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            C.choose_logit_threshold(np.zeros(3), np.ones(3, bool), -0.1)
        with self.assertRaises(ValueError):
            C.choose_logit_threshold(np.zeros(3), np.ones(2, bool), 0.1)


class TestKey(unittest.TestCase):
    def test_cube_cells_match_the_tool_vectors(self):
        dirs = np.array([v[0] for v in KEY_VECTORS])
        self.assertEqual(C.cube_cell(dirs, 4).tolist(), [v[1] for v in KEY_VECTORS])
        self.assertEqual(C.cube_cell(dirs, 6).tolist(), [v[2] for v in KEY_VECTORS])

    def test_bands_and_misses(self):
        self.assertEqual(C.band_of([0.5, 2.999, 3.0, 1.0, -0.01, 3.01, np.nan], 0.0, 3.0, 3).tolist(),
                         [0, 2, 2, 1, -1, -1, -1])
        d = np.array([[-0.2, 0.9, 0.3], [-0.2, 0.9, 0.3]])
        self.assertEqual(C.table_key(d, [1.5, 4.0], 4, 3, 0.0, 3.0).tolist(), [41 * 3 + 1, -1])
        self.assertEqual(C.key_count(4, 3), 288)

    def test_every_bucket_sample_keys_to_its_bucket(self):
        dirs, logr = C.bucket_samples(4, 3, -0.5, 1.5, 3)
        self.assertEqual(dirs.shape, (288, 27, 3))
        keys = C.table_key(dirs.reshape(-1, 3), logr.reshape(-1), 4, 3, -0.5, 1.5).reshape(288, 27)
        np.testing.assert_array_equal(keys, np.arange(288)[:, None].repeat(27, axis=1))
        np.testing.assert_allclose(np.linalg.norm(dirs, axis=2), 1.0)

    def test_sample_features_equal_idea_106s_tile_features(self):
        rects = Q106.tile_rects(1024, 1024, 64)
        centre, radius = np.array([0.5, 0.2, -0.3]), 1.7
        dirs = np.array([[0.6, 0.0, 0.8], [0.0, -1.0, 0.0]])
        logr = np.array([1.2, 2.0])
        eye = centre + dirs * (radius * np.exp(logr))[:, None]
        cams = np.column_stack([eye, np.zeros((2, 3)), np.full((2, 1), 45.0)])
        want = Q106.tile_features(cams, rects, 1024, 1024, centre, radius)
        got = C.sample_features(dirs, logr, rects, 1024, 1024)
        np.testing.assert_allclose(got, want, atol=1e-6)
        vd, vl = C.view_geometry(cams, centre, radius)
        np.testing.assert_allclose(vd, dirs, atol=1e-12)
        np.testing.assert_allclose(vl, logr, atol=1e-12)

    def test_range(self):
        self.assertEqual(C.log_range([0.2, 1.0, 0.5], 0.1), (0.1, 1.1))
        self.assertEqual(C.in_range([0.0, 0.5, 2.0], 0.1, 1.1).tolist(), [False, True, False])
        with self.assertRaises(ValueError):
            C.log_range([])


class TestTableRule(unittest.TestCase):
    def test_unsure_share(self):
        mx = np.array([[[1.0, 1.0, -1.0, 2.0]], [[-1.0, -1.0, -1.0, -1.0]]])
        mn = np.array([[[0.5, -0.5, -2.0, -0.1]], [[-2.0, -2.0, -2.0, -2.0]]])
        np.testing.assert_allclose(C.unsure_share(mx, mn, 0.0), [2.0 / 3.0, 0.0])

    def test_choose_unsure_max(self):
        unsure = np.array([0.0, 0.1, 0.2, 0.9])
        holes = np.array([0.0, 0.0, 0.005, 0.5])
        self.assertEqual(C.choose_unsure_max(unsure, holes, 0.01), 0.2)
        self.assertEqual(C.choose_unsure_max(unsure, holes, 1.0), 0.9)
        self.assertEqual(C.choose_unsure_max(np.array([0.3]), np.array([0.2]), 0.01), -1.0)

    def test_status_and_served(self):
        st = C.bucket_status([0, 3, 3, 5], [0.0, 0.5, 0.1, 0.0], 0.2, 1)
        self.assertEqual(st.tolist(), [2, 1, 0, 0])
        self.assertEqual(C.served_mask([2, 3, 1, 0, -1], st).tolist(), [True, True, False, False, False])
        everything_unsure = C.bucket_status([3, 3], [0.0, 0.0], -1.0, 1)
        self.assertEqual(everything_unsure.tolist(), [1, 1])

    def test_table_file_roundtrip_and_bit_order(self):
        K = C.key_count(1, 2)
        mask = np.zeros((K, 4, 16), bool)
        mask[3, 1, 9] = True  # pair 1 * 16 + 9 = 25: byte 3, bit 1
        status = np.array([0, 1, 2, 0, 0, 0, 0, 0, 0, 0, 0, 2], np.uint8)
        with tempfile.TemporaryDirectory() as d:
            path = C.write_table(Path(d) / "t.bin", 1, 2, -0.5, 1.25, status, mask)
            raw = path.read_bytes()
            body = raw[C._TABLE_HEAD.size + K:]
            self.assertEqual(len(body), K * 4 * 16 // 8)
            self.assertEqual(body[3 * 8 + 3], 0b10)
            back = C.read_table(path)
        np.testing.assert_array_equal(back["mask"], mask)
        np.testing.assert_array_equal(back["status"], status)
        self.assertEqual((back["per_side"], back["bands"], back["lo"], back["hi"]), (1, 2, -0.5, 1.25))

    def test_table_file_refuses_bad_shapes(self):
        with tempfile.TemporaryDirectory() as d, self.assertRaises(ValueError):
            C.write_table(Path(d) / "t.bin", 1, 1, 0.0, 1.0, np.zeros(6, np.uint8), np.zeros((6, 4, 12), bool))


class TestNetworks(unittest.TestCase):
    def test_layers_from_state_dict(self):
        lay = _layers([7, 12, 8])
        state = {"0.weight": lay[0][0], "0.bias": lay[0][1], "2.weight": lay[1][0], "2.bias": lay[1][1]}
        got = C.layers_from_state_dict(state)
        self.assertEqual([w.shape for w, _ in got], [(12, 7), (8, 12)])
        with self.assertRaises(ValueError):
            C.layers_from_state_dict({"0.weight": lay[0][0]})
        with self.assertRaises(ValueError):
            C.layers_from_state_dict({"0.weight": lay[0][0], "0.bias": lay[0][1], "2.weight": lay[0][0],
                                      "2.bias": lay[0][1]})

    def test_mlp_forward_hand_case(self):
        layers = [(np.array([[1.0, -1.0]], np.float32), np.array([0.5], np.float32)),
                  (np.array([[2.0]], np.float32), np.array([-1.0], np.float32))]
        np.testing.assert_allclose(C.mlp_forward(layers, [[1.0, 3.0], [3.0, 1.0]]), [[-1.0], [4.0]])
        self.assertEqual(C.multiply_adds(_layers([7, 128, 128, 128]), 256), 256 * (7 * 128 + 2 * 128 * 128))

    def test_onnx_fp32_fixed_and_batch_equal_numpy(self):
        import onnxruntime as ort
        layers = _layers([7, 12, 8, 16])
        x = (np.cos(np.arange(4 * 7)) * 0.9).reshape(4, 7).astype(np.float32)
        for rows in (4, None):
            sess = ort.InferenceSession(C.onnx_model(layers, rows).SerializeToString(), providers=["CPUExecutionProvider"])
            self.assertEqual([i.name for i in sess.get_inputs()], ["x"])
            self.assertEqual([o.name for o in sess.get_outputs()], ["logits"])
            np.testing.assert_allclose(sess.run(["logits"], {"x": x})[0], C.mlp_forward(layers, x), atol=1e-5)
        fixed = C.onnx_model(layers, 4)
        self.assertEqual([d.dim_value for d in fixed.graph.input[0].type.tensor_type.shape.dim], [4, 7])
        self.assertEqual({n.op_type for n in fixed.graph.node}, {"MatMul", "Add", "Relu"})

    def test_int8_quantises_every_matmul_and_stays_close(self):
        import onnx
        import onnxruntime as ort
        layers = _layers([7, 16, 16, 8])
        x = (np.sin(np.arange(8 * 7)) * 0.9).reshape(8, 7).astype(np.float32)
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d) / "a.onnx", Path(d) / "b.onnx"
            onnx.save(C.onnx_model(layers, 8), str(src))
            C.to_int8(src, dst)
            model = onnx.load(str(dst))
            self.assertNotIn("MatMul", {n.op_type for n in model.graph.node})
            got = ort.InferenceSession(str(dst), providers=["CPUExecutionProvider"]).run(["logits"], {"x": x})[0]
        self.assertLess(C.max_abs_diff(got, C.mlp_forward(layers, x)), 0.1)

    def test_fp16_keeps_float32_io(self):
        from onnx import TensorProto
        model = C.to_fp16(C.onnx_model(_layers([7, 8, 8]), 4))
        self.assertEqual(model.graph.input[0].type.tensor_type.elem_type, TensorProto.FLOAT)
        self.assertEqual(model.graph.output[0].type.tensor_type.elem_type, TensorProto.FLOAT)
        self.assertTrue(any(t.data_type == TensorProto.FLOAT16 for t in model.graph.initializer))

    def test_mlp_file_roundtrip(self):
        layers = _layers([7, 12, 16])
        with tempfile.TemporaryDirectory() as d:
            path = C.write_mlp(Path(d) / "m.mlp", layers)
            raw = path.read_bytes()
            self.assertEqual(raw[:4], b"X14M")
            self.assertEqual(len(raw), 12 + sum(8 + 4 * (w.size + b.size) for w, b in layers))
            back = C.read_mlp(path)
        for (w0, b0), (w1, b1) in zip(layers, back):
            np.testing.assert_array_equal(w0, w1)
            np.testing.assert_array_equal(b0, b1)


TIME_CSV = """# nosp_x140_counted_light_lists v1
# renderer=NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2
# vendor=NVIDIA Corporation
# power_start=1 power_end=1 allow_battery=0
# order_seed=20261113
# adjacent_same_unit=0
# warmup=5 repeats=20 picks=64 picks_counted=8 profile_reps=8
# model_fp32_seed1=ort:4
view,arm,tests,kept_pairs,lit_tiles,holes,list_hash,median_ns,min_ns,path,key
0,full,1000,100,10,0,00000000000000aa,70000.0,69000.0,exact,-1
0,net_seed1,300,98,10,2,00000000000000ab,30000.0,29000.0,model,-1
0,cnt_table_seed1,280,99,10,1,00000000000000ac,32000.0,31000.0,table,17
1,full,1000,120,12,0,00000000000000ba,71000.0,70000.0,exact,-1
1,net_seed1,320,119,12,1,00000000000000bb,31000.0,30000.0,model,-1
1,cnt_table_seed1,1000,120,12,0,00000000000000ba,71500.0,70500.0,exact,-1
"""

PHASE_CSV = """view,arm,path,reps,features_ns,lookup_ns,infer_ns,traverse_ns,total_ns
0,cnt_table_seed1,table,8,100.0,50.0,0.0,31000.0,31200.0
1,cnt_table_seed1,exact,8,100.0,60.0,0.0,70000.0,70200.0
"""


class TestToolFiles(unittest.TestCase):
    def _write(self, d, name, text):
        path = Path(d) / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_reader_and_idea_106s_checks(self):
        with tempfile.TemporaryDirectory() as d:
            header, rows = C.read_counted_csv(self._write(d, "run_lights.csv", TIME_CSV))
        self.assertEqual(header["renderer"], "NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2")
        self.assertEqual(header["model_fp32_seed1"], "ort:4")
        self.assertEqual(Q106.header_problems(header, order_seed=20261113, warmup=5, repeats=20, inner=64), [])
        self.assertEqual(C.counted_header_problems(header, inner_counted=8, profile_reps=8), [])
        self.assertTrue(C.counted_header_problems(header, inner_counted=4, profile_reps=8))
        self.assertEqual(Q106.rows_problems(rows, 2, ["full", "net_seed1", "cnt_table_seed1"]), [])
        stats = {a: Q106.arm_stats(rows, a, 2) for a in ("full", "net_seed1")}
        self.assertEqual(Q106.degenerate_problems({"net_seed1": stats["net_seed1"]}, stats["full"], 1000), [])
        self.assertEqual(rows[2]["key"], 17)
        self.assertEqual(rows[2]["path"], "table")

    def test_reader_refuses_other_columns_and_paths(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                C.read_counted_csv(self._write(d, "a.csv", "view,arm,tests\n0,full,1\n"))
            with self.assertRaises(ValueError):
                C.read_counted_csv(self._write(d, "b.csv", TIME_CSV.replace(",table,17", ",lost,17")))

    def test_threads_pick(self):
        text = ("# x\nmodel,threads,median_ns,min_ns,calls\nfp32_seed1,1,400000,390000,200\nfp32_seed1,4,250000,240000,200\n"
                "fp32_seed1,8,260000,250000,200\nint8_seed1,1,90000,80000,200\nint8_seed1,4,90000,85000,200\n")
        with tempfile.TemporaryDirectory() as d:
            picked = C.pick_threads(C.read_threads_csv(self._write(d, "t.csv", text)))
        self.assertEqual(picked["fp32_seed1"]["threads"], 4)
        self.assertEqual(picked["int8_seed1"]["threads"], 1)  # a tie goes to fewer threads
        self.assertEqual(sorted(picked["fp32_seed1"]["measured"]), [1, 4, 8])

    def test_phase_rows_follow_the_shared_contract(self):
        with tempfile.TemporaryDirectory() as d:
            _, rows = C.read_counted_csv(self._write(d, "run_lights.csv", TIME_CSV))
            vph = C.read_view_phases(self._write(d, "ph.csv", PHASE_CSV))
            out = C.phase_rows(vph, rows, mesh="T100k_1", seed=1, arm="cnt_table_seed1")
            path = PT.write_csv(Path(d) / "phases.csv", out, phases_na=C.PHASES_NA)
            na, back = PT.read_csv(path)
        by = {r["event"]: r for r in back}
        self.assertEqual(na, C.PHASES_NA)
        self.assertEqual((by["hit"]["n_events"], by["miss"]["n_events"], by["all"]["n_events"]), (1, 1, 2))
        self.assertEqual(by["all"]["traverse_ns"], 101000)
        self.assertEqual(by["all"]["lookup_ns"], 110)
        self.assertEqual(by["hit"]["cpu_total_ns"], 32000)
        self.assertEqual(by["all"]["cpu_total_ns"], 103500)
        self.assertEqual(by["all"]["n_infer_calls"], 0)
        self.assertTrue(PT.consistency(by["all"], by["all"]["cpu_total_ns"])["ok"])

    def test_phase_rows_need_the_same_views(self):
        with tempfile.TemporaryDirectory() as d:
            _, rows = C.read_counted_csv(self._write(d, "run_lights.csv", TIME_CSV))
            vph = C.read_view_phases(self._write(d, "ph.csv", PHASE_CSV.rsplit("\n", 2)[0] + "\n"))
            with self.assertRaises(ValueError):
                C.phase_rows(vph, rows, mesh="m", seed=1, arm="cnt_table_seed1")


class TestReport(unittest.TestCase):
    def test_path_shares(self):
        rows = [{"arm": "a", "path": p} for p in ("table", "table", "exact", "model")] + [{"arm": "b", "path": "exact"}]
        self.assertEqual(C.path_shares(rows, "a"), {"model": 0.25, "table": 0.5, "exact": 0.25})

    def test_quality_flag_and_dump_diff(self):
        self.assertTrue(C.quality_flag(0.012, 0.010, 0.005))
        self.assertFalse(C.quality_flag(0.02, 0.010, 0.005))
        self.assertFalse(C.quality_flag(float("nan"), 0.010, 0.005))
        self.assertEqual(C.max_abs_diff([1.0, 2.0], [1.5, 1.0]), 1.0)
        with self.assertRaises(ValueError):
            C.max_abs_diff([1.0], [1.0, 2.0])

    def test_counted_line(self):
        line = C.counted_line("fp32", {"median": 1.8, "ci_lower": 1.7, "ci_upper": 1.9}, 0.4,
                              {"model": 1.0, "table": 0.0, "exact": 0.0},
                              {"features": 500.0, "infer": 90000.0, "traverse": 30000.0}, "4")
        self.assertIn("counted / exact 1.8000 (CI 1.7000 to 1.9000)", line)
        self.assertIn("infer 90.0 us", line)
        self.assertIn("threads 4", line)
        no_ci = C.counted_line("t", {"median": 0.5, "ci_lower": float("nan"), "ci_upper": float("nan")}, None, {}, {}, None)
        self.assertNotIn("CI", no_ci)


class TestLintAndText(unittest.TestCase):
    def test_rule9_lint_is_clean(self):
        files = sorted((IDEA / "scripts").glob("*.py"))
        hard = [v for v in R9.check_files(files) if v.rule not in R9.WARNING_RULES]
        self.assertEqual(hard, [])
        self.assertEqual(R9.decorative_check(files), [])

    def test_stage_list_and_decision(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), train_stage(), export_stage(), calibrate_stage(), "
                      "table_stage(), threads_stage(),", text)
        self.assertIn("time_stage(), verify_stage(), score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)
        self.assertIn("raise Incomplete(f\"pins are empty", text)
        self.assertIn("raise fc.StepFailed(\"pinned files changed", text)
        self.assertIn("PASS UNEARNED", text)
        self.assertNotRegex(text, r"(?m)^import torch")

    def test_tool_has_the_counted_paths(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("--self-check", "CountedNet", "CountedTable", "CullBits", "CullBaseline", "CullLearned", "OrtNet",
                       "_phases_view.csv", "_threads.csv", "_dump_", "steady_clock", "picks_counted", "DrawOrder"):
            self.assertIn(needle, text)
        infer = (IDEA / "cpp" / "src" / "x140_infer.cpp").read_text(encoding="utf-8")
        for needle in ("SetIntraOpNumThreads(threads)", "SetInterOpNumThreads(1)", "ORT_ENABLE_ALL", "allow_spinning",
                       "_mm256_fmadd_ps", "CpuHasAvx2Fma"):
            self.assertIn(needle, infer)

    def test_cmake_reuses_idea_106_by_path_and_links_ort(self):
        text = CMAKE.read_text(encoding="utf-8")
        self.assertIn("playground/106_tiled_light_lists/cpp/src", text)
        self.assertIn("x106_tiles.cpp", text)
        self.assertIn("onnxruntime.lib", text)
        self.assertIn("add_executable(nosp_x140_counted_light_lists", text)
        self.assertNotIn("add_subdirectory", text.split("\n", 12)[-1])

    def test_readme_logs_the_rework(self):
        text = README.read_text(encoding="utf-8")
        self.assertIn("2026-11-16, owner request", text)
        self.assertIn("2026-11-16, owner request", PLAN.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
