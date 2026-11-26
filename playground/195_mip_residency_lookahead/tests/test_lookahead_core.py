"""
Idea 195: text and arithmetic tests only (toy arrays). No flow run, no GPU, no network. Run from the repository root:
    python -m pytest playground/195_mip_residency_lookahead/tests -q
"""
from __future__ import annotations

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

import lookahead_core as LC  # noqa: E402

WORD = "a" + "gent"  # the forbidden word, built so that this file never contains it


def sequential_greedy(score, budget, tb):
    """The reference: idea 187's loop, one entry at a time."""
    s = np.asarray(score, np.float64)
    order = np.lexsort((tb["tex"], tb["neg_mip"], -s))
    out = np.zeros(s.shape[0], bool)
    used = 0.0
    for i in order:
        if s[i] <= 0.0:
            break
        if used + tb["cost"][i] <= budget:
            out[i] = True
            used += tb["cost"][i]
    return out


def tables(T, M, bytes_per_mip):
    return LC.build_tables(T, M, bytes_per_mip)


def test_threshold_count():
    assert LC.threshold_count(0.5, 4) == 2
    assert LC.threshold_count(0.75, 4) == 3
    assert LC.threshold_count(1.0, 8) == 8
    assert LC.threshold_count(0.5, 3) == 2


def test_greedy_is_the_sequential_rule():
    tb = tables(2, 2, [4.0, 1.0])
    for score, budget in ([[0.5, 0.9, 0.4, 0.7], 6.0], [[0.9, 0.7, 0.8, 0.0], 6.0], [[0.3, 0.6, 0.2, 0.5], 3.0],
                          [[0.1, 0.2, 0.3, 0.4], 100.0]):
        assert np.array_equal(LC.greedy(np.array(score), budget, tb), sequential_greedy(score, budget, tb))
    # the skip case: the big entry does not fit after the first, the small one still does
    assert LC.greedy(np.array([0.9, 0.7, 0.8, 0.0]), 6.0, tb).tolist() == [True, True, False, False]


