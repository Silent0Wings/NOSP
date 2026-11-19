# Chapter 10 review: rules register and conversation (2026-11-19)

Chapter: `doc/workflow/chapters/10_rules_register_and_conversation.md` (1095 lines at the start of the review). Only this chapter file was edited. Nothing else in the repository was changed; no git command that changes anything was run.

## Statements checked

About 330 statements, in these groups:

- **Paths:** about 150 file and folder paths. Every path in the chapter was tested for existence. Bare note names were checked against the memory folder (all 29 notes the index links exist).
- **Code constants and functions:** about 60. Read in `tools/runq/lanes.py` (Config values, `OK_QUICK_EXITS`, `ALLOW_CPU_TRAIN_ENV`, `CPU_BLOCK_LINES`, `env_refusal`, `cooldown`, `wait_ac`, `quiet_wait`, `cpu_guard`, `check_pins`), `tools/bench/preflight.py` (`DEFAULT_MAX_CPU_LOAD = 8.0` at line 62, P1 to P6), `tools/bench/run_measured.py` (exit codes 4, 6, 3; `--sample-interval` default 120; `--pin-cores`; `--rerun-timed-only`), `playground/_shared/thermal.py` (78 / 47 / 60 s / 4 h), `playground/_shared/integrity.py` (checks C1 to C7, `STATIC`), `tools/docs/graduate_idea.py` (lines 76, 90, 124; `--skip-output`), `tools/runq/failure_audit.py` (`CAUSES`), `tools/runq/record_verdict.py` (six entries, never runs git), `.ignore/context/tools/watch_silent.sh` (line 26, 3600 s), `.ignore/context/tools/timed_gpu.sh` (line 11), `.ignore/context/tools/watch_quiet_gpu.ps1` defaults (50 min, 1.0, 3 samples, 5 %), `.ignore/benchmark_results/machines.json` (8 and 15 %, power plan "Turbo").
- **Idea code references:** about 12. Ideas 100, 121, 126, 131, 145, 149, 157 and `src/tools/HeadroomEvaluator.cpp`.
- **Test names:** about 65 cited test functions and files. Each function name was matched in `tools/runq/tests`, `tests/lint`, `playground/_shared/tests` and `tools/bench/tests`. Every cited test function exists. The names that did not match as functions are file names, and each of those files exists (for example `tests/lint/test_one_quaternion.py`). No test was run.
- **Rules file:** sections 2, 11, 13, 14, 15, 16, 17 read in full; the section list (1 to 17) checked.
- **Owner decision items:** about 35 cited items checked against their text (112, 113, 114, 116, 122, 123, 124, 73, 76, 82, 90, 91, 97, 100, 101, 103, 105, 109, 129, 138 to 140, 142, 144, 145, 155, and the round 50 numbering). Item 53 does not exist; round 50 items 7 and 8 are duplicated at lines 861 to 866.
- **Queue and todo:** queue header, "STATE AT CLOSE", "ORDER NOW" (step 4 and the rest), section 7 example line; todo ids (14 ids checked; each exists).
- **Memory notes:** 30 notes checked for existence and for the content of `build-only-no-heavy-runs.md` and `subagent-cap-50.md`.
- **Mermaid blocks:** 5 checked (see below).

## Corrections made in the chapter

