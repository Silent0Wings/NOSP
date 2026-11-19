# Queue: what is running, what waits, what is done

Workflow (owner, 2026-11-17): every task is a full entry in `todo.md` and one line here, by the same id, in the order it
will happen. The marker `[->current<-]` shows where the session is. Updated at every queue pause. The older
`queue_task.md` (2026-10-28) is a past queue, kept as history.

**Repo rule:** WINNING IDEAS ARE FROZEN (owner rule, 2026-11-17): never change a winning idea (anything under winning_ideas/, a graduated idea's playground folder, or an idea recorded as a win, e.g. 125, 145): no edit, rebuild, re-pin or re-run of its code, config, tool or recorded output, unless the owner confirms through a multiple-choice question: "Are you sure you want to change winning idea <id>?" with the options [yes] [no] [create a variant winning idea instead] [other]. No answer is NOT a yes. Improvements go in a new variant folder. Reading and copying from a winner are allowed. Subagents get this rule in their brief.

**Winners as of 2026-11-19 (all frozen):** 09, 14, 47, 56, 59, 61, 62, 75, 81, 125, 145, 146, 147, 149, 157, 160, 162. Frozen without graduation: 23, 24, 98, 100, 108. Passed and waiting for the owner: 165.

Status: `[ ]` waiting, `[~]` running, `[x]` done, `[!]` stopped, `(todo: ...)` = the todo.md id; `(todo: pending)` = the
todo.md entry is still to be written at the next pause.

Last update: 2026-11-19 09:52 by the machine's clock (step ended: idea 149's real re-timing read and recorded: PASS 3/3 with a valid record, clean, GRADUATED; committed, pushed; no run timing; next: the small remaining work (safe doc fixes, close notes of the older topics, handbook), then the closing checks and the final report).

## 1. Running now

- [x] DONE 04:01 (fetch, merge with the ours strategy efa94eff, files unchanged, pushed, GitHub level and whole) **FIRST PRIORITY, the moment idea 165's timed run ends** (owner, 2026-11-19 03:07, his words: "as first priority after this timed run ends you will resolve this first recover the work git correctly"): RECOVER THE WORK IN GIT, before anything else: check the timed-run lock is free; `git fetch`; merge origin/master with the `ours` strategy (the owner: "you ignore what was put there and continue with your work as the baseline truth": every local file stays as it is; his commits 8ac4dc75 and 10edca66 are recorded as merged, nothing of them taken over; no force push, no history rewrite); verify: todo.md 5,000+ lines with sections O to S, todo_spatial_splitting.md whole, tonight's ids present, `git status` level with origin after the push; then record 165's verdict (todo: fix-owner-merge-todo-tail)

- [x] IDEA 149, CONFIRMATION RUN at the middle setting, 21:59-23:28: PASS 3/3 (V3 36.5 / 37.2 / 51.8 % faster than the whole mesh, within 1 % of the fast run; control within 0.05 %); hardware record INVALID (2 load samples over the limit: git started by GitHub Desktop); NOT graduated: WAITS FOR OWNER (inbox graduate-149); a quiet re-run of the confirmation goes into the run block (todo: all-gpu-learned-visibility)
- [x] WORKER WAVE 1, ended 23:54: all audits and pre-checks read (item 143); 147 GRADUATED; 146's baseline moderately weak; 148 has room with a wider table; the onion has room in two settings; gates written into 159, 155, 157 (tests pass); page 146 built and browser-checked; nothing wrong in the 145 page
- [x] WORKER WAVE 2, ended 00:25 (no run timing), builds in new folders: 162 (146 against a tuned baseline), 163 (jumpy-camera measurement of 149), 164 (wide pose table for tiled lights), 165 (configurable onion); the integrity self-test fix still out. When each reports: main-session tests, pins, integrity, catalog entry, docs, commit. NO RUN until all have reported (todo: build-162-146-tuned-baseline, build-163-jumpy-camera, build-164-wide-pose-table, build-165-configurable-onion, old-hash-selftest-02-07)
  - 00:07: 162 BUILT and tested (quick next); 163 BUILT and tested (quick next; full about 1 h 45 min on one seed); 164 built in part: WAITS FOR OWNER (inbox build-and-gate-164: compile refused for the worker; gate has no whole-mesh counterpart); 165 half built: rule, gate arithmetic, 60 tests; its worker is building the GPU tool and the flow; integrity self-test: ideas 02-07 marked as known old records, test passes (todo: build-162-146-tuned-baseline, build-163-jumpy-camera, build-164-wide-pose-table, build-165-configurable-onion, old-hash-selftest-02-07)
  - quick-run queue prepared (dry run clean, CPU guard clean): 162, 163, 157, 159, 155; starts when no worker is running (todo: confirm-157-three-seeds)
