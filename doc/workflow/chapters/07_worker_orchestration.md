# Chapter 7. Worker orchestration: how work is split across workers (sub-agents)

Chapter of the workflow handbook. Stay consistent with `doc/workflow/WORKFLOW.md`. Terms used here: **main session** (the session that talks to the owner, decomposes work, runs everything heavy, merges trackers and commits), **worker** (a sub-agent started by the main session with a written brief), **wave** (one fan-out of several workers on one day's work), **brief** (the written task a worker receives), **allow-list** (the exact files a worker may write), **hand-back** (the worker's report and the main session's acceptance of it).

Every statement cites its source. Sources are repository paths, owner decision item numbers (`.ignore/owner_decisions.md`), the rules files, and the notes of the user's auto-memory (kept outside the repository; cited by note name, for example `memory: subagent-cap-50`). Where practice and a written rule differ, the difference is named in section 10 (Open points).

---

## 1. Purpose

Work on this repository is split across workers when the work is wide and the files do not overlap: one new idea per folder, one fix per idea, one read-only audit per fresh build, one document per writer. The main session keeps the sole authority to run flows, timed runs, integrity checks and the shared trackers, so a worker never produces a verdict, never times anything, and never edits the catalog, the todo file, the queue or the owner decisions. A worker's report is a claim. The main session re-checks it before anything is merged or committed.

The rules come from three places: the directive `.agents/parallel_prompt.md` (the written orchestration protocol), the build-wave brief used on 2026-11-18 (the practice that followed, in `scratchpad` form), and the owner's rules recorded in `.ignore/owner_decisions.md` and in the notes of the user's auto-memory. The directive is stricter than the practice in several places. Section 10 lists them.

---

## 2. The map

### 2.1 Who does a piece of work

```mermaid
flowchart TD
    A["Owner request in chat"] --> B{"Does the work run a flow, train, or time anything?"}
    B -- "yes" --> M1["Main session only, one run at a time, through the queue"]
    B -- "no" --> C{"Is it one new idea in its own new folder?"}
    C -- "yes" --> W1["Builder worker: one folder, build only"]
    C -- "no" --> D{"Is it a fix inside one existing idea or one tool?"}
    D -- "yes" --> W2["In-place fixer: one folder or one file set"]
    D -- "no" --> E{"Is it a read-only check of finished work?"}
    E -- "yes" --> W3["Auditor or pre-check worker: writes nothing"]
    E -- "no" --> F{"Is it a document or a page?"}
    F -- "yes" --> W4["Document or page worker: its own file set"]
    F -- "no" --> M2["Main session does it: trackers, catalog, merges, integrity, tests, commits"]
    W1 --> H["Hand-back to the main session (section 5)"]
    W2 --> H
    W3 --> H
    W4 --> H
```

The rule behind the diagram: a worker takes a task only when the task has a written file allow-list and needs no decision from the owner. Everything that changes a shared record, or that the owner must decide, stays with the main session. Sources: `.agents/parallel_prompt.md` lines 137-152 (isolation grades P0 to P2; P2 "must be held by the Main Session"); the wave brief, "Hard rules" (`scratchpad` file `wave_brief.md`); `.agents/AGENTS.md` lines 225-227 (role 7, build trees) and 285 (one shared tree).

### 2.2 One wave end to end

```mermaid
sequenceDiagram
    participant O as Owner
    participant M as Main session
    participant W as Workers
    participant A as Auditor
    participant G as Git
    O->>M: Goal or list of queued work (chat)
    M->>M: Decompose into disjoint tasks (one folder each)
    M->>M: Check the CPU-network and run-queue rules for each task
    M->>M: Reserve the todo entries with the in-progress tag
    M->>W: Dispatch one brief per task (allow-list, rules, report fields)
    W->>W: Edit only the allow-list, build own tool into build-variants x id
    W->>W: Own self-check and own unit tests only
    W-->>M: Report (files, tests, gate proposal, catalog and todo text)
    M->>M: Central check: tests, integrity, spot-check numbers against files
    M->>A: Read-only conformity audit of the fresh build
    A-->>M: Findings with severity S0 to S3 (returned as a message)
    M->>W: Fixer brief for S0 and S1 findings (narrow allow-list)
    W-->>M: Fix report
    M->>M: Merge catalog, todo and queue lines; regenerate docs and lints
    M->>G: Commit with a title-only message, push when the owner has asked
```

Sources: `.agents/parallel_prompt.md` Phases 1 to 6 (lines 137-309); `.agents/audit_prompt.md` Phases 0 to 4; `scratchpad` file `wave_results.md` (the main session's record of the 2026-11-18 wave: "DONE 19", "DONE 23", "MERGE DONE so far", "COMMITTED + PUSHED").

### 2.3 Worker lifecycle

```mermaid
stateDiagram-v2
    [*] --> Reserved: todo entry tagged in progress
    Reserved --> Briefed: brief written with allow-list and report fields
    Briefed --> Working: worker started
    Working --> Reported: report returned as final message
    Working --> Stopped: no progress, out of scope, or owner stop
    Stopped --> Parked: partial files moved to .ignore/parked/date/
    Stopped --> Rebriefed: narrower brief, new worker
    Parked --> Rebriefed
    Reported --> Checked: main session re-runs tests and integrity
    Checked --> Accepted: all gates pass (section 5)
    Checked --> Fixer: S0 or S1 finding, or a gate fails
    Fixer --> Checked
    Accepted --> Merged: catalog, todo, queue, docs updated
    Merged --> [*]
```

Sources: `.agents/parallel_prompt.md` rules 5 and 8 (lines 339-355); `.agents/audit_prompt.md` Phase 3 (lines 339-351); `.ignore/owner_decisions.md` item 124 (the parked folder); `.ignore/parked/2026-11-18/` (contents: `151_frustum_early_stop_gpu_network`, `152_node_lod_gpu_network`).

### 2.4 Isolation: which tree each worker may touch

```mermaid
flowchart LR
    subgraph ALLOWED["Allowed to a builder (its brief names them)"]
        F1["playground/NN_idea/ (its own new folder)"]
        F2[".ignore/implementation/plan_NAME.md (its own plan)"]
        F3["build-variants/xNN/ (its own tool build)"]
    end
    subgraph MAIN["Main session only"]
        M1["doc/ideas/catalog.json, README, cards, lineage"]
        M2[".ignore/todo/*.md and .agents/todo.md"]
        M3[".ignore/todo/queue.md"]
        M4[".ignore/owner_decisions.md"]
        M5["build/ (canonical build)"]
        M6["CMakeLists.txt and the root build wiring"]
    end
    subgraph NEVER["No worker may write (any brief)"]
        N1["playground/_shared/ (shared pipeline code)"]
        N2["src/ and include/nosp/ (engine)"]
        N3["winning_ideas/ and graduated folders"]
        N4["Another idea's folder and its _output"]
        N5[".agents/ directive files"]
    end
```

Sources: `scratchpad` file `wave_brief.md`, "Hard rules" (the never-edit list); `.agents/parallel_prompt.md` "AGENT WORKFLOW RULES" 1, 2 and 7 (lines 317-349); `.agents/AGENTS.md` role 7 (build trees, lines 225-227); `playground/PLAYGROUND_RULES.md` section 13 (winners frozen).

---

## 3. Step by step

Each step names who does it, the file or command, the inputs, the outputs, the usual time when the files say so, and what to do when it goes wrong. Times are not recorded for workers in the notes; where a time appears it is the time of the flow the worker prepared, from the notes.

### Step 0. The owner asks for work (main session)

- **Who:** owner, in chat.
- **Input:** the request. For an ambiguous scope the audit directive says to ask by multiple choice before dispatch (`.agents/audit_prompt.md` lines 60-61; owner rule: multiple choice, recommended option first, `memory: mcq-for-open-questions`).
- **Output:** a list of tasks, each with a kind (section 4.1).
- **Wrong:** the owner's words are not a permission for an action outside the request. Winners need the owner's multiple-choice confirmation before any edit (`playground/PLAYGROUND_RULES.md` section 13; `memory: no-change-to-winning-ideas`).

### Step 1. Decompose into disjoint tasks (main session)

- **Who:** main session.
- **Rule:** every task owns exactly one new folder, or one existing idea's folder, or one tool file set. No two tasks in one wave write the same file (`.agents/parallel_prompt.md` lines 145-148, the Exclusive File Ownership Rule).
- **Check each task against the run rules before dispatch:** the network device rule and the CPU-network scanner (`playground/PLAYGROUND_RULES.md` section 14), the quick-runs-first order (section 14), the room-to-win pre-check (section 14: under about 2 % room the idea is put to rest, not run).
- **Output:** a table in the form of `.agents/parallel_prompt.md` lines 157-161 (Sub-Task ID, Title, Target File Ownership, Model Preference).
- **Wrong:** a task that needs a file another task owns is split again, or it moves to the main session (directive P2).

### Step 2. Reserve the todo entries (main session)

- **Who:** main session.
- **Command:** insert the text `[currently being worked on , avoid edits ] ` right after the checkbox of each entry, in the domain file and in `.ignore/todo/todo.md` (the mirror), before any dispatch. Source: `.agents/parallel_prompt.md` lines 164-175; `memory: mark-todo-in-progress`.
- **Concurrency guard:** an entry that already carries the tag is skipped by other agents (`.agents/parallel_prompt.md` line 170). No code reads the tag (section 10, Open points).
- **Release:** remove the tag and tick the box at completion, with the completion note `[completed by [<session-id>]]` (`.agents/parallel_prompt.md` lines 171-174; the audit releases its own tags in Phase 4, `.agents/audit_prompt.md` lines 404-405).
- **Wrong:** a stale tag left on an entry that is no longer worked on. `.ignore/owner_decisions.md` item 118 (d) records two such stale markers on todo lines 136 and 148; the current `.ignore/todo/todo.md` still carries the tag on lines 238 and 266.

### Step 3. Write the brief (main session)

- **Who:** main session.
- **Template:** section 8.3 of this chapter. Source for the structure: the two briefs kept in the session scratch folder, `wave_brief.md` (common brief) and `chapter_brief.md` (per-chapter brief).
- **Required parts:** goal and kind; the allow-list (named files or folder); the never-edit list; the rules that bind (numbered, with sources); what is already known (the numbers and the files the worker should read); what done looks like; the run permissions (section 4.5); the report fields (section 4.7); the time and round limits where the brief sets them (section 10, Open points).
- **Wrong:** a brief that lists forbidden paths only. The directive asks for an allow-list "that covers every tree" (`.agents/parallel_prompt.md` AGENT WORKFLOW RULES 3 and 7).

### Step 4. Dispatch (main session)

- **Who:** main session starts the worker with the brief as its whole context. Dispatch mechanisms named in the directive: `invoke_subagent` with a model name, or `dsh-ctl new` of the delegator skill (`.agents/parallel_prompt.md` lines 192-212; `.agents/skills/delegator/SKILL.md`). The wave notes do not name the mechanism used (section 10).
- **Model and budget:** section 4.1 and 4.2.
- **Concurrency:** about 20 workers at the same time in the 2026-11-18 wave (`wave_brief.md`, line 4). The owner's rule is at most 20 at once, and no worker while a timed run is timing (`playground/PLAYGROUND_RULES.md` section 17, "Worker budget"). The ceiling of concurrent subagents is 50 (`memory: subagent-cap-50`); treat 50 as a ceiling, not a target.
- **Wrong:** a worker started while a timed run is in its timed stage. The timed stage must see no other load (section 4.5, rule R21).

### Step 5. The worker works (worker)

- **Who:** worker.
- **Does:** reads the files named in the brief; edits only its allow-list; builds its own tool into `build-variants/x<id>` with its own `cpp/build_tool.bat` (for example `playground/149_gpu_resident_visibility/cpp/build_tool.bat`, which configures and builds into `build-variants\x149`); runs the tool's self-check (`selfcheck`, or `gpu-self-check` where the idea has one); runs its own idea's unit tests (`python -m pytest` on its own `tests/`); runs `playground/_shared/integrity.py --static <idea>`; stops any background shell it started (section 4.5).
- **Does not:** run a flow, train, time, collect data, benchmark, commit, push, touch another idea, or edit a tracker (section 4.5).
- **Time:** keep any single command under 3 minutes (`wave_brief.md`, "Hard rules"). A build that fails for machine contention is retried once, then reported.
- **Wrong:** a worker that goes beyond its brief. See section 6, rule R12, and worked example 7.5.

### Step 6. The worker reports (worker)

- **Who:** worker, as its final message. A worker writes no report file: the audit directive says sub-auditors "write NOTHING to disk" and return the report as the final message (`.agents/audit_prompt.md` line 26). The wave brief asks the same of builders (its report section).
- **Length:** under 300 words for a builder (`wave_brief.md`, "Your report"); under 150 words for a document or chapter writer (`chapter_brief.md`, "Your report").
- **Fields:** section 4.7.

### Step 7. Central check (main session)

- **Who:** main session only.
- **Does:** re-runs the tests of every new folder, the integrity check, the lints (section 4.6); reads the numbers in the report against the files they name (for example a precheck file or a recorded verdict), and reads the allow-list diff (attribution, section 6 rule R10).
- **Notes from the wave:** "All ideas' tests + integrity pass centrally (157 REVIEW inherited)" (`scratchpad` file `wave_results.md`, "MERGE DONE so far").
- **Wrong:** a report number that does not match its file. Example: the 149 row of section 7.4 (a number labelled indicative, which must be re-measured in the queue, not quoted as a result).

### Step 8. Independent audit (auditor worker, read-only)

- **Who:** an auditor worker with read-only tools. Model: see section 4.1 and open point 10.2.
- **Brief:** the layer checklist of the audit directive (`.agents/audit_prompt.md`, layers CODE, TRAIN, DATA, INFER, MODEL, CPP, GFX; a conformity audit of one fresh build uses the checks that apply), plus the read-only notice (`.agents/audit_prompt.md` lines 107-110) and the evidence rule (lines 112-115).
- **Output:** entries in the form `- [ ] **[LAYER-NN] title** : statement` with severity S0 to S3 (`.agents/audit_prompt.md` lines 121-147).
- **Wrong:** a finding without a `path:line` citation is a hypothesis, not a finding (`.agents/audit_prompt.md` line 115).

### Step 9. Verify the audit (main session)

- **Who:** main session.
- **Rule:** re-read the cited lines of every S0 and S1 finding. Drop or downgrade a finding whose citation does not show the mechanism. Mark each survivor CONFIRMED or PLAUSIBLE (`.agents/audit_prompt.md` Phase 3, lines 342-348).

### Step 10. Fix (fixer worker)

- **Who:** an in-place fixer, one idea, a narrow allow-list named by the main session (the S0 and S1 findings only, plus the file they touch).
- **Rule:** the audit "never edits code"; fixes go to a worker through a new brief (`.agents/audit_prompt.md` hard constraints, lines 410-413; the fix is a separate brief).
- **Output:** a fix report (same fields as step 6). Then step 7 is run again on the changed files.

### Step 11. Merge (main session)

- **Who:** main session only.
- **Does:** adds the catalog entry text to `doc/ideas/catalog.json` (one line, id, family, parent); regenerates the docs (`tools/training/.venv/Scripts/python.exe -B tools/docs/build_ideas_docs.py`) and the lineage (`tools/docs/build_idea_lineage.py`, `playground/PLAYGROUND_RULES.md` section 12); writes the todo entry and the queue line by the same id (`memory: todo-and-queue-files`); runs `python tests/lint/test_todo_tick_consistency.py` after any tracker write (`.agents/parallel_prompt.md` AGENT WORKFLOW RULES 2); regenerates the CPU-network baseline when the scanner's hits changed (`scratchpad` file `wave_results.md`: "MUST regenerate the cpu baseline after the wave").
- **Re-read before writing:** the lines the write will change, because another session may have written since (`.agents/parallel_prompt.md` AGENT WORKFLOW RULES 2).

### Step 12. Commit and push (main session)

- **Who:** main session, after the owner's go-ahead in chat.
- **Message:** one title line, no body, no co-author line (`memory: commit-title-only`). The attribution reminder of the harness is overridden by that rule.
- **Before the commit:** `python tools/runq/timed_lock.py --check` must exit 0. Exit 3 means a timed run holds the lock, so the commit waits (`wave_results.md`, "From now: run timed_lock --check before every commit").
- **Gate:** the local checks of step 7 and the closing lints pass on the final commit (`memory: local-ci-only`).
- **Wrong:** a commit while a timed run is in its timed stage (`memory: no-git-or-agents-during-timing`; section 4.5).

---

## 4. Reference tables

### 4.1 Worker kinds

| Kind | What it does | Writes | Model used (source) | Hard limits |
|---|---|---|---|---|
| Builder of a new idea | Builds one new idea in a new folder: tool, flow, configs, tests, README card, plan | `playground/NN_name/` (new), `.ignore/implementation/plan_name.md`, `build-variants/xNN/` | Directive: `haiku 5.5 medium` (`.agents/parallel_prompt.md` line 58). Practice 2026-11-18: the main model for the first wave (20 workers, kept by owner's choice; `.ignore/owner_decisions.md` item 124 (d)); haiku for later builds (`wave_results.md`, "Owner: 20 workers already on the main model stay; every later worker is HAIKU") | Build only; no flow, no training, no timed run (`wave_brief.md`, "Hard rules") |
| In-place fixer | Fixes one existing idea or one tool after an audit | Only the files its brief names (e.g. `playground/131_onion_anchor_gating/` tool and README; `playground/123_occlusion_gpu_driven_culling/scripts/` only) | haiku (`wave_results.md`: "haiku fixer launched for 131"; "SECOND WAVE ... all HAIKU") | No winners (`playground/PLAYGROUND_RULES.md` section 13). No engine |
| Auditor (conformity audit) | Read-only audit of a fresh build against the directive's checklist and the playground rules | Nothing on disk; returns entries as its final message | Directive: `fable 5.1 medium` (`.agents/parallel_prompt.md` line 59). Audit directive: `opus 5.5 medium` (`.agents/audit_prompt.md` line 100). Practice: fable, read-only, in the owner-decision rounds of 2026-11-13 (`.ignore/owner_decisions.md` line 857) and in a later round (line 875), both recorded as "audited (fable, read-only)"; haiku in the 2026-11-18 audits of 150, 153, 156, 157 and 131 (`wave_results.md`, DONE 19 and 23) | Read-only tools; no build, no test, no python, no run (`.agents/audit_prompt.md` lines 108-110) |
| Pre-check or sweep worker | Reads many open entries or many ideas and grades them, or measures a short pre-check | A table of the answers, stored under `.ignore/audit/` (the sweep of item 118 is `.ignore/audit/todo_sweep_2026-11-17.tsv`) | Not recorded per worker. Two sweeps on record: 15 read-only agents, 20 entries each (`.ignore/owner_decisions.md` item 118); 14 near-miss audits, one per idea (item 117) | Read-only. A pre-check measurement is a run and is held until the main session starts it (section 4.5) |
| Document writer | Writes a plan file, a guide, a deployment note, an options file, or a handbook chapter | Its own file(s) only | haiku (`wave_results.md`: the impostor-options worker, the Vercel-preparation worker, the workflow-map worker "haiku, 13 used", and the chapter writers) | Its own file only; the main session edits everything else |
| Page builder | Builds or reworks an interactive HTML or Babylon.js page in `.dsh/artifacts/` | Its own page folder | Not recorded in the notes | The main session browser-checks each page before it is linked (`wave_results.md`, DONE 7 and 8) |
| Guard or lint writer | Writes a lint, a scanner or a run-queue refusal, with its tests | The named lint file, its baseline file and its own tests | Queue guard: haiku (`wave_results.md`, DONE 21). Two lints of the first wave: not recorded | The guard must not edit its own baseline to pass (rule R17) |

Sources for the table: `.agents/parallel_prompt.md` lines 55-59 (topology); `.ignore/owner_decisions.md` items 117, 118, 124 and the lines cited; `scratchpad` file `wave_results.md` (per task notes); `scratchpad` file `wave_brief.md` (hard rules). "Not recorded" means the notes do not name a model for that worker. Section 10 asks the owner to decide the model policy.

### 4.2 Budgets and limits

| Name | Value | Meaning | Source |
|---|---|---|---|
| Daily budget of small-model workers | 50 a day | A guide, not a hard limit: it may be exceeded when the work needs it. The notes count 25 used at the handbook launch and 46 used on 2026-11-18 (`wave_results.md` lines 184 and 351); the count resets the next day (line 374) | `playground/PLAYGROUND_RULES.md` section 17 ("Worker budget", 2026-11-18 22:53); `.ignore/owner_decisions.md` item 124 (d); `wave_results.md` |
| Concurrent subagents ceiling | 50 | Maximum running at once; a ceiling, not a target | `memory: subagent-cap-50` |
| Concurrency limit for workers | 20 at once | Owner's rule. No worker runs while a timed run is timing. The 2026-11-18 wave ran about 20 at the same time | `playground/PLAYGROUND_RULES.md` section 17 ("Worker budget"); `scratchpad` file `wave_brief.md`, line 4 |
| Full-run estimate limit | 3 hours at most; stopped at 150 % of the estimate | A longer run waits for the owner. Estimate stages were wrong or empty before a completed quick run (`wave_results.md` line 272) | `playground/PLAYGROUND_RULES.md` section 16 and section 17 ("Limits") |
| Read-only fan-out, 2026-11-17 | 15 agents | Todo sweep, 20 entries each, 300 entries | `.ignore/owner_decisions.md` item 118 |
| Read-only fan-out, 2026-11-17 | 14 agents | Near-miss audits, one per idea | `.ignore/owner_decisions.md` item 117 |
| Single command limit for a worker | 3 minutes | Keep any one command under 3 minutes | `scratchpad` file `wave_brief.md`, "Hard rules" |
| Tool-round budget per worker | 40 (example) | The directive asks each brief to state a maximum number of tool rounds, "for example 40", and a deliverable that must exist by the halfway point | `.agents/parallel_prompt.md` AGENT WORKFLOW RULE 8 (line 351) |
| Probe count before a stop | 2 | A worker with no new file progress across two probes is stopped and re-briefed narrower | `.agents/parallel_prompt.md` AGENT WORKFLOW RULE 8 (line 354-355) |
| Builder report length | under 300 words | | `scratchpad` file `wave_brief.md`, "Your report" |
| Document or chapter report length | under 150 words | | `scratchpad` file `chapter_brief.md`, "Your report" |
| Build tree of a worker | `build-variants/xNN/` | One tree per worker tool, never `build/` | `.agents/AGENTS.md` role 7 (lines 225-227); `playground/149_gpu_resident_visibility/cpp/build_tool.bat` line 12 (`BIN=%REPO%\build-variants\x149`) |
| Parked work folder | `.ignore/parked/<date>/` | Where partial work of a stopped worker goes | `.ignore/parked/2026-11-18/` (folders `151_frustum_early_stop_gpu_network`, `152_node_lod_gpu_network`) |
| Timed-run load limit | 8 % foreign CPU load (`DEFAULT_MAX_CPU_LOAD = 8.0`) | Samples above the limit make the hardware record INVALID; the records of the 2026-11-18 wave show this. A git client left open (GitHub Desktop) and OneDrive sync both add foreign load (section 9) | `.ignore/owner_decisions.md` item 120 (samples #42, 55, 69 "over the 8 % limit"); `tools/bench/preflight.py` line 62; `tools/bench/run_measured.py` line 706 (`preflight.load_limit`) |
| Quick-run estimate limit | about 30 min per stage | A stage over about 30 min is fixed before the run, not after | `playground/PLAYGROUND_RULES.md` section 14, "pre-check lists every stage" |
| Room-to-win threshold | about 2 % | Under about 2 % room the idea is put to rest, not run | `playground/PLAYGROUND_RULES.md` section 14, last paragraphs |
| Idle shell cleanup | by the subagent before it reports | Background shells must be stopped; the main session checks for leftovers | `memory: close-background-shells` |

### 4.3 Files and markers

| Item | Where | Meaning | Source |
|---|---|---|---|
| Reservation tag | `[currently being worked on , avoid edits ] ` after the checkbox | Entry is taken; other agents skip it | `.agents/parallel_prompt.md` lines 164-175 |
| Completion note | `[completed by [<session-id>]]` | Written when the entry is ticked | `.agents/parallel_prompt.md` line 173 |
| Brief file (example) | `scratchpad` `wave_brief.md`, `chapter_brief.md` | The model briefs of the 2026-11-18 wave | session scratch folder (not in the repository) |
| Wave notes (example) | `scratchpad` `wave_results.md` | The main session's record of each worker's report and its merge | session scratch folder (not in the repository) |
| Directive | `.agents/parallel_prompt.md` | Orchestration protocol (topology, phases, invariants, rules 1-10) | the file itself |
| Audit directive | `.agents/audit_prompt.md` | Seven-layer read-only audit, finding format, verdict trust | the file itself |
| Other agent directives | `.agents/execute_prompt.md`, `bugfix_prompt.md`, `plan_prompt.md`, `grade_prompt.md`, `loop_prompt.md`, `debug.md`, `dependencies.md` | Single-agent prompts for execution, fixes, planning, grading, loops, debugging and dependencies. They reuse the parallel directive's reservation and build rules (for example `loop_prompt.md` line 16) | each file |
| Skills folder | `.agents/skills/` | `delegator` (dispatch via `dsh-ctl`), `swe-auditor` (audit report with timestamped name), `babylon-3d`, `plantuml`, `skill-examples` | `.agents/skills/*/SKILL.md` |
| Plan file of a builder | `.ignore/implementation/plan_<name>.md` | The plan the builder writes (gate PROPOSED until the owner confirms) | `scratchpad` `wave_brief.md`, "Owner's rules" (plan file rule); e.g. `.ignore/implementation/plan_gpu_resident_visibility.md` |
| Queue line | `.ignore/todo/queue.md` | One line per task by the same id as its todo entry | `memory: todo-and-queue-files` |
| SECOND WAVE line | `.ignore/todo/queue.md` line 114 | Record of the second wave: 7 haiku workers and their scope | `.ignore/todo/queue.md` line 114 |
| Owner decision record | `.ignore/owner_decisions.md` items 117 to 124 | Records of the audits, sweeps and the build wave | the file itself |

### 4.4 Isolation matrix

Rows are the things a worker might be tempted to touch. Columns say who may write them. "Brief" means the worker may write it only when its brief names the exact file.

| Path or record | Builder | In-place fixer | Auditor | Pre-check | Document writer | Main session | Why |
|---|---|---|---|---|---|---|---|
| `playground/NN_new_idea/` (new folder) | yes | no | no | no | no | merges | one writer per folder |
| `playground/NN_existing/` (one idea) | no | brief | no | no | no | no | one writer per idea |
| `playground/_shared/` | no | no | no | no | no | yes (shared code) | changing it changes every idea's shared hash and stales their verdicts (`memory: isolate-new-ideas`) |
| `src/`, `include/nosp/` (engine) | no | no | no | no | no | yes | engine is shared by all ideas (`memory: isolate-new-ideas`) |
| `build/` (canonical build) | no | no | no | no | no | yes | the one canonical build (`.agents/AGENTS.md` role 7) |
| `build-variants/xNN/` | own only | own only | no | no | no | yes | one tree per tool (`.agents/AGENTS.md` role 7) |
| `winning_ideas/`; the playground folders and outputs of the winners (09, 14, 47, 56, 59, 61, 62, 75, 81, 125, 145, 146, 147, 149, 157, 160, 162) and of the frozen passes (23, 24, 98, 100, 108) | no | no | no | no | no | only the graduation tool (copies to `winning_ideas/`) | winners and frozen passes (`playground/PLAYGROUND_RULES.md` section 13; section 17, "Winners as of 2026-11-19" and "Frozen, not graduated"). The 2026-11-18 wave brief named an older, shorter list |
| Another idea's `_output/` | no | no | no | read only | no | yes | outputs are evidence |
| `doc/ideas/*` (catalog, README, cards, lineage) | no | no | no | no | no | yes | generated and merged by the main session (`.agents/AGENTS.md` role 9) |
| `.ignore/todo/*.md`, `.agents/todo.md` | no | no | no | no | no | yes (single writer) | `.agents/parallel_prompt.md` AGENT WORKFLOW RULE 2 |
| `.ignore/todo/queue.md` | no | no | no | no | no | yes | queue is the main session's record (`memory: todo-and-queue-files`) |
| `.ignore/owner_decisions.md` | no | no | no | no | no | yes | owner record |
| `.agents/*` | no | no | no | no | no | yes | directive files (`wave_brief.md`, hard rules) |
| `tests/lint/*` and baselines | brief only | brief only | no | no | no | yes | lints are shared; a worker that adds one names it in its brief (2026-11-18: the cpu-network lint and the queue-todo lint) |
| `tools/runq/*` (the queue) | brief only | brief only | no | no | no | yes | the run queue refuses runs; a worker built the refusal under a brief (`wave_results.md`, DONE 21) |
| `.dsh/artifacts/*` (pages) | page builder only | no | no | no | no | browser check | owner publishes |
| `doc/workflow/*` | no | no | no | no | own chapter file only | yes | handbook files are assigned per chapter (`scratchpad` `chapter_brief.md`) |

The rule the matrix states: the allow-list is the whole write set (`.agents/parallel_prompt.md` AGENT WORKFLOW RULE 7). Anything not on the list is read only, and a worker that needs another path stops and reports (rule 3 of the same list).

### 4.5 What a worker may run

| Activity | Builder | In-place fixer | Auditor | Pre-check | Document writer | Source of the rule |
|---|---|---|---|---|---|---|
| Edit files in its allow-list | yes | yes (its list) | no | no | yes (its file) | wave brief; directive rule 3 |
| Build its own tool into `build-variants/xNN/` with its own `build_tool.bat` | yes | yes | no | no | no | wave brief, "Hard rules" (allowed); directive forbids it (`.agents/parallel_prompt.md` lines 67-74) |
| Run the tool's self-check (`selfcheck`, `gpu-self-check`, `gl-check`) | yes | yes | no | no | no | wave brief (allowed) |
| Run its own idea's unit tests (`python -m pytest playground/NN/tests`) | yes | yes | no | no | no | wave brief (allowed); directive forbids it |
| Run `integrity.py --static <idea>` | yes | yes | no | no | no | wave brief (named in the report) |
| Run a flow (`run_all.bat`, `run_flow.py` quick or full) | no | no | no | no | no | wave brief; `memory: build-only-no-heavy-runs` |
| Run a pre-check that measures time | no | no | no | held | no | the main session starts it when no run is in progress (`wave_results.md`, HOLD line) |
| Train a network | no (on the CPU: never) | no | no | no | no | `playground/PLAYGROUND_RULES.md` section 14, "No CPU training, ever" |
| Timed benchmark | no | no | no | no | no | wave brief |
| Start any agent or subagent during a timed stage | no | no | no | no | no | `memory: no-git-or-agents-during-timing` |
| Git commands that change state | no | no | no | no | no | directive git ban (`.agents/parallel_prompt.md` lines 15-22) |
| Read-only git (`status`, `diff`, `log`) | yes | yes | yes | yes | yes | directive (inspection commands allowed) |
| Background shells | only if stopped before the report | same | same | same | same | `memory: close-background-shells` |
| Searches | inside the repository only | same | same | same | same | `memory: no-filesystem-wide-find`; directive rule 10 |
| Parallel `-j` tests | invariant tests only | same | no | no | no | `memory: parallel-only-invariant-tests` |

### 4.6 Lints and guards that touch orchestration

| Guard | File | What it checks | Enforcement |
|---|---|---|---|
| Tick consistency | `tests/lint/test_todo_tick_consistency.py` | A `[x]` parent keeps no open sub-task (ratchet, baseline `tests/lint/todo_tick_baseline.txt`) | CTest through the lint suite; run after every tracker write |
| Mirror consistency | `tests/lint/test_todo_mirror_consistency.py` | An entry in two files has one tick state (ratchet, `todo_mirror_baseline.txt`) | lint |
| Done-when consistency | `tests/lint/test_todo_done_when_consistency.py` | A ticked entry does not say its own criterion is UNMET (ratchet, `todo_done_when_baseline.txt`) | lint |
| Queue ids | `tests/lint/test_queue_todo_ids.py` | Every `(todo: id)` in `queue.md` names a todo entry (ratchet, `tests/lint/queue_todo_ids_baseline.txt`) | lint; written 2026-11-18 (`wave_results.md`, DONE 3) |
| CPU network work | `tests/lint/test_no_cpu_network_work.py` | No CPU network hit in an idea without a declared `cpu_network_work` exemption (ratchet, `tests/lint/cpu_network_baseline.txt`) | lint; the queue refuses such ideas (`tools/runq/lanes.py`, line 86 `CPU_SCANNER`, line 416 `env_refusal`) |
| Queue refusal | `tools/runq/lanes.py` (module docstring, lines 31-34) | Refuses to start a run of an idea with undeclared CPU network work; refuses to start at all when `NOSP_ALLOW_CPU_TRAIN` is set | `tools/runq/tests/` (61 tests when built, `wave_results.md` DONE 21; the six test files hold 131 test functions now) |
| Integrity | `playground/_shared/integrity.py` | Per idea: no-fake-data, launcher, exit codes, verdict matches gate, verdict legitimate (checks C1 to C6 in its docstring; the static set is C1, C2 and C4) | `--static <idea>` by the worker; full set by the main session |
| Critical path | `.ignore/scripts/critical-path.mjs` | Regenerates the graph between the markers of todo.md when entries are closed or reopened | `.agents/parallel_prompt.md` AGENT WORKFLOW RULE 2 (`--check` is a CTest) |
| Timed-run lock | `tools/runq/timed_lock.py` (lock file `tools/runq/state/TIMED_RUN.lock`) | Exists only for the measured window (try / finally). `--check` exits 0 when free and 3 while a timed run holds it | `tools/runq/timed_lock.py` docstring (lines 5-10); `tools/runq/lanes.py` lines 39-40 |

### 4.7 Worker report fields

A builder's report, in order (`scratchpad` `wave_brief.md`, "Your report"):

| Field | Content |
|---|---|
| Files | Created or changed, with paths |
| Verified | Test counts, the self-check result, `integrity.py --static <idea>` result |
| Missing | What is not built, not tested, or not verified |
| Gate | The proposed gate in one sentence (PROPOSED; the owner confirms) |
| Room to win | Numbers from the parent idea's recorded run, with the file they come from |
| Catalog | The catalog entry text: id, family, one line, parent idea |
| Todo and queue | One-line todo text and one-line queue text for the main session to merge |
| Command lines | The quick run and the full run command lines, not run |

A chapter or document writer's report: files written, line counts, diagrams or tables, open points, what could not be verified (`scratchpad` `chapter_brief.md`, "Your report").

An auditor's report: the verdict schema of the directive (`.agents/parallel_prompt.md` lines 250-259: Status PASS, REVISE or FAIL; Inspected Files; the gate lines; Findings with line numbers) or the entry format of the audit directive (`.agents/audit_prompt.md` lines 121-138).

---

## 5. What passes and what fails

A worker's hand-back is accepted only when every gate below passes. The main session runs the gates; the worker does not decide acceptance.

| Gate | Pass condition | Fail leads to | Source |
|---|---|---|---|
| G1 Allow-list | Every changed path is in the brief's allow-list (attributed diff); no unattributed path | Discard the unauthorised edit, or report it to the owner, never keep it silently | `.agents/parallel_prompt.md` Phase 3 (lines 218-220); AGENT WORKFLOW RULES 4 and 9 |
| G2 Tests | The idea's unit tests pass when the main session re-runs them | Fixer brief | `wave_results.md` ("All ideas' tests ... pass centrally") |
| G3 Integrity | `integrity.py --static` reports OK; REVIEW is accepted only with a named inherited cause (for example "inherited rule-9 note") | BROKEN: fixer brief, the idea stays unrun. REVIEW: the inherited cause is written in the idea's own notes | `playground/_shared/integrity.py` docstring (OK, BROKEN, REVIEW, N/A) |
| G4 Lints | Tick, mirror, done-when, queue-ids, CPU-network lints pass; baselines regenerated only when the scanner's hits really changed | Fix the tracker, or the idea. A baseline is never edited to pass | section 4.6; `playground/PLAYGROUND_RULES.md` section 10 (integrity counts only with OK) |
| G5 Numbers | Each number in the report matches the file it names (precheck file, verdict, log) | Correct the number in the merge, or send the figure back to the worker | `wave_results.md`: the precheck numbers are marked "indicative, busy machine" |
| G6 Audit | No S0 open; every S1 fixed or explicitly accepted by the owner | Fixer brief for S0 and S1, re-audit by a read-only worker | `.agents/audit_prompt.md` severity calibration (lines 140-147) and Phase 3 |
| G7 No run | No flow, training or timed run happened (check the worker's command list and the run log) | Record the run as invalid for its purpose and re-do the measurement in the queue | section 4.5; `playground/PLAYGROUND_RULES.md` section 14 |
| G8 Report complete | All fields of section 4.7 present; under the length limit | Ask the worker for the missing fields, or write them from the files | `scratchpad` `wave_brief.md`, "Your report" |
| G9 Gate and status | The gate is written as PROPOSED, the flow is INCOMPLETE until `gate.declared` is true | The owner confirms the gate; until then the idea is not queued | `wave_results.md` (149: "Both runs end INCOMPLETE until gate.declared is true") |
| G10 CPU network | The scanner shows no undeclared CPU network hit; any declared one has a reason and is named to the owner | Fixer brief to move the work to the GPU or to declare it, after the owner's decision | `playground/PLAYGROUND_RULES.md` section 14; `tests/lint/test_no_cpu_network_work.py` |

Outcomes after the gates:

| Outcome | Next step |
|---|---|
| All gates pass | Merge (step 11), then commit when the owner asks (step 12) |
| Gates G2 to G5 fail on one idea | Fixer brief for that idea only |
| G6 finds an S0 | The idea's result cannot be trusted until fixed and re-audited |
| Worker stopped with partial work | Park the partial folder under `.ignore/parked/<date>/`, record it in the queue as stopped, re-brief narrower |
| Owner says stop | Stop every worker; park partial work; answer the owner's question first (no file states this order; see section 10, open point 20) |

Sources for the outcomes: `.agents/parallel_prompt.md` rule 5 and 8; `.ignore/owner_decisions.md` item 119 ("the first set of workers was cut off by the owner's stop and restarted"); `.ignore/parked/2026-11-18/`.

---

## 6. Rules

Each rule is numbered. The source is a rules file, an owner decision item, or code. Enforcement is the guard or test by name, or "manual check".

| No. | Rule (plain words) | Source | Enforcement |
|---|---|---|---|
| R1 | Only the main session builds the canonical `build/`, runs CTest, and runs flows, training and benchmarks | `.agents/parallel_prompt.md` lines 84-85 and Phase 5 (lines 266-297) | Manual check; `run_measured.bat` for timed runs |
| R2 | A worker never runs cmake, ctest, ninja, msbuild, compilers, pytest or a run script in the directive's sense. The 2026-11-18 wave lets a worker build its own tool into `build-variants/xNN/` and run its own tests. The two texts differ (section 10) | Directive: `.agents/parallel_prompt.md` lines 67-74; wave brief: `wave_brief.md`, "Hard rules" | Manual check; the build script names its own tree (`cpp/build_tool.bat`) |
| R3 | Every worker brief names the exact allow-list ("EXCLUSIVE FILE OWNERSHIP") | `.agents/parallel_prompt.md` AGENT WORKFLOW RULES 3 and 7 | Manual check at dispatch |
| R4 | No two writers on the same file in one wave; a successor starts only after its predecessor has reported | `.agents/parallel_prompt.md` Phase 1 (lines 145-148); `.agents/parallel_prompt.md` rule 1 | Manual check; the file allow-lists of each brief |
| R5 | Only the main session writes the trackers (`.ignore/todo/*`, `.agents/todo.md`, `.ignore/implementation/*` by the main session, `.ignore/benchmark_results/*`) | `.agents/parallel_prompt.md` AGENT WORKFLOW RULE 2 | Manual check; `tests/lint/test_todo_tick_consistency.py` detects the symptoms, not the writer |
| R6 | Before writing a tracker file, re-read the lines it will change, because another session may have written since | `.agents/parallel_prompt.md` AGENT WORKFLOW RULE 2 | Manual check |
| R7 | Every todo entry a wave touches is reserved with the in-progress tag before dispatch, and the tag is removed when the entry is finished | `.agents/parallel_prompt.md` Phase 1 step 4 and Phase 6; `memory: mark-todo-in-progress`; `.ignore/owner_decisions.md` item 118 (d) | Manual check. No code reads the tag (section 10) |
| R8 | A brief states the worker's scope and the rules that bind it, and the main session never waits indefinitely on a worker | `.agents/parallel_prompt.md` rule 5 (lines 339-341) and Phase 2 (lines 182-190) | Manual check |
| R9 | The worker's git use is read-only: no add, commit, push, checkout, branch, merge, rebase, reset, stash, clean, tag or pull | `.agents/parallel_prompt.md` lines 15-22 and 246-247 (auditor: "Git Ban Audit"); the wave brief, "Hard rules" | Manual check; the audit's git ban check |
| R10 | After any fan-out the main session lists the changed paths and attributes each to a lane or to itself; an unattributed path is reported to the owner, never kept silently | `.agents/parallel_prompt.md` AGENT WORKFLOW RULES 4 and 9 (lines 336-359); item 119 (the main session "checked ... no change in git") | Manual check (`git status --porcelain`) |
| R11 | A worker that is not allowed to edit a path stops and reports, instead of editing it | `.agents/parallel_prompt.md` AGENT WORKFLOW RULE 3 (lines 333-335) | Manual check; the report field "Missing" |
| R12 | A worker that goes beyond its brief has the change reverted or re-briefed, and the change is recorded | `.agents/parallel_prompt.md` Phase 3 step 3 (line 220); owner decision item 119 (a worker's extra step is recorded, not hidden) | Manual check (see example 7.4) |
| R13 | A stopped worker's partial work is parked, not deleted, and not left in the idea folder | `.ignore/parked/2026-11-18/` (two folders); `wave_results.md` (the "AT REST 12:20" entry) | Manual check |
| R14 | Winners are never changed by a worker. The change of a winner needs the owner's multiple-choice answer, and "no answer" is not yes | `.agents/parallel_prompt.md` line 392 (REPO RULE); `playground/PLAYGROUND_RULES.md` section 13; `memory: no-change-to-winning-ideas` | Manual check. The queue code read for this chapter (`tools/runq/lanes.py`) names no winner; no code refuses a winner's run (open point 15) |
| R15 | Each new idea lives in its own new folder with the required parts (README card, `configs/`, `scripts/run_flow.py`, `run_all.bat`, `cpp/` with its own `build_tool.bat`, `tests/`) | `scratchpad` `wave_brief.md`, "Owner's rules"; `.agents/AGENTS.md` role 5 | Manual check; `integrity.py --static` checks the flow |
| R16 | No CPU training, ever. Network work runs on the GPU in every stage. A CPU network path needs a written `cpu_network_work` declaration with a reason | `playground/PLAYGROUND_RULES.md` section 14; `.ignore/owner_decisions.md` item 124 (e) | `tests/lint/test_no_cpu_network_work.py`; `tools/runq/lanes.py` refusal |
| R17 | A guard or baseline is not edited to make a check pass. Baselines are regenerated only when the real hits changed, and then by the main session | `tests/lint/test_no_cpu_network_work.py` docstring (the baseline "can only shrink"); `tests/lint/test_queue_todo_ids.py` docstring | Lint ratchet: a new hit fails the lint |
| R18 | A builder's tests are its own idea's tests, never the whole suite; a worker keeps any command under 3 minutes | `scratchpad` `wave_brief.md`, "Hard rules" | Manual check |
| R19 | A worker's background shells are stopped before it reports; the main session checks for leftovers and ends only processes it can prove are its own | `memory: close-background-shells`; `memory: check-stale-run-chains` | Manual check |
| R20 | Run chains are listed and stopped with the stop-run-chain skill, not with a task stop, because a task stop leaves child processes | `memory: check-stale-run-chains`; skill `stop-run-chain` | Manual check |
| R21 | No worker, subagent, git commit or build runs while a timed run is in its timed stage. Commits and agents wait for the cooldown | `memory: no-git-or-agents-during-timing`; `.ignore/owner_decisions.md` item 120 | `python tools/runq/timed_lock.py --check` (exit 3 while a timed run holds the lock); manual check; the hardware record (`tools/bench/run_measured.py` foreign-load samples) marks a run INVALID when foreign load is high |
| R22 | Independent checks of a fresh build are read only. The audit never edits code, tests, data, configs or verdicts, and never changes a gate | `.agents/audit_prompt.md` lines 410-413 (hard constraints) and lines 108-110 (read-only notice) | Manual check |
| R23 | A finding needs a `path:line` citation and a quoted line. A finding without one is a hypothesis | `.agents/audit_prompt.md` line 115 | Manual check by the main session in Phase 3 |
| R24 | The main session re-checks every S0 and S1 finding before it becomes a backlog entry | `.agents/audit_prompt.md` Phase 3 (lines 342-348) | Manual check |
| R25 | Holes (wrongly hidden parts) are reported, never a pass or fail criterion | `scratchpad` `wave_brief.md`, "Owner's rules"; `.ignore/owner_decisions.md` item 113 | Manual check; gates count them as information |
| R26 | Every cost of a method is inside the gated time, and p50, p95 and p99 are reported per decision | `scratchpad` `wave_brief.md`, "Owner's rules" | Manual check; the idea's own tool reports them |
| R27 | A new idea has an estimate stage, so a stage is never queued blind | `scratchpad` `wave_brief.md`, "Owner's rules" | Manual check; the stage list in the flow |
| R28 | The quick run is run and audited before any full run; the quick run is a smoke test, never a verdict | `playground/PLAYGROUND_RULES.md` section 5 and section 14 ("Quick runs first"); `.ignore/todo/queue.md` line 120 (ORDER NOW) | Manual check; the queue writes `mode` |
| R29 | A clean full-run PASS is graduated at once and the owner is told afterwards; a PASS that is not clean is reported first. A PASS whose only faster reported arm is a sibling variant that is itself a winner also graduates at once | `playground/PLAYGROUND_RULES.md` section 11 and section 17 ("Sibling winner"); `.ignore/owner_decisions.md` item 122 (i) | `tools/runq/graduate_if_clean.py` (decides clean; `--apply` graduates; reports "cannot tell" for arms); `tools/docs/graduate_idea.py` (copies the winner); `tests/lint/test_winning_ideas.py`; sibling rule: manual check |
| R30 | Commits are one title line, with no body and no co-author line. Commits and pushes are the main session's, after the owner has asked | `memory: commit-title-only`; `.agents/parallel_prompt.md` line 22 (directive: commits reserved for the human user, see section 10) | Manual check |
| R31 | English only in code comments, reports, briefs and documents | `.agents/parallel_prompt.md` line 25; `scratchpad` `wave_brief.md` ("English only") | Manual check |
| R32 | Workers do not write a report file; their report is the final message. The main session writes what it keeps | `.agents/audit_prompt.md` line 26 (sub-auditors write nothing); `scratchpad` `wave_brief.md` ("Your report") | Manual check |
| R33 | Between a full run and the owner's decision on it, the idea's code, config and tool are not edited, not even to fix its estimate stage. The fix goes into a later variant or waits for the decision | `playground/PLAYGROUND_RULES.md` section 17 ("A verdict's code stays as it ran") | Manual check |
| R34 | To time an idea again, start its flow from the timing stage and check the timing files' dates. A queued run that only resumes finished stages re-times nothing | `playground/PLAYGROUND_RULES.md` section 17 ("A resume is not a re-run") | Manual check; `playground/_shared/integrity.py` C5 checks the hashes of resumed stages |
| R35 | A full run starts only when its estimate is 3 hours or less, and it is stopped at 150 % of its estimate. A longer run waits for the owner. The estimate comes from a completed run of the same code at full settings where one exists | `playground/PLAYGROUND_RULES.md` section 16 (last paragraphs) and section 17 ("Limits") | Manual check |
| R36 | New ideas carry the standard gate: the whole frame time below the strongest baseline and below the whole-mesh draw, on every mesh size, worst of 3 seeds, the confidence range's upper end below 1, every cost timed, holes reported only. A measurement idea has no pass or fail. Tuning uses views that are not the held-out views, with settings frozen before the verdict | `playground/PLAYGROUND_RULES.md` section 16 ("Standard gate") and section 17 ("Standard gate for new ideas", "Tuning") | Manual check |
| R37 | At most 20 workers at once, and none while a timed run is timing. The daily budget of 50 small-model workers is a guide, not a hard limit | `playground/PLAYGROUND_RULES.md` section 17 ("Worker budget") | Manual check |
| R38 | A git client left open (GitHub Desktop) starts `git` by itself and makes a run's hardware record INVALID; sync software (OneDrive) adds foreign load. The main session cannot close the owner's applications, so it says so in the inbox | `playground/PLAYGROUND_RULES.md` section 17 ("Foreign tools during a run"); `.ignore/owner_decisions.md` item 120 | Manual check; the foreign-load samples of `tools/bench/run_measured.py` |
| R39 | The Intel 155U machine is not used for any work of this kind | `scratchpad` `wave_brief.md`, "Added 2026-11-18 afternoon" | Manual check |

---

## 7. Worked examples

### 7.1 A queue line and its todo entry (the same id)

A queue line and the todo entry with the same id, `build-165-configurable-onion`. The queue line, from `.ignore/todo/queue.md` line 25 (shortened; leading spaces removed):

```
- [!] idea 165: PASS 3/3, audited clean, hardware record invalid by one OneDrive sample: graduate or re-run quiet (inbox graduate-165) (todo: build-165-configurable-onion)
```

The queue line names the todo entry in `(todo: <id>)`, and the todo entry carries the same id in bold. The todo entry (shortened from `.ignore/todo/todo.md` line 72):

```
- [x] 🔥 **HIGH PRIORITY** 🆕 **build-165-configurable-onion** (main session, 2026-11-18 23:54, from worker wave 1): idea 165 `165_configurable_onion_cache`: anchors K, zone size, outer layer, linear or bucketed search, per-view or tour protocol; tuned on separate tuning views for whole frame time; gated against winner 160's V2 setting and the whole mesh; then tests, catalog, quick audited, full run. RESULT 2026-11-19: ...
```

What to notice: the checkbox, the priority marker, the id in bold, the author and date in brackets, and the plain description after the colon. The entry is ticked `[x]` on line 72 of `.ignore/todo/todo.md`: its build and tests are done. The queue line (line 25 of `.ignore/todo/queue.md`) still says what waits for the owner.  Source of the text: `.ignore/todo/todo.md` line 72 (shortened here; the owner's own wording is not reproduced).

### 7.2 The 2026-11-18 build wave (worked example of a whole wave)

Source for every row: `.ignore/owner_decisions.md` item 124 (f) and (g), `.ignore/todo/queue.md` section 1 and section 3, `scratchpad` file `wave_results.md` (the main session's notes). Model: "main" means the main model that the first 20 workers kept (item 124 (d)); "haiku" means the small model. "Not recorded" means the notes do not name the model.

| Task | Kind | Model | Files owned (allow-list) | Outcome (notes, 2026-11-18) |
|---|---|---|---|---|
| 149 gpu_resident_visibility (owner's new idea) | Builder, new idea | main (first wave) | `playground/149_gpu_resident_visibility/`; `.ignore/implementation/plan_gpu_resident_visibility.md`; `build-variants/x149/` | Built, not run: 25 tests, integrity OK, selfcheck OK; precheck indicative (busy machine); nine settings left for the owner (verdict arm, camera path, timer, A/A limits, and others). Catalog family culling; the one-line text names ideas 123, 125 and 145; todo `all-gpu-learned-visibility` |
| 150 shadow_caster_gpu_network (idea 109 on the GPU) | Builder, variant | main (first wave) | `playground/150_shadow_caster_gpu_network/`; `plan_shadow_caster_gpu_network.md` | Built, not run: 44 tests, integrity OK, 45 pins. Audit found a CPU-trained network that did not block the verdict (S1), fixed. `playground/_output/150_.../` existed though no run was made: to inspect before merge |
| 151 frustum_early_stop_gpu_network (idea 120 on the GPU) | Builder, variant | main (first wave) | `playground/151_frustum_early_stop_gpu_network/` | Stopped at rest: the parent 120 fails 2 of 3 tiers even with inference free (notes, "AT REST 12:20"); partial folder parked in `.ignore/parked/2026-11-18/151_frustum_early_stop_gpu_network/` |
| 152 node_lod_gpu_network (idea 102 on the GPU) | Builder, variant | main (first wave) | `playground/152_node_lod_gpu_network/` | Stopped at rest (learned arm equals distance rule on 67 % to 100 % of views); parked in `.ignore/parked/2026-11-18/152_node_lod_gpu_network/` |
| 153 tiled_lights_gpu_network (idea 140 on the GPU) | Builder, variant | main (first wave) | `playground/153_tiled_lights_gpu_network/`; `plan_tiled_lights_gpu_network.md` | Built, not run: 31 tests, integrity OK. Own arithmetic: "likely none" room (network 2.8 times the exact cost per frame). Owner decision: at rest, no variant. Audit S1 fixed (CPU fallback guard) |
| 154 part_lod_margin_gpu (idea 124 with margin and GPU) | Builder, variant | main (first wave) | `playground/154_part_lod_margin_gpu/`; `plan_part_lod_margin_gpu.md` | Built, not run: 52 tests, integrity OK; gate proposed; full run estimate 3.8 h (notes). Room: 8 / 28 / 40 us left for inference on the three tiers |
| 155 pooled_mask_vs_whole_mesh (idea 122 pooled only) | Builder, variant | main (first wave) | `playground/155_pooled_mask_vs_whole_mesh/`; `plan_pooled_mask_vs_whole_mesh.md` | Built, not run: 42 tests, integrity OK, 108 pins. Finding: winner 125's fixed mask hides 21 % to 84 % of visible groups, so its speed is not a fair bar |
| 156 structure_walk_time_check | Builder, measurement | main (first wave) | `playground/156_structure_walk_time_check/`; `plan_structure_walk_time_check.md` | Built, not run: 26 tests, selfcheck 331 OK, integrity OK. Octree and k-d tree not timed (no counted form in the engine). Todo `structure-time-check` (HIGH) |
| 157 grid_classifier_offset_bins (idea 130) | Builder, variant | main (first wave) | `playground/157_grid_classifier_offset_bins/`; `plan_grid_classifier_offset_bins.md` | Built. The worker made four stages refuse the declared CPU path (a scope overreach, see 7.5). Fixed by a fixer; owner accepted the small CPU decision path (about 2.4 us per view). Room thin (about 1 %) |
| 158 onion_low_latency_gpu | Builder, then finisher | haiku (finisher) | `playground/158_onion_low_latency_gpu/`; `plan_onion_low_latency_gpu.md` | Partial at first (`wave_results.md` line 160, "PARTIAL 27": the flow had only source, estimate and tool stages; integrity BROKEN). The finisher completed the flow (47 tests, integrity OK, gate declared; notes line 334). At the end of the wave timing was BLOCKED for lack of a triangle-to-group map (line 175) |
| 126 free_view_predictive_masks (run-time GPU inference, in place) | In-place fixer | main (first wave) | `playground/126_free_view_predictive_masks/` only | Changed in place: 82 tests, integrity OK. Two old tool bugs found; earlier 126 results were wrong. Full run estimate 6.7 h. Owner: at rest, no variant |
| 131 onion_anchor_gating (run-time GPU inference, in place) | In-place fixer, then fixers | main (first wave); haiku (fixers) | `playground/131_onion_anchor_gating/` | Changed in place: 102 tests, integrity OK. Audit S1 items handled by haiku fixers: the undeclared CPU recheck removed, the fidelity wording fixed, the gate text left for the owner to reword with a PROPOSED note. Owner: quick run only, then decide |
| 123 occlusion_gpu_driven_culling (CPU inference removed) | In-place fixer | haiku | `playground/123_occlusion_gpu_driven_culling/scripts/` (cpp untouched) | Done: 57 tests, integrity OK, scanner 0 hits. The "cpu_mask" arm stays, reported and never gated |
| Queue guard | Guard writer | haiku | `tools/runq/lanes.py`, `tools/runq/tests/` | Built: refuses undeclared CPU network work and `NOSP_ALLOW_CPU_TRAIN`; 61 tests. At the snapshot in the notes it blocked 126 and 131 until each was declared or fixed |
| CPU-network lint and queue-id lint | Guard writer | not recorded | `tests/lint/test_no_cpu_network_work.py` and baseline; `tests/lint/test_queue_todo_ids.py` and baseline | 15 tests pass. The notes say the CPU baseline must be regenerated after the wave; the files read do not confirm that it was |
| Audit of 150, 153, 156 | Read-only auditor | haiku | none (report only) | No S0. S1: CPU-trained network recorded but not blocking. S2: unused ONNX Runtime linked in two tools; a missing `cpu_network_work` key for untimed checks |
| Audit of 157 and 131 | Read-only auditor | haiku | none (report only) | No S0. 131: five S1 items (gate wording, inner window, fidelity reference, undeclared CPU recheck, a loader that may not read one model type) and one S2 (GL timer inside the wall-time window) |
| Pages 125, 145, 134-136 (rework) | Page builder | not recorded | `.dsh/artifacts/nosp-125-live-cache-rebuilt/` and the other new pages | Browser-checked by the main session (125, 145, 134-136), no console errors; page 125's first check found a layout fault that was then fixed |
| Vercel preparation | Document or deployment writer | haiku | `.dsh/artifacts/vercel.json`, `.dsh/artifacts/DEPLOY_VERCEL.md` | About 500 local references in 190 files checked: 0 broken. Two internal files flagged for the owner's privacy decision before publishing |
| Impostor plan options | Document writer | haiku | `.ignore/implementation/plan_learned_impostor_visibility_options.md` | Six questions for the owner; recommended option written; no code |
| Workflow map and chapters | Document writers | haiku (13 used at the map worker; 25 used at the chapter launch) | `doc/workflow/WORKFLOW.md`, `workflow_graph.json`, `README.md` (map worker); one file per chapter (chapter writers) | In progress when this chapter was written |

Caption note: "first wave" means the 20 workers on the main model that the owner let stay (`.ignore/owner_decisions.md` item 124 (d)). The notes group 149 to 157, the 126 and 131 run-time workers, and the 151 and 152 workers as one first-wave set; they do not name each worker's model, so the model column is "main (first wave)" only where the notes say so by group. Treat the other cells as unrecorded.

Counts from the notes: the second wave launched with 7 haiku workers; the notes record 11 haiku used at the finisher launch of 158, 12 after the 157 fix, 13 at the workflow map worker, and 25 at the chapter launch (budget 50). The third wave (15:35, 9 haiku workers, 43 of 50 used that day) and the later work of 2026-11-18 are in `wave_results.md` from line 322; the notes count 46 of 50 used by its end (line 351).

### 7.3 A brief, in its own shape (the model for section 8)

The 2026-11-18 wave brief (`scratchpad` file `wave_brief.md`) has this shape. Only the headings and the first lines are shown here; the body is in the scratch file.

```
# Common brief for the build wave of 2026-11-18 (read fully before your task)

Repo: <path> (Windows, Git Bash). Python: <venv python>.
GPU: <card>; CUDA torch installed. About 20 workers run at the same time: stay in your own files.

## Hard rules
- Work ONLY in the files or folder your task names. Never edit: another idea's folder, the shared pipeline code,
  the engine, the canonical build, winners, a graduated idea's folder, the catalog, the todo files, the queue,
  the owner decisions, the agent directive files.
- No git commands that change anything ...
- No filesystem-wide searches ...
- No flow runs, no training runs, no timed benchmarks. Allowed: building your own tool into your own build-variants folder,
  your tool's self-check, and python -m pytest on YOUR idea's tests only. Keep any single command under 3 minutes ...
- Stop every background shell you start. Report what you could not do or verify; never present untested work as done.
- English only. No fake data in a flow.

## Owner's rules that shape the work (rules sections 8-14 too)
- Network work runs on the GPU. Training: through the shared GPU helper ...
- Run-time inference: GPU when ...
- Every cost of the method is inside the gated time. Report time per decision as p50 / p95 / p99.
- Holes are never pass / fail: counted and reported only.
- Each new idea lives in its own new folder with a README card, configs, a run script on the shared pipeline, a launcher, a cpp folder with its own build script, and tests.
- A plan file per new idea ...

## Your report (under 300 words)
Files created or changed; what works and how you verified it; what is missing; the proposed gate in one sentence;
the room to win with numbers; the catalog entry text; the one-line todo and queue text; the command lines for quick and full runs.
```

Its per-task brief (for example the 149 builder) is the common brief followed by the task paragraph, which names the folder, the owned plan file, the parent idea and the reference files to copy from (not edit). The common brief names idea 123's `cpp/src/` folder as the example to copy compute-shader and indirect-draw patterns from, and says that reading and copying from a winner is allowed.

### 7.4 Audit findings and what the main session did with them

The read-only audits of 2026-11-18 (`scratchpad` file `wave_results.md`, DONE 19, 23 and 26; owner decisions item 124):

| Finding | Severity (audit) | Where | What the main session did |
|---|---|---|---|
| 131: the gate text still says "reused ONNX session" in four files | S1 | `playground/131_onion_anchor_gating/` config, README, plan, `onion_anchor_core.py` | Gate text left for the owner to reword; a "PROPOSED rewording" note added (fixer) |
| 131: an inner loop of 8 and 4 with one wait per window biases the ratio against the cheap arm | S1 | 131's tool | The notes record the inner loop changed to 4 and 4 in the rewrite (DONE 11); the notes do not record the wait-per-window point as closed |
| 131: a build-time CPU re-check of near-threshold rows, undeclared | S1 | `onion_host_answers.py` | Re-check removed from the build path; kept a 64-pose sample declared as `cpu_network_work` |
| 150 and 153: a CPU-trained network is recorded but does not block the verdict | S1 | 150 `scripts/run_flow.py:567`, `train_net.py:77`; 153 `scripts/run_flow.py:466`, `gpu_net_core.py:352` | Fixer added a guard to every new flow (149, 150, 153, 154, 157, 126); each guard has tests |
| 150 and 156: an ONNX Runtime library is linked but not used | S2 | CMake of 150 and 156 | Recorded; no change in the run |
| 153: an out-of-range share not reported | S2 | 153 tool | Listed in the notes as "to report"; the files read do not show it done |
| 149: first pre-check numbers taken on a busy machine | A note, not an audit finding | `precheck/precheck.md` in 149 | Labelled indicative in the notes |

The example shows the three steps of section 3: an audit with a citation, a re-check by the main session, and a fixer brief per finding.

### 7.5 A worker that went beyond its brief, and the fix

Owner decision item 119 records that the worker building idea 146 (2026-11-17) ran a label mode once on another idea's quick mesh (idea 109), into a scratch folder, to confirm byte-identical labels. The worker recorded it. The owner's item gives the time of that step (1.3 s) and the reason. The step was recorded, not hidden.

In the 2026-11-18 wave a worker of 157 made four stages refuse the declared CPU decision path (`refuse_cpu_inference`) while it was building the CPU-fallback guard. Its flow then ended BLOCKED by construction (`wave_results.md`, DONE 25, WARNING 157). The main session did not accept the change as part of the guard task. It asked the owner, who accepted the small CPU path (`wave_results.md`, DONE 28), and a second worker re-enabled the declared stages and kept the undeclared ones blocked. Tests: 55. Integrity REVIEW (inherited).

The steps that apply: the change is outside the brief's purpose, the main session reverts or re-briefs, the owner decides the open question, and the record names the change.

### 7.6 Stopping a worker and parking partial work

On 2026-11-18 the notes record two workers for variants 151 (idea 120 on the GPU) and 152 (idea 102 on the GPU) stopped "AT REST 12:20" because the owner's no-room rule applied (`wave_results.md`, "AT REST 12:20"). Their partial folders moved to:

```
.ignore/parked/2026-11-18/151_frustum_early_stop_gpu_network/
.ignore/parked/2026-11-18/152_node_lod_gpu_network/
```

The queue lines for 151 and 152 were removed from the run queue (`wave_results.md`: "removed from queue"). The two folders are not in `playground/`, so the lints and the queue see no half-built idea.

### 7.7 A tracker write, step by step (main session)

The main session writes one entry and one queue line by the same id (`memory: todo-and-queue-files`):

1. Re-read the lines the write will change (directive AGENT WORKFLOW RULE 2).
2. Write the todo entry in `.ignore/todo/todo.md` and in its domain file, with the owner's date and the id in bold.
3. Write the queue line in `.ignore/todo/queue.md` in the section of its state (running, waiting, built, done), with the same id as `(todo: <id>)`.
4. Run `python tests/lint/test_queue_todo_ids.py` and `python tests/lint/test_todo_tick_consistency.py`. Both ratchets must pass; a new mismatch fails.
5. If a closed or reopened entry changed the graph, run `node .ignore/scripts/critical-path.mjs emit`, paste between the markers in `todo.md`, and run `node .ignore/scripts/critical-path.mjs --check FILE` (CTest name `todo_critical_path_drift_lint`) (directive AGENT WORKFLOW RULE 2).

---

## 8. Checklist

### 8.1 Orchestrating a wave (main session)

- [ ] The owner's request is answered; any unclear scope is asked by multiple choice (`memory: mcq-for-open-questions`).
- [ ] Each task is one folder or one file set, and no two tasks share a file.
- [ ] Each task is checked for CPU network work and the GPU rule (`playground/PLAYGROUND_RULES.md` section 14).
- [ ] Each task has a kind (section 4.1) and a model that the notes or the directive name.
- [ ] Winners are not in any allow-list (`playground/PLAYGROUND_RULES.md` section 13).
- [ ] No timed run is in its timed stage. No pre-check that times anything is running. `python tools/runq/timed_lock.py --check` exits 0.
- [ ] A full run's estimate is 3 hours or less, from a completed quick run of the same code. The run is stopped at 150 % of its estimate (`playground/PLAYGROUND_RULES.md` section 16).
- [ ] A queued re-run starts from its timing stage, and the timing files' dates are checked. A run that only resumes finished stages re-times nothing (section 17, "A resume is not a re-run").
- [ ] No code, config or tool of an idea is edited between its full run and the owner's decision on it (section 17).
- [ ] Todo entries are reserved with the in-progress tag, in the domain file and in the mirror.
- [ ] One brief per task, in the shape of section 8.3, with the allow-list, the never-list, the rules and the report fields.
- [ ] At most 20 workers run at once, and none while a timed run is timing (`playground/PLAYGROUND_RULES.md` section 17). The daily budget of 50 small-model workers is a guide, not a hard limit. The ceiling of concurrent subagents is 50 (`memory: subagent-cap-50`).
- [ ] Each worker's shells are stopped before its report is accepted.
- [ ] Each report goes through the hand-back checklist (section 8.2).
- [ ] Audits are read-only workers. Their S0 and S1 findings are checked by the main session before they become entries.
- [ ] Fixers get a new narrow brief; the audit is run again on what changed.
- [ ] Trackers are merged by the main session, one id at a time, with the two ratchet lints run after each write.
- [ ] The git status is listed and every changed path is attributed (rule R10).
- [ ] The commit has one title line. It is made when the owner has asked.
- [ ] Partial work of any stopped worker is parked, with the date folder.

### 8.2 Hand-back checklist (main session, for each worker report)

- [ ] The report has every field of section 4.7 (or the missing fields are asked for).
- [ ] The attributed diff shows only paths in the allow-list (gate G1).
- [ ] The idea's tests pass when re-run by the main session (G2).
- [ ] `python playground/_shared/integrity.py --static <idea>` is OK; REVIEW has a named inherited cause (G3).
- [ ] The CPU-network scanner shows no undeclared hit; the lint baseline did not change to hide one (G4, R16, R17).
- [ ] Every number in the report is checked against the file it names; the cited file exists (G5).
- [ ] No flow, training or timed run started (G7). Check the command history and `playground/_output/<idea>/` for new files.
- [ ] The audit has no S0 open and every S1 is fixed or accepted by the owner (G6).
- [ ] The gate is written as PROPOSED, and the flow is INCOMPLETE until its gate is declared (G9).
- [ ] The catalog text has the id, family, one line and parent; the todo and queue lines carry the same id.
- [ ] Background shells of the worker are gone (R19).
- [ ] The tick and mirror lints pass after the tracker write (section 4.6).
- [ ] The docs are regenerated (`tools/training/.venv/Scripts/python.exe -B tools/docs/build_ideas_docs.py`) and the lineage is rebuilt when a catalog entry was added (`playground/PLAYGROUND_RULES.md` section 12).

### 8.3 Brief template (copy and fill in)

```
# <Title of the wave or task> (read fully before your task)

Repo: <repository path> (Windows, Git Bash). Python: <venv python path>.
<Hardware line>. About <N> workers run at the same time: stay in your own files.

## Your task
Kind: <builder | in-place fixer | auditor | pre-check | document writer | page builder | guard writer>.
Goal: <one sentence>.
EXCLUSIVE FILE OWNERSHIP (allow-list; anything else is read only):
- <path 1>
- <path 2>
Never edit: <the standing never-list from section 4.4, and any named paths of other tasks>.
Known already: <the numbers and the files the worker should read first, each with its path>.
Done looks like: <the concrete deliverable, and the checks that must pass>.

## Hard rules
- Work ONLY in the files named above. A file you need and do not own: stop and report it.
- No git commands that change anything. Read-only git only.
- No filesystem-wide searches; search inside the repository only.
- Run permissions: <the row of section 4.5 for this kind>.
- Keep any single command under 3 minutes. Retry a build once on machine contention, then report it.
- Stop every background shell you start before you report.
- English only. Plain short comments. No fake data in a flow.

## Rules that bind (numbered, with source)
1. <rule, source path or item>
2. <rule, source path or item>

## Your report (under <300> words)
Files created or changed; what works and how you verified it; what is missing; the gate in one sentence (proposed);
the room to win with numbers and their source file; the catalog entry text (id, family, one line, parent);
the one-line todo and queue text; the command lines for quick and full runs (not run).
```

---

## 9. Common mistakes and their fix

Each row is taken from a file in the repository or from the main session's notes.

| Mistake | Where it was recorded | Fix |
|---|---|---|
| A worker edits outside its allow-list (a stage was made to refuse, a path was written under `playground/_output/` with no run) | `wave_results.md` DONE 25 (157 stages); `wave_results.md` line 69 (150 output folder, under DONE 13); `.ignore/owner_decisions.md` item 119 (one extra step) | Revert or re-brief narrower; check the attributed diff at every hand-back; record the extra step |
| A worker ends with a flow that can report PASS on a CPU-trained network | Audit of 150 and 153 (S1, `wave_results.md` DONE 23) | Guard every new flow so that CPU-trained networks give INCOMPLETE; check it in the audit |
| An audit finding is cited without line numbers | `.agents/audit_prompt.md` line 115 (the rule) | Send it back as a hypothesis; the main session re-reads the lines |
| A report number is quoted from a busy-machine precheck as a result | `wave_results.md` DONE 20 ("indicative, busy machine"); 149 notes | Label it indicative; re-measure in the queue, not in a worker |
| Two records disagree about one idea and both are repeated | `wave_results.md` DONE 13 (150 notes a reading of 109 that conflicts with the sweep); the main session asked for the gate summary before reporting a number | Read the file the number comes from, then report one reading and name the other |
| A partial build is merged as built | `wave_results.md` "PARTIAL 27" (158: flow had three stages, integrity BROKEN) | Catalog entry marked "PARTLY BUILT"; the todo says BLOCKED; a finisher brief finishes it |
| A gate text is left stale after a rewrite | `wave_results.md` DONE 19 (131: "reused ONNX session" still in four files) and DONE 26 (the fixes) | Grep the old phrase in the audit brief; list every file that carries it |
| A guard is loosened to pass | Rule R17; `tests/lint/test_no_cpu_network_work.py` docstring (the baseline can only shrink) | Fix the idea, or declare the reason; never edit the baseline to pass |
| Two test modules with the same name fail when run in one pytest call | `wave_results.md`, "STATE after the wave" (lines 175-177: 158 with 157); each passes alone | Give test modules unique names per idea, or run the idea's tests on their own |
| A stale reservation tag stays on an entry | `.ignore/owner_decisions.md` item 118 (d); `.ignore/todo/todo.md` lines 168 and 196 still carry the tag | Remove the tag when the work stops (directive Phase 6) |
| A lint baseline is not regenerated after a wave | `wave_results.md` ("MUST regenerate the cpu baseline after the wave") | Regenerate after the scanner's hits are checked (`python tests/lint/test_no_cpu_network_work.py --write-baseline`) |
| A timed run starts while a preview server or a worker is alive | `wave_results.md` ("REMINDER: preview server ... is RUNNING: stop it before any timed run") | Stop the preview server and check for running workers before any timed stage |
| A worker is started during a timed stage | `memory: no-git-or-agents-during-timing` | Wait for the cooldown (`thermal-cooldown` note) |
| A worker's run chain is left running after its session ended | `memory: check-stale-run-chains` (two chains of one idea were found) | List the chains with the stop-run-chain skill; kill only the proven own ones |
| A stopped worker's folder stays inside `playground/` | `.ignore/parked/2026-11-18/` (the two folders) | Move the folder to `.ignore/parked/<date>/` and remove its queue line |
| A worker leaves a background shell that outlives its report | `memory: close-background-shells` | Stop it before reporting; the main session lists the leftovers |
| A search scans beyond the repository | `memory: no-filesystem-wide-find` | Search inside the repository only; say so in every brief |
| A queued re-run that only resumes finished stages is taken as a new timing | `playground/PLAYGROUND_RULES.md` section 17 ("A resume is not a re-run") | Start from the timing stage and check the timing files' dates (R34) |
| A timed run is measured while a git client or OneDrive is busy | `.ignore/owner_decisions.md` item 120 (GitHubDesktop in the load samples); `.ignore/todo/queue.md` line 25 (a OneDrive sample made idea 165's record invalid); `playground/PLAYGROUND_RULES.md` section 17 ("Foreign tools during a run") | Wait for the client or the sync to finish. The main session cannot close the owner's applications, so it says so in the inbox (R38) |
| A worker or a timed run is started on the Intel 155U machine | `scratchpad` `wave_brief.md`, "Added 2026-11-18 afternoon" | Never use it (R39) |

---

## 10. Open points

These are places where a written rule and the practice differ, where a rule exists only on paper, or where the files do not say what was done.

1. **Build and test rights of a worker.** The directive forbids workers from running cmake, ctest, ninja, compilers, pytest and run scripts (`.agents/parallel_prompt.md` lines 67-74). The 2026-11-18 wave brief allows a worker to build its own tool into `build-variants/xNN/` and to run its own idea's pytest and self-check (`scratchpad` `wave_brief.md`, "Hard rules"). The workflow overview says workers do not build (`doc/workflow/WORKFLOW.md`, line 453, "build, test, run, git writes" listed as forbidden for workers). This chapter describes the practice of the 2026-11-18 wave. The owner must choose one rule.
2. **Model policy.** The directive says workers run as `haiku 5.5 medium` and auditors as `fable 5.1 medium` (`.agents/parallel_prompt.md` lines 58-59). The audit directive says auditors run as `opus 5.5 medium` (`.agents/audit_prompt.md` line 100). The owner-decision rounds name fable for audits (`.ignore/owner_decisions.md` line 857, of 2026-11-13, and line 875, a later round). The 2026-11-18 audits used haiku. The first 20 builders stayed on the main model, and the notes do not give the model per task for 150, 153, 154, 156, 157, 126 and 131 run-time work (they belong to the first wave by the notes' own grouping). The directive's example uses a name `flash_lite` (`.agents/parallel_prompt.md` line 198) that is not in the list of models of this harness.
3. **Concurrency and budget.** Three numbers exist: the concurrent ceiling of 50 (`memory: subagent-cap-50`), the budget of 50 small-model workers in total (`.ignore/owner_decisions.md` item 124 (d)), and about 20 running at the same time in the 2026-11-18 wave (`scratchpad` `wave_brief.md`, line 4). The owner's rule of 2026-11-18 22:53 (`playground/PLAYGROUND_RULES.md` section 17) sets at most 20 at once and a daily budget of 50 that is a guide. The concurrent ceiling of 50 is the memory note's. No file says which of these governs when they conflict; the owner should confirm.
4. **Reservation tag is not enforced.** The directive's "Concurrency Guard" (`.agents/parallel_prompt.md` line 170) has no code behind it. A search of `tests/`, `tools/` and `playground/_shared/` finds no reader of the tag. The only file under `tools/` that holds the tag text is a record, `tools/runq/state/records/124_occlusion_visible_part_lod.txt`, not a reader. The tick lints parse marked lines only. The files also do not show that the 2026-11-18 wave entries were reserved before dispatch; the tags are removed at merge by design, so their absence proves nothing. Manual check only.
5. **Per-task model records.** The wave notes do not record the model of every worker. The table in 7.2 marks which ones the notes name.
6. **Round budget and halfway deliverable.** The directive asks each brief to state a maximum number of tool rounds (example 40) and a deliverable by the halfway point (`.agents/parallel_prompt.md` AGENT WORKFLOW RULE 8). The 2026-11-18 wave brief has neither. The stall probe ("changed files in its allow-list, new output") is not recorded in the notes.
7. **Probing versus waiting.** The directive asks the main session to probe a running worker periodically (AGENT WORKFLOW RULE 8) and not to wait indefinitely (rule 5). The directive's Phase 3 says the main session awaits completion signals (`.agents/parallel_prompt.md` line 218). No rule file states a "never poll a worker" rule in those words. The files do not say which probe, if any, was used in the wave.
8. **Dispatch mechanism.** The directive names two mechanisms: `invoke_subagent` (`.agents/parallel_prompt.md` lines 193-203) and the `dsh-ctl` command of the delegator skill (lines 204-212; `.agents/skills/delegator/SKILL.md`). The wave notes do not name the mechanism used. The harness of this session offers a subagent tool with a model parameter (`sonnet`, `opus`, `haiku`, `fable`).
9. **Attributed git status.** The directive requires a status listing after every fan-out, with every changed path attributed (AGENT WORKFLOW RULES 4 and 9). No script in `tools/` or `tests/` does this. The notes show the main session checked the git state of named idea folders (`.ignore/owner_decisions.md` item 119). Manual check only.
10. **Auditor checklist.** The directive's conformity checklist is about the C++ engine (zero allocation in `Query` and `Update`, RAII, oracle parity, `nosp::*` namespaces; `.agents/parallel_prompt.md` lines 232-247). The 2026-11-18 wave audited playground ideas with the playground rules instead (`playground/PLAYGROUND_RULES.md` sections 9 to 14). Which checklist applies to a build of a playground idea is not written down. The seven layers of the audit directive (CODE, TRAIN, DATA, INFER, MODEL, CPP, GFX; `.agents/audit_prompt.md` lines 151-321) are the closest written list.
11. **Who commits and pushes.** The directive reserves commits and pushes for the human user (`.agents/parallel_prompt.md` lines 15-22). The notes record that the main session committed and pushed the wave (`scratchpad` `wave_results.md`, "COMMITTED + PUSHED 6767dd9a" and the state line naming d7cd1bf9). The notes plan the commit after the quick-run queue; the chat go-ahead that preceded the push is not in the files read. The rule text and the practice differ.
12. **No queue line named "BUILD WAVE".** No line of `.ignore/todo/queue.md` is titled BUILD WAVE. The wave is recorded as "SECOND WAVE" (line 114) and "HOLD LIFTED" (line 116), its plan as "ORDER NOW" (line 120), and `.ignore/owner_decisions.md` item 124 describes the build wave.
13. **Stop and park rule.** The parked-folder convention (`.ignore/parked/<date>/`) is in the notes only. No lint checks it. The directive's stop rule is "stopped and re-briefed narrower" (AGENT WORKFLOW RULE 5 and 8). Manual check.
14. **Shell cleanup.** The rule that a subagent stops its shells (`memory: close-background-shells`) has no code check; the main session lists leftovers by hand. The `stop-run-chain` skill and the note `check-stale-run-chains` say that a task stop leaves child processes, so the skill is the stop tool. The files do not show a list taken after the 2026-11-18 wave.
15. **Winners named for the wave.** The common brief's never-edit list of 2026-11-18 names 125, 145, 09, 14, 47, 56, 59, 61, 62, 75 and 81. The night brief adds 146 and 160 as winners, and 23, 24, 98, 100 and 108 as frozen passes (`scratchpad` `wave_brief.md`, "Added 2026-11-18 night"). On 2026-11-19 the winners are 09, 14, 47, 56, 59, 61, 62, 75, 81, 125, 145, 146, 147, 149, 157, 160 and 162, and the frozen passes are 23, 24, 98, 100 and 108 (`playground/PLAYGROUND_RULES.md` section 17). The frozen passes are not copied to `winning_ideas/` until the owner reviews each. Section 13 covers "a winner" in general; the lists in the notes differ from file to file.
16. **Second rule conflict, now settled in text.** `.ignore/todo/todo.md` line 136 (not ticked) records the conflict between "each agent a worktree" and "one shared tree", and the reservation-tag wording of the prompts. Line 485 of the same file is ticked ("one shared tree in `.agents/AGENTS.md`"). `.agents/AGENTS.md` line 285 states the shared tree. The reservation-tag wording is still not settled in line 136.
17. **Directive and workflow overview disagree on who writes documentation.** The directive says workers never run the documentation generator (`.agents/parallel_prompt.md` line 389). The 2026-11-18 wave had document workers write their own files (the workflow map, the chapters). The main session merges them. The generator is not named as a worker's job in any brief.
18. **Hand-back gate for pre-checks.** No written gate says when a pre-check measurement may run during a wave. The notes say the main session started measurements only after every worker had reported ("no runs until all are done"; `wave_results.md`, HOLD). That is an owner condition, not a file rule.
19. **Time per worker.** The notes do not record how long a worker ran. The directive asks for "worker allocations and execution times" in the final summary (`.agents/parallel_prompt.md` Phase 6, line 307). No such summary table was found in the repository for the 2026-11-18 wave.
20. **Order after the owner's stop.** The stop order used in section 5 (stop the workers, park partial work, then answer the owner's question) is not written in any rule file read. `.ignore/owner_decisions.md` item 119 records that the owner's stop cut off the first set of workers, and that they were restarted. Manual check only.

---

*Chapter written by a worker from the sources named above. The main session checks it before it is linked from the handbook index.*
