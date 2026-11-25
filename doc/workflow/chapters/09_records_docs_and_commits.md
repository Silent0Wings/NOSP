# Chapter 9: where everything is written down (records, docs, graph, commits)

## 1. Purpose

This chapter says where every result, decision, rule and generated page of the NOSP playground is written, in which order the records are made after a run, and how a new idea is registered. It also gives the commit rules and the checks that close a run and a session. A run is not finished when its verdict file exists. It is finished when its six bookkeeping records are written, the generated pages and the idea graph are rebuilt, the lints pass, and the commit is made. Nothing in this chapter runs a flow. All of it is bookkeeping, and most of it can be done in seconds.

Two rules shape everything below. First, the owner's decisions are the source of truth for every judgement. Second, the tools only copy numbers from files; they never decide a cause, a drop or a rest. Those are written by the main session.

Terms follow `doc/workflow/WORKFLOW.md` (section 10, Glossary). "Main session" means the one agent that owns the repository, runs builds and tests, edits the trackers and commits. "Worker" means a subagent that edits files only and never runs git.

---

## 2. The map

### 2.1 The record flow after one full run

```mermaid
flowchart TD
    A["Full run ends: verdict.json, hardware_run.md, summary"] --> B["lanes.py: record_verdict.py --dry-run"]
    B --> C["Draft stored: tools/runq/state/records/IDEA.txt"]
    A --> D["lanes.py: failure_audit.py writes failure_audit.md and .json"]
    D --> E{"FAIL, INCOMPLETE, BLOCKED, ERROR, UNKNOWN or any flag?"}
    E -- yes --> F["state/AUDIT_PENDING.json: lane A waits"]
    F --> G["Read-only agent audit, read by the main session"]
    G --> H["Main session writes the audit item and the decision"]
    E -- no --> I["Main session reads the draft"]
    H --> I
    C --> I
    I --> J["record_verdict.py IDEA (apply)"]
    J --> K["Six targets written (section 3.A)"]
    K --> L["build_idea_lineage.py, then build_ideas_docs.py: both run by themselves when something was added"]
    L --> M["Main session: check with build_idea_lineage.py --check (needed after a --no-docs record)"]
    M --> N["Main session: queue.md and todo.md checked by hand"]
    N --> O["Lints: ideas_docs, winning_ideas, todo ticks, queue ids"]
    O --> P{"Clean full-run PASS?"}
    P -- yes --> Q["graduate_idea.py, then catalog graduated key"]
    P -- no --> R["Reported to the owner first"]
    Q --> S["Commit: title only, main session"]
    R --> S
    O --> S
```

Source for the order: `tools/runq/lanes.py` (scheduler: after a full window ends it calls `self.record(it.idea)` and then `self.audit_gate(it.idea, "full")`); `tools/runq/record_verdict.py` (module docstring, the six targets); `tools/runq/failure_audit.py` (module docstring). `record_verdict.py` runs `build_idea_lineage.py` and then `build_ideas_docs.py` itself when it adds something (its `main()`); see rule R-12 in section 6.

### 2.2 How the generated pages are built

```mermaid
flowchart LR
    CAT["doc/ideas/catalog.json (hand-written)"] --> BID["tools/docs/build_ideas_docs.py"]
    FLOW["playground/NN/scripts/run_flow.py (Pipeline, GateSpec)"] --> BID
    VER["playground/_output/NN/full/verdict.json"] --> BID
    SNAP["doc/ideas/integrity_snapshot.json"] --> BID
    PLN["plan files in .ignore/implementation"] --> BID
    BID --> IDX["doc/ideas/README.md (whole file)"]
    BID --> CARD["playground/NN/README.md (card between markers)"]
    BID --> AGT[".agents/AGENTS.md (idea-paths block)"]
    CAT --> BIL["tools/docs/build_idea_lineage.py"]
    VER --> BIL
    BIL --> LJS["doc/ideas/lineage.json"]
    BIL --> LMD["doc/ideas/LINEAGE.md"]
    BIL --> LPU["doc/ideas/lineage.puml"]
    CAT --> GRD["tools/docs/graduate_idea.py (reads winning_ideas)"]
    GRD --> WIN["winning_ideas/ (frozen copies)"]
```

### 2.3 Registering a new idea

```mermaid
flowchart TD
    A["Plan: .ignore/implementation/plan_NAME.md (gate, sections)"] --> B["Backlog entry in .ignore/todo/todo.md with **Playground:** line"]
    B --> C["Folder playground/NN_name/ with README.md, scripts/run_flow.py"]
    C --> D["Catalog entry in doc/ideas/catalog.json (one line per idea)"]
    D --> E["build_ideas_docs.py: index, card, AGENTS.md list"]
    D --> F["build_idea_lineage.py: parent from the one-line text"]
    E --> G["Queue line in .ignore/todo/queue.md with the same todo id"]
    F --> H["Check the new node's parent in lineage.json"]
    G --> I["Lints: ideas_docs_lint and the lineage lint pass"]
    H --> I
    I --> J["Commit title only, main session"]
```

### 2.4 Graduation of a clean PASS

```mermaid
flowchart TD
    A["Full-run verdict.json: verdict PASS"] --> B{"Clean? tools/runq/graduate_if_clean.py checks section 11 (sibling-winner rule: section 17)"}
    B -- no --> C["Report to the owner first"]
    B -- yes --> D["graduate_idea.py IDEA --evidence TEXT (lanes.py applies it only with --auto-graduate)"]
    D --> E["winning_ideas/IDEA/ copy, GRADUATION.md, MANIFEST.sha256"]
    E --> F["winning_ideas/_output/IDEA/full/ copy, SKIPPED.sha256 if any"]
    F --> G["playground/IDEA/GRADUATED.md marker"]
    G --> H["Catalog: add graduated key (manual)"]
    H --> I["build_ideas_docs.py and lint winning_ideas_lint"]
    I --> J["Owner told afterwards; winner frozen from now on"]
```

### 2.5 Commit and session close
**Commit check before every commit (added 2026-11-19).** Before each `git commit` the main session runs `tools/runq/commit_check.py`. It exits 1, with one `PROBLEM` line each, when a timed run is live (the `timed_lock.py` state), when a staged file is over 20 MB (`--max-mb`), when a staged path is under `.ignore/audit/scratch_` or a heavy data type is staged under `playground/_output`, or when the message has a body or a `Co-Authored-By` line (`--message` or `--message-file`). Exit 2 means git could not be read. The check reads git state and file sizes and changes nothing. The 100 MB host limit is not checked here (`WORKFLOW.md` open point 29). Graph: `GRD_COMMIT_CHECK`, `ACT_COMMIT`.


```mermaid
flowchart TD
    A["Timed run active? (tools/runq/timed_lock.py --check)"] -- yes --> B["Do nothing on the machine: no git, no agents, no builds"]
    A -- no --> C["Records applied, docs built, lints run"]
    C --> D["git status: only the intended files"]
    D --> E["git add of those files; no git add of outputs over 100 MB"]
    E --> F["git commit -m TITLE (title only, no body, no co-author line)"]
    F --> G["Push after each recorded verdict and merged build wave (rules section 15)"]
    G --> H["Closing checks in queue.md section 6"]
    H --> I["Session close checklist (section 8.C)"]
```

---

## 3. Step by step

Every step names who does it, the exact command or file, the inputs, the outputs, the usual time and what goes wrong. The timings below come from code or files. Where no file gives a time, the chapter says so.

### 3.A After one full run: the six records (who: main session; when: after lanes.py has drafted them)

**Step A1. The draft (automatic, by lanes.py).**
- Who: the run queue, lane R.
- Command: `python tools/runq/record_verdict.py IDEA --dry-run`, run by `tools/runq/lanes.py` method `record()` only for a full run.
- Inputs: `playground/_output/IDEA/full/verdict.json`, `playground/_output/IDEA/full/hardware_run.md`, the summary named by the verdict's `report` field (else `full/*/gate_summary.md`).
- Output: the draft text in `tools/runq/state/records/IDEA.txt` (lanes.py creates the folder. In git, only `tools/runq/state/.gitignore` is tracked in that folder, so the draft is not committed). The draft is printed with the status `[would add]`, `[present]` or `[missing]` per target, and the commit title.
- Skipped when: there is no `full/verdict.json` (lanes.py writes "nothing to draft").
- Time: seconds. No flow is run.

**Step A2. Read the draft.**
- Who: main session.
- Check each of the six entries against the run: the verdict word, the numbers, the hardware record word (VALID or INVALID), the file names. The entries are plain sentences built only from the files (`record_verdict.py` functions `metrics_text`, `hardware_text`, `result_text`).
- Also check the planned owner item number (the next free number; see section 4, numbering).
- If a number is wrong, fix the source file (the verdict, the summary or the hardware record) and re-run the dry run. Never edit a target by hand before the tool has written it.

**Step A3. Apply (the only step that writes).**
- Who: main session, in the repository root.
- Command: `tools/training/.venv/Scripts/python.exe -B tools/runq/record_verdict.py IDEA` (add `--mode quick` only for a quick-run record, which the tool allows but the rules do not put in the records; see R-5). Options: `--no-docs` (skip both builds), `--handoff PATH` (repeatable; default: the two handoff copies, section 4.D).
- The tool writes, in this order (order from `record()` in `tools/runq/record_verdict.py`):

| Order | Target | What is written | Idempotency test (skip when present) |
|---|---|---|---|
| 1 | `.ignore/owner_decisions.md` | the next numbered item "Result, idea N (date): LABEL." | a line `N. **Result, idea N ...(date)` that contains the word and the same numbers |
| 2 | `doc/ideas/catalog.json` | the idea's `gate_note` gets a sentence appended (the old text is kept) | the note already holds "WORD DATE" and the same numbers |
| 3 | `.ignore/todo/todo.md` | the idea's `run-...` entry is ticked `[x]` and gets a RESULT line; the old text follows "Was:". When its backlog entry has no `run-...` child, the RESULT goes at the end of that entry's line. | a line with "RESULT DATE" and the word and numbers |
| 4 | the idea's plan | one bullet appended to its "Execution log" section | a line with the date, "full run" and the word |
| 5 | `02_VERDICTS.md` (both handoff copies) | one table row inserted after the row of the highest lower idea number (the last row when no lower idea is listed) | a row of the same idea with the same word and numbers |
| 6 | `11_STATE_AT_STOP.md` (both handoff copies) | one line "Idea N's full run (DATE): ..." at the end | a line starting with the same key and the same numbers |

- After the writes, if at least one target was added and `--no-docs` is not given, the tool runs `tools/docs/build_idea_lineage.py` and then `tools/docs/build_ideas_docs.py`, each with the venv Python (or `sys.executable` if the venv is missing), and prints each exit code.
- Last line printed: `commit title: idea N: full run LABEL recorded (owner item K)`. The title is a suggestion only. The real commit titles in the log are written by hand (section 10).
- Exit codes of `record_verdict.py`: 0 on success (also when nothing was added); 2 when the verdict file is missing (`FileNotFoundError`), and 2 when a todo id sits on several lines (`AmbiguousEntry`). Missing targets are reported as `missing` and do not stop the run.
- Time: seconds for the records. The docs build afterwards runs one subprocess per catalog idea (`read_gate` in `build_ideas_docs.py`, timeout 180 s each), so the whole build can take minutes.