- [x] RUN BLOCK (ended 07:41), quick runs started 00:25 (165, 162, 163, 157, 159, 155; 164 waits for the owner): quick runs, each audited: 157 (3 seeds), 159, 155, 162, 163, 164, 165; then full runs one at a time, each estimated first: 157 (about 31 min), 162, 163 (about 1 h), 164, 165, 149's quiet confirmation re-run (1.5 h); NOT started without the owner: 159 (4.8 h planned) and 155 (which baseline?) (todo: confirm-157-three-seeds, full-run-159-distance-gate, full-run-155-standard-gate)
  - QUICK RUNS of 00:25-00:54, read by the main session:
    - 159: ran clean (valid record): 10.7 % faster than the distance rule (upper end 9.4 %), 8.3 % of views under 40 dB (limit 10 %; lowest 35 dB), 11.3 % slower than the whole mesh (reported), control 0.24 %; READY, but its full run (4.8 h planned) WAITS FOR OWNER (inbox gate-159-floor-and-length) (todo: full-run-159-distance-gate)
    - 155: ran clean (valid record): 50.7 % faster than the whole mesh, 80 % faster than the live cull, but 2.0 times SLOWER than winner 125's fixed mask; control 0.001 %; full run WAITS FOR OWNER (inbox gate-155-which-baseline) (todo: full-run-155-standard-gate)
    - 157: ran to the end on its tiny quick data (valid record; a wiring check: ratio 1.004 with 192 rows and 3 epochs is no verdict); READY for its 3-seed full run, about 31 min (todo: confirm-157-three-seeds)
    - 162: ERROR in its draw stage (the tool exits 2 on the draw command): TO FIX, then quick again (todo: build-162-146-tuned-baseline)
    - 163: ran, but its control was 3.4 % off (limit 0.25 %; only 4 rounds) and the summary shows empty gains; record INVALID (OneDrive sync at the end of the run): TO FIX, then quick again (todo: build-163-jumpy-camera)
    - 165: ran; full-run estimate 114 min; but its numbers do not match idea 149 on the same mesh (its V2 baseline reads about 60 % slower than the whole mesh; 149 measured V2 7 % faster), control half-width 0.9 % (tour: 6.8 %); record INVALID (OneDrive sync): NOT READY: timing or scoring fault to find, then quick again (todo: build-165-configurable-onion)
    - foreign load: OneDrive's sync service used 130 % of a core at the end of two quick runs; the owner's application, not changed by the session; noted for him
  - QUICK RE-RUNS of 01:09-01:21 (quiet machine, all three hardware records VALID), read by the main session:
    - 162: PASS in quick, clean: the table is 19.2 % faster than the TUNED flat frustum (upper end 11.0 %) and 43.4 % faster than the whole mesh (upper end 33.0 %); control 0.007 % (half-width 0.14 %); the tuned baseline is 30 % cheaper than 146's scalar loop (12.7 against 18.1 us per frame): READY for its full run (todo: build-162-146-tuned-baseline)
    - 163: ran with real numbers (slow setting: V2 16 % faster than the whole mesh, as the pre-check predicted); its usability control read 0.58 % against 0.25 % on only 6 views; idea 149's full run with 108 views per mesh held 0.03 % with the same tool and settings: READY, risk noted: if the full run's control fails, the measurement is recorded as not usable; one seed, about 1.5 to 2 h (todo: build-163-jumpy-camera)
    - 165: INCOMPLETE: the flow started tools/bench/run_measured.py inside the queue's own measured window; the timed-run lock refuses that (exit 3): the worker is removing the nested wrapper; quick again after (todo: build-165-configurable-onion)
    - 165, quick of 01:29 after the fix (valid record): clean: per-view protocol: the tuned onion is 23.5 % faster than winner 160's V2 setting (upper end 22.6 %) and 31.4 % faster than the whole mesh; tour protocol: 33.1 % faster than V2 and 41.0 % faster than the whole mesh; controls 0.08 % and 0.04 % (half-widths 0.15 %, 0.16 %); V2 itself 10 % faster than the whole mesh, as idea 149 measured: READY; full run estimated 33 min (todo: build-165-configurable-onion)
  - FULL-RUN BLOCK started 01:30, one at a time, estimates: 165 about 33 min; 157 (3 seeds) about 31 min; 162 about 30 min (as 146); 163 about 1.5 to 2 h (one seed); 149 confirmation at the middle setting about 1.5 h (GitHub Desktop closed by the owner; the invalid run's output kept as `full_middle_invalid_2026-11-18`); stop on a 30-minute stall or at 150 % of the block; then: record each, graduate a clean pass, audit a fail (todo: build-165-configurable-onion, confirm-157-three-seeds, build-162-146-tuned-baseline, build-163-jumpy-camera, all-gpu-learned-visibility)
  - [x] 165 FULL RUN 01:34-04:00 (146 min): PASS 3/3: per-view 31.1 / 14.7 / 12.1 % faster than winner 160's V2 setting and 42.0 / 40.3 / 51.7 % faster than the whole mesh; tour 46.7 / 42.6 / 53.1 % faster than the whole mesh; chosen setting K = 4, zone 4 degrees; holes 0.4 to 0.6 %; controls within 0.15 %; hardware record INVALID (one OneDrive sample at 8.5 %): NOT graduated: WAITS FOR OWNER (inbox graduate-165); to do: fix its estimate stage; read-only check of the reported grid points (todo: build-165-configurable-onion)
  - [x] 162 FULL RUN 04:09-04:19: PASS 3/3, clean (valid record, integrity OK): 32.7 / 38.7 / 46.3 % faster than the tuned flat frustum, 45.8 / 50.6 / 58.3 % faster than the whole mesh: GRADUATED, frozen (todo: build-162-146-tuned-baseline)
  - [x] 163 FULL RUN 04:23-07:36 (193 min, estimate 129; over the 3-hour limit by 13 min, recorded): measurement usable: V3 against the whole mesh +31 / +37 / +46 % at 0.125 degrees per frame, -23 / +13 / +32 % at 0.5, -148 / -47 / -3 % at 2; break-even speed 0.28 / 0.68 / 1.77 degrees per frame (todo: build-163-jumpy-camera)
  - [!] 157 FULL RUN: stopped itself in 35 s: the training stage is estimated at 2,442 s against a stage limit of 1,800 s: TO FIX (limit per seed), quick, then run (todo: confirm-157-three-seeds)
  - [!] 149 CONFIRMATION: NOT re-timed (the flow resumed finished stages in 30 s; the queue's VALID mark is wrong for the old timing): a real re-timing from the timing stage is to run (about 1.5 h); graduation stays with the owner (todo: all-gpu-learned-visibility)
- [x] AFTER THE BLOCK, done 07:59 (no run timing): workers: fix 157's stage limit; fix 165's estimate stage and check its reported grid points against the chosen one; the read-only check of idea 78; safe doc fixes (topic 9); the shared page for 149 / 160 with 165 and the jumpy-camera finding; then quick 157, full 157, 149's real re-timing (todo: confirm-157-three-seeds, build-165-configurable-onion, check-78-best-fixed-arm, topic-09-safe-doc-fixes, pages-shared-149-160)
- [x] 157 QUICK 08:06 (wiring) and FULL 08:10-08:13, 3 seeds: PASS 3/3, valid record: 0.9 % below AA-SAH (upper end 0.9934), 3.9 % below PCA, decision 1.5 us: clean, GRADUATED, frozen (todo: confirm-157-three-seeds)
- [x] IDEA 149, REAL RE-TIMING at the middle setting, 08:19-09:49: PASS 3/3, hardware VALID, controls within 0.04 %: V3 36.5 / 37.2 / 51.8 % faster than the whole mesh; agrees with the two earlier timings within 0.5 %: clean, GRADUATED, frozen (todo: all-gpu-learned-visibility)
- [~] **[->current<-]** REMAINING SMALL WORK (no run timing): safe doc fixes of old topic 9 (worker); close and rest notes of the older topics in todo.md and the catalog (104b, 105b, 16, 31, 78, the closed code-fix ideas); the handbook fact review; then the closing checks and the final report (todo: topic-09-safe-doc-fixes, topic-03-wider-mesh-best-four, topic-04-code-fix-prechecks, topic-05-successor-prechecks)
- [ ] STILL OPEN after these runs: safe doc fixes of old topic 9 (one worker); the snapshot regeneration for the owner's review sitting (topic 10); rest and close notes of the older topics in todo.md; the handbook fact review; then the closing checks and the final report (todo: topic-09-safe-doc-fixes, topic-10-one-review-sitting, topic-03-wider-mesh-best-four, topic-04-code-fix-prechecks, topic-05-successor-prechecks)
  - [x] DONE 04:01: FIX THE OWNER'S MERGE (owner 03:05: "can you fix it?"): OWNER'S RULING 03:05: "you ignore what was put there and continue with your work as the baseline truth": in the gap between two runs, with the lock free: fetch, merge with the `ours` strategy (local files stay exactly as they are; his two commits are recorded as merged, nothing of them taken over; no force push), push (todo: fix-owner-merge-todo-tail)
  - note on 165's estimate: the second quick run projected 33 min, the full run's own estimate 64 min, the first quick 114 min; pace so far matches 114; the main session lets it run to at most 171 min (150 % of 114) and has the estimate stage fixed afterwards (todo: build-165-configurable-onion)
- WAITS FOR OWNER (inbox, 2026-11-18): graduate-149; gate-155-which-baseline; gate-159-floor-and-length; views-256-or-108; gates-15-and-27; idea-63-room; earlier: the tie-outcome change in shared code, one snapshot review sitting, the RenderDoc checklist (todo: full-run-155-standard-gate, full-run-159-distance-gate, topic-03-wider-mesh-best-four, topic-04-code-fix-prechecks, topic-08-gate-rules-new-ideas, topic-10-one-review-sitting, topic-11-owner-checklist)
  - wave 1 workers (launched 23:36): audit_146_baseline, audit_147, precheck_148_wider_table, precheck_onion_configurable, precheck_149_jumpy_camera (reports in `.ignore/audit/*_2026-11-18.md`); gate_159, gate_155, confirm_157 (each edits its own idea folder; main session tests and re-pins after); page_145_user_name; old_hash_selftest. NO RUN may start until all have reported (todo: page-145-user-name, old-hash-selftest-02-07, confirm-157-three-seeds)
- [x] FULL RUNS of 18:26-20:33 (quiet machine, valid records, controls within 0.05 %), recorded as items 134-137: 149 PASS 3/3 at the fast setting (best V3: 83 / 68 / 67 % faster than the live culls, 37 / 37 / 52 % faster than the whole mesh; V2 15 / 29 / 45 % faster than the whole mesh; V1 and V4 slower than it); 160 PASS 3/3 (V2 alone, same numbers) NOT clean (V3 faster): WAITS FOR OWNER (inbox graduate-160) (todo: v2-only-twin-of-149); 146 PASS 3/3 (49 / 51 / 55 % faster than the flat frustum, 67 / 71 / 81 % faster than the box tree): clean, GRADUATED, frozen (todo: shadow-caster-table-frustum)
- [ ] pages for the new winners (146 now; 149 if its confirmation passes): one worker each, browser-checked, not published; only while no run is timing (todo: pages-for-new-winners)
- OWNER'S ANSWERS (owner, multiple choice, 2026-11-18 21:20), to be worked after idea 149's run ends, in this order; decisions file entry to write then (no other file changes while the run times):
  0. [x] DONE 21:51: decisions 138-140, rules section 17, handbook section 17, catalog notes, idea graph and cards rebuilt, goal prompt saved, checks, commit, push; still to do: the worker brief and the memory notes (todo: docs-of-evening-decisions)
  1. [x] DONE 21:51: idea 160 GRADUATED on the owner's decision (`winning_ideas/160_gpu_visibility_onion_cache/`); frozen (todo: graduate-160-owner-yes)
  2. [x] DONE 21:51: the structure-selection family at rest: 129, 143, 133 (catalog notes); no re-run of 156 (todo: rest-structure-family)
  3. [ ] gates DECLARED by the owner: 159 against the distance rule only, with the 40 dB floor, whole mesh reported; 155 the standard gate; write in, re-pin, tests (todo: full-run-159-distance-gate, full-run-155-standard-gate)
  4. [ ] quick runs of 159, 155 and 157 (3 seeds), each audited; then their full runs, one at a time, each estimated first (todo: full-run-159-distance-gate, full-run-155-standard-gate, confirm-157-three-seeds)
  5. [ ] read-only audits by workers, only while no run is timing: idea 147 (then graduate if clean); winner 146's baseline strength (todo: audit-147-then-graduate, audit-146-baseline)
  6. [ ] pre-checks from stored data: a wider table for 148; the adaptive onion on 160 with more paths; the jumpy-camera hit rate for 149 (todo: precheck-wider-table-148, adaptive-onion-configurable, stress-149-jumpy-camera)
  7. [ ] builds, each in a new folder, only where the pre-check shows room: the configurable onion (layers varied, tuned, quadrant / spatial buckets per layer, fault analysis; the owner's words are in the todo entry); the jumpy-camera variant of 149 (todo: adaptive-onion-configurable, stress-149-jumpy-camera)
  8. [ ] impostor idea: pre-check and plan to the owner if 149's confirmation passes (todo: impostor-after-149-confirmation)
  9. [x] DONE 21:51: idea 161 at rest (catalog note) (todo: rest-161)
- OWNER'S ANSWERS, second round (owner, multiple choice, 2026-11-18 21:31); ORDER after idea 149's run: pre-checks, audits and builds FIRST (workers, nothing timing), then all quick runs and the full runs of 159, 155, 157 in one quiet block (todo: order-prechecks-builds-first):
  10. [ ] rules to write down: ideas 23, 24, 98, 100, 108 frozen, not graduated; a pass whose only faster arm is a sibling winner graduates at once; the 3-hour run limit stays (todo: old-passes-frozen, clean-rule-sibling-winner, run-limit-stays-3h)
  11. [ ] if 149's middle run does not pass: park, read-only audit, then a multiple-choice question to the owner (todo: 149-middle-fail-path)
  12. [ ] the jumpy-camera variant of 149 is a measurement only; 146: a tuned-baseline variant if its audit finds the baseline weak; 148: a network-on-a-miss variant if the wider table cannot cover the views (todo: stress-149-measurement-only, 146-weak-baseline-variant, 148-fallback-network-on-miss)
  13. [ ] small fixes: the user name out of the 145 page; ideas 02-07 marked as known old records in the integrity self-test (todo: page-145-user-name, old-hash-selftest-02-07)
  14. [ ] the 11 older topics, answered: closed without work: topics 1, 2, 6, the v2 part of 7 (todo: topic-01-inference-per-idea, topic-02-winner-entries-closed, topic-06-leftovers-closed, topic-07-impostor-plan-v2-closed)
  15. [ ] older topics with work, by workers: room pre-checks for the code-fix ideas and the occlusion successors; new wider-mesh ideas for 15, 16, 27, 31 (pre-check first); safe doc fixes (todo: topic-04-code-fix-prechecks, topic-05-successor-prechecks, topic-03-wider-mesh-best-four, topic-09-safe-doc-fixes)
  16. WAITS FOR OWNER: the tie-outcome change in shared code (brought to him first); one review sitting of regenerated snapshots; his hands-on checklist (Intel 155U, RenderDoc) (todo: topic-08-gate-rules-new-ideas, topic-10-one-review-sitting, topic-11-owner-checklist)
  17. STANDING ANSWERS, third round (owner, multiple choice, 2026-11-18 21:32): new ideas born from this evening's answers run under the standard gate without asking again (pre-check with room, quick audited); 147: winner 145's frame rule decides, the summed number is reported; the onion is tuned on separate tuning views for whole frame time; wider-mesh ideas use the 9 merged meshes; pages: 146 its own, 149 and 160 one shared page; worker priority: the onion and 149 line first, older topics after; stop only when all is done (todo: standard-gate-for-new-ideas, 147-frame-rule-decides, onion-tuning-rules, wider-mesh-set-nine-meshes, pages-146-and-149-160-shared, worker-priority-onion-149-first, stop-only-when-all-done)
  18. STANDING (owner, 2026-11-18 22:53): the daily budget of 50 small workers is NOT a hard limit and may be exceeded; still none during a run, 20 at once; rules file and handbook to get the line when no run is timing (todo: worker-budget-not-hard)
  19. [ ] the Intel 155U laptop is out (owner, 22:54: too slow): close the old entries that need it; the owner's checklist is RenderDoc only (todo: intel-155u-entries-closed)
- QUICK RUNS of 18:13-18:25 (quiet machine, valid records), read by the main session: 149: clean, control 0.05 %; at T100k V3 26.7 % and V2 6.4 % faster than the whole mesh; V1 and V4 slower than it; 160 (own run): the same within 0.1 %; 146 on the real mesh T100k_1: PASS in quick: the table is 42 % faster than the flat frustum loop and 63 % faster than the box-tree test (the tree is 55 % slower than the flat loop here), control 0.06 %
- FULL RUNS of 16:58-17:40 (quiet machine, valid records): 156 FAIL 3 of 4 on its measurement gate (one noisy control), finding: no room in time for a per-view structure choice (item 131; parked for the owner); 148 INCOMPLETE: its table serves 33 % of the test views, under its own 50 % guard (item 132; parked for the owner); 149 ERROR after 35 s: an exact test hid 2 visible cases on T100k_2 (being fixed); 160 the same error (same tool)
- QUICK RUNS of 16:13-16:53 (quiet machine, all hardware records VALID), read by the main session:
  - 149: ran to the end; control 0.07 % (limit 0.5 %); at T100k V3 is 26.9 % and V2 6.6 % faster than the whole mesh, V1 and V4 slower than it (236 % and 166 %); ready: full run started
  - 160 (its own run): the same picture within 0.1 %: V2 6.6 % faster than the whole mesh; ready: full run queued
  - 156: 4 of 4 units meet its measurement gate; ready: full run queued
  - 148: PASS in quick: the table is 32 % faster than the binned baseline (upper end 23 %), control 0.15 %; marked UNEARNED by its own flow (its light lists hold 4.2 times the exact pairs); gate confirmed by the owner: full run queued; a pass would not be clean
  - 155 (on T100k_3): PASS in quick: 51 % faster than the whole mesh (upper end 49 %); the fixed mask is at 25 % of the whole mesh; WAITS FOR OWNER (gate proposed) (todo: quick-mesh-155)
  - 146: INCOMPLETE: control 0.33 % from 1 against 0.25 %; its quick mode still times the toy mesh: TO FIX (quick on T100k_1), then quick again (todo: tree-baseline-146); first numbers on the toy mesh: table 1.4 % faster than the flat loop, the box tree 20 % SLOWER than the flat loop
  - 158: ran to the end: the onion is 6.2 times slower than the whole mesh and 8.6 times slower than the fixed mask; 0 % hits; even its live-cache arm is 4 times slower than the whole mesh: NO ROOM: put to rest by the rule (no full run) (todo: complete-or-rest-158)
  - 159: ERROR in its score stage (a missing column `frame_sum_ns`): TO FIX, then quick again (todo: part-lod-table-variant)
- AT REST (owner, multiple choice, 2026-11-18: "Rest both, no variants"): idea 153 (no room; idea 148 stays queued) and idea 126 (its prediction is usable on about 0.2 % of frames; covered by idea 149's V1) (todo: gpu-infer-rerun-140, rest-126-free-view)
- AT REST (owner 2026-11-18 12:20, removed from the queue): the GPU re-run variants of 120 and 102 (no room to win even with free inference); also not to be queued: 128 (pre-check: no room on 2 of 3 meshes)
- GLOBAL RULE (owner, 2026-11-18): inference runs where its answer is used: CPU work -> inference on the CPU (unless the network is too large, then the GPU); GPU work -> the model on the GPU. Training always on the GPU. For CPU work the GPU is used only when GPU inference + wait + overhead clearly beats the CPU inference.
- ABSOLUTE (owner, 2026-11-18 12:25): NO CPU TRAINING, EVER. The queue itself is to refuse any idea that trains or runs a network on the CPU (todo: queue-refuses-cpu-network-work); until that is built, each idea is scanned by hand before it is queued.
- SECOND WAVE (owner 2026-11-18 12:50: "check the queue for other queued work that isnt runs ... and launch sub agents for it"; 7 haiku workers): idea 158 (onion low-latency on the GPU, with the anchored-onion variant of 125), Vercel preparation, the queue's own guard against CPU network work, idea 123's CPU inference removed, options for the impostor plan, two read-only audits of today's builds (150, 153, 156, 157, 131)
- OWNER'S ANSWERS after the wave (multiple choice, 2026-11-18): idea 131: quick run only, then decide; idea 157: its small CPU decision path is accepted (used on the CPU, about 2.4 us per view; training stays on the GPU); ideas 153 and 126: the owner asked what can be learned / whether there is room: answered, decision pending
- HOLD LIFTED: every worker of the build wave has reported and the work is tested and committed (the owner's condition "no runs until all are done")
- OWNER'S ANSWERS (owner, multiple choice, 2026-11-18 15:00): 147: 145's frame rule, run full; 146: add a box-tree frustum baseline, quick again, then full; 157 and 129: run both full runs; 131: at rest, new idea 159 for network 56 alone; 149: gate fixed by the owner: must beat both the live culls and the whole mesh; verdict on the best of four in 149 and on V2 alone in a second idea (160); timing fast first, then the middle setting if it passes (todo: owner-answers-after-quick-audit)
- LIFELINE RULE (owner, 2026-11-18 14:30): this file is the main session's lifeline: it is edited and updated at the END OF EVERY STEP (a run ended, a result recorded, a worker reported, a build merged, a commit made, a decision parked or answered), before the next step starts. Goal of 2026-11-18 (multi-day, owner away): the full text is in the session's goal; owner decisions are parked in `.ignore/todo/owner_inbox.md`; reports go to `.ignore/todo/status_log.md`.
- LIMITS FOR UNATTENDED WORK (owner, multiple choice, 2026-11-18 15:00): one full run estimated at 3 hours at most, else it waits for the owner; stop a run at 150 % of its estimate; a page is built for each new winner; if usage runs low, runs and records first and workers one at a time; the impostor idea waits for 149's result (todo: unattended-run-limits)
- ORDER NOW (main session's plan of 2026-11-18 14:25, built from the owner's answers of 15:00 and 15:10 and his standing orders; items marked OWNER need his answer first):
  1. DONE 15:20: the three short full runs: 157 PASS 1/1 (0.9 % below AA-SAH; parked for the owner: gate only proposed, one seed) (item 126); 129 FAIL 0/2 (item 127; audit running); 147 PASS 3/3 (18 % / 22 % / 33 % faster than the whole mesh; parked for the owner: not clean, the plain table is 0.5 % faster at T100k) (item 128) (todo: full-runs-157-129-147)
  2. record each result; a clean PASS graduates at once and he is told; a PASS that is not clean goes to him first; a FAIL gets an audit (todo: full-runs-157-129-147)
  3. builds by workers, only while no run is timing: steadier timing for idea 149 (its control varied 0.82 % against 0.5 %); the V2-only twin of 149 (new folder); the box-tree frustum baseline for 146; the pre-check of the adaptive onion from idea 131's stored data (todo: adaptive-onion-fault-density); quick-mode control of 148; idea 149's gate written as declared (todo: timing-149-control, v2-only-twin-of-149, tree-baseline-146, adaptive-onion-fault-density, quick-control-148, declare-gate-149)
  4. quick runs of what was built or fixed (149, 146, 148, 155 on another mesh), each audited, one table to the owner (todo: quick-runs-first-then-audit)
  5. idea 149's full run: the fast setting first, then the middle setting if it passes (its gate is fixed by the owner: best of four variants, must beat both the live culls and the whole mesh) (todo: all-gpu-learned-visibility)
  6. idea 146's full run (about 1 h), after its baseline and quick run (todo: tree-baseline-146)
  7. OWNER ANSWERED (owner, multiple choice, 2026-11-18 14:40): 150 at rest; 154 at rest with a table variant to build (todo: part-lod-table-variant); 155: one quick run on another mesh, then decide (todo: quick-mesh-155); 158: completed AND the adaptive onion built (todo: complete-or-rest-158, adaptive-onion-fault-density); guards: all four groups to build in the run queue (todo: handbook-gaps-enforcement). SECOND ANSWERS (owner, multiple choice, 2026-11-18 14:50): the STANDARD GATE is authorised for the new builds (todo: standard-gate-authorised); gates of 146 and 156 confirmed (todo: tree-baseline-146, gate-156-measurement); the 11 older topics wait for his return; pages cleaned up before publishing (todo: pages-privacy-cleanup). WAITS FOR HIS RETURN: the 11 older topics; the impostor idea waits for 149's result. The inbox holds: graduate 147? graduate 157? what after 129's fail? adaptive onion after its pre-check? gate of the 154 table variant?
  8. WAITS FOR OWNER (parked in owner_inbox.md), not blocking: the 11 owner-gated topics (left for his return), the impostor plan (todo: owner-gated-entries-grouped-mcq, learned-impostor-visibility); TO DO from his answers: the guards in the run queue, the pages clean-up (todo: handbook-gaps-enforcement, pages-privacy-cleanup)
  9. closing checks and the final plain-language report
  - at rest, not run: 126, 153, 131, 128, 150, 154, 158, the variants of 120 and 102; blocked: 143 and 133 (wait for idea 156's result)
- [x] rule: the CPU-inference pre-check covers every stage that runs a network, timed or not, with a time estimate per stage before a run is queued (todo: precheck-covers-preparation-stages)
- [ ] STAGED by the owner 2026-11-18 for fix -> re-run with GPU-side inference (new variant folder each, pre-check, quick, then full):
  - [ ] idea 150 (109 with a GPU network): BUILT, not run; owner confirms the gate (todo: gpu-infer-rerun-109)
  - [ ] idea 154 (124 with quality margin and a GPU network): BUILT, not run; owner confirms the gate (todo: gpu-infer-rerun-124)
- [x] sweep done: GPU inference alone flips none; maybe 140, 109, 121, 124; 120 and 102 have no room (todo: gpu-inference-benefit-sweep)
- [x] run-time inference on the GPU for 126 and 131 (built, not run) and the rule in section 14; (owner 2026-11-18; not covered by the training fix) (todo: runtime-onnx-inference-on-gpu)
  - rule: GPU when the result is used on the GPU (model on the GPU, direct interaction), when the inference is live, or when it is expensive
  - order: 126 finishes (CPU reference); 131 held; 148, 147, 146 run; then 126 and 131 again with GPU inference
- [x] 131: move the envelopes stage to the GPU, check equal answers, then queue its full run again (todo: onion-anchor-envelopes-on-gpu)

## 2. At the pause after 122 (in this order)

- [x] record 122's verdict and audit: FAIL 0/3, DROP against the untimed back-face baseline (items 110-111)
- [x] workflow lint: every queue id has a todo entry (`tests/lint/test_queue_todo_ids.py`)
- [x] todo.md sweep: 300 open entries graded by 15 read-only agents; 26 ticked done, 39 closed as no longer valid; 121 wait on the owner; table in `.ignore/audit/todo_sweep_2026-11-17.tsv` (item 118)
- [x] repo rule (owner, 2026-11-17; item 112): a winning idea is never changed without the owner's multiple-choice confirmation ("Are you sure you want to change winning idea <id>?" yes / no / create a variant winning idea instead / other; no answer is not a yes); write it into `.agents/AGENTS.md`, `playground/PLAYGROUND_RULES.md` and owner_decisions (todo: pending)
- [x] write the owner's rules into owner_decisions (items 113-115): holes are not a pass/fail criterion; the four failure sources as a pre-run check (model fit, data density, inference format, CPU inference for GPU work) (todo: shared-headroom-precheck, to extend)

## 3. Builds waiting (build only; each in its own new folder)

- [x] 109 fixed variant = idea 146_shadow_caster_table_frustum, BUILT (item 119; todo: shadow-caster-table-frustum): keep-list AND light frustum, table over light poses, more light poses, small native INT8 net for misses, decision + hand-off counted (todo: pending)
- [x] 121 fixed variant = idea 147_one_mesh_table_normal_bins, BUILT (item 119; todo: one-mesh-table-normal-bins): idea 145's table draw + direction-binned ranges per cell (no back faces sent), baseline = whole mesh with GPU back-face culling, decision counted (todo: pending; link redesign-99)
- [x] 140 fixed variant = idea 148_tiled_lights_binned_baseline, BUILT (item 119; todo: new-148-tiled-lights-binned): a binned light-to-tile baseline first, report the room; then a table that covers the views + small native net for misses, decision counted (todo: pending)
- [ ] 132: no separate fix (idea 145 is its table asked the right question, a win); finer-table version only if the owner asks
- [x] graduate 125, recorded as a speed win (item 116; owner override; weights not copied)
- [x] graduate 145 (item 116; owner override)
- [x] Babylon.js interactive page, idea 125, in `.dsh/artifacts/nosp-125-live-cache-rebuilt/` (DONE, item 119)
- [x] Babylon.js interactive page, idea 145, in `.dsh/artifacts/nosp-145-table-vs-live-occlusion/` (DONE, item 119)
- [x] Babylon.js page for ideas 134-136, in `.dsh/artifacts/nosp-134-136-node-pruning/` (DONE, item 119; todo: babylon-node-pruning-page)
- [x] rework the three NEW Babylon.js pages only (125, 145, 134-136; the six older pages wait) as guided, simpler, more interactive demos; after the queue ends (owner's choice) (todo: babylon-pages-rework)
- [x] in that rework: each page says plainly whether and when a network is used (145 = a network's answers cached ahead of time, no network at run time) (todo: babylon-pages-say-where-the-network-is)
- [ ] NEW IDEA (owner 2026-11-18): one GPU-side network for occlusion + frustum + back-face, with onion caching, gated on the summed cost of the live GPU culls; CPU only starts the frame; variants V1-V4; pre-check first, build only (todo: all-gpu-learned-visibility)
  - owner 2026-11-18 11:05: all four variants in one build; pre-check first, gate fixed after its numbers; owner's pasted architecture is the design input (plan file to write at the next pause); owner: "this is the direction"
- [ ] handbook gaps: spoken rules now written (rules section 15); ten enforcement gaps for the owner to choose (todo: handbook-gaps-enforcement)
- [ ] idea 161 (idea 147 with everything per frame on the GPU; owner's order 2026-11-18 17:15): index folder created; PRE-CHECK: not enough room (1-3 us to gain, a compute pass costs about 6 us); NOT BUILT; WAITS FOR OWNER (todo: table-normal-bins-all-gpu)
- [ ] NEW IDEA (owner 2026-11-18): onion cache with spheres that adapt to the local fault rate: more and smaller where the answer is complex, one large where it is stable; pre-check from idea 131's stored data first; merges with the new idea for network 56 (id 159) (todo: adaptive-onion-fault-density)
- [ ] workflow map file in `doc/workflow/` (todo: workflow-map-file); first version written; being extended: temperature controls, audit flow, CPU and GPU checks, graduation, system requirements, how we converse; plus ten exhaustive chapters in `doc/workflow/chapters/` (owner: no detail is too much detail)
- [ ] idea 158 (the onion as a low-latency layer on the GPU, with the anchored-onion variant of 125): BUILT IN PART, blocked at its timing stage (a missing triangle-to-group map); owner decides: complete it or rest;: new folder, native hit path, non-blocking miss path, p50 / p95 / p99 measured, pre-check first, build only (todo: onion-low-latency-inference)
  - design added 2026-11-18: GPU inference + cache, both on the GPU (hit: GPU lookup; miss: GPU network writes into the GPU cache; live refill)
- [x] variant of 125 with idea 131's anchored onion: one build with idea 158; (new folder; 125 untouched) (todo: live-cache-anchored-onion-variant)
- [ ] idea 155 (122's pooled mask alone): BUILT, not run; owner confirms the gate (todo: pooled-masks-whole-mesh-variant)
- [x] pre-check of 128, 129, 143: 128 do not run (no room on 2 of 3 meshes); 129 can be queued, low odds; 143 waits for structure-time-check (todo: precheck-128-129-143)
- [x] verify only: ViewpointMetricProfiler.cpp:206: not a bug, no verdict changes (todo: viewpoint-profiler-estimate-check)
- [x] correct the todo text for ideas 23 and 24: the verdict files stand (todo: verdicts-23-24-record-fix)
- [x] Vercel preparation of `.dsh/artifacts` (owner deploys; privacy points to decide) (todo: vercel-artifact-prep)
- [ ] the 121 owner-gated entries as a grouped multiple-choice list, after the queue (todo: owner-gated-entries-grouped-mcq)
- [x] standing rule: a clean full-run PASS is graduated at once; write it into PLAYGROUND_RULES section 11 (todo: auto-graduate-clean-pass)
- [x] GPU training for every new idea, three guards against CPU training (todo: gpu-training-shared-option)
- [x] close idea 79, superseded by 89 (todo: close-idea-79)
- [x] write the 16 multiple-choice answers of 2026-11-18 into owner_decisions (todo: mcq-answers-2026-11-18)
- [x] variant of 124 with a quality margin: built as idea 154 (todo: part-lod-margin-variant)
- [ ] idea 156 (structure walk time check): BUILT, not run; then the structure-selection decisions (todo: structure-time-check)
- [ ] 144 REITERATE variant: WAITS for the structure-time-check result (owner 2026-11-18)
- [ ] idea 157 (130 with offset bins): BUILT, not run; blocked until the owner decides on its CPU decision path; (todo: grid-classifier-offset-bins)
- [x] new pins for 133 and 123: filled (123: tests 52, 133: tests 43, integrity OK); 123 still has CPU inference timed per view: fix before any run; 133 held by structure-time-check
- [ ] failure breakdown standard helper (todo: failure-breakdown-standard)
- [ ] learned impostor visibility: options file ready, to ask the owner (todo: learned-impostor-visibility)

## 4. Runs waiting (timed; one at a time)

- [x] 124_occlusion_visible_part_lod: FAIL 1/3 (items 120, 121; cause training_data)
- [ ] 131_onion_anchor_gating (quick ERROR fixed: integrity false alarm)
- [x] 126_free_view_predictive_masks: at rest (owner 2026-11-18)
- [x] 128, 129, 143 pre-checked 2026-11-18: 128 at rest (no room on 2 of 3 meshes); 129 may be queued (low odds; no network); 143 waits for the structure time check
- [ ] 146_shadow_caster_table_frustum (109 fixed), quick then full (1-2 h)
- [ ] 147_one_mesh_table_normal_bins (121 fixed), quick then full (1-1.5 h)
- [ ] 148_tiled_lights_binned_baseline (140 fixed), quick then full (25-35 min); gate confirmed by the owner 2026-11-18

## 5. Records to correct

- [x] (item 115) 121: from "dropped, no headroom" to "failed against an unfair baseline; wins the draw vs the whole mesh by 19-31 %; loses on unoptimised inference; table form = idea 145"; flag: optimise and clean up
- [x] (item 115) 109: from DROP to "fix and re-run" (design bug + unoptimised model, not the idea)
- [x] (items 115-116) 125: speed win vs the whole mesh (16 % / 13 % / 25 %, all costs counted); the fixed mask is faster still; holes not measured

## 6. End of queue (goal steps 4, 6, 7)

- [x] near-miss audits: 14 ideas, all DROP (item 117; todo: near-miss-failure-audit)
- [ ] closing checks: build_ideas_docs --check, build_idea_lineage --check, test_ideas_docs, test_idea_lineage, test_todo_tick_consistency, test_winning_ideas, critical-path --check
- [ ] final plain-language report

## 7. Done today (2026-11-17)

- [x] 130 view-param grid classifier: FAIL 0/1; audit REITERATE (offset head) (items 83-84)
- [x] 132 bucket answer table: INCOMPLETE; audit DROP; its table wins as idea 145 (items 85-86)
- [x] 145 table vs live occlusion: PASS 3/3, a win (holes accepted by the owner) (items 90-91, 104)
- [x] 127 onion inference hysteresis: INCOMPLETE; audit DROP, nothing to reuse (items 92-93)
- [x] 139 instance culling table: PASS 3/3 by the rule; a geometry table beats the network (items 94, 96)
- [x] 140 tiled light lists counted: PASS 3/3 by the rule; loses with inference counted (items 95, 97)
- [x] 121 one-mesh cell mask: FAIL 0/3 (items 98-99); record to correct, see section 5
- [!] 124 quick ERROR, fixed (item 100); waits in section 4
- [x] 125 live cache rebuilt: PASS 3/3 (items 101-102); to graduate
- [!] 131 quick ERROR, fixed (item 103); waits in section 4
- [!] 126 quick ERROR, fixed (item 105); waits in section 4
- [x] 109 shadow caster culling: FAIL 0/3 (items 108-109); fix and re-run, see sections 3 to 5
- [x] idea graph rebuilt with 139-145 (item 106); Babylon.js skill copied in (item 107)
