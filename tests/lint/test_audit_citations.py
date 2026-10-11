"""audit-citation-lint: every `path`, `path:line[-end]` or `path#Lline[-Lend]` cited in an
audit report (`audits/*.md`) must name a file (or directory) that exists, and a cited
line must be within the file's length.

A path resolves if it exists under the repository root, under `tools/training/`, or
under any `playground/<idea>/` (audits cite flow scripts relative to their idea).

Ratchet, as the entry's consideration asks ("apply the check to new reports only"):
older audits cite files that were later moved or deleted. Those citations are frozen
in `audit_citation_baseline.txt` (`audit-file::citation` per line). The lint fails on
any citation that breaks and is NOT in the baseline, and on any baseline line that no
longer breaks, so the baseline can only shrink. Regenerate it with
`python tests/lint/test_audit_citations.py --write-baseline`.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
AUDITS = REPO_ROOT / "audits"
BASELINE = Path(__file__).with_name("audit_citation_baseline.txt")

CITATION = re.compile(
    r"(?<![\w/.-])((?:src|include|tests|tools|scripts|playground|cmake|examples|assets)/[\w./+-]+\.\w+)"
    r"(?::(\d+)(?:-(\d+))?|#L(\d+)(?:-L?(\d+))?)?")


def _roots(repo: Path) -> list[Path]:
    roots = [repo, repo / "tools" / "training"]
    roots += sorted(p for p in (repo / "playground").glob("*") if p.is_dir())
    return roots


def _line_count(path: Path) -> int:
    with path.open(encoding="utf-8", errors="replace") as f:
        return sum(1 for _ in f)


def broken_citations(audit_name: str, text: str, repo: Path = REPO_ROOT) -> list[str]:
    """`audit::citation` for every citation that names nothing, or a line past EOF."""
    roots = _roots(repo)
    out = []
    for m in CITATION.finditer(text):
        rel = m.group(1)
        line = int(m.group(2) or m.group(4) or 0)
        end = int(m.group(3) or m.group(5) or 0)
        hit = next((r / rel for r in roots if (r / rel).exists()), None)
        if hit is None:
            out.append(f"{audit_name}::{m.group(0)}")
        elif line and hit.is_file() and max(line, end) > _line_count(hit):
            out.append(f"{audit_name}::{m.group(0)}")
    return out


def current_broken() -> list[str]:
    found = []
    for audit in sorted(AUDITS.glob("*.md")):
        found += broken_citations(audit.name, audit.read_text(encoding="utf-8", errors="replace"))
    return sorted(set(found))


def read_baseline() -> set[str]:
    if not BASELINE.is_file():
        return set()
    return {l.strip() for l in BASELINE.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.startswith("#")}


def test_no_new_broken_citations():
    if not AUDITS.is_dir():
        return
    new = sorted(set(current_broken()) - read_baseline())
    assert not new, "audit cites a missing file or a line past EOF: " + ", ".join(new)


def test_baseline_only_shrinks():
    if not AUDITS.is_dir():
        return
    stale = sorted(read_baseline() - set(current_broken()))
    assert not stale, ("baseline lists citations that now resolve -- remove them "
                       "(--write-baseline): " + ", ".join(stale))


def test_detector_catches_seeded_citations():
    text = ("see `tests/lint/test_audit_citations.py:1` (fine), "
            "`tests/lint/test_audit_citations.py:999999` (past EOF), "
            "`src/does/not/exist.cpp:3` (missing) and `tests/lint/test_audit_citations.py#L2` (fine)")
    assert broken_citations("seed.md", text) == [
        "seed.md::tests/lint/test_audit_citations.py:999999",
        "seed.md::src/does/not/exist.cpp:3",
    ]


if __name__ == "__main__":
    if "--write-baseline" in sys.argv:
        rows = current_broken()
        # write_bytes keeps LF endings; write_text(newline=) needs Python 3.10 and CTest runs 3.9.
        BASELINE.write_bytes(("# audit-citation-lint baseline: may only shrink\n"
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
    print(f"audit_citations: {len(tests)} tests, {failures} failures")
    sys.exit(1 if failures else 0)
