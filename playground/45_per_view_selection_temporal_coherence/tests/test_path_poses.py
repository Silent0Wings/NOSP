"""
Idea 45: the pose lists. The fixtures under fixtures/ are real outputs: the nominal path from
`nosp_swap_scheduler write-path --kind great_circle --frames 24`, and the perturbed runs from a small
harness calling nosp::spatial::PerturbPath(nominal, 0.1247f, PerturbConfig{}, seed).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import coherence_policy  # noqa: E402,F401  (puts idea 46's scripts on sys.path)
import path_poses as PP  # noqa: E402
import selector_core as C  # noqa: E402

FIXTURES = IDEA / "tests" / "fixtures"
CFG = json.loads((IDEA / "configs" / "paths.json").read_text(encoding="utf-8"))["perturbation"]
RADIUS = 0.1247


def nominal():
    return PP.read_path_poses(FIXTURES / "nominal_great_circle_24.csv")


def body(path):
    return [ln.strip() for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]


def test_mt19937_64_matches_the_standards_reference_value():
    # C++ [rand.predef]: the 10000th draw of a default-constructed std::mt19937_64.
    rng = PP.Mt19937_64(5489)
    draws = [rng() for _ in range(10000)]
    assert draws[-1] == 9981545732273789042


@pytest.mark.parametrize("seed", [20000, 7])
def test_perturb_path_reproduces_the_cpp_function_line_by_line(seed, tmp_path):
    out = tmp_path / "py.csv"
    PP.write_poses_csv(out, PP.perturb_path(nominal(), RADIUS, seed, CFG), "x")
    assert body(out) == body(FIXTURES / f"perturbpath_cpp_seed{seed}.csv")


def test_same_seed_same_run_and_another_seed_another_run():
    a, b, c = (PP.perturb_path(nominal(), RADIUS, s, CFG) for s in (3, 3, 4))
    assert np.array_equal(a.positions, b.positions) and np.array_equal(a.targets, b.targets)
    assert len(a) != len(c) or not np.array_equal(a.positions, c.positions)


def test_a_run_stays_inside_its_declared_bounds():
    n = nominal()
    run = PP.perturb_path(n, RADIUS, 20000, CFG)
    # The lateral offset is perpendicular to the view and at most lateral_max * R, so the eye stays
    # within that hypotenuse of the centre. Look jitter rotates about the eye and keeps the distance
    # to the target, which is at most the nominal radius.
    radial = np.linalg.norm(run.positions.astype(np.float64) - n.targets[0].astype(np.float64), axis=1)
    assert radial.max() <= math.hypot(float(n.radius[0]), RADIUS * CFG["lateral_max"]) * (1 + 1e-5)
    assert np.all(run.radius > 0.0) and run.radius.max() <= float(n.radius[0]) * (1 + 1e-5)


def test_csv_round_trip_keeps_every_float(tmp_path):
    run = PP.perturb_path(nominal(), RADIUS, 5, CFG)
    PP.write_poses_csv(tmp_path / "r.csv", run, "x")
    back = PP.read_path_poses(tmp_path / "r.csv")
    for field in PP.PathPoses.__dataclass_fields__:
        assert np.array_equal(getattr(back, field), getattr(run, field)), field


def test_mesh_radius_is_the_inverse_of_auto_radius():
    # include/nosp/render/MeshAsset.hpp keeps the bunny's rounded radius as 0.1247.
    assert PP.mesh_radius_from_nominal(nominal(), 1.15) == pytest.approx(RADIUS, abs=5e-5)


def test_concat_runs_gives_offsets_that_partition():
    a, b = (PP.perturb_path(nominal(), RADIUS, s, CFG) for s in (1, 2))
    joined, offsets = PP.concat_runs([a, b])
    assert offsets == [0, len(a), len(a) + len(b)] and len(joined) == offsets[-1]
    assert np.array_equal(joined.positions[len(a):], b.positions)
    with pytest.raises(ValueError):
        PP.concat_runs([])


def test_a_written_list_is_what_selector_core_reads(tmp_path):
    a = PP.perturb_path(nominal(), RADIUS, 1, CFG)
    joined, _ = PP.concat_runs([a, a])
    path = tmp_path / "poses.csv"
    PP.write_poses_csv(path, joined, "two runs")
    poses = C.read_poses(path)
    assert np.array_equal(poses.view_ids, np.arange(len(joined)))
    assert np.allclose(np.linalg.norm(poses.directions, axis=1), 1.0)


def test_read_refuses_a_file_that_is_no_pose_list(tmp_path):
    bad = tmp_path / "x.csv"
    bad.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        PP.read_path_poses(bad)
    head = tmp_path / "y.csv"
    head.write_text(PP.CSV_HEADER + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        PP.read_path_poses(head)


def test_a_single_pose_cannot_make_a_run():
    n = nominal()
    one = PP.PathPoses(*(getattr(n, f)[:1] for f in PP.PathPoses.__dataclass_fields__))
    with pytest.raises(ValueError):
        PP.perturb_path(one, RADIUS, 1, CFG)
