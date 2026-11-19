"""
Idea 92: the gate, the config, the draws header check and the stage list. No binaries are run, no data is read except the
plan, the config and run_flow.py as text. Run: pytest playground/92_gpu_draw_batched/tests
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import batched_core as B  # noqa: E402
from gate_spec import phrase_quantifier_class, spec_consistency_errors  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_gpu_draw_batched.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CFG = json.loads((IDEA / "configs" / "batched.json").read_text(encoding="utf-8"))


def _pass_row(i: int) -> dict:
    return {"unit": f"mesh{i:02d}", "ratio_vs_backface": 0.90, "ci_upper_vs_backface": 0.95}


def _fail_row(i: int) -> dict:
    return {"unit": f"mesh{i:02d}", "ratio_vs_backface": 1.10, "ci_upper_vs_backface": 1.05}


# -- the gate and the spec ------------------------------------------------------------------------------------------

def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    assert B.GATE in PLAN.read_text(encoding="utf-8").splitlines()


def test_gate_spec_is_at_least_31_of_35_meshes():
    s = B.GATE_SPEC
    assert s.quantifier == "at_least" and s.at_least == 31
    assert s.unit == "meshes" and s.min_units == 35 and s.model_scored is True
    assert B.AT_LEAST == 31 and B.UNITS_EXPECTED == 35
    assert [(c.metric, c.op, c.threshold) for c in s.criteria] == [("ratio_vs_backface", "<", 1.0),
                                                                    ("ci_upper_vs_backface", "<", 1.0)]


def test_gate_phrase_is_verbatim_and_states_some():
    s = B.GATE_SPEC
    assert s.quantifier_phrase == "for at least 31 of idea 89's 35 gated meshes"
    assert s.quantifier_phrase in B.GATE and B.GATE.startswith(s.quantifier_phrase)
    assert phrase_quantifier_class(s.quantifier_phrase) == "some"


def test_gate_spec_verdict_at_31_and_at_30_of_35():
    rows31 = [_pass_row(i) for i in range(31)] + [_fail_row(i) for i in range(31, 35)]
    res = B.GATE_SPEC.evaluate(rows31, expected=35)
    assert res.verdict == "PASS" and res.passed == 31 and res.total == 35
    rows30 = [_pass_row(i) for i in range(30)] + [_fail_row(i) for i in range(30, 35)]
    res = B.GATE_SPEC.evaluate(rows30, expected=35)
    assert res.verdict == "FAIL" and res.passed == 30
    # NaN in a criterion fails that unit, it never passes.
    nan_row = {**_pass_row(0), "ratio_vs_backface": float("nan")}
    assert not B.GATE_SPEC.unit_passes(nan_row)


def test_gate_unit_token_is_named_in_the_phrase():
    assert spec_consistency_errors(B.GATE_SPEC.to_dict(), B.GATE) == []


# -- the config -----------------------------------------------------------------------------------------------------

def test_config_draws_repeats_warmup_and_seed_are_the_plans():
    assert CFG["draws"] == 512
    assert CFG["repeats"] == 20 and CFG["warmup"] == 5
    assert CFG["order_seed"] == 20261122
    assert CFG["quick_repeats"] == 3
    assert CFG["seeds"] == [1337, 2024, 7] and CFG["quick_seeds"] == [1337]
    assert CFG["min_meshes"] == 35 and CFG["renderer_required"] == "RTX 3080"
    assert (CFG["width"], CFG["height"]) == (1024, 1024)
    assert (CFG["aa_half_width_max"], CFG["aa_ratio_max"]) == (0.005, 0.0025)


def test_config_names_the_x92_tool_and_pins_it():
    assert CFG["tool"] == "build-variants/x92/bin/nosp_x92_gpu_batched.exe"
    pins = CFG["pins"]
    assert len(pins["build-variants/x92/bin/nosp_x92_gpu_batched.exe"]) == 64
    assert len(pins["playground/87_gpu_draw_culled_buckets/scripts/gpu_core.py"]) == 64
    assert CFG["gpu_core"] == "playground/87_gpu_draw_culled_buckets/scripts/gpu_core.py"
    assert all(len(pins[k]) == 64 for k in (CFG["mesh_adapter"], CFG["mesh_table"]))


# -- the draws header check -------------------------------------------------------------------------------------------

def test_draws_header_check_accepts_the_asked_512():
    assert B.draws_problem({"draws": "512"}, CFG["draws"]) is None
    assert B.draws_problem({"draws": " 512 "}, CFG["draws"]) is None


def test_draws_header_check_rejects_missing_wrong_and_non_integer():
    assert "lacks draws" in B.draws_problem({"renderer": "x"}, 512)
    assert "expected 512" in B.draws_problem({"draws": "256"}, 512)
    assert "not an integer" in B.draws_problem({"draws": "many"}, 512)


# -- the stages -----------------------------------------------------------------------------------------------------

def _stage_names() -> list:
    tree = ast.parse(RUN_FLOW.read_text(encoding="utf-8"))
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Stage":
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                names.append(first.value)
    return names


def test_pipeline_has_no_draw_igpu_stage():
    names = _stage_names()
    assert names == ["pins", "build", "inputs", "draw", "score", "summary"]
    source = RUN_FLOW.read_text(encoding="utf-8")
    assert "draw_igpu" not in source
    assert "--no-discrete" not in source


def test_flow_passes_the_draws_option_to_the_tool():
    source = RUN_FLOW.read_text(encoding="utf-8")
    assert '"--draws", str(int(CFG["draws"]))' in source
    assert "B.draws_problem(header, int(CFG[\"draws\"]))" in source


# -- GPU time against CPU submission time (audit S1) ---------------------------------------------------------------------

def test_cpu_path_sits_beside_the_draw_file():
    assert B.cpu_path(Path("out/m/run_draw.csv")) == Path("out/m/run_cpu.csv")
    with pytest.raises(ValueError):
        B.cpu_path(Path("out/m/run_upload.csv"))


def test_submission_bound_flags_a_gpu_waiting_on_the_cpu():
    assert B.submission_bound(1050.0, 1000.0)
    assert not B.submission_bound(2000.0, 1000.0)
    assert not B.submission_bound(float("nan"), 1000.0)


def test_full_arm_medians_read_both_files(tmp_path):
    draw = tmp_path / "run_draw.csv"
    draw.write_text("# draws=512\nview,entry,arm,kept_triangles,median_ns,min_ns\n1,-1,full,10,4.0,3.0\n"
                    "2,-1,full,10,6.0,5.0\n1,-1,backface,8,3.0,2.0\n", encoding="utf-8")
    (tmp_path / "run_cpu.csv").write_text("view,arm,cpu_ns\n1,full,2.0\n2,full,2.0\n", encoding="utf-8")
    assert B.full_arm_medians(draw, B.cpu_path(draw)) == (5.0, 2.0)
