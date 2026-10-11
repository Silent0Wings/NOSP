"""backlog-tick-consistency-lint: a parent backlog entry ticked `[x]` must not keep
open `[ ]` sub-tasks (`.ignore/todo/todo*.md`).

Ratchet, not a big-bang rule: the violations that existed when this lint landed are
frozen in `todo_tick_baseline.txt` (one `file::entry-name` per line). The lint fails on
  * any NEW violation (not in the baseline), and
  * any baseline line that is no longer a violation (fixed or renamed),
so the baseline can only shrink. Regenerate it after fixing entries with
`python tests/lint/test_todo_tick_consistency.py --write-baseline`.

A sub-task is an indented `- [ ]` / `- [x]` line under the parent, up to the next
top-level `- [ ]` / `- [x]` line or heading.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TODO_DIR = REPO_ROOT / ".ignore" / "todo"
BASELINE = Path(__file__).with_name("todo_tick_baseline.txt")

PARENT = re.compile(r"^- \[([ x])\][^\n]*?\*\*([^*]+)\*\*")
NEXT_TOP = re.compile(r"^- \[[ x]\]|^#")
OPEN_SUB = re.compile(r"^\s+- \[ \]")


def violations_in(name: str, text: str) -> list[str]:
    """`file::entry` for every ticked parent with at least one open sub-task."""
    lines = text.splitlines()
    out = []
    for i, line in enumerate(lines):
        m = PARENT.match(line)
        if not m or m.group(1) != "x":
            continue
        j = i + 1
        while j < len(lines) and not NEXT_TOP.match(lines[j]):
            if OPEN_SUB.match(lines[j]):
                out.append(f"{name}::{m.group(2).strip()}")
                break
            j += 1
    return out


def current_violations() -> list[str]:
    found = []
    for f in sorted(TODO_DIR.glob("todo*.md")):
        found += violations_in(f.name, f.read_text(encoding="utf-8"))
    return sorted(set(found))


def read_baseline() -> set[str]:
    if not BASELINE.is_file():
        return set()
    return {l.strip() for l in BASELINE.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.startswith("#")}


def test_no_new_tick_violations():
    if not TODO_DIR.is_dir():
        return  # a checkout without the backlog has nothing to lint
    new = sorted(set(current_violations()) - read_baseline())
    assert not new, ("parent ticked [x] with open sub-tasks (tick or reopen; do not baseline new ones): "
                     + ", ".join(new))


def test_baseline_only_shrinks():
    if not TODO_DIR.is_dir():
        return
    stale = sorted(read_baseline() - set(current_violations()))
    assert not stale, ("baseline lists entries that no longer violate -- remove them "
                       "(--write-baseline): " + ", ".join(stale))


def test_detector_catches_a_seeded_violation():
    seeded = ("- [x] **parent-a**: done\n  - [ ] still open\n"
              "- [x] **parent-b**: done\n  - [x] closed\n"
              "- [ ] **parent-c**: open\n  - [ ] open\n")
    assert violations_in("seed.md", seeded) == ["seed.md::parent-a"]


if __name__ == "__main__":
    if "--write-baseline" in sys.argv:
        rows = current_violations()
        # write_bytes keeps LF endings; write_text(newline=) needs Python 3.10 and CTest runs 3.9.
        BASELINE.write_bytes(("# backlog-tick-consistency-lint baseline: may only shrink\n"
                              + "\n".join(rows) + "\n").encode("utf-8"))
        print(f"wrote {len(rows)} baseline rows to {BASELINE}")
        sys.exit(0)
    failures = 0
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {name}: {exc}")
    print(f"todo_tick_consistency: {len(tests)} tests, {failures} failures")
    sys.exit(1 if failures else 0)
