# Chapter review 01: `doc/workflow/chapters/01_todo_file.md` (2026-11-19)

Scope: one chapter, read from line 1 to line 723, checked against the repository. Only the chapter file was edited. No git command was run, no lint, tool or flow was run as a test (pure functions of the lints were called with one `python` call each).

## Statements checked

About 330 checkable statements: file paths, line anchors, grep counts, lint constants, CMake registrations, owner item numbers, rule section numbers, prompt line references, catalog counts, record_verdict functions and targets, sweep TSV classes and grades, the worked examples and the open points.

## Corrections

Line numbers are those of the chapter after the edit where a section moved. "Old" and "new" are short forms.

| Line(s) | Old | New | Evidence |
|---|---|---|---|
| 3 | "written 2026-11-18 ... Counts were taken by reading the files" | adds the 2026-11-19 check and what was run | brief item 2; chapter scope |
| 21, 57 | todo.md "5006 lines" | 5076 lines | `wc -l .ignore/todo/todo.md` |
| 63, 4.8 | 154 ideas, 161 links, "154 of 154" | 161 ideas (7 families apart), 168 links, 147 distinct ids, "161 of 161" | `doc/ideas/catalog.json` (python count) |
| 143 | `queue_todo_ids` lint "not registered in CMakeLists.txt" | registered as `queue_todo_ids_lint`, line 2611 | `CMakeLists.txt` lines 2611-2615 |
| 4.7 Run row, 6 R-1, 10.9 | queue lint not in CTest | it is in CTest | same as above |
| 4.7 Current state, 10.4 (now 4.7) | 31 references, 6 placeholders | 122 references, 6 placeholders, 0 mismatches | `queue_refs()` and `mismatches()` called with `python` |
| 3 step 1 | section anchors 577, 777, 873, 1049, 2681 | 647, 847, 943, 1119, 2751 | `grep -n '^#' todo.md` |
| 3 step 2, 4.2 #8 | "(owner" on 200 lines | 324 lines | `grep -c '(owner'` |
| 3 step 3 | 4 phrase lines: 66, 415 | lines 136 and 485 (real: 238, 266) | `grep -n 'currently being worked on'` |
| 3 step 7 | lanes `record()` lines 735-749 | 783-797 | `tools/runq/lanes.py` |
| 3 step 9 | DONE 382; `[completed by` 58 | DONE 406; "completed by [" 73 | grep |
| 3 step 9, 4.9 | critical-path markers 740, 763 | 810, 833 | grep `critical-path:begin` |
| 3 step 10 | REOPENED example `.agents/todo.md` line 152 | removed: 11 REOPENED lines in todo.md, none in .agents/todo.md | grep |
| 4.1 (all rows) | line ranges of 2026-11-18 | ranges of 2026-11-19 (for example Roadmap 1119-2362, Phase 3 at 2199) | `grep -n '^#'` |
| 4.2 #4, #5, #15, #22 | 113 🔥, 297 🆕, legend 663, BUILT 20, NOT RUN 24, 27 need revision | 177, 367, legend 735, 26, 25, 29 | grep counts; legend lines 730-746 |
| 4.2 #12, #13, #14 | legend lines 666, 668, 669; Spec 21 lines | 736, 737, 738; `**Spec**` 1 line | grep |
| 4.3 top rows | open 70, done 491, indented 174/1441, totals 244/1932, bold open 188 | 73, 558, 96/1519, 169/2077, 128 | `grep -c` on todo.md |
| 4.3 rows | 🆕 297, 🔥 113, RESULT 101/115, DONE 382/496, CLOSED 98/144, superseded 23, INCOMPLETE 62, FAIL 79, PASS 55, NOT RUN 24, BUILT 20, Built 41, CONFIRMED 11, GATE CONFIRMED 1, PUT TO REST 3, Spec 21 | 367, 177, 112/126, 406/526, 177/223, 34, 65, 83, 66, 25, 26, 32, 12, 2, 4, 1 | grep counts |
| 4.3 rows | `[need revision]` 27; owner_decisions item 58; owner item 4; (owner 200; multiple choice 38 | 29; 65; 3; 324; 94 (72 with "owner, multiple choice") | grep |
| 4.3 REITERATE | "owner_decisions item 121" | audit records, items 76 to 130 | `grep -n REITERATE owner_decisions.md` (hits at items 76, 80, 84, 97, 109, 121, 130) |
| 4.3 task occupied | line 66 | line 136 | grep |
| 4.3 critical-path | lines 740 and 763 | 810 and 833 | grep |
| 4.4 | recorder runs `build_ideas_docs.py` only | runs `build_idea_lineage.py` and `build_ideas_docs.py`, both skipped by `--no-docs`; commit title at line 659; mode defaults to full (`--mode full|quick`) | `record_verdict.py` lines 18, 659, 667, 687-688 |
| 4.4 | `HOME_HANDOFF` line 36 | line 38 | `record_verdict.py` line 38 |
| 4.5 | heading 2026-11-18; todo.md 70/491, 244/1932, benchmarking 33/118 | 2026-11-19; 73/558, 169/2077, 23/128 | `grep -c` per file |
| 4.7 todo-entries | legend `todo.md` line 674 | line 743 | grep |
| 4.9 owner counter | highest item 124, next 125 | highest 155, next 156 | last item in `owner_decisions.md` is 155 |
| 4.9 exit codes | source `.agents/AGENTS.md` section 5 | `PLAYGROUND_RULES.md` section 2; AGENTS.md has no section 5 (it is item 5 of "Directory Roles") | `PLAYGROUND_RULES.md` lines 24-33; `AGENTS.md` line 219 |
| 5.2 | (no guard described) | added: `AmbiguousEntry` stop, `own_entries()` and `todo_tick()` | `record_verdict.py` lines 454-514 |
| 6 R-19 | section 14 lines 235-299 | 235-301 | `PLAYGROUND_RULES.md` section 15 starts at 302 |
| 6 R-28 | legend lines 671-672 | 740-741 | legend |
| 7 E1 | line 34, box open | line 34 kept; note added that it is ticked with a RESULT now; queue line reference generalised | todo.md line 34 now `[x]` with RESULT 2026-11-18 INCOMPLETE, BLOCKED |
| 7 E2 | line 239 | line 309 | grep |
| 7 E5 | line 238 | line 308 | grep |
| 7 E7 | line 65; "sub-bullets ... rows 33 and 34" | line 135; seven indented sub-entries (136-142); parent row 33, sub-ids rows 34-41 | grep; TSV rows 33-41 |
| 7 E8 | line 196; queue.md section 1 line 17 | line 266; queue STATE AT CLOSE line 23 | grep; queue.md line 17 is blank |
| 7 E9 | line 427; parent 423; children 425-426; siblings from 428 | line 497; parent 493; children 494-495; siblings from 499 | grep |
| 7 E10 | line 70 | line 140 (child of `docs-sweep-followups`, line 135) | grep; TSV row 38 matches |
| 9 M-3 | 28 backlog ids on more than one line; lines 501, 503 | 23 ids; lines 571, 573; guard added | python count over catalog and todo.md |
| 9 M-4 | lines 168 and 196 | lines 238 and 266 | grep |
| 9 M-14 | done-when lint 9 baseline rows | 8 rows (9 lines with header) | `todo_done_when_baseline.txt` |
| 10.1 | legend line 663; 297 🆕 | line 735; 367 | as above |
| 10.4 | mis-targeting by first line in file order | now guarded: AmbiguousEntry; 23 ids; lines 571/573 | `record_verdict.py` `own_entries()` |
| 10.7 | stale markers 136/148 and 168/196 | line 136 text only, 148 unmarked, real 238 and 266, 485 text | grep |
| 10.8 | line 66 | line 136 | grep; no `task occupied` in `.agents/` |
| 10.9 | queue lint not in CTest | in CTest (line 2611) | CMakeLists |
| 10.10 | no reader of queue.md | confirmed 2026-11-19 (only the lint) | grep over tools, scripts, .ignore/scripts, tests |
| 10.11 | item 125 not written | last item 155; next 156 | owner_decisions |
| 10.15, 10.16, 10.21 | legend 673; 244/174/70; line 731 and 740 | 743; 169/96/73; 801 and 810 | grep |
| 10.22 | counts of 2026-11-18 | counts of 2026-11-19 | this review |
| header of 3, 7 E1 quote | state of 2026-11-18 | labelled as such | todo.md line 34 |

Also changed: the Mermaid blocks were not altered (see below); the review note at the end was kept as written by the main session.

## Statements not verified

- The Mermaid blocks were checked by reading only; no renderer was run.
- Owner_gated_groups rules at lines 6-20 of `.ignore/audit/owner_gated_groups_2026-11-18.md` were not read.
- E5: the claim that `verdict.json` still carries `PROPOSED [ambigious] [need revision]` for idea 127 was not checked.
- E4: the pre-check paragraph at `PLAYGROUND_RULES.md` lines 246-250 was only checked by its first line.
- R-14: `.ignore/context/goal_2026-11-17.md` line 17 was not opened.
- R-15: whether `tests/lint/test_no_placeholders.py` covers fake-data verdicts was not read (the file exists).
- 10.20: the claim "Now ticked [x] in todo.md: 0" in the owner-gated group file was not checked.
- Sweep grades A, B, C: meaning still not stated in any file read.
- The 2026-11-18 "112 and 116 records went INVALID" (M-10) is repeated from `05_RULES.md` line 8, which does say it; the numbers were not checked against the records.
- `validate-tracker.mjs`, `critical-path.mjs --check`, `todo-entries.mjs` and the tick, mirror and done-when lints were not run as tests (the tick lint's pure function gave 13 violations, 13 baseline rows, no new ones).
- The 2026-11-17 mis-targeting incident (review note) was not re-checked against git history.

## Mermaid blocks checked

Five blocks: 2.1 (flowchart), 2.2 (stateDiagram), 2.3 (sequenceDiagram), 2.4 (flowchart). Checked by reading the syntax for unbalanced brackets, unquoted labels with brackets or parentheses, and missing arrows. No syntax error was found: every node label in square brackets is quoted, and the state labels contain no reserved characters. Nothing was changed in the blocks. Render not run.

## Findings outside the chapter (for the owner or main session; not edited)

1. `.ignore/todo/todo.md` line 136 (`docs-sweep-followups`, "Rule conflicts") says the prompts use the tag `[task occupied by ...]`. The prompts use `[currently being worked on , avoid edits ]`, and no `task occupied` text exists in `.agents/`. The todo file is the main session's to correct.
2. `tools/runq/record_verdict.py` now refuses ambiguous backlog ids (`AmbiguousEntry`). The chapter's review note still describes the 2026-11-17 mis-targeting as the reason for the copy-and-check routine; the note may be shortened once the owner accepts the guard.
3. `HOME_HANDOFF` (`record_verdict.py` line 38) is still a fixed path in the owner's profile, outside the repository.
4. The owner-gated group file and the sweep TSV are dated snapshots; their counts go stale once entries are ticked.
5. The owner item 90 text ends in "pass)..", the double period the chapter mentions; it is still there.
