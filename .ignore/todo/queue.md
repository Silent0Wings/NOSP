# Queue: what is running, what waits, what is done

Workflow (owner, 2026-11-17): every task is a full entry in `todo.md` and one line here, by the same id, in the order it
will happen. The marker `[->current<-]` shows where the session is. Updated at every queue pause. The older
`queue_task.md` (2026-10-28) is a past queue, kept as history.

**Repo rule:** WINNING IDEAS ARE FROZEN (owner rule, 2026-11-17): never change a winning idea (anything under winning_ideas/, a graduated idea's playground folder, or an idea recorded as a win, e.g. 125, 145): no edit, rebuild, re-pin or re-run of its code, config, tool or recorded output, unless the owner confirms through a multiple-choice question: "Are you sure you want to change winning idea <id>?" with the options [yes] [no] [create a variant winning idea instead] [other]. No answer is NOT a yes. Improvements go in a new variant folder. Reading and copying from a winner are allowed. Subagents get this rule in their brief.

**Winners as of 2026-11-19 (all frozen):** 09, 14, 47, 56, 59, 61, 62, 75, 81, 125, 145, 146, 147, 149, 157, 160, 162, 164, 165. Frozen without graduation: 23, 24, 98, 100, 108.

Status: `[ ]` waiting, `[~]` running, `[x]` done, `[!]` stopped, `(todo: ...)` = the todo.md id; `(todo: pending)` = the
todo.md entry is still to be written at the next pause.

Last update: 2026-11-21 18:05 by the machine's clock (visual debug view done (item 244); nothing running.)

## 1. Running now

- [x] losing ideas investigation (owner 2026-11-24): read-only review of losing ideas 17, 22, 26, 27, 28, 30 (how each failure was implemented and whether it is proven) plus a survey of two-layer inference (immediate + prefetch); investigation only; no reruns decided. 2026-11-24: findings reported (26 and 27 read in depth; 17, 22, 28, 30 from the book text only) (todo: losing-ideas-investigation-2026-11-24) DONE 2026-11-24: the owner chose: fix the book's statements for ideas 17, 28 and 30, and new ideas 177, 178, 179 and 180
- [x] book: correct the statements of losing ideas 17, 22, 26, 27, 28, 30 from the 2026-11-24 investigation; remove the word agent from every tex file (ideas 13 and 28); explain Level in the book; rebuild the PDFs (todo: losing-book-fix-2026-11-24) DONE 2026-11-24: commit 41f822133
- [x] idea 177 (variant of 22, owner MCQ 2026-11-24): plan + proposed gate for an interpolation holdout (unseen views within a set distance of trained views, results by distance bin), early-stopping fix, GPU training; plan only, gate waits for the owner (todo: idea-177-plan) DONE 2026-11-24: .ignore/implementation/plan_177_axis_split_near_view_holdout.md; owner chose the gate: all 8 seeds pass on the near views (option 1)
- [x] idea 178 (re-check of 26, recommended option taken, owner did not answer): plan + proposed gate: measure the real swap cost in ms, oracle on dragon_res1 and a path with really different views; close for good if the free-swap gain stays under 2 %; plan only, gate waits for the owner (todo: idea-178-plan) DONE 2026-11-24: .ignore/implementation/plan_178_path_swap_recheck.md; owner chose the rule: close under 2 %, open the network stage at 5 % or more (option 1)
- [x] idea 177: build from the plan (own folder, GPU training only, gate option 1 confirmed by the owner 2026-11-24), small tests only; NO flow runs (todo: idea-177-build) DONE 2026-11-24: playground/177_axis_split_near_view_holdout/ (Python and configs only; 106 small tests pass, GPU smoke of the trainer on cuda; integrity static not broken; gate in configs/gate.yaml CONFIRMED by the owner 2026-11-24); no flow run; band 0-3 degrees is empty by geometry (lattice 3.08 degrees apart), near views unchanged; catalog entry and lineage still to add (main session)
- [ ] HIGH PRIORITY, waits for the owner's OK: idea 177 runs: quick run (about 4 min, limit 8 min) `scripts\watched_run.py 480 300 ... run_all.bat --quick`, audit, then the full run on high_depth_complexity (estimate 120 min: collection 30, GPU training 15, scoring 60 to 75; limit 4 h, stall 15 min) `scripts\watched_run.py 14400 900 ... run_all.bat` or a run-queue line `177_axis_split_near_view_holdout --estimate-min 120`; then, as a second line, bunny and dragon_res3 reported only (`scripts\run_mesh_report.py`, about 4 to 6 h); full commands in the todo entry and the idea's README (todo: idea-177-run)
- [x] idea 178: build stage 1 from the plan (own folder, no network, rule option 1 confirmed by the owner 2026-11-24), small tests only; NO flow runs (todo: idea-178-build) DONE 2026-11-24: playground/178_path_swap_recheck/ (tool build/bin/nosp_x178_swap_cost.exe in the root CMakeLists.txt, 0 warnings; 76 small tests pass; integrity static OK; rule in configs/gate.yaml CONFIRMED by the owner 2026-11-24); no flow run; catalog entry, lineage and README card still to add (main session)
- [ ] idea 178: owner-run, quick first: `playground\178_path_swap_recheck\run_all.bat --quick` (about 4 minutes, timeout 8 minutes, wiring only, ends INCOMPLETE); then full: `playground\178_path_swap_recheck\run_all.bat` (about 4 to 7 hours, about 1.5 to 3 hours if the free-swap gain is under 1 % everywhere; timeout 14 hours; stall = no new log line for 30 minutes); waits for the owner's OK; needs a quiet machine for timing (stages measure and measure_sweeps), on mains power; no network, CPU only, the GPU only times a buffer upload (todo: idea-178-run)
- [x] idea 179 (variant of 27, recommended option taken, owner did not answer): plan + proposed gate: large meshes, majority-of-large-meshes gate with small meshes as a stated limit, GPU training, fast scoring, frame time with inference counted, against winner 145; plan only, gate waits for the owner (todo: idea-179-plan) DONE 2026-11-24: .ignore/implementation/plan_179_curved_occlusion_large_meshes.md; owner chose the gate: faster than the whole-mesh draw on 8 of 12 large meshes (option A)
- [x] idea 180 (two-layer inference, recommended option taken, owner did not answer): plan + proposed gate: new variant of the 160/165 onion cache logic (winners untouched) with answer-now + prefetch for the velocity-predicted view, reusing 158's prefetch arm and a fixed 126 predictor, tested on 163's fast turns; plan only, gate waits for the owner (todo: idea-180-plan) DONE 2026-11-24: .ignore/implementation/plan_180_two_layer_prefetch_onion.md; owner chose the gate: faster on average than winner 160 (option A)
- [x] idea 179: build from the plan (own folder, GPU training and GPU scoring, gate option A confirmed by the owner 2026-11-24), small tests only; NO flow runs (todo: idea-179-build) DONE 2026-11-24: playground/179_curved_occlusion_large_meshes/ (tool build-variants/x179/bin/nosp_x179_curved_field.exe, built by its own cpp/CMakeLists.txt as idea 174, root CMakeLists.txt not touched, 0 warnings; tool self-check 0 failures; 74 small tests pass; integrity static OK; gate option A in configs/gate.yaml CONFIRMED by the owner 2026-11-24; the plan's early stops kept, they end INCOMPLETE); no flow run, no labels, no training, no timing; catalog entry, lineage and README card still to add (main session); deviations listed in the README (labels made by this tool on the GPU, field frame = mesh bounds, arms whole_orig and field_vs added)
- [ ] HIGH PRIORITY, waits for the owner's OK: idea 179 runs, quick first: `playground\179_curved_occlusion_large_meshes\run_all.bat --quick` (about 10 to 15 minutes, timeout 30 minutes, stall = no new log line for 5 minutes; dragon_res3 and T100k_1, one seed; wiring, rates and early stop 4 only, ends INCOMPLETE); read its pictures and the full-run estimate it prints; then full: `playground\179_curved_occlusion_large_meshes\run_all.bat` (rough estimate 2.5 to 3 hours: labels 15 minutes, GPU training about 70, timing about 60, checks 15; the flow refuses above 180 minutes; timeout 2 times the quick run's own estimate; stall = no new log line for 10 minutes; one 50 minute cooldown after about 2 hours unless the GPU is below 47 C); waits for the owner's OK; needs a quiet machine for timing (stages probe and timing), on mains power, RTX 3080; training on CUDA only (a CPU device is an error); an early stop ends INCOMPLETE with its reason and waits for the owner (todo: idea-179-run)
- [x] idea 180: rule simulation first, then build from the plan (own folder, winners untouched, gate option A confirmed by the owner 2026-11-24), small tests only; NO flow runs (todo: idea-180-build) DONE 2026-11-24: step 1 (rule simulation, CPU only, no early stop): two160 cuts network runs vs V2 by 52 % on 160's own path (25 % of it from keeping two lists, control V2_k2) and by 26 % on the 0.5 degrees per frame path; 0 % at 2 degrees per frame; zone-prediction hit rate 100 % on constant turns; 126's predictor replayed: within tolerance on 0.14 % of frames (its paths have no momentum). Step 2 BUILT, NOT RUN: `playground/180_two_layer_prefetch_onion/` (tool `build-variants/x180`, 0 warnings, self-check ok; 80 tests pass; gate option A in `configs/gate.yaml`, CONFIRMED by the owner 2026-11-24; record `playground/_output/180_two_layer_prefetch_onion/step1_rule_sim/rule_sim.md`); runs: idea-180-run
- [ ] idea 180 runs, owner-run, waits for the owner's OK, needs a quiet machine: quick `playground\180_two_layer_prefetch_onion\run_all.bat --quick` (about 10 to 15 minutes, timeout 30 minutes), then full `playground\180_two_layer_prefetch_onion\run_all.bat` (about 3 to 3.5 hours, timeout 2 x the quick run's estimate, stall watch 10 minutes, one 50-minute cooldown after about 2 hours unless the GPU is below 47 C); screenshots read before a result is accepted (todo: idea-180-run) QUICK RUN DONE 2026-11-25 (wiring only, not a result): first try ERROR in the rule-against-tool check (pf158, views 924/926); cause was the Python rule (np.dot sum order on zone-edge frames), tool was right; rule fixed, 89 tests, re-run ended INCOMPLETE by design, no ERROR, 96 screenshots read. ITS FULL-RUN ESTIMATE IS 352 MINUTES (timing stage), over the flow's stop line of 270: the full run would stop at its estimate stage; owner decides.

