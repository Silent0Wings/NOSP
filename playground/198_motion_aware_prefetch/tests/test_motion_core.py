"""
Idea 198: toy tests of the pure helpers in scripts/motion_core.py. No flow run, no GPU, no network; the seeded abrupt walks are
checked for their shape, their corners and stops, and for determinism by seed. Run from the repository root:
    python -m pytest playground/198_motion_aware_prefetch/tests/test_motion_core.py -q
Ideas 187 (headroom_core) and 195 (lookahead_core) are read by path (read only) for the equality check of the greedy step.
"""
from __future__ import annotations

import importlib.util
import json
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
CFG = json.loads((IDEA / "configs" / "motion_prefetch.json").read_text(encoding="utf-8"))
ABRUPT_CFG = CFG["abrupt"]
RIG = np.zeros(3)
RADIUS = 1.0
VIEWS = 108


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


# -- the abrupt motion kinds (added 2026-11-27; fine-step walks from 2026-11-27 round 2) -----------------------------------
def walk(kind, seed, k=1):
    return MC.split_motion_path(kind, seed, VIEWS, RIG, RADIUS, ABRUPT_CFG, speed_k=k)


def angles_deg(a, b):
    """Angle in degrees between row vectors a and b (both (n, 3), or one (3,) row each)."""
    a2, b2 = np.atleast_2d(a), np.atleast_2d(b)
    ua = a2 / np.linalg.norm(a2, axis=1, keepdims=True)
    ub = b2 / np.linalg.norm(b2, axis=1, keepdims=True)
    return np.degrees(np.arccos(np.clip(np.sum(ua * ub, axis=1), -1.0, 1.0)))


def test_walk_length_is_the_fine_step_count():
    for kind in MC.ABRUPT_KINDS:
        for k in (1, 4, 16):
            pos, fwd, _ = walk(kind, 2, k)
            assert pos.shape == ((VIEWS - 1) * k + 1, 3) and fwd.shape == pos.shape


def test_sudden_turns_are_sharp_corners_at_speed_1_and_4():
    turns = int(ABRUPT_CFG["turns_per_walk"])
    for k in (1, 4):
        pos, fwd, events = walk("sudden_turns", 5, k)
        assert min(events) >= 2 and list(events) == sorted(int(e) for e in events)
        d = np.diff(pos, axis=0)  # d[i] = pos[i + 1] - pos[i]
        corners = [f for f in events if angles_deg(d[f - 2], d[f - 1])[0] >= 59.0]  # the move into f turns, the one before did not
        assert len(corners) >= turns, (k, len(corners))
        # between the corners the walk is smooth: the median angle between consecutive moves is small
        pairs = angles_deg(d[:-1], d[1:])
        keep = np.ones(pairs.shape[0], bool)
        for f in events:
            keep[max(f - 2, 0):f] = False
        # a walk on a sphere bends by its own step angle (0.24 rad = 13.75 degrees per coarse view, divided by k)
        assert float(np.median(pairs[keep])) < 1.5 * 13.75 / k


def test_stop_and_go_holds_still_for_stop_frames_times_k():
    lo = int(ABRUPT_CFG["stop_frames"][0])
    n = int(ABRUPT_CFG["stops_per_walk"])
    for k in (1, 4):
        pos, fwd, events = walk("stop_and_go", 7, k)
        steps = np.linalg.norm(np.diff(pos, axis=0), axis=1)
        zero = steps < 1e-12
        assert int(zero.sum()) >= lo * k * n  # every stop holds still for stop_frames * k fine frames
        run = best = 0
        for z in zero:
            run = run + 1 if z else 0
            best = max(best, run)
        assert best >= lo * k
        assert float(steps[~zero].min()) > 1e-6  # the other views move
        assert np.allclose(np.linalg.norm(fwd, axis=1), 1.0)


def test_reversals_flip_the_direction_of_travel_at_speed_1_and_4():
    for k in (1, 4):
        pos, fwd, events = walk("reversals", 11, k)
        d = np.diff(pos, axis=0)
        flips = [f for f in events if angles_deg(d[f - 2], d[f - 1])[0] >= 140.0]
        assert len(flips) >= int(ABRUPT_CFG["reversals_per_walk"]), (k, len(flips))


