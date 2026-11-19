"""Pure tests for idea 136 (idea 135 plus the held-out far cap views, owner decision 56). No binary, no torch, no flow run:
numpy, the JSON configs, cap_usable_core (which loads idea 135's far_usable_core, and through it idea 134's usable_core, by path),
and the text of run_flow.py (parsed, not imported, so the other ideas' flows are not loaded). Idea 100's node_core is loaded by
path for the gate check."""
from __future__ import annotations

import ast
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
SCRIPTS = IDEA / "scripts"
for _p in (PLAYGROUND / "_shared", SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import cap_usable_core as CU  # noqa: E402

CFG = json.loads((IDEA / "configs" / "cap_usable_pruning.json").read_text(encoding="utf-8"))
CFG135 = json.loads((PLAYGROUND / "135_occlusion_node_pruning_far_usable" / "configs" / "far_usable_pruning.json").read_text(encoding="utf-8"))
CFG134 = json.loads((PLAYGROUND / "134_occlusion_node_pruning_usable" / "configs" / "usable_pruning.json").read_text(encoding="utf-8"))
CFG100 = json.loads((PLAYGROUND / "100_occlusion_node_pruning" / "configs" / "node_pruning.json").read_text(encoding="utf-8"))
FU = CU.FU
U134 = CU.U134
REM = np.ones(6, bool)


def _load_by_path(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _idea100_node_core():
    return _load_by_path("idea100_node_core_for_test136", PLAYGROUND / "100_occlusion_node_pruning" / "scripts" / "node_core.py")


def _tree_of(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _function(tree: ast.Module, name: str) -> ast.FunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"no function {name}")


def _mixed_views(n):
    """n views with a fixed pattern of kept groups: not degenerate (different masks, neither all kept nor all dropped)."""
    return np.array([[(v + g) % 3 == 0 for g in range(6)] for v in range(n)], bool)


def _keep_all(n):
    return np.ones((n, 6), bool)


# -- the verdict: three view sets, all must pass --------------------------------------------------------------------------

def test_all_keep_cap_mask_fails_only_the_cap_test():
    combined, validation, far, cap = CU.usable_reason3(_mixed_views(4), _mixed_views(3), _keep_all(5), REM)
    assert validation == "" and far == ""
    assert cap != ""
    assert combined.startswith("held-out far cap views: ")
    assert "validation views" not in combined and "far training views" not in combined


def test_all_three_pass_is_usable():
    assert CU.usable_reason3(_mixed_views(4), _mixed_views(3), _mixed_views(5), REM) == ("", "", "", "")


def test_each_view_set_alone_fails_and_is_named():
    ok_v, ok_f, ok_c = _mixed_views(4), _mixed_views(3), _mixed_views(5)
    bad = _keep_all(4)
    c, v, f, k = CU.usable_reason3(bad, ok_f, ok_c, REM)
    assert v != "" and f == "" and k == "" and c.startswith("validation views: ")
    c, v, f, k = CU.usable_reason3(ok_v, bad, ok_c, REM)
    assert v == "" and f != "" and k == "" and c.startswith("far training views: ")
    c, v, f, k = CU.usable_reason3(ok_v, ok_f, np.zeros((5, 6), bool), REM)
    assert v == "" and f == "" and k != "" and c.startswith("held-out far cap views: ")


def test_all_three_failing_names_all_three_parts():
    c, v, f, k = CU.usable_reason3(_keep_all(4), _keep_all(3), _keep_all(5), REM)
    assert v != "" and f != "" and k != ""
    assert "validation views: " in c and "far training views: " in c and "held-out far cap views: " in c


def test_cap_reason_is_idea_134s_degenerate_reason():
    cap = _keep_all(5)
    _, _, _, k = CU.usable_reason3(_mixed_views(4), _mixed_views(3), cap, REM)
    assert k == U134.degenerate_reason(cap, REM)


def test_usable_reason3_rejects_a_shape_mismatch():
    with pytest.raises(ValueError):
        CU.usable_reason3(np.ones((4, 5), bool), _mixed_views(3), _mixed_views(5), REM)
    with pytest.raises(ValueError):
        CU.usable_reason3(_mixed_views(4), _mixed_views(3), np.ones((0, 6), bool), REM)
    with pytest.raises(ValueError):
        CU.usable_reason3(_mixed_views(4), _mixed_views(3), np.ones((5, 5), bool), REM)


def test_core_loads_idea_135s_far_usable_core_by_path():
    assert Path(FU.__file__).resolve() == (PLAYGROUND / "135_occlusion_node_pruning_far_usable" / "scripts" / "far_usable_core.py").resolve()
    assert U134 is FU.U134


# -- the gate: idea 100's, unchanged --------------------------------------------------------------------------------------

def test_gate_equals_idea_135s_gate():
    assert CU.GATE == FU.GATE


def test_gate_sentence_is_idea_100s_verbatim():
    assert CU.GATE == _idea100_node_core().GATE


def test_gate_spec_is_idea_100s_spec_object_by_value():
    n100 = _idea100_node_core()
    assert n100.GATE_SPEC.quantifier == "every"
    assert n100.GATE_SPEC.unit == "tier"
    assert n100.GATE_SPEC.min_units == 3


def test_declared_note_says_idea_136_keeps_the_gate_and_adds_the_cap_test():
    assert "idea 136 keeps the gate unchanged" in CU.DECLARED
    assert "held-out far cap view test" in CU.DECLARED
    assert "owner decision 56" in CU.DECLARED


def test_readme_quotes_the_gate_verbatim():
    assert CU.GATE in (IDEA / "README.md").read_text(encoding="utf-8")


# -- retry seeds: as idea 135 and idea 134 -------------------------------------------------------------------------------

def test_retry_map_matches_idea_135s():
    assert CFG["retry_seeds"] == CFG135["retry_seeds"]
    assert CFG["max_retries"] == CFG135["max_retries"] == 3


def test_retry_map_matches_idea_134s():
    assert CFG["retry_seeds"] == CFG134["retry_seeds"]
    assert CFG["max_retries"] == CFG134["max_retries"]


def test_attempt_seeds_original_then_fixed_retries():
    assert U134.attempt_seeds(1337, CFG["retry_seeds"], 3) == [1337, 1338, 1339, 1340]
    assert U134.attempt_seeds(7, CFG["retry_seeds"], 3) == [7, 8, 9, 10]


def test_retry_map_is_complete_and_collision_free_for_idea_100s_seeds():
    assert U134.check_retry_map(CFG100["seeds"], CFG["retry_seeds"], CFG["max_retries"]) == []


# -- config, pins and layout ----------------------------------------------------------------------------------------------

def test_config_pins_and_tool_hash_are_empty_strings_or_hex():
    hexset = set("0123456789abcdef")
    for rel, sha in CFG["pins"].items():
        assert sha == "" or (len(sha) == 64 and set(sha) <= hexset), rel
    sha = CFG["tool_sha256"]
    assert sha == "" or (len(sha) == 64 and set(sha) <= hexset)


def test_config_pins_name_the_scripts_and_both_cores():
    pins = set(CFG["pins"])
    assert "playground/134_occlusion_node_pruning_usable/scripts/usable_core.py" in pins
    assert "playground/135_occlusion_node_pruning_far_usable/scripts/far_usable_core.py" in pins
    assert "playground/136_occlusion_node_pruning_cap_usable/scripts/cap_usable_core.py" in pins
    assert "playground/136_occlusion_node_pruning_cap_usable/scripts/run_flow.py" in pins
    for rel in pins:
        assert (PLAYGROUND.parent / rel).is_file(), rel


def test_config_points_at_files_that_exist_and_tool_is_idea_100s():
    assert (PLAYGROUND.parent / CFG["idea100_flow"]).is_file()
    assert (PLAYGROUND.parent / CFG["idea100_config"]).is_file()
    assert (PLAYGROUND.parent / CFG["idea135_far_usable_core"]).is_file()
    assert (PLAYGROUND.parent / CFG["idea134_usable_core"]).is_file()
    assert CFG["tool"] == CFG100["tool"] == CFG135["tool"]


def test_stage_order_is_idea_100s_with_train_fifth():
    tree = _tree_of(SCRIPTS / "run_flow.py")
    stages = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "STAGES" for t in node.targets):
            stages = [ast.unparse(e) for e in node.value.elts]
    assert stages is not None and len(stages) == 9
    assert stages[1:] == ["F100.tool_stage()", "F100.tree_stage()", "F100.labels_stage()", "train_stage()",
                          "F100.masks_stage()", "F100.draw_stage()", "F100.score_stage()", "summary_stage()"]


def test_train_stage_reads_the_held_out_cap_rows_the_labels_stage_wrote():
    text = ast.unparse(_function(_tree_of(SCRIPTS / "run_flow.py"), "train_stage"))
    assert "lab['rows_cap']" in text or 'lab["rows_cap"]' in text
    assert "cap_feats" in text and "cap_probs" in text and "cap_mask" in text


def test_train_stage_applies_all_three_guards_through_usable_reason3():
    text = ast.unparse(_function(_tree_of(SCRIPTS / "run_flow.py"), "train_stage"))
    assert "usable_reason3" in text and "far_training_positions" in text and "keep_mask" in text
    assert "attempt_seeds" in text and "check_retry_map" in text and "walk_batch" in text


def test_run_flow_writes_the_idea_100_keys_and_the_retry_record():
    text = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
    for key in ('"onnx"', '"tau"', '"train_seed"', '"retries"', '"attempts"', "node_net_seed{s}.onnx", "attempt_seed{a}",
                '"degenerate_cap"', '"cap_views"', '"degenerate_far_training"', '"far_training_views"'):
        assert key in text, key


def test_run_flow_uses_the_three_part_core():
    text = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
    assert "import cap_usable_core as CU" in text
    assert "FU.usable_reason(" not in text and "CU.usable_reason(" not in text


def test_no_random_draw_in_this_idea():
    for path in (SCRIPTS / "run_flow.py", SCRIPTS / "cap_usable_core.py"):
        text = path.read_text(encoding="utf-8")
        for banned in ("np.random", "default_rng"):
            assert banned not in text, (path.name, banned)


def test_no_module_end_alias():
    for path in (SCRIPTS / "run_flow.py", SCRIPTS / "cap_usable_core.py"):
        last = _tree_of(path).body[-1]
        assert not isinstance(last, ast.Assign), (path.name, "ends with an assignment")
    assert isinstance(_tree_of(SCRIPTS / "run_flow.py").body[-1], ast.If)


def test_run_all_launcher_names_this_flow():
    text = (IDEA / "run_all.bat").read_text(encoding="utf-8")
    assert "scripts\\run_flow.py" in text and "check_integrity.bat" in text and "exit /b %errorlevel%" in text
