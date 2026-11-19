"""
Rule-9 lint: no fake data in playground flows (PLAYGROUND_RULES.md rule 9;
plan_playground_fake_data_purge.md Stage 2 Item 4).

    python tests/lint/test_playground_rule9.py [repo_root] [--write-baseline]

1. Self-test first: the seeded fixture must trigger all seven rules, and the import
   resolver must see a tools/ module behind a known flow, or the run fails.
2. Then scan every playground flow script and shared helper, plus every tools/ module
   those flows import (transitively). Violations in playground files fail the run.
   Violations in imported tools/ modules are grandfathered in
   rule9_imported_baseline.txt (backlog entry rule9-lint-scan-imported-modules): a new one
   fails, and a baseline line that no longer occurs fails too, so the baseline only shrinks.
   'decorative-training' is a warning only.
The import resolver lives in playground/_shared/import_scan.py (shared with integrity C1/C5).
Exit 0 = clean, 1 = violation or self-test failure.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

# Under pytest, sys.argv is pytest's own command line, so only a script run reads it.
_ARGS = [a for a in sys.argv[1:] if not a.startswith("--")] if __name__ == "__main__" else []
REPO = Path(_ARGS[0]).resolve() if _ARGS else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "playground" / "_shared"))

import import_scan as scan  # noqa: E402
import rule9_patterns as r9  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "rule9_seeded_violation.py"
BASELINE = Path(__file__).resolve().with_name("rule9_imported_baseline.txt")
# Flow whose import of tools/training/model2_learned_lut.py proves the resolver is alive.
RESOLVER_PROBE_FLOW = Path("playground/15_model2_learned_lut/scripts/run_flow.py")
RESOLVER_PROBE_TARGET = Path("tools/training/model2_learned_lut.py")


def selftest() -> list[str]:
    """Return the rules the seeded fixture failed to trigger (empty = lint is alive)."""
    found = {v.rule for v in r9.check_files([FIXTURE])}
    found |= {v.rule for v in r9.decorative_check([FIXTURE])}
    return [rule for rule in r9.RULES if rule not in found]


def imported_modules(flow_files: list[Path], repo: Path) -> list[Path]:
    """tools/ modules the flow scripts import, transitively (see import_scan)."""
    return scan.imported_modules(flow_files, repo)


def import_selftest(repo: Path) -> str | None:
    """Error text when the resolver misses the known tools/ import of the probe flow."""
    probe = repo / RESOLVER_PROBE_FLOW
    if not probe.is_file():
        return f"probe flow missing: {RESOLVER_PROBE_FLOW.as_posix()}"
    got = imported_modules([probe], repo)
    expected = (repo / RESOLVER_PROBE_TARGET).resolve()
    if expected not in got:
        return (f"{RESOLVER_PROBE_FLOW.as_posix()} did not resolve to "
                f"{RESOLVER_PROBE_TARGET.as_posix()} (resolved {len(got)} tools module(s))")
    return None


def _key(v: r9.Violation) -> str:
    """Stable baseline key: relpath::rule::line-snippet (no line numbers)."""
    return scan.baseline_key(v, REPO)


def read_baseline() -> Counter:
    return scan.read_baseline(BASELINE)


def main() -> int:
    missing = selftest()
    if missing:
        print(f"SELF-TEST FAILED: seeded fixture did not trigger: {', '.join(missing)}")
        return 1
    print(f"self-test: {len(r9.RULES)}/{len(r9.RULES)} seeded rules caught")

    flows = sorted(REPO.glob("playground/*/scripts/*.py"))
    imported = imported_modules(flows, REPO)
    err = import_selftest(REPO)
    if err or not imported:
        print(f"SELF-TEST FAILED: import resolver: {err or 'zero tools modules imported across all flows'}")
        return 1
    print(f"import-resolver self-test: ok ({len(imported)} tools modules reachable from flows)")

    tools_set = set(imported)
    files = sorted({p.resolve() for p in r9.tree_files(REPO)} | tools_set)
    violations = r9.check_files(files) + r9.decorative_check(files)
    violations.sort(key=lambda v: (str(v.path), v.line))
    in_tools = [v for v in violations if v.path.resolve() in tools_set]
    in_play = [v for v in violations if v.path.resolve() not in tools_set]
    tool_fail = [v for v in in_tools if v.rule not in r9.WARNING_RULES]

    if "--write-baseline" in sys.argv:
        rows = sorted(_key(v) for v in tool_fail)
        header = ("# rule9 imported-module baseline (backlog rule9-lint-scan-imported-modules): "
                  "may only shrink\n")
        # write_bytes keeps LF endings; write_text(newline=) needs Python 3.10 and CTest runs 3.9.
        BASELINE.write_bytes((header + "\n".join(rows) + "\n").encode("utf-8"))
        print(f"wrote {len(rows)} baseline rows to {BASELINE}")
        return 0

    # Grandfather: each baseline row absorbs one matching violation (multiset, so a
    # duplicated snippet stays counted). Whatever is left over is new.
    budget = read_baseline()
    base_total = Counter(budget)
    new_ids: set[int] = set()
    grandfathered = 0
    for v in tool_fail:
        key = _key(v)
        if budget[key] > 0:
            budget[key] -= 1
            grandfathered += 1
        else:
            new_ids.add(id(v))
    stale = sorted((base_total - Counter(_key(v) for v in tool_fail)).elements())

    for v in violations:
        rel = v.path.resolve().relative_to(REPO).as_posix()
        if v.rule in r9.WARNING_RULES:
            print(f"WARN {rel}:{v.line}: [{v.rule}] {v.snippet}")
        elif v.path.resolve() in tools_set:
            if id(v) in new_ids:
                print(f"FAIL {rel}:{v.line}: [{v.rule}] {v.snippet} (imported tools module, not in baseline)")
        else:
            print(f"FAIL {rel}:{v.line}: [{v.rule}] {v.snippet}")
    for key in stale:
        print(f"FAIL baseline entry no longer occurs -- remove it (--write-baseline): {key}")

    play_fail = [v for v in in_play if v.rule not in r9.WARNING_RULES]
    n_warn = sum(1 for v in violations if v.rule in r9.WARNING_RULES)
    print(f"\nscanned {len(files)} files ({len(tools_set)} imported tools modules): "
          f"{len(play_fail) + len(new_ids)} violation(s), {len(stale)} stale baseline row(s), "
          f"{n_warn} warning(s), {grandfathered} grandfathered")
    return 1 if (play_fail or new_ids or stale) else 0


def test_rule9() -> None:
    """pytest entry: the same run as the script with no arguments."""
    assert main() == 0


if __name__ == "__main__":
    raise SystemExit(main())
