# Chapter 4 review, 2026-11-19

Chapter: `doc/workflow/chapters/04_run_kinds_timing_and_idle_rules.md` (1478 lines before and after).
Backup of the chapter as it was before this review: `C:\Users\Gica\AppData\Local\Temp\claude\a6b8ec732ca27106\ee711c67-63be-4980-a173-79cb51cd70d4\scratchpad\chapter04_original.md`.

## Counts

- Statements checked: about 350 (file paths, function names, line numbers, constants, flags, exit codes, owner item numbers, rule numbers, log line formats, record values, notes quotes, Mermaid blocks).
- Corrected: about 150 line-number references (all now point at the current code), and about 45 factual corrections (table below).
- Could not verify: 14 statements (section below).
- Mermaid blocks: 5 checked, 1 edited, 4 unchanged.

Only the chapter file was edited. No other file, no git command that changes anything.

## Corrections

Line numbers below are in the corrected chapter. "Evidence" names the file and the line that now shows the fact.

| Section (line) | Old text (short) | New text (short) | Evidence |
|---|---|---|---|
| 2.2 (80, 83-84) | Flowchart had no timed lock, hardware check or graduation step | Added `TIMED_RUN.lock` label, a hardware-check node and a graduation node | `tools/runq/lanes.py` `timed_window()` (890-914), `hardware_check()` (916-938), `graduate_check()` (942-966), `run()` (969-1031) |
| 2.2 (92-93) and throughout | Function line ranges of `run()`, `cooldown()`, `wait_ac()`, `quiet()`, `record()`, `audit_gate()` pointed at old lines 647-897 | Current ranges 696-1031 | `tools/runq/lanes.py` def lines (grep of `def`) |
| 3.1 (line about test counts) | Idea 149 "has 26 tests" (said to come from README); 146 "has 45" | 149: 34 test functions in its `tests/` folder; 146: 56 now (45 when built, item 119); 147: 20; 148: 19 | `grep -c "def test"` on `playground/149_*/tests`, `146_*/tests`; `.ignore/owner_decisions.md` item 119; `playground/149_*/README.md` has no test count |
| 3.2 (precheck "What can go wrong") | Quote "busy machine, indicative" from 149 README Note | Quote from `precheck/precheck.md`: numbers "only show the order of magnitude" | grep for "busy" in 149 README and `precheck.md` finds nothing; `precheck.md` line 28 |
| 3.2 (step 3) | Quote "the owner fixes it after the pre-check numbers" from README | Paraphrase of README Note (gate declared 2026-11-18, items 125 and 129) | README line 28; quote not found |
| 3.4 (table, "Before") | "Owner approved this run ... step 4" | "steps 5 and 6" (the approved full runs) | `.ignore/todo/queue.md` ORDER NOW, steps 5 and 6 |
| 3.4 (table, new rows) | No preview-server or timed-lock row | Added "Preview server stopped first" (rule 15) and "No timed-run lock held" (`timed_lock.py --check`, `timed_window()`) | `playground/PLAYGROUND_RULES.md` section 15; `tools/runq/timed_lock.py` docstring |
| 3.4 (step 7) | Queue graduates a clean PASS "at once" | Queue only checks and logs (`GRADUATE CHECK`); applies only with `--auto-graduate`; main session graduates by hand | `tools/runq/lanes.py` `graduate_check()` (942-966), `main()` `--auto-graduate` (1062); `PLAYGROUND_RULES.md` section 11 |
| 3.4 (Typical duration) | Full run "estimated over 6 hours is recorded BLOCKED" (handoff) | Limit is 3 hours or less, stop at 150 % of estimate | `playground/PLAYGROUND_RULES.md` sections 16 and 17 (items 138-140). No code enforces it (OP-32) |
| 3.4.1 | Audit trigger "(FAIL, INCOMPLETE, BLOCKED, ERROR, or any flag)" | Adds UNKNOWN | `tools/runq/failure_audit.py` line 199 |
| 3.7 T-02 | "The exception the brief names" (no source states it; sources say no) | Rule 15 allows small todo/queue edits with no git command; notes and handoff say otherwise; open point OP-01 | `playground/PLAYGROUND_RULES.md` section 15 ("Timed-run quiet") |
| 3.7 T-02 (line 601) | Sample #42: "the desktop app's process at 113.5 %" | "AUEPMaster (an ASUS utility, not the Claude app) at 113.5 %" | `playground/_output/124_*/full/hardware_run.md` line 71 |
| 3.7 T-07 | "Both runs were INVALID" | Notes say duplicate runs make records INVALID; both chains were killed | `~/.claude/projects/.../memory/check-stale-run-chains.md` (no "both INVALID" text) |
| 3.7 T-01 and T-06, 3.10, 4.7 | "`.agents/AGENTS.md` line 278" | line 285 | `.agents/AGENTS.md` line 285 ("Only one thing runs during timing work") |
| 3.8 Th-09 | Quote "50 minutes of idle" | Exact notes wording "50 minute of idle" | `thermal-cooldown.md` (memory folder) |
| 3.8 Th-10 | `previous-full-version-with-links.md` with no path | Full path under `.claude/skills/ml-inference-speed/references/` | the file exists there; line 153 is the NOSP rule |
| 3.8 I-05 | "(notes, the 2026-11-04 entry)" | "(notes, last modified 2026-11-04)" | `time-checks-on-runs.md` front matter |
| 3.9 I-05 table | Heartbeat/stall/cooldown/audit/battery line numbers | Refreshed (lines 498, 500, 726-728, 822-825, 759-761) | `lanes.py` `System.run()`, `cooldown()`, `audit_gate()`, `wait_ac()` |
| 3.10 P-01 | "line 745 ... same rule" | Round 38 item 3 says the same | `.ignore/owner_decisions.md` line 745 |
| 3.10 P-05 | Hybrid GPU text in "section 3" of HARDWARE_ENVIRONMENT_WARNING | Section 1 item 2 and section 2 check 4 | `.ignore/HARDWARE_ENVIRONMENT_WARNING.md` lines 13-14, 47-57 |
| 3.10 P-05 | "`preflight.py`, docstring line 17" | Docstring lines 16 to 18 | `tools/bench/preflight.py` docstring |
| 3.5 | "pipeline.py ... `_provenance` line 578 onward" | line 567 | `playground/_shared/pipeline.py` line 567 |
| 3.3 | "failure_audit.py ... flags list, lines 1 to 15" for `counted_loss` | `metric_flags()`, line 126 | `tools/runq/failure_audit.py` line 126 |
| 4.1 | Config rows with old line numbers (278-307); quiet call 426-427 | Refreshed to 292-324, quiet call 474-475; added `timed_lock` (323) and `auto_graduate` (324) rows | `tools/runq/lanes.py` `Config` (288-324), `main()` |
| 4.1 | TIMED_WORDS etc. at lines 65-74 | 79-88 | `tools/runq/lanes.py` lines 79-88 |
| 4.2 | run_measured 604/605; 149 json line 74 | 606/607; line 93 | `tools/bench/run_measured.py` lines 606-607; `configs/gpu_resident_visibility.json` line 93 |
| 4.3 | Markers at run_measured 718, 779, 789 | 720, 781, 791; added `TIMED_RUN.lock` and `flags/...HARDWARE_INVALID` rows | `run_measured.py` lines 720, 781, 791; `lanes.py` line 922 (flag file) |
| 4.4 | Log lines with old line numbers; "CPU GUARD" spelled in caps | Refreshed; spelling is `CPU guard`; added HARDWARE, TIMED LOCK, GRADUATE CHECK, NOT CLEAN, CPU EXEMPT, SUMMARY hardware rows | `lanes.py` log() calls (e.g. line 874 `CPU guard`, lines 924 and 929 `HARDWARE VALID`) |
| 4.5 | Status rows at run_measured 720, 777, 781, 790 | 722, 787, 783, 792 | `run_measured.py` lines 722, 783, 787, 792 |
| 4.6 | `lanes.py` lines 845 and 897 | lines 973 and 1031 | `lanes.py` `run()` returns 2 (973) and 1 (1031) |
| 5.5 | run_measured 786, 781, 787 to 791 | 788, 783, 792 to 793 | `run_measured.py` lines 783, 788, 792-793 |
| 6.6 | "Edit todo.md or queue.md: No (OP-01)" during a run | Small edits only, no git (rule 15) | `PLAYGROUND_RULES.md` section 15 |
| 7.1 | Quoted todo entry text did not match the current todo | Quote replaced with current first part; "rule written into PLAYGROUND_RULES" sentence fixed | `.ignore/todo/todo.md` line 62 |
| 8 (checklist) | No preview-server or lock items | Two items added | rule 15; `timed_lock.py --check` |
| 9 (row "A foreign process") | "the desktop app at 113.5 %" | AUEPMaster (ASUS), GitHub Desktop 26.4 % | `hardware_run.md` line 71 |
| 9 (row "Editing a winner") | "Owner item 116 records the rule that a missing preference is not a yes" | Item 116 says the recommended option was taken when no preference was given; the "no answer is not a yes" rule is item 112 and rule 13 | `.ignore/owner_decisions.md` items 112 and 116 |
| 9 (row "Two run chains") | "both INVALID" | "the notes say that makes the records INVALID" | notes `check-stale-run-chains.md` |
| 9 (row "parse_queue") | lines 103-104 | lines 117-118 | `lanes.py` lines 117-118 |
| 10 OP-01 | "No source read says so" | Now sourced in rule 15; still a conflict with the notes and handoff | `PLAYGROUND_RULES.md` section 15 |
| 10 OP-10, OP-31 | "No source states it" (preview server stopped) | Settled by rule 15; OP-31 is now only the missing line in AGENTS.md | `PLAYGROUND_RULES.md` section 15 |
| 10 OP-15 | "tools/runq/ (three files only)" | No `.py` file in `tools/runq/` mentions `queue.md`, so no generator | `grep queue.md tools/runq/*.py` finds nothing |
| 10 OP-16 | watch_silent.sh "line 4 onward" | line 5 | `.ignore/context/tools/watch_silent.sh` line 5 |
| 10 OP-27 | Source "notes thermal-cooldown.md" | Only the handoff `05_RULES.md` line 7 says it | notes file has no such text |
| 10 OP-28 | "Owner item 125 is named in the last commit message as 'to write'. No item 125 exists" | Item 125 exists (owner_decisions line 1133); the last commit message does not mention it. Replaced by an open point on the queue's graduation default | `.ignore/owner_decisions.md` line 1133; `git log -1` |
| 10 OP-32 | "6-hour rule ... not in code" | Superseded by rules 16 and 17 (3 hours, 150 %) | `PLAYGROUND_RULES.md` sections 16-17 |
| 10 (all OP rows) | Line numbers | Refreshed | current code |
| Appendix | `lanes.py` 946 lines, `run_measured.py` 802, rules 300 | 1082, 804, 394 | `wc -l` |

