# doc/workflow

This folder describes how an idea moves through this repository, from a proposal to a graduated winner, a rest or a drop, including the run queue and its guards.

## The files

| File | What it is |
|---|---|
| `workflow_graph.json` | The source. A typed property graph: 306 nodes (Actor, Activity, Decision, Artifact, Guard, Rule, Run) and 554 edges (next, produces, consumes, checks, blocks, decides, governed_by). Each node has an id, a name, a one-sentence description and a source (file, section or function). Activities and runs also name who does them, their inputs and outputs. Decision branches carry a condition. Loops are `next` edges marked `"loop": true`. |
| `WORKFLOW.md` | The readable document, written by hand from the graph. Eighteen parts: ten (overview, structure, data flow, control flow, one flow, guards and rules, roles, owner decisions, timeline, glossary), then 11 temperature and machine-state controls, 12 the audit flow, 13 CPU and GPU checks, 14 graduation, 15 the requirements checklist, 16 the working rules with the owner, 17 the rules of 2026-11-18 (evening) and 18 the rules and tools of 2026-11-19. Each has a Mermaid diagram and a table; the open points follow. |
| `README.md` | This file. |

The three views are three readings of the same graph:

- **Structure** (context): the `group` field of each activity, decision and run (G1 to G15), arranged top-down. Parts 15 and 16 are checklists and rules: their Rule nodes have no group.
- **Data flow** (SIPOC): the `produces`, `consumes` and `checks` edges to artifacts and guards.
- **Control flow**: the `next` edges (solid for the order, dotted for loops), the `decides` edges from actors, and the `blocks` edges from guards.

## The rule

`workflow_graph.json` is the source. Change the graph first, then change `WORKFLOW.md` to match. Do not let the Mermaid text drift from the graph.

Keep these properties when you edit the graph:

- Every `next` edge that is not marked `"loop": true` must keep the graph acyclic. Mark a retry or a re-audit as a loop instead of adding a cycle.
- A decision's outgoing `next` edges each carry a `condition`.
- Every `governed_by` edge points at a `Rule`; every `checks` and `blocks` edge starts at a `Guard`; every `produces` edge starts at an activity or run and points at an artifact.
- Every source is a real path or section. Where the files disagree or say nothing, record it in the open points of `WORKFLOW.md` rather than guessing.

## Check the graph

From the repository root:

```
python -c "import json; json.load(open('doc/workflow/workflow_graph.json', encoding='utf-8')); print('valid JSON')"
```

This checks the syntax only. For the referential and acyclicity checks, a short script is enough: load the graph, confirm that every edge end is a node id, confirm that the non-loop `next` edges have no cycle (depth-first search), and confirm the rules above. Run such checks in a scratch folder, not in this one.

## Regenerate the Mermaid text of one group

Each group (G1 to G15) can be printed as one Mermaid flowchart. This helper reads the graph and prints the nodes and the edges of one group. It does not write any file.

```python
import json, sys
# usage, from the repository root: python mermaid_from_graph.py G6
g = json.load(open("doc/workflow/workflow_graph.json", encoding="utf-8"))
group = sys.argv[1]
SHAPE = {"Activity": ('["', '"]'), "Run": ('[["', '"]]'), "Decision": ('{"', '"}'),
         "Artifact": ('[("', '")]'), "Guard": ('>"', '"]'), "Rule": ('(["', '"])'), "Actor": ('("', '")')}
ARROW = {"next": "-->", "produces": "-->", "consumes": "-->", "checks": "-.->", "blocks": "==>",
         "decides": "-.->", "governed_by": "-.->"}
def text(s):
    return s.replace('"', "'")
members = {n["id"] for n in g["nodes"] if n.get("group") == group}
print("flowchart LR")
for n in g["nodes"]:
    if n["id"] in members:
        o, c = SHAPE[n["type"]]
        print(f'  {n["id"]}{o}{text(n["name"])}{c}')
for e in g["edges"]:
    if e["from"] in members and e["to"] in members:
        label = text(e.get("condition") or e.get("label") or "")
        arrow = "-.->" if e.get("loop") else ARROW[e["kind"]]
        print(f'  {e["from"]} {arrow}|"{label}"| {e["to"]}' if label else f'  {e["from"]} {arrow} {e["to"]}')
```

