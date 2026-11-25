"""Idea 189 tool tests: they run the built nosp_x189_cells binary. They skip when the binary is absent. Run:
tools/training/.venv/Scripts/python.exe -m pytest playground/189_fine_cell_view_bucket/tests -q"""
import subprocess
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True  # never write __pycache__ into this folder

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
BIN = REPO / "build-variants" / "x189" / "bin" / "nosp_x189_cells.exe"

needs_tool = pytest.mark.skipif(not BIN.is_file(), reason="nosp_x189_cells is not built (cpp/build_tool.bat)")


def run_tool(*args):
    return subprocess.run([str(BIN), *args], capture_output=True, text=True, timeout=600)


@needs_tool
def test_self_check_passes():
    proc = run_tool("--self-check")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "self-check: PASS" in proc.stdout


@needs_tool
def test_equal_seeds_are_refused_before_any_mesh_is_read(tmp_path):
    proc = run_tool("--stage0", "--mesh", "missing.obj.txt", "--sha256", "0" * 64, "--bucket", "missing.json",
                    "--out", str(tmp_path), "--name", "refusal", "--build-seed", "1", "--select-seed", "1",
                    "--score-seeds", "3,4", "--grids", "32", "--grid", "32", "--offsets", "2",
                    "--azimuths", "6", "--stride", "8")
    assert proc.returncode == 2
    assert "not disjoint" in proc.stderr


@needs_tool
def test_unknown_flag_is_refused():
    proc = run_tool("--self-check", "--bogus", "1")
    assert proc.returncode == 2
