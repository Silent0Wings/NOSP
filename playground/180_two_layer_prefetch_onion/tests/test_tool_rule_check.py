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
    edge here; frames on a zone edge are pinned by test_zone_edge_frames_equal_the_tool below."""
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


# ---- frames that sit on a zone edge (quick run 2026-11-25: pf158 differed on views 924 and 926) ---------------------
# Winner 160's own path turns 0.125 degrees per frame, so every 8th frame is 1 degree from its anchor: on the edge of a
# 2 degree zone. There one float32 step of the cosine decides. The rule's float32 test used np.dot, whose sum order is
# not the tool's; it now does the tool's operations in the tool's order (two_layer_rule._dot32).
EDGE_EYES = os.path.join(HERE, "data", "zone_edge_eyes.txt")   # the tool's own eyes file of that quick run, unchanged
EDGE_CASES = [
    dict(mode="pf158"),
    dict(mode="arc"),
    dict(mode="off"),
    dict(mode="pf158", K=4, zone_deg=4.0),
    dict(mode="arc", K=4, zone_deg=4.0),
    dict(mode="off", K=4, zone_deg=4.0),
    dict(mode="off", K=2),   # the two-list control without prefetch
]


@pytest.mark.parametrize("case", EDGE_CASES, ids=lambda c: "_".join(f"{k}{v}" for k, v in c.items()))
def test_zone_edge_frames_equal_the_tool(case):
    cfg = R.TwoLayerConfig(**case)
    rig, unit, views = PA.read_eyes(EDGE_EYES)
    assert [v for v, _ in views] == [924, 924, 925, 926]   # the first view twice: the flow's priming copy
    passes = 5                                              # cold, then the 4 warm cycles of the flow
    cmd = [EXE, "--eyes", EDGE_EYES, "--mode", cfg.mode, "--anchors", str(cfg.K), "--zone-deg", str(cfg.zone_deg),
           "--passes", str(passes)]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    rows = [ln.split(",") for ln in out.stdout.strip().splitlines()[1:]]
    assert len(rows) == len(views) * passes * 64
    rig32 = np.asarray(rig, np.float32).astype(np.float64)
    at = 0
    for v, eyes in views:
        cache = R.TwoLayerCache(cfg, rig32, unit, "float32")
        e32 = np.asarray(eyes, np.float32).astype(np.float64)
        counter = 0
        for p in range(passes):
            for k, e in enumerate(e32):
                r = cache.step(e, counter)
                counter += 1
                t = rows[at]
                at += 1
                where = f"view {v} pass {p} frame {k}"
                assert (int(t[0]), int(t[1]), int(t[2])) == (v, p, k)
                assert (int(t[3]), int(t[4]), int(t[6]), int(t[7]), int(t[8]), int(t[12])) == (
                    r["runs"], r["slot"], int(r["spare_hit"]), int(r["retired_hit"]), r["prefetch_started"], r["comparisons"]), where


def test_zone_edge_counts_of_the_quick_run():
    """The tool's recorded counts of that run for pf158 (GPU tool, time mode, <out>_two.csv): view -> (cold, warm)
    zone tests. Before the fix the rule gave 149 for 924 (both) and for 926 cold."""
    import tool_replay as TR
    rig, unit, views = PA.read_eyes(EDGE_EYES)
    rows = {r["view"]: r for r in TR.replay(rig, unit, views, R.TwoLayerConfig(mode="pf158"), 4, "float32")}
    assert {v: (r["cold_comparisons"], r["warm_comparisons"]) for v, r in rows.items()} == {
        924: (151.0, 150.0), 925: (151.0, 150.0), 926: (145.0, 153.0)}
    rows = {r["view"]: r for r in TR.replay(rig, unit, views, R.TwoLayerConfig(mode="arc"), 4, "float32")}
    assert {v: (r["cold_comparisons"], r["warm_comparisons"]) for v, r in rows.items()} == {
        924: (82.0, 84.0), 925: (82.0, 84.0), 926: (82.0, 84.0)}


def test_layer_2_off_on_an_edge_frame_is_the_tool(tmp_path):
    """The mixed paths of test_two_layer_rule with winner 165's setting (4 anchors, zone 4), layer 2 off: path 6 has a
    frame on a zone edge (decision 29) where idea 165's Python rule differs from the tool. This rule must not."""
    import test_two_layer_rule as T
    rig32 = np.asarray(T.RIG, np.float32).astype(np.float64)
    views = [(i, np.asarray(p, np.float32).astype(np.float64)) for i, p in enumerate(T.mixed_paths(11))]
    lines = [f"# rig {rig32[0]:.9g} {rig32[1]:.9g} {rig32[2]:.9g} unit 1", "view,frame,x,y,z"]
    for v, eyes in views:
        lines += [f"{v},{k},{e[0]:.9g},{e[1]:.9g},{e[2]:.9g}" for k, e in enumerate(eyes)]
    eyes_file = tmp_path / "eyes.csv"
    write_eyes_lines = chr(10).join(lines) + chr(10)
    eyes_file.write_text(write_eyes_lines, encoding="utf-8")
    out = subprocess.run([EXE, "--eyes", str(eyes_file), "--mode", "off", "--anchors", "4", "--zone-deg", "4", "--passes", "2"],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    rows = [ln.split(",") for ln in out.stdout.strip().splitlines()[1:]]
    at = 0
    for v, eyes in views:
        cache = R.TwoLayerCache(R.TwoLayerConfig(K=4, zone_deg=4.0, mode="off"), rig32, 1.0, "float32")
        for f in range(2 * len(eyes)):
            r = cache.step(eyes[f % len(eyes)], f)
            t = rows[at]
            at += 1
            assert (int(t[3]), int(t[4]), int(t[12])) == (r["runs"], r["slot"], r["comparisons"]), f"path {v} decision {f}"
            if (v, f) == (6, 29):
                assert (r["runs"], r["slot"], r["comparisons"]) == (0, 0, 1)   # idea 165's Python rule says (1, 1, 4)
