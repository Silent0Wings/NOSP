"""Tests for tools/training/plot_buckets.py (cached-partition-buckets `regions-and-plots`).

Tiny synthetic nosp_bucket_select outputs are written to tmp_path (no C++ tool, no dataset):
readers (including the nan / inf spellings and blank held-out columns), the direction maths, and
that every plot is produced as a real PNG, also for degenerate inputs (no held-out split, no full
coverage, all-flat poses, collinear poses).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

TRAINING_DIR = Path(__file__).resolve().parents[1]
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

import plot_buckets as pb  # noqa: E402

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

ASSIGN_HEADER = "pose_index,viewpoint_id,pos_x,pos_y,pos_z,heldout,flat,covered,bucket_slot,bucket_candidate,rho_best\n"
CURVE_HEADER = ("n,poses,covered,coverage,nonflat_coverage,flat_share,mean_best_rho,p10_best_rho,optimum_upper_bound,"
                "heldout_poses,heldout_coverage,heldout_nonflat_coverage,heldout_flat_share,heldout_mean_best_rho,"
                "heldout_p10_best_rho\n")
BUCKETS_HEADER = "slot,candidate,axis,step,offset,region_poses,region_share,mean_rho_inside\n"


def _write_run(root: Path, *, held_out: bool = True, full_coverage: int | None = 3, flat_all: bool = False,
               collinear: bool = False, n_buckets: int = 3, with_chosen: bool = True) -> Path:
    """24 poses on a radius-3 sphere around the origin, split into three azimuth regions."""
    root.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(24):
        if collinear:
            x, y, z = 3.0, 0.0, 0.1 * i  # one line: no triangulation possible
        else:
            az = math.radians(15.0 * i)
            el = math.radians(-40.0 + 80.0 * (i % 4) / 3.0)
            x, y, z = 3 * math.cos(el) * math.cos(az), 3 * math.sin(el), 3 * math.cos(el) * math.sin(az)
        slot = (i // 8) % n_buckets
        covered = 0 if i in (5, 17) else 1
        flat = 1 if (flat_all or i == 11) else 0
        rho = "nan" if flat else ("-inf" if not covered else f"{0.80 + 0.01 * (i % 20):.4f}")
        held = 1 if (held_out and i % 5 == 0) else 0
        rows.append(f"{i},{i},{x:.6f},{y:.6f},{z:.6f},{held},{flat},{covered},{slot if covered else -1},"
                    f"{slot * 7 if covered else -1},{rho}\n")
    (root / "assignment.csv").write_text(ASSIGN_HEADER + "".join(rows), encoding="utf-8")

    curve = []
    for n in range(1, 6):
        cov = min(1.0, 0.4 + 0.15 * n)
        held_cols = f"5,{cov - 0.05:.4f},{cov - 0.05:.4f},0.04,0.85,0.8" if held_out else ",,,,,"
        curve.append(f"{n},24,{int(24 * cov)},{cov:.4f},{cov:.4f},0.04,{0.7 + 0.04 * n:.4f},0.6,inf,{held_cols}\n")
    (root / "curve.csv").write_text(CURVE_HEADER + "".join(curve), encoding="utf-8")

    buckets = [f"{k},{k * 7},{k % 3},{k},{0.2 + 0.1 * k:.4f},8,{8 / 24:.4f},0.9\n" for k in range(n_buckets)]
    (root / "buckets.csv").write_text(BUCKETS_HEADER + "".join(buckets), encoding="utf-8")

    suggestion = {
        "retention_threshold": 0.9,
        "knee_n": 2,
        "full_coverage_n": full_coverage,
        "chosen_n": n_buckets if with_chosen else 0,
        "heldout_every": 5 if held_out else 0,
    }
    (root / "suggestion.json").write_text(json.dumps(suggestion), encoding="utf-8")
    return root


def _is_png(path: Path) -> bool:
    return path.exists() and path.stat().st_size > 1000 and path.read_bytes()[:8] == PNG_MAGIC


def test_readers_parse_nan_inf_and_blank_heldout(tmp_path):
    run = _write_run(tmp_path / "run")
    curve = pb.read_curve(run / "curve.csv")
    assert [r["n"] for r in curve] == [1, 2, 3, 4, 5]
    assert curve[0]["coverage"] == pytest.approx(0.55)
    assert curve[0]["heldout_coverage"] == pytest.approx(0.50)
    assignment = pb.read_assignment(run / "assignment.csv")
    assert len(assignment) == 24
    assert math.isnan(assignment[11]["rho"]) and assignment[11]["flat"] == 1
    assert assignment[5]["rho"] == -math.inf and assignment[5]["covered"] == 0 and assignment[5]["slot"] == -1
    assert assignment[0]["heldout"] == 1 and assignment[1]["heldout"] == 0
    buckets = pb.read_buckets(run / "buckets.csv")
    assert [b["slot"] for b in buckets] == [0, 1, 2]
    assert pb.read_suggestion(run / "suggestion.json")["knee_n"] == 2

    none = pb.read_curve(_write_run(tmp_path / "nh", held_out=False) / "curve.csv")
    assert all(math.isnan(r["heldout_coverage"]) for r in none)


def test_empty_inputs_are_refused(tmp_path):
    (tmp_path / "curve.csv").write_text(CURVE_HEADER, encoding="utf-8")
    (tmp_path / "assignment.csv").write_text(ASSIGN_HEADER, encoding="utf-8")
    with pytest.raises(ValueError):
        pb.read_curve(tmp_path / "curve.csv")
    with pytest.raises(ValueError):
        pb.read_assignment(tmp_path / "assignment.csv")


def test_direction_angles():
    assert pb.direction_angles((3, 0, 0), (0, 0, 0)) == pytest.approx((0.0, 0.0))
    az, el = pb.direction_angles((0, 0, 3), (0, 0, 0))
    assert az == pytest.approx(90.0) and el == pytest.approx(0.0)
    az, el = pb.direction_angles((0, 5, 0), (0, 0, 0))
    assert el == pytest.approx(90.0)
    az, _ = pb.direction_angles((-1, 0, -1e-9), (0, 0, 0))
    assert 179.0 < az < 181.0 and 0.0 <= az < 360.0
    # relative to a shifted centre
    assert pb.direction_angles((4, 1, 1), (1, 1, 1)) == pytest.approx((0.0, 0.0))
    # a pose at the centre has no direction: (0, 0), not a crash
    assert pb.direction_angles((1, 1, 1), (1, 1, 1)) == (0.0, 0.0)
    cx, cy, cz = pb.pose_center([{"pos": (0, 0, 0)}, {"pos": (2, 4, 6)}])
    assert (cx, cy, cz) == (1.0, 2.0, 3.0)


def test_generates_three_pngs(tmp_path):
    run = _write_run(tmp_path / "run")
    out = tmp_path / "plots"
    written = pb.generate_all_plots(run, out)
    assert [p.name for p in written] == ["coverage_curve.png", "regions_n3.png", "landscape_n3.png"]
    for p in written:
        assert _is_png(p), p
    # deterministic file set: re-running overwrites, no extras
    assert sorted(x.name for x in out.iterdir()) == sorted(p.name for p in written)


def test_no_heldout_no_full_coverage(tmp_path):
    run = _write_run(tmp_path / "run", held_out=False, full_coverage=None)
    written = pb.generate_all_plots(run, tmp_path / "plots")
    assert all(_is_png(p) for p in written)


def test_all_flat_poses_do_not_crash(tmp_path):
    run = _write_run(tmp_path / "run", flat_all=True)
    written = pb.generate_all_plots(run, tmp_path / "plots")
    assert all(_is_png(p) for p in written)


def test_collinear_poses_skip_the_contour_only(tmp_path):
    run = _write_run(tmp_path / "run", collinear=True)
    written = pb.generate_all_plots(run, tmp_path / "plots")
    assert all(_is_png(p) for p in written)


def test_many_buckets_cycle_colours_and_markers(tmp_path):
    run = _write_run(tmp_path / "run", n_buckets=20)
    written = pb.generate_all_plots(run, tmp_path / "plots")
    assert [p.name for p in written][1] == "regions_n20.png"
    assert all(_is_png(p) for p in written)


def test_chosen_n_falls_back_to_slot_count(tmp_path):
    run = _write_run(tmp_path / "run", with_chosen=False)
    written = pb.generate_all_plots(run, tmp_path / "plots")
    assert [p.name for p in written][1] == "regions_n3.png"


def test_explicit_center_changes_nothing_structural(tmp_path):
    run = _write_run(tmp_path / "run")
    written = pb.generate_all_plots(run, tmp_path / "plots", center=(0.0, 0.0, 0.0))
    assert all(_is_png(p) for p in written)


def test_missing_input_is_reported(tmp_path, capsys):
    run = _write_run(tmp_path / "run")
    (run / "assignment.csv").unlink()
    with pytest.raises(FileNotFoundError):
        pb.generate_all_plots(run, tmp_path / "plots")
    old_argv = sys.argv
    try:
        sys.argv = ["plot_buckets.py", str(run)]
        assert pb.main() == 2
    finally:
        sys.argv = old_argv
    assert "Missing" in capsys.readouterr().out


def test_cli_writes_into_dir_by_default(tmp_path, capsys):
    run = _write_run(tmp_path / "run")
    old_argv = sys.argv
    try:
        sys.argv = ["plot_buckets.py", str(run)]
        assert pb.main() == 0
    finally:
        sys.argv = old_argv
    assert _is_png(run / "coverage_curve.png")
    assert "wrote" in capsys.readouterr().out
