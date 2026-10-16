"""
Report and gate for idea 14 (per-view structure selection), kept importable so
tests/test_stage_report.py can exercise it on a fixture sidecar.

Everything printed here is read from the `.nospstruct` sidecar written by
`nosp_structsel` (StructureDatasetSchema.hpp, reader tools/training/nosp_struct_schema.py).
No number is computed by any other route (PLAYGROUND_RULES.md rule 9).

  build_report(ds_summary, ds) -> str        the markdown report (stage 03)
  report_has_vdi(text, summ) -> bool         G2 evidence: the report carries the index
  coverage_rows(ds, report_ok) -> rows       the gate rows (one per applicable entrant + report)
  gate_result(ds, report_ok) -> GateResult   G1 + G2 through G1_SPEC (GateSpec)
  main(argv)                                 CLI: --sidecar PATH --out PATH
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

_SCRIPTS = Path(__file__).resolve().parent
_PLAYGROUND = _SCRIPTS.parents[1]          # playground/
_REPO = _PLAYGROUND.parent
for _p in (_PLAYGROUND / "_shared", _REPO / "tools" / "training"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from gate_spec import Criterion, GateResult, GateSpec  # type: ignore # noqa: E402
from nosp_struct_schema import (ENTRANT_NAMES, GRID_SWEEP_COUNT,  # noqa: E402
                                STATUS_NOT_APPLICABLE, STATUS_OK, STATUS_UNCOUNTED,
                                read_nospstruct, summarize)

STATUS_NAMES = {STATUS_OK: "Ok", STATUS_UNCOUNTED: "Uncounted",
                STATUS_NOT_APPLICABLE: "NotApplicable"}
REFERENCE = "flatbvh-sah"                  # the SAH baseline every ratio is taken against
EXCLUDED = ("quadtree",)                   # 2-D, NotApplicable: outside the 10 applicable entrants
MIN_OK_ENTRANTS = 7                        # G1: at least 7 of the applicable entrants Ok
VDI_NO_VALUE = 0.05                        # below this, a per-view suggestion has no value
GRID_ROLES = ("backend cell size x 0.5", "backend cell size x 0.75", "backend cell size x 1",
              "backend cell size x 1.5", "backend cell size x 2",
              "cube-root rule (diagnostic, not a sweep point)")
REPORT_NAME = "structure_selection_bunny.md"

GATE_TEXT = (
    "G1: at least 7 of the 10 applicable entrants (every entrant except quadtree) have status Ok "
    "in the sidecar entrant table; G2: the report is written with a view-dependence index. "
    "PASS when both hold; the index value itself is a finding, not a pass/fail."
)

G1_SPEC = GateSpec(
    quantifier="at_least", at_least=MIN_OK_ENTRANTS, unit="applicable entrant",
    criteria=(Criterion("ok", ">=", 1),),
    quantifier_phrase="at least 7 of the 10 applicable entrants",
    required_units=("report",), min_units=11,
    baseline="the single globally best entrant (lowest mean composite among entrants Ok on every view); "
             "the per-view oracle gain is measured against it",
    notes="G1 counts Ok rows of the sidecar entrant table over the 10 non-quadtree entrants. "
          "G2 ('report') is required: the report must exist and carry the view-dependence index.",
)


def _finite(x: Any) -> bool:
    try:
        return x is not None and math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def fmt(x: Any, digits: int = 4) -> str:
    return f"{float(x):.{digits}f}" if _finite(x) else "n/a"


def _cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def paired_ratio(views, entrant: int, reference: int) -> tuple:
    """Mean composite of `entrant` over the views where it AND the reference are Ok,
    divided by the reference's mean over the same views. Returns (shared views, ratio)."""
    status = views["costs"]["status"]
    comp = views["costs"]["composite"].astype(float)
    both = (status[:, entrant] == STATUS_OK) & (status[:, reference] == STATUS_OK)
    n = int(both.sum())
    if n == 0:
        return 0, math.nan
    den = float(comp[both, reference].mean())
    if not den > 0.0:
        return n, math.nan
    return n, float(comp[both, entrant].mean()) / den


def answer_sentence(vdi: Any, global_best: Optional[str], oracle_gain: Any) -> str:
    """The plain-language answer to 'does the best structure change with the view?'."""
    head = "Does the best structure change with the view?"
    if not _finite(vdi) or global_best is None:
        return (f"{head} Cannot be answered on this run: no entrant is Ok on every view, so there is "
                "no single global best to compare the per-view winners against.")
    v = float(vdi)
    if v < VDI_NO_VALUE:
        return (f"{head} No: {global_best} is the winner on {100.0 * (1.0 - v):.2f} % of views "
                f"(view-dependence index {v:.4f} < {VDI_NO_VALUE}). A per-view structure suggestion "
                "has no value on this mesh, and a structure-class model is not opened.")
    gain = fmt(oracle_gain, 3)
    return (f"{head} Yes: the winner differs from the global best ({global_best}) on {100.0 * v:.2f} % "
            f"of views (view-dependence index {v:.4f}); choosing per view would cut mean composite "
            f"cost by {gain} % against that global best.")


