# Queue: what is running, what waits, what is done

Workflow (owner, 2026-11-17): every task is a full entry in `todo.md` and one line here, by the same id, in the order it
will happen. The marker `[->current<-]` shows where the session is. Updated at every queue pause. The older
`queue_task.md` (2026-10-28) is a past queue, kept as history.

**Repo rule:** WINNING IDEAS ARE FROZEN (owner rule, 2026-11-17): never change a winning idea (anything under winning_ideas/, a graduated idea's playground folder, or an idea recorded as a win, e.g. 125, 145): no edit, rebuild, re-pin or re-run of its code, config, tool or recorded output, unless the owner confirms through a multiple-choice question: "Are you sure you want to change winning idea <id>?" with the options [yes] [no] [create a variant winning idea instead] [other]. No answer is NOT a yes. Improvements go in a new variant folder. Reading and copying from a winner are allowed. Subagents get this rule in their brief.

Status: `[ ]` waiting, `[~]` running, `[x]` done, `[!]` stopped, `(todo: ...)` = the todo.md id; `(todo: pending)` = the
todo.md entry is still to be written at the next pause.

Last update: 2026-11-18 10:35 (GPU fixes done and committed; queue h running: 126, 131, 148, 147, 146; no git until it pauses).

## 1. Running now

- [~] **[->current<-]** queue h (started 2026-11-18, after the GPU fixes of 126 and 131): 126, 131, 148, 147, 146
- [x] rule: the CPU-inference pre-check covers every stage that runs a network, timed or not, with a time estimate per stage before a run is queued (todo: precheck-covers-preparation-stages)
- [x] 131: move the envelopes stage to the GPU, check equal answers, then queue its full run again (todo: onion-anchor-envelopes-on-gpu)

## 2. At the pause after 122 (in this order)

- [x] record 122's verdict and audit: FAIL 0/3, DROP against the untimed back-face baseline (items 110-111)
- [ ] set up this workflow: todo.md entries for every line below, a lint check that every queue id has a todo entry (todo: pending)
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
- [ ] rework the three NEW Babylon.js pages only (125, 145, 134-136; the six older pages wait) as guided, simpler, more interactive demos; after the queue ends (owner's choice) (todo: babylon-pages-rework)
- [ ] in that rework: each page says plainly whether and when a network is used (145 = a network's answers cached ahead of time, no network at run time) (todo: babylon-pages-say-where-the-network-is)
- [ ] the onion as an advanced low-latency inference solution (owner, 2026-11-18): new folder, native hit path, non-blocking miss path, p50 / p95 / p99 measured, pre-check first, build only (todo: onion-low-latency-inference)
- [ ] variant of 125 with idea 131's anchored onion: CONFIRMED, build only, pre-check first (new folder; 125 untouched) (todo: live-cache-anchored-onion-variant)
- [ ] variant of 122: pooled mask only, gated on the whole mesh (new folder) (todo: pooled-masks-whole-mesh-variant)
- [ ] pre-check of 128, 129, 143, then queue the ones with room (todo: precheck-128-129-143)
- [ ] verify only: ViewpointMetricProfiler.cpp:206, report, no engine edit (todo: viewpoint-profiler-estimate-check)
- [ ] correct the todo text for ideas 23 and 24: the verdict files stand (todo: verdicts-23-24-record-fix)
- [ ] Vercel preparation of `.dsh/artifacts`, after the page rework (todo: vercel-artifact-prep)
- [ ] the 121 owner-gated entries as a grouped multiple-choice list, after the queue (todo: owner-gated-entries-grouped-mcq)
- [x] standing rule: a clean full-run PASS is graduated at once; write it into PLAYGROUND_RULES section 11 (todo: auto-graduate-clean-pass)
- [ ] GPU training as a shared option for new ideas (todo: gpu-training-shared-option)
- [x] close idea 79, superseded by 89 (todo: close-idea-79)
- [x] write the 16 multiple-choice answers of 2026-11-18 into owner_decisions (todo: mcq-answers-2026-11-18)
- [ ] CANDIDATE, waits for the owner's yes: variant of 124 with a quality margin and cached answers (todo: part-lod-margin-variant)
- [ ] structure-time-check: real walk time per structure, before any more structure-selection runs (todo: structure-time-check)
- [ ] 144 REITERATE variant: WAITS for the structure-time-check result (owner 2026-11-18)
- [ ] 130 offset-bins variant (todo: grid-classifier-offset-bins)
- [ ] new pins for 133 and 123 (goal step 5)
- [ ] failure breakdown standard helper (todo: failure-breakdown-standard)
- [ ] learned impostor visibility: plan by multiple choice (todo: learned-impostor-visibility)

## 4. Runs waiting (timed; one at a time)

- [x] 124_occlusion_visible_part_lod: FAIL 1/3 (items 120, 121; cause training_data)
- [ ] 131_onion_anchor_gating (quick ERROR fixed: integrity false alarm)
- [ ] 126_free_view_predictive_masks (quick ERROR fixed: three wiring bugs)
- [ ] 128_direction_keyed_structure_swap, 129_hdc_offset_nonparametric, 143_structure_table_more_meshes: coded, never run (found by the sweep); each needs the four-failure-source pre-check first (item 114); owner 2026-11-18: pre-check, then queue the ones with room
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