def test_greedy_matches_idea_187_plan_greedy():
    path = REPO / "playground" / "187_mip_residency_headroom" / "scripts" / "headroom_core.py"
    if not path.is_file():
        return
    spec = importlib.util.spec_from_file_location("idea187_core_for_test195", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["idea187_core_for_test195"] = module
    spec.loader.exec_module(module)
    tb = tables(3, 4, [16.0, 4.0, 1.0, 0.25])
    score = ((np.arange(12) * 7) % 11 + 1.0).reshape(3, 4) / 12.0
    score[0, 1] = 0.0
    for budget in (5.0, 20.0, 40.0):
        ref = module.plan_greedy(score, tb["cost"].reshape(3, 4)[0], budget)
        assert np.array_equal(LC.greedy(score.ravel(), budget, tb).reshape(3, 4), ref)


def test_extrapolate_straight_line():
    pos = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    fwd = np.array([[0.0, 0.0, 1.0], [0.0, 0.0, 1.0]])
    p, f = LC.extrapolate_poses(pos, fwd, 3)
    assert np.allclose(p, [[2, 0, 0], [3, 0, 0], [4, 0, 0]])
    assert np.allclose(f, [[0, 0, 1]] * 3)


def test_extrapolate_constant_turn():
    t = math.radians(10.0)
    fa = np.array([1.0, 0.0, 0.0])
    fb = np.array([math.cos(t), math.sin(t), 0.0])
    _, f = LC.extrapolate_poses(np.zeros((2, 3)), np.vstack([fa, fb]), 3)
    angles = [math.degrees(math.acos(float(np.clip(np.dot(f[j], fb), -1, 1)))) for j in range(3)]
    assert np.allclose(angles, [10.0, 20.0, 30.0], atol=1e-6)
    assert np.allclose(f[:, 2], 0.0, atol=1e-12)


def test_vote_tables_count_and_validity():
    V = 6
    pos = np.zeros((V, 3))
    pos[:, 0] = np.arange(V)
    fwd = np.tile(np.array([0.0, 0.0, 1.0]), (V, 1))
    tb = tables(1, 2, [1.0, 1.0])

    def features_of(wp, wf):
        return np.zeros((wp.shape[0], 16))

    def forward_of(feats):
        return np.tile(np.array([0.9, 0.1], np.float32), (feats.shape[0], 1))

    vt = LC.vote_tables(pos, fwd, 2, [2, 4], 4, features_of, forward_of, tb, budget=1.0)
    for b in range(2, V - 1):
        assert vt["valid"][2][b] == (b + 2 <= V - 1)
        assert vt["valid"][4][b] == (b + 4 <= V - 1)
        if vt["valid"][2][b]:
            assert vt["votes"][2][b, 0] == 2 and vt["votes"][2][b, 1] == 0
    src = LC.source_index(vt["valid"][2], 2, 2)
    # batches at views 2 and 4 (every 2 views); only the batch at 2 is valid for K = 2
    assert src[1] == -1 and src[2] == 2 and src[3] == 2 and src[4] == 2 and src[5] == 2


def test_hold_window():
    tb = tables(1, 2, [1.0, 1.0])
    S = np.array([[0.9, 0.1], [0.1, 0.9], [0.1, 0.9]], np.float32)
    held = LC.plans_boost(S, tb, 1.0, 0, 2, 2.0, 0.0)
    assert held[0].tolist() == [True, False]
    assert held[1].tolist() == [True, False]          # uploaded one view ago, held for H = 2
    assert held[2].tolist() == [False, True]          # two views after the upload: no longer held
    no_hold = LC.plans_boost(S, tb, 1.0, 0, 0, 2.0, 0.0)
    assert no_hold[1].tolist() == [False, True]


def test_hold_is_overridden_by_the_budget():
    tb = tables(1, 2, [1.0, 1.0])
    S = np.array([[0.9, 0.1], [0.1, 0.9]], np.float32)
    out = LC.plans_boost(S, tb, 1.0, 0, 8, 2.0, 0.0)
    assert out[1].tolist() == [True, False]          # held entry has 2.1 against 0.9: it stays, one slot only


def test_confident_leaves_budget_unused():
    tb = tables(1, 2, [1.0, 1.0])
    S = np.array([[0.4, 0.3], [0.4, 0.3]], np.float32)
    assert not LC.plans_confident(S, tb, 5.0, 0, 0.5).any()
    assert LC.plans_confident(S, tb, 5.0, 0, 0.35)[1].tolist() == [True, False]


def test_feedback_plus_order():
    tb = tables(1, 3, [1.0, 1.0, 1.0])
    F = np.array([[True, False, False], [True, False, False]])
    S = np.array([[0.9, 0.6, 0.8], [0.9, 0.6, 0.8]], np.float32)
    out = LC.plans_feedback_plus(F, S, tb, 2.0, 0, 0.5)
    assert out[1].tolist() == [True, False, True]     # feedback's entry first, then the most confident one (0.8 over 0.6)
    out_small = LC.plans_feedback_plus(F, S, tb, 1.0, 0, 0.5)
    assert out_small[1].tolist() == [True, False, False]  # no room left: feedback's set alone


def test_averaging():
    tb = tables(2, 1, [1.0, 1.0])
    S = np.array([[0.75, 0.25], [0.25, 0.75]], np.float32)
    assert LC.plans_averaged(S, tb, 1.0, 0, 1.0)[1].tolist() == [False, True]   # alpha 1: no averaging
    assert LC.plans_averaged(S, tb, 1.0, 0, 0.5)[1].tolist() == [True, False]  # average is 0.5 and 0.5: the lower texture


def hysteresis_case(P, scores):
    tb = tables(1, 3, [1.0, 1.0, 1.0])
    S = np.array(scores, np.float32)
    DEC = LC.plans_decision(S, tb, 1.0, 0)
    return LC.plans_hysteresis(DEC, S, tb, 1.0, 0, P)


def test_hysteresis_two_levels_switch_at_once():
    out = hysteresis_case(4, [[0.9, 0.2, 0.2], [0.2, 0.2, 0.9], [0.2, 0.2, 0.9]])
    assert out[0].tolist() == [True, False, False]
    assert out[1].tolist() == [False, False, True]    # wanted level two steps away: switch at once


def test_hysteresis_one_level_waits_for_P_views():
    scores = [[0.9, 0.2, 0.2], [0.2, 0.9, 0.1], [0.2, 0.9, 0.1], [0.2, 0.9, 0.1]]
    waits = hysteresis_case(4, scores)
    assert waits[1].tolist() == [True, False, False]  # one level away, streak 1 < 4: keep
    assert waits[2].tolist() == [True, False, False]  # streak 2 < 4: keep
    assert waits[3].tolist() == [True, False, False]  # streak 3 < 4: keep
    switches = hysteresis_case(2, scores)
    assert switches[1].tolist() == [True, False, False]
    assert switches[2].tolist() == [False, True, False]  # streak 2 >= 2: switch


def test_nearest_prefers_coarser_and_counts_one_level_off():
    tb = tables(1, 3, [4.0, 2.0, 1.0])
    need = np.zeros((3, 1, 3), bool)
    need[:, 0, 1] = True
    plan = np.zeros((3, 1, 3), bool)
    plan[:, 0, 0] = True
    plan[:, 0, 2] = True                               # coarser neighbour loaded
    served = LC.account(need, plan, [4.0, 2.0, 1.0], 1, serve=True)
    assert served["stall_bytes"] == 0.0
    assert served["off_coarser_pairs"] == 2 and served["off_finer_pairs"] == 0
    assert served["served_one_level_off_bytes"] == 4.0
    assert served["longest_run_views"] == 2
    not_served = LC.account(need, plan, [4.0, 2.0, 1.0], 1, serve=False)
    assert not_served["stall_bytes"] == 4.0            # 2 views x 2 bytes, not served
    finer_only = plan.copy()
    finer_only[:, 0, 2] = False
    finer_only[:, 0, 0] = True
    f = LC.account(need, finer_only, [4.0, 2.0, 1.0], 1, serve=True)
    assert f["off_finer_pairs"] == 2 and f["off_coarser_pairs"] == 0


def test_served_level_is_charged_as_upload_when_planned_next_view():
    """A level served by a loaded neighbour in view 0 was never uploaded; planning it in view 1 is an upload there."""
    need = np.zeros((2, 1, 3), bool)
    need[0, 0, 1] = True                  # view 0 needs mip 1
    plan = np.zeros((2, 1, 3), bool)
    plan[0, 0, 0] = True                  # view 0: only the finer neighbour is loaded, so mip 1 is served one level off
    plan[1, 0, 1] = True                  # view 1 plans mip 1: charged there, at 2 bytes
    served = LC.account(need, plan, [4.0, 2.0, 1.0], 1, serve=True)
    assert served["prefetch_bytes"] == 2.0
    assert served["stall_bytes"] == 0.0
    plain = LC.account(need, plan, [4.0, 2.0, 1.0], 1, serve=False)
    assert plain["prefetch_bytes"] == 0.0             # without the serve rule the level counts as present


def test_strict_vote_never_displaces_the_decision():
    tb = tables(1, 2, [1.0, 1.0])
    S = np.array([[0.9, 0.1], [0.9, 0.1], [0.9, 0.1]], np.float32)
    DEC = np.array([[True, False], [True, False], [True, False]])
    votes = np.zeros((3, 2), np.int8)
    votes[0, 1] = 3
    src = np.zeros(3, np.int64)
    tight = LC.plans_vote_strict(S, DEC, tb, 1.0, 0, 0, votes, src, 2)
    assert tight[0].tolist() == [True, False]          # no room: the decision stays, the prefetch is not taken
    roomy = LC.plans_vote_strict(S, DEC, tb, 2.0, 0, 0, votes, src, 2)
    assert roomy[0].tolist() == [True, True]           # the leftover budget takes the voted entry


def test_account_matches_idea_192_charged_parts():
    path = REPO / "playground" / "192_mip_residency_timed_retry" / "scripts" / "timed_retry_core.py"
    if not path.is_file():
        return
    spec = importlib.util.spec_from_file_location("idea192_core_for_test195", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["idea192_core_for_test195"] = module
    spec.loader.exec_module(module)
    rng_free = np.array([[[1, 0], [0, 1]], [[1, 1], [0, 0]], [[0, 1], [1, 0]]], bool)
    plan = np.array([[[1, 0], [0, 0]], [[0, 1], [1, 0]], [[1, 0], [0, 1]]], bool)
    ours = LC.account(rng_free, plan, [3.0, 5.0], 1, serve=False)
    parts = module.charged_parts(plan, rng_free, [3.0, 5.0], 1)
    assert abs(ours["charged_bytes"] - float(parts["prefetch_bytes"].sum() + parts["stall_bytes"].sum())) < 1e-9
    assert abs(ours["stall_bytes"] - float(parts["stall_bytes"].sum())) < 1e-9


def test_extrapolation_and_source_text_declarations():
    text = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "for every run" in text
    assert "not a win claim" in text
    direct_call = "ctx" + ".decide("
    assert direct_call not in text
    assert "def " + "decide(" not in text
    assert 'raise Incomplete("quick run' in text
    assert "PASS means only that the count is valid" in text


def test_no_forbidden_word_in_any_file():
    for path in IDEA.rglob("*"):
        if path.is_file() and path.suffix in (".py", ".md", ".bat", ".json"):
            assert WORD not in path.read_text(encoding="utf-8").lower(), str(path)


def test_config_declarations():
    cfg = json.loads((IDEA / "configs" / "lookahead.json").read_text(encoding="utf-8"))
    for name, rec in cfg["stage_limits"].items():
        if not isinstance(rec, dict):
            continue  # a comment string
        assert float(rec["timeout_s"]) >= 2.0 * float(rec["estimate_s"]), name
    assert cfg["count_seeds"] == cfg["stored_seeds"]
    grid = cfg["tune_grid"]
    assert len(grid["K"]) * len(grid["N"]) * len(grid["M"]) * len(grid["H"]) == 16
    assert all(isinstance(v, str) for v in cfg["pins"].values())
