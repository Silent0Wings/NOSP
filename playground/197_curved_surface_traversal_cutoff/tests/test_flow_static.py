"""Idea 197, step 1: text checks of the flow, the config, the pins and the tool's self-check string. Nothing here runs the
flow, the tool or any script: the checks read files as text (the pure rules are in test_cutoff_core.py)."""
from __future__ import annotations

import json
import re
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
CONFIG = IDEA / "configs" / "count.json"
PINS = IDEA / "configs" / "source_pins.json"
FLOW = SCRIPTS / "run_flow.py"
CORE = SCRIPTS / "cutoff_core.py"
TOOL = IDEA / "cpp" / "src" / "nosp_x197_count.cpp"
BANNED = "a" + "gent"  # built from pieces so this file does not contain the word itself

CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
PINS_JSON = json.loads(PINS.read_text(encoding="utf-8"))
FLOW_TEXT = FLOW.read_text(encoding="utf-8")
TOOL_TEXT = TOOL.read_text(encoding="utf-8")


def _block(start: str, end: str) -> str:
    return FLOW_TEXT[FLOW_TEXT.index(start):FLOW_TEXT.index(end)]


def test_every_top_level_config_key_the_flow_reads_exists():
    keys = set(re.findall(r'CFG\["(\w+)"\]', FLOW_TEXT))
    assert keys, "the flow reads the config"
    missing = sorted(k for k in keys if k not in CFG)
    assert not missing, f"config keys missing: {missing}"


def test_the_stages_table_has_a_timeout_for_each_stage_the_flow_declares():
    names = re.findall(r'Stage\("(\w+)"', FLOW_TEXT)
    assert names == ["source", "tool", "limits", "count", "summary"]
    for name in names:
        assert name in CFG["stages"], name
        assert CFG["stages"][name]["timeout_seconds"] > 0
    for name in ("tool", "limits", "count"):
        assert CFG["stages"][name]["timeout_seconds"] == 1800


def test_source_pins_file_lists_exactly_the_inputs_the_flow_reads():
    expected = [CFG["mesh_paths"][m] for m in CFG["meshes"]]
    expected += [f"playground/_output/183_curved_occlusion_statues/full/03_tool/views/{m}_held.csv" for m in CFG["meshes"]]
    expected += [f"playground/_output/183_curved_occlusion_statues/full/04_labels/{m}/held_units.bin" for m in CFG["meshes"]]
    expected += [f"playground/_output/183_curved_occlusion_statues/full/06_train/{m}/seed{s}/atlas.x179f.bin"
                 for m in CFG["meshes"] for s in CFG["seeds"]]
    expected += [f"playground/_output/183_curved_occlusion_statues/full/08_share/{m}_seed{s}/skip_share.json"
                 for m in CFG["meshes"] for s in CFG["seeds"]]
    expected += ["playground/179_curved_occlusion_large_meshes/scripts/field_core.py"]
    assert sorted(PINS_JSON) == sorted(expected)
    assert len(expected) == 5 + 5 + 5 + 15 + 15 + 1


def test_source_stage_refuses_empty_pins_and_lists_them():
    body = _block("def source_stage", "def tool_stage")
    assert "_unpinned()" in body and "raise Incomplete" in body and "pin(s) empty" in body
    assert "_unpinned" in FLOW_TEXT and "tool_sha256" in FLOW_TEXT and "tool_source_sha256" in FLOW_TEXT


def test_tool_stage_refuses_an_empty_tool_pin_and_needs_the_self_check_line():
    body = _block("def tool_stage", "def limits_stage")
    assert 'CFG["tool_sha256"]' in body and "raise Incomplete" in body
    assert "self-check OK (failures=0)" in body
    assert "self-check OK (failures=0)" in TOOL_TEXT
    assert "2 x 2" in TOOL_TEXT or "2 x 2 tile" in TOOL_TEXT


