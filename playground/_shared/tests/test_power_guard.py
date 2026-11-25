"""
playground/_shared/tests/test_power_guard.py: pure tests for power_guard (no real powercfg call).
Run: python -m pytest -q playground/_shared/tests/test_power_guard.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

SHARED = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SHARED))

import power_guard as PG  # noqa: E402

TURBO_LINE = "Power Scheme GUID: 6fecc5ae-f350-48a5-b669-b472cb895ccf  (Turbo)"
SILENT_LINE = "Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Silent)"


def _raise():
    raise OSError("powercfg missing")


class PowerGuardTests(unittest.TestCase):
    def test_parse_plan_turbo_line(self):
        self.assertEqual(PG.parse_plan(TURBO_LINE), "Turbo")

    def test_parse_plan_silent_line(self):
        self.assertEqual(PG.parse_plan(SILENT_LINE), "Silent")

    def test_parse_plan_without_parentheses(self):
        self.assertIsNone(PG.parse_plan("Power Scheme GUID: 6fecc5ae-f350-48a5-b669-b472cb895ccf"))

    def test_parse_plan_empty(self):
        self.assertIsNone(PG.parse_plan(""))

    def test_check_turbo_ok(self):
        result = PG.check("full", plan="Turbo", env={})
        self.assertTrue(result["ok"])
        self.assertEqual(result["plan"], "Turbo")
        self.assertFalse(result["override"])

    def test_check_case_and_space_insensitive(self):
        self.assertTrue(PG.check("quick", plan=" turbo ", env={})["ok"])

    def test_check_silent_refused_names_plan(self):
        result = PG.check("full", plan="Silent", env={})
        self.assertFalse(result["ok"])
        self.assertIn("Silent", result["message"])
        self.assertIn("Turbo", result["message"])

    def test_check_unreadable_plan_refused(self):
        result = PG.check("full", run=lambda: "", env={})
        self.assertFalse(result["ok"])
        self.assertIsNone(result["plan"])
        self.assertIn("could not be read", result["message"])

    def test_override_accepts_named_plan(self):
        result = PG.check("full", plan="Silent", env={"NOSP_ALLOW_POWER_PLAN": "Silent"})
        self.assertTrue(result["ok"])
        self.assertTrue(result["override"])
        self.assertEqual(result["required"], "Silent")

    def test_override_still_refuses_other_plan(self):
        result = PG.check("full", plan="Balanced", env={"NOSP_ALLOW_POWER_PLAN": "Silent"})
        self.assertFalse(result["ok"])
        self.assertTrue(result["override"])

    def test_require_turbo_raises_on_silent(self):
        with self.assertRaises(PG.PowerPlanError):
            PG.require_turbo("full", plan="Silent", env={})

    def test_require_turbo_returns_dict_on_turbo(self):
        result = PG.require_turbo("quick", plan="Turbo", env={})
        self.assertIsInstance(result, dict)
        self.assertTrue(result["ok"])

    def test_read_plan_none_when_run_raises(self):
        self.assertIsNone(PG.read_plan(run=_raise))


if __name__ == "__main__":
    unittest.main()
