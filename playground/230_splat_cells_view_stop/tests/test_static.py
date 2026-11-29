"""Static rules of idea 230, read from the folder's own files (no run, no import of the flow).

Checks: no script imports or calls random numbers; no script, source or launcher writes a path that belongs to idea 219,
idea 220, the shared pipeline, the winning ideas or the ideas catalogue; the word rules of the repository (no word for
an automated helper and no em dash in the README and the tests). The forbidden word is built from two pieces so that
this file can be searched like the others.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
SRC = IDEA / "cpp" / "src"
CONFIGS = IDEA / "configs"
THIS_FILE = Path(__file__).resolve()
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

SCRIPT_FILES = sorted(p for p in SCRIPTS.glob("*.py") if p.resolve() != THIS_FILE) if SCRIPTS.is_dir() else []
CPP_FILES = sorted(SRC.glob("*.cpp")) + sorted(SRC.glob("*.hpp")) if SRC.is_dir() else []
LAUNCHER = IDEA / "run_all.bat"
README = IDEA / "README.md"
TEST_FILES = sorted(p for p in (IDEA / "tests").glob("*.py")) if (IDEA / "tests").is_dir() else []

RANDOM_IMPORT = re.compile(r"^\s*(import\s+random\b|from\s+random\b)", re.M)
# A call that writes a file or a folder. open() counts only with a write mode (w, a, x).
WRITE_CALL = re.compile(r"\.write_text\(|\.write_bytes\(|\.mkdir\(|\bopen\([^)]*,\s*[\"'][wax]|\.unlink\(|"
                        r"\bshutil\.|\bos\.remove\(|\.rename\(|\bofstream\b|\bfopen\(")
# Paths that are never written by this idea: idea 219, idea 220, the shared pipeline, the winning ideas, the catalogue,
# the owner's decision file and the todo folder.
PROTECTED = ("219_", "220_", "_shared", "x219", "x220", "winning_ideas", "catalog.json", "owner_decisions", ".ignore/todo")
# The forbidden word for the repository, built from two pieces.
FORBIDDEN_WORD = "ag" + "ent"
EM_DASH = chr(8212)


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _write_lines(text: str):
    for n, line in enumerate(text.splitlines(), 1):
        if WRITE_CALL.search(line):
            yield n, line


def test_no_script_imports_the_random_module():
    for path in SCRIPT_FILES:
        assert RANDOM_IMPORT.search(_text(path)) is None, path.name


def test_no_script_uses_numpy_random():
    for path in SCRIPT_FILES:
        text = _text(path)
        assert "np.random" not in text and "numpy.random" not in text, path.name


def test_no_script_writes_a_protected_path():
    bad = []
    for path in SCRIPT_FILES:
        for n, line in _write_lines(_text(path)):
            if any(tok in line for tok in PROTECTED):
                bad.append(f"{path.name} line {n}: {line.strip()}")
    assert bad == []


def test_no_tool_source_writes_a_protected_path():
    bad = []
    for path in CPP_FILES:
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


def test_the_idea_folder_holds_no_word_for_an_automated_helper():
    needle = re.compile(FORBIDDEN_WORD, re.IGNORECASE)
    checked = [README, LAUNCHER, THIS_FILE] + SCRIPT_FILES + CPP_FILES + sorted(CONFIGS.glob("*.json")) + TEST_FILES
    bad = [p.name for p in checked if p.is_file() and needle.search(_text(p))]
    assert bad == []


def test_the_readme_and_the_tests_have_no_em_dash():
    bad = [p.name for p in [README] + TEST_FILES if p.is_file() and EM_DASH in _text(p)]
    assert bad == []
