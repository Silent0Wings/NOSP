"""
Unit tests for playground idea 30 (knn-active-labelling) scripts.

Covers brute-force kNN (naive parity, ties, argpartition parity), the vote tie rule,
the flat / retention / serving rules (including the float32 threshold boundary and
the flat invalid-plane rule), the a_outcome score order, reveal honesty of the
acquisition arms, budget accounting, determinism, the condensing invariant (both
shuffle orders), serve_fraction on a hand example, id-file I/O, load_pool on a real
written .nospds, and the pool subset / master-id round trip.
Fixtures are small and built in-test with deterministic formulas.
"""

from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[2] / "playground" / "30_knn_active_labelling" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import active_common as ac  # noqa: E402
import acquire  # noqa: E402
import condense  # noqa: E402

CAND = ac.CANDIDATES


def _fixture(n=60):
    """60 poses on 2 shells (30 each) with deterministic directions, radii and costs."""
    i = np.arange(n)
    shell = (i // 30).astype(np.int64)
    local = i % 30
    golden = math.pi * (3.0 - math.sqrt(5.0))
    z = 1.0 - 2.0 * (local + 0.5) / 30.0
    r = np.sqrt(1.0 - z * z)
    phi = local * golden
    dirs = np.column_stack([r * np.cos(phi), r * np.sin(phi), z])
    radial = np.where(shell == 0, -0.7, 0.4) + 0.01 * (i % 5)
    x = np.column_stack([dirs, radial])
    j = np.arange(CAND)
    costs = 1.0 + 0.5 * (((i[:, None] * 7 + j[None, :] * 13) % 11) / 11.0)
    # Every 5th pose is flat (headroom 0.001 on sah ~ 1.5); the rest are non-flat (headroom 0.5).
    sah = costs.min(axis=1) + np.where(i % 5 == 0, 0.001, 0.5)
    return x, costs, sah, shell


def _pool(n=60):
    x, costs, sah, shell = _fixture(n)
    return ac.Pool.from_arrays(x, costs, sah, shell=shell, path="fixture")


def _naive_knn(xq, xref, k, exclude_self):
    kk = min(k, len(xref) - (1 if exclude_self else 0))
    idx, dist = [], []
    for i, q in enumerate(xq):
        cand = []
        for j, r in enumerate(xref):
            if exclude_self and i == j:
                continue
            d = math.sqrt(sum((float(a) - float(b)) ** 2 for a, b in zip(q, r)))
            cand.append((d, j))
        cand.sort()
        idx.append([j for _, j in cand[:kk]])
        dist.append([d for d, _ in cand[:kk]])
    return np.asarray(idx, dtype=np.int64), np.asarray(dist, dtype=np.float64)


class _Raiser:
    """Stands in for Pool.costs: any access fails the test."""

    def _boom(self, *args, **kwargs):
        raise AssertionError("acquisition read the unlabelled cost vectors")

    __getitem__ = _boom
    __array__ = _boom
    __iter__ = _boom
    __len__ = _boom


class _Recording(ac.LabelOracle):
    """LabelOracle that also logs every reveal request."""

    def __init__(self, pool, budget):
        super().__init__(pool, budget)
        self.requested = []

    def reveal(self, i):
        self.requested.append(int(i))
        return super().reveal(i)


class KnnTests(unittest.TestCase):
    def test_knn_matches_naive_double_loop_with_ties(self):
        xs = np.array([[a % 3, (a // 3) % 3, 0.0, 0.0] for a in range(20)])
        q = np.array([[1.0, 1.0, 0.0, 0.0], [0.5, 0.5, 0.0, 0.0], [2.0, 0.0, 0.0, 0.0]])
        idx, dist = ac.knn(q, xs, 4)
        nidx, ndist = _naive_knn(q, xs, 4, exclude_self=False)
        np.testing.assert_array_equal(idx, nidx)
        np.testing.assert_allclose(dist, ndist, rtol=0, atol=1e-12)

    def test_knn_exclude_self_drops_diagonal(self):
        xs = np.array([[a % 3, (a // 3) % 3, 0.0, 0.0] for a in range(20)])
        idx, dist = ac.knn(xs, xs, 4, exclude_self=True)
        nidx, ndist = _naive_knn(xs, xs, 4, exclude_self=True)
        self.assertEqual(idx.shape, (20, 4))
        np.testing.assert_array_equal(idx, nidx)
        np.testing.assert_allclose(dist, ndist, rtol=0, atol=1e-12)
        for i in range(20):
            self.assertNotIn(i, idx[i].tolist())

    def test_k_clamped_to_reference_size(self):
        xs = np.array([[0.0, 0, 0, 0], [1.0, 0, 0, 0], [3.0, 0, 0, 0]])
        idx, _ = ac.knn(np.array([[0.0, 0, 0, 0]]), xs, 10)
        self.assertEqual(idx.shape, (1, 3))

    def test_topk_stable_matches_full_stable_argsort(self):
        vals = np.array([[3.0, 1.0, 1.0, 2.0, 1.0, 5.0, 1.0],
                         [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]])
        for k in (1, 2, 3, 6, 7):
            got = ac.topk_stable(vals, k)
            want = np.argsort(vals, axis=1, kind="stable")[:, :k]
            np.testing.assert_array_equal(got, want)


class VoteTests(unittest.TestCase):
    def test_tie_goes_to_plane_with_nearest_first_voter(self):
        # Planes 3 and 5 both have two votes; plane 3's first voter (rank 0) beats 5's (rank 1).
        self.assertEqual(ac.vote(np.array([3, 5, 3, 5]), np.array([0, 1, 2, 3])), 3)

    def test_tie_uses_rank_not_position(self):
        # Same winners, ranks reversed: the entry at position 1 (plane 5) is now nearest.
        self.assertEqual(ac.vote(np.array([3, 5, 3, 5]), np.array([4, 1, 2, 3])), 5)

    def test_majority_wins(self):
        self.assertEqual(ac.vote(np.array([7, 2, 7, 7, 2]), np.arange(5)), 7)

    def test_minus_one_winners_do_not_vote(self):
        self.assertEqual(ac.vote(np.array([-1, -1]), np.array([0, 1])), -1)
        self.assertEqual(ac.vote(np.array([-1, 7, -1]), np.array([0, 1, 2])), 7)
        self.assertEqual(ac.vote(np.array([-1, -1, 4, -1]), np.arange(4)), 4)


class RetentionTests(unittest.TestCase):
    def test_non_flat_rho_hand_values(self):
        row = np.full(CAND, 10.0)
        row[0] = 4.0          # optimum, headroom 6 on sah 10
        row[1] = 5.0
        self.assertAlmostEqual(ac.effective_retention(row, 10.0, 0), 1.0)
        self.assertAlmostEqual(ac.effective_retention(row, 10.0, 1), 5.0 / 6.0, places=12)
        self.assertTrue(ac.serves(row, 10.0, 0))
        self.assertFalse(ac.serves(row, 10.0, 1))  # 0.833 < 0.97

    def test_held_plus_inf_gives_minus_inf(self):
        row = np.full(CAND, 10.0)
        row[0] = 4.0
        row[2] = np.inf
        self.assertEqual(ac.effective_retention(row, 10.0, 2), -np.inf)
        self.assertFalse(ac.serves(row, 10.0, 2))

    def test_plane_minus_one_non_flat_is_minus_inf(self):
        row = np.full(CAND, 10.0)
        row[0] = 4.0
        self.assertEqual(ac.effective_retention(row, 10.0, -1), -np.inf)

    def test_plane_minus_one_flat_is_zero_cpp_parity(self):
        # EffectiveRetention: cHeld = +inf at a flat pose fails the flat pass -> 0.0.
        flat = np.full(CAND, 10.0)
        flat[0] = 9.99
        self.assertEqual(ac.effective_retention(flat, 10.0, -1), 0.0)
        self.assertFalse(ac.serves(flat, 10.0, -1))

    def test_flat_pass_and_fail(self):
        row = np.full(CAND, 10.0)
        row[0] = 9.99         # headroom 0.01 on sah 10: 0.001 < EPS_FLAT, so flat
        row[2] = 10.5         # 10.5 > 9.99 * 1.005 = 10.03995: fails
        self.assertTrue(bool(ac.is_flat(row, 10.0)))
        self.assertEqual(ac.effective_retention(row, 10.0, 1), 1.0)   # 10.0 passes
        self.assertEqual(ac.effective_retention(row, 10.0, 2), 0.0)   # 10.5 fails
        self.assertTrue(ac.serves(row, 10.0, 1))
        self.assertFalse(ac.serves(row, 10.0, 2))

    def test_flat_boundary_float32_eps(self):
        # Held exactly at c_opt * (1 + EPS_FLAT32) passes (<=); a hair above fails.
        edge = 9.99 * (1.0 + ac.EPS_FLAT32)
        row = np.full(CAND, 10.0)
        row[0] = 9.99
        row[1] = edge
        row[2] = edge * (1.0 + 1e-9)
        self.assertEqual(ac.effective_retention(row, 10.0, 1), 1.0)
        self.assertEqual(ac.effective_retention(row, 10.0, 2), 0.0)

    def test_threshold_boundary_float32_parity(self):
        # rho = 0.97 - 1e-9 is below 0.97 in float64 but rounds to float32(0.97) like the C++
        # verdict (rho cast to float before `rho >= 0.97f`), so it serves.
        rho_target = 0.97 - 1e-9
        row = np.full(CAND, 10.0)
        row[0] = 0.0                                  # optimum 0, sah 10: headroom 10
        row[1] = 10.0 - rho_target * 10.0             # held: rho = (10 - held) / 10
        rho = ac.effective_retention(row, 10.0, 1)
        self.assertLess(rho, 0.97)
        self.assertTrue(ac.serves(row, 10.0, 1))
        row[1] = 10.0 - 0.96 * 10.0                   # clearly below: not served
        self.assertFalse(ac.serves(row, 10.0, 1))

    def test_retention_matrix_shape_and_values(self):
        row = np.full(CAND, 10.0)
        row[0] = 4.0
        row[1] = 5.0
        m = ac.retention_matrix(np.vstack([row, row]), [10.0, 10.0], [0, 1, -1])
        self.assertEqual(m.shape, (2, 3))
        np.testing.assert_allclose(m[0], [1.0, 5.0 / 6.0, -np.inf])


class OutcomeScoreTests(unittest.TestCase):
    def test_score_order_neg_inf_gt_neg_rho_gt_flat_fail_gt_rho(self):
        worst = np.array([-np.inf,   # a neighbour's winner rejected outright
                          -0.5,      # finite negative rho
                          0.0,       # flat-fail (effective retention 0.0)
                          0.5])      # rho in [0, 1)
        s = acquire._outcome_score(worst)
        self.assertEqual(s[0], 2.0)
        self.assertGreater(s[0], s[1])
        self.assertGreater(s[1], s[2])
        self.assertGreater(s[2], s[3])
        self.assertLessEqual(s[3], 1.0)
        self.assertGreaterEqual(s[1], 1.0)


class LoadPoolTests(unittest.TestCase):
    def test_load_pool_reads_written_nospds_with_two_shells(self):
        try:
            import nosp_schema as ns
        except ImportError as exc:  # tools/training not importable here
            self.skipTest(f"nosp_schema unavailable: {exc}")
        n = 6
        pos = np.array([[0.5, 0, 0], [0, 0.5, 0], [0, 0, 0.5],
                        [2.0, 0, 0], [0, 2.0, 0], [0, 0, 2.0]])
        i = np.arange(n)
        j = np.arange(CAND)
        costs = (1.0 + 0.5 * (((i[:, None] * 7 + j[None, :] * 13) % 11) / 11.0)).astype(np.float32)
        sah = (costs.min(axis=1) + 0.5).astype(np.float32)
        recs = np.zeros(n, dtype=ns.DATASET_RECORD_DTYPE)
        recs["pose"]["posX"] = pos[:, 0]
        recs["pose"]["posY"] = pos[:, 1]
        recs["pose"]["posZ"] = pos[:, 2]
        recs["pose"]["viewpointId"] = i
        recs["costVector"] = costs
        recs["sahCost"] = sah
        recs["bestCost"] = costs.min(axis=1)
        crc = zlib.crc32(recs.tobytes()) & 0xFFFFFFFF
        keys = ns.PROVENANCE_KEYS_BY_VERSION[ns.PROVENANCE_FORMAT_VERSION]
        prov = {key: 0 for key in keys}   # loader checks presence; unused keys are placeholders
        prov.update({
            "format": ns.PROVENANCE_FORMAT,
            "format_version": ns.PROVENANCE_FORMAT_VERSION,
            "complete": True,
            "payload_crc32": f"{crc:08x}",
            "record_count": n,
            "aabb_min_x": -1.0, "aabb_min_y": -1.0, "aabb_min_z": -1.0,
            "aabb_max_x": 1.0, "aabb_max_y": 1.0, "aabb_max_z": 1.0,
            "radius_mode": "scales",
            "radius_scales_csv": "0.5,2.0",
        })
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tiny.nospds"
            ns.write_nosp_dataset(path, recs)
            ns.provenance_path(path).write_text(json.dumps(prov), encoding="utf-8")
            pool = ac.load_pool(path)
        self.assertEqual(len(pool), n)
        np.testing.assert_array_equal(pool.ids, i)
        self.assertEqual(pool.x.shape, (n, 4))
        self.assertEqual(pool.n_shells, 2)
        self.assertEqual(pool.expected_shells, 2)
        self.assertEqual(len(set(pool.shell[:3].tolist())), 1)
        self.assertEqual(len(set(pool.shell[3:].tolist())), 1)
        self.assertNotEqual(pool.shell[0], pool.shell[3])
        np.testing.assert_allclose(pool.x[0, :3], [1.0, 0.0, 0.0], atol=1e-6)
        self.assertAlmostEqual(pool.x[0, 3], math.log(0.5 / math.sqrt(3.0)), places=5)
        np.testing.assert_allclose(pool.costs, costs.astype(np.float64), rtol=1e-6)


class RevealHonestyTests(unittest.TestCase):
    def test_each_arm_reveals_exactly_its_labelled_ids(self):
        pool = _pool()
        blind = ac.Pool(ids=pool.ids, x=pool.x, costs=_Raiser(), sah=pool.sah, shell=pool.shell)
        budgets = [6, 12]
        for score in ("dist", "vote", "outcome"):
            oracle = _Recording(pool, 12)
            snaps = acquire.acquire_greedy(blind.x, blind.shell, oracle, score, budgets, k=5)
            final = set(int(i) for i in snaps[12])
            self.assertEqual(oracle.revealed, final, score)
            self.assertEqual(set(oracle.requested), final, score)
            np.testing.assert_array_equal(snaps[6], snaps[12][:6])

        oracle = _Recording(pool, 12)
        ids = acquire.acquire_random(blind.x, blind.shell, oracle, 3, 12)
        self.assertEqual(oracle.revealed, set(int(i) for i in ids))

        oracle = _Recording(pool, 12)
        ids = acquire.acquire_fibonacci_uniform(blind.x, blind.shell, oracle, 12)
        self.assertEqual(oracle.revealed, set(int(i) for i in ids))


class SubsetTests(unittest.TestCase):
    def test_subset_keeps_master_ids_and_acquisition_stays_inside(self):
        pool = _pool()
        master = list(range(0, 60, 3))            # 20 master ids on both shells
        sub = pool.subset(master)
        self.assertEqual(len(sub), 20)
        np.testing.assert_array_equal(sub.ids, master)
        np.testing.assert_allclose(sub.x, pool.x[master])
        self.assertEqual(sub.n_shells, 2)
        oracle = _Recording(sub, 6)
        snaps = acquire.acquire_greedy(sub.x, sub.shell, oracle, "outcome", [4, 6], k=3)
        self.assertTrue(set(oracle.revealed) <= set(range(len(sub))))
        written = sub.ids[snaps[6]]               # what acquire.py writes: master ids
        self.assertTrue(set(written.tolist()) <= set(master))

    def test_subset_rejects_absent_and_duplicate_ids(self):
        pool = _pool()
        sub = pool.subset([0, 3, 6])
        with self.assertRaises(ValueError):
            sub.rows_of([1])                      # master id 1 is not in the subset
        with self.assertRaises(ValueError):
            pool.subset([3, 3])
        with self.assertRaises(ValueError):
            pool.subset([60])                     # out of range


class CondenseTests(unittest.TestCase):
    def test_hart_output_serves_every_servable_pose_and_reduction_keeps_invariant(self):
        pool = _pool()
        k = 3
        servable = condense.servable_ids(pool.x, pool.costs, pool.sah, k)
        self.assertGreater(servable.shape[0], 0)
        problem = condense._Problem(pool.x, pool.costs, pool.sah, k)
        for seed in (5, 6):
            order = ac.split_random_order(len(pool), seed)
            kept = condense.hart_cnn(pool.x, pool.costs, pool.sah, order, k)
            kept_p = condense.hart_cnn(pool.x, pool.costs, pool.sah, order, k, problem=problem)
            np.testing.assert_array_equal(kept, kept_p)
            self.assertTrue(condense.served_by(pool.x, pool.costs, pool.sah, kept, k, servable).all())

            checks = []

            def on_removal(s_now):
                checks.append(int(s_now.shape[0]))
                ok = condense.served_by(pool.x, pool.costs, pool.sah, s_now, k, servable)
                if not ok.all():
                    raise AssertionError("servable pose lost after a removal")

            rnn = condense.reduced_nn(pool.x, pool.costs, pool.sah, kept, servable, k,
                                      on_removal=on_removal, order=order, problem=problem)
            self.assertTrue(condense.served_by(pool.x, pool.costs, pool.sah, rnn, k, servable).all())
            self.assertLessEqual(rnn.shape[0], kept.shape[0])
            self.assertEqual(len(checks), kept.shape[0] - rnn.shape[0])

    def test_reduction_invariant_holds_for_reversed_shuffle_order(self):
        pool = _pool()
        k = 3
        servable = condense.servable_ids(pool.x, pool.costs, pool.sah, k)
        order = ac.split_random_order(len(pool), 9)
        kept = condense.hart_cnn(pool.x, pool.costs, pool.sah, order, k)
        rnn = condense.reduced_nn(pool.x, pool.costs, pool.sah, kept, servable, k,
                                  order=order[::-1])
        self.assertTrue(condense.served_by(pool.x, pool.costs, pool.sah, rnn, k, servable).all())


class ServeFractionTests(unittest.TestCase):
    def test_three_pose_hand_example(self):
        labelled_x = np.array([[0.0, 0, 0, 0], [10.0, 0, 0, 0]])
        labelled_w = np.array([0, 1])
        t0 = np.full(CAND, 10.0)
        t0[0] = 4.0                     # non-flat, own winner 0
        t1 = np.full(CAND, 10.0)
        t1[2] = 4.0                     # non-flat, own winner 2: plane 1 keeps rho 0
        t2 = np.full(CAND, 10.0)
        t2[0] = 9.99                    # flat: plane 0 passes
        test = ac.Pool.from_arrays(
            x=np.array([[1.0, 0, 0, 0], [9.0, 0, 0, 0], [0.5, 0, 0, 0]]),
            costs=np.vstack([t0, t1, t2]), sah=[10.0, 10.0, 10.0])
        res = ac.serve_fraction(test, labelled_x, labelled_w, k=1)
        self.assertEqual(res["n"], 3)
        self.assertEqual(res["n_nonflat"], 2)
        self.assertAlmostEqual(res["all"], 2.0 / 3.0)
        self.assertAlmostEqual(res["nonflat"], 0.5)

    def test_nonflat_is_nan_when_no_nonflat_test_pose(self):
        labelled_x = np.array([[0.0, 0, 0, 0]])
        flat = np.full(CAND, 10.0)
        flat[0] = 9.99
        test = ac.Pool.from_arrays(x=np.array([[0.2, 0, 0, 0]]), costs=flat[None, :], sah=[10.0])
        res = ac.serve_fraction(test, labelled_x, np.array([0]), k=1)
        self.assertEqual(res["n_nonflat"], 0)
        self.assertTrue(math.isnan(res["nonflat"]))
        self.assertAlmostEqual(res["all"], 1.0)


class IdsIoTests(unittest.TestCase):
    def test_write_then_read_round_trip_with_comments_and_blanks(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ids.txt"
            ac.write_ids(path, np.array([5, 0, 17]), "arm=knn-outcome\nbudget_pct=30\nseed=1")
            np.testing.assert_array_equal(ac.read_ids(path), [5, 0, 17])
            text = path.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("# arm=knn-outcome\n"))
            path.write_text("# head\n\n9\n   \n# middle\n2\n\n", encoding="utf-8")
            np.testing.assert_array_equal(ac.read_ids(path), [9, 2])


class ShellTests(unittest.TestCase):
    def test_shell_groups_merge_within_relative_tolerance(self):
        radii = [1.0, 1.0 + 1e-5, 2.0, 2.0 * (1.0 + 5e-4), 4.0]
        np.testing.assert_array_equal(ac.shell_groups(radii), [0, 0, 1, 1, 2])


if __name__ == "__main__":
    unittest.main()