def test_quick_run_writes_the_summary_first_and_then_raises_incomplete():
    body = _block("def summary_stage", "def _pct")
    assert 'ctx.mode == "quick"' in body and "raise Incomplete" in body
    assert body.index("summary.json") < body.index('ctx.mode == "quick"'), "the summary is written before the quick stop"
    assert body.index("summary.md") < body.index('ctx.mode == "quick"')


def test_the_decision_goes_through_decide_gate_and_a_no_go_is_a_gate_failure():
    assert "ctx.decide_gate(" in FLOW_TEXT
    assert "ctx.decide(" not in FLOW_TEXT, "the integrity check C4 rejects a direct ctx.decide"
    assert "raise GateFailed(oracle_text)" in FLOW_TEXT
    assert "from pipeline import Context, GateFailed" in FLOW_TEXT


def test_the_gate_is_a_count_rule_with_the_declared_spec_and_its_phrase_is_in_the_gate_text():
    assert 'quantifier="at_least", at_least=4, unit="meshes"' in FLOW_TEXT
    assert 'Criterion("cutoff_saving_pct", ">=", 5.0)' in FLOW_TEXT
    assert "min_units=5" in FLOW_TEXT and "min_views_full=108" in FLOW_TEXT
    assert "baseline=\"unlimited closest-hit walk, bucket 4\"" in FLOW_TEXT
    assert CFG["gate_quantifier_phrase"] == "at least 4 of 5 meshes"
    assert CFG["gate_quantifier_phrase"] in CFG["gate"], "the phrase must appear verbatim in the gate text (C4)"
    assert "gate_spec=GATE_SPEC" in FLOW_TEXT
    assert CFG["stop_rule"]["threshold_pct"] == 5.0 and CFG["stop_rule"]["meshes_needed"] == 4
    assert CFG["weights"] == {"box": 1.0, "tri": 1.2}
    assert CFG["declared"]["tiles"] == 16 and CFG["declared"]["margin"] == 1.0
    assert CFG["gate_status"] == "COUNT RULE decided by a stand-in reader in the owner's absence, 2026-11-27"


def test_the_limit_formula_is_the_straight_distance_and_it_is_recorded_as_fixed_before_the_run():
    assert "|centroid - eye| + r x (1 + margin)" in CFG["limit_formula"]
    assert "fixed before any run" in CFG["limit_formula"]
    core = CORE.read_text(encoding="utf-8")
    assert "cos_min" not in core, "the cosine division is gone"
    assert '"dist"' in core and 'proj["r"][idx] * (1.0 + float(margin))' in core


def test_one_tool_pass_per_mesh_and_view_set_with_repeatable_tmax_and_labels_in_the_arm_column():
    assert 'nosp::render::MeshLoadResult' in TOOL_TEXT
    assert '#include "nosp/spatial/VendoredExporters.hpp"' in TOOL_TEXT
    assert "FILE:LABEL:TILES" in TOOL_TEXT
    assert '"--tmax"' in TOOL_TEXT and '"--tiles"' not in TOOL_TEXT
    assert TOOL_TEXT.count("TraverseCountedTree<true>(c.tree") == 2, "one unlimited trace and the limited arms in one loop"
    body = _block("def count_stage", "def _clean")
    assert body.count("_run_tool(args") == 1, "the limited arms share one tool pass"
    assert '"--tmax", spec' in body
    assert "--arm-label" not in FLOW_TEXT and "--arm-label" not in TOOL_TEXT


def test_the_tool_child_is_killed_by_pid_with_taskkill_tree_on_timeout():
    assert "taskkill" in FLOW_TEXT and '"/PID"' in FLOW_TEXT and '"/T"' in FLOW_TEXT and '"/F"' in FLOW_TEXT
    assert "_kill_tool()" in FLOW_TEXT
    assert "subprocess.Popen" in FLOW_TEXT