**Step A4. Check that the right todo line changed.** (See section 9, mistake M-2.)
- `grep -n "run-IDEA-SLUG" .ignore/todo/todo.md` and confirm that the ticked line is the one under the idea's own backlog entry.
- `git diff -- .ignore/todo/todo.md`: only the one line should change (plus the line of any other entry the tool touched, which must be none).

**Step A5. Lineage files (check, by the main session).**
- Command: `tools/training/.venv/Scripts/python.exe -B tools/docs/build_idea_lineage.py`.
- Why: each node's `status` comes from `playground/_output/IDEA/full/verdict.json` (`status()` in `tools/docs/build_idea_lineage.py`). A new verdict therefore changes `lineage.json`, `LINEAGE.md` and `lineage.puml`, and `tests/lint/test_idea_lineage.py` then fails with "stale" if nothing rebuilds it. The record tool rebuilds it when it adds something (step A3); run the build by hand only after a `--no-docs` record. See R-12 and open point OP-5.
- Check: `python -B tools/docs/build_idea_lineage.py --check` prints "up to date" or "stale: ...".

**Step A6. Queue and owner reading (manual).**
- Move the idea's queue line in `.ignore/todo/queue.md` from "Runs waiting" or "Running now" to "Done today", with the verdict and the item number (the queue's own legend: `[x]` done, `[!]` stopped, `[ ]` waiting, `[~]` running).
- If the run needs a reading (why it passed or failed, and whether it is a win), write it as a separate owner item "Reading of idea N's PASS/FAIL (date, main session)" (section 3.C). The record tool never writes a reading; the draft says "the reading is the main session's".

**Step A7. Audit of a FAIL, INCOMPLETE, BLOCKED or flagged run (only when `needs_agent_audit` is true).** See section 3.D.

**Step A8. Lints.** See section 5 and the checklist in section 8.A.

**Step A9. Commit.** See section 3.I.

---

### 3.B Rebuilding the generated pages (who: main session; when: after any catalog, verdict, gate or README-card change)

