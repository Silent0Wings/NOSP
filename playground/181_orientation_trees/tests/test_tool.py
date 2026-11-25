"""Idea 181 step 1: the native tool (build-variants/x181), on its self-check, its region layouts and a small made-up mesh.
Seconds. Skipped when the tool is not built (cpp/build_tool.bat)."""
import csv
import json
import math
import subprocess
from pathlib import Path

import pytest

import step1_ceiling

REPO = Path(__file__).resolve().parents[3]
TOOL = REPO / "build-variants" / "x181" / "bin" / "nosp_x181_orient_trees.exe"
pytestmark = pytest.mark.skipif(not TOOL.is_file(), reason="tool not built: run playground/181_orientation_trees/cpp/build_tool.bat")


def run(*args, timeout=120):
    return subprocess.run([str(TOOL), *map(str, args)], capture_output=True, text=True, timeout=timeout)


def test_self_check_passes():
    p = run("--self-check")
    assert p.returncode == 0, p.stderr
    assert "self-check ok" in p.stdout


def test_bad_arguments_are_refused():
    assert run().returncode == 2
    assert run("--step1", "--mesh", "x.obj").returncode == 2
    assert run("--step1", "--mesh", "missing.obj", "--name", "m", "--out", ".").returncode == 1


def regions(n):
    p = run("--dump-regions", n)
    assert p.returncode == 0, p.stderr
    lines = p.stdout.strip().splitlines()
    count, spacing, margin = lines[1].split(",")
    dirs = [tuple(float(x) for x in line.split(",")[1:]) for line in lines[3:]]
    assert int(count) == len(dirs)
    return dirs, float(spacing), float(margin)


def sphere_points(count):
    golden = math.pi * (3.0 - math.sqrt(5.0))
    out = []
    for i in range(count):
        z = 1.0 - (2.0 * i + 1.0) / count
        r = math.sqrt(max(0.0, 1.0 - z * z))
        out.append((r * math.cos(golden * i), r * math.sin(golden * i), z))
    return out


@pytest.mark.parametrize("n,spacing", [(6, 90.0), (14, 54.7356), (26, 35.2644), (62, 20.9052)])
def test_regions_cover_the_sphere(n, spacing):
    dirs, got_spacing, margin = regions(n)
    assert len(dirs) == n
    assert got_spacing == pytest.approx(spacing, abs=0.01)
    assert margin == pytest.approx(3.0 + spacing / 4.0, abs=0.01)
    for d in dirs:
        assert math.sqrt(sum(c * c for c in d)) == pytest.approx(1.0, abs=1e-5)
        assert any(all(abs(a + b) < 1e-5 for a, b in zip(d, e)) for e in dirs), "every layout has the opposite direction too"
    for a in range(n):
        for b in range(a + 1, n):
            assert sum(x * y for x, y in zip(dirs[a], dirs[b])) < 1.0 - 1e-4, "two regions share a direction"
    # No direction of the sphere is farther from its nearest region than one spacing: no gap in the cover.
    worst = min(max(sum(x * y for x, y in zip(p, d)) for d in dirs) for p in sphere_points(3000))
    assert math.degrees(math.acos(worst)) < spacing


def write_mesh(path):
    """An outer sphere and an inner sphere no outside camera can see."""
    verts, faces = [], []

    def sphere(radius, stacks, slices):
        base = len(verts)
        for i in range(stacks + 1):
            theta = math.pi * i / stacks
            for j in range(slices):
                phi = 2.0 * math.pi * j / slices
                verts.append((radius * math.sin(theta) * math.cos(phi), radius * math.cos(theta), radius * math.sin(theta) * math.sin(phi)))
        for i in range(stacks):
            for j in range(slices):
                a = base + i * slices + j
                b = base + i * slices + (j + 1) % slices
                faces.append((a, b, a + slices))
                faces.append((b, b + slices, a + slices))

    sphere(1.0, 12, 24)
    outer = len(faces)
    sphere(0.4, 6, 12)
    with open(path, "w", encoding="utf-8") as f:
        for v in verts:
            f.write("v %.7f %.7f %.7f\n" % v)
        for a, b, c in faces:
            f.write("f %d %d %d\n" % (a + 1, b + 1, c + 1))
    return outer, len(faces)


@pytest.fixture(scope="module")
def small_run(tmp_path_factory):
    out = tmp_path_factory.mktemp("x181")
    outer, total = write_mesh(out / "nested.obj")
    cfg = json.loads(step1_ceiling.CONFIG.read_text(encoding="utf-8"))
    cfg.update({"meshes": {"nested": str(out / "nested.obj")}, "n_sweep": [6, 14], "ceiling_n": 14, "build_views_per_region": 6,
                "seen_res": 96, "held_out_views": 9, "held_out_res": 64, "threads": 2, "timeout_s": 120, "stall_s": 60})
    (out / "cfg.json").write_text(json.dumps(cfg), encoding="utf-8")
    assert step1_ceiling.main(["--config", str(out / "cfg.json"), "--out", str(out)]) == 0
    with open(out / "nested_views.csv", newline="") as f:
        views = list(csv.DictReader(f))
    with open(out / "nested_regions.csv", newline="") as f:
        region_rows = list(csv.DictReader(f))
    return {"out": out, "outer": outer, "total": total, "views": views, "regions": region_rows,
            "record": json.loads((out / "step1_ceiling.json").read_text(encoding="utf-8"))}


