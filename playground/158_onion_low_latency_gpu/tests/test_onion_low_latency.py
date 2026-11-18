"""Idea 158: pure rules, gate arithmetic, and text checks of the tool. No GPU run, no timing, no flow stage.

The tool's own GPU self-check is run by test_tool_self_check when the built exe exists (build-variants/x158).
"""
from __future__ import annotations

import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import onion_lowlat_core as C  # noqa: E402

TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x158_onion_low_latency.cpp"
EXE = REPO / "build-variants" / "x158" / "bin" / "nosp_x158_onion_low_latency.exe"


# ---- camera features and the ball rule -----------------------------------------------------------------------------------

def test_camera_features_unit_direction_and_log_distance():
    f = C.camera_features([3.0, 0.0, 4.0], [0.0, 0.0, 0.0], 2.0)
    assert f.shape == (5,) and f.dtype == np.float32
    assert math.isclose(float(np.sum(f[:3] ** 2)), 1.0, rel_tol=1e-6)
    assert math.isclose(float(f[3]), math.log(5.0 / 2.0), rel_tol=1e-6)
    assert float(f[4]) == 1.0


def test_camera_features_guards():
    with pytest.raises(ValueError):
        C.camera_features([1, 0, 0], [0, 0, 0], 0.0)
    f = C.camera_features([0, 0, 0], [0, 0, 0], 1.0)   # the centre: a finite row, no division by zero
    assert np.all(np.isfinite(f))


def test_ball_radius_is_idea_99s_rule():
    r = C.ball_radius(2.0, 0.5, 0.1, 1.0)
    assert math.isclose(r, 2.0 * 2.0 * math.sin(0.25) * 1.1, rel_tol=1e-12)
    assert math.isclose(C.ball_radius(4.0, 0.5, 0.1, 1.0), 2.0 * r, rel_tol=1e-12)   # linear in the distance


def test_hit_in_ball_is_closed():
    assert C.hit_in_ball([1.0, 0.0, 0.0], [0.0, 0.0, 0.0], 1.0)
    assert not C.hit_in_ball([1.0 + 1e-9, 0.0, 0.0], [0.0, 0.0, 0.0], 1.0)


# ---- the live ball rule (125 on the GPU) --------------------------------------------------------------------------------

def _balls(n):
    return [{"used": False, "centre": [0.0, 0.0, 0.0], "radius": 0.0, "last": 0} for _ in range(n)]


def test_live_first_miss_fills_slot_zero_then_hits():
    balls, hint, clock = _balls(4), -1, 0
    rig = [0.0, 0.0, 0.0]
    kind, slot, hint, clock = C.live_step(balls, hint, clock, [5.0, 0.0, 0.0], rig, 1.0)
    assert (kind, slot) == (2, 0) and balls[0]["used"]
    kind, slot, hint, clock = C.live_step(balls, hint, clock, [5.01, 0.0, 0.0], rig, 1.0)
    assert (kind, slot) == (0, 0)


def test_live_lru_victim_when_all_slots_used():
    balls, hint, clock = _balls(2), -1, 0
    rig = [0.0, 0.0, 0.0]
    for eye in ([5.0, 0.0, 0.0], [0.0, 5.0, 0.0]):
        _, _, hint, clock = C.live_step(balls, hint, clock, eye, rig, 1.0)
    # touch slot 0 so slot 1 is the least recently used
    C.live_step(balls, hint, clock, [5.0, 0.0, 0.0], rig, 1.0)
    clock = 10
    kind, slot, _, _ = C.live_step(balls, 0, clock, [0.0, 0.0, 20.0], rig, 1.0)
    assert (kind, slot) == (2, 1)


def test_live_hint_tested_first():
    balls, hint, clock = _balls(3), -1, 0
    rig = [0.0, 0.0, 0.0]
    for eye in ([5.0, 0.0, 0.0], [5.0, 0.0, 0.0] ):
        _, _, hint, clock = C.live_step(balls, hint, clock, eye, rig, 1.0)
    kind, slot, _, _ = C.live_step(balls, 0, clock, [5.0, 0.0, 0.0], rig, 1.0)
    assert (kind, slot) == (0, 0)


# ---- the onion entry and miss rules ----------------------------------------------------------------------------------------

def test_onion_kind_branches():
    assert C.onion_kind(5, flagged=False, envelope_serves=True) == 1      # empty entry: fill the anchor
    assert C.onion_kind(5, flagged=True, envelope_serves=True) == 0       # hit
    assert C.onion_kind(5, flagged=True, envelope_serves=False) == 2      # outside the envelope: pose miss
    assert C.onion_kind(-1, flagged=False, envelope_serves=False) == 2    # no anchor


def test_rows_after_pose_fill_alternate_and_never_alias():
    fill_rows = (101, 102)
    last, fill = 100, 0
    seen = []
    for _ in range(4):
        served = last                       # the row the frame draws (read before the commit)
        write = fill_rows[fill]             # the row this frame's network writes
        assert served != write              # the network never overwrites the row being served
        last, fill = C.rows_after_pose_fill(last, fill, anchor_row=-1, kind=2, fill_rows=fill_rows)
        seen.append((served, last))
    assert seen[0] == (100, 101) and seen[1] == (101, 102) and seen[2] == (102, 101)


