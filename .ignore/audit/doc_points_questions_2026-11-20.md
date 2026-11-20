# Docs-sweep follow-ups: what is still open (2026-11-20)

Read-only check of the todo entry `docs-sweep-followups` (`.ignore/todo/todo.md` line 187, sub-items at lines 188-195). Every point was checked against the files it names today. Nothing was changed.

Sources for the settled points: `.ignore/owner_decisions.md` round 25 (items 16, 22-31, starting at line 585), item 139 (line 1161, topic 9: "apply the safe fixes"), item 159 (line 1201). The 2026-11-19 topic 9 edits are in `.ignore/audit/topic9_doc_fixes_2026-11-19.md`.

## 1. Status of every point (18 points)

| # | Point | Status | Evidence |
|---|---|---|---|
| 1a | Worktree rule: `AGENTS.md` vs `parallel_prompt.md` rule 1 | Already fixed | `.agents/AGENTS.md:295` and `.agents/parallel_prompt.md:323` both say one shared tree; a worktree only when the owner asks. Owner item 22. |
| 1b | Reservation tag `[task occupied by ...]` | Already fixed | No `[task occupied by` tag in `.agents/*`. `execute_prompt.md:59-61`, `loop_prompt.md:34-37`, `parallel_prompt.md:164-170` and `audit_prompt.md:70` all use `[currently being worked on , avoid edits ]`. Owner item 23. |
| 1c | `bugfix_prompt.md` says commit a test but bans commits | Already fixed | `.agents/bugfix_prompt.md:60`: "leave it uncommitted. Commits are the owner's." Owner item 24. |
| 1d | Audit files in `audits/` or `.ignore/audit/` | Already fixed | `.agents/audit_prompt.md:25, 36` and `.agents/skills/swe-auditor/SKILL.md:72` both say `.ignore/audit/`. Owner item 24. |
| 1e | Write-access lists of `plan_prompt.md` and `audit_prompt.md` differ | **Still true** | `plan_prompt.md:17-22` allows plan files and todo files only. `audit_prompt.md:21-25` also allows audit files and `.ignore/implementation/secondary_benefits_findings.md`. No owner answer. See Question 1. |
| 2a | Idea 14 `run_flow.py:35`: "clamped [8,128] by the tool" | **Still true** (wrong number) | The tool clamps to [16,128]: `src/tools/StructSelectMain.cpp:135` (`std::clamp(u, 16, 128)`), and its usage text at line 81 says the same. See Wording fix W1. |
| 2b | Idea 17 `run_flow.py:6` gate text | No longer applies | The text matches the code: `REQUIRED_ETA = 0.20` and `MAX_COST_RATIO = 1.05` at `run_flow.py:36-37`. |
| 2c | Idea 11 `run_all.bat:4-9` history note | No longer applies | The note is accurate history: idea 11's own `run_all.bat` uses the flat form, and the older ideas it names did use the nested one. No change needed. |
| 2d | Idea 78 `configs/wider.json:2`: "an empty pin is not recorded yet" | **Still true** (stale state) | The four pins are all filled (`pins` has four sha256 values). See Wording fix W2. |
| 3 | Ideas 32 and 36 report identical numbers | Settled by the owner | Item 25 (round 25) asked for an independence check. The check found the same numbers by design (shared baseline, and `calibrate_hit.py` is INFEASIBLE in both; topic 9 audit section 3). Item 159(i): "Leave both closed." |
| 4 | Benchmark copy folders named in READMEs are missing (ideas 15, 18, 32, 34, 35, 37) | Already fixed | Names removed by the 2026-11-19 topic 9 edits. The old folder names no longer appear in the READMEs of 15 or 18. Owner item 26. |
| 5 | `01_axis_split_model1/reports/verdict.json` | Already fixed | The file no longer exists (todo line 192). |
| 6 | Idea 13 gate "still provisional" | Settled by the owner, wording still stale | Owner item 16: agent-proposed gates "are accepted as run and recorded as such." The text still says otherwise: `playground/13.../README.md:57` "No stage evaluates it yet", `:89` "Nothing evaluates it yet", and `doc/ideas/catalog.json:512` (shown on the card at README line 28) "No gate is declared, because no flow exists." The flow exists and ran in full on 2026-11-05 (README line 41, FAIL). See W3 and W4. |
| 7 | Idea 40 README asks whether it should run | Already fixed | `playground/40_per_view_selection_with_knn_fallback/README.md:70` now says the flow has run in full (FAIL 0/6). No "Pre-check: None" text remains in `doc/ideas/catalog.json`. |
| 8 | `.ignore/open_questions.md` section C items 1-6 have no owner answer | Partly settled; **C6 still true** | C1 (mouse feel) settled by item 29. C2 (four early-ticked entries) settled by item 30. C3 (missing backlog entries) settled by item 31. C4 (old build trees) no longer applies: none of the named trees exist; only `build` and `build-variants` remain. C5 (4 tracked `.dsh/sessions` files) no longer applies: `.dsh/sessions` is gone. C6 (dispatch script, `.ignore/agent_patches/dispatch.ps1`) still exists and is still open. See Question 2. The file does not say any of this (W5). |
| 9 | `open_questions.md` P2, P3, P6-P9 have no owner answer | P2 already fixed; **P3, P6-P9 still true** | P2 is done: todo `gpu-timer-queries-demo` (line 4334) is DONE 2026-10-11. P3 (frame time stuck at ~18 ms) can only be measured on the Intel iGPU machine, which the brief rules out. P6-P9 have no work and no answer. Item 25 (round 25) said these need research, not a choice. See Question 2. |
| 10 | `nosp_model1_general.onnx` default name in `tools/training/quantize_onnx.py` | Already fixed | No hit for `nosp_model1_general` in `tools/`, `.agents/`, `doc/` or `src/` outside old plan notes. Owner item 26 and the ONNX-names item at `owner_decisions.md:78`. |
| 11 | `nosp_view_param_predictor.onnx` missing from `.agents/dependencies.md` | Already fixed | Row present at `.agents/dependencies.md:53`. |

