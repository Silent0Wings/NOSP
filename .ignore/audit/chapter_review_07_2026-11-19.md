# Chapter 7 review: worker orchestration (2026-11-19)

Chapter: `doc/workflow/chapters/07_worker_orchestration.md` (686 lines before the review, 702 after).
Scope: line-by-line check of file paths, line numbers, quotes, counts, owner-decision items, rules and lint names.
Statements checked: about 260 (citations, line numbers, counts, quotes, rule numbers, test names, tool names).
Mermaid blocks checked: 4 (section 2.1 flowchart TD, 2.2 sequenceDiagram, 2.3 stateDiagram-v2, 2.4 flowchart LR with subgraphs). No syntax fault found; no change needed.

## Corrections made in the chapter

| Section (new numbering) | Old text (short) | New text (short) | Evidence |
|---|---|---|---|
| 2.1 sources | AGENTS.md lines 223-225 and 278 | lines 225-227 (role 7) and 285 (shared tree) | `.agents/AGENTS.md` lines 225-227 and 285 |
| 2.4 sources; 4.2 build-tree row | AGENTS.md role 7 lines 218-221 | lines 225-227 | `.agents/AGENTS.md` line 225 |
| 4.2 build-tree row | build_tool.bat line 14 | line 12 | `playground/149_gpu_resident_visibility/cpp/build_tool.bat` line 12 |
| Step 2 | todo.md tag on lines 168 and 196 | lines 238 and 266 | `.ignore/todo/todo.md` lines 238 and 266 |
| Step 4 | ceiling 50 only | adds the owner's rule: at most 20 at once; no worker while a timed run is timing | `playground/PLAYGROUND_RULES.md` section 17 |
| Step 6 | audit_prompt.md line 25 | line 26 | `.agents/audit_prompt.md` line 26 |
| Step 12 | (none) | `python tools/runq/timed_lock.py --check` must exit 0 before a commit | `tools/runq/timed_lock.py` lines 5-10; `wave_results.md` line 313 |
| 4.2 budget row | Small-model worker budget 50, "counted in total, not at one time" | daily budget, a guide and not a hard limit; 25 used at launch, 46 used by the end of the day | `playground/PLAYGROUND_RULES.md` section 17 (22:53 item); `wave_results.md` lines 184, 351, 374 |
| 4.2 concurrency row | Concurrency in the wave, about 20 | "Concurrency limit for workers: 20 at once" | `playground/PLAYGROUND_RULES.md` section 17 |
| 4.2 (new row) | none | Full-run estimate limit: 3 hours at most, stopped at 150 % | `playground/PLAYGROUND_RULES.md` sections 16 and 17 |
| 4.2 load-limit row | run_measured.py line 704, preflight.load_limit | `DEFAULT_MAX_CPU_LOAD = 8.0` (preflight.py line 62); call at run_measured.py line 706; GitHub Desktop and OneDrive named as foreign load | `tools/bench/preflight.py` line 62; `tools/bench/run_measured.py` line 706 |
| 4.3 | SECOND WAVE line in queue.md line 21 | line 114 | `.ignore/todo/queue.md` line 114 |
| 4.4 winners row | eleven winner folders | 17 winners and 5 frozen passes | `playground/PLAYGROUND_RULES.md` section 17; `scratchpad` `wave_brief.md` "Added 2026-11-18 night" |
| 4.6 integrity row | checks C1 to C5 | C1 to C6; static set C1, C2 and C4 | `playground/_shared/integrity.py` docstring |
| 4.6 queue refusal row | lanes.py lines 30-35; test_lanes.py "61 tests" | lines 31-34; 61 tests when built, six test files hold 131 test functions now | `tools/runq/lanes.py` lines 31-34; `tools/runq/tests/` counts; `wave_results.md` DONE 21 |
| 4.6 CPU network row | CPU_SCANNER line 72; env_refusal line 368 | lines 86 and 416 | `tools/runq/lanes.py` lines 86 and 416 |
| 4.6 (new row) | none | Timed-run lock row | `tools/runq/timed_lock.py`; `tools/runq/lanes.py` lines 39-40 |
| 5 outcome table | "the stop rule in memory: no-change-to-winning-ideas" | no file states the order; see open point 20 | memory index: that note covers winners only |
| 6 R21 | enforcement manual only | adds `timed_lock.py --check` | `tools/runq/timed_lock.py` |
| 6 R28 | queue.md line 24 (ORDER NOW) | line 120 | `.ignore/todo/queue.md` line 120 |
| 6 R29 | graduation tool only | adds the sibling-winner rule (section 17, manual check) and `tools/runq/graduate_if_clean.py` | `playground/PLAYGROUND_RULES.md` section 17; `tools/runq/graduate_if_clean.py` |
| 6 R32 | audit_prompt.md line 25 | line 26 | `.agents/audit_prompt.md` line 26 |
| 6 (new R33 to R39) | none | code freeze after a full run; a resume is not a re-run; 3 h and 150 % limit; standard gate and tuning rule; 20 at once; foreign apps; Intel 155U | `playground/PLAYGROUND_RULES.md` sections 16 and 17; `scratchpad` `wave_brief.md` "Added 2026-11-18 afternoon" |
| 7.1 | queue line 21 SECOND WAVE, quote that did not match the file | queue line 25 (idea 165) with its todo entry `build-165-configurable-onion` (todo line 72); the SECOND WAVE line has no todo id | `.ignore/todo/queue.md` lines 25 and 114; `.ignore/todo/todo.md` line 72 |
| 7.1 | queue-refuses todo entry, paraphrased inside a code block | replaced by the 165 todo excerpt | `.ignore/todo/todo.md` line 72 |
| 7.2 row 158 | finisher 39 tests, BLOCKED at timing | partial 27 (three stages, integrity BROKEN); finisher 47 tests, gate declared (notes line 334); BLOCKED at the end of the wave (line 175) | `wave_results.md` lines 158-160, 175, 334 |
| 7.2 (after the table) | counts only | third wave (9 haiku, 43 of 50 used that day) and 46 of 50 by the end of the day | `wave_results.md` lines 322, 351 |
| 7.5 | "a worker of an earlier wave" | the worker building idea 146 (2026-11-17), label mode on idea 109's quick mesh | `.ignore/owner_decisions.md` item 119 |
| 7.7 step 5 | run `--check` | `node .ignore/scripts/critical-path.mjs --check FILE` | `.ignore/scripts/critical-path.mjs` lines 29-63 |
| 8.1 checklist | ceiling 50 and budget room | at most 20 at once; daily budget is a guide; new lines for the timed lock, the 3 h limit, the resume rule and the code freeze | `playground/PLAYGROUND_RULES.md` sections 16 and 17; `tools/runq/timed_lock.py` |
| 9 row 1 | DONE 23 (150 output folder) | `wave_results.md` line 69 (under DONE 13) | `wave_results.md` line 69 |
| 9 row (131) | DONE 11 and DONE 26 | DONE 19 (the four files) and DONE 26 | `wave_results.md` lines 101-106 and 153 |
| 9 row (158) | DONE 27 | "PARTIAL 27" | `wave_results.md` line 158 |
| 9 row (157 and 158) | DONE 28 | "STATE after the wave", lines 175-177 | `wave_results.md` lines 175-177 |
| 9 (new rows) | none | resume is not a re-run; GitHub Desktop and OneDrive load; Intel 155U | `playground/PLAYGROUND_RULES.md` section 17; `.ignore/owner_decisions.md` item 120; `.ignore/todo/queue.md` line 25; `scratchpad` `wave_brief.md` |
| 10 item 1 | WORKFLOW.md line 406 | line 453 | `doc/workflow/WORKFLOW.md` line 453 |
| 10 item 3 | "the chapter brief calls 20 the concurrency limit" | the owner's rule (section 17); no file settles which number governs | `playground/PLAYGROUND_RULES.md` section 17; the chapter brief has no such sentence |
| 10 item 4 | (no tag record note) | the tag text sits in `tools/runq/state/records/124_occlusion_visible_part_lod.txt`, a record and not a reader | file search |
| 10 item 7 | "the chapter brief asks for a never-poll rule" | the chapter brief has no such sentence; removed | `scratchpad` `chapter_brief.md` |
| 10 item 10 | audit layers, lines 151-308 | lines 151-321 | `.agents/audit_prompt.md` lines 151-321 |
| 10 item 12 | "the brief names a BUILD WAVE line" | no such line; SECOND WAVE line 114, HOLD LIFTED line 116, ORDER NOW line 120 | `.ignore/todo/queue.md` |
| 10 item 15 | winners list of 2026-11-18 and frozen passes "ask whether frozen" | current 17 winners; 5 frozen passes, not copied to `winning_ideas/` | `playground/PLAYGROUND_RULES.md` section 17 |
| 10 item 16 | todo.md line 66 still open; AGENTS.md line 278 | todo.md line 136 unticked; line 485 ticked; AGENTS.md line 285 | `.ignore/todo/todo.md` lines 136 and 485; `.agents/AGENTS.md` line 285 |
| 10 item 20 (new) | none | the owner's-stop order is not written in a rule file | `.ignore/owner_decisions.md` item 119 |

