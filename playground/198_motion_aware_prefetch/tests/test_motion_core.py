"""
Idea 198: toy tests of the pure helpers in scripts/motion_core.py. No flow run, no GPU, no network, no random numbers. Run
from the repository root:
    python -m pytest playground/198_motion_aware_prefetch/tests/test_motion_core.py -q
Ideas 187 (headroom_core) and 195 (lookahead_core) are read by path (read only) for the equality check of the greedy step.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
sys.dont_write_bytecode = True

import motion_core as MC  # noqa: E402

TIERS = ("T100k", "T250k", "T500k")
SPEEDS = (1, 2, 4, 8, 16)


def load_by_path(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def extrapolate_stub(pos2, fwd2, k):
    """Constant velocity for the position and the forward repeated: the same as idea 195's rule on a straight path."""
    p = np.asarray(pos2, np.float64)
    f = np.asarray(fwd2, np.float64)
    out_p = p[1][None, :] + np.arange(1, int(k) + 1, dtype=np.float64)[:, None] * (p[1] - p[0])[None, :]
    out_f = np.repeat(f[1][None, :], int(k), axis=0)
    return out_p, out_f


def ref_greedy(score, budget, tb):
    """A plain reference step: highest score first (stable), entries that do not fit are skipped, scores of zero or less
    are never kept."""
    s = np.asarray(score, np.float64)
    cost = np.asarray(tb["cost"], np.float64)
    out = np.zeros(s.shape[0], bool)
    used = 0.0
    for i in np.argsort(-s, kind="stable"):
        if s[i] <= 0.0:
            break
        if used + cost[i] <= budget:
            out[i] = True
            used += cost[i]
    return out


def tables(T, M, bytes_):
    return {"T": T, "M": M, "E": T * M, "cost": np.tile(np.asarray(bytes_, np.float64), T)}


def straight_path(n=12):
    pos = np.zeros((n, 3))
    pos[:, 0] = 0.1 * np.arange(n)
    fwd = np.tile(np.array([0.0, 0.0, 1.0]), (n, 1))
    return pos, fwd


def scene(pos, centres, M):
    """A toy need: each texture needs the mip of its distance (2 units per mip), one mip per view."""
    d = np.linalg.norm(centres[None, :, :] - pos[:, None, :], axis=2)
    mip = np.clip(np.floor(d / 2.0), 0, M - 1).astype(np.int64)
    need = np.zeros((pos.shape[0], centres.shape[0], M), bool)
    v, t = np.indices(mip.shape)
    need[v, t, mip] = True
    return need


def test_straight_constant_speed_path_has_zero_guess_error():
    pos, fwd = straight_path()
    p_hat, f_hat = MC.velocity_guess(pos, fwd, extrapolate_stub)
    err = MC.guess_errors(pos, fwd, p_hat, f_hat, radius=1.0)
    assert np.allclose(p_hat[2:], pos[2:])
    assert np.allclose(err["deg"][2:], 0.0, atol=1e-9)
    assert np.allclose(err["pct"][2:], 0.0, atol=1e-9)


def test_guess_arm_equals_oracle_on_straight_path():
    pos, fwd = straight_path(12)
    centres = np.array([[0.5, 0.0, 3.0], [1.1, 0.0, 5.0], [2.3, 0.2, 4.0]])
    M, T = 3, 3
    bytes_ = np.array([4.0, 2.0, 1.0])
    tb = tables(T, M, bytes_)
    budget = 6.0
    p_hat, f_hat = MC.velocity_guess(pos, fwd, extrapolate_stub)
    need_t = scene(pos, centres, M).reshape(len(pos), T * M)
    need_h = scene(p_hat, centres, M).reshape(len(pos), T * M)
    oracle = MC.plans_carry(need_t, 2, budget, tb, ref_greedy)
    guess = MC.plans_carry(need_h, 2, budget, tb, ref_greedy)
    assert np.array_equal(oracle[2:], guess[2:])
    assert oracle[2:].any()
    err = MC.guess_errors(pos, fwd, p_hat, f_hat, radius=1.0)
    gate = MC.gate_open(err["deg"], 2.0)
    gated = MC.plans_gated(need_t, need_h, gate, 2, budget, tb, ref_greedy)
    assert np.array_equal(gated[2:], guess[2:])


