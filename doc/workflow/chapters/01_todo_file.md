# Chapter 1. The todo file (`.ignore/todo/todo.md`)

Status of this chapter: written 2026-11-18 from the repository state of that day, and checked line by line against the repository on 2026-11-19. Counts and line numbers are those of 2026-11-19 unless a line says otherwise. Every statement cites the file it came from. Counts were taken by reading or grepping the files; the lints' pure functions were evaluated with one `python` call each (see sections 4.6 and 4.7), no lint was run as a test. Where a rule exists only on paper, or two sources disagree, it is listed in section 10 (Open points).

Companion chapters: `doc/workflow/chapters/02_queue_file.md` (the queue, `.ignore/todo/queue.md`), `doc/workflow/WORKFLOW.md` (the overview).

---

## 1. Purpose

The todo file is the single master list of everything the project intends to do: research ideas and their runs, builds, owner rules, audit findings, documentation fixes and closed history. Every task is one entry in it, written before the work starts, reserved while the work is open, and ticked (or closed with a reason) when it ends. Its result lines are the written record of each measured verdict, and the catalog of research ideas points into it through a `backlog` field. Four lints in `tests/lint/` keep its ticks, its mirrors and the queue's references consistent. This chapter describes the file, the anatomy of an entry, every marker and tag in use with its count, the life of an entry, the tools that write into it, the lints, and the rules that govern it.

---

## 2. The map

### 2.1 Which files make up the todo system

```mermaid
flowchart LR
    TODO["todo.md: master tracker, 5076 lines"]
    DOM["todo_*.md domain files: camera rig, spatial splitting, models ML, raylib, benchmarking, visual confirmation"]
    AMB["todo/ambiguity/ambiguity_*.md: six decision notes"]
    AG["agents todo.md: agent backlog, 198 lines"]
    Q["queue.md: ordered queue, same ids"]
    CAT["doc/ideas/catalog.json: backlog field per idea"]
    OD["owner_decisions.md: numbered owner items"]
    REC["tools/runq/record_verdict.py: writes result lines"]
    LANES["tools/runq/lanes.py: runs ideas, calls the recorder"]
    SWEEP["audit/todo_sweep_2026-11-17.tsv: 300 rows, one class each"]
    GATED["audit/owner_gated_groups_2026-11-18.md: 121 owner rows in 11 topics"]
    L1["tests/lint/test_todo_tick_consistency.py"]
    L2["tests/lint/test_queue_todo_ids.py"]
    L3["tests/lint/test_todo_mirror_consistency.py"]
    L4["tests/lint/test_todo_done_when_consistency.py"]
    DOCS["tools/docs/build_ideas_docs.py: idea cards"]
    TODO --- DOM
    TODO --- AG
    TODO --- AMB
    TODO --> Q
    CAT -->|backlog ids| TODO
    REC -->|RESULT line| TODO
    REC -->|owner item| OD
    REC -->|gate_note| CAT
    LANES --> REC
    SWEEP -->|class owner| GATED
    L1 --> TODO
    L2 --> Q
    L2 --> TODO
    L3 --> TODO
    L4 --> TODO
    CAT --> DOCS
```

| File | What it is | Source |
|---|---|---|
| `.ignore/todo/todo.md` | The master tracker. Header, legend, index, priority section, dependency graph, phases, per-idea entries, findings sections. 5076 lines. | `.ignore/todo/todo.md` lines 1-22 |
| `.ignore/todo/todo_camera_rig.md`, `todo_spatial_splitting.md`, `todo_models_ml.md`, `todo_raylib_integration.md`, `todo_benchmarking.md`, `todo_visual_confirmation.md` | Domain (sub-category) files. Each entry is meant to be mirrored in `todo.md`. | Index: `.ignore/todo/todo.md` lines 14-20 |
| `.ignore/todo/ambiguity/ambiguity_*.md` (six files: `ambiguity_hierarchical_recursion.md`, `ambiguity_interactive_demos.md`, `ambiguity_model1_architecture.md`, `ambiguity_model2_lut_generalization.md`, `ambiguity_oriented_split_strategy.md`, `ambiguity_user_task.md`) | Decision notes for open design questions. The index links `ambiguity_user_task.md` as "Architectural Ambiguities & Design Decisions". | index line 14 (`.ignore/todo/todo.md`), folder listing |
| `.agents/todo.md` | The agent backlog: operating directives plus its own checkbox list (59 open, 47 done by count). Named by the execute, loop, parallel and audit prompts as a place to reserve and tick entries. It is not a `todo*.md` file in `.ignore/todo/`, so the tick lint does not read it (see 4.6). | `.agents/todo.md` (198 lines); `.agents/execute_prompt.md` lines 120, 131 |
| `.ignore/todo/queue.md` | The ordered queue: what runs, what waits, what is done. Lines that point to a task carry `(todo: <id>)`. | `.ignore/todo/queue.md` lines 1-12; chapter 02 |
| `.ignore/todo/queue_task.md`, `goal_execution_tracker.md`, `queue.md` history | Older queue and tracker files. `queue_task.md` is "a past queue, kept as history" (queue.md line 4). | `.ignore/todo/queue.md` line 4 |
| `doc/ideas/catalog.json` | One object per research idea (161 ideas; the 7 families are kept apart under `families`). Each has a `backlog` array of todo ids (every idea has at least one; 168 links in total, 147 distinct ids). | `doc/ideas/catalog.json`; `tools/docs/build_ideas_docs.py` line 177 |

The header of `todo.md` (line 5) states the two standing rules that connect the files: the winning ideas are frozen, and every task here is also one line in `queue.md` by the same id.

### 2.2 Entry life cycle (state diagram)

```mermaid
stateDiagram-v2
    [*] --> Proposed: owner asks in chat, audit finds, sweep adds
    Proposed --> Open: entry written, checkbox empty, provenance in parentheses
    Open --> Reserved: tag after checkbox before first edit
    Reserved --> Built: code or plan written, NOT RUN noted
    Built --> Queued: queue.md line with todo id
    Queued --> Running: lanes.py box starts run
    Running --> Recorded: record_verdict adds RESULT line
    Running --> Stopped: queue marker stopped
    Stopped --> Queued: fixed and re-queued
    Recorded --> Audited: 🔎 AUDIT line or sweep note
    Audited --> Ticked: checkbox x with DONE or completed-by note
    Recorded --> Ticked: PASS, FAIL, INCOMPLETE closed with reason
    Open --> OwnerGated: needs owner choice, multiple choice pending
    OwnerGated --> Open: owner answers
    Open --> Ambiguous: marked ambigious and need revision
    Ambiguous --> Open: owner decision recorded
    Open --> Closed: closed, dropped, superseded or no longer valid
    Ticked --> Reopened: REOPENED date note, checkbox back to empty
    Reopened --> Open
    Ticked --> [*]
    Closed --> [*]
```

The states are not named in the file. They are the states the files show: the reservation tag (execute, loop, parallel and audit prompts), the queue markers (`queue.md` status line), the sweep classes (`todo_sweep_2026-11-17.tsv`, owner_decisions item 118) and the record targets (`record_verdict.py` docstring). Section 3 gives the steps.

### 2.3 Who writes what, and when (sequence)

```mermaid
sequenceDiagram
    participant O as Owner in chat
    participant M as Main session
    participant T as todo.md and domain file
    participant Q as queue.md
    participant L as lanes.py
    participant R as record_verdict.py
    participant D as owner_decisions.md
    participant C as catalog.json
    O->>M: request or decision
    M->>T: write entry with provenance, reserve it
    M->>Q: write queue line with same id
    M->>L: queue the idea (run file)
    L->>L: build, pins, tests, untimed stages, timed run
    L->>R: after a full run, dry-run draft
    M->>R: apply (no dry run), main session only
    R->>D: next numbered item
    R->>C: gate_note appended
    R->>T: RESULT line on the run or backlog entry
    M->>T: tick, close or note audit
    M->>Q: move queue line to done
```

Only the main session writes the tracker. The parallel prompt states this as "Single writer for the tracker" (`.agents/parallel_prompt.md` lines 324-327).

### 2.4 The lints that read the tracker

```mermaid
flowchart TD
    E["Edit to todo.md or queue.md"] --> A["test_todo_tick_consistency: parent x with open child"]
    E --> B["test_todo_mirror_consistency: same entry, same tick in every file"]
    E --> C["test_todo_done_when_consistency: x entry whose Done when or Result says UNMET"]
    E --> D["test_queue_todo_ids: every (todo: id) in queue has an entry"]
    E --> F["critical-path --check: generated block matches Depends on and Blocks"]
    A --> G{"new violation?"}
    B --> G
    C --> G
    D --> G
    G -->|yes| H["fail: fix the entry, do not baseline"]
    G -->|no| I{"baseline row now clean?"}
    I -->|yes| J["fail: remove the row, baseline may only shrink"]
    I -->|no| K["pass"]
```

CTest registration: `CMakeLists.txt` lines 2397 (`todo_tick_consistency_lint`), 2414 (`todo_mirror_consistency_lint`), 2423 (`todo_done_when_consistency_lint`), 2460 (`todo_critical_path_drift_lint`, only when `node` is found), 2611 (`queue_todo_ids_lint`, runs `test_queue_todo_ids.py`).

---

## 3. Step by step

Each step names who does it, the exact file or command, what goes in, what comes out, what the files say about time, and what can go wrong.

### Step 1. Receive the request and decide where the entry goes

