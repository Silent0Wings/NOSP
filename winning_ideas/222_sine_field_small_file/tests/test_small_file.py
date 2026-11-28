"""Idea 222: small tests, no GPU, no tool, no random numbers. The flow is loaded under the unique name run_flow_222."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]


def _load_flow():
    if "run_flow_222" not in sys.modules:
        spec = importlib.util.spec_from_file_location("run_flow_222", IDEA / "scripts" / "run_flow.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["run_flow_222"] = mod
        spec.loader.exec_module(mod)
    return sys.modules["run_flow_222"]


RF = _load_flow()
SF = RF.SF
CFG = json.loads((IDEA / "configs" / "small_file.json").read_text(encoding="utf-8"))


def _row(unit="s", ratio=1.0, upper=1.01, whole=0.8, whole_upper=0.85, file_ratio=0.003):
    return {"unit": unit, "ratio_median": ratio, "ratio_upper": upper, "whole_ratio_median": whole,
            "whole_ratio_upper": whole_upper, "file_ratio": file_ratio}


_BAD_KEYS = {"ratio": "ratio_median", "upper": "ratio_upper", "whole": "whole_ratio_median",
             "whole_upper": "whole_ratio_upper", "file_ratio": "file_ratio"}


def _rows(n_pass, **bad):
    rows = [_row(f"m{i}") for i in range(5)]
    for i in range(5 - n_pass):
        rows[i].update({_BAD_KEYS[k]: v for k, v in bad.items()})
    return rows


def test_one_statue_passes_and_fails_by_leg():
    assert SF.passes_gate(_row())
    assert not SF.passes_gate(_row(ratio=1.016))            # time against the field, median
    assert not SF.passes_gate(_row(upper=1.016))            # time against the field, upper end
    assert not SF.passes_gate(_row(ratio=1.015, upper=1.015, whole=1.0))   # whole must be below 1
    assert not SF.passes_gate(_row(whole_upper=1.0))
    assert not SF.passes_gate(_row(file_ratio=1.0))         # the file must be smaller
    assert SF.passes_gate(_row(ratio=1.015, upper=1.015))   # 1.015 itself is allowed


def test_gate_four_of_five_passes_three_of_five_fails():
    four = RF.GATE_SPEC.evaluate(_rows(4, ratio=1.2), expected=5)
    three = RF.GATE_SPEC.evaluate(_rows(3, ratio=1.2), expected=5)
    assert four.verdict == "PASS" and four.passed == 4
    assert three.verdict == "FAIL" and three.passed == 3
    assert SF.count_passing(_rows(4, ratio=1.2)) == 4


@pytest.mark.parametrize("bad", [{"ratio": 1.2}, {"whole": 1.1}, {"file_ratio": 1.5}])
def test_gate_fails_on_time_whole_or_file_size(bad):
    assert RF.GATE_SPEC.evaluate(_rows(3, **bad), expected=5).verdict == "FAIL"
    assert RF.GATE_SPEC.evaluate(_rows(4, **bad), expected=5).verdict == "PASS"


def test_skipped_triangles_never_decide():
    rows = _rows(5)
    for r in rows:
        r["extra_skip_pp"] = -9.0                           # fewer triangles skipped than the atlas: reported only
    assert RF.GATE_SPEC.evaluate(rows, expected=5).verdict == "PASS"
    assert "extra_skip_pp" not in {c.metric for c in RF.GATE_SPEC.criteria}


def test_fewer_than_five_rows_cannot_pass():
    assert RF.GATE_SPEC.evaluate(_rows(5)[:4], expected=5).verdict == "FAIL"


def test_gate_phrase_names_the_unit_statues():
    assert CFG["gate"]["phrase"] in CFG["gate"]["text"]
    assert "statues" in CFG["gate"]["phrase"]
    from gate_spec import spec_consistency_errors
    assert spec_consistency_errors(RF.GATE_SPEC.to_dict(), RF.GATE_TEXT) == []


def test_worst_seed_is_the_largest_ratio_and_largest_upper_end():
    cell = RF.GM.seed_cell({"1337": [0.9, 0.95, 1.0], "2024": [1.0, 1.02, 1.04], "7": [0.9, 0.9, 0.9]}, 50, 5, "t", 3)
    assert cell["worst_seed"] == "2024"
    assert cell["worst_median"] == pytest.approx(1.02)
    assert cell["upper_max"] >= cell["worst_median"]
    f = SF.file_cell({"1337": 5448, "2024": 5448, "7": 5448}, {"1337": 1879140, "2024": 1800000, "7": 1900000})
    assert f["worst_seed"] == "2024" and f["times_smaller"] == pytest.approx(1800000 / 5448)
    row = SF.statue_row("x", cell, cell, f)
    assert row["file_ratio"] == pytest.approx(5448 / 1800000) and row["worst_seed"] == "2024"


def test_arm_list_is_the_five_arms_and_nothing_dropped():
    names = [a["name"] for a in RF.ARMS]
    assert names == ["whole", "whole_b", "field", "field_b", "sine"]
    assert SF.arm_problems(names) == []
    assert not set(names) & set(CFG["dropped_arms"]) and not set(names) & set(SF.DROPPED_ARMS)
    assert SF.arm_problems(names + ["exact"])
    RF.AC.check_arms(RF.ARMS, RF.AA_PAIRS, RF.GATED_ARMS)


def test_no_training_or_dropped_stage():
    stages = [s.name for s in RF.STAGES]
    assert stages == ["source", "views", "fresh", "parity", "timing", "shots", "gate"]
    assert SF.stage_problems(stages) == []
    assert SF.stage_problems(stages + ["train_small"]) and SF.stage_problems(stages + ["profile"])


def test_view_seeds_differ_from_idea_218():
    v = CFG["views"]
    mine = SF.used_view_seeds(v["seed_base"], 5, 3, v["round_order_seed_base"], 3, v["bootstrap_seed"])
    theirs = RF.MC.used_view_seeds(5, 3, 3)
    old = {s for vals in theirs.values() for s in vals}
    assert not old & {s for vals in mine.values() for s in vals}
    assert SF.seed_problems(mine, {"idea 218": old}) == []
    assert SF.seed_problems(mine, {"clash": [v["seed_base"]["timed"] + 4]})       # a clash is found
    assert SF.own_overlaps(mine) == []
    assert v["seed_base"]["timed"] != RF.MC.SEED_BASE["timed"] and v["seed_base"]["quality"] != RF.MC.SEED_BASE["quality"]


def test_limits_are_twice_the_estimates():
    assert SF.limit_problems(CFG["stage_limits"]) == [] and SF.limit_problems(CFG["command_limits"]) == []
    assert SF.limit_problems({"x": {"estimate_seconds": 10, "timeout_seconds": 25}})
    assert CFG["stage_limits"]["timing"]["estimate_seconds"] == 2100
    assert set(CFG["stage_limits"]) == {s.name for s in RF.STAGES}


def test_limits_stay_out_of_the_resume_key():
    p = RF.PIPE.params.resolve(False)["config"]
    assert "stage_limits" not in p and "command_limits" not in p and "stall_seconds" not in p
    assert not any(str(k).startswith("_") for k in p)


def test_settings_equal_idea_218_and_every_pin_key_is_listed():
    assert RF._same_settings_as_218() == []
    pins = RF.PINS
    assert len(pins) == 100 and all(k.startswith("playground/_output/") for k in pins)


def test_new_files_have_no_random_calls_and_no_banned_word():
    for path in list((IDEA / "scripts").glob("*.py")) + list((IDEA / "tests").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "np.random" not in text.replace('"np.random"', "") or path.name.startswith("test_")
        assert "import " + "random" not in text
        assert "ag" + "ent" not in text.lower()
