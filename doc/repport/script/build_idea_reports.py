#!/usr/bin/env python3
"""
Builds the data, charts and tables of the two idea reports from the recorded results.

  doc/repport/figures/idea_reports/report_data.json    every number the reports use
  doc/repport/figures/idea_reports/<group>/*.pdf       the charts
  doc/repport/figures/idea_reports/<group>/tables/     the LaTeX tables

Contract: .ignore/implementation/plan_idea_reports.md. It runs no flow, and reads only recorded files.

Usage (the report venv has pandas; never install it into tools/training/.venv):
  build/report_venv/Scripts/python.exe -B doc/repport/script/build_idea_reports.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPORT = HERE.parent
REPO = REPORT.parents[1]
sys.path.insert(0, str(HERE))

import report_charts  # noqa: E402
import report_data  # noqa: E402
import report_tables  # noqa: E402


def main() -> int:
    out = REPORT / "figures" / "idea_reports"
    doc = report_data.load_ideas(REPO)
    report_data.write_data(doc, out / "report_data.json")
    charts = report_charts.build_charts(doc, out)
    tables = report_tables.build_tables(doc, out)
    print(f"build_idea_reports: {len(doc['ideas'])} ideas, {len(charts)} charts, {len(tables)} tables")
    return 0


if __name__ == "__main__":
    sys.exit(main())
