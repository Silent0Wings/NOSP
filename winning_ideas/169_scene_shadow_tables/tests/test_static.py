"""Static checks of idea 169: no network or ONNX in the tool or the flow, no CPU training, the run configuration."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
CFG = json.loads((IDEA / "configs" / "scene_shadow_tables.json").read_text(encoding="utf-8"))


def test_the_tool_is_the_pinned_binary_when_built():
    tool = REPO / CFG["tool"]
    if not tool.is_file():
        pytest.skip("tool not built: run cpp/build_tool.bat")
    assert hashlib.sha256(tool.read_bytes()).hexdigest() == CFG["tool_sha256"]


def test_no_network_or_onnx_in_the_tool_source_or_the_flow():
    cpp = IDEA / "cpp"
    files = [(p, "//") for p in (cpp / "src").glob("*.[ch]*")] + [(cpp / "CMakeLists.txt", "#")]
    for path, marker in files:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            code = line.split(marker)[0]  # comments may say "no ONNX": only code counts
            assert not re.search(r"#\s*include\s*<[^>]*(onnx|Ort)", code, re.I), f"{path.name}: {line.strip()}"
            assert not re.search(r"onnx", code, re.I), f"{path.name}: {line.strip()}"
    for path in (IDEA / "scripts").glob("*.py"):
        text = path.read_text(encoding="utf-8").lower()
        assert "onnx" not in text, path.name
        assert "cpu_network_rule" not in text, path.name


def test_the_flow_refuses_cpu_training():
    text = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "NOSP_ALLOW_CPU_TRAIN" in text and "refused" in text


def test_the_gate_is_declared_as_not_model_scored_and_names_the_arms():
    assert CFG["gate_quantifier_phrase"] in CFG["gate"]
    assert CFG["model_scored"] is False
    assert CFG["table_arms"] == ["t_sun"]
    assert CFG["baselines"] == ["shadow_all", "grp_frustum_tuned"]
    assert CFG["aa_arm"] == "grp_frustum_tuned_b" and CFG["aa_base"] == "grp_frustum_tuned"


def test_the_sets_are_as_planned():
    assert CFG["sizes"] == ["S10", "S40", "S160"] and CFG["seeds"] == [1337, 2024, 7]
    assert CFG["sun_sets"]["fixed"]["motion_deg_per_frame"] == 0.0
    assert CFG["sun_sets"]["moving_0p1"]["motion_deg_per_frame"] == 0.1
    assert CFG["sun_sets"]["moving_1p0"]["motion_deg_per_frame"] == 1.0
    assert CFG["gated_set"] == "fixed" and CFG["conditional_sets"] == ["moving_0p1", "moving_1p0"]
    assert set(CFG["quick"]["sets"]) == {"fixed", "moving_1p0"} and CFG["quick"]["sizes"] == ["S10"]
    assert CFG["rounds_total"] == 20 and CFG["warmup"] == 5
    assert CFG["bootstrap_seed"] == 20261109 and CFG["bootstrap_resamples"] == 10000
    assert CFG["aa_ratio_max"] == 0.0025 and CFG["aa_half_width_max"] == 0.005
    assert CFG["arms"] == ["shadow_all", "grp_frustum_tuned", "grp_frustum_tuned_b", "t_sun"]
    assert CFG["fill_check"] == {"directions": 200, "seed": 169}
