"""
Unit tests for the P6 thermal check of tools/bench/preflight.py.

Covers the preflight-p6-idle-power-cap-noise contract: the laptop RTX 3080 reports
the "SW power cap" reason (0x4) at idle (P3), so slowdown reasons WARN only while the
GPU is loaded (P0 / P2), both for the pre-run reading and for the after-run reading
the wrapper records as nvidia_after. Pure functions only: no nvidia-smi, no PowerShell.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BENCH_DIR = Path(__file__).resolve().parents[1]
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

import preflight  # noqa: E402


def _nv(pstate="P0", reasons="0x0", slowdown=None, temp="75", clk="1800 MHz", clk_max="2100 MHz"):
    return {"name": "NVIDIA GeForce RTX 3080 Laptop GPU", "pstate": pstate, "temp_c": temp,
            "clock_mhz": clk, "clock_max_mhz": clk_max, "event_reasons": reasons,
            "slowdown": slowdown or []}


IDLE_POWER_CAP = _nv(pstate="P3", reasons="0x4", slowdown=["SW power cap"], clk="1245 MHz")


@pytest.mark.parametrize("pstate", ["P0", "P2"])
def test_loaded_slowdown_warns(pstate):
    row = preflight.thermal_check(_nv(pstate=pstate, reasons="0x4", slowdown=["SW power cap"]))
    assert row[0] == "P6 thermal"
    assert row[1] == "WARN"
    assert "SW power cap" in row[2]


@pytest.mark.parametrize("pstate", ["P3", "P8", "P12"])
def test_idle_power_cap_is_not_judged(pstate):
    row = preflight.thermal_check(_nv(pstate=pstate, reasons="0x4", slowdown=["SW power cap"]))
    assert row[1] == "PASS"
    assert "not judged" in row[2]
    assert "reasons 0x4" in row[2]


@pytest.mark.parametrize("reasons, slowdown", [
    ("0x40", ["SW thermal slowdown"]),
    ("0x80", ["HW thermal slowdown"]),
    ("0x8", ["HW slowdown"]),
    ("0x100", ["HW power brake"]),
])
def test_idle_thermal_and_hw_reasons_still_warn(reasons, slowdown):
    row = preflight.thermal_check(_nv(pstate="P3", reasons=reasons, slowdown=slowdown))
    assert row[1] == "WARN"
    assert slowdown[0] in row[2]


def test_idle_mixed_reasons_warn_only_on_the_judged_one():
    row = preflight.thermal_check(_nv(pstate="P8", reasons="0x44", slowdown=["SW power cap", "SW thermal slowdown"]))
    assert row[1] == "WARN"
    assert "SW thermal slowdown" in row[2]
    assert "SW power cap" not in row[2].split("(")[0]


def test_no_slowdown_passes_with_reading():
    row = preflight.thermal_check(_nv(pstate="P0", reasons="0x0"), cpu_txt="CPU performance 99 % of base")
    assert row[1] == "PASS"
    assert "NVIDIA P0 75 C 1800 MHz of 2100 MHz, reasons 0x0" in row[2]
    assert row[2].endswith("; CPU performance 99 % of base")


def test_no_nvidia_smi_passes():
    assert preflight.thermal_check(None) == ("P6 thermal", "PASS", "no nvidia-smi")
    assert preflight.thermal_check(None, "CPU x") == ("P6 thermal", "PASS", "no nvidia-smi; CPU x")


def test_thermal_slowdown_under_load_warns():
    row = preflight.thermal_check(_nv(pstate="P0", reasons="0x40", slowdown=["SW thermal slowdown"], temp="87"))
    assert row[1] == "WARN"
    assert "87 C" in row[2]


def test_pstate_is_case_and_space_tolerant():
    row = preflight.thermal_check(_nv(pstate=" p0 ", reasons="0x4", slowdown=["SW power cap"]))
    assert row[1] == "WARN"


def test_after_run_loaded_warns_with_its_own_label():
    row = preflight.check_after_run(_nv(pstate="P2", reasons="0x40", slowdown=["SW thermal slowdown"]))
    assert row[0] == "P6 thermal (after run)"
    assert row[1] == "WARN"


def test_after_run_idle_power_cap_is_not_judged():
    row = preflight.check_after_run(IDLE_POWER_CAP)
    assert row[0] == "P6 thermal (after run)"
    assert row[1] == "PASS"


def test_after_run_none_means_no_nvidia_smi():
    assert preflight.check_after_run(None) == ("P6 thermal (after run)", "PASS", "no nvidia-smi")


def test_run_checks_idle_power_cap_gives_p6_pass():
    facts = {"cpu": "unknown cpu", "gpus": [], "battery_status": None, "power_plan": "x",
             "load": {"foreign_pct": 0.0, "top": []}, "nvidia": IDLE_POWER_CAP,
             "cpu_perf_pct": None, "cpu_temp_c": None}
    checks = preflight.run_checks(facts, [])
    p6 = next(row for row in checks if row[0] == "P6 thermal")
    assert p6[1] == "PASS"


def test_run_checks_loaded_power_cap_gives_p6_warn():
    facts = {"cpu": "unknown cpu", "gpus": [], "battery_status": None, "power_plan": "x",
             "load": {"foreign_pct": 0.0, "top": []}, "nvidia": _nv(pstate="P0", reasons="0x4", slowdown=["SW power cap"]),
             "cpu_perf_pct": None, "cpu_temp_c": None}
    checks = preflight.run_checks(facts, [])
    p6 = next(row for row in checks if row[0] == "P6 thermal")
    assert p6[1] == "WARN"
