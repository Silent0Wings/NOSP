"""Repository rules for idea 219's files: no random number call outside a function whose name starts with split or
train; no banned word in any file of the folder (the card block the generator writes into README.md is skipped); the
flow decides only through the gate spec."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

sys.dont_write_bytecode = True
IDEA = Path(__file__).resolve().parents[1]
BANNED = "a" + "gent"
CARD_START = "<!-- idea-card:start"
CARD_END = "<!-- idea-card:end -->"
TEXT_SUFFIXES = {".py", ".md", ".json", ".bat", ".cpp", ".hpp", ".h", ".txt", ".cmake"}
RANDOM_MODULES = ("np", "numpy", "random")


def _python_files():
    return sorted(p for p in (IDEA / "scripts").rglob("*.py") if "__pycache__" not in p.parts) + \
        sorted(p for p in (IDEA / "tests").rglob("*.py") if "__pycache__" not in p.parts)


def _random_calls_outside_split_or_train(tree: ast.AST):
    """(line, text) of every random use (np.random, numpy.random, or a call on the random module) that is not
    inside a def whose name starts with split or train."""
    found = []

    class Visitor(ast.NodeVisitor):
        def __init__(self):
            self.stack = []

        def visit_FunctionDef(self, node):
            self.stack.append(node.name)
            self.generic_visit(node)
            self.stack.pop()

        visit_AsyncFunctionDef = visit_FunctionDef

        def _inside(self):
            return any(n.startswith(("split", "train")) for n in self.stack)

        def visit_Attribute(self, node):
            if isinstance(node.value, ast.Name):
                numpy_random = node.attr == "random" and node.value.id in ("np", "numpy")
                module_call = node.value.id == "random"
                if (numpy_random or module_call) and not self._inside():
                    found.append((node.lineno, f"{node.value.id}.{node.attr}"))
            self.generic_visit(node)

    Visitor().visit(tree)
    return found


def test_no_random_call_outside_split_or_train_functions():
    problems = []
    for path in _python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for line, text in _random_calls_outside_split_or_train(tree):
            problems.append(f"{path.name}:{line} {text}")
    assert problems == []


def test_the_random_rule_detects_a_bare_call():
    tree = ast.parse("import numpy as np\nx = np.random.rand(3)\n")
    assert _random_calls_outside_split_or_train(tree) == [(2, "np.random")]
    bare = ast.parse("import random\nx = random.random()\n")
    assert _random_calls_outside_split_or_train(bare) == [(2, "random.random")]
    ok = ast.parse("import random\ndef split_views():\n    return random.Random(1).random()\n")
    assert _random_calls_outside_split_or_train(ok) == []


def test_the_bootstrap_helper_is_named_split():
    text = (IDEA / "scripts" / "scene_core.py").read_text(encoding="utf-8")
    assert "def split_bootstrap_ci(" in text


def _strip_card(text: str) -> str:
    if CARD_START in text and CARD_END in text:
        head, rest = text.split(CARD_START, 1)
        return head + rest.split(CARD_END, 1)[1]
    return text


def test_no_file_in_the_folder_contains_the_banned_word():
    hits = []
    for path in sorted(IDEA.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if "__pycache__" in path.parts or ".pytest_cache" in path.parts:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if path.name == "README.md":
            text = _strip_card(text)
        if BANNED in text.lower():
            hits.append(str(path.relative_to(IDEA)))
    assert hits == []


def test_the_card_block_is_skipped_by_the_banned_word_test():
    text = "before\n" + CARD_START + " x -->\n" + BANNED + "\n" + CARD_END + "\nafter\n"
    assert BANNED not in _strip_card(text) and "before" in _strip_card(text) and "after" in _strip_card(text)


def test_the_flow_decides_only_through_the_gate_spec():
    text = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "ctx.decide_gate(" in text and "GATE_SPEC.evaluate(" in text
    assert "ctx.decide(" not in text
    assert 'raise Incomplete(f"quick run' in text  # quick mode ends INCOMPLETE by design
