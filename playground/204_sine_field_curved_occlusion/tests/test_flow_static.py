"""Idea 204: text checks of the flow, the configs, the pins and the folder. Nothing here runs the flow, the GPU or a
training; the checks read files as text."""
from __future__ import annotations

import json
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
CONFIG = json.loads((IDEA / "configs" / "sine.json").read_text(encoding="utf-8"))
PINS = json.loads((IDEA / "configs" / "source_pins.json").read_text(encoding="utf-8"))
FLOW = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
BANNED = "a" + "gent"  # built from pieces so this file does not contain the word itself


def test_config_keys_are_present():
    for key in ("gate", "gate_status", "gate_min_pp", "gate_max_cost_ratio", "gate_at_least", "gate_of", "meshes",
                "seeds", "selection_seed", "validation_views", "reproduction_tolerance", "sizes", "planned_size", "w0",
                "lr_by_w0", "max_epochs", "patience", "batch_views", "kappa", "budget_B", "p95_cap", "p99_cap",
                "inference", "quick", "stages", "parent_183", "tier_limit_179", "train_estimate_hours"):
        assert key in CONFIG, key
    assert "lr" not in CONFIG
    assert CONFIG["gate_status"] == "COUNT RULE decided by a stand-in reader in the owner's absence, 2026-11-27"
    assert CONFIG["meshes"] == ["armadillo", "happy_buddha", "lucy_2m5", "thai_statue_2m5", "dragon_res1"]
    assert CONFIG["seeds"] == [1337, 2024, 7]
    assert CONFIG["sizes"]["2x32"] == [32, 32] and CONFIG["planned_size"] == "2x32"
    assert CONFIG["w0"] == [10.0, 30.0]
    assert CONFIG["lr_by_w0"]["10"] == [0.0003] and CONFIG["lr_by_w0"]["30"] == [0.0003, 0.0001]
    assert CONFIG["budget_B"] == 0.0025
    assert CONFIG["gate_min_pp"] == 5.0 and CONFIG["gate_max_cost_ratio"] == 2.0
    assert CONFIG["max_epochs"] == 400
    assert CONFIG["reproduction_tolerance"] == 0.0005


def test_the_train_limit_and_estimate():
    assert CONFIG["stages"]["train"]["timeout_seconds"] == 30000  # raised 2026-11-27 with the resumed run
    assert CONFIG["train_estimate_hours"] == 2


def test_every_stage_has_a_timeout():
    for stage in ("source", "train", "score", "inference", "summary"):
        assert CONFIG["stages"][stage]["timeout_seconds"] > 0


def test_the_gate_text_reads_the_validation_views():
    assert "VALIDATION" in CONFIG["gate"]
    assert "A count, not a winner" in CONFIG["gate"]


def test_pins_are_declared_for_every_statue_input():
    keys = [k for k in PINS if not k.startswith("_")]
    assert all(not k.startswith("/") for k in keys)
    atlas = [k for k in keys if k.endswith("atlas.x179f.bin")]
    assert len(atlas) == 15
    assert all("seed" in k for k in atlas)


def test_the_flow_refuses_a_cpu_switch_and_ends_through_the_pipeline():
    assert "refuse_cpu_training_env()" in FLOW
    assert "PIPE.main()" in FLOW
    assert "Incomplete" in FLOW and "BLOCKED" in FLOW


def test_the_flow_never_falls_back_to_the_cpu_for_training():
    assert "resolve_cuda()" in FLOW
    assert "cpu_fallback" not in FLOW


def test_the_flow_resumes_per_mesh_and_guards_convergence():
    assert "ctx.done_list()" in FLOW
    assert "done.mark(mesh" in FLOW
    assert "not converged" in FLOW


def test_the_flow_reproduces_183_before_any_comparison():
    assert "does not reproduce 183's record" in FLOW
    assert "load_equal(" in FLOW


def test_the_go_rule_reads_the_validation_matched_arm():
    assert "sine_matched_validation" in FLOW
    assert "matched on held views: a description, not used by the go rule" in FLOW


def test_the_flow_decides_through_the_gate_spec_and_says_a_count_is_not_a_winner():
    assert "decide_gate(" in FLOW
    assert "ctx.decide(" not in FLOW
    assert "must not be graduated" in FLOW


def test_the_flow_does_not_import_another_ideas_flow():
    assert "import run_flow" not in FLOW
    assert "from run_flow" not in FLOW


def test_the_folder_has_no_banned_word():
    for path in IDEA.rglob("*"):
        if path.is_file() and path.suffix in {".py", ".md", ".json", ".bat"}:
            text = path.read_text(encoding="utf-8").lower()
            if path.name == "README.md" and "<!-- idea-card:start" in text and "<!-- idea-card:end -->" in text:
                # the generated card is written from doc/ideas/catalog.json, not in this folder
                text = text.split("<!-- idea-card:start")[0] + text.split("<!-- idea-card:end -->", 1)[1]
            assert BANNED not in text, str(path)


def test_run_all_bat_exists_and_calls_the_flow():
    bat = (IDEA / "run_all.bat").read_text(encoding="utf-8")
    assert "run_flow.py" in bat and "check_integrity.bat" in bat
