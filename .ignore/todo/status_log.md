# Status log

Plain-language notes for the owner, appended after every verdict and at least every 6 hours: what ran, results in
%, what is running, what waits for him. Newest at the bottom.

## 2026-11-18 14:30

**Goal set:** multi-day, owner away: work the queue to its end by the repository's rules.

**Ran today**
- Idea 124, full run: FAIL, 1 of 3 mesh sizes (19 % faster on small meshes, 0.7 % and 9 % slower on the larger).
- Quick runs of 11 ideas, each audited. Two passed as wiring checks (146, 147). Two had wiring faults, fixed
  (156: CPU core pinning; 148: ran on the built-in graphics). Three used a mesh too small to judge, fixed
  (150, 154, 155). Idea 149's network decided nothing, fixed.
- Quick re-runs on a quiet machine, all hardware records valid:
  - 149: incomplete (its control varied 0.82 % against a 0.5 % limit). On the small mesh, V3 was about 30 % faster
    than the whole-mesh draw and V2 about 8 % faster; V1 and V4 lost to the whole mesh. Indicative only.
  - 150: fail. The live network is 3.7 to 7.1 times slower than the frustum test.
  - 154: fail. The live network is 7 times slower than the distance rule.
  - 155: a tie with the whole mesh on the one mesh where its mask removes nothing.
  - 156: 3 of 4 units met its measurement gate. 148: incomplete (control too noisy in quick mode).
- Full runs approved by the owner: 157 ended PASS (not yet read), 129 ended FAIL (not yet read), 147 is next.

**Running now:** the full run of idea 147.

**At rest:** 126, 131, 153, 128, the variants of 120 and 102.

**Waits for the owner:** see `owner_inbox.md` (rest 150 and 154; what to do with 155 and 158; idea 156's gate;
gates not yet declared; two guards for unattended work; the privacy points before publishing; older grouped
topics; the impostor plan).

**Next:** record 157, 129 and 147; then builds by workers (steadier timing for 149, the V2-only twin, the tree
baseline for 146, the adaptive-onion pre-check); then quick runs and audits; then idea 149's full run.

## 2026-11-18 15:25

**Three full runs finished** (quiet machine, hardware records valid):
- Idea 147: PASS, 3 of 3 mesh sizes: 18 %, 22 % and 33 % faster than the whole mesh. Not graduated yet: on the
  smallest size winner 145's plain table is 0.5 % faster than this version, so by the rule it comes to the owner
  first. Parked in the inbox.
- Idea 157: PASS, 1 of 1: 0.9 % cheaper than the baseline, decision time 1.3 millionths of a second. Not
  graduated: its gate was only proposed and it rests on one seed. Parked in the inbox.
- Idea 129: FAIL, 0 of 2. Its nearest-neighbour method passes one of its two tests; the other reaches 0.41
  against 0.51 needed. Audit started.

**Decisions taken by the owner today** are in `owner_decisions.md` item 129 and in the rules file, section 16.

**Running now:** no run. Workers start: steadier timing for idea 149, the tree baseline for 146, the adaptive
onion pre-check, the table variant of 154 (pre-check), completing 158, the run-queue guards, the pages clean-up.

**Waits for the owner:** graduate 147? graduate 157? (inbox).

## 2026-11-18 15:50

**Audit of idea 129's fail:** its nearest-neighbour method is close on one test and short on the other (0.41 against 0.51); the tree method picks unusable answers on 28 % of views; the run's 8 seeds were one measurement repeated. Whether to drop the family or try one more variant is parked in the inbox.

**Running now:** no run. Eight workers still building and fixing.

## 2026-11-18 16:00

**Adaptive onion, pre-check from stored data:** the idea's premise holds (how far an answer stays valid varies 10 to 30 times from place to place), but spheres sized on one camera path gave wrong answers on another (47 % wrong behind one network, no hits behind the other two at tight tolerances). The sample was small (2 paths of 60 frames). Nothing was built. Parked in the inbox with a recommendation: a better pre-check on the slow-changing kind of answer winner 125 serves.

**Running now:** no run. Seven workers still building.

## 2026-11-18 17:55

