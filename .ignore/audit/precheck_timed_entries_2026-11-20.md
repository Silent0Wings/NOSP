# Pre-checks of the eight open entries that end in a timed run (2026-11-20)

Read-only. No tool, flow, benchmark or training was run. No git command that changes anything. Only this file was written.
Scratch script: `C:\Users\Gica\AppData\Local\Temp\claude\a6b8ec732ca27106\ee711c67-63be-4980-a173-79cb51cd70d4\scratchpad\precheck_timed\t121.py` (reads idea 121's stored draw rows).
Rule applied (PLAYGROUND_RULES.md section 17, "Order of unattended work"; wave brief): under about 2 % of possible gain, rest the idea; the strongest baseline is the one the standard gate would use.

## Result in one table

| # | Entry (todo line) | Verdict |
|---|---|---|
| 1 | root-bvh-practical (todo.md:196) | REST (under 2 %: the winner's rule is 9.7 % worse than the best fixed tree per mesh on camera rays, 0.25 % worse on shadow rays) |
| 2 | occlusion-node-lod-below-root (todo.md:250) | SUPERSEDED (by the owner's rest of the level-of-detail line, item 163) |
| 3 | model-warmup-then-table (todo.md:287) | REST (under 2 %: 137 has at most 0.6 % room, 138 has 0.00 to 0.34 % room) |
| 4 | occlusion-gpu-driven-culling, idea 123 (todo.md:300) | REST (under 2 %: the network's mask draw is 11 to 43 % slower than the same cells drawn with no network) |
| 5 | occlusion-node-pruning-usable, idea 134 (todo.md:352) | SUPERSEDED (by idea 136, PASS 3/3, and by the closed re-runs) |
| 6 | no-model-ablation-arms (todo.md:369) | SUPERSEDED (all four children are done or closed; the two ideas it touched are final) |
| 7 | prerun-audit-cleanup (todo.md:401) | REST (nothing left that has room; the one open item needs a run nobody asked for) |
| 8 | ablation-study-matrix (todo.md:2456) | SUPERSEDED (all three measurements exist on disk; only three text lines are left, and they need no run) |

No entry earns BUILD WHEN QUIET. No entry waits on the owner for a build decision. The list of untimed steps that can be done now is at the end.

---

## 1. root-bvh-practical

**What its timed run would decide.** Whether idea 75's per-view root split still wins on new scene types, at 32 rays per side, and with a small fixed tree library, under a practical gate.

**What exists.** All three open questions already have a recorded result.
- Scene types: idea 85 (INCOMPLETE four times), then idea 88 FAIL 0/3 (architecture 0.952, CI upper 1.002; clutter 1.012, CI upper 1.034; interior 0.981, CI upper 1.008), todo.md:208 area and owner_decisions.md:728.
- Why 32 rays fails: idea 84 PASS 3/3 (every tree timed as two copies; todo.md:198).
- Small tree library: idea 83 PASS 4/4 (todo.md:197).
- Idea 75 is graduated with a limited claim (owner_decisions.md:728: "Stated as not shown: idea 82's 32-ray seeds, and any scene-type advantage"). Folder `playground/75_root_split_bvh_index/`, frozen.
- The only open sub-task is `new-idea-baseline-rules` (todo.md:201): a rule list for new ideas (count octree and kdtree, do not skip meshes, time a rejected pick as its own copy, add a closed scene with interior cameras). It is a standing rule for new ideas, not a run.

**Still wanted?** No. Later decisions:
- Item 80 area, todo.md:205 and owner_decisions.md:778: "idea 90 is not [run again] (its split is slower on every mesh)". Idea 90 put 75's split over tinybvh's BVH8: split / plain BVH8 = 1.06 to 1.66 on all 9 meshes.
- Item 207 (owner_decisions.md:1297, idea 176's count): "Against the strongest baseline there is nothing to win ... the ray-scene topic for the tree winners is AT REST".
- Item 139 topic 2 (owner_decisions.md:1161): "entries touching winners: close all".

**Room, from stored rows only.**
- Camera rays, counted, 9 meshes (precheck_176, `.ignore/audit/precheck_176_ray_scene_tree_winners_2026-11-20.md:40`): the rule's cost against the best panel member per mesh is 0.944, 1.017, 0.987, 1.073, 1.234, 0.985, 0.980, 0.988, 1.665. Mean = 9.873 / 9 = 1.097, so the rule is 9.7 % worse than the strongest fixed tree on average, and worse on 4 of 9 meshes.
- Shadow rays, counted, 9 cases (owner_decisions.md:1297): 4.6 % cheaper than the default SAH, 0.5 % cheaper than plain bvh-index, 0.25 % MORE expensive than the best fixed tree (range 0.19 to 0.30 %), loses in 8 of 9 cases.
- The strongest baseline is BVH8_CPU (idea 86 PASS 9/9: 0.23 to 0.40 of the default SAH time, todo.md:204). Idea 75's own gain against the default SAH is 2 to 7 % (owner_decisions.md:728), which is small beside that.
- The pick itself costs 0.089 ms per view (idea 81), about equal to a whole small-scene frame's traversal (precheck_176 section 1).

**Verdict: REST (under 2 %).** Evidence: the strongest-baseline counts above (n = 9 meshes camera rays; n = 9 cases x 60,000 shadow rays). Suggested todo text: close the entry; keep `new-idea-baseline-rules` as a standing rule line in the rules file, not as a run.

---

## 2. occlusion-node-lod-below-root

**What its timed run would decide.** Whether a network that picks a level of detail per tree node (below the root) beats the distance rule.

**What exists.** Idea 102 (`playground/102_occlusion_node_lod`) ran: FAIL 0/3, an exact tie (learned / distance 1.0000, 0.9857, 1.0000) because the walk stopped at the root. Item 67 (owner_decisions.md:1002) asked for it again as "idea 145", but 145 became the winner `145_table_vs_live_occlusion`. No folder for the below-root variant exists (`ls playground`: no such folder). Its first sub-task (the label-variation check on stored data) was never recorded.

**Still wanted?** No. Owner decision item 163 (owner_decisions.md:1209, 2026-11-19): "Rest the level-of-detail line": ideas 159, 154 and 124 at rest; no variant, no probe." The below-root variant is the same line (a per-part or per-node level chosen by a network). Idea 102 was also audited DROP (cause training_data; owner_decisions.md:1116 area, item 117).

**Room, from stored rows.**
- Idea 159's stored frame split on T100k_1 (item 163): whole mesh 21.6 us, distance rule 31.1 us, table 22.9 us. The whole mesh beats the distance rule by 25 %. So a gate against the distance rule alone is weak; against the whole mesh the best case was "at most 11 % faster", and even the views' own best labels leave 25 / 55 / 47 % of views under the 40 dB picture floor (catalog 159 gate note), so those views are charged the whole mesh time.
- Idea 124 (owner_decisions.md:1125, item 121): 6 to 78 % of views floored on T100k, 50 to 71 % on T250k.
- No per-node room number exists; the one recorded oracle check (items 121, 163) points to under 2 % once the picture floor is charged.

**Verdict: SUPERSEDED (by owner_decisions.md:1209, item 163, the level-of-detail line at rest).** Suggested todo text: close; cite item 163. The idea number 145 in the entry is wrong (taken by the winner); fix when closing.

---

## 3. model-warmup-then-table

**What its timed run would decide.** Whether a network that answers during the warm-up (before the table has recorded views) and then hands over to the nearest-view table beats the plain table. Idea 137 (root per view, variant of 75); idea 138 (structure per view, variant of 14).

**What exists.** Neither folder exists (`ls playground`: no 137 or 138). Item 60 (owner_decisions.md:988) is the only decision. The prerequisite idea 114 ended INCOMPLETE (ratios 1.049 / 1.023 / 1.0105 against its baseline, i.e. slower; item 63).

**Still wanted?** No.
- Item 139 topic 2 (owner_decisions.md:1161): entries touching winners close, and "the variants for 09 / 59 latency and 14 uncapped baseline also close". 75 and 14 are both frozen winners.
- Item 133 (owner_decisions.md:1149): idea 156 measured the walk time per structure.

**Room, from stored rows.**
- 138 (structure per view): idea 156 measured the real time. Choosing the structure per view is 0.00 %, -0.28 %, 0.34 % and -0.08 % faster than always using the one fastest structure (4 units; its own room limit is 1 %). Item 80 (owner_decisions.md:1028): the counted per-view gain of about 5.7 % becomes about 0.2 % once priced. A warm-up network on top of a table that already has no room cannot add room.
- 137 (root per view): the gap between the oracle root and 75's gated pick is 5.8 % against 5.2 % at shell 0.4 R (precheck_176:74). So a better picker, even a perfect one, can add at most about 0.6 % of counted cost. And the rule already loses to the best fixed tree (section 1). A warm-up only covers the first views before the table fills, so its share of a long run is smaller still.
- The network's own inference (CPU ONNX 0.04 to 0.3 ms per view in this family) is charged during the warm-up; the standard gate counts it.

**Verdict: REST (under 2 %: 137 at most 0.6 %, 138 at most 0.34 %).** Suggested todo text: close; cite items 80, 133 (idea 156) and 139.

---

## 4. occlusion-gpu-driven-culling (idea 123)

**What its timed run would decide.** Whether a network run in a compute shader, with the mask and an indirect multi-draw all on the GPU, is faster than exact back-face culling at the camera point (the gate of idea 123, catalog and `quick/verdict.json`).

**What exists.** `playground/123_occlusion_gpu_driven_culling/` is built (cpp, shaders, scripts, tests). Quick run 2026-11-16: INCOMPLETE (A/A 1.0546, half-width 2.04 %; old, before the 2026-11-18 changes). No full run. `untimed_checks_2026-11-20.md` lines 124-139: all 8 pre-run code fixes are in; the open question is whether to run it (2 to 4 hours).

**Still wanted?** Not by the numbers. Related decisions: item 86 (owner_decisions.md:886) declared the gate "to run after 121"; item 115 (owner_decisions.md:1098) says idea 121 wins the draw against the whole mesh by 19 to 31 % but "loses on unoptimised inference"; the table winners 145 / 147 / 149 do the same job with no network at run time (item 163 rule, owner_decisions.md:1209 area: one GPU compute pass costs about 6 us whatever it computes).

**Room, from stored rows (idea 121's draw rows, which are the draw part of idea 123, no inference at all).** I read `playground/_output/121_occlusion_cell_mask_one_mesh/full/05_draw/*/run_draw.csv` (median GPU time per draw, 108 views per mesh, 9 meshes x 3 seeds). Medians in microseconds:

| mesh | whole mesh | mask draw (seed 1337) | cells with back-face, no network | back-face at camera point (gate baseline) |
|---|---:|---:|---:|---:|
| T100k_1 | 12.1 | 12.1 | 9.6 | 9.6 |
| T100k_2 | 16.1 | 12.0 | 10.8 | 11.3 |
| T100k_3 | 10.6 | 4.9 | 4.2 | 7.6 |
| T250k_1 | 29.5 | 23.8 | 18.1 | 20.3 |
| T250k_2 | 27.9 | 22.2 | 17.1 | 20.1 |
| T250k_3 | 27.4 | 22.0 | 16.6 | 18.7 |
| T500k_1 | 63.6 | 44.2 | 30.9 | 39.0 |
| T500k_2 | 65.1 | 52.3 | 39.5 | 44.5 |
| T500k_3 | 52.4 | 34.6 | 30.1 | 38.1 |

- Mask draw / cells with back-face: 1.26, 1.11, 1.17, 1.31, 1.30, 1.33, 1.43, 1.32, 1.15. The network's mask draw is 11 to 43 % slower than drawing the same cells with no network. The gate summary says the same (`07_summary/gate_summary.md`: mask / cells 1.13 to 1.40).
- Mask draw / back-face at the camera point: 1.26, 1.06, 0.64, 1.17, 1.10, 1.18, 1.13, 1.18, 0.91. It beats the gate baseline on 2 of 9 meshes, before any inference.
- Idea 123 adds, on top of this draw, a compute dispatch for the network and a second pass (mask and draw list). At about 6 us per pass (item 163 / idea 161's pre-check), that is 12 us on a whole-mesh frame of 10 to 16 us at T100k.
- The strongest baseline the standard gate would use is the no-network cell table (winners 147 and 149). Room against it is negative: -11 to -43 % before the compute passes.

**Verdict: REST (under 2 %: negative room).** Evidence: 9 meshes x 3 seeds x 108 views of idea 121's recorded draw. Caveat: 123's indirect multi-draw might cost less than 121's `glMultiDrawElements` per range; nothing stored measures that, and the compute passes would eat any such saving. Suggested todo text: close; cite idea 121 gate_summary and winners 147 / 149; the 2 to 4 hour run is not worth queueing.

---

## 5. occlusion-node-pruning-usable (idea 134)

**What its timed run would decide.** Whether idea 100 with a usable-network rule passes, and then whether the family re-runs (121, 122, 125, 114, 103, 115) work on its networks.

**What exists.** Idea 134: PASS 3/3 (owner_decisions.md:972, item 51), but the rule never fired. Idea 136 (`136_occlusion_node_pruning_cap_usable`) added the far-cap test: PASS 3/3, T100k_1 seed 1337 retrained to seed 1340 (owner_decisions.md:982, item 57). The re-runs followed: 121 FAIL 0/3 (item 98); 122 FAIL 0/3 (item 110); 125 PASS 3/3 and graduated (item 101, 116); 114 INCOMPLETE with ratios above 1 (item 63); 103 and 115 DROP (item 80, owner_decisions.md:1028); 123 rests (section 4). Idea 100 is frozen. The open sub-task `build-nosp-eval-train-constant` (todo.md:355) is a compile check of an engine tool, not a timed run.

**Still wanted?** No. Item 139 topic 7 (owner_decisions.md:1161): "close node pruning v2". Item 210 (owner_decisions.md:1303, answer 4): usable networks are now a standard list for new ideas (`tools/runq/usable_networks.py`, item 211).

**Room.** Idea 136's networks give 3.1 / 9.9 / 18.1 % faster than back-face (0.9691, 0.9009, 0.8193). That is idea 100's own win, already recorded and frozen. No further run on this base has room: the winners 147 and 149 replace the network with a table.

**Verdict: SUPERSEDED (by idea 136, PASS 3/3, and by the closed family re-runs).** Suggested todo text: close; the nosp_eval compile check stays as its own small build item if the owner wants it.

---

## 6. no-model-ablation-arms

**What its timed run would decide.** It is not a run of its own: it asks for table or rule arms to be added inside ideas before their full runs.

**What exists.** All four children are ticked (todo.md:370-373): 117-quantile-table-arm DONE; 118-growth-threshold-arm DONE (tool change not built); 125-nearest-ball-arm CLOSED (item 139); 111b-direction-table-arm CLOSED (superseded by idea 139).

**Still wanted?** No. The two ideas that got arms are final: 117 BLOCKED, no room (the full radius is needed on the full meshes; owner_decisions.md:962, item 46); 118 BLOCKED, the learned arm is 84 to 125 % slower than the baseline (items 47-48). The standing rule for new ideas (the no-network arm) is point 10 of the optimal-form checklist (`.ignore/implementation/template_optimal_form_checklist.md`, item 211).

**Room.** None for the ideas touched (117 and 118 above). 118's unbuilt tool change would only matter for a re-run nobody asked for.

**Verdict: SUPERSEDED (children done or closed; the rule lives in the checklist).** Suggested todo text: tick the parent.

---

## 7. prerun-audit-cleanup

**What its timed run would decide.** It is a list of code fixes before runs of ideas 103, 105, 115, 116, 117, 123. The timed part is the runs themselves.

**What exists** (`untimed_checks_2026-11-20.md` lines 46-139, which I re-read; the verdict files agree):
- 103: BLOCKED, dropped from the queue (item 80, owner_decisions.md:1028).
- 105: BLOCKED final, "No re-run" (item 10, owner_decisions.md:864).
- 115: dropped, no headroom (item 80).
- 116: FAIL, final (a PASS or FAIL is final, owner_decisions.md:875).
- 117: BLOCKED, no room (the network keeps the full radius; item 46). One open fix (found-share guard, about 10 lines plus one gate sentence) matters only for a new run that no decision asks for.
- 123: all eight fixes in the code; no run (section 4: rests).
- The "needs redesign" group (104, 106-114, 118-122) was handled by the later runs and items listed in the todo.

**Still wanted?** No. Every idea in the list is dropped, final or at rest.

**Verdict: REST (nothing left with room).** Optional tidy items that need no run: 103's README line 68 (`--width`/`--height`), 116's test at `tests/test_broadphase_pair_pruning.py:159-162`. They matter only if those ideas are revived, which no decision asks for. Suggested todo text: close; list the two tidy items as "only on revival".

---

## 8. ablation-study-matrix

**What its timed run would decide.** Which design choices (encoding, loss, dataset size, orientation, ray grid, stabilizer) produce the gains. It is an explanation study, not a speed claim, so a "room to win" figure does not apply.

**What exists.** Everything the entry lists was measured:
- Encoding, loss, density: `.ignore/benchmark_results/ablation_study.md` (33 runs, 3 seeds, 523 s, 2026-10-28; todo.md:2459 area).
- Dataset size curve: `.ignore/benchmark_results/dataset_size_curve/REPORT.md` (2026-11-03).
- Orientation (axis-aligned wins 180 of 180 poses), ray grid, stabilizer: `ablation_orientation.md`, `ablation_ray_grid.md`, `ablation_stabilizer.md` (2026-11-05, listed in `batch_2026-11-05_summary.md`). Owner items at owner_decisions.md:145-146 said "the measurement stays a heavy run (keep)"; it was run.
- Left over (todo.md:2456): the matrix rows carry no confidence range, and the three conclusion lines still read "Conclusion (fill after the RUN)".

**Still wanted?** Only as text. Adding a confidence range to the matrix needs a re-run of 33 trainings; training must be on the GPU (the owner's rule: no CPU training), and the matrix is on the older built-in scene, not the canonical bunny (the side benefit recorded in the todo). Low value.

**Proposed conclusion text, from the tables on disk (for the main session to apply; I did not edit those files):**
- Orientation: on the 4968-triangle bunny, 180 poses, PCA costs 14.6 % more than the axis-aligned oracle (CI 13.7 to 15.4 %) and the view-aligned depth oracle 8.2 % more (CI 7.9 to 8.4 %). Oriented splits do not pay on this mesh; the depth plane is a ceiling for a model, so a trained model cannot be better.
- Ray grid: exact agreement with M 64 is 0 % at M 16 and 11 % at M 32; all 36 reference poses are near-ties; mean regret 1.2 % (M 16) and 1.0 % (M 32). Small grids are not safe as labels.
- Stabilizer: it saves 41 to 153 rebuilds on moving paths and costs 1.8 to 2.2 % in tree quality there (CI above 0 on every moving path); zero effect on static and jitter paths. Ideal predictor, so the intervals are optimistic.

**Verdict: SUPERSEDED (measurements exist; the remaining work is three text lines).**

---

## Untimed build steps that can be done now

None of these is a build with expected gain. They are records:
1. Close or tick the eight entries as in the table above (text only; the main session applies it to `todo.md`, which I may not edit). Size: eight lines.
2. Fill the three conclusion lines in `.ignore/benchmark_results/ablation_orientation.md`, `ablation_ray_grid.md`, `ablation_stabilizer.md` with the text above. Size: about 9 lines. Files outside my allowed one.
3. Fix the idea number in the node-lod entry (145 is taken by the winner) when closing it. Size: one word.
4. Optional, only if the owner wants it: the `build-nosp-eval-train-constant` compile check (todo.md:355). It is a heavy build; do it when the machine is quiet, not now.

## Not verified

- I did not open idea 88's summary file, the 154 and 159 verdict files, or idea 156's summary; their numbers are quoted from the todo, the catalog gate notes and owner_decisions items (133, 163, 121).
- Idea 121's numbers are medians over views from its stored draw rows; I did not recompute the bootstrap ranges. Seed 1337 only is shown in the table; the other two seeds read the same within about 1 us.
- Idea 123's indirect multi-draw was not measured; the "6 us per compute pass" figure is from idea 161's pre-check as quoted in PLAYGROUND_RULES.md section 17, not re-read at its source.
- The 5.8 % against 5.2 % oracle gap (precheck_176:74) is at shell 0.4 R only, quoted from that pre-check, which itself says it was "not re-checked line by line".
- I did not read idea 85's or 88's output folders; the interior-category numbers come from the todo text.
- I did not check whether `.ignore/owner_inbox` holds a newer answer than owner_decisions.md; I searched owner_decisions.md only.
- The wave brief's list of frozen ideas was obeyed (nothing read or written outside the one report file except for reading).
