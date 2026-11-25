"""Idea 180: the tool's host decisions (cpp/src/x180_two_layer.hpp, printed by nosp_x180_rule_check, no GPU) against
the Python rule (scripts/two_layer_rule.py, float32 zone test), frame by frame. Skipped when the tool is not built."""
import math
import os
import subprocess

import numpy as np
import pytest

import paths as PA
import two_layer_rule as R

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
EXE = os.path.join(REPO, "build-variants", "x180", "bin", "nosp_x180_rule_check.exe")
RIG = np.array([1.05, 0.5, 0.49], np.float32).astype(np.float64)
UNIT = 3.79

pytestmark = pytest.mark.skipif(not os.path.isfile(EXE), reason="nosp_x180_rule_check is not built (cpp/build_tool.bat)")


def make_views():
    """Eight views of 64 frames, of every path kind, rounded to float32 (what the tool holds). No frame sits on a zone
    edge: there numpy's float32 arccos and the C runtime's may round differently (idea 165 saw the same), which is not
    what this test is about."""
    rng = np.random.default_rng(180)
    J = PA.jumpy()
    views = []
    for i in range(8):
        d = rng.normal(size=3)
        e0 = RIG + d / np.linalg.norm(d) * rng.uniform(6.0, 20.0)
        axis = J.camera_axis(e0, RIG, [0.0, 1.0, 0.0])
        kind = i % 4
        if kind == 0:
            p = PA.own_path(e0, RIG, [0.0, 1.0, 0.0], 64, 4.1)
        elif kind == 1:
            p = J.sweep_path(e0, RIG, axis, 0.37, 64, None, (1, i, 0))
        elif kind == 2:
            p = J.sweep_path(e0, RIG, axis, 0.47, 64, 16, (1, i, 0))
        else:
            p = PA.split_momentum_walk(e0, RIG, 0.43, 64, (180, i))
        views.append((100 + i, np.asarray(p, np.float32).astype(np.float64)))
    return views


def write_eyes(path, views):
    lines = [f"# rig {RIG[0]:.9g} {RIG[1]:.9g} {RIG[2]:.9g} unit {UNIT:.9g}", "view,frame,x,y,z"]
    for v, eyes in views:
        for k, e in enumerate(eyes):
            lines.append(f"{v},{k},{e[0]:.9g},{e[1]:.9g},{e[2]:.9g}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


CASES = [
    dict(mode="off"),
    dict(mode="off", K=4, zone_deg=4.0),
    dict(mode="arc"),
    dict(mode="arc", K=4, zone_deg=4.0),
    dict(mode="arc", lead=4, split=2),
    dict(mode="arc", lead=8, split=4, margin=0.2, share=0.5),
    dict(mode="arc", keep_retired=False, use_accel=False),
    dict(mode="arc", K=3, zone_deg=1.0, store="lru"),
    dict(mode="arc", min_outcomes=2, window=4, sleep_frames=10),
    dict(mode="pf158"),
    dict(mode="pf158", ahead_158=5, K=2),
]


@pytest.mark.parametrize("case", CASES, ids=lambda c: "_".join(f"{k}{v}" for k, v in c.items()))
def test_tool_decisions_equal_the_rule(case, tmp_path):
    cfg = R.TwoLayerConfig(**case)
    views = make_views()
    eyes_file = tmp_path / "eyes.csv"
    write_eyes(eyes_file, views)
    cmd = [EXE, "--eyes", str(eyes_file), "--mode", cfg.mode, "--anchors", str(cfg.K), "--zone-deg", str(cfg.zone_deg),
           "--shells-per-octave", str(cfg.shells_per_octave), "--store", cfg.store, "--lead", str(cfg.lead),
           "--split", str(cfg.split), "--share", str(cfg.share), "--margin", str(cfg.margin),
           "--accel", "1" if cfg.use_accel else "0", "--keep-retired", "1" if cfg.keep_retired else "0",
           "--pf-ahead", str(cfg.ahead_158), "--sleep-window", str(cfg.window), "--sleep-min", str(cfg.min_outcomes),
           "--sleep-frames", str(cfg.sleep_frames), "--passes", "2"]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    lines = out.stdout.strip().splitlines()
    assert lines[0].startswith("view,pass,frame,run,slot,list")
    rows = [ln.split(",") for ln in lines[1:]]
    assert len(rows) == len(views) * 2 * 64
    at = 0
    started_total = 0
    for v, eyes in views:
        cache = R.TwoLayerCache(cfg, RIG, UNIT, "float32")
        counter = 0
        lists = set()
        for p in range(2):
            for k, e in enumerate(eyes):
                r = cache.step(e, counter)
                counter += 1
                t = rows[at]
                at += 1
                where = f"view {v} pass {p} frame {k}"
                assert (int(t[0]), int(t[1]), int(t[2])) == (v, p, k)
                assert int(t[3]) == r["runs"], where
                assert int(t[4]) == r["slot"], where
                assert int(t[6]) == int(r["spare_hit"]) and int(t[7]) == int(r["retired_hit"]), where
                assert int(t[8]) == r["prefetch_started"], where
                assert int(t[9]) == int(r["prefetch_work"] > 0), where
                assert int(t[12]) == r["comparisons"], where
                lists.add(int(t[5]))
                assert 0 <= int(t[5]) <= cfg.K and 0 <= int(t[11]) <= cfg.K
                if r["prefetch_work"] > 0:
                    assert int(t[11]) != int(t[5]), where         # layer 2 never writes the list the frame draws
                    assert int(t[10]) < cfg.split, where
                if r["prefetch_started"]:
                    started_total += 1
                    got = np.array([float(t[13]), float(t[14]), float(t[15])])
                    assert np.allclose(got, cache.spare, rtol=0, atol=1e-9 * max(1.0, float(np.abs(got).max()))), where
        assert cache.issued == sum(1 for row in rows[at - 128:at] if row[8] == "1")
    if cfg.mode != "off":
        assert started_total > 0


def test_tool_rejects_a_missing_eyes_file(tmp_path):
    out = subprocess.run([EXE, "--eyes", str(tmp_path / "nope.csv"), "--mode", "arc"], capture_output=True, text=True, timeout=30)
    assert out.returncode == 2 and "cannot open" in out.stderr


def test_rule_check_reads_float32_eyes_exactly(tmp_path):
    # 9 digits round-trip a float32: the tool and the rule see the same eyes
    x = np.float32(5.53157139)
    assert float(np.float32(float(f"{float(x):.9g}"))) == float(x)
    assert math.isfinite(float(x))