def test_gate_falls_back_to_feedback_after_a_jump():
    err = np.array([0.0, 0.0, 0.0, 90.0, 0.0, 0.0])
    gate = MC.gate_open(err, 2.0)
    assert list(gate) == [False, True, True, True, False, True]
    V, T, M = 6, 2, 2
    mip_of = (np.arange(V)[:, None] + np.arange(T)[None, :]) % M
    need_t = np.zeros((V, T, M), bool)
    v, t = np.indices(mip_of.shape)
    need_t[v, t, mip_of] = True
    need_h = ~need_t  # a guess that is wrong everywhere: an open gate would show it
    nt, nh = need_t.reshape(V, T * M), need_h.reshape(V, T * M)
    tb = tables(T, M, np.array([2.0, 1.0]))
    budget = 3.0
    cw = np.tile((np.arange(M, dtype=np.float64) + 1.0) / M, T)
    G = MC.plans_gated(nt, nh, gate, 2, budget, tb, ref_greedy)
    # an open view (2) uses the guessed need of its own view
    assert np.array_equal(G[2], ref_greedy(3.0 * nh[2] + cw, budget, tb))
    # the closed view (4) falls back: the feedback score of view 3 (its need) and the plan of view 3 (the carry)
    assert np.array_equal(G[4], ref_greedy(3.0 * nt[3] + 2.0 * G[3] + cw, budget, tb))


def test_curved_walk_keeps_the_coarse_poses_and_has_the_right_length():
    pos, fwd = straight_path(6)
    pos = pos + np.stack([np.zeros(6), 0.3 * np.sin(np.arange(6)), np.zeros(6)], axis=1)  # a bend
    for k in (2, 4, 16):
        wp, wf = MC.curved_walk(pos, fwd, k)
        assert wp.shape == ((6 - 1) * k + 1, 3) and wf.shape == wp.shape
        assert np.allclose(wp[::k], pos)  # the coarse poses sit at views i * k
        assert np.allclose(np.linalg.norm(wf, axis=1), 1.0)


def test_curved_walk_total_length_and_step_size_follow_the_speed():
    pos, fwd = straight_path(5)  # collinear and monotone: the curve is the segment, the length is 0.4 over 4 steps
    coarse_len = float(np.sum(np.linalg.norm(np.diff(pos, axis=0), axis=1)))
    assert abs(coarse_len - 0.4) < 1e-12
    for k in (2, 4, 16):
        wp, _ = MC.curved_walk(pos, fwd, k)
        steps = np.linalg.norm(np.diff(wp, axis=0), axis=1)
        assert len(steps) == 4 * k
        assert abs(float(steps.sum()) - coarse_len) < 1e-9  # monotone on a line: the views cover the same distance
        assert abs(float(steps.mean()) - coarse_len / 4.0 / k) < 1e-9  # each step is 1/k of a coarse step per view


def test_curved_walk_speed_one_is_the_input():
    pos, fwd = straight_path(4)
    wp, wf = MC.curved_walk(pos, fwd, 1)
    assert np.array_equal(wp, pos)
    assert np.allclose(wf, fwd)


def test_oracle_gap_closed_is_zero_for_feedback_and_one_for_oracle():
    assert MC.oracle_gap_closed(10.0, 10.0, 4.0) == 0.0
    assert MC.oracle_gap_closed(10.0, 4.0, 4.0) == 1.0
    assert abs(MC.oracle_gap_closed(10.0, 7.0, 4.0) - 0.5) < 1e-12
    assert np.isnan(MC.oracle_gap_closed(4.0, 4.0, 4.0))


def test_gap_share_is_the_gap_over_needed_bytes_and_can_be_negative():
    assert abs(MC.gap_share(7.0, 4.0, 150.0) - 0.02) < 1e-12
    assert MC.gap_share(3.0, 4.0, 100.0) < 0.0
    assert np.isnan(MC.gap_share(7.0, 4.0, 0.0))


def _walk(tier, speed, needed, stall_fb, stall_or, stall_g, charged_fb, charged_g, seed=0):
    """A synthetic result in the shape of run_combo (one walk, one speed)."""
    return {"key": f"{tier}_1|{seed}|speed{speed}", "tier": tier, "mesh": f"{tier}_1", "seed": seed, "speed": speed,
            "needed_bytes": needed, "gate_open_fraction": 0.5,
            "arms": {"feedback": {"charged_bytes": charged_fb, "stall_bytes": stall_fb, "prefetch_bytes": 0.0},
                     "oracle": {"charged_bytes": charged_fb, "stall_bytes": stall_or, "prefetch_bytes": 0.0},
                     "guess": {"charged_bytes": charged_fb, "stall_bytes": stall_or, "prefetch_bytes": 0.0},
                     "gated_guess": {"charged_bytes": charged_g, "stall_bytes": stall_g, "prefetch_bytes": 0.0}}}


