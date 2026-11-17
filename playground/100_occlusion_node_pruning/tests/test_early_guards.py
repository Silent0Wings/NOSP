"""
Idea 100: the early_guards stage (cheap untimed guards before the timed draw) and the batched masks stage. Pure tests: no
binary is run, no torch or onnxruntime is imported, the flow module is read as text only; the shared guards are run on
idea-100-shaped data (node_core's tree, walk, choose_tau and removal rows).
Run: python -m pytest -q playground/100_occlusion_node_pruning/tests/test_early_guards.py
"""
from __future__ import annotations

import ast
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import early_guards as EG  # type: ignore # noqa: E402
import node_core as Q  # noqa: E402

RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TEXT = RUN_FLOW.read_text(encoding="utf-8")
CFG = json.loads((IDEA / "configs" / "node_pruning.json").read_text(encoding="utf-8"))


def _function_source(name: str) -> str:
    tree = ast.parse(TEXT)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(TEXT, node) or ""
    raise AssertionError(f"{name} is not defined in run_flow.py")


def _tree() -> Q.Tree:
    """Eight groups on a line, so the walk can drop whole subtrees."""
    centroids = np.array([[float(i), 0.0, 0.0] for i in range(8)])
    return Q.build_tree(centroids, np.arange(1, 9) * 10)


class TestStages(unittest.TestCase):
    def test_early_guards_between_masks_and_draw(self):
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), labels_stage(), train_stage(), "
                      "masks_stage(), early_guards_stage(), draw_stage(), score_stage(), summary_stage()]", TEXT)

    def test_stage_names_unchanged_apart_from_the_new_one(self):
        names = [n for n in ("source", "tool", "tree", "labels", "train", "masks", "early_guards", "draw", "score", "summary")]
        for n in names:
            self.assertIn(f'Stage("{n}", guarded(fn)', TEXT)

    def test_early_stage_blocks_before_timing(self):
        src = _function_source("early_guards_stage")
        self.assertIn('raise Incomplete("BLOCKED (early guards, before any GPU timing): "', src)
        self.assertIn("Z.tier_shortfalls(", src)  # the score stage's guard, run first
        self.assertIn("EG.hole_budget_problem(", src)
        self.assertIn("EG.degenerate_reason(", src)
        self.assertIn("if EARLY_BLOCK_DEGENERATE:", src)
        self.assertNotIn("fc.run(", src)  # no tool, no GPU
        self.assertIn("early_guards.json", src)

    def test_post_timing_guards_kept(self):
        src = _function_source("score_stage")
        self.assertIn("Z.tier_shortfalls(", src)
        self.assertIn('if control["fails"]:', src)
        self.assertIn('raise Incomplete("BLOCKED: "', src)

    def test_degenerate_does_not_block_by_default(self):
        # Blocking on it would change idea 100's gate (its recorded full run has a keep-everything seed, which the
        # worst-seed gate accepts); the switch is an owner decision.
        self.assertIn("EARLY_BLOCK_DEGENERATE = False", TEXT)


class TestMasksStage(unittest.TestCase):
    def test_one_batched_call_and_a_sampled_latency(self):
        src = _function_source("masks_stage")
        self.assertIn("keep = _infer(batch_sess, feats)", src)
        self.assertIn("EG.sample_rows(cap.size, LATENCY_SAMPLE)", src)
        self.assertIn("EG.batch_mismatch(keep, one, sample, BATCH_ATOL)", src)
        self.assertIn("EG.near_threshold_views(keep, tau, TIE_EPS)", src)
        self.assertIn("EG.ort_threads_from_env()", src)
        self.assertNotIn("for i in range(cap.size)", src)  # no per-view loop over every view
        for key in ('"inference_us_median"', '"inference_us_p50"', '"inference_us_p95"', '"inference_threads": 1',
                    '"batch_threads"', '"inference_sample_views"', '"views_recomputed_near_tau"'):
            self.assertIn(key, src)

    def test_constants(self):
        tree = ast.parse(TEXT)
        values = {t.id: ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                  for t in n.targets if isinstance(t, ast.Name) and t.id in ("LATENCY_SAMPLE", "LATENCY_WARMUP",
                                                                            "BATCH_ATOL", "TIE_EPS")}
        self.assertEqual(values["LATENCY_SAMPLE"], 32)
        self.assertGreaterEqual(values["LATENCY_WARMUP"], 1)
        self.assertGreaterEqual(values["TIE_EPS"], values["BATCH_ATOL"])  # a non-near view walks the same either way

    def test_session_checks_the_provider(self):
        src = _function_source("_session")
        self.assertIn('sess.get_providers() != ["CPUExecutionProvider"]', src)
        self.assertIn("options.intra_op_num_threads = int(threads)", src)

    def test_run_flow_pin_is_empty_or_current(self):
        want = CFG["pins"]["playground/100_occlusion_node_pruning/scripts/run_flow.py"]
        if want:
            import hashlib
            self.assertEqual(hashlib.sha256(RUN_FLOW.read_bytes()).hexdigest(), want)


