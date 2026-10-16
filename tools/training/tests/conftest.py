"""pytest configuration for tools/training/tests.

`perf` marker (model2-latency-assert-in-correctness-pytest, owner decision
2026-10-16): wall-clock budgets are never asserted in the correctness suite,
the same split the C++ suite uses (`--perf` / `LABELS perf`, tests/PerfHarness.hpp).
A test marked `@pytest.mark.perf` is skipped unless pytest runs with `--perf`;
run them serially on a quiet machine on AC power:

    python -m pytest tools/training/tests --perf -m perf
"""
from __future__ import annotations

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--perf", action="store_true", default=False,
                     help="run wall-clock budget tests (marked perf); serially, quiet machine, AC power")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "perf: wall-clock budget test, run only with --perf")


def pytest_collection_modifyitems(config: pytest.Config, items: list) -> None:
    if config.getoption("--perf"):
        return
    skip = pytest.mark.skip(reason="wall-clock budget: run with --perf (serially, AC power)")
    for item in items:
        if "perf" in item.keywords:
            item.add_marker(skip)
