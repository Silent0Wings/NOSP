"""Lint: every catalog idea is wired into the idea lineage graph (playground/PLAYGROUND_RULES.md rule 12).

Fails when doc/ideas/lineage.json, LINEAGE.md or lineage.puml are stale against doc/ideas/catalog.json, when a catalog
idea is missing from the graph, or when a parent link points to the same or a later idea.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GEN = REPO / "tools" / "docs" / "build_idea_lineage.py"


def _num(idea_id: str) -> int:
    return int(idea_id.split("_", 1)[0])


def test_lineage_files_are_up_to_date() -> None:
    proc = subprocess.run([sys.executable, "-B", str(GEN), "--check"], capture_output=True, text=True, cwd=REPO)
    assert proc.returncode == 0, (proc.stdout + proc.stderr).strip() + \
        " -- run tools/docs/build_idea_lineage.py and commit doc/ideas/lineage.* and LINEAGE.md"


def test_every_catalog_idea_is_a_node() -> None:
    cat = json.loads((REPO / "doc" / "ideas" / "catalog.json").read_text(encoding="utf-8"))
    graph = json.loads((REPO / "doc" / "ideas" / "lineage.json").read_text(encoding="utf-8"))
    nodes = {n["id"] for n in graph["nodes"]}
    missing = sorted(e["id"] for e in cat["ideas"] if e["id"] not in nodes)
    assert not missing, f"ideas missing from the lineage graph: {missing}"


def test_parents_are_earlier_ideas() -> None:
    graph = json.loads((REPO / "doc" / "ideas" / "lineage.json").read_text(encoding="utf-8"))
    bad = [(n["id"], p) for n in graph["nodes"] for p in n.get("parents", []) if _num(p) >= _num(n["id"])]
    bad += [(n["id"], n["parent"]) for n in graph["nodes"] if n["parent"] and n["parent"] not in n.get("parents", [n["parent"]])]
    assert not bad, f"parent links that point to the same or a later idea: {bad}"
