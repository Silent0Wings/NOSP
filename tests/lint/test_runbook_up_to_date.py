"""
Lint for doc/ideas/RUNBOOK.md (tools/docs/build_runbook.py).

Fails when the runbook is not what the generator writes now (a catalog entry, a flow's stages, a run_all.bat
header or a recorded verdict changed and the file was not regenerated), or when an idea of the catalog has no
section. It regenerates the text in memory and reads files only: it runs no flow, no build and no verdict write.
Fix: `python -B tools/docs/build_runbook.py`.
"""
from __future__ import annotations

import importlib.util
import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GENERATOR = REPO / "tools" / "docs" / "build_runbook.py"
RUNBOOK = REPO / "doc" / "ideas" / "RUNBOOK.md"
CATALOG = REPO / "doc" / "ideas" / "catalog.json"


def load_generator():
    spec = importlib.util.spec_from_file_location("build_runbook", GENERATOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Runbook(unittest.TestCase):
    def test_runbook_is_up_to_date(self):
        expected = load_generator().generate()
        current = RUNBOOK.read_text(encoding="utf-8") if RUNBOOK.is_file() else None
        self.assertEqual(current, expected,
                         "doc/ideas/RUNBOOK.md is out of date: run `python -B tools/docs/build_runbook.py`")

    def test_every_catalog_idea_has_a_section(self):
        ids = [i["id"] for i in json.loads(CATALOG.read_text(encoding="utf-8"))["ideas"]]
        headings = set(re.findall(r"^## (\d{2,3}_[a-z0-9_]+)$", RUNBOOK.read_text(encoding="utf-8"), re.MULTILINE))
        self.assertEqual(sorted(set(ids) - headings), [], "ideas without a runbook section")
        self.assertEqual(sorted(headings - set(ids)), [], "runbook sections for ideas not in the catalog")


if __name__ == "__main__":
    unittest.main()
