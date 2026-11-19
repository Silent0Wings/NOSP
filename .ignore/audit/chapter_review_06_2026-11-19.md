# Chapter 6 review: tests and guards (2026-11-19)

Chapter: `doc/workflow/chapters/06_tests_and_guards.md` (was 1285 lines, now 1299; CRLF kept).
Line numbers in the table are the ones of the chapter before this review.

## Scope and method

- About 280 checkable statements: file paths, function names and line numbers, CLI flags, exit codes, message strings, test counts, baseline row counts, CTest registrations, owner item numbers, rule section references, config values, and the worked examples.
- Checked against: `tools/runq/lanes.py`, `tools/runq/graduate_if_clean.py`, `tools/runq/timed_lock.py`, `tools/runq/failure_audit.py`, `.ignore/context/tools/pin_config.py`, `playground/_shared/integrity.py`, `rule9_patterns.py`, `early_guards.py`, `gpu_train.py`, `import_scan.py`, `pipeline.py`, the 149 flow (`run_flow.py`, `cpu_network_rule.py`, `configs/gpu_resident_visibility.json`, `run_all.bat`), `tests/lint/*` (def-test counts, baselines, allowlists), `CMakeLists.txt` (lint registrations), `playground/PLAYGROUND_RULES.md`, `.ignore/owner_decisions.md`, `.ignore/todo/queue.md`, `.agents/parallel_prompt.md`, `.agents/AGENTS.md`.
- No flow, build, test run, timed run or git write was done. The `--help` output was read from the argparse code, not run.

## Corrections

