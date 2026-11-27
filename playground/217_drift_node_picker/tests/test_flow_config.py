"""Idea 217 - the config's keys and pins, the folder's wording, and the random-draw rule. Reads files only; nothing is run."""
import ast
import json
import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
CFG = json.loads((IDEA / "configs" / "drift_picker.json").read_text(encoding="utf-8"))
SHA = re.compile(r"^[0-9a-f]{64}$")
STAGES = ("source", "meshes", "motion", "ceiling", "dump", "train_trees", "train_networks", "second_round", "count",
          "inference", "timing", "score", "summary")
BANNED = re.compile(r"\b" + "a" + "gent", re.IGNORECASE)


def test_config_has_the_keys_the_flow_reads():
    for key in ("gate_text", "gate_criteria", "gate_quantifier_phrase", "tool", "tool_sha256", "pins", "splits", "fold_seed",
                "motion_seed", "tau", "safety_area_ratio", "frame_bins", "tree_tolerance_median_pct",
                "tree_tolerance_mesh_pct", "aa_ratio_max", "aa_half_width_max", "go_rule", "cost", "arms", "timing",
                "quick", "stage_limits", "mesh_sources", "gate_option"):
        assert key in CFG, key
    for stage in STAGES:
        assert "timeout_s" in CFG["stage_limits"][stage], stage


def test_gate_is_option_c_with_the_owner_numbers():
    assert CFG["gate_option"] == "C"
    assert CFG["gate_criteria"] == ["faster_than_growth", "below_engine_time", "tree_within_tolerance",
                                    "faster_than_tau_drift", "tree_no_worse_than_tau", "aa_control_ok"]
    assert CFG["tree_tolerance_median_pct"] == 1.0 and CFG["tree_tolerance_mesh_pct"] == 3.0
    assert CFG["aa_ratio_max"] == 0.015 and CFG["aa_half_width_max"] == 0.015
    assert "decision 345" in CFG["gate_status"]
    assert "1.5" in CFG["gate_text"] or CFG["cost"]["infer_limit_us"] == 1.5


def test_tool_pins_are_filled():
    assert SHA.match(CFG["tool_sha256"])
    assert SHA.match(CFG["tool_source_184_sha256"])


def test_pins_have_the_right_form_when_filled():
    for rel, want in CFG["pins"].items():
        assert want == "" or SHA.match(want), rel
    assert SHA.match(CFG["mesh_sources"]["prepare_tool_sha256"] or "0" * 64)


def test_splits_are_the_planned_path_ids():
    assert CFG["splits"]["train"]["path_ids"] == [104, 115]
    assert CFG["splits"]["validation"]["path_ids"] == [116, 123]
    assert CFG["splits"]["held"]["path_ids"] == [124, 139]
    assert CFG["mesh_sources"]["held_mesh_count"] == 12
    assert CFG["mesh_sources"]["tri_lo"] == 80000 and CFG["mesh_sources"]["tri_hi"] == 130000


def test_held_seeds_are_not_the_seeds_of_earlier_ideas():
    earlier = set(range(20261911, 20261915)) | set(range(20261921, 20261924))
    held = set(CFG["mesh_sources"]["held_fresh_merge_seeds"])
    assert not (held & earlier)


def test_quick_mode_is_small():
    q = CFG["quick"]
    assert (q["frames"], q["paths"], q["meshes"], q["repeats"]) == (64, 2, 2, 3)


def test_quick_mode_reads_nothing_of_the_full_run():
    ms, q = CFG["mesh_sources"], CFG["quick"]
    full_seeds = set(ms["held_fresh_merge_seeds"]) | set(ms["held_spare_merge_seeds"])
    assert q["mesh_seed"] not in full_seeds and q["mesh_seed"] not in ms["retired_mesh_seeds"]
    ids = [i for split in ("train", "validation", "held") for i in q["path_ids"][split]]
    assert len(set(ids)) == len(ids) == 6 and min(ids) > 139
    assert len(q["path_ids"]["held"]) >= q["paths"]
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert 'CFG["quick"]["mesh_seed"]' in flow and "quick=True" in flow
    assert 'held_fresh_merge_seeds"])[:1]' not in flow   # the old quick draw took the first HELD seed


