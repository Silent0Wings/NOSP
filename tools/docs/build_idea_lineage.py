#!/usr/bin/env python3
"""Build the idea lineage graph: which idea each NOSP idea grew from, and which earlier ideas it builds on.

    python tools/docs/build_idea_lineage.py          # writes doc/ideas/lineage.json and doc/ideas/LINEAGE.md
    python tools/docs/build_idea_lineage.py --check  # exits 1 when either file is stale

Source: doc/ideas/catalog.json (one_line, abstract, family) and each idea's full verdict
(playground/_output/<id>/full/verdict.json) for its status. STDLIB ONLY.

Rules (deterministic, so the graph can be rebuilt after every new idea):
- Node: one per catalog idea. Its summary is two sentences: the catalog's one-line description and the first sentence of
  its abstract (cut at 260 characters).
- Parents (owner 2026-11-15: an idea may have more than one): EVERY earlier idea named in its one-line description, in
  order (a merge such as 65's "merging ideas 14 and 57" has two). The first is `parent` (the main line). When the
  one-line description names none, the single parent is the first EARLIER idea (smaller number) named
  ("Idea 96's GPU gain ..."), else the first earlier idea named in its abstract, else the first earlier idea named in the
  opening 40 lines of its plan file (.ignore/implementation/<plan>) after a lineage word ("variant of", "extends",
  "iteration on", "follow-up of" ...), else none (a root of its family).
- builds_on: every other earlier idea named in the one-line description or the abstract (reuse, not lineage).
- children: the inverse of parent.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CATALOG = REPO / "doc" / "ideas" / "catalog.json"
OUT_JSON = REPO / "doc" / "ideas" / "lineage.json"
OUT_MD = REPO / "doc" / "ideas" / "LINEAGE.md"
MENTION = re.compile(r"\b(?:ideas?|winners?)\s+(\d{1,3})(?:(?:\s*,\s*|\s+and\s+|\s*-\s*|\s+to\s+)(\d{1,3}))*", re.I)
NUM = re.compile(r"\d{1,3}")


# Optional per-idea failure class (catalog field `fail_class`, failure-breakdown standard, 2026-11-20). Only failed
# statuses are counted; PASS, not-run and BLOCKED-before-any-run ideas are never classed.
FAIL_CLASSES = ("idea", "model", "implementation", "measurement", "gate_rule", "invalid")
FAILED_STATUSES = ("FAIL", "INCOMPLETE", "BLOCKED")


def number(idea_id: str) -> int:
    return int(idea_id.split("_", 1)[0])


def mentions(text: str) -> list[int]:
    """Idea numbers named in a text, in order of first appearance ('ideas 96 and 97', 'idea 79's', 'ideas 79-98')."""
    seen: list[int] = []
    for m in MENTION.finditer(text):
        span = m.group(0)
        nums = [int(x) for x in NUM.findall(span)]  # a range 'ideas 79-98' counts its two ends only (no expansion)
        for n in nums:
            if n not in seen:
                seen.append(n)
    return seen


def first_sentence(text: str, limit: int = 260) -> str:
    s = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text.strip(), maxsplit=1)[0]
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


LINEAGE_CUE = re.compile(r"(?:variant of|extends|extending|iteration on|iterated from|follow[- ]?up (?:to|of|on)|successor (?:to|of)|"
                         r"redo of|rebuilt from|copy of|based on)\s+(?:idea\s+)?(\d{1,3})", re.I)


