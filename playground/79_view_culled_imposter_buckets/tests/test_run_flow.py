"""
Idea 79: small tests of the flow's pure rules in scripts/run_flow.py. These tests need no binaries and no data: the CSV
files they read are small fixtures written to pytest's tmp_path.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/79_view_culled_imposter_buckets/tests -p no:cacheprovider
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import run_flow as RF  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402

fc = RF.fc
VIEWS_HEADER = "arm,view,entry,cost,box_tests,tri_tests,hit_rays,holes,cull_node_tests,cull_object_tests,cull_visible"
STRESS_HEADER = "arm,entry,poses,cost,hit_rays,holes,worst_hole_share"
ENTRIES_HEADER = "arm,entry,nodes,prims,bytes,removed_triangles,build_seconds"


def write_csv(path: Path, header: str, rows) -> Path:
    """A CSV file with one header line and the given rows (tuples of values)."""
    lines = [header, *[",".join(str(v) for v in r) for r in rows]]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def backface_views(prefix: Path, holes: int, hit_rays: int) -> None:
    """The _views.csv of one backface view, plus a plain arm, at view 1."""
    write_csv(Path(f"{prefix}_views.csv"), VIEWS_HEADER,
              [("backface", 1, -1, 5.0, 1, 1, hit_rays, holes, 0, 0, 3),
               ("plain", 1, -1, 5.0, 1, 1, hit_rays, 0, 0, 0, 3)])


def test_one_hole_on_few_rays_is_within_tolerance(tmp_path):
    prefix = tmp_path / "mesh"
    backface_views(prefix, holes=1, hit_rays=10)
    write_csv(Path(f"{prefix}_stress.csv"), STRESS_HEADER, [])
    result = RF.check_backface_holes("mesh", prefix)
    assert result["over_tolerance"] is False
    assert result["worst_share"] == pytest.approx(0.1)


def test_holes_above_both_limits_are_over_tolerance(tmp_path):
    prefix = tmp_path / "mesh"
    backface_views(prefix, holes=3, hit_rays=10)
    write_csv(Path(f"{prefix}_stress.csv"), STRESS_HEADER, [])
    result = RF.check_backface_holes("mesh", prefix)
    assert result["over_tolerance"] is True
    assert result["worst_share"] == pytest.approx(0.3)


def test_large_stress_share_is_reported_but_not_over_tolerance(tmp_path):
    prefix = tmp_path / "mesh"
    backface_views(prefix, holes=0, hit_rays=10)
    # A stress share of 0.5 is far above any per-view limit, but stress rows are reported only (plan section 7).
    write_csv(Path(f"{prefix}_stress.csv"), STRESS_HEADER, [("backface", 0, 1, 1.0, 4, 2, 0.5)])
    result = RF.check_backface_holes("mesh", prefix)
    assert result["over_tolerance"] is False
    assert result["worst_share"] == pytest.approx(0.5)


def test_missing_backface_arm_raises(tmp_path):
    prefix = tmp_path / "mesh"
    write_csv(Path(f"{prefix}_views.csv"), VIEWS_HEADER, [("plain", 1, -1, 5.0, 1, 1, 10, 0, 0, 0, 3)])
    write_csv(Path(f"{prefix}_stress.csv"), STRESS_HEADER, [])
    with pytest.raises(fc.StepFailed):
        RF.check_backface_holes("mesh", prefix)


def test_missing_stress_file_raises_when_required(tmp_path):
    prefix = tmp_path / "mesh"
    backface_views(prefix, holes=0, hit_rays=10)
    with pytest.raises(fc.StepFailed):
        RF.check_backface_holes("mesh", prefix)
    assert RF.check_backface_holes("mesh", prefix, stress_required=False)["over_tolerance"] is False


def test_guarded_turns_value_error_into_step_failed():
    def body(ctx):
        raise ValueError("header is wrong")

    with pytest.raises(fc.StepFailed):
        RF.guarded(body)(None)


def test_guarded_passes_other_errors_and_results_through():
    assert RF.guarded(lambda ctx: {"ok": ctx})(3) == {"ok": 3}
    with pytest.raises(KeyError):
        RF.guarded(lambda ctx: {}["missing"])(None)


def test_arm_bytes_excludes_rows_without_removed_triangles(tmp_path):
    path = write_csv(tmp_path / "entries.csv", ENTRIES_HEADER, [
        ("net", 0, 10, 20, 1000, 5, 0.1),
        ("net", 1, 10, 20, 900, 0, 0.1),
        ("backface", 0, 10, 20, 500, 3, 0.1),
    ])
    assert RF.arm_bytes(path) == {"net": 1000, "backface": 500}


def test_gate_text_quotes_the_spec_phrase():
    assert RF.GATE_SPEC.quantifier_phrase in RF.GATE
    assert "at least" not in RF.GATE_SPEC.quantifier_phrase
    assert RF.GATE_SPEC.min_units == int(RF.CFG["min_meshes"])
    assert spec_consistency_errors(RF.GATE_SPEC.to_dict(), RF.GATE) == []
