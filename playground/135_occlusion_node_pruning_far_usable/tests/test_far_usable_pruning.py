"""Pure tests for idea 135 (idea 134b: the usable-network rule plus the far-training-view test). No binary, no torch, no flow run:
numpy, the JSON configs, far_usable_core (which loads idea 134's usable_core by path), and the text and syntax of run_flow.py
(parsed, not imported, so the other ideas' flows are not loaded). Idea 100's node_core is loaded by path for the gate check."""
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

import far_usable_core as FU  # noqa: E402

CFG = json.loads((IDEA / "configs" / "far_usable_pruning.json").read_text(encoding="utf-8"))
CFG134 = json.loads((PLAYGROUND / "134_occlusion_node_pruning_usable" / "configs" / "usable_pruning.json").read_text(encoding="utf-8"))
CFG100 = json.loads((PLAYGROUND / "100_occlusion_node_pruning" / "configs" / "node_pruning.json").read_text(encoding="utf-8"))
U134 = FU.U134


def _load_by_path(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _idea100_node_core():
    return _load_by_path("idea100_node_core_for_test135", PLAYGROUND / "100_occlusion_node_pruning" / "scripts" / "node_core.py")


def _tree_of(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _function(tree: ast.Module, name: str) -> ast.FunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"no function {name}")


def _threshold(probs, tau, removable):
    """The walk's kept groups at a threshold (the fixture network's decision), and the drawn mask."""
    kept = np.asarray(probs, np.float64) >= float(tau)
    return FU.keep_mask(kept, removable)


# -- the gate: idea 100's, unchanged ------------------------------------------------------------------------------------

def test_gate_sentence_is_idea_100s_verbatim():
    assert FU.GATE == _idea100_node_core().GATE


def test_gate_spec_is_idea_100s_spec_object_by_value():
    n100 = _idea100_node_core()
    assert n100.GATE_SPEC.quantifier == "every"
    assert n100.GATE_SPEC.unit == "tier"
    assert n100.GATE_SPEC.min_units == 3


def test_readme_quotes_the_gate_verbatim():
    readme = (IDEA / "README.md").read_text(encoding="utf-8")
    assert FU.GATE in readme


# -- retry seeds: as idea 134 ------------------------------------------------------------------------------------------

def test_retry_lists_are_idea_134s():
    assert CFG["retry_seeds"] == CFG134["retry_seeds"]
    assert CFG["max_retries"] == CFG134["max_retries"] == 3


def test_attempt_seeds_original_then_fixed_retries():
    assert U134.attempt_seeds(1337, CFG["retry_seeds"], 3) == [1337, 1338, 1339, 1340]
    assert U134.attempt_seeds(7, CFG["retry_seeds"], 3) == [7, 8, 9, 10]


def test_attempt_seeds_respects_max_retries():
    assert U134.attempt_seeds(1337, CFG["retry_seeds"], 1) == [1337, 1338]
    assert U134.attempt_seeds(1337, CFG["retry_seeds"], 0) == [1337]


def test_retry_map_is_complete_and_collision_free_for_idea_100s_seeds():
    assert U134.check_retry_map(CFG100["seeds"], CFG["retry_seeds"], CFG["max_retries"]) == []


def test_check_retry_map_flags_an_original_seed_reused_as_retry():
    problems = U134.check_retry_map([1337, 1338], {"1337": [1338, 1339, 1340], "1338": [1341, 1342, 1343]}, 3)
    assert any("is an original seed" in p for p in problems)


# -- the far training views ----------------------------------------------------------------------------------------------

def _shells():
    sid = np.zeros(10, np.int64)
    sid[5], sid[9], sid[1], sid[7] = 3, 4, 5, 3
    return sid


def test_far_positions_follow_training_order_and_far_shells():
    rows = np.array([5, 3, 9, 1, 7])          # training rows, as idea 100's train stage reads them
    # far shells [3, 4, 5]: rows 5 (pos 0), 9 (pos 2), 1 (pos 3) and 7 (pos 4) are far; row 3 (shell 0) is not
    assert FU.far_training_positions(rows, _shells(), [3, 4, 5]).tolist() == [0, 2, 3, 4]


def test_far_positions_are_empty_when_no_training_pose_is_far():
    rows = np.array([3, 0, 2])
    assert FU.far_training_positions(rows, _shells(), [3, 4, 5]).size == 0


def test_far_positions_use_only_the_given_rows():
    rows = np.array([9])                       # a single training row at shell 4
    assert FU.far_training_positions(rows, _shells(), [3, 4, 5]).tolist() == [0]
    assert FU.far_training_positions(rows, _shells(), [3]).size == 0


def test_keep_mask_adds_the_non_removable_groups():
    removable = np.array([True, False, True])
    kept = np.array([[False, False, True]])
    assert FU.keep_mask(kept, removable).tolist() == [[False, True, True]]


# -- the combined verdict: both guards must pass ---------------------------------------------------------------------

REM = np.ones(6, bool)


def _mixed_views(n):
    """n views with a fixed pattern of kept groups (not degenerate: different masks, neither all kept nor all dropped)."""
    return np.array([[(v + g) % 3 == 0 for g in range(6)] for v in range(n)], bool)


def test_a_network_deciding_on_both_view_sets_is_usable():
    val = _mixed_views(4)
    far = _mixed_views(3)
    combined, v, f = FU.usable_reason(val, far, REM)
    assert (combined, v, f) == ("", "", "")


def test_fixture_keeps_every_node_on_far_views_but_decides_on_near_validation_views_is_degenerate():
    # The fixture network: a checkerboard of keep probabilities on the near validation views, every node kept (1.0) on the
    # far views. Judged on the far training views, it keeps everything: degenerate, whatever the validation views say.
    tau = 0.5
    groups = 6
    near = np.array([[1.0 if (v + g) % 2 == 0 else 0.0 for g in range(groups)] for v in range(4)])
    far = np.ones((3, groups))
    val_mask = _threshold(near, tau, REM)
    far_mask = _threshold(far, tau, REM)
    assert U134.degenerate_reason(val_mask, REM) == ""       # idea 134's validation test alone would pass it
    combined, validation, far_reason = FU.usable_reason(val_mask, far_mask, REM)
    assert validation == ""
    assert "keeps or drops everything" in far_reason
    assert combined.startswith("far training views: ")
    assert combined != ""


def test_fixture_drops_every_node_on_far_views_is_degenerate():
    tau = 0.5
    near = np.array([[1.0 if (v + g) % 2 == 0 else 0.0 for g in range(6)] for v in range(4)])
    far = np.zeros((2, 6))
    combined, validation, far_reason = FU.usable_reason(_threshold(near, tau, REM), _threshold(far, tau, REM), REM)
    assert validation == "" and far_reason != "" and combined.startswith("far training views: ")


def test_degenerate_on_validation_views_only_is_reported_as_validation():
    mask_val = np.ones((4, 6), bool)                    # keeps everything on the validation views
    far = _mixed_views(3)
    combined, validation, far_reason = FU.usable_reason(mask_val, far, REM)
    assert validation != "" and far_reason == ""
    assert combined.startswith("validation views: ")


def test_degenerate_on_both_view_sets_reports_both():
    combined, validation, far_reason = FU.usable_reason(np.ones((4, 6), bool), np.ones((3, 6), bool), REM)
    assert validation != "" and far_reason != ""
    assert "validation views: " in combined and "far training views: " in combined


def test_usable_reason_rejects_a_shape_mismatch():
    with pytest.raises(ValueError):
        FU.usable_reason(np.ones((4, 5), bool), np.ones((3, 6), bool), REM)
    with pytest.raises(ValueError):
        FU.usable_reason(np.ones((4, 6), bool), np.ones((0, 6), bool), REM)


# -- config, pins and layout ----------------------------------------------------------------------------------------------

def test_config_pins_and_tool_hash_are_empty_strings_or_hex():
    for rel, sha in CFG["pins"].items():
        assert sha == "" or (len(sha) == 64 and all(c in "0123456789abcdef" for c in sha)), rel
    sha = CFG["tool_sha256"]
    assert sha == "" or (len(sha) == 64 and all(c in "0123456789abcdef" for c in sha))


def test_config_pins_name_this_idea_and_idea_134s_usable_core():
    assert "playground/134_occlusion_node_pruning_usable/scripts/usable_core.py" in CFG["pins"]
    assert "playground/135_occlusion_node_pruning_far_usable/scripts/far_usable_core.py" in CFG["pins"]
    assert "playground/135_occlusion_node_pruning_far_usable/scripts/run_flow.py" in CFG["pins"]
    for rel in CFG["pins"]:
        assert (PLAYGROUND.parent / rel).is_file(), rel


def test_config_points_at_idea_100_and_134_files_that_exist():
    assert (PLAYGROUND.parent / CFG["idea100_flow"]).is_file()
    assert (PLAYGROUND.parent / CFG["idea100_config"]).is_file()
    assert (PLAYGROUND.parent / CFG["idea134_usable_core"]).is_file()
    assert CFG["tool"] == CFG100["tool"]


def test_stage_order_keeps_idea_100s_layout_with_train_fifth():
    tree = _tree_of(SCRIPTS / "run_flow.py")
    stages = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "STAGES" for t in node.targets):
            stages = [ast.unparse(e) for e in node.value.elts]
    assert stages is not None and len(stages) == 9
    assert stages[1] == "F100.tool_stage()"
    assert stages[2] == "F100.tree_stage()"
    assert stages[3] == "F100.labels_stage()"
    assert stages[4] == "train_stage()"  # 05_train
    assert stages[5] == "F100.masks_stage()"
    assert stages[6] == "F100.draw_stage()"
    assert stages[7] == "F100.score_stage()"
    assert stages[8] == "summary_stage()"