**Built and merged since 15:25** (all tested by the main session, committed, pushed; nothing run):
- Idea 149: gate written as the owner fixed it; its control steadied; the CPU-side decision time is now counted in every frame (0.2 to 1.3 % of a frame in a probe; no ranking changed).
- Idea 160: the V2-only twin of 149. Idea 159: the table variant of 154 (no network at run time).
- Idea 146: a tree-based frustum baseline added. Idea 158: completed end to end.
- Fixes to the quick modes of 148, 155 and 156. Guards in the run queue (invalid hardware record, timed-run lock, graduation check).
- Pages cleaned of private text. Idea 129's fail audited. Pre-checks: adaptive onion (does not transfer between paths on the data at hand), table variant of 154 (16-31 % of room; quality is the risk).

**Running now:** quick runs of 149, 160, 146, 148, 155, 156, 158, 159, one after another, on a quiet machine.

**Waits for the owner (inbox):** graduate 147? graduate 157? what after 129's fail? the adaptive onion after its pre-check? the gate and timing of idea 159?

## 2026-11-18 16:14 (machine clock)

**Correction:** the headings above from "15:25" to "17:55" carry times I estimated; they run up to 1 h 40 min ahead of the machine's clock. The order of events is right. From here on, times are read from the clock.

**Running now:** quick runs of 149, 160, 146, 148, 155, 156, 158, 159 (started 16:13).

## 2026-11-18 16:56 (machine clock)

**Quick runs finished** (quiet machine, all hardware records valid):
- 149 and its twin 160: both ran cleanly and agree within 0.1 %. At the small mesh size V3 is 27 % faster than the whole-mesh draw and V2 7 % faster; V1 and V4 are slower than it. Control at 0.07 %.
- 156: its measurement gate is met on all 4 units.
- 148: the table is 32 % faster than its baseline; its own flow marks the pass as unearned (its light lists are 4 times longer than exact ones).
- 155: 51 % faster than the whole mesh on a mesh where its mask removes something. Its gate waits for the owner.
- 158: the onion is 6 times slower than the whole mesh with no cache hits. Put to rest, no full run.
- 146: its control missed the limit; its quick mode still uses the toy mesh. To fix.
- 159: crashed in its scoring step. To fix.

**Running now:** full runs of 156, 148, 149 and 160, one at a time (started 16:55).

**Waits for the owner (inbox):** graduate 147? graduate 157? after 129's fail? the adaptive onion? gate and timing of 159? gate of 155?

## 2026-11-18 17:46 (machine clock)

**Four full runs ended** (quiet machine, valid hardware records):
- Idea 156 (a measurement): picking a structure per view, even by perfect measured time, is at most 0.34 % faster than always using the single fastest structure. The structure-selection family has no room in time on these meshes. Its own gate reads fail, 3 of 4, because one unit's control was noisy (1.95 % against 1 %).
- Idea 148: could not be judged. Its table answers only 33 % of the test views; where it does, it is 20 % faster than its baseline.
- Idea 149: stopped after 35 seconds. Its own safety check found that one exact test hides 2 visible cases on one mesh. No result. Being fixed. Idea 160 stopped the same way (same tool).

**New variant ordered by the owner:** idea 161 (idea 147 with everything per frame on the GPU). Its index folder and catalog entry exist; the pre-check is next.

**Running now:** no run. Fix workers start.

**Waits for the owner (inbox):** graduate 147? graduate 157? after 129's fail? the adaptive onion? gate and timing of 159? gate of 155? the structure family after 156? idea 148 after its incomplete run?

## 2026-11-18 17:58 (machine clock)

**Pre-check of idea 161** (idea 147 with everything per frame on the GPU): not enough room. Removing the CPU work would save 1 to 3 millionths of a second per frame; the cheapest GPU compute pass measured on these meshes costs about 6. Not built. Parked in the inbox.

**Running now:** no run. Two workers fixing: idea 149's exact test; ideas 146 and 159.

## 2026-11-18 18:26 (machine clock)

**Quick runs after the fixes** (quiet machine, valid records): idea 149 and its twin 160 ran cleanly and agree (control 0.05 %; at the small size V3 is 27 % and V2 6 % faster than the whole-mesh draw). Idea 146 on a real mesh: the table is 42 % faster than the plain frustum loop and 63 % faster than the tree-based test; control 0.06 %.

**Running now:** full runs of 149 (fast setting), 160 and 146, one at a time.

