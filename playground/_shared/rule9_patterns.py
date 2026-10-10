"""
Rule-9 pattern checker (PLAYGROUND_RULES.md rule 9: no fake data in playground flows).

AST-based, never regex over source text. Each rule cites the 2026-10-09 evidence it
would have caught (todo.md, "BLOCKER: Fake data in playground flows").

  check_file(path)       the six per-file rules
  decorative_check(paths) the tree-level 'decorative-training' warning
  check_files / tree_files the entry points used by tests/lint/test_playground_rule9.py

Suppression: none. The only allowlist is the seeded fixture (tests/lint/fixtures).
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

RULES = ("random-in-eval", "oracle-plus-noise", "constant-added-to-measured",
         "formula-label", "random-fallback", "clip-to-oracle", "decorative-training")

# Reported as warnings: they do not fail the lint.
WARNING_RULES = frozenset({"decorative-training"})

_RANDOM_PREFIXES = ("np.random.", "numpy.random.", "random.", "torch.rand")
_TRAIN_OR_SPLIT = ("train", "split")
_ORACLE = re.compile(r"opt|oracle|best", re.I)
_SAH = re.compile(r"sah", re.I)
_MEASURED = re.compile(r"headroom|cost|gain|vh", re.I)
_LABEL = re.compile(r"label|target|budget", re.I)
_POSE = re.compile(r"radius|dist", re.I)
_MINMAX = {"np.minimum": "min", "numpy.minimum": "min", "min": "min",
           "np.maximum": "max", "numpy.maximum": "max", "max": "max"}
_FULL = ("np.full", "numpy.full")
# Epsilon guards (1e-5 denominators and similar) are not fake offsets.
_EPSILON = 1e-6


@dataclass(frozen=True)
class Violation:
    path: Path
    line: int
    rule: str
    snippet: str


def _text(node: ast.AST) -> str:
    return ast.unparse(node)


def _dotted(node: ast.AST) -> str:
    """'a.b.c' for a plain Name/Attribute chain; '' when a call or subscript sits in the chain."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        return f"{base}.{node.attr}" if base else ""
    return ""


def _is_random_call(node: ast.AST) -> bool:
    # Match the call target's dotted name only: `torch.randperm(...).numpy()` must not match
    # twice (once for the outer call, once for the inner `torch.randperm`).
    return isinstance(node, ast.Call) and _dotted(node.func).startswith(_RANDOM_PREFIXES)


def _has_random_or_full(nodes) -> bool:
    for root in nodes:
        for n in ast.walk(root):
            if _is_random_call(n):
                return True
            if isinstance(n, ast.Call) and _text(n.func) in _FULL:
                return True
    return False


def _is_oracle_plus_noise(node: ast.BinOp) -> bool:
    """X + (Y - X) * expr with {X, Y} = {opt-like, sah-like}."""
    right = node.right
    if not (isinstance(right, ast.BinOp) and isinstance(right.op, ast.Mult)
            and isinstance(right.left, ast.BinOp) and isinstance(right.left.op, ast.Sub)):
        return False
    x = _text(node.left)
    y, x_again = _text(right.left.left), _text(right.left.right)
    if x != x_again:
        return False
    return ((_ORACLE.search(x) and _SAH.search(y)) or (_SAH.search(x) and _ORACLE.search(y)))


def _const_like(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant) and isinstance(node.value, float):
        return abs(node.value) >= _EPSILON
    if isinstance(node, ast.Call) and _text(node.func) in ("np.where", "numpy.where"):
        return (len(node.args) == 3
                and all(isinstance(a, ast.Constant) for a in node.args[1:]))
    return False


def _is_constant_added(node: ast.BinOp) -> bool:
    if _const_like(node.right) and _MEASURED.search(_text(node.left)):
        return True
    return _const_like(node.left) and _MEASURED.search(_text(node.right)) is not None


def _minmax_kind(node: ast.AST):
    if isinstance(node, ast.Call):
        return _MINMAX.get(_text(node.func))
    return None


