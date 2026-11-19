# Queue and next steps (in order)

One heavy job at a time; each idea: pre-build checklist (file 07) -> `chain_quick.bat <idea> <N>` behind `timed_gpu.sh q<N>` (build, pin, tests, quick) -> read quick -> commit -> `timed_gpu.sh f<N> 'playground\run_measured.bat <idea>'` + `watch_c.sh f<N>` -> record -> commit.

1. **119 reflection probe choice**: DONE, PASS earned (recorded).
2. **120 frustum early stop**: DONE, FAIL 1/3 (recorded, item 50). NEXT: step 3, idea 134.
3. **134: DONE, PASS but the rule never fired (item 51). Ask the owner about 134b (degenerate test on the held-out far cap views) before step 4; meanwhile continue with steps 6-8 (126, 109, 127-133).** Old text: **134 occlusion node pruning usable (idea 100b)**: build, pin, self-check, quick, full (it trains 9 meshes x 3 seeds, possibly with retries: expect hours; idea 100's own run time is the guide). Owner item 40d. Its outputs keep idea 100's layout keyed by the ORIGINAL seed.
4. Re-runs on 134's networks (each needs its config pointed at `playground/_output/134_occlusion_node_pruning_usable/...` instead of `100_occlusion_node_pruning`, a fix inside the idea, logged):
   - 114 pick ray first node (BLOCKED; its one INCOMPLETE re-run),
   - 103 (re-run on 134) then 115 gameplay ray skip,
   - 121 and 122 (BLOCKED by idea 100's network),
   - 125 occlusion live cache rebuilt (gate speed only, about 2.2 h).
5. **123 GPU-driven culling, 124 visible part LOD**: both read idea 100's networks: point them at 134 first (same reason). 124's arms were cut to 7 (about 5.6 h, may exceed 6 h: then BLOCKED with the estimate).
6. **126 free-view predictive masks** (gate declared, A/A 1 %, item 40b).
7. **109 re-run** (guard 95 % at shell 1.75, fresh seeds; item 40e).
8. **Planned variants** (step 3 of the goal), order 128, 129, 130, 127, 131, 132, 133: all coded, audited, fixed, gates declared; build each (several have new C++ tools never compiled: 127, 131, 132; 129 needs nosp_eval rebuilt for the train-only constant), quick, full.
   - 132 still ends INCOMPLETE until 3 gaps are filled (timing inputs, mask timing, mask CI): give a haiku worker that round first.
   - 131: about 2 million host calls per job; estimate the time before the full run (6 h rule).
9. **Backlog items added today**: `build-nosp-eval-train-constant` (compile nosp_eval after the HeadroomEvaluator change and check with and without --train-views); `onion-adoption-candidates` stays CONDITIONAL (only if 127, 131 or 132 passes, then ask the owner by MCQ).
10. **Closing checks** (end of goal): build_ideas_docs.py --check, build_idea_lineage.py --check, test_ideas_docs, test_idea_lineage, test_todo_tick_consistency, test_winning_ideas, critical-path --check; then the plain-language report.

## Rework queue (owner 2026-11-16, after the inference audit)

Owner: the ideas are good, the implementations are not (no optimisation, no speed-up, no fallback). Findings: `.ignore/implementation/inference_audit_2026-11-16.md`. Each item: workers code (optimised, inference counted, fallback), main session builds, pins, quick, full.

1. 132 on idea 136's networks behind its bucket table (audit candidate 1).
2. 131 and 127 on idea 136's networks (cheap Locate / hysteresis).
3. 125 (per-phase timing, faster miss inference, group-range draw).
4. New 139: idea 111 with a camera-cell keep table.
5. New 140: idea 106 with inference counted (C++ ONNX, table, smaller net).
6. New 141-144: reworks of 40, 46, 65, 71 (calibration, gate vs single, more meshes, density-sized k-means).
7. New 137, 138: model for warm-up, then table (items 60).
8. Family re-runs on idea 136 (114 re-run first), 126, 109, variants 128-133, as before.