## 2026-11-18 20:45 (machine clock)

**Three full runs ended, all PASS** (quiet machine, valid hardware records, controls within 0.05 %):
- Idea 149 (fast setting): PASS 3 of 3. Its best variant, V3 (table, network on a miss), is 83 %, 68 % and 67 % faster than the live GPU culls and 37 %, 37 % and 52 % faster than the plain whole-mesh draw. V2 (onion cache) is 15 %, 29 % and 45 % faster than the whole mesh. V1 and V4 are slower than the whole mesh. Not graduated yet: the confirmation run at the middle setting comes first, as the owner ordered.
- Idea 160 (V2 alone): PASS 3 of 3 with the same V2 numbers. Not a clean pass, because V3 is faster at every size. Parked in the inbox.
- Idea 146: PASS 3 of 3: 49 %, 51 % and 55 % faster than plain light-frustum culling, 67 %, 71 % and 81 % faster than the tree-based version. Clean pass: GRADUATED, now frozen. Its page is still to be built.

**Running next:** idea 149 again at the middle setting (256 frames per sample), about 2 hours.

**Waits for the owner (inbox):** graduate 160? graduate 147? graduate 157? after 129's fail? the adaptive onion? gate and timing of 159? gate of 155? the structure family after 156? idea 148? idea 161 after its pre-check?

## 2026-11-18 21:51 (machine clock)

**The owner answered about 30 decisions by multiple choice** (decisions file, items 138 to 140) and set a new goal.
- Idea 160 graduated on his decision; it is frozen. Idea 161 and the structure-selection family (129, 143, 133) are at rest.
- Gates declared by him: 159 against the distance rule only; 155 the standard gate; 157 confirmed on 3 seeds.
- New work ordered: the configurable onion, a jumpy-camera measurement of 149, a wider table for 148, audits of 146 and 147, four wider-mesh ideas, pre-checks of older ideas.
- On his order idea 149's confirmation run was stopped 46 minutes in so that a commit could be pushed; it produced no result and was started again.

**Running now:** idea 149's confirmation run at the middle setting, from the beginning, about 2 hours.

**Waits for the owner:** the shared-code change for a tie outcome (to be shown to him first); one sitting to look through regenerated snapshots; his hands-on checklist.

## 2026-11-18 23:31 (machine clock)

**Idea 149, confirmation run at the middle setting: PASS 3 of 3**, the same result as the fast run within 1 %: V3 is 83 %, 69 % and 67 % faster than the live GPU culls and 37 %, 37 % and 52 % faster than the whole mesh.
- Its hardware record is INVALID: GitHub Desktop started git twice during the run (38 % and 8 % load against a limit of 8 %). The control still agreed within 0.05 %.
- Not graduated: the question is in the inbox (graduate-149). A quiet re-run of the confirmation is queued.

**Running now:** no run. Workers start on audits and pre-checks (146 baseline, 147, 148 wider table, the onion on 160, jumpy-camera hit rate for 149).

**Waits for the owner:** graduate 149? the tie-outcome change in shared code; one snapshot review sitting; RenderDoc checklist.

## 2026-11-18 23:54 (machine clock)

**Worker wave 1 is read** (audits and pre-checks; nothing was timed):
- Idea 147: audit confirmed its numbers; graduated and frozen. With GPU and CPU time added it is 29 % to 52 % slower than the whole mesh; it wins only under winner 145's frame rule.
- Winner 146: its baseline is moderately weak. With a tuned baseline the win is estimated at 26 % to 45 % (recorded 49 % to 55 %). Idea 162 re-tests it.
- Idea 148: its low coverage was a range cap. A wider table covers 94 % of views in 406 MB. Idea 164 builds it, with the cost of its longer lists timed.
- Jumpy camera (simulated): idea 149's V3 keeps 42 % to 50 % at a slow camera and turns into a loss on small meshes at 2 degrees per frame. Idea 163 measures it.
- Onion: room in a multi-anchor cache for a travelling camera (up to 17 %, 9 %, 6 % of the frame) and in a larger zone; stacked layers and adaptive zones under 2 %. Idea 165 builds the configurable onion.
- Older topics: 5 successors closed, 2 at rest; 32 code-fix ideas closed; 16 and 31 at rest.
- The page for winner 146 is built and checked in the browser. The 145 page holds no user name (my earlier flag was wrong).

