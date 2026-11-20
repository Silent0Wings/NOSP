"""graduate_if_clean's arm check (tools/runq) on reported_arms.json files.

The numbers in these tests are MADE UP, on purpose: they test the reading rule only, not any measurement. The idea 167
fault was that a file with the gated arm as the fastest arm was read as clean only by luck of the names; the rule must
read such a file as clean when no real arm beats the gated one, and as not clean when one does with no graduated winner.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / "tools" / "runq",):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import graduate_if_clean as G  # type: ignore  # noqa: E402
import reported_arms as RA  # type: ignore  # noqa: E402


def _arms(ratios: dict, winners: dict) -> list:
    """Made-up rows: the gated arm (ratio 1), draw_all and obj_frustum as real baselines, the A/A twin not a method."""
    out = [{"name": "t145", "ratio_vs_gated": {"S10": 1.0}, "real_method": True, "winner": "145_table_vs_live_occlusion"},
           {"name": "obj_frustum_b", "ratio_vs_gated": {"S10": 1.0}, "real_method": False, "winner": None,
            "note": "A/A twin: not a method"}]
    for name in ("draw_all", "obj_frustum", "t147"):
        out.append({"name": name, "ratio_vs_gated": {"S10": ratios[name]}, "real_method": True,
                    "winner": winners.get(name)})
    return out


def _run(tmp: Path, arms: list) -> Path:
    run = tmp / "full"
    RA.write_reported_arms(run, gated="t145", arms=arms, written_by="flow", evidence="made-up numbers, a unit test")
    return run


def test_gated_fastest_reads_as_clean(tmp_path: Path):
    """Every other real arm is slower than the gated arm (ratios above 1): no arm blocks, so the check is clean."""
    run = _run(tmp_path, _arms({"draw_all": 1.4, "obj_frustum": 1.2, "t147": 1.1}, {"t147": "147_one_mesh_table_normal_bins"}))
    check = G.check_arms(run, tmp_path, verdict=None)
    assert check.ok is True
    assert "no arm" in check.evidence or "no real arm" in check.evidence


def test_a_faster_real_arm_without_a_graduated_winner_is_not_clean(tmp_path: Path):
    run = _run(tmp_path, _arms({"draw_all": 1.4, "obj_frustum": 1.2, "t147": 0.8}, {"t147": None}))
    check = G.check_arms(run, tmp_path, verdict=None)
    assert check.ok is False
    assert "t147" in check.evidence


def test_a_faster_baseline_blocks_even_with_a_winner_named(tmp_path: Path):
    """The baselines carry no winner: obj_frustum faster than the gated arm is a real arm and blocks."""
    run = _run(tmp_path, _arms({"draw_all": 1.4, "obj_frustum": 0.97, "t147": 1.1}, {"t147": "147_one_mesh_table_normal_bins"}))
    check = G.check_arms(run, tmp_path, verdict=None)
    assert check.ok is False and "obj_frustum" in check.evidence


def test_the_twin_never_blocks(tmp_path: Path):
    arms = _arms({"draw_all": 1.4, "obj_frustum": 1.2, "t147": 1.1}, {"t147": "147_one_mesh_table_normal_bins"})
    for a in arms:
        if a["name"] == "obj_frustum_b":
            a["ratio_vs_gated"] = {"S10": 0.5}  # made up: an A/A twin "faster" must never block
    check = G.check_arms(_run(tmp_path, arms), tmp_path, verdict=None)
    assert check.ok is True
