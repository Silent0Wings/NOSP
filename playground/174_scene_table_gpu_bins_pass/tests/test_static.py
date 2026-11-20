"""Static checks of idea 173 (copy of 168): the pins, the tool's pin, no network in the tool or the flow, the run configuration."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
CFG = json.loads((IDEA / "configs" / "scene_stored_tables.json").read_text(encoding="utf-8"))
HEX = re.compile(r"^[0-9a-f]{64}$")


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def test_every_pin_is_a_64_hex_sha256_of_an_existing_file():
    pins = CFG["pins"]
    assert len(pins) >= 80
    for rel, want in pins.items():
        assert HEX.match(want or ""), f"{rel} is not pinned"
        assert (REPO / rel).is_file(), f"{rel} is missing"


def test_the_pins_cover_the_nine_meshes_the_27_tables_and_the_scene_layouts():
    pins = CFG["pins"]
    assert sum(1 for k in pins if "/04_merge/" in k and k.endswith(".obj")) == 9
    assert sum(1 for k in pins if k.endswith("bucket_answers.npz")) == 27
    assert sum(1 for k in pins if "/scene_build/" in k) == 7  # three layouts, three paths files, the manifest


def test_the_tool_is_the_pinned_binary():
    tool = REPO / CFG["tool"]
    assert tool.is_file(), "build the tool first (cpp/build_tool.bat)"
    assert _sha(tool) == CFG["tool_sha256"]


def test_the_tool_source_is_pinned_to_the_file_it_was_built_from():
    src = REPO / CFG["tool_source"]
    assert _sha(src) == CFG["pins"][CFG["tool_source"]]


def test_no_network_or_onnx_in_the_tool_source_or_its_build():
    cpp = IDEA / "cpp"
    files = [(p, "//") for p in (cpp / "src").glob("*.[ch]*")] + [(cpp / "CMakeLists.txt", "#")]
    for path, marker in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            code = line.split(marker)[0]  # comments may say "no ONNX": only code counts
            assert not re.search(r"#\s*include\s*<[^>]*(onnx|Ort)", code, re.I), f"{path.name}: {line.strip()}"
            assert not re.search(r"onnx", code, re.I), f"{path.name}: {line.strip()}"


def test_no_network_file_in_the_flow():
    for path in (IDEA / "scripts").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "cpu_network_rule" not in text, path.name
        assert "onnx" not in text.lower(), path.name
        assert "x149net" not in text, path.name


def test_the_gate_is_declared_as_not_model_scored_and_names_the_table_arms():
    assert CFG["gate_quantifier_phrase"] in CFG["gate"]
    assert CFG["table_arms"] == ["t145", "t147"]
    assert CFG["model_scored"] is False
    assert "MEASUREMENT ONLY" in CFG["gate"] and "no winner" in CFG["gate"]
    assert CFG["arms"] == ["draw_all", "obj_frustum", "obj_frustum_b", "t145", "t147", "t147_oracle"]
    assert CFG["estimate_limit_minutes"] == 180 and CFG["estimate_target_minutes"] == 150


def test_the_quick_and_full_sets_are_as_planned():
    assert CFG["quick"]["sizes"] == ["S10"] and CFG["quick"]["seeds"] == [1337]
    assert CFG["quick"]["sets"] == {"walk_through": ["mix_1", "mix_2", "mix_3", "mix_4"], "slow": ["slow_5", "slow_6"]}
    assert CFG["sizes"] == ["S10", "S40", "S160"] and CFG["seeds"] == [1337, 2024, 7]
    assert sum(len(v) for v in CFG["sets"].values()) == 6  # the walk-through mix and the slow set
    assert CFG["sets"]["walk_through"] == ["mix_1", "mix_2", "mix_3", "mix_4"] and CFG["sets"]["slow"] == ["slow_5", "slow_6"]
    assert CFG["rounds_total"] == 20 and CFG["warmup"] == 5


def test_the_oracle_is_marked_as_an_upper_limit_and_not_a_method():
    src = (IDEA / "cpp" / "src" / "nosp_x174_scene_table_gpu_bins_pass.cpp").read_text(encoding="utf-8")
    assert "ORACLE, NOT A METHOD" in src and "oracle_selfcheck" in src and "ORACLE_CHECK" in src
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "ORACLE_ARM: False" in flow and "ORACLE_ARM = \"t147_oracle\"" in flow
