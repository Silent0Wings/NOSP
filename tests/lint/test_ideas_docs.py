"""
Lint for the research-idea documentation (tools/docs/build_ideas_docs.py).

Fails when a playground idea has no catalog entry or card, when a catalog entry is incomplete, or
when a link in the index or a card does not resolve. It reads files only, so a new verdict from a
flow run never fails it; `build_ideas_docs.py --check` is the staleness check.
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from urllib.parse import unquote

REPO = Path(__file__).resolve().parents[2]
PLAYGROUND = REPO / "playground"
DOC = REPO / "doc" / "ideas"
PLANS = REPO / ".ignore" / "implementation"
TODO = REPO / ".ignore" / "todo" / "todo.md"
CATALOG = json.loads((DOC / "catalog.json").read_text(encoding="utf-8"))
IDEAS = CATALOG["ideas"]
CARD_RE = re.compile(r"<!-- idea-card:start.*?<!-- idea-card:end -->", re.DOTALL)
LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
MIN_ABSTRACT_CHARS = 150


def playground_ideas():
    return sorted(p.name for p in PLAYGROUND.iterdir() if p.is_dir() and re.match(r"\d{2,3}_", p.name))


def dead_links(text: str, base: Path):
    dead = []
    for target in LINK_RE.findall(text):
        if re.match(r"[a-z]+:", target) or target.startswith("#"):
            continue
        if not (base / unquote(target.split("#")[0])).exists():
            dead.append(target)
    return dead


class Catalog(unittest.TestCase):
    def test_every_playground_idea_is_listed_once(self):
        self.assertEqual(sorted(i["id"] for i in IDEAS), playground_ideas())

    def test_entries_are_complete(self):
        families = {f["id"] for f in CATALOG["families"]}
        for idea in IDEAS:
            with self.subTest(idea=idea["id"]):
                self.assertIn(idea["family"], families)
                self.assertTrue(idea["one_line"].strip())
                self.assertGreaterEqual(len(idea["abstract"]), MIN_ABSTRACT_CHARS)
                self.assertTrue(idea["plans"], "an idea needs at least one plan link")
                self.assertTrue(idea["backlog"], "an idea needs at least one backlog key")

    def test_plans_exist(self):
        for idea in IDEAS:
            for plan in idea["plans"]:
                with self.subTest(idea=idea["id"], plan=plan):
                    self.assertTrue((PLANS / plan).is_file())

    def test_backlog_keys_exist(self):
        todo = TODO.read_text(encoding="utf-8")
        for idea in IDEAS:
            for key in idea["backlog"]:
                with self.subTest(idea=idea["id"], key=key):
                    self.assertIn(key, todo)


class Cards(unittest.TestCase):
    def test_every_idea_has_one_card_after_its_title(self):
        for idea in IDEAS:
            if idea.get("card_deferred"):
                continue
            with self.subTest(idea=idea["id"]):
                text = (PLAYGROUND / idea["id"] / "README.md").read_text(encoding="utf-8")
                self.assertEqual(len(CARD_RE.findall(text)), 1)
                before_card = text[:text.index("<!-- idea-card:start")]
                self.assertRegex(before_card, r"(?m)^# ", "tools/viewer reads the first `# ` line as the name")
                card = CARD_RE.search(text).group(0)
                for section in ("**Abstract:**", "**Current status:**", "**Formal declaration**", "**Folder:**", "**Plan:**"):
                    self.assertIn(section, card)

    def test_card_links_resolve(self):
        for idea in IDEAS:
            if idea.get("card_deferred"):
                continue
            with self.subTest(idea=idea["id"]):
                base = PLAYGROUND / idea["id"]
                card = CARD_RE.search((base / "README.md").read_text(encoding="utf-8")).group(0)
                self.assertEqual(dead_links(card, base), [])


class Index(unittest.TestCase):
    def test_lists_every_idea_and_its_links_resolve(self):
        text = (DOC / "README.md").read_text(encoding="utf-8")
        for idea in IDEAS:
            self.assertIn(f"../../playground/{idea['id']}/README.md", text)
        self.assertEqual(dead_links(text, DOC), [])

    def test_agents_rule_lists_every_idea_path(self):
        text = (REPO / ".agents" / "AGENTS.md").read_text(encoding="utf-8")
        block = re.search(r"<!-- idea-paths:start -->(.*?)<!-- idea-paths:end -->", text, re.DOTALL).group(1)
        self.assertEqual(sorted(re.findall(r"`playground/(\d{2,3}_[^/`]+)/`", block)), playground_ideas())

    def test_agent_prompts_carry_the_docs_footer(self):
        for name in ("audit_prompt", "bugfix_prompt", "debug", "dependencies", "execute_prompt", "grade_prompt",
                     "loop_prompt", "parallel_prompt", "plan_prompt"):
            path = REPO / ".agents" / f"{name}.md"
            if not path.is_file():  # audit_prompt and parallel_prompt are untracked, so a fresh clone lacks them.
                continue
            with self.subTest(prompt=name):
                text = path.read_text(encoding="utf-8")
                self.assertIn("<!-- idea-docs-footer -->", text)
                self.assertIn("doc/ideas/README.md", text)
                self.assertIn("build_ideas_docs.py", text)

    def test_is_reachable_from_the_main_entries(self):
        for doc in ("README.md", "playground/README.md", ".agents/AGENTS.md"):
            with self.subTest(doc=doc):
                self.assertIn("doc/ideas/README.md", (REPO / doc).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
