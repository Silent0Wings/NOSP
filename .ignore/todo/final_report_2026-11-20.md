# Final report of the multi-day goal (closing version, 2026-11-20 05:24 by the machine's clock)

## In one paragraph

The queue is at its end by the goal's own rule: every item is run, at rest, or waiting for the owner. There are 23 winners;
the newest come from the owner's real-scene test: visibility caches (171), stored tables (168), shadow tables under one sun
(169) and bins in one GPU pass (174, a conditional win: it pays only in large scenes). One earlier pass (167) was thrown
out as invalid because of a tool fault, and two rules were added because of it. The closing checks pass: docs, idea graph,
todo drift check, 290 run-queue tests, the winners test and all 111 lints. Nothing is running and everything is pushed.

## Waiting for the owner (nothing else is open)

1. DONE after the close, on his word "Yes, run 175": idea 175 PASS 2/2, clean, GRADUATED (24 winners; caches + sun table 30 %
   faster than the plain pipeline), its page built; the fixed tests built and passing from any folder; the full suite 393 of 395
   (two older failures, in the inbox).
2. The report exporter's one-command goal (no preference given yet).
3. Two more lines of the project report that repeat the 82 % onion claim (the three he approved are corrected).
4. The snapshot review sitting and the RenderDoc checklist.

## Where to resume

The queue file's block 'RESUME 2026-11-20' and the todo entry `resume-2026-11-20`; the decisions file items 205 to 216.

The detail of the work follows.

---
# Final report, 2026-11-20 (written 03:00 by the machine's clock)

Plain summary of the work since the report of 2026-11-19 (morning). Earlier work: `final_report_2026-11-19.md`.
Every figure below is recorded in `.ignore/owner_decisions.md` (items 168 to 208) and in the run folders.

## Where things stand