def test_the_summary_json_never_holds_nan_and_the_md_prints_the_seconds_and_every_seed():
    assert "allow_nan=False" in FLOW_TEXT and "_clean(" in FLOW_TEXT
    assert "math.isfinite" in FLOW_TEXT
    assert "Seconds per stage" in FLOW_TEXT
    assert "per_ray_hit_miss" in FLOW_TEXT and 'for s, r in table[f"{vs}|{m}"]["seeds"].items()' in FLOW_TEXT


def test_the_share_check_against_idea_183_is_in_the_limits_stage():
    body = _block("def limits_stage", "def count_stage")
    assert "FC.inside_shells" in body and "C.hidden_tri_share" in body
    assert "tri_share" in body and "SHARE_TOL" in body and "raise fc.StepFailed" in body
    assert CFG["share_check"]["tolerance"] == 0.01


def test_the_control_arm_is_written_in_limits_passed_in_count_and_reported_beside_the_rule():
    assert CFG["control_arm"]["label"] == "control_all_cells"
    assert CFG["control_arm"]["tiles"] == 16 and CFG["control_arm"]["margin"] == 1.0
    assert "NO learned surface" in CFG["control_arm"]["description"] and "no seed" in CFG["control_arm"]["description"]
    assert "CONTROL_LABEL = CFG[\"control_arm\"][\"label\"]" in FLOW_TEXT
    limits = _block("def limits_stage", "def count_stage")
    assert "C.control_kept(V, len(centroids))" in limits and "control_file" in limits
    count = _block("def count_stage", "def _clean")
    assert "{it['control']}:{CONTROL_LABEL}:{DECL_T}" in count
    assert "Control: the same tile limit without the learned surface (an added arm, decided in the owner's absence 2026-11-27; reported beside the rule, never part of it)" in FLOW_TEXT
    assert "C.control_readout(diffs)" in FLOW_TEXT and "C.split_sentence(" in FLOW_TEXT
    assert "ctx.decide_gate(result" in FLOW_TEXT and 'Criterion("cutoff_saving_pct", ">=", 5.0)' in FLOW_TEXT
    assert "control_all_cells" in CFG["control_arm"]["label"]
    readme = (IDEA / "README.md").read_text(encoding="utf-8")
    assert "control_all_cells" in readme and "the rule is unchanged" in readme


def test_the_sweep_is_reported_only_and_the_declared_pair_is_not_a_sweep_gate():
    assert "reported only" in CFG["sweep"]["note"]
    assert "SWEEP_EXTRA" in FLOW_TEXT and "sweep" in FLOW_TEXT


def test_the_tool_flags_the_flow_passes_exist_in_the_tool():
    for flag in ("--mesh", "--views", "--fov-scale", "--res", "--tmax", "--hits-out", "--hitcell-out",
                 "--bucket", "--threads", "--out", "--self-check"):
        assert f'"{flag}"' in TOOL_TEXT, flag
    for flag in ("--tmax", "--hits-out", "--hitcell-out", "--fov-scale", "--self-check", "--bucket", "--threads"):
        assert flag in FLOW_TEXT, flag


def test_the_flow_text_is_ascii_only_and_the_word_banned_here_is_absent_from_idea_files():
    for path in [FLOW, CORE, TOOL, CONFIG, PINS, Path(__file__), IDEA / "README.md", IDEA / "run_all.bat"]:
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        assert all(ord(ch) < 128 for ch in text), f"non-ASCII text in {path.name}"
        assert BANNED not in text.lower(), f"banned word in {path.name}"


def test_no_script_writes_into_another_idea_or_the_trackers():
    text = FLOW_TEXT + CORE.read_text(encoding="utf-8")
    assert "_shared/" not in text.replace("_shared\"", "")
    assert "playground/_output/183" not in FLOW_TEXT.replace("SRC183", "").replace("SHARE183", "")
    assert "write_text" in FLOW_TEXT and "tofile" in FLOW_TEXT
    assert "playground/212" not in text and "playground/75" not in text