| # | Chapter line (old) | Old text (short) | New text (short) | Evidence |
|---|---|---|---|---|
| 1 | 150 (3.2 step 9) | "queue.md section 1; PLAYGROUND_RULES section 14" | "PLAYGROUND_RULES section 14, Quick runs first" | queue.md section 1 is the status list; rule text is PLAYGROUND_RULES.md section 14 |
| 2 | 165 (3.3 step 6) | no graduation step | added `graduate_if_clean.py <idea>` after the audit pause | lanes.py `run()` calls `record`, `audit_gate`, `graduate_check` (lines 1000-1005); `graduate_check` at lines 942-968 |
| 3 | 185 (3.5 step 15) | only `graduate_idea.py` | clean-PASS check `tools/runq/graduate_if_clean.py` (writes nothing; `--apply` graduates) plus the graduation command | `tools/runq/graduate_if_clean.py` docstring lines 1-15 |
| 4 | 196 (3.6) | 21 steps | new step 22: `timed_lock.py --check` before a commit | `tools/runq/timed_lock.py` docstring; exit 0 free, exit 3 live |
| 5 | 211, 221, 231, 241, 251, 261, 281, 291, 301, 311 (Q1-Q11 Path lines) | lanes.py line numbers 368, 799, 781, 379, 72, 74, 92, 65, 239, 584, 317, 61, 203, 190, 318, 70, 194, 647, 702, 718, 425, 62, 750, 734 | 416, 848, 830, 427, 86, 88, 106, 79, 253, 633, 327, 72, 217, 204, 327 onward, 84, 208, 696, 751, 767, 473, 73, 799, 783 | `grep -n` of `def`s and constants in lanes.py (all were offset by 14 to 114 lines) |
| 6 | 242 (Q4 Protects) | "PLAYGROUND_RULES section 3 and 10" | "section 10 (every executable a flow runs is a verdict input)" | section 3 is the verdict.json rule; binaries are in section 10 |
| 7 | 329 (4.2 Known issues) | `REPO` is a hard-coded absolute path | `REPO` from `Path(__file__).resolve().parents[3]` (line 13) | pin_config.py line 13 (also the O-3 entry, see row 22) |
| 8 | 455-458 (4.3.12) | run_flow.py lines 227, 251, 286, 642 | 229, 253, 292, 717 | `grep -n` in run_flow.py |
| 9 | 467 (4.3.13) | run_flow.py line 168 | line 170 | run_flow.py line 170 |
| 10 | 473 (4.3.14 heading) | lines 346-388 | from line 371 | `def estimate_stage` at line 371 |
| 11 | 489 (4.4) | "Not registered in CTest" | registered as `no_cpu_network_work_lint`, line 2616 | CMakeLists.txt 2616 |
| 12 | 509 (4.5 intro) | CMake block to line 2608 | about line 2630 | CMakeLists.txt endif lines 2629-2630 |
| 13 | 514-540 (4.5 table) | `integrity_relink_flagged` line 2433; `datagen_smoke_guard` line 2894; root allowlist 26 rows; placeholder 8 rows; ONNX 3 rows; "ideas 02-07 trusted" | 2431; 2916; 24 rows; 6 rows; 2 rows; "allowed one known old reason (KNOWN_OLD_RECORDS)" | CMakeLists.txt 2431, 2916; `grep -c` of allowlists (24, 6, 2); test_playground_integrity.py lines 56-68 |
| 14 | after 540 (4.5 table) | (no rows) | four rows added: `failure_breakdown_helpers_lint` (2606), `queue_todo_ids_lint` (2611), `no_cpu_network_work_lint` (2616), `idea_lineage_lint` (2622) | CMakeLists.txt 2606-2622, all under `LABELS lint` |
| 15 | 587, 592 (4.5.6) | I1 "no idea 02 to 07 ... BROKEN" with no allowance | the one old reason allowed for six folders (`KNOWN_OLD_RECORDS`, owner item 139) | test_playground_integrity.py lines 56-78 |
| 16 | 643-673 (4.6 heading and 4.6.1-4.6.4) | "not in CTest" | registered, with lines | CMakeLists.txt 2606-2622 |
| 17 | 720-728 (4.9) | runq counts lanes 39, record 13, failure audit 6; 149 test 26; bench "two not identified" | 52, 21, 7; added breakdown 14, graduate 22, timed lock 15; 149 test 34; the two are `__pycache__` and `data` | `def test_` counts per file |
| 18 | 735-749 (4.10) | gate PROPOSED, not declared, INCOMPLETE until declared | DECLARED 2026-11-18 (owner, multiple choice), selection best, variants v1-v4 | configs/gpu_resident_visibility.json `gate` |
| 19 | 741 (4.10) | tool_sha256 `24de3756...` | `97aff228...` (value in the config) | configs/gpu_resident_visibility.json |
| 20 | 740 (4.10) | quick_views 6 | 0 | configs/gpu_resident_visibility.json |
| 21 | 745, 750 (4.10) | `_pin_check` line 103-111; pinned_sha256 lines 625-626 | line 105; line 700 | `grep -n` in run_flow.py |
| 22 | 762-774 (4.12) | no card for `graduate_if_clean.py`; "a graduation needs the owner's yes"; compare_all.bat "named in rule 6" | new card G0; clean PASS graduates at once (rule 11, item 122 (i)); compare_all.bat is named in the rules but the file is missing | PLAYGROUND_RULES.md section 11; lanes.py `graduate_check`; `ls playground/_shared/compare_all.bat` (missing) |
| 23 | 817, 825, 830, 821 (section 5) | rule 12 and 25 "by hand"; rule 16 cites "queue.md section 1" | CTest `idea_lineage_lint` and `queue_todo_ids_lint`; source trimmed | CMakeLists.txt 2611, 2622 |
| 24 | 880 (6.3) | a PASS with a faster sibling "reported to the owner first" | sibling that is itself a winner graduates at once (item 138, idea 160) | owner_decisions.md item 138 (a) |
| 25 | 890 (6.4) | lanes.py comment lines 247-249 | lines 261-263 | lanes.py pin_problems comment |
| 26 | 894 (6.4) | "OD 54 (close), OD 323 (forced rebuild)"; "No current failure recorded" | `KNOWN_OLD_RECORDS` (owner item 139); OD 323 does not exist (file ends at item 155); OD 54 is about idea 135 | owner_decisions.md item 54 and item list; test_playground_integrity.py lines 56-68 |
| 27 | after 892 (6.4) | (no row) | row: hardware record INVALID from sync apps (OneDrive, GitHub Desktop) | queue.md section 1 notes (idea 163 record INVALID, OneDrive sync at run end) |
| 28 | 903 (Example 1) | queue.md line 43 | line 144 (the quoted line is exact) | queue.md line 144 |
| 29 | 913 (Example 2) | lanes.log lines 1515 to 1526 | 1515 to 1522 (the block shown is exact; 1523-1526 are four more guard lines) | tools/runq/state/lanes.log lines 1515-1526 |
| 30 | 1036 (O-3) | pin tool REPO hard-coded, machine specific | closed: REPO is relative to the file | pin_config.py line 13 |
| 31 | 1039 (O-4) | "Check which flows call it" | 9 of 160 flow run_flow.py files call `refuse_cpu_training_env` | `grep -l` over playground/*/scripts/run_flow.py |
| 32 | 1045 (O-10) | no current failure recorded | allowance `KNOWN_OLD_RECORDS` (2026-11-18); not re-run | test_playground_integrity.py lines 56-78 |
| 33 | 1046 (O-11) | unit-test folders and four lints not in CTest | most unit-test files are not in CTest; `tools/runq/tests` is not; the four lints are registered | CMakeLists.txt 2319-2681 (some tools/*/tests files), 2606-2622 |
| 34 | 1067-1143 (section 11 matrix rows 35, 44, 46, 51) | BC column H | X | CMakeLists.txt registrations |
| 35 | 1185, 1210 (section 14) | queue.md section 6 quote; "not in the queue.md list" | the actual closing-check wording; lint in CTest, integrity check by hand | queue.md section 6 (line 208) and CTest |
| 36 | 1214-1220 (section 15) | CMake lines 2289-2610 and 2894 | 2289-2630 and 2916 | CMakeLists.txt |
| 37 | 1256 (section 16) | 25 registered files; four rows "no" | all 29 registered; four rows "yes" | CTest registrations |
| 38 | 1258 (section 16) | runq counts 39, 13, 6 | 52, 21, 7 | `def test_` counts |
| 39 | 1280-1281 (review note 2026-11-18) | "FAILS today" | marked superseded on 2026-11-19 (O-10) | test_playground_integrity.py allowance |