| Where (original line or row) | Old text (short) | New text (short) | Evidence |
|---|---|---|---|
| Status, line 3 | "written 2026-11-18" | also "checked line by line on 2026-11-19" | this review |
| Item numbers, line 16 | "items 10 to 124" | "items 10 to 155 (latest on 2026-11-19)" | `.ignore/owner_decisions.md`: last item is 155 |
| Part A.0, failure breakdown helper | "(`check_verdict`)" | "(`check_section`, `check_summary`, `build_section`)" | `grep def` in `playground/_shared/failure_breakdown.py`: no `check_verdict` |
| Part A.0, new rows | (none) | timed-run lock (`tools/runq/timed_lock.py`), clean-PASS check (`tools/runq/graduate_if_clean.py`), breakdown standard (`tools/runq/breakdown.py`) | files exist; `timed_lock.py` header; `graduate_if_clean.py` docstring; `breakdown.py` docstring |
| W-07 enforcement | "graduate_idea.py refuses only BROKEN; other three manual" | `graduate_if_clean.py` checks verdict, hardware, integrity, arms, gate; "every cost counted" manual | `graduate_if_clean.py` checks list |
| W-09 enforcement | "manual check (the tool does the copy...)" | partial: `graduate_if_clean.py --apply` for a CLEAN PASS; telling the owner manual | same |
| W-17 (new) | (none) | sibling winner graduates at once | `PR` section 17 "Sibling winner" |
| W-18 (new) | (none) | ideas 23, 24, 98, 100, 108 frozen, not graduated | `PR` section 17 "Frozen, not graduated" |
| W-19 (new) | (none) | winners list, 17 folders, idea 165 waits | `PR` section 17 "Winners as of 2026-11-19"; queue header; `winning_ideas/` has 17 folders |
| G-10 | "projected time over six hours is recorded BLOCKED"; set 2026-11-13 | estimate 3 h or less; stop at 150 %; longer waits for owner; set 2026-11-18; replaces six-hour limit | `PR` sections 16 and 17; no code reads the estimate (search of `lanes.py`, `run_measured.py`, `pipeline.py`) |
| G-13 | `run_flow.py:501` | `run_flow.py:544` | line 544 reads `aa_half_width_max` and `aa_ratio_max`; line 501 is unrelated |
| G-22 | set 2026-11-17; `run_flow.py:571` and `:617` | set 2026-11-18 (`declared_on`); `run_flow.py:620` and `:692` | config `declared_on` 2026-11-18; `run_flow.py` lines 620, 692-693 |
| G-36 | "Not enforced yet"; check only, helper | partial: `breakdown.py` built and `failure_audit.py` prints it; `integrity.py` still does not check the summary | `OD` item 155 (a); `failure_audit.py` line 10 |
| G-41 to G-44 (new) | (none) | strong baseline; standard gate; tuning on separate views; small CPU gains stay on CPU | `PR` sections 15, 16, 17 |
| Q-13 and S-11 source | "`OD` item 63" | "`OD` item 63 block, lesson at line 995" | item 63 in the file is about idea 114; the `tasklist` lesson is at line 995 |
| Q-16, Q-17 (new) | (none) | owner decisions go to `owner_inbox.md`, work goes on; stop only when every item is run, at rest, or waiting | `PR` sections 16 and 17 |
| K-22 | "index contains one stale entry" | "index lists only notes that exist (checked 2026-11-19)" | `MEMORY.md`: `idea-79-paused` not listed; all 29 links exist |
| K-26 (new) | (none) | status log after every verdict, at least every 6 h | `PR` section 16 |
| AG-17 | cap 50, no mention of 20 | adds PR 17 "at most 20 at once" pointer | `PR` section 17; memory `subagent-cap-50.md` |
| AG-19 (new) | (none) | daily budget of 50 small workers is a guide; 20 at once; usage budget rule | `PR` sections 16 and 17; memory note; `OD` items 124 (d), 142 |
| AG-09 and E-05 | "C++20 and Raylib code quality" | "C++20 & Raylib Code Quality Standards" | heading in `.agents/AGENTS.md` line 254 |
| M-01 | source without PR 15; "the rules file does not say so" | source adds `PR` section 15 (no co-author line) | `PR` section 15 |
| M-02 | "parallel prompt reserves commits" only | adds `PR` section 15 "only the main session commits" | `PR` section 15 |
| M-V5, M-V6 status | "Latest owner decision text" / "Latest goal text; conflicts" | M-V5 replaced by M-V7; M-V6 agrees with M-V7 | see M-V7 row |
| M-V7 (new) | (none) | commit and push after each recorded verdict and each merged build wave; title only; in force | `PR` section 15; `OD` item 140 ("push then restart it", 2026-11-18 21:46) |
| R-05 | Intel row listed with no status | the Intel 155U laptop is out of use; row stays | `OD` item 142 |
| Common mistakes, ps row | "a run was missed" | "the lesson was recorded on 2026-11-16"; source line 995 | `OD` line 995 |
| Common mistakes, quick-run row | "wiring faults in 124, 126, 131" | 124 wrong self-check; 126 three wiring bugs; 131 false alarm of the integrity check | `OD` items 100, 103, 105 |
| Common mistakes, battery row | "A run on battery was refused by the preflight" (wrong) | idea 132's full run (3531 s) ran on battery and ended ERROR; battery ran down during idea 127's run; the queue now waits for AC | `OD` item 82; `lanes.py` `wait_ac` |
| Checklist, full run | "projected time under six hours" | "estimate three hours or less; stopped at 150 %" | `PR` sections 16 and 17 |
| Checklist, clean PASS | "graduated under W-09" | adds `graduate_if_clean.py` then `--apply` | the tool |
| Checklist, commit | "push question answered by goal text" | commit and push per M-V7 | `PR` section 15 |
| Part D.1 item 1 (push) | "six versions; goal says push, owner says no push" | seven versions; rules file section 15 says push; register follows it | `PR` section 15; `OD` items 140, 145 |
| Part D.1 item 2 (who commits) | conflict stated | rules file now asks the main session to commit; parallel prompt not updated | `PR` section 15; `.agents/parallel_prompt.md` line 22 |
| Part D.1 item 3 (co-author) | "the rules file does not say this" | resolved: rules file section 15 says "no co-author line" | `PR` section 15 |
| Part D.1 item 11 (graduation) | "graduate tool checks only the integrity mark" | `graduate_if_clean.py` checks four tests; "every cost counted" and sibling rule not checked | the tool |
| Part D.1 item 12 (failure breakdown) | "helper exists; no standard" | standard built (`OD` item 155); summary still not checked by `integrity.py` | `breakdown.py`; `OD` item 155 (a) |
| Part D.1 item 20 (memory index) | "index lists idea-79-paused.md; stale" | resolved: no such entry; all links exist | `MEMORY.md` |
| Part D.1 item 21 (agent cap) | 50 and 15 | adds "at most 20 at once" (PR 17); owner to say which is the ceiling | `PR` section 17 |
| Part D.2 rows | clean PASS "tool checks only integrity"; breakdown "call check_verdict" | updated to the current tools; new row for the 3-hour / 150 % rule | the tools |
| Part D.3 rows | winner definition (graduate_idea checks full PASS) | graduate_idea writes the marker; graduate_if_clean requires full PASS; new rows for run limit and push | the tools; `PR` sections 15-17 |
| Part D.4 | todo.md "5006 lines" | "5076 lines (checked 2026-11-19)" | `wc -l` |
| E-04 source | `src/tools/HeadroomEvaluator.cpp:505-507` (closing braces) | `:558-574` (`--train-views`) and `:730` (`best_const_train`) | `grep trainViews` in the file |
| Part D.5 | (list of unverified items) | added three items: idea 145 figures in C.2; PG-04 link check and PG-03 "six older pages"; the holes "asked twice" example | not verified |