- **Who:** main session.
- **Input:** an owner message in chat, a finding from an audit, or a sweep row.
- **Do:** find the right place in `todo.md`. Entries sit in section order: "Highest Priority" (line 24), "Findings ... 2026-10-16" (647), "Blocker: fake data" (847), "Per-idea entries" (943), "Master Feature Roadmap" phases (1119 onward), and the dated "Findings from ..." sections (2751 onward). New work goes to the top section with a `🔥 **HIGH PRIORITY**` marker when the owner asked for it first, otherwise to the matching dated section.
- **Check first:** does an entry for this id already exist? Search the file for `**id**` and for the id in backticks. Ids are kebab-case words (`table-vs-live-occlusion`).
- **Output:** a new or edited entry (step 2).
- **Source of the rule:** `.agents/execute_prompt.md` line 131 ("read the entry ... and reserve the entry you take") and `.agents/parallel_prompt.md` line 384.

### Step 2. Write the entry (anatomy in section 4.2)

- Write the checkbox `- [ ]` at column 0 for a top-level entry, two spaces for a child.
- Add the markers that apply (section 4.3): `🆕` for a new entry, `🔥 **HIGH PRIORITY**` for owner-prioritised work.
- Write the bold id `**id**` (top-level) or a backtick id (children, and some top-level entries such as `new-148-tiled-lights-binned`; see section 4.2 and the Worked example E1).
- Write the provenance in parentheses directly after the id: who asked, when, and which owner items. Patterns in use: `(owner, 2026-11-17, owner items 88-89; ...)`, `(owner round 22)`, `(found by the 2026-11-09 sweep ...)`, `(from idea 124's audit, owner_decisions item 121; CONFIRMED by the owner 2026-11-18 ...)`. The string `(owner` occurs on 324 lines of `todo.md` (2026-11-19).
- Write the body: what to build or run, the idea number, the plan path (`plan_*.md`), the playground folder (`**Playground:** \`playground/NN_name/\``), and what is done when.
- For a run, write the child line with the `run-` id (Step 6).
- Add `Depends on:` where the work waits for another entry (162 lines use the phrase).

### Step 3. Reserve the entry before any work

- **Who:** the agent or session that takes the entry.
- **Exactly how:** insert `[currently being worked on , avoid edits ] ` right after the checkbox, in the domain file AND in `todo.md`:
  `- [ ] [currently being worked on , avoid edits ] **<feature-id>**: ...`
- **Sources:** `.agents/execute_prompt.md` lines 59-61; `.agents/loop_prompt.md` lines 34-37 and 51; `.agents/parallel_prompt.md` lines 164-170 (concurrency guard: other agents skip a reserved entry); `.agents/audit_prompt.md` lines 70-71; owner memory note `mark-todo-in-progress`.
- **Remove it** when the work stops, in the same edit that ticks or hands back the entry (`.agents/execute_prompt.md` line 104, `.agents/audit_prompt.md` line 404).
- **Count in the file right now:** 4 lines contain the phrase (2026-11-19). Two are real reservations (lines 238 and 266, see Worked example E8). The other two mention the tag inside a rule text (line 136) or a finished rule-fix note (line 485). Section 10 explains.

### Step 4. Plan and register the idea (only for an idea)

- **Plan:** `.ignore/implementation/plan_<name>.md`, with the gate declared before any result (`playground/PLAYGROUND_RULES.md` section 4, "Every idea declares its gate before it has results").
- **Folder:** `playground/NN_<name>/`, one folder per idea (`playground/PLAYGROUND_RULES.md` section 1). A variant gets its own folder (section 13).
- **Catalog:** an entry in `doc/ideas/catalog.json` with `"plans"` and `"backlog": ["<todo id>"]`. `tools/docs/build_ideas_docs.py` line 177 prints the backlog ids on the idea card: `- **Backlog:** \`<id>\` in \`.ignore/todo/todo.md\``.
- **Lineage:** a variant names its parent in its one-line description (`playground/PLAYGROUND_RULES.md` section 12).

### Step 5. Mirror the entry

- An entry in a domain file (`todo_*.md`) is mirrored in `todo.md` under the same key. The mirror lint (`test_todo_mirror_consistency.py`) requires the same tick state in every copy.
- Parents and sub-tasks must agree (step 9).

### Step 6. Queue it

- Add a line to `queue.md` with the todo id in parentheses, in execution order: `(todo: <id>)`. Placeholder `(todo: pending)` is allowed only until the next queue pause (the status paragraph at the top of `queue.md`).
- Owner rule (memory `todo-and-queue-files`): add the todo entry first, then the queue line with the same id. Tests: `test_queue_todo_ids.py`.
- The run queue that starts the timed runs (`tools/runq/lanes.py`) reads its own input: one idea folder per line, `#` for comments, flags such as `--no-quick` (lanes.py lines 1-40 and 95-120). No code in `tools/` or `scripts/` reads `queue.md` (checked by search, section 10).

### Step 7. Run, then record

- **Who runs:** `tools/runq/lanes.py` (lane A runs the timed flow through `playground\run_measured.bat`; lane B does builds, pins, tests and untimed stages on the CPU). The full recipe is in chapter 02 and `tools/runq/lanes.py` lines 1-40.
- **After a full run:** lanes.py calls `tools/runq/record_verdict.py <idea> --dry-run` and writes the draft to `tools/runq/state/records/<idea>.txt` (lanes.py `record()`, lines 783-797). The main session then applies it without `--dry-run`.
- **What the recorder writes (six targets):** section 4.4.
- **Time:** not stated in the files for the recorder itself. The full runs take between minutes and hours (for example "the full run (1-2 h)" in the entry for `shadow-caster-table-frustum`, todo.md line 32).

### Step 8. Apply the record and audit it

- Apply: `python tools/runq/record_verdict.py <idea>` (no dry run). Idempotent: each target is checked first (`record_verdict.py` docstring).
- Audit: the failure audit (`tools/runq/failure_audit.py`) runs after a full run and after a quick run that blocks the idea (`.ignore/implementation/failure_audit_flow.md` line 19). When the audit pauses the queue, `tools/runq/state/AUDIT_PENDING.json` is written (`.ignore/context/goal_2026-11-17.md` line 16).
- The audit result is written as a `🔎 **AUDIT <date>:**` sub-line under the entry (13 such lines in `todo.md`) and as the next owner item with the cause and the decision.

### Step 9. Tick, close or hand back

- **Tick a done entry:** `- [x]`, with the completion note. Two forms are in use: `DONE <date>: ...` (406 lines carry `DONE` followed by a year) and `[completed by [<session id>]]` (73 lines contain `completed by [`).
- **Close without a result:** `CLOSED <date>` or `SWEEP 2026-11-17: CLOSED, no longer valid (...)` (39 entries closed by the sweep, owner_decisions item 118).
- **Parent rule:** a parent may not be `[x]` while it has an open child (`.agents/parallel_prompt.md` lines 324-328; lint 4.6.1).
- **Dependency graph:** closing or reopening entries changes the generated critical path. Run `node .ignore/scripts/critical-path.mjs emit`, paste the output between the markers `<!-- critical-path:begin -->` (todo.md line 810) and `<!-- critical-path:end -->` (line 833), then `--check` (CTest `todo_critical_path_drift_lint`). Source: `.agents/parallel_prompt.md` lines 329-332.
- **Queue line:** move it to the done section of `queue.md` with the one-line verdict. Update both at each queue pause, never during a timed run (section 6, rule R-17).
- **Validate:** `node .ignore/scripts/validate-tracker.mjs` "run after EVERY tracker edit" (header of that file). It runs the orphan-reference check, the orphan-plan check and a stats snapshot. Not run by this chapter.

### Step 10. Reopen when needed

- Write `REOPENED <date>` in the entry text and set the box back to `- [ ]`. 11 lines of `todo.md` carry `REOPENED` (2026-11-19; none in `.agents/todo.md`).

---

## 4. Reference tables

### 4.1 The sections of `todo.md`

| Lines (at 2026-11-19) | Section heading | What it holds |
|---|---|---|
| 1-10 | title, design intent, repo rule, queue rule | Header: the design-intent and traceability links, the frozen-winners rule (line 5), the queue rule (line 7) |
| 12-22 | `## Sub-Category Index` | Links to the six domain files and the ambiguity folder, with a one-line topic each |
| 24-646 | `## 🔴 Highest Priority (added 2026-10-16, owner halt) — start here` | The newest owner-prioritised work, newest first. Each entry is `- [ ] 🆕` or `- [x] 🔥 **HIGH PRIORITY**` and most carry a `**Playground:**` line |
| 647-729 | `### Findings, bugs and open questions from 2026-10-16` | Open findings from one audit |
| 730-746 | `## How to Read This Tracker` | The legend (table in 4.3) and the granularity and modularity rules |
| 747-846 | `## Dependency Graph & Critical Path` | Prose critical path (superseded note at line 801), generated block between markers at 810 and 833, `Milestone Exit Gates` (835) |
| 847-942 | `## 🚨 BLOCKER: Fake data in playground flows (2026-10-09)` | Blocker list, plus the rule that fake-data verdicts are void (`PLAYGROUND_RULES.md` section 9) |
| 943-1118 | `### Per-idea entries (one per playground idea)` | One entry per idea, with `Fix:` and state sub-lists (for example `fake-data-idea-02`) |
| 1119-2362 | `## Master Feature Roadmap` with Phase 0 (1121), Phase 1 (1347), Phase 1B (1868), Phase 2 (1943), Phase 3 (2199) | The original roadmap of 2026-10 (large, mostly done) |
| 2363-2750 | Phase 4 (2363), Phase 5 (2448), Phase 6 tracker hygiene (2635) | Benchmarks, research extensions, documentation hygiene |
| 2751-4685 | Dated findings sections: mesh-asset pipeline (2751), test-local-BVH (2869), view-depth criterion closure (2974), `## Real-Data Pipeline Runners & Architectural Remediation` (3063) with sub-parts A to L2 (3101 to 4685) | Audit remediations and their follow-ups; `Heightened Test Protocol` (3085) |
| 4686-4731 | Session notes 2026-10-14 (4686) and session pause 2026-10-15 (4724) | Pause notes and open questions for the owner |
| 4741-4876 | Parts M to R (2026-10-17 to 2026-11-02) | Path-specialised partitions, scheduler, directional buckets, k-means gate, onion solver, per-instance bucket |
| 4877-5009 | Part S, a series of 32 ideas (38 to 55) | Series entry with sub-tasks |
| 5010-end | `### Second-machine session findings (2026-10-11)` | Late findings |

