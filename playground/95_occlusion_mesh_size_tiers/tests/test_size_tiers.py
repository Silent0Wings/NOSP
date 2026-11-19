"""
Idea 95: the gate, the tiers, the member lists, the grid, the merger, the config and the stage list. No binaries are run and
no run output is read; the flow module is read as text, the merger gets two tiny .obj files in a temporary folder.
Run: python -m unittest discover playground/95_occlusion_mesh_size_tiers/tests
"""
from __future__ import annotations

import ast
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import mesh_merge as MM  # noqa: E402
import size_core as Z  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_occlusion_mesh_size_tiers.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
MESH_SOURCE = IDEA / "scripts" / "mesh_source.py"
CFG = json.loads((IDEA / "configs" / "size_tiers.json").read_text(encoding="utf-8"))
CFG79 = json.loads((IDEA.parent / "79_view_culled_imposter_buckets" / "configs" / "buckets.json").read_text(encoding="utf-8"))
CFG92 = json.loads((IDEA.parent / "92_gpu_draw_batched" / "configs" / "batched.json").read_text(encoding="utf-8"))


def _members(n: int = 32, seed: int = 4):
    """Synthetic members shaped like idea 89's: 379 to 86k triangles, each at least half closed (gated)."""
    rng = np.random.default_rng(seed)
    tri = rng.integers(379, 86_000, n)
    return {f"m{i:02d}": (int(t), int(t * rng.uniform(0.5, 1.0))) for i, t in enumerate(tri)}


def _boxes_apart(lo: np.ndarray, hi: np.ndarray, gap: float) -> bool:
    for i in range(len(lo)):
        for j in range(i + 1, len(lo)):
            apart = (lo[j] - hi[i] >= gap - 1e-12) | (lo[i] - hi[j] >= gap - 1e-12)
            if not apart.any():
                return False
    return True


class GateTest(unittest.TestCase):
    def test_gate_text_is_the_plans_sentence(self):
        if not PLAN.is_file():
            self.skipTest("plan file not in this checkout")
        self.assertIn(Z.GATE, PLAN.read_text(encoding="utf-8").splitlines())

    def test_gate_spec_is_one_row_per_tier(self):
        s = Z.GATE_SPEC
        self.assertEqual((s.quantifier, s.unit, s.min_units, s.model_scored), ("every", "tier", 3, True))
        self.assertEqual([(c.metric, c.op, c.threshold) for c in s.criteria],
                         [("median_ratio_vs_backface", "<", 1.0), ("ci_upper_vs_backface", "<", 1.0)])
        self.assertEqual(spec_consistency_errors(s.to_dict(), Z.GATE), [])

    def test_gate_spec_verdicts(self):
        good = [{"unit": t.name, "median_ratio_vs_backface": 0.98, "ci_upper_vs_backface": 0.99} for t in Z.TIERS]
        self.assertEqual(Z.GATE_SPEC.evaluate(good, expected=3).verdict, "PASS")
        self.assertEqual(Z.GATE_SPEC.evaluate(good[:2], expected=3).verdict, "FAIL")
        bad = [dict(good[0]), *good[1:]]
        bad[0]["ci_upper_vs_backface"] = 1.0
        self.assertEqual(Z.GATE_SPEC.evaluate(bad, expected=3).verdict, "FAIL")


