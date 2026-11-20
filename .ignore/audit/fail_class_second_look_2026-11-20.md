# Failure class, second look at the 24 not applied (2026-11-20)

Read-only review. Sources: `.ignore/owner_decisions.md` (written OD below, with line numbers), each idea's `playground/_output/<idea>/full/` files (verdict.json, gate_summary.md, precheck.md), the catalog `gate_note`, and `.ignore/implementation/plan_failure_breakdown_standard.md` (written PLAN). No `failure_audit.md` of these ideas holds more than the automatic first guess ("other", needs the agent audit); the agent audits live in the decisions file. No `breakdown.json` exists for any of the 24.

Idea 44: its real catalog id is `44_per_view_selection_top_k_rerank` (the id in the first proposal matches the catalog; nothing to correct).

Classes are used strictly as defined in the brief. "Tie" = the ratio is 1.00 within the control's noise.

## Summary table

| catalog id | old | new | confidence | agree |
|---|---|---|---|---|
| 44_per_view_selection_top_k_rerank | idea | idea | high | yes |
| 41_recursive_node_wise_with_memory | idea | idea | high | yes |
| 45_per_view_selection_temporal_coherence | idea | idea | high | yes |
| 50_leave_one_mesh_out_protocol | model | model | medium | yes |
| 55_speed_quality_pareto_policy | idea | idea | high | yes |
| 58_classifier_wall_clock | idea | idea | high | yes |
| 95_occlusion_mesh_size_tiers | measurement | gate_rule | high | NO |
| 102_occlusion_node_lod | model | model | high | yes |
| 105_occlusion_streaming_prefetch | measurement | measurement | medium | yes |
| 109_shadow_caster_culling | implementation | implementation | high | yes |
| 112_state_sort_order | idea | idea | high | yes |
| 114_pick_ray_first_node | model | measurement | medium | NO |
| 116_broadphase_pair_pruning | implementation | implementation | medium | yes |
| 120_frustum_early_stop | model | idea | high | NO |
| 121_occlusion_cell_mask_one_mesh | idea | gate_rule | medium | NO |
| 124_occlusion_visible_part_lod | model | model | medium | yes |
| 127_onion_inference_hysteresis | idea | idea | high | yes |
| 129_hdc_offset_nonparametric | idea | model | medium | NO |
| 130_view_param_grid_classifier | model | model | high | yes |
| 141_selection_calibrated_fallback | idea | idea | high | yes |
| 144_structure_kmeans_density | model | idea | medium | NO |
| 148_tiled_lights_binned_baseline | idea | model | high | NO |
| 155_pooled_mask_vs_whole_mesh | idea | idea | medium | yes |
| 173_scene_table_gpu_bins | measurement | measurement | low | yes (see note) |

## Per idea

### 44_per_view_selection_top_k_rerank (old idea, new idea, HIGH, agree yes)
Evidence (an oracle): `playground/_output/44_per_view_selection_top_k_rerank/full/06_precheck/precheck.md:11`: "cap_holdout | 1337 | k=2, lowest 1% margins | 1.00665 | 1.13002 | 1.19961 | 1.00684 | 0.99997", last column = per-view oracle / global best, limit 0.985. Even the free perfect choice leaves 0.003 % on the held-out cap views; the charged oracle is 1.0009-1.0067 on all three cap seeds. Caveat recorded in `verdict.json` detail: the estimate is 16 x 16 rays, not the planned 8 x 8; this does not change the free oracle row. Same family as OD:1149 (item 133): per-view structure choice has no room in time.

### 41_recursive_node_wise_with_memory (idea, idea, HIGH, agree yes)
OD:1112 (item 117, agent audit): "no_headroom | DROP ... stopped at the pre-check: best-case arm gained 0.42 / 0.04 / 0.49 % (needs 1 %); control 2.8 % worse than SAH; label tree only 1.9 % better than SAH". `full/failure_audit.md` Detail: measured-residual upper bound 0.99576 / 0.99956 / 0.99509 (needs 0.99). An upper-limit arm shows no room.

