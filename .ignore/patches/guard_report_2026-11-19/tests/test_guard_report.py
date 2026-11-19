"""Tests for the guard report patch. They load the EDITED COPY by path, never the live playground/_shared modules."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

COPY = Path(__file__).resolve().parents[1] / "files" / "playground" / "_shared" / "guard_report.py"
_spec = importlib.util.spec_from_file_location("guard_report_copy", COPY)
GR = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(GR)


class Incomplete(Exception):
    """Stands in for pipeline.Incomplete: the flows pass their own exception type in."""


class StepFailed(RuntimeError):
    pass


def _report_with_two_failures() -> "GR.GuardReport":
    rep = GR.GuardReport()
    rep.collect("T100k_1 seed 1337", "degenerate", 0.0, "not 0 or 1", True)
    rep.collect("T100k_1 seed 7", "degenerate", 1.0, "not 0 or 1", False, "keeps everything")
    rep.collect("T250k_1 seed 1337", "baseline keeps", 0.95, 0.90, False, "above the limit")
    rep.collect("T500k_1 seed 1337", "baseline keeps", 0.80, 0.90, True)
    return rep


def test_collect_keeps_every_unit_and_returns_ok():
    rep = GR.GuardReport()
    assert rep.collect("a", "g", 1.0, 2.0, True) is True
    assert rep.collect("b", "g", 3.0, 2.0, False, "too high") is False
    assert len(rep.rows) == 2
    assert [r["unit"] for r in rep.failed()] == ["b"]


def test_every_unit_is_evaluated_before_the_single_raise():
    rep = _report_with_two_failures()
    # All four rows exist: the guard did not stop at the first failure.
    assert len(rep.rows) == 4
    with pytest.raises(Incomplete) as info:
        rep.raise_if_failed(Incomplete, prefix="BLOCKED: ")
    message = str(info.value)
    assert message.startswith("BLOCKED: 2 of 4 guard results failed")
    assert "T100k_1 seed 7" in message and "T250k_1 seed 1337" in message
    assert "T100k_1 seed 1337" not in message and "T500k_1 seed 1337" not in message


def test_all_pass_raises_nothing(tmp_path):
    rep = GR.GuardReport()
    rep.collect("T100k_1 seed 1337", "baseline keeps", 0.5, 0.9, True)
    rep.collect("T250k_1 seed 1337", "baseline keeps", 0.6, 0.9, True)
    rep.raise_if_failed(Incomplete)  # no exception
    path = rep.finish(tmp_path, Incomplete)
    assert path == tmp_path / "guard_report.json"
    assert json.loads(path.read_text())["all_passed"] is True


def test_finish_writes_the_report_before_it_raises(tmp_path):
    rep = _report_with_two_failures()
    with pytest.raises(Incomplete):
        rep.finish(tmp_path / "03_guard", Incomplete)
    path = tmp_path / "03_guard" / "guard_report.json"
    assert path.is_file()
    assert json.loads(path.read_text())["failed"] == 2


def test_json_schema(tmp_path):
    rep = _report_with_two_failures()
    doc = json.loads(rep.write(tmp_path).read_text(encoding="utf-8"))
    assert doc["schema"] == GR.SCHEMA == "nosp.guard_report/1"
    assert set(doc) == {"schema", "units", "guards", "passed", "failed", "all_passed", "rows"}
    assert (doc["units"], doc["guards"], doc["passed"], doc["failed"], doc["all_passed"]) == (4, 4, 2, 2, False)
    assert set(doc["rows"][0]) == {"unit", "guard", "value", "limit", "ok", "note"}
    assert doc["rows"][1] == {"unit": "T100k_1 seed 7", "guard": "degenerate", "value": 1.0,
                              "limit": "not 0 or 1", "ok": False, "note": "keeps everything"}


def test_limit_text_and_non_finite_values_are_json_safe(tmp_path):
    rep = GR.GuardReport()
    rep.collect("T100k_1 seed 1337", "keep share", float("nan"), "40-80 %", False)
    rep.collect("T100k_1 seed 1337", "net share", float("inf"), 0.9, False)
    doc = json.loads(rep.write(tmp_path).read_text(encoding="utf-8"))
    assert doc["rows"][0]["value"] is None and doc["rows"][0]["limit"] == "40-80 %"
    assert doc["rows"][1]["value"] is None


def test_numpy_values_are_accepted(tmp_path):
    rep = GR.GuardReport()
    rep.collect("T100k_1 seed 1337", "baseline keeps", np.float64(0.875), np.float32(0.9), True)
    rep.collect("T100k_1 seed 7", "groups", np.int64(12), np.int64(10), False)
    doc = json.loads(rep.write(tmp_path).read_text(encoding="utf-8"))
    assert doc["rows"][0]["value"] == 0.875
    assert doc["rows"][1]["value"] == 12.0 and doc["rows"][1]["ok"] is False


def test_table_has_one_line_per_result_and_marks_failures():
    rep = _report_with_two_failures()
    lines = rep.table().splitlines()
    assert len(lines) == 1 + len(rep.rows)
    assert sum("FAIL" in line for line in lines) == 2


def test_empty_report_never_passes_silently(tmp_path):
    with pytest.raises(ValueError):
        GR.GuardReport().finish(tmp_path, Incomplete)
    assert not (tmp_path / "guard_report.json").exists()


def test_the_flow_exception_type_is_kept_and_prefix_is_optional():
    rep = _report_with_two_failures()
    with pytest.raises(StepFailed) as info:
        rep.raise_if_failed(StepFailed, prefix="")
    assert type(info.value) is StepFailed
    assert str(info.value).startswith("2 of 4 guard results failed")


def test_module_is_pure_standard_library():
    text = COPY.read_text(encoding="utf-8")
    assert "import pipeline" not in text and "from pipeline" not in text
    assert "flow_common" not in text
