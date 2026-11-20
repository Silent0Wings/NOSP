"""
Machine-readable gates (plan_playground_integrity_check.md, Stage 1 Item 1).

A flow declares its gate twice: as the free-text sentence in `Pipeline(gate=...)`
(rule 4: fixed before the first full run) and as a `GateSpec`. The deciding
stage turns its measured rows into a verdict ONLY through `GateSpec.evaluate`
and `ctx.decide_gate(...)`; check_integrity.bat (C4) rejects any other
`ctx.decide(...)` call and checks that the spec's quantifier matches the
sentence. This is what makes "the gate says every pair, the code passes on any
pair" (idea 11, 2026-10-09) impossible to ship.

    GATE_SPEC = GateSpec(
        quantifier="every", unit="seed x split",
        criteria=(Criterion("nosp_eval_pass", ">=", 1),),
        quantifier_phrase="on every seed x split", min_units=6, model_scored=True)

    rows = [{"unit": "interleaved/1337", "nosp_eval_pass": True}, ...]
    return ctx.decide_gate(GATE_SPEC.evaluate(rows), report=...)
"""
from __future__ import annotations

import math
import operator
import re
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

_OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt,
        "==": operator.eq}

def _finite(v: Any) -> Optional[float]:
    """A number as float, or None for a missing, non-numeric, boolean or non-finite value."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if math.isfinite(v) else None


# A gate over ONE aggregate row (a conjunction of criteria, e.g. idea 15's
# "accuracy > 99.5 %, MAE < 0.005, ..."). Its quantifier is trivially "every".
RUN_UNIT = "run"

# Words that state a quantifier over the gate's units, by class.
EVERY_WORDS = ("every", "each", "all", "both")
SOME_WORDS = ("any", "at least", "some", "one of", ">= 1")


@dataclass(frozen=True)
class Criterion:
    """One measured condition a unit row must satisfy (booleans count as 0/1)."""
    metric: str
    op: Literal[">=", ">", "<=", "<", "=="]
    threshold: float

    def __post_init__(self):
        if self.op not in _OPS:
            raise ValueError(f"unknown op {self.op!r}")

    def value(self, row: Dict[str, Any]) -> Optional[float]:
        v = row.get(self.metric)
        if isinstance(v, bool):
            return 1.0 if v else 0.0
        if isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v)):
            return float(v)
        return None  # missing / NaN / non-numeric: never satisfies a criterion

    def holds(self, row: Dict[str, Any]) -> bool:
        v = self.value(row)
        return v is not None and bool(_OPS[self.op](v, float(self.threshold)))

    def describe(self) -> str:
        return f"{self.metric} {self.op} {self.threshold:g}"


@dataclass(frozen=True)
class GateResult:
    verdict: Literal["PASS", "FAIL", "NO_DIFFERENCE"]
    passed: int
    total: int
    detail: str
    failing_units: Tuple[str, ...] = ()


@dataclass(frozen=True)
class GateSpec:
    quantifier: Literal["every", "any", "at_least"]
    unit: str                                  # e.g. "seed x split", "K x workload"
    criteria: Tuple[Criterion, ...]
    quantifier_phrase: str                     # VERBATIM from the Pipeline gate text
    at_least: Optional[int] = None             # only with quantifier == "at_least"
    required_units: Tuple[str, ...] = ()       # units that must pass in any case (e.g. "bunny")
    min_units: int = 1                         # fewer rows than this can never PASS
    baseline: str = ""                         # what the metric beats, in words
    baseline_nested: bool = False              # model choice space contains the baseline
    model_scored: bool = False                 # metric comes from a trained model's own predictions
    min_views_full: int = 256
    min_seeds_full: int = 3
    notes: str = ""
    # Opt-in "no measurable difference" outcome (owner decision 2026-11-20, NEW ideas only). Off by default:
    # every existing spec then behaves exactly as before. On: a unit whose 95 % range <tie_metric>_lo ..
    # <tie_metric>_hi spans 1 and whose <tie_metric> lies within the A/A control's half-width of 1 is a TIE.
    tie_outcome: bool = False
    tie_metric: str = ""                       # the ratio key in each row; ranges are <tie_metric>_lo / _hi

    def __post_init__(self):
        if not self.criteria:
            raise ValueError("a GateSpec needs at least one criterion")
        if (self.quantifier == "at_least") != (self.at_least is not None):
            raise ValueError("at_least is required with, and only with, quantifier='at_least'")
        if not self.quantifier_phrase.strip():
            raise ValueError("quantifier_phrase must quote the gate text")
        if self.tie_outcome and not self.tie_metric.strip():
            raise ValueError("tie_outcome needs tie_metric: the ratio key whose range is tested against 1")

    # -- decision ---------------------------------------------------------------
    def unit_passes(self, row: Dict[str, Any]) -> bool:
        return all(c.holds(row) for c in self.criteria)

    def unit_is_tie(self, row: Dict[str, Any], half_width: float) -> bool:
        """TIE rule (tie_outcome only): the 95 % range spans 1 AND |value - 1| <= half_width (the A/A
        control's half-width). Any missing or non-finite number is not a tie."""
        vals = [_finite(row.get(k)) for k in (self.tie_metric, f"{self.tie_metric}_lo", f"{self.tie_metric}_hi")]
        if any(v is None for v in vals):
            return False
        value, lo, hi = vals
        return lo <= 1.0 <= hi and abs(value - 1.0) <= half_width

    def evaluate(self, rows: Sequence[Dict[str, Any]], *, expected: Optional[int] = None,
                 control_half_width: Optional[float] = None) -> GateResult:
        """The ONLY way a flow turns measured rows into PASS/FAIL (or NO_DIFFERENCE, tie_outcome only).

        `control_half_width` is the A/A control's half-width; it is required with tie_outcome and ignored
        without it."""
        if not self.tie_outcome:
            return self._evaluate_plain(rows, expected=expected)
        if control_half_width is None or not math.isfinite(control_half_width) or control_half_width < 0:
            raise ValueError("tie_outcome needs control_half_width: the A/A control's half-width, >= 0")
        base = self._evaluate_plain(rows, expected=expected)
        need_rows = self.min_units if expected is None else int(expected)
        names = [str(r.get("unit", f"#{i}")) for i, r in enumerate(rows)]
        incomplete = len(rows) < need_rows or any(u not in names for u in self.required_units)
        if base.verdict == "PASS" or incomplete:
            return base                                  # a pass, or an incomplete gate: never a tie
        classes = [("PASS" if self.unit_passes(r) else
                    "TIE" if self.unit_is_tie(r, control_half_width) else "FAIL") for r in rows]
        failing = tuple(n for n, c in zip(names, classes) if c == "FAIL")
        if rows and all(c == "TIE" for c in classes):
            detail = (f"{base.total}/{base.total} {self.unit} rows span 1 inside the A/A band "
                      f"(+/-{control_half_width:g} on {self.tie_metric}): no measurable difference")
            return GateResult("NO_DIFFERENCE", base.passed, base.total, detail, ())
        return GateResult("FAIL", base.passed, base.total, base.detail, failing)

    def _evaluate_plain(self, rows: Sequence[Dict[str, Any]], *, expected: Optional[int] = None) -> GateResult:
        """The gate as it has always been decided (unchanged by the tie option).

        Every row must carry a "unit" name. Rows missing a criterion's metric (or
        holding NaN) fail that criterion. Fewer than `expected` rows (default
        `min_units`, the full-mode count; a quick run passes its own smaller
        count), or a missing required unit, is a FAIL with the reason, never a PASS."""
        units = [str(r.get("unit", f"#{i}")) for i, r in enumerate(rows)]
        ok = [self.unit_passes(r) for r in rows]
        passed, total = sum(ok), len(rows)
        failing = tuple(u for u, good in zip(units, ok) if not good)
        crit = " and ".join(c.describe() for c in self.criteria)

        need_rows = self.min_units if expected is None else int(expected)
        if total < need_rows:
            return GateResult("FAIL", passed, total,
                              f"only {total}/{need_rows} {self.unit} rows measured; "
                              f"an incomplete gate cannot pass", failing)
        missing_req = [u for u in self.required_units if u not in units]
        if missing_req:
            return GateResult("FAIL", passed, total, f"required unit(s) not measured: {missing_req}",
                              failing)
        req_fail = [u for u in self.required_units if u in failing]
        rest = [g for u, g in zip(units, ok) if u not in self.required_units]
        rest_passed = sum(rest)
        if self.quantifier == "every":
            q_ok = rest_passed == len(rest)
        elif self.quantifier == "any":
            q_ok = rest_passed >= 1
        else:
            q_ok = rest_passed >= int(self.at_least or 0)
        verdict = "PASS" if q_ok and not req_fail else "FAIL"
        need = {"every": "every", "any": "at least one",
                "at_least": f"at least {self.at_least}"}[self.quantifier]
        detail = (f"{need} {self.unit} must satisfy {crit}"
                  + (f" (required: {', '.join(self.required_units)})" if self.required_units else "")
                  + f": {passed}/{total} pass")
        if req_fail:
            detail += f"; required unit(s) failed: {req_fail}"
        return GateResult(verdict, passed, total, detail, failing)

    # -- description / evidence ---------------------------------------------------
    def describe(self) -> str:
        need = {"every": "every", "any": "at least one",
                "at_least": f"at least {self.at_least}"}[self.quantifier]
        crit = " and ".join(c.describe() for c in self.criteria)
        req = f", including {', '.join(self.required_units)}" if self.required_units else ""
        return f"{need} {self.unit}{req}: {crit}"

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["criteria"] = [asdict(c) for c in self.criteria]
        d["required_units"] = list(self.required_units)
        d["describe"] = self.describe()
        if not self.tie_outcome:
            # Opt-out: the recorded spec stays exactly as it was before the tie option existed.
            d.pop("tie_outcome", None)
            d.pop("tie_metric", None)
        return d


def phrase_quantifier_class(phrase: str) -> Optional[str]:
    """'every' or 'some' depending on the quantifier word in `phrase`; None if absent
    or ambiguous (both classes present)."""
    low = phrase.lower()
    has_every = any(re.search(rf"\b{w}\b", low) for w in EVERY_WORDS)
    has_some = any(w in low for w in SOME_WORDS)
    if has_every == has_some:
        return None
    return "every" if has_every else "some"


def spec_consistency_errors(spec: Dict[str, Any], gate_text: str) -> List[str]:
    """Problems between a GateSpec (as dict) and the declared gate sentence (C4)."""
    errs: List[str] = []
    phrase = spec.get("quantifier_phrase", "")
    if phrase not in gate_text:
        errs.append(f"quantifier_phrase {phrase!r} is not quoted verbatim from the declared gate")
    if spec.get("unit") == RUN_UNIT:
        # One aggregate row: a conjunction of criteria with no quantifier to match.
        if spec.get("quantifier") != "every" or int(spec.get("min_units", 1)) != 1:
            errs.append(f"unit {RUN_UNIT!r} means exactly one row decided with 'every'")
        return errs
    # The phrase must quantify over the spec's OWN unit, not an inner one: idea 11's
    # sentence says "for every K ... and both workloads ... on at least one depth
    # level"; quoting the depth-level clause must not license an any-pair decision.
    for token in (t.strip() for t in str(spec.get("unit", "")).split(" x ")):
        if token and not re.search(rf"\b{re.escape(token)}s?\b", phrase, re.IGNORECASE):
            errs.append(f"quantifier_phrase {phrase!r} does not name the unit "
                        f"{token!r} of {spec.get('unit')!r}")
    cls = phrase_quantifier_class(phrase)
    want = "every" if spec.get("quantifier") == "every" else "some"
    if cls is None:
        errs.append(f"quantifier_phrase {phrase!r} states no unambiguous quantifier")
    elif cls != want:
        errs.append(f"declared gate says {cls!r} ({phrase!r}) but the spec decides "
                    f"with quantifier {spec.get('quantifier')!r}")
    return errs
