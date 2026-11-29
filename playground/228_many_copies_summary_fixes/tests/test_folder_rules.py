"""Idea 228 - source-text rules for the whole folder: no random numbers, and no script writes outside the stage folders.
This file holds the search patterns, so it is excluded from every search."""
import re
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
THIS = Path(__file__).resolve()
RANDOM = re.compile(r"^\s*(import\s+random\b|from\s+random\b)|\bnp\.random\b|\bnumpy\.random\b", re.M)
WRITE = re.compile(r"write_text|write_bytes|open\(|shutil\.|unlink\(|rmtree|os\.remove|mkdir\(|makedirs|rename\(|touch\(")
OUTSIDE = re.compile(r"REPO|_playground|winning_ideas|NOSP_DEPLOYED|\.\./|[A-Za-z]:[\\/]")
SCRIPTS = sorted((IDEA / "scripts").glob("*.py"))


def test_no_python_file_of_the_folder_imports_random_or_uses_np_random():
    files = [p for p in IDEA.rglob("*.py") if p.resolve() != THIS]
    assert files, "no python file found"
    assert [p.name for p in files if RANDOM.search(p.read_text(encoding="utf-8"))] == []


def test_the_scripts_are_found():
    assert [p.name for p in SCRIPTS] == ["fixes_core.py", "run_flow.py"]


def test_every_write_in_a_script_goes_to_its_stage_folder_and_nowhere_else():
    for p in SCRIPTS:
        text = p.read_text(encoding="utf-8")
        for line in text.splitlines():
            if not WRITE.search(line):
                continue
            assert not OUTSIDE.search(line), (p.name, line)
            var = re.search(r"(\w+)\.write_text\(", line)
            if var and var.group(1) in ("path", "report"):
                assert re.search(rf"^\s*{var.group(1)} = ctx\.stage_dir / ", text, re.M), (p.name, line)
            else:
                assert "stage_dir" in line, (p.name, line)


def test_the_write_scan_finds_the_flow_writes():
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert sum(1 for line in flow.splitlines() if WRITE.search(line)) >= 4
