"""Idea 178: the two extra pose files (skim, two_sides): format, shape, and steps short enough to segment."""
import json
import math

import pytest

import conftest  # noqa: F401
from conftest import IDEA, REPO
import make_paths as mp

CFG = json.loads((IDEA / "configs" / "recheck.json").read_text(encoding="utf-8"))
CENTER, RADIUS, FRAMES = (0.1, 0.2, -0.3), 0.5, CFG["common"]["frames"]


def dist(a, b):
    return math.dist(a, b)


@pytest.mark.parametrize("kind", mp.KINDS)
def test_every_pose_is_finite_and_the_file_has_the_tools_format(kind):
    poses = mp.make_path(kind, CENTER, RADIUS, FRAMES, CFG)
    assert len(poses) == FRAMES == 720
    assert [p["index"] for p in poses] == list(range(FRAMES))
    text = mp.poses_csv(poses, f"kind={kind}")
    lines = text.splitlines()
    assert lines[0].startswith("# ") and lines[1] == mp.HEADER
    assert lines[1].startswith("index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy")      # what ReadPosesCsv requires
    assert len(lines) == FRAMES + 2
    for line in lines[2:]:
        cells = line.split(",")
        assert len(cells) == 14 and all(math.isfinite(float(c)) for c in cells)
    assert mp.poses_csv(poses, f"kind={kind}") == text                         # same input, same bytes


@pytest.mark.parametrize("kind", mp.KINDS)
def test_no_frame_step_is_longer_than_one_segment_at_128(kind):
    poses = mp.make_path(kind, CENTER, RADIUS, FRAMES, CFG)
    steps = mp.arc_steps(poses, RADIUS)
    assert max(steps) < sum(steps) / 128.0


@pytest.mark.parametrize("kind", mp.KINDS)
def test_the_view_is_never_along_the_up_vector(kind):
    for p in mp.make_path(kind, CENTER, RADIUS, FRAMES, CFG):
        view = [p["target"][i] - p["position"][i] for i in range(3)]
        n = math.sqrt(sum(x * x for x in view))
        assert n > 0.1 * RADIUS
        assert abs(view[1] / n) < 0.9


def test_skim_passes_close_then_goes_far():
    cfg = CFG["made_paths"]["skim"]
    poses = mp.make_path("skim", CENTER, RADIUS, FRAMES, CFG)
    d = [dist(p["position"], CENTER) / RADIUS for p in poses]
    near_frames = int(round(FRAMES * cfg["near_fraction"]))
    assert all(x == pytest.approx(cfg["near_distance_radii"]) for x in d[:near_frames])
    assert min(d) >= 1.25                      # never inside the bounding sphere, nor within the perturber's 0.25 R
    assert d[-1] == pytest.approx(cfg["far_distance_radii"])
    assert all(b >= a - 1e-9 for a, b in zip(d, d[1:]))                       # the distance never shrinks
    # close pass: looks along the surface (at a point on the bounding sphere ahead), not at the center
    assert dist(poses[0]["target"], CENTER) == pytest.approx(RADIUS)
    assert dist(poses[-1]["target"], CENTER) == pytest.approx(0.0, abs=1e-9)


def test_two_sides_visits_the_front_the_back_and_the_front_again():
    cfg = CFG["made_paths"]["two_sides"]
    poses = mp.make_path("two_sides", CENTER, RADIUS, FRAMES, CFG)
    x = [(p["position"][0] - CENTER[0]) / RADIUS for p in poses]               # front = +x, back = -x
    front = int(round(FRAMES * cfg["fractions"]["front"]))
    cross = int(round(FRAMES * cfg["fractions"]["cross"]))
    back = int(round(FRAMES * cfg["fractions"]["back"]))
    assert all(v > 0 for v in x[:front])
    assert all(v < 0 for v in x[front + cross + 1:front + cross + back])
    assert x[-1] > 0
    assert all(dist(p["position"], CENTER) == pytest.approx(cfg["distance_radii"] * RADIUS) for p in poses)
    assert all(dist(p["target"], CENTER) == pytest.approx(0.0, abs=1e-9) for p in poses)


def test_mesh_frame_is_the_bounding_box(tmp_path):
    obj = tmp_path / "box.obj"
    obj.write_text("# box\nv 0 0 0\nv 2 0 0\nv 0 4 0\nv 0 0 4\nvn 0 0 1\nf 1 2 3\n", encoding="utf-8")
    center, radius = mp.mesh_frame(obj)
    assert center == pytest.approx((1.0, 2.0, 2.0))
    assert radius == pytest.approx(3.0)
    empty = tmp_path / "empty.obj"
    empty.write_text("# nothing\n", encoding="utf-8")
    with pytest.raises(ValueError):
        mp.mesh_frame(empty)


def test_the_bunny_frame_matches_the_tools_great_circle():
    # idea 26's recorded pose file: the tool orbits at about 3 mesh radii around the mesh center.
    recorded = REPO / "playground/_output/26_path_segment_swap_scheduler/full/01_write_paths/great_circle.csv"
    bunny = REPO / "external/3d/bunny.obj.txt"
    if not (recorded.is_file() and bunny.is_file()):
        pytest.skip("idea 26's pose file or the bunny is not on this machine")
    row = recorded.read_text(encoding="utf-8").splitlines()[2].split(",")
    center, radius = mp.mesh_frame(bunny)
    assert center == pytest.approx(tuple(float(v) for v in row[4:7]), abs=1e-6)
    assert 3.0 * radius == pytest.approx(float(row[13]), rel=1e-2)


def test_the_cli_writes_a_file(tmp_path):
    obj = tmp_path / "box.obj"
    obj.write_text("v -1 -1 -1\nv 1 1 1\n", encoding="utf-8")
    out = tmp_path / "poses" / "skim.csv"
    assert mp.main(["--kind", "skim", "--obj", str(obj), "--frames", "720", "--out", str(out)]) == 0
    assert len(out.read_text(encoding="utf-8").splitlines()) == 722
    with pytest.raises(ValueError):
        mp.make_path("spiral", CENTER, RADIUS, FRAMES, CFG)
