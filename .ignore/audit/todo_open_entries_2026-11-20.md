# Reconciliation of the 73 open top-level entries in `.ignore/todo/todo.md`, 2026-11-20

Read-only audit. Nothing was edited except this file and its `.tsv` copy. No git command that changes anything, no run, no build, no benchmark. Evidence came from `.ignore/owner_decisions.md`, `doc/ideas/catalog.json` (gate_note), `.ignore/todo/queue.md`, `.ignore/todo/owner_inbox.md`, the two final reports, `.ignore/audit/`, `playground/`, `winning_ideas/`, `doc/workflow/`, and a few file-existence checks. The machine copy is `.ignore/audit/todo_open_entries_2026-11-20.tsv`.

Line numbers are from `grep -n "^- \[ \]" .ignore/todo/todo.md`. Items the owner decided are cited by owner_decisions item number or by owner_inbox id.

## Counts

| State | Count |
|---|---|
| DONE | 10 |
| AT REST | 18 |
| SUPERSEDED | 1 |
| STANDING RULE | 3 |
| WAITS FOR OWNER | 16 |
| OPEN, UNTIMED | 1 |
| OPEN, NEEDS A TIMED RUN | 8 |
| OPEN, ENGINE OR SHARED CODE | 11 |
| UNCLEAR | 5 |
| **Total** | **73** |

## Table of all 73 entries

