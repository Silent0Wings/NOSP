"""Tests of the camera paths (idea 166): length, limits, the mix proportions, the slow / fast / in-place sets."""
import math

import numpy as np
import pytest

import camera_paths as C
import scene_layout as L
from test_scene_layout import synthetic_pool


@pytest.fixture(scope="module")
def layout():
    return L.finish_layout(L.build_layout("S10", synthetic_pool()))


@pytest.fixture(scope="module")
def doc(layout):
    return C.build_paths(layout)


def yaw_steps_deg(p):
    yaws = [math.atan2(r[3], r[5]) for r in p["frames"]]
    return [math.degrees(((b - a + math.pi) % (2 * math.pi)) - math.pi) for a, b in zip(yaws, yaws[1:])]


def test_nine_paths_of_600_frames(doc):
    assert len(doc["paths"]) == 9
    assert [p["set"] for p in doc["paths"]] == ["mix"] * 4 + ["slow"] * 2 + ["fast"] * 2 + ["inplace"]
    for p in doc["paths"]:
        assert len(p["frames"]) == C.FRAMES == 600
        assert all(len(r) == 6 for r in p["frames"])


def test_every_frame_inside_the_walk_area_and_clear_of_objects(doc, layout):
    assert C.check_paths(doc, layout) == []


def test_views_are_unit_and_level(doc):
    for p in doc["paths"]:
        for r in p["frames"]:
            f = np.array(r[3:])
            assert abs(np.linalg.norm(f) - 1.0) < 1e-5
            assert abs(f[1]) < 1e-12


def test_eye_height_is_one_r(doc):
    for p in doc["paths"]:
        assert {r[1] for r in p["frames"]} == {round(doc["eye_height"], 6)}


def test_mix_has_40_40_20_percent_blocks(doc):
    for p in doc["paths"]:
        if p["set"] != "mix":
            continue
        kinds = [b["kind"] for b in p["blocks"]]
        assert kinds.count("slow") == 6 and kinds.count("turn") == 6 and kinds.count("jump") == 3
        frames = {k: sum(b["frames"] for b in p["blocks"] if b["kind"] == k) for k in ("slow", "turn", "jump")}
        assert frames == {"slow": 240, "turn": 240, "jump": 120}


def test_mix_jumps_every_16_frames_inside_a_jump_block(doc):
    for p in doc["paths"]:
        if p["set"] != "mix":
            continue
        for b in p["blocks"]:
            if b["kind"] == "jump":
                for k in range(0, b["frames"], 16):
                    assert b["start_frame"] + k in p["teleport_frames"]


def test_slow_only_has_no_jumps_when_nothing_fell_back(doc):
    for p in doc["paths"]:
        if p["set"] == "slow" and p["fallbacks"] == 0:
            assert p["teleport_frames"] == [0]


def test_fast_only_teleports_every_16_frames(doc):
    for p in doc["paths"]:
        if p["set"] == "fast" and p["fallbacks"] == 0:
            assert p["teleport_frames"] == list(range(0, 600, 16))


def test_in_place_turns_one_degree_per_frame_without_moving(doc):
    p = next(p for p in doc["paths"] if p["set"] == "inplace")
    assert len({tuple(r[:3]) for r in p["frames"]}) == 1
    steps = yaw_steps_deg(p)
    assert all(abs(abs(s) - 1.0) < 1e-3 for s in steps)


def test_same_seed_same_path(layout):
    lim = C.scene_limits(layout)
    a = C.build_path("mix_1", "mix", 1, lim)
    b = C.build_path("mix_1", "mix", 1, lim)
    c = C.build_path("mix_2", "mix", 2, lim)
    assert a["frames"] == b["frames"]
    assert a["frames"] != c["frames"]


def test_slow_orbit_turns_slower_than_fast_orbit(doc):
    rates = {}
    for p in doc["paths"]:
        if p["set"] in ("slow", "fast"):
            steps = [abs(s) for s in yaw_steps_deg(p) if abs(s) > 1e-9]
            rates[p["name"]] = float(np.median(steps))
    assert abs(rates["fast_7"] - 1.0) < 0.05
    assert abs(rates["slow_5"] - 0.125) < 0.02


def test_check_catches_an_eye_inside_an_object(doc, layout):
    bad = {**doc, "paths": [dict(doc["paths"][0])]}
    fr = [list(r) for r in bad["paths"][0]["frames"]]
    c = layout["objects"][0]["sphere"]["centre"]
    fr[5][0], fr[5][1], fr[5][2] = c[0], c[1], c[2]
    bad["paths"][0]["frames"] = fr
    assert C.check_paths(bad, layout)
