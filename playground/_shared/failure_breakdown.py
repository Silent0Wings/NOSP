"""
Failure-breakdown section for FAIL / BLOCKED summaries (plan_failure_breakdown_standard.md
section 2.3).

Every FAIL or BLOCKED summary carries a `## Failure breakdown` section with seven labelled
fields, each on its own bullet `- **Label:** text`:

    Phase split, Dominant phase, Class, Break-even, Oracle headroom,
    Tested in the claimed form, Successor or close

`build_section` writes that section from a phases.csv row and the human-written answers;
`check_summary` verifies that a summary carries one (the standard's check, to be called
beside integrity.check_verdict_is_legitimate by the owner's later edit). Pure functions:
nothing is run and no file is read or written.

    md = build_section(row=row, gated_cpu_total_ns=gated_ns, failure_class="implementation overhead",
                       break_even="infer must cost under 5 us per decision",
                       oracle_headroom="oracle arm 1.4x faster: headroom exists",
                       tested_in_claimed_form="yes, C++ session, one call per decision",
                       successor="122b with the reused session")
    problems = check_verdict("FAIL", md)   # [] when complete
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase_timing as pt  # noqa: E402

SECTION_HEADING = "## Failure breakdown"
CLASSES: Sequence[str] = ("idea", "model degenerate", "implementation overhead", "measurement",
                          "gate rule")
NEEDS_SECTION: Sequence[str] = ("FAIL", "BLOCKED")
FIELD_LABELS: Sequence[str] = ("Phase split", "Dominant phase", "Class", "Break-even",
                               "Oracle headroom", "Tested in the claimed form", "Successor or close")
PHASE_TABLE_HEADER = "| Phase |"


def _section_text(md: str) -> Optional[str]:
    """The lines under the section heading, up to the next level-2 heading; None if absent."""
    lines = md.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip() == SECTION_HEADING), None)
    if start is None:
        return None
    body: List[str] = []
    for ln in lines[start + 1:]:
        if ln.startswith("## "):
            break
        body.append(ln)
    return "\n".join(body)


def _field_value(section: str, label: str) -> Optional[str]:
    """Text after `- **label:**` on its bullet line; None when the bullet is absent."""
    # Horizontal whitespace only: an empty bullet must not capture the next line.
    pattern = re.compile(r"^[ \t]*[-*][ \t]*\*\*" + re.escape(label) + r":\*\*[ \t]*(.*)$", re.MULTILINE)
    m = pattern.search(section)
    return None if m is None else m.group(1).rstrip()


def needs_section(verdict: str) -> bool:
    return str(verdict).strip().upper() in NEEDS_SECTION


def check_section(md: str) -> List[str]:
    """Problems with a summary's failure-breakdown section; [] when complete."""
    section = _section_text(md)
    if section is None:
        return [f"no '{SECTION_HEADING}' section"]
    problems: List[str] = []
    for label in FIELD_LABELS:
        value = _field_value(section, label)
        if value is None:
            problems.append(f"missing field '{label}'")
        elif not value.strip():
            problems.append(f"empty field '{label}'")
    if PHASE_TABLE_HEADER not in section:
        problems.append("the phase split has no per-phase table (ns and %)")
    cls = _field_value(section, "Class")
    if cls and not any(cls.strip().lower().startswith(c) for c in CLASSES):
        problems.append(f"'Class' must start with one of {list(CLASSES)}, got {cls.strip()!r}")
    return problems


def check_summary(verdict: str, summary_md: Optional[str]) -> List[str]:
    """A FAIL or BLOCKED verdict needs the section; other verdicts are not checked here."""
    if not needs_section(verdict):
        return []
    if summary_md is None:
        return [f"{str(verdict).upper()} summary has no text to check"]
    return check_section(summary_md)


def build_section(*, row: Mapping[str, object], gated_cpu_total_ns: int, failure_class: str,
                  break_even: str, oracle_headroom: str, tested_in_claimed_form: str,
                  successor: str, tolerance: float = pt.TOLERANCE) -> str:
    """The `## Failure breakdown` Markdown for one FAIL / BLOCKED result.

    `row` is the profile-pass phases.csv row of the failing arm (the baseline is accounted
    the same way, so its row is summarised beside it by the caller). A breakdown whose
    phase sum is off the gated total says INVALID in its formula line; it is still written."""
    cls = str(failure_class).strip().lower()
    if not any(cls.startswith(c) for c in CLASSES):
        raise ValueError(f"failure_class must be one of {list(CLASSES)}, got {failure_class!r}")
    texts: Dict[str, str] = {"break_even": break_even, "oracle_headroom": oracle_headroom,
                             "tested_in_claimed_form": tested_in_claimed_form,
                             "successor": successor}
    for name, text in texts.items():
        if not str(text).strip():
            raise ValueError(f"{name} must not be empty: the standard asks for it in every FAIL")
    formula = pt.split_formula(row, gated_cpu_total_ns, tolerance)
    lines = [
        SECTION_HEADING,
        "",
        f"- **Phase split:** {formula}",
        "",
        pt.phase_split_table(row),
        "",
        f"- **Dominant phase:** {pt.dominant_phase_sentence(row)}",
        f"- **Class:** {failure_class.strip()}",
        f"- **Break-even:** {break_even.strip()}",
        f"- **Oracle headroom:** {oracle_headroom.strip()}",
        f"- **Tested in the claimed form:** {tested_in_claimed_form.strip()}",
        f"- **Successor or close:** {successor.strip()}",
    ]
    return "\n".join(lines) + "\n"