def build_report(summ: Mapping[str, Any], ds: Mapping[str, Any]) -> str:
    views = ds["views"]
    header = ds["header"]
    n = int(summ["view_count"])
    vdi = summ["view_dependence_index"]
    gb = summ["global_best_name"]
    gain = summ["oracle_gain_pct"]
    per = {row["id"]: row for row in summ["per_entrant"]}
    ref_id = ENTRANT_NAMES.index(REFERENCE)

    lines: List[str] = [
        "# 14_per_view_structure_selection - structure selection on the bunny", "",
        f"views: {n}  ",
        f"rays per view (header field raysPerView): {header['rays_per_view']}  ",
        f"triangles: {header['triangle_count']}  ",
        f"traversal cost Ct = {header['traversal_cost']:g}, intersection cost Ci = {header['intersection_cost']:g}  ",
        "composite = Ct * nodeTests + Ci * triTests (lower is better).  ",
        "Means and medians use each entrant's own Ok views; the paired ratio uses the views where "
        f"the entrant and `{REFERENCE}` are both Ok.", "",
        "## Entrants", "",
        f"| id | entrant | status | config | Ok views | mean composite | median composite | "
        f"paired ratio vs {REFERENCE} |",
        "|---:|---|---|---|---:|---:|---:|---:|",
    ]
    for ent in ds["entrants"]:
        e = int(ent["id"])
        st = per[e]
        shared, ratio = paired_ratio(views, e, ref_id)
        ratio_txt = f"{fmt(ratio, 3)} ({shared} views)" if shared else "n/a (0 shared views)"
        lines.append(
            f"| {e} | `{ent['name']}` | {STATUS_NAMES.get(ent['status'], '?')} | "
            f"{_cell(ent['config']) or '-'} | {st['ok_views']} | {fmt(st['mean_composite'], 1)} | "
            f"{fmt(st['median_composite'], 1)} | {ratio_txt} |")

    not_ok = [e for e in ds["entrants"] if e["status"] != STATUS_OK]
    lines += ["", "Entrants that are not Ok (each with its stated reason):", ""]
    if not not_ok:
        lines.append("- none")
    for e in not_ok:
        lines.append(f"- `{e['name']}` ({STATUS_NAMES.get(e['status'], '?')}): {e['reason']}")

    hist = summ["winner_histogram"]
    lines += ["", "## Winner histogram", "",
              "| entrant | winning views | share of views |", "|---|---:|---:|"]
    for e in range(len(ENTRANT_NAMES)):
        count = int(hist[e])
        share = 100.0 * count / n if n else math.nan
        lines.append(f"| `{ENTRANT_NAMES[e]}` | {count} | {fmt(share, 2)} % |")
    degenerate = n - int(sum(hist))
    lines += ["", f"Views whose winner is not Ok (no Ok entrant; excluded from the histogram): {degenerate}."]

    gb_txt = f"`{gb}`" if gb else "none (no entrant is Ok on every view)"
    lines += ["", "## View dependence", "",
              f"- global best (Ok on every view, lowest mean composite): {gb_txt}",
              f"- view-dependence index (share of views whose winner is not the global best): {fmt(vdi, 4)}",
              f"- oracle gain of per-view choice over the global best (mean composite): {fmt(gain, 3)} %",
              "", f"**{answer_sentence(vdi, gb, gain)}**", "",
              "## Grid variants", "",
              "Diagnostics for the uniform grid only. Each variant's mean is over its own Ok views; the "
              "best sweep point is chosen by that mean.",
              "",
              "| variant | cell size | role | Ok views | mean composite |",
              "|---:|---:|---|---:|---:|"]
    cells = ds["grid_cell_sizes"]
    grid = views["gridVariants"]
    for g in range(len(cells)):
        sel = grid["status"][:, g] == STATUS_OK
        cnt = int(sel.sum())
        mean = float(grid["composite"][sel, g].astype(float).mean()) if cnt else math.nan
        lines.append(f"| {g} | {float(cells[g]):.6g} | {GRID_ROLES[g]} | {cnt} | {fmt(mean, 1)} |")
    best = summ["grid_sweep_best"]
    if best is None:
        lines += ["", "Best sweep point: n/a (no sweep variant is Ok on any view)."]
    else:
        lines += ["", f"Best sweep point (lowest mean composite): variant {best}, cell size "
                      f"{float(cells[best]):.6g} ({GRID_ROLES[best]}); sweep variants "
                      f"0 to {GRID_SWEEP_COUNT - 1}."]
    return "\n".join(lines) + "\n"


def report_has_vdi(text: str, summ: Mapping[str, Any]) -> bool:
    """G2 evidence: the report text carries the index as a finite number."""
    vdi = summ["view_dependence_index"]
    return _finite(vdi) and "view-dependence index" in text and f"{float(vdi):.4f}" in text


def coverage_rows(ds: Mapping[str, Any], report_ok: bool) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for ent in ds["entrants"]:
        if ent["name"] in EXCLUDED:
            continue
        rows.append({"unit": ent["name"], "ok": ent["status"] == STATUS_OK})
    rows.append({"unit": "report", "ok": bool(report_ok)})
    return rows


def gate_result(ds: Mapping[str, Any], report_ok: bool) -> GateResult:
    return G1_SPEC.evaluate(coverage_rows(ds, report_ok))


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 14 structure-selection report")
    ap.add_argument("--sidecar", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    ds = read_nospstruct(a.sidecar)
    text = build_report(summarize(ds), ds)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