Summary: 18 points. 6 still true (1e, 2a, 2d, 6, 8, 9). 12 already fixed, settled by the owner, or no longer applying.

## 2. Questions for the owner

Only two decisions remain. Both are short.

**Question 1: Who may write the side-benefit file?** (label: `Write rights`)
The planning prompt may write only plan files and todo files. The audit prompt may also write the side-benefit file.

- **Keep each role's list (Recommended).** Planner: plan and todo files. Auditor: audit files, todo and side-benefit file. Edit: none. The roles already match their jobs.
- **Let the planner write side-benefit rows too.** Edit `.agents/plan_prompt.md`, lines 17-22: add a fourth allowed path, `c:\Users\Gica\Github_Clones\NOSP-\.ignore\implementation\secondary_benefits_findings.md`.
- **Same list for both prompts.** Edit `.agents/plan_prompt.md` lines 17-22 and `.agents/audit_prompt.md` lines 21-25 so both allow the same four paths.

Rule check: write access is a rule the owner sets, so the main session needs this answer before it edits either prompt. If no answer: keep each role's list as it is (option 1).

**Question 2: Close the old demo questions and the dispatch script question, or research them?** (label: `Close old Qs`)
P3 needs the Intel machine, which is ruled out. P6-P9 are demo-window and tool issues with no open work. C6 is the dispatch script, which still exists.

- **Close all of them (Recommended).** Edit `.ignore/open_questions.md`: mark P3, P6, P7, P8, P9 and C6 "CLOSED by owner 2026-11-20". No code change.
- **Research P6-P9 later, park P3 and C6.** Edit: none now. The main session writes short read-only notes later.
- **Keep all open.** Edit: none.

Rule check: closing or keeping an open question is the owner's call, so the answer is needed. Editing the question file is wording only once he answers.

## 3. Would be closed without a decision

Question 1 (no answer): keep each role's list as it is. Nothing changes.
Question 2 (no answer): close P3, P6-P9 and C6 as the first option says.

## 4. Wording fixes (no decision needed)

These fix stale text. Apply them without asking. Each one changes only words. W1 and W2 are inside flow or config files: the comment is the only change, but check the integrity result after the edit. I found no recorded hash of these files in the idea outputs.

**W1. Idea 14 ray clamp.** File: `playground/14_per_view_structure_selection/scripts/run_flow.py`, line 35.
- Old: `(clamped [8,128] by the tool).`
- New: `(clamped [16,128] by the tool).`

**W2. Idea 78 pins.** File: `playground/78_root_bvh_wider_meshes/configs/wider.json`, line 2 (the `_comment` value).
- Old: `an empty pin is not recorded yet and the flow ends INCOMPLETE until the orchestrator fills it.`
- New: `all four pins are filled (checked 2026-11-20); an empty pin would end the flow INCOMPLETE.`

**W3. Idea 13 card note.** File: `doc/ideas/catalog.json`, line 512 (`gate_note`). The card in the README (line 28) is generated from it. After the edit, run `tools/docs/build_ideas_docs.py`.
- Old: `No gate is declared, because no flow exists. The plan describes a future Gate D, a depth audit before training. Under rule 4 it must be declared before the first full run.`
- New: `The gate was proposed by an agent and accepted as run by the owner (round 25, 2026-11-10). The flow exists and has run in full (2026-11-05, FAIL).`

**W4. Idea 13 README body.** File: `playground/13_partitioner_gradient_algorithm_depth/README.md`.
- Line 57. Old: `No stage evaluates it yet.` New: `The gate_d_depth_audit stage evaluates it (full run 2026-11-05: FAIL, exit 4).`
- Line 89. Old: `Nothing evaluates it yet.` New: `The depth audit stage evaluates every combination (full run 2026-11-05: FAIL).`

**W5. Open questions status.** File: `.ignore/open_questions.md`, section C (lines 234-246).
- Add after the heading line 234: `Status 2026-11-20: items 1-3 answered by owner_decisions items 29-31; items 4-5 no longer apply (the named build folders and .dsh/sessions are gone); item 6 is Question 2.`
- Add to P2's heading (line 18): `ANSWERED: todo gpu-timer-queries-demo, DONE 2026-10-11.`

## 5. Not asked (for the owner's information only)

The topic 9 audit notes that ideas 32 and 36 both show zero accepted hits. The calibration target (0.97, confidence 0.95) may be too strict for those inputs. That is a method question, not part of this entry. The owner has already closed both ideas (item 159(i)), so it is not raised as a question.