### ORDER AFTER IDEA 155's RUN (owner's answers, multiple choice, 2026-11-19 12:34)

- [x] 1. DONE 13:28: idea 155 FAIL 0/3 recorded (items 158, 160); at rest (todo: record-155-as-is)
- [x] 1b. DONE 13:28: idea 165 GRADUATED on the owner's decision; frozen; 18 winners (todo: graduate-165-now)
- [x] 2. DONE: idea 164 built, run, PASS 3/3, graduated on the owner's decision (2026-11-19)
- [x] 3. DONE 2026-11-19: 164's plain arm and gate; 159 at 12 rounds; the four rule gaps; rules and handbook; rest notes
  - 13:35: DONE of these: 159 at 12 rounds with the owner's reading of the floor (34 tests); run limits and the commit check in tools/runq (245 tests); run-queue tests registered in CMakeLists.txt; 1,133 old .bin outputs untracked; rules: 108 views, strict load rule, shared-code patches; rest notes for 15, 27, 63, 155 and the impostor idea. NOT a gap after all: `playground/compare_all.bat` exists, so rules 6 and 10 are right and were not changed. OPEN: 164 (worker). (todo: rule-gaps-four)
- [x] 4. DONE 2026-11-19: quick runs of 159 and 164 audited
- [x] 5. DONE 2026-11-19: 159 FAIL (the level-of-detail line at rest, owner); 164 PASS 3/3, graduated
- [x] 6. shared-code patches: ALL ANSWERED 04:07: guard report outside shared code, phase timing accepted, tie outcome held (items 210, 212)
  - 13:30: guard report: patch prepared and NOT applied (it would mark all 146 verdicts as from older code); the same helper placed in `tools/runq/guard_report.py` (11 tests), which changes no record; the owner informed (inbox guard-report-not-in-shared-code); next: phase timing, in the run-queue tools where possible (todo: patch-order-guard-report-first)
- [x] 7. DONE: the real scene test: harness 166; winners 171, 168, 169, 174; 167 invalid; 170 a note; 176 at rest; 175 built, waits for a quiet machine
  - 13:33: PLAN WRITTEN (`.ignore/implementation/plan_real_scene_test.md`) with a pre-check (a model, not measured): against per-object culling, 165's tuned onion +9 / +23 / +27 %, 149's table -4 / +7 / +11 %, 160's onion -21 / -14 / -12 %, stored tables +16 to +25 %, shadow tables +7 to +9 % with a fixed light, build-time winners under 2 %. Owner's answers 13:33: all nine meshes with more copies (about 2.5 / 10 / 40 million triangles); build-time winners reported apart; shadow gate with a fixed light; all three caches built. NOW: idea 166, the scene harness, by a worker (todo: real-scene-test-answers)
- WAITS FOR OWNER, no work now: the snapshot review sitting (he says when); the RenderDoc checklist (todo: snapshots-later, topic-11-owner-checklist)
- STANDING: any load sample over the limit keeps a hardware record invalid (todo: load-rule-strict)

### STATE AT CLOSE (2026-11-19 10:29)