def test_abrupt_walks_are_seeded_and_stay_on_their_shells():
    for kind in MC.ABRUPT_KINDS:
        for k in (1, 4):
            a, fa, ea = walk(kind, 3, k)
            b, fb, eb = walk(kind, 3, k)
            c, _, _ = walk(kind, 4, k)
            assert np.array_equal(a, b) and np.array_equal(fa, fb) and np.array_equal(ea, eb)
            assert not np.array_equal(a, c)
            r = np.linalg.norm(a - RIG, axis=1)
            shells = np.array([0.25, 0.5, 1.0]) * RADIUS
            assert np.all(np.min(np.abs(r[:, None] - shells[None, :]), axis=1) < 1e-9)
            assert np.allclose(np.sum(fa * (RIG - a), axis=1) / np.linalg.norm(RIG - a, axis=1), 1.0)  # looks at the rig


def test_shell_switches_are_events_and_the_smooth_kind_is_not_built_here():
    pos = np.array([[1.0, 0, 0], [1.0, 0, 0], [1.0, 0, 0], [0.5, 0, 0], [0.5, 0, 0], [0.5, 0, 0]])
    assert list(MC.shell_switch_frames(pos, [0, 0, 0], 1.0)) == [3]
    _, _, events = walk("reversals", 9, 1)
    assert set(int(x) for x in MC.shell_switch_frames(walk("reversals", 9, 1)[0], RIG, RADIUS)) <= set(int(x) for x in events)
    try:
        MC.split_motion_path("smooth", 1, VIEWS, RIG, RADIUS, ABRUPT_CFG)
    except ValueError:
        return
    raise AssertionError("the smooth kind must come from idea 113's split_camera_path")


def test_frames_near_events_counts_the_window_after_each_event():
    assert MC.frames_near_events(20, [3, 18], 4) == 6  # 3..6 and 18..19
    assert MC.frames_near_events(20, [], 4) == 0
    assert MC.frames_near_events(10, [8], 5) == 2  # clipped at the end of the walk
    assert MC.frames_near_events(20, [3, 18], 1) == 2  # the 1-frame window: the event frames themselves


def _walk_row(kind, tier, speed, needed, stall_fb, stall_or, stall_g, charged_fb, charged_g):
    w = _walk(tier, speed, needed, stall_fb, stall_or, stall_g, charged_fb, charged_g, seed=speed)
    w["kind"] = kind
    w["key"] = f"{kind}|{tier}|{speed}"
    return w


def test_verdict_is_read_per_motion_kind_and_each_kind_has_its_line():
    res = {}
    for t in TIERS:
        for k in SPEEDS:
            res[f"smooth|{t}|{k}"] = _walk_row("smooth", t, k, 100.0, 20.0, 10.0, 13.0, 50.0, 50.0)  # gap 3 %: passes
            res[f"sudden|{t}|{k}"] = _walk_row("sudden_turns", t, k, 100.0, 20.0, 10.0, 10.5, 50.0, 50.0)  # gap 0.5 %
    rows = MC.arm_rows(res, list(TIERS), list(SPEEDS), MC.ARMS, ("smooth", "sudden_turns"))
    assert {r["kind"] for r in rows} == {"smooth", "sudden_turns"}
    verdicts = MC.verdict_by_kind(rows, 0.02, 1.0)
    assert verdicts["smooth"]["verdict"] == MC.GO
    assert verdicts["sudden_turns"]["verdict"] == MC.NO
    line_smooth = MC.kind_summary_line("smooth", verdicts["smooth"], 0.02, 1.0)
    line_turn = MC.kind_summary_line("sudden_turns", verdicts["sudden_turns"], 0.02, 1.0)
    assert "gap 3.0 %" in line_smooth and "rule asks 2 %" in line_smooth and line_smooth.endswith("second step yes")
    assert "gap 0.5 %" in line_turn and "second step no" in line_turn and "gap below 2 % in T100k" in line_turn


