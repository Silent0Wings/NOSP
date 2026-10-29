"""
Import resolver for playground flows (backlog rule9-lint-scan-imported-modules).

Finds the tools/ modules a flow's scripts import, transitively, the same way the
rule-9 lint (tests/lint/test_playground_rule9.py) does. Used by:
  * integrity.py  C1 (rule-9 hits in imported modules) and C5 (their sha256 record);
  * pipeline.code_hashes (imported_sha256 in verdict provenance).

Helpers in playground/_shared and in the flow's own scripts/ dir are followed for
their imports but are not returned: they are scanned as playground files already.
Pure stdlib (ast/hashlib/pathlib) so it imports in the CI python (3.9) as well.
"""
from __future__ import annotations

import ast
import hashlib
from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set


def _resolve_file(base: Path) -> Optional[Path]:
    """`base.py` or `base/__init__.py` when it exists, else None."""
    for cand in (base.with_suffix(".py"), base / "__init__.py"):
        if cand.is_file():
            return cand.resolve()
    return None


def roots(repo: Path, flow_dir: Path) -> List[Path]:
    """sys.path roots a flow sets up: its scripts/ dir, playground/_shared (flow_common),
    tools/training (flows insert it) and the nosp_train package dir (fallback)."""
    training = repo / "tools" / "training"
    return [flow_dir, repo / "playground" / "_shared", training, training / "nosp_train"]


def _import_targets(path: Path, tree: ast.AST, search: List[Path]) -> List[Path]:
    """Files the import statements in `path` resolve to. Absolute imports search `search`
    in order (first hit wins, like sys.path); relative imports resolve against the package dir."""
    out: List[Path] = []

    def absolute(name: str) -> None:
        for root in search:
            hit = _resolve_file(root.joinpath(*name.split(".")))
            if hit:
                out.append(hit)
                return

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                absolute(alias.name)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            names = [a.name for a in node.names if a.name != "*"]
            if node.level == 0:
                if mod:
                    absolute(mod)
                for name in names:  # `from pkg import submodule` also names pkg.submodule
                    absolute(f"{mod}.{name}" if mod else name)
            else:
                base = path.parent
                for _ in range(node.level - 1):
                    base = base.parent
                if mod:
                    hit = _resolve_file(base.joinpath(*mod.split(".")))
                    if hit:
                        out.append(hit)
                    base = base.joinpath(*mod.split("."))
                for name in names:
                    hit = _resolve_file(base / name)
                    if hit:
                        out.append(hit)
    return out


def _under(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def imported_modules(flow_files: Iterable[Path], repo: Path) -> List[Path]:
    """tools/ modules the flow scripts import, transitively (bounded by a visited set)."""
    tools = (repo / "tools").resolve()
    shared = (repo / "playground" / "_shared").resolve()
    found: Set[Path] = set()
    for flow in flow_files:
        flow = Path(flow).resolve()
        flow_dir = flow.parent
        search = roots(repo, flow_dir)
        seen = {flow}
        queue = [flow]
        while queue:
            cur = queue.pop()
            try:
                tree = ast.parse(cur.read_text(encoding="utf-8"), filename=str(cur))
            except (SyntaxError, UnicodeDecodeError, OSError):
                # An unparseable module still counts as imported (it is hashed and
                # rule-9 checked elsewhere); its own imports cannot be followed.
                continue
            for target in _import_targets(cur, tree, search):
                if target in seen:
                    continue
                seen.add(target)
                if _under(target, tools):
                    found.add(target)
                    queue.append(target)
                elif _under(target, shared) or target.parent == flow_dir:
                    queue.append(target)
    return sorted(found)


def imported_hashes(flow_files: Iterable[Path], repo: Path) -> Dict[str, str]:
    """{repo-relative posix path: sha256} of the tools/ modules the flow scripts import.
    This is what a verdict records as `imported_sha256` (see integrity.py C5)."""
    out: Dict[str, str] = {}
    for path in imported_modules(flow_files, repo):
        h = hashlib.sha256(path.read_bytes()).hexdigest()
        out[path.relative_to(repo.resolve()).as_posix()] = h
    return out


def baseline_key(violation, repo: Path) -> str:
    """Stable baseline key: relpath::rule::line-snippet (no line numbers)."""
    rel = Path(violation.path).resolve().relative_to(repo.resolve()).as_posix()
    return f"{rel}::{violation.rule}::{violation.snippet}"


def read_baseline(path: Path) -> Counter:
    """Grandfathered rule-9 rows (multiset). Missing file = empty baseline."""
    if not path.is_file():
        return Counter()
    return Counter(line.strip() for line in path.read_text(encoding="utf-8").splitlines()
                   if line.strip() and not line.startswith("#"))