### 45_per_view_selection_temporal_coherence (idea, idea, HIGH, agree yes)
`playground/_output/45_per_view_selection_temporal_coherence/full/verdict.json` detail: "stopped early: nothing to learn: the raw selector switches on 0.00245 of the held-out frames, below 0.05". Per path: great circle 0.00493, front arc 0.00162, revisit 0.00163. Nothing for hysteresis to fix; room is the measured switch rate itself. Caveat in the same detail: the rate depends on frames per path (idea 26's).

### 50_leave_one_mesh_out_protocol (model, model, MEDIUM, agree yes)
`full/07_summary/gate_summary.md`: 3 of 15 pass; model / SAH on held-out meshes 1.02-1.84; held-out-mesh axis accuracy 0.20-0.76 against 0.48-0.59 on the training meshes' held-out views; elongated_diagonal degenerate views 240 / 240. 4 training meshes x 180 views each, 60 epochs. Indirect: the gate's own note says "a FAIL here is the useful finding" and no agent audit exists. Points to a model that does not carry to unseen meshes (thin data, one model across meshes).

### 55_speed_quality_pareto_policy (idea, idea, HIGH, agree yes)
OD:1169 (item 143 g): "Code-fix ideas: 13, 16, 39, 40, 55, 90 and the 26 maybes under 2 %: CLOSED" (under 2 % of room). `full/verdict.json` key metrics: ratio_vs_best_single 1.00045 at every budget (gate <= 0.985): the policy equals the best single structure. OD:606 (item 13): a train-best baseline gives about 0.92 on the cap, so the "policy / SAH 0.89-0.94" is the single structure's own gain. OD:1149 (item 133): per-view structure choice has no room in time.

### 58_classifier_wall_clock (idea, idea, HIGH, agree yes)
OD:1107 (item 117): "no_headroom | DROP ... classifier vs SAH wall clock -0.07 / -0.57 / +0.46 %, CI upper +0.6 to +1.1 %; perfect picker only 1.36 % on proxy; timing-order spread 2.4 %; inference 16-17 us = 2.5-2.9 % of traversal". A tie within noise (kept as FAIL by the owner); the oracle (perfect picker 1.36 %) shows no room, so `idea`, not `measurement`.

### 95_occlusion_mesh_size_tiers (measurement, gate_rule, HIGH, agree NO)
The run was BLOCKED because idea 89's hole rule demoted 2 of 9 merged meshes (catalog gate_note: "idea 89's hole rule demoted 2 of the 9 merged meshes ... so T250k and T500k have 2 of 3 meshes"). The owner later changed that rule: OD:830: "you wasted hours of processing and left a dumb rule. Idea 89's back-face hole demotion should have been dropped"; OD:832 (round 48): "No hole rule: every merged mesh with a closed share of at least 50 % is drawn"; OD:1094 (item 113): holes are not a pass/fail criterion. It lost only against a rule the owner later dropped: `gate_rule`.

### 102_occlusion_node_lod (model, model, HIGH, agree yes) - TIE case
OD:1116 (item 117): "training_data (labels are whole-mesh by construction ...) greedy labels take the root first so 0.04-2.6 % of nodes carry a label and the learned arm draws the same as the distance rule (ties on 67-100 % of views); 1102 fit poses for up to 13777 x 3 outputs". OD:861 (item 7): "The network decided at the root only ... never per node, so the idea's claim (a level per node) was not tested." Ratio 1.0000 at T100k and T500k, A/A steady (half-width 0.05 %, five runs): an exact tie that the owner kept as FAIL. The control was steady, but the tie comes from degenerate labels, not from a method limit, so `model` (not `idea`).

### 105_occlusion_streaming_prefetch (measurement, measurement, MEDIUM, agree yes)
Recorded BLOCKED both runs because the pooled A/A failed (OD:864 item 10: T100k half-width 0.642 %, T500k 0.310 %; re-run T250k median 1.0051, half-width 0.463 %). PLAN:57: "A timed span is long enough for the clock (105's A/A failed on 1-2 us spans)". Medium, not high: both runs also report the learned prefetch 50-90 % slower than load on demand (1.4953 / 1.9202 / 1.7501), which the owner reads as a probable real FAIL (OD:864: "an A/A fix could at best confirm a FAIL"). Alternative if the main session prefers the underlying result: idea or model.

### 109_shadow_caster_culling (implementation, implementation, HIGH, agree yes)
OD:1086 (item 109, agent audit, numbers spot-checked): "cause harness_bug (a design omission) with training_data second ... the network's keep set is never intersected with the light frustum (`run_flow.py:447-452`), while the constant and distance ablations are". Agent estimate with network AND frustum about 0.85 / 0.67 / 0.73; with inference counted it fails (T500k_1: inference 26.9 us, saving about 13.6 us). The cost that lost is avoidable code in the idea's own arm, so `implementation` (not `invalid`: the run itself was sound and the record VALID). OD:1098 (item 115): "DROP withdrawn; fix and re-run as a new variant" (idea 146).

### 112_state_sort_order (idea, idea, HIGH, agree yes)
PLAN:9: "Several ideas could not win by construction: ... an order family that triples state runs (112)". `full/verdict.json`: learned order makes about 71 state switches against 23; the constant key (1.11-1.34) and distance order (1.08-1.32) are slower than the state sort too; all three arms lose, A/A steady (0.08-0.46 %). OD:941 (item 35) 13-36 % slower. Closed as "112b no room" in OD:1169 (item 143 f). Same pattern as 104 (already applied).

### 114_pick_ray_first_node (model, measurement, MEDIUM, agree NO)
The first block was a degenerate PARENT network (idea 100 seed 1337; OD:956 item 43). That was fixed by re-running on idea 136's networks, so it is not the recorded cause any more. The last record is OD:994 (item 63): "INCOMPLETE, BLOCKED: T500k: pooled A/A control failed, median 1.0011, half-width 0.526 % (limits 0.25 % from 1, 0.50 %)". Ratios 1.0490 / 1.0230 / 1.0105 (CI upper 1.07 / 1.04 / 1.02) say the learned pick is also slower; so medium, not high. The parent's earlier degenerate network is named here: idea 100 (blocked 103, 114, 115, 121, 122).

### 116_broadphase_pair_pruning (implementation, implementation, MEDIUM, agree yes)
`full/09_summary/gate_summary.md`: learned / sort-and-sweep 1.5702 / 1.6444 / 1.7212; "no network degenerate"; candidate pairs ratio 0.45-0.62 (the network works); constant network 1.75-1.78 and distance rule 1.42-1.61 also slower; sort-only is 0.69 of the sweep. Inference is offline, so the loss is the per-region bookkeeping in the timed loop (OD:960 item 45: "its per-region bookkeeping costs more"). Medium: no phase breakdown exists to show the bookkeeping is avoidable; the sweep is only about 31 % of the baseline, which could also make it `idea`.

### 120_frustum_early_stop (model, idea, HIGH, agree NO)
OD:1111 (item 117): "no_headroom (inference far above the whole walk) ... without inference 7.8 % faster / 1.3 % slower / 1.5 % faster at T100k / T250k / T500k; with inference 4.9-5.6 times the exact walk; net removes only 4.5-13 % of box tests; 400 training views per mesh". Catalog note: "nearly all the gain is the early stop, not the network". Even with free inference the network gains 7.8 % at best and loses at T250k, so there is no room beyond the exact early stop: `idea`, not `model`. (The 4.9-5.6 x inference cost is a second, avoidable cost, but it is not the only loss.)

### 121_occlusion_cell_mask_one_mesh (idea, gate_rule, MEDIUM, agree NO)
OD:1098 (item 115): "recorded cause corrected from 'no headroom' to 'failed against an unfair baseline (the baseline's CPU strip is untimed; the owner: it should be counted); wins the draw against the whole mesh by 19-31 %; loses on unoptimised inference'". OD:1066 (item 99): masked draw 9.0 / 17.6 / 12.1 % slower than back-face baseline but 23 / 19 / 31 % faster than the whole mesh. The owner's correction names the baseline; so `gate_rule`. Medium: the same item adds a second cause (inference 113 us against a 29.6 us whole-mesh draw, an agent estimate), which would be `implementation`; the baseline change is the owner's stated one. The earlier degenerate-parent block (idea 100 seed 1337, OD:923 item 26) was a separate fault.

### 124_occlusion_visible_part_lod (model, model, MEDIUM, agree yes)
OD:1125 (item 121): "cause training_data ... The network's levels miss the 40 dB image floor on most views of the larger meshes (views floored 51-78 %) ... 1102 poses for 6889 groups; loss 0.32 on training against 0.64 held-out". Medium: the same item says no best-case arm was drawn (the room is an estimate) and inference (0.79 ms CPU, outside the gate) would fail every tier if counted; the line was then rested (OD:1209 item 163).

### 127_onion_inference_hysteresis (idea, idea, HIGH, agree yes)
OD:1054 (item 93): "cause no_headroom, decision DROP ... The automatic first guess (training_data) is wrong ... the calibrated reuse envelope is zero (r = beta = 0 in 16/16 bins) ... A perfect-reuse ceiling from the recorded answers: idea 100 0 % skipped frames (time ratio about 1.0 against a gate below 0.5)". An upper limit shows no room; the host network is not degenerate (it changes every frame), so it is not a parent-network case.

### 129_hdc_offset_nonparametric (idea, model, MEDIUM, agree NO)
OD:1143 (item 130): "cause training_data for the k-NN arm, a model-output fault for the tree arm ... k-NN uses k = 1 ... eta 0.4148 against 0.514 needed ... the tree arm's cap value is minus infinity ... 253 of 900 views"; headroom exists (the bar needs about 1.5 % of SAH cost, the cap headroom is 15.2 %). The owner rested the family (OD:1159 item 138 d) after idea 156's time finding (0.34 % at most), which is evidence for `idea` at the family level; medium because the audit was not spot-checked line by line and the two records point in different directions.

### 130_view_param_grid_classifier (model, model, HIGH, agree yes)
OD:1036 (item 84, agent audit): "REITERATE (training_data: the offset head). The gated grid_classifier is 1.0019 vs aa ... inference is solved (2.37 us) ... the loss comes from the offset: a per-class sigmoid offset trained with plain SmoothL1 ... lands on the oracle cell 3 times in 600 (the joint 21x25 arm: 224) ... best of the grid per view 0.9886 (about 1.1 % headroom)". Numbers recomputed by the main session. Room exists, the learned part is wrong.

### 141_selection_calibrated_fallback (idea, idea, HIGH, agree yes)
OD:1028 (item 80): "Shared finding of 141 and 144: the per-view structure gain (~5.7 % counted) is ~0.2 % once priced with idea 55's per-structure time (tinybvh fastest on 1193 of 1200 views)". OD:1149 (item 133): measured per-view choice 0.00 / -0.28 / 0.34 / -0.08 % against the single fastest, and "the structure-selection runs that were held ... (128, 133, 143, the 142 re-run, the 141 / 144 variants) have no room in time". The gate's own miss (cap_holdout/1337 1.00684 vs 1.005) came from a few uniform-grid picks, but the room is gone in time.

### 144_structure_kmeans_density (model, idea, MEDIUM, agree NO)
Same two records as 141 (OD:1028 item 80, OD:1149 item 133 name the 144 variant as having no room in time). Against that, the item 80 audit of 144 itself says "REITERATE: dragon_res4 cap 1.00565 and dragon_res3 seen CI upper 1.00002 come from a loose abstain rule". Medium: the gate FAIL is a model-rule fault, but the later measured oracle removes the room; I rank the room finding higher because the owner's rule is "no room: put to rest".

### 148_tiled_lights_binned_baseline (idea, model, HIGH, agree NO)
OD:1169 (item 143 c): "Idea 148: the 33 % coverage comes from a range cap (99.7 % of held-out views sit above it); with the cap lifted a 12 x 6 x 6 table covers 94 % at about 406 MB". OD:1149 (item 133 b): "Where it serves, the table is 20 % faster than the binned baseline (ratio 0.80; a perfect table 0.27); the control is clean ... Cause: coverage of the table's poses, a design matter, not a harness fault." OD:1213 (item 165): idea 164 repaired it and graduated: "Idea 148's 33 % coverage is explained and repaired by this variant". So the idea had room; the learned table's coverage (its pose data) was the fault: `model`.

### 155_pooled_mask_vs_whole_mesh (idea, idea, MEDIUM, agree yes)
OD:1203 (item 160 a): "FAIL 0/3 ... 14.9 % / 13.9 % / 26.4 % faster than the whole mesh ... but 3.3 / 8.6 / 4.3 times SLOWER than winner 125's fixed mask ... Cause: the gate's strongest baseline is a winner that does the same job better". The baseline was not changed later (it stayed in the standard gate), so not `gate_rule`; no oracle, so medium. Rested ("record as is").

### 173_scene_table_gpu_bins (measurement, measurement, LOW, agree yes with a note)
Not a failure: OD:1273 (item 195): "INCOMPLETE 3/3 ... usable. oracle_vs_t145_median 0.8968 / 0.9020 / 0.9009". The gate is measurement-only (catalog gate_note: "its gate only says whether the timing is usable"); the control was steady (0.09 %). INCOMPLETE is the designed pass-state; the finding is room (oracle about 10 % faster than the table arm). Suggest the main session leave the class empty or record `measurement` with this note; not applied at high confidence.

## Tie cases (owner kept as FAIL)
102 (ratio 1.0000, steady A/A, cause: degenerate labels, class `model`). 58 (within noise, oracle 1.36 %, class `idea`). 104 is already applied. No tie needed `measurement` (every control was steady for 58 and 102).

## Parent-network cases
114 (idea 100 seed 1337 degenerate, first run): recorded cause moved on, final record is a control failure (`measurement`). 121 and 103/115 were parent-blocked once; 121's final FAIL is a baseline/inference matter. 103 and 115 are already applied as `model`.

## Rows at HIGH confidence (for the main session to apply)
catalog_id<TAB>class<TAB>one-line evidence
44_per_view_selection_top_k_rerank	idea	precheck.md:11 per-view oracle 0.99997 of global best on cap_holdout, limit 0.985: no room
41_recursive_node_wise_with_memory	idea	owner_decisions.md:1112 best-case arm gained 0.42 / 0.04 / 0.49 % (needs 1 %): no headroom
45_per_view_selection_temporal_coherence	idea	verdict.json: raw selector switches on 0.00245 of frames (limit 0.05): nothing to learn
55_speed_quality_pareto_policy	idea	verdict.json ratio_vs_best_single 1.00045 at all budgets; owner_decisions.md:1169 under 2 % room, closed
58_classifier_wall_clock	idea	owner_decisions.md:1107 perfect picker only 1.36 % on proxy, CI upper +0.6 to +1.1 %: no headroom
95_occlusion_mesh_size_tiers	gate_rule	blocked by idea 89's hole rule, dropped by the owner (owner_decisions.md:830, 832, 1094)
102_occlusion_node_lod	model	owner_decisions.md:1116 labels whole-mesh by construction, 0.04-2.6 % of nodes labelled, ties with the distance rule
109_shadow_caster_culling	implementation	owner_decisions.md:1086 network keep set never intersected with the light frustum (run_flow.py:447-452), ablations were
112_state_sort_order	idea	plan_failure_breakdown_standard.md:9 order family triples state runs, could not win by construction
120_frustum_early_stop	idea	owner_decisions.md:1111 without inference 7.8 % / -1.3 % / 1.5 %; the exact early stop gives nearly all the gain
127_onion_inference_hysteresis	idea	owner_decisions.md:1054 reuse envelope zero, perfect-reuse ceiling 0 % skipped frames: no headroom
130_view_param_grid_classifier	model	owner_decisions.md:1036 offset head trained with plain SmoothL1, lands on the oracle cell 3 of 600; inference solved
141_selection_calibrated_fallback	idea	owner_decisions.md:1028 and :1149 counted gain 5.7 % is about 0.2 % in time; no room in time
148_tiled_lights_binned_baseline	model	owner_decisions.md:1169 33 % coverage from a pose range cap (99.7 % of views above it); lifted: 94 %; repaired by idea 164