def test_every_view_has_every_arm_once(small_run):
    keys = [(r["view"], r["n"], r["arm"], r["order"]) for r in small_run["views"]]
    assert len(keys) == len(set(keys))
    per_view = 3 + 2 * 7 + 4   # baselines, 7 rows per n, 4 limit rows
    assert len(keys) == 9 * per_view
    assert {r["dist"] for r in small_run["views"]} == {"1.500", "2.500", "4.000"}


def test_whole_mesh_trees_draw_the_exact_picture(small_run):
    for r in small_run["views"]:
        if r["arm"] in ("b1_bins8", "b1_bins32", "b2", "b2_reordered", "whole_dir", "limit_whole_dir", "limit_seen_plain", "limit_ot"):
            assert int(r["wrong"]) == 0, r
            assert int(r["missing_tris"]) == 0, r
        else:
            assert int(r["missing_tris"]) <= int(r["visible_tris"])
            if int(r["missing_tris"]) == 0:
                assert int(r["wrong"]) == 0, "a tree that holds every shown triangle must draw the exact picture"
        assert 0 < int(r["visible_tris"]) <= small_run["outer"]


def test_counts_are_sane(small_run):
    by = {(r["view"], r["n"], r["arm"], r["order"]): r for r in small_run["views"]}
    for (view, n, arm, order), r in by.items():
        assert int(r["rays"]) == 64 * 64
        assert int(r["box"]) >= int(r["rays"]), "one root test per ray at least"
        assert int(r["box_in"]) <= int(r["box"]) and int(r["tri_in"]) <= int(r["tri"])
        assert int(r["covered"]) <= int(r["rays_in"]) <= int(r["rays"])
        if order == "stored" and (view, n, arm, "nearest") in by:
            assert r["wrong"] == by[(view, n, arm, "nearest")]["wrong"], "the child order must not change the picture"
    # Sanity, not a law: a tree over only the triangles a view sees stays under twice the whole-mesh tree's box tests.
    for view in {r["view"] for r in small_run["views"]}:
        assert int(by[(view, "-1", "limit_seen_plain", "nearest")]["box"]) < 2 * int(by[(view, "0", "b2", "nearest")]["box"])


def test_the_hidden_sphere_is_dropped_and_the_whole_arms_keep_everything(small_run):
    outer, total = small_run["outer"], small_run["total"]
    for r in small_run["regions"]:
        assert int(r["seen"]) <= int(r["kept"]) <= outer, "a region kept a triangle of the hidden inner sphere"
        assert int(r["kept"]) == int(r["seen"]) + int(r["ring_added"])
        if r["arm"] in ("whole_dir", "b2_reordered"):
            assert int(r["ids"]) >= total
        else:
            assert int(r["kept"]) <= int(r["ids"]) <= int(1.5 * int(r["kept"])) + 1
        assert float(r["wx"]) + float(r["wy"]) + float(r["wz"]) == pytest.approx(3.0, abs=1e-3)
    assert {int(r["n"]) for r in small_run["regions"]} == {6, 14}
    assert sum(1 for r in small_run["regions"] if r["arm"] == "ot") == 6 + 14


def test_record_and_pictures(small_run):
    rec, out = small_run["record"], small_run["out"]
    assert rec["step"] == 1 and "Not time" in rec["what"]
    assert set(rec["ceilings_pct"]) == {"nested"}
    assert isinstance(rec["early_stop"], bool)
    assert rec["early_stop"] == (rec["ceilings_pct"]["nested"] < rec["config"]["early_stop_pct"])
    assert len(rec["tool_sha256"]) == 64
    assert len(rec["shots"]) >= 1 and all((out / s).is_file() for s in rec["shots"])
    assert not list(out.glob("*.ppm"))
    text = (out / "step1_ceiling.md").read_text(encoding="utf-8")
    assert "This is a ceiling check, not a result." in text
    assert "Counted tests" in text and "not time" in text
    assert "## nested" in text and "### n = 14" in text
    assert not (out / "verdict.json").exists(), "step 1 is never a verdict"


def test_report_only_rebuilds_the_same_numbers(small_run):
    out = small_run["out"]
    before = json.loads((out / "step1_ceiling.json").read_text(encoding="utf-8"))
    assert step1_ceiling.main(["--config", str(out / "cfg.json"), "--out", str(out), "--report-only"]) == 0
    after = json.loads((out / "step1_ceiling.json").read_text(encoding="utf-8"))
    assert after["ceilings_pct"] == before["ceilings_pct"] and after["meshes"] == before["meshes"]


def test_stall_watch_stops_a_silent_tool(tmp_path):
    import sys
    with pytest.raises(TimeoutError, match="stalled"):
        step1_ceiling.run_watched([sys.executable, "-c", "import time; time.sleep(30)"], tmp_path / "log.txt", timeout_s=20, stall_s=2)
    with pytest.raises(TimeoutError, match="longer"):
        step1_ceiling.run_watched([sys.executable, "-c", "import time\nwhile True:\n print('x', flush=True); time.sleep(0.2)"],
                                  tmp_path / "log2.txt", timeout_s=3, stall_s=10)
    with pytest.raises(RuntimeError, match="exit code 3"):
        step1_ceiling.run_watched([sys.executable, "-c", "import sys; sys.exit(3)"], tmp_path / "log3.txt", timeout_s=20, stall_s=10)
