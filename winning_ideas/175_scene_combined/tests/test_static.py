"""Idea 175: folder layout, README card, pins (sha256 of every pinned file), the tool's pin, no CPU network work, no shared
build folder, and the launcher's integrity call. Reads files only; no GPU, no run."""
import hashlib
import json
import re

import conftest  # noqa: F401
from conftest import IDEA, REPO

CFG = json.loads((IDEA / "configs" / "scene_combined.json").read_text(encoding="utf-8"))
HEX = re.compile(r"^[0-9a-f]{64}$")


def test_the_folder_layout_is_complete():
    for rel in ("README.md", "run_all.bat", "configs/scene_combined.json", "configs/pins.json", "scripts/run_flow.py",
                "scripts/flow_math.py", "scripts/scene_layout.py", "scripts/scene_text.py", "scripts/seeded.py",
                "scripts/cpu_network_rule.py", "scripts/table_export.py", "cpp/build_tool.bat", "cpp/CMakeLists.txt",
                "cpp/src/nosp_x175_scene_combined.cpp", "cpp/src/x175_frame.inc", "tests/conftest.py"):
        assert (IDEA / rel).is_file(), rel


def test_the_readme_has_its_card_markers():
    text = (IDEA / "README.md").read_text(encoding="utf-8")
    assert "<!-- idea-card:start" in text and "<!-- idea-card:end -->" in text


def test_every_pin_is_a_sha256_of_an_existing_file():
    pins = CFG["pins"]
    assert len(pins) >= 70
    for rel, want in pins.items():
        assert HEX.match(want or ""), f"{rel} is not pinned"
        assert (REPO / rel).is_file(), f"{rel} is missing"


def test_the_pins_are_the_files_on_disk():
    for rel, want in CFG["pins"].items():
        got = hashlib.sha256((REPO / rel).read_bytes()).hexdigest()
        assert got == want, rel


def test_the_pins_cover_the_inputs_of_every_arm():
    pins = CFG["pins"]
    assert sum(1 for k in pins if "/04_merge/" in k and k.endswith(".obj")) == 9
    assert sum(1 for k in pins if k.endswith(".x149net")) == 27
    assert sum(1 for k in pins if k.endswith(".sun.bin")) == 9
    assert sum(1 for k in pins if "/scene_build/" in k) == 10
    assert len(CFG["table168_pins"]) == 54  # 27 tables and 27 view files


def test_the_tool_is_pinned_by_its_sha256():
    assert CFG["tool_sha256"] == "7831381190da68436fe7fe172717b956d0599ef7b21d58b35c820f195fe77868"
    assert (REPO / CFG["tool"]).is_file()
    assert hashlib.sha256((REPO / CFG["tool"]).read_bytes()).hexdigest() == CFG["tool_sha256"]


def test_no_cpu_network_work_in_the_flow():
    text = "".join((IDEA / "scripts" / n).read_text(encoding="utf-8") for n in ("run_flow.py", "flow_math.py"))
    for needle in ("torch", "onnxruntime", "sklearn", "NOSP_ALLOW_CPU_TRAIN=1"):
        assert needle not in text, needle


def test_the_flow_uses_no_shared_build_folder():
    text = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "build-variants/x175" in CFG["tool"]
    assert not re.search(r'"build/bin|\\build\\bin|REPO / "build"', text)


def test_the_launcher_runs_the_integrity_check_before_the_flow():
    text = (IDEA / "run_all.bat").read_text(encoding="utf-8")
    assert text.index("check_integrity.bat") < text.index("run_flow.py")
    assert "exit /b %errorlevel%" in text


def test_the_gate_is_declared_as_not_model_scored():
    assert CFG["aa_arm"] == "plain_b" and CFG["aa_base"] == "plain"
    import run_flow
    assert run_flow.GATE_SPEC.model_scored is False
