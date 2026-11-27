"""Idea 213: text checks of the flow, the config, the pins and the gate block, and the pins list against the scene module.
Nothing here runs the flow, the tool or the GPU; the checks read files as text, and the pure rules are in
test_batch_rules.py and test_run2_paths.py."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
CONFIG = IDEA / "configs" / "many_copies_timed.json"
PINS = IDEA / "configs" / "source_pins.json"
FLOW = SCRIPTS / "run_flow.py"
README = IDEA / "README.md"
BANNED = "a" + "gent"  # built from pieces so this file does not contain the word itself
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import scenes_core as S  # noqa: E402

CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
FLOW_TEXT = FLOW.read_text(encoding="utf-8")


def _block(start: str, end: str) -> str:
    return FLOW_TEXT[FLOW_TEXT.index(start):FLOW_TEXT.index(end)]


# -- the gate ----------------------------------------------------------------------------------------------------------

def test_gate_header_is_proposed_and_the_block_comes_before_the_spec():
    assert "# PROPOSED - the owner confirms by multiple choice before the full run." in FLOW_TEXT
    assert FLOW_TEXT.index("GATE_MEAN: Dict") < FLOW_TEXT.index("GATE_SPEC = GateSpec(")


def test_gate_mean_names_the_statistic_the_baselines_the_limits_and_the_aa_rule():
    block = _block("GATE_MEAN: Dict", "GATE_BASES")
    assert '"statistic": "mean"' in block
    assert '"baselines": ["shared", "live", "tables_168"]' in block
    assert '"limit": 1.0' in block and '"aa_max_dev": 0.015' in block
    assert '"gated_arm": "shared_batch"' in block and '"worst_path_base": "live"' in block
    assert CFG["aa_ratio_max"] == 0.015  # the same 1.5 % in the config's record


def test_the_shared_leg_is_faster_or_equal_at_1_015_and_the_others_below_one():
    # Decision 322: a variant that adds a benefit is gated 'faster or equal' (within the 1.5 % tolerance) to its parent.
    assert '"shared": 1.015' in FLOW_TEXT and '"live": 1.0' in FLOW_TEXT and '"tables_168": 1.0' in FLOW_TEXT
    assert CFG["baseline_limits"] == {"shared": 1.015, "live": 1.0, "tables_168": 1.0}
    assert "def metric_limit(metric: str)" in FLOW_TEXT and "return base_limit(base)" in FLOW_TEXT
    assert 'criteria=tuple(Criterion(m, "<", metric_limit(m)) for m in GATE_METRICS)' in FLOW_TEXT
    assert 'holds = r["median"] < base_limit(base) and r["ci_hi"] < base_limit(base)' in FLOW_TEXT


def test_gate_metrics_include_the_worst_path_and_the_spec_is_every_scene_size():
    assert 'GATE_METRICS: List[str] = B.gate_metric_names(GATE_BASES) + ["worst_path_vs_live"]' in FLOW_TEXT
    assert 'quantifier="every", unit="scene size"' in FLOW_TEXT
    assert "for every scene size" in CFG["gate"].lower() and CFG["gate_quantifier_phrase"] == "For every scene size"


def test_gate_is_proposed_and_the_config_says_so():
    # the owner confirmed the gate on 2026-11-27 ("Your variant rule"): the status carries the answer, never PROPOSED again
    assert "PROPOSED" in FLOW_TEXT and CFG["gate_status"].startswith("OWNER 2026-11-27") and "Your variant rule" in CFG["gate"]
    assert CFG["gated_arm"] == "shared_batch" and CFG["baselines_gated"] == ["shared", "live", "tables_168"]


def test_gate_rows_and_decision_are_used_and_no_decide_call_is_in_the_flow():
    assert "B.gate_rows(SIZES, ratio_mean, GATE_BASES)" in FLOW_TEXT
    assert "GATE_SPEC.evaluate(rows, expected=len(SIZES))" in FLOW_TEXT
    assert not re.search(r"ctx\.decide\(", FLOW_TEXT)
    assert not re.search(r"^def decide\b", FLOW_TEXT, re.M)
    assert "ctx.decide_gate(" in FLOW_TEXT


def test_aa_control_is_checked_on_the_mean_and_the_median_and_gates_the_run():
    body = _block("def score_stage", "def _holes_table")
    # Per scene size: the mean and the median statistic each go through aa_within (see test_audit_fixes for the rule).
    assert "for size in SIZES:" in body and 'for name, by_stat in (("mean", by_mean), ("median", by_median))' in body
    assert 'per_stat[f"{name}_ok"] = B.aa_within(' in body
    summary = _block("def summary_stage", "PARAMS = Params")
    assert 'if not sc["aa"]["ok"]' in summary and "raise Incomplete" in summary


def test_quick_run_never_decides_and_raises_incomplete():
    body = _block("def summary_stage", "PARAMS = Params")
    assert 'ctx.mode == "quick"' in body and "raise Incomplete" in body
    assert body.index('ctx.mode == "quick"') < body.index("decide_gate")


def test_wins_and_worst_path_are_counted_from_the_raw_rows():
    assert "B.compare_paths(raw, GATED" in FLOW_TEXT
    assert "worst_val" in FLOW_TEXT and "B.worst_path_ratio(by_path, GATED, name)" in FLOW_TEXT


def test_no_shared_async_no_budget_four_and_the_scenes_are_mixed():
    for text in (FLOW_TEXT, CONFIG.read_text(encoding="utf-8"), README.read_text(encoding="utf-8")):
        assert "shared_async" not in text
        assert "shared_b4" not in text and "shared_batch_b4" not in text
        assert "S160_single" not in text and "S640_single" not in text
    assert CFG["scene_kind"].startswith("mixed") and CFG["read_from_209"] == ["S160"]
    assert CFG["layout_seed_640_mixed"] != 20261119  # a NEW layout seed, not idea 166's default


# -- stages, timeouts, pins ----------------------------------------------------------------------------------------------

def test_stage_names_and_timeouts_are_at_least_twice_the_estimates():
    for stage, spec in CFG["stages"].items():
        assert spec["timeout_seconds"] >= 2 * 60 * spec["estimate_minutes"], stage
    names = re.findall(r'Stage\("(\w+)"', FLOW_TEXT)
    assert names == ["source", "scenes", "tool", "parity", "timing", "score", "summary"]
    assert set(CFG["stages"]) == set(names)


def test_source_stage_refuses_empty_pins_and_lists_them():
    body = _block("def source_stage", "def _write_paths")
    assert "_unpinned()" in body and "raise Incomplete" in body and "pin(s) empty" in body
    assert "SRC_PINS: Dict[str, str] = {name: str(_SRC_PIN_VALUES.get(name, \"\")) for name in source_pin_names()}" in FLOW_TEXT
    assert "retrain" not in body and "export" not in body


def test_source_pins_file_lists_exactly_the_names_the_flow_reads():
    pins = json.loads(PINS.read_text(encoding="utf-8"))
    names = S.source_pin_names(["S160_mixed"], CFG["seeds"])
    assert sorted(pins) == sorted(names)
    assert len(names) == len(set(names)) == 7  # 3 scene files, 3 retrained networks, scenes_core.py
    assert all(value == "" or re.fullmatch(r"[0-9a-f]{64}", value) for value in pins.values())  # set by the main session


def test_the_scene_module_pins_idea_209_and_its_loader_by_path():
    assert S.SCENES_CORE_209 == "playground/209_many_copies_shared_cache_timed/scripts/scenes_core.py"
    assert S.SRC_SCENES_209.endswith("02_scenes") and S.SRC_NETS_209.endswith("04_export/T100k_1")
    assert "def load_scenes209" in (SCRIPTS / "scenes_core.py").read_text(encoding="utf-8")


def test_every_pin_is_empty_for_the_main_session_or_names_a_sha256():
    for rel, want in CFG["pins"].items():
        assert want == "" or re.fullmatch(r"[0-9a-f]{64}", want), rel
    for rel, want in list(CFG["tool_shader_pins"].items()) + list(CFG["tool_header_pins"].items()):
        assert want == "" or re.fullmatch(r"[0-9a-f]{64}", want), rel
    assert all(CFG[k] == "" or re.fullmatch(r"[0-9a-f]{64}", CFG[k]) for k in ("tool_sha256", "tool_source_sha256"))


def test_pins_of_the_tool_and_of_idea_166_149_200_168_are_present_for_their_files():
    assert all(rel in CFG["pins"] for rel in (
        "playground/166_real_scene_harness/scripts/camera_paths.py",
        "playground/166_real_scene_harness/scripts/scene_layout.py",
        "playground/200_many_copies_shared_onion/scripts/lod_core.py",
        "playground/149_gpu_resident_visibility/scripts/visibility_core.py"))


def test_idea_209_outputs_are_read_only_and_nothing_is_deleted_or_written_there():
    assert "playground/_output/209_many_copies_shared_cache_timed/full" in S.SRC_RUN_209
    assert not re.search(r"\bos\.(remove|unlink|rmdir)\b|\.unlink\(|shutil\.rmtree", FLOW_TEXT)
    assert "write_bytes" not in FLOW_TEXT


# -- the new paths, their seeds and their checks -------------------------------------------------------------------------

def test_the_scenes_stage_refuses_path_seeds_used_by_ideas_209_211_and_212():
    body = _block("def scenes_stage", "def tool_stage")
    assert "S.clashing_path_seeds(PATH_OFFSETS, USED_OFFSETS_ALL)" in body and "raise fc.StepFailed" in body
    assert 'CFG["path_seed_offsets_211_212_used"]' in FLOW_TEXT
    assert "cp.check_paths(one, lay)" in FLOW_TEXT and "s9.split_new_paths(lay, off)" in FLOW_TEXT


def test_the_seed_guard_refuses_a_clash_and_the_new_offsets_are_clear_of_all_used_ones():
    used = S.path_seeds_of(CFG["path_seed_offsets_209_used"] + CFG["path_seed_offsets_211_212_used"])
    assert S.clashing_path_seeds([8090], CFG["path_seed_offsets_209_used"] + CFG["path_seed_offsets_211_212_used"]) != []
    assert S.clashing_path_seeds(CFG["path_seeds_213"], CFG["path_seed_offsets_209_used"]
                                 + CFG["path_seed_offsets_211_212_used"]) == []
    assert not set(S.path_seeds_of(CFG["path_seeds_213"])) & set(used)


def test_twenty_seven_new_paths_named_kind_o_offset_and_apart_from_earlier_ideas():
    names = CFG["sets"][CFG["walk_set"]]
    assert len(names) == 27 and len(set(names)) == 27
    for n in names:
        assert re.fullmatch(r"[a-z]+_\d+_o\d+", n), n
    offsets = [int(o) for o in CFG["path_seeds_213"]]
    used = [int(o) for o in CFG["path_seed_offsets_209_used"]] + [int(o) for o in CFG["path_seed_offsets_211_212_used"]]
    assert offsets == [11090, 12090, 13090] and not set(offsets) & set(used)
    assert all(n.split("_o")[-1] in {str(o) for o in offsets} for n in names)


def test_the_quick_set_is_a_subset_of_the_full_set_and_timed_sizes_are_the_two_mixed_scenes():
    quick = CFG["quick"]["sets"][CFG["walk_set"]]
    assert set(quick) <= set(CFG["sets"][CFG["walk_set"]]) and len(quick) == 2
    assert CFG["sizes"] == ["S160", "S640"] and CFG["timed_sizes"] == ["S160", "S640"]
    assert "S640_mixed" in FLOW_TEXT and '"S640": "S640_mixed"' in FLOW_TEXT and 'kind"] = "mixed"' in FLOW_TEXT


def test_the_paths_are_written_into_this_runs_folder_never_into_idea_209():
    assert "ctx.stage_dir / key" in _block("def _write_paths", "def scenes_stage")


# -- arms, tool, holes -------------------------------------------------------------------------------------------------

def test_timed_arms_are_the_tool_names_and_the_batch_arm_is_timed():
    expect = {"draw_all", "draw_all_b", "obj_frustum", "obj_frustum_b", "obj_frustum_pyr", "shared", "per_copy",
              "tables_168", "shared_batch"}
    assert set(CFG["timed_arms_built"]) == expect
    assert "shared_fixed2" not in CFG["timed_arms_built"] and "shared_old_net" not in CFG["timed_arms_built"]


def test_parity_invocation_lists_tables_168_for_its_holes_and_the_replay_checks_two_arms():
    assert 'PARITY_ARMS_TOOL = "shared,shared_batch"' in FLOW_TEXT and 'HOLE_ARMS_TOOL = "shared,shared_batch,tables_168"' in FLOW_TEXT
    assert 'REPLAY_ARMS = ("shared", "shared_batch")' in FLOW_TEXT
    assert "holes pass also runs" in FLOW_TEXT or "holes pass" in FLOW_TEXT


def test_tool_path_and_names_are_idea_213_and_the_folder_is_the_mixed_one():
    assert CFG["tool"] == "build-variants/x213/bin/nosp_x213_many_copies.exe"
    assert CFG["tool_source"] == "playground/213_batched_cache_mixed_scenes/cpp/src/nosp_x213_many_copies.cpp"
    assert "x209" not in CFG["tool"] and "nosp_x209" not in FLOW_TEXT
    assert "213_shared_cache" not in json.dumps(CFG)


def test_pyramid_and_frustum_arms_map_to_the_live_names():
    assert '"obj_frustum_pyr": "live_hiz"' in FLOW_TEXT
    assert '"obj_frustum": "live_frustum"' in FLOW_TEXT


def test_self_checks_both_run_and_must_print_failures_zero():
    assert '"batch_selfcheck"' in FLOW_TEXT and '"shared_selfcheck"' in FLOW_TEXT
    assert '"BATCH_CHECK"' in FLOW_TEXT and '"SHARED_CHECK"' in FLOW_TEXT
    assert "B.selfcheck_passed(" in FLOW_TEXT


def test_the_summary_reports_the_inference_device_and_the_scope_sentence():
    assert "inference runs on the GPU" in FLOW_TEXT.lower() or "Inference runs on the GPU" in FLOW_TEXT
    assert "Scope: copies moved and rotated, uniform scale only" in FLOW_TEXT


# -- randomness, config keys, names ------------------------------------------------------------------------------------

def test_random_draws_only_inside_split_or_train_functions():
    for path in (SCRIPTS / "run_flow.py", SCRIPTS / "timed_core.py", SCRIPTS / "batch_core.py", SCRIPTS / "scenes_core.py"):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"default_rng\(|np\.random\.|random\.", text):
            head = text[:m.start()]
            defs = re.findall(r"^def (\w+)\(", head, re.M)
            assert defs and (defs[-1].startswith("split") or defs[-1].startswith("train")), (path.name, m.start())


def test_every_config_key_the_flow_reads_exists():
    used = set(re.findall(r'CFG\["(\w+)"\]', FLOW_TEXT))
    for key in used:
        assert key in CFG, key
    for first, second in re.findall(r'CFG\["(\w+)"\]\["(\w+)"\]', FLOW_TEXT):
        assert second in CFG[first], (first, second)


def test_banned_word_absent_from_idea_files():
    files = list(SCRIPTS.glob("*.py")) + [CONFIG, PINS, README, IDEA / "run_all.bat"] + list(IDEA.glob("tests/*.py"))
    files += [p for p in (IDEA / "cpp").rglob("*.*") if p.is_file()]
    for path in files:
        assert BANNED not in path.read_text(encoding="utf-8", errors="ignore").lower(), path.name


def test_full_run_refuses_while_the_gate_is_proposed_and_quick_runs_are_not_affected():
    body = _block("def source_stage", "def _write_paths")
    assert 'if ctx.mode != "quick" and CFG["gate_status"] == "PROPOSED":' in body
    assert "raise Incomplete" in body and "the owner has not confirmed the gate" in body
    assert body.index('CFG["gate_status"] == "PROPOSED"') < body.index("_unpinned()")
    assert CFG["gate_status"].startswith("OWNER 2026-11-27")  # the owner answered: "Your variant rule"


def test_network_provenance_is_built_from_the_mesh_table_paths_27_entries():
    body = _block("def source_stage", "def _write_paths")
    assert "for name in mesh_names:" in body and "_net_of(name, int(s), str(nets[str(s)]))[0]" in body
    assert 'if len(nets27) != 27:' in body
    assert '"networks_27": nets27' in body
    assert 'net, orig = _net_of(name, seed, retrained)' in FLOW_TEXT  # _mesh_table uses the same helper
    assert 'ctx.out["source"]["networks_27"]' in FLOW_TEXT
    # The 27 paths themselves: 9 meshes (the pool) x 3 seeds, each one pinned (the retrained T100k_1 in source_pins.json,
    # the eight originals of idea 149 in the config pins), all distinct.
    pool_names = sorted(S.pool())
    assert len(pool_names) == 9
    rel = []
    for seed in CFG["seeds"]:
        for name in pool_names:
            orig = f"playground/_output/149_gpu_resident_visibility/full/05_export/{name}/seed{seed}_all.x149net"
            if name == S.RIG_MESH:
                rel.append(f"{S.SRC_NETS_209}/seed{seed}_all.x149net")
            else:
                rel.append(orig)
    assert len(rel) == len(set(rel)) == 27
    pinned = set(CFG["pins"]) | set(json.loads(PINS.read_text(encoding="utf-8")))
    for path in rel:
        assert path in pinned, path


def test_batch_parity_failure_is_incomplete_not_a_step_failure():
    assert 'raise Incomplete(f"INCOMPLETE: {key}: batch parity FAIL: {problems[0]}")' in FLOW_TEXT
    assert 'raise fc.StepFailed(f"{key}: batch parity FAIL' not in FLOW_TEXT


def test_the_flow_text_is_ascii_only():
    assert FLOW_TEXT.isascii()


def test_the_flow_and_its_modules_compile_without_running_them():
    for path in (FLOW, SCRIPTS / "diagnostic.py", SCRIPTS / "batch_core.py", SCRIPTS / "scenes_core.py", SCRIPTS / "timed_core.py"):
        compile(path.read_text(encoding="utf-8"), str(path), "exec")


def test_pyflakes_finds_no_undefined_name_in_the_flow_when_it_is_installed():
    import importlib.util
    import pytest
    if importlib.util.find_spec("pyflakes") is None:
        pytest.skip("pyflakes is not installed in this environment")
    from pyflakes.api import check
    from pyflakes.reporter import Reporter
    import io
    out = io.StringIO()
    problems = check(FLOW_TEXT, str(FLOW), Reporter(out, out))
    undefined = [line for line in out.getvalue().splitlines() if "undefined name" in line]
    assert problems == 0 or not undefined, undefined


def test_no_retrain_or_scene_build_stage_is_left_in_the_stage_list():
    stages = _block("STAGES = [", "TIMED_STAGES")
    assert "retrain" not in stages and "export" not in stages
    assert "PIPE = Pipeline(" in FLOW_TEXT
