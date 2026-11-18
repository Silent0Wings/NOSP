# Queue: what is running, what waits, what is done

Workflow (owner, 2026-11-17): every task is a full entry in `todo.md` and one line here, by the same id, in the order it
will happen. The marker `[->current<-]` shows where the session is. Updated at every queue pause. The older
`queue_task.md` (2026-10-28) is a past queue, kept as history.

**Repo rule:** WINNING IDEAS ARE FROZEN (owner rule, 2026-11-17): never change a winning idea (anything under winning_ideas/, a graduated idea's playground folder, or an idea recorded as a win, e.g. 125, 145): no edit, rebuild, re-pin or re-run of its code, config, tool or recorded output, unless the owner confirms through a multiple-choice question: "Are you sure you want to change winning idea <id>?" with the options [yes] [no] [create a variant winning idea instead] [other]. No answer is NOT a yes. Improvements go in a new variant folder. Reading and copying from a winner are allowed. Subagents get this rule in their brief.

Status: `[ ]` waiting, `[~]` running, `[x]` done, `[!]` stopped, `(todo: ...)` = the todo.md id; `(todo: pending)` = the
todo.md entry is still to be written at the next pause.

Last update: 2026-11-17 22:40 (queue ended; builders for 146-148 working; 125 and 145 graduated).

## 1. Running now

- (no timed run; the queue ended 21:55)

## 2. At the pause after 122 (in this order)

- [x] record 122's verdict and audit: FAIL 0/3, DROP against the untimed back-face baseline (items 110-111)
- [ ] set up this workflow: todo.md entries for every line below, a lint check that every queue id has a todo entry (todo: pending)
- [ ] todo.md sweep (owner, 2026-11-17): read through todo.md (200+ open entries); read-only subagents sort each open entry into: already done (tick, with evidence), no longer valid (close, with the reason), small and worth fixing (fix), still open (keep); the main session applies the edits; no timed run while the agents work. Prompts, in this order (owner, 2026-11-17: "audit ->grade-> parallel prompt if worth it"): 1. `.agents/audit_prompt.md` (check the code and records behind the open entries), 2. `.agents/grade_prompt.md` (triage and grade each entry from the audit's findings), 3. `.agents/parallel_prompt.md` only for the entries graded worth doing (split into parallel work) (todo: pending)
- [x] repo rule (owner, 2026-11-17; item 112): a winning idea is never changed without the owner's multiple-choice confirmation ("Are you sure you want to change winning idea <id>?" yes / no / create a variant winning idea instead / other; no answer is not a yes); write it into `.agents/AGENTS.md`, `playground/PLAYGROUND_RULES.md` and owner_decisions (todo: pending)
- [x] write the owner's rules into owner_decisions (items 113-115): holes are not a pass/fail criterion; the four failure sources as a pre-run check (model fit, data density, inference format, CPU inference for GPU work) (todo: shared-headroom-precheck, to extend)

## 3. Builds waiting (build only; each in its own new folder)

- [~] **[->current<-]** 109 fixed variant = idea 146_shadow_caster_table_frustum (builder working): keep-list AND light frustum, table over light poses, more light poses, small native INT8 net for misses, decision + hand-off counted (todo: pending)
- [~] 121 fixed variant = idea 147_one_mesh_table_normal_bins (builder working): idea 145's table draw + direction-binned ranges per cell (no back faces sent), baseline = whole mesh with GPU back-face culling, decision counted (todo: pending; link redesign-99)
- [~] 140 fixed variant = idea 148_tiled_lights_binned_baseline (builder working): a binned light-to-tile baseline first, report the room; then a table that covers the views + small native net for misses, decision counted (todo: pending)
- [ ] 132: no separate fix (idea 145 is its table asked the right question, a win); finer-table version only if the owner asks
- [x] graduate 125, recorded as a speed win (item 116; owner override; weights not copied)
- [x] graduate 145 (item 116; owner override)
- [ ] Babylon.js interactive page, idea 125, in the examples folder (todo: pending)
- [ ] Babylon.js interactive page, idea 145 (todo: pending)
- [ ] Babylon.js page for ideas 134-136 (todo: babylon-node-pruning-page)
- [ ] structure-time-check: real walk time per structure, before any more structure-selection runs (todo: structure-time-check)
- [ ] 144 REITERATE variant: tighter abstain rule (goal step 5)
- [ ] 130 offset-bins variant (todo: grid-classifier-offset-bins)
- [ ] new pins for 133 and 123 (goal step 5)
- [ ] failure breakdown standard helper (todo: failure-breakdown-standard)
- [ ] learned impostor visibility: plan by multiple choice (todo: learned-impostor-visibility)

## 4. Runs waiting (timed; one at a time)

- [ ] 124_occlusion_visible_part_lod (quick ERROR fixed: self-check test data)
- [ ] 131_onion_anchor_gating (quick ERROR fixed: integrity false alarm)
- [ ] 126_free_view_predictive_masks (quick ERROR fixed: three wiring bugs)
- [ ] 109 fixed variant, full run (after its build)
- [ ] 121 fixed variant, full run (after its build)
- [ ] 140 fixed variant, full run (after its build and the room report)

## 5. Records to correct

- [x] (item 115) 121: from "dropped, no headroom" to "failed against an unfair baseline; wins the draw vs the whole mesh by 19-31 %; loses on unoptimised inference; table form = idea 145"; flag: optimise and clean up
- [x] (item 115) 109: from DROP to "fix and re-run" (design bug + unoptimised model, not the idea)
- [x] (items 115-116) 125: speed win vs the whole mesh (16 % / 13 % / 25 %, all costs counted); the fixed mask is faster still; holes not measured

## 6. End of queue (goal steps 4, 6, 7)

- [ ] near-miss audits: 66, 102, 65, 67, 04, 21, 46, 76, 74, 73, 41, 42, 58, 120 (todo: near-miss-failure-audit)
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