Paste the output into the matching diagram of `WORKFLOW.md`, or write a new one. Each diagram should stay at about 25 nodes; split a group that grows past that. Check the result by eye: quote every label that contains parentheses, commas or other special characters, and keep the shape codes of the table above.

For a whole-graph view, run the helper once per group, or add the groups' diagrams together into one `flowchart TD` by hand. The helper prints only edges whose two ends are in the same group, so cross-group edges need to be added by hand.

## Scope of this folder

- The graph describes this repository's files as read on 2026-11-19 (`as_of` in the graph). It is documentation: nothing in the repository reads these files, and nothing runs them.
- `WORKFLOW.md` quotes sources by path. A source that moves or is renamed needs its node updated.
- The owner's decisions and the rules change over time. When a rule changes, update the rule node, the activities it governs and the open points.

## The handbook chapters

`WORKFLOW.md` is the overview (parts 1 to 18). The chapters below go into full detail, one topic each. Every chapter
has the same ten sections: purpose, diagrams, step by step, reference tables, what passes and what fails, rules with
their source and enforcement, worked examples from the repository, a checklist, common mistakes, open points.

| # | Chapter | Topic |
|---|---|---|
| 01 | [`chapters/01_todo_file.md`](chapters/01_todo_file.md) | The todo file: entry anatomy, markers, life cycle, lints |
| 02 | [`chapters/02_queue_file.md`](chapters/02_queue_file.md) | The queue file and the run queue's input files: sections, marks, flags |
| 03 | [`chapters/03_how_a_run_works.md`](chapters/03_how_a_run_works.md) | One run from the queue to the verdict files: boxes, logs, exit codes |
| 04 | [`chapters/04_run_kinds_timing_and_idle_rules.md`](chapters/04_run_kinds_timing_and_idle_rules.md) | Quick, full and timed runs; thermal, quiet and idle-time rules |
| 05 | [`chapters/05_what_passes_and_what_fails.md`](chapters/05_what_passes_and_what_fails.md) | Gates, verdicts, integrity, clean and unearned passes, what follows each outcome |
| 06 | [`chapters/06_tests_and_guards.md`](chapters/06_tests_and_guards.md) | Every test and guard: what it checks, when it fires, how to fix a failure |
| 07 | [`chapters/07_worker_orchestration.md`](chapters/07_worker_orchestration.md) | Workers (sub-agents): briefs, isolation, what they may run, the hand-back |
| 08 | [`chapters/08_artifact_pages.md`](chapters/08_artifact_pages.md) | The interactive artifact pages: layout, design rules, checking, publishing |
| 09 | [`chapters/09_records_docs_and_commits.md`](chapters/09_records_docs_and_commits.md) | Records, documents, the idea graph and commit rules |
| 10 | [`chapters/10_rules_register_and_conversation.md`](chapters/10_rules_register_and_conversation.md) | The register of standing rules and how the owner and the assistant work together |

Status 2026-11-18: written by workers from the repository's files; the main session's review (facts spot-checked,
diagrams rendered, corrections applied) is still open. Each chapter ends with its own open points.

Status 2026-11-19: the graph has 306 nodes and 554 edges and `WORKFLOW.md` has 18 parts (part 18 is new). The chapter review of 2026-11-19 (ten workers, see `WORKFLOW.md` part 17, item 15) is in `.ignore/audit/`. Today's changes are dated paragraphs in chapters 02, 04, 05 and 09 (06 already had its run-limit and commit-check paragraph). Diagrams were read for syntax, not rendered.
