# NOSP handoff, 2026-11-15 evening (session ee711c67), START HERE

**UPDATE 2026-11-16: read `11_STATE_AT_STOP.md` first (state at the stop, tomorrow's order); it supersedes the first actions below.**

Written right before a 12-hour usage pause, while idea 119's full run was timing (so these files sit OUTSIDE the repo, in `C:\Users\Gica\.claude\nosp_handoff_2026-11-15\`; copy them into `.ignore/context/handoff_2026-11-15/` once no run is timing, and commit).

## Read in this order

1. `01_START_HERE.md` (this file): what to do first, the goal prompt.
2. `02_VERDICTS.md`: every verdict recorded today, with numbers.
3. `03_QUEUE_NEXT.md`: the exact queue and the next steps.
4. `04_OWNER_DECISIONS.md`: owner answers today (items 35-48 of `.ignore/owner_decisions.md`).
5. `05_RULES.md`: rules in force.
6. `06_TOOLS_COMMANDS.md`: launcher, watcher, chain, pin script, exact commands.
7. `07_CHECKLIST_LESSONS.md`: the pre-build checklist with today's new bugs.
8. `08_NEW_IDEAS_127_134.md`: the new ideas, their state and gaps.
9. `09_SYSTEMIC_FINDINGS.md`: patterns across today's failures.
10. `10_OPEN_QUESTIONS.md`: what still needs the owner.

Repo-side handoff (committed, still valid): `.ignore/context/resume_2026-11-15.md`, `.ignore/context/goal_2026-11-15.md`, `.ignore/owner_decisions.md` (items 12-48), `doc/RESUME_CONTEXT.md`.

Backlog: the entry **current-work-2026-11-15** in `.ignore/todo/todo.md` (top of the open occlusion items) lists the current work as sub-tasks (cw-record-119, cw-run-120, cw-run-134, cw-reruns-on-134, cw-run-126-109, cw-build-127-133, cw-owner-mcq, cw-closing-checks), each linked to these files; every related backlog entry carries a "📎 handoff 2026-11-15" line. The repo copy of this folder is `.ignore/context/handoff_2026-11-15/` (committed).

## First actions on resume

1. DONE: idea 119 PASS, earned, recorded and committed (item 49). Old text: check idea 119's full run: `playground/_output/119_reflection_probe_choice/full/verdict.json` and `hardware_run.md`. It was started about 22:45 local on 2026-11-15 through `timed_gpu.sh f119` (log in the old scratchpad `f119.log`, which may be gone). If the verdict exists, record it (catalog gate_note, todo tick, RESUME_CONTEXT row, plan execution log, owner_decisions item 49, regenerate docs, commit). If no verdict exists, the run died with the session: re-run it (`--from` the last finished stage; see state.json).
2. Copy this folder into the repo (`.ignore/context/handoff_2026-11-15/`) and commit (title only).
3. Run `git log -3`, `git status -sb`; list stale chains with the stop-run-chain skill (no -Kill) before any launch.
4. Re-create the scratchpad tools: copy `tools/*` into the new session's scratchpad and fix the `SP=` path at the top of `timed_gpu.sh` and the `S=`/`SP` path in `watch_c.sh` and `chain_quick.bat` to the new scratchpad.
5. Continue the queue in `03_QUEUE_NEXT.md` (120 done: FAIL 1/3; next: idea 134).

## The goal prompt (still the active goal; paste after /goal if it was cleared)

The goal text is in `.ignore/context/goal_2026-11-15.md` (section "Prompt"). It is unchanged; today's progress through it: step 1 done (112), step 2 done for 113-118, 119 running, 120 and 123-126 left; step 3: all of 127-133 coded, audited, fixed, gates declared, none built or run; extra: idea 134 (100b) coded at the owner's request.

## Momentum summary (one paragraph)

Today recorded 112 FAIL, 113 BLOCKED, 114 BLOCKED, 115 BLOCKED, 116 FAIL, 117 BLOCKED, 118 BLOCKED; 119 PASS, earned (10-14 % lower image error than the best constant probe, same GPU time). Three blocks come from one cause: idea 100's seed-1337 network is constant on T100k_1 (blocks 114, 115 via 103, 121, 122, and would block 123, 124, 125); idea 134 (idea 100 + retrain-a-degenerate-seed rule) is coded to fix it and should be built and run right after 120, then 114, 103 -> 115, 121, 122 re-run on it and 125 runs on it. Seven new ideas (127-133) and 134 are coded, audited by fable, fixed, gates declared by the owner, waiting to be built (their C++ tools never compiled).