| line | id | description (10 words or fewer) | STATE | conf. | evidence and open sub-tasks |
|---|---|---|---|---|---|
| 29 | learned-impostor-visibility | Neural impostor visibility with Hi-Z verification idea | AT REST | high | owner_inbox impostor-after-precheck, "Rest it" 2026-11-19 |
| 30 | babylon-node-pruning-page | Babylon page for node-pruning winners 134-136 | DONE | high | owner_decisions item 119; `.dsh/artifacts/nosp-134-136-node-pruning/` |
| 37 | live-cache-anchored-onion-variant | Variant of 125 with anchored onion | AT REST | medium | built as idea 158; catalog 158: no room, 6.2x slower than whole mesh, 0 % hits |
| 43 | owner-gated-entries-grouped-mcq | Group 121 owner-gated entries into topics | DONE | high | owner_decisions item 139; queue line 237: all 11 topics answered |
| 49 | part-lod-margin-variant | Level-of-detail variant of 124 with margin | AT REST | high | idea 154 AT REST (queue line 195) |
| 54 | gpu-infer-rerun-109 | Rerun 109 with GPU-resident network | AT REST | high | idea 150 at rest, owner 2026-11-18 14:40 (queue line 194) |
| 58 | gpu-infer-rerun-124 | Rerun 124 with GPU-resident network | AT REST | high | idea 154 at rest (queue line 195); table variant 159 later at rest |
| 62 | quick-runs-first-then-audit | Quick runs and audits before any full run | STANDING RULE | medium | owner's standing order in queue.md "ORDER NOW"; not found in PLAYGROUND_RULES.md (not checked) |
| 63 | workflow-map-file | Workflow map of the project in doc/workflow | DONE | high | `doc/workflow/WORKFLOW.md` exists; owner_inbox handbook-fact-review DONE 2026-11-19 |
| 64 | handbook-gaps-enforcement | Enforce handbook rules found by workflow review | DONE | high | queue line 225; owner_inbox review-findings-tools "all four" answered 2026-11-19 |
| 65 | owner-answers-after-quick-audit | Carry out owner answers after the quick audit | DONE | medium | 147, 146, 157, 149, 160 graduated; 129, 131 at rest; queue lines 178-185 |
| 66 | adaptive-onion-fault-density | Onion cache with fault-adaptive sphere sizes | DONE | high | built as idea 165; owner_inbox graduate-165 "Re-run quiet, then graduate"; graduated |
| 72 | patch-order-guard-report-first | Shared-code patch order, guard report first | WAITS FOR OWNER | high | owner_inbox review-guard-report-patch open; patch in `.ignore/patches/guard_report_2026-11-19/`, not applied |
| 97 | after-scene-combine | Combined scene winners in one shaded frame (idea 175) | WAITS FOR OWNER | high | idea 175 built and checked; quick and full runs wait for "machine free" (queue line 62) |
| 117 | shared-code-one-at-a-time | Shared-code patches one at a time, shown first | WAITS FOR OWNER | high | same review as 72; each later patch waits for his review |
| 146 | topic-08-gate-rules-new-ideas | Baseline panel and tie outcome for new gates | WAITS FOR OWNER | high | queue line 156: tie-outcome change in shared code waits for owner |
| 148 | topic-10-one-review-sitting | One sitting to review regenerated snapshots | WAITS FOR OWNER | high | owner_inbox snapshot-sitting-when: "Later, I will say when" |
| 149 | topic-11-owner-checklist | Owner's hands-on checklist: Intel 155U, RenderDoc | WAITS FOR OWNER | medium | queue line 31; final_report_2026-11-20 item 3 |
| 163 | full-run-159-distance-gate | Full run of idea 159 under distance gate | AT REST | high | catalog 159: full run FAIL 2026-11-19; owner "rest the level-of-detail line" (items 161-163) |
| 169 | idea-161-owner-asked-cost | Decide rest or build for idea 161 | AT REST | high | owner_inbox idea-161-after-precheck "Rest it" 2026-11-18 21:31 |
| 173 | tree-baseline-146 | Add box-tree frustum baseline to idea 146 | DONE | high | catalog 146: PASS 3/3 vs tree baseline (ratios 0.33 / 0.29 / 0.19); item 136; graduated |
| 174 | quick-control-148 | Steady timing control for idea 148 quick run | DONE | medium | queue line 166: quick PASS after control fix; 148 full run INCOMPLETE is recorded separately |
| 175 | quick-mesh-155 | Quick run of 155 on another mesh, then decide | AT REST | high | quick PASS on T100k_3 (queue line 167); full run FAIL 0/3 under standard gate (queue line 87) |
| 178 | gate-156-measurement | Measurement gate failure of idea 156 | AT REST | high | owner_inbox structure-family-after-156 "Rest the whole family" 2026-11-18 |
| 179 | part-lod-table-variant | Table variant of idea 154 level of detail | AT REST | high | idea 159 AT REST 2026-11-19 after full run FAIL (items 161-163) |
| 180 | standard-gate-authorised | Standard gate for ideas built under the goal | STANDING RULE | high | owner_decisions items 138 and 140; PLAYGROUND_RULES section 17 (per brief) |
| 182 | unattended-run-limits | Limits for unattended runs (3 h, 150 %) | STANDING RULE | high | owner answer 2026-11-18 15:00; limits built into tools/runq |
| 183 | table-normal-bins-all-gpu | Idea 161: all-GPU table with normal bins | AT REST | high | owner_inbox idea-161-after-precheck "Rest it"; catalog 161 AT REST |
| 185 | docs-sweep-followups | Open doc points from the 2026-11-09 sweep | WAITS FOR OWNER | medium | owner_inbox topic9-leftovers: "the other points for a later sitting"; sub-tasks lines 186-193 open |
| 194 | root-bvh-practical | Practical root BVH gate for idea 75 | OPEN, NEEDS A TIMED RUN | medium | 75 and 81 graduated; 82 FAIL 17/20; 83, 84 declared, no result; 85 INCOMPLETE twice; sub-tasks lines 195-199 |
| 244 | beam-labels-for-recursive | Beam labels to relabel idea 09 training | UNCLEAR | low | id 146 now a winner; no folder; idea 42 result not checked |
| 248 | occlusion-node-lod-below-root | Idea 102 variant deciding below the root | OPEN, NEEDS A TIMED RUN | low | 102 FAIL 0/3; id 145 taken by a winner; no folder found |
| 252 | near-miss-retest-and-gate-v2 | Retest near misses and gate v2 back-test | AT REST | medium | 14 near-miss audits all DROP (item 117, no headroom); gate v2 frozen (item 68); back-test sub-task not checked |
| 265 | inference-fast-kit | Shared fast-inference kit (ONNX, C++, INT8) | OPEN, ENGINE OR SHARED CODE | medium | no kit in `playground/_shared` or `tools/`; `.ignore/implementation/inference_audit_2026-11-16.md` exists |
| 285 | model-warmup-then-table | Warm-up network then nearest-view table (137, 138) | OPEN, NEEDS A TIMED RUN | medium | ideas 137, 138 not in catalog; prerequisite idea 114 not built |
| 286 | thermal-pause-resume | Pause between stages and draw chunks when hot | OPEN, ENGINE OR SHARED CODE | medium | cooldown exists (`tools/runq/lanes.py`, `playground/_shared/thermal.py`); stage and chunk pauses not found |
| 288 | current-work-2026-11-15 | Old handoff for the 12-hour pause | SUPERSEDED | medium | superseded by final_report_2026-11-19 and _2026-11-20; cw-* sub-tasks closed or at rest |
| 298 | occlusion-gpu-driven-culling | Learned culling fully on GPU (idea 123) | OPEN, NEEDS A TIMED RUN | medium | catalog 123: flow changed 2026-11-18 (one GPU batch), not run; GPU tool not confirmed |
| 302 | occlusion-live-cache-rebuilt | Idea 125: live cache rebuilt, cheap miss | DONE | high | idea 125 PASS 3/3 2026-11-17 (item 101); frozen winner |
| 316 | free-view-predictive-masks | Idea 126: predicted masks for free views | AT REST | high | queue line 171: "Rest both, no variants" (126 and 153) |
| 322 | structure-bucket-onion | Idea 133: structure buckets with onion | AT REST | high | catalog 133 AT REST, item 138 "Rest the whole family" |
| 327 | onion-anchor-gating | Idea 131: onion anchors with gating | AT REST | high | catalog 131 AT REST 2026-11-18: hit rates 41 / 4 / 0 % |
| 337 | onion-adoption-candidates | Candidates to adopt a passing onion layer | AT REST | medium | conditional on 127, 131 or 132 passing; 127 INCOMPLETE, 131 AT REST, 132 INCOMPLETE |
| 350 | occlusion-node-pruning-usable | Node pruning with usable networks (134) | OPEN, NEEDS A TIMED RUN | low | 134-136 PASS; usable rule fired in 136 (item 57); re-runs of 103, 114, 115, 123 on 136 not recorded |
| 360 | direction-keyed-structure-swap | Idea 128: direction-keyed structure swap | AT REST | medium | queue line 83 lists 128 AT REST; catalog 128 "coded and audited, not run" |
| 367 | no-model-ablation-arms | Add table and rule arms before full runs | OPEN, NEEDS A TIMED RUN | low | audit `.ignore/audit/audit_2026-11-15_060923.md`; arms not checked per idea |
| 372 | failure-breakdown-standard | Standard failure breakdown with phase timing | WAITS FOR OWNER | high | helper built (140 tests); 7 shared-code sub-tasks wait for owner (guard report, phase timing, no-measurable-difference, usable-network-list, fail-cause-field, optimal-form-checklist, fail-breakdown-section) |
| 380 | failure-audit-successors | Successor ideas of the 2026-11-15 failure audit | WAITS FOR OWNER | medium | probes 104b, 105b "at rest; say if you want" (owner_inbox); 109b (line 388) and 121b (line 391) open |
| 399 | prerun-audit-cleanup | Fix pre-run audit findings for ideas 103-123 | OPEN, NEEDS A TIMED RUN | medium | 103, 105, 115, 116, 117, 123 not run or blocked; upstream blocker fixed in 136 (item 57) |
| 423 | multi-mesh-reruns | About 40 multi-mesh reruns of unfair ideas | WAITS FOR OWNER | medium | owner 2026-11-13 "TODO only, confirmed before any work"; sub-tasks lines 457-497 |
| 522 | nosp-app-link-failure | Link failure of nosp_app without build type | OPEN, ENGINE OR SHARED CODE | medium | header inline definition named; not verified fixed; include/src is engine |
| 523 | orbit-allocation-guard | Zero-allocation guard in orbit rig per frame | OPEN, ENGINE OR SHARED CODE | low | no orbit-rig guard found (not searched widely) |
| 574 | mesh-and-baseline-diversity | Mesh and baseline diversity (bias check) | WAITS FOR OWNER | low | 9-mesh panels in winners; baseline-panel rule open and tied to topic-08 |
| 579 | session-2026-11-08-decisions | Record of owner decisions of 2026-11-08 | DONE | medium | owner_decisions rounds 8-11; `.ignore/audit/audit_onion_2026-11-08.md` exists |
| 903 | playground-fake-data-purge | Void fake verdicts, rebuild flows on measured data | UNCLEAR | low | ideas 15 and 16 voided (catalog); count of unchecked ideas not made |
| 1560 | hierarchical-collector-integration | Wire HierarchicalLabeler into datagen (NOSPHIE) | UNCLEAR | low | `--hier` flag in DatagenMain.cpp; BatchDataCollector.cpp references the labeler; no full-orbit output checked |
| 1974 | oriented-bsp-builder | Deterministic builder from predicted split parameters | UNCLEAR | low | header and source exist; implementation status not verified |
| 2251 | onnxruntime-runtime-bridge | ONNX Runtime C++ bridge for low-latency passes | OPEN, ENGINE OR SHARED CODE | medium | `src/neural/OnnxRuntimeBridge.cpp` exists; entry says 2 owner-marked steps open |
| 2445 | renderdoc-capture-validation | Validate draw and instance counts per backend | WAITS FOR OWNER | high | needs one RenderDoc capture per backend; owner's hands (final_report_2026-11-20 item 3) |
| 2454 | ablation-study-matrix | Ablations of encoding, loss, density | OPEN, NEEDS A TIMED RUN | low | coded and audited, not run; next step is a run (GPU training or flow, not timed) |
| 2471 | automated-report-exporter | CSV and Markdown performance reports | UNCLEAR | low | implemented as AutomatedReportExporter; plan stage items not read |
| 2743 | test-suite-load-flakiness | Fix ctest flakiness: wall-clock and relative paths | OPEN, UNTIMED | medium | 350 ms wall-clock assertion (test_split_constrained_builder.cpp:973); std::system on relative path (test_batch_data_collector.cpp:616) |
| 3015 | ci-workflow-minimal | Minimal CI workflow for Windows and MSYS2 | WAITS FOR OWNER | medium | YAML coded, not run; owner rule "local CI only" (memory) |
| 3196 | headroom-ceiling-precheck | Headroom pre-check; open until pipeline_e2e passes | WAITS FOR OWNER | medium | pipeline_e2e blocked by section-i closure gate (4095), which needs the owner's look |
| 3359 | orbit-generator-reconciliation | One sampler and quaternion convention for camera | OPEN, ENGINE OR SHARED CODE | low | camera module changes; not verified |
| 3561 | split-gallery-viewer | Small multiples of bunny cut by families | OPEN, ENGINE OR SHARED CODE | low | example E07; depends on 3930 |
| 3930 | example-step-player-framework | Machinery for architectural snapshot examples | OPEN, ENGINE OR SHARED CODE | medium | parents tick only after closure gate (4095); framework not confirmed built |
| 3962 | pipeline-stage-examples | One self-verifying example per pipeline piece | WAITS FOR OWNER | medium | blocked by 4095; two E08 steps failed 2026-11-03 |
| 4057 | example-hud-overlay-layout | HUD layout from one pure function | OPEN, ENGINE OR SHARED CODE | low | tagged "needs human supervision"; visual check also needed |
| 4095 | section-i-examples-closure-gate | Checklist for section I (snapshot review) | WAITS FOR OWNER | high | entry: "IMPOSSIBLE: remaining rows need a human to view the snapshots" |
| 4164 | hud-overlay-rects-single-source | Overlay geometry drawn from one source | OPEN, ENGINE OR SHARED CODE | low | E02 inset declared at raw+92, drawn at raw+84 (entry) |
| 4249 | candidate-sweep-model-unexplained-fail | Capture the unexplained test failure when it recurs | AT REST | medium | entry: impossible until the flake recurs (audit 2026-11-04); not an owner decision |
| 4515 | runtime-latency-zero-alloc-bridge | Zero-allocation ONNX bridge and async BVH refit | OPEN, ENGINE OR SHARED CODE | medium | `src/neural/OnnxRuntimeBridge.cpp` exists; other parts not verified |

