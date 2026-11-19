"""commit_check.py on a temporary git repository (tmp_path, never this repository). No commit is made."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import commit_check as CC
import timed_lock as TL

MB = 1024 * 1024


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q")
    return r


def stage(repo: Path, rel: str, data: bytes = b"x\n") -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    git(repo, "add", "--", rel)


def free_lock(tmp_path: Path) -> Path:
    return tmp_path / "no_such_dir" / "TIMED_RUN.lock"


def dead_pid() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def write_lock(path: Path, pid: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"idea": "90_x", "mode": "full", "pid": pid, "start": "2026-11-19T10:00:00"}),
                    encoding="utf-8")
    return path


def test_clean_stage_passes(repo, tmp_path):
    stage(repo, "notes/readme.md", b"hello\n")
    assert CC.check(repo, free_lock(tmp_path), 20.0, None) == []


def test_large_staged_file_is_named_with_its_size(repo, tmp_path):
    stage(repo, "data/big.dat", bytes(3 * MB))
    stage(repo, "data/small.dat", b"ok")
    problems = CC.check(repo, free_lock(tmp_path), 2.0, None)
    assert problems == ["large file: data/big.dat is 3.0 MB, over the limit 2 MB"]


def test_size_limit_is_inclusive(repo, tmp_path):
    stage(repo, "data/edge.dat", bytes(2 * MB))
    assert CC.size_problems(CC.staged_sizes(repo, CC.staged_paths(repo)), 2.0) == []


def test_default_limit_is_twenty_megabytes(repo, tmp_path):
    stage(repo, "data/mid.dat", bytes(21 * MB))
    assert CC.main([], repo=repo, lock=free_lock(tmp_path)) == 1


def test_scratch_and_heavy_outputs_are_refused(repo, tmp_path):
    stage(repo, ".ignore/audit/scratch_task/a.txt")
    stage(repo, "playground/_output/9_x/full/weights.npz")
    stage(repo, "playground/_output/9_x/full/readme.md")        # not a heavy type
    stage(repo, "playground/9_x/data.npz")                       # heavy type, but not under _output
    problems = CC.check(repo, free_lock(tmp_path), 20.0, None)
    assert problems == [
        "scratch output staged: .ignore/audit/scratch_task/a.txt (under .ignore/audit/scratch_)",
        "heavy data staged: playground/_output/9_x/full/weights.npz (a data type that stays out of git)",
    ]


@pytest.mark.parametrize("suffix", [".onnx", ".f32", ".raw", ".npy", ".pt", ".pth", ".x149net", ".bin"])
def test_each_heavy_type_is_refused(repo, tmp_path, suffix):
    stage(repo, f"playground/_output/9_x/out/w{suffix}")
    assert len(CC.data_problems(CC.staged_paths(repo))) == 1


def test_live_timed_run_blocks_and_a_dead_one_does_not(repo, tmp_path):
    stage(repo, "notes.md")
    live = write_lock(tmp_path / "live" / "TIMED_RUN.lock", os.getpid())
    assert any(p.startswith("timed run in progress") for p in CC.check(repo, live, 20.0, None))
    stale = write_lock(tmp_path / "stale" / "TIMED_RUN.lock", dead_pid())
    assert CC.check(repo, stale, 20.0, None) == []
    assert CC.check(repo, free_lock(tmp_path), 20.0, None) == []


@pytest.mark.parametrize("text, want", [
    ("Fix the thing", []),
    ("\n\nFix the thing\n\n", []),
    ("# comment line\nFix the thing\n# another comment\n", []),
    ("", ["message: no title"]),
    ("Fix\n\nA body paragraph", ["message: a body follows the title (1 more non-empty line(s)); title only"]),
    ("Fix\nmore", ["message: a body follows the title (1 more non-empty line(s)); title only"]),
    ("Fix\n\nCo-Authored-By: Someone <s@example.com>",
     ["message: a body follows the title (1 more non-empty line(s)); title only",
      "message: a Co-Authored-By line; the owner's rule is a title only"]),
])
def test_message_is_a_title_only(text, want):
    assert CC.message_problems(text) == want


def test_message_co_authored_by_in_the_title_is_refused():
    assert CC.message_problems("Fix it co-authored-by someone") == [
        "message: a Co-Authored-By line; the owner's rule is a title only"]


def test_exit_codes_and_output(repo, tmp_path, capsys):
    stage(repo, "notes.md")
    lock = free_lock(tmp_path)
    assert CC.main(["--message", "Title only"], repo=repo, lock=lock) == 0
    assert "commit check: OK" in capsys.readouterr().out
    assert CC.main(["--message", "Title\n\nbody"], repo=repo, lock=lock) == 1
    out = capsys.readouterr().out
    assert "PROBLEM message: a body follows the title" in out and "do not commit yet" in out
    assert CC.main(["--max-mb", "0"], repo=repo, lock=lock) == 2


def test_message_file_is_read(repo, tmp_path, capsys):
    stage(repo, "notes.md")
    msg = tmp_path / "COMMIT_EDITMSG"
    msg.write_text("Title\n\nbody\n", encoding="utf-8")
    assert CC.main(["--message-file", str(msg)], repo=repo, lock=free_lock(tmp_path)) == 1
    assert CC.main(["--message-file", str(tmp_path / "missing.txt")], repo=repo, lock=free_lock(tmp_path)) == 2


def test_a_folder_that_is_not_a_repository_exits_two(tmp_path, capsys):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert CC.main([], repo=plain, lock=free_lock(tmp_path)) == 2
    assert "cannot read git state" in capsys.readouterr().out
