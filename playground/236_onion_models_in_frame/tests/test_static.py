"""Static rules of idea 236."""
from __future__ import annotations

import re
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
CONFIGS = IDEA / "configs"
THIS_FILE = Path(__file__).resolve()

SCRIPT_FILES = sorted(p for p in SCRIPTS.glob("*.py") if p.resolve() != THIS_FILE) if SCRIPTS.is_dir() else []
LAUNCHER = IDEA / "run_all.bat"
README = IDEA / "README.md"
TEST_FILES = sorted(p for p in (IDEA / "tests").glob("*.py")) if (IDEA / "tests").is_dir() else []

RANDOM_IMPORT = re.compile(r"^\s*(import\s+random\b|from\s+random\b)", re.M)
WRITE_CALL = re.compile(r"\.write_text\(|\.write_bytes\(|\.mkdir\(|\bopen\([^)]*,\s*[\"'][wax]|\.unlink\(|"
                        r"\bshutil\.|\bos\.remove\(|\.rename\(|\bofstream\b|\bfopen\(")
PROTECTED = ("219_", "220_", "230_", "231_", "_shared", "x219", "x220", "x230", "x231",
             "winning_ideas", "catalog.json", "owner_decisions", ".ignore/todo")
FORBIDDEN_WORD = "ag" + "ent"
EM_DASH = chr(8212)


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _write_lines(text: str):
    for n, line in enumerate(text.splitlines(), 1):
        if WRITE_CALL.search(line):
            yield n, line


def test_no_script_imports_random():
    for path in SCRIPT_FILES:
        assert RANDOM_IMPORT.search(_text(path)) is None, path.name
        assert "np.random" not in _text(path) and "numpy.random" not in _text(path), path.name


def test_no_script_writes_a_protected_path():
    bad = []
    for path in SCRIPT_FILES:
        for n, line in _write_lines(_text(path)):
            if any(tok in line for tok in PROTECTED):
                bad.append(f"{path.name} line {n}: {line.strip()}")
    assert bad == []


def test_the_launcher_writes_no_protected_path():
    if not LAUNCHER.is_file():
        return
    bad = []
    for n, line in enumerate(_text(LAUNCHER).splitlines(), 1):
        lowered = line.lower()
        writes = (">" in line or re.search(r"\b(del|erase|copy|move|rd|rmdir|md|mkdir|ren)\b", lowered))
        if writes and any(tok in line for tok in PROTECTED):
            bad.append(f"line {n}: {line.strip()}")
    assert bad == []


def test_flow_forwards_the_exit_code_and_runs_the_flow():
    text = _text(LAUNCHER) if LAUNCHER.is_file() else ""
    assert "run_flow.py" in text
    assert "exit /b %errorlevel%" in text
    assert "--quick" in text and "--full" in text and "--list" in text


def test_flow_names_the_stages_of_the_plan():
    text = _text(SCRIPTS / "run_flow.py") if (SCRIPTS / "run_flow.py").is_file() else ""
    for stage in ("source", "miss_files", "summary"):
        assert f'_stage("{stage}"' in text, stage
    assert "_quality_body" in text and "_time_body" in text


def test_flow_imports_only_pinned_or_shared_modules():
    text = _text(SCRIPTS / "run_flow.py") if (SCRIPTS / "run_flow.py").is_file() else ""
    allowed = {"stop_core", "scene_core", "flow_common", "power_guard", "gate_spec", "pipeline", "onion_core",
               "frame_core", "reported_arms", "numpy"}
    names = set(re.findall(r"^(?:import|from)\s+([A-Za-z_][A-Za-z0-9_]*)", text, re.M))
    stdlib = {"csv", "json", "math", "re", "subprocess", "sys", "threading", "time", "pathlib", "typing",
              "__future__"}
    unknown = names - allowed - stdlib
    assert unknown == set(), unknown


def test_no_forbidden_word_or_em_dash():
    needle = re.compile(FORBIDDEN_WORD, re.IGNORECASE)
    checked = [README, LAUNCHER, THIS_FILE] + SCRIPT_FILES + sorted(CONFIGS.glob("*.json")) + TEST_FILES
    bad = [p.name for p in checked if p.is_file() and needle.search(_text(p))]
    assert bad == []
    bad_dash = [p.name for p in [README] + TEST_FILES + SCRIPT_FILES + [LAUNCHER] if p.is_file() and EM_DASH in _text(p)]
    assert bad_dash == []