## Open sub-tasks under entries that are not fully done

- 185: lines 186-193 (rule conflicts, stale comments, ideas 32 and 36 check, missing benchmark folders, idea 13 and 40 gates, open_questions section C, ONNX default name).
- 194: lines 195-199 (new-idea baseline rules and others).
- 372: fail-cause-field (380), optimal-form-checklist, fail-breakdown-section, guard-report, no-measurable-difference, usable-network-list, phase-timing-contract (lines 373-379).
- 380: 109b-light-shells (388), 121b-tree-ordered-ranges (391), run-failure-audit-probes (393).
- 423: about 40 multi-mesh-rerun-NN sub-tasks (lines 457-497).
- 574: baseline-panel (578), structsel-sah-depth-cap (579).
- 399, 367, 350: sub-tasks not fully read.

## Safe to tick now (DONE, AT REST, SUPERSEDED, STANDING RULE, high confidence)

Format: line TAB id TAB note to append

29	learned-impostor-visibility	AT REST: owner "Rest it" 2026-11-19 (owner_inbox impostor-after-precheck); see audit
30	babylon-node-pruning-page	DONE: page in .dsh/artifacts/nosp-134-136-node-pruning/ (owner_decisions item 119)
43	owner-gated-entries-grouped-mcq	DONE: all 11 topics answered (owner_decisions item 139); topics 08, 10, 11 stay open as own entries
49	part-lod-margin-variant	AT REST: idea 154 rested 2026-11-18 (owner)
54	gpu-infer-rerun-109	AT REST: idea 150 rested 2026-11-18 (owner)
58	gpu-infer-rerun-124	AT REST: idea 154 rested 2026-11-18 (owner)
63	workflow-map-file	DONE: doc/workflow/WORKFLOW.md, chapters reviewed 2026-11-19
64	handbook-gaps-enforcement	DONE: rules section 15; four guards built (owner "all four", 2026-11-19)
66	adaptive-onion-fault-density	DONE: built as idea 165, graduated (owner_inbox graduate-165)
163	full-run-159-distance-gate	AT REST: idea 159 full run FAIL 2026-11-19; owner rested the line (items 161-163)
169	idea-161-owner-asked-cost	AT REST: owner "Rest it" 2026-11-18 21:31
173	tree-baseline-146	DONE: box-tree baseline added; idea 146 PASS 3/3 and graduated
175	quick-mesh-155	AT REST: full run FAIL 0/3 under standard gate; rested (queue line 87)
178	gate-156-measurement	AT REST: owner "Rest the whole family" 2026-11-18 (owner_inbox)
179	part-lod-table-variant	AT REST: idea 159 rested 2026-11-19 (items 161-163)
180	standard-gate-authorised	STANDING RULE: owner_decisions items 138, 140; playground rules section 17
182	unattended-run-limits	STANDING RULE: owner 2026-11-18 15:00; limits built into tools/runq
183	table-normal-bins-all-gpu	AT REST: idea 161 rested, owner "Rest it" 2026-11-18
302	occlusion-live-cache-rebuilt	DONE: idea 125 PASS 3/3 (item 101), frozen winner
316	free-view-predictive-masks	AT REST: owner "Rest both, no variants" (idea 126)
322	structure-bucket-onion	AT REST: idea 133 rested, item 138
327	onion-anchor-gating	AT REST: idea 131 rested 2026-11-18 (hit rates 41 / 4 / 0 %)