Line-number refresh (grouped): all `lanes.py`, `run_measured.py`, `preflight.py`, `thermal.py`, `pipeline.py` and `run_flow.py` references in sections 2 to 10 and the appendix were checked against the current files, and about 150 were changed. Examples: `OK_QUICK_EXITS` line 70 to 84; `after()` 601-605 to 650-654; `cpu_guard()` 799-838 to 848-887; `wait_ac()` 702-716 to 751-765; `quiet()` 718-732 to 767-781; `run_flow.py` estimate 381-386 to 421-422; `pipeline.py` `DEFAULT_TIMED_NAMES` line 66 (unchanged, correct).

## Statements I could not verify

1. Th-11: the `hw-temps` skill "use it in idle time only". The skill's own text was not read; only its name is in the skill list.
2. P-04: "No file read says in words that GPU clocks or driver settings are never changed". This is an absence claim; I did not search every file.
3. I-02 list (idle uses, items 1 to 4): taken from notes and rules; not each item checked in a file.
4. I-03: "rules 3, 5 and 8" of the agent workflow rules: rules 3, 5 and 8 exist (titles checked); the "stopped and re-briefed" wording was not checked word for word.
5. Th-06: "a flow may call it between meshes": the guard is called between stages in `pipeline.py`; the between-mesh call was not checked in a flow.
6. T-03: "each sample spends about 2.5 s of one core": from the run_measured docstring; not timed.
7. OP-07: "owner item 61 added the reads during the run": item 61 covers the cooldown read and the pause rule; the link to reads during the window is an interpretation.
8. 4.7 and 4.7 notes list: short paraphrases of notes files; not every file was read in full (for example `local-ci-only`, `parallel-only-invariant-tests`).
9. Owner items 76, 80, 113, 117, 120 and 121: cited in the chapter; item 76 was read in part, the others were not read.
10. 3.5: "the 2026-11-16 note" in `pipeline.py` docstring: the date note was not checked.
11. 5.4 and 3.6: the INCOMPLETE and ERROR re-run rule: confirmed as a rule in notes and owner decisions, but it is not in code (correctly stated as manual).
12. Appendix: "the live queue log, read only": the log was read; its content is the current state, which may change.
13. 3.7 T-14 and 4.3: record fields named in `write_record` were not each checked against a real record.
14. 3.9 I-08 "Queue commits wait for the cooldown": from notes; not checked in the queue code.