def test_rows_after_hit_and_anchor_fill():
    assert C.rows_after_pose_fill(100, 1, anchor_row=7, kind=0, fill_rows=(101, 102)) == (7, 1)
    assert C.rows_after_pose_fill(100, 1, anchor_row=7, kind=1, fill_rows=(101, 102)) == (100, 1)


def test_prefetch_point_is_causal_extrapolation():
    p = C.prefetch_point([0.0, 0.0, 0.0], [1.0, 2.0, 0.0], ahead=3)
    assert np.allclose(p, [4.0, 8.0, 0.0])


# ---- statistics and the estimate ------------------------------------------------------------------------------------------

def test_percentiles_nearest_rank():
    v = list(range(1, 101))
    q = C.percentiles(v)
    assert (q["p50"], q["p95"], q["p99"]) == (50, 95, 99)


def test_bootstrap_ci_brackets_one_for_equal_paths():
    a = np.full((8, 240), 2.0)
    lo, hi = C.path_bootstrap_ci(a, a.copy(), resamples=2000, seed=20261109)
    assert lo <= 1.0 <= hi
    lo2, hi2 = C.path_bootstrap_ci(a, a.copy(), resamples=2000, seed=20261109)
    assert (lo, hi) == (lo2, hi2)                 # reproducible with the seed


def test_bootstrap_ci_resolves_a_clear_win():
    a = np.full((8, 240), 0.5)
    b = np.full((8, 240), 1.0)
    lo, hi = C.path_bootstrap_ci(a, b, resamples=500, seed=1)
    assert hi < 1.0


def test_estimate_arithmetic():
    est = C.estimate_stage(meshes=3, seeds=3, frames=240, warmup=1, repeats=3, arms=7, worst_frame_ns=1e9)
    assert est["jobs"] == 9
    assert est["network_rows_upper"] == 9 * 240 * 3 * 4 * 2          # 4 compute arms, 2 query slots, timed rounds only
    assert est["timed_seconds_upper"] == pytest.approx(9 * 240 * 4 * 7 * 1.0)   # warm-up and timed rounds, 7 arms, 1 s per frame


def test_frame_summary_uses_the_arm_only():
    rows = [{"arm": "whole", "wall_ns": 10, "gpu_ns": 8}, {"arm": "whole", "wall_ns": 30, "gpu_ns": 8},
            {"arm": "fixed", "wall_ns": 1, "gpu_ns": 1}]
    s = C.summarise_frames(rows, "whole")
    assert s["frames"] == 2 and s["mean_gpu_ns"] == 8.0


# ---- gate ---------------------------------------------------------------------------------------------------------------

def test_gate_spec_matches_the_gate_text():
    assert C.QUANTIFIER_PHRASE in C.GATE
    metrics = [c.metric for c in C.GATE_SPEC.criteria]
    assert metrics == ["median_ratio_whole", "ci_upper_whole", "median_ratio_fixed", "ci_upper_fixed",
                       "median_ratio_every", "ci_upper_every", "median_ratio_live", "ci_upper_live"]
    assert all(c.op == "<" and c.threshold == 1.0 for c in C.GATE_SPEC.criteria)
    assert C.GATE_SPEC.min_units == 3 and C.GATE_SPEC.quantifier == "every"


def test_gate_spec_decides_on_three_tiers():
    def ratios(w, f):
        return {"whole": (w, (w - 0.1, w + 0.1)), "fixed": (f, (f - 0.05, f + 0.05)),
                "every": (0.5, (0.4, 0.6)), "live": (0.6, (0.5, 0.7))}
    rows = [C.gate_row(t, ratios(0.8, 0.9)) for t in C.TIERS]
    assert C.GATE_SPEC.evaluate(rows).verdict == "PASS"
    rows[1] = C.gate_row("T250k", ratios(1.1, 0.9))
    assert C.GATE_SPEC.evaluate(rows).verdict == "FAIL"


# ---- text checks of the tool ----------------------------------------------------------------------------------------------

def _src():
    return TOOL_SRC.read_text(encoding="utf-8")


def test_tool_has_no_onnx_runtime_and_no_readback_in_frame():
    src = _src()
    assert "onnxruntime" not in src.lower() and "Ort" not in src
    frame = src[src.index("void Frame(std::size_t i"):src.index("void BeginGpuTimer")]
    assert "GetBufferSubData" not in frame and "glGet" not in frame


def test_tool_state_constants_agree_between_cpp_and_glsl():
    src = _src()
    cpp = dict(re.findall(r"(ST_[A-Z0-9_]+) = (\d+)", src))
    glsl = dict(re.findall(r"#define (ST_[A-Z0-9_]+) (\d+)u", src))
    for name, value in cpp.items():
        if name == "ST_SIZE":          # C++ only: the buffer length
            continue
        assert glsl.get(name) == value, name


def test_tool_reads_only_the_declared_magics():
    src = _src()
    for magic in ("X158MSH1", "X158POS1", "X158NET1", "X158TRE1", "X131ENV2", "X158STO1", "X158MSK1", "X158REF1"):
        assert magic in src, magic


def test_tool_cmake_has_no_engine_dependency():
    cm = (IDEA / "cpp" / "CMakeLists.txt").read_text(encoding="utf-8")
    assert "nosp_core" not in cm and "onnx" not in cm.lower()


@pytest.mark.skipif(not EXE.exists(), reason="the tool is built by cpp/build_tool.bat (main session)")
def test_tool_self_check():
    proc = subprocess.run([str(EXE), "--self-check"], capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "self-check -> OK" in proc.stdout
