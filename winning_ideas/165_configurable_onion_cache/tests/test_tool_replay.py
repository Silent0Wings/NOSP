"""Idea 165: the replay helpers that compare the tool's counts with the rule. Run with the other tests in this folder."""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

import onion_rule as R  # noqa: E402
import tool_replay as T  # noqa: E402

RIG = np.zeros(3)


def test_read_eyes_and_compare(tmp_path):
    eyes = tmp_path / "e_eyes.csv"
    eyes.write_text("# rig 0 0 0 unit 1\nview,frame,x,y,z\n5,0,3,0,0\n5,1,3,0.01,0\n", encoding="utf-8")
    rig, unit, views = T.read_eyes(str(eyes))
    assert unit == 1.0 and views[0][0] == 5 and len(views[0][1]) == 2
    onion = tmp_path / "e_onion.csv"
    onion.write_text("view,arm,frames,cold_runs,warm_runs,cold_outer_hits,warm_outer_hits,cold_comparisons,warm_comparisons\n"
                     "5,onion,2,1,0,0,0,1,2\n", encoding="utf-8")
    tool = T.read_tool_counts(str(onion))
    py = T.replay(rig, unit, views, R.OnionConfig(K=1))
    same, diffs = T.compare(tool, py)
    assert same, diffs


def test_compare_reports_a_difference():
    tool = [{"view": 1, "cold_runs": 2, "warm_runs": 0, "cold_outer": 0, "warm_outer": 0, "cold_cmp": 5, "warm_cmp": 5}]
    py = [{"view": 1, "cold_runs": 3, "warm_runs": 0, "cold_outer": 0, "warm_outer": 0, "cold_cmp": 5, "warm_cmp": 5}]
    same, diffs = T.compare(tool, py)
    assert not same and diffs[0][1] == "cold_runs"


def test_float32_and_float64_zone_test_agree_away_from_the_edge():
    rng = np.random.default_rng(4)
    for _ in range(3000):
        a = rng.normal(size=3)
        a /= np.linalg.norm(a)
        ang = rng.uniform(0.0, 3.0)  # degrees
        ax = np.cross(a, rng.normal(size=3))
        ax /= np.linalg.norm(ax)
        t = math.radians(ang)
        b = a * math.cos(t) + np.cross(ax, a) * math.sin(t)
        eye, stored = a * 5.0, b * 5.0
        if abs(ang - 1.0) < 1e-3 or abs(ang - 2.0) < 1e-3:
            continue  # the edges are where float32 and float64 may differ (the tool is float32)
        assert R.inside_ball(eye, stored, RIG, 2.0, 2.0, "float32") == R.inside_ball(eye, stored, RIG, 2.0, 2.0, "float64")
