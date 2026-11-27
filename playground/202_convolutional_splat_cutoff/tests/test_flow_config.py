"""Tests of idea 202's config and of the CUDA-only refusal. No torch, no run, no file writes (no bytecode).
The refusal tests replace gpu_train with a stand-in module: the device check is the thing under test."""
from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import train_conv as TC  # noqa: E402

CFG = json.loads((IDEA / "configs" / "flow.json").read_text(encoding="utf-8"))
REQUIRED_TOP = ["gate_status", "source_dirs", "source_files", "source_modules", "reused_helpers", "dataset", "pins",
                "test_views", "splats", "res", "calibration_level", "seeds", "conv", "k_multipliers", "margins",
                "arms", "quality_levels", "eval_run_timeout_s", "warmup", "timing_passes", "parity_tolerance", "stages"]


def test_config_has_the_required_keys():
    for key in REQUIRED_TOP:
        assert key in CFG, key


def test_seeds_and_multipliers_are_the_planned_ones():
    assert CFG["seeds"] == [1337, 2024, 7]
    assert CFG["k_multipliers"] == [0, 0.25, 0.5, 1, 1.5, 2, 3, 4]
    assert CFG["test_views"] == 309
    assert CFG["calibration_level"] == 0.995


def test_quality_levels_match_idea_193():
    levels = {q["name"]: (q["psnr_db"], q["share"]) for q in CFG["quality_levels"]}
    first = {k: levels[k] for k in ("q40_99", "q35_95", "q30_90")}
    assert first == {"q40_99": (40.0, 0.99), "q35_95": (35.0, 0.95), "q30_90": (30.0, 0.9)}


def test_looser_levels_and_deeper_cuts_added_on_the_owner_s_word():
    levels = {q["name"]: (q["psnr_db"], q["share"]) for q in CFG["quality_levels"]}
    assert levels["q30_75"] == (30.0, 0.75) and levels["q25_90"] == (25.0, 0.9)
    assert CFG["deeper_cuts"] == [0.02, 0.05, 0.1, 0.15]
    assert "AFTER THE FIRST FULL RUN" in CFG["_deeper_cuts_note"]


def test_quantiles_and_own_k_rule_are_fixed_in_config():
    assert CFG["conv"]["cutoff_tau"] == 0.9
    assert CFG["conv"]["margin_tau"] == 0.995
    assert CFG["own_k"]["share"] == 0.995
    assert CFG["own_k"]["split_key"] == "idx_calibration"
    assert CFG["own_k"]["split_name"] == "calibration"
    assert CFG["parity_tolerance"] == 1e-5
    assert "FIXED BEFORE ANY RUN" in CFG["_comment"]


def test_gate_is_declared_as_measurement_only():
    assert CFG["gate_status"].startswith("MEASUREMENT ONLY")


def test_stages_are_the_six_planned_ones_and_train_is_cuda_only():
    assert list(CFG["stages"]) == ["source", "train", "export", "eval", "breakdown", "summary"]
    assert "CUDA" in CFG["stages"]["train"]["device"]
    for name, rec in CFG["stages"].items():
        assert rec["timeout_seconds"] >= rec["estimate_seconds"], name


def test_pins_cover_every_input_for_both_modes():
    need = set(CFG["source_files"]) | {f"module_{k}" for k in CFG["source_modules"]} | \
        {f"module_{k}" for k in CFG["reused_helpers"]} | {"dataset"}
    for mode in ("full", "quick"):
        assert need <= set(CFG["pins"][mode]), mode


def test_training_refuses_when_the_device_is_cpu(monkeypatch, tmp_path):
    fake = types.ModuleType("gpu_train")
    fake.resolve_device = lambda prefer=None: {"device": "cpu", "cpu_fallback": True}
    monkeypatch.setitem(sys.modules, "gpu_train", fake)
    with pytest.raises(TC.NoCudaError):
        TC.train(tmp_path / "missing.npz", tmp_path, CFG["conv"], [7], 1)
    assert not (tmp_path / "conv_s7.pt").exists()


def test_training_refuses_when_cuda_is_missing(monkeypatch, tmp_path):
    fake = types.ModuleType("gpu_train")

    def no_cuda(prefer=None):
        raise RuntimeError("CUDA is not available; training refuses to run on the CPU")

    fake.resolve_device = no_cuda
    monkeypatch.setitem(sys.modules, "gpu_train", fake)
    with pytest.raises(TC.NoCudaError):
        TC.train(tmp_path / "missing.npz", tmp_path, CFG["conv"], [7], 1)
