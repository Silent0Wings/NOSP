"""
Idea 93: the gate, the config, the pooled statistic and control, and the stage list. No binaries are run; the flow module
is read as text, and the pure rules get synthetic arrays. Run: pytest playground/93_pooled_gpu_draw/tests
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import pooled_core as P  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_pooled_gpu_draw.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CFG = json.loads((IDEA / "configs" / "pooled.json").read_text(encoding="utf-8"))
CFG92 = json.loads((IDEA.parent / "92_gpu_draw_batched" / "configs" / "batched.json").read_text(encoding="utf-8"))


def _draws(directions: int, resamples: int = 2000, seed: int = 5) -> np.ndarray:
    return np.random.default_rng(seed).integers(0, directions, size=(resamples, directions))


# -- the gate and the spec ------------------------------------------------------------------------------------------

def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    assert P.GATE in PLAN.read_text(encoding="utf-8").splitlines()


def test_gate_spec_is_one_pooled_row():
    s = P.GATE_SPEC
    assert s.quantifier == "every" and s.unit == "run" and s.min_units == 1 and s.model_scored is True
    assert [(c.metric, c.op, c.threshold) for c in s.criteria] == [("median_ratio_vs_backface", "<", 1.0),
                                                                    ("ci_upper_vs_backface", "<", 1.0)]
    assert spec_consistency_errors(s.to_dict(), P.GATE) == []


def test_gate_spec_verdicts():
    good = {"unit": P.POOLED_UNIT, "median_ratio_vs_backface": 0.985, "ci_upper_vs_backface": 0.99}
    assert P.GATE_SPEC.evaluate([good], expected=1).verdict == "PASS"
    for bad in ({**good, "ci_upper_vs_backface": 1.0}, {**good, "median_ratio_vs_backface": 1.001},
                {**good, "ci_upper_vs_backface": float("nan")}):
        assert P.GATE_SPEC.evaluate([bad], expected=1).verdict == "FAIL"
    assert P.GATE_SPEC.evaluate([], expected=1).verdict == "FAIL"


# -- the config -----------------------------------------------------------------------------------------------------

def test_config_is_idea92s_recipe_with_a_fresh_order_seed():
    assert CFG["order_seed"] == 20261123 and CFG92["order_seed"] == 20261122
    for key in ("tool", "draws", "warmup", "repeats", "seeds", "directions", "max_group", "margin", "far_shell_indices",
                "width", "height", "aa_half_width_max", "aa_ratio_max", "renderer_required", "min_meshes",
                # Idea 92's flow reads these at import time from its own config, so they must not differ.
                "source_output", "gpu_core", "mesh_adapter", "mesh_table", "mesh_config", "min_free_gb", "allow_battery"):
        assert CFG[key] == CFG92[key], key
    assert CFG["draws"] == 512 and CFG["min_meshes"] == P.UNITS_EXPECTED == 35
    assert CFG["hole_limit"] == 0.10


def test_config_pins_idea92s_flow_core_config_and_tool():
    pins = CFG["pins"]
    for path in (CFG["idea92_flow"], "playground/92_gpu_draw_batched/scripts/batched_core.py",
                 "playground/92_gpu_draw_batched/configs/batched.json", CFG["tool"]):
        assert len(pins.get(path, "")) == 64, path
    assert pins[CFG["tool"]] == CFG92["pins"][CFG["tool"]]
    for path, digest in CFG92["pins"].items():
        assert pins[path] == digest, path


# -- direction sums -------------------------------------------------------------------------------------------------

def test_direction_sums_follow_the_sorted_ids():
    ids = np.array([3, 7, 9])
    out = P.direction_sums([1.0, 2.0, 4.0, 8.0], [7, 3, 7, 9], ids)
    assert out.tolist() == [2.0, 5.0, 8.0]


def test_direction_sums_reject_a_foreign_or_missing_direction():
    with pytest.raises(ValueError):
        P.direction_sums([1.0, 2.0, 3.0], [3, 7, 11], np.array([3, 7, 9]))
    with pytest.raises(ValueError):
        P.direction_sums([1.0, 2.0], [3, 7], np.array([3, 7, 9]))
    with pytest.raises(ValueError):
        P.direction_sums([1.0], [3, 7], np.array([3, 7]))


# -- the pooled statistic -------------------------------------------------------------------------------------------

def test_pooled_median_takes_each_meshs_worst_seed_then_the_median():
    den = {m: np.ones(4) for m in ("a", "b", "c")}
    num = {"a": [np.full(4, 0.90), np.full(4, 0.95)],   # worst 0.95
           "b": [np.full(4, 0.99), np.full(4, 0.97)],   # worst 0.99
           "c": [np.full(4, 1.20), np.full(4, 0.50)]}   # worst 1.20
    out = P.pooled_median_ci(num, den, _draws(4), 0.95)
    assert out["per_mesh"] == pytest.approx({"a": 0.95, "b": 0.99, "c": 1.20})
    assert out["median"] == pytest.approx(0.99)
    # Constant per-direction ratios: every resample gives the same median.
    assert out["ci_lower"] == pytest.approx(0.99) and out["ci_upper"] == pytest.approx(0.99)
    assert out["meshes"] == 3


def test_pooled_ci_widens_with_direction_noise_and_brackets_the_point():
    rng = np.random.default_rng(1)
    den = {f"m{i}": rng.uniform(1.0, 2.0, 36) for i in range(9)}
    num = {m: [d * rng.normal(0.98, 0.03, 36), d * rng.normal(0.985, 0.03, 36)] for m, d in den.items()}
    out = P.pooled_median_ci(num, den, _draws(36), 0.95)
    assert out["ci_lower"] < out["median"] < out["ci_upper"]
    assert 0.0 < out["half_width"] < 0.05


def test_pooled_median_is_nan_on_a_bad_sum_and_rejects_mismatched_shapes():
    den = {"a": np.array([1.0, 0.0]), "b": np.array([1.0, 1.0])}
    num = {"a": [np.array([1.0, np.nan])], "b": [np.array([1.0, 1.0])]}
    assert np.isnan(P.pooled_median_ci(num, den, _draws(2), 0.95)["median"])
    with pytest.raises(ValueError):
        P.pooled_median_ci({"a": [np.ones(3)]}, {"a": np.ones(2)}, _draws(2), 0.95)
    with pytest.raises(ValueError):
        P.pooled_median_ci({"a": [np.ones(2)]}, {"b": np.ones(2)}, _draws(2), 0.95)
    with pytest.raises(ValueError):
        P.pooled_median_ci({"a": [np.ones(2)]}, {"a": np.ones(2)}, _draws(3), 0.95)


# -- the pooled control ---------------------------------------------------------------------------------------------

def test_pooled_control_limits():
    rng = np.random.default_rng(2)
    full = {f"m{i}": rng.uniform(1.0, 2.0, 36) for i in range(35)}
    near = {m: v * rng.normal(1.0, 0.002, 36) for m, v in full.items()}
    ok = P.pooled_control(near, full, _draws(36), 0.95, 0.0025, 0.005)
    assert not ok["fails"] and abs(ok["median"] - 1.0) < 0.0025
    biased = {m: v * 1.004 for m, v in full.items()}
    assert P.pooled_control(biased, full, _draws(36), 0.95, 0.0025, 0.005)["fails"]
    noisy = {m: v * rng.normal(1.0, 0.2, 36) for m, v in full.items()}
    assert P.pooled_control(noisy, full, _draws(36), 0.95, 0.0025, 0.005)["fails"]


def test_one_mesh_off_by_03_percent_no_longer_blocks():
    # Idea 92's steady case: one tiny mesh 0.3 % from 1, the rest centred. The pooled median stays near 1.
    full = {f"m{i}": np.ones(36) for i in range(35)}
    copy = {m: v.copy() for m, v in full.items()}
    copy["m0"] = copy["m0"] * 1.003
    assert not P.pooled_control(copy, full, _draws(36), 0.95, 0.0025, 0.005)["fails"]


# -- the flow, read as text -----------------------------------------------------------------------------------------

def test_stage_list_and_reuse_of_idea92():
    text = RUN_FLOW.read_text(encoding="utf-8")
    tree = ast.parse(text)
    assert ("F92.pins_stage(), tool_stage(), F92.inputs_stage(), check_stage(), F92.draw_stage(), score_stage(), "
            "summary_stage()") in text
    assert "ctx.decide_gate(" in text and "ctx.decide(" not in text.replace("ctx.decide_gate(", "")
    assert "module.CFG = CFG" in text
    assert "build_tool.bat\"" not in text and "BUILD_BAT" not in text
    names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert {"tool_stage", "check_stage", "score_stage", "summary_stage", "mesh_sums", "hole_meshes"} <= names
