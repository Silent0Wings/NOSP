"""Idea 225 - the flow's declarations: the gate over draws, the stages, the limits out of the resume key, the folder's wording.
The flow is loaded under the name run_flow_225 (a plain `import run_flow` clashes between ideas under pytest)."""
import ast
import importlib.util
import json
import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
CFG = json.loads((IDEA / "configs" / "confirm.json").read_text(encoding="utf-8"))
STAGES = ("source", "meshes", "motion", "inference", "timing", "score", "summary")
BANNED = re.compile(r"\b" + "a" + "gent", re.IGNORECASE)
sys.path.insert(0, str(IDEA / "scripts"))
import confirm_core as CORE  # noqa: E402

spec = importlib.util.spec_from_file_location("run_flow_225", IDEA / "scripts" / "run_flow.py")
mod = importlib.util.module_from_spec(spec)
sys.modules["run_flow_225"] = mod
spec.loader.exec_module(mod)

GOOD = {"time_vs_growth_med": 0.94, "time_vs_growth_hi": 0.96, "time_vs_engine_med": 0.80, "tree_vs_growth_med_pct": -1.8,
        "tree_vs_growth_max_mesh_pct": 0.1, "aa_ratio": 1.0016, "aa_half_width": 0.0057}


def _verdict(stats_by_draw):
    return mod.GATE_SPEC.evaluate(CORE.draw_rows(stats_by_draw), expected=3)


def test_the_flow_loads_with_the_stages_and_the_gate_over_draws():
    assert [s.name for s in mod.STAGES] == list(STAGES) and "count" not in STAGES
    assert mod.GATE_SPEC.unit == "draw" and mod.GATE_SPEC.quantifier == "every" and mod.GATE_SPEC.min_units == 3
    assert mod.GATE_SPEC.quantifier_phrase == "on every draw of the 3 draws" and mod.GATE_SPEC.quantifier_phrase in CFG["gate_text"]
    assert "draws" in mod.GATE_SPEC.quantifier_phrase
    assert mod.TOOL.name == "nosp_x224_drift_picker.exe" and mod.F224.TOOL == mod.TOOL
    assert mod.NET == (0.1, 32, 3)
    assert mod.PIPE.timed_declared == ["inference", "timing"]


def test_gate_3_of_3_passes_and_2_of_3_fails():
    r = _verdict({"A": GOOD, "B": GOOD, "C": GOOD})
    assert r.verdict == "PASS" and r.passed == 3 and r.total == 3
    r = _verdict({"A": GOOD, "B": GOOD, "C": dict(GOOD, time_vs_growth_hi=1.01)})
    assert r.verdict == "FAIL" and r.passed == 2 and r.failing_units == ("draw C",)
    assert _verdict({"A": GOOD, "B": GOOD}).verdict == "FAIL"        # a missing draw never passes


def test_each_leg_failing_in_one_draw_fails_the_gate():
    breaks = {"faster_than_growth": {"time_vs_growth_med": 1.0}, "faster_than_growth ": {"time_vs_growth_hi": 1.0},
              "below_engine_time": {"time_vs_engine_med": 1.0}, "tree_median": {"tree_vs_growth_med_pct": 1.01},
              "tree_mesh": {"tree_vs_growth_max_mesh_pct": 3.01}, "aa_ratio": {"aa_ratio": 1.016}, "aa_half": {"aa_half_width": 0.016}}
    for name, change in breaks.items():
        for bad in "ABC":
            stats = {d: (dict(GOOD, **change) if d == bad else GOOD) for d in "ABC"}
            assert _verdict(stats).verdict == "FAIL", (name, bad)


def test_the_picker_without_the_net_never_decides():
    # the gate rows are built from the net stats only; the no-net stats are reported by body_summary through _leg_table
    src = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "CORE.draw_rows(net_stats" in src and "nonet_stats" in src and "draw_rows(nonet" not in src


def test_arms_timed_per_draw_are_the_ten_and_none_dropped():
    specs = mod._arm_specs()
    assert sorted(specs) == sorted(n for n in CORE.arm_names(mod.SEEDS) if n != "perfect")
    assert not set(CORE.DROPPED_ARMS) & set(specs)
    assert all(s.endswith(":net=0.1,32,3") for n, s in specs.items() if n.startswith("picker_s"))
    assert all(":net=" not in s for n, s in specs.items() if not n.startswith("picker_s"))
    assert specs["growth"] == "growth:2.5"


def test_the_source_stage_refuses_another_setting():
    src = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "fixed_setting_problems" in src and "count_path" in src and CFG["idea224_count"].endswith("04_count/count.json")
    assert CORE.fixed_setting_problems({"picked": {"margin": 0.25, "gap": 32, "retries": 3}, "go": True}, CFG["fixed"])


def test_stage_limits_stay_out_of_the_resume_key():
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert 'k != "stage_limits"' in flow and 'startswith("_")' in flow
    assert "stage_limits" not in mod._FP_CFG and not any(k.startswith("_") for k in mod._FP_CFG)
    for name, v in CFG["stage_limits"].items():
        assert v["timeout_s"] == 2 * 60 * v["estimate_min"], name


def test_quick_mode_is_one_small_draw():
    q = CFG["quick"]
    assert (q["frames"], q["paths"], q["meshes"], q["repeats"]) == (64, 2, 2, 3)
    assert mod.PARAMS.resolve(True)["meshes"] == 2 and mod.PARAMS.resolve(False)["paths"] == 16
    assert mod.PARAMS.resolve(False)["meshes"] == 12 and mod.PARAMS.resolve(False)["repeats"] == 20


def test_no_forbidden_word_and_no_random_outside_split_or_train_functions():
    for p in IDEA.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".md", ".json", ".bat", ".cpp", ".txt"):
            assert not BANNED.search(p.read_text(encoding="utf-8", errors="ignore")), p
    for p in (IDEA / "scripts").glob("*.py"):
        text = p.read_text(encoding="utf-8")
        for fn in ast.walk(ast.parse(text)):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and not fn.name.startswith(("split", "train")):
                src = (ast.get_source_segment(text, fn) or "").replace("np.random", "")
                assert "np.random" not in (ast.get_source_segment(text, fn) or "") and "random." not in src, (p.name, fn.name)
