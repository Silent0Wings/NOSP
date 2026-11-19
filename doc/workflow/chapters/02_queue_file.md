# Chapter 2: the queue file and the queue input files

Scope: `.ignore/todo/queue.md` (the human tracker of what runs, what waits and what is done), the queue input files that are given to the run queue `tools/runq/lanes.py`, and the path from one tracker line to the boxes in `tools/runq/state/lanes.log` and back to a ticked line with its result. Every statement comes from a file that was opened for this chapter. The source is named beside each statement. Absolute paths are shortened to the repository root. Owner decisions are cited by item number. Nothing was run for this chapter: the queue was active on the machine, so the checks here read files, or call pure functions on sample text. Reviewed against the repository on 2026-11-19: line numbers and counts are those of that date (the code and `queue.md` changed after the first draft of 2026-11-18).

---

## 1. Purpose

The queue has two different files, and they must not be confused. `.ignore/todo/queue.md` is the record a person reads: it says what is running, what is waiting, what is at rest and what is done, and each line carries the id of its todo entry. `tools/runq/lanes.py` never reads `queue.md`. It reads a separate queue input file, one idea per line, that is named on its command line, and it runs the boxes of those ideas (build, pins, tests, untimed stages, quick runs, full runs). Its results go to its own state files. A person then copies the result back into `queue.md` and into the todo entry. This chapter describes both files, the flags of each, the links between them, and the checks to pass before a queue is launched.

---

## 2. The map

### 2.1 The two files and where the results go

```mermaid
flowchart TD
  Q["queue.md (tracker, read by people)"] --> T["todo.md entry with the same id"]
  Q -. "main session writes the queue input from the waiting lines" .-> IN["queue input file (path on the command line)"]
  IN --> P["lanes.py parse_queue (once, at start)"]
  P --> B["lane B boxes: build, pins, tests, untimed"]
  P --> A["lane A boxes: quick, full (measured window)"]
  B --> LOG["state/lanes.log (one line per event)"]
  A --> LOG
  B --> BOX["state/boxes/idea__kind.txt (box output)"]
  A --> BOX
  B --> HS["state/hashes.json (tests and quick hashes)"]
  A --> HS
  A --> AUD["failure_audit.py report, AUDIT_PENDING.json pause"]
  A --> REC["state/records/idea.txt (draft, after a full run)"]
  REC --> MS["main session applies the draft (owner_decisions, todo RESULT, catalog, plan)"]
  MS --> TICK["tick the queue line and the todo entry; move it to section 7 of queue.md"]
```

### 2.2 What one idea goes through inside lanes.py

```mermaid
flowchart TD
  L["queue input line for one idea"] --> F{"playground/idea exists?"}
  F -- no --> X1["BLOCKED: no such playground folder"]
  F -- yes --> G{"CPU guard: uncovered CPU network hits?"}
  G -- yes --> X2["BLOCKED: none of its boxes start"]
  G -- no --> LB["lane B: build, pins, tests, untimed stages"]
  LB -- "build, pins or tests exit not 0" --> X3["BLOCKED; its lane A runs are skipped"]
  LB -- ok --> HQ{"quick line and code hash equal the last quick run?"}
  HQ -- yes --> SK["SKIP A quick (no cooldown, no window)"]
  HQ -- no --> CD["cooldown: GPU below 47 C, or 50 min; lane B runs meanwhile"]
  CD --> AC["wait while the PC is on battery"]
  AC --> QU["quiet watcher, up to 4 tries"]
  QU --> WIN["WINDOW START: run_measured.bat idea, quick or full"]
  WIN --> EX{"quick exit 0, 3 or 4?"}
  EX -- "no (1 or 2)" --> X4["BLOCKED; full skipped; audit; lane A may pause"]
  EX -- yes --> HS2["quick hash stored in hashes.json"]
  WIN -- "full run ends" --> RC["record_verdict --dry-run draft, failure audit, maybe pause, graduation check"]
```

### 2.3 Lines of one queue input, and the status marks of queue.md

```mermaid
stateDiagram-v2
  [*] --> waiting
  waiting --> running: the queue starts its box or window
  running --> done: quick exit 0, 3 or 4, or the full verdict is recorded
  running --> stopped: quick exit 1 or 2, or a build, pins or tests failure
  stopped --> waiting: the cause is fixed and the line is queued again
  waiting --> at_rest: owner decision (no room, or not to be run)
  done --> [*]
  at_rest --> [*]
```

### 2.4 Before launching: the checks

```mermaid
flowchart LR
  E1["edit queue.md and todo.md (same ids)"] --> E2["lint: tests/lint/test_queue_todo_ids.py"]
  E2 --> E3["write the queue input file"]
  E3 --> E4["dry run: lanes.py input --plan"]
  E4 --> E5{"any WOULD BLOCK or unexpected WOULD RUN?"}
  E5 -- yes --> E1
  E5 -- no --> E6["check for a live queue (stop-run-chain skill, list only)"]
  E6 --> E7["launch lanes.py input (no timed run may be running)"]
```

---

## 3. Topic A: `.ignore/todo/queue.md`

### 3.1 Purpose of the file

