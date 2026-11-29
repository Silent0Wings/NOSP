"""Tests of tools/docs/graduate_idea.py's dependency hashing and at-rest marker (added 2026-11-29), on a temporary tree."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "docs"))
import graduate_idea as G  # noqa: E402


def _tree(tmp_path: Path) -> Path:
    dep = tmp_path / "playground" / "10_dep"
    (dep / "scripts").mkdir(parents=True)
    (dep / "scripts" / "b.py").write_bytes(b"print(2)\n")
    (dep / "scripts" / "a.py").write_bytes(b"print(1)\n")
    (dep / "__pycache__").mkdir()
    (dep / "__pycache__" / "a.cpython.py").write_bytes(b"x")
    (dep / "picture.png").write_bytes(b"\x89PNG")
    return tmp_path


def test_dependency_lines_are_sorted_hashed_and_skip_non_source(tmp_path):
    repo = _tree(tmp_path)
    lines = G.dependency_lines(repo, ["10_dep"])
    assert [l.split("  ")[1] for l in lines] == ["playground/10_dep/scripts/a.py", "playground/10_dep/scripts/b.py"]
    assert lines[0].split("  ")[0] == hashlib.sha256(b"print(1)\n").hexdigest()
    assert G.DEPENDENCY_SKIPS == ["playground/10_dep/picture.png"]


def test_a_missing_dependency_folder_is_not_hashed_and_does_not_stop(tmp_path):
    repo = _tree(tmp_path)
    assert G.dependency_lines(repo, ["99_renamed_since"]) == []


def test_at_rest_writes_once_and_refuses_a_graduated_folder(tmp_path):
    repo = _tree(tmp_path)
    marker = G.mark_at_rest(repo, "10_dep", "closed  by the\nowner", today="2026-11-29")
    text = marker.read_text(encoding="utf-8")
    assert "2026-11-29" in text and "closed by the owner" in text
    with pytest.raises(SystemExit):
        G.mark_at_rest(repo, "10_dep", "again")
    grad = repo / "playground" / "11_grad"
    grad.mkdir()
    (grad / "GRADUATED.md").write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit):
        G.mark_at_rest(repo, "11_grad", "no")
