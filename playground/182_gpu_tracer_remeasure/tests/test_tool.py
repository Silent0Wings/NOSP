"""The tool's CPU-only self-check (layout round trip: every layout's mirror against the CPU kernel, the order rule, the
tree file) and its argument refusals. No GPU, no timing. Skipped until the tool is built (cpp/build_tool.bat)."""
from __future__ import annotations

import struct
import subprocess
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
TOOL = REPO / "build-variants" / "x182" / "bin" / "nosp_x182_gpu_trace.exe"

pytestmark = pytest.mark.skipif(not TOOL.is_file(), reason="build the tool first (cpp/build_tool.bat)")


def _run(*args: str, timeout: int = 120):
    return subprocess.run([str(TOOL), *args], capture_output=True, text=True, timeout=timeout)


def test_self_check_passes_for_every_layout():
    p = _run("--self-check")
    assert p.returncode == 0, p.stderr[-2000:]
    assert "self-check OK" in p.stderr
    assert "33 tree layouts checked" in p.stderr and "0 failure(s)" in p.stderr      # 11 trees x 3 layouts


def test_usage_errors_exit_2_without_opening_a_window():
    assert _run().returncode == 2
    assert _run("--mode", "time").returncode == 2
    assert _run("--mode", "paint", "--trees", "a", "--arms", "b", "--out", "c", "--poses", "d").returncode == 2
    p = _run("--mode", "count", "--trees", "a", "--arms", "b", "--out", "c", "--poses", "d", "--provenance", "e")
    assert p.returncode == 2 and "not both" in p.stderr
    assert _run("--mode", "count", "--trees", "a", "--arms", "b", "--out", "c", "--poses", "d", "--layouts", "n128").returncode == 2
    assert _run("--gl-check").returncode == 2                                           # needs --out


def test_bad_inputs_are_refused_before_any_gpu_work(tmp_path):
    poses = REPO / "playground" / "_output" / "72_baseline_panel" / "full" / "02_measure" / "bunny" / "poses.csv"
    if not poses.is_file():
        pytest.skip("idea 72's poses are not on this machine")
    trees, arms = tmp_path / "trees.csv", tmp_path / "arms.csv"
    trees.write_text("id,kind,args\nsah,sah,4,48,16\n", encoding="utf-8")
    arms.write_text("view,arm,tree\n0,sah,sah\n", encoding="utf-8")
    base = ["--mode", "count", "--poses", str(poses), "--trees", str(trees), "--out", str(tmp_path / "o")]
    p = _run(*base, "--arms", str(arms))
    assert p.returncode == 2 and "view,arm,tree,fallback" in p.stderr
    arms.write_text("view,arm,tree,fallback\n0,pick,j3,\n", encoding="utf-8")
    p = _run(*base, "--arms", str(arms))
    assert p.returncode == 2 and "unknown tree 'j3'" in p.stderr
    arms.write_text("view,arm,tree,fallback\n0,sah,sah,\n", encoding="utf-8")
    trees.write_text("id,kind,args\nsah,spline,1\n", encoding="utf-8")
    p = _run(*base, "--arms", str(arms))
    assert p.returncode == 2 and "unknown tree kind 'spline'" in p.stderr
    # A tree file that is not one, and a plane the splitter rejects with no fallback.
    (tmp_path / "bad.x182tree").write_bytes(b"X182TREE" + struct.pack("<4I", 2, 1, 0, 0))
    trees.write_text(f"id,kind,args\nsah,file,{tmp_path / 'bad.x182tree'}\n", encoding="utf-8")
    p = _run(*base, "--arms", str(arms))
    assert p.returncode == 2 and "not a version 1 tree file" in p.stderr
    trees.write_text("id,kind,args\nsah,joined,0,4,16\n", encoding="utf-8")
    p = _run(*base, "--arms", str(arms))
    assert p.returncode == 2 and "no usable fallback" in p.stderr