- [x] QUICK RUNS of 13:50-13:58 (valid records), read by the main session: 159: clean: 10.8 % faster than the distance rule (upper end 9.5 %), 8.3 % of views under 40 dB (limit 10 %), 11.2 % slower than the whole mesh (reported), control 0.22 %: READY, full run estimate 175 min; 164: ERROR after 30 s: "idea 140 has ['quick_pair'], expected ['T100k_1']": a leftover dependency on idea 140's quick output in a flow that has no network: TO FIX, then quick again (todo: run-159-12-rounds, gate-164-plain-arm)
- [x] WORKERS reported 14:04: 164's source stage fixed; idea 166's tool: steps 1 to 3 of 4 build and pass (copy of 149's tool; scene mode with draw_all; per-object frustum with 0 differences on 200 poses; indicative on S10: draw_all about 281 us per frame, frustum about 100 us with 3.8 of 10 objects kept); STILL TO BUILD for 166: the depth-pyramid arm and its twin, the flow, the tool pin (todo: real-scene-test-answers)
- [x] 164 QUICK RUN 14:08-14:09 (valid record), read by the main session: the flow runs end to end on T100k_1 (12 views): the wide table is 43.5 % faster than the binned baseline and 86.5 % faster than the plain no-tiling arm; every quick view served; 0 missed light-tile pairs; lists 3.9 times the exact ones, their cost now inside the timed work; table 413 MiB (limit 512); control 0.27 % against a limit of 0.25 % on 12 views (so the quick verdict reads INCOMPLETE): READY, risk noted: the full run has 108 views per mesh; if its control fails, the result is recorded as incomplete (todo: gate-164-plain-arm)
- [!] 164 FULL RUN 14:13: NOT STARTED by its own flow (30 s): "NO COMPLETED QUICK RUN": the quick run's control read 0.27 % against 0.25 % on 12 views, so the quick ended INCOMPLETE and wrote no estimate the full run accepts; not a verdict. TO FIX when no run is timing: a steadier quick control (more views or rounds in quick mode) so that the quick run completes; then quick, audit, full run with --estimate-min 87 (todo: gate-164-plain-arm)
- [x] 159 FULL RUN 14:17-15:39 (82 min of an estimated 175; valid record): FAIL, stopped early by its best-case guard: 25.5 / 55.1 / 46.6 % of the best case's views under 40 dB (limit 10 %); the best case would be 27 / 22 / 13 % faster than the distance rule (todo: run-159-12-rounds)
- [x] IDEA 166 built 15:53: depth-pyramid arm and its twin (previous frame's depth, 0 wrongly dropped object-frames in 1,898 checked on S10), the flow, 37 tests, pins and integrity clean. TWO WEAK POINTS found by the main session, to fix before any variant is judged against it: (1) the pyramid arm reads the pyramid back to the CPU every frame and costs about 650 us per frame on S10 against 192 for draw-everything and 60 for the frustum arm: as built it is NOT a strong baseline; it needs the box test on the GPU with no read-back, as idea 149's live culls do; (2) the slow path set looks at empty space on S10 (todo: real-scene-test-answers)
- [x] QUICK RUNS of 15:57-16:03 (valid records), read by the main session: 164 (36 views): complete: the wide table 45.7 % faster than the binned baseline (upper end 38.3 %) and 87.2 % faster than the plain arm, every view served, 0 missed pairs, control 0.08 % (half-width 0.17 %); its own rule marks the pass UNEARNED because its lists hold 3.75 times the exact pairs (the cost of those lists is inside the timed work now): READY; a full-run pass will carry that mark and so go to the owner. 166 (S10, two path sets): ran end to end; draw-everything 184 us per frame; per-object frustum 28 us with 1.3 of 10 objects drawn; the pyramid arm 529 us, 2.9 times SLOWER than drawing everything; control 0.74 % off: NOT READY: (1) the pyramid arm must test on the GPU with no read-back; (2) the paths see almost nothing (1.3 objects of 10): the path rule must look into the scene; then quick again (todo: gate-164-plain-arm, real-scene-test-answers)
- [x] 164 FULL RUN 16:06-16:36 (30 min of an estimated 87; valid record): PASS 3/3: 43.8 / 42.5 / 42.0 % faster than the binned baseline, 87 % faster than the plain arm, 98 % served, 0 missed pairs; marked unearned by its own rule (lists 3.7 times exact); the owner: "Graduate it": GRADUATED, frozen (todo: gate-164-plain-arm)
- [x] HARNESS 166 REPAIRED 16:54: pyramid arm on the GPU (compute pass over object boxes, one multi-draw indirect, nothing read back); indicative on S10: draw-everything 215 us, per-object frustum 127 us, frustum + pyramid 188 us; 0 wrongly dropped object-frames in 11,522 checked (S10 four path sets, S40 one); paths look into the scene: mean share of objects in view 58 / 44 / 34 % on the walk-through mix at S10 / S40 / S160; two side sets miss the 25 % floor (S10 in-place 19.6 %, S160 slow 18.9 %), reported, not tuned; 40 tests (todo: real-scene-test-answers)
- [x] 166 QUICK RUN 17:05-17:07 (valid record; a first try at 16:58 stopped on a log-reading fault, fixed), read by the main session: clean: control 0.18 % (half-width 0.43 %); on S10 with 6 paths: draw-everything 219 us per frame; per-object frustum 130 us (41 % faster, 4.9 of 10 objects drawn); frustum + pyramid 196 us (11 % faster than draw-everything, 50 % SLOWER than the frustum arm: the pyramid removes no further object on this small scene and costs about 65 us): strongest baseline at S10 = the frustum arm: READY (todo: real-scene-test-answers)
- [x] 166 FULL RUN 17:11-17:23 (13 min; the main session's estimate of 100 min was 8 times too high; valid record): usable at all sizes (controls within 0.13 %): draw everything / per-object frustum / frustum + pyramid, us per frame: S10 217 / 132 / 197; S40 885 / 477 / 541; S160 3,420 / 1,222 / 1,292: STRONGEST BASELINE = per-object frustum culling at every size (40 / 47 / 65 % faster than drawing everything); the pyramid arm removed no further object: to check whether that is true or a reporting fault; no table per path set yet (todo: real-scene-test-answers)
- [x] 167 QUICK RUN 18:23-18:25 read (item 169): control within 0.09 %, half-width 0.44 %; hardware valid; holes 17-23 % reported only
- [x] 167 FULL RUN 18:34-18:47 (12.4 min; estimate 25): PASS 3/3, hardware valid; v3 / v2 / onion4 39 / 36 / 42 % faster than per-object frustum culling in the worst size; holes 16-41 % reported only; NOT GRADUATED, check not clean: ANSWERED 18:52: not graduated; audit, then variant 171 (inbox: graduate-167; todo: build-167-scene-caches) **INVALID since 19:27: tool fault, item 176**
- [x] pages for 75 and 81, notes for 59, 61, 62: DONE 18:57 (todo: pages-75-81-notes)
- [x] audit of idea 167's wrongly hidden parts: DONE 18:59 (item 174; todo: audit-167-holes)
- [x] cause of the order-dependent drawn list: FOUND and fixed in idea 171's copy 19:27; idea 167's PASS INVALID (item 176)
- [x] QUICK RUNS 19:59-20:05 read (item 180): 171 steady; 168 control not steady, repeat
- [x] 171 FULL RUN 20:11-20:24 (12.6 min; estimate 20): PASS 3/3, valid, CLEAN, GRADUATED (item 182); page for the new winner to build (todo: page-171)
- [x] 168 quick run re-timed 20:32-20:35: control steady (within 0.19 %, half-width 0.18 %); hardware valid
- [x] 168 FULL RUN 20:38-20:52 (13.2 min; estimate 20): PASS 1/2, valid, CLEAN, GRADUATED: t145 wins, t147 fails (item 185)
- [x] QUICK RUNS 22:42-22:48 of 169 and 173 read (item 194): controls steady; hardware valid
- [x] 173 step 1 FULL RUN 23:01-23:11 (10.1 min; estimate 15): usable; room for GPU bins: yes (item 196)
- [x] 169 FULL RUN 22:52-22:58 (5.9 min; estimate 10): INCOMPLETE, control at 160 objects 0.32 % off; samples lengthened (item 196)
- [x] 169 FULL RUN (repeat) 23:23-23:31 (7.9 min; estimate 15): PASS 3/3, valid, CLEAN, GRADUATED (item 198)
- [x] 174 QUICK RUN 00:19-00:21 read (item 201): control steady; hardware valid
- [x] 174 FULL RUN 00:25-00:38 (13.5 min; estimate 20): PASS 3/3, valid; graduation ASKED OF THE OWNER (slower than winner 168's table at 10 objects) (item 203) -> GRADUATED 00:47 on the owner's answer, conditional win (item 204)
### RESUME 2026-11-20 (session ended 04:54; read first)
- STATE: 23 winners (newest: 171, 168, 169, 174); nothing running; committed and pushed; closing checks passed earlier today.
- [x] 175 QUICK RUN 21:14-21:17 read (item 217): control steady; hardware valid
- [x] 175 FULL RUN 21:21-22:12 (50.8 min; estimate 75): PASS 2/2, valid, CLEAN, GRADUATED (item 219)
- [x] page for winner 175 DONE 22:24 (item 221)
- [x] collector test mesh paths DONE 22:42 (item 222)
- GOAL DONE 23:07. Nothing running. The owner's two hands-on items are parked on `.ignore/todo/owner_checklist.md`. Known: idea 58's test fails on winner 56's 'older code' mark (owner: leave it, 58 at rest).
- [x] DONE 06:19: screenshot check built into the run queue (item 228) (todo: screenshots-every-run)
- [x] DONE 06:46: real meshes in the demo app; RenderDoc re-done on the real scene, pictures checked (item 229) (todo: app-real-meshes)
- [x] CLOSED 08:24: scene tools save their own frames, superseded (item 230) (todo: tools-save-own-frames)
### PHASE 2026-11-21: runnable winners in the app (item 230)
- [x] plan approved 08:34 (item 231) (todo: app-runnable-winners)
- [x] step 1 DONE 09:24: engine OpenGL 4.3 + GL helpers; suite 401/403 (item 233) (todo: winners-s1-gl43)
- [x] step 2 DONE 09:39: the winners' scene + plain pipeline, groups identical to idea 79's (item 234) (todo: winners-s2-scene)
- [x] step 2b: GUI with raygui: entry menu -> scene options -> loading screen -> running scene, Esc back (item 232) (todo: winners-s2b-gui) (Haiku worker, worktree, 2026-11-21) DONE 11:29 (item 236)
- [x] step 3: 168 stored tables + side-by-side panel (todo: winners-s3-168) (Haiku worker, worktree, 2026-11-21) DONE 11:29 (item 236)
- [x] step 4: 171 visibility caches (todo: winners-s4-171) (Haiku worker, worktree, 2026-11-21) DONE 11:29 (item 236)
- [x] step 5: 169 sun shadow table + shading (todo: winners-s5-169) (Haiku worker, worktree, 2026-11-21) DONE 11:29 (item 236)
- [x] step 6: 175 combined (todo: winners-s6-175) DONE 11:29 (item 236)
- [x] step 7: 174 GPU bins (todo: winners-s7-174) DONE 11:29 (item 236)
- [x] step 8: record, todo/queue ticked (todo: winners-s8-record) DONE 11:29 (item 236)
- [x] GUI category tabs (Haiku worker) (todo: gui-category-tabs) DONE 16:12 (item 239)
### BATCH 2 2026-11-21: the remaining 19 winners in the app (todo: app-runnable-winners-b2)
- [x] survey of the 19 winners (todo: b2-survey) DONE 16:12 (item 239)
- [x] plan for the owner's OK (todo: b2-plan) DONE 16:12 (item 239)
- [x] reconciliation list of disagreeing records (todo: records-reconciliation) DONE 16:38 (item 241)
- [x] same-answers checks as ctest targets (todo: same-answers-ctest) DONE 16:38 (item 241)
- [x] app chapter in the ideas book (todo: book-app-chapter) DONE 16:38 (item 241)
- [x] visual debug view, key G, table / cache / shadow winners DONE 18:05 (item 244) (todo: app-debug-view)
- [x] app leftovers: menu overlap fixed, book pictures retaken, book recompiled DONE 19:40 (item 245) (todo: app-leftovers)
- [x] same-answers reference files for 169 and 171, exit 1 on a difference DONE 19:40 (item 245) (todo: same-answers-refs)
- [x] generated runbook of every idea, with its drift lint DONE 19:55 (item 245) (todo: ideas-runbook)
- [x] artifacts publish grade: design audit and rework of every .dsh/artifacts page toward a Vercel-worthy version, owner deploys DONE 21:10 (items 246, 247) (todo: artifacts-publish-grade)
- [x] STAR paragraph and winner card in each of the 24 winner chapters DONE 22:00, unknowns 'not recorded' (item 248) (todo: book-winner-cards)
- [x] the real 56 network live on its page, 972/972 recorded picks reproduced in the browser DONE 12:40 (item 249) (todo: page-56-live-network)
- [x] real models live on the 149, 75 and 47 pages, all recorded decisions reproduced DONE 14:00 (item 250) (todo: pages-more-live-models)
- [x] winner card not-recorded fields filled from the records, 4 left DONE 13:10 (item 250) (todo: cards-not-recorded-fill)
- [x] numbers become charts in the winner chapters and the app chapter DONE 16:40 (item 251) (todo: book-numbers-to-charts)
- [x] one figure per winner (sketch style, real render) DONE 16:40 (item 251) (todo: book-winner-figures)
- [x] training and inference times from the records (149/160/171, 125) DONE 14:40 (item 251) (todo: book-train-infer-times)
- [x] winner figures show each run's real view source DONE 17:30 (item 252) (todo: book-figure-view-sources)
- [x] final numbers pass: grouped numbers to charts, ranges, settings cards; meaningful colours DONE 19:00 (item 253) (todo: book-final-numbers-pass)
- [x] LaTeX pass of the ideas book for paper standards DONE 10:40 (item 254) (todo: book-latex-paper-standards)
- [x] diagram pass: guard sequence, architecture and state diagrams across the book, after the LaTeX pass (item 255) (todo: book-diagram-pass)
- [x] pair numeric tables with charts; side-by-side example visuals; more schematic visuals (item 256) (todo: book-table-pairing)
- [x] every 'idea N' mention links to its chapter DONE 10:40 (item 256) (todo: book-idea-links)
- [x] review loop over the PDF with up to 25 Haiku subagents: render and validate, check claims against data, add visuals to dense text (item 257) (todo: book-review-loop)
- [x] DONE 1 of 2 (owner 2026-11-23: sketch first, then split): 'how it works' 3D pipeline sketch per winning idea, drawn in TikZ from scratch after the owner's examples (item 259) (todo: book-winner-pipeline-visuals)
- [x] DONE 2 of 2 (after the sketches): split the ideas book into 5 targeted reports (method, setup and dependencies, winners, app, losing ideas record) plus the full book, after the review loop (item 258) (todo: book-report-split)
- [x] text tables to cards, mesh previews section, dependencies and meshes cited (todo: book-cards-meshes-refs)
- [x] interactive mode step 1: session runner and per-idea adapters for 09/59, 47/61, 56, 75 (item 260) (todo: app-interactive-runner)
- [x] interactive mode step 2: session data root in the app loaders (item 260) (todo: app-interactive-dataroot)
- [x] interactive mode step 3: the Interactive tab and its screens (item 260) (todo: app-interactive-screens)
- [x] interactive mode step 4: tests, parity, build, GUI smoke with screenshots (item 260) (todo: app-interactive-verify)
- [x] interactive mode step 5: book section (item 260) (todo: app-interactive-book)
- [x] interactive mode step 6: idea 149 trainable on a single mesh (item 260) (todo: app-interactive-149)
- [x] interactive mode: time estimate per idea in the idea list and on the training screen (item 260) (todo: app-interactive-estimates)
- [x] interactive mode later: winner 157 in sessions (item 260) (todo: app-interactive-later-157)
- [x] interactive mode later: winner 160 in sessions (item 260) (todo: app-interactive-later-160)
- [x] interactive mode later: winner 165 in sessions (item 260) (todo: app-interactive-later-165)
- [x] interactive mode later: winner 171 in sessions (item 260) (todo: app-interactive-later-171)
- [x] interactive mode later: winner 125 in sessions (item 260) (todo: app-interactive-later-125)
- [x] interactive mode later: winner 145 in sessions (item 260) (todo: app-interactive-later-145)
- [x] interactive mode later: winner 147 in sessions (item 260) (todo: app-interactive-later-147)
- [x] interactive mode later: winner 146 in sessions (item 260) (todo: app-interactive-later-146)
- [x] interactive mode later: winner 162 in sessions (item 260) (todo: app-interactive-later-162)
- [x] interactive mode later: winner 164 in sessions (item 260) (todo: app-interactive-later-164)
- [x] interactive mode later: winner 168 in sessions (item 260) (todo: app-interactive-later-168)
- [x] interactive mode later: winner 174 in sessions (item 260) (todo: app-interactive-later-174)
- [x] interactive mode later: winner 169 in sessions (item 260) (todo: app-interactive-later-169)
- [x] interactive mode later: winner 175 in sessions (item 260) (todo: app-interactive-later-175)
- [x] interactive mode: full-size sessions of the scene winners 164, 168, 169, 171, 174, 175 on the bunny, then on the dragon resolution 1 (owner 2026-11-24) (item 260; todo: app-interactive-scene-full-runs) — done: 145 bunny 3 s (stops: nothing to learn); 168 bunny 3 s (same stop); 174 bunny 3 s (same stop); 149 bunny 10 s; 171 bunny 6 s; 169 bunny 25 s; 175 bunny 26 s; 164 bunny 4 s + 32 s app open; 145 dragon_res1 50 s; 168 dragon_res1 6 s (reused 145); 174 dragon_res1 6 s (reused 145); 149 dragon_res1 18 s; 171 dragon_res1 6 s (reused 149); 164 dragon_res1 3 s; 169 dragon_res1 17.5 min (fill 17.3 min); 175 dragon_res1 17.4 min (refilled the same sun table); all six scene winners run on dragon res1, screenshots in RESULTS.md
- [x] interactive mode: scene-session estimates off by more than 30 % (169/175 fill about 2x high on dragon res1; no 'nothing to learn' foresight) and 175 refills 169's sun table (item 260; todo: app-interactive-estimates-scene-full) — DONE 2026-11-24: 175 copies a matching 169 session's sun table (sha256 checked, fill 0.02 s on the torus); estimates refit on 41 real sessions, all within 30 % (or 1 s) except two slow 2026-11-23 evening fills (held to 2.2x); dragon_res1 169/175 now 1053 s est vs 1052/1045 s real; small-mesh 145-chain note 'may stop early'.
- [x] interactive mode later: winner 14 in sessions (item 260) (todo: app-interactive-later-14)
- [x] interactive mode later: winner 62 in sessions (item 260) (todo: app-interactive-later-62)
- [x] interactive mode later: winner 81 in sessions (item 260) (todo: app-interactive-later-81)
- [x] interactive mode: sessions outside the repo and guarded from the recorded runs (item 260; todo: app-interactive-guard-recorded)
- [x] book: interactive mode walkthrough from the owner's 10 screenshots, personal info redacted (item 260; todo: book-interactive-walkthrough)
- [x] book: link the GitHub repository on the title area and in How to run the app; drop the GitHub CLI reference (todo: book-github-link)
- [x] interactive mode: honest estimates, estimating state, short rows, screens that scale with the window, 165 wording; camera keys only move the camera, H shortcuts, yaw wraps (item 260; todo: app-interactive-ui-estimates) DONE 2026-11-23
- [x] installer: staging manifest, collector, frozen training requirements, tests (todo: app-installer-manifest) DONE 2026-11-23
- [x] installer: in-app training-dependency installer .bat/.ps1 with --dry-run (todo: app-installer-deps-bat) DONE 2026-11-23
- [x] installer: app runs from an install (root marker, exe-folder fallback, installed Python first, Training dependencies screen) (todo: app-installer-app-changes) DONE 2026-11-23
- [x] installer: WiX v5 MSI and one entry script (todo: app-installer-wix) DONE 2026-11-23
- [x] installer: replay smoke of all 24 winners from the stage and from the MSI extract, exe-folder fallback (todo: app-installer-verify) DONE 2026-11-23
- [x] book: Install NOSP part and current keys in How to run the app (todo: app-installer-book) DONE 2026-11-23
- [ ] owner run: install, run and uninstall the MSI on this PC (todo: app-installer-owner-install-test)
- [ ] owner run: the real ~3 GB training-dependency install from the app, then remove (todo: app-installer-owner-deps-test)
- [ ] repo rename NOSP- -> NOSP, then update the links (NOT YET: waits for the owner) (todo: repo-rename-nosp)
- [x] app: Main menu from anywhere stops all work (button + Backspace, confirm, runner/estimates/install stopped, feature unloaded) (todo: app-main-menu-stop-all) DONE 2026-11-24
- [x] sessions: stop early with a plain message when the mesh has nothing to learn (0 removable cells) (todo: sessions-early-stop-nothing-to-learn) DONE 2026-11-24
- [x] installer: version 0.1.1, full build_installer.bat run, MSI extract smoke with the Main menu button (todo: app-installer-0-1-1) DONE 2026-11-24
- [x] release: version 0.1.2, build, MSI extract smoke, tests, push, gh release v0.1.2 (todo: app-release-0.1.2) DONE 2026-11-24 (https://github.com/Silent0Wings/NOSP-/releases/tag/v0.1.2)
- [x] app: Export model button on finished sessions (folder picker, copy result files + export.json) (todo: app-session-export-model) DONE 2026-11-24
- [x] integrity speed test 181 s vs 30 s: find the cause (todo: integrity-perf-slowdown) (worker running 2026-11-21) DONE 14:53 (item 238)
### TEX BOOK 2026-11-21 (owner): ideas book, 10 Haiku writers (todo: tex-ideas-book)
- [x] winners 09..75 (8 ideas, group W1) (todo: tex-winners-w1) DONE 09:57 (item 235)
- [x] winners 81..160 (8, W2) (todo: tex-winners-w2) DONE 09:57 (item 235)
- [x] winners 162..175 (8, W3) (todo: tex-winners-w3) DONE 09:57 (item 235)
- [x] other ideas 01..32 (30, O1) (todo: tex-others-o1) DONE 09:57 (item 235)
- [x] other ideas 33..67 (30, O2) (todo: tex-others-o2) DONE 09:57 (item 235)
- [x] other ideas 68..99 (30, O3) (todo: tex-others-o3) DONE 09:57 (item 235)
- [x] other ideas 100..130 (30, O4) (todo: tex-others-o4) DONE 09:57 (item 235)
- [x] other ideas 131..176 (27, O5) (todo: tex-others-o5) DONE 09:57 (item 235)
- [x] process.tex: the scientific process, the workflow diagram, the graph of all ideas (todo: tex-process) DONE 09:57 (item 235)
- [x] hardware.tex: CPU and GPU choice, training flow, libraries, dependencies (todo: tex-hardware) DONE 09:57 (item 235)
- [x] main session: spot-check numbers against sources, compile main.tex, read the PDF pages, commit (todo: tex-book-check) DONE 09:57 (item 235)
- WAITS FOR OWNER: the snapshot review sitting (his hands-on item; parked on `.ignore/todo/owner_checklist.md`, item 224)
- [x] RenderDoc checklist DONE 2026-11-21 05:49 (item 226); the in-app hook fix waits for the owner's OK (todo: renderdoc-hook-api-table)
- AT REST: idea 58's test `cwc_flow_py` fails on winner 56's 'older code' mark; owner: "Leave it, 58 is at rest" (item 223); a known failure of the full suite, not of the goal's closing checks
- [x] NEXT 2: DONE 04:56: the gate-v2 back-test moves no verdict (item 216)
- [x] NEXT 3: DONE 04:56: three approved places corrected; two more lines asked of the owner (inbox repport-lines-128-175)
- [x] NEXT 4: DONE 04:56: filled from the recorded tables (item 216)
- [x] NEXT 5: DONE 22:20: both tests built and passing under ctest (item 220); follow-up collector-test-mesh-path
- WAITS FOR OWNER: the machine for timed runs; the report exporter's one-command goal (no preference given); the snapshot sitting; the RenderDoc checklist.
- AT REST / CLOSED today: 170, 176, 173 (measurement), the eight timed-run entries of item 213, the shared-code patches (guard report outside shared code, phase timing accepted, tie outcome held).
- [~] untimed tasks while on hold (owner, 03:35): reconcile the 73 open todo entries; finish the failure-breakdown standard where no shared code is touched (todo: untimed-tasks-while-on-hold)
- [x] pages while on hold: six pages DONE 03:10 (item 209; todo: artifacts-while-on-hold)
### ORDER AFTER IDEA 168's RUN (owner's answers, multiple choice, 2026-11-19 20:48)

- [x] a. DONE 20:55: 168 recorded and graduated; item 184 for the ten answers; rule written
- [x] b. DONE 21:07: one scene page for winners 171 and 168 (todo: page-171-own-scene-page, page-168)
- [x] c. DONE 21:19: winners 149, 160, 165 clean (item 188); harness baselines clean, pyramid drops not exercised (item 189)
- [x] d. idea 169: DONE 23:34: PASS 3/3, clean, GRADUATED (item 198)
- [x] e. DONE 00:47: idea 173 measured, idea 174 PASS 3/3, graduated as a conditional win (item 204); page owed (todo: page-174)
- [x] f. idea 170: AT REST, not built: the owner chose a written note (item 192; todo: build-170-scope)
- [~] g. combined idea 175: BUILT and checked 01:35 (item 205); its quick run and full run WAIT: timed runs on hold until the owner says the machine is quiet (todo: after-scene-combine)
- [x] h. ray scene for the tree winners: idea 176 counted 02:28: under 2 % (-0.25 % against the strongest baseline): AT REST (item 207)
- STANDING: 171 is stated with both numbers (31-35 % middle, 9-13 % careful end); scene sizes stay 10 / 40 / 160 (todo: range-171-both-numbers, scene-sizes-keep-three)

- [x] idea 171: built, run, GRADUATED 20:31 (todo: build-171-scene-fixed)
- [x] pages for the new winners 147, 157, 162, 164, 165: DONE 18:20: built, browser-checked (no console errors, phone width, dark), linked in the overview; not published (todo: pages-for-new-winners)
- STANDING (owner 17:20: "conditional win is still a wining edge case in my book"): a win under a stated condition counts, the condition written beside every statement of it; scene-test variants that pass only on one path set are reported as conditional results and brought to him; the rules file and handbook get the line when no run is timing (todo: conditional-win-counts)
- [x] AFTER 159's run: DONE 2026-11-19: verdict recorded, the slow part investigated, the owner chose to rest the level-of-detail line
- DONE AND GRADUATED since the goal was set: 146, 147, 149, 157, 160, 162.
- DONE, measurement recorded: 163 (camera speed), 156 (structure walk time).
- AT REST: 124 (failed), 126, 128, 129, 131, 133, 143, 144, 150, 153, 154, 158, 161, the variants of 120 and 102, ideas 16, 31, 78, the successors 104b and 105b, and the 88 older entries closed in todo.md.
- WAITS FOR OWNER, each with facts, options and a recommendation in `owner_inbox.md`:
  - [!] idea 165: PASS 3/3, audited clean, hardware record invalid by one OneDrive sample: graduate or re-run quiet (inbox graduate-165) (todo: build-165-configurable-onion)
  - [x] idea 164 (DONE: 164 is a winner; stale line ticked 2026-11-24): OWNER SAID YES TO THE BUILD (11:45: "Yes, build 164"): NEXT after idea 155's run: the main session compiles the tool with the idea's own script, runs the selfcheck, pins, tests, commits; then its quick run. Its GATE still WAITS FOR OWNER (binned baseline only, or a plain arm added): no full run before that (inbox build-and-gate-164) (todo: build-164-owner-yes)
  - [x] idea 155: full run DONE: FAIL 0/3 under the standard gate; at rest (todo: full-run-155-standard-gate)
  - [!] idea 159: quick clean, gate written in, full run NOT started: the 40 dB rule and a 4.8-hour run (inbox gate-159-floor-and-length) (todo: full-run-159-distance-gate) Not started on purpose: the run is planned at 4.8 h against the 3-hour limit, and cutting its timing rounds to fit, or fixing the meaning of the 40 dB floor, would be the main session deciding two points that were put to him.
  - [!] 108 or 256 views per verdict (inbox views-256-or-108)
  - [!] ideas 15 and 27: the standard gate does not fit (inbox gates-15-and-27) (todo: topic-03-wider-mesh-best-four)
  - [!] idea 63 (inbox idea-63-room) (todo: topic-04-code-fix-prechecks)
  - [!] the impostor idea: needs a scene first (inbox impostor-after-precheck) (todo: learned-impostor-visibility)
  - [!] ideas 32 and 36, agent prompt lists, idea 13's gate, old open questions (inbox topic9-leftovers) (todo: topic-09-safe-doc-fixes)
  - [!] the tie outcome and the seven shared-code sub-tasks of the failure-breakdown standard (inbox queue-closed) (todo: topic-08-gate-rules-new-ideas, failure-breakdown-standard)
  - [!] the snapshot review sitting (inbox snapshot-sitting-when) (todo: topic-10-one-review-sitting)
  - [!] the RenderDoc checklist, the owner's hands only (todo: topic-11-owner-checklist)
  - [!] six gaps between rules and code found by the handbook review, the graduation checker first (inbox review-findings-tools) (todo: handbook-gaps-enforcement)
- PAGES VERIFIED 2026-11-19 10:31: the page of 146 and the shared page of 149 / 160 / 165 checked in the browser at desktop and phone width (375 px) and in light and dark theme: no console errors, no sideways scroll; at phone width the read-out and the controls overlapped: fixed with one layout rule per page and checked again. HANDBOOK VERIFIED 2026-11-19 10:56: ten chapters, about 2,900 statements checked, about 700 corrected, about 150 not verifiable (listed per chapter); Mermaid blocks read, not rendered.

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
  - [x] 157 FULL RUN (first try stopped itself in 35 s on a wrong estimate; fixed; second try 08:10-08:13): PASS 3/3 on 3 seeds, GRADUATED (todo: confirm-157-three-seeds)
  - [x] 149 CONFIRMATION (the queued run only resumed old stages; then re-timed for real 08:19-09:49): PASS 3/3 with a valid record, GRADUATED (todo: all-gpu-learned-visibility)
- [x] AFTER THE BLOCK, done 07:59 (no run timing): workers: fix 157's stage limit; fix 165's estimate stage and check its reported grid points against the chosen one; the read-only check of idea 78; safe doc fixes (topic 9); the shared page for 149 / 160 with 165 and the jumpy-camera finding; then quick 157, full 157, 149's real re-timing (todo: confirm-157-three-seeds, build-165-configurable-onion, check-78-best-fixed-arm, topic-09-safe-doc-fixes, pages-shared-149-160)
- [x] 157 QUICK 08:06 (wiring) and FULL 08:10-08:13, 3 seeds: PASS 3/3, valid record: 0.9 % below AA-SAH (upper end 0.9934), 3.9 % below PCA, decision 1.5 us: clean, GRADUATED, frozen (todo: confirm-157-three-seeds)
- [x] IDEA 149, REAL RE-TIMING at the middle setting, 08:19-09:49: PASS 3/3, hardware VALID, controls within 0.04 %: V3 36.5 / 37.2 / 51.8 % faster than the whole mesh; agrees with the two earlier timings within 0.5 %: clean, GRADUATED, frozen (todo: all-gpu-learned-visibility)
- [x] REMAINING SMALL WORK (no run timing): safe doc fixes of old topic 9 (worker); close and rest notes of the older topics in todo.md and the catalog (104b, 105b, 16, 31, 78, the closed code-fix ideas); the handbook fact review; then the closing checks and the final report (todo: topic-09-safe-doc-fixes, topic-03-wider-mesh-best-four, topic-04-code-fix-prechecks, topic-05-successor-prechecks) ==> DONE 2026-11-19 10:00: doc fixes applied where safe, 88 older entries closed, handbook and rules updated
- [x] STILL OPEN after these runs: safe doc fixes of old topic 9 (one worker); the snapshot regeneration for the owner's review sitting (topic 10); rest and close notes of the older topics in todo.md; the handbook fact review; then the closing checks and the final report (todo: topic-09-safe-doc-fixes, topic-10-one-review-sitting, topic-03-wider-mesh-best-four, topic-04-code-fix-prechecks, topic-05-successor-prechecks) ==> SETTLED 2026-11-19: doc fixes done; the snapshot sitting WAITS FOR OWNER; close notes written; handbook updated; closing checks and report below
  - [x] DONE 04:01: FIX THE OWNER'S MERGE (owner 03:05: "can you fix it?"): OWNER'S RULING 03:05: "you ignore what was put there and continue with your work as the baseline truth": in the gap between two runs, with the lock free: fetch, merge with the `ours` strategy (local files stay exactly as they are; his two commits are recorded as merged, nothing of them taken over; no force push), push (todo: fix-owner-merge-todo-tail)
  - note on 165's estimate: the second quick run projected 33 min, the full run's own estimate 64 min, the first quick 114 min; pace so far matches 114; the main session lets it run to at most 171 min (150 % of 114) and has the estimate stage fixed afterwards (todo: build-165-configurable-onion)
- WAITS FOR OWNER (inbox, 2026-11-18): graduate-149; gate-155-which-baseline; gate-159-floor-and-length; views-256-or-108; gates-15-and-27; idea-63-room; earlier: the tie-outcome change in shared code, one snapshot review sitting, the RenderDoc checklist (todo: full-run-155-standard-gate, full-run-159-distance-gate, topic-03-wider-mesh-best-four, topic-04-code-fix-prechecks, topic-08-gate-rules-new-ideas, topic-10-one-review-sitting, topic-11-owner-checklist)
  - wave 1 workers (launched 23:36): audit_146_baseline, audit_147, precheck_148_wider_table, precheck_onion_configurable, precheck_149_jumpy_camera (reports in `.ignore/audit/*_2026-11-18.md`); gate_159, gate_155, confirm_157 (each edits its own idea folder; main session tests and re-pins after); page_145_user_name; old_hash_selftest. NO RUN may start until all have reported (todo: page-145-user-name, old-hash-selftest-02-07, confirm-157-three-seeds)
- [x] FULL RUNS of 18:26-20:33 (quiet machine, valid records, controls within 0.05 %), recorded as items 134-137: 149 PASS 3/3 at the fast setting (best V3: 83 / 68 / 67 % faster than the live culls, 37 / 37 / 52 % faster than the whole mesh; V2 15 / 29 / 45 % faster than the whole mesh; V1 and V4 slower than it); 160 PASS 3/3 (V2 alone, same numbers) NOT clean (V3 faster): WAITS FOR OWNER (inbox graduate-160) (todo: v2-only-twin-of-149); 146 PASS 3/3 (49 / 51 / 55 % faster than the flat frustum, 67 / 71 / 81 % faster than the box tree): clean, GRADUATED, frozen (todo: shadow-caster-table-frustum)
- [x] pages for the new winners (146 now; 149 if its confirmation passes): one worker each, browser-checked, not published; only while no run is timing (todo: pages-for-new-winners) ==> DONE 2026-11-19: page 146 and the shared page for 149 / 160 / 165, both browser-checked, not published
- OWNER'S ANSWERS (owner, multiple choice, 2026-11-18 21:20), to be worked after idea 149's run ends, in this order; decisions file entry to write then (no other file changes while the run times):
  0. [x] DONE 21:51: decisions 138-140, rules section 17, handbook section 17, catalog notes, idea graph and cards rebuilt, goal prompt saved, checks, commit, push; still to do: the worker brief and the memory notes (todo: docs-of-evening-decisions)
  1. [x] DONE 21:51: idea 160 GRADUATED on the owner's decision (`winning_ideas/160_gpu_visibility_onion_cache/`); frozen (todo: graduate-160-owner-yes)
  2. [x] DONE 21:51: the structure-selection family at rest: 129, 143, 133 (catalog notes); no re-run of 156 (todo: rest-structure-family)
  3. [x] gates DECLARED by the owner: 159 against the distance rule only, with the 40 dB floor, whole mesh reported; 155 the standard gate; write in, re-pin, tests (todo: full-run-159-distance-gate, full-run-155-standard-gate) ==> DONE 2026-11-19: both gates written in, tests pass; follow-up questions WAIT FOR OWNER (inbox gate-159-floor-and-length, gate-155-which-baseline)
  4. [x] quick runs of 159, 155 and 157 (3 seeds), each audited; then their full runs, one at a time, each estimated first (todo: full-run-159-distance-gate, full-run-155-standard-gate, confirm-157-three-seeds) ==> DONE 2026-11-19: quick runs of all three read; 157 full run PASS 3/3 and graduated; full runs of 159 and 155 WAIT FOR OWNER
  5. [x] read-only audits by workers, only while no run is timing: idea 147 (then graduate if clean); winner 146's baseline strength (todo: audit-147-then-graduate, audit-146-baseline) ==> DONE 2026-11-19: 147 audited and graduated; 146's baseline moderately weak, re-tested as idea 162 (graduated)
  6. [x] pre-checks from stored data: a wider table for 148; the adaptive onion on 160 with more paths; the jumpy-camera hit rate for 149 (todo: precheck-wider-table-148, adaptive-onion-configurable, stress-149-jumpy-camera) ==> DONE 2026-11-19: all three pre-checks read (item 143)
  7. [x] builds, each in a new folder, only where the pre-check shows room: the configurable onion (layers varied, tuned, quadrant / spatial buckets per layer, fault analysis; the owner's words are in the todo entry); the jumpy-camera variant of 149 (todo: adaptive-onion-configurable, stress-149-jumpy-camera) ==> DONE 2026-11-19: 165 built, PASS 3/3, WAITS FOR OWNER (inbox graduate-165); 163 built and measured; 162 built, graduated; 164 built in part, WAITS FOR OWNER
  8. [x] impostor idea: pre-check and plan to the owner if 149's confirmation passes (todo: impostor-after-149-confirmation) ==> DONE 2026-11-19: pre-check and plan written (needs a scene first); WAITS FOR OWNER (inbox impostor-after-precheck)
  9. [x] DONE 21:51: idea 161 at rest (catalog note) (todo: rest-161)
- OWNER'S ANSWERS, second round (owner, multiple choice, 2026-11-18 21:31); ORDER after idea 149's run: pre-checks, audits and builds FIRST (workers, nothing timing), then all quick runs and the full runs of 159, 155, 157 in one quiet block (todo: order-prechecks-builds-first):
  10. [x] rules to write down: ideas 23, 24, 98, 100, 108 frozen, not graduated; a pass whose only faster arm is a sibling winner graduates at once; the 3-hour run limit stays (todo: old-passes-frozen, clean-rule-sibling-winner, run-limit-stays-3h) ==> DONE: PLAYGROUND_RULES section 17, handbook section 17
  11. [x] if 149's middle run does not pass: park, read-only audit, then a multiple-choice question to the owner (todo: 149-middle-fail-path) ==> NOT NEEDED: the quiet re-timing passed with a valid record; 149 graduated
  12. [x] the jumpy-camera variant of 149 is a measurement only; 146: a tuned-baseline variant if its audit finds the baseline weak; 148: a network-on-a-miss variant if the wider table cannot cover the views (todo: stress-149-measurement-only, 146-weak-baseline-variant, 148-fallback-network-on-miss) ==> DONE 2026-11-19: 163 measured; 162 graduated; 164 (wide table) covers 148's case and WAITS FOR OWNER
  13. [x] small fixes: the user name out of the 145 page; ideas 02-07 marked as known old records in the integrity self-test (todo: page-145-user-name, old-hash-selftest-02-07) ==> DONE 2026-11-19: no user name was in the 145 page (false hit); the self-test knows the old records of 02-07
  14. [x] the 11 older topics, answered: closed without work: topics 1, 2, 6, the v2 part of 7 (todo: topic-01-inference-per-idea, topic-02-winner-entries-closed, topic-06-leftovers-closed, topic-07-impostor-plan-v2-closed) ==> DONE 2026-11-19: entries ticked in todo.md
  15. [x] older topics with work, by workers: room pre-checks for the code-fix ideas and the occlusion successors; new wider-mesh ideas for 15, 16, 27, 31 (pre-check first); safe doc fixes (todo: topic-04-code-fix-prechecks, topic-05-successor-prechecks, topic-03-wider-mesh-best-four, topic-09-safe-doc-fixes) ==> DONE 2026-11-19: pre-checks read: successors closed or at rest, code-fix ideas closed (63 with the owner), 16 and 31 at rest, 15 and 27 WAIT FOR OWNER; doc fixes applied
  16. WAITS FOR OWNER: the tie-outcome change in shared code (brought to him first); one review sitting of regenerated snapshots; his hands-on checklist (Intel 155U, RenderDoc) (todo: topic-08-gate-rules-new-ideas, topic-10-one-review-sitting, topic-11-owner-checklist)
  17. STANDING ANSWERS, third round (owner, multiple choice, 2026-11-18 21:32): new ideas born from this evening's answers run under the standard gate without asking again (pre-check with room, quick audited); 147: winner 145's frame rule decides, the summed number is reported; the onion is tuned on separate tuning views for whole frame time; wider-mesh ideas use the 9 merged meshes; pages: 146 its own, 149 and 160 one shared page; worker priority: the onion and 149 line first, older topics after; stop only when all is done (todo: standard-gate-for-new-ideas, 147-frame-rule-decides, onion-tuning-rules, wider-mesh-set-nine-meshes, pages-146-and-149-160-shared, worker-priority-onion-149-first, stop-only-when-all-done)
  18. STANDING (owner, 2026-11-18 22:53): the daily budget of 50 small workers is NOT a hard limit and may be exceeded; still none during a run, 20 at once; rules file and handbook to get the line when no run is timing (todo: worker-budget-not-hard)
  19. [x] the Intel 155U laptop is out (owner, 22:54: too slow): close the old entries that need it; the owner's checklist is RenderDoc only (todo: intel-155u-entries-closed) ==> DONE 2026-11-19: its entries closed in todo.md; the owner's checklist is RenderDoc only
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
- [x] STAGED by the owner 2026-11-18 for fix -> re-run with GPU-side inference (new variant folder each, pre-check, quick, then full): ==> SETTLED: see the two lines below
  - [x] idea 150 (109 with a GPU network): BUILT, not run; owner confirms the gate (todo: gpu-infer-rerun-109) ==> AT REST (owner 2026-11-18: rest 150; its quick run showed the live network 3.7 to 7.1 times slower than the frustum test); idea 146 and 162 carry the table version
  - [x] idea 154 (124 with quality margin and a GPU network): BUILT, not run; owner confirms the gate (todo: gpu-infer-rerun-124) ==> AT REST (owner 2026-11-18: rest 154, build the table variant: idea 159, which WAITS FOR OWNER)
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
- [x] 132: no separate fix (idea 145 is its table asked the right question, a win); finer-table version only if the owner asks ==> AT REST: winner 145 is its table; a finer-table version only if the owner asks
- [x] graduate 125, recorded as a speed win (item 116; owner override; weights not copied)
- [x] graduate 145 (item 116; owner override)
- [x] Babylon.js interactive page, idea 125, in `.dsh/artifacts/nosp-125-live-cache-rebuilt/` (DONE, item 119)
- [x] Babylon.js interactive page, idea 145, in `.dsh/artifacts/nosp-145-table-vs-live-occlusion/` (DONE, item 119)
- [x] Babylon.js page for ideas 134-136, in `.dsh/artifacts/nosp-134-136-node-pruning/` (DONE, item 119; todo: babylon-node-pruning-page)
- [x] rework the three NEW Babylon.js pages only (125, 145, 134-136; the six older pages wait) as guided, simpler, more interactive demos; after the queue ends (owner's choice) (todo: babylon-pages-rework)
- [x] in that rework: each page says plainly whether and when a network is used (145 = a network's answers cached ahead of time, no network at run time) (todo: babylon-pages-say-where-the-network-is)
- [x] NEW IDEA (owner 2026-11-18): one GPU-side network for occlusion + frustum + back-face, with onion caching, gated on the summed cost of the live GPU culls; CPU only starts the frame; variants V1-V4; pre-check first, build only (todo: all-gpu-learned-visibility) ==> DONE 2026-11-19: idea 149: PASS 3/3 twice, graduated; its V2 twin 160 graduated
  - owner 2026-11-18 11:05: all four variants in one build; pre-check first, gate fixed after its numbers; owner's pasted architecture is the design input (plan file to write at the next pause); owner: "this is the direction"
- [x] handbook gaps: spoken rules now written (rules section 15); ten enforcement gaps for the owner to choose (todo: handbook-gaps-enforcement) ==> DONE 2026-11-18: the owner chose the guards (all four built) and the small fixes
- [x] idea 161 (idea 147 with everything per frame on the GPU; owner's order 2026-11-18 17:15): index folder created; PRE-CHECK: not enough room (1-3 us to gain, a compute pass costs about 6 us); NOT BUILT; WAITS FOR OWNER (todo: table-normal-bins-all-gpu) ==> AT REST (owner 2026-11-18: "Rest it")
- [x] NEW IDEA (owner 2026-11-18): onion cache with spheres that adapt to the local fault rate: more and smaller where the answer is complex, one large where it is stable; pre-check from idea 131's stored data first; merges with the new idea for network 56 (id 159) (todo: adaptive-onion-fault-density) ==> DONE 2026-11-19 as idea 165, the configurable onion: adaptive zone sizes and stacked layers showed under 2 % in the pre-check; anchors and a larger zone were built: PASS 3/3; WAITS FOR OWNER (inbox graduate-165)
- [x] workflow map file in `doc/workflow/` (todo: workflow-map-file); first version written; being extended: temperature controls, audit flow, CPU and GPU checks, graduation, system requirements, how we converse; plus ten exhaustive chapters in `doc/workflow/chapters/` (owner: no detail is too much detail) ==> DONE: WORKFLOW.md with 17 sections, the typed graph and ten chapters; kept current through 2026-11-19; a line-by-line fact review of the chapters is offered to the owner (inbox handbook-fact-review)
- [x] idea 158 (the onion as a low-latency layer on the GPU, with the anchored-onion variant of 125): BUILT IN PART, blocked at its timing stage (a missing triangle-to-group map); owner decides: complete it or rest;: new folder, native hit path, non-blocking miss path, p50 / p95 / p99 measured, pre-check first, build only (todo: onion-low-latency-inference) ==> AT REST (2026-11-18: completed, quick run: 6 times slower than the whole mesh with no cache hits; rested by the no-room rule; the owner informed)
  - design added 2026-11-18: GPU inference + cache, both on the GPU (hit: GPU lookup; miss: GPU network writes into the GPU cache; live refill)
- [x] variant of 125 with idea 131's anchored onion: one build with idea 158; (new folder; 125 untouched) (todo: live-cache-anchored-onion-variant)
- [!] idea 155 (122's pooled mask alone): BUILT, not run; owner confirms the gate (todo: pooled-masks-whole-mesh-variant) ==> WAITS FOR OWNER (inbox gate-155-which-baseline): quick run read, gate written in, full run not started
- [x] pre-check of 128, 129, 143: 128 do not run (no room on 2 of 3 meshes); 129 can be queued, low odds; 143 waits for structure-time-check (todo: precheck-128-129-143)
- [x] verify only: ViewpointMetricProfiler.cpp:206: not a bug, no verdict changes (todo: viewpoint-profiler-estimate-check)
- [x] correct the todo text for ideas 23 and 24: the verdict files stand (todo: verdicts-23-24-record-fix)
- [x] Vercel preparation of `.dsh/artifacts` (owner deploys; privacy points to decide) (todo: vercel-artifact-prep)
- [x] the 121 owner-gated entries as a grouped multiple-choice list, after the queue (todo: owner-gated-entries-grouped-mcq) ==> DONE 2026-11-18: all 11 topics answered by the owner (item 139) and worked through
- [x] standing rule: a clean full-run PASS is graduated at once; write it into PLAYGROUND_RULES section 11 (todo: auto-graduate-clean-pass)
- [x] GPU training for every new idea, three guards against CPU training (todo: gpu-training-shared-option)
- [x] close idea 79, superseded by 89 (todo: close-idea-79)
- [x] write the 16 multiple-choice answers of 2026-11-18 into owner_decisions (todo: mcq-answers-2026-11-18)
- [x] variant of 124 with a quality margin: built as idea 154 (todo: part-lod-margin-variant)
- [x] idea 156 (structure walk time check): BUILT, not run; then the structure-selection decisions (todo: structure-time-check) ==> DONE 2026-11-18: run and recorded (at most 0.34 % to gain in time); the structure-selection family is AT REST by the owner's choice
- [x] 144 REITERATE variant: WAITS for the structure-time-check result (owner 2026-11-18) ==> AT REST with the structure-selection family (owner 2026-11-18: "Rest the whole family")
- [x] idea 157 (130 with offset bins): BUILT, not run; blocked until the owner decides on its CPU decision path; (todo: grid-classifier-offset-bins) ==> DONE 2026-11-19: confirmed on 3 seeds, PASS 3/3, graduated
- [x] new pins for 133 and 123: filled (123: tests 52, 133: tests 43, integrity OK); 123 still has CPU inference timed per view: fix before any run; 133 held by structure-time-check
- [x] failure breakdown standard helper: DONE 2026-11-19: `tools/runq/breakdown.py` and the hook in `failure_audit.py`, 140 tests (todo: failure-breakdown-standard)
- [!] learned impostor visibility: options file ready, to ask the owner (todo: learned-impostor-visibility) ==> WAITS FOR OWNER (inbox impostor-after-precheck): pre-check and plan written 2026-11-19: no room on single-object meshes; needs a scene first

## 4. Runs waiting (timed; one at a time)

- [x] 124_occlusion_visible_part_lod: FAIL 1/3 (items 120, 121; cause training_data)
- [x] 131_onion_anchor_gating (quick ERROR fixed: integrity false alarm) ==> AT REST (owner 2026-11-18: rest 131)
- [x] 126_free_view_predictive_masks: at rest (owner 2026-11-18)
- [x] 128, 129, 143 pre-checked 2026-11-18: 128 at rest (no room on 2 of 3 meshes); 129 may be queued (low odds; no network); 143 waits for the structure time check
- [x] 146_shadow_caster_table_frustum (109 fixed), quick then full (1-2 h) ==> DONE 2026-11-18: PASS 3/3, graduated; re-tested against a tuned baseline as idea 162 (graduated)
- [x] 147_one_mesh_table_normal_bins (121 fixed), quick then full (1-1.5 h) ==> DONE: PASS 3/3, audited, graduated 2026-11-19
- [x] 148_tiled_lights_binned_baseline (140 fixed), quick then full (25-35 min); gate confirmed by the owner 2026-11-18 ==> DONE 2026-11-18: INCOMPLETE (33 % coverage); its wide-table variant 164 WAITS FOR OWNER (inbox build-and-gate-164)

## 5. Records to correct

- [x] (item 115) 121: from "dropped, no headroom" to "failed against an unfair baseline; wins the draw vs the whole mesh by 19-31 %; loses on unoptimised inference; table form = idea 145"; flag: optimise and clean up
- [x] (item 115) 109: from DROP to "fix and re-run" (design bug + unoptimised model, not the idea)
- [x] (items 115-116) 125: speed win vs the whole mesh (16 % / 13 % / 25 %, all costs counted); the fixed mask is faster still; holes not measured

## 6. End of queue (goal steps 4, 6, 7)

- [x] near-miss audits: 14 ideas, all DROP (item 117; todo: near-miss-failure-audit)
- [x] closing checks, ALL PASS 2026-11-19 10:20: build_ideas_docs --check, build_idea_lineage --check, test_ideas_docs, test_idea_lineage, test_todo_tick_consistency, test_winning_ideas, critical-path --check ==> 161 ideas not stale; idea graph up to date; 111 lints; 140 run-queue tests; winners 17 / 17; tick and mirror checks; critical-path drift OK
- [x] final plain-language report: `.ignore/todo/final_report_2026-11-19.md`, written 2026-11-19 10:20

## 7. Done today (2026-11-17)

- [x] 130 view-param grid classifier: FAIL 0/1; audit REITERATE (offset head) (items 83-84)
- [x] 132 bucket answer table: INCOMPLETE; audit DROP; its table wins as idea 145 (items 85-86)
- [x] 145 table vs live occlusion: PASS 3/3, a win (holes accepted by the owner) (items 90-91, 104)
- [x] 127 onion inference hysteresis: INCOMPLETE; audit DROP, nothing to reuse (items 92-93)
- [x] 139 instance culling table: PASS 3/3 by the rule; a geometry table beats the network (items 94, 96)
- [x] 140 tiled light lists counted: PASS 3/3 by the rule; loses with inference counted (items 95, 97)
- [x] 121 one-mesh cell mask: FAIL 0/3 (items 98-99); record to correct, see section 5
- [x] 124 quick ERROR, fixed (item 100) ==> RUN 2026-11-18: full run FAIL 1/3, recorded
- [x] 125 live cache rebuilt: PASS 3/3 (items 101-102); to graduate
- [x] 131 quick ERROR, fixed (item 103) ==> AT REST (owner 2026-11-18)
- [x] 126 quick ERROR, fixed (item 105) ==> AT REST (owner 2026-11-18)
- [x] 109 shadow caster culling: FAIL 0/3 (items 108-109); fix and re-run, see sections 3 to 5
- [x] idea graph rebuilt with 139-145 (item 106); Babylon.js skill copied in (item 107)
