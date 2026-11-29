"""
Lint for winning_ideas/, the frozen copies of graduated playground ideas (tools/docs/graduate_idea.py).

Fails when a graduated copy no longer matches its MANIFEST.sha256 (a file changed, appeared or went missing),
when its playground source lost the GRADUATED.md marker, or when doc/ideas/catalog.json and winning_ideas/
disagree on which ideas graduated. It also runs graduate_idea.py on a throwaway fake idea.
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WINNERS = REPO / "winning_ideas"
CATALOG = json.loads((REPO / "doc" / "ideas" / "catalog.json").read_text(encoding="utf-8"))
sys.path.insert(0, str(REPO / "tools" / "docs"))
import graduate_idea  # noqa: E402


def graduated():
    return sorted(p.name for p in WINNERS.iterdir() if p.is_dir() and re.match(r"\d\d+_", p.name)) if WINNERS.is_dir() else []


class Snapshots(unittest.TestCase):
    def test_every_copy_matches_its_manifest(self):
        for idea in graduated():
            with self.subTest(idea=idea):
                manifest = (WINNERS / idea / graduate_idea.MANIFEST).read_bytes().decode("utf-8")
                self.assertNotIn("\r", manifest, "sha256sum -c needs an LF manifest")
                self.assertEqual(manifest.split("\n"), graduate_idea.manifest_lines(WINNERS, idea) + [""])

    def test_every_copy_has_its_record_and_data(self):
        for idea in graduated():
            with self.subTest(idea=idea):
                self.assertTrue((WINNERS / idea / "GRADUATION.md").is_file())
                self.assertTrue((WINNERS / "_output" / idea / "full" / "verdict.json").is_file())
                self.assertTrue((REPO / "playground" / idea / "GRADUATED.md").is_file(),
                                "the playground source keeps a GRADUATED.md marker")

    def test_catalog_agrees(self):
        marked = sorted(i["id"] for i in CATALOG["ideas"] if i.get("graduated"))
        self.assertEqual(marked, graduated())
        for idea in CATALOG["ideas"]:
            if idea.get("graduated"):
                self.assertEqual(idea["graduated"], f"winning_ideas/{idea['id']}/")

    def test_no_stray_output(self):
        output = WINNERS / "_output"
        stray = sorted(p.name for p in output.iterdir() if p.name not in graduated()) if output.is_dir() else []
        self.assertEqual(stray, [])

    def test_dependencies_are_unchanged(self):
        for idea in graduated():
            listing = WINNERS / idea / graduate_idea.DEPENDENCIES
            if not listing.is_file():
                continue
            for line in listing.read_text(encoding="utf-8").splitlines():
                digest, rel = line.split("  ", 1)
                path = REPO / rel
                with self.subTest(idea=idea, file=rel):
                    if not path.is_file():
                        self.fail(f"{rel} is missing for {idea}: a winner's dependency changed after graduation: "
                                  "the owner decides")
                    if graduate_idea.sha256_of(path) != digest:
                        self.fail(f"{rel} changed for {idea}: a winner's dependency changed after graduation: "
                                  "the owner decides")


class Graduate(unittest.TestCase):
    def fake_repo(self, root: Path, verdict: str = "PASS") -> Path:
        idea = root / "playground" / "99_fake"
        (idea / "scripts" / "__pycache__").mkdir(parents=True)
        (idea / "scripts" / "run_flow.py").write_text("print(1)\n", encoding="utf-8")
        (idea / "scripts" / "__pycache__" / "run_flow.cpython-39.pyc").write_bytes(b"\0")
        (idea / "README.md").write_text("# Fake\n", encoding="utf-8")
        run = root / "playground" / "_output" / "99_fake" / "full"
        run.mkdir(parents=True)
        (run / "verdict.json").write_text(json.dumps({"verdict": verdict, "passed": 1, "total": 1}), encoding="utf-8")
        (run / "per_view.csv").write_bytes(b"view,cost\r\n0,1.5\r\n")
        return root

    def run_graduate(self, root: Path, summary: str = "OK: all checks pass"):
        return graduate_idea.graduate(root, "99_fake", "fake evidence", confirms="98_other",
                                      integrity=lambda _r, _i: summary, commit=lambda _r: "abc123", today="2026-11-08")

    def test_broken_integrity_needs_the_owner_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.fake_repo(Path(tmp))
            with self.assertRaises(SystemExit):
                self.run_graduate(root, summary="BROKEN: x")
            graduate_idea.graduate(root, "99_fake", "fake evidence", integrity=lambda _r, _i: "BROKEN: x",
                                   commit=lambda _r: "abc123", today="2026-11-17", owner_override="owner said so")
            record = (root / "winning_ideas" / "99_fake" / "GRADUATION.md").read_text(encoding="utf-8")
            self.assertIn("Owner override", record)
            self.assertIn("owner said so", record)

    def test_skipped_output_folder_is_listed_not_copied(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.fake_repo(Path(tmp))
            big = root / "playground" / "_output" / "99_fake" / "full" / "06_weights"
            big.mkdir()
            (big / "w.bin").write_bytes(b"123")
            graduate_idea.graduate(root, "99_fake", "fake evidence", integrity=lambda _r, _i: "OK",
                                   commit=lambda _r: "abc123", today="2026-11-17", skip_output=["06_weights"])
            winners = root / "winning_ideas"
            self.assertFalse((winners / "_output" / "99_fake" / "full" / "06_weights").exists())
            skipped = (winners / "99_fake" / "SKIPPED.sha256").read_text(encoding="utf-8")
            self.assertIn("playground/_output/99_fake/full/06_weights/w.bin", skipped)
            manifest = (winners / "99_fake" / "MANIFEST.sha256").read_text(encoding="utf-8")
            self.assertIn("99_fake/SKIPPED.sha256", manifest)
            self.assertNotIn("06_weights", manifest)

    def test_copies_records_and_marks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.fake_repo(Path(tmp))
            self.run_graduate(root)
            winners = root / "winning_ideas"
            self.assertFalse((winners / "99_fake" / "scripts" / "__pycache__").exists())
            self.assertEqual((winners / "_output" / "99_fake" / "full" / "per_view.csv").read_bytes(),
                             b"view,cost\r\n0,1.5\r\n")
            raw = (winners / "99_fake" / "MANIFEST.sha256").read_bytes()
            self.assertNotIn(b"\r", raw)
            listed = raw.decode("utf-8").splitlines()
            self.assertEqual([line.split("  ", 1)[1] for line in listed],
                             ["99_fake/GRADUATION.md", "99_fake/README.md", "99_fake/scripts/run_flow.py",
                              "_output/99_fake/full/per_view.csv", "_output/99_fake/full/verdict.json"])
            self.assertEqual(listed, graduate_idea.manifest_lines(winners, "99_fake"))
            record = (winners / "99_fake" / "GRADUATION.md").read_text(encoding="utf-8")
            self.assertIn("`abc123`", record)
            self.assertIn("98_other", record)
            marker = (root / "playground" / "99_fake" / "GRADUATED.md").read_text(encoding="utf-8")
            self.assertIn("../../winning_ideas/99_fake/GRADUATION.md", marker)

    def test_refuses_fail_broken_and_regraduation(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                self.run_graduate(self.fake_repo(Path(tmp) / "a", verdict="FAIL"))
            with self.assertRaises(SystemExit):
                self.run_graduate(self.fake_repo(Path(tmp) / "b"), summary="BROKEN: C5 flow hash")
            root = self.fake_repo(Path(tmp) / "c")
            self.run_graduate(root)
            with self.assertRaises(SystemExit):
                self.run_graduate(root)


if __name__ == "__main__":
    unittest.main(verbosity=2)
