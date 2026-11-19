"""Pure tests for idea 134 (idea 100b, the usable-network rule). No binary, no torch, no flow run: numpy, the JSON config,
the usable_core functions, and the text of idea 100's node_core (loaded by path for the gate check) and of run_flow.py (parsed,
not imported, so the other ideas' flows are not loaded)."""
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
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import usable_core as UC  # noqa: E402

CFG = json.loads((IDEA / "configs" / "usable_pruning.json").read_text(encoding="utf-8"))
CFG100 = json.loads((PLAYGROUND / "100_occlusion_node_pruning" / "configs" / "node_pruning.json").read_text(encoding="utf-8"))


def _idea100_node_core():
    spec = importlib.util.spec_from_file_location("idea100_node_core_for_test",
                                                  PLAYGROUND / "100_occlusion_node_pruning" / "scripts" / "node_core.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# -- the gate: idea 100's, unchanged ------------------------------------------------------------------------------------

def test_gate_sentence_is_idea_100s_verbatim():
    assert UC.GATE == _idea100_node_core().GATE


def test_gate_spec_is_idea_100s_spec_object_by_value():
    n100 = _idea100_node_core()
    assert n100.GATE_SPEC.quantifier == "every"
    assert n100.GATE_SPEC.unit == "tier"
    assert n100.GATE_SPEC.min_units == 3


def test_readme_quotes_the_gate_verbatim():
    readme = (IDEA / "README.md").read_text(encoding="utf-8")
    assert UC.GATE in readme


# -- retry seeds --------------------------------------------------------------------------------------------------------

def test_attempt_seeds_original_then_fixed_retries():
    assert UC.attempt_seeds(1337, CFG["retry_seeds"], 3) == [1337, 1338, 1339, 1340]


def test_attempt_seeds_respects_max_retries():
    assert UC.attempt_seeds(1337, CFG["retry_seeds"], 1) == [1337, 1338]
    assert UC.attempt_seeds(1337, CFG["retry_seeds"], 0) == [1337]


def test_attempt_seeds_rejects_unknown_seed_and_short_list():
    with pytest.raises(ValueError):
        UC.attempt_seeds(99, CFG["retry_seeds"], 3)
    with pytest.raises(ValueError):
        UC.attempt_seeds(1337, {"1337": [1338]}, 3)


def test_config_retry_map_is_complete_and_collision_free():
    seeds = CFG100["seeds"]
    assert UC.check_retry_map(seeds, CFG["retry_seeds"], CFG["max_retries"]) == []


def test_check_retry_map_flags_missing_short_and_repeated():
    assert "seed 2024 has no retry list" in UC.check_retry_map([1337, 2024], {"1337": [1338, 1339, 1340]}, 3)
    short = UC.check_retry_map([1337], {"1337": [1338]}, 3)
    assert any("max_retries" in p for p in short)
    repeated = UC.check_retry_map([1337, 2024], {"1337": [9, 1339, 1340], "2024": [9, 2026, 2027]}, 3)
    assert any("retry seed 9 appears 2 times" in p for p in repeated)


def test_check_retry_map_flags_a_retry_that_is_an_original_seed():
    problems = UC.check_retry_map([1337, 1338], {"1337": [1338, 1339, 1340], "1338": [1341, 1342, 1343]}, 3)
    assert any("is an original seed" in p for p in problems)


# -- the usable-network guard (idea 121's rule) -------------------------------------------------------------------------

def _rem(n):
    return np.ones(n, bool)


def test_usable_mask_gives_no_reason():
    rem = np.array([True, True, True, True])
    mask = np.array([[True, False, True, True], [False, True, True, True], [True, True, False, True]])
    assert UC.degenerate_reason(mask | ~rem[None, :], rem) == ""


def test_constant_network_keeps_everything_is_degenerate():
    rem = _rem(4)
    mask = np.ones((5, 4), bool)
    assert "keeps or drops everything" in UC.degenerate_reason(mask, rem)


def test_network_dropping_every_removable_cell_is_degenerate():
    rem = np.array([True, True, False, True])
    mask = np.tile(np.array([False, False, True, False]), (4, 1))  # kept = nothing, non-removable drawn
    reason = UC.degenerate_reason(mask, rem)
    assert "complement of the removable cells" in reason


def test_same_mask_on_every_view_is_degenerate():
    rem = _rem(4)
    row = np.array([True, False, True, False])
    mask = np.tile(row, (4, 1))
    reason = UC.degenerate_reason(mask, rem)
    assert reason != ""


def test_more_than_90_percent_on_one_mask_is_degenerate():
    rem = _rem(4)
    common = np.array([True, True, False, True])
    other = np.array([True, False, True, True])
    mask = np.vstack([np.tile(common, (19, 1)), other[None, :]])  # 19 of 20 views share one mask
    assert "more than 90 %" in UC.degenerate_reason(mask, rem)


def test_guard_rejects_bad_shapes():
    with pytest.raises(ValueError):
        UC.degenerate_reason(np.ones((3, 2), bool), _rem(4))
    with pytest.raises(ValueError):
        UC.degenerate_reason(np.ones((0, 4), bool), _rem(4))


def test_first_usable_picks_first_non_degenerate_attempt():
    assert UC.first_usable(["keeps or drops everything", "", "same"]) == 1
    assert UC.first_usable(["", "x"]) == 0
    assert UC.first_usable(["a", "b", "c", "d"]) == -1


# -- config, pins and layout --------------------------------------------------------------------------------------------

def test_config_pins_and_tool_hash_are_empty_strings_or_hex():
    for rel, sha in CFG["pins"].items():
        assert sha == "" or (len(sha) == 64 and all(c in "0123456789abcdef" for c in sha)), rel
    sha = CFG["tool_sha256"]
    assert sha == "" or (len(sha) == 64 and all(c in "0123456789abcdef" for c in sha))


def test_config_points_at_idea_100_and_keeps_its_seeds():
    assert CFG["idea100_flow"] == "playground/100_occlusion_node_pruning/scripts/run_flow.py"
    assert CFG["idea100_config"] == "playground/100_occlusion_node_pruning/configs/node_pruning.json"
    assert CFG["tool"] == CFG100["tool"]
    assert set(CFG["retry_seeds"]) == {str(s) for s in CFG100["seeds"]}


def test_config_max_retries_is_three():
    assert CFG["max_retries"] == 3
    assert all(len(v) >= CFG["max_retries"] for v in CFG["retry_seeds"].values())


def _stage_calls():
    tree = ast.parse((SCRIPTS / "run_flow.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "STAGES" for t in node.targets):
            return [ast.unparse(e) for e in node.value.elts]
    raise AssertionError("no STAGES list in run_flow.py")


def test_stage_order_keeps_idea_100s_layout_with_train_fifth():
    calls = _stage_calls()
    assert len(calls) == 9
    assert calls[1] == "F100.tool_stage()"
    assert calls[2] == "F100.tree_stage()"
    assert calls[3] == "F100.labels_stage()"
    assert calls[4] == "train_stage()"  # 05_train
    assert calls[5] == "F100.masks_stage()"
    assert calls[6] == "F100.draw_stage()"
    assert calls[7] == "F100.score_stage()"
    assert calls[8] == "summary_stage()"


def test_run_flow_writes_the_idea_100_keys_and_the_retry_record():
    text = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
    for key in ('"onnx"', '"tau"', '"train_seed"', '"retries"', '"attempts"', "node_net_seed{s}.onnx", "attempt_seed{a}"):
        assert key in text, key
    # random draws stay in the training and split functions: this flow draws nothing itself
    for banned in ("np.random", "default_rng"):
        assert banned not in text


def test_usable_core_draws_nothing():
    text = (SCRIPTS / "usable_core.py").read_text(encoding="utf-8")
    assert "np.random" not in text and "default_rng" not in text