- **23 winners.** New since yesterday morning: 164, 165 (owner's decisions), 171, 168, 169 (clean passes, graduated at once),
  174 (owner's decision, a conditional win).
- **Every queue line is run, at rest, or waiting for the owner.**
- **One item waits for the owner:** idea 175 is built and checked but NOT RUN. Timed runs are on hold because he is
  working on the machine ("NO TIMED RUNS I AM WORKING"). Its quick run and full run start on his word.
- **Closing checks pass:** docs up to date, idea graph up to date, todo drift check OK, 246 run-queue tests, the winners
  test, 111 lints (one lint failed first and was repaired at its cause, see below).
- Nothing was published, deployed or logged in to. No winner was changed. Nothing was trained.

## The real scene test (the owner's direction)

The scene: 10, 40 and 160 instanced objects of nine meshes (2, 9 and 38 million triangles), camera paths through them.
Strongest baseline for drawing: per-object frustum culling.

| group | idea | result | against the strongest baseline |
|---|---|---|---|
| visibility caches (149, 160, 165) | 171 | PASS 3/3, winner | 31 to 35 % faster (9 to 13 % at the careful end of the range) |
| stored tables (145) | 168 | PASS, winner (one arm of two) | 18 % faster (16 % at the careful end) |
| stored table + bins on the processor (147) | 168, second arm | FAIL | 62 to 99 % slower |
| stored table + bins in one GPU pass (147) | 174 | PASS 3/3, conditional winner | 10 / 22 / 24 % faster at 10 / 40 / 160 objects |
| shadow tables under one far sun (146, 162) | 169 | PASS 3/3, winner | shadow pass 27 to 29 % faster than drawing all casters |
| build-time winners (75, 81, 157) | 170, 176 | not built / counted | at rest, see below |
| all scene winners in one shaded frame | 175 | built, NOT RUN | waits for the owner |

Conditions that belong to these results:

- **171:** the gain differs a lot between camera paths; always state both numbers. About 0.1 to 0.4 % of visible pixels
  are missing on the small scene.
- **168:** the tables wrongly hide about 5 %, 4 % and 2 % of visible pixels at the three sizes (they were filled for
  other views than the scene's). On the same scene winner 171's caches are faster and hide less.
- **174:** it pays only in large scenes. Against winner 168's table alone it is 12 % slower at 10 objects, about level
  at 40 and 5 % faster at 160.
- **169:** with a fixed sun each object simply keeps one stored list of casters; the comparison that counts is the one
  against drawing all casters.

## What went wrong, and what was done about it

- **Idea 167's pass was invalid.** Its tool drew every object from another mesh's part table (a buffer bound once at
  start-up; with nine meshes it stayed on the last one). Its times and its 16 to 41 % of "missing parts" measured the
  fault. It was found while measuring the missing parts by pixels, before anything was graduated or claimed. 167 is
  marked invalid; idea 171 is the corrected version. The winners 149, 160, 165 are not affected: checked in a copy, they
  draw exactly what their lists say (0 differing frames of 1,152).
- **A second draw fault** (a draw call given too large a maximum count, dropping about 30 % of the picture) was found
  and fixed in idea 168's tool before its run.
- **New rules written from this:** a tool extended from one mesh to many needs a self-check with different meshes
  together and a check of what each arm really puts on screen; a timed sample is at least 32 frames.
- **Idea 169's first full run was incomplete** (control unsteady at 160 objects; samples of 8 frames). Samples were
  lengthened before any verdict and the run repeated once: clean.
- **Estimates:** all scene runs took 6 to 14 minutes against written estimates of 10 to 25. My first estimate of the
  harness (100 minutes for a 13-minute run) was 8 times too high.
- **One lint failed at the close:** idea 176's count used a seeded numpy generator, which the no-random rule does not
  accept. The draws were replaced by hash-seeded ones and the count re-run; the conclusion did not change.

## At rest

- **Idea 170** (75/81 and 157 in a drawn scene): not built, a written note (owner). A drawn scene uses no search tree.
- **Idea 176** (shadow rays through the scene, counted only): the root-split rule of 75/81 is 4.6 % cheaper than the
  default tree and 0.45 % cheaper than the plain tree, but 0.23 % more expensive than the best fixed tree per mesh.
  Under 2 %: the ray-scene topic rests. 75 and 81 keep their records.
- **Idea 173** was a measurement only (the upper limit for 147's bins off the processor: about 10 %).
- From the morning: 155, 159 and the level-of-detail line, 15, 27, 63, the impostor idea, 32, 36.

## Pages (none published)

Every winner has a page or a note under `.dsh/artifacts/`. New: 147, 157, 162, 164, 165, 75, 81; notes for 59, 61, 62
on the pages of 09, 47, 56; one scene page for 171, 168 and 174; a page for 169. Each was opened in the browser by the
main session (no console errors, phone width); the switches and sliders were tried on the scene pages.

## Waits for the owner

1. **Idea 175** (the scene winners together in one shaded frame): his word that the machine is free. Then: quick run,
   audit, written estimate, full run; a clean pass graduates; a page if it wins. Expected from stored rows, not
   measured: about 29 to 31 % (caches + sun tables) and 25 to 26 % (stored tables + sun tables) over the plain
   pipeline; with real shading the measured figure will be lower. Known limit: the shadow bias is untuned (the same for
   every arm; it does not change which arm is faster, but the shaded picture is not a finished renderer's).
2. The snapshot review sitting (he says when).
3. The RenderDoc checklist (kept as a checklist).

## Not verified

- The numbers on older winners' pages were cross-checked for 59, 61, 62, 81, 147, 157, 162, 165, 169, 171, 168, 174;
  page 75's and page 164's were not cross-checked line by line.
- The on-screen checks of the winners covered three meshes and one seed; the harness's depth-pyramid arm removed no
  object in the checked frames, so its dropping was not exercised (no gate uses that arm).
- Several audits and pre-checks are workers' readings of records and code that the main session read but did not
  re-derive: the audit of 167's missing parts, the pre-checks of 168, 169, 170, 173, 175 and 176.

## Addendum, 2026-11-20 04:56: untimed work after the first close

- Todo reconciled from evidence: 37 stale entries closed (done, at rest, superseded or a standing rule); eight entries that would have ended in a timed run were pre-checked and rest or are superseded (none had room above 2 %).
- Failure classes recorded for 31 failed ideas; the idea graph counts them. A read-only checker shows which failed runs carry the failure-breakdown pieces (only the newest do).
- The owner's shared-code questions are all answered: the guard report stays outside shared code, the phase-timing helper is accepted, the tie outcome is held (a tie stays a FAIL whose summary says so).
- New for new ideas: an 'optimal form' checklist template and a usable-network list (`tools/runq/usable_networks.py`).
- The two flaky tests are fixed in their test files (syntax-checked with MSVC; not built or run).
- The pre-registered gate-v2 back-test was run once over stored results: no recorded verdict moves.
- The project report's 82 % onion claim is corrected at the three places the owner approved; two more lines wait for him.
- Six pages added while timed runs were on hold (the scene-test overview, the harness, the GPU bins, the 167 lesson, the jumpy camera, rays in the scene).

**Still waiting for the owner:** a free machine for idea 175's runs and the two fixed tests; the report exporter question; the two report lines; the snapshot sitting; the RenderDoc checklist.

## Addendum, 2026-11-20 22:42: after the owner freed the machine

- Idea 175 (winners 171 and 169 together in one shaded frame): full run PASS 2/2, clean, graduated. The caches with the sun table make the whole frame 30 % faster than the plain pipeline at 10, 40 and 160 objects, 12 to 15 % faster than the sun table alone and 20 to 23 % faster than the caches alone. Limit: the shadow bias is untuned (the same for every arm). 24 winners.
- The two flaky tests and 31 more checks with the same path fault are fixed in the test file and pass from any folder (370 checks, 0 failures).
- Full build and test suite: 393 of 395 pass; the two failures are older and in the owner's inbox.
- Waiting for the owner: the report exporter question, two report lines, the two old test failures, the snapshot sitting, the RenderDoc checklist.

## Close, 2026-11-20 23:06

- The owner answered the last four questions (decisions item 223): `.dsh` allowed in the root lint's list; idea 58's test left as a known failure (58 is at rest, winner 56 untouched); the report exporter closed as built; the two remaining onion-claim lines of the project report corrected.
- Closing checks pass: docs, idea graph, winners test, all 111 lints; the root tidiness lint now passes too. Full suite: one known failure (idea 58's test, by the owner's choice).
- Waiting for the owner only: the snapshot sitting and the RenderDoc checklist, his own hands-on items.

- 23:07: the owner parked the snapshot sitting and the RenderDoc checklist on his personal checklist (item 224). The goal is complete.
