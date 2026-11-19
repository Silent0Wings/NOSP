#!/usr/bin/env python3
"""The commit check: run by the main session before `git commit`. It only reads git state and file sizes.

  python tools/runq/commit_check.py [--max-mb 20] [--message TEXT | --message-file PATH]

Exit 0 when every check holds; exit 1 with one PROBLEM line per problem; exit 2 when git cannot be read.
Checks:
  (i)   no timed run: timed_lock.py's state (the function behind `timed_lock.py --check`) is not "live"
  (ii)  no staged file is larger than --max-mb (default 20; the host's hard limit is 100); sizes are the staged blobs
  (iii) no staged path under .ignore/audit/scratch_ and no heavy data type under playground/_output
        (*.npz, *.bin, *.onnx, *.f32, *.raw, *.npy, *.pt, *.pth, *.x149net)
  (iv)  the commit message, when given, is a title only: one line, no body, no Co-Authored-By
Owner rule (2026-11-19): the commit title only, no body and no Co-Authored-By line.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import timed_lock as TL  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
MB = 1024 * 1024
SCRATCH_PREFIX = ".ignore/audit/scratch_"
OUTPUT_PREFIX = "playground/_output/"
HEAVY_SUFFIXES = (".npz", ".bin", ".onnx", ".f32", ".raw", ".npy", ".pt", ".pth", ".x149net")


class GitError(RuntimeError):
    pass


def _git(repo: Path, args: List[str], stdin: Optional[bytes] = None) -> bytes:
    r = subprocess.run(["git", "-C", str(repo)] + args, input=stdin, capture_output=True)
    if r.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout


def staged_paths(repo: Path) -> List[str]:
    """git diff --cached --name-only -z: the staged paths (a deleted file is listed too)."""
    out = _git(repo, ["diff", "--cached", "--name-only", "-z"])
    return [p.decode("utf-8", "replace") for p in out.split(b"\0") if p]


def staged_sizes(repo: Path, paths: List[str]) -> Dict[str, int]:
    """Size in bytes of each staged blob (what the commit would store). A path with no staged blob counts as 0."""
    if not paths:
        return {}
    stdin = "".join(f":{p}\n" for p in paths).encode("utf-8")
    out = _git(repo, ["cat-file", "--batch-check"], stdin).decode("utf-8", "replace").splitlines()
    sizes: Dict[str, int] = {}
    for path, line in zip(paths, out):
        parts = line.split()
        sizes[path] = int(parts[2]) if len(parts) == 3 and parts[1] == "blob" else 0
    return sizes


def timed_problem(lock: Path) -> Optional[str]:
    st, info = TL.state(lock)
    if st == "live":
        return f"timed run in progress (a measured window holds the lock): {info}"
    return None


def size_problems(sizes: Dict[str, int], max_mb: float) -> List[str]:
    limit = max_mb * MB
    return [f"large file: {p} is {s / MB:.1f} MB, over the limit {max_mb:g} MB"
            for p, s in sorted(sizes.items()) if s > limit]


def data_problems(paths: List[str]) -> List[str]:
    out = []
    for p in sorted(paths):
        if p.startswith(SCRATCH_PREFIX):
            out.append(f"scratch output staged: {p} (under {SCRATCH_PREFIX})")
        elif p.startswith(OUTPUT_PREFIX) and p.lower().endswith(HEAVY_SUFFIXES):
            out.append(f"heavy data staged: {p} (a data type that stays out of git)")
    return out


def message_problems(text: str) -> List[str]:
    """Title only: the first non-comment line is the title; nothing but blank lines may follow it."""
    lines = [ln.rstrip() for ln in text.splitlines() if not ln.startswith("#")]
    while lines and not lines[0].strip():
        lines.pop(0)
    out = []
    if not lines:
        return ["message: no title"]
    rest = [ln for ln in lines[1:] if ln.strip()]
    if rest:
        out.append(f"message: a body follows the title ({len(rest)} more non-empty line(s)); title only")
    if any("co-authored-by" in ln.lower() for ln in lines):
        out.append("message: a Co-Authored-By line; the owner's rule is a title only")
    return out


def check(repo: Path, lock: Path, max_mb: float = 20.0, message: Optional[str] = None) -> List[str]:
    """All problems found (an empty list when every check holds). Raises GitError when git cannot be read."""
    problems: List[str] = []
    t = timed_problem(lock)
    if t:
        problems.append(t)
    paths = staged_paths(repo)
    problems += size_problems(staged_sizes(repo, paths), max_mb)
    problems += data_problems(paths)
    if message is not None:
        problems += message_problems(message)
    return problems


def main(argv: Optional[List[str]] = None, repo: Path = REPO, lock: Path = TL.LOCK) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--max-mb", type=float, default=20.0, help="largest allowed staged file in MB (default 20)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--message", help="the commit message text (title only)")
    g.add_argument("--message-file", type=Path, help="a file with the commit message (title only)")
    ap.add_argument("--repo", type=Path, default=repo, help=argparse.SUPPRESS)
    ap.add_argument("--lock", type=Path, default=lock, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if not a.max_mb > 0:
        print("commit check: --max-mb must be above 0")
        return 2
    message = a.message
    if a.message_file is not None:
        try:
            message = a.message_file.read_text(encoding="utf-8")
        except OSError as e:
            print(f"commit check: cannot read the message file: {e}")
            return 2
    try:
        problems = check(a.repo, a.lock, a.max_mb, message)
    except GitError as e:
        print(f"commit check: cannot read git state: {e}")
        return 2
    for p in problems:
        print(f"PROBLEM {p}")
    if problems:
        print(f"commit check: {len(problems)} problem(s); do not commit yet")
        return 1
    print("commit check: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