Edits: 75 text replacements and 3 whole-line rewrites, plus the new rows and the G0 card. All checked with an exact-match count before writing.

## Counts that were right (no change)

- 111 `def test_` in `tests/lint/*.py`; 10 in the no-CPU lint; 37 in the breakdown helpers; 8 in winning ideas; 10 in ideas docs.
- Baseline rows: cpu_network 137, rule9 imported 9, todo_tick 13, todo_done_when 8, todo_mirror 1, audit_citation 27, queue_todo_ids 0.
- Integrity CHECKS and STATIC tuples, and the line numbers of integrity.py checks (80, 82, 130, 165, 207, 272, 326, 473, 500); `integrity.py` 606 lines.
- Rule 9 lint line 94 and 132 (WARNING_RULES excluded, so O-1 holds); rule9_patterns RULES 20, WARNING_RULES 24.
- lanes.py messages (REFUSED, queue line, BLOCKED, WARN, SUMMARY, PIN, CPU guard, OWNER OVERRIDE, AUDIT PAUSE), flags (--temp-limit 47, --cooldown-max-min 50, --stable-start 50 C and 0.1 C/min, quiet -Need 6 -Threshold 1.5 -LimitMinutes 15, 4 tries, OK_QUICK_EXITS 0,3,4).
- pin_config.py walk line 25, main line 69, 87 lines; output `PROBLEM` and `N pin keys, M changed, K problems`.
- failure_audit flags and causes; NO_HEADROOM_PCT 2.0; breakdown.json read first.
- The 149 values: max_network_stage_minutes 30; guard 0.01/0.99; roundtrip 8/0.001; aa limits; allow_battery false; min_free_gb 5; RTX 3080; seeds; 19 pins; precheck.
- gpu_train resolve_device (NOSP_ALLOW_CPU_TRAIN exact "1"); cpu_network_rule messages; run_flow line 717 and `refuse_cpu_training_env` in main.
- The 124 FAIL verdict head (exit 4).
- The exemption and CPU scanner pattern lists in test_no_cpu_network_work.py.
- Owner items 70, 71, 73, 74, 76, 80, 81, 82, 100, 103, 112, 113, 114, 116, 119-124 (content matches the cited topic).
- PLAYGROUND_RULES section 2 exit table, section 3 verdict keys, section 10 integrity table, section 11 and 12 texts, section 14 text.

## Mermaid blocks

Five blocks checked (sections 2.1 to 2.5). Every node label is quoted, every edge is valid, and no bracket or quote is unbalanced. None needed a fix; no block was changed.

## Could not verify

- Examples 4 and 5 (section 7) are reconstructed from code. No run was allowed, so they stay labelled as such.
- The pin tool walk reasons (`no rule`, `missing`, `ambiguous`): walk body lines 40-68 were not read in full.
- Exact assertion text of several lint files (test_winning_ideas, test_ideas_docs, test_gizmo_role_comments, test_one_quaternion, test_no_placeholders messages) was not compared line by line; only counts and the registrations were checked.
- The C2 layout rule and the C3 stub copies: function headers and messages checked, not the body logic.
- Idea 149 self-check output text (`self-check ok (<renderer>, GL <version>)`): not opened in the C++ source.
- `build_tool.bat` output folder `build-variants\xNN\`: not opened.
- Owner item 61 and item 129 claims in the cards: content not compared.
- O-8 (integrity self-test under load) and the test's current wall time: not re-run (about 4 minutes; no runs allowed).
- The 3-hour full-run estimate and the 150 % stop, the 50-worker daily budget, the "standard gate" rule and the Intel 155U note from the brief: these facts are not in the chapter, and the 3-hour and 150 % rule is not in `lanes.py` (only the quiet threshold 1.5 appears).
- The `size check of every staged file` in the brief: no tool found under tools/ or .ignore/scripts.
- Rules 15 to 17 wording beyond the cited lines.

## Findings outside the chapter (not changed)

1. `playground/_shared/compare_all.bat` does not exist. PLAYGROUND_RULES sections 6 and 10 name it.
2. Clean-PASS graduation: section 11 says a clean PASS graduates at once. The queue runs `graduate_if_clean.py` as a check only; graduation happens only with `--auto-graduate`. Decide whether the default should match section 11.
3. CPU refusal at flow entry: only 9 of 160 flow `run_flow.py` files call `refuse_cpu_training_env`. Rule 14 places the flow guard in ideas 149 and later; the set of later flows that lack it is not checked here.
4. CTest coverage: `tools/runq/tests` is not registered at all (131 `def test_` in its six files; queue.md section 6 says 140 run-queue tests, which may count subtests). Most other unit-test folders are not registered either (rules 12 and 14 cite lint files as if they ran in CI).
5. O-1 (decorative-training is a warning in the rule-9 lint and BROKEN in integrity C1) is still open for the owner.
6. Not found in the repository: the full-run 3-hour and 150 % stop rule, and the staged-file size check.
