"""Idea 183 step 2: static checks of the timed flow (the text of scripts/run_flow.py, gate_math.py and run_all.bat; nothing
is run). They pin the rules the owner set: stage order (with headroom), the quick run ends INCOMPLETE, every command has a
timeout and a stall check, gate.yaml is read rather than copied, the upper-end rule, the reported arms, the provenance
block, and no path trains on the CPU.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

IDEA = Path(__file__).resolve().parents[1]
SRC = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
GM_SRC = (IDEA / "scripts" / "gate_math.py").read_text(encoding="utf-8")
BAT = (IDEA / "run_all.bat").read_text(encoding="utf-8")
GATE_TEXT = (IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8")
TIMED = json.loads((IDEA / "configs" / "timed.json").read_text(encoding="utf-8"))
GATE = yaml.safe_load(GATE_TEXT)
sys.path.insert(0, str(IDEA / "scripts"))


def _stage_list() -> list:
    m = re.search(r"STAGE_ORDER = \[(.*?)\]", SRC, re.S)
    assert m, "STAGE_ORDER is missing"
    return re.findall(r'"([a-z_]+)"', m.group(1))


def test_stage_order_is_the_documented_one_with_headroom():
    assert _stage_list() == ["prepare", "source", "tool", "labels", "headroom", "train", "check", "share", "equal",
                             "widen", "timing", "profile", "screenshots", "holes", "gate"]


def test_idea_179_stage_calls_include_headroom_before_train():
    # idea 179's train stage reads headroom_rows and the share stage too: headroom must run before them
    assert '["source", "tool", "labels", "headroom", "train", "check"]' in SRC
    assert "HEAVY_STAGES" not in SRC  # the unused tuple is gone


def test_stages_run_in_that_order_in_the_code():
    anchors = ['["source", "tool", "labels", "headroom", "train", "check"]', "# -- share and equal-quality",
               "# -- widen:", "# -- timing (idea 179", "# -- profile:", "# -- screenshots:",
               "# -- reported arms", "# -- gate "]
    pos = [SRC.index(s) for s in anchors]
    assert pos == sorted(pos)


def test_quick_run_ends_incomplete_by_design():
    assert '"quick" if a.quick else "full"' in SRC
    assert "quick=quick" in SRC
    import gate_math as GM
    v, _ = GM.verdict(errors=[], incomplete=[], quick=True, gate=None)
    assert v == "INCOMPLETE"


def test_refusals_write_an_incomplete_verdict_not_nothing():
    assert "no quick run on record" in SRC
    assert 'float(proj["minutes"]) > limit' in SRC
    assert 'GM.refusal_action(existing) == "keep"' in SRC and "return 3" in SRC  # a decided verdict is kept
    assert float(TIMED["limit_minutes"]) == 180.0
    assert 'proj.get("tool_sha256") != FC_.sha256_file(RF.TOOL)' in SRC


def test_incomplete_from_idea_179_stages_is_incomplete_not_error():
    assert 'type(exc).__name__ == "Incomplete"' in SRC
    assert 'import_module("pipeline")' in SRC


def test_quick_uses_two_meshes_and_one_seed():
    assert TIMED["quick"]["meshes"] == ["armadillo", "dragon_res1"]
    assert TIMED["quick"]["seeds"] == [1337]


def test_every_command_goes_through_the_timed_runner_and_the_watch_is_refreshed():
    assert "FC_.run = timed_run" in SRC
    assert 'timeout = float(TIMED["timeouts_minutes"]' in SRC
    assert "_popen_watch(" in SRC and "stall" in SRC
    assert "WATCH.last = now" in SRC  # the stage watch cannot end the process while a command is watched
    direct = re.findall(r"subprocess\.(run|Popen)\(", SRC)
    assert len(direct) == 3, direct  # _kill (taskkill), _popen_watch (Popen), gpu_name (nvidia-smi)
    assert "timeout=30" in SRC


def test_default_log_is_inside_the_idea_output_folder():
    assert 'LOG_DIR = OUT_ROOT / "logs"' in SRC
    assert "_timed_cmd" not in SRC


def test_timeouts_cover_every_external_mode_of_idea_179_tool():
    keys = TIMED["timeouts_minutes"]
    for k in ("tool_start", "labels", "check", "timing_per_mesh_seed", "shots", "profile"):
        assert keys[k] > 0
    assert 'TIMEOUT_KEY = {' in SRC and '"time": "timing_per_mesh_seed"' in SRC


def test_thermal_rule_is_the_one_the_owner_gave():
    c = TIMED["cooldown"]
    assert c["heavy_hours"] == 2.0 and c["idle_minutes"] == 50 and c["resume_below_c"] == 47
    assert "resume_below_c" in SRC and "idle_minutes" in SRC


def test_heavy_time_is_counted_once_and_idle_is_kept_out_of_stage_seconds():
    assert "_work(mk)" in SRC and "idle_total" in SRC
    # labels and check are commands: counted by timed_run only, not again at stage level
    assert 'if sname == "train":  # in-process' in SRC
    assert "COOL.add(seconds[sname])" in SRC and SRC.count("COOL.add(") == 3  # timed_run, train, share/equal


def test_gate_is_read_not_duplicated():
    assert 'yaml.safe_load((IDEA / "configs" / "gate.yaml")' in SRC
    assert 'OPT = GATE["options"][GATE["confirmed_option"]]' in SRC
    assert 'int(OPT["at_least"])' in SRC
    assert GATE["status"] == "CONFIRMED" and GATE["confirmed_option"] == "A"
    assert GATE["options"]["A"]["at_least"] == 4 and GATE["options"]["A"]["of"] == 5
    assert '"at_least\": 4' not in SRC and "at_least=4" not in SRC
    assert '"3080"' not in SRC and "GATE[\"renderer_required\"]" in SRC


def test_upper_end_rule_is_the_largest_over_seeds():
    assert 'max(seeds[s]["hi"] for s in seeds)' in GM_SRC
    assert "expected_seeds" in GM_SRC and "expected_seeds=None if quick else len(SEEDS)" in SRC


def test_ab_check_is_idea_179s_statistic():
    assert 'import_module("flow_math")' in SRC
    assert "F179.aa_check(" in SRC
    assert "def aa_control" not in GM_SRC


def test_timed_aa_numbers_equal_the_numbers_written_in_gate_yaml():
    line = next(ln for ln in GATE_TEXT.splitlines() if ln.startswith("aa_arm:"))
    m = re.search(r"within ([\d.]+) % of 1 with half-width at most ([\d.]+) %", line)
    assert m, line
    assert abs(float(m.group(1)) / 100.0 - float(TIMED["statistics"]["aa_max_error"])) < 1e-12
    assert abs(float(m.group(2)) / 100.0 - float(TIMED["statistics"]["aa_max_halfwidth"])) < 1e-12


def test_reported_arms_are_timed_and_never_gated():
    assert 'arms.append(("stored_mask_wide"' in SRC
    assert '"stored_mask/whole"' in SRC and '"field/stored_mask_wide"' in SRC and '"stored_mask_wide/whole"' in SRC
    assert "reported[m] =" in SRC
    # the gate reads field and whole only
    assert 'GM.ratios(per["field"], per["whole"])' in SRC
    assert "stored_mask" not in SRC.split("# -- gate ")[1].split("verdict, reason")[0]


def test_provenance_block_is_passed_to_the_verdict_writer():
    assert "prov = _provenance(RF, p, seconds)" in SRC
    assert "provenance=prov" in SRC
    for key in ('"binaries": list(FC_.BINARY_LEDGER)', 'PL.code_hashes(IDEA)', 'PL._git_state()', '"hardware": PL._hardware()',
                '"stages": stages', '"gate_spec": _gate_spec()', '"units":', '"tool_sha256"'):
        assert key in SRC, key


def test_disclaimer_comes_from_gate_yaml():
    assert "GM.disclaimer(GATE)" in SRC
    assert GATE["limitation_disclaimer"].strip()


def test_no_cpu_training_path():
    assert "TG.resolve_cuda()" in SRC
    assert SRC.count("NOSP_ALLOW_CPU_TRAIN") == 2  # the check and its refusal message, nothing else
    assert "device=\"cpu\"" not in SRC and "device='cpu'" not in SRC
    assert "cpu_train" not in SRC.lower().replace("nosp_allow_cpu_train", "")


def test_quantifier_phrase_is_in_the_gate_name_that_describe_gate_reports():
    import run_flow as RFL  # light: numpy, yaml and gate_math only at module load

    assert RFL.QUANTIFIER_PHRASE == "at least 4 of 5 large self-hiding meshes"
    assert RFL.QUANTIFIER_PHRASE in RFL.GATE_NAME
    assert RFL._describe()["gate"] == RFL.GATE_NAME
    assert RFL._gate_spec()["quantifier_phrase"] == RFL.QUANTIFIER_PHRASE


def test_run_all_bat_uses_the_venv_and_forwards_quick():
    # NOSP_PY is the training venv interpreter (set by _shared/env.bat); a hard-coded path breaks the launcher check
    assert '"%NOSP_PY%" -B' in BAT and "FLOW_PY" not in BAT
    assert "--quick" in BAT and "%*" in BAT
    assert "run_flow.py" in BAT


def test_provenance_stage_entries_carry_name_status_and_code_sha256():
    # integrity classifies stages by these keys; code_sha256 = sha256(flow_sha256 + shared_sha256), as pipeline.run does
    assert '"name": k' in SRC and '"status": "ran"' in SRC
    assert '"code_sha256": code_sha' in SRC
    assert 'code_sha = hashlib.sha256((h["flow_sha256"] + h["shared_sha256"]).encode()).hexdigest()' in SRC


def test_gate_spec_declares_the_quantifier_and_the_two_criteria():
    gs = SRC[SRC.index("def _gate_spec"):SRC.index("def _describe")]
    assert 'quantifier="at_least"' in gs and "at_least=int(OPT[\"at_least\"])" in gs
    assert 'Criterion("med_whole", "<", 1.0)' in gs and 'Criterion("hi_whole", "<", 1.0)' in gs
    assert 'unit=str(GATE["unit"])' in gs and "model_scored=False" in gs
    assert "min_seeds_full=len(SEEDS)" in gs and 'min_views_full=int(FULL["held_views"])' in gs
    assert '"gate_spec": _gate_spec()' in SRC or "gate_spec\": _gate_spec()" in SRC


def test_describe_gate_is_handled_before_any_import_or_stage():
    main_text = SRC[SRC.index("def main("):SRC.index("def _run(")]
    i_describe = main_text.index("if a.describe_gate")
    assert i_describe < main_text.index("_import_stack()") < main_text.index("_run(mode, run_dir)")
    assert "return 0" in main_text[i_describe:main_text.index("mode = ", i_describe)]
    assert '"--describe-gate"' in main_text
    # the heavy modules are imported only inside _import_stack, never at module load
    top = SRC[:SRC.index("def _import_stack")]
    for heavy in ("flow_common", "pipeline", "statue_skip_share", "field_train_gpu"):
        assert f'import_module("{heavy}")' not in top and f"import {heavy}" not in top


def test_module_level_pipe_is_declared_for_the_doc_generators():
    import run_flow as RFL  # light at module load: no torch, no GPU, no folders
    from pipeline import Pipeline

    assert type(RFL.PIPE).__name__ == "Pipeline" and isinstance(RFL.PIPE, Pipeline)
    assert [s.name for s in RFL.PIPE.stages] == RFL.STAGE_ORDER == _stage_list()
    assert RFL.PIPE.gate == RFL.GATE_NAME
    spec = RFL.PIPE.gate_spec
    assert spec.quantifier == "at_least" and spec.at_least == 4 and spec.min_units == 5
    assert spec.min_seeds_full == 3 and spec.min_views_full == 108 and spec.model_scored is False
    assert [c.metric for c in spec.criteria] == ["med_whole", "hi_whole"]
    # the flow does not call PIPE.main(); the note above PIPE says why
    assert "PIPE.main()" not in SRC.split("def main(")[1].split("def _run(")[0]


def test_idea_179_is_called_not_edited():
    assert "spec_from_file_location(\"x179_run_flow\"" in SRC
    for line in SRC.splitlines():
        if "write" in line and ("S179" in line or "IDEA179" in line):
            raise AssertionError(f"writes into idea 179: {line.strip()}")
