"""Idea 192, step 2 tests: weight export round trip, the gate spec and the worst-of-9 rule, the A/A limits, the share
arithmetic, the schedule's upload lists against the charged parts, the static rules (power guard first, nothing written under
other ideas), and the tool's self-check when the binary exists. Pure numpy; no binary is needed for the others. Run:
tools/training/.venv/Scripts/python.exe -m pytest playground/192_mip_residency_timed_retry/tests -q"""
import ast
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

sys.dont_write_bytecode = True  # never write __pycache__ into idea 113's or 187's folders

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = IDEA / "scripts"
SHARED = REPO / "playground" / "_shared"
for _p in (SCRIPTS, SHARED):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import timed_retry_core as T  # noqa: E402

CFG = json.loads((IDEA / "configs" / "mip_residency_timed_retry.json").read_text(encoding="utf-8"))
TOOL = REPO / CFG["tool"]


def _state(textures, mips, rng):
    """A toy one-hidden-layer model in the torch state-dict layout, float32 values."""
    hid = 5
    out = textures * mips
    return {"0.weight": rng.standard_normal((hid, 16)).astype(np.float32),
            "0.bias": rng.standard_normal(hid).astype(np.float32),
            "2.weight": rng.standard_normal((out, hid)).astype(np.float32),
            "2.bias": rng.standard_normal(out).astype(np.float32)}


def test_weight_export_round_trip_and_forward(tmp_path):
    rng = np.random.default_rng(7)
    state = _state(3, 2, rng)
    path = tmp_path / "m.bin"
    info = T.write_weights(path, state)
    assert info == {"inputs": 16, "hidden": 5, "outputs": 6}
    back = T.read_weights(path)
    for key in state:
        assert np.array_equal(back[key].astype(np.float32), state[key])  # exact: float32 in, float32 out
    feats = rng.standard_normal((4, 16))
    h = np.maximum(feats @ state["0.weight"].astype(np.float64).T + state["0.bias"], 0.0)
    z = h @ state["2.weight"].astype(np.float64).T + state["2.bias"]
    assert np.allclose(T.hidden_forward(back, feats, np.float64), 1.0 / (1.0 + np.exp(-z)), atol=1e-12)
    assert np.allclose(T.hidden_forward(back, feats), 1.0 / (1.0 + np.exp(-z)), atol=1e-5)  # the tool's float32 arithmetic


def test_weight_file_size_is_checked(tmp_path):
    path = tmp_path / "bad.bin"
    T.write_weights(path, _state(2, 2, np.random.default_rng(1)))
    path.write_bytes(path.read_bytes()[:-4])
    with pytest.raises(ValueError):
        T.read_weights(path)


def test_gate_spec_is_for_every_tier_and_reads_the_owner_rule():
    import run_flow as RF  # noqa: E402  (declarations only; nothing runs at import)
    assert RF.GATE_SPEC_TIMED.quantifier_phrase == "for every tier"
    assert "for every tier" in RF.GATE_TIMED
    assert RF.GATE_SPEC_TIMED.min_units == 3 and RF.GATE_SPEC_TIMED.model_scored is True
    metrics = {c.metric for c in RF.GATE_SPEC_TIMED.criteria}
    assert metrics == {"ratio_median", "ci_upper"}
    good = [{"unit": t, "ratio_median": 0.9, "ci_upper": 0.97} for t in ("T100k", "T250k", "T500k")]
    assert RF.GATE_SPEC_TIMED.evaluate(good, expected=3).verdict == "PASS"
    one_bad = good[:2] + [{"unit": "T500k", "ratio_median": 0.9, "ci_upper": 1.01}]
    assert RF.GATE_SPEC_TIMED.evaluate(one_bad, expected=3).verdict == "FAIL"
    assert RF.GATE_SPEC_TIMED.evaluate(good[:2], expected=3).verdict == "FAIL"


def test_worst_of_nine_rule_takes_the_largest_ratio_per_draw():
    a = np.array([0.9, 1.1, np.nan])
    b = np.array([0.95, 1.0, 0.8])
    worst = T.worst_draws([a, b])
    assert worst[0] == pytest.approx(0.95) and worst[1] == pytest.approx(1.1)
    assert worst[2] == pytest.approx(0.8)  # a NaN draw does not hide the other arm
    med = T.median_draws([np.array([1.0, 2.0]), np.array([3.0, 4.0]), np.array([2.0, 9.0])])
    assert med.tolist() == [2.0, 4.0]


def test_pooled_ratio_and_draws_on_a_toy():
    dirs = np.array([0, 0, 1, 2])
    learned = T.dir_sums([1.0, 1.0, 2.0, 4.0], dirs, 3)
    feedback = T.dir_sums([2.0, 2.0, 2.0, 2.0], dirs, 3)
    assert T.pooled_ratio(learned, feedback) == pytest.approx(8.0 / 8.0)
    counts = np.array([[1.0, 0.0, 0.0], [0.0, 2.0, 0.0]])
    draws = T.ratio_draws(learned, feedback, counts)
    assert draws[0] == pytest.approx(2.0 / 4.0)  # only direction 0: learned 2 over feedback 4
    assert draws[1] == pytest.approx(4.0 / 4.0)  # direction 1 twice: learned 4 over feedback 4