def _is_clip_to_oracle(call: ast.Call) -> bool:
    """np.minimum(sah, np.maximum(opt, ...)) in either nesting order."""
    outer = _minmax_kind(call)
    if outer is None:
        return False
    for arg in call.args:
        inner = _minmax_kind(arg)
        if inner is None or inner == outer:
            continue
        others = [_text(a) for a in call.args if a is not arg]
        inner_args = [_text(a) for a in arg.args]
        if any(_SAH.search(o) for o in others) and any(_ORACLE.search(a) for a in inner_args):
            return True
    return False


def _is_pose_clip(node: ast.AST) -> bool:
    return (isinstance(node, ast.Call) and _text(node.func).endswith("clip")
            and bool(node.args) and isinstance(node.args[0], ast.BinOp)
            and _POSE.search(_text(node.args[0])) is not None)


class _Walker(ast.NodeVisitor):
    def __init__(self, path: Path, lines: list[str]):
        self.path = path
        self.lines = lines
        self.fn: list[str] = []
        self.out: list[Violation] = []

    def _add(self, node: ast.AST, rule: str) -> None:
        line = getattr(node, "lineno", 0)
        snippet = self.lines[line - 1].strip()[:120] if 0 < line <= len(self.lines) else ""
        self.out.append(Violation(self.path, line, rule, snippet))

    def visit_FunctionDef(self, node):
        self.fn.append(node.name)
        self.generic_visit(node)
        self.fn.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Call(self, node):
        in_allowed = bool(self.fn) and self.fn[-1].startswith(_TRAIN_OR_SPLIT)
        if _is_random_call(node) and not in_allowed:
            self._add(node, "random-in-eval")
        if _is_clip_to_oracle(node):
            self._add(node, "clip-to-oracle")
        self.generic_visit(node)

    def visit_BinOp(self, node):
        if isinstance(node.op, ast.Add):
            if _is_oracle_plus_noise(node):
                self._add(node, "oracle-plus-noise")
            if _is_constant_added(node):
                self._add(node, "constant-added-to-measured")
        self.generic_visit(node)

    def visit_Assign(self, node):
        if (any(_LABEL.search(_text(t)) for t in node.targets)
                and _is_pose_clip(node.value)):
            self._add(node, "formula-label")
        self.generic_visit(node)

    def visit_ExceptHandler(self, node):
        if node.type is not None and _text(node.type) == "ImportError" \
                and _has_random_or_full(node.body):
            self._add(node, "random-fallback")
        self.generic_visit(node)

    def visit_If(self, node):
        if _text(node.test) == "TORCH_AVAILABLE" and node.orelse \
                and _has_random_or_full(node.orelse):
            self._add(node, "random-fallback")
        self.generic_visit(node)


def _parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def check_file(path: Path) -> list[Violation]:
    tree = _parse(path)
    walker = _Walker(path, path.read_text(encoding="utf-8").splitlines())
    walker.visit(tree)
    return walker.out


def decorative_check(paths: list[Path]) -> list[Violation]:
    """A train* stage whose returned keys no file in `paths` ever reads (ctx.out[...] / .get(...))."""
    trees = {p: _parse(p) for p in paths}
    read_keys: set[str] = set()
    for tree in trees.values():
        for n in ast.walk(tree):
            if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) \
                    and isinstance(n.slice.value, str):
                read_keys.add(n.slice.value)
            if isinstance(n, ast.Call) and _text(n.func).endswith(".get") and n.args \
                    and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                read_keys.add(n.args[0].value)
    out: list[Violation] = []
    for path, tree in trees.items():
        lines = path.read_text(encoding="utf-8").splitlines()
        for fn in ast.walk(tree):
            if not (isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and fn.name.startswith("train")):
                continue
            keys = [k.value for r in ast.walk(fn) if isinstance(r, ast.Return)
                    and isinstance(r.value, ast.Dict)
                    for k in r.value.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)]
            if keys and not any(k in read_keys for k in keys):
                snippet = lines[fn.lineno - 1].strip()[:120]
                out.append(Violation(path, fn.lineno, "decorative-training", snippet))
    return out


def check_files(paths: list[Path]) -> list[Violation]:
    out: list[Violation] = []
    for p in paths:
        out += check_file(p)
    return out


def tree_files(root: Path) -> list[Path]:
    """Every flow script and every shared helper: playground/*/scripts/*.py and playground/_shared/*.py."""
    pg = root / "playground"
    return sorted(pg.glob("*/scripts/*.py")) + sorted((pg / "_shared").glob("*.py"))