(Section boundaries come from the `^#` heading list of the file. The line numbers are those of 2026-11-19 and move with every edit.)

### 4.2 Anatomy of one entry

Worked example: section 7, E3 (top-level) and E5 (child). The fields, in the order they appear:

| # | Part | Form | Required? | Meaning | Source |
|---|---|---|---|---|---|
| 1 | Indent | 0 spaces for a top-level entry, 2 spaces per level below it | yes | Nesting. Children sit under the nearest less-indented checkbox | `tests/lint/test_todo_tick_consistency.py` (sub-task = indented checkbox up to the next top-level checkbox or heading) |
| 2 | Checkbox | `- [ ]` open, `- [x]` done | yes | The state. No other checkbox states occur in `todo.md` (`[~]`, `[-]`, `[X]` have zero occurrences) | count, section 4.5 |
| 3 | Reservation tag | `[currently being worked on , avoid edits ] ` right after the checkbox | while work is open | Concurrency guard | section 3 step 3 |
| 4 | Priority | `🔥 **HIGH PRIORITY**` | optional | Owner-prioritised; 177 lines carry 🔥 | legend and usage |
| 5 | New marker | `🆕` | optional | Used for new entries (367 lines). Legend meaning is stale (section 10) | `.ignore/todo/todo.md` line 735 (legend) |
| 6 | Id | `**id**` (bold, top-level) or `` `id` `` (backtick, children, some top-level) | yes | The key. Used by the catalog `backlog`, the queue `(todo: id)`, the lints | `tests/lint/test_todo_tick_consistency.py` PARENT regex needs `**name**`; `test_queue_todo_ids.py` accepts both |
| 7 | Colon | `**id**:` or `**id** (` | yes | Separator | usage |
| 8 | Provenance | parenthesis right after the id: who, when, owner items, idea number, plan | strongly recommended | Why the work exists and who asked | usage, 200 `(owner` lines |
| 9 | Body | free text: what to build or run, measured gate, the idea number, the plan | yes | The work | legend (Granularity rule) |
| 10 | Plan link | `` `plan_<name>.md` `` (sometimes with path `.ignore/implementation/`) | for ideas | Plan file | `PLAYGROUND_RULES.md` section 4; `plan_path()` in `tools/runq/record_verdict.py` reads it |
| 11 | Playground | `**Playground:** \`playground/NN_name/\`` | for ideas | The folder the work happens in | `.agents/AGENTS.md` line 210; `PLAYGROUND_RULES.md` section 7; 68 lines |
| 12 | Depends on | `**Depends on:**` or `Depends on:` | when waiting | Hard prerequisite | legend (line 736); 162 lines |
| 13 | Spec | `**Spec**` | optional | Design document | legend (line 737); 1 line |
| 14 | Done when | `**Done when:**` (sub-entries) or `Done when` in the body | strongly recommended | Measurable exit criterion. The checkbox may be ticked only when it holds | legend (line 738); 269 lines; lint 4.7 |
| 15 | Status line | `Status: built ..., never run` or `Built <date>, NOT RUN` | optional | State of the code and the run | usage (`BUILT` 26 lines, `NOT RUN` 25 lines) |
| 16 | Result | `RESULT <date>: **<label>** (hardware record <VALID/INVALID>): <numbers>; owner_decisions item <n>.` | after a run | Written by `record_verdict.py` (4.4) | `record_verdict.py` `todo_tick` |
| 17 | Done note | `DONE <date>: ...` or `[completed by [<session id>]]` | when ticked | Completion | counts in 4.5 |
| 18 | Audit line | `🔎 **AUDIT <date>:** ...` sub-line | after an audit | The audit's verdict | 13 lines |
| 19 | Side benefit | `⭐ **SIDE BENEFIT:** ... (details: .ignore/implementation/secondary_benefits_findings.md)` | when a measured gain exists outside the target | Visibility of gains | memory `mark-side-benefits`; 14 lines |
| 20 | Sub-entries | indented checkboxes with a backtick id, each with `Parallel Rating`, `Exclusive File Ownership`, `Done when` | for multi-step work | Steps. Each step has its own box | example E5 |
| 21 | Parallel rating | `**Parallel Rating:** P0 (Isolated)`, `P1 (Interface Frozen)`, `P2 (Sequential)` | sub-entries of planned work | Parallel grading | `.agents/grade_prompt.md` lines 44-48; 5 lines in `todo.md` |
| 22 | Ambiguity tag | `[ambigious] [need revision]` (misspelling kept on purpose; `parallel_prompt.md` line 314 uses the same spelling) | when a decision is open | Entry cannot be worked until the owner decides | 28 and 29 lines |

Sub-entries also appear as bullets with bold ids, e.g. `  - **Owner decisions 2026-10-15 (recorded):** ...` (line 873 area) and `  - **Evidence ...:**` bullets. These have no checkbox and are not checked by any lint.

### 4.3 Every marker and tag in use, with its count

Counts are lines of `todo.md` containing the string at 2026-11-19, taken by `grep -c`. A line can carry more than one marker.

| Marker or tag | Meaning | Lines | Where it is defined or used |
|---|---|---|---|
| `- [ ]` (top-level) | open top-level entry | 73 | legend line 735 |
| `- [x]` (top-level) | done top-level entry | 558 | legend line 735 |
| `- [ ]` (indented, any level) | open child | 96 (169 counting top-level) | lint 4.7 |
| `- [x]` (indented, any level) | done child | 1519 (2077 counting top-level) | |
| list lines with an open box and a bold name | a count of open bold entries | 128 | `grep -c '- \[ \] .*\*\*.*\*\*'` |
| `[currently being worked on , avoid edits ]` | reservation | 4 (2 real, see E8) | `.agents/execute_prompt.md` 61; `loop_prompt.md` 36; `parallel_prompt.md` 168; `audit_prompt.md` 70 |
| `task occupied by` | an older reservation wording | 1 (in a rule note, line 136) | line 136 only; no match in `.agents/` |
| `🆕` | new entry | 367 | legend 735 says it means "added in the 2026-10-01 expansion", stale (section 10) |
| `🔥` / `🔥 **HIGH PRIORITY**` | owner-prioritised work | 177 (171 with `**HIGH PRIORITY**`) | usage; the "Highest Priority" heading is at line 24 |
| `🔴` | section heading "Highest Priority" | (heading at line 24) | line 24 |
| `[ambigious] [need revision]` | decision open, rework needed | 28 (`[ambigious]`), 29 (`[need revision]`) | `.agents/parallel_prompt.md` line 314; see E7 |
| `ambiguity` folder entries | open design question notes | 6 files in `.ignore/todo/ambiguity/` | index line 14 |
| `⭐ **SIDE BENEFIT:**` | a measured gain outside the target | 14 | memory `mark-side-benefits`; `.ignore/implementation/secondary_benefits_findings.md` |
| `RESULT <YYYY-MM-DD>:` | verdict line written by the recorder | 112 (`RESULT:` in another form: 4) | `record_verdict.py` `todo_tick()` |
| `RESULT` (any use of the word) | | 126 | |
| `DONE <YYYY-MM-DD>` | completion note | 406 (`DONE` in any use: 526) | usage |
| `CLOSED <YYYY-MM-DD>` | closed with a note | 177 (`CLOSED` in any use: 223) | usage |
| `[completed by [<session id>]]` | completion note from a session | 73 (lines containing `completed by [`) | `.agents/execute_prompt.md` line 104; `loop_prompt.md` line 75 |
| `SWEEP 2026-11-17` | a note written by the sweep | 67 (65 on `[x]` lines) | owner_decisions item 118 |
| `no longer valid` | sweep class `invalid` wording | 39 | item 118 |
| `superseded` | closed in favour of another idea | 34 | usage |
| `DROP` | audit decision: drop the idea | 28 | owner_decisions items 117 and others |
| `REITERATE` | audit decision: a new variant | 5 | owner_decisions audit records, items 76 to 130 (for example item 84) |
| `INCOMPLETE` | verdict word | 65 | `PLAYGROUND_RULES.md` section 2 (exit 3) |
| `FAIL <n>` / `PASS <n>` | verdict words with counts | 83 / 66 | `record_verdict.py` `label` |
| `NOT RUN` | built, never run | 25 | usage |
| `BUILT` (uppercase, with date) | built, not run or run | 26 | usage |
| `Built <date>` (any case) | built | 32 | usage |
| `CONFIRMED` | owner confirmed a gate or a request | 12 | usage |
| `GATE CONFIRMED` | the gate is fixed and the owner agreed | 2 | line 34 and one other entry |
| `OWNER DECIDED` | owner decision note | 299 (in long notes) | usage |
| `PUT TO REST` | the owner put an idea to rest | 4 | owner decision wording in the entry |
| `REOPENED` | reopened entry | 11 | usage |
| `🔎 **AUDIT` | audit sub-line | 13 | usage |
| `**Playground:**` | folder link | 68 | `PLAYGROUND_RULES.md` section 7 |
| `**Spec**` | design doc link | 1 | legend |
| `**Depends on:**` / `Depends on` | prerequisite | 162 | legend 666 |
| `Done when` | exit criterion | 269 | legend 669 |
| `Parallel Rating` | parallel grade | 5 | `.agents/grade_prompt.md` |
| `Exclusive File Ownership` | worker file list | 0 | `.agents/grade_prompt.md` triage schema; not used in `todo.md` |
| `Targeted Goals` | goals list | 72 | `.agents/grade_prompt.md` triage schema |
| `Behaviors to Implement` | behaviour list | 13 | `.agents/grade_prompt.md` triage schema |
| `Sub-Tasks` | sub-tasks heading | 227 | `.agents/grade_prompt.md` triage schema |
| `owner_decisions item <n>` | reference to a numbered owner item | 65 | `record_verdict.py`; manual |
| `owner item <n>` | reference (manual wording) | 3 | |
| `(owner ...)` | provenance | 324 | usage |
| `[PAUSED]`, `WINNER`, `CANDIDATE`, `[~]`, `[-]`, `[X]` | | 0 each | not used |
| `critical-path:begin` / `critical-path:end` | generated block markers | 1 each | `todo.md` lines 810 and 833 |
| `multiple choice` | an owner question asked by choice | 94 (`owner, multiple choice` 72) | `.ignore/todo/todo.md` usage; memory `mcq-for-open-questions` |
| `no answer` | owner did not answer | 6 | usage; memory `no-change-to-winning-ideas`: no answer is not a yes for winners |

