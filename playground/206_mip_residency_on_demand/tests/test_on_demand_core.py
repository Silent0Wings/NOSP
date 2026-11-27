"""
Idea 206: toy tests and text checks only. No flow run, no GPU, no network, no random numbers. Run from the repository root:
    python -m pytest playground/206_mip_residency_on_demand/tests -q
Idea 195's lookahead_core is read by path (read only) for the exactness checks.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
sys.dont_write_bytecode = True

import on_demand_core as OD  # noqa: E402

WORD = "a" + "gent"  # the forbidden word, built so that this file never contains it


def load_195():
    path = REPO / "playground" / "195_mip_residency_lookahead" / "scripts" / "lookahead_core.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("idea195_core_for_test206", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["idea195_core_for_test206"] = module
    spec.loader.exec_module(module)
    return module


def turning_path(steps, step_deg, dist=0.0):
    """Forwards that turn by step_deg per view about the y axis; positions move by dist along x per view."""
    ang = np.radians(np.arange(steps) * step_deg)
    fwd = np.stack([np.sin(ang), np.zeros(steps), np.cos(ang)], axis=1)
    pos = np.zeros((steps, 3))
    pos[:, 0] = dist * np.arange(steps)
    return pos, fwd


def toy_scores(V=9, T=2, M=3):
    """Deterministic toy scores (no random numbers)."""
    E = T * M
    S = ((np.arange(V * E, dtype=np.float64) * 0.37) % 1.0).reshape(V, E).astype(np.float32)
    return S, T, M, [4.0, 2.0, 1.0] if M == 3 else [1.0] * M


# -- the trigger: pose v-1, never pose v ---------------------------------------------------------------------------------
def test_still_camera_runs_once():
    V = 6
    pos = np.zeros((V, 3))
    fwd = np.tile(np.array([0.0, 0.0, 1.0]), (V, 1))
    run = OD.run_mask(pos, fwd, 1.0, 0.01, 1)
    assert run.tolist() == [False, True, False, False, False, False]


def test_first_view_runs_and_views_before_it_never_do():
    pos, fwd = turning_path(8, 2.0)
    run = OD.run_mask(pos, fwd, 5.0, 1.0, 2)
    assert not run[:2].any()
    assert run[2]


def test_steady_turn_runs_every_ceil_theta_over_step():
    cases = [(5.0, 2.0, 3), (7.0, 2.0, 4), (9.0, 2.0, 5), (1.5, 2.0, 1)]
    for theta, step, every in cases:
        V = 13
        pos, fwd = turning_path(V, step)
        run = OD.run_mask(pos, fwd, theta, 1e9, 1)   # the distance never triggers
        assert np.flatnonzero(run).tolist() == list(range(1, V, every)), (theta, step)
        assert every == math.ceil(theta / step)


def test_distance_alone_triggers_a_run():
    V = 8
    pos, fwd = turning_path(V, 0.0, dist=0.5)     # no turning; 0.5 per view along x
    run = OD.run_mask(pos, fwd, 90.0, 1.2, 1)
    assert np.flatnonzero(run).tolist() == [1, 4, 7]


def test_trigger_reads_the_previous_pose_not_the_current_one():
    """Poses are constant up to index 4 and turned 90 degrees from index 5 on. The turn is first seen in pose 5, so the
    trigger of view 6 fires (view 6 reads pose 5), not view 5. Without the shift the run would be at view 5."""
    V = 10
    fwd = np.tile(np.array([0.0, 0.0, 1.0]), (V, 1))
    fwd[5:] = np.array([1.0, 0.0, 0.0])
    pos = np.zeros((V, 3))
    run = OD.run_mask(pos, fwd, 45.0, 1e9, 2)
    assert np.flatnonzero(run).tolist() == [2, 6]


def test_theta_zero_and_d_zero_run_every_view():
    pos, fwd = turning_path(7, 3.0, dist=0.1)
    for theta, d in ((0.0, 1e9), (1e9, 0.0), (0.0, 0.0)):
        assert OD.run_mask(pos, fwd, theta, d, 2)[2:].all()


def test_first_below_one_is_refused():
    pos, fwd = turning_path(4, 1.0)
    try:
        OD.run_mask(pos, fwd, 1.0, 1.0, 0)
    except ValueError:
        pass
    else:
        raise AssertionError("first 0 must be refused")


# -- reuse ---------------------------------------------------------------------------------------------------------------
def test_reuse_source():
    assert OD.reuse_source(np.array([True, False, False, True, False])).tolist() == [0, 0, 0, 3, 3]
    assert OD.reuse_source(np.array([False, True, False])).tolist() == [-1, 1, 1]
    assert OD.reuse_source(np.zeros(4, bool)).tolist() == [-1, -1, -1, -1]


def test_reused_rows_take_the_source_view():
    S = np.arange(4 * 3, dtype=np.float32).reshape(4, 3)
    DEC = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0]], bool)
    src = np.array([-1, 0, 0, 2], np.int64)
    S_od, DEC_od = OD.reused_rows(S, DEC, src)
    assert np.array_equal(S_od[1], S[0]) and np.array_equal(S_od[2], S[0]) and np.array_equal(S_od[3], S[2])
    assert not S_od[0].any() and not DEC_od[0].any()
    assert DEC_od[1].tolist() == [True, False, False]
    assert DEC_od[3].tolist() == [False, False, True]


def test_theta_zero_and_d_zero_reproduce_every_view_P_exactly():
    lc = load_195()
    if lc is None:
        return
    S, T, M, cost = toy_scores()
    V = S.shape[0]
    tb = lc.build_tables(T, M, cost)
    budget, first = 6.0, 2
    pos, fwd = turning_path(V, 13.0, dist=0.2)
    DEC = lc.plans_decision(S, tb, budget, first)
    every = lc.plans_hysteresis(DEC, S, tb, budget, first, 2, 2.0)
    for theta, d in ((0.0, 0.0), (0.0, 0.3), (90.0, 0.0)):
        mask = OD.run_mask(pos, fwd, theta, d, first)
        via = OD.plans_reused(lc, S, DEC, OD.reuse_source(mask), tb, budget, first, 2, 2.0)
        assert np.array_equal(via, every), (theta, d)


def test_no_p_arm_is_the_source_decision():
    lc = load_195()
    if lc is None:
        return
    S, T, M, cost = toy_scores()
    V = S.shape[0]
    tb = lc.build_tables(T, M, cost)
    first = 2
    pos, fwd = turning_path(V, 3.0)
    DEC = lc.plans_decision(S, tb, 6.0, first)
    src = OD.reuse_source(OD.run_mask(pos, fwd, 5.0, 1e9, first))
    no_p = OD.plans_reused(lc, S, DEC, src, tb, 6.0, first, None)
    for v in range(first, V):
        assert np.array_equal(no_p[v], DEC[src[v]])


def test_on_demand_P_runs_equals_plain_hysteresis_when_every_view_runs():
    lc = load_195()
    if lc is None:
        return
    S, T, M, cost = toy_scores(V=14)
    V = S.shape[0]
    tb = lc.build_tables(T, M, cost)
    first = 2
    DEC = lc.plans_decision(S, tb, 4.0, first)
    every = np.ones(V, bool)
    plain = lc.plans_hysteresis(DEC, S, tb, 4.0, first, 2, 2.0)
    runs = OD.plans_hysteresis_runs(lc, DEC, S, tb, 4.0, first, 2, 2.0, every)
    assert np.array_equal(runs, plain)


# -- the coverage rule and the two costs -----------------------------------------------------------------------------------
def plan_of(bits):
    return np.array(bits, bool)


def test_plan_needed_rule_on_a_hand_made_case_with_no_change():
    A = plan_of([True, False, False])
    plans = np.tile(A, (5, 1))
    mask = np.array([True, False, False, False, False])
    c = OD.plan_counts(plans, mask, 0, 2)
    # view 0 runs; views 1 and 2 are needed (streak 0 and 1 < P = 2); views 3 and 4 are covered (streak 2 >= 2)
    assert c["plan_needed"] == 3
    assert c["plan_changed"] == 0 and c["violations"] == 0


def test_covered_view_with_a_changed_plan_is_a_violation():
    A = plan_of([True, False, False])
    B = plan_of([False, True, False])
    plans = np.stack([A, A, A, B, B])
    mask = np.array([True, False, False, False, False])
    c = OD.plan_counts(plans, mask, 0, 2)
    assert c["plan_changed"] == 1                      # view 3
    assert c["violations"] == 1 and c["first_violation"] == 3
    assert c["plan_needed"] == 4                       # views 0, 1, 2 and 4 (after the change the streak restarts)


def test_without_hysteresis_every_non_run_view_is_covered():
    A = plan_of([True, False, False])
    c = OD.plan_counts(np.tile(A, (5, 1)), np.array([True, False, False, False, False]), 0, None)
    assert c["plan_needed"] == 1 and c["violations"] == 0
    c2 = OD.plan_counts(np.stack([A, A, plan_of([False, True, False])]), np.array([True, False, False]), 0, None)
    assert c2["violations"] == 1 and c2["first_violation"] == 2


def test_every_view_run_needs_every_view():
    A = plan_of([True, False, False])
    B = plan_of([False, True, False])
    c = OD.plan_counts(np.stack([A, B, A, B]), np.ones(4, bool), 0, 2)
    assert c["plan_needed"] == 4 and c["plan_changed"] == 0 and c["violations"] == 0


def test_decision_cost_arithmetic():
    assert math.isclose(OD.decision_cost(0.5, 10.0, 4.0, 8.0), 1.125)
    assert math.isclose(OD.decision_cost(1.0, 6.0, 21.0, 12.0), 2.25)
    assert math.isclose(OD.decision_cost(0.0, 6.0, 12.0, 12.0), 1.0)
    assert math.isclose(OD.decision_cost(0.25, 8.0, 0.0, 4.0), 0.5)
    try:
        OD.decision_cost(0.5, 1.0, 1.0, 0.0)
    except ValueError:
        pass
    else:
        raise AssertionError("a zero feedback cost must be refused")


def test_decision_cost_when_needed_arithmetic():
    assert math.isclose(OD.decision_cost_when_needed(0.5, 0.25, 10.0, 4.0, 8.0), (5.0 + 1.0) / 8.0)
    # with every view needed, the when-needed cost is the every-view cost
    assert math.isclose(OD.decision_cost_when_needed(0.5, 1.0, 10.0, 4.0, 8.0), OD.decision_cost(0.5, 10.0, 4.0, 8.0))


def test_run_fraction():
    assert OD.run_fraction(np.array([True, True, False, True]), 2) == 0.5
    assert OD.run_fraction(np.zeros(3, bool), 0) == 0.0


# -- subdivision and motion ----------------------------------------------------------------------------------------------
def test_subdivide_endpoints_unit_forwards_and_length():
    pos = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 2.0, 0.0], [3.0, 2.0, 1.0]])
    fwd = np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 1.0], [0.0, 1.0, 0.0], [1.0, 0.0, 0.0]])
    fwd = fwd / np.linalg.norm(fwd, axis=1, keepdims=True)
    P, F = OD.subdivide_path(pos, fwd, 8)
    assert P.shape == (3 * 8 + 1, 3) and F.shape == P.shape
    assert np.allclose(P[0], pos[0]) and np.allclose(P[-1], pos[-1])
    assert np.allclose(F[0], fwd[0]) and np.allclose(F[-1], fwd[-1])
    assert np.allclose(np.linalg.norm(F, axis=1), 1.0)
    for i in range(4):                                   # original view i sits at index i * k
        if i * 8 < P.shape[0]:
            assert np.allclose(P[i * 8], pos[i]) and np.allclose(F[i * 8], fwd[i])
    assert np.allclose(P[4], (pos[0] + pos[1]) / 2.0)   # the middle of the first step


def test_subdivide_k_one_is_the_walk():
    pos, fwd = turning_path(5, 7.0, dist=0.3)
    P, F = OD.subdivide_path(pos, fwd, 1)
    assert np.allclose(P, pos) and np.allclose(F, fwd)


def test_path_motion_medians():
    pos, fwd = turning_path(9, 13.6, dist=0.12)
    m = OD.path_motion(pos, fwd, 2.0)
    assert math.isclose(m["median_turn_deg"], 13.6, rel_tol=1e-9)
    assert math.isclose(m["median_move_pct"], 6.0, rel_tol=1e-9)


# -- text, config and lint -----------------------------------------------------------------------------------------------
def test_config_sanity():
    cfg = json.loads((IDEA / "configs" / "on_demand.json").read_text(encoding="utf-8"))
    for name, rec in cfg["stage_limits"].items():
        if not isinstance(rec, dict):
            continue  # a comment string
        assert float(rec["timeout_s"]) >= 2.0 * float(rec["estimate_s"]), name
    assert len(cfg["grid_coarse"]["theta_deg"]) * len(cfg["grid_coarse"]["d_fraction"]) == 20
    assert len(cfg["grid_slow"]["theta_deg"]) * len(cfg["grid_slow"]["d_fraction"]) == 20
    assert min(cfg["grid_coarse"]["theta_deg"]) >= 20 and max(cfg["grid_coarse"]["theta_deg"]) == 90
    assert cfg["grid_coarse"]["d_fraction"] == [0.10, 0.25, 0.50, 1.00]
    assert cfg["grid_slow"]["theta_deg"] == [1, 2, 4, 8, 16]
    assert cfg["grid_slow"]["d_fraction"] == [0.005, 0.01, 0.02, 0.04]
    assert cfg["paths"]["kinds"] == ["coarse", "slow"]
    assert int(cfg["subdivide_k"]) == 8
    assert all(isinstance(v, str) for v in cfg["pins"].values())
    assert cfg["times_196"].endswith("06_score/breakdown.json")
    assert int(cfg["score_path_seed_base"]) > max(int(hi) for _, hi in cfg["path_seed_ranges_used_before"])
    assert cfg["count_seeds"] == [20280100, 20280200, 20280300]
    assert len(cfg["meshes"]) == 9
    manifest = json.loads((IDEA / cfg["weights_manifest"]).read_text(encoding="utf-8"))["files"]
    assert len(manifest) == len(cfg["meshes"]) * len(cfg["count_seeds"]) * len(cfg["model_seeds"])


def test_declarations_text():
    text = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "for every run" in text
    assert "not a win claim" in text
    assert "PASS means only that the count is valid" in text
    assert 'raise Incomplete("quick run' in text
    assert "ctx" + ".decide(" not in text
    assert "def " + "decide(" not in text
    assert "my addition" in text
    assert "LOWER BOUND" in text
    assert "INCOMPLETE: the coverage rule fails" in text


def test_random_numbers_only_in_split_or_train_functions():
    """Lint rule: random generators may be used only inside functions whose names start with split or train."""
    for path in (IDEA / "scripts" / "run_flow.py", IDEA / "scripts" / "on_demand_core.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        allowed = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(("split", "train")):
                for sub in ast.walk(node):
                    allowed.add(id(sub))
        for node in ast.walk(tree):
            hit = (isinstance(node, ast.Attribute) and node.attr in ("random", "default_rng", "RandomState")) or \
                  (isinstance(node, ast.Name) and node.id in ("random", "default_rng"))
            if hit:
                assert id(node) in allowed, f"{path.name}: random number use outside split/train functions"


def test_no_forbidden_word_in_any_file():
    for path in IDEA.rglob("*"):
        if path.is_file() and path.suffix in (".py", ".md", ".bat", ".json"):
            assert WORD not in path.read_text(encoding="utf-8").lower(), str(path)
