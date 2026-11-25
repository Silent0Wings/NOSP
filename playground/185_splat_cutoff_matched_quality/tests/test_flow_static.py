"""Static checks of the flow text (nothing is run): batch call, stage declarations, GPU-only training,
no write outside the output folder, and the gate numbers."""
from __future__ import annotations

import json
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
BAT = (IDEA / "run_all.bat").read_text(encoding="utf-8")
FLOW_SRC = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
TRAIN_SRC = (IDEA / "scripts" / "train_pinball.py").read_text(encoding="utf-8")
FLOW = json.loads((IDEA / "configs" / "flow.json").read_text(encoding="utf-8"))
GATE = json.loads((IDEA / "configs" / "gate.json").read_text(encoding="utf-8"))


def test_batch_uses_the_venv_interpreter_with_dash_b():
    assert '"%NOSP_PY%" -B' in BAT


def test_every_stage_has_an_estimate_and_a_timeout():
    for name, rec in FLOW["stages"].items():
        assert rec["estimate_seconds"] > 0, name
        assert rec["timeout_seconds"] >= rec["estimate_seconds"], name


def test_training_is_cuda_only_and_never_falls_back():
    assert 'GT.resolve_device("cuda")' in TRAIN_SRC
    assert "cpu_fallback" in TRAIN_SRC
    assert "return EXIT_BLOCKED" in TRAIN_SRC
    assert '"cpu"' not in TRAIN_SRC.split("def main")[1].split("GT.resolve_device")[0]


def test_flow_declares_cpu_network_stages():
    declared = {item["stage"] for item in FLOW["cpu_network_work"]}
    assert {"train", "calibrate_export", "infer_cost"} <= declared


def test_no_write_under_winning_ideas_or_idea_33():
    for line in FLOW_SRC.splitlines():
        assert not ("write_text" in line and "winning_ideas" in line), line
        assert not ("write_text" in line and "33_gaussian" in line), line


def test_dataset_is_read_only_and_pinned():
    assert len(FLOW["dataset"]["full_pinned_sha256"]) == 64
    assert "dataset_check" in FLOW_SRC
    assert "sha256" in FLOW_SRC


def test_gate_is_option_a():
    assert GATE["gate"] == "A"
    assert GATE["min_key_reduction_vs_b0"] == 0.15
    assert GATE["min_fewer_keys_than_matched_baselines"] == 0.05
    assert GATE["quality_min_view_fraction"] == 0.99
    assert GATE["quality_min_psnr_floor_db"] == 35.0


def test_split_sizes_match_the_plan():
    assert FLOW["full_split_groups"] == {"test": 103, "calibration": 103, "selection": 102}
    assert FLOW["tau_list"] == [0.6, 0.75, 0.9, 0.95, 0.99]
    assert len(FLOW["train_seeds"]) == 3
