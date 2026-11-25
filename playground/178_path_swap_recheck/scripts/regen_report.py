"""Idea 178: write the decision report again from a finished run's records. Nothing is run and nothing is measured.

    tools\\training\\.venv\\Scripts\\python.exe playground\\178_path_swap_recheck\\scripts\\regen_report.py --quick
    tools\\training\\.venv\\Scripts\\python.exe playground\\178_path_swap_recheck\\scripts\\regen_report.py

Reads playground/_output/178_path_swap_recheck/<quick|full>/state.json and 11_decision/decision.json, computes the
cost breakdown (run_flow.cost_tables) and writes 11_decision/decision.md and the "cost_breakdown" key of
decision.json. The decision, the rows, verdict.json and state.json are not touched: this is for a run made before
the report had its cost section, or after a wording change. A new run writes the same section by itself.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_flow  # noqa: E402


def main(argv: Optional[List[str]] = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    unknown = [a for a in args if a != "--quick"]
    if unknown:
        print(f"regen_report: unknown argument(s) {unknown}; the only option is --quick", file=sys.stderr)
        return 2
    root = run_flow.fc.output_root(run_flow.IDEA, "quick" if "--quick" in args else "full")
    if not (root / "state.json").is_file():
        print(f"regen_report: no finished run under {root}", file=sys.stderr)
        return 2
    report = run_flow.regenerate_report(root)
    print(report.read_text(encoding="utf-8"))
    print(f"written: {report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
