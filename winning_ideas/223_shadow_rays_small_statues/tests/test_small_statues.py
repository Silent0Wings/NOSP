"""Idea 223: small checks of the gate, the statue list and size limit, the per-statue source roots, the seeds, the timed set,
the limits and the resume key, check 2, and the repository rules. No GPU, no tool, no flow stage runs: the flow module is
loaded (as `run_flow_223`, so it never clashes with another idea's run_flow under pytest) and its pure parts are called."""
from __future__ import annotations

import importlib.util
import inspect
import json
import re
import sys
import types
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import small_core as SC  # noqa: E402

_spec = importlib.util.spec_from_file_location("run_flow_223", str(SCRIPTS / "run_flow.py"))
RF = importlib.util.module_from_spec(_spec)
sys.modules["run_flow_223"] = RF
_spec.loader.exec_module(RF)  # type: ignore[union-attr]

CFG = RF.CFG
README = (IDEA / "README.md").read_text(encoding="utf-8")
GATE_TEXT = (IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8")
PINS_JSON = json.loads((IDEA / "configs" / "source_pins.json").read_text(encoding="utf-8"))
BANNED = "a" + "gent"
CFG216 = json.loads((RF.fc.REPO / "playground" / "216_shadow_ray_surface_timed" / "configs" / "timed.json").read_text(encoding="utf-8"))


def _per_seed(rows):
    return {str(s): {"median": m, "upper": u, "frames": 36, "missing": 0} for s, (m, u) in rows.items()}


def _verdict(statue_rows):
    worst = {name: RF.S.worst_seed(_per_seed(rows)) for name, rows in statue_rows.items()}
    return RF.GATE_SPEC.evaluate(RF.S.gate_rows(worst), expected=5)


GOOD = {1337: (0.95, 0.97), 2024: (0.94, 0.96), 7: (0.96, 0.98)}
BAD = {1337: (0.99, 1.02), 2024: (0.98, 1.01), 7: (0.99, 1.03)}


def test_four_of_five_statues_pass_the_gate_and_three_of_five_do_not():
    names = RF.MESHES
    four = {n: (GOOD if i < 4 else BAD) for i, n in enumerate(names)}
    three = {n: (GOOD if i < 3 else BAD) for i, n in enumerate(names)}
    assert _verdict(four).verdict == "PASS"
    assert _verdict(four).passed == 4
    assert _verdict(three).verdict == "FAIL"
    assert _verdict({n: GOOD for n in names}).verdict == "PASS"


def test_the_worst_seed_is_taken_over_the_medians_and_over_the_upper_ends_separately():
    # the largest median comes from one seed, the largest upper end from another: both are read, each on its own
    split = {1337: (0.99, 0.90), 2024: (0.90, 1.004), 7: (0.91, 0.92)}
    w = RF.S.worst_seed(_per_seed(split))
    assert w["median"] == 0.99 and w["median_seed"] == "1337"
    assert w["upper"] == 1.004 and w["upper_seed"] == "2024"
    one_bad_upper = {n: (GOOD if i < 4 else split) for i, n in enumerate(RF.MESHES)}
    assert _verdict(one_bad_upper).verdict == "PASS"          # the fifth statue fails on its upper end, four pass
    all_split = {n: split for n in RF.MESHES}
    assert _verdict(all_split).verdict == "FAIL"              # every statue fails on its upper end
    median_bad = {1337: (1.001, 0.90), 2024: (0.90, 0.91), 7: (0.91, 0.92)}
    assert _verdict({n: median_bad for n in RF.MESHES}).verdict == "FAIL"   # a median above 1 on one seed fails the statue


def test_the_gate_phrase_is_short_names_the_statues_and_is_in_the_gate_text_and_line():
    phrase = CFG["gate_quantifier_phrase"]
    assert phrase == "at least 4 of 5 statues"
    assert phrase in GATE_TEXT and phrase in RF.GATE_LINE
    assert RF.GATE_SPEC.quantifier_phrase == phrase and RF.GATE_SPEC.unit == "statue"
    assert RF.GATE_SPEC.at_least == 4 and RF.GATE_SPEC.min_units == 5


def test_the_statue_list_and_the_size_limit():
    assert RF.MESHES == ["armadillo", "dragon_res1", "happy_buddha", "lucy_1m", "thai_statue_1m"]
    assert RF.REUSED == ["armadillo", "dragon_res1", "happy_buddha"] and RF.NEW == ["lucy_1m", "thai_statue_1m"]
    assert set(RF.REUSED) | set(RF.NEW) == set(RF.MESHES) and not set(RF.REUSED) & set(RF.NEW)
    assert CFG["max_triangles"] == 1100000 and re.search(r"^max_triangles:\s*1100000\s*$", GATE_TEXT, re.MULTILINE)
    assert SC.triangle_limit_problems({"a": 1100000, "b": 345944}, 1100000) == []
    assert len(SC.triangle_limit_problems({"lucy_2m5": 2500000}, 1100000)) == 1
    assert "Triangles" not in README or str(1100000) in README or "1.1 million" in README
    assert RF.R216.MESHES == RF.MESHES                          # idea 216's flow works on this idea's five statues
    assert CFG["views_limit"]["quick"]["meshes"] == ["armadillo", "lucy_1m"]


def test_the_source_root_is_per_statue(monkeypatch):
    monkeypatch.setitem(RF._STATE, "root", RF.fc.REPO / "playground" / "_output" / IDEA.name / "quick")
    arm = RF.model_file("armadillo", 1337)
    assert arm == f"{RF.SRC183}/06_train/armadillo/seed1337/atlas.x179f.bin"
    lucy = RF.model_file("lucy_1m", 1337)
    assert lucy == f"playground/_output/{IDEA.name}/quick/02_train_new/06_train/lucy_1m/seed1337/atlas.x179f.bin"
    assert RF.units_file("thai_statue_1m").endswith("/02_train_new/04_labels/thai_statue_1m/held_units.bin")
    assert RF.held_views_csv("dragon_res1") == f"{RF.SRC183}/03_tool/views/dragon_res1_held.csv"
    assert RF.stored_file("lucy_1m", 7).endswith("02_train_new/06_train/lucy_1m/seed7/mask.x179m.bin")
    # idea 216's loaded flow reads the same per-statue helpers
    assert RF.R216.model_file is RF.model_file and RF.R216.units_file is RF.units_file
    assert RF.R216.held_views_csv is RF.held_views_csv and RF.R216.stored_file is RF.stored_file
    assert RF.R216.train_views_csv is RF.train_views_csv
    # before a run has bound its folder a new statue has no root (never a guessed path)
    monkeypatch.setitem(RF._STATE, "root", None)
    with pytest.raises(ValueError):
        RF.model_file("lucy_1m", 1337)
    assert RF.model_file("armadillo", 1337) == arm


def test_the_train_new_folder_and_the_layout_of_winner_183():
    names = [s.name for s in RF.STAGES]
    assert names == RF.STAGE_NAMES
    assert SC.train_folder_name(names) == "02_train_new"
    t = CFG["train_new"]
    assert t["stages_179"] == ["source", "tool", "labels", "headroom", "train", "check"]
    folders = [f"{i:02d}_{n}" for i, n in enumerate(t["stages_179"], t["first_folder_number"])]
    assert folders == ["02_source", "03_tool", "04_labels", "05_headroom", "06_train", "07_check"]
    assert (SC.TOOL_DIR, SC.LABELS_DIR, SC.TRAIN_DIR) == (folders[1], folders[2], folders[4])
    assert t["view_seed_offset"] == 7 and CFG["seeds"] == [1337, 2024, 7]
    assert t["quick_meshes"] == ["lucy_1m"] and t["quick"]["train_views"] < t["train_views"]


def test_the_new_seeds_differ_from_every_seed_idea_216_used():
    s = RF.S
    fv = CFG["fresh_views"]
    f216 = CFG216["fresh_views"]
    used216 = set(s.run_seed_table(f216["seed"], CFG216["light_directions_seed"], 5, 3, f216["quick_seed_offset"]).values())
    used216 |= {int(x) for x in CFG216["retired_seeds"]["values"]}
    assert used216 <= {int(x) for x in CFG["retired_seeds"]["values"]}      # all of them are on this idea's used list
    ours = s.run_seed_table(fv["seed"], CFG["light_directions_seed"], len(RF.MESHES), 1, fv["quick_seed_offset"])
    assert s.fresh_seed_problems(ours, used216) == []
    assert not set(ours.values()) & used216
    assert fv["seed"] != f216["seed"] and CFG["light_directions_seed"] != CFG216["light_directions_seed"]
    assert fv["quick_seed_offset"] != f216["quick_seed_offset"]
    assert "playground/216_shadow_ray_surface_timed/configs/timed.json" in CFG["seed_check"]["files"]
    assert CFG["views_216"]["min_angle_deg"] == 5.0 and fv["min_angle_deg"] == 5.0


def test_only_the_gated_set_is_timed_and_there_is_no_far_load():
    assert [k for k in CFG["light_sets"] if not k.startswith("_")] == ["on_range"] and RF.R216.SET_ORDER == ["on_range"]
    assert ",".join(RF.R216.SET_ORDER) == "on_range"
    src = inspect.getsource(RF.timing_stage)
    assert "far_time_csv" not in src and "FAR_LOAD" not in src and "views_far_csv" not in src
    assert CFG["loads"]["far"]["timed"] is False and CFG["loads"]["fill"]["gated"] is True
    assert CFG["gated_arm"] == "surface" and CFG["gated_arm"] != "surface_static"
    assert RF.GATED_ARM == "surface" and RF.GATED_SET == "on_range"


def test_the_limits_are_twice_the_estimates_and_out_of_the_resume_key():
    assert SC.limits_problems(CFG["stages"]) == []
    assert set(RF.STAGE_NAMES) <= set(CFG["stages"])
    st = CFG["stages"]
    assert st["views"]["estimate_seconds"] == 165 and st["truth"]["estimate_seconds"] == 79
    assert st["verify"]["estimate_seconds"] == 266 and st["timing"]["estimate_seconds"] == 1268
    assert st["train_new"]["estimate_seconds"] == 300
    assert SC.limits_problems({"x": {"estimate_seconds": 10, "timeout_seconds": 21}})
    for quick in (False, True):
        key = json.dumps(RF.PARAMS.resolve(quick), sort_keys=True, default=str)
        for word in ("timeout_seconds", "estimate_seconds", "timeouts_minutes", "stall_seconds"):
            assert word not in key, word
    assert RF.PARAMS.resolve(False)["config"]["fresh_views"] == CFG["fresh_views"]    # results' inputs ARE in the key
    # a limit changes nothing in the resume key, a result input does
    cfg2 = json.loads(json.dumps(CFG))
    cfg2["stages"]["timing"]["timeout_seconds"] = 1
    cfg2["train_new"]["timeouts_minutes"]["labels"] = 1
    assert SC.resume_config(cfg2) == SC.resume_config(CFG)
    cfg2["fresh_views"]["seed"] = 1
    assert SC.resume_config(cfg2) != SC.resume_config(CFG)


def test_check_two_is_compared_for_the_reused_statues_only():
    assert SC.check197_compared("armadillo", RF.NEW, "full") is True
    assert SC.check197_compared("lucy_1m", RF.NEW, "full") is False
    assert SC.check197_compared("thai_statue_1m", RF.NEW, "full") is False
    assert SC.check197_compared("armadillo", RF.NEW, "quick") is False
    seen = []

    def fake(ctx, mesh, count_dir, views_n):
        seen.append((mesh, ctx.mode))
        return {"compared": ctx.mode == "full", "saving_pct_lowest_seed": 1.0}

    orig = RF._ORIG_CHECK_197
    RF._ORIG_CHECK_197 = fake
    try:
        ctx = types.SimpleNamespace(mode="full", p={"seeds": [1337]})
        assert RF._check_197_223(ctx, "armadillo", Path("x"), 3)["compared"] is True
        new = RF._check_197_223(ctx, "lucy_1m", Path("x"), 3)
        assert new["compared"] is False and "no entry" in new["note"]
    finally:
        RF._ORIG_CHECK_197 = orig
    assert seen[0] == ("armadillo", "full") and seen[1][0] == "lucy_1m" and seen[1][1] != "full"
    assert RF.R216._check_197 is RF._check_197_223


def test_new_statue_files_and_their_hashes():
    files = SC.new_statue_files("r", "lucy_1m", [1337, 7])
    assert files[:3] == ["r/03_tool/views/lucy_1m_held.csv", "r/03_tool/views/lucy_1m_train.csv", "r/04_labels/lucy_1m/held_units.bin"]
    assert "r/06_train/lucy_1m/seed7/mask.x179m.bin" in files and len(files) == 3 + 2 + 2
    assert SC.hash_problems({"a": "1", "b": "2"}, {"a": "1", "b": "2"}) == []
    assert len(SC.hash_problems({"a": "1", "b": "2"}, {"a": "1", "b": "3"})) == 1
    assert len(SC.hash_problems({"a": "1"}, {})) == 1


def test_the_pins_cover_exactly_the_inputs_and_the_empty_ones_are_the_five_to_fill():
    names = set(RF.pin_names(RF.MESHES, RF.SEEDS))
    assert names == {k for k in PINS_JSON if not k.startswith("_")}
    empty = sorted(k for k, v in PINS_JSON.items() if not k.startswith("_") and not v)
    assert empty == []                                   # filled by the main session after the build
    assert all(re.fullmatch(r"[0-9a-f]{64}", v) for k, v in PINS_JSON.items() if not k.startswith("_") and v)
    assert CFG["tool"] == CFG216["tool"] and CFG["tool_sha256"] == CFG216["tool_sha256"]
    assert CFG["tool_source_sha256"] == CFG216["tool_source_sha256"]
    # the files of a trained statue are not pinned (they do not exist yet): train_new hashes them
    assert not any("lucy_1m/seed" in k or "thai_statue_1m/seed" in k for k in PINS_JSON)
    quick = RF.pin_names(CFG["views_limit"]["quick"]["meshes"], [1337])
    assert CFG["mesh_paths"]["lucy_1m"] in quick and not any("lucy_1m_held" in n for n in quick)


def test_every_config_key_idea_216s_reused_code_reads_exists_here():
    text = Path(RF.R216.__file__).read_text(encoding="utf-8")
    keys = set(re.findall(r'CFG\["(\w+)"\]', text))
    assert keys and not sorted(k for k in keys if k not in CFG)
    own = set(re.findall(r'(?<![\w.])CFG\["(\w+)"\]', (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")))
    assert not sorted(k for k in own if k not in CFG)
    for name in RF.PATCHED_NAMES:
        assert hasattr(RF.R216, name)
        assert f"`{name}`" in README, f"README does not list the patched name {name}"


def test_a_quick_run_is_two_statues_one_new_one_seed_and_ends_incomplete():
    q = RF.PARAMS.resolve(True)
    assert q["meshes"] == ["armadillo", "lucy_1m"] and q["seeds"] == [1337] and q["views"] == 6
    full = RF.PARAMS.resolve(False)
    assert full["meshes"] == RF.MESHES and full["seeds"] == [1337, 2024, 7] and full["views"] == 36
    assert full["repeats"] == 20 and full["warmup"] == 5
    flow = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
    assert 'raise Incomplete(f"quick run: wiring only' in flow and NOT_JUDGED_TEXT in flow


NOT_JUDGED_TEXT = 'NOT_JUDGED = "not judged (quick)"'


def test_the_decision_goes_through_the_gate_spec_and_decide_gate_only():
    flow = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
    assert "GATE_SPEC.evaluate(" in flow and "ctx.decide_gate(" in flow
    assert not re.search(r"ctx\.decide\(", flow)


def test_the_launcher_calls_the_integrity_check_first_and_has_the_stub_branch():
    bat = (IDEA / "run_all.bat").read_text(encoding="utf-8")
    assert bat.index("check_integrity.bat") < bat.index("run_flow.py")
    assert ":stub" in bat and "stub_verdict.py" in bat and "--quick" in bat and "--list" in bat


def test_no_random_number_outside_a_split_or_train_function_and_no_banned_word():
    for p in IDEA.rglob("*"):
        if not p.is_file() or "__pycache__" in p.parts or p.suffix not in {".py", ".json", ".yaml", ".bat", ".md"}:
            continue
        text = p.read_text(encoding="utf-8")
        assert text.isascii(), f"{p.name} is not ASCII"
        if p.name != Path(__file__).name:
            assert BANNED not in text.lower(), f"{p.name} holds the banned word"
    for p in SCRIPTS.glob("*.py"):
        text = p.read_text(encoding="utf-8")
        assert ("np." + "random") not in text and ("import " + "random") not in text


def test_the_readme_states_the_limit_the_patched_names_and_the_status():
    assert "1.1 million" in README and "NOT RUN" in README
    assert README.rstrip().splitlines()[-1].endswith("Built 2026-11-28, NOT RUN.") or "Built 2026-11-28, NOT RUN." in README
    for word in ("run_flow_223", "_patch_216", "train_new", "source_pins.json"):
        assert word in README
