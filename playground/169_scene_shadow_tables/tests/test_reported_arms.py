"""graduate_if_clean's arm check (tools/runq) on reported_arms.json files of idea 169. The numbers are MADE UP on purpose:
they test the reading rule only. The gated arm is t_sun; the A/A twin is not a method; a faster baseline blocks; the twin
never blocks."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "runq"))

import graduate_if_clean as G  # type: ignore  # noqa: E402
import reported_arms as RA  # type: ignore  # noqa: E402


def _arms(ratios: dict) -> list:
    out = [{"name": "t_sun", "ratio_vs_gated": {"S10": 1.0}, "real_method": True, "winner": None},
           {"name": "grp_frustum_tuned_b", "ratio_vs_gated": {"S10": 1.0}, "real_method": False, "winner": None,
            "note": "A/A twin: not a method"}]
    for name in ("shadow_all", "grp_frustum_tuned"):
        out.append({"name": name, "ratio_vs_gated": {"S10": ratios[name]}, "real_method": True, "winner": None})
    return out


def _run(tmp: Path, arms: list) -> Path:
    run = tmp / "full"
    RA.write_reported_arms(run, gated="t_sun", arms=arms, written_by="flow", evidence="made-up numbers, a unit test")
    return run


def test_gated_fastest_reads_as_clean(tmp_path: Path):
    run = _run(tmp_path, _arms({"shadow_all": 1.4, "grp_frustum_tuned": 1.2}))
    assert G.check_arms(run, tmp_path, verdict=None).ok is True


def test_a_faster_baseline_blocks(tmp_path: Path):
    run = _run(tmp_path, _arms({"shadow_all": 1.4, "grp_frustum_tuned": 0.97}))
    check = G.check_arms(run, tmp_path, verdict=None)
    assert check.ok is False and "grp_frustum_tuned" in check.evidence


def test_the_twin_never_blocks(tmp_path: Path):
    arms = _arms({"shadow_all": 1.4, "grp_frustum_tuned": 1.2})
    for a in arms:
        if a["name"] == "grp_frustum_tuned_b":
            a["ratio_vs_gated"] = {"S10": 0.5}  # made up: an A/A twin "faster" must never block
    assert G.check_arms(_run(tmp_path, arms), tmp_path, verdict=None).ok is True
