# Chapter 05 review: what passes and what fails (2026-11-19)

Chapter: `doc/workflow/chapters/05_what_passes_and_what_fails.md` (1028 lines before review, CRLF line endings kept).
Only this chapter and this report were changed.

## Counts

- Statements checked: about 230 (paths, code lines, flags, exit codes, constants, rule numbers, owner item numbers,
  verdict numbers in section 7, failure audit flags, C1 to C7 conditions, Mermaid blocks).
- Corrected: 31 edits (table below), with one structural fix (CRLF restored after a first write changed endings).
- Not verified: listed at the end.

## Corrections

Line numbers are those of the chapter before this review.

| Line | Old text (short) | New text (short) | Evidence |
|---|---|---|---|
| 96-97 | Clean PASS node: "graduate_idea.py at once"; clean test without sibling rule | "graduate at once (graduate_if_clean.py --apply)"; sibling winner allowed | `tools/runq/graduate_if_clean.py` header; PLAYGROUND_RULES section 17 |
| 121 | Source list: sections 11, 13, 14 | adds 16, 17 and `graduate_if_clean.py` | PLAYGROUND_RULES sections 16, 17 |
| 168 | 149 row: PROPOSED, `gate.declared` false, raise at run_flow.py line 618 | DECLARED, `gate.declared` true; summary decides when true; raise at lines 692-693 | `playground/149_.../configs/gpu_resident_visibility.json` lines 6-10; `run_flow.py` lines 620, 692-693 |
| 169 | "No code checks the text" (131) | No flow reads it; graduation check reads only a `gate` object or `gate_status` | `tools/runq/graduate_if_clean.py` `gate_declared` lines 114-132 |
| 200 | Step 3 time: no limit | Adds 3 h estimate limit, 150 % stop, resume-only re-run re-times nothing | PLAYGROUND_RULES sections 16 and 17 |
| 265 | Graduation refuses only BROKEN | Refuses a non-PASS verdict and BROKEN without override | `tools/docs/graduate_idea.py` lines 84-91 |
| 332 | Headroom floor for failure audit: 3.0 % | 2.0 % (`NO_HEADROOM_PCT`, line 48) | `tools/runq/failure_audit.py` line 48, 137 |
| 333 | Hole budget source "owner item 109" | owner_decisions.md line 866 (item 109 does not carry it) | grep of `.ignore/owner_decisions.md` ("0.1 %") |
| 383 | Check 19 examples "2, 4 and 8" | "1, 2, 7 and 8" (example 4 is INCOMPLETE, C5 N/A) | `check_verdict_is_legitimate` lines 326-410; verdict files of 145, 124, 125, 109 |
| 410 | Laptop row, no mention of the out-of-use Intel row | Intel 155U row out of use; GitHub Desktop and OneDrive note | brief; `.ignore/benchmark_results/machines.json` line 20; PLAYGROUND_RULES section 17 |
| 457 | low_headroom flag below 3.0 | below 2.0 (`NO_HEADROOM_PCT`, line 48) | `tools/runq/failure_audit.py` lines 48, 137 |
| 606 | (insert) | Sibling winner rule, measurement idea rule, standard gate, tuning rule | PLAYGROUND_RULES sections 16, 17 |
| 665-666 | "The low_headroom flag uses 3.0 %" | "The failure audit's no_headroom flag uses 2.0 %" | `failure_audit.py` line 48 |
| 668 | "Below 3.0 % it flags no_headroom" | "Below 2.0 %" | same |
| 674 | Clean PASS: "Main session graduates at once with graduate_idea.py" | queue check via graduate_if_clean.py; for new ideas with declared or standard gate (section 16) | `lanes.py` `graduate_check` lines 942-966; PLAYGROUND_RULES section 16 |
| 684 | (insert) | Frozen-not-graduated (23, 24, 98, 100, 108); winners of 2026-11-19 list; idea 165 waits | PLAYGROUND_RULES section 17 |
| 697 | R4 "Flows 149 and 158: gate.declared flag" | "read gate.declared (both true now)" | config of 149 and 158 (`declared` true) |
| 711 | R18 enforced by "graduate_idea.py checks only the verdict word and integrity" | enforced in part by graduate_if_clean.py; cost reading manual | `graduate_if_clean.py` checks 1-6 |
| 712 | R19 "Not automated: lanes.py does not graduate" | lanes.graduate_check runs the check; applies only with `--auto-graduate` | `lanes.py` lines 942-966, 1062-1063 |
| 720 | R27: stall timeout at lanes.py line 285 | line 299 | `tools/runq/lanes.py` line 299 |
| 796 | Example 2 total "about 16080 s" | "about 16070 s" (9929.7 s is 61.8 %) | `playground/_output/124.../full/failure_audit.md` line 14 |
| 899 | Checklist 2: ideas 149, 158 not declared | config not declared, or text PROPOSED (idea 131) | 149 and 158 configs; 131 `declared` text |
| 916 | Checklist 18: graduate_idea.py only | check with graduate_if_clean.py, then graduate | section above |
| 921 | Checklist 23 | adds: no edit of code, config or tool between run and owner decision | PLAYGROUND_RULES section 17 |
| 943 | Section 9 row "Auto audit flag taken as truth" citing item 117 for seeds_identical false alarms | First guess taken as decision; failure_audit.py never decides (owner item 76) | item 117 has no such statement (grep); `failure_audit.py` line 8 |
| 969 | Section 10: "the gate is PROPOSED ... set declared" | "the gate is not declared in configs (gate.declared)", summary stage | `run_flow.py` lines 692-693 |
| 1008 | O8 "no code; flags headroom below 3.0" | no pre-run code; failure audit applies 2.0 % after a run | `failure_audit.py` line 48; `family_root.py` line 46 |
| 1012 | O12 failure_audit.py line 177 | line 199 | `tools/runq/failure_audit.py` line 199 |
| 1013 | O13 "auto graduation is not code" | graduate_if_clean.py exists and is wired; its `arms` check reads an `unearned` field no flow writes, so no PASS is clean today | `graduate_if_clean.py` `check_arms` lines 105-111; `lanes.py` 942-966 |