def test_aa_limits():
    assert T.aa_pass(1.0, 0.004)
    assert T.aa_pass(1.014, 0.015)
    assert not T.aa_pass(1.016, 0.001)  # the ratio is more than 1.5 % from 1 (the owner's limit of 2026-11-26)
    assert not T.aa_pass(1.0, 0.016)  # the half-width is over 1.5 %
    assert not T.aa_pass(float("nan"), 0.001)


def test_share_arithmetic_adds_up():
    sh = T.part_shares({"decide": 2.0, "stall": 6.0, "prefetch": 2.0})
    assert sh == {"decide": 0.2, "stall": 0.6, "prefetch": 0.2}
    assert abs(sum(sh.values()) - 1.0) < 1e-12
    assert T.part_shares({"a": 0.0, "b": 0.0}) == {"a": 0.0, "b": 0.0}


def test_schedule_upload_rows_equal_the_charged_parts_on_a_toy():
    rng = np.random.default_rng(3)
    views, textures, mips, first = 6, 3, 3, 2
    need = rng.random((views, textures, mips)) < 0.3
    plans = rng.random((views, textures, mips)) < 0.3
    plans[:first] = False  # cold views keep nothing, as in 113
    bytes_ = [float((64 >> m) ** 2 * 4) for m in range(mips)]
    sides = [64 >> m for m in range(mips)]
    rows = T.upload_rows(plans, need, first, list(range(first, views)), sides)
    parts = T.charged_parts(plans, need, bytes_, first)  # the same parts as charged_parts, on (views, textures, mips) masks
    stall_rows = [r for r in rows if r[4] == "stall"]
    pref_rows = [r for r in rows if r[4] == "prefetch"]
    assert len(stall_rows) == int(parts["stall_calls"].sum())
    assert len(pref_rows) == int(parts["prefetch_calls"].sum())
    stall_bytes = sum(r[3] * r[3] * 4 for r in stall_rows)
    pref_bytes = sum(r[3] * r[3] * 4 for r in pref_rows)
    assert stall_bytes == pytest.approx(parts["stall_bytes"].sum())
    assert pref_bytes == pytest.approx(parts["prefetch_bytes"].sum())


def test_plan_rows_round_trip_to_masks():
    ids = [2, 3]
    rows = [(2, 0, 1), (3, 1, 2)]  # (view, tex, mip)
    masks = T.plan_from_rows(rows, ids, 2, 3)
    assert masks.shape == (2, 6)
    assert masks[0, 0 * 3 + 1] and masks[1, 1 * 3 + 2] and masks.sum() == 2


def test_timing_estimate_scales_with_bytes_and_rate():
    fast = T.timing_estimate_ns(1000.0, 100.0, 25, 64, 2.0, 36, 8)
    slow = T.timing_estimate_ns(1000.0, 100.0, 25, 64, 1.0, 36, 8)
    assert slow > fast > 0.0
    assert T.timing_estimate_ns(1.0, 1.0, 1, 1, 0.0, 1, 1) == float("inf")


def test_power_guard_is_the_first_call_in_every_timed_body():
    tree = ast.parse((SCRIPTS / "run_flow.py").read_text(encoding="utf-8"))
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    for name in ("_timing", "body_timing_coarse", "body_timing_fine"):
        assert name in funcs
    timing_src = ast.get_source_segment((SCRIPTS / "run_flow.py").read_text(encoding="utf-8"), funcs["_timing"])
    assert timing_src.index("_power_check(") < timing_src.index("_run_tool(")
    assert "power_guard.check(" in timing_src  # the reading after the last run
    coarse_src = ast.get_source_segment((SCRIPTS / "run_flow.py").read_text(encoding="utf-8"), funcs["body_timing_coarse"])
    assert "_timing(" in coarse_src


def test_nothing_is_written_under_113_187_or_shared():
    text = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
    for line in text.splitlines():
        if re.search(r"write_text|open\(|\.tofile\(|savez|_dump\(|write_weights|write_upload_csv", line):
            assert "_118" not in line
            assert "playground/113" not in line and "playground/187" not in line and "_shared" not in line


def test_no_helper_is_named_decide_and_no_direct_decide_call():
    text = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
    assert not re.search(r"def decide\w*", text)
    assert "ctx.decide(" not in text


def test_step_two_stage_limits_match_the_plan():
    limits = CFG["stage_limits"]
    want = {"tool": (10, 120), "export": (30, 300), "schedule": (120, 600), "timing_coarse": (5400, 12000),
            "timing_fine": (3600, 12000), "score": (60, 300), "summary": (10, 120)}
    for name, (est, timeout) in want.items():
        assert limits[name]["estimate_s"] == est and limits[name]["timeout_s"] == timeout, name
    assert CFG["renderer_required"] == "RTX 3080" and CFG["allow_battery"] is False


@pytest.mark.skipif(not TOOL.is_file(), reason="the tool is not built (pure tests run without it)")
def test_tool_self_check_passes():
    import subprocess
    proc = subprocess.run([str(TOOL), "--self-check"], capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