class TestGuardsOnIdea100Data(unittest.TestCase):
    def setUp(self):
        self.tree = _tree()
        self.removable = np.array([True] * 6 + [False, True])

    def _probs(self, views: int) -> np.ndarray:
        n = self.tree.left.shape[0]
        k = np.arange(views * n, dtype=np.float64).reshape(views, n)
        return ((np.sin(k * 0.731) + 1.0) / 2.0).astype(np.float32)  # varied, deterministic

    def test_calibration_holes_within_budget_at_choose_tau(self):
        probs = self._probs(40)
        vis = self._probs(40)[:, -8:] > 0.3  # a deterministic visible pattern over the 8 groups
        budget = 0.05
        tau = Q.choose_tau(probs, vis, self.tree, budget, self.removable)
        kept, _ = Q.walk_batch(probs, tau, self.tree)
        v = vis & self.removable[None, :]
        pooled, _ = EG.hole_shares(v, kept | ~self.removable[None, :])
        self.assertEqual(EG.hole_budget_problem(pooled, budget), "")

    def test_viewmask_round_trip_and_degenerate(self):
        with tempfile.TemporaryDirectory() as d:
            n = self.tree.left.shape[0]
            # keep everything: tau 0
            kept_all, _ = Q.walk_batch(np.full((6, n), 0.5), 0.0, self.tree)
            path = Q.viewmask_rows(Path(d) / "all.bin", kept_all, self.removable)
            drawn = ~np.fromfile(path, np.uint8).reshape(6, 8).astype(bool)
            self.assertIn("keeps or drops everything", EG.degenerate_reason(drawn, self.removable))
            # keep nothing removable: the complement of the removable groups
            kept_none, _ = Q.walk_batch(np.full((6, n), 0.5), 0.9, self.tree)
            path = Q.viewmask_rows(Path(d) / "none.bin", kept_none, self.removable)
            drawn = ~np.fromfile(path, np.uint8).reshape(6, 8).astype(bool)
            self.assertIn("complement", EG.degenerate_reason(drawn, self.removable))
            # a varied network
            probs = self._probs(30)
            kept, _ = Q.walk_batch(probs, 0.3, self.tree)
            path = Q.viewmask_rows(Path(d) / "varied.bin", kept, self.removable)
            drawn = ~np.fromfile(path, np.uint8).reshape(30, 8).astype(bool)
            self.assertTrue(np.array_equal(drawn, kept | ~self.removable[None, :]))
            self.assertLessEqual(EG.top_mask_share(drawn), 1.0)

    def test_near_tau_views_make_the_walk_exact(self):
        # A batched row 1 ulp off at tau changes the walk only on a near-tau view, which the stage recomputes per view.
        probs = self._probs(12)
        tau = float(probs[3, 0])
        off = probs.copy()
        off[3, 0] = np.nextafter(off[3, 0], np.float32(-1.0))
        near = EG.near_threshold_views(off, tau, 1e-5)
        self.assertTrue(near[3])
        fixed = off.copy()
        fixed[near] = probs[near]
        self.assertTrue(np.array_equal(Q.walk_batch(fixed, tau, self.tree)[0], Q.walk_batch(probs, tau, self.tree)[0]))


if __name__ == "__main__":
    unittest.main()
