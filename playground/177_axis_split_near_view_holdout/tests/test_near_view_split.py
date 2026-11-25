"""
Idea 177: the split by geometry. Small, fast, synthetic directions only; no dataset, no cost, no tool.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/177_axis_split_near_view_holdout/tests -p no:cacheprovider
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import near_view_split as N  # noqa: E402

SHELLS = 3


def lattice(count: int) -> np.ndarray:
    """A Fibonacci lattice: an even set of unit directions (a test fixture; the flow reads the collector's dump)."""
    i = np.arange(count) + 0.5
    polar = np.arccos(1.0 - 2.0 * i / count)
    turn = np.pi * (1.0 + 5.0 ** 0.5) * i
    return np.stack([np.sin(polar) * np.cos(turn), np.cos(polar), np.sin(polar) * np.sin(turn)], axis=1)


def make(count: int = 1200, seed: int = 177, **over):
    kw = dict(train_target=300, hole_count=3, hole_radius_deg=20.0, hole_min_separation_deg=60.0,
              band_edges_deg=[6.0, 12.0, 16.0], val_fraction=0.1, val_max_deg=12.0, seed=seed)
    kw.update(over)
    dirs = lattice(count)
    return dirs, N.split_near_view(dirs, **kw)


def test_band_names():
    assert N.band_names([3, 6, 15]) == ["0-3", "3-6", "6-15", "over 15"]
    with pytest.raises(ValueError):
        N.band_names([6, 3])
    with pytest.raises(ValueError):
        N.band_names([])


def test_roles_cover_every_direction_once():
    dirs, s = make()
    role = s["role"]
    assert len(role) == len(dirs)
    assert set(np.unique(role)) == {N.TRAIN, N.VAL, N.TEST}
    assert (s["band"][role == N.TRAIN] == -1).all() and (s["band"][role != N.TRAIN] >= 0).all()
    assert (s["d_deg"][role == N.TRAIN] == 0).all() and (s["d_deg"][role != N.TRAIN] > 0).all()


def test_d_is_the_angle_to_the_nearest_training_direction():
    dirs, s = make()
    train = dirs[s["role"] == N.TRAIN]
    for i in np.flatnonzero(s["role"] != N.TRAIN)[::37]:
        brute = np.degrees(np.arccos(np.clip((train @ dirs[i]).max(), -1, 1)))
        assert s["d_deg"][i] == pytest.approx(brute, abs=1e-9)
        assert s["band"][i] == np.searchsorted([6.0, 12.0, 16.0], brute, side="right")


def test_training_is_spread_and_the_holes_are_empty():
    dirs, s = make()
    train = np.flatnonzero(s["role"] == N.TRAIN)
    assert 150 < len(train) < 300  # 300 spread directions minus three 20-degree discs
    centres = dirs[s["hole_centres"]]
    assert len(centres) == 3
    angle_to_centre = np.degrees(np.arccos(np.clip((dirs[train] @ centres.T).max(axis=1), -1, 1)))
    assert angle_to_centre.min() > 20.0 - 1e-9
    # spread evenly: no two training directions are lattice neighbours (lattice spacing is about 5.6 degrees here)
    assert N.neighbour_spacing_deg(dirs[train]).min() > 1.3 * np.median(N.neighbour_spacing_deg(dirs))
    assert s["train_spacing_deg"] == pytest.approx(np.median(N.neighbour_spacing_deg(dirs[train])))


def test_far_bands_exist_only_inside_the_holes():
    dirs, s = make()
    far = np.flatnonzero((s["role"] == N.TEST) & (s["band"] == 3))
    assert len(far) > 0
    centres = dirs[s["hole_centres"]]
    assert np.degrees(np.arccos(np.clip((dirs[far] @ centres.T).max(axis=1), -1, 1))).max() < 20.0


def test_validation_is_near_only_seeded_and_never_test():
    dirs, s = make()
    val = np.flatnonzero(s["role"] == N.VAL)
    assert len(val) > 0 and (s["d_deg"][val] < 12.0).all()
    pool = int(((s["role"] != N.TRAIN) & (s["d_deg"] < 12.0)).sum())
    assert len(val) == round(0.1 * pool)
    _, again = make()
    assert (again["role"] == s["role"]).all()
    _, other = make(seed=178)
    assert not (other["role"] == s["role"]).all()


def test_scored_directions_are_capped_test_directions_of_their_band():
    dirs, s = make()
    scored = N.split_scored_directions(s, 40, 5)
    counts = N.band_counts(s)
    for i, name in enumerate(s["band_names"]):
        assert len(scored[name]) == min(40, counts[name])
        assert (s["role"][scored[name]] == N.TEST).all() and (s["band"][scored[name]] == i).all()
    assert all((scored[n] == N.split_scored_directions(s, 40, 5)[n]).all() for n in scored)


def test_views_of_gives_every_distance_of_a_direction():
    assert N.views_of(np.array([2, 5]), 10, 3).tolist() == [2, 5, 12, 15, 22, 25]


def _ok_kwargs(s):
    return dict(directions=len(s["role"]), shells=SHELLS, near_bands=s["band_names"][:2], min_near_directions=50,
                min_band_directions=10, required_bands=[s["band_names"][1]])


def test_a_clean_split_is_not_refused():
    _, s = make()
    assert N.refusals(s, N.split_scored_directions(s, 40, 5), **_ok_kwargs(s)) == []


def test_a_training_direction_among_the_scored_ones_is_refused():
    _, s = make()
    scored = N.split_scored_directions(s, 40, 5)
    leak = int(np.flatnonzero(s["role"] == N.TRAIN)[0])
    scored[s["band_names"][1]] = np.append(scored[s["band_names"][1]], leak)
    assert any("training directions" in p for p in N.refusals(s, scored, **_ok_kwargs(s)))


def test_a_validation_direction_among_the_scored_ones_is_refused():
    _, s = make()
    scored = N.split_scored_directions(s, 40, 5)
    scored[s["band_names"][0]] = np.append(scored[s["band_names"][0]], int(np.flatnonzero(s["role"] == N.VAL)[0]))
    assert any("validation direction" in p for p in N.refusals(s, scored, **_ok_kwargs(s)))


def test_a_direction_scored_twice_is_refused():
    _, s = make()
    scored = N.split_scored_directions(s, 40, 5)
    name = s["band_names"][0]
    scored[name] = np.append(scored[name], scored[name][0])
    assert any("scored twice" in p for p in N.refusals(s, scored, **_ok_kwargs(s)))


def test_thin_gate_data_is_refused():
    _, s = make()
    kw = _ok_kwargs(s)
    kw["min_near_directions"] = 10 ** 6
    assert any("thin data" in p and "near" in p for p in N.refusals(s, N.split_scored_directions(s, 40, 5), **kw))


def test_a_thin_required_band_is_refused_and_an_unrequired_one_is_only_reported():
    _, s = make()
    scored = N.split_scored_directions(s, 40, 5)
    far = s["band_names"][3]
    kw = _ok_kwargs(s)
    kw["min_band_directions"] = N.band_counts(s)[far] + 1
    kw["required_bands"] = []
    assert N.refusals(s, scored, **kw) == []
    kw["required_bands"] = [far]
    assert any(f"band {far}" in p for p in N.refusals(s, scored, **kw))


def test_a_split_of_another_lattice_size_is_refused():
    _, s = make()
    kw = _ok_kwargs(s)
    kw["directions"] = len(s["role"]) + 1
    assert N.refusals(s, N.split_scored_directions(s, 40, 5), **kw)


def test_holes_that_do_not_fit_are_refused():
    with pytest.raises(N.SplitRefused):
        make(hole_count=40, hole_min_separation_deg=120.0)


def test_json_round_trip_keeps_the_views_apart():
    _, s = make()
    scored = N.split_scored_directions(s, 40, 5)
    j = N.to_json(s, scored, directions=len(s["role"]), shells=SHELLS)
    train, val = set(j["train_views"]), set(j["val_views"])
    test_views = set(N.views_of(np.array(j["test_directions"]), j["directions"], SHELLS).tolist())
    assert not train & val and not train & test_views and not val & test_views
    assert len(train) + len(val) + len(test_views) == len(s["role"]) * SHELLS
    assert len(j["d_deg"]) == len(j["band"]) == len(s["role"])


def test_pose_dump_is_read_as_first_shell_directions(tmp_path):
    dirs = lattice(12)
    lines = ["# poses=24", "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius"]
    for shell, radius in enumerate((2.0, 5.0)):
        for i, d in enumerate(dirs):
            p = d * radius + 1.0  # target at (1, 1, 1)
            lines.append(f"{shell * 12 + i},{p[0]},{p[1]},{p[2]},1,1,1,0,1,0,45,0,0,{radius}")
    path = tmp_path / "poses.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert np.allclose(N.read_dump_directions(path, 12), dirs)
    assert N.shell_direction_error_deg(path, 12) < 1e-5
    assert N.read_dump_positions(path).shape == (24, 3)
    with pytest.raises(ValueError):
        N.read_dump_directions(path, 100)