## Statements that could NOT be verified

- The "about 15 % to 29 % faster" figures of idea 145 (chapter C.2, from `OD` item 91): item 91 was only partly read; the percentages were not traced to the verdict file.
- The "about 500 links, none broken" check of the artifact pages (PG-04), and the claim that "six older pages wait" (PG-03).
- The holes question "asked twice after the owner had settled it" (common mistakes): not found in the owner decision items read.
- `split_bootstrap_draws` (G-12 example): it is per-idea code, not in the shared folders; not located.
- Many owner decision item numbers in Part A were not read one by one (for example items 12, 22, 28, 29, 32, 33, 40, 44, 59, 61, 70, 71, 81). Only items named in the spot checks above were read.
- `.agents/parallel_prompt.md` AGENT WORKFLOW RULE numbers (1 to 10) and Phase item numbers: the headings and the git ban were read; the numbered items were not.
- R-03 (record-only by default for playground runs): not checked in `playground/run_measured.bat`.
- R-29 (GPU memory under 6 GB, owner limit): the config shows `min_free_gb: 5`; the 6 GB limit was not traced to its item.
- D-03 (Objaverse licence filter): not read (named as unverified in the chapter already).
- The critical-path drift lint (K-07): not read.
- The Babylon page work (PG-01, PG-02): the page files were not opened.

## Mermaid blocks

Five blocks checked (Map 1 to Map 5). Each was checked for balanced brackets, for quoted labels, and for arrows and node definitions. No syntax error found; nothing fixed. Map 3 uses the node id `OK` both as an edge target and later as a labelled node; this is valid Mermaid and was left as is.

## Findings outside the chapter (not changed)

1. `.agents/parallel_prompt.md` (lines 15 to 22 and 58 to 72) still forbids workers to build and reserves commits and pushes for the human user. This conflicts with `PLAYGROUND_RULES.md` section 15 and item 124 (d), which allow build work by workers and commits by the main session.
2. `playground/PLAYGROUND_RULES.md` section 14 says live inference is on the GPU "always", while its global rule says CPU work keeps the CPU path. The bullet should be reworded (chapter D.1 item 10).
3. `playground/PLAYGROUND_RULES.md` section 17 says "at most 20 at once" for workers; the memory note `subagent-cap-50.md` says 50 at once. The owner should choose one ceiling.
4. The memory note `build-only-no-heavy-runs.md` still says never run a flow; later orders (items 122 (p), 124 (d)) and the queue run flows. The note should be updated.
5. `.ignore/context/tools/timed_gpu.sh` line 11 reads the GPU temperature every 10 minutes; the queue reads it every 60 seconds (`lanes.py` `poll_s`).
6. `tools/bench/preflight.py` docstring (line 23) says the default foreign-load limit is 15 %; the code uses 8.0 (line 62).
7. `doc/workflow/chapters` entries cite "This chapter's brief" as a source (rows B-24, B-25, B-32, V-22). The brief is a scratch file outside the repository, so these citations cannot be checked by a reader; they should cite a repository file.
8. The Intel 155U machine is out (`OD` item 142), but `.ignore/benchmark_results/machines.json` still lists it with `max_cpu_load_pct` 15 and the note that the CPU name is unverified.
9. `.ignore/todo/queue.md` header line 14 "Last update" says ten chapters are being checked; that status should be updated when the reviews are merged.

## Summary of counts

- Statements checked: about 330.
- Corrections: about 45 edits across 38 rows or paragraphs (the table above lists them). About 12 are factual errors (the battery claim, the wrong line numbers, the six-hour limit, the stale index entry, the wrong function name, the `ps` source, the commit and push rule, the graduation checks, the breakdown status, the todo line count, the Intel row, and the "wiring faults" wording).
- Unverifiable: about 12 (listed above).
- Mermaid blocks: 5 checked, 0 broken, 0 fixed.