def test_arm_rows_has_the_keys_the_verdict_reads():
    res = {"a": _walk("T100k", 1, 100.0, 20.0, 10.0, 13.0, 50.0, 50.0)}
    rows = MC.arm_rows(res, ["T100k"], [1])
    gated = next(r for r in rows if r["arm"] == "gated_guess")
    assert abs(gated["gap_share_of_needed"] - 0.03) < 1e-9  # (13 - 10) / 100
    for key in ("tier", "speed_k", "arm", "stall_MB", "charged_MB", "needed_MB", "gap_share_of_needed", "bytes_ratio"):
        assert key in gated


def test_verdict_passes_on_the_real_arm_rows_output():
    res = {}
    for t in TIERS:
        for k in SPEEDS:
            res[f"{t}|{k}"] = _walk(t, k, 100.0, 20.0, 10.0, 13.0, 50.0, 50.0, seed=k)
    rows = MC.arm_rows(res, list(TIERS), list(SPEEDS))
    verdict = MC.verdict_by_rule(rows, 0.02, 1.0)
    assert verdict["verdict"] == MC.GO == "GO to step 2"
    assert set(verdict["tiers"]) == set(TIERS)


def test_verdict_is_pooled_over_speeds_not_read_per_speed():
    # speed 1 has a gap of 1 % of the needed bytes, speed 2 has 5 %: pooled over the two speeds it is 3 %, so GO
    res = {"a": _walk("T100k", 1, 100.0, 20.0, 10.0, 11.0, 50.0, 50.0, seed=1),
           "b": _walk("T100k", 2, 100.0, 20.0, 10.0, 15.0, 50.0, 50.0, seed=2)}
    for t in ("T250k", "T500k"):
        res[f"{t}"] = _walk(t, 1, 100.0, 20.0, 10.0, 13.0, 50.0, 50.0, seed=3)
    rows = MC.arm_rows(res, ["T100k", "T250k", "T500k"], [1, 2])
    verdict = MC.verdict_by_rule(rows, 0.02, 1.0)
    assert abs(verdict["tiers"]["T100k"]["pooled_gap_share"] - 0.03) < 1e-9
    assert verdict["verdict"] == MC.GO
    per_speed = [r for r in rows if r["arm"] == "gated_guess" and r["tier"] == "T100k" and r["speed_k"] == 1][0]
    assert per_speed["gap_share_of_needed"] < 0.02  # the per-speed number is reported, and it is below 2 %


def test_verdict_fails_when_one_tier_is_short_or_uploads_more():
    res = {}
    for t in TIERS:
        for k in SPEEDS:
            res[f"{t}|{k}"] = _walk(t, k, 100.0, 20.0, 10.0, 13.0, 50.0, 50.0, seed=k)
    short = dict(res)
    short["T250k|1"] = _walk("T250k", 1, 100.0, 20.0, 10.0, 10.5, 50.0, 50.0, seed=1)
    for k in SPEEDS[1:]:
        short[f"T250k|{k}"] = _walk("T250k", k, 100.0, 20.0, 10.0, 10.5, 50.0, 50.0, seed=k)
    assert MC.verdict_by_rule(MC.arm_rows(short, list(TIERS), list(SPEEDS)), 0.02, 1.0)["verdict"] == MC.NO
    heavy = dict(res)
    heavy["T500k|4"] = _walk("T500k", 4, 100.0, 20.0, 10.0, 13.0, 50.0, 51.0, seed=4)
    out = MC.verdict_by_rule(MC.arm_rows(heavy, list(TIERS), list(SPEEDS)), 0.02, 1.0)
    assert out["verdict"] == MC.NO and "T500k" in out["failing"]


def test_verdict_with_no_rows_is_no():
    assert MC.verdict_by_rule([], 0.02, 1.0)["verdict"] == MC.NO


def test_greedy_step_matches_idea_187_plan_greedy():
    H = load_by_path("idea187_for_test198", "playground/187_mip_residency_headroom/scripts/headroom_core.py")
    L = load_by_path("idea195_for_test198", "playground/195_mip_residency_lookahead/scripts/lookahead_core.py")
    T, M = 5, 8
    bytes_ = H.mip_bytes(512, M)
    tb = L.build_tables(T, M, bytes_)
    score = (np.arange(T * M) % 7 + 1).astype(np.float64)  # positive scores with many ties
    budget = 0.3 * T * float(np.sum(bytes_))  # binding
    ours = L.greedy(score, budget, tb)
    theirs = H.plan_greedy(score.reshape(T, M), bytes_, budget).ravel()
    assert np.array_equal(ours, theirs)
    assert 0 < ours.sum() < ours.size
