"""graduate_if_clean's arm check (tools/runq) on reported_arms.json files, for idea 174's gated arm t147_gpu.

The numbers in these tests are MADE UP, on purpose: they test the reading rule only, not any measurement. Rule: a real arm
faster than the gated one blocks unless its winner is a graduated folder (a sibling); the A/A twin and the oracle are not
methods and never block. Here t145 (winner 168) and t147 (winner 147) are the sibling winners.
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


def _arms(ratios: dict) -> list:
    """Made-up rows: the gated arm t147_gpu (ratio 1), the two baselines, the sibling winners t145 and t147, the twin and
    the oracle (not methods)."""
    return [
        {"name": "draw_all", "ratio_vs_gated": {"S10": ratios["draw_all"]}, "real_method": True, "winner": None},
        {"name": "obj_frustum", "ratio_vs_gated": {"S10": ratios["obj_frustum"]}, "real_method": True, "winner": None},
        {"name": "obj_frustum_b", "ratio_vs_gated": {"S10": 1.0}, "real_method": False, "winner": None,
         "note": "A/A twin: not a method"},
        {"name": "t145", "ratio_vs_gated": {"S10": ratios["t145"]}, "real_method": True, "winner": "168_scene_stored_tables"},
        {"name": "t147", "ratio_vs_gated": {"S10": ratios["t147"]}, "real_method": True,
         "winner": "147_one_mesh_table_normal_bins"},
        {"name": "t147_oracle", "ratio_vs_gated": {"S10": ratios["t147_oracle"]}, "real_method": False, "winner": None,
         "note": "ORACLE, upper limit, not a method"},
        {"name": "t147_gpu", "ratio_vs_gated": {"S10": 1.0}, "real_method": True, "winner": None},
    ]


def _repo(tmp: Path) -> Path:
    """A repo stand-in in which the two sibling winners are graduated folders."""
    repo = tmp / "repo"
    for name in ("168_scene_stored_tables", "147_one_mesh_table_normal_bins"):
        (repo / "winning_ideas" / name).mkdir(parents=True)
    return repo


def _run(tmp: Path, ratios: dict) -> Path:
    run = tmp / "full"
    RA.write_reported_arms(run, gated="t147_gpu", arms=_arms(ratios), written_by="flow", evidence="made-up numbers")
    return run


BASE = {"draw_all": 1.4, "obj_frustum": 1.2, "t145": 1.1, "t147": 1.3, "t147_oracle": 0.8}


def test_only_the_sibling_winner_t145_is_faster_reads_as_clean(tmp_path: Path):
    ratios = dict(BASE, t145=0.97)  # t145 faster than the gated arm; its winner 168 is graduated
    check = G.check_arms(_run(tmp_path, ratios), _repo(tmp_path), verdict=None)
    assert check.ok is True
    assert "t145" in check.evidence and "does not block" in check.evidence


def test_another_real_arm_faster_without_a_graduated_winner_is_not_clean(tmp_path: Path):
    ratios = dict(BASE, t145=1.1, obj_frustum=0.97)  # obj_frustum is a real baseline with no winner: it blocks
    check = G.check_arms(_run(tmp_path, ratios), _repo(tmp_path), verdict=None)
    assert check.ok is False and "obj_frustum" in check.evidence


def test_a_faster_real_arm_with_an_ungraduated_winner_is_not_clean(tmp_path: Path):
    repo = tmp_path / "repo"
    (repo / "winning_ideas" / "168_scene_stored_tables").mkdir(parents=True)  # 147 is NOT graduated here
    ratios = dict(BASE, t145=1.1, t147=0.95)
    check = G.check_arms(_run(tmp_path, ratios), repo, verdict=None)
    assert check.ok is False and "t147" in check.evidence


def test_the_oracle_and_the_twin_never_block(tmp_path: Path):
    ratios = dict(BASE, t145=1.1, t147_oracle=0.5)  # the oracle "faster" must never block (not a method)
    arms = _arms(ratios)
    for a in arms:
        if a["name"] == "obj_frustum_b":
            a["ratio_vs_gated"] = {"S10": 0.5}  # made up: an A/A twin "faster" must never block
    RA.write_reported_arms(tmp_path / "full", gated="t147_gpu", arms=arms, written_by="flow", evidence="made-up numbers")
    check = G.check_arms(tmp_path / "full", _repo(tmp_path), verdict=None)
    assert check.ok is True


def test_a_gated_fastest_with_every_other_arm_slower_is_clean(tmp_path: Path):
    ratios = dict(BASE)
    check = G.check_arms(_run(tmp_path, ratios), _repo(tmp_path), verdict=None)
    assert check.ok is True