Not on the safe list, medium confidence: 62, 65, 174, 252, 288, 337, 360, 579, 4249. Tick them only after a second read.

## OPEN, UNTIMED, ordered by size (smallest first)

Only one entry is OPEN, UNTIMED as a whole. Smaller untimed pieces sit inside WAITS FOR OWNER entries.

1. 2743 test-suite-load-flakiness (small): remove the 350 ms wall-clock assertion, make the relative path absolute in the test, run ctest -j once to check. Files: `tests/` (test_split_constrained_builder.cpp:973, test_batch_data_collector.cpp:616). No timed run.
2. 380 sub-task fail-cause-field (small): add a `fail_class` field to `doc/ideas/catalog.json` and teach `tools/docs/build_idea_lineage.py` to count it. Untimed. Parent 380 waits for owner (probes).
3. 1560 hierarchical-collector-integration, check only (small): run the existing `--hier` path on one small input and confirm NOSPHIE records. Untimed; decides UNCLEAR vs DONE.
4. 372 sub-task optimal-form-checklist (small): write the 11-point checklist as a doc in each plan. Untimed, docs only.
5. 399 prerun-audit-cleanup, mechanical fixes (medium): fix ideas 103, 105, 115, 116, 117, 123 as the audit lists, with no timing. Then runs (timed) are a separate step.