**Running now:** no run. Four build workers (162, 163, 164, 165) and one small fix.

**Waits for the owner (inbox):** graduate 149? which baseline for 155? the 40 dB rule and run length of 159? 108 or 256 views? gates for 15 and 27? idea 63?

## 2026-11-19 00:55 (machine clock)

**Six quick runs read** (wiring checks on one real mesh, never verdicts):
- 159: clean. 11 % faster than the distance rule, 11 % slower than the whole mesh, 8 % of views under 40 dB. Its full run (4.8 hours planned) waits for the owner.
- 155: clean. 51 % faster than the whole mesh, but 2 times slower than winner 125's fixed mask. Its full run waits for the owner.
- 157: ran to the end; ready for its 3-seed full run (about 31 minutes).
- 162: stopped with an error in its drawing step. Being fixed.
- 163: its control was 3.4 % off and its table was empty. Being fixed.
- 165: ran, but its numbers do not match idea 149's on the same mesh, so they are not trusted yet. Being checked.
- OneDrive's sync ran at the end of two of these runs and made their hardware records invalid.

**Running now:** no run. Three fix workers (162, 163, 165).

**Waits for the owner (inbox):** graduate 149? compile and gate 164? which baseline for 155? 40 dB rule and run length of 159? 108 or 256 views? gates for 15 and 27? idea 63?

## 2026-11-19 04:04 (machine clock)

**Idea 165, the configurable onion: PASS 3 of 3** (full run, 146 minutes).
- Tuned on separate views (4 anchors, 4-degree zone), it is 31 %, 15 % and 12 % faster than winner 160's onion and 42 %, 40 % and 52 % faster than the whole mesh.
- With the cache kept while the camera travels: 47 %, 43 % and 53 % faster than the whole mesh.
- It skips 0.4 % to 0.6 % of visible parts. Controls within 0.15 %.
- Not graduated: OneDrive's sync pushed one load sample to 8.5 % (limit 8 %), so the hardware record is invalid. Parked in the inbox (graduate-165).

**Git:** the owner's merge from his other machine had cut 283 lines of the todo file on GitHub. On his ruling the local state was kept as the truth: merged without taking anything over, pushed, GitHub is whole again.

**Running now:** the block goes on: 157 (3 seeds), then 162, 163 and the confirmation of 149.

**Waits for the owner (inbox):** graduate 165? graduate 149? compile and gate 164? which baseline for 155? 40 dB rule and run length of 159? 108 or 256 views? gates for 15 and 27? idea 63?

## 2026-11-19 07:50 (machine clock)

**The night's run block ended.**
- Idea 162: PASS 3 of 3, clean, GRADUATED. Against a tuned baseline winner 146's table is 33 %, 39 % and 46 % faster, and 46 %, 51 % and 58 % faster than the whole mesh.
- Idea 163 (measurement): the caches of 149 and 160 depend on a slow camera. V3 against the whole mesh: 31 %, 37 %, 46 % faster at 0.125 degrees per frame; 23 % slower, 13 % faster, 32 % faster at 0.5; 148 %, 47 % and 3 % slower at 2 degrees per frame.
- Idea 157: did not run. It stopped itself because its training stage was estimated over its own 30-minute stage limit. To fix.
- Idea 149: its confirmation was not re-timed (the flow only resumed old stages). A real re-timing is queued.

**Running now:** no run. Workers start on the fixes.

**Waits for the owner (inbox):** graduate 165? graduate 149? compile and gate 164? which baseline for 155? 40 dB rule and run length of 159? 108 or 256 views? gates for 15 and 27? idea 63?

## 2026-11-19 08:17 (machine clock)

**Idea 157, confirmation on 3 seeds: PASS 3 of 3, clean, GRADUATED.** 0.9 % below the main baseline and 3.9 % below the second on every seed; decision time 1.5 millionths of a second. A small gain, and a counted cost, not a measured frame time.

**Also since 07:45:** idea 165's pass audited clean apart from its hardware record; idea 78 closed; the shared page for 149, 160 and 165 built and checked.

**Running now:** idea 149's real re-timing at the middle setting, about 1.5 hours.

