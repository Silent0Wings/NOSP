"""
Idea 177: the gate (owner-confirmed 2026-11-24, option 1), its two written copies, and the flow's static rules.
No stage runs here. Rows are test fixtures and never reach a flow.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/177_axis_split_near_view_holdout/tests -p no:cacheprovider
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import band_score as BS  # noqa: E402
import gate_spec  # noqa: E402
import integrity  # type: ignore # noqa: E402
import rule9_patterns as r9  # noqa: E402
import run_flow as F  # noqa: E402

SCRIPTS = sorted((IDEA / "scripts").glob("*.py"))
SEEDS = F.SEEDS_FULL


def row(seed, eta=0.9, vs_constant=0.97, vs_sah=0.95):
    return {"unit": f"seed {seed}", "eta": eta, "ratio_vs_constant_ci_upper": vs_constant, "ratio_vs_sah_ci_upper": vs_sah}


def verdict(rows, expected=None):
    return F.GATE_SPEC.evaluate(rows, expected=expected)


# -- the gate's arithmetic ----------------------------------------------------------------------------------

def test_eight_passing_seeds_pass():
    got = verdict([row(s) for s in SEEDS])
    assert got.verdict == "PASS" and got.passed == got.total == 8


def test_one_failing_seed_fails_the_gate():
    rows = [row(s) for s in SEEDS]
    rows[3] = row(SEEDS[3], eta=0.8499)
    got = verdict(rows)
    assert got.verdict == "FAIL" and got.passed == 7 and got.failing_units == (f"seed {SEEDS[3]}",)


@pytest.mark.parametrize("change", [dict(eta=0.84), dict(vs_constant=1.0), dict(vs_constant=1.02), dict(vs_sah=1.0),
                                    dict(eta=float("nan")), dict(vs_sah=float("nan"))])
def test_each_check_can_fail_alone(change):
    rows = [row(s) for s in SEEDS[:-1]] + [row(SEEDS[-1], **change)]
    assert verdict(rows).verdict == "FAIL"
    assert not BS.row_passes(rows[-1], min_eta=F.G["min_eta"], max_ci_upper=F.G["max_ratio_vs_sah_ci_upper"])


def test_the_boundaries_eta_is_inclusive_the_ranges_are_strict():
    assert verdict([row(s, eta=0.85, vs_constant=0.9999, vs_sah=0.9999) for s in SEEDS]).verdict == "PASS"


def test_fewer_than_eight_seeds_can_never_pass_a_full_run():
    got = verdict([row(s) for s in SEEDS[:7]])
    assert got.verdict == "FAIL" and "incomplete" in got.detail
    assert verdict([row(s) for s in SEEDS[:2]], expected=2).verdict == "PASS"  # a quick run's own count; never a result


def test_the_report_copy_of_the_checks_agrees_with_the_gate():
    for r in (row(1), row(1, eta=0.85), row(1, eta=0.84), row(1, vs_constant=1.0), row(1, vs_sah=1.3)):
        ours = BS.row_passes(r, min_eta=F.G["min_eta"], max_ci_upper=F.G["max_ratio_vs_sah_ci_upper"])
        assert ours == F.GATE_SPEC.unit_passes(r)


# -- the declaration ----------------------------------------------------------------------------------------

def test_the_spec_matches_the_gate_sentence():
    spec = F.GATE_SPEC.to_dict()
    assert gate_spec.spec_consistency_errors(spec, F.GATE) == []
    assert spec["quantifier"] == "every" and spec["unit"] == "seed" and spec["min_units"] == 8
    assert spec["model_scored"] and spec["min_seeds_full"] == 8
    assert [(c["metric"], c["op"], c["threshold"]) for c in spec["criteria"]] == [
        ("eta", ">=", 0.85), ("ratio_vs_constant_ci_upper", "<", 1.0), ("ratio_vs_sah_ci_upper", "<", 1.0)]
    assert "high_depth_complexity" in F.GATE and "0.85" in F.GATE and "near views" in F.GATE


def _yaml_values(path: Path) -> dict:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([a-z_]+):\s*([^#]+?)\s*(#.*)?$", line)
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


def test_gate_yaml_is_confirmed_and_mirrors_the_enforced_values():
    y = _yaml_values(IDEA / "configs" / "gate.yaml")
    g = json.loads((IDEA / "configs" / "near_view.json").read_text(encoding="utf-8"))["gate"]
    assert y["status"] == "confirmed" and y["confirmed_by"] == "owner" and y["confirmed_on"] == "2026-11-24"
    assert y["option"] == "1"
    text = (IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8")
    assert "CONFIRMED by the owner 2026-11-24" in text and "status: proposed" not in text.lower()
    assert "CONFIRMED" in g["status"] and "2026-11-24" in g["status"]
    for key in ("min_eta", "max_ratio_vs_fixed_plane_ci_upper", "max_ratio_vs_sah_ci_upper", "ci_level"):
        assert float(y[key]) == float(g[key])
    assert int(y["seeds_required"]) == int(g["seeds_required"]) == len(SEEDS) == 8
    assert int(y["bootstrap_seed"]) == int(g["bootstrap_seed"])
    assert y["mesh"] == g["mesh"] == "high_depth_complexity" and y["arm"] == g["arm"] == "early"
    full = json.loads((IDEA / "configs" / "near_view.json").read_text(encoding="utf-8"))["split"]["full"]
    assert float(y["near_max_deg"]) == full["band_edges_deg"][full["near_band_count"] - 1] == 6.0


def test_the_flow_declares_the_plans_run_sizes():
    full, quick = F.PIPE.params.resolve(False), F.PIPE.params.resolve(True)
    assert (full["views"], full["rays"], full["seeds"]) == (4000, 64, [1337, 2024, 7, 11, 23, 42, 99, 314])
    assert (quick["views"], quick["rays"], len(quick["seeds"])) == (240, 16, 2)
    assert full["mesh"] == "high_depth_complexity" and full["shells"] == "0.4,0.6,1,2,4,8"
    assert [s.name for s in F.PIPE.stages] == ["dataset", "split", "headroom", "train", "predict", "score", "infer_time",
                                              "summary"]


def test_every_command_kind_has_a_limit_and_a_stall_check_in_every_mode():
    limits = F.CFG["limits_s"]
    for mode in ("full", "quick", "mesh_report"):
        for kind in ("dump_poses", "collect", "audit", "train", "score_chunk", "infer_time"):
            limit, stall = limits[mode][kind]
            assert limit > 0 and 0 < stall <= limit
        assert limits[mode]["score_stage"] >= limits[mode]["score_chunk"][0]
    # about twice the estimates for the gated full run: collection 30 min and scoring 75 min (the plan), training
    # 54 min (measured 2026-11-25: 123,200 steps at 26 ms; the plan's 15 min stopped the first full run's training)
    assert limits["full"]["collect"][0] == 2 * 30 * 60 and limits["full"]["train"][0] == 2 * 54 * 60
    assert limits["full"]["score_stage"] == 2 * 75 * 60


def test_no_stage_starts_a_command_without_the_watched_runner():
    """flow_common.run and subprocess have no time limit: the stage modules must not call them."""
    for name in ("near_view_stages.py", "run_flow.py", "run_mesh_report.py"):
        text = (IDEA / "scripts" / name).read_text(encoding="utf-8")
        assert "fc.run(" not in text and "subprocess" not in text, name
    assert "run_watched" in (IDEA / "scripts" / "near_view_stages.py").read_text(encoding="utf-8")


# -- the repository's static rules, on this idea ---------------------------------------------------------------

def test_no_rule_9_pattern_in_the_scripts():
    found = r9.check_files(SCRIPTS)
    assert found == [], [(v.path.name, v.line, v.rule, v.snippet) for v in found]
    assert [v for v in r9.decorative_check(SCRIPTS) if v.path in SCRIPTS] == []


def test_integrity_static_checks_are_not_broken():
    for name in ("no-fake-data", "launcher", "verdict-matches-gate"):
        got = integrity.RUNNERS[name](IDEA)
        assert got.status != "BROKEN", (name, got)  # REVIEW = grandfathered hits in imported tools modules


def test_cpu_network_work_is_declared_and_training_is_not_on_the_list():
    spec = importlib.util.spec_from_file_location("cpu_lint", REPO / "tests" / "lint" / "test_no_cpu_network_work.py")
    lint = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lint)
    hits = lint.scan_idea(IDEA)
    assert set(hits) == {"scripts/infer_time.py"}, hits  # run-time inference only; never the trainer
    entries, problems = lint.exemptions(IDEA)
    assert problems == [] and len(entries) == 1
    for rel in hits:
        assert any(lint.covers(e["where"], rel, (IDEA / rel).read_text(encoding="utf-8")) for e in entries)
    trainer = (IDEA / "scripts" / "train_near_view.py").read_text(encoding="utf-8")
    assert "resolve_device" in trainer and "CpuTrainingRefused" in trainer


def test_the_gated_flow_refuses_another_mesh_and_the_mesh_driver_refuses_the_gated_one():
    assert F.CFG["meshes"]["high_depth_complexity"]["gated"] is True
    assert [m for m, info in F.CFG["meshes"].items() if not info["gated"]] == ["bunny", "dragon_res3"]
    for info in F.CFG["meshes"].values():
        assert (REPO / info["path"]).is_file()
