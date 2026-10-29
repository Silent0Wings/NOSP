"""todo-mirror-consistency-lint (subcategory-sync, 2026-10-28): an entry mirrored in
more than one backlog file must carry the same tick state everywhere.

`.ignore/todo/todo.md` mirrors entries of the sub-category files (`todo_*.md`) and of
`.agents/todo.md`. A mirror that is ticked in one file and open in another is how the
backlog drifted (batch 17 repaired 28 of them by hand). An entry is keyed by its name:
the first `` `slug` `` or `**name**` right after the checkbox (in-progress / ambiguity
markers and emoji are skipped). A key that occurs more than once inside one file is
ambiguous and ignored.

Ratchet like `test_todo_tick_consistency.py`: mismatches that existed when the lint
landed are frozen in `todo_mirror_baseline.txt`; a NEW mismatch fails, and a baseline
row that no longer mismatches fails (remove it), so the baseline can only shrink.
`--write-baseline` regenerates it.
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE = Path(__file__).with_name("todo_mirror_baseline.txt")

ITEM = re.compile(r"^\s*- \[([ x])\] (.*)$")
# Markers that may precede the entry name.
LEADING = re.compile(r"^(?:\[[^\]]*\]\s*|🆕\s*|🔥\s*|🔴\s*|\*\*HIGH PRIORITY\*\*\s*|\([^)]*\)\s*)+")
NAME = re.compile(r"^(?:`([A-Za-z0-9][A-Za-z0-9_.-]*)`|\*\*([A-Za-z0-9][A-Za-z0-9_.-]*)\*\*)")


def backlog_files(repo: Path) -> list[Path]:
    todo = repo / ".ignore" / "todo"
    files = [todo / "todo.md"] + sorted(todo.glob("todo_*.md")) + [repo / ".agents" / "todo.md"]
    return [f for f in files if f.is_file()]


def entry_states(text: str) -> dict[str, str]:
    """name -> ' ' or 'x' for every uniquely named checklist item in one file."""
    seen: dict[str, str] = {}
    dup: set[str] = set()
    for line in text.splitlines():
        m = ITEM.match(line)
        if not m:
            continue
        rest = LEADING.sub("", m.group(2))
        n = NAME.match(rest)
        if not n:
            continue
        key = n.group(1) or n.group(2)
        if key in seen:
            dup.add(key)
        seen[key] = m.group(1)
    return {k: v for k, v in seen.items() if k not in dup}


def mismatches(files: dict[str, str]) -> list[str]:
    """`key::file=state,...` for every key whose tick state differs between files."""
    states: dict[str, dict[str, str]] = defaultdict(dict)
    for name, text in files.items():
        for key, st in entry_states(text).items():
            states[key][name] = st
    out = []
    for key, per in sorted(states.items()):
        if len(per) > 1 and len(set(per.values())) > 1:
            out.append(key + "::" + ",".join(f"{f}={'x' if s == 'x' else 'open'}" for f, s in sorted(per.items())))
    return out


def load_files(repo: Path) -> dict[str, str]:
    return {p.relative_to(repo).as_posix(): p.read_text(encoding="utf-8") for p in backlog_files(repo)}


def baseline_rows() -> set[str]:
    if not BASELINE.is_file():
        return set()
    return {l.strip() for l in BASELINE.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.startswith("#")}


def test_detector_catches_a_seeded_mismatch() -> None:
    files = {"a.md": "- [x] **alpha**: done\n- [ ] `beta`: open\n",
             "b.md": "- [ ] **alpha**: mirror\n- [ ] [ambigious] `beta`: open too\n"}
    got = mismatches(files)
    assert got == ["alpha::a.md=x,b.md=open"], got


def test_no_new_mismatches() -> None:
    current = set(mismatches(load_files(REPO_ROOT)))
    new = sorted(current - baseline_rows())
    assert not new, "mirrored entries with different tick states (tick the stale copy): " + "; ".join(new)


def test_baseline_only_shrinks() -> None:
    current = set(mismatches(load_files(REPO_ROOT)))
    stale = sorted(baseline_rows() - current)
    assert not stale, "baseline lists rows that no longer mismatch -- remove them (--write-baseline): " + "; ".join(stale)


def main() -> int:
    if "--write-baseline" in sys.argv:
        rows = mismatches(load_files(REPO_ROOT))
        BASELINE.write_bytes(("# todo-mirror-consistency baseline: may only shrink\n"
                              + "".join(r + "\n" for r in rows)).encode("utf-8"))
        print(f"wrote {len(rows)} baseline rows to {BASELINE}")
        return 0
    tests = [test_detector_catches_a_seeded_mismatch, test_no_new_mismatches, test_baseline_only_shrinks]
    failures = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {t.__name__}: {exc}")
    print(f"todo_mirror_consistency: {len(tests)} tests, {failures} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
