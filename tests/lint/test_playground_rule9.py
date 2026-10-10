"""
Rule-9 lint: no fake data in playground flows (PLAYGROUND_RULES.md rule 9;
plan_playground_fake_data_purge.md Stage 2 Item 4).

    python tests/lint/test_playground_rule9.py <repo_root>

1. Self-test first: the seeded fixture must trigger all seven rules, or the lint
   itself is broken and the run fails.
2. Then scan every playground flow script and shared helper.
   Violations fail the run (exit 1). 'decorative-training' is a warning only.
Exit 0 = clean, 1 = violation or self-test failure.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "playground" / "_shared"))

import rule9_patterns as r9  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "rule9_seeded_violation.py"


def selftest() -> list[str]:
    """Return the rules the seeded fixture failed to trigger (empty = lint is alive)."""
    found = {v.rule for v in r9.check_files([FIXTURE])}
    found |= {v.rule for v in r9.decorative_check([FIXTURE])}
    return [rule for rule in r9.RULES if rule not in found]


def main() -> int:
    missing = selftest()
    if missing:
        print(f"SELF-TEST FAILED: seeded fixture did not trigger: {', '.join(missing)}")
        return 1
    print(f"self-test: {len(r9.RULES)}/{len(r9.RULES)} seeded rules caught")

    files = r9.tree_files(REPO)
    violations = r9.check_files(files) + r9.decorative_check(files)
    violations.sort(key=lambda v: (str(v.path), v.line))
    for v in violations:
        level = "WARN " if v.rule in r9.WARNING_RULES else "FAIL "
        rel = v.path.resolve().relative_to(REPO).as_posix()
        print(f"{level}{rel}:{v.line}: [{v.rule}] {v.snippet}")

    failures = [v for v in violations if v.rule not in r9.WARNING_RULES]
    print(f"\nscanned {len(files)} files: {len(failures)} violation(s), "
          f"{len(violations) - len(failures)} warning(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
