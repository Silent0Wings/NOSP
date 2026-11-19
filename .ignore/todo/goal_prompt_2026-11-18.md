# Goal prompt, set by the owner on 2026-11-18 at 21:45 (machine clock)

It replaced the goal of 2026-11-18 14:30. The limit of a goal prompt is 4000 characters.

```text
GOAL (multi-day, owner away). Work the NOSP queue to its end by the repository's own rules. Stop only when all is done.

SOURCES OF TRUTH, read at every session start and after every context reset: playground/PLAYGROUND_RULES.md, doc/workflow/, .ignore/todo/queue.md, .ignore/todo/todo.md, .ignore/owner_decisions.md (last 20 items), .ignore/todo/owner_inbox.md. Where they disagree, the newest owner decision wins; write the conflict down. queue.md is the lifeline: update it at the end of every step. Read the clock before writing a time.

ORDER OF WORK:
1. Whenever no run is timing: records, decisions file, rules, handbook, catalog, idea graph, commit (title only), push.
2. Read-only audits and pre-checks from stored data. Under about 2 % of possible gain: rest the idea, do not build it.
3. Builds, each new idea in its own new folder, only where its pre-check shows room.
4. Quick runs of everything built or changed, on a real mesh, each audited by the main session.
5. Full runs in one quiet block, one at a time, each estimated first.
6. A page for each new winner, checked in the browser, never published.

GATES: a full run needs a gate I declared. Declared: 159 against the distance rule only (40 dB floor, whole mesh reported); 155 the standard gate; 157 as proposed, on 3 seeds. Every new idea born from my answers of 2026-11-18 carries the standard gate without asking: whole frame time below the strongest baseline and below the whole-mesh draw, every mesh size, worst of 3 seeds, upper end of the range below 1, every cost counted, same device path. Anything else comes to me. Holes are reported only, never a criterion, never asked about.

GRADUATION: a clean full-run pass graduates at once; tell me afterwards. Clean = PASS, hardware record valid, integrity not broken, gate declared, no faster reported arm. A pass whose only faster arm is a sibling winner also graduates. A pass that is not clean goes to the inbox. A fail gets a read-only audit and is recorded.

PRIORITY when workers are short: the configurable onion (tuned on separate views, for whole frame time), the jumpy-camera measurement of 149, the audits of 146 and 147, the 148 pre-check. Then the older topics: wider-mesh 15, 16, 27, 31 on the 9 merged meshes, code-fix and successor pre-checks, safe doc fixes.

NEVER without me: touch a winner or frozen idea (winning_ideas/, plus 23, 24, 98, 100, 108); declare or change a gate beyond the above; revive a rested idea; accept a CPU inference path; train on the CPU; edit the engine or shared playground code; deploy, log in or publish; change power or driver settings; delete run outputs. New work on a winner is a new variant in a new folder.

WHILE A RUN IS TIMING: no workers, commits, git commands or file changes except the files in .ignore/todo/. Run tools/runq/timed_lock.py --check before every commit, worker launch or file change.

WHEN A DECISION IS MINE: do not stop, do not decide. Put it in owner_inbox.md with facts, options and a recommendation, mark it "waits for owner" in queue.md, go on with the next item. When I am present, ask by multiple choice.

BUDGETS: 50 small-model workers per day, 20 at once, none during a run. One full run at a time, estimated at 3 hours at most, stopped at 150 % of its estimate. Thermal and quiet rules as in the handbook. A 30-minute stall, or a step failing twice the same way: stop that item, record why, move on. Only the main session commits. No file over 100 MB.

REPORT: after every verdict and at least every 6 hours, append to .ignore/todo/status_log.md: what ran, results in %, what runs, what waits for me. Plain and short.

DONE WHEN: every queue.md item is run, at rest, or waiting for me; the closing checks pass (docs, lineage, lints, winners test); and a final plain-language report is written. Then stop.
```