## Statements that could not be verified, and why

- Model used per worker in the 2026-11-18 wave: the notes do not record it for most rows. The chapter already says "not recorded"; left as is.
- Dispatch mechanism of the wave (`invoke_subagent` or `dsh-ctl`): not named in the notes.
- `.dsh/artifacts/*` "owner publishes": the notes say the owner deploys the Vercel pages; no file states the publish rule.
- Memory notes: only the index lines of MEMORY.md were read (titles and one-line descriptions), not the full bodies. Note names are checked; their full wording is not.
- Size check of staged files before a commit (a brief fact): no script in `tools/` or `tests/` was found. Not added to the chapter.
- `.ignore/audit/scratch_*` ignored by git: `.gitignore` lines 130-137 cover heavy data under `playground/_output`; the scratch pattern was not found in the lines read. Not added.
- Round budget and stall probe in practice: the notes do not record them.
- Who approved the wave's commit and push in chat: the chat go-ahead is not in the files read.

## Findings outside the chapter

1. `tools/bench/preflight.py` line 62 sets `DEFAULT_MAX_CPU_LOAD = 8.0`, but the `--max-cpu-load` help text at line 483 says the default is 15 % (provisional). The two disagree.
2. `playground/PLAYGROUND_RULES.md` sections 16 and 17 both state the 3-hour and 150 % limit. Consistent; no conflict found.
3. `.ignore/todo/todo.md` line 136 is still unticked although line 485 records the shared-tree rule as done. The reservation-tag conflict in line 136 is still open.
4. `tools/runq/state/records/124_occlusion_visible_part_lod.txt` contains the reservation-tag text. It is a record file, and no code reads it.
5. `tools/runq/lanes.py` has no reference to "winning" or "frozen". Winners are frozen by rule (section 17) and by manual check only; the queue does not refuse a winner's run.