def test_train_stage_reads_no_held_out_cap_view():
    train = _function(_tree_of(SCRIPTS / "run_flow.py"), "train_stage")
    text = ast.unparse(train)
    assert "cap_far_rows" not in text and "cap_rows" not in text and "cap_" not in text


def test_train_stage_applies_both_guards():
    text = ast.unparse(_function(_tree_of(SCRIPTS / "run_flow.py"), "train_stage"))
    assert "usable_reason" in text and "far_training_positions" in text and "keep_mask" in text
    assert "attempt_seeds" in text and "check_retry_map" in text


def test_run_flow_writes_the_idea_100_keys_and_the_retry_record():
    text = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
    for key in ('"onnx"', '"tau"', '"train_seed"', '"retries"', '"attempts"', "node_net_seed{s}.onnx", "attempt_seed{a}",
                '"degenerate_far_training"', '"far_training_views"'):
        assert key in text, key


def test_no_random_draw_in_this_idea():
    for path in (SCRIPTS / "run_flow.py", SCRIPTS / "far_usable_core.py"):
        text = path.read_text(encoding="utf-8")
        for banned in ("np.random", "default_rng"):
            assert banned not in text, (path.name, banned)


def test_no_module_end_alias():
    for path in (SCRIPTS / "run_flow.py", SCRIPTS / "far_usable_core.py"):
        last = _tree_of(path).body[-1]
        assert not (isinstance(last, ast.Assign)), (path.name, "ends with an assignment")
    assert isinstance(_tree_of(SCRIPTS / "run_flow.py").body[-1], ast.If)


def test_run_all_launcher_names_this_flow():
    text = (IDEA / "run_all.bat").read_text(encoding="utf-8")
    assert "scripts\\run_flow.py" in text and "check_integrity.bat" in text and "exit /b %errorlevel%" in text