def test_the_seed_an_earlier_quick_run_read_is_retired():
    ms = CFG["mesh_sources"]
    assert ms["retired_mesh_seeds"] == [20261931]
    assert 20261931 not in ms["held_fresh_merge_seeds"] + ms["held_spare_merge_seeds"]
    assert ms["held_fresh_merge_seeds"] == [20261937, 20261932, 20261933, 20261934]
    assert ms["held_spare_merge_seeds"] == [20261935, 20261936]
    readme = (IDEA / "README.md").read_text(encoding="utf-8")
    assert "20261937 replaces 20261931" in readme and "## Not verified" in readme and "H1_T100k_1" in readme


def test_rerun_rule_and_library_versions_are_declared():
    assert "ONCE" in CFG["rerun_rule"] and "same config" in CFG["rerun_rule"] and "Both runs are reported" in CFG["rerun_rule"]
    assert "## Re-run rule" in (IDEA / "README.md").read_text(encoding="utf-8")
    assert CFG["tabular_versions"] == {"scikit-learn": "1.6.1", "lightgbm": "4.6.0"}
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert 'PC.version_problems(found, CFG["tabular_versions"])' in flow and '"require_versions"' in flow
    assert "require_versions" in (IDEA / "scripts" / "fit_trees.py").read_text(encoding="utf-8")


def test_summary_prints_no_decision_when_it_cannot_judge():
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "Decision: not judged (" in flow and "wiring only, not judged" in flow
    assert "power plan changed during the count" in flow
    assert "over the limit inside the frame" in flow
    assert "far above the whole update" not in flow     # the GPU sentence now follows the measured numbers


def test_run_flow_declares_the_gate_phrase_it_quantifies():
    text = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "unit=\"run\"" in text
    assert "ctx.decide_gate(" in text and "ctx.decide(" not in text
    assert "is not implemented" not in text
    for stage in STAGES:
        assert f'_stage("{stage}", body_{stage},' in text, stage


def test_calibration_meshes_are_the_eight_of_idea_205_with_pins_or_a_todo():
    meshes = CFG["calibration_meshes"]
    assert len(meshes) == CFG["mesh_sources"]["calibration_count"] == 8
    assert "C2_T100k_1" not in meshes            # dropped by idea 205's own check
    for name, v in meshes.items():
        assert v["tree"].startswith("winning_ideas/_output/205_growth_rule_five_percent/full/04_tree/" + name)
        assert v["groups"].startswith("playground/_output/205_growth_rule_five_percent/full/03_prepare/" + name)
        assert SHA.match(v["groups_sha256"]), name
        assert v["tree_sha256"] == "" or SHA.match(v["tree_sha256"]), name
    assert "TODO" in CFG["calibration_meshes_note"]


def test_sources_are_read_by_path_and_pinned_or_left_for_the_main_session():
    for key in ("idea184_flow", "idea205_flow", "idea205_state", "idea214_motion", "idea214_config", "idea194_config",
                "idea203_count", "tabular_python", "tool_184"):
        assert key in CFG, key
    for rel in (CFG["idea184_flow"], CFG["idea205_flow"], CFG["idea205_state"], CFG["idea214_motion"],
                CFG["idea214_config"], CFG["idea194_config"], CFG["idea203_count"], CFG["tool_source_184"]):
        assert rel in CFG["pins"], rel
    assert SHA.match(CFG["tool_184_sha256"])
    assert "TODO" in CFG["pins_todo"]


