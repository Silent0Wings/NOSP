"""
Unit tests for scripts/stage_report.py (idea 14) on a tiny fixture sidecar.

Run from the repository root:

    tools\\training\\.venv\\Scripts\\python -m pytest playground/14_per_view_structure_selection/tests -q

No playground idea had tests before this one, so the file lives in the idea folder.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import stage_report as R  # noqa: E402  (also puts _shared and tools/training on sys.path)
from nosp_struct_schema import (ENTRANT_COUNT, GRID_VARIANT_COUNT, STATUS_NOT_APPLICABLE,  # noqa: E402
                                STATUS_OK, STATUS_UNCOUNTED, VIEW_DTYPE, read_nospstruct,
                                summarize, write_nospstruct, ENTRANT_NAMES)

N_VIEWS = 20
REASON = {STATUS_UNCOUNTED: "fixture: stuck boxes on internal nodes",
          STATUS_NOT_APPLICABLE: "fixture: 2-D structure"}


def _entrant_status(ok_applicable: int) -> dict:
    """Quadtree is NotApplicable. Among the 10 others, the first `ok_applicable` (in id order,
    skipping quadtree) are Ok and the rest Uncounted. Returns {id: status}."""
    status = {}
    applicable = [e for e in range(ENTRANT_COUNT) if ENTRANT_NAMES[e] not in R.EXCLUDED]
    for e in range(ENTRANT_COUNT):
        status[e] = STATUS_NOT_APPLICABLE if ENTRANT_NAMES[e] in R.EXCLUDED else STATUS_UNCOUNTED
    for e in applicable[:ok_applicable]:
        status[e] = STATUS_OK
    return status


def _make_sidecar(path: Path, ok_applicable: int, *, constant_winner: bool = False) -> Path:
    status = _entrant_status(ok_applicable)
    entrants = [{"id": e, "status": status[e], "name": ENTRANT_NAMES[e],
                 "config": f"cfg-{ENTRANT_NAMES[e]}",
                 "reason": "" if status[e] == STATUS_OK else REASON.get(status[e], "")}
                for e in range(ENTRANT_COUNT)]
    views = np.zeros(N_VIEWS, dtype=VIEW_DTYPE)
    views["viewIndex"] = np.arange(N_VIEWS, dtype=np.uint32)
    comp = np.zeros((N_VIEWS, ENTRANT_COUNT))
    for i in range(N_VIEWS):
        for e in range(ENTRANT_COUNT):
            comp[i, e] = 50.0 + 5.0 * e + ((i * (e + 3)) % 11)
        if constant_winner:
            comp[i, 3] = 1.0                      # flatbvh-sah always cheapest
    st = np.array([[status[e] for e in range(ENTRANT_COUNT)]] * N_VIEWS, dtype=np.uint8)
    views["costs"]["composite"] = comp
    views["costs"]["status"] = st
    views["costs"]["nodeTests"] = 1
    views["costs"]["triTests"] = 2
    masked = np.where(st == STATUS_OK, comp, np.inf)
    views["winner"] = np.argmin(masked, axis=1).astype(np.uint16)
    views["marginPct"] = 1.0
    views["gridVariants"]["composite"] = 40.0 + np.arange(GRID_VARIANT_COUNT)[None, :]
    views["gridVariants"]["status"] = STATUS_OK
    write_nospstruct(path, {"rays_per_view": 8, "triangle_count": 100}, entrants,
                     [0.1, 0.2, 0.3, 0.4, 0.5, 0.6], views)
    return path


@pytest.fixture
def sidecar(tmp_path):
    return _make_sidecar(tmp_path / "structures.nospstruct", ok_applicable=7)


def test_report_has_vdi_and_answer_sentence(sidecar):
    ds = read_nospstruct(sidecar)
    summ = summarize(ds)
    text = R.build_report(summ, ds)
    vdi = summ["view_dependence_index"]
    assert np.isfinite(vdi)
    assert f"{vdi:.4f}" in text
    assert "view-dependence index" in text
    assert "does the best structure change" in text.lower()
    assert R.report_has_vdi(text, summ)


def test_report_lists_every_non_ok_entrant_with_reason(sidecar):
    ds = read_nospstruct(sidecar)
    text = R.build_report(summarize(ds), ds)
    for ent in ds["entrants"]:
        if ent["status"] != STATUS_OK:
            assert ent["name"] in text
            assert ent["reason"] in text


def test_constant_winner_gives_the_no_value_sentence(tmp_path):
    path = _make_sidecar(tmp_path / "const.nospstruct", ok_applicable=7, constant_winner=True)
    ds = read_nospstruct(path)
    summ = summarize(ds)
    assert summ["view_dependence_index"] == 0.0
    text = R.build_report(summ, ds)
    assert "Does the best structure change with the view? No:" in text
    assert "structure-class model is not opened" in text


def test_gate_passes_with_seven_ok_and_report(sidecar):
    ds = read_nospstruct(sidecar)
    assert R.gate_result(ds, report_ok=True).verdict == "PASS"


def test_gate_fails_with_six_ok_and_report(tmp_path):
    ds = read_nospstruct(_make_sidecar(tmp_path / "six.nospstruct", ok_applicable=6))
    res = R.gate_result(ds, report_ok=True)
    assert res.verdict == "FAIL"
    # `passed` counts every row, the required report row included (6 + 1);
    # the at-least-7 rule is applied to the entrant rows only.
    assert res.passed == 7 and res.total == 11


def test_gate_fails_without_report_even_with_seven(sidecar):
    ds = read_nospstruct(sidecar)
    assert R.gate_result(ds, report_ok=False).verdict == "FAIL"


def test_coverage_rows_exclude_quadtree(sidecar):
    ds = read_nospstruct(sidecar)
    rows = R.coverage_rows(ds, True)
    units = [r["unit"] for r in rows]
    assert "quadtree" not in units
    assert units[-1] == "report"
    assert len(rows) == 11


def test_declared_gate_text_matches_spec():
    from gate_spec import spec_consistency_errors  # type: ignore
    assert spec_consistency_errors(R.G1_SPEC.to_dict(), R.GATE_TEXT) == []
