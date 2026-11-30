"""Static rules of idea 237."""
from __future__ import annotations

import re
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
CONFIGS = IDEA / "configs"
THIS_FILE = Path(__file__).resolve()
RUN_FLOW = SCRIPTS / "run_flow.py"

SCRIPT_FILES = sorted(p for p in SCRIPTS.glob("*.py") if p.resolve() != THIS_FILE) if SCRIPTS.is_dir() else []
LAUNCHER = IDEA / "run_all.bat"
README = IDEA / "README.md"
TEST_FILES = sorted(p for p in (IDEA / "tests").glob("*.py")) if (IDEA / "tests").is_dir() else []

RANDOM_IMPORT = re.compile(r"^\s*(import\s+random\b|from\s+random\b)", re.M)
WRITE_CALL = re.compile(r"\.write_text\(|\.write_bytes\(|\.mkdir\(|\bopen\([^)]*,\s*[\"'][wax]|\.unlink\(|"
                        r"\bshutil\.|\bos\.remove\(|\.rename\(|\bofstream\b|\bfopen\(")
PROTECTED = ("219_", "220_", "230_", "231_", "232_", "_shared", "x219", "x220", "x230", "x231",
             "winning_ideas", "catalog.json", "owner_decisions", ".ignore/todo")
FORBIDDEN_WORD = "ag" + "ent"
EM_DASH = chr(8212)
PARENT_SCRIPTS_DIR = "232_splat_frustum_cells_view_stop" + "/scripts"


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


def test_no_forbidden_word_or_em_dash():
    needle = re.compile(FORBIDDEN_WORD, re.IGNORECASE)
    checked = [README, LAUNCHER, THIS_FILE] + SCRIPT_FILES + sorted(CONFIGS.glob("*.json")) + TEST_FILES
    bad = [p.name for p in checked if p.is_file() and needle.search(_text(p))]
    assert bad == []
    bad_dash = [p.name for p in [README] + TEST_FILES + SCRIPT_FILES if p.is_file() and EM_DASH in _text(p)]
    assert bad_dash == []


def test_stage_list_is_the_declared_one():
    text = _text(RUN_FLOW)
    for stage in ('_stage("source"', '_stage("views"', '_stage("summary"', '_stage(f"quality_{nm}"'):
        assert stage in text, stage
    for stage in ("truth_", "policy_", "time_"):
        assert f'_stage(f"{stage}' not in text, stage


def test_no_timed_stage():
    text = _text(RUN_FLOW)
    assert "timed_stages=[]" in text
    assert "perf_counter" not in text
    assert "--repeats" not in text


def test_no_import_of_the_parent_scripts():
    text = _text(RUN_FLOW)
    assert "frustum_level_core" not in text
    assert PARENT_SCRIPTS_DIR not in text
    assert "import cells_core" not in text


def test_exit_code_is_forwarded():
    launcher = _text(LAUNCHER)
    assert "exit /b %errorlevel%" in launcher
    assert _text(RUN_FLOW).rstrip().endswith("raise SystemExit(_main(sys.argv[1:]))")