**Step B1. Docs build.**
- Command: `tools/training/.venv/Scripts/python.exe -B tools/docs/build_ideas_docs.py`.
- Options: `--check` (write nothing; exit 1 when a generated file is stale); `--refresh-integrity` (first re-runs `playground/_shared/integrity.py` with `--json` and rewrites `doc/ideas/integrity_snapshot.json`; takes minutes, per the file's docstring).
- What it writes (only when the text differs): `doc/ideas/README.md`, the card of every idea README (except `card_deferred` ideas), `.agents/AGENTS.md` (the idea-paths block). It prints `wrote: PATH` or `stale: PATH` per file and a summary line `build_ideas_docs: N ideas, K file(s) written|stale`.
- Exit: 0, or 1 with `--check` when a file is stale.

**Step B2. Lineage build.**
- Command: `tools/training/.venv/Scripts/python.exe -B tools/docs/build_idea_lineage.py` (writes `lineage.json`, `LINEAGE.md`, `lineage.puml`). `--check` reports `stale` and exits 1.
- The script is stdlib only (its docstring). The venv is not needed, but the PLAYGROUND_RULES text names the venv path, so use it.

**Step B3. Lints.** `tests/lint/test_ideas_docs.py`, `tests/lint/test_idea_lineage.py` (section 5).

**Step B4. Render check (optional).** `java -jar .agents/skills/plantuml/plantuml-mit-1.2026.5.jar -tsvg doc/ideas/lineage.puml` renders the PlantUML graph (the PUML header comment, `tools/docs/build_idea_lineage.py` `plantuml()`). The jar is tracked in the repository under `.agents/skills/plantuml/`. Java was not checked on this machine, so the step stays manual.

---

### 3.C Recording an owner decision, an audit, a rule, an at-rest decision (who: main session)

**C1. The owner decision item (`.ignore/owner_decisions.md`).**
- Numbering: the next item is the highest number at the start of a line (`^(\d+)\. `, `ITEM_RE` in `record_verdict.py`) plus one. At the time of this review (2026-11-19) the highest item is 155, so the next is 156. Items written by hand may use letters ("40a", "40e" in the handoff); those are not counted by the tool.
- Structure: a heading "## Owner decisions, round N (DATE): TOPIC" or "## Round N (DATE)" starts a round. Items are numbered lines inside a round. Bullets under "## Next forced rebuild queue" are not numbered.
- Each item starts with a bold label, then the text. The kinds in use are in section 4.C.
- Never edit an old item to change its meaning; add a new item that refers to the old number ("Item 71 answered ...", "Item 65 revised ...").

**C2. Audit result.**
- Files: the agent audit's text goes to `.ignore/audit/` with a dated name (section 4.E). The numbers are checked against the run's own files (`verdict.json`, `state.json`, `failure_audit.json`).
- Owner item: "Audit, idea N (DATE): cause CAUSE; decision DROP | REITERATE | RE-RUN ONLY." The cause is one of the words in `CAUSES` in `tools/runq/failure_audit.py` (`inference`, `search`, `traversal`, `complexity`, `training_data`, `gate_baseline`, `harness_bug`, `no_headroom`, `external`, `other`). The decision is one of DROP, REITERATE, RE-RUN ONLY (item 76).
- Queue: the idea moves to a line in the queue's "Records to correct" section if its old record must be read differently (item 115 example in section 7).
- Todo: the todo entry gets its result (the audit decision in words) or a new entry for the re-run.
- The pending file `tools/runq/state/AUDIT_PENDING.json` is deleted by the main session when the audit is done (lanes.py waits while it exists; `failure_audit_flow.md` section 2).

**C3. Owner choice by multiple choice.**
- The question and the options are written as the owner answered them. The item holds the answer letter or words, the date, and the effect ("(a) ... yes, build only").
- An unanswered question is not a yes. The recommended option is taken only where the memory rule for multiple choice allows it. For winning ideas, no answer is never a yes (rule R-7).

**C4. Owner rule (standing rule).**
- An owner item "Owner rule (DATE): TITLE." with the rule in plain words.
- The same rule is written into every place that binds workers: `.agents/AGENTS.md`, `playground/PLAYGROUND_RULES.md` (the section number is named in the item), every `.agents/*_prompt.md` that carries the repo rules, `.ignore/todo/todo.md` and `.ignore/todo/queue.md` (item 112 is the model: "Written into `.agents/AGENTS.md`, `playground/PLAYGROUND_RULES.md` (section 13), every `.agents/*_prompt.md`, `.ignore/todo/todo.md` and `.ignore/todo/queue.md`").

**C5. At-rest decision (an idea with no room to win).**
- Source of the rule: `playground/PLAYGROUND_RULES.md` section 14: a pre-check that states the room in percent; under about 2 % the idea is not queued.
- Records: (1) the queue line in `queue.md` section 1 "AT REST (owner ..., DATE): ..." with the todo id; (2) an owner item (the answer, for example item 124 part (b)); (3) the todo entry's status. If a variant was started, its folder moves to `.ignore/parked/DATE/IDEA_NAME/` (example: `.ignore/parked/2026-11-18/151_frustum_early_stop_gpu_network/`). A parked folder is not a playground folder and gets no catalog entry.
- The catalog has no field for "at rest"; `record_verdict.py` writes nothing for it.

**C6. Graduation.** See section 3.H. The owner item is "Graduation, ideas N and M (DATE; owner: ...)" in item 116 form.

**C7. A reading of a result** (the main session's reading, not the tool's): "Reading of idea N's PASS (DATE, main session; no flags, no agent audit): ..." (items 91, 96, 102 are examples). It names the baseline, whether the decision cost was counted, and whether the result is a win or a PASS by the rule only.

**C8. Build record.** "Builds, ideas N, M (DATE; ...): each built by one worker in its own new folder, build only (no flow run ...). Checked by the main session: ..." (item 119 is the model). Build records state tests passed, integrity status and what was not run.

**C9. Sweep record.** "todo.md sweep (DATE ...)" with the counts and the TSV file path (item 118; table in `.ignore/audit/todo_sweep_2026-11-17.tsv`).

### 3.D Audit of a run (who: read-only agent, then main session)

1. `failure_audit.py` writes `failure_audit.md` and `failure_audit.json` next to the run's records (automatic; `write_audit` in `tools/runq/failure_audit.py`). Exit is 0 when the records are readable, 2 when not. If the run folder holds a `breakdown.json` (written by `tools/runq/breakdown.py`), the report prints its table first. A possible gain under 2 % (`NO_HEADROOM_PCT`) is "no headroom".
2. When `needs_agent_audit` is true (FAIL, INCOMPLETE, BLOCKED, ERROR, UNKNOWN, or any flag), lanes.py writes `tools/runq/state/AUDIT_PENDING.json` and pauses lane A between runs (never during a timed stage).
3. A read-only agent audits the run. The main session spot-checks the numbers it cites against the run files (items 86, 93, 99 say so).
4. The audit's text is saved in `.ignore/audit/` (section 4.E). The owner item records cause and decision (section 3.C2).
5. The main session deletes `AUDIT_PENDING.json`. The queue resumes.

### 3.F Registering a new idea (who: main session; the ordered steps)

1. **Plan.** Write `.ignore/implementation/plan_<feature>.md`. Give it the sections that the existing plans use: the design, the arms, the data, the gate (declared before any run), the pre-check, "Not verified yet", "To settle with the owner" (see `plan_gpu_resident_visibility.md` for a full example with sections 1 to 13). Add an "Execution log" section (the record tool appends to it; if the section is missing, `plan_log()` adds one at the end of the file).
2. **Backlog entry.** Add an entry to `.ignore/todo/todo.md` with a key (for example `all-gpu-learned-visibility`). Include a `**Playground:** \`playground/NN_name/\`` line (rule 7 of `PLAYGROUND_RULES.md`). Each key in the catalog's `backlog` list must appear in `todo.md` (`test_backlog_keys_exist`).
3. **Folder.** Create `playground/NN_name/` with `README.md` (keep the "# NN_name" title line; the card goes after it), `scripts/run_flow.py` (the declared `Pipeline` and `GateSpec`), `configs/`, `cpp/` if needed, `tests/`, `run_all.bat`. The card is generated later; do not write the card by hand.
4. **Catalog entry.** Add one JSON object on one line to `doc/ideas/catalog.json` `ideas` (fields in section 4.A). The lint requires `abstract` of at least 150 characters, at least one `plans` file that exists in `.ignore/implementation/`, and at least one `backlog` key that appears in `todo.md`.
5. **Queue line.** Add a line to `.ignore/todo/queue.md` with the same todo id, in execution order (rule from the queue's header and the memory note on todo and queue files).
6. **Docs.** `tools/training/.venv/Scripts/python.exe -B tools/docs/build_ideas_docs.py` (creates the card, adds the index row and the AGENTS.md path).
7. **Graph.** `tools/training/.venv/Scripts/python.exe -B tools/docs/build_idea_lineage.py`. Open `doc/ideas/lineage.json`, find the node, and check `parent`, `parents`, `parent_source` and `builds_on` (section 4.F explains the rule). If the wrong parent was picked, change the wording of `one_line` in the catalog and run steps 6 and 7 again. Never edit the generated files.
8. **Lints.** `tests/lint/test_ideas_docs.py` (`ideas_docs_lint` in CTest) and `tests/lint/test_idea_lineage.py`.
9. **Commit.** One commit: the folder, the catalog, the plan, the todo entry, the queue line, the regenerated index and cards, the AGENTS.md block, the three graph files and LINEAGE.md. Title only (section 3.I).

Family choice: pick one of the seven families in section 4.B. A new family needs a catalog `families` entry with `id`, `title` and `intro`. The lint checks that every idea's family is listed (`test_entries_are_complete`). The files read do not say who may add a family.

### 3.G Variant versus root

- A **variant** names its parent in the first words of its `one_line` (`Idea 99 rebuilt so ...`, `Idea 96's GPU gain ...`, `Ideas 71 and 131 combined: ...`). Several earlier ideas named there make several parents; the first is the main line (`PLAYGROUND_RULES.md` section 12).
- A **root** names no earlier idea in `one_line`. Its plan says it is a root.
- Ideas that are only reused go in the abstract. They become "builds-on" links (`build_idea_lineage.py`, `MENTION` and `LINEAGE_CUE`).

### 3.H Graduating a clean PASS (who: main session; owner told afterwards)

1. Check it is clean (section 6, R-8): full run, PASS, every cost counted, hardware record VALID, integrity not BROKEN, no reported arm faster than the gated one. `tools/runq/graduate_if_clean.py IDEA` (no `--apply`: it writes nothing) prints each point as PASS, FAIL or NOTE. Its arms check reads the verdict's `unearned` field. The sibling rule of section 17 (a faster arm that is a winner of the same family) is for the main session to apply.
2. If it is not clean, report to the owner first and stop.
3. Command: `tools/training/.venv/Scripts/python.exe -B tools/docs/graduate_idea.py IDEA --evidence "TEXT" [--confirms OTHER] [--confirmed-by OTHER] [--depends-on IDEA ...] [--owner-override "REASON"] [--skip-output 06_weights]`.
   - `--evidence` is required. The text states the confirming result.
   - `--owner-override` is only for a BROKEN integrity mark, and only with the owner's recorded reason. It is written into `GRADUATION.md` ("Owner override: ...").
   - `--skip-output NAME` leaves a top-level folder of the full run out of the copy. Its file hashes go to `SKIPPED.sha256`. Used for the 396 MB weights of idea 125 (`06_weights/`, 81 files).
4. The script refuses (`SystemExit`) when: the full verdict is not PASS; the integrity summary starts with BROKEN and no override is given; the copy folder already exists (a graduated copy is frozen); a `--skip-output` name is not a folder of the full run.
5. It writes: `winning_ideas/IDEA/` (copy of the playground folder without `__pycache__` and `.pyc`), `winning_ideas/_output/IDEA/full/` (copy of the full run, minus skipped folders), `winning_ideas/IDEA/GRADUATION.md`, `winning_ideas/IDEA/MANIFEST.sha256` (LF line endings, `sha256sum` format), `winning_ideas/IDEA/SKIPPED.sha256` (only when something was skipped), and `playground/IDEA/GRADUATED.md`.
6. Manual: add `"graduated": "winning_ideas/IDEA/"` to the idea's catalog line (the lint `test_catalog_agrees` checks the list of graduated ideas against the folders).
7. Manual: `tools/training/.venv/Scripts/python.exe -B tools/docs/build_ideas_docs.py` (the card gets a "Graduated" link; the index gets the "graduated" link). Then `tests/lint/test_winning_ideas.py`.
8. Manual: the owner item "Graduation, idea N (DATE; owner: ...)" (item 116 form), and the idea's queue line moved to "Done today".
9. Tell the owner afterwards, in the reply, what was graduated and with which evidence (rule R-8).

### 3.I Committing and pushing (who: main session only)

1. Confirm no timed run is active: `python tools/runq/timed_lock.py --check` (exit 0: free; exit 3: a live timed run holds the lock). Section 15 of `PLAYGROUND_RULES.md` and R-10 forbid commits, agents and repo file changes during the timed stage.
2. `git status` and check that only the intended files are staged. Check the size of every staged file (nothing over 100 MB). The repository has many untracked and modified run outputs; do not add them by reflex (section 7).
3. `git add` the named paths. Do not add `build-variants/`, `.dsh/sessions/`, `.ignore/training_runs/` (all ignored by `.gitignore`), heavy data under `playground/_output` (`*.bin`, `*.npz`, `*.onnx` and others, `.gitignore` lines 136-146; the `.bin` files already tracked stay tracked), `/.ignore/audit/scratch_*/` (line 152), or any file over 100 MB.
4. `git commit -m "TITLE"`. One line. No body. No `Co-Authored-By` line (rule R-1).
5. Push after each recorded verdict and after each merged build wave (`PLAYGROUND_RULES.md` section 15; open point OP-3).
6. Verification is the local check set (section 5), run by hand and reported with the compiler used. Do not wait for, or check, a GitHub CI job (rule R-2).
7. Only the main session commits. Workers may not run `git add`, `git commit`, `git push`, `git checkout`, `git branch`, `git merge` or any other command that changes git state (`.agents/parallel_prompt.md` lines 15-22 and 189). Workers leave their changes as uncommitted files.

### 3.J Closing a run (who: main session)

See the checklist in section 8.A.

### 3.K Closing a session (who: main session)

See the checklist in section 8.C.

---

## 4. Reference tables

### 4.A Catalog fields (`doc/ideas/catalog.json`, top-level keys `families` and `ideas`)

| Field | Type | Required | Used by | Meaning |
|---|---|---|---|---|
| `id` | string | yes | everything | the playground folder name, `NN_snake_name` (the index and the lint match it to a folder) |
| `family` | string | yes | index sections, lineage package, `test_entries_are_complete` | one of the seven family ids in 4.B |
| `one_line` | string | yes | index "What it tests" column; lineage parent rule (names of earlier ideas); lineage summary | one sentence; the first words name the parent when the idea is a variant |
| `abstract` | string | yes, at least 150 characters | card "Abstract:"; lineage summary (first sentence); lineage builds-on rule | the paragraph that explains the idea |
| `plans` | list of file names | yes, at least one | card "Plan:"; index "Plan" column (first entry); lineage plan rule (first entry, opening 40 lines); record tool plan log (first existing file) | file names inside `.ignore/implementation/` |
| `backlog` | list of keys | yes, at least one | card "Backlog:"; record tool todo tick | keys that appear in `.ignore/todo/todo.md` |
| `gate_note` | string | no (139 of 161 have one) | card "Note:"; record tool appends to it | free text with the gate, its date and the results |
| `graduated` | string | no (17 ideas) | card "Graduated:" link; index status suffix; `test_winning_ideas.py` `test_catalog_agrees` | `winning_ideas/IDEA/` |
| `plan_note` | string | no (8 ideas) | card "Plan note:" | text under the plan link |
| `card_deferred` | boolean | no (none set now) | `build_ideas_docs.py` skips the card; lint skips the card test | set only while another session holds the idea (`AGENTS.md` rule 9) |

Source: `tools/docs/build_ideas_docs.py` (`render_card`, `render_links`, `render_index`); `tools/docs/build_idea_lineage.py` (`build`); `tests/lint/test_ideas_docs.py` (class `Catalog`).

Counts at the time of the 2026-11-19 review: 161 entries; 161 playground folders matching `\d{2,3}_`; catalog top-level keys are `families` and `ideas` only.

### 4.B Families (`families[].id`, count of ideas)

| id | Title (from the catalog) | Ideas |
|---|---|---|
| `culling` | Occlusion and culling | 61 |
| `gradient` | Partitioner gradient and structure selection | 39 |
| `predictors` | View-conditioned predictors | 23 |
| `splits` | Root splits and split families | 13 |
| `hdc` | Model 1 on the high-depth-complexity mesh | 10 |
| `knn` | kNN and the early CPU onion | 9 |
| `path` | Paths and scene-start buckets | 6 |

Total 161 (counted from `doc/ideas/catalog.json` on 2026-11-19). Each family has an `intro` text; the index prints it above its table.

### 4.C Owner decision item kinds (`.ignore/owner_decisions.md`)

| Kind | Label form in the item | Example item (number) | Written by |
|---|---|---|---|
| Result | `**Result, idea N (DATE): LABEL.**` | 90 (idea 145, PASS 3/3) | `record_verdict.py` (draft text ends "the reading is the main session's") |
| Reading | `**Reading of idea N's PASS (DATE, main session; ...)**` | 91, 102 | main session |
| Audit | `**Audit, idea N (DATE): cause CAUSE; decision DROP.**` | 86 | main session, after a read-only agent audit |
| Rule | `**Owner rule (DATE): TITLE.**` | 112, 113, 114 | main session (owner's words paraphrased) |
| Multiple choice answers | `**Owner's answers by multiple choice ... (DATE)**` with letters (a), (b) ... | 122 | main session |
| Choice (single) | `**Owner choice (DATE): ...**` | 87 | main session |
| Build record | `**Builds, ideas N, M (DATE; ...)**` | 119 | main session |
| Sweep record | `**todo.md sweep (DATE; ...)**` | 118 | main session |
| Graduation | `**Graduation, ideas N and M (DATE; ...)**` | 116 | main session with `graduate_idea.py` |
| Stop / hold | `**Idea N stopped; owner's order: ...**` | 123 | main session |

Round headings: `## Owner decisions, round N (DATE): TOPIC` (rounds 1 to 51 use "## Round N (DATE)" or "## Owner decisions, round N ..."). Numbering: column-0 integers, next = max + 1.

### 4.D Handoff copies (two folders, the same table files)

| File | Location | Holds | Updated by |
|---|---|---|---|
| `02_VERDICTS.md` | `.ignore/context/handoff_2026-11-15/` and the home-folder copy outside the repository (`HOME_HANDOFF` in `record_verdict.py`) | a table: idea, verdict, numbers, record, cause, owner item | `verdict_row()` in `record_verdict.py`; earlier by hand |
| `11_STATE_AT_STOP.md` | same two folders | "State at stop" header, then one line per full run at the end | `state_note()` in `record_verdict.py`; earlier by hand |
| `01_START_HERE.md` ... `10_OPEN_QUESTIONS.md` | same folders | the handoff pack of 2026-11-15 (start, verdicts, queue, owner decisions, rules, tools, checklist, ideas 127-134, findings, open questions) | not updated by the tools |

The two copies were identical at the time of writing (compared by content). The tool writes to both each time (default `--handoff`). The home-folder copy is outside the repository; it is the copy the notes point to (`handoff-2026-11-15` note).

### 4.E Audit and report files

| Path | Kind | Written by |
|---|---|---|
| `playground/_output/IDEA/full/failure_audit.md` and `.json` | automatic first-pass report (flags, time by category, first-guess cause, `needs_agent_audit`) | `failure_audit.py` |
| `playground/_output/IDEA/full/hardware_run.md` and `.json` | measured-run record (VALID / INVALID, load samples) | the run wrapper (the brief names `tools/bench/run_measured.py`; it was not read for this chapter) |
| `.ignore/audit/audit_YYYY-MM-DD_HHMMSS.md` (and `_code`, `_cpp`, `_data`, `_gfx`, `_infer`, `_model`, `_train` suffixes) | a batch of read-only audits, split by area | agents, copied by the main session |
| `.ignore/audit/audit_inference_ideas_DATE.md`, `audit_onion_DATE.md`, `fairness_implementation_audit_DATE.md`, `prerun_audit_*`, `strict_guard_audit_*`, `owner_gated_groups_*`, `gpu_inference_sweep_*` (.md and .tsv) | topic audits | main session |
| `.ignore/audit/todo_sweep_2026-11-17.tsv` | table of the todo sweep: line, id, class, grade, evidence | main session (item 118) |
| `tools/runq/state/AUDIT_PENDING.json` | pause marker; lane A waits while it exists | `lanes.py` |
| `tools/runq/state/records/IDEA.txt` | the record draft (dry run) | `lanes.py` |
| `tools/runq/state/lanes.log`, `boxes/`, `hashes.json` | run queue log, box logs, tool hashes (untracked except `tools/runq/state/.gitignore`) | `lanes.py` |

Dated names: `YYYY-MM-DD` in the file name. The `_HHMMSS` suffix is part of the name; how it is set was not read.

### 4.F The lineage rules (`tools/docs/build_idea_lineage.py`)

| Constant or rule | Value | Meaning |
|---|---|---|
| `MENTION` regex | `\bideas?\s+(\d{1,3})(?:(?:\s*,\s*\|\s+and\s+\|\s*-\s*\|\s+to\s+)(\d{1,3}))*` | numbers named as "idea N", "ideas N and M", "ideas N-M" (a range counts its two ends only) |
| `LINEAGE_CUE` regex | `variant of`, `extends`, `extending`, `iteration on`, `iterated from`, `follow-up to/of/on`, `successor to/of`, `redo of`, `rebuilt from`, `copy of`, `based on` | used only in the first 40 lines of the plan file |
| `first_sentence` limit | 260 characters | the second sentence of a node summary |
| `status()` | full verdict word; PASS with "unearned" in the detail or note gives `PASS (unearned)`; INCOMPLETE with "blocked" in detail gives `BLOCKED`; no full verdict gives `BLOCKED (before any run)` (gate note has "blocked" and "before any run") or `not run` | status column |
| parent rule | the first earlier idea named in `one_line`, else the first named in `abstract`, else after a lineage cue in the plan, else none (root) | `parent` |
| `builds_on` | every other earlier idea named in `one_line` or `abstract` | builds-on edges |
| counts at the time of the 2026-11-19 review | 161 ideas, 51 roots, 125 variant edges, 97 builds-on edges (`lineage.json` `counts`) | |
| status colours | `pass`, `unearned`, `fail`, `blocked`, `notrun` (`STYLE` in the script) | |

Graph node fields in `lineage.json` (schema `nosp-idea-lineage/1`): `id`, `number`, `family`, `summary`, `parent`, `parent_source` (`one_line`, `abstract`, `plan` or `root`), `parents`, `builds_on`, `status`, `plans`, `backlog`, `children`. Edges: `from`, `to`, `kind` (`variant` or `builds_on`). Top-level: `roots`, `counts`, `rules`, `source`.

### 4.G Card markers and generated parts

| Marker | Where | Generated part |
|---|---|---|
| `<!-- idea-card:start (generated by tools/docs/build_ideas_docs.py; edit doc/ideas/catalog.json) -->` ... `<!-- idea-card:end -->` | every `playground/NN_*/README.md` | the whole card: abstract, current status, integrity check, a note that text below the card may be older, formal declaration (from the flow's code), gate note, links (folder, graduated, document, flow, plan, plan note, backlog), and the link to the index |
| first `# ` line of the README | before the card | not generated; the card goes right after it. The viewer reads the first `# ` line as the idea's name; the lint `test_every_idea_has_one_card_after_its_title` checks it |
| text outside the markers | the rest of each README | hand-written; never touched by the generator |
| `# NOSP research ideas` and the comment `<!-- Generated by tools/docs/build_ideas_docs.py from doc/ideas/catalog.json. Do not edit by hand. -->` | `doc/ideas/README.md` | the whole file |
| `<!-- idea-paths:start -->` ... `<!-- idea-paths:end -->` | `.agents/AGENTS.md` | the sorted list of `playground/NN/` paths; the file must contain exactly one such block |
| `<!-- idea-docs-footer -->` | the agent prompts in `.agents/` (`audit_prompt`, `bugfix_prompt`, `debug`, `dependencies`, `execute_prompt`, `grade_prompt`, `loop_prompt`, `parallel_prompt`, `plan_prompt`) | not generated; the lint checks that the footer is present when the file exists |
| `# Idea lineage ...` and `<!-- generated by tools/docs/build_idea_lineage.py ... do not edit by hand -->` | `doc/ideas/LINEAGE.md` | the whole file |
| `@startuml idea_lineage` and `' generated by ...; do not edit` | `doc/ideas/lineage.puml` | the whole file |

Card status text: "Current status" comes from `status_of()` in `build_ideas_docs.py`: full verdict first ("**VERDICT** (N/M units, full run DATE)"), then "Not implemented" (no `scripts/run_flow.py`), then "Quick smoke run only" (wording: "never a verdict"), then "Not run".

Integrity text: from `doc/ideas/integrity_snapshot.json`, which holds `checked` (a date) and `ideas` (summary per idea). See open point OP-1.

### 4.H Tracker syntax (todo, queue, plan)

| Thing | Form | Source |
|---|---|---|
| todo entry (top level) | `- [ ] ` / `- [x] ` then bold id or code id, then text | `TODO_BOX_RE`, `PARENT` regex in lint |
| run entry | `` `run-<slug>` `` in a box line, indented under its backlog entry | `TODO_RUN_RE` in `record_verdict.py` |
| RESULT line | `RESULT DATE: **LABEL** (hardware record WORD): metrics; owner_decisions item N.` | `todo_tick()` |
| queue status | `[ ]` waiting, `[~]` running, `[x]` done, `[!]` stopped; `[->current<-]` marks the place | `queue.md` legend |
| queue reference | `(todo: ID)`; placeholder `(todo: pending)`; `(todo: ...)` legend | `REF` regex in `test_queue_todo_ids.py` |
| queue sections | 1 Running now; 2 At the pause after 122; 3 Builds waiting; 4 Runs waiting; 5 Records to correct; 6 End of queue; 7 Done today | `queue.md` headings |
| plan log | `## Execution log` heading, then bullets `- DATE (tools/runq/record_verdict.py): full run LABEL: metrics. Hardware record WORD. owner_decisions item N.` | `plan_log()` |
| plan sections (example, `plan_gpu_resident_visibility.md`) | 1 owner's design, 2 arms, 3 data, 4 GPU buffers, 5 passes per frame, 6 cache keys, 7 model, 8 what is counted, 9 gate, 10 pre-check, 11 simplified design, 12 not verified yet, 13 to settle with the owner | file headings |

### 4.I Record targets and their constants (`tools/runq/record_verdict.py`)

| Constant or function | Value or behaviour | Line (approx.) |
|---|---|---|
| `HOME_HANDOFF` | the home-folder handoff copy, an absolute path outside the repository | line 38 |
| `UNKNOWN` | the text "unknown" where a value is missing | line 39 |
| `fmt` | 4 decimals for 0.001 up to 10; otherwise 4 significant digits; integers as they are | line 45 |
| `pct` | load percentage as written, `:g` format (27.9, 8) | line 94 |
| `ranges` | `[7, 8, 9, 10, 15]` becomes `7-10, 15` | line 77 |
| `parse_hardware` | reads `# Measured run: VALID|INVALID`, `- started ...`, the row `| P4 load (during) |` with `(limit N %`, and the load samples | lines 147-177 |
| `stage_at` | the flow stage that finished after a load sample | lines 180-190 |
| `same_run` | true when a record line contains one of the run's number forms (4 decimals, 4 significant digits, plus 2 decimals in tables) as a whole number | lines 298-301 |
| `ITEM_RE` | `^(\d+)\. ` | line 381 |
| `TODO_RUN_RE` | `^(\s*)- \[([ x])\] (.*?)`(run-[^`]+)`:?\s*(.*)$` | line 450 |
| `TODO_BOX_RE` | `^(\s*)- \[([ x])\] ` | line 451 |
| `number_forms` | key metrics (first 4) in several forms | lines 288-296 |
| `commit_title` | `idea N: MODE run LABEL recorded (owner item K)` | line 659 |
| `TextFile` | keeps the file's own line endings (CRLF or LF) | lines 107-127 |
| exit codes | 0; 2 on missing `verdict.json` | lines 663-697 (`main`) |
| flags | `--dry-run`, `--mode full|quick` (default full), `--no-docs`, `--repo PATH`, `--handoff PATH` (repeatable) | lines 665-670 (`main`) |

Labels: `result_text()` gives `PASS 3/3` or `FAIL 0/3` for PASS and FAIL; for other words the label is `WORD (first detail clause)`; an INCOMPLETE with a detail starting "BLOCKED" gets `, BLOCKED` in its label (`Run.label`).

### 4.J Verdict words and exit codes

| Word | Meaning in the records | Source |
|---|---|---|
| `PASS` | the gate held | `PLAYGROUND_RULES.md` section 3 |
| `FAIL` | the gate did not hold | same |
| `INCOMPLETE` | the run stopped before the gate could be read (the records say BLOCKED when a guard stopped it) | same; `record_verdict.py` `Run.label` |
| `NOT_IMPLEMENTED` | no flow | same |
| `ERROR` | a stage crashed (the engine writes it) | same |
| `PASS (unearned)` (lineage) | PASS where the run itself marks it UNEARNED | `build_idea_lineage.py` `status()` |
| `BLOCKED` (lineage, card) | a guard stopped the idea | `status()` |

Run exit codes (from `tools/runq/lanes.py`, `OK_QUICK_EXITS`): 0 PASS, 3 INCOMPLETE, 4 FAIL count as a finished run; 1 ERROR and 2 environment missing do not. PLAYGROUND_RULES section 3 says verdicts are written for exits 0, 1, 3 and 4, and that exit 2 happens before the flow starts. The exit-code to verdict mapping for 3 and 4 is taken from `lanes.py`; the rules file does not name them.

### 4.K Lints that keep the records consistent

| Test file | CTest name (from `CMakeLists.txt`) | Fails when | Baseline or ratchet |
|---|---|---|---|
| `tests/lint/test_ideas_docs.py` | `ideas_docs_lint` (line 2495, timeout 60) | a playground folder has no catalog entry (and the reverse); an entry is incomplete (family, one_line, abstract under 150 characters, no plan, no backlog key); a plan file is missing; a backlog key is missing from todo.md; a card is missing, duplicated or lacks its title; a card or index link is dead; AGENTS.md list differs; a prompt lacks the footer; a main entry does not link `doc/ideas/README.md` | none |
| `tests/lint/test_idea_lineage.py` | `idea_lineage_lint` (CMakeLists.txt line 2622, timeout 120) | the lineage files are stale against the catalog (`build_idea_lineage.py --check`); a catalog idea is not a node; a parent points to the same or a later idea | none |
| `tests/lint/test_winning_ideas.py` | `winning_ideas_lint` (line 2503, timeout 120) | a copy no longer matches its MANIFEST; the LF rule is broken; a copy lacks GRADUATION.md, verdict or the playground marker; the catalog's graduated list differs from the folders; an unknown folder is in `winning_ideas/_output/`; the graduation tool misbehaves on a fake idea (the lint runs a throwaway copy) | none |
| `tests/lint/test_todo_tick_consistency.py` | `todo_tick_consistency_lint` (CTest registered; timeout 60) | a new ticked parent with open sub-tasks; a baseline line that no longer violates | ratchet: `tests/lint/todo_tick_baseline.txt` (14 lines at the time of writing, including its header line) |
| `tests/lint/test_queue_todo_ids.py` | `queue_todo_ids_lint` (CMakeLists.txt line 2611, timeout 60) | a `(todo: id)` in queue.md names no entry of todo.md | ratchet: `tests/lint/queue_todo_ids_baseline.txt` (2 lines at the time of writing, including its header line) |
| `tests/lint/test_todo_mirror_consistency.py` | `todo_mirror_consistency_lint` | a mirrored entry differs in tick state across backlog files | ratchet: `todo_mirror_baseline.txt` |
| `tests/lint/test_todo_done_when_consistency.py` | `todo_done_when_consistency_lint` | a ticked entry says in its own done-when text that a criterion is UNMET | ratchet: `todo_done_when_baseline.txt` |

Both ratchet lints: the baseline may only shrink. New violations fail. A baseline line that no longer violates also fails, so it must be deleted (`--write-baseline` regenerates it). Source: the docstrings of each file.

### 4.L Other records and files (what they hold)

| Path | Holds | Writer |
|---|---|---|
| `.ignore/todo/todo.md` | the backlog: every task, with its key, status, playground line and RESULT lines | main session; `record_verdict.py` for run entries |
| `.ignore/todo/queue.md` | the ordered queue: running, waiting, builds, records to fix, done today | main session |
| `.ignore/todo/*.md` (other) | sub-category backlog files (mirrored in todo.md) | main session |
| `.ignore/implementation/plan_*.md` | one plan per feature (329 plan files at the time of writing) | main session, workers |
| `.ignore/implementation/failure_audit_flow.md` | how the failure audit works | main session |
| `.ignore/context/goal_YYYY-MM-DD.md`, `resume_YYYY-MM-DD.md` | files named by date (their content was not read for this chapter) | main session |
| `.ignore/context/handoff_2026-11-15/` | the handoff pack (section 4.D) | main session |
| `.ignore/parked/DATE/` | folders of variants stopped at rest | main session |
| `.ignore/owner_decisions.md` | the owner's decisions (section 4.C) | main session |
| `doc/workflow/WORKFLOW.md`, `workflow_graph.json`, `chapters/` | this workflow handbook | main session |
| `doc/ideas/` | catalog, index, lineage, integrity snapshot | tools (section 3.B) |
| `winning_ideas/` | frozen copies (section 3.H) | `graduate_idea.py` |
| `playground/PLAYGROUND_RULES.md` | the binding rules, sections 1 to 17 | main session, owner |
| `.agents/AGENTS.md`, `.agents/*_prompt.md`, `.agents/todo.md` | the instructions for agents; some untracked (see 7) | main session |

---

## 5. What passes and what fails

### 5.1 The record tool

| Situation | Result | Next step |
|---|---|---|
| `full/verdict.json` missing | exit 2 with the message `no verdict.json at ...`; nothing written | the run did not finish; check the run folder and `lanes.log` |
| all six targets present already | every line says `[present]`; nothing written; exit 0 | nothing to do |
| some targets missing | `[missing]` lines; the others are written; exit 0 | write the missing target by hand, then re-run the tool (it skips the present ones) |
| a target file missing (handoff copy, plan) | `missing` with "file not found" (handoff) or "no plan file found for IDEA" | fix the path, re-run |
| a run without key metrics | the number test matches anything with the same word and date (weak check) | check by eye (OP-6) |

### 5.2 The docs build

| Condition | Result |
|---|---|
| `--check` and a generated file differs | prints `stale: PATH`, exit 1 |
| normal run | writes the differing files, prints `wrote: PATH`, exit 0 |
| an idea README has no `# ` title or no card markers | `RuntimeError` (no title) or the card is inserted after the first `# ` line (no markers) |
| an idea's flow cannot be read (`run_flow.py` has no Pipeline) | `RuntimeError: ... cannot read the declared gate` |
| `.agents/AGENTS.md` lacks exactly one idea-paths block | `RuntimeError` |

### 5.3 The lineage build

| Condition | Result |
|---|---|
| `--check` and a file differs | `build_idea_lineage: stale: FILE`, exit 1 |
| parent is the same or a later idea | the lineage lint fails (`test_parents_are_earlier_ideas`) |
| idea missing from the graph | the lineage lint fails (`test_every_catalog_idea_is_a_node`) |

### 5.4 Graduation

| Condition | Result |
|---|---|
| verdict not PASS | `SystemExit`: only a full-run PASS graduates |
| integrity summary starts with BROKEN and no `--owner-override` | `SystemExit` |
| folder already exists in `winning_ideas/` | `SystemExit`: already graduated; frozen |
| `--skip-output` name is not a folder of the full run | `SystemExit` |
| all checks pass | copies, records and marker written; prints `graduated: winning_ideas/IDEA` |

---

## 6. Rules

Each rule has its source and its enforcement: a guard or test by name, or "manual check".

**R-1. Commit messages are a title line only: no body, no co-author line, no attribution line.**
- Source: memory note `commit-title-only` (the owner's instruction of 2026-11-06); `handoff-2026-11-15` `05_RULES.md` line 4.
- Enforcement: manual check. The last 40 commits have no body (checked with `git log --format='%b'`: no body lines); the commit reminder text that asks for an attribution line is overridden by this rule.

**R-2. Verification is the local check set. Do not wait for or check a remote CI job.**
- Source: memory note `local-ci-only` (owner decision of 2026-11-09).
- Enforcement: manual check. After pushing, run the local checks and report them with the compiler used.

**R-3. Only the main session commits, pushes, or changes git state.**
- Source: `.agents/parallel_prompt.md` lines 15-22 ("ABSOLUTE GIT BAN") and line 189 (worker brief), line 247 (the workers' report).
- Enforcement: manual check; the worker brief text forbids it.

**R-4. Every task is a todo entry and a queue line, by the same id, in execution order.**
- Source: memory note `todo-and-queue-files` (owner workflow of 2026-11-17); the header of `.ignore/todo/queue.md`.
- Enforcement: `tests/lint/test_queue_todo_ids.py` (ratchet; a queue id without a todo entry fails the lint).

**R-5. Quick runs are smoke tests; only full runs are verdicts and go into READMEs and todo.md.**
- Source: `playground/PLAYGROUND_RULES.md` section 5; `doc/ideas/README.md` note "(rule 5)".
- Enforcement: `build_ideas_docs.py` `status_of()` takes the card status from `full/verdict.json` only, and the quick word appears as "Not run (smoke: ...)". `lanes.py` calls the record step only after a full window (`if a.kind == "full": self.record(...)`). The record tool itself accepts `--mode quick`; the draft is then the only effect. Otherwise manual check.

**R-6. The gate is declared in the idea's code and README before the first full run.**
- Source: `PLAYGROUND_RULES.md` section 4; `build_ideas_docs.py` reads the gate from the flow's `Pipeline`.
- Enforcement: the card's "Formal declaration" is generated from the code, so a changed gate changes the card. Manual check for the order in time.

**R-7. Winning ideas are frozen. No edit, rebuild, re-pin or re-run of a winner without the owner's multiple-choice yes. No answer is not a yes.**
- Source: owner decisions item 112; `PLAYGROUND_RULES.md` section 13; memory note `no-change-to-winning-ideas`. Section 17 adds: ideas 23, 24, 98, 100 and 108 are frozen without a copy; a verdict's code, config and tool are not edited between its full run and the owner's decision; a queued re-run that only resumes finished stages re-times nothing. Winners as of 2026-11-19 (17, all frozen): 09, 14, 47, 56, 59, 61, 62, 75, 81, 125, 145, 146, 147, 149, 157, 160, 162.
- Enforcement: the winner copies are checked against `MANIFEST.sha256` by `test_winning_ideas.py` (`test_every_copy_matches_its_manifest`). The playground folder of a graduated idea is not checked by a lint; manual check.

**R-8. A clean full-run PASS is graduated at once, unchanged; the owner is told afterwards. A PASS that is not clean is reported first.**
- Source: `PLAYGROUND_RULES.md` section 11; owner decisions item 122 (i); section 17 (owner items 138-140: a PASS whose only faster reported arm is a winner of the same family graduates at once too); memory note `auto-graduate-clean-pass`. "Clean" means: every cost counted, VALID hardware record, integrity not BROKEN, and no reported arm faster than the gated one.
- Enforcement: `tools/runq/graduate_if_clean.py` prints PASS, FAIL or NOTE for verdict, hardware, integrity, arms, gate and graduated. `lanes.py` runs it after every full PASS and applies it only with `--auto-graduate`. The arms check reads the verdict's `unearned` field; without it the answer is "cannot tell", which is not clean. `graduate_idea.py` refuses FAIL and BROKEN (without override). The section 17 sibling exception is a manual check.

**R-9. Graduation adds the catalog key, rebuilds the docs and passes the winners lint.**
- Source: `PLAYGROUND_RULES.md` section 11, bullet 2 (the catalog key and the rebuilt docs).
- Enforcement: `test_catalog_agrees` and `test_every_copy_matches_its_manifest`.

**R-10. No timed run: no commit, no agent, no build, no test, no repository file change, no turn while the timed stage runs.**
- Source: `handoff-2026-11-15` `05_RULES.md` line 8; memory note `no-git-or-agents-during-timing`; `PLAYGROUND_RULES.md` section 15 (timed-run quiet and commit rules). Commits wait for the cooldown.
- Enforcement: `tools/runq/timed_lock.py --check` (exit 3 while a live timed run holds `tools/runq/state/TIMED_RUN.lock`). Otherwise manual check. The measured-run record is marked INVALID when foreign load is high (see owner item 120: INVALID under foreign load, the samples over the limit).

**R-11. Every new idea and every variant is a node in the lineage graph before its folder is committed.**
- Source: `PLAYGROUND_RULES.md` section 12 (owner 2026-11-15).
- Enforcement: `test_idea_lineage.py` (stale graph fails; CTest name `idea_lineage_lint`, see OP-4).

**R-12. After a new verdict the lineage files are rebuilt too (the status column changes).**
- Source: `build_idea_lineage.py` `status()` reads `full/verdict.json`; `record_verdict.py` `main()` runs `build_idea_lineage.py` and then `build_ideas_docs.py` when it adds something (not with `--no-docs`).
- Enforcement: `test_idea_lineage.py` `test_lineage_files_are_up_to_date` (fails when stale).

**R-13. The catalog is the single source for the index and the card text; never edit generated files.**
- Source: `AGENTS.md` rule 9 and item in `parallel_prompt.md` ("Never edit by hand: doc/ideas/README.md, the idea cards, and the idea path list").
- Enforcement: `ideas_docs_lint` checks links and presence; the generator's `--check` reports stale text.

**R-14. Every catalog idea has a plan that exists and a backlog key that exists.**
- Source: `test_ideas_docs.py` `test_plans_exist`, `test_backlog_keys_exist`; `AGENTS.md` "Add the idea to doc/ideas/catalog.json when its folder is created, not before".
- Enforcement: `ideas_docs_lint` (CTest).

**R-15. An idea with no room to win is put to rest, not run. Under about 2 % room it is not queued.**
- Source: `PLAYGROUND_RULES.md` section 14 (paragraph "An idea with no room to win is put to rest"); queue section 1 (at-rest entries).
- Enforcement: manual check (the pre-check states the room in percent).

**R-16. Quick runs first: every waiting idea gets its quick run and its audit before any full run is spent.**
- Source: `PLAYGROUND_RULES.md` section 14 paragraph "Quick runs first" (owner 2026-11-18); queue "ORDER NOW".
- Enforcement: manual check against `queue.md` section 1 (ORDER NOW). The code in `lanes.py` that orders the boxes was not checked for this rule.

**R-17. No CPU training. Network work runs on the GPU; a CPU inference path must be declared.**
- Source: `PLAYGROUND_RULES.md` section 14 (owner items 123, 124).
- Enforcement: `tests/lint/test_no_cpu_network_work.py`; `tools/runq/lanes.py` refuses to start an idea with undeclared CPU network work (and refuses when `NOSP_ALLOW_CPU_TRAIN` is set). Owner rule: a learned idea needs the four-source pre-run check (item 114).

**R-18. Owner decision items are appended, never rewritten; numbering is the next free number.**
- Source: the file itself (item 65 revised by item 66 is the model); `ITEM_RE` in `record_verdict.py`.
- Enforcement: the record tool skips a result already present; otherwise manual check.

**R-19. A record number must match its source file.**
- Source: `record_verdict.py` writes from the files only ("numbers come from these files only; a missing value is written unknown").
- Enforcement: the `same_run` test (idempotency). A missing value shows as "unknown" and must be fixed by hand.

**R-20. Integrity: a verdict counts only with integrity OK. A BROKEN verdict must be re-run before it counts.**
- Source: `PLAYGROUND_RULES.md` section 10; index text generated by `render_index`.
- Enforcement: `build_ideas_docs.py` writes "N of the M recorded full verdicts do not currently count" from the snapshot. The snapshot is from 2026-11-09 (OP-1).

**R-21. Large files stay out of git: nothing over 100 MB. Outputs that are regenerable are kept on disk.**
- Source: `.gitignore` comments ("Exceeds GitHub's 100 MB file limit", "Run outputs over GitHub's 100 MB file limit ... kept on disk, not in git"); owner item 116 (the weights of 125 are not copied, the hashes are in `SKIPPED.sha256`).
- Enforcement: `.gitignore` has patterns for three files over 100 MB (27, 102, 118) and, since 2026-11-18, heavy-data patterns under `playground/_output` (lines 136-146). No size check is in the lint files (grep found none in `tests/lint` or `tools`, excluding the venv). Manual check.

**R-22. Machine-generated records are regenerated, not hand-edited.**
- Source: `AGENTS.md`, the header of each generated file.
- Enforcement: the `--check` modes; manual check for the rest.

---

## 7. Which run outputs are committed, and which are not

What is tracked (observed with `git ls-files`):

| Path pattern | Tracked? | Example and count |
|---|---|---|
| `playground/_output/IDEA/full/verdict.json` | yes | 125: tracked |
| `playground/_output/IDEA/full/state.json` | yes | 125: tracked |
| `playground/_output/IDEA/full/hardware_run.md` and `.json` | yes | 125: tracked |
| `playground/_output/IDEA/full/failure_audit.md` and `.json` | yes once committed; some are untracked at the time of writing | 125: tracked; 04 and 102: untracked (`??` in the status at the start of this session) |
| `playground/_output/IDEA/full/NN_summary/` (gate summary, per-tier tables) | yes | 125: `11_summary` tracked; 145 has `06_summary/gate_summary.md` |
| `playground/_output/IDEA/quick/` score and summary folders | yes for many ideas | 5,614 tracked files under a `quick/` folder across all ideas |
| `playground/_output` in total | 22,706 tracked files | counted by `git ls-files` (2026-11-19) |
| `.bin` files under `_output` | many tracked (1,566 files), e.g. `100_occlusion_node_pruning/full/04_labels/T100k_1/labels_train_visible.bin` | tracked because each is under 100 MB |
| `playground/_output/IDEA/full/06_weights/` (125: 81 files, 396 MB) | not tracked | `git ls-files` returns 0 for that folder; its weights are ignored by the `*.bin` pattern of `.gitignore` (line 138) |
| files over 100 MB | ignored by pattern | `.gitignore`: `27_svm_curved_occlusion_split/.../labels_tri.nospvis`; `102_occlusion_node_lod/full/04_labels/T500k_*/labels_train_sse.bin`; `118_refit_or_rebuild/full/04_motion/T500k_*/motion.bin` |
| `winning_ideas/IDEA/` and `winning_ideas/_output/IDEA/full/` | yes | 17 folders each; `winning_ideas/_output/125...` has 90 tracked files |
| `winning_ideas/.gitattributes` | `* -text` (no line-ending change: MANIFEST checks bytes), `*.csv` and `*.log` re-included by `winning_ideas/.gitignore` | |
| `build-variants/` | not tracked except its README (`.gitignore`) | |
| `build/`, `build*/`, `build-*/` | not tracked | `.gitignore` |
| `.ignore/training_runs/` | not tracked | `.gitignore` |
| `.dsh/sessions/` | not tracked | `.gitignore` |
| `tools/runq/state/` (except its `.gitignore`) | not tracked | `tools/runq/state/.gitignore` |
| `.agents/audit_prompt.md`, `.agents/parallel_prompt.md` | not tracked | the user's global gitignore lists `/.agents` (its line 108 names `.agents/parallel_prompt.md`); the lint comment in `test_ideas_docs.py` says these two prompts are untracked, so a fresh clone lacks them |
| `.ignore/todo/*.md` | tracked with LF endings | `.gitattributes`: `.ignore/todo/*.md text eol=lf` |

Practical rule for a run: commit the verdict, state, hardware record, failure audit, summary folders and the text records. Leave out the weights and any file over 100 MB. For a winner, copy the full run with `--skip-output` for the big folder and keep its hashes in `SKIPPED.sha256` (idea 125 is the example).

---

## 8. Checklists

### 8.A Checklist: a new full run has finished and must be recorded

1. [ ] `full/verdict.json` exists and `verdict` is one of the five words (section 4.J).
2. [ ] `full/hardware_run.md` says VALID or INVALID in its first line (`# Measured run: ...`). If INVALID, say so in the records and do not call it clean.
3. [ ] `full/failure_audit.md` exists. Read its flags and its first guess.
4. [ ] If `needs_agent_audit` is true: the read-only agent audit is done, its text is in `.ignore/audit/`, `AUDIT_PENDING.json` is deleted.
5. [ ] Dry run read: `tools/training/.venv/Scripts/python.exe -B tools/runq/record_verdict.py IDEA --dry-run`. The draft is in `tools/runq/state/records/IDEA.txt`.
6. [ ] Apply: `tools/training/.venv/Scripts/python.exe -B tools/runq/record_verdict.py IDEA`. Six targets: owner item, catalog gate note, todo tick, plan log, two handoff tables (each copy). Read the printed lines: `added`, `present` or `missing`.
7. [ ] `git diff -- .ignore/todo/todo.md` shows one changed box line for this idea (section 9, M-2).
8. [ ] The plan's Execution log has the new bullet (`git diff -- .ignore/implementation/plan_NAME.md`).
9. [ ] Lineage checked: `tools/training/.venv/Scripts/python.exe -B tools/docs/build_idea_lineage.py --check`. The record tool rebuilt it with the docs when it added something; after a `--no-docs` record, run the build without `--check`.
10. [ ] Docs rebuilt if the record tool did not (it does when something was added): `tools/training/.venv/Scripts/python.exe -B tools/docs/build_ideas_docs.py`; then `--check` prints nothing stale.
11. [ ] Queue: the idea's line moved to "Done today" with its verdict and item number; `(todo: ID)` still matches a todo entry.
12. [ ] Reading written, if the result needs one (the main session's words, as a new owner item).
13. [ ] If clean PASS: graduation (checklist 8.D). If not clean: the owner is told first.
14. [ ] Lints: `tests/lint/test_ideas_docs.py`, `tests/lint/test_idea_lineage.py`, `tests/lint/test_todo_tick_consistency.py`, `tests/lint/test_queue_todo_ids.py`, `tests/lint/test_winning_ideas.py` (commands in 8.C step 3).
15. [ ] No timed run is active (`python tools/runq/timed_lock.py --check`, R-10). Then commit (title only), push (section 15 rule; OP-3).

### 8.B Checklist: a new idea is registered

1. [ ] Plan file with declared gate and "Execution log" section.
2. [ ] Backlog entry in todo.md, with `**Playground:**` line; key used in the catalog.
3. [ ] Folder `playground/NN_name/` with README (title line), `scripts/run_flow.py`, configs, tests.
4. [ ] Catalog entry on one line: id, family, one_line (variant: names parent first), abstract of at least 150 characters, plans (existing files), backlog (existing keys); gate_note if the gate is already stated.
5. [ ] Queue line with the same todo id.
6. [ ] Docs rebuilt; the card and the index row exist.
7. [ ] Lineage rebuilt; the new node's `parent` in `lineage.json` is right.
8. [ ] Lints: ideas_docs and lineage.
9. [ ] Commit: title only, the folder, the catalog, plan, todo, queue, index, cards, AGENTS.md, graph files.

### 8.C Checklist: closing a session (from `queue.md` section 6 and the notes)

1. [ ] No run is active and no background shell is left (memory index entry `close-background-shells`: subagents stop their shells; the main session checks for leftovers).
2. [ ] Run chains: no stale run chain is left running (memory index entry `check-stale-run-chains`; use the `stop-run-chain` skill if needed).
3. [ ] Closing checks, in this order (queue.md section 6):
   - `tools/training/.venv/Scripts/python.exe -B tools/docs/build_ideas_docs.py --check`
   - `tools/training/.venv/Scripts/python.exe -B tools/docs/build_idea_lineage.py --check`
   - `tests/lint/test_ideas_docs.py`
   - `tests/lint/test_idea_lineage.py`
   - `tests/lint/test_todo_tick_consistency.py`
   - `tests/lint/test_winning_ideas.py`
   - `node .ignore/scripts/critical-path.mjs` with its check mode (the queue names "critical-path --check"; the file's own flags are not verified here, see OP-7)
   - also `tests/lint/test_queue_todo_ids.py` (not listed in the queue; it is the queue's own lint, R-4)
4. [ ] Queue.md "Last update" line is current and the sections match what is done.
5. [ ] todo.md ticks match the queue (a `[x]` parent has no open sub-task).
6. [ ] Owner items written for every decision, reading, audit and rule of the session, with the next free number.
7. [ ] Handoff tables (02 and 11, both copies) have the new rows and lines (the record tool did it for full runs).
8. [ ] `git status` reviewed; intended files committed with title-only messages; nothing over 100 MB added.
9. [ ] Push done or stated as not done.
10. [ ] Final report in plain language (queue section 6: "final plain-language report"): what is true now, what is not done, what is not verified.

### 8.D Checklist: graduating a clean PASS

1. [ ] Full verdict PASS; hardware record VALID; integrity not BROKEN (or owner override with the owner's reason). `python tools/runq/graduate_if_clean.py IDEA` prints CLEAN or NOT CLEAN (no `--apply`: it writes nothing).
2. [ ] No reported arm faster than the gated one; every cost counted (`PLAYGROUND_RULES.md` section 11).
3. [ ] `tools/training/.venv/Scripts/python.exe -B tools/docs/graduate_idea.py IDEA --evidence "..."` (plus `--skip-output` for big folders).
4. [ ] Catalog: add `"graduated": "winning_ideas/IDEA/"`.
5. [ ] Docs rebuilt; `tests/lint/test_winning_ideas.py` passes.
6. [ ] Owner item and queue line written; the owner is told in the reply.
7. [ ] Commit title only.

---

## 9. Common mistakes and their fix

| # | Mistake | How it shows | Fix | Source |
|---|---|---|---|---|
| M-1 | Recording a quick run as a verdict | the README or todo says PASS from a quick run | only full runs are verdicts; the quick word is "Not run (smoke: ...)" in the index | `PLAYGROUND_RULES.md` section 5 |
| M-2 | The tick lands on the wrong todo line | a `run-...` entry of another idea changed, or two lines for one key | the tool picks the first unticked `run-` child of the backlog entries that carry the key; check with `git diff` and with a grep of the key; fix by hand, then re-run the lint `test_todo_tick_consistency.py` | `todo_tick()` in `record_verdict.py` (the known risk) |
| M-3 | Editing a generated file (index, card, AGENTS.md block, lineage files) | the next build overwrites it; `--check` reports stale | change the catalog or the code, then rebuild | `build_ideas_docs.py` headers; `PLAYGROUND_RULES.md` section 12 |
| M-4 | Parent picked from a reused idea | the node's `parent` is wrong (a reused idea named first in `one_line`) | change the wording of `one_line` so the real parent is first; rebuild the graph; never edit `lineage.json` | `LINEAGE.md` "Parent detection is a text rule"; `PLAYGROUND_RULES.md` section 12 |
| M-5 | Forgetting the lineage rebuild after a verdict | `test_idea_lineage.py` says the files are stale | run `build_idea_lineage.py` and commit the three files (only needed after a `--no-docs` record) | R-12 |
| M-6 | Editing a winner | the manifest lint fails | restore from the commit before, or make a variant; ask the owner (MCQ) before any change | R-7; `test_winning_ideas.py` |
| M-7 | Graduating with BROKEN integrity and no owner reason | `graduate_idea.py` refuses | re-run the integrity check, or the owner gives the reason for `--owner-override` | `graduate_idea.py` `graduate()` |
| M-8 | A todo box ticked while its sub-tasks are open | the ratchet fails (new violation) | tick the parent only when its sub-tasks are closed; reopen otherwise | `test_todo_tick_consistency.py` |
| M-9 | A queue id with no todo entry | `test_queue_todo_ids.py` fails | write the todo entry with that id first (the queue is the order, the todo is the content) | R-4 |
| M-10 | Committing during a timed run | the hardware record of the run is INVALID (foreign load); a re-run is needed | wait for the cooldown; commit then | R-10; `05_RULES.md` line 8 |
| M-11 | Including a body or a co-author line in a commit | the commit log shows lines the owner did not want | title only; fix a wrong message in the next commit rather than rewriting history | R-1 |
| M-12 | Adding the 396 MB weights of a winner to git | a push of about 1 GB; GitHub's 100 MB limit | `--skip-output`; keep weights on disk; `.gitignore` pattern for the file if it is over 100 MB | R-21; owner item 116 |
| M-13 | Writing a number from memory | the owner item differs from the verdict | take the numbers from the file (verdict, hardware record, summary) | `record_verdict.py` docstring: "numbers come from these files only" |
| M-14 | A stale owner item number | two items with one number, or a skipped number | next free number is the highest plus one (column-0 numbers only) | `ITEM_RE` |
| M-15 | A card with the title moved below the markers | `test_every_idea_has_one_card_after_its_title` fails | keep the `# ` title line first; the card goes after it | `test_ideas_docs.py` |
| M-16 | A new idea folder with no catalog entry | `test_every_playground_idea_is_listed_once` fails | add the catalog entry, then rebuild the docs | `AGENTS.md` rule 9 |
| M-17 | Plan link in the catalog points to a missing file | `test_plans_exist` fails | fix the file name in `plans` | `test_ideas_docs.py` |
| M-18 | A reading presented as the tool's output | a result item that carries a reading it did not get from the files | the tool never writes a reading; the draft says the reading is the main session's; write the reading as its own item | items 90 and 91 |
| M-19 | Workers running git | a worker's commit appears in the log | the main session commits; workers leave changes uncommitted | R-3 |
| M-20 | A variant without its parent named in `one_line` | the lineage shows a root | rewrite `one_line` to name the parent first | R-11 |

---

## 10. Commit titles

### 10.A What a good title looks like

- One line. No body, no co-author line (R-1).
- Starts with the thing changed: `idea N ...`, `ideas N and M ...`, `build wave: ...`, `run queue: ...`, `run_measured: ...`, `failure audit flow: ...`, `Babylon.js ...`, `todo.md sweep: ...`, `owner item N: ...`.
- For a record: the idea, the mode, the verdict, the recorded or audited word, and the owner item number in brackets.
- For a rule change: the rule's short name and the owner item.
- Long titles are normal in this repository (many run to 200 characters). Keep the verdict and the owner item at the end.

### 10.B Ten real titles (from `git log --oneline -40`, shortened where marked)

1. `idea 79 closed (superseded by 89); clean-pass graduation rule in PLAYGROUND_RULES section 11 (owner item 122)`
2. `idea 124: full run FAIL 1/3 recorded and audited (training_data); 2026-11-18 owner answers (owner items 120-122)`
3. `ideas 126 and 131: training and build-time inference on the GPU; PLAYGROUND_RULES section 14: network work runs on the GPU (owner item 123)`
4. `f0ee36b9`'s title: `todo.md sweep: 300 open entries graded, 26 ticked done, 39 closed as no longer valid, sweep table added; queue.md updated (owner item 118)`
5. `99d14067`'s title: `ideas 125 and 145 graduated to winning_ideas (owner's order and confirmation; integrity override recorded; 125 without its 396 MB of weights); graduate ...` (shortened at the end)
6. `07791a39`: `run queue: never start a timed run on battery, wait for AC (owner item 82)`
7. `a3edeff4`: `run_measured: --pin-cores keeps core pinning when the HIGH job priority limit needs a missing privilege (WinError 1314)`
8. `2ffc8c93`: `failure audit flow: automatic per-run report, queue pauses for a read-only agent audit after a FAIL or flagged result (owner item 76)`
9. `e01818f5`: `idea 121 FAIL 0/3 recorded, audit DROP (free CPU strip in the baseline, no headroom) (owner items 98-99)`
10. `c0a7e390`: `ideas 146, 147, 148 built (fixed variants of 109, 121, 140; not run): catalog, idea graph, todo and queue entries (owner item 119)`

Also seen: `bc46c308` `idea 130: re-pin its native inference tool (pin helper filled nested tool pins with the top-level tool's hash) (owner item 81)`; `3742a100` `Babylon.js interactive pages for ideas 125, 145 and 134-136 in .dsh/artifacts, index links added`.

The record tool's suggested title (`idea 122: full run FAIL 0/3 recorded (owner item 110)`) is shorter than the hand-written ones. Either is fine; the hand-written style is the one in the log.

---

## 11. Worked examples (taken from the repository, shortened)

### 11.1 A real todo entry after its result (`.ignore/todo/todo.md`, line 265)

```
  - [x] 🔥 **HIGH PRIORITY** `run-occlusion-live-cache-rebuilt`: RESULT 2026-11-17: **PASS 3/3** (hardware record VALID): median_ratio_vs_full 0.8431 at T100k, 0.8708 at T250k, 0.7471 at T500k; ci_upper_vs_full 0.8588 at T100k, 0.8843 at T250k, 0.7580 at T500k; pooled A/A ratio 1.0000-1.0002, half-width 1.911e-05-0.0001273; owner_decisions item 101. Was: build into `build-variants/x125`, pin, self-check, tests, quick, then full (6 h limit, 50-minute cooldown rules); record the verdict.
```

What it shows: the box is ticked; the RESULT sentence has the date, the bold label, the hardware word, the numbers and the owner item; the old text follows "Was:". Path: `.ignore/todo/todo.md`.

### 11.2 A real owner item of the result kind (`.ignore/owner_decisions.md`, item 90, shortened)

```
90. **Result, idea 145 (2026-11-17): PASS 3/3.** PASS 2026-11-17 (full run): PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_live < 1 and ci_upper_vs_live < 1: 3/3 pass).. median_ratio_vs_live 0.0105 at T100k, 0.0102 at T250k, 0.0097 at T500k; ... Hardware record VALID. Files: `playground/_output/145_table_vs_live_occlusion/full/verdict.json`, `hardware_run.md`, `playground/_output/145_table_vs_live_occlusion/full/06_summary/gate_summary.md`. Drafted by tools/runq/record_verdict.py from the files; the reading is the main session's.
```

What it shows: the draft's shape; the double full stop after the detail (the draft joins the detail and a full stop; the record keeps it as written). Path: `.ignore/owner_decisions.md` line 1048.

### 11.3 A real verdict (`playground/_output/145_table_vs_live_occlusion/full/verdict.json`, first lines, shortened)

```json
{
  "idea": "145_table_vs_live_occlusion",
  "verdict": "PASS",
  "exit_code": 0,
  "gate": "for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes and its held-out far cap views, taking each mesh's worst of 3 seeds: ... < 1 ...",
  ...
}
```

What it shows: `exit_code` 0 with `verdict` PASS; the gate text is the declared gate, copied into the file. The record tool reads `verdict`, `passed`, `total`, `key_metrics`, `detail`, `finished_utc`, `report`.

### 11.4 A real hardware record header (`playground/_output/145_table_vs_live_occlusion/full/hardware_run.md`, lines 1 to 9)

```
# Measured run: VALID

- command: `cmd /c call ...\playground\145_table_vs_live_occlusion\run_all.bat`
- started 2026-11-17T16:44:45+00:00, ended 2026-11-17T18:17:04+00:00, 5540 s; command exit code 0
- mode: record-only; wrapper exit code 0
```

What it shows: the first line is the word the record tool reads (`VALID` or `INVALID`). The `started` line gives the run window; the load table gives the samples (`| P4 load (during) | ... (limit 8 % ...`).

### 11.5 A real row of the verdict table (`.ignore/context/handoff_2026-11-15/02_VERDICTS.md`, the 145 row)

```
| 145 table vs live occlusion | PASS 3/3 | 0.0105 / 0.0102 / 0.0097 | VALID | median_ratio_vs_live at T100k / T250k / T500k | 90 |
```

What it shows: idea, label, numbers (3 tiers), hardware record word, the criterion name, owner item. The short name is `short_name()`: number plus the folder name with underscores changed to spaces.

### 11.6 A real line of the state at stop (`.ignore/context/handoff_2026-11-15/11_STATE_AT_STOP.md`, one of its lines; the file now ends with idea 149's line)

```
Idea 125's full run (2026-11-17): PASS 3/3; median_ratio_vs_full 0.8431 at T100k, 0.8708 at T250k, 0.7471 at T500k; ci_upper_vs_full 0.8588 at T100k, 0.8843 at T250k, 0.7580 at T500k; pooled A/A ratio 1.0000-1.0002, half-width 1.911e-05-0.0001273; hardware record VALID (owner_decisions item 101).
```

### 11.7 A real plan log line (`.ignore/implementation/plan_occlusion_live_cache_rebuilt.md`, Execution log, last bullet, shortened)

```
- 2026-11-17 (tools/runq/record_verdict.py): full run PASS 3/3: median_ratio_vs_full 0.8431 at T100k, 0.8708 at T250k, 0.7471 at T500k; ci_upper_vs_full 0.8588 at T100k, 0.8843 at T250k, 0.7580 at T500k; pooled A/A ratio 1.0000-1.0002, half-width 1.911e-05-0.0001273. Hardware record VALID. owner_decisions item 101.
```

Note: the plan of 149 (`plan_gpu_resident_visibility.md`) has an `## Execution log` section (line 360 at the 2026-11-19 review).

### 11.8 A real catalog note (`doc/ideas/catalog.json`, idea 125, `gate_note`, shortened)

```
"gate_note": "Declared 2026-11-15 (owner_decisions item 40a: the gate speed only, ...); ... PASS 2026-11-17 (full run, hardware record VALID), 3/3: median_ratio_vs_full 0.8431 at T100k, ...; owner_decisions item 101). Owner's reading 2026-11-17 (owner_decisions items 113, 115, 116): a speed win against the whole mesh ...; GRADUATED 2026-11-17 with an owner override of the integrity mark."
```

What it shows: the record appends a sentence after the earlier text; the later reading and the graduation were written by hand afterwards in the same field. Path: `doc/ideas/catalog.json`, the `125_occlusion_live_cache_rebuilt` line.

### 11.9 A real graduation record (`winning_ideas/125_occlusion_live_cache_rebuilt/GRADUATION.md`, first lines, shortened)

```
# Graduation record: 125_occlusion_live_cache_rebuilt

- **Graduated:** 2026-11-17, from commit `f0e6b945052a1f5e9ee0024589620040c98c8e3a`
- **Verdict:** PASS 3/3, full run finished 2026-11-17T22:46:52+00:00
- **verdict.json sha256:** `fddaf8bfb5887add54425b7c62438ef170fef384f4c7e92bf27c5395040629d1`
- **Integrity at graduation:** BROKEN: verdict-is-legitimate: ...
- **Owner override:** graduated although integrity is BROKEN: ...
- **Not copied:** `06_weights/` of the full run (81 files); ... their sha256 are in `SKIPPED.sha256`
```

What it shows: the commit in the record is the HEAD at the moment of the copy, that is the commit before the graduation commit (open point OP-8). The override line carries the owner's reason.

### 11.10 A real lineage node (`doc/ideas/lineage.json`, idea 149, shortened)

```json
{"id": "149_gpu_resident_visibility", "family": "culling", "parent": "123_occlusion_gpu_driven_culling",
 "parent_source": "one_line", "parents": ["123_occlusion_gpu_driven_culling", "125_occlusion_live_cache_rebuilt", "145_table_vs_live_occlusion"],
 "builds_on": [], "status": "PASS", "children": []}
```

What it shows: three parents named in the one-line text (the first is the main line); no builds-on, because the abstract names only ideas that are already in `one_line`. Status "PASS" comes from idea 149's full verdict (read at the 2026-11-19 review).

### 11.11 A real queue line (`.ignore/todo/queue.md`, section 1, shortened)

```
- AT REST (owner, multiple choice, 2026-11-18: "Rest both, no variants"): idea 153 (no room; idea 148 stays queued) and idea 126 (...) (todo: gpu-infer-rerun-140, rest-126-free-view)
```

What it shows: the at-rest decision wording with the todo ids in brackets.

---

## 12. Open points

These are places where two sources disagree, where a rule exists only on paper, or where the chapter could not verify a fact.

- **OP-1. The integrity snapshot is from 2026-11-09 and covers 82 ideas.** `doc/ideas/integrity_snapshot.json` has `checked: 2026-11-09`. The cards of ideas 125 and 145 say "Integrity check (2026-11-09): not checked", while their graduation records (2026-11-17) say BROKEN (`verdict-is-legitimate`). The index says "0 of the 145 recorded full verdicts do not currently count" (2026-11-19). The generated text and the graduation records disagree. The fix is `build_ideas_docs.py --refresh-integrity` (takes minutes; not run here).
- **OP-2. The record tool's idempotency test is weak for runs without key metrics.** `same_run()` returns true when a run has no number forms, so a second record of the same word and date counts as present. Not tested here.
- **OP-3. Push rule (resolved 2026-11-19).** `PLAYGROUND_RULES.md` section 15 says to commit and push after each recorded verdict and each merged build wave. The handoff rules file of 2026-11-15 (`.ignore/context/handoff_2026-11-15/05_RULES.md` line 4) says "no push". The state note of 2026-11-16 says everything was pushed. Section 15 is the later rule and is used here; the 2026-11-15 handoff note is older.
- **OP-4. Resolved 2026-11-19: both lints are in `CMakeLists.txt`.** `tests/lint/test_idea_lineage.py` and `tests/lint/test_queue_todo_ids.py` are registered in the root `CMakeLists.txt`: `queue_todo_ids_lint` (line 2611, timeout 60) and `idea_lineage_lint` (line 2622, timeout 120). The earlier note that they were missing was wrong.
- **OP-5. The lineage rebuild after a record (resolved 2026-11-19 by reading the code).** `record_verdict.py` `main()` runs `build_idea_lineage.py` and then `build_ideas_docs.py` when it adds something, unless `--no-docs` is given. After a `--no-docs` record the lineage files are stale until the build is run. R-12 follows from the code.
- **OP-6. The record tool writes the "Result" text from the verdict fields.** For a run with no key metrics the metric sentence says "numbers unknown" (`metrics_text`), and the tool still writes the entry. The main session must check such entries by eye.
- **OP-7. The critical-path check needs a file.** `queue.md` section 6 names `critical-path --check` with no file. The script's header gives `node .ignore/scripts/critical-path.mjs --check FILE` (a drift check of the mermaid block between the markers in FILE). The queue does not say which FILE the closing check means.
- **OP-8. The graduation record's commit hash is the commit before.** `graduate_idea.py` writes `git rev-parse HEAD` at copy time. The copy is committed later in a new commit. So `GRADUATION.md` names the commit before the graduation commit (in the 125 example, `f0e6b945` is the commit listed directly below `99d14067` in `git log`). This is consistent with the code; it is not a bug in the record, but a reader must know it.
- **OP-9. The 06_weights folder of 125 is untracked and ignored.** Owner item 116 says the weights are not copied and their hashes are in `SKIPPED.sha256`. Since 2026-11-18 `.gitignore` line 138 (`/playground/_output/**/*.bin`) ignores `weights_f32.bin` (`git check-ignore -v`, checked 2026-11-19). The size rule (nothing over 100 MB) has explicit patterns for three large files only; no lint checks sizes.
- **OP-10. The duplicated round headings.** `.ignore/owner_decisions.md` has two headings for round 6 (lines 132 and 151), round 9 (192 and 206) and round 10 (211 and 226). The item numbers in those rounds were not checked for duplicates.
- **OP-11. The owner items with letters.** Items such as "40a" and "40e" are referred to in other items and in the handoff. `ITEM_RE` does not count them, so a new item after "40e" still gets the next integer. This is consistent, but a reader cannot tell the order of the letter items from the number alone.
- **OP-12. The home-folder handoff copy is outside the repository.** `record_verdict.py` writes `HOME_HANDOFF`, an absolute path on the user's machine (the value is in the script at line 36). The repository copy and the home copy were identical at the time of writing. Nothing checks that they stay identical, except the tool writing both each time.
- **OP-13. Where the run queue writes the draft.** `lanes.py` `record()` writes the draft to `tools/runq/state/records/IDEA.txt`. That folder is inside the repository but untracked. The handoff rules (`05_RULES.md` line 8) say "draft outside the repo; apply after". The two statements differ in location; the code is the one followed here.
- **OP-14. The memory notes about the 100 MB limit and the local CI.** The local CI helper named in the `local-ci-only` note (`ci_local.sh` in a `build-variants/ci_local` folder) was not read or found in this chapter's search. The helper's existence was not verified.
- **OP-15. Exit code meanings.** The verdict words for exit codes 3 and 4 come from `lanes.py` (OK_QUICK_EXITS comment). `PLAYGROUND_RULES.md` section 3 does not name the codes. The per-idea `run_all.bat` exit code mapping was not read.
- **OP-16. Time for the docs build.** `build_ideas_docs.py` runs one subprocess per idea with a 180 s timeout (`read_gate`), so a full build can take minutes. No file in the repository records the measured time. Not measured here (no runs or builds were allowed).
- **OP-17. The "at rest" decision has no field in the catalog or a lint.** It lives in `queue.md`, the owner items and the todo entries. A reader who looks only at the catalog will not see it.
- **OP-18. The memory note on multiple-choice questions was not read in full.** The rule "no answer = take the recommended option" is taken from the memory index summary; the note itself was not opened. The winner exception (no answer is not a yes) is from its own note, which was read.
- **OP-19. `record_verdict.py` and the owner's grammar.** The draft writes "owner_decisions item N" lowercase, and a double full stop can appear ("...3/3 pass).. median..."). Item 90 shows it. Harmless, not fixed.
- **OP-20. Not verified in this chapter.** No file was changed except this one. No test, build, flow or docs generator was run (read-only task, with a run queue active). Every statement above comes from a file that was opened, with its path. The counts (161 ideas, 338 plans, 638 top-level todo boxes of which 73 are open, 22,706 tracked output files, 1,566 tracked `.bin` files, 5,614 quick files) were taken on 2026-11-19 with `git ls-files`, `grep -c` and the catalog, and will change.