`queue.md` is the order of work, written for people. Its header says the workflow: every task is a full entry in `todo.md` and one line in `queue.md`, by the same id, in the order it will happen (`.ignore/todo/queue.md`, lines 3-5). The marker `[->current<-]` shows where the session is. The file is updated at every queue pause (line 4). The older `queue_task.md` of 2026-10-28 is a past queue, kept as history (line 5; the file's own header says the same).

No code reads `queue.md`. A search of `tools/`, `tests/`, `.ignore/scripts/` and the agent prompt files found exactly one consumer: the lint `tests/lint/test_queue_todo_ids.py`, which reads the todo id of each reference (section 3.6). The run queue does not read it (section 4.1).

### 3.2 Sections and what each holds

The file has a title, a header block, and seven numbered sections. Line numbers are those of the file at the 2026-11-19 review.

| Where (line) | Heading or block | What it holds | Example line in the file |
|---|---|---|---|
| 1 | Title | The file's name. | `# Queue: what is running, what waits, what is done` |
| 3-5 | Workflow paragraph | The one-entry-per-task rule, the `[->current<-]` marker, the update rule, the `queue_task.md` history note. | line 3: "every task is a full entry in `todo.md` and one line here, by the same id" |
| 7 | Repo rule: winning ideas are frozen | The freeze rule and the four-choice confirmation question (`[yes] [no] [create a variant winning idea instead] [other]`). Refers to owner item 112. | line 7 |
| 9 | Winners list, as of 2026-11-19 | The 17 frozen winners, the 5 frozen without graduation, and idea 165 waiting for the owner. | line 9 |
| 11-12 | Status legend | The marks `[ ]`, `[~]`, `[x]`, `[!]` and the `(todo: ...)` forms (section 3.3). | lines 11-12 |
| 14 | Last update | One line with the date and a summary of the state at that date. Read by no code (section 3.7). | `Last update: 2026-11-19 10:33 (the handbook review step; no run timing).` |
| 16 | Section 1: Running now | Current window, AT REST decisions, GLOBAL and ABSOLUTE rules, the SECOND WAVE, the owner's answers, HOLD status, the ORDER NOW block, the list of staged re-runs, the new variants that were built. | line 20: `[~] **[->current<-]** RUNNING: no run. Ten workers review the handbook chapters ...` |
| 141 | Section 2: At the pause after 122 (in this order) | Work done at an earlier pause, in order (verdict recording, lint, todo sweep, rule writing). Almost all `[x]`. | line 143: `[x] record 122's verdict and audit` |
| 149 | Section 3: Builds waiting (build only; each in its own new folder) | Build-only work: new variant folders, babylon pages, rules to write, sweeps, the Vercel preparation. | line 151: `[x] 109 fixed variant = idea 146_shadow_caster_table_frustum, BUILT (item 119; todo: ...)` |
| 189 | Section 4: Runs waiting (timed; one at a time) | Timed runs (quick, full) and their results. At the 2026-11-19 review every line is done, at rest or waiting for the owner. | line 191: `[x] 124_occlusion_visible_part_lod: FAIL 1/3 (items 120, 121; cause training_data)` |
| 199 | Section 5: Records to correct | Verdict wording that must be changed in the record of an earlier idea. | line 201: `[x] (item 115) 121: from "dropped, no headroom" to ...` |
| 205 | Section 6: End of queue (goal steps 4, 6, 7) | The closing checks and the final report. | line 208: `[x] closing checks, ALL PASS 2026-11-19 10:20: build_ideas_docs --check, ...` |
| 211 | Section 7: Done today (2026-11-17) | Verdict lines of the day, one per idea. Its heading still carries the earlier date. | line 213: `[x] 130 view-param grid classifier: FAIL 0/1; audit REITERATE` |

Sections 2 to 7 are named by the file. The brief's words "next", "builds", "at rest" and "closing checks" map to these places: "next" is section 4 and the ORDER NOW block of section 1; "builds" is section 3; "at rest" is the AT REST lines of section 1 and the "at rest, not run" line under ORDER NOW (line 130); "closing checks" is section 6 (line 208). No section is named "next" or "at rest".

### 3.3 Legend, status marks and special lines

Status marks, as the legend states (lines 11-12): `[ ]` waiting, `[~]` running, `[x]` done, `[!]` stopped, `(todo: ...)` is the todo id, and `(todo: pending)` means the todo entry is still to be written at the next pause.

Counts of the marks in the file at the 2026-11-19 review (top-level lines starting with `- [`, 84 in all):

| Mark | Count | Meaning in use | Lines |
|---|---|---|---|
| `[x]` | 81 | done | e.g. 39, 143, 151 |
| `[ ]` | 0 | waiting, or not yet done | none at the review; the open work is ORDER NOW step 4 (line 124) and `todo.md` line 62 |
| `[!]` | 2 (top level) and 14 nested | waiting for the owner, in section 1 (WAITS FOR OWNER) | e.g. the list under section 1 |
| `[~]` | 1 | running now (the `[->current<-]` line) | 20 |

Special words and lines used in the file, with their line numbers:

| Word or form | Lines | Meaning in the file |
|---|---|---|
| `[->current<-]` | 4 (text), 20 (mark) | the place where the session stands |
| `AT REST` | 23, 110, 111 | a decision that the idea is not run now (owner choices, with the date) |
| `GLOBAL RULE` | 112 | the inference placement rule (CPU work: CPU inference, unless the network is too large; GPU work: GPU inference; training always on the GPU) |
| `ABSOLUTE` | 113 | no CPU training, ever; the queue is to refuse such an idea by itself |
| `SECOND WAVE` | 114 | a later group of work (idea 158, the Vercel preparation, the queue's guard, and others) |
| `OWNER'S ANSWERS` (written as "OWNER'S ANSWERS after the wave") | 77, 88, 115, 117 | the owner's answers to multiple-choice questions, per idea |
| `HOLD LIFTED` | 116 | the hold on runs ended (the condition was that the build wave had finished) |
| `ORDER NOW` | 120-130 | the current order of work (section 3.5) |
| `STAGED` | 132 | fix and re-run with GPU-side inference, one new variant folder each |
| `NEW IDEA` | 162, 166 | a new idea by the owner, in a pre-check first, build-only form |
| `(todo: pending)` | 11-12 (legend only); no live line at the review | the todo entry is still to be written (section 3.6) |

Note: the words `HOLD`, `GLOBAL RULE`, `ABSOLUTE`, `AT REST` and `ORDER` are plain words in the text, not marks that any code reads. Their meaning is the one in the table above.

### 3.4 How each line names its todo id

The form is `(todo: <id>)` at the end of a line, or inside it. The id is the first word after `todo:`. Several forms exist in the file:

- one id: `(todo: quick-runs-first-then-audit)` (line 124);
- the form `(item N; todo: <id>)`, as on lines 151, 152, 153, 159 and 207: the lint's pattern needs `(todo:` with the parenthesis directly before it, so these ids are NOT read by the lint (for example line 151 names `shadow-caster-table-frustum` this way);
- several ids in one reference: `(todo: gpu-infer-rerun-140, rest-126-free-view)` (line 110); only `gpu-infer-rerun-140` is checked by the lint;
- a reference with a link note: `(todo: pending; link redesign-99)` (line 152); the lint takes `pending`, and `redesign-99` is not checked;
- a placeholder: `(todo: pending)`, and the legend's `(todo: ...)` (lines 11-12).

Where the id lives in `todo.md`: a list line (a dash, a star, or a number followed by a dot or a parenthesis) with the id in bold (`**id**`) or in backticks. For example `- [ ] 🔥 **HIGH PRIORITY** 🆕 **quick-runs-first-then-audit** (owner, 2026-11-18: ...)` at `.ignore/todo/todo.md` line 62, open at the review. The lint's parser is in `tests/lint/test_queue_todo_ids.py` (functions `todo_ids`, `queue_refs`, `mismatches`, lines 35-58).

Gap found at the 2026-11-19 review: of the 84 top-level checkbox lines in `queue.md`, 37 carry no todo id at all, and 5 more (lines 151, 152, 153, 159, 207) name their id only in the `(item N; todo: <id>)` form that the lint does not read. The lint does not require an id on any line. The 37 top-level lines with no id at all are: 42, 132, 143, 144, 145, 154, 155, 156, 157, 158, 183, 185, 191, 192, 193, 194, 195, 196, 197, 201, 202, 203, 208, 209, 213, 214, 215, 216, 217, 218, 219, 220, 221, 222, 223, 224, 225. The workflow says every task is a line by the same id (line 3), so these lines do not meet the stated rule. For example, line 191 `[x] 124_occlusion_visible_part_lod: FAIL 1/3 (items 120, 121; cause training_data)` has no id; its todo entry is `occlusion-visible-part-lod` in `.ignore/todo/todo.md` line 250.

Checked result of the lint, computed with its own functions (no pytest run): `current_mismatches()` returned an empty list; `tests/lint/queue_todo_ids_baseline.txt` holds only its header line (no frozen rows); the file has 122 id references and 6 placeholders. So at the 2026-11-19 review every named id has a todo entry.

### 3.5 How the order of work is written in queue.md

The order is written in three ways:

1. The position of a line in the file. Within section 4, the lines are in the order the runs are to happen. Within section 1, the ORDER NOW block gives numbered steps.
2. The numbered ORDER NOW block (lines 120-130 at the review). The text below is the 2026-11-18 version, as the file had it then; its steps are now done, at rest or waiting for the owner:

   ```
   - ORDER NOW (owner, 2026-11-18; the order is summarised here, the file holds the wording):
     1. QUICK runs of every waiting idea, one after another: 149, 150, 154, 155, 156, 157, 131, 146, 147, 148, 129 (todo: quick-runs-first-then-audit)
     2. audit every quick run (wiring, time per stage, full-run estimate, CPU network work, hit rates, room to win)
     3. one table to the owner: quick result, estimated full-run time, room, recommendation
     4. full runs the owner approves, idea 149 first (after he fixes its gate), then the shortest and most promising
     - at rest, not run: 126, 153, 128, the variants of 120 and 102; blocked: 158 (missing map), 143 and 133 (wait for idea 156's result)
   ```

   The owner's wording stays in the file and is not repeated here. The steps are the order the owner gave. Step 1 is a list of ideas in one line; its queue input is in section 4.13, example 1.
3. The `(todo: ...)` id of the step, which points to the full entry in `todo.md`. Here the step-1 entry (2026-11-18) is `quick-runs-first-then-audit`; at the review that id is step 4 (line 124), and its entry in `todo.md` line 62 is still open (`[ ]`).

The same order is then visible in the queue's own log. The RUN header of 2026-11-18 at `tools/runq/state/lanes.log` line 1513 lists the eleven ideas of step 1 in the same order: `149_gpu_resident_visibility, 150_shadow_caster_gpu_network, 154_part_lod_margin_gpu, 155_pooled_mask_vs_whole_mesh, 156_structure_walk_time_check, 157_grid_classifier_offset_bins, 131_onion_anchor_gating, 146_shadow_caster_table_frustum, 147_one_mesh_table_normal_bins, 148_tiled_lights_binned_baseline, 129_hdc_offset_nonparametric`. The text of step 1 (line 25) lists `149, 150, 154, 155, 156, 157, 131, 146, 147, 148, 129`, the same eleven in the same order.

### 3.6 Re-ordering when the owner changes the priorities

No tool re-orders anything for you. The steps the files show (the files do not give one written procedure; the steps are the pattern in the log and in the goal note):

1. Change the ORDER NOW block (or the section order) in `queue.md` and write the owner's decision into `owner_decisions.md` as a numbered item, the same turn or at the next pause (section 3.8).
2. Write or update the todo entry for the change, and give the new lines the same ids.
3. Write a new queue input file with the lines in the new order (section 4). Do not edit the file of a queue that is running: `lanes.py` reads its input once, at start (section 4.1).
4. If a queue is running, let it finish, or stop only the `lanes.py` processes (section 9, rule R14). Then start the new input.
5. Check the new order with the dry run (section 7).

The log shows what this looks like in practice. The RUN header is written once per queue start, so each header is one order:

| Log line | Header | Ideas listed in order (first three) | What changed |
|---|---|---|---|
| 1 | RUN 20 idea(s), 2026-11-16 21:26:02 | 103, 115, 121, ... | first queue |
| 185 | RUN 20, 2026-11-16 22:23:30 | 103, 115, 121, ... | same order, started again |
| 411 | RUN 20, 2026-11-16 23:41:05 | 103, 115, 121, ... | same order, started again |
| 550 | RUN 20, 2026-11-16 23:47:02 | 115, 139, 140, ... | 115 moved to the front; 103 moved near the end |
| 684 | RUN 17, 2026-11-17 02:06:23 | 144, 128, 133, ... | a smaller list in a new order |
| 1268 | RUN 6, 2026-11-17 22:43:00 | 124, 131, 126, 148, 147, 146 | a new list with the new builds |
| 1513 | RUN 11, 2026-11-18 12:22:52 | 149, 150, 154, ... | the ORDER NOW step 1 list |

### 3.7 What goes where: running now, next, builds, at rest, closing checks

| Place | Put here | Do not put here | Example from the file |
|---|---|---|---|
| Section 1, running now | the one `[~]` line with `[->current<-]`, the order of the current queue, the decisions that change what runs (AT REST, GLOBAL and ABSOLUTE rules, staged re-runs) | finished results | line 20 |
| Section 1, ORDER NOW | numbered steps and the list of the ideas in the first step | a copy of the todo entry | lines 120-130 |
| Section 4, runs waiting | timed runs (quick, full) not yet run, with the time estimate in brackets | build-only work | line 191 (done; a waiting line shows its time estimate in brackets) |
| Section 3, builds waiting | build-only work: new folders, pages, rules to write, sweeps | timed runs | line 151 |
| Section 2, at a pause | the work of one pause, in order | the current queue | line 143 |
| Section 5, records to correct | verdict wording to change in an earlier record | new results | line 201 |
| Section 6, closing checks | the checks at the end of the queue and the final report | any item still running | line 208 |
| Section 7, done today | one verdict line per idea of the day | ideas of other days | lines 213-225 |

Each line has a status mark (section 3.3) and a todo id (section 3.4). The `[!]` mark is used for a stopped run that is waiting for its next run. A line moves to section 7 when its result is written in `todo.md` (section 5.1, step 10).

### 3.8 The rule: owner's words into queue.md and todo.md together

The sources state the rule as follows.

- `queue.md` line 3: every task is a full entry in `todo.md` and one line in `queue.md`, by the same id, in the order it will happen.
- The memory note `todo-and-queue-files` (in the notes folder) says: when a task appears, add the todo entry first, then its line in `queue.md` with the same id; update both at every queue pause, never during a timed run.
- `todo.md` line 8 (its **Queue** line) repeats the rule: every task here is also one line in `queue.md`, by the same id, in execution order.

The phrase "in the same turn" is not in these files. The sources say "first" (the todo entry comes first) and "at every queue pause". The rule about the owner's words is applied in practice by putting the owner's date and the owner's decision in the todo entry (for example `(owner, 2026-11-18 ...)`, `todo.md` line 57, 60, 61) and in `owner_decisions.md` as a numbered item (for example items 112-124). No code checks that this happened; the lint checks only the ids (section 3.4).

### 3.9 What may be edited during a timed run

| Item | May it be edited during a timed run? | Source | Enforced by |
|---|---|---|---|
| `queue.md` | no; it is updated at queue pauses | memory `todo-and-queue-files`; `queue.md` line 4 | manual check |
| `todo.md` entries | no, not during the timed stage; the marker `[currently being worked on, avoid edits]` may be placed before work starts (memory `mark-todo-in-progress`) | memory notes | manual check; `tests/lint/test_todo_tick_consistency.py` does not read the marker (it checks that a ticked parent has no open sub-task) |
| queue input file | the queue reads it once at start; an edit has no effect on the running queue | `lanes.py` `main` (parse at start) | code (read once) |
| git commits, subagents, builds, tests during a timed stage | no; they disturb the hardware record | memory `no-git-or-agents-during-timing` | manual check |
| code and configs of the idea under test | no; `lanes.py` reads the code hash before the box and again after it (section 4.8), so an edit made during the run is stored under the new hash | `lanes.py` `skip_reason`, `after` | not enforced; see Open points |
| state files written by `lanes.py` (`lanes.log`, `boxes/`, `hashes.json`, `records/`, `AUDIT_PENDING.json`) | written by the queue only; deleting `AUDIT_PENDING.json` is the way to resume lane A after an audit pause | `lanes.py` `audit_gate` | code |

---

## 4. Topic B: the queue input files

### 4.1 Where they are and what reads them

- The queue input file is any text file whose path is the first argument of `tools/runq/lanes.py` (`main`, `ap.add_argument("queue", type=Path)`). The repository keeps no fixed folder for them. Searches found no stored queue input file in the repository at the time of reading. The lanes log shows the ideas of each queue (its RUN line) and not its flags, so the flags of past queues cannot be read back from the log (Open points).
- The file is read once: `main` calls `parse_queue(a.queue.read_text(encoding="utf-8"))` at start (`tools/runq/lanes.py`, `main`, around line 1066). Nothing reads it again during the run.
- `queue.md` is not read by `lanes.py`. The memory note `todo-and-queue-files` says that run-queue input files are generated from `queue.md`; no generator was found in `tools/`, `tests/` or `.ignore/scripts/` (Open points).
- The docstring of `lanes.py` (lines 46-47) gives the format of the queue file and the per-line flags.

### 4.2 Text format

Rules, as `parse_queue` (`tools/runq/lanes.py`, lines 106-154) applies them:

1. One idea per line. Blank lines are skipped.
2. `#` starts a comment. The text after the first `#` on a line is removed, anywhere on the line (line 110: `raw.split("#", 1)[0]`). A `#` inside a path therefore cuts the line.
3. Before splitting the line into words, every backslash is replaced by a slash (line 113: `line.replace("\\", "/")`). The line is then split with POSIX shell rules (`shlex.split(..., posix=True)`), so quotes group words.
4. The first word is the idea. Its name is the last part of the path (`Path(toks[0].replace("\\", "/")).name`, line 114). A first word that starts with `-` is an error.
5. The flags follow the idea in any order. Each flag is one word, except `--untimed`, which takes its stage list either as `--untimed=a,b` or as the next word.
6. An unknown word is an error.
7. An idea with no work at all is an error: no quick, no full, no untimed stage, no build and no tests (lines 151-152).

Example lines, as they are written and as `parse_queue` reads them (run in a probe on sample text, not on a file):

```text
# comment line
playground\149_gpu_resident_visibility --quick-only
150_shadow_caster_gpu_network --no-quick
154_part_lod_margin_gpu --quick-only --no-build --no-tests   # trailing note
131_onion_anchor_gating --untimed=source,tool --no-full
```

Probe result:

```text
QueueItem(idea='149_gpu_resident_visibility', quick=True, full=False, build=True, tests=True, force_quick=False, untimed=[], line=2)
QueueItem(idea='150_shadow_caster_gpu_network', quick=False, full=True, build=True, tests=True, force_quick=False, untimed=[], line=3)
QueueItem(idea='154_part_lod_margin_gpu', quick=True, full=False, build=False, tests=False, force_quick=False, untimed=[], line=4)
QueueItem(idea='131_onion_anchor_gating', quick=True, full=False, build=True, tests=True, force_quick=False, untimed=['source', 'tool'], line=5)
```

### 4.3 Per-item flags

Every flag, as the code applies it (`parse_queue`, lines 124-150). The defaults come from the `QueueItem` dataclass (lines 94-103).

| Flag | Default | Effect in code | Box it removes | Note |
|---|---|---|---|---|
| (none) | quick True, full True, build True, tests True, untimed none | runs everything the idea has | nothing | the build box exists only when `cpp/` is a folder (`boxes_for`, line 332) |
| `--no-quick` | quick on | sets `quick = False` | the quick window | the quick hash is not looked at |
| `--no-full` | full on | sets `full = False` | the full window | |
| `--quick-only` | full on, quick on | sets `full = False` and `quick = True` | the full window | it also sets quick to True, so a `--no-quick` before it is undone; a `--no-quick` after it turns quick off again |
| `--no-build` | build on | sets `build = False` | the build box | the pins box stays |
| `--no-tests` | tests on | sets `tests = False` | the tests box | |
| `--force-quick` | off | sets `force_quick = True` | nothing; it disables the quick hash skip | `skip_reason` (line 567) |
| `--untimed=a,b,c` or `--untimed a,b,c` | none | sets the list of stage names; each name becomes one lane-B box `run_flow.py --only <stage>` | nothing | refused if a name contains one of the timed words (see below) |

The pins box always exists (`boxes_for`, line 334), so `--no-build --no-tests` still runs the pins check.

Rules inside `--untimed` (`parse_queue`, lines 136-147):

- the names are split on commas and stripped (`--untimed=source,tool,tree` gives three names);
- a name is refused when it contains one of the words in `TIMED_WORDS`: `draw`, `tim`, `score`, `summary`, `render`, `gpu`, `bench`, `pick` (line 79); the test is a substring test on the lower-case name;
- `--untimed=` with nothing after `=` gives an empty list and no error.

The parser's test cases, `tools/runq/tests/test_lanes.py` (lines 111-137), show the intended forms: `playground\\137_b --no-quick --untimed=source,tool,tree`, `138_c --quick-only --no-build --no-tests`, `139_d --untimed labels,train --force-quick`.

Stage names are the names in each idea's flow, for example the `STAGES` list of idea 147 (`playground/147_one_mesh_table_normal_bins/scripts/run_flow.py`, line 486): `source`, `tool`, `masks`, `timing`, `score`, `summary`. Of these, `source`, `tool` and `masks` pass the name check; `timing`, `score` and `summary` are refused.

**Estimate on the full-run line (added 2026-11-19).** A full run's line must carry `--estimate-min N`, a positive number of minutes written by the main session. `tools/runq/lanes.py` reads it in `parse_queue` and uses that figure alone: a full-run line without it is refused before the cooldown with `REFUSE <idea> full: no estimate in the queue file`, and a figure over `--max-full-min` (default 180) is refused the same way. Quick-only lines need no estimate. A value that is not a positive number stops the queue at parse time (exit 2). The quick run's estimate file is only logged beside it. Sources: `tools/runq/lanes.py` docstring (queue file), `parse_queue`, `full_allowed`; `.ignore/owner_decisions.md` item 162 (d). Graph: `ART_QUEUE_LINE`, `ACT_READ_ESTIMATE`, `DEC_RUN_LIMIT_ESTIMATE`.

### 4.4 Global flags

Every flag of `main` (`tools/runq/lanes.py`, lines 1034-1064). The defaults are those of the `Config` dataclass (lines 288-324) where they differ from the argument default.

| Flag | Default | What it does | Where in code |
|---|---|---|---|
| `queue` (positional) | none | the queue input file | `main` |
| `--plan` | off | prints what would run; runs nothing; writes no log file | `Lanes.run` (line 969), `Lanes.log` (lines 537-545) |
| `--log PATH` | `tools/runq/state/lanes.log` | the log; `boxes/`, `records/` and `AUDIT_PENDING.json` are placed in its folder | `Config.log`, `out_path`, `record`, `audit_pending` |
| `--state PATH` | `tools/runq/state/hashes.json` | the hash state file | `State` (lines 230-250) |
| `--temp-limit C` | 47.0 | cooldown ends when the GPU is below this | `cooldown` (line 729) |
| `--poll-s S` | 60.0 | seconds between GPU temperature reads during a cooldown | `cooldown` (line 744) |
| `--cooldown-max-min M` | 50.0 | longest cooldown per window, in minutes | `cooldown` (line 702) |
| `--no-first-cooldown` | off (cooldown on) | the first lane-A run does not wait to cool | `cooldown` (line 698) |
| `--ort-threads N` | 3 | `NOSP_ORT_THREADS` for untimed lane-B stages | `boxes_for`, `Config.ort_threads` |
| `--fill-pins` | off | runs the pin tool to write the pins into the configs | `check_pins` (line 633) |
| `--measured-args "..."` | empty | extra flags for every measured run (lane A); passed in env `NOSP_MEASURED_ARGS` | `boxes_for` (line 345) |
| `--normal-priority` | off (lane B runs below normal) | lane-B boxes run at normal priority | `popen_flags` (line 353) |
| `--cooling-build-jobs N` | 2 | `CMAKE_BUILD_PARALLEL_LEVEL` for a build started while lane A cools; 0 means no cap | `env_for` (line 582) |
| `--heavy-slot-min M` | 10.0 | after a lane-A run, the heavy lane-B boxes (build, untimed) go first for this many minutes | `in_heavy_slot` (line 587) |
| `--stable-start` | off | opt-in: also ends a cooldown when the GPU is below `--stable-max-c` and its slope is flat | `cooldown` (lines 713-737) |
| `--stable-max-c C` | 50.0 | the temperature limit of `--stable-start` | `Config.stable_max_c` |
| `--stable-slope S` | 0.1 | slope limit in C per minute, either sign | `Config.stable_slope_c_per_min` |
| `--stable-window-min M` | 5.0 | window of the slope fit | `temp_slope` (line 362) |
| `--no-audit-pause` | off (pause on) | writes the failure audit report but never pauses lane A for the agent audit | `audit_gate` (line 799) |
| `--allow-cpu-network IDEA` | none (repeatable) | lets ONE named idea past the CPU network guard; logged as OWNER OVERRIDE | `cpu_guard` (lines 876-880) |
| `--auto-graduate` | off (check and log only) | after a full-run PASS, `graduate_if_clean.py` is run and its outcome logged (`GRADUATE CHECK <idea>: clean` or `not clean: <reasons>`); with the flag, a clean one is applied (`--apply`) | `graduate_check` (lines 942-966) |

Two more flags are used as operating conditions and are not in `argparse`: the environment variable `NOSP_ALLOW_CPU_TRAIN` (refuses the start when set to anything except empty or `0`; `env_refusal`, lines 416-425) and the constants of `Config` that have no flag (heartbeat 300 s, stall 1800 s, quiet tries 4, audit beat 600 s; lines 288-324).

The docstring (lines 4-49) lists the per-line flags (lines 46-47) and names a few global ones in its text (cooldown, the CPU guard, the measured-window guards). The global flags are documented fully only in the `argparse` help text.

### 4.5 Duplicate lines

`parse_queue` keeps a set of the idea names it has seen (`seen`, line 108). A second line with the same idea name raises `queue line N: <idea> is queued twice` (line 118). The check uses the name after the path is cut, so `playground/149_x` and `149_x` are the same idea. The whole queue is refused: `main` prints `lanes: <message>` and returns exit code 2 (lines 1065-1069). Nothing runs.

The consequence for planning: one queue input cannot hold a quick line and a full line for the same idea. The "quick first for all ideas, full later" order therefore needs two queue inputs. This is the reading of `parse_queue` and `run()` in `WORKFLOW.md` (open point 3 there), and the test `test_parse_queue_errors` covers the refusal (`tools/runq/tests/test_lanes.py` lines 134-141).

### 4.6 Errors the parser raises

| Message (text after `lanes: ` or `queue line N: `) | Condition | Source |
|---|---|---|
| `queue line N: the idea folder comes first, got '<word>'` | first word starts with `-` | line 116 |
| `queue line N: <idea> is queued twice` | duplicate idea | line 118 |
| `queue line N: unknown flag '<word>'` | a word that is not a known flag | line 149 |
| `queue line N: --untimed needs a stage list` | `--untimed` at the end of the line | line 143 |
| `queue line N: stage(s) [...] look timed or GPU; lane B never runs them` | a stage name has a timed word | line 147 |
| `queue line N: nothing to do for <idea>` | no quick, full, untimed, build or tests left | line 152 |
| `lanes: <message>` (exit 2) | any of the above, or the file cannot be read | `main`, lines 1065-1069 |

Probe results on sample text (no run):

```text
ERR 'x --bogus' -> queue line 1: unknown flag '--bogus'
ERR 'x\nx' -> queue line 2: x is queued twice
ERR 'x --untimed=source,draw' -> queue line 1: stage(s) ['draw'] look timed or GPU; lane B never runs them
ERR 'x --untimed' -> queue line 1: --untimed needs a stage list
ERR '--no-quick' -> queue line 1: the idea folder comes first, got '--no-quick'
ERR 'x --no-quick --no-full --no-build --no-tests' -> queue line 1: nothing to do for x
OK 'x --no-quick --no-full' -> build and pins and tests remain (no quick, no full)
```

Note the last OK line: a line with `--no-quick --no-full` is accepted, because the build and tests stay on. It then runs only the lane-B boxes.

### 4.7 How an idea name is resolved

1. The first word, with backslashes made into slashes, is cut to its last path part: `playground\149_gpu_resident_visibility` gives `149_gpu_resident_visibility`.
2. Nothing else is matched. There is no fuzzy search and no prefix match.
3. The folder `playground/<idea>` must exist. If not, `run()` marks the idea blocked: `BLOCKED <idea>: no such playground folder` (lines 976-978).
4. The idea folder is then used for every box: `playground/<idea>/cpp`, `/tests`, `/scripts/run_flow.py`, `/configs`, and the window command `playground/run_measured.bat <idea>` (`boxes_for`, lines 327-350).

### 4.8 The quick run is skipped when the code hash is unchanged

- `hashes.json` keeps two dictionaries, `quick` and `tests`, each mapping an idea name to a sha256 (`State`, lines 230-250; the file at `tools/runq/state/hashes.json`).
- Before a quick window, `skip_reason` compares the stored `quick` value with `code_hash(idea_dir, repo)` (lines 567-569). If equal, the box is skipped with the reason `code hash equals the last quick run's`. A skipped quick line sets `done` and does not start a cooldown (`run()`, lines 988-993).
- `code_hash` (lines 208-214) is the sha256 of: `scripts/`, `configs/`, `cpp/`, `run_all.bat`, every `playground/_shared/*.py`, and the bytes of each tool named in a config (`tools_of`). Files under `build`, `out`, `__pycache__`, `.pytest_cache` are left out (`SKIP_DIRS`, line 85); `.pyc` and `.pyo` files are left out.
- A quick run writes its hash after the box, only when its exit code is in `OK_QUICK_EXITS = (0, 3, 4)` (line 84; `after`, lines 663-668). The hash is computed again at that moment, not before the box. An exit of 1 (ERROR) or 2 (environment missing) writes nothing, so the next queue runs the quick again.
- `--force-quick` on a line skips the comparison (`skip_reason`, `not self.item(box.idea).force_quick`).
- The tests box works the same way with `tests_hash` (`scripts/`, `tests/`, `configs/`; lines 204-205): it is skipped when equal to the stored value, and the value is written after a passing run (`after`, lines 655-656).
- The full run has no hash skip.

Examples from `tools/runq/state/hashes.json` (at the 2026-11-19 review; the first 12 characters of each sha256 are shown):

```json
"quick": {
  "149_gpu_resident_visibility": "f834bfef18c2...",
  "150_shadow_caster_gpu_network": "1830a3a33da7...",
  "154_part_lod_margin_gpu": "b2a82cdbdb59..."
}
```

Those three ideas had a quick exit of 3 (INCOMPLETE, which counts as the wiring having run) on 2026-11-18: 149 at `lanes.log` line 1539, 150 at line 1553, 154 at line 1568 (section 5.2 shows the first). The hashes stored now come from the latest passing quick run of each idea, which may be later than those lines. A second queue with the same code of these ideas would skip their quick run. A quick run that is skipped gives the log line `SKIP A <idea> quick: code hash equals the last quick run's`.

### 4.9 The other per-idea skips and gates

| Skip or gate | Condition | What is skipped | Source |
|---|---|---|---|
| build | no `cpp/` folder (the box is not created); or no `cpp/build_tool.bat` (skip reason `no cpp/build_tool.bat`); or every config's tool exists and its sha256 equals the pinned `tool_sha256` | the build | `boxes_for` line 332; `build_skip_reason` lines 217-227 |
| tests | no `tests/` folder, or the tests hash equals the stored one | the tests | `skip_reason` lines 562-566 |
| pins | never skipped; `check_pins` reads each config with `pin_problems` (or fills them with `--fill-pins`) | nothing | `check_pins` lines 633-648 |
| untimed | a failed untimed stage drops the later untimed stages of that idea (they are marked done) | the later untimed stages | `after` lines 657-662 |
| CPU guard | an idea with uncovered CPU network hits | every box of the idea | `cpu_guard` lines 848-887 |

### 4.10 The CPU network guard in one place

Before any box of any idea, `cpu_guard` loads `tests/lint/test_no_cpu_network_work.py` by path and calls its `exemptions`, `scan_idea` and `covers` functions. An idea with a hit that no exemption covers is blocked, and each hit is logged as `BLOCKED <idea>: CPU network work: <file>: <name>`, at most 10 lines per idea (`CPU_BLOCK_LINES`). An exemption is declared in a config as `"cpu_network_work": [{"where": ..., "why": ...}]` (the lint's docstring, lines 1-29). `--allow-cpu-network IDEA` lets one idea through and logs `OWNER OVERRIDE`. A missing scanner blocks every idea. In plan mode the same lines begin with `WOULD BLOCK`.

### 4.11 Other lane settings that the queue applies

- Lane A: `NOSP_ORT_THREADS` is removed from the environment (so the recorded default stays), and `NOSP_WAIT_COOLDOWN_S` and `NOSP_WAIT_QUIET_S` are set (`env_for`, lines 573-585).
- Lane A runs `cmd /c playground\run_measured.bat <idea>` and adds `--quick` for a quick window (`boxes_for`, lines 342-349). `run_measured.bat` hands its arguments to `tools/bench/run_measured.py` with the flags in `NOSP_MEASURED_ARGS`.
- Lane B runs `cmd /c <idea>\cpp\build_tool.bat` (build), `python -m pytest -q -p no:cacheprovider <idea>\tests` with `PYTHONDONTWRITEBYTECODE=1` (tests), `python scripts/run_flow.py --only <stage>` with `NOSP_ORT_THREADS=3` (untimed). `python` is `tools/training/.venv/Scripts/python.exe` (`VENV_PY`, line 60).
- Lane B runs at BELOW_NORMAL priority (0x00004000) on Windows (`popen_flags`, lines 353-359).
- Heartbeat every 300 s, stall warning after 1800 s without new output (`Config`, lines 298-299; `System.run`).
- Measured window (owner, 2026-11-18): each lane-A window writes `state/TIMED_RUN.lock` for its length (`timed_lock.py`); a live lock of another run is waited for, a stale one is replaced and logged. After the window, the run's hardware record is read: an INVALID record logs `HARDWARE INVALID <idea> <mode>`, writes `state/flags/<idea>__<mode>.HARDWARE_INVALID`, and is listed in the end-of-queue SUMMARY; nothing is re-run. (`timed_window`, lines 891-914; `hardware_check`, lines 916-940.)

### 4.12 The start of a run, as the log records it

The first lines of a queue run, in the order `Lanes.run` writes them:

```text
RUN <n> idea(s): <ids in file order>
CPU guard <idea>: no CPU network work          (one per idea; or BLOCKED / CPU EXEMPT lines)
SKIP B <idea> build: tool sha256 equals the pinned tool_sha256
START B <idea> pins
END B <idea> pins exit=0 seconds=0
START B <idea> tests (below-normal priority)
END B <idea> tests exit=0 seconds=10
cooldown check: GPU 33.0 C, 50.0 min left
WAIT cooldown_s=1 (GPU 33 C below 47 C)
quiet watcher try 1
quiet watcher exit 0: QUIET after 190s
WAIT quiet_s=191 (quiet)
WINDOW START <idea> quick (NOSP_WAIT_COOLDOWN_S=1 NOSP_WAIT_QUIET_S=191)
START A <idea> quick
END A <idea> quick exit=3 seconds=35
WINDOW END <idea> quick
```


### 4.13 Examples of queue input files

Three examples, written as the file would be written. None is a file in the repository. Each was parsed with `parse_queue` (a probe on the text, not a run). Idea names are the real folder names at the time of reading. Comments after `#` are stripped by the parser.

**Example 1: a quick-only pass over many ideas.** This was ORDER NOW step 1 in the 2026-11-18 version of `queue.md` (line 25 then): eleven ideas, in the order of that line. The current ORDER NOW block is at lines 120-130. The log of 2026-11-18 (RUN header at line 1513) shows no full window for 149, 150, 154 and 155, which is consistent with `--quick-only` on each line. The flags are not in the log, so this is an inference.

```text
# quick runs of every waiting idea (ORDER NOW step 1)
playground\149_gpu_resident_visibility --quick-only
playground\150_shadow_caster_gpu_network --quick-only
playground\154_part_lod_margin_gpu --quick-only
playground\155_pooled_mask_vs_whole_mesh --quick-only
playground\156_structure_walk_time_check --quick-only
playground\157_grid_classifier_offset_bins --quick-only
playground\131_onion_anchor_gating --quick-only
playground\146_shadow_caster_table_frustum --quick-only
playground\147_one_mesh_table_normal_bins --quick-only
playground\148_tiled_lights_binned_baseline --quick-only
playground\129_hdc_offset_nonparametric --quick-only
```

Parsed: eleven items, each with quick on, full off, build on, tests on, and no untimed stage.

**Example 2: a full run of one idea.** Written only after the owner has approved the full run, and after the quick run of this idea has been run and audited (rules R4 and R10). Idea 149 is the example: the owner's order names it first among the full runs, after its gate is fixed (`queue.md` ORDER NOW step 4, 2026-11-18). At the 2026-11-19 review idea 149 is a graduated winner, frozen under rule R3, so a live queue would not name it; it stays here as the form. Its quick run ended with exit 3 on 2026-11-18 (`lanes.log` line 1539), so its quick hash is stored and a quick line would be skipped anyway.

```text
# full run of 149, after the owner's approval and the audit of its quick run
playground\149_gpu_resident_visibility --no-quick
```

Parsed: one item, quick off, full on, build on, tests on. Build and tests still run unless their own skip rules apply (section 4.9).

**Example 3: a mixed queue.** Written after every quick run is audited. It has one approved full run, one quick-only line with the tests left out, one quick-only line with two untimed stages, and one quick-only line with no build. Ideas 147 and 149 are winners at the 2026-11-19 review (rule R3), so this example shows the form only. The stage names `source` and `tool` are the names in the flow of idea 147 (`playground/147_one_mesh_table_normal_bins/scripts/run_flow.py`, `STAGES`).

```text
# after every quick run is audited: one full run approved, two quick-only, one with untimed stages
149_gpu_resident_visibility --no-quick
150_shadow_caster_gpu_network --quick-only --no-tests
147_one_mesh_table_normal_bins --quick-only --untimed=source,tool
148_tiled_lights_binned_baseline --quick-only --no-build
```

Parsed: four items. 149 full only. 150 quick only, no tests. 147 quick only, with untimed `source` and `tool` (lane B, before its window). 148 quick only, no build. The parser accepts the file; whether the order is right is for the main session to check (rules R4 and R10).

---

## 5. Topic C: from a queue line to the log boxes and back to a ticked line

### 5.1 The path, step by step

| Step | Who | What | Where it shows |
|---|---|---|---|
| 1 | main session | the idea is put in section 1 (ORDER NOW) or section 4 of `queue.md` with its todo id | `queue.md` lines 120-130, 189-197 |
| 2 | main session | the todo entry is written first, or checked (same id) | `todo.md` (for example line 62) |
| 3 | main session | the queue input file is written with the same ideas and flags | the file is not kept in the repository (section 4.1) |
| 4 | main session | the dry run and the lint are passed (section 7) | `WOULD RUN` lines, lint result |
| 5 | queue | `lanes.py` parses the file, runs the CPU guard, then runs each idea | `state/lanes.log` (RUN and CPU guard lines) |
| 6 | queue | each box writes its output to `state/boxes/<idea>__<kind>.txt`, appended on each run | `state/boxes/` (names such as `103_occlusion_ray_subtree_skip__quick.txt`, `124_occlusion_visible_part_lod__full.txt`) |
| 7 | queue | a passing quick or test box writes its hash to `state/hashes.json` | `state/hashes.json` |
| 8 | queue | after a full run: the record draft is written to `state/records/<idea>.txt`, the failure audit report is written, and lane A may pause | `state/records/`, `failure_audit.md`, `AUDIT_PENDING.json` |
| 9 | main session | the draft is read and applied (`record_verdict.py` without `--dry-run`), then the audit is read and the pause is ended by deleting `AUDIT_PENDING.json` | `owner_decisions.md`, `todo.md`, `doc/ideas/catalog.json`, the plan |
| 10 | main session | the queue line is ticked, the todo entry is ticked with its RESULT line, and the queue line moves to section 7 of `queue.md` | `queue.md` section 7; `todo.md` |
| 11 | main session | the closing checks are run when the queue is done | `queue.md` section 6 |

Step 9 is only a draft in the queue. The file that the queue writes is `tools/runq/record_verdict.py --dry-run` output: "It never runs git" and "prints every entry and writes nothing" with `--dry-run` (`tools/runq/record_verdict.py` docstring, lines 1-22; `lanes.py` `record`, lines 783-797).

### 5.2 Real excerpt 1: a quick window that passed, with its CPU guard

From `tools/runq/state/lanes.log`, 2026-11-18, lines 1513 to 1540. The block shows lines 1513, 1514, 1521, 1526 to 1533 and 1537 to 1540 (the line numbers are written in front here; they are not part of the log). Lines 1515 to 1520, 1522 to 1525 (other CPU guard lines) and 1534 to 1536 (the quiet watcher) are left out. The RUN header is cut after the eleventh idea, and the long CPU EXEMPT line is cut with `[...]`:

```text
1513: 2026-11-18T12:22:52 RUN 11 idea(s): 149_gpu_resident_visibility, 150_shadow_caster_gpu_network, 154_part_lod_margin_gpu, 155_pooled_mask_vs_whole_mesh, 156_structure_walk_time_check, 157_grid_classifier_offset_bins, 131_onion_anchor_gating, 146_shadow_caster_table_frustum, 147_one_mesh_table_normal_bins, 148_tiled_lights_binned_baseline, 129_hdc_offset_nonparametric
1514: 2026-11-18T12:22:52 CPU guard 149_gpu_resident_visibility: no CPU network work
1521: 2026-11-18T12:22:52 CPU EXEMPT 131_onion_anchor_gating: scripts/onion_host_answers.py: InferenceSession exempted: configs/onion_anchor.json: Untimed sampled equality report only: [...]
1526: 2026-11-18T12:22:52 CPU guard 129_hdc_offset_nonparametric: no CPU network work
1527: 2026-11-18T12:22:52 SKIP B 149_gpu_resident_visibility build: tool sha256 equals the pinned tool_sha256
1528: 2026-11-18T12:22:52 START B 149_gpu_resident_visibility pins
1529: 2026-11-18T12:22:52 END B 149_gpu_resident_visibility pins exit=0 seconds=0
1530: 2026-11-18T12:22:52 START B 149_gpu_resident_visibility tests (below-normal priority)
1531: 2026-11-18T12:23:07 END B 149_gpu_resident_visibility tests exit=0 seconds=15
1532: 2026-11-18T12:23:08 cooldown check: GPU 33.0 C, 50.0 min left
1533: 2026-11-18T12:23:08 WAIT cooldown_s=1 (GPU 33 C below 47 C)
1537: 2026-11-18T12:26:20 WINDOW START 149_gpu_resident_visibility quick (NOSP_WAIT_COOLDOWN_S=1 NOSP_WAIT_QUIET_S=191)
1538: 2026-11-18T12:26:20 START A 149_gpu_resident_visibility quick
1539: 2026-11-18T12:26:55 END A 149_gpu_resident_visibility quick exit=3 seconds=35
1540: 2026-11-18T12:26:55 WINDOW END 149_gpu_resident_visibility quick
```

Lines 1534 to 1536 are the quiet watcher (`quiet watcher try 1`, `quiet watcher exit 0: QUIET after 190s`, `WAIT quiet_s=191 (quiet)`). Line 1521 is the exemption of idea 131, declared in `configs/onion_anchor.json`; the reason text is printed in full in the log.

Reading: a quick exit of 3 is INCOMPLETE. It counts as a quick run that ran (`OK_QUICK_EXITS`), so the hash of 149 is stored. The idea is not yet a verdict (`PLAYGROUND_RULES.md` section 5: a quick run never gives a verdict).

### 5.3 Real excerpt 2: a quick ERROR, the block, and the audit pause

From the 2026-11-17 queue, lines 1168-1172, idea 131 (its quick run ended with exit 1):

```text
1168: 2026-11-17T17:51:20 BLOCKED 131_onion_anchor_gating: quick run exit 1; its full run is skipped
1169: 2026-11-17T17:51:20 WINDOW END 131_onion_anchor_gating quick
1170: 2026-11-17T17:51:20 AUDIT 131_onion_anchor_gating quick: ERROR, 0 flag(s), first guess -, needs_agent_audit=True
1171: 2026-11-17T17:51:20 AUDIT PAUSE 131_onion_anchor_gating quick: lane A waits for the agent audit; delete <repo>\tools\runq\state\AUDIT_PENDING.json to resume
1172: 2026-11-17T17:54:50 AUDIT RESUME 131_onion_anchor_gating after 210 s
```

Reading: exit 1 is ERROR, so the quick run is not a pass, the idea is blocked, and its full run is skipped (`after`, lines 663-668; `run()` line 1021 calls `audit_gate` for a blocked quick run). The pause ended after 210 s, when the file was deleted. Section 9 has the procedure.

### 5.4 Real excerpt 3: a full run that ended INCOMPLETE and paused

From the 2026-11-17 queue, lines 966-975 (idea 127; the window started at 13:22:54):

```text
966: 2026-11-17T13:22:54 WINDOW START 127_onion_inference_hysteresis full (NOSP_WAIT_COOLDOWN_S=0 NOSP_WAIT_QUIET_S=182)
971: 2026-11-17T13:33:35 WINDOW END 127_onion_inference_hysteresis full
973: 2026-11-17T13:33:35 AUDIT 127_onion_inference_hysteresis full: INCOMPLETE, 1 flag(s), first guess training_data, needs_agent_audit=True
974: 2026-11-17T13:33:35 AUDIT PAUSE 127_onion_inference_hysteresis full: lane A waits for the agent audit; delete <repo>\tools\runq\state\AUDIT_PENDING.json to resume
975: 2026-11-17T13:38:35 AUDIT RESUME 127_onion_inference_hysteresis after 300 s
```

Reading: a full run always gets the failure audit (`run()`, line 1018), and a flagged or non-pass result pauses lane A until the file is deleted (`audit_gate`, lines 799-827). The record draft for 127 was written to `tools/runq/state/records/127_onion_inference_hysteresis.txt`, beginning `[would add] ... owner_decisions.md` and item 92, `Result, idea 127 (2026-11-17): INCOMPLETE.`

### 5.5 Real excerpt 4: the end of a queue

From the 2026-11-17 queue, lines 1264-1267 (three ideas blocked by quick ERRORs in that queue):

```text
1264: 2026-11-17T21:55:52 SUMMARY blocked 124_occlusion_visible_part_lod: quick run exit 1
1265: 2026-11-17T21:55:52 SUMMARY blocked 131_onion_anchor_gating: quick run exit 1
1266: 2026-11-17T21:55:52 SUMMARY blocked 126_free_view_predictive_masks: quick run exit 1
1267: 2026-11-17T21:55:52 DONE
```

`run()` returns 1 when any idea is blocked (line 1031), and 0 otherwise. The `DONE` line is always written. Exit 2 is written only for a refused queue (section 4.6).

### 5.6 Real example of the record draft and its ticked line

- Draft: `tools/runq/state/records/124_occlusion_visible_part_lod.txt`, first lines: `[would add] ... .ignore/owner_decisions.md` then `120. **Result, idea 124 (2026-11-18): FAIL 1/3.** FAIL 2026-11-18 (full run): FAIL, 1/3 tiers pass ...`.
- The applied item: `.ignore/owner_decisions.md` item 120 (`Result, idea 124 (2026-11-18): FAIL 1/3.`).
- The queue line: `queue.md` line 191: `- [x] 124_occlusion_visible_part_lod: FAIL 1/3 (items 120, 121; cause training_data)`. It is ticked, but it names no todo id (section 3.4).
- The todo entry: `.ignore/todo/todo.md` line 250: `- [x] 🆕 **occlusion-visible-part-lod** (owner, 2026-11-13; idea 124, a variant of idea 102): ...`.

### 5.7 Lint and dry run before the launch

Lint (what the check does):

- `tests/lint/test_queue_todo_ids.py` checks the `(todo: <id>)` references of `queue.md` against the bold or backtick ids of list lines in `todo.md`.
- Two tests run it: `test_no_new_queue_id_without_todo_entry` (no new mismatch outside the baseline) and `test_baseline_only_shrinks` (a baseline row that no longer mismatches must be removed). `python tests/lint/test_queue_todo_ids.py` runs the same tests through pytest (`main`, lines 124-133); `--write-baseline` rewrites the baseline (it may only shrink).
- It does not check that every line has an id (section 3.4), nor the second and later ids of a reference.

Dry run (what `--plan` does, read from the code, not run):

- `python tools/runq/lanes.py <queue file> --plan` builds the same boxes and prints one line per box: `WOULD RUN <lane> <idea> <box>: <command>`, `WOULD RUN (measured window)` for lane A, `SKIP ...` for a box the hash rule would skip, `WOULD WAIT cooldown ...` and `WOULD WAIT quiet check ...`, `WOULD AUDIT <idea> <mode>`, and `WOULD RUN R <idea> record: ...` after a full run (`Lanes.run`, `run_box`, `cooldown`, `quiet`, `audit_gate`, `record`).
- The CPU guard runs in plan mode and prints `WOULD BLOCK` lines (`cpu_guard`, line 852).
- Plan mode runs no box, no window, no quiet watcher and no GPU read (`cooldown` returns before `gpu_temp`), and writes no log file (`Lanes.log`, line 542).
- Plan mode does not evaluate the pins or run the tests and the untimed stages: `run_box` returns at the plan branch (lines 611-617) before `check_pins` is called. Only the skip rule of each box is read (for the tests, the hash). A pin problem appears only at the real run (Open points).
- The dry run prints the `SKIP` lines for quick boxes with an unchanged hash, so the output shows what the real run will skip.

### 5.8 Commands, in the order a person runs them

| Order | Command (run from the repository root) | Who | What it gives |
|---|---|---|---|
| 1 | `python tests/lint/test_queue_todo_ids.py` | main session | the queue-to-todo id lint (pytest); must pass |
| 2 | `python tools/runq/lanes.py <queue input file> --plan` | main session | the dry run: WOULD RUN, SKIP, WOULD BLOCK, WOULD WAIT, WOULD AUDIT, WOULD RUN R lines; nothing runs, no log file |
| 3 | `python tools/runq/lanes.py <queue input file> [global flags]` | main session (launches the queue) | the real queue; its lines go to `tools/runq/state/lanes.log` |
| 4 | (listing only) the stop-run-chain skill, list mode | main session | shows a live `lanes.py` chain before a launch; never kill the parent (rule R14) |
| 5 | `python tools/runq/failure_audit.py <idea> [--mode full] [--repo PATH] [--print] [--out DIR]` (usage line of the script) | the queue runs it after each full run and after a blocked quick run; a person may re-run it to read the report | `failure_audit.md` and `failure_audit.json` in the run's folder |
| 6 | `python tools/runq/record_verdict.py <idea folder> --dry-run` | the queue runs it after each full run (draft only) | `tools/runq/state/records/<idea>.txt`; the main session applies the draft without `--dry-run` and then commits |
| 7 | delete `tools/runq/state/AUDIT_PENDING.json` | main session, after the agent audit is read | ends the lane-A audit pause |

The queue writes these files while it runs: `tools/runq/state/lanes.log` (appended), `tools/runq/state/boxes/<idea>__<box>.txt` (appended), `tools/runq/state/hashes.json` (rewritten at each stored hash), `tools/runq/state/records/<idea>.txt` (rewritten), and `tools/runq/state/AUDIT_PENDING.json` (while a pause waits). The `--log` flag moves `lanes.log`, `boxes/`, `records/` and `AUDIT_PENDING.json` to the folder of the path it gives; `--state` moves `hashes.json` (section 4.4).

---

## 6. What passes and what fails

| Level | Pass or fail condition | Code | What it leads to |
|---|---|---|---|
| Queue file | parses (no duplicate, no unknown flag, no timed untimed stage, every line has work) | `parse_queue` | exit 2 on any error |
| Queue start | `NOSP_ALLOW_CPU_TRAIN` not set | `env_refusal` | exit 2 |
| Idea folder | `playground/<idea>` exists | `run()` | BLOCKED, idea skipped |
| CPU guard | no uncovered CPU network hit (or the owner override) | `cpu_guard` | BLOCKED; no box of the idea starts |
| Build | exit 0 (or skipped) | `after` | BLOCKED; lane A skipped |
| Pins | exit 0 | `check_pins` | BLOCKED; lane A skipped |
| Tests | exit 0 (or skipped) | `after` | BLOCKED; lane A skipped |
| Untimed stage | exit 0 | `after` | WARN; later untimed stages dropped |
| Quick window | exit 0, 3 or 4 | `OK_QUICK_EXITS`, `after` | hash stored; the full may run; otherwise BLOCKED and full skipped |
| Full window | any exit | `run()` | record draft, failure audit, maybe a pause |
| Audit | `needs_agent_audit` and pausing on | `audit_gate` | lane A waits until `AUDIT_PENDING.json` is deleted |
| Run end | any BLOCKED idea | `run()` | exit 1, SUMMARY lines |

Exit codes of `lanes.py`: 0 (no idea blocked), 1 (at least one idea blocked), 2 (queue refused, environment refusal, or the queue file could not be read). The exit codes of the boxes (a flow's own exit codes) are described in `WORKFLOW.md` and in `PLAYGROUND_RULES.md` section 2; the queue reads only 0, 3 and 4 as "the wiring ran" (`OK_QUICK_EXITS`).

---

## 7. Checklist before launching a queue

Tick each item in order.

- [ ] Every line of the section you are queuing has a todo id in `queue.md`, and that id has an entry in `todo.md` (`python tests/lint/test_queue_todo_ids.py` passes).
- [ ] No line of `queue.md` is `(todo: pending)` for an idea you are about to queue.
- [ ] No timed run is running now (check `tools/runq/state/lanes.log` for a `WINDOW START` without a `WINDOW END`, and use the stop-run-chain skill in list mode).
- [ ] No other `lanes.py` process is alive (list mode only; section 9, rule R14).
- [ ] `AUDIT_PENDING.json` does not exist, or you have read its audit and decided to delete it.
- [ ] Each idea is a quick line first, unless its quick run was already run and audited (rule R4).
- [ ] Each full line is one the owner approved (rule R10).
- [ ] Each idea has its pre-check and its CPU network scan clean, or its exemption is written in its config (rules R5, R7).
- [ ] No idea in the queue is a winner that must not change (rule R3). Winners may be read and copied only.
- [ ] `NOSP_ALLOW_CPU_TRAIN` is not set in the shell that launches the queue.
- [ ] The untimed stage names contain no timed word (`parse_queue` checks it; rule R9).
- [ ] `--measured-args` is written with the flags the owner asked for (for example the thermal guard and the pin cores as in the 2026-11-17 note), and it is quoted as one argument.
- [ ] The dry run with `--plan` shows the boxes you expect, no `WOULD BLOCK` for an idea you want to run, and the `SKIP` lines you expect.
- [ ] The queue file is saved, and the run is launched with the file path and the flags.
- [ ] A re-run of a finished idea starts from its timing stage. A flow resumes the stages that already finished, so a queued "re-run" that only resumes them re-times nothing; check the dates of the timing files (`WORKFLOW.md` rule 11).
- [ ] An idea's code is not edited between its full run and the owner's decision on it.
- [ ] After the run: the log's RUN, SUMMARY and DONE lines are read; each full result gets its record draft applied and its audit read; `queue.md` and the todo entry are ticked together.

---

## 8. Common mistakes and their fix

The list is taken from the files that record them.

| Mistake | What the files record | Fix |
|---|---|---|
| A queue line with no todo id | 37 checkbox lines in `queue.md` have no todo id; 5 more name it in a form the lint does not read (section 3.4); line 87 is an example | add the id in the `(todo: <id>)` form, and the todo entry if it is missing |
| The same idea twice in one queue input | refused by `parse_queue` (exit 2); nothing runs | one line per idea; use a second queue input for another pass |
| Quick and full in one input, expecting all quick runs first | the queue runs quick then full per idea, in file order (`run()`) | two queue inputs: quick lines first, full lines later after the audit |
| `--untimed` with a stage named `timing`, `score` or `summary` | refused by `parse_queue` (`TIMED_WORDS`) | leave those stages out of `--untimed` |
| `--quick-only` placed before `--no-quick` on one line | the later `--no-quick` turns quick off again | write one flag per meaning, in the intended order |
| A full line queued before the quick run was audited | `PLAYGROUND_RULES.md` section 14 ("Quick runs first") and `queue.md` ORDER NOW | queue the quick first; audit it; then the full |
| A learned idea queued with inference on the CPU | owner item 123: idea 131's untimed stage ran about 6.8 billion network rows on the CPU for 5 h 10 min before it was stopped (item 124 gives the GPU-inference rule); memory `inference-check-before-queue`: idea 124 trained 27 networks on the CPU for 2 h 45 min (this figure is in the memory note only, not in the owner items) | run the pre-check; put the network stages on the GPU; the CPU guard blocks the rest |
| `NOSP_ALLOW_CPU_TRAIN` left in the shell | the queue refuses to start (exit 2) | unset it |
| An audit pause that nobody ends | lane A waits (`AUDIT WAIT` lines repeat every 10 min; for example lines 1352-1353 of the log) | read the audit, then delete `AUDIT_PENDING.json` |
| Stopping the queue by killing the parent process | memory `never-kill-queue-parent`: this ended a session twice | stop only the `lanes.py` processes, found by their command line |
| A full line queued in a later queue after a quick ERROR | the earlier queue skips the full (`after`, `run()`), but nothing in a later queue checks the earlier quick result | fix the cause; run the quick again and read its exit; queue the full only after that |
| `queue.md` says no run while the log shows one | in the 2026-11-18 version, the `Last update` line (line 12 then) against `lanes.log` lines 1513-1540 (see Open points) | update the `Last update` and STATE AT CLOSE lines at each pause |
| Editing the idea's code during its quick run | the hash is computed again after the box (section 4.8), so the stored hash is the edited code's | do not edit during the run |
| A `#` inside a path | the rest of the line is treated as a comment (`parse_queue` line 96) | do not use `#` in idea names or paths |

---

## 9. Rules

Each rule is numbered, with its source and how it is enforced. "Manual check" means no code checks it.

| No. | Rule | Source | Enforced by |
|---|---|---|---|
| R1 | Every task is a todo entry and one line in `queue.md` with the same id; the todo entry comes first | `queue.md` lines 3-4; memory `todo-and-queue-files` | lint `tests/lint/test_queue_todo_ids.py` (references only); presence: manual check |
| R2 | A `(todo: pending)` line is a placeholder for one pause only | `queue.md` lines 11-12 | none (the lint counts placeholders and does not fail on them); manual check |
| R3 | Winning ideas are frozen; a change needs the owner's answer to the four-choice question; "no answer" is not a yes | `queue.md` line 7; owner item 112; `PLAYGROUND_RULES.md` section 13; memory `no-change-to-winning-ideas` | manual check; `tests/lint/test_winning_ideas.py` covers the winners list, not the queue; `lanes.py` does not refuse a winner (Open points) |
| R4 | Quick runs first: no full run starts before its quick run is run and audited; all waiting quick runs are audited before the first full | `PLAYGROUND_RULES.md` section 14 ("Quick runs first"); `queue.md` ORDER NOW steps 2 and 4 (2026-11-18 version: steps 1-2) | manual check; `lanes.py` runs quick then full per idea and does not check the audit |
| R5 | No CPU training, ever; no CPU network inference without a declared exemption; the owner override is `--allow-cpu-network` | owner items 123-124 (paraphrased in `PLAYGROUND_RULES.md` section 14); `queue.md` line 113 (ABSOLUTE) | `lanes.py` `cpu_guard`, `env_refusal`; `tests/lint/test_no_cpu_network_work.py`; the flow's `cpu_network_rule.py` (BLOCKED when a network stage is not on CUDA) |
| R6 | A network runs where its answer is used: GPU work with the model on the GPU; live inference on the GPU; expensive inference on the GPU; CPU work with CPU inference unless the GPU wins with everything counted | `PLAYGROUND_RULES.md` section 14 (run-time inference, global rule); `queue.md` line 112 (GLOBAL RULE) | manual check |
| R7 | Before a full run is queued, the pre-check lists every network stage (rows, device, time estimate); a stage over about 30 min is fixed first | `PLAYGROUND_RULES.md` section 14; memory `inference-check-before-queue` | manual check |
| R8 | An idea with under about 2 % room to win is not queued (put at rest) | `PLAYGROUND_RULES.md` section 14 (last paragraphs); `queue.md` AT REST lines 110-111 | manual check |
| R9 | An untimed stage must not be timed or draw on the GPU; a name with a timed word is refused | `lanes.py` docstring lines 18-19; `TIMED_WORDS` | `parse_queue` (name check only); the GPU part is manual check |
| R10 | A full run needs the owner's approval; the approval is the queue line written after the answer | `queue.md` ORDER NOW step 4 (2026-11-18 wording); `WORKFLOW.md` (Full run row) | manual check; `lanes.py` runs any full line it is given |
| R11 | `queue.md` and `todo.md` are updated at queue pauses, never during a timed run | memory `todo-and-queue-files`; `queue.md` line 4 | manual check |
| R12 | No git commits, subagents, builds or tests while a measured stage is timing | memory `no-git-or-agents-during-timing` | manual check |
| R13 | After a full run, or a blocked quick run, the failure audit runs; a flagged or non-pass result pauses lane A until `AUDIT_PENDING.json` is deleted | owner item 76; `.ignore/implementation/failure_audit_flow.md` | `lanes.py` `audit_gate`; `--no-audit-pause` switches it off |
| R14 | To stop the queue, stop only the `lanes.py` processes (their command line holds `tools/runq/lanes.py`), never their parent | memory `never-kill-queue-parent`; `.ignore/context/goal_2026-11-17.md` line 10 | manual check (stop-run-chain skill lists them) |
| R15 | A cooldown below 47 C (or 50 min) comes before each lane-A window | `lanes.py` docstring (thermal rule); `Config` | `lanes.py` `cooldown` |
| R16 | A measured window starts only on AC power | owner item 82 (cited in the `wait_ac` docstring) | `lanes.py` `wait_ac` |
| R17 | A quick run never gives a verdict; only a full run goes into the README and the todo | `PLAYGROUND_RULES.md` section 5 | `lanes.py` writes records only after a full run (`run()` line 1017); record text by `record_verdict.py` |
| R18 | A todo entry being worked on carries the marker `[currently being worked on , avoid edits ]` | memory `mark-todo-in-progress` | manual check; `test_todo_tick_consistency.py` does not read the marker (it checks ticked parents with open sub-tasks) |
| R19 | A winning idea's code, config, tool and recorded output are not re-run or changed by a queue | owner item 112; `queue.md` line 7 | manual check |
| R20 | A measured window holds `state/TIMED_RUN.lock` for its length; the main session checks it with `timed_lock.py --check` before a commit, a worker launch or a file change | `lanes.py` docstring lines 38-40 (owner, 2026-11-18) | `lanes.py` `timed_window`; the main session's check is manual |

---

## 10. Open points

1. Queue input files are not kept in the repository. Searches found no stored queue input file. The memory note `todo-and-queue-files` says they are generated from `queue.md`; no generator exists in `tools/`, `tests/` or `.ignore/scripts/` (searched). The lanes log records the ideas of each queue (its RUN line), not the flags, so the flags of past queues cannot be read back.
2. `queue.md` is read by no code except the lint. The lint reads only the `(todo: <id>)` form, checks only the first word of each reference, and does not require an id on every line. 37 checkbox lines have no id (section 3.4), and 5 name theirs in the `(item N; todo: <id>)` form the lint does not read. Multi-id references such as `(todo: gpu-infer-rerun-140, rest-126-free-view)` (line 110) and `redesign-99` (line 152) are not checked.
3. In the 2026-11-18 version the `Last update` line (line 12) said "nothing run; no timed run active". The log shows an 11-idea queue started at 2026-11-18 12:22:52 (`lanes.log` line 1513), with quick windows that ended at exit 3 for 149, 150, 154 and 155 (END lines 1539, 1553, 1568 and 1582). At the 2026-11-19 review the `Last update` line (line 14) and the STATE AT CLOSE block (line 18) say no run is timing, and the log's last window ended at 08:13 that day, so the two agree.
4. Section 7 of `queue.md` is titled "Done today (2026-11-17)" while `Last update` is dated 2026-11-19 (at the review).
5. The header of `queue.md` (line 3) says every task is a line by the same id. Section 3.4 counts 37 lines without one. Either the rule or the lines must change.
6. The owner-decision rule "the owner's words go into the todo file and the queue file in the same turn" is not in any file opened. The sources say "todo entry first" and "at every queue pause" (section 3.8).
7. `--plan` does not run the pin check, the tests or the untimed stages (section 5.7). A pin error is found only at the real run. In the 2026-11-16 log, pins were blocking with the text `no rule` (`lanes.log` lines 4, 42-45); the current `pin_problems` excludes `no rule` (its comment cites a fix of 2026-11-16), so those log lines predate the fix.
8. The `--untimed` guard is a name test. Whether a stage uses the GPU is not checked. Two timed-name lists exist: `TIMED_WORDS` in `lanes.py` and `DEFAULT_TIMED_NAMES` in `pipeline.py` (`WORKFLOW.md`, open point 12).
9. `--untimed` never appears in `lanes.log` (0 lines at the time of reading). The lane-B untimed path is therefore not seen in a real run in the log.
10. Quick and full in one queue input are refused when they name the same idea (section 4.5). The "quick first, full later" order needs two inputs; the repository has no written procedure for this, and `WORKFLOW.md` open point 3 says the same from the code.
11. A code hash is computed again after the box (section 4.8). A file edited during a run is stored under its new hash.
12. The rule R3 (winners frozen) is not enforced by `lanes.py`. A winner in a queue input is run if it is given.
13. Cooldown: the memory note `thermal-cooldown` describes about 50 minutes after each 2 hours of heavy work; `lanes.py` cools before every lane-A window (`WORKFLOW.md` open point 13). The code is what runs.
14. The docstring of `lanes.py` lists the per-line flags, not the global ones (section 4.4).
15. The recent-commit list at the start of the session names a commit "owner item 125 to write". At the 2026-11-19 review `.ignore/owner_decisions.md` has item 125 (line 1133) and its items run to 155; the queue file does not refer to item 125. Closed.
16. The `queue_task.md` file (2026-10-28) is the older queue. No code reads it. Its table of tasks is a different format.