class TierTest(unittest.TestCase):
    def test_tiers_are_the_plans(self):
        self.assertEqual([tuple(t) for t in Z.TIERS], [("T100k", 80_000, 150_000), ("T250k", 200_000, 300_000),
                                                       ("T500k", 400_000, 600_000)])
        self.assertEqual(Z.MESHES_PER_TIER, 3)

    def test_tier_of_edges(self):
        self.assertEqual(Z.tier_of(80_000), "T100k")
        self.assertEqual(Z.tier_of(150_000), "T100k")
        self.assertIsNone(Z.tier_of(150_001))
        self.assertEqual(Z.tier_of(250_000), "T250k")
        self.assertEqual(Z.tier_of(600_000), "T500k")
        self.assertIsNone(Z.tier_of(79_999))
        self.assertIsNone(Z.tier_of(700_000))

    def test_group_names(self):
        self.assertEqual(Z.group_names()[:3], ["T100k_1", "T100k_2", "T100k_3"])
        self.assertEqual(len(Z.group_names()), 9)
        self.assertEqual(Z.group_names(quick=True), [Z.QUICK_NAME])

    def test_tier_shortfalls(self):
        tiers = {f"{t.name}_{k}": t.name for t in Z.TIERS for k in (1, 2, 3)}
        self.assertEqual(Z.tier_shortfalls(tiers, list(tiers)), [])
        short = Z.tier_shortfalls(tiers, [m for m in tiers if m != "T250k_2"])
        self.assertEqual(len(short), 1)
        self.assertTrue(short[0].startswith("T250k: 2 of 3"))


class DrawGroupsTest(unittest.TestCase):
    def test_deterministic_inside_tiers_and_closed(self):
        members = _members()
        a = Z.draw_groups(members, seed=20261246)
        b = Z.draw_groups(dict(reversed(list(members.items()))), seed=20261246)
        self.assertEqual(a, b)
        self.assertEqual(sorted(a), sorted(Z.group_names() + Z.group_names(quick=True)))
        for tier in Z.TIERS:
            lists = set()
            for k in (1, 2, 3):
                g = a[f"{tier.name}_{k}"]
                self.assertEqual(g["tier"], tier.name)
                self.assertEqual(g["triangles"], sum(members[m][0] for m in g["members"]))
                self.assertTrue(tier.lo <= g["triangles"] <= tier.hi)
                self.assertEqual(Z.tier_of(g["triangles"]), tier.name)
                self.assertGreaterEqual(g["closed_triangles"] / g["triangles"], 0.5)
                lists.add(tuple(sorted(g["members"])))
            self.assertEqual(len(lists), 3)  # three different member lists per tier

    def test_quick_pair_is_the_two_smallest(self):
        members = _members()
        q = Z.draw_groups(members)[Z.QUICK_NAME]
        smallest = sorted(members, key=lambda m: (members[m][0], m))[:2]
        self.assertEqual((q["tier"], q["members"]), (Z.QUICK_TIER, smallest))

    def test_seed_changes_the_lists(self):
        members = _members()
        self.assertNotEqual(Z.draw_groups(members, seed=1)["T500k_1"], Z.draw_groups(members, seed=2)["T500k_1"])

    def test_open_members_find_no_list(self):
        with self.assertRaises(ValueError):
            Z.draw_groups({m: (t, 0) for m, (t, _) in _members().items()})
        with self.assertRaises(ValueError):
            Z.draw_groups({"a": (10, 11), "b": (10, 5)})


class GridTest(unittest.TestCase):
    def test_no_two_boxes_overlap(self):
        rng = np.random.default_rng(3)
        for n in (1, 2, 5, 17, 40):
            ext = rng.uniform(0.05, 1.0, (n, 3))
            ext[:, int(rng.integers(3))] = 1.0
            lo = Z.grid_offsets(ext, 0.10)
            self.assertEqual(lo.shape, (n, 3))
            self.assertTrue(_boxes_apart(lo, lo + ext, 0.10 * float(ext.max())))
            self.assertTrue((lo[:, 1] == 0.0).all())

    def test_bad_extents(self):
        for bad in (np.zeros((2, 3)), np.ones((2, 2)), -np.ones((1, 3))):
            with self.assertRaises(ValueError):
                Z.grid_offsets(bad)
        with self.assertRaises(ValueError):
            Z.grid_offsets(np.ones((2, 3)), gap=0.0)