**Waits for the owner (inbox):** graduate 165? graduate 149 (settled by this re-timing if it is valid)? compile and gate 164? which baseline for 155? 40 dB rule and run length of 159? 108 or 256 views? gates for 15 and 27? idea 63?

## 2026-11-19 09:52 (machine clock)

**Idea 149: re-timed on a quiet machine, PASS 3 of 3 with a valid record, GRADUATED.** V3 is 83 %, 69 % and 67 % faster than the live GPU culls and 37 %, 37 % and 52 % faster than the whole mesh. Its three timings agree within 0.5 %.
- Read with it: the camera-speed measurement. The gain holds for a slow camera only.

**New winners since the goal was set:** 146, 147, 160, 162, 157, 149. Waiting for the owner: 165 (passed, one disturbed load sample).

**Running now:** no run. Small remaining work, then the closing checks and the final report.

**Waits for the owner (inbox):** graduate 165? compile and gate 164? which baseline for 155? 40 dB rule and run length of 159? 108 or 256 views? gates for 15 and 27? idea 63? the tie-outcome change; the snapshot review sitting; RenderDoc.

## 2026-11-19 10:20 (machine clock): the queue is closed

**Every item in the queue is run, at rest, or waiting for the owner. The closing checks pass. Nothing is running.**
- New winners since the goal was set: 146, 147, 149, 157, 160, 162 (17 winners in all).
- Passed and waiting for the owner: 165, the configurable onion (42 %, 40 %, 52 % faster than the whole mesh; one disturbed load sample).
- The limit found: the caches of 149 and 160 win for a slow camera only (idea 163).
- The full account is in `final_report_2026-11-19.md`; the open questions are in `owner_inbox.md`.

## 2026-11-19 10:56 (machine clock): closed, with the last checks done

- The handbook's ten chapters were fact-checked line by line and corrected (about 700 corrections, mostly stale numbers).
- The two new pages were checked at phone width and in dark theme; an overlap was fixed.
- Six gaps between rules and code were found and put to the owner as one question; the main one: the graduation checker cannot say "clean", so graduations were checked by hand.
- Closing checks pass again. Nothing is running.

## 2026-11-19 11:33 (machine clock): two gaps of the close worked off

- The graduation checker can now decide whether a faster arm exists, from a small standard file per run. Until now that question was answered by hand for every graduation.
- The final report has a ledger of all 19 full runs since the goal: estimate, actual time, hardware record, verdict, where reported. It says where the rules were not met: four short runs without a written estimate, three wrong estimates, one run 13 minutes over the limit.
- Nothing is running. Closing checks pass.

## 2026-11-19 13:28 (machine clock)

**Idea 155, full run under the standard gate: FAIL 0 of 3** (valid record; 95 minutes against an estimate of 140).
- It is 15 %, 14 % and 26 % faster than the whole mesh, but 3 to 9 times slower than winner 125's mask, which the standard gate includes. At rest, as the owner chose.

**Idea 165 graduated** on the owner's decision ("Graduate 165 now"). 18 winners now.

**The owner answered 24 questions today** (decisions file, item 159). In work: idea 164 (compile fix, plain arm), idea 159 set to 12 rounds, run limits in code, the plan of the real scene test, the first shared-code patch (prepared, not applied).

**Running now:** no run. Four workers.

**Waits for the owner:** his review of the shared-code patch when it is ready; the snapshot sitting; the RenderDoc checklist.

## 2026-11-19 15:43 (machine clock)

**Idea 159: FAIL** (82 minutes of an estimated 175; valid record). It stopped early on picture quality: even with the best possible labels, 25 %, 55 % and 47 % of views fall under the 40 dB floor (limit 10 %). The quick run on one mesh had shown 9 %.
- The investigation the owner asked for is running: which part of the frame makes it slower than the whole mesh, and why the floor fails.

**Idea 164: its full run did not start.** Its quick run's control read 0.27 % against 0.25 % on 12 views, so the quick run was incomplete and the flow refused the full run. Being fixed with more quick views, as the owner chose.

**Running now:** no run. Three workers: the 159 investigation, the 164 fix, the rest of the scene harness (166).

**Waits for the owner:** nothing blocks. The 159 report comes to him.

## 2026-11-19 15:48 (machine clock)

