"""
Guard report (failure-breakdown-standard, sub-task guard-report; owner 2026-11-19).

A guard checks every unit (a mesh and seed, a shell, a set of views) and records each result here. The stage then
writes ONE guard_report.json, prints one table, and stops once, after the last unit, if any unit failed. Before this
module a guard raised at the first failing unit, so the owner saw one unit and not the picture (ideas 121 and 109).

Use it at the end of a guard stage:

    rep = GuardReport()
    for mesh in meshes:
        for seed in seeds:
            rep.collect(f"{mesh} seed {seed}", "degenerate", value, limit, ok, note)
    rep.finish(ctx.stage_dir, Incomplete, prefix="BLOCKED: ")

finish() writes guard_report.json into the stage folder, prints the table, and raises exc_type (the flow's own
Incomplete or StepFailed, as today) once, naming every failing unit. An all-pass report returns quietly.
Pure standard library: this module imports nothing from the playground, so flows and tests load it alone.
"""
from __future__ import annotations

import json
import math
import numbers
from pathlib import Path
from typing import Any, Dict, List, Type

SCHEMA = "nosp.guard_report/1"
FILE_NAME = "guard_report.json"


def _plain(x: Any) -> Any:
    """A JSON value: a finite number as a float, NaN or infinity as None, None and bool as they are, anything else as text."""
    if x is None or isinstance(x, bool):
        return x
    if isinstance(x, numbers.Real):
        value = float(x)
        return value if math.isfinite(value) else None
    return str(x)


def _cell(x: Any) -> str:
    """A table cell: a number with 4 significant digits, '-' for None, else the text."""
    if x is None:
        return "-"
    if isinstance(x, float):
        return f"{x:.4g}"
    return str(x)


class GuardReport:
    """The results of one guard stage: one row per guard per unit."""

    def __init__(self) -> None:
        self.rows: List[Dict[str, Any]] = []

    def collect(self, unit: str, guard: str, value: Any, limit: Any, ok: bool, note: str = "") -> bool:
        """Record one guard result. Returns ok, so the caller can keep its own logic."""
        self.rows.append({"unit": str(unit), "guard": str(guard), "value": _plain(value), "limit": _plain(limit),
                          "ok": bool(ok), "note": str(note)})
        return bool(ok)

    def failed(self) -> List[Dict[str, Any]]:
        """The rows that failed, in the order they were collected."""
        return [r for r in self.rows if not r["ok"]]

    def document(self) -> Dict[str, Any]:
        """The guard_report.json content."""
        bad = self.failed()
        return {"schema": SCHEMA, "units": len({r["unit"] for r in self.rows}), "guards": len(self.rows),
                "passed": len(self.rows) - len(bad), "failed": len(bad), "all_passed": not bad, "rows": self.rows}

    def write(self, run_dir: Path) -> Path:
        """Write <run_dir>/guard_report.json (the folder is created when missing) and return its path."""
        path = Path(run_dir) / FILE_NAME
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.document(), indent=1), encoding="utf-8")
        return path

    def table(self) -> str:
        """One line per guard result: unit, guard, measured value, limit, pass or FAIL, note."""
        lines = [f"{'unit':<26}{'guard':<22}{'value':>10}{'limit':>10}  {'result':<6}  note"]
        for r in self.rows:
            result = "pass" if r["ok"] else "FAIL"
            lines.append(f"{r['unit']:<26}{r['guard']:<22}{_cell(r['value']):>10}{_cell(r['limit']):>10}  "
                         f"{result:<6}  {r['note']}".rstrip())
        return "\n".join(lines)

    def raise_if_failed(self, exc_type: Type[Exception], prefix: str = "BLOCKED: ") -> None:
        """Raise exc_type once when any row failed; the message names every failing unit. Nothing when all passed."""
        bad = self.failed()
        if not bad:
            return
        named = "; ".join(f"{r['unit']} {r['guard']} {_cell(r['value'])} (limit {_cell(r['limit'])})"
                          + (f", {r['note']}" if r["note"] else "") for r in bad)
        raise exc_type(f"{prefix}{len(bad)} of {len(self.rows)} guard results failed: {named}")

    def finish(self, run_dir: Path, exc_type: Type[Exception], prefix: str = "BLOCKED: ") -> Path:
        """The end of a guard stage: write the report, print the table, then raise_if_failed. The report is written
        before anything is raised. ValueError when nothing was collected (an empty guard never passes silently)."""
        if not self.rows:
            raise ValueError("the guard collected no result: nothing to decide on")
        path = self.write(run_dir)
        print(self.table())
        print(f"guard report: {path}")
        self.raise_if_failed(exc_type, prefix)
        return path