# A unit cube as 6 quads, with texture and normal indices and lines the merger ignores; and a tetrahedron with
# negative (relative) indices, scaled up and moved away from the origin.
CUBE = ("mtllib x.mtl\no cube\n" + "".join(f"v {x} {y} {z}\n" for x in (0, 1) for y in (0, 1) for z in (0, 1))
        + "vt 0 0\nvn 0 0 1\nusemtl m\ns off\n"
        + "f 1/1/1 2/1/1 4/1/1 3/1/1\nf 5//1 7//1 8//1 6//1\nf 1 5 6 2\nf 3 4 8 7\nf 1 3 7 5\nf 2 6 8 4\n")
TETRA = ("v 10 10 10\nv 14 10 10\nv 10 13 10\nv 10 10 12\nv 99 99 99\n"
         "f -5 -3 -4\nf -5 -4 -2\nf -5 -2 -3\nf -4 -3 -2\n")


class MergeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "cube.obj").write_bytes(CUBE.encode("utf-8"))
        (self.dir / "tetra.obj").write_bytes(TETRA.encode("utf-8"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_read_obj_fans_polygons_and_reads_negative_indices(self):
        v, f = MM.read_obj(self.dir / "cube.obj")
        self.assertEqual((v.shape, f.shape), ((8, 3), (12, 3)))
        v, f = MM.read_obj(self.dir / "tetra.obj")
        self.assertEqual(f.tolist()[0], [0, 2, 1])
        bad = self.dir / "bad.obj"
        bad.write_bytes(b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 0 1 2\n")
        with self.assertRaises(ValueError):
            MM.read_obj(bad)
        bad.write_bytes(b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 -4\n")
        with self.assertRaises(ValueError):
            MM.read_obj(bad)

    def test_merge_writes_unit_members_apart_with_positive_indices(self):
        out = self.dir / "merged" / "m.obj"
        made = MM.merge_obj([self.dir / "cube.obj", self.dir / "tetra.obj", self.dir / "cube.obj"], out, gap=0.10)
        data = out.read_bytes()
        self.assertEqual(made["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual((made["triangles"], made["member_triangles"]), (28, [12, 4, 12]))
        self.assertEqual(made["vertices"], 8 + 4 + 8)  # the tetrahedron's unused vertex is dropped
        lines = data.decode("utf-8").splitlines()
        self.assertNotIn(b"\r", data)
        body = [ln for ln in lines if not ln.startswith("#")]
        self.assertTrue(all(ln.startswith(("v ", "f ")) for ln in body))
        faces = [[int(t) for t in ln.split()[1:]] for ln in body if ln.startswith("f ")]
        self.assertTrue(all(len(f) == 3 and 1 <= min(f) and max(f) <= made["vertices"] for f in faces))
        v, f = MM.read_obj(out)
        self.assertEqual(f.shape, (28, 3))
        # Per member: its own vertex range, a largest box side of 1, and boxes at least the gap apart.
        spans = [(0, 8), (8, 12), (12, 20)]
        lo = np.stack([v[a:b].min(axis=0) for a, b in spans])
        hi = np.stack([v[a:b].max(axis=0) for a, b in spans])
        np.testing.assert_allclose((hi - lo).max(axis=1), 1.0, rtol=1e-7)
        self.assertTrue(_boxes_apart(lo, hi, 0.10 - 1e-6))
        for (a, b), count in zip(spans, (12, 4, 12)):  # no face reaches into another member's vertices
            self.assertEqual(int(((f >= a).all(axis=1) & (f < b).all(axis=1)).sum()), count)
        # The same members merge to the same bytes.
        again = MM.merge_obj([self.dir / "cube.obj", self.dir / "tetra.obj", self.dir / "cube.obj"], self.dir / "n.obj")
        self.assertEqual(again["sha256"], made["sha256"])


class ConfigTest(unittest.TestCase):
    def test_tiers_and_seeds(self):
        self.assertEqual([tuple(t.values()) for t in CFG["tiers"]], [tuple(t) for t in Z.TIERS])
        self.assertEqual((CFG["merge_seed"], CFG["order_seed"]), (20261246, 20261246))
        self.assertEqual((CFG["meshes_per_tier"], CFG["min_closed_share"], CFG["merge_gap"]), (3, 0.5, 0.1))
        self.assertEqual(CFG["seeds"], CFG79["seeds"])
        self.assertEqual(sorted(CFG["left_out"]), ["crytek_sponza", "rungholt"])

    def test_draw_settings_are_idea92s(self):
        for key in ("tool", "draws", "warmup", "repeats", "quick_repeats", "seeds", "quick_seeds", "directions",
                    "max_group", "margin", "far_shell_indices", "width", "height", "aa_half_width_max", "aa_ratio_max",
                    "renderer_required", "min_free_gb", "allow_battery"):
            self.assertEqual(CFG[key], CFG92[key], key)
        self.assertEqual((CFG["draws"], CFG["renderer_required"]), (512, "RTX 3080"))

    def test_pins_cover_every_reused_flow_and_the_tools(self):
        pins = CFG["pins"]
        for rel in [*CFG["flows"].values(), CFG["tool"], CFG79["tool"], CFG["member_table"],
                    "build-variants/x75/bin/nosp_x75_root_bvh.exe"]:
            self.assertIn(rel, pins)
        for rel, digest in pins.items():
            self.assertTrue(digest == "" or len(digest) == 64, rel)
        self.assertEqual(sorted(CFG["merged_pins"]), sorted(Z.group_names() + Z.group_names(quick=True)))


class FlowTextTest(unittest.TestCase):
    def test_stage_list_and_reuse(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        tree = ast.parse(text)
        order = ["reused(M79.pins_stage())", "reused(M79.tool_stage())", 'reused(F93.tool_stage(), "draw_tool")',
                 "merge_stage()", 'reused(F85.measure_stage(), "costs")', "sources_stage()",
                 "reused(M79.prepare_stage())", "closure_stage()", "reused(M79.labels_stage())", "reused(M79.precheck_stage())",
                 "reused(M79.train_stage())", "reused(M79.measure_stage())", 'reused(M79.score_stage(), "mesh_score")',
                 "mesh_summary_stage()", "inputs_stage()", " check_stage(),", "reused(F92.draw_stage())", " score_stage(),",
                 " summary_stage()]"]
        stages = text[text.index("STAGES = ["):]
        positions = [stages.index(s) for s in order]
        self.assertEqual(positions, sorted(positions))
        self.assertTrue("ctx.decide_gate(" in text and "ctx.decide(" not in text.replace("ctx.decide_gate(", ""))
        for line in ("M79.BAR = MS", "M79.PANEL = PANEL", "M79.CFG = CFG79", "M79.IDEA = IDEA",
                     "F92.CFG, F92.TOOL, F92.MS, F92.PANEL = CFG, TOOL, MS, PANEL", "F93.CFG, F93.TOOL = CFG, TOOL",
                     "F92.IDEA79_ROOT = ctx.root"):
            self.assertIn(line, text)
        self.assertNotIn("build_tool.bat", text)
        names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        self.assertTrue({"bind", "reused", "merge_stage", "sources_stage", "inputs_stage", "check_stage", "score_stage",
                         "summary_stage", "mesh_summary_stage"} <= names)

    def test_mesh_source_has_the_interface_idea79_and_idea92_read(self):
        tree = ast.parse(MESH_SOURCE.read_text(encoding="utf-8"))
        names = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        names |= {t.id for n in ast.walk(tree) if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
        names |= {n.target.id for n in ast.walk(tree) if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
        for name in ("MESHES", "MEMBERS", "DIRECTIONS", "SHELLS", "VIEWS", "CANDIDATES", "UNIT_SHELL", "CI_RESAMPLES",
                     "CI_SEED", "CI_LEVEL", "PANEL_DIR", "load_mesh", "panel_on", "bar_row", "interleaved_rows",
                     "sources_dir", "cost_source", "measured_files", "bind"):
            self.assertIn(name, names)


if __name__ == "__main__":
    unittest.main()
