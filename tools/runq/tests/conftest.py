"""Fixtures for the runq tests: a small fake repo with one finished idea run and the six record files."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

IDEA = "900_fixture_node_pruning"

VERDICT = {
    "idea": IDEA,
    "verdict": "PASS",
    "exit_code": 0,
    "gate": "for every size tier ...",
    "passed": 3,
    "total": 3,
    "key_metrics": {
        "median_ratio_vs_backface_T100k": 0.969099717,
        "ci_upper_vs_backface_T100k": 0.972455258,
        "aa_pooled_ratio_T100k": 0.999941867,
        "aa_pooled_half_width_T100k": 0.000710735,
        "median_ratio_vs_backface_T250k": 0.900936608,
        "ci_upper_vs_backface_T250k": 0.903741507,
        "aa_pooled_ratio_T250k": 0.999560864,
        "aa_pooled_half_width_T250k": 0.000486568,
        "median_ratio_vs_backface_T500k": 0.819287654,
        "ci_upper_vs_backface_T500k": 0.830226027,
        "aa_pooled_ratio_T500k": 1.000289733,
        "aa_pooled_half_width_T500k": 0.000515974,
    },
    "mode": "full",
    "report": "09_summary/gate_summary.md",
    "detail": "every tier must satisfy median_ratio_vs_backface < 1 and ci_upper_vs_backface < 1: 3/3 pass; Gate declared 2026-11-13.",
    "finished_utc": "2026-11-17T00:20:00+00:00",
    "provenance": {"stages": [
        {"name": "source", "status": "ran", "finished_utc": "2026-11-16T23:08:50+00:00"},
        {"name": "train", "status": "ran", "finished_utc": "2026-11-16T23:40:00+00:00"},
        {"name": "draw", "status": "ran", "finished_utc": "2026-11-17T00:15:00+00:00"},
        {"name": "summary", "status": "ran", "finished_utc": "2026-11-17T00:20:00+00:00"},
    ]},
}

HARDWARE = """# Measured run: INVALID: measured under foreign load

- command: `cmd /c call run_all.bat`
- started 2026-11-16T23:08:49+00:00, ended 2026-11-17T00:20:04+00:00, 4276 s; command exit code 0

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 1.5 % / during #2 10.8 % / during #3 27.9 % / end 0.9 % (limit 8 %); worst at during #3: comet 182.5 % of a core, git 50 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-16T23:10:54Z | 1.5 % | claude 5.4 % of a core |
| during #2 | 2026-11-16T23:23:26Z | 10.8 % | git 123 % of a core |
| during #3 | 2026-11-16T23:25:33Z | 27.9 % | comet 182.5 % of a core |
| end | 2026-11-17T00:20:04Z | 0.9 % | claude 2.3 % of a core |
"""

SUMMARY = """# 900 - gate summary (full run)

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_backface < 1 and ci_upper_vs_backface < 1: 3/3 pass).
"""

OWNER = """# Owner decisions

## Round 1

1. First rule.
2. Second rule.

## Later

56. **Idea 899 (owner 2026-11-16): something.** Built as idea 900.

57. **Faster runs (owner):** the cooldown
continues on a second line.
"""

CATALOG_LINES = [
    '{',
    '  "families": [',
    '    {"id": "culling", "title": "Culling", "intro": "x"}',
    '  ],',
    '  "ideas": [',
    '    {"id": "899_other", "family": "culling", "one_line": "other", "gate_note": "Other note \\u00b5."},',
    '    {"id": "%s", "family": "culling", "one_line": "fixture µ", "plans": ["plan_fixture.md"], '
    '"backlog": ["fixture-node-pruning"], "gate_note": "Idea 100\'s gate, unchanged (owner_decisions item 56)."}' % IDEA,
    '  ]',
    '}',
]

TODO = """# Todo

- [ ] 🆕 **fixture-node-pruning** (owner, 2026-11-16, item 56; idea 900): coded, pinned.
  - [ ] `run-fixture-node-pruning`: quick, full; then the family re-runs.
- [ ] **another-entry**: unrelated.
"""

PLAN = """# Plan: fixture

## 7. What it does not say

- nothing.

## 8. Execution log

- 2026-11-15 (main session): quick run INCOMPLETE as expected.

## 9. Appendix

text
"""

VERDICTS = """# Verdicts recorded

| Idea | Verdict | Numbers | Record | Cause / note | owner_decisions |
|---|---|---|---|---|---|
| 102 per-node LOD | FAIL | ties | VALID | | earlier |
| 899 other | PASS 3/3 | 0.97 | VALID | | 55 |
| 121 cell mask one mesh | BLOCKED | | VALID | | earlier |
| 950 later | FAIL | | VALID | | 60 |

Not yet run: 123.
"""

STATE = """# State at stop

## Update 2026-11-16 (main session)

Idea 899's full run: PASS.
"""


def crlf(s: str) -> str:
    return s.replace("\n", "\r\n")


def write(path: Path, text: str, eol: str = "\r\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace("\n", eol))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    out = r / "playground" / "_output" / IDEA / "full"
    out.mkdir(parents=True)
    (out / "verdict.json").write_text(json.dumps(VERDICT, indent=2), encoding="utf-8")
    write(out / "hardware_run.md", HARDWARE, "\n")
    write(out / "09_summary" / "gate_summary.md", SUMMARY, "\n")
    write(r / "playground" / IDEA / "README.md", "Plan: `.ignore/implementation/plan_fixture.md`\n", "\n")
    write(r / ".ignore" / "owner_decisions.md", OWNER)
    write(r / "doc" / "ideas" / "catalog.json", "\n".join(CATALOG_LINES) + "\n")
    write(r / ".ignore" / "todo" / "todo.md", TODO)
    write(r / ".ignore" / "implementation" / "plan_fixture.md", PLAN)
    for h in ("handoff_a", "handoff_b"):
        write(tmp_path / h / "02_VERDICTS.md", VERDICTS)
        write(tmp_path / h / "11_STATE_AT_STOP.md", STATE)
    return r


@pytest.fixture
def handoffs(repo: Path):
    return [repo.parent / "handoff_a", repo.parent / "handoff_b"]


def snapshot(repo: Path, handoffs) -> dict:
    files = [repo / ".ignore" / "owner_decisions.md", repo / "doc" / "ideas" / "catalog.json",
             repo / ".ignore" / "todo" / "todo.md", repo / ".ignore" / "implementation" / "plan_fixture.md"]
    for h in handoffs:
        files += [h / "02_VERDICTS.md", h / "11_STATE_AT_STOP.md"]
    return {str(f): f.read_bytes() for f in files}