## WAITS FOR OWNER: questions (recommendation first)

- 72 and 117: Apply the guard-report patch now? [yes] [no] [show changes first].
- 97: Is the machine free for idea 175's quick run? [yes, start] [not yet].
- 146: Apply the tie-outcome change (CI spans 1) to shared code for new gates? [apply after you see the patch] [no] [later].
- 148, 3962, 4095, 3196: When is the snapshot review sitting (about 30 min)? [give a date] [later].
- 149: Do the 12 hands-on checks (Intel 155U, RenderDoc) now? [yes, as a checklist] [later].
- 185: Decide the open doc points (rule conflicts, stale comments, provisional gates) now? [decide now] [later sitting].
- 380: Run the headroom probes 104b and 105b, or rest them? [rest] [run 104b on one mesh] [run both].
- 423: Start about 40 timed multi-mesh reruns, one at a time, or keep as todo? [keep as todo] [start after the queue] [start with the top 5].
- 574: Baseline panel for new gates, same as 146.
- 2445: Capture one RenderDoc file per backend yourself, or drop the entry? [capture] [drop].
- 3015: Keep the coded CI workflow files for later, or drop them? [keep] [drop].

## Five most useful untimed tasks

1. 2743 test flakiness fix (small, tests only).
2. 380 fail-cause-field in the catalog (small, doc tooling).
3. 1560 hierarchical collector check (small, decides a box).
4. 372 optimal-form checklist (small, docs).
5. 399 prerun-audit mechanical fixes (medium, code only, before any timed run).

Engine or shared-code entries (522, 4164, 286, 265, 2251, 4515) need the owner's OK first.

## Not verified

- Entries 244, 248, 350, 367, 399, 423, 574, 903, 1560, 1974, 2471, 2454, 523, 3359 have only partial evidence; the states there are the least finished I could support. Confidence is low or medium.
- I did not open the full text of entries 2471, 3015, 2454, 3196, 2445, 2743, 4515, 1974 (their long lines did not print through the shell in full). Their states rely on the first 420 characters and on the entry's own notes.
- 65 and 174 are DONE at medium confidence: the owner's answer items and the quick results were read, not each sub-step.
- 252 (AT REST) rests on the near-miss audit DROP verdicts; the gate v2 back-test sub-task was not checked.
- 579 relies on the existence of `audit_onion_2026-11-08.md`, not on reading it.
- Idea number clashes: 146 (beam labels), 145 (below-root) were reused by winners; no reconciliation of the catalog ids was made.
- No file under `.ignore/todo/`, `.ignore/owner_decisions.md`, or any playground folder was changed. The main session must merge the ticks and questions above.