### 4.4 What `tools/runq/record_verdict.py` writes (the six targets)

Source: the docstring of `tools/runq/record_verdict.py` (lines 1-22) and the functions in its body.

| # | Target | Form written | Function | Idempotent check |
|---|---|---|---|---|
| 1 | `.ignore/owner_decisions.md` | next numbered item: `N. **Result, idea <num> (<date>): <label>.** <WORD> <date> (<mode> run): <decision>. <metrics>. Hardware record <...>. Files: ...` | `owner_item()` | pattern `N. **Result, idea <num>` with the date in parentheses and the same run |
| 2 | `doc/ideas/catalog.json` | `gate_note` appended: `; <WORD> <date> (<mode> run, hardware record ...): <metrics> (owner_decisions item N).` | `catalog_note()` | the note already has `<WORD> <date>` and the same numbers |
| 3 | `.ignore/todo/todo.md` | RESULT line on the `run-...` child (or on the parent if there is no `run-` child): `RESULT <date>: **<label>** (hardware record <...>): <metrics>; owner_decisions item N.` | `todo_tick()` | a line with the same date, verdict and numbers, or a ticked line with RESULT |
| 4 | plan file (`plan_log()`) | a line under `## Execution log` (created if missing): `- <date> (tools/runq/record_verdict.py): <mode> run <result>: <metrics>. Hardware record ... owner_decisions item N.` | `plan_log()` | same date, mode, verdict and numbers |
| 5 | `02_VERDICTS.md` in both handoff copies | one table row: `| <idea> | <label> | <numbers> | <hardware> | <criterion note> | <item> |`, inserted after the row of the closest lower idea | `verdict_row()` | a row with the same idea, word and numbers |
| 6 | `11_STATE_AT_STOP.md` in both handoff copies | one note: `Idea N's <mode> run (<date>): <result>; <metrics>; <hardware> (owner_decisions item N).` | `state_note()` | same note start and numbers |

Afterwards the recorder runs `tools/docs/build_idea_lineage.py` and then `tools/docs/build_ideas_docs.py` (both skipped by `--no-docs`; the docs script uses `tools/training/.venv/Scripts/python.exe` if present) and prints a commit title in the form `idea <num>: <mode> run <label> recorded (owner item <n>)` (`commit_title()`, line 659). It never runs git. The mode defaults to `full` (`--mode full|quick`): `load_run()` reads `playground/_output/<idea>/<mode>/verdict.json`. The handoff copies are one folder inside `.ignore/context/` and one folder in the owner's profile outside the repo (`HOME_HANDOFF` constant, `record_verdict.py` line 38).

Number format written by `fmt()` (`record_verdict.py`): 4 decimals for values between 0.001 and 10, otherwise 4 significant digits; integers as they are.

### 4.5 Counts of the tracker at 2026-11-19 (for orientation)

| Scope | Open | Done | Source of count |
|---|---|---|---|
| `todo.md`, top-level entries | 73 | 558 | `grep -c '^- \[ \]'` and `'^- \[x\]'` |
| `todo.md`, all checkboxes (any indent) | 169 | 2077 | `grep -c '^ *- \[ \]'` and `'^ *- \[x\]'` |
| `todo_benchmarking.md` | 23 | 128 | same grep |
| `todo_camera_rig.md` | 1 | 66 | same |
| `todo_models_ml.md` | 19 | 237 | same |
| `todo_raylib_integration.md` | 86 | 171 | same |
| `todo_spatial_splitting.md` | 6 | 254 | same |
| `todo_visual_confirmation.md` | 20 | 11 | same |
| `.agents/todo.md` | 59 | 47 | same |
| Sweep rows (`todo_sweep_2026-11-17.tsv`) | 300 rows | | class counts in 4.6 |

Sweep classes (column 3 of the TSV, counted): `owner` 121, `keep` 102, `invalid` 45, `done` 29, `small-fix` 3. Total 300. Owner_decisions item 118 reports the same numbers, with "no longer valid 45" and applied "26 ticked as done and 39 closed as no longer valid".

### 4.6 The sweep TSV and the owner-gated groups

**`.ignore/audit/todo_sweep_2026-11-17.tsv`** (300 lines, no header row; read the columns in this order):

| Column | Content | Example (row 27 and row 29) |
|---|---|---|
| 1 | line number in `todo.md` at the time of the sweep (2026-11-17); the file has moved since | 27 |
| 2 | entry id | `grid-classifier-offset-bins` |
| 3 | class: `done`, `invalid`, `small-fix`, `keep`, `owner` | `keep`; `owner` |
| 4 | grade: `A`, `B`, `C` for `keep` rows; `-` for every other class; `B` also on `small-fix` | `A`; `-` |
| 5 | evidence text: what was checked and where | `No variant folder exists under playground/ ...` |