**Idea 159 investigated and put to rest by the owner.** On one mesh the table draws 72 % fewer triangles than the whole mesh, but its draws are only 2 millionths of a second cheaper, and the GPU pass that selects them costs 3.3. The picture floor fails even with perfect choices. The level-of-detail line (124, 154, 159) is at rest.

**Running now:** no run. One worker on the scene harness.

## 2026-11-19 16:42 (machine clock)

**Idea 164: PASS 3 of 3, graduated on the owner's decision** (valid record; 30 minutes against an estimate of 87). The wide light table is 44 %, 42 % and 42 % faster than the binned baseline and 87 % faster than the plain arm; 98 % of views served; no missed lights. Its lists are 3.7 times longer than exact ones, with that cost counted. 19 winners now.

**Scene harness (166):** its first quick run showed a slow pyramid baseline and camera paths that see almost nothing. Being repaired.

**Running now:** no run. One worker on the harness.

## 2026-11-19 17:26 (machine clock)

**Scene harness (idea 166): measured** (valid record, 13 minutes). Per-object frustum culling is the strongest baseline at every scene size: 40 %, 47 % and 65 % faster than drawing everything with 10, 40 and 160 objects. Adding the depth pyramid costs about 65 millionths of a second and removed no further object, so it is slower than frustum culling alone; whether it truly removes nothing or only reports so is still to check.
- My time estimate for this run (100 minutes) was 8 times too high; the flow's own figure (10 minutes) was right.

**Owner's ruling:** a win under a stated condition counts as a win when the condition is stated with it.

**Running now:** no run. A worker builds the first winner variant in the scene: the visibility caches (idea 167).

## 2026-11-19 17:59 (machine clock)

- The workflow handbook is updated to today (owner's request), committed and pushed. Its diagrams were read for syntax, not rendered.
- Open point of the scene harness answered from stored data: the depth-pyramid arm does remove a few objects (roughly 5 % to 14 % fewer drawn, never a visible one), but that saves less than the test costs. Per-object frustum culling stays the strongest baseline. The 'objects drawn' column of that arm showed the frustum count, not what the GPU drew.
- Idea 167 (the visibility caches in the scene): tool and self-checks built and committed. A second worker builds the timed loop and the flow.

**Running now:** no run. One worker.

**Waits for the owner:** nothing new (snapshot sitting, RenderDoc checklist).

## 2026-11-19 18:50 (machine clock)

**Idea 167, the visibility caches in the real scene: full run PASS 3 of 3** (valid record; 12 minutes against an estimate of 25).
- All three caches are 36 % to 42 % faster than per-object frustum culling and about 60 % faster than drawing everything, at 10, 40 and 160 objects, on every camera path set.
- Reported beside it: the caches wrongly hide 16 % to 41 % of the visible parts in the scene (about 0.5 % on one object). The speed is not at an equal picture. Cause not verified; probably camera distances the networks never saw in training.
- Not graduated: the automatic check is not clean because of a wrongly written file in the run (the baseline named as the gated arm). Waits for the owner (inbox: graduate-167).

**Also today:** pages for winners 147, 157, 162, 164, 165 built, browser-checked, linked; not published.

**Running now:** nothing.

**Waits for the owner:** graduate-167; pages for 75 and 81 and notes for 59, 61, 62 (say the word); snapshot sitting; RenderDoc checklist.

## 2026-11-19 19:12 (machine clock)

**A doubt on idea 167's pass.** While measuring its wrongly hidden parts by pixels (idea 171, step 1), a worker found that on one camera path the list of parts a cache arm draws changes with the order of graphics calls: 39 % missing parts in one order, 1 % in the other, and 40 % fewer triangles drawn. If the timed run drew the short list, the caches' time is too good. Cause not found yet; a worker is on it. 167 is not graduated and nothing is claimed from it until this is explained.
- By pixels the missing share on the other paths is 5 % to 8 % (parts: 16 % to 20 %).
- Idea 168 (stored tables in the scene): table reader done, 0 differences on 27 tables; scene arms in work.
- Pages: every winner now has a page or a note.

**Running now:** no run. Two workers.

**Waits for the owner:** nothing new.

## 2026-11-19 19:27 (machine clock)

**Idea 167's pass is INVALID.** Its tool had a fault: every object's draw list was built from another mesh's part table (a buffer never bound per object). The caches' times and the 16-41 % of missing parts measured the fault, not the method. The winners 149, 160, 165 are not affected (one mesh, bound once).
- With the fault fixed in idea 171's copy (untimed): 0.00 % to 0.16 % of visible pixels missing. Retraining is not needed for that.
- Nothing was graduated or claimed from 167. Its record is marked invalid.
- New rule written: a many-mesh tool needs a two-mesh self-check and a check of what is really drawn.

**Running now:** no run. One worker (idea 168's scene arms).

**Waits for the owner:** whether idea 171 runs as the corrected caches without retraining.

## 2026-11-19 20:31 (machine clock)

**Idea 171, the corrected visibility caches in the real scene: full run PASS 3 of 3, clean, GRADUATED** (valid record; 13 minutes against an estimate of 20). 20 winners now.
- The three caches are 31 % to 35 % faster than per-object frustum culling in the worst scene size (at least 9 % to 13 % at the careful end of the range) and 54 % to 58 % faster than drawing everything, at 10, 40 and 160 objects.
- They also win on the slow, fast and in-place camera paths.
- Missing on screen: 0.1 % to 0.4 % of visible pixels (small scene).
- This replaces idea 167, whose pass was invalid because of a tool fault.

**Idea 168 (stored tables in the scene):** quick run read; its control was not steady, and the repeat only resumed without re-timing; it is re-timed next. So far: 145's table about 19 % faster than frustum culling, 147's table with bins about 81 % slower (not results).

**Running now:** nothing; 168's quick re-timing is next.

**Waits for the owner:** nothing new.

## 2026-11-19 20:55 (machine clock)

**Idea 168, the stored tables in the real scene: full run PASS (1 of 2 arms), clean, GRADUATED** (valid record; 13 minutes against an estimate of 20). 21 winners now.
- 145's table per object: 18 % faster than per-object frustum culling in the worst scene size (16 % at the careful end), 47 % faster than drawing everything, at 10, 40 and 160 objects; it also wins on the other camera paths.
- 147's table with normal bins: fails, 62 % to 99 % slower than frustum culling; its bin test on the processor costs more than it saves. A variant with the bins on the GPU gets a pre-check (owner's answer).
- Missing on screen with 145's table: 5 %, 4 % and 2 % of visible pixels at 10, 40 and 160 objects (the tables' own hides).
- On the same scene winner 171's caches are faster than this (about 22 % at 160 objects) and hide less.

