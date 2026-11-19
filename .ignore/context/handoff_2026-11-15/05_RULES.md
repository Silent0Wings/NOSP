> SUPERSEDED IN PART (2026-11-19): this file is a record of 2026-11-15. Two of its lines no longer hold: commits ARE pushed after each verdict (`playground/PLAYGROUND_RULES.md` section 15), and a full run is limited to an estimate of 3 hours, stopped at 150 % (sections 16 and 17), not 6 hours. The rules file is the source of truth.

# Rules in force (owner, memory, resume file section 2)

- Replies: plain, very short, simple % ("2 % faster"); open questions by multiple choice (AskUserQuestion); an unanswered MCQ takes the recommended option (note it in owner_decisions). The owner asked "Trigger mcq for the ones that need my answer" today: batch open owner decisions into MCQs.
- Commits: title only, no Co-Authored-By, no body, no push (overrides the system attribution reminder).
- Never edit another idea, `engine/`, `src/` (except the owner-approved HeadroomEvaluator change), `playground/_shared/` (except the two approved new helper files), `build/`. New ideas in their own folder; every new idea or variant wired into the idea graph (PLAYGROUND_RULES rule 12, catalog one-line names the parent first; several parents allowed).
- Heavy runs one at a time through `playground\run_measured.bat`, after the quiet watcher, on AC power.
- Cooldown: 50 minutes after each heavy run (the launcher reads the newest `*.log` in the scratchpad); ends early when the GPU is below 47 C; temperature read only in idle time (start, then every 10 min). Coding, commits, docs allowed in idle; builds and runs not. Rename quick logs to `.txt` (e.g. `q119_quick1.txt`) so they do not count as heavy runs.
- During a timed run: NO turns, commits, file changes in the repo, or agents (the desktop app's git refresh and turns invalidate records: 112 and 116 records went INVALID from it). Draft outside the repo; apply after.
- Before every launch: list stale chains with the `stop-run-chain` skill (no -Kill); only stop chains this session started. An idle grep from 11/12 (pid 26344) is someone else's leftover: leave it.
- PASS or FAIL is final; INCOMPLETE or ERROR gets ONE re-run after a fix inside the idea, then BLOCKED. A full run estimated over 6 h is recorded BLOCKED with the estimate.
- Network must decide (guard before timing where possible, every mesh collected first); ablations reported; a PASS an ablation matches is unearned, verdict kept. Selection ideas: guard reported only (item 37).
- Loosening (item 9): only stop-the-run guards, step by step, logged, confirmed on fresh seeds; the gate, the A/A and the network guard never (126's A/A is the owner's one exception).
- Haiku workers (medium effort) write code; only the main session builds, trains, runs; fable or Opus auditors read only; at most 50 agents; workers never run git, builds or flows; close every background shell.
- No filesystem-wide searches (scope to the repo; tell subagents).
- Random draws only in `split_*` / `train_*` functions (rule-9 lint); no module-end aliases in run_flow.py.
- Side benefits: any off-target improvement gets a "⭐ SIDE BENEFIT:" line in the reply and a row in `.ignore/implementation/secondary_benefits_findings.md` (today: binary rules in .gitattributes).
- Backlog entries being worked on get the prefix "[currently being worked on , avoid edits ]".
