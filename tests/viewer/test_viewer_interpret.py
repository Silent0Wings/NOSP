"""interpret.py wording (plan Stage 3 Item 1)."""
import unittest

import _fixture  # noqa: F401

import interpret
from sources import Result


class InterpretTests(unittest.TestCase):
    def test_every_status_has_a_headline(self):
        for kind in ("step", "playground"):
            for status in ("good", "bad", "incomplete", "error", "not_run"):
                w = interpret.interpret(Result(status=status, kind=kind), "Verify")
                self.assertTrue(w["headline"].strip(), (kind, status))
                self.assertTrue(w["why"].strip(), (kind, status))

    def test_wording(self):
        good = interpret.interpret(Result(status="good", kind="step", metrics={"checks": 6, "levels": 1}))
        self.assertEqual(good["headline"], "GOOD: 6 checks, 0 red across 1 level(s).")
        bad = interpret.interpret(Result(status="bad", kind="playground", why="stopped early"))
        self.assertEqual(bad["headline"], "FAIL: stopped early")
        quick = interpret.interpret(Result(status="good", kind="playground", gate="g", variant="quick (smoke, not a verdict)"))
        self.assertTrue(quick["headline"].startswith("[quick (smoke, not a verdict)] PASS"))
        err = interpret.interpret(Result(status="error", kind="step"))
        self.assertIn("no result artifact", err["headline"])
        self.assertEqual(err["colour"], "bad")


if __name__ == "__main__":
    unittest.main()
