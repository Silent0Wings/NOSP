# Queue: what is running, what waits, what is done

Workflow (owner, 2026-11-17): every task is a full entry in `todo.md` and one line here, by the same id, in the order it
will happen. The marker `[->current<-]` shows where the session is. Updated at every queue pause. The older
`queue_task.md` (2026-10-28) is a past queue, kept as history.

**Repo rule:** WINNING IDEAS ARE FROZEN (owner rule, 2026-11-17): never change a winning idea (anything under winning_ideas/, a graduated idea's playground folder, or an idea recorded as a win, e.g. 125, 145): no edit, rebuild, re-pin or re-run of its code, config, tool or recorded output, unless the owner confirms through a multiple-choice question: "Are you sure you want to change winning idea <id>?" with the options [yes] [no] [create a variant winning idea instead] [other]. No answer is NOT a yes. Improvements go in a new variant folder. Reading and copying from a winner are allowed. Subagents get this rule in their brief.

Status: `[ ]` waiting, `[~]` running, `[x]` done, `[!]` stopped, `(todo: ...)` = the todo.md id; `(todo: pending)` = the
todo.md entry is still to be written at the next pause.

Last update: 2026-11-18 13:10 (quick runs of the 11 waiting ideas in progress; workflow handbook being written; no full run before the owner has the audit table).

## 1. Running now

- [~] **[->current<-]** quick runs of every waiting idea, then their audit (owner's order); no full run before the owner has the table
- AT REST (owner, multiple choice, 2026-11-18: "Rest both, no variants"): idea 153 (no room; idea 148 stays queued) and idea 126 (its prediction is usable on about 0.2 % of frames; covered by idea 149's V1) (todo: gpu-infer-rerun-140, rest-126-free-view)
- AT REST (owner 2026-11-18 12:20, removed from the queue): the GPU re-run variants of 120 and 102 (no room to win even with free inference); also not to be queued: 128 (pre-check: no room on 2 of 3 meshes)
- GLOBAL RULE (owner, 2026-11-18): inference runs where its answer is used: CPU work -> inference on the CPU (unless the network is too large, then the GPU); GPU work -> the model on the GPU. Training always on the GPU. For CPU work the GPU is used only when GPU inference + wait + overhead clearly beats the CPU inference.
- ABSOLUTE (owner, 2026-11-18 12:25): NO CPU TRAINING, EVER. The queue itself is to refuse any idea that trains or runs a network on the CPU (todo: queue-refuses-cpu-network-work); until that is built, each idea is scanned by hand before it is queued.
- SECOND WAVE (owner 2026-11-18 12:50: "check the queue for other queued work that isnt runs ... and launch sub agents for it"; 7 haiku workers): idea 158 (onion low-latency on the GPU, with the anchored-onion variant of 125), Vercel preparation, the queue's own guard against CPU network work, idea 123's CPU inference removed, options for the impostor plan, two read-only audits of today's builds (150, 153, 156, 157, 131)
- OWNER'S ANSWERS after the wave (multiple choice, 2026-11-18): idea 131: quick run only, then decide; idea 157: its small CPU decision path is accepted (used on the CPU, about 2.4 us per view; training stays on the GPU); ideas 153 and 126: the owner asked what can be learned / whether there is room: answered, decision pending
- HOLD LIFTED: every worker of the build wave has reported and the work is tested and committed (the owner's condition "no runs until all are done")
- ORDER NOW (owner, 2026-11-18: "before running any timed run, run all the quick runs and audit them before we run the full run, because i am sick of how slow things have been"):
  1. QUICK runs of every waiting idea, one after another: 149, 150, 154, 155, 156, 157, 131, 146, 147, 148, 129 (todo: quick-runs-first-then-audit)
  2. audit every quick run (wiring, time per stage, full-run estimate, CPU network work, hit rates, room to win)
  3. one table to the owner: quick result, estimated full-run time, room, recommendation
  4. full runs the owner approves, idea 149 first (after he fixes its gate), then the shortest and most promising
  - at rest, not run: 126, 153, 128, the variants of 120 and 102; blocked: 158 (missing map), 143 and 133 (wait for idea 156's result)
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
