"""tune_recursive_predictor.py: the selection step never reads a gate view.

    tools/training/.venv/Scripts/python.exe tests/tools/test_tune_recursive_predictor.py

Exit 0 on success, 1 on a failed check.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "training"))

from tune_recursive_predictor import (DEFAULT_TRIAL, FULL_SPACE, SelectionLeak,  # noqa: E402
                                      carve_selection_views, enumerate_space, pooled_ratio,
                                      select_winner)
from train_recursive_predictor import split_views  # noqa: E402


def main() -> int:
    failures = 0

    def check(ok: bool, what: str) -> None:
        nonlocal failures
        print(("PASS " if ok else "FAIL ") + what)
        failures += 0 if ok else 1

    # Idea 09's split: the carve stays inside training, and is repeatable.
    train, gate = split_views(240, 60)
    fit, select = carve_selection_views(train, 36)
    check(len(gate) == 60 and len(fit) == 144 and len(select) == 36, "view counts 144 + 36 + 60")
    check(not set(select) & set(gate), "selection views are disjoint from gate views")
    check(not set(fit) & set(gate), "fit views are disjoint from gate views")
    check(not set(fit) & set(select), "fit views are disjoint from selection views")
    check(sorted(fit + select) == sorted(train), "the carve only uses training views")
    check(carve_selection_views(train, 36) == (fit, select), "the carve is deterministic")
    for bad in (0, len(train)):
        try:
            carve_selection_views(train, bad)
            check(False, f"--select-views {bad} refused")
        except ValueError:
            check(True, f"--select-views {bad} refused")

    # A gate row whose cost would change the score must not reach it.
    rows = [{"view": v, "cost_levels": 2.0, "cost_heuristic": 4.0} for v in select]
    clean = pooled_ratio(rows, select, gate)
    check(abs(clean - 0.5) < 1e-12, "pooled ratio on selection rows")
    poisoned = rows + [{"view": v, "cost_levels": 1e9, "cost_heuristic": 1.0} for v in gate]
    check(pooled_ratio(poisoned, select, gate) == clean, "gate-view rows do not change the selection score")
    try:
        pooled_ratio(poisoned, select + [gate[0]], gate)
        check(False, "selecting on a gate view raises")
    except SelectionLeak:
        check(True, "selecting on a gate view raises")

    # Selection: the default stays unless clearly beaten.
    space = enumerate_space(FULL_SPACE)
    check(len(space) == 6 and DEFAULT_TRIAL in space, "the space has 6 trials and holds the default")
    def trials(default_ratio: float, other_ratio: float):
        return [{"params": p, "select_ratio": default_ratio if p == DEFAULT_TRIAL else other_ratio} for p in space]
    check(select_winner(trials(0.96, 0.9599), DEFAULT_TRIAL, 0.002) == DEFAULT_TRIAL, "a gain under min-gain keeps the default")
    check(select_winner(trials(0.96, 0.95), DEFAULT_TRIAL, 0.002) != DEFAULT_TRIAL, "a clear gain replaces the default")
    check(select_winner(trials(0.95, 0.96), DEFAULT_TRIAL, 0.002) == DEFAULT_TRIAL, "the default wins when best")

    print(f"tune_recursive_predictor: {failures} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
