"""Idea 186 tool tests. They need the built tool (build-variants/x186) and idea 34's dsb_collect (build/bin); when either
is absent the test is skipped. The self-check test is long (minutes) and runs only when NOSP_X186_SELF=1.
Run: tools/training/.venv/Scripts/python.exe -m pytest playground/186_directional_buckets_clean_gate0/tests -q"""
import filecmp
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
CFG = json.loads((IDEA / "configs" / "gate.json").read_text(encoding="utf-8"))
TOOL = REPO / CFG["tool_exe"]
DSB = REPO / CFG["dsb_collect_exe"]
REPLAY = REPO / CFG["replay_file"]

needs_tool = pytest.mark.skipif(not TOOL.is_file(), reason="tool not built (cpp/build_tool.bat)")
needs_dsb = pytest.mark.skipif(not DSB.is_file(), reason="idea 34's dsb_collect not built")


@needs_tool
@needs_dsb
def test_gate_boundary_through_idea_34_binary(tmp_path):
    subprocess.run([str(TOOL), "--boundary", str(tmp_path), "--repo-root", str(REPO)], check=True, cwd=REPO)
    low = subprocess.run([str(DSB), "gate0", "--in", str(tmp_path / "gate_499.nospdsb"),
                          "--out", str(tmp_path / "g499.json"), "--threshold", "0.05"], cwd=REPO)
    high = subprocess.run([str(DSB), "gate0", "--in", str(tmp_path / "gate_500.nospdsb"),
                           "--out", str(tmp_path / "g500.json"), "--threshold", "0.05"], cwd=REPO)
    assert low.returncode == 4      # 4.99 % : NOTHING TO LEARN
    assert high.returncode == 0     # 5.00 % : PASS


@needs_tool
def test_quick_arm_is_deterministic(tmp_path):
    outs = []
    for k in ("first", "second"):
        out = tmp_path / k
        subprocess.run([str(TOOL), "--arm", "G", "--quick", "--ids", "S01", "--out", str(out),
                        "--threads", "1", "--repo-root", str(REPO)], check=True, cwd=REPO)
        outs.append(out / "arm_G.csv")
    assert filecmp.cmp(outs[0], outs[1], shallow=False)


@needs_tool
def test_gate_file_is_written_only_for_arm_g(tmp_path):
    res = subprocess.run([str(TOOL), "--arm", "R1", "--quick", "--ids", "S01", "--out", str(tmp_path / "r1"),
                          "--gate-out", str(tmp_path / "x.nospdsb"), "--repo-root", str(REPO)], cwd=REPO)
    assert res.returncode != 0
    assert not (tmp_path / "x.nospdsb").exists()


@needs_tool
@pytest.mark.skipif(os.environ.get("NOSP_X186_SELF") != "1", reason="set NOSP_X186_SELF=1 for the long self-check")
@pytest.mark.skipif(not REPLAY.is_file(), reason="idea 34's stored benchmark file is missing")
def test_self_check_passes():
    res = subprocess.run([str(TOOL), "--self-check", "--replay", CFG["replay_file"], "--repo-root", str(REPO)],
                         cwd=REPO)
    assert res.returncode == 0
