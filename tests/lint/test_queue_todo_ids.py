"""queue-todo-ids-lint: every `(todo: <id>)` reference in `.ignore/todo/queue.md` names an
entry of `.ignore/todo/todo.md`.

A todo id is any `**id**` or `` `id` `` on a list line of todo.md. In a reference the id is the
first word (`(todo: some-id, to extend)` refers to `some-id`). `(todo: pending)` and
`(todo: ...)` are the queue's own placeholders (entry still to be written; the legend) and are
only counted.

Ratchet: the mismatches that existed when this lint landed are frozen in
`queue_todo_ids_baseline.txt` (one `queue.md::id` per line). The lint fails on
  * any NEW reference without a todo entry, and
  * any baseline line that is no longer a mismatch (entry written, or reference gone),
so the baseline can only shrink. Regenerate it with
`python tests/lint/test_queue_todo_ids.py --write-baseline`.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TODO_DIR = REPO_ROOT / ".ignore" / "todo"
QUEUE = TODO_DIR / "queue.md"
TODO = TODO_DIR / "todo.md"
BASELINE = Path(__file__).with_name("queue_todo_ids_baseline.txt")

REF = re.compile(r"\(todo:\s*([^)]*)\)")
FIRST_WORD = re.compile(r"[A-Za-z0-9][\w.\-]*")
LIST_LINE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
MARKED = re.compile(r"\*\*([^*\n]+?)\*\*|`([^`\n]+?)`")
PLACEHOLDERS = {"pending"}


def queue_refs(text: str) -> tuple[list[str], int]:
    """(ids referenced by the queue, number of placeholder references)."""
    ids, placeholders = [], 0
    for raw in REF.findall(text):
        m = FIRST_WORD.search(raw)
        if not m or m.group(0) in PLACEHOLDERS:
            placeholders += 1
        else:
            ids.append(m.group(0))
    return ids, placeholders


def todo_ids(text: str) -> set[str]:
    """Every `**id**` or `` `id` `` on a list line."""
    out = set()
    for line in text.splitlines():
        if LIST_LINE.match(line):
            out.update((a or b).strip() for a, b in MARKED.findall(line))
    return out


def mismatches(queue_text: str, todo_text: str, name: str = "queue.md") -> list[str]:
    known = todo_ids(todo_text)
    return sorted({f"{name}::{i}" for i in queue_refs(queue_text)[0] if i not in known})


def current_mismatches() -> list[str]:
    return mismatches(QUEUE.read_text(encoding="utf-8"), TODO.read_text(encoding="utf-8"))


def read_baseline(path: Path = BASELINE) -> set[str]:
    if not path.is_file():
        return set()
    return {l.strip() for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.startswith("#")}


def _present() -> bool:
    return QUEUE.is_file() and TODO.is_file()  # a checkout without the backlog has nothing to lint


def test_no_new_queue_id_without_todo_entry():
    if not _present():
        return
    new = sorted(set(current_mismatches()) - read_baseline())
    assert not new, ("queue.md references a todo id that todo.md does not have (write the entry or fix the id; "
                     "do not baseline new ones): " + ", ".join(new))


def test_baseline_only_shrinks():
    if not _present():
        return
    stale = sorted(read_baseline() - set(current_mismatches()))
    assert not stale, ("baseline lists ids that no longer mismatch -- remove them "
                       "(python tests/lint/test_queue_todo_ids.py --write-baseline): " + ", ".join(stale))


def test_reference_parsing():
    text = ("Status: `(todo: ...)` = the id; `(todo: pending)` = to be written\n"
            "- [ ] a thing (todo: first-id)\n"
            "  1. step (todo: second_id, to extend) and (todo: pending; link redesign-99)\n"
            "- [x] no reference here\n"
            "- [ ] again (todo:first-id)\n")
    assert queue_refs(text) == (["first-id", "second_id", "first-id"], 3)


def test_todo_id_parsing():
    text = ("# **not-a-list-line**\n"
            "- [x] new **bold-id** (owner): text with `code-id` in it\n"
            "  * nested `nested-id`\n"
            "1. numbered **numbered-id**\n"
            "plain text **loose-id**\n")
    assert todo_ids(text) == {"bold-id", "code-id", "nested-id", "numbered-id"}


def test_mismatch_on_tiny_tree(tmp_path):
    queue = tmp_path / "queue.md"
    todo = tmp_path / "todo.md"
    queue.write_text("- [ ] a (todo: known-id)\n- [ ] b (todo: missing-id)\n- [ ] c (todo: pending)\n"
                     "- [ ] d (todo: missing-id)\n", encoding="utf-8")
    todo.write_text("- [ ] **known-id**: text\n- [ ] **other-id**: text\n", encoding="utf-8")
    found = mismatches(queue.read_text(encoding="utf-8"), todo.read_text(encoding="utf-8"))
    assert found == ["queue.md::missing-id"]
    base = tmp_path / "baseline.txt"
    base.write_bytes(b"# header\nqueue.md::missing-id\nqueue.md::fixed-id\n")
    assert sorted(set(found) - read_baseline(base)) == []
    assert sorted(read_baseline(base) - set(found)) == ["queue.md::fixed-id"]


def main(argv: list[str]) -> int:
    if "--write-baseline" in argv:
        rows = current_mismatches()
        # write_bytes keeps LF endings; write_text(newline=) needs Python 3.10 and CTest runs 3.9.
        BASELINE.write_bytes(("# queue-todo-ids-lint baseline (queue.md::id): may only shrink\n"
                              + "\n".join(rows) + "\n").encode("utf-8"))
        print(f"wrote {len(rows)} baseline rows to {BASELINE}")
        return 0
    import pytest
    return pytest.main([__file__, "-q"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
