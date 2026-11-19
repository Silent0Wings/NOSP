"""todo-done-when-consistency-lint (concurrent-unattributed-writes-to-backlog >
done-when-consistency-gate, 2026-10-28): a ticked top-level `- [x]` entry must not
say, in its own Done-when / Result lines, that a criterion is UNMET / NOT MET.

Example that motivated it: `view-aligned-depth-slicing` was flipped to `[x]` while its own
status text read "Criterion 3 is UNMET". `test_todo_tick_consistency.py` checks parent vs
sub-task ticks and `test_todo_mirror_consistency.py` checks copies across files; this one
checks a checkbox against its own body.

Scope: lines of `.ignore/todo/todo*.md` and `.agents/todo.md`. A top-level entry starts at
a column-0 `- [x] ` / `- [ ] ` line and runs to the next column-0 `- [` line or heading.
Only ticked entries are examined. An offending line contains "Done when" or "Result"
(case-insensitive) AND one of UNMET / NOT MET / not met.

Ratchet like the other todo lints: offenders that existed when the lint landed are frozen in
`todo_done_when_baseline.txt` (`file::entry-key`); a NEW offender fails, and a baseline row
that no longer offends fails (remove it), so the baseline can only shrink.
`--write-baseline` regenerates it.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE = Path(__file__).with_name("todo_done_when_baseline.txt")

TOP = re.compile(r"^- \[([ x])\] (.*)$")
LEADING = re.compile(r"^(?:\[[^\]]*\]\s*|\U0001F195\s*|\U0001F525\s*|\U0001F534\s*|\*\*HIGH PRIORITY\*\*\s*|\([^)]*\)\s*)+")
NAME = re.compile(r"^(?:`([A-Za-z0-9][A-Za-z0-9_.-]*)`|\*\*([A-Za-z0-9][A-Za-z0-9_.-]*)\*\*)")
WHEN_OR_RESULT = re.compile(r"done when|result", re.IGNORECASE)
UNMET = re.compile(r"UNMET|NOT MET|not met")


def backlog_files(repo: Path) -> list[Path]:
    todo = repo / ".ignore" / "todo"
    files = sorted(todo.glob("todo*.md")) + [repo / ".agents" / "todo.md"]
    return [f for f in files if f.is_file()]


def entry_key(head: str) -> str:
    rest = LEADING.sub("", head)
    n = NAME.match(rest)
    if n:
        return n.group(1) or n.group(2)
    return "anon:" + re.sub(r"\s+", " ", rest)[:60]


def offenders(text: str) -> list[str]:
    """Entry keys of ticked top-level entries that contradict themselves."""
    out: list[str] = []
    cur: tuple[str, bool] | None = None  # (key, ticked)
    hit = False

    def flush() -> None:
        if cur and cur[1] and hit and cur[0] not in out:
            out.append(cur[0])

    for line in text.splitlines():
        m = TOP.match(line)
        if m or line.startswith("#") or line.startswith("---"):
            flush()
            cur, hit = ((entry_key(m.group(2)), m.group(1) == "x") if m else None), False
            if m and WHEN_OR_RESULT.search(line) and UNMET.search(line):
                hit = True
            continue
        if cur and WHEN_OR_RESULT.search(line) and UNMET.search(line):
            hit = True
    flush()
    return out


def current_rows(repo: Path) -> list[str]:
    rows = []
    for p in backlog_files(repo):
        rel = p.relative_to(repo).as_posix()
        rows += [f"{rel}::{k}" for k in offenders(p.read_text(encoding="utf-8"))]
    return sorted(set(rows))


def baseline_rows() -> set[str]:
    if not BASELINE.is_file():
        return set()
    return {l.strip() for l in BASELINE.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.startswith("#")}


def test_detector_catches_a_seeded_offender() -> None:
    text = ("- [x] **bad**: x\n  - **Done when:** criterion 3 is UNMET\n"
            "- [ ] **open-one**: x\n  - Result: NOT MET\n"
            "- [x] **clean**: x\n  - **Done when:** all green\n"
            "- [x] **notes**: x\n  - unrelated line says not met\n")
    assert offenders(text) == ["bad"], offenders(text)


def test_no_new_offenders() -> None:
    new = sorted(set(current_rows(REPO_ROOT)) - baseline_rows())
    assert not new, ("ticked entries whose Done-when / Result says UNMET / NOT MET "
                     "(untick them or fix the text): " + "; ".join(new))


def test_baseline_only_shrinks() -> None:
    stale = sorted(baseline_rows() - set(current_rows(REPO_ROOT)))
    assert not stale, "baseline rows that no longer offend -- remove them (--write-baseline): " + "; ".join(stale)


def main() -> int:
    if "--write-baseline" in sys.argv:
        rows = current_rows(REPO_ROOT)
        BASELINE.write_bytes(("# todo-done-when-consistency baseline: may only shrink\n"
                              + "".join(r + "\n" for r in rows)).encode("utf-8"))
        print(f"wrote {len(rows)} baseline rows to {BASELINE}")
        return 0
    tests = [test_detector_catches_a_seeded_offender, test_no_new_offenders, test_baseline_only_shrinks]
    failures = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {t.__name__}: {exc}")
    print(f"todo_done_when_consistency: {len(tests)} tests, {failures} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