## Mermaid blocks

| Block | Where | Result |
|---|---|---|
| Flowchart, six kinds of work | 2.1 | OK, no change |
| Flowchart, queue | 2.2 | Edited: `WIN` label now names `TIMED_RUN.lock`; added `HW` (hardware check) and `GC` (graduation check) nodes. Brackets and quotes balanced. |
| Sequence diagram, one window | 2.3 | OK, no change |
| State diagram, thermal guard | 2.4 | OK, no change |
| State diagram, machine state | 2.5 | OK, no change |

## Findings outside the chapter (not edited)

1. `tools/bench/preflight.py` docstring says the P4 default is 15 %; `DEFAULT_MAX_CPU_LOAD` is 8.0 (line 62), and that is the value used for an unknown machine. Docstring and code disagree.
2. `.ignore/context/handoff_2026-11-15/05_RULES.md` still has the 6-hour full-run rule; `PLAYGROUND_RULES.md` sections 16 and 17 replace it with 3 hours and 150 %.
3. Notes `thermal-cooldown.md` are out of date against the code: reads every 10 min (code: 60 s), a 2-hour count (code: none), reads only in idle time (code reads during a window). Open points OP-07 to OP-09.
4. `tools/runq/lanes.py` docstring lines 18-19 say untimed boxes "must not use the GPU". The code checks stage names only, and rule 14 puts GPU training in untimed stages (OP-03).
5. `tools/runq/lanes.py` `after()` stores the quick-run code hash for exit 3 even when the launch failed (the 103 record: NOT MEASURED). Code issue (OP-12).
6. `tools/runq/lanes.py` `System.on_ac()` treats only BatteryStatus 1 as battery; `preflight.py` `ON_BATTERY` is {1, 4, 5} (OP-34).
7. `.ignore/context/tools/watch_silent.sh` line 5 has a hard-coded scratchpad path from an earlier session (OP-16).
8. `.agents/parallel_prompt.md` has old harness sections and model names (OP-30).
9. `doc/workflow/WORKFLOW.md` item 12 keeps a second timed-name list (OP-04).
10. Owner item 125 exists (`.ignore/owner_decisions.md` line 1133). The last commit message does not name it.
11. Record `124 full` names AUEPMaster (an ASUS utility) as the top process in sample #42, not the desktop app. The notes' explanation of desktop-app git refresh is only partly supported by this record.
12. Other workers' chapters and `.ignore/todo/queue.md` show as modified in `git status`; this review did not touch them.