def status(idea_id: str, gate_note: str = "") -> str:
    v = REPO / "playground" / "_output" / idea_id / "full" / "verdict.json"
    if not v.is_file():
        return "BLOCKED (before any run)" if "blocked" in gate_note.lower() and "before any run" in gate_note.lower() else "not run"
    try:
        d = json.loads(v.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "unreadable"
    verdict = str(d.get("verdict", "?"))
    text = (str(d.get("detail", "")) + " " + str(d.get("note", ""))).lower()
    if verdict == "PASS" and "unearned" in text:
        return "PASS (unearned)"
    if verdict == "INCOMPLETE":
        return "BLOCKED" if "blocked" in text else "INCOMPLETE"
    return verdict


def fail_class_problems(ideas: list[dict]) -> list[str]:
    """Errors in the optional `fail_class` field: a field that is present must hold one of FAIL_CLASSES (null included)."""
    out = []
    for e in ideas:
        if "fail_class" in e and e["fail_class"] not in FAIL_CLASSES:
            out.append(f"{e['id']}: fail_class {e['fail_class']!r} is not one of {', '.join(FAIL_CLASSES)}")
    return out


def fail_class_counts(nodes: list[dict]) -> dict:
    """Failed ideas by class; a failed idea with a missing or invalid class is unclassified."""
    by_class = {c: 0 for c in FAIL_CLASSES}
    failed = unclassified = 0
    for nd in nodes:
        if nd["status"] not in FAILED_STATUSES:
            continue
        failed += 1
        if nd.get("fail_class") in FAIL_CLASSES:
            by_class[nd["fail_class"]] += 1
        else:
            unclassified += 1
    return {"failed": failed, "by_class": by_class, "unclassified": unclassified}


def build() -> dict:
    cat = json.loads(CATALOG.read_text(encoding="utf-8"))
    ideas = sorted(cat["ideas"], key=lambda e: number(e["id"]))
    by_num = {number(e["id"]): e["id"] for e in ideas}
    nodes, edges = [], []
    for e in ideas:
        n = number(e["id"])
        line_refs = [m for m in mentions(e["one_line"]) if m < n and m in by_num]
        body_refs = [m for m in mentions(e["abstract"]) if m < n and m in by_num]
        plan_refs = []
        for plan in e.get("plans", [])[:1]:
            pf = REPO / ".ignore" / "implementation" / plan
            if pf.is_file():
                head = "\n".join(pf.read_text(encoding="utf-8", errors="replace").splitlines()[:40])
                # Only a mention after a lineage word counts here: plans name reused ideas (meshes, tiers) constantly.
                plan_refs = [int(x) for x in LINEAGE_CUE.findall(head) if int(x) < n and int(x) in by_num]
        parents = list(dict.fromkeys(line_refs)) or ([body_refs[0]] if body_refs else ([plan_refs[0]] if plan_refs else []))
        parent = parents[0] if parents else None
        parent_source = "one_line" if line_refs else ("abstract" if body_refs else ("plan" if plan_refs else "root"))
        builds_on = [m for m in dict.fromkeys(line_refs + body_refs) if m not in parents]
        summary = e["one_line"].strip()
        second = first_sentence(e["abstract"])
        if second and second.rstrip(".") not in summary:
            summary = summary.rstrip() + " " + second
        nodes.append({"id": e["id"], "number": n, "family": e["family"], "summary": summary,
                      "parent": by_num.get(parent) if parent is not None else None, "parent_source": parent_source,
                      "parents": [by_num[m] for m in parents],
                      "builds_on": [by_num[m] for m in builds_on], "status": status(e["id"], e.get("gate_note", "")),
                      "plans": e.get("plans", []), "backlog": e.get("backlog", [])})
        if "fail_class" in e:
            nodes[-1]["fail_class"] = e["fail_class"]
        for m in parents:
            edges.append({"from": by_num[m], "to": e["id"], "kind": "variant"})
        for m in builds_on:
            edges.append({"from": by_num[m], "to": e["id"], "kind": "builds_on"})
    children: dict[str, list[str]] = {nd["id"]: [] for nd in nodes}
    for nd in nodes:
        for par in nd["parents"]:
            children[par].append(nd["id"])
    for nd in nodes:
        nd["children"] = children[nd["id"]]
    roots = [nd["id"] for nd in nodes if nd["parent"] is None]
    out = {"schema": "nosp-idea-lineage/1",
            "source": "doc/ideas/catalog.json + playground/_output/<id>/full/verdict.json (tools/docs/build_idea_lineage.py)",
            "rules": {"parent": "the first of parents (the main line)",
                      "parents": "every earlier idea named in the one-line description, in order; if none, the first earlier idea named "
                                 "in the abstract, else after a lineage word in the plan file's opening 40 lines, else none (root)",
                      "builds_on": "every other earlier idea named in the one-line description or the abstract",
                      "summary": "the catalog's one-line description + the first sentence of the abstract"},
            "counts": {"ideas": len(nodes), "roots": len(roots), "variant_edges": sum(1 for x in edges if x["kind"] == "variant"),
                       "builds_on_edges": sum(1 for x in edges if x["kind"] == "builds_on")},
            "roots": roots, "nodes": nodes, "edges": edges}
    # The class counts appear only when some idea carries the field, so today's generated files do not change.
    if any("fail_class" in e for e in ideas):
        out["fail_class_counts"] = fail_class_counts(nodes)
    return out


STYLE = {"BLOCKED (before any run)": "blocked", "PASS": "pass", "PASS (unearned)": "unearned", "FAIL": "fail", "BLOCKED": "blocked", "INCOMPLETE": "blocked",
         "not run": "notrun", "ERROR": "fail", "unreadable": "notrun"}


def short(nd: dict) -> str:
    name = nd["id"].split("_", 1)[1].replace("_", " ")
    return f"{nd['number']} {name}"


def markdown(g: dict) -> str:
    nodes = {nd["id"]: nd for nd in g["nodes"]}
    out = ["# Idea lineage: how NOSP ideas are created and split into variants", "",
           "<!-- generated by tools/docs/build_idea_lineage.py from doc/ideas/catalog.json; do not edit by hand -->", "",
           "## The concept", "",
           "Every NOSP idea is a node. A new idea is either a **root** (a fresh question in its family) or a **variant** of one",
           "earlier idea: it keeps most of the parent's recipe and changes one thing (a harder test, a fix for why the parent",
           "failed, a different baseline, a new mesh set). One parent can split into several children, each trying a different",
           "change:", "",
           "```text", "[idea v] -> [idea v_1]   (variant: the same question, one thing changed)",
           "[idea v] -> [idea v_2]", "[idea v] -> [idea v_3]", "```", "",
           "An idea may have **several parents** (a merge of two lines names both in its one-line description). A variant edge",
           "records where an idea came from. A **builds-on** edge records reuse without lineage: the child reads an",
           "earlier idea's data, network or code (for example idea 121 takes idea 100's trained network).", "",
           "Each node holds a two-sentence summary (the catalog's one-line description plus the first sentence of its abstract),",
           "its family, its full-run status and its parent, children and builds-on lists.", "",
           "## How an idea splits (the life of a node)", "",
           "1. **Created**: a plan in `.ignore/implementation/plan_<feature>.md`, a backlog entry, a folder `playground/NN_name/`",
           "   and a catalog entry (abstract, family, one-line description).",
           "2. **Run**: quick run (wiring), then the full run against a gate declared before it ran.",
           "3. **Verdict**: PASS, FAIL or BLOCKED is final for that node; the node is never re-gated.",
           "4. **Split**: what the verdict taught becomes one or more child ideas, each a new node with a new number: a fix for the",
           "   cause of a FAIL (99 -> 122, 125), a harder confirmation of a PASS, or the same question on a new scope (95 -> 96 -> 98).", "",
           "## Files", "",
           "- `doc/ideas/lineage.json`: the structured graph (schema `nosp-idea-lineage/1`): `nodes` (id, number, family, summary,",
           "  parent, children, builds_on, status, plans, backlog), `edges` (from, to, kind = `variant` or `builds_on`), `roots`.",
           "- `doc/ideas/lineage.puml`: the same graph as PlantUML (render: `java -jar plantuml.jar -tsvg doc/ideas/lineage.puml`).",
           "- `tools/docs/build_idea_lineage.py`: rebuilds all three files from the catalog (`--check` reports stale files).", "",
           f"Counts: {g['counts']['ideas']} ideas, {g['counts']['roots']} roots, {g['counts']['variant_edges']} variant edges, "
           f"{g['counts']['builds_on_edges']} builds-on edges.", "",
           "Parent detection is a text rule (see the JSON's `rules`): it reads which earlier idea a description names first. A",
           "description that names a reused idea before its real parent gets the wrong parent; correct it in the catalog text.", "",
           "## Variant tree (parent -> child)", "",
           "Colours: green PASS, yellow PASS unearned, red FAIL, grey BLOCKED, white not run.", "", "```mermaid", "graph LR"]
    out += ["  classDef pass fill:#2e7d32,color:#fff", "  classDef unearned fill:#f9a825,color:#000",
            "  classDef fail fill:#c62828,color:#fff", "  classDef blocked fill:#757575,color:#fff",
            "  classDef notrun fill:#ffffff,color:#000,stroke:#999"]
    for nd in g["nodes"]:
        label = short(nd).replace('"', "'")
        out.append(f'  n{nd["number"]}["{label}"]:::{STYLE.get(nd["status"], "notrun")}')
    for e in g["edges"]:
        if e["kind"] == "variant":
            out.append(f'  n{nodes[e["from"]]["number"]} --> n{nodes[e["to"]]["number"]}')
    out += ["```", "", "## Nodes", "", "| idea | family | status | parents | children | summary |", "|---|---|---|---|---|---|"]
    for nd in g["nodes"]:
        par = ", ".join(str(nodes[x]["number"]) for x in nd["parents"]) or "root"
        kids = ", ".join(str(nodes[c]["number"]) for c in nd["children"]) or "-"
        summ = nd["summary"].replace("|", "/")
        out.append(f"| {short(nd)} | {nd['family']} | {nd['status']} | {par} | {kids} | {summ} |")
    fc = g.get("fail_class_counts")
    if fc:
        out += ["", "## Failures by class", "", "| class | failed ideas |", "|---|---:|"]
        out += [f"| {c} | {fc['by_class'][c]} |" for c in FAIL_CLASSES]
        out += [f"| unclassified | {fc['unclassified']} |", "",
                f"{fc['failed']} ideas are FAIL, INCOMPLETE or BLOCKED; the class is the catalog field `fail_class`."]
    return "\n".join(out) + "\n"


OUT_PUML = REPO / "doc" / "ideas" / "lineage.puml"
PUML_COLOUR = {"PASS": "#2E7D32", "PASS (unearned)": "#F9A825", "FAIL": "#C62828", "BLOCKED": "#9E9E9E",
               "BLOCKED (before any run)": "#9E9E9E", "INCOMPLETE": "#9E9E9E", "ERROR": "#C62828", "not run": "#FFFFFF",
               "unreadable": "#FFFFFF"}


def plantuml(g: dict) -> str:
    """PlantUML of the lineage: one rectangle per idea (number, short name, status), grouped by family; solid arrows are
    variant (parent -> child) edges, dotted arrows builds-on edges. Render: java -jar plantuml.jar -tsvg doc/ideas/lineage.puml"""
    nodes = {nd["id"]: nd for nd in g["nodes"]}
    out = ["@startuml idea_lineage", "' generated by tools/docs/build_idea_lineage.py from doc/ideas/catalog.json; do not edit",
           "left to right direction", "skinparam shadowing false", "skinparam defaultFontSize 11",
           "skinparam rectangle { RoundCorner 8 }", "skinparam ArrowColor #555555",
           "title NOSP idea lineage: variant edges (solid) and builds-on edges (dotted)",
           "legend right", "  <back:#2E7D32><color:white> PASS </color></back>  <back:#F9A825> PASS unearned </back>  "
           "<back:#C62828><color:white> FAIL </color></back>  <back:#9E9E9E> BLOCKED </back>  <back:#FFFFFF> not run </back>",
           "endlegend"]
    families: dict[str, list[dict]] = {}
    for nd in g["nodes"]:
        families.setdefault(nd["family"], []).append(nd)
    for fam, members in families.items():
        out.append(f'package "{fam}" {{')
        for nd in members:
            label = short(nd).replace('"', "'")
            out.append(f'  rectangle "{label}\\n<size:9>{nd["status"]}</size>" as n{nd["number"]} {PUML_COLOUR.get(nd["status"], "#FFFFFF")}')
        out.append("}")
    for e in g["edges"]:
        a, b = nodes[e["from"]]["number"], nodes[e["to"]]["number"]
        out.append(f"n{a} --> n{b}" if e["kind"] == "variant" else f"n{a} ..> n{b}")
    out.append("@enduml")
    return "\n".join(out) + "\n"


def main() -> int:
    problems = fail_class_problems(json.loads(CATALOG.read_text(encoding="utf-8"))["ideas"])
    if problems:
        for p in problems:
            print("build_idea_lineage: fail_class error: " + p)
        return 1
    g = build()
    js = json.dumps(g, indent=1, ensure_ascii=False) + "\n"
    md = markdown(g)
    puml = plantuml(g)
    if "--check" in sys.argv:
        stale = [p.name for p, t in ((OUT_JSON, js), (OUT_MD, md), (OUT_PUML, puml))
                 if not p.is_file() or p.read_text(encoding="utf-8") != t]
        print("build_idea_lineage: " + (f"stale: {', '.join(stale)}" if stale else "up to date"))
        return 1 if stale else 0
    OUT_JSON.write_text(js, encoding="utf-8")
    OUT_MD.write_text(md, encoding="utf-8")
    OUT_PUML.write_text(puml, encoding="utf-8")
    print(f"build_idea_lineage: {g['counts']['ideas']} ideas, {g['counts']['roots']} roots, "
          f"{g['counts']['variant_edges']} variant edges, {g['counts']['builds_on_edges']} builds-on edges")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