def test_summary_line_names_an_upload_failure_and_a_missing_kind():
    res = {f"h|{t}|{k}": _walk_row("reversals", t, k, 100.0, 20.0, 10.0, 13.0, 50.0, 51.0) for t in TIERS for k in SPEEDS}
    verdicts = MC.verdict_by_kind(MC.arm_rows(res, list(TIERS), list(SPEEDS), MC.ARMS, ("reversals",)), 0.02, 1.0,
                                  kinds=("reversals", "stop_and_go"), tiers=TIERS)
    line = MC.kind_summary_line("reversals", verdicts["reversals"], 0.02, 1.0)
    assert "uploads 1.02 times feedback's" in line and "uploads above 1 times feedback's in T100k" in line
    assert MC.kind_summary_line("stop_and_go", verdicts["stop_and_go"], 0.02, 1.0) == \
        "- stop_and_go: no rows; second step no"


def test_missing_tier_makes_the_kind_no():
    res = {f"s|{t}|{k}": _walk_row("sudden_turns", t, k, 100.0, 20.0, 10.0, 13.0, 50.0, 50.0)
           for t in ("T100k", "T250k") for k in SPEEDS}
    v = MC.verdict_by_kind(MC.arm_rows(res, ["T100k", "T250k"], list(SPEEDS), MC.ARMS, ("sudden_turns",)), 0.02, 1.0,
                           kinds=("sudden_turns",), tiers=TIERS)["sudden_turns"]
    assert v["verdict"] == MC.NO and "missing T500k" in v["failing"]


def test_rows_without_a_kind_are_the_smooth_kind():
    res = {"a": _walk("T100k", 1, 100.0, 20.0, 10.0, 13.0, 50.0, 50.0)}
    verdicts = MC.verdict_by_kind(MC.arm_rows(res, ["T100k"], [1]), 0.02, 1.0)
    assert list(verdicts) == ["smooth"]


def test_summary_lines_on_a_tiny_hand_made_result():
    res = {}
    for t in ("T100k",):
        for k in (1, 2):
            res[f"smooth|{t}|{k}"] = _walk_row("smooth", t, k, 100.0, 20.0, 10.0, 13.0, 50.0, 50.0)
            res[f"turn|{t}|{k}"] = _walk_row("sudden_turns", t, k, 100.0, 20.0, 10.0, 10.5, 50.0, 50.0)
    kinds = ("smooth", "sudden_turns", "reversals")
    tiers = ("T100k",)
    rows = MC.arm_rows(res, list(tiers), [1, 2], MC.ARMS, kinds)
    guess_rows = []
    abrupt_rows = []
    for kind in kinds:
        abrupt_rows.append({"tier": "T100k", "mesh": "T100k_2", "kind": kind, "path_seed": 1, "frames": 108,
                            "abrupt_events": 4, "frames_within_window": 30, "frames_within_1": 4})
        for k in (1, 2):
            guess_rows.append({"tier": "T100k", "mesh": "T100k_2", "kind": kind, "path_seed": 1, "speed_k": k,
                               "turn_deg_median": "1.0", "move_pct_radius_median": "6.0", "guess_err_deg_median": "0.5",
                               "guess_err_deg_p95": "2.0", "guess_err_pos_pct_median": "0.1"})
    times = {"T100k": {"stall_us": 3.0, "net_us": 6.5}}
    lines, verdicts = MC.summary_lines(
        head="test", gate_text="gate", declared="declared", kinds=kinds, tiers=tiers, speeds=(1, 2), rows=rows,
        guess_rows=guess_rows, abrupt_rows=abrupt_rows, left_out=[], dropped=[], times=times, secs={}, window=10,
        gap_min=0.02, upload_max=1.0)
    text = "\n".join(lines)
    assert verdicts["smooth"]["verdict"] == MC.GO and verdicts["sudden_turns"]["verdict"] == MC.NO
    assert verdicts["reversals"]["failing"] == ["no rows"]
    assert "- smooth: gap 3.0 %" in text and "second step yes" in text
    assert "- reversals: no rows; second step no" in text
    assert "| sudden_turns | T100k | 1 |" in text  # the per-speed table
    assert "## Motion kind: reversals" in text and "| reversals | T100k | 1 | n/a | n/a | no rows |" in text
    assert "Window 10" in text and "frames within 1" in text