**The owner answered ten questions** (decisions item 184).

**Running now:** nothing. Next: workers for the scene page, the on-screen checks of 149/160/165 and of the harness, the pre-check of idea 169.

**Waits for the owner:** nothing new.

## 2026-11-19 22:22 (machine clock)

- No new verdict since idea 168 (20:52). 21 winners.
- Checks asked by the owner, both done: winners 149, 160, 165 draw exactly what their lists say (0 differing frames of 1,152); the scene harness's frustum baseline draws what it should.
- Scene page for winners 171 and 168 built, checked, linked; not published.
- Idea 169 (shadow tables in the scene, one far sun): tool built, nine tables filled on the GPU (47 minutes, no network), self-checks clean. Its flow is in work.
- Idea 173 (147's bins on the GPU): pre-check says at best 7 % to 9 % over 145's table arm; step 1, an upper-limit measurement, is being built.
- Idea 170 (build-time winners on the scene): pre-check in work.

**Running now:** no run. Three workers.

**Waits for the owner:** nothing new.

## 2026-11-19 23:15 (machine clock)

**Idea 173, step 1 (measurement): usable** (valid record; 10 minutes against an estimate of 15). There is room for 147's bins on the GPU: with the bin test taken out of the clock the arm is 10 % faster than 145's table arm and 27 % faster than per-object frustum culling, at all three scene sizes. That is an upper limit, not a method. Step 2, the real one-pass GPU bin test, gets built.

**Idea 169 (shadow tables in the scene): full run INCOMPLETE**, not a result: the control was 0.32 % off at 160 objects (limit 0.25 %), because a sample there was only 8 frames. Samples lengthened; one repeat is running.

**Idea 170:** closed with a written note (owner). **Ray-scene pre-check for the tree winners:** queued (owner's yes).

**Running now:** idea 169's repeated full run, estimate 15 minutes.

**Waits for the owner:** nothing new.

## 2026-11-19 23:34 (machine clock)

**Idea 169, shadow tables in the real scene under one far sun: full run PASS 3 of 3, clean, GRADUATED** (valid record; 8 minutes against an estimate of 15). 22 winners now.
- The table arm's shadow pass is 27 % to 29 % faster than drawing all casters, at 10, 40 and 160 objects; it draws about 65 % of the triangles and dropped no caster wrongly.
- Against the tuned per-group test it is 42 % to 43 % faster, but that test is the weaker baseline here (a sun that covers the scene keeps everything).
- With a moving sun (reported only) the gain is the same.
- Condition: with a fixed sun each object simply keeps one stored list of casters.
- The first full run was incomplete (control unsteady at 160 objects, samples of 8 frames); samples lengthened, repeated once, control holds.

**Idea 173, step 1:** room for 147's bins on the GPU (upper limit 10 % over 145's table arm); step 2 is next.

**Running now:** nothing. Next: workers for the page of winner 169, step 2 of idea 173, the pre-check of the combined idea.

**Waits for the owner:** nothing new.

## 2026-11-20 00:41 (machine clock)

**Idea 174, 147's bin test in one GPU pass, in the scene: full run PASS 3 of 3** (valid record; 14 minutes against an estimate of 20).
- Against per-object frustum culling: 10 %, 22 % and 24 % faster at 10, 40 and 160 objects.
- Against winner 168's stored table alone: 12 % slower at 10 objects, 1 % faster at 40 (not certain), 5 % faster at 160. It only pays in the largest scene.
- Not graduated: the check is clean by the sibling rule, but a winner that is slower than an existing winner at one size is put to the owner first.

**Idea 175 (the scene winners in one frame):** tool built through the shaded pass and the eight arms; the required per-arm checks are next.

**Running now:** nothing; a worker for idea 175's checks starts.

**Waits for the owner:** whether idea 174 graduates.

## 2026-11-20 02:28 (machine clock)

**Idea 174 (147's bins in one GPU pass):** PASS 3 of 3, graduated on the owner's decision as a conditional win (pays only in large scenes). 23 winners.
**Idea 176 (count of shadow rays for the tree winners 75/81): the topic rests.** The root-split rule is 5 % cheaper than the default tree but 0.25 % more expensive than the best fixed tree per mesh. Nothing timed.
**Idea 175 (the scene winners in one shaded frame):** built and checked; NOT RUN.

**Running now:** nothing. **Timed runs are on hold:** the owner is working on the machine.

**Waits for the owner:** his word that the machine is free, for idea 175's quick run and full run.

## 2026-11-20 02:59 (machine clock): close

- Closing checks pass (docs, idea graph, drift check, 246 run-queue tests, winners test, 111 lints).
- Final report written: `final_report_2026-11-20.md`. 23 winners.
- Nothing is running.

**Waits for the owner:** idea 175's runs (he said no timed runs while he works); the snapshot sitting; the RenderDoc checklist.

## 2026-11-20 04:54 (machine clock): session ended by the owner

- Untimed work since the last entry: todo reconciled (37 entries closed with evidence), failure classes for 31 failed ideas, the failure-section checker, the usable-network list, the two flaky tests fixed in source (syntax-checked, not built), eight timed-run entries pre-checked (all rest or superseded), the gate-v2 back-test run once (not yet read), documentation points answered.
- Nothing is running. 23 winners.

**Next:** idea 175's runs when the machine is free; then the items in the queue's 'RESUME 2026-11-20' block.

## 2026-11-20 22:15 (machine clock)

**Idea 175, the scene winners in one shaded frame: full run PASS 2 of 2, clean, GRADUATED** (valid record; 51 minutes against an estimate of 75). 24 winners now.
- Caches + sun table: the whole frame is 30 % faster than the plain pipeline at 10, 40 and 160 objects; stored table + sun table: 24 % faster.
- Together they beat each winner alone: 12 to 15 % faster than the sun table alone, 20 to 23 % faster than the caches alone (corrected, item 221).
- Limit: the shadow bias is untuned (the same for every arm).

**Running now:** nothing. Next: the page for 175, then building and running the two fixed tests.