Also 149 Step 1 row: "PROPOSED" text removed; 131 row kept (still PROPOSED text, owner confirms by hand).

## Mermaid blocks

Four blocks checked: 2.1 (inside one run), 2.2 (after the verdict), 2.3 (outcome routing), 2.4 (gate anatomy).
All labels are quoted; no unbalanced brackets, no missing arrows. Two labels changed (2.3 nodes C and D) to match the
new rules. Not rendered by a Mermaid engine; checked by reading.

## Could NOT verify (and why)

- C1, C2, C3, C4, C7 results on the examples: not run (only C5 and C6 read in code; section 11 already says so).
- Tests named in section 6 and the tests lint folder: not run (the brief allows only --help and small checks).
- Example 1 numbers: hardware load 0 % to 2.3 % and "0 to 1.3 holes per view, 1372 to 6889 groups": not read in files.
- Example 1 "17.9 / 15.5 / 28.6 % faster than whole mesh": matches owner item 91 and 104 (checked), but not the verdict.
- Example 2: "floored views 6.2 % / 21.9 % / 78.2 %", "load samples #69", "learned over constant map 0.6219": not checked.
- Section 4.7 "2026-10-09 review" cited in rule9_patterns docstring: not read.
- Idea 140 "C5 OK" with 108 predictions: predictions count checked (108); model_sha256 per prediction not checked.
- Idea 122 and 145 run times (5540 s, 10990 s) are in `hardware_run.md`, not `failure_audit.md` as the chapter says; values not re-added.
- Owner item 109 cited for the 0.1 % hole budget: wrong item; the figure is at line 866 (corrected).
- The "owner order 2026-11-15" for the breakdown standard (chapter 2.2): `breakdown.py` docstring says so; owner item 87 is dated 2026-11-17. Left as is.

## Findings outside the chapter (not changed)

1. `tools/runq/graduate_if_clean.py` `check_arms` requires a verdict field `unearned`. No flow writes it (the tool's own text says so), so every full PASS reads "cannot tell" and is NOT CLEAN. `lanes.py --auto-graduate` therefore never graduates. The UNEARNED mark lives only in `detail` text (idea 125, 122, 109 flows). Owner decision needed, or a shared helper.
2. PLAYGROUND_RULES section 11 says a clean PASS graduates at once, with no gate condition. Section 16 adds "gate declared by the owner or the standard gate". The rules file should say one thing. Item 122(i) is worded "a new idea".
3. `graduate_idea.py` also refuses a non-PASS verdict (line 88-89); the rules do not say so.
4. `failure_audit.py` docstring and the chapter's older text both used 3.0 %; code is 2.0 (`NO_HEADROOM_PCT`). Check the rules section 14 wording and the flag text against each other.

## Recap for the caller

Checked about 230 statements; 31 corrections; about 20 statements unverified (listed above).
