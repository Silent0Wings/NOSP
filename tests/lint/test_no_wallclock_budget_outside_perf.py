"""
No wall-clock budget may be asserted in the default (correctness) test suite
(perf-budget-tests-serial).

Timing / throughput assertions belong behind `--perf` (registered as
`<name>_perf`, LABELS perf, RUN_SERIAL; tests/PerfHarness.hpp). In source,
such an assertion must sit on a line guarded by `g_perf`, e.g.
`if (g_perf) CHECK(ms < kBudgetMs);`, or inside an `if (g_perf) {` block.
Geometry bounds whose names happen to end in "us"/"ms" are allowlisted by
file:pattern with a reason.
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Load can only make a TIME larger or a RATE smaller, so only two shapes are
# load-sensitive budgets: `<time> < bound` and `<rate> > bound` (with <=, >=
# alike). `time > 0`, `p99 >= p50`, `elapsed > sleep` can never fail by load.
COMPARISON = re.compile(r"([A-Za-z_][\w.]*(?:\(\))?)\s*(<=?|>=?)\s*([\w.+\-]+)")
# Unit as suffix (elapsedMs, sweepMs, avgUs) or as prefix (usPerCall, msPerFrame).
TIME_NAME = re.compile(r"(?:Ms|ms|Us|us|Micros|Millis|Sec|Seconds)$|^(?:us|ms|ns|sec)[A-Z]")
RATE_NAME = re.compile(r"(?:Rate|rate|PerSec)$")
CHECK_CALL = re.compile(r"\bCHECK\((.*)\)")

# (file suffix, substring on the line, reason): names that end like a unit but are not time.
ALLOW = [
    ("tests/render/test_viewpoint_radar.cpp", "nearNpRadius", "geometry radius, not a time"),
    ("tests/spatial/test_plane_retention_probe.cpp", "validRadius", "geometry radius, not a time"),
    ("tests/neural/test_runtime_replay.cpp", "hitRate >= 0.9", "cache hits / lookups, a count ratio, not a time"),
    ("tests/neural/test_runtime_replay.cpp", "rebuildsPerSec <= 15.0",
     "rebuilds per SIMULATED second (frame i at t = i / hz), never the wall clock"),
]


def is_budget(expr):
    for lhs, op, rhs in COMPARISON.findall(expr):
        name = lhs.split(".")[-1].rstrip("()")
        if name.endswith("dius"):  # radius, not a time unit
            continue
        if TIME_NAME.search(name) and op.startswith("<"):
            return True
        if RATE_NAME.search(name) and op.startswith(">") and rhs not in ("0", "0.0", "0.0f"):
            return True
    return False


def violations_in(rel, text):
    errors = []
    perf_depth = None  # brace depth at which an `if (g_perf) {` block opened
    depth = 0
    for lineno, line in enumerate(text.splitlines(), 1):
        code = line.split("//", 1)[0]
        if perf_depth is None and re.search(r"if\s*\(\s*g_perf\s*\)\s*\{", code):
            perf_depth = depth
        m = CHECK_CALL.search(code)
        if m and is_budget(m.group(1)) and "g_perf" not in code and perf_depth is None:
            if not any(rel.endswith(f) and s in code for f, s, _ in ALLOW):
                errors.append(f"{rel}:{lineno}: wall-clock assertion outside --perf: {line.strip()}")
        depth += code.count("{") - code.count("}")
        if perf_depth is not None and depth <= perf_depth:
            perf_depth = None
    return errors


def test_no_timing_assert_outside_perf():
    errors = []
    for path in sorted((REPO_ROOT / "tests").rglob("*.cpp")):
        rel = path.relative_to(REPO_ROOT).as_posix()
        errors += violations_in(rel, path.read_text(encoding="utf-8", errors="replace"))
    assert not errors, "\n".join(errors)


# Python tests (wallclock-lint-python-coverage): an `assert` / `expect(` that
# bounds a time-like quantity from above, outside an `if PERF_MODE:` block.
PY_TIME_NAME = r"(?:secs|seconds|elapsed\w*|duration\w*|\w+_secs?|\w+_ms|\w+_us|wall\w*)"
PY_BOUND = re.compile(r"\b(?:assert|expect\()\s*.*?\b" + PY_TIME_NAME + r"\s*<=?\s*[\d.]")
PY_DIRS = ("tests", "tools/training/tests", "playground/_shared")


def py_violations_in(rel, text):
    errors = []
    guard_indent = None
    for lineno, line in enumerate(text.splitlines(), 1):
        code = line.split("#", 1)[0]
        if not code.strip():
            continue
        indent = len(code) - len(code.lstrip())
        if guard_indent is not None and indent <= guard_indent:
            guard_indent = None
        if re.search(r"\bif\s+PERF_MODE\b", code):
            guard_indent = indent
            continue
        if guard_indent is None and PY_BOUND.search(code):
            errors.append(f"{rel}:{lineno}: wall-clock bound outside --perf: {line.strip()}")
    return errors


def test_no_python_timing_assert_outside_perf():
    errors = []
    for d in PY_DIRS:
        root = REPO_ROOT / d
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.py")):
            if ".venv" in path.parts or "fixtures" in path.parts:
                continue
            rel = path.relative_to(REPO_ROOT).as_posix()
            if rel == "tests/lint/test_no_wallclock_budget_outside_perf.py":
                continue  # this file's seeded examples
            errors += py_violations_in(rel, path.read_text(encoding="utf-8", errors="replace"))
    assert not errors, "\n".join(errors)


def test_python_seeded_cases():
    bad = 'def perf():\n    secs = time.time() - t0\n    expect(secs < 30.0, "P1")\n'
    assert py_violations_in("tests/x.py", bad), "an unguarded upper bound on secs must be reported"
    guarded = 'def perf():\n    secs = time.time() - t0\n    if PERF_MODE:\n        expect(secs < 30.0, "P1")\n'
    assert py_violations_in("tests/x.py", guarded) == []
    lower = 'assert elapsed_ms > 5.0\n'  # a lower bound cannot fail by load
    assert py_violations_in("tests/x.py", lower) == []


def test_seeded_cases():
    bad = "void T() {\n    CHECK(ms < 5.0);\n}\n"
    assert violations_in("tests/x.cpp", bad), "a bare timing CHECK must be reported"
    guarded_line = "void T() {\n    if (g_perf) CHECK(ms < kBudgetMs);\n}\n"
    assert violations_in("tests/x.cpp", guarded_line) == []
    guarded_block = "void T() {\n    if (g_perf) {\n        CHECK(rate > kFloor);\n    }\n    CHECK(count == 3);\n}\n"
    assert violations_in("tests/x.cpp", guarded_block) == []
    after_block = guarded_block.replace("CHECK(count == 3);", "CHECK(readRate > 5.0);")
    assert violations_in("tests/x.cpp", after_block), "a CHECK after the perf block closes is not guarded"
    commented = "// CHECK(ms < 5.0);\n"
    assert violations_in("tests/x.cpp", commented) == []
    # Load-independent shapes stay legal outside --perf.
    for safe in ("CHECK(elapsedUs > 1000.0);", "CHECK(stats.p99Us >= stats.p50Us);",
                 "CHECK(st.lastInferenceLatencyMs >= 0.0f);", "CHECK(radius > 0.0f);",
                 "CHECK(res.degenerateCount >= 1);", "CHECK(costUseless > cost2);"):
        assert violations_in("tests/x.cpp", safe + "\n") == [], safe
    # Load-sensitive shapes are caught, including throughput floors.
    for bad_line in ("CHECK(medianMs < kBudgetMs);", "CHECK(readRate > 500000.0);",
                     "CHECK(stats.p99Us <= 50.0);", "CHECK(usPerCall < 1.0);"):
        assert violations_in("tests/x.cpp", bad_line + "\n"), bad_line


if __name__ == "__main__":
    # Plain-Python runner so CTest (no_wallclock_budget_lint) needs no pytest.
    failures = 0
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {name}: {exc}")
    print(f"no_wallclock_budget_outside_perf: {len(tests)} tests, {failures} failures")
    sys.exit(1 if failures else 0)
