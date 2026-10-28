"""
Root-hygiene lint (root-directory-hygiene-cleanup: verify-root-sanctioned-files).

    python tests/lint/test_root_hygiene.py <repo_root>

Every top-level name that holds a tracked or not-ignored file ON DISK (first
path component of `git ls-files --cached --others --exclude-standard`) must be
listed in tests/lint/root_allowlist.txt. A new loose file or folder at the
repository root fails the run; so does an allowlist row that no longer exists
(the list may only describe the tree as it is). Ignored build output
(build/, build-variants/) is never listed.
Exit 0 = clean, 1 = violation, 2 = git unavailable.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
ALLOWLIST = Path(__file__).resolve().parent / "root_allowlist.txt"


def allowed_names() -> set[str]:
    names = set()
    for line in ALLOWLIST.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            names.add(line)
    return names


def tracked_top_level() -> set[str] | None:
    try:
        out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                             cwd=REPO, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"git ls-files failed: {exc}")
        return None
    # On-disk check: a file moved or deleted but not yet committed is still in
    # the index, and must not count as present.
    return {p.split("/", 1)[0] for p in out.decode("utf-8").split("\0") if p and (REPO / p).exists()}


def main() -> int:
    tracked = tracked_top_level()
    if tracked is None:
        return 2
    allowed = allowed_names()
    loose = sorted(tracked - allowed)
    stale = sorted(allowed - tracked)
    for name in loose:
        print(f"FAIL loose root entry '{name}': move it under a sanctioned directory "
              f"(.agents/AGENTS.md) or, if it belongs at the root, add it to {ALLOWLIST.name}")
    for name in stale:
        print(f"FAIL allowlist row '{name}' is not tracked any more: remove it from {ALLOWLIST.name}")
    print(f"root_hygiene: {len(tracked)} tracked root entries, {len(loose)} loose, {len(stale)} stale rows")
    return 1 if loose or stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
