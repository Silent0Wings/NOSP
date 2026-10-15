"""
Measure P/F/A (pass / red / n/a) for every step-player example exactly as CTest's
verify_<target> runs it: `<exe> --verify-all-levels` from the repository root.
No number is typed by hand (backlog `example-pfa-counts-pinned-all`,
sub-task `measure-all-13`).

    python tools/measure_example_pfa.py [--out .ignore/benchmark_results/example_pfa_counts.md]
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
VERIFY_RE = re.compile(r"VERIFY (OK|FAILED) \((\d+) steps, (\d+) checks: (\d+) pass, (\d+) red, (\d+) n/a, (\d+) level")
# An invariant line: "<step> <invariant text> <status> <detail>", status in ok / RED / n/a.
NA_RE = re.compile(r"^\s*\d+\s+(.*?)\s+n/a\s")
ADD_TEST_RE = re.compile(r'^add_test\("(verify_[^"]+)"((?:\s+"[^"]*")+)\)', re.M)


def examples():
    """(test name, argv) of every verify_* CTest, read from the generated CTestTestfile.cmake
    so the measurement uses exactly CTest's command line (incl. e.g. E09's --run-dir)."""
    text = (REPO / "build" / "CTestTestfile.cmake").read_text(encoding="utf-8")
    out = []
    for name, args in ADD_TEST_RE.findall(text):
        out.append((name, re.findall(r'"([^"]*)"', args)))
    return sorted(out)


def measure(argv):
    p = subprocess.run(argv, cwd=str(REPO), capture_output=True, text=True, timeout=900)
    out = p.stdout + p.stderr
    m = VERIFY_RE.search(out)
    na = Counter(m2.group(1).strip() for line in out.splitlines() if (m2 := NA_RE.match(line)))
    return p.returncode, m, na


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=REPO / ".ignore" / "benchmark_results" / "example_pfa_counts.md")
    a = ap.parse_args(argv)
    rows, na_rows, bad = [], [], 0
    for test, argv in examples():
        rc, m, na = measure(argv)
        if not m:
            rows.append(f"| `{test}` | rc {rc} | no VERIFY line | | | | | |")
            bad += 1
            continue
        verdict, steps, checks, p, f, nna, lv = m.groups()
        bad += verdict != "OK" or rc != 0
        rows.append(f"| `{test}` | {verdict} (rc {rc}) | {steps} | {checks} | {p} | {f} | {nna} | {lv} |")
        for inv, cnt in sorted(na.items()):
            na_rows.append(f"| `{test}` | {inv} | {cnt} |")
        if sum(na.values()) != int(nna):
            na_rows.append(f"| `{test}` | (parser mismatch: {sum(na.values())} parsed vs {nna} reported) | |")
    md = ["# Example P/F/A counts (measured, `example-pfa-counts-pinned-all`)", "",
          "Producer: `python tools/measure_example_pfa.py`; each example run as CTest runs it: "
          "`<exe> --verify-all-levels`, cwd = repository root. Every number below is parsed from program output.", "",
          "| example | verdict | steps | checks | pass | red | n/a | levels |", "|---|---|---|---|---|---|---|---|", *rows, "",
          "## Invariants reporting n/a (per example, count of n/a results)", "",
          "| example | invariant | n/a results |", "|---|---|---|", *na_rows, ""]
    a.out.write_text("\n".join(md), encoding="utf-8")
    print("\n".join(rows))
    print(f"{len(na_rows)} n/a invariant rows; written {a.out}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
