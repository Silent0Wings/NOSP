"""
Idea 94: the gate, the config and the stage list. No binaries are run; the flow module is read as text. The statistic is
idea 93's pooled_core, tested there; here only its pin and wiring. Run: pytest playground/94_pooled_culled_wide_tree/tests
"""
from __future__ import annotations

import ast
import hashlib
import json
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import wide_pooled_core as W  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_pooled_culled_wide_tree.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CFG = json.loads((IDEA / "configs" / "pooled_wide.json").read_text(encoding="utf-8"))
CFG91 = json.loads((IDEA.parent / "91_culled_buckets_wide_tree" / "configs" / "culled.json").read_text(encoding="utf-8"))


def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    assert W.GATE in PLAN.read_text(encoding="utf-8").splitlines()


def test_gate_spec_is_one_pooled_row():
    s = W.GATE_SPEC
    assert s.quantifier == "every" and s.unit == "run" and s.min_units == 1 and s.model_scored is True
    assert [(c.metric, c.op, c.threshold) for c in s.criteria] == [("median_ratio_vs_full8", "<", 1.0),
                                                                    ("ci_upper_vs_full8", "<", 1.0)]
    assert spec_consistency_errors(s.to_dict(), W.GATE) == []


def test_gate_spec_verdicts():
    good = {"unit": W.POOLED_UNIT, "median_ratio_vs_full8": 0.992, "ci_upper_vs_full8": 0.996}
    assert W.GATE_SPEC.evaluate([good], expected=1).verdict == "PASS"
    for bad in ({**good, "ci_upper_vs_full8": 1.0}, {**good, "median_ratio_vs_full8": 1.0001},
                {**good, "median_ratio_vs_full8": float("nan")}):
        assert W.GATE_SPEC.evaluate([bad], expected=1).verdict == "FAIL"


def test_config_is_idea91s_recipe_with_a_fresh_order_seed():
    assert CFG["order_seed"] == 20261124 and CFG91["order_seed"] == 20261121
    for key, value in CFG91.items():
        if key not in ("_comment", "order_seed", "pins", "shared_directions"):
            # Idea 91's flow reads some keys at import time from its own config, so none may differ.
            assert CFG[key] == value, key
    assert CFG["expected_units"] == W.UNITS_EXPECTED == 35 and CFG["hole_limit"] == 0.10


def test_config_pins_idea91s_files_idea93s_core_and_the_tool():
    pins = CFG["pins"]
    for path in (CFG["idea91_flow"], "playground/91_culled_buckets_wide_tree/scripts/culled_core.py",
                 "playground/91_culled_buckets_wide_tree/configs/culled.json", CFG["idea93_pooled_core"], CFG["tool"]):
        assert len(pins.get(path, "")) == 64, path
    for path, digest in CFG91["pins"].items():
        assert pins[path] == digest, path


def test_pins_match_the_files_on_disk():
    for path in (CFG["idea91_flow"], CFG["idea93_pooled_core"]):
        assert hashlib.sha256((REPO / path).read_bytes()).hexdigest() == CFG["pins"][path], path


def test_stage_list_and_reuse():
    text = RUN_FLOW.read_text(encoding="utf-8")
    assert ("F91.pins_stage(), tool_stage(), F91.inputs_stage(), check_stage(), F91.time_stage(), score_stage(),\n"
            "            summary_stage()") in text
    assert "ctx.decide_gate(" in text and "ctx.decide(" not in text.replace("ctx.decide_gate(", "")
    assert "F91.CFG = CFG" in text and "BUILD_BAT" not in text
    names = {n.name for n in ast.walk(ast.parse(text)) if isinstance(n, ast.FunctionDef)}
    assert {"tool_stage", "check_stage", "score_stage", "summary_stage"} <= names