Class meanings (owner_decisions item 118): `done` = the entry is finished; 29 rows in the sweep, 26 applied by the main session as ticks; `invalid` = no longer valid, 45 rows, 39 applied as closures (item 118 lists the exceptions it did not apply: idea 79's three entries, the replacements 109b and 121b, `replication-new-meshes`, the parent of 134, and two parents with open children); `small-fix` = a small fix (3 rows; item 118 names them and does not say they were applied); `keep` = still open, no owner decision asked (102 rows; item 118 does not say whether any were changed); `owner` = waits on an owner decision (121 rows). The meaning of grades A, B and C is not stated in any file read (section 10).

**`.ignore/audit/owner_gated_groups_2026-11-18.md`** groups the 121 `owner` rows into 11 topics for multiple-choice questions (count check at lines 308-327). Topic list with counts: 1 Fast inference (3), 2 Changes that touch a frozen winner (13), 3 Wider-mesh re-tests of non-winners (30), 4 Ideas that may have lost to their own code (11), 5 Successors of the failed occlusion ideas (8), 6 Old audit leftovers (13), 7 New directions (5), 8 Gate and baseline rules (4), 9 Docs, records and leftover questions (11), 10 Things only a person can look at (11), 11 Tasks only the owner's hands or other machines can do (12). The file asks one topic at a time; option 1 is the recommended one. The todo entry that drives this is `owner-gated-entries-grouped-mcq` (todo.md line 43). Rules used for the recommendations are listed at lines 6-20 of the group file.

### 4.7 The lints that read the tracker

**`tests/lint/test_todo_tick_consistency.py`** (101 lines). Ratchet on one rule: a top-level entry ticked `- [x]` may not have an open `- [ ]` child before the next top-level checkbox or heading.

| Constant or regex | Value | Source line |
|---|---|---|
| `TODO_DIR` | `.ignore/todo` | line 21 (`TODO_DIR = REPO_ROOT / ".ignore" / "todo"`) |
| `BASELINE` | `tests/lint/todo_tick_baseline.txt` | line 22 |
| `PARENT` | `^- \[([ x])\][^\n]*?\*\*([^*]+)\*\*` (needs a bold name on the parent line) | line 24 |
| `NEXT_TOP` | `^- \[[ x]\]|^#` | line 25 |
| `OPEN_SUB` | `^\s+- \[ \]` | line 26 |
| Files checked | `todo*.md` in `.ignore/todo/` (includes `todo.md`) | function `current_violations()` |
| Baseline | 13 rows, header `# backlog-tick-consistency-lint baseline: may only shrink` | `tests/lint/todo_tick_baseline.txt` |

Tests inside: `test_no_new_tick_violations` (fails on a violation not in the baseline; message "parent ticked [x] with open sub-tasks (tick or reopen; do not baseline new ones): ..."), `test_baseline_only_shrinks` (fails on a baseline row that is no longer a violation; message "baseline lists entries that no longer violate -- remove them (--write-baseline): ..."), `test_detector_catches_a_seeded_violation` (expects `seed.md::parent-a`). Regenerate with `python tests/lint/test_todo_tick_consistency.py --write-baseline`.

Current state, checked by evaluating the functions (`python -c` one-liner, no file written): 13 current violations, 13 baseline rows, no new, no stale. The 13 baseline rows are: `todo.md::example-panel-text-fitting`, `todo_benchmarking.md::family-comparison-report`, `todo_benchmarking.md::reconfigure-triggers-full-rebuild`, `todo_models_ml.md::fake-data-idea-05`, `todo_models_ml.md::fake-data-idea-06`, `todo_raylib_integration.md::collection-flow-viewer`, `todo_raylib_integration.md::e05-whole-view-redesign`, `todo_raylib_integration.md::e12-backend-table-column-layout`, `todo_raylib_integration.md::headroom-grep-misattribution`, `todo_raylib_integration.md::render-demo-link-graph-latent-gap`, `todo_raylib_integration.md::runtime-inference-replay-runner`, `todo_raylib_integration.md::viewer-presets-api-defects`, `todo_spatial_splitting.md::noalloc-guard-comment-names-wrong-symbol`.

What a failure looks like: `FAIL test_no_new_tick_violations: parent ticked [x] with open sub-tasks (tick or reopen; do not baseline new ones): todo.md::<entry name>`. Fix: reopen the parent (`- [ ]`) or tick the child, never add a row to the baseline.

**`tests/lint/test_queue_todo_ids.py`** (137 lines). Every `(todo: <id>)` in `.ignore/todo/queue.md` must name an entry in `todo.md`.

| Item | Value | Source |
|---|---|---|
| Reference regex | `\(todo:\s*([^)]*)\)`; the id is the first word of the group | line 28 (`REF`); `FIRST_WORD` line 29; function `queue_refs()` line 35 |
| Placeholders | `pending` only (`PLACEHOLDERS = {"pending"}`); counted, not checked | line 32 |
| Known ids | every `**id**` or `` `id` `` on a list line (`-`, `*`, `+` or `1.`) of `todo.md` | `todo_ids()` line 47; `LIST_LINE` line 30; `MARKED` line 31 |
| Baseline | `tests/lint/queue_todo_ids_baseline.txt`, header only, 0 rows at 2026-11-18 | |
| Current state (2026-11-19) | 122 references in `queue.md`, 6 placeholders (counted apart), 0 mismatches, 0 baseline rows (checked by calling `queue_refs`, `todo_ids` and `mismatches` from the test file in one `python` call) | |
| Failure message | `queue.md references a todo id that todo.md does not have (write the entry or fix the id; do not baseline new ones): queue.md::<id>` | inside `test_no_new_queue_id_without_todo_entry` (function at line 76) |
| Stale baseline message | `baseline lists ids that no longer mismatch -- remove them (python tests/lint/test_queue_todo_ids.py --write-baseline): ...` | inside `test_baseline_only_shrinks` (function at line 84) |
| Run | `python tests/lint/test_queue_todo_ids.py` (it calls pytest on itself); CTest `queue_todo_ids_lint` (`CMakeLists.txt` line 2611). | section 10 |

**`tests/lint/test_todo_mirror_consistency.py`** (ratchet, 1 baseline row). An entry keyed by its first backtick slug or bold name, after markers such as `[ambigious]`, `🆕`, `🔥`, `🔴`, `**HIGH PRIORITY**` and `(...)` are skipped (`ITEM` line 26, `LEADING` line 28, `NAME` line 29). Mirrored entries must have the same tick state in every file. A key that occurs twice in one file is ignored. Baseline: `tests/lint/todo_mirror_baseline.txt` (a header and one row, `classify::.ignore/todo/todo.md=open,.ignore/todo/todo_benchmarking.md=x,.ignore/todo/todo_raylib_integration.md=open`). CTest: `CMakeLists.txt` line 2414.

**`tests/lint/test_todo_done_when_consistency.py`** (ratchet, 8 baseline rows). A top-level `- [x]` entry whose own `Done when` or `Result` line says `UNMET`, `NOT MET` or `not met` offends. Baseline: `tests/lint/todo_done_when_baseline.txt` (8 rows: five in `todo.md` for `criterion-measures-non-production-depth-sweep`, `depth-sweep-latency-budget`, `measure-view-depth-traversal-headroom`, `recursive-node-wise-predictor`, `view-aligned-depth-slicing`; three in `todo_spatial_splitting.md` for `depth-sweep-latency-budget`, `measure-view-depth-traversal-headroom`, `view-aligned-depth-slicing`). CTest: `CMakeLists.txt` line 2423.

**`.ignore/scripts/critical-path.mjs`** (CTest `todo_critical_path_drift_lint`, `CMakeLists.txt` line 2460): the generated block between the markers must equal the output of `emit` from the `Depends on` and `Blocks` data.

**`.ignore/scripts/todo-entries.mjs`**: read-only dump of checklist entries as JSON (statuses `open`, `closed`, `both`; flags `--file`, `--top`, `--stats`, `--plan with|without|any`). Its header says it reads `.ignore/todo/todo_*.md`. The legend uses `--file todo.md` (todo.md line 743). Not run for this chapter.

### 4.8 Ids and links (catalog to todo)

| Fact | Value | Source |
|---|---|---|
| Ideas in `doc/ideas/catalog.json` | 161 (family objects are separate under `families`, 7 of them) | catalog key `ideas` |
| Ideas with at least one backlog id | 161 of 161 | counted with `python` from the catalog |
| Backlog links (idea to id) | 168 (147 distinct ids) | same |
| Links whose id is not found in `todo.md` as a bold or backtick id on a list line | 0 | same |
| Ids shared by more than one idea | 7 (for example `passing-ideas-review` for ideas 59, 60, 61, 62, 63 and 64; `root-bvh-practical`; `model1-3bands-confirmation`) | same |
| How the id is rendered on the idea card | `- **Backlog:** \`<id>\` in \`.ignore/todo/todo.md\`` | `tools/docs/build_ideas_docs.py` line 177 |
| How the lineage graph uses it | copied as `backlog` into the lineage file | `tools/docs/build_idea_lineage.py` line 107 |

### 4.9 Constants, paths and exit values that matter

| Name | Value | Where |
|---|---|---|
| Reservation tag | `[currently being worked on , avoid edits ]` | prompts, memory |
| Critical-path markers | `<!-- critical-path:begin -->`, `<!-- critical-path:end -->` | `todo.md` 810, 833 |
| Owner item counter | highest item is 155 (`.ignore/owner_decisions.md`, 2026-11-19), so the next recorded item is 156 | `owner_decisions.md` end; `record_verdict.py` `owner_item()` |
| Verdict exit codes | 0 PASS, 4 FAIL, 3 INCOMPLETE / NOT_IMPLEMENTED, 1 ERROR, 2 environment | `playground/PLAYGROUND_RULES.md` section 2; also `.agents/AGENTS.md` "Directory Roles", item 5 |
| Hardware load limit | from `hardware_run.md` row `P4 load (during)`, parsed by `parse_hardware()` | `record_verdict.py` |
| Timed-run cooldown temperature | 47 C (`--temp-limit` default) | `tools/runq/lanes.py` docstring |
| Cooldown after a timed run | 50 min (memory `thermal-cooldown`) | memory note |
| Queue status markers | `[ ]` waiting, `[~]` running, `[x]` done, `[!]` stopped; `[->current<-]` marks the session position | the status paragraph at the top of `queue.md` |

---

## 5. What passes and what fails

### 5.1 A tracker edit passes when

| Check | Passes when | Fails when | Next step |
|---|---|---|---|
| Tick lint | no parent is `[x]` with an open child, beyond the 13 baseline rows | a new parent is ticked with an open child | reopen the parent or tick the child |
| Baseline shrink | every baseline row is still a violation | a row was fixed but not removed | remove the row (`--write-baseline`) |
| Mirror lint | a key has the same tick state in each file it appears in | a key is `[x]` in one file and open in another | make the states equal in the same edit |
| Done-when lint | no ticked top-level entry says UNMET / NOT MET in its Done-when or Result line | a ticked entry says UNMET in its own text | reopen it or correct the text with the measured result |
| Queue id lint | every `(todo: id)` in `queue.md` has a bold or backtick id on a list line of `todo.md` | a queue line names an id with no entry | write the entry or fix the id |
| Critical path | the generated block equals `emit` output | the block was pasted before or after a tick | regenerate, paste, check |
| Tracker validation (not run here) | `validate-tracker.mjs` exits 0 | dead links on ticked items, orphan plans | fix the link or the plan |

### 5.2 A result line is written when

`record_verdict.py` writes a RESULT line only when all of these hold (code of `todo_tick()`): a `verdict.json` exists for the mode (`load_run()`), a `run-...` line or a backlog entry is found for the idea's backlog ids, and no existing line already carries the same date, verdict and numbers. If no candidate is found, the target status is `missing` and nothing is written (`todo_tick()` returns "no todo entry found for ..."). If the backlog id starts two or more checkbox lines, or no line starts with it and two or more lines mention it, the recorder stops with `AmbiguousEntry` and writes nothing (`own_entries()` and `todo_tick()`, `record_verdict.py` lines 454-514).

### 5.3 What each outcome leads to

| Outcome | Next step | Source |
|---|---|---|
| PASS (clean) | graduation to `winning_ideas/` at once, unchanged, owner told afterwards | `PLAYGROUND_RULES.md` section 11 (owner item 122) |
| PASS (not clean) | reported to the owner first | section 11 |
| FAIL, INCOMPLETE, ERROR, flagged | audit pause, then audit, then owner item with cause and decision | `failure_audit_flow.md`; owner item 76; `.ignore/context/goal_2026-11-17.md` line 16 |
| Owner decision needed | the entry waits as owner-gated, or gets `[ambigious] [need revision]` | section 4.6 |
| Idea with under about 2 % room | put to rest, not queued | `PLAYGROUND_RULES.md` section 14 |

---

## 6. Rules

Each rule is numbered (R-n) with its source and its enforcement. "Manual" means no guard or test exists in the files read.

| No. | Rule | Source | Enforcement |
|---|---|---|---|
| R-1 | Every task is an entry in `todo.md` with its full description and id, and is also one line in `queue.md` by the same id, in execution order. | `.ignore/todo/todo.md` line 5; `.ignore/todo/queue.md` lines 3-5; owner memory `todo-and-queue-files` | queue id lint (`test_queue_todo_ids.py`, CTest `queue_todo_ids_lint`); manual for the entry itself |
| R-2 | Reserve an entry before work: insert `[currently being worked on , avoid edits ]` after the checkbox, in the domain file and `todo.md`. | `.agents/execute_prompt.md` lines 59-61; `loop_prompt.md` 34-37; `parallel_prompt.md` 164-170; `audit_prompt.md` 70-71 | manual |
| R-3 | Other agents skip a reserved entry. | `parallel_prompt.md` line 170; `loop_prompt.md` line 37 | manual |
| R-4 | Remove the reservation tag when the work ends, in the same edit as the tick or the hand-back. | `execute_prompt.md` 104; `audit_prompt.md` 404; `parallel_prompt.md` 305 | manual |
| R-5 | Only the main session writes `.ignore/todo/*.md`, `.ignore/implementation/*.md` and `.ignore/benchmark_results/*`. Workers report; the main session records. | `parallel_prompt.md` lines 324-327 | manual |
| R-6 | Re-read the lines an edit will change before writing (another session may have written). | `parallel_prompt.md` lines 326-327 | manual |
| R-7 | After tracker edits run the tick lint. | `parallel_prompt.md` lines 327-328 | CTest `todo_tick_consistency_lint` (`CMakeLists.txt` 2397) |
| R-8 | A parent may not be `[x]` with an open child. Do not add new violations to the baseline. | `test_todo_tick_consistency.py` lines 1-12 and messages | lint test `test_no_new_tick_violations` |
| R-9 | Tick a feature only when its `Done when` holds. | `todo.md` legend line 669 | lint `test_todo_done_when_consistency.py` for UNMET wording; otherwise manual |
| R-10 | A mirrored entry has the same tick state in every file. | `test_todo_mirror_consistency.py` docstring | CTest `todo_mirror_consistency_lint` |
| R-11 | Closing or reopening entries changes the critical path: regenerate it and check it. | `parallel_prompt.md` lines 329-332 | CTest `todo_critical_path_drift_lint` (when node is present) |
| R-12 | An idea entry carries a `**Playground:**` line naming its folder; work happens there. | `.agents/AGENTS.md` line 210; `PLAYGROUND_RULES.md` section 7 | manual |
| R-13 | A winning idea is frozen. Changes need the owner's multiple-choice answer ("Are you sure you want to change winning idea <id>?" with the options yes / no / create a variant winning idea instead / other). No answer is not yes. | `PLAYGROUND_RULES.md` section 13; `todo.md` line 5; owner_decisions item 112 | `test_winning_ideas.py` for copies; manual for the rest |
| R-14 | Every full run's verdict is recorded with the six targets, through `record_verdict.py`, and the owner item is the next one. | `record_verdict.py` docstring; `.ignore/context/goal_2026-11-17.md` line 17 | idempotence check in the tool; manual that it is applied |
| R-15 | A flow that puts fake data in a verdict is void, and the todo entry says so until rebuilt. | `PLAYGROUND_RULES.md` section 9 (lines 128-154) and the blocker section of `todo.md` (777) | not verified which lint enforces it; treat as manual, with `tests/lint/test_no_placeholders.py` as the candidate to check |
| R-16 | Lint messages: never baseline a new violation; the baseline may only shrink. | `test_todo_tick_consistency.py` docstring; `test_queue_todo_ids.py` docstring | the tests themselves |
| R-17 | Update the queue and the tracker only at a queue pause, never during a timed run. | memory `todo-and-queue-files`; `.ignore/context/handoff_2026-11-15/05_RULES.md` line 8 | manual; the rule says "file changes in the repo" are not allowed during a timed run |
| R-18 | No git commit, subagent, build or test while a timed stage runs. | memory `no-git-or-agents-during-timing`; `05_RULES.md` line 8 | manual; a silent watcher is the only background process allowed |
| R-19 | Every idea that runs a network trains on the GPU; no CPU training. | `PLAYGROUND_RULES.md` section 14 (lines 235-301) | `test_no_cpu_network_work.py`; run queue `tools/runq/lanes.py` refuses the idea |
| R-20 | Quick runs first; no full run before its quick run is audited. | `PLAYGROUND_RULES.md` section 14, last paragraph | run queue order (queue.md section 1); manual |
| R-21 | A clean full-run PASS graduates at once, unchanged, and the owner is told afterwards. | `PLAYGROUND_RULES.md` section 11 | `test_winning_ideas.py` for the copy |
| R-22 | Every new idea and variant is a node in the lineage graph before its folder is committed. | `PLAYGROUND_RULES.md` section 12 | `test_idea_lineage.py` |
| R-23 | Record a measured gain outside the target as a `⭐ **SIDE BENEFIT:**` sub-line and a row in `secondary_benefits_findings.md`; never use it to change a gate. | memory `mark-side-benefits` | manual |
| R-24 | Ambiguity: a question the owner has not answered is marked `[ambigious] [need revision]` and asked by multiple choice, one question at a time; with no answer the recommended option is taken, except for winners (R-13). | owner memory `mcq-for-open-questions`; memory `no-change-to-winning-ideas`; `parallel_prompt.md` line 314 | manual |
| R-25 | Every commit is a title line only, no attribution lines, when the owner's memory rule applies. | memory `commit-title-only` | manual (not a tracker rule; listed for the commit step) |
| R-26 | A stale "currently being worked on" marker is removed once its work ended. | owner_decisions item 118 (d) | manual; 2 real reservations exist now (E8) |
| R-27 | The catalog `backlog` ids must exist as entries. | `build_ideas_docs.py` line 177 renders them; `test_idea_lineage.py` checks links | the docs check `build_ideas_docs.py --check` (a closing check in section 6 of `queue.md`); no lint was found that checks the ids themselves; the id check in section 4.8 was done by hand |
| R-28 | Entries are kept in granular sub-tasks, each one focused session, touching one module. | `todo.md` legend lines 740-741 | manual |
| R-29 | Each standing rule of the repo is repeated in the header of the todo file. | `todo.md` lines 5 and 7 | manual |

---

## 7. Worked examples

Each example is taken from `.ignore/todo/todo.md` (text as of 2026-11-18; line numbers are those of 2026-11-19 unless the example says otherwise) and shortened with "..." where the entry is long. Owner remarks are paraphrased on purpose, because the document lives in the repository. Line numbers can move.

### E1. A new idea, reserved by its id in backticks (kind: new idea, not yet run)

Path: `.ignore/todo/todo.md`, line 34. The quote is the entry as it stood on 2026-11-18, when its box was still open. On 2026-11-19 the box is ticked, the run was made (quick and full, INCOMPLETE, BLOCKED) and a RESULT line was added at the end of the line; the shape of the entry is unchanged.

```
- [ ] 🔥 **HIGH PRIORITY** 🆕 `new-148-tiled-lights-binned` (owner order 2026-11-17, owner_decisions items 115 and 119; idea 148, variant of idea 140; plan `plan_tiled_lights_binned_baseline.md`): a binned light-to-tile baseline first with the room reported, then a camera-pose table gated against it, whole cost counted. Built 2026-11-17 (tool pinned, self-check and 19 tests pass), NOT RUN. Next: quick run (1-2 min), then the full run (25-35 min). **Playground:** `playground/148_tiled_lights_binned_baseline/` GATE CONFIRMED as written (owner, multiple choice, 2026-11-18).
```

What to see: priority marker, new marker, id in backticks (not bold, so the tick lint's PARENT regex does not see it; the queue lint does), provenance with owner items, idea number and variant parent, plan name, status "Built ... NOT RUN", the next steps, the Playground line, and the gate confirmation with its date.

The matching queue line is in `.ignore/todo/queue.md` section 3 (Builds waiting), as `(todo: new-148-tiled-lights-binned)` (the queue is in chapter 02; its line number moves with each queue pause).

### E2. A run entry with its result (kind: run, RESULT written by the recorder)

Path: `.ignore/todo/todo.md`, line 309 (2026-11-19; line 239 on 2026-11-18; a child of `onion-127`, inside the section of "Follow-ups from the 2026-10-07 audit remediation"; indentation two spaces).

```
  - [x] 🔥 **HIGH PRIORITY** `run-onion-inference-hysteresis`: RESULT 2026-11-17: **INCOMPLETE (degenerate envelopes, timing not run: node_100|T100k_3|1337 DEGENERATE_NEVER_REUSES)** (hardware record VALID): numbers unknown; owner_decisions item 92. Was: build, pin, self-check, tests, quick, full; record the verdict.
```

What to see: the `run-` id in backticks followed by a colon; the `RESULT <date>:` form written by `todo_tick()`; the bold label in the form `**<label>**` (label = verdict word plus count or "BLOCKED"); the hardware record in brackets; the owner item; and `Was:` followed by the old text of the entry (the recorder keeps the old text). The owner_decisions item this points to is item 92 (`.ignore/owner_decisions.md`, item 92 "Result, idea 127").

The verdict file is `playground/_output/127_onion_inference_hysteresis/full/verdict.json` (the item 92 text names it). The run's idea number is 127 while the entry name says `onion`; the id was chosen by hand.

### E3. A parent entry with a result appended (kind: run without a run child, recorder fallback)

Path: `.ignore/todo/todo.md`, line 28 (Highest Priority section).

```
- [x] 🔥 **HIGH PRIORITY** 🆕 **table-vs-live-occlusion** (owner request 2026-11-17, owner items 88-89; idea 145, plan `plan_table_vs_live_occlusion.md`): idea 132's bucket table of hidden groups against live GPU occlusion culling ... Built 2026-11-17; the full run was asked for by the owner the same day (queue interrupted for it). RESULT 2026-11-17: **PASS 3/3** (hardware record VALID): median_ratio_vs_live 0.0105 at T100k, 0.0102 at T250k, 0.0097 at T500k; ci_upper_vs_live 0.0111 at T100k, 0.0107 at T250k, 0.0103 at T500k; pooled A/A ratio 0.9998-1.0001, half-width 6.656e-05-0.0006624; owner_decisions item 90.
```

What to see: the entry has no `run-` child, so the recorder appends the RESULT at the end of the parent line (`todo_tick()`, the fallback branch). The owner item is 90. Compare the owner item text at `.ignore/owner_decisions.md` line 1048 ("90. **Result, idea 145 (2026-11-17): PASS 3/3.**"): the recorder's double period ("3/3 pass)..") is a known cosmetic artifact visible there.

The matching plan log line is in `.ignore/implementation/plan_table_vs_live_occlusion.md` under `## Execution log` (line 53-55), and the catalog `gate_note` for idea 145 (`doc/ideas/catalog.json`, the object with `"id": "145_table_vs_live_occlusion"`) carries the same numbers.

### E4. An owner rule, written as an entry and ticked (kind: rule)

Path: `.ignore/todo/todo.md`, line 51 (summarised; the entry is long).

```
- [x] 🔥 **HIGH PRIORITY** 🆕 **precheck-covers-preparation-stages** (owner, 2026-11-18 09:40: a question about CPU inference, paraphrased): the main session's miss: the CPU-inference rule (owner_decisions item 114 ...) was applied only to the timed run-time path; idea 131's untimed preparation stage ran 6.8 billion network rows on the CPU with the GPU idle and was queued anyway. Rule from now on: before any full run of an idea that uses a network anywhere (labels, anchors, envelopes, tables, guards, training), the pre-check lists every stage that runs a network, its number of network rows ...
```

What to see: the provenance includes the date and the source of the request (here a question from the owner, paraphrased), the cause of the miss (the main session's), the rule, and the item that holds it. The entry is ticked because the rule is in force. The rule is repeated in `queue.md` (section 1, "GLOBAL RULE" and "ABSOLUTE" lines) and in `PLAYGROUND_RULES.md` section 14 (pre-check paragraph, lines 246-250).

### E5. A closed sub-entry by the sweep (kind: closed, no longer needed)

Path: `.ignore/todo/todo.md`, line 308 (2026-11-19; child of the entry `onion-127`).

```
  - [x] **onion-127-gate**: the owner confirms the gate (multiple choice; no answer = the recommended option). SWEEP 2026-11-17: CLOSED, no longer valid (read-only agent audit, applied by the main session): Idea 127 is DROP with no re-run (item 93), so the gate confirmation is moot (verdict.json still carries PROPOSED [ambigious] [need revision]).
```

What to see: ticked, with the sweep's note `SWEEP 2026-11-17: CLOSED, no longer valid (...)`, the audit basis, the owner item that decided it (93), and a reference to the verdict file that still carries the old `[ambigious] [need revision]` text. This entry is one of the 39 closed by item 118.

### E6. An owner-gated entry (kind: waits for the owner)

Path: `.ignore/todo/todo.md`, line 29; sweep row 29 in `.ignore/audit/todo_sweep_2026-11-17.tsv`; topic 7 in `.ignore/audit/owner_gated_groups_2026-11-18.md`.

```
- [ ] 🆕 **learned-impostor-visibility** (owner question 2026-11-17): neural PVS over impostor cells with Hi-Z verification ... New idea folder; plan first, by multiple choice with the owner. OPTIONS READY 2026-11-18: `.ignore/implementation/plan_learned_impostor_visibility_options.md` (6 questions); to ask the owner.
```

Sweep row (TSV, columns as in 4.6): `29	learned-impostor-visibility	owner	-	Entry says plan first by multiple choice with the owner; no impostor folder in playground/; queue.md line 42 open.`

What to see: the box stays open, the entry says what the owner must decide, and the file that holds the options. The sweep gives class `owner`. The group file puts it under topic 7 (new directions), with its question list.

### E7. An ambiguity entry (kind: decision open)

Path: `.ignore/todo/todo.md`, line 135.

```
- [ ] 🆕 **docs-sweep-followups** (found by the 2026-11-09 sweep; each needs an owner decision, nothing was changed): [ambigious] [need revision]
```

Its seven indented sub-entries (lines 136 to 142, checkboxes with no id) are the questions. The sweep lists the parent on row 33 of the TSV and its sub-ids `docs-sweep-followups/...` on rows 34 to 41.

### E8. A reserved entry in progress (kind: reserved)

Path: `.ignore/todo/todo.md`, line 266.

```
- [ ] [currently being worked on , avoid edits ] 🆕 **free-view-predictive-masks** (owner, 2026-11-15; idea 126, plan `plan_free_view_predictive_masks.md`, folder `playground/126_free_view_predictive_masks/`): a network reads the free camera's position and rotation and predicts a per-cell keep mask ...
```

What to see: the reservation tag right after the checkbox, then the marker and the id. Whether it is still true must be checked: `queue.md` (the STATE AT CLOSE block, line 23 on 2026-11-19) lists idea 126 as AT REST. The tag stays until the work ends (R-4). This is a case where the tag may be stale (section 10).

### E9. A top-level entry with two sub-bullets: rating and exit criterion (kind: planned step)

Path: `.ignore/todo/todo.md`, line 497 (a top-level entry in the section of the view-culled imposter work, after the parent `view-culled-imposter-buckets` at line 493, whose own children at lines 494 and 495 are both `[x]`).

```
- [x] **x79-open-meshes-precheck**: Decide whether meshes with nothing removable are gated units or reported beside the gate. Bunny and dragon_res4 are open, so the pre-check ends the full flow as FAIL "NOTHING TO LEARN" before training; also move `quick_mesh` ...
  - **Parallel Rating:** P0 (Isolated)
  - **Done when:** the plan and owner decisions state the rule, before any run.
```

What to see: a bold id with a colon and a one-sentence step, then two indented bullets: the parallel rating and the exit criterion. The entry is top-level, so the tick lint (section 4.7) reads it as a parent: it passes because the two bullets are not checkboxes, and no open checkbox sits under it. The sibling entries `x79-calibration-set`, `x79-network-arm-design`, `x79-far-shell-ray-grid` and `x79-audit-minor-findings` follow it at lines 499 onward in the same format.

### E10. A DONE sweep tick on a sub-entry (kind: done, applied by the sweep)

Path: `.ignore/todo/todo.md`, line 140 (2026-11-19; a child of `docs-sweep-followups`, line 135).

```
  - [x] `playground/01_axis_split_model1/reports/verdict.json` is an old 2026-10-09 ERROR record; consider removing it. SWEEP 2026-11-17: DONE (read-only agent audit, applied by the main session): ...
```

Sweep row 38: `docs-sweep-followups/idea-01-old-verdict	done	-	playground/01_axis_split_model1/reports/verdict.json no longer exists, so the removal it asks to consider has happened.`

What to see: the sweep's `done` class puts `DONE` plus the evidence in the note. The file named in the entry no longer exists.

---

## 8. Checklist

Use this list for any edit to `todo.md`, the domain files or `queue.md`.

1. [ ] Read the entry, its domain file and `.agents/todo.md` (`.agents/execute_prompt.md` line 131).
2. [ ] Search for the id: `**id**` and the id in backticks, in `todo.md` and every `todo_*.md`.
3. [ ] Reserve the entry: `[currently being worked on , avoid edits ]` right after the checkbox, in the domain file and in `todo.md`.
4. [ ] Write or update the provenance in parentheses: who asked (owner, sweep, audit, main session), the date, the owner item numbers.
5. [ ] For an idea: plan file, `playground/NN_name/` folder, `**Playground:**` line, catalog entry with `"backlog"` and `"plans"`, lineage graph (`PLAYGROUND_RULES.md` sections 1, 4, 7, 12).
6. [ ] Mirror the entry in the other file with the same tick state (mirror lint).
7. [ ] Add the `(todo: <id>)` line to `queue.md` in execution order, same id (queue lint).
8. [ ] Before a full run: the quick run is done and audited; the pre-check lists every network stage (`PLAYGROUND_RULES.md` section 14).
9. [ ] Do not edit the tracker or the repo during a timed stage (R-17, R-18).
10. [ ] After a full run: `record_verdict.py <idea> --dry-run`, read the draft, then apply without the dry run; check the RESULT line landed on the intended entry (section 9, mistake M-3).
11. [ ] Tick only when the `Done when` holds; write the note (`DONE <date>`, `[completed by [<session id>]]`, `CLOSED <date>`).
12. [ ] Remove the reservation tag in the same edit.
13. [ ] If an entry gained or lost an open child, reopen or tick the parent (tick lint).
14. [ ] If ticks or closures changed: regenerate the critical path, paste it between the markers, check it.
15. [ ] Run the tick lint: `python tests/lint/test_todo_tick_consistency.py` (or CTest `todo_tick_consistency_lint`). Expect 13 baseline rows and no new ones.
16. [ ] Run the queue lint: `python tests/lint/test_queue_todo_ids.py` (expect 0 mismatches).
17. [ ] For winners: nothing changes without the owner's multiple-choice answer (R-13).
18. [ ] Move the queue line to the done section with its one-line verdict, at the next queue pause.
19. [ ] Commit only when asked, title line only (memory `commit-title-only`).

---

## 9. Common mistakes and their fix

Each mistake is taken from files in the repository (the reference is given).

| No. | Mistake | Where it is recorded | Fix |
|---|---|---|---|
| M-1 | A parent ticked `[x]` while a child stays `- [ ]` | tick lint baseline (13 rows); `parallel_prompt.md` 326-328 | reopen the parent or tick the child; never baseline a new one |
| M-2 | A verdict was recorded but its owner item was not, or the other way round | owner_decisions item 118 (sweep findings); `record_verdict.py` docstring "idempotent" | run the recorder; the next item is the record |
| M-3 | The recorder's RESULT line lands on a shared backlog id that belongs to another entry | Code path: `todo_tick()`, now guarded (it stops with `AmbiguousEntry`, see 5.2). In the data (2026-11-19), 23 backlog ids name more than one checkbox line, for example `passing-ideas-review` (todo.md lines 571 and 573). Section 10 | check the line after the apply; move the line to the right entry by hand |
| M-4 | A stale reservation tag stays after the work ended | owner_decisions item 118 (d): "stale 'currently being worked on' markers"; `todo.md` lines 238 and 266 on 2026-11-19 | remove the tag in the same edit as the tick |
| M-5 | A verdict line claims a number that is not in the verdict file | `record_verdict.py` docstring: numbers come from the verdict and hardware files only | take the numbers from `verdict.json` and `hardware_run.md`, never from memory |
| M-6 | A winner was edited, rebuilt or re-run without the owner's answer | owner_decisions item 112; memory `no-change-to-winning-ideas` (incident 2026-11-17) | ask by multiple choice with the exact question; "no answer" is not yes |
| M-7 | A row was added to a baseline to silence a lint | `test_todo_tick_consistency.py` lines 1-12; `test_queue_todo_ids.py` docstring | fix the entry; baselines may only shrink |
| M-8 | An idea was queued with a network stage on the CPU | owner_decisions item 123 and 124; `PLAYGROUND_RULES.md` section 14 | move the network stage to the GPU; the run queue refuses the idea otherwise (`tools/runq/lanes.py`) |
| M-9 | Work started on an idea with no room to win | `PLAYGROUND_RULES.md` section 14 (under about 2 % room is not queued) | put the idea to rest with its pre-check numbers |
| M-10 | A timed run was invalidated by a git commit or an agent during timing | memory `no-git-or-agents-during-timing`; `05_RULES.md` line 8 (112 and 116 records went INVALID) | wait for the cooldown; queue commits after the run |
| M-11 | A record was drafted with a number from memory, not from the files, or the wrong run was named | `record_verdict.py` docstring: "numbers come from these files only" | rerun with `--dry-run` and read the draft |
| M-12 | An entry was mirrored with a different tick state in `todo.md` and its domain file | mirror lint (baseline has 1 row, `classify::...`) | make the states equal |
| M-13 | Idea 79 was left with open entries after it was paused and then closed | owner_decisions item 118 (not applied on purpose for idea 79's three entries); todo.md line 46 (`close-idea-79`, DONE 2026-11-18) | close all its entries with a note and the catalog note |
| M-14 | A closed entry kept a claim that a criterion is UNMET | done-when lint (8 baseline rows) | reopen the entry or correct the text with the measured result |
| M-15 | A queue line names an id that does not exist | queue lint message | write the entry or fix the id |

---

## 10. Open points

Each point is a place where two sources disagree, a rule exists only on paper, or a claim could not be checked.

1. **Legend of `🆕` is stale.** `todo.md` line 735 says 🆕 means "Entry added in the 2026-10-01 expansion; not yet mirrored ... (`plan: _pending_`)". In use, 367 lines carry 🆕, and many carry a plan (for example line 28, `table-vs-live-occlusion`, with `plan_table_vs_live_occlusion.md`). The meaning in use is "a recent entry". Not resolved here.
2. **Grades A, B, C in the sweep.** Column 4 of `todo_sweep_2026-11-17.tsv` gives `A` (6 rows), `B` (47 rows, of which 3 are `small-fix`), `C` (52 rows) for `keep` rows. The grade prompt (`.agents/grade_prompt.md`) defines Difficulty (Low, Medium, High) and Parallelizability (P0, P1, P2), not A, B, C. The meaning of the letters is not stated in the files read.
3. **Sweep TSV has no header.** The columns are documented only in owner_decisions item 118 ("line, id, class, grade, evidence"). Column 1 is the line number at 2026-11-17 and is now out of date.
4. **Mis-targeting by the recorder: now guarded in the code (checked 2026-11-19, not run).** On 2026-11-19 the backlog id must start a checkbox line (`own_entries()`); if two lines start with it, or none does and two lines mention it, `todo_tick()` raises `AmbiguousEntry` and writes nothing. Counted with `python` on the catalog and `todo.md`: 23 backlog ids are named on more than one checkbox line (before the guard the tool took the first one in file order). Example: `passing-ideas-review` is the backlog id of six ideas (59, 60, 61, 62, 63 and 64); it is named on line 571 (`graduate-winners`, bold) and on line 573 (its own entry, bold). The guard was not exercised with `--dry-run` here, because this chapter does not run tools; the 2026-11-17 incident is in the review note at the end of this chapter.
5. **`record_verdict.py` path to the handoff folders.** `HOME_HANDOFF` is a fixed path in the owner's user profile outside the repository (`record_verdict.py` line 36). A second machine will fail or write elsewhere. Not addressed in the files read.
6. **Known double period in recorded items.** The recorder writes `...pass)..` (for example owner_decisions line 1048, item 90, and `todo.md` for the same ideas). Cosmetic; no file says whether it is intended.
7. **Reservation wording.** Owner_decisions item 118 (d) mentions stale markers on lines 136 and 148 of `todo.md` (2026-11-17 numbering). On 2026-11-19 line 136 mentions the tag only inside a rule text, line 148 is a ticked entry with no tag, and the real reservations are on lines 238 and 266. Line 485 mentions the tag inside a finished rule-fix note.
8. **`task occupied by` wording.** `todo.md` line 136 says the execute, loop and parallel prompts use the tag `[task occupied by ...]`. The prompts use `[currently being worked on , avoid edits ]` (`execute_prompt.md` line 61, `loop_prompt.md` line 36, `parallel_prompt.md` line 168). A search of `.agents/` for `task occupied` found no match, so the note in `todo.md` line 66 is stale.
9. **`test_queue_todo_ids.py` is in CTest (resolved 2026-11-19).** `CMakeLists.txt` line 2611 registers `queue_todo_ids_lint` (lines 2611-2615, label `lint`), next to the tick, mirror, done-when and critical-path checks (lines 2397-2460). Its baseline is empty.
10. **No code reads `queue.md` except the lint.** The owner memory `todo-and-queue-files` says "run-queue input files are generated from queue.md". Search of `tools/`, `scripts/`, `.ignore/scripts/` and `tests/` on 2026-11-19 found no generator and no reader other than `test_queue_todo_ids.py`. The run queue `tools/runq/lanes.py` reads its own input (one idea folder per line). Not resolved.
11. **Next owner item number (resolved as a question of numbering).** The last item in `.ignore/owner_decisions.md` on 2026-11-19 is 155 (the closing of the queue, 10:20). The recorder uses the highest number plus one, so the next record gets 156.
12. **Timing of the recorder inside lanes.** `lanes.py` `record()` calls the recorder in dry-run mode and writes the draft into `tools/runq/state/records/` (inside the repo). Whether this write can happen during a timed window is not stated in the files read; the rule says no file changes in the repo during a timed run (`05_RULES.md` line 8). Check in the queue chapter.
13. **Which edits are allowed during a timed run.** A common reading is that only the todo and queue files may change during a timed run, with no git. The files say otherwise: `05_RULES.md` line 8 forbids "file changes in the repo" during a timed run and says drafts go outside the repo; memory `todo-and-queue-files` says todo and queue updates happen at queue pauses, never during a timed run. This chapter follows the files: no tracker edit during timing. The only allowed background process is a silent watcher (memory `no-git-or-agents-during-timing`).
14. **`validate-tracker.mjs`.** Its header says it runs after every tracker edit. Not run here. It is not in CTest (not checked in `CMakeLists.txt`).
15. **`todo-entries.mjs` file filter.** Its header says it reads `.ignore/todo/todo_*.md`; the legend uses `--file todo.md` (line 743). Not run here; the answer depends on whether `todo.md` matches its glob.
16. **Two different counts of "open entries".** Sweep item 118 says "all 300 open entries covered". The counts in section 4.5 (169 open checkboxes in `todo.md` on 2026-11-19: 96 indented plus 73 top-level) come from a different scope. Do not reconcile the two without the sweep's scope definition.
17. **Parent-only ids.** The tick lint's PARENT regex needs a bold name (`**name**`) on the parent line. Entries whose id is only in backticks, such as `new-148-tiled-lights-binned` (line 34), are not checked by the tick lint. Whether this is intended is not stated.
18. **Reservation of the `[->current<-]` queue marker.** `queue.md` section 1 uses `[~]` for running and `[->current<-]` for the position. The todo file has no equivalent. Not a conflict, but the two files use different markers for "running".
19. **Recorder and ideas without a `run-` child.** Entries such as `table-vs-live-occlusion` (E3) receive the RESULT on the parent. The files give no rule for when a run needs its own child. Manual choice.
20. **Owner-gated list is a snapshot.** `owner_gated_groups_2026-11-18.md` lists 121 entries and says "Now ticked `[x]` in todo.md: 0". Later ticks will make the count stale. The file is a dated audit, not a live list.
21. **Dependency graph text.** `todo.md` line 801 says the prose critical path is "SUPERSEDED — kept for history only" and points to a 2026-10-06 note. The generated block at line 810 is the one the drift check reads. Not a conflict, but two critical paths exist in the file.
22. **Lines and counts move.** Every number in this chapter is from 2026-11-19 (checked that day; before that, 2026-11-18). Re-count before quoting.

## Review notes by the main session (2026-11-18)

- The mis-targeting risk of `tools/runq/record_verdict.py` is not only a reading of the code. It happened on
  2026-11-17: recording idea 122's result overwrote the todo entry of idea 125's run. The entry was restored from
  a saved copy and 122's result was added to its own entry. Since then a copy of `.ignore/todo/todo.md` is taken
  before the tool runs and the changed line is checked afterwards (`git diff -U0 -- .ignore/todo/todo.md`).