def test_model_sizes_stay_inside_the_plan_limits():
    arms = CFG["arms"]
    assert max(arms["rf"]["trees"]) == 8 and max(arms["rf"]["depths"]) == 6
    assert max(arms["gbt"]["trees"]) == 32 and max(arms["gbt"]["leaves"]) == 8
    assert arms["gnn"]["hidden_options"] == [8, 16] and arms["gnn"]["rounds_options"] == [1, 2]
    assert arms["mlp"]["hidden"] == [8]
    assert CFG["gated_families"] == ["rf", "gbt", "gnn"]     # the per-node network is reported only
    for family in ("rf", "gbt", "mlp", "gnn"):
        assert arms[family]["targets"] == ["choice", "ratio"], family


def test_held_spare_seeds_are_new_too():
    ms = CFG["mesh_sources"]
    seeds = ms["held_fresh_merge_seeds"] + ms["held_spare_merge_seeds"]
    assert len(set(seeds)) == len(seeds)
    earlier = set(range(20261901, 20261904)) | set(range(20261911, 20261915)) | set(range(20261921, 20261924)) | {20261246}
    assert not (set(seeds) & earlier)
    assert not (set(seeds) & set(ms["retired_mesh_seeds"]))


def test_timeouts_are_about_twice_the_estimates():
    for stage, v in CFG["stage_limits"].items():
        assert v["timeout_s"] >= 2 * 60 * v["estimate_min"] * 0.95, stage
        assert v["timeout_s"] <= 4 * 60 * v["estimate_min"], stage


def test_tool_sources_exist_and_the_build_has_no_stop():
    cpp = IDEA / "cpp"
    for name in ("nosp_x217_drift_picker.cpp", "x217_picker.cpp", "x217_picker.hpp"):
        assert (cpp / "src" / name).is_file(), name
    cmake = (cpp / "CMakeLists.txt").read_text(encoding="utf-8")
    assert "TODO" not in cmake and "x184_tree.cpp" in cmake and "src/nosp_x217_drift_picker.cpp" in cmake
    assert "build-variants\\x217" in (cpp / "build_tool.bat").read_text(encoding="utf-8")
    driver = (cpp / "src" / "nosp_x217_drift_picker.cpp").read_text(encoding="utf-8")
    for flag in ("--self-check", "--dump", "--replay-only", "--write-roots", "--infer-bench", "--arms-file", "--profile",
                 "--safety-ratio", "--growth-tau"):
        assert f'"{flag}"' in driver, flag


def test_dump_columns_of_the_flow_match_the_tool():
    driver = (IDEA / "cpp" / "src" / "nosp_x217_drift_picker.cpp").read_text(encoding="utf-8")
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "columns=arm,path,frame,cand" in driver and ",refit_sah,fresh_sah,log_ratio,own_root,covered,score" in driver
    assert '"refit_sah", "fresh_sah",' in flow and '"log_ratio", "own_root", "covered", "score"]' in flow


def _enclosing_names(tree):
    """(function name or '<module>', node) for every Attribute node in the tree."""
    out = []

    def visit(node, owner):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            owner = node.name
        if isinstance(node, ast.Attribute):
            out.append((owner, node))
        for child in ast.iter_child_nodes(node):
            visit(child, owner)

    visit(tree, "<module>")
    return out


def test_numpy_random_is_only_used_in_split_or_train_functions():
    for path in (IDEA / "scripts").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for owner, node in _enclosing_names(tree):
            value = node.value
            if node.attr == "random" and isinstance(value, ast.Name) and value.id in ("np", "numpy"):
                assert owner.startswith(("split", "train")), f"{path.name}: np.random in {owner}"


def test_the_folder_avoids_the_banned_word():
    for path in IDEA.rglob("*"):
        if not path.is_file() or "__pycache__" in path.parts or path.suffix not in (".py", ".json", ".md", ".bat", ".cpp",
                                                                                     ".hpp", ".txt"):
            continue
        text = path.read_text(encoding="utf-8")
        if path.name == "README.md":
            text = re.sub(r"<!-- idea-card:start.*?<!-- idea-card:end -->", "", text, flags=re.DOTALL)
        assert not BANNED.search(text), str(path)
