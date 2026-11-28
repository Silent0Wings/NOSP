"""Idea 224 - the config's keys, pins, seeds, path ids and limits, and the folder's wording. Reads files; nothing is run.
The flow is loaded under the name run_flow_224 (a plain `import run_flow` clashes between ideas under pytest)."""
import ast
import importlib.util
import json
import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
CFG = json.loads((IDEA / "configs" / "guarded_picker.json").read_text(encoding="utf-8"))
SHA = re.compile(r"^[0-9a-f]{64}$")
STAGES = ("source", "meshes", "motion", "count", "inference", "timing", "score", "summary")
BANNED = re.compile(r"\b" + "a" + "gent", re.IGNORECASE)
sys.path.insert(0, str(IDEA / "scripts"))
import guard_core as GC  # noqa: E402


def _ints(path, floor=20000000):
    out = []

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, int) and not isinstance(v, bool) and v >= floor:
            out.append(v)
    walk(json.loads(Path(path).read_text(encoding="utf-8")))
    return set(out)


def test_config_has_the_keys_the_flow_reads():
    for key in ("gate_text", "gate_criteria", "gate_quantifier_phrase", "tool", "tool_sha256", "pins", "splits", "motion_seed", "tau",
                "safety_area_ratio", "tree_tolerance_median_pct", "tree_tolerance_mesh_pct", "pick_tolerance_median_pct",
                "pick_tolerance_mesh_pct", "pick_path_max_pct", "net", "gated_picker", "aa_ratio_max", "aa_half_width_max", "cost",
                "timing", "quick", "stage_limits", "mesh_sources", "candidates", "calibration_meshes", "idea217_reported_arm"):
        assert key in CFG, key
    assert tuple(CFG["gate_criteria"]) == GC.GATE_CRITERIA


def test_gate_is_idea_221s_gate_c_with_four_legs():
    assert CFG["tree_tolerance_median_pct"] == 1.0 and CFG["tree_tolerance_mesh_pct"] == 3.0
    assert CFG["aa_ratio_max"] == 0.015 and CFG["aa_half_width_max"] == 0.015
    assert CFG["gate_quantifier_phrase"] == "for every run" and "for every run" in CFG["gate_text"]
    old = json.loads((REPO / "playground/221_drift_picker_cautious/configs/cautious_picker.json").read_text(encoding="utf-8"))
    assert CFG["gate_criteria"] == old["gate_criteria"]


def test_pick_rule_numbers():
    assert CFG["pick_tolerance_median_pct"] == 0.5 and CFG["pick_tolerance_mesh_pct"] == 1.5 and CFG["pick_path_max_pct"] == 10.0
    assert "main session" in CFG["pick_path_note"] and "not the owner's gate" in CFG["pick_path_note"]
    assert CFG["net"]["margins"] == [0.10, 0.25, 0.50] and CFG["net"]["gaps"] == [4, 16, 32] and CFG["net"]["retries"] == 3
    assert CFG["gated_picker"]["setting"] == "mlp_ratio_h8_k0" and abs(CFG["gated_picker"]["tau"] - 0.4054651081081644) < 1e-12


def test_pins_have_the_right_form_when_filled_and_the_todo_ones_are_the_empty_ones():
    for rel, want in CFG["pins"].items():
        assert want == "" or SHA.match(want), rel
    assert CFG["tool_sha256"] == "" or SHA.match(CFG["tool_sha256"])
    assert any("nosp_x224_drift_picker.cpp" in k for k in CFG["pins"])      # the tool source is pinned (filled after the build)
    model_pins = [k for k in CFG["pins"] if "/round2/" in k]
    assert len(model_pins) == 6 and all(CFG["pins"][k] for k in model_pins)   # mlp and rf_t2_d4, three seeds each, copied from 221
    old = json.loads((REPO / "playground/221_drift_picker_cautious/configs/cautious_picker.json").read_text(encoding="utf-8"))
    assert all(old["pins"][k] == CFG["pins"][k] for k in model_pins)


def test_fresh_mesh_seeds_and_path_ids_differ_from_217_and_221():
    ms = CFG["mesh_sources"]
    mine = set(ms["held_fresh_merge_seeds"]) | set(ms["held_spare_merge_seeds"]) | {CFG["quick"]["mesh_seed"]}
    assert set(ms["held_fresh_merge_seeds"]) == {20262401, 20262402, 20262403, 20262404}
    assert set(ms["held_spare_merge_seeds"]) == {20262405, 20262406} and CFG["quick"]["mesh_seed"] == 20262411
    for rel in ("playground/217_drift_node_picker/configs/drift_picker.json",
                "playground/221_drift_picker_cautious/configs/cautious_picker.json",
                "playground/205_growth_rule_five_percent/configs/growth_rule.json",
                "playground/214_growth_rule_longer_motion/configs/longer_motion.json"):
        assert not (mine & (_ints(REPO / rel) - {CFG["motion_seed"]})), rel
    lo, hi = CFG["splits"]["held"]["path_ids"]
    assert (lo, hi) == (162, 177)
    assert GC.path_overlap_problems(range(lo, hi + 1), {"217": [(104, 145)], "221": [(146, 161)]}) == []
    quick = CFG["quick"]["path_ids"]["held"]
    assert GC.path_overlap_problems(quick, {"217": [(104, 145)], "221": [(146, 161)], "mine": [(lo, hi)]}) == []
    assert CFG["splits"]["validation"]["path_ids"] == [116, 123]


def test_quick_mode_is_small():
    q = CFG["quick"]
    assert (q["frames"], q["paths"], q["meshes"], q["repeats"], q["settings"]) == (64, 2, 2, 3, 1)


def test_stage_limits_are_twice_the_estimates():
    assert set(CFG["stage_limits"]) == set(STAGES)
    for name, v in CFG["stage_limits"].items():
        assert v["timeout_s"] == 2 * 60 * v["estimate_min"], name
    assert GC.stage_limit_problems(CFG["stage_limits"]) == []
    assert CFG["stage_limits"]["count"]["estimate_min"] == 12 and CFG["stage_limits"]["timing"]["estimate_min"] == 18


def test_stage_limits_stay_out_of_the_resume_key():
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert 'k != "stage_limits"' in flow and 'startswith("_")' in flow


def test_the_flow_loads_as_run_flow_224_and_declares_the_gate():
    spec = importlib.util.spec_from_file_location("run_flow_224", IDEA / "scripts" / "run_flow.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["run_flow_224"] = mod
    spec.loader.exec_module(mod)
    assert mod.GATE_SPEC.quantifier_phrase == "for every run"
    assert [s.name for s in mod.STAGES] == list(STAGES)
    assert mod.F221.TOOL == mod.TOOL and mod.TOOL.name == "nosp_x224_drift_picker.exe"
    assert "net" in mod.PHASES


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
