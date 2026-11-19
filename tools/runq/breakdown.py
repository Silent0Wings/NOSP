"""Standard per-run breakdown: `breakdown.json` (failure-breakdown standard, owner order 2026-11-15).

A run that makes a claim about speed writes one `breakdown.json` in its run folder. It holds the time budget by
category, the gap to the oracle (the best possible decision) and to the baseline, and the share of views per path
(for example cache hit / miss / fallback). `tools/runq/failure_audit.py` prints it first.

This file is a plain library with no dependency on playground/_shared. An idea's flow imports it by path:

    sys.path.insert(0, str(REPO / "tools" / "runq")); import breakdown
    breakdown.write_breakdown(run_dir, budget_us={"draw": 812.0, "search": 40.5}, oracle_gap={...}, path_shares={...})

Command line:  python breakdown.py --check <run dir>   (exit 0 valid, 1 missing, 2 invalid)
               python breakdown.py --show  <run dir>   (the Markdown table; same exit codes)
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA = 1
FILE_NAME = "breakdown.json"
# The fixed category list. Anything else is an error.
CATEGORIES = ("decision_inference", "feature_building", "search", "traversal", "draw", "fallback", "scoring")
UNITS = ("per_frame", "per_decision")
OK, MISSING, INVALID = 0, 1, 2
SHARE_TOL = 1e-6
ORACLE_KEYS = ("method_us", "oracle_us", "baseline_us")


def _finite(v: Any) -> Optional[float]:
    if isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _oracle_fields(inp: Dict[str, Any]) -> Dict[str, Any]:
    """The three inputs plus the computed ratios and shares (all percent where named _pct)."""
    m, o, b = (float(inp[k]) for k in ORACLE_KEYS)
    possible = b - o
    out = {k: float(inp[k]) for k in ORACLE_KEYS}
    out["method_vs_oracle"] = m / o
    out["method_vs_baseline"] = m / b
    out["possible_gain_pct"] = 100.0 * possible / b
    out["realised_gain_pct"] = 100.0 * (b - m) / b
    out["realised_share_pct"] = 100.0 * (b - m) / possible if possible > 0 else None
    return out


def _check_oracle_inputs(oracle_gap: Dict[str, Any]) -> None:
    if not isinstance(oracle_gap, dict):
        raise ValueError("oracle_gap must be a dict with method_us, oracle_us, baseline_us (or None)")
    for k in ORACLE_KEYS:
        v = _finite(oracle_gap.get(k))
        if v is None or v <= 0:
            raise ValueError(f"oracle_gap['{k}'] must be a positive number of microseconds")


def build(budget_us: Dict[str, Any], oracle_gap: Optional[Dict[str, Any]], path_shares: Dict[str, Any],
          notes: Optional[str] = None, unit: str = "per_frame") -> Dict[str, Any]:
    """Return the breakdown object. Raises ValueError on an unknown category, a bad value, or shares not summing to 1."""
    if unit not in UNITS:
        raise ValueError(f"unit must be one of {UNITS}, got {unit!r}")
    unknown = sorted(set(budget_us) - set(CATEGORIES))
    if unknown:
        raise ValueError(f"unknown budget category {unknown}; allowed: {list(CATEGORIES)}")
    budget: Dict[str, Optional[float]] = {}
    for cat in CATEGORIES:
        raw = budget_us.get(cat)
        if raw is None:
            budget[cat] = None
            continue
        v = _finite(raw)
        if v is None or v < 0:
            raise ValueError(f"budget_us['{cat}'] must be a finite number >= 0, got {raw!r}")
        budget[cat] = v
    not_measured = [c for c in CATEGORIES if budget[c] is None]
    total = sum(v for v in budget.values() if v is not None)
    share = {c: (budget[c] / total if (budget[c] is not None and total > 0) else None) for c in CATEGORIES}

    if oracle_gap is not None:
        _check_oracle_inputs(oracle_gap)
        oracle_obj: Optional[Dict[str, Any]] = _oracle_fields(oracle_gap)
    else:
        oracle_obj = None

    if not isinstance(path_shares, dict) or not path_shares:
        raise ValueError("path_shares must be a non-empty dict of name -> share")
    shares: Dict[str, float] = {}
    for name, s in path_shares.items():
        v = _finite(s)
        if v is None or not 0.0 <= v <= 1.0:
            raise ValueError(f"path_shares['{name}'] must be a share between 0 and 1, got {s!r}")
        shares[str(name)] = v
    if abs(sum(shares.values()) - 1.0) > SHARE_TOL:
        raise ValueError(f"path_shares must sum to 1 (got {sum(shares.values()):.9f})")

    if notes is not None and not isinstance(notes, str):
        raise ValueError("notes must be a string or None")
    return {"schema": SCHEMA, "unit": unit, "budget_us": budget, "budget_share": share,
            "budget_total_us": total, "not_measured": not_measured, "oracle_gap": oracle_obj,
            "path_shares": shares, "notes": notes}


def validate(obj: Any) -> List[str]:
    """Problems with a breakdown object (a dict as read from breakdown.json). Empty list means valid."""
    if not isinstance(obj, dict):
        return ["not a JSON object"]
    problems: List[str] = []
    if obj.get("schema") != SCHEMA:
        problems.append(f"schema must be {SCHEMA}, got {obj.get('schema')!r}")
    if obj.get("unit") not in UNITS:
        problems.append(f"unit must be one of {UNITS}, got {obj.get('unit')!r}")

    budget = obj.get("budget_us")
    if not isinstance(budget, dict):
        problems.append("budget_us must be an object")
        budget = {}
    for k in sorted(set(budget) - set(CATEGORIES)):
        problems.append(f"unknown category '{k}' in budget_us")
    for c in CATEGORIES:
        if c not in budget:
            problems.append(f"category '{c}' missing from budget_us (write null when not measured)")
            continue
        v = budget[c]
        if v is not None and (_finite(v) is None or v < 0):
            problems.append(f"budget_us['{c}'] must be null or a finite number >= 0")
    measured = {c: budget[c] for c in CATEGORIES if isinstance(budget.get(c), (int, float))}
    total = sum(measured.values())
    nm = sorted(c for c in CATEGORIES if c in budget and budget[c] is None)
    if sorted(obj.get("not_measured") or []) != nm:
        problems.append(f"not_measured must list exactly the null categories {nm}")
    if not isinstance(obj.get("budget_total_us"), (int, float)) or abs(obj["budget_total_us"] - total) > 1e-6 * max(1.0, total):
        problems.append("budget_total_us must equal the sum of the measured categories")
    share = obj.get("budget_share") or {}
    for c in CATEGORIES:
        want = measured[c] / total if (c in measured and total > 0) else None
        got = share.get(c)
        if want is None or got is None:
            if want != got:
                problems.append(f"budget_share['{c}'] must be null here")
        elif abs(got - want) > SHARE_TOL:
            problems.append(f"budget_share['{c}'] does not match budget_us")

    oracle = obj.get("oracle_gap")
    if oracle is not None:
        if not isinstance(oracle, dict):
            problems.append("oracle_gap must be an object or null")
        else:
            try:
                _check_oracle_inputs(oracle)
                want_o = _oracle_fields(oracle)
                for k, v in want_o.items():
                    got = oracle.get(k)
                    if v is None:
                        if got is not None:
                            problems.append(f"oracle_gap['{k}'] must be null")
                    elif _finite(got) is None or abs(got - v) > 1e-6 * max(1.0, abs(v)):
                        problems.append(f"oracle_gap['{k}'] does not match its inputs")
            except (ValueError, TypeError) as e:
                problems.append(f"oracle_gap: {e}")

    shares = obj.get("path_shares")
    if not isinstance(shares, dict) or not shares:
        problems.append("path_shares must be a non-empty object")
    else:
        bad = [k for k, v in shares.items() if _finite(v) is None or not 0.0 <= v <= 1.0]
        for k in bad:
            problems.append(f"path_shares['{k}'] must be a share between 0 and 1")
        if not bad and abs(sum(shares.values()) - 1.0) > SHARE_TOL:
            problems.append(f"path_shares must sum to 1 within {SHARE_TOL:g} (got {sum(shares.values()):.9f})")
    if obj.get("notes") is not None and not isinstance(obj.get("notes"), str):
        problems.append("notes must be a string or null")
    return problems


def write_breakdown(out_dir: Any, budget_us: Dict[str, Any], oracle_gap: Optional[Dict[str, Any]],
                    path_shares: Dict[str, Any], notes: Optional[str] = None,
                    unit: str = "per_frame") -> Dict[str, Any]:
    """Build, validate and write `<out_dir>/breakdown.json`. Returns the object written."""
    obj = build(budget_us, oracle_gap, path_shares, notes, unit)
    problems = validate(obj)
    if problems:
        raise ValueError("invalid breakdown: " + "; ".join(problems))
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    (d / FILE_NAME).write_text(json.dumps(obj, indent=1), encoding="utf-8")
    return obj


def read_breakdown(run_dir: Any) -> Dict[str, Any]:
    """The parsed breakdown.json of a run folder. FileNotFoundError when missing; ValueError when not JSON."""
    path = Path(run_dir) / FILE_NAME
    if not path.is_file():
        raise FileNotFoundError(f"{path} is missing")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{path} is not valid JSON: {e}") from e


def render_markdown(obj: Dict[str, Any]) -> str:
    """A short Markdown table of the budget, the oracle gap and the path shares."""
    problems = validate(obj)
    if problems:
        return "breakdown INVALID: " + "; ".join(problems)
    unit = obj["unit"].replace("_", " ")
    out = [f"| category | time ({unit}, us) | share |", "|---|---:|---:|"]
    for c in CATEGORIES:
        v, s = obj["budget_us"][c], obj["budget_share"][c]
        if v is None:
            out.append(f"| {c} | not measured | - |")
        else:
            out.append(f"| {c} | {v:.1f} | {100 * s:.1f} % |" if s is not None else f"| {c} | {v:.1f} | - |")
    out.append(f"\nTotal measured: {obj['budget_total_us']:.1f} us ({unit}).")
    if obj["oracle_gap"]:
        g = obj["oracle_gap"]
        share = g["realised_share_pct"]
        share_txt = f"{share:.1f} %" if share is not None else "not defined (no possible gain)"
        out += ["", f"Oracle gap: method {g['method_us']:.1f} us, oracle {g['oracle_us']:.1f} us, "
                     f"baseline {g['baseline_us']:.1f} us. Method / oracle {g['method_vs_oracle']:.3f}, "
                     f"method / baseline {g['method_vs_baseline']:.3f}. Possible gain {g['possible_gain_pct']:.1f} % "
                     f"of the baseline; realised {share_txt} of it."]
    else:
        out += ["", "Oracle gap: not measured."]
    out += ["", "| path | share of views |", "|---|---:|"]
    out += [f"| {k} | {100 * v:.1f} % |" for k, v in obj["path_shares"].items()]
    if obj.get("notes"):
        out += ["", f"Notes: {obj['notes']}"]
    return "\n".join(out)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Check or show a run's breakdown.json.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", metavar="RUN_DIR", type=Path, help="exit 0 valid, 1 missing, 2 invalid")
    g.add_argument("--show", metavar="RUN_DIR", type=Path, help="print the Markdown table (same exit codes)")
    a = ap.parse_args(argv)
    run = a.check or a.show
    try:
        obj = read_breakdown(run)
    except FileNotFoundError:
        print(f"breakdown.json missing in {run}")
        return MISSING
    except ValueError as e:
        print(f"invalid: {e}")
        return INVALID
    problems = validate(obj)
    if problems:
        print("invalid breakdown.json:")
        for p in problems:
            print(f"  - {p}")
        return INVALID
    if a.check:
        print(f"valid: {run / FILE_NAME}")
    else:
        print(render_markdown(obj))
    return OK


if __name__ == "__main__":
    sys.exit(main())
