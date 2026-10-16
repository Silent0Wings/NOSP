"""
Status -> headline / why / colour (plan Stage 2 Item 6). The only place the
viewer's wording lives, so both sources read the same way. It never decides
good or bad: it words the status the source read from the example's artifacts.
"""
from __future__ import annotations

from typing import Dict

COLOUR = {"good": "good", "bad": "bad", "incomplete": "warn", "error": "bad", "not_run": "muted"}


def interpret(result, default_action: str = "") -> Dict[str, str]:
    s, kind = result.status, result.kind
    m = result.metrics or {}
    why = result.why or ""
    if s == "good":
        if kind == "step" and result.variant:
            head = f"GOOD (smoke): {result.variant}."
            why = why or "SMOKE OK printed, exit 0; no invariants exist for this example"
        elif kind == "step":
            head = f"GOOD: {m.get('checks', '?')} checks, 0 red across {m.get('levels', '?')} level(s)."
            why = why or "every invariant held"
        else:
            head = f"PASS: {result.gate or 'gate passed'}"
            why = why or "the declared gate passed"
    elif s == "bad":
        if kind == "step":
            why = why or "an invariant was red"
            head = f"BAD: {why}"
        else:
            why = why or "the declared gate failed"
            head = f"FAIL: {why}"
    elif s == "incomplete":
        why = why or "the flow is not fully implemented"
        head = f"INCOMPLETE: {why}"
    elif s == "error":
        head = f"ERROR: {why or 'no result artifact was written'}"
        why = why or "no result artifact was written"
    else:
        head = f"Not run yet: press {default_action or 'an action'}."
        why = why or "no result recorded"
    if result.variant and kind == "playground":
        head = f"[{result.variant}] {head}"
    return {"headline": head, "why": why, "colour": COLOUR.get(s, "muted")}
