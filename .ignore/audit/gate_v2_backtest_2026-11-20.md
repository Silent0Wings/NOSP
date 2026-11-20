# Gate v2 back-test report

Pre-registered 2026-11-16 (tools/gate_v2/preregistration.md); commit e2ef278132cf98b94839488c23e356624e0037fb; resamples 10000, seed 20261109. Old v1 verdicts are printed beside every v2 result.

## Summary

| idea | v1 (recorded) | P margin guard | P strict guard | P alt margin | C (Holm) | bucket | flags | data |
|---|---|---|---|---|---|---|---|---|
| 66 | FAIL | NOT SCORED | NOT SCORED | - | NOT SCORED | unclassified | shaped the rules | unreadable: LoaderError: C:\Users\Gica\Github_Clones\NOSP-\playground\_output\66_classifier_bucket_table\full\02_prepare\idea51_poses.csv: 162 scored views have no pose (e.g. [6317, 6319, 6320]) |
| 67 | FAIL | FAIL | FAIL | FAIL | FAIL | mixed | shaped the rules | ok |
| 69 | PASS | NOT SCORED | NOT SCORED | - | NOT SCORED | unclassified | shaped the rules | unreadable: LoaderError: C:\Users\Gica\Github_Clones\NOSP-\playground\_output\69_classifier_onion_cache\full\02_prepare\idea51_poses.csv: 162 scored views have no pose (e.g. [6317, 6319, 6320]) |
| 56 | PASS | NOT SCORED | NOT SCORED | - | NOT SCORED | unclassified | shaped the rules | unreadable: LoaderError: C:\Users\Gica\Github_Clones\NOSP-\playground\_output\56_classifier_vs_sah\full\02_prepare\idea51_poses.csv: 162 scored views have no pose (e.g. [6317, 6319, 6320]) |
| 74 | FAIL | FAIL | FAIL | FAIL | FAIL | ceiling-limited | shaped the rules | ok |
| 43 | PASS | PASS | PASS | PASS | PASS | pass | - | ok |
| 47 | PASS | PASS | PASS | PASS | PASS | pass | v1 proxy-only PASS, v2 proxy-only PASS | ok |
| 61 | PASS | PASS | PASS | PASS | PASS | pass | v1 proxy-only PASS, v2 proxy-only PASS | ok |
| 76 | FAIL | FAIL | PASS | FAIL | FAIL | ceiling-limited | shaped the rules | ok |
| 102 | FAIL | DEGENERATE | DEGENERATE | DEGENERATE | DEGENERATE | structural tie | shaped the rules | ok |
| 46 | FAIL | DEGENERATE | DEGENERATE | DEGENERATE | DEGENERATE | degenerate | shaped the rules | ok |
| 65 | FAIL | NOT SCORED | NOT SCORED | - | NOT SCORED | unclassified | shaped the rules | no per-direction data: the table's per-view picks are not recorded (scores.json keeps pick counts only); per-structure costs exist in structures.nospstruct but the table would have to be re-fitted |
| 21 | FAIL | NOT SCORED | NOT SCORED | - | NOT SCORED | seed variance | shaped the rules | no per-direction data: per-view costs are not recorded (predictions only; the dataset is a binary cache outside the output folder); per-seed etas from verdict.json are used for the bucket |
| 73 | FAIL | NOT SCORED | NOT SCORED | - | NOT SCORED | unclassified | shaped the rules | no per-direction data: only aggregate scores.json is recorded (no per-view costs); no seeds: deterministic |
| 04 | FAIL | STOPPED AT PRE-CHECK | STOPPED AT PRE-CHECK | STOPPED AT PRE-CHECK | STOPPED AT PRE-CHECK | ceiling-limited | shaped the rules | stopped at pre-check |
| 41 | FAIL | STOPPED AT PRE-CHECK | STOPPED AT PRE-CHECK | STOPPED AT PRE-CHECK | STOPPED AT PRE-CHECK | ceiling-limited | shaped the rules | stopped at pre-check |

## Decision (rules h, m)

- moves_p: rescues [], demotions [] (independent of the rules: []), to DEGENERATE ['102', '46'], to UNRESOLVABLE []: **no verdict moved**
- moves_c: rescues [], demotions [] (independent of the rules: []), to DEGENERATE ['102', '46'], to UNRESOLVABLE []: **no verdict moved**
- control 102 (structural tie (idea 102)): got DEGENERATE, allowed ['DEGENERATE', 'FAIL']: holds
- control 46/cap_holdout (46 unseen cap: selector = global best): got DEGENERATE, allowed ['DEGENERATE', 'FAIL']: holds
- control 67 (real average loss (idea 67)): got FAIL, allowed ['FAIL']: holds
- control 04 (stopped at pre-check, ceiling-limited (rule o)): got STOPPED AT PRE-CHECK, allowed ['STOPPED AT PRE-CHECK', 'FAIL']: holds
- control 41 (stopped at pre-check, ceiling-limited (rule o)): got STOPPED AT PRE-CHECK, allowed ['STOPPED AT PRE-CHECK', 'FAIL']: holds
- **candidate P accepted: False; chosen gate: C (per mesh, Holm)** (no past PASS demoted among ideas that did not shape the rules: one-sided; no FAIL rescued: one-sided)

## Loss-guard calibration (item 68, expected, not tuned to)

- 76 curved_torus: recorded 1.002, v2 point 1.00196, CI lower 0.99886, margin trips no, expected False, on boundary yes: **held**
- 74 curved_torus: recorded 1.0037, v2 point 1.00337, CI lower 1.00013, margin trips yes, expected True, on boundary yes: **held**
- 69 curved_torus: recorded 1.0135, v2 point -, CI lower -, margin trips -, expected True, on boundary -: **not scored**
- The 1.002 margin was chosen AFTER seeing ideas 76 / 74 / 69: it is not independent evidence.
- Principled margin candidate (median recorded A/A or tie CI half-width, 379 values): 0.001101; verdicts that change with 1 + that value in place of 1.002: none

## Idea 66 (66_classifier_bucket_table)

- claim: the classifier bucket table beats SAH on unseen directions; baseline: SAH
- v1 gate (recorded): for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 training seeds: on the held-out unseen directions (cap_holdout), pooled table cost / pooled SAH cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1
- v1 verdict (recorded): FAIL: every mesh must satisfy ratio_vs_sah < 1 and ratio_vs_sah_ci_upper < 1: 2/3 pass; table / SAH worst seed per mesh: bunny 0.99894; dragon_res4 0.97217; dragon_res3 0.98995; Gate fixed in .ignore/implementation/plan_merge_ideas_66_70.md, section 66, before any run
- data: unreadable: LoaderError: C:\Users\Gica\Github_Clones\NOSP-\playground\_output\66_classifier_bucket_table\full\02_prepare\idea51_poses.csv: 162 scored views have no pose (e.g. [6317, 6319, 6320])

### headroom (ceiling vs baseline, rule p)

- shaped the rules (t): the near miss that started gate v2; its demotion does not count as independent

- **bucket: unclassified** (no per-direction data and no unit evidence)

## Idea 67 (67_model_tree_bucket_table)

- claim: the merged model-tree table beats SAH on held-out views; baseline: SAH
- v1 gate (recorded): for every mesh (bunny, dragon_res4, dragon_res3): pooled merged cost / pooled SAH cost on the held-out views < 1, and the upper end of its 95 % cell-cluster bootstrap CI < 1
- v1 verdict (recorded): FAIL: every mesh must satisfy ratio_vs_sah < 1 and ratio_vs_sah_ci_upper < 1: 1/3 pass; Gate declared in .ignore/implementation/plan_merge_ideas_66_70.md, section 67 (owner round 11), before any run
- data: ok

### headroom (ceiling vs baseline, rule p)

- heldout/bunny: ceiling / baseline pooled 0.98094 (CI 0.97968-0.98214, room 1.906 %), mean of per-view 0.98054 (room 1.946 %); seeds: no seeds
- heldout/dragon_res4: ceiling / baseline pooled 0.95856 (CI 0.95698-0.96012, room 4.144 %), mean of per-view 0.95795 (room 4.205 %); seeds: no seeds
- heldout/dragon_res3: ceiling / baseline pooled 0.96995 (CI 0.96849-0.97136, room 3.005 %), mean of per-view 0.96925 (room 3.075 %); seeds: no seeds

### group heldout: P FAIL (strict FAIL), C FAIL

- measure counted; guard margin applied: counted-cost margin 0.002; baseline used: declared; selection / inference charged: no

| mesh | pooled ratio | CI lower | CI upper | per-view mean | seeds | worst seed | seed median | consistent (n) | oracle | headroom | captured | same answer | nodes | guard strict | guard margin | on boundary | degenerate | clusters |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bunny | 1.01287 | 1.011786 | 1.013994 | 1.01282 | 1337 1.01433, 7 1.01198, 42 1.01231 | 1337 1.01433 | 1.01231 | yes above | 0.98094 | 0.01906 | -0.675 | 0.0000 | - | yes | yes | no | - | 256 direction |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {"1337": {"recorded_costRatio": 1.01433329, "recomputed": 1.0143332931131996}, "7": {"recorded_costRatio": 1.0119751, "recomputed": 1.0119750964843575}, "42": {"recorded_costRatio": 1.01230696, "recomputed": 1.0123069611837736}}, "same_answ |||||||||||||||||| |
| dragon_res4 | 0.99007 | 0.988373 | 0.991814 | 0.98996 | 1337 0.99432, 7 0.98879, 42 0.98712 | 1337 0.99432 | 0.98879 | yes below | 0.95856 | 0.04144 | 0.239 | 0.0013 | - | no | no | no | - | 256 direction |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {"1337": {"recorded_costRatio": 0.994319161, "recomputed": 0.9943191607267488}, "7": {"recorded_costRatio": 0.98878767, "recomputed": 0.9887876699602273}, "42": {"recorded_costRatio": 0.987116856, "recomputed": 0.9871168560448236}}, "same_a |||||||||||||||||| |
| dragon_res3 | 0.99876 | 0.997455 | 1.000028 | 0.99866 | 1337 1.00167, 7 0.99844, 42 0.99617 | 1337 1.00167 | 0.99844 | no both | 0.96995 | 0.03005 | 0.041 | 0.0000 | - | no | no | no | - | 256 direction |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {"1337": {"recorded_costRatio": 1.00167063, "recomputed": 1.0016706334942953}, "7": {"recorded_costRatio": 0.998441431, "recomputed": 0.9984414310521913}, "42": {"recorded_costRatio": 0.99616831, "recomputed": 0.9961683096369012}}, "same_an |||||||||||||||||| |

- P variant equal: point 1.00057, CI 0.99045-1.01263, share of resamples < 1 0.4266, pass (margin guard) no, pass (strict guard) no
- P variant cost: point 1.00080, CI 0.99045-1.01263, share of resamples < 1 0.4151, pass (margin guard) no, pass (strict guard) no
- P variant perview: point 1.00048, CI 0.99037-1.01257, share of resamples < 1 0.4358, pass (margin guard) no, pass (strict guard) no
- P variant median: point 0.99876, CI 0.98894-1.01362, share of resamples < 1 0.7255, pass (margin guard) no, pass (strict guard) no
- fragile to weighting: no; fragile to statistic: no
- leave-one-mesh-out (k): pass holds for every drop: no; drop bunny: 0.99442 (CI upper 0.99957) PASS; drop dragon_res4: 1.00582 (CI upper 1.01360) FAIL; drop dragon_res3: 1.00147 (CI upper 1.01362) FAIL
- gate C: bunny: p 1.00000, Holm 1.00000, keep H0; dragon_res4: p 0.00010, Holm 0.00030, reject H0; dragon_res3: p 0.02730, Holm 0.05459, keep H0; uncorrected pass no
- proxy rule (r): v1 proxy-only PASS no, v2 proxy-only PASS no, smallest gain -0.057 %
- shaped the rules (t): listed near miss / control; its demotion does not count as independent

- **bucket: mixed** (failing units: loss x1, near x1)
  - heldout/bunny: loss (CI lower 1.01179 above 1); value 1.01287 < 1.0, CI 1.01179-1.01399, seeds [1.01433, 1.01198, 1.01231], oracle 0.98094, same 0.0000, nodes -
  - heldout/dragon_res4: pass (passes its threshold); value 0.99007 < 1.0, CI 0.98837-0.99181, seeds [0.99432, 0.98879, 0.98712], oracle 0.95856, same 0.0013, nodes -
  - heldout/dragon_res3: near (value 0.99876 within 1 % of 1, not significantly worse); value 0.99876 < 1.0, CI 0.99746-1.00003, seeds [1.00167, 0.99844, 0.99617], oracle 0.96995, same 0.0000, nodes -

## Idea 69 (69_classifier_onion_cache)

- claim: the merged onion cache beats SAH on unseen directions; baseline: SAH
- v1 gate (recorded): for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 training seeds: on the held-out unseen directions (cap_holdout), pooled merged cost / pooled SAH cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1
- v1 verdict (recorded): PASS: every mesh must satisfy ratio_vs_sah < 1 and ratio_vs_sah_ci_upper < 1: 3/3 pass; merged / SAH, worst seed per mesh: bunny/1337 0.9946; bunny/7 0.9964; bunny/42 0.9977; dragon_res4/1337 0.9732; dragon_res4/7 0.9722; dragon_res4/42 0.9726; dragon_res3/1337 0.9878; dragon_res3/7 0.9893; dragon_res3/42 0.9883. Gate frozen in .ignore/implementation/plan_merge_ideas_66_70.md (section 69, owner round 11), before any code or run
- data: unreadable: LoaderError: C:\Users\Gica\Github_Clones\NOSP-\playground\_output\69_classifier_onion_cache\full\02_prepare\idea51_poses.csv: 162 scored views have no pose (e.g. [6317, 6319, 6320])

### headroom (ceiling vs baseline, rule p)

- shaped the rules (t): loss-guard margin 1.002 chosen after seeing 76 / 74 / 69; its demotion does not count as independent

- **bucket: unclassified** (no per-direction data and no unit evidence)

## Idea 56 (56_classifier_vs_sah)

- claim: the classifier beats SAH on unseen directions; baseline: SAH
- v1 gate (recorded): for every seed: on the held-out unseen directions, pooled classifier cost / pooled SAH cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1, and the upper bound of the same CI on pooled classifier cost / pooled best-constant cost < 1
- v1 verdict (recorded): PASS: every seed must satisfy ratio_vs_sah < 1 and ratio_vs_sah_ci_upper < 1 and ratio_vs_constant_ci_upper < 1: 3/3 pass; classifier / SAH: cap_holdout/1337 0.9946; cap_holdout/7 0.9964; cap_holdout/42 0.9977; interleaved/1337 0.9892; interleaved/7 0.9894; interleaved/42 0.9892; A fixed plane clears the same test here: best constant cell / SAH is below 1 and so is its CI's upper bound. So the gate also requires classifier / constant below 1 at its CI's upper bound. Gate confirmed by the owner on 2026-11-06, before any full run
- data: unreadable: LoaderError: C:\Users\Gica\Github_Clones\NOSP-\playground\_output\56_classifier_vs_sah\full\02_prepare\idea51_poses.csv: 162 scored views have no pose (e.g. [6317, 6319, 6320])

### headroom (ceiling vs baseline, rule p)

- shaped the rules (t): rules (q)-(r) written after seeing 56 / 58; its demotion does not count as independent

- **bucket: unclassified** (no per-direction data and no unit evidence)

## Idea 74 (74_averaged_soft_classifier)

- claim: the averaged soft classifier beats default SAH on unseen directions; baseline: default SAH
- v1 gate (recorded): for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the measured panel members on that mesh, on the same views and rays.
- v1 verdict (recorded): FAIL: every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and panel_beaten_fraction > 0.5: 8/9 pass; Gate declared before any code or run (.ignore/implementation/plan_enhance_top_ideas.md section 2)
- data: ok

### headroom (ceiling vs baseline, rule p)

- cap_holdout/high_depth_complexity: ceiling / baseline pooled 0.84642 (CI 0.82156-0.87227, room 15.358 %), mean of per-view 0.90261 (room 9.739 %); seeds: no seeds
- cap_holdout/elongated_diagonal: ceiling / baseline pooled 0.99280 (CI 0.99075-0.99472, room 0.720 %), mean of per-view 0.99438 (room 0.562 %); seeds: no seeds
- cap_holdout/ellipsoid_cluster: ceiling / baseline pooled 0.95105 (CI 0.94915-0.95289, room 4.895 %), mean of per-view 0.96805 (room 3.195 %); seeds: no seeds
- cap_holdout/curved_torus: ceiling / baseline pooled 0.99590 (CI 0.99449-0.99720, room 0.410 %), mean of per-view 0.99568 (room 0.432 %); seeds: no seeds
- cap_holdout/suzane_lvl_1: ceiling / baseline pooled 0.94057 (CI 0.93541-0.94570, room 5.943 %), mean of per-view 0.96729 (room 3.271 %); seeds: no seeds
- cap_holdout/bunny: ceiling / baseline pooled 0.98657 (CI 0.98393-0.98905, room 1.343 %), mean of per-view 0.98684 (room 1.316 %); seeds: no seeds
- cap_holdout/dragon_res4: ceiling / baseline pooled 0.96862 (CI 0.96274-0.97431, room 3.138 %), mean of per-view 0.97701 (room 2.299 %); seeds: no seeds
- cap_holdout/dragon_res3: ceiling / baseline pooled 0.98006 (CI 0.97690-0.98304, room 1.994 %), mean of per-view 0.98399 (room 1.601 %); seeds: no seeds
- cap_holdout/crytek_sponza: ceiling / baseline pooled 0.91742 (CI 0.91397-0.92092, room 8.258 %), mean of per-view 0.94291 (room 5.709 %); seeds: no seeds

### group cap_holdout: P FAIL (strict FAIL), C FAIL

- measure counted; guard margin applied: counted-cost margin 0.002; baseline used: declared; selection / inference charged: no

| mesh | pooled ratio | CI lower | CI upper | per-view mean | seeds | worst seed | seed median | consistent (n) | oracle | headroom | captured | same answer | nodes | guard strict | guard margin | on boundary | degenerate | clusters |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| high_depth_complexity | 0.89838 | 0.882420 | 0.914193 | 0.92445 | 1337 0.90535, 7 0.87935, 42 0.91045 | 42 0.91045 | 0.90535 | yes below | 0.84642 | 0.15358 | 0.662 | 0.0000 | - | no | no | no | - | 36 direction |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {"1337": {"recorded_costRatio": 0.905350504, "recomputed": 0.9053505044026293}, "7": {"recorded_costRatio": 0.879349457, "recomputed": 0.8793494565218055}, "42": {"recorded_costRatio": 0.910454681, "recomputed": 0.9104546812705337}}, "same_ |||||||||||||||||| |
| elongated_diagonal | 0.99423 | 0.992055 | 0.996330 | 0.99670 | 1337 0.99425, 7 0.99398, 42 0.99446 | 42 0.99446 | 0.99425 | yes below | 0.99280 | 0.00720 | 0.801 | 0.4938 | - | no | no | no | - | 36 direction |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {"1337": {"recorded_costRatio": 0.994247397, "recomputed": 0.9942473974242773}, "7": {"recorded_costRatio": 0.993980915, "recomputed": 0.9939809145111219}, "42": {"recorded_costRatio": 0.994458794, "recomputed": 0.9944587936130366}}, "same_ |||||||||||||||||| |
| ellipsoid_cluster | 0.95178 | 0.949869 | 0.953658 | 0.97098 | 1337 0.95185, 7 0.95177, 42 0.95173 | 1337 0.95185 | 0.95177 | yes below | 0.95105 | 0.04895 | 0.985 | 0.0031 | - | no | no | no | - | 36 direction |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {"1337": {"recorded_costRatio": 0.951845683, "recomputed": 0.9518456833538758}, "7": {"recorded_costRatio": 0.951771173, "recomputed": 0.9517711734785237}, "42": {"recorded_costRatio": 0.951729435, "recomputed": 0.9517294355759071}}, "same_ |||||||||||||||||| |
| curved_torus | 1.00337 | 1.000128 | 1.006800 | 1.00131 | 1337 1.00295, 7 1.00347, 42 1.00369 | 42 1.00369 | 1.00347 | yes above | 0.99590 | 0.00410 | -0.822 | 0.3719 | - | yes | yes | yes | - | 36 direction |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {"1337": {"recorded_costRatio": 1.00295168, "recomputed": 1.0029516790228366}, "7": {"recorded_costRatio": 1.0034714, "recomputed": 1.0034713966753424}, "42": {"recorded_costRatio": 1.00368842, "recomputed": 1.0036884153244527}}, "same_answ |||||||||||||||||| |
| suzane_lvl_1 | 0.94503 | 0.939181 | 0.950731 | 0.97347 | 1337 0.94407, 7 0.94650, 42 0.94453 | 7 0.94650 | 0.94453 | yes below | 0.94057 | 0.05943 | 0.925 | 0.0015 | - | no | no | no | - | 36 direction |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {"1337": {"recorded_costRatio": 0.944073979, "recomputed": 0.9440739792432864}, "7": {"recorded_costRatio": 0.946496725, "recomputed": 0.9464967247903238}, "42": {"recorded_costRatio": 0.944530443, "recomputed": 0.944530443265276}}, "same_a |||||||||||||||||| |
| bunny | 0.99457 | 0.992790 | 0.996356 | 0.99669 | 1337 0.99458, 7 0.99401, 42 0.99511 | 42 0.99511 | 0.99458 | yes below | 0.98657 | 0.01343 | 0.404 | 0.0093 | - | no | no | no | - | 36 direction |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {"1337": {"recorded_costRatio": 0.994581306, "recomputed": 0.9945813053090625}, "7": {"recorded_costRatio": 0.994014414, "recomputed": 0.9940144134868958}, "42": {"recorded_costRatio": 0.995112103, "recomputed": 0.9951121023925338}}, "same_ |||||||||||||||||| |
| dragon_res4 | 0.97242 | 0.966552 | 0.978197 | 0.98289 | 1337 0.97248, 7 0.97148, 42 0.97330 | 42 0.97330 | 0.97248 | yes below | 0.96862 | 0.03138 | 0.879 | 0.0031 | - | no | no | no | - | 36 direction |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {"1337": {"recorded_costRatio": 0.972477221, "recomputed": 0.9724772208919517}, "7": {"recorded_costRatio": 0.971484461, "recomputed": 0.9714844616512736}, "42": {"recorded_costRatio": 0.973301693, "recomputed": 0.973301692806171}}, "same_a |||||||||||||||||| |
| dragon_res3 | 0.98508 | 0.981814 | 0.988227 | 0.99164 | 1337 0.98489, 7 0.98505, 42 0.98531 | 42 0.98531 | 0.98505 | yes below | 0.98006 | 0.01994 | 0.748 | 0.0062 | - | no | no | no | - | 36 direction |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {"1337": {"recorded_costRatio": 0.984891175, "recomputed": 0.984891175152129}, "7": {"recorded_costRatio": 0.98504885, "recomputed": 0.9850488498965023}, "42": {"recorded_costRatio": 0.985307639, "recomputed": 0.9853076392538024}}, "same_an |||||||||||||||||| |
| crytek_sponza | 0.91917 | 0.915535 | 0.922780 | 0.94405 | 1337 0.91909, 7 0.91921, 42 0.91921 | 7 0.91921 | 0.91921 | yes below | 0.91742 | 0.08258 | 0.979 | 0.0000 | - | no | no | no | - | 36 direction |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {"1337": {"recorded_costRatio": 0.919094895, "recomputed": 0.9190948948325518}, "7": {"recorded_costRatio": 0.919210267, "recomputed": 0.9192102672683425}, "42": {"recorded_costRatio": 0.919210267, "recomputed": 0.9192102672683425}}, "same_ |||||||||||||||||| |

- P variant equal: point 0.96267, CI 0.93843-0.98395, share of resamples < 1 1.0000, pass (margin guard) no, pass (strict guard) no
- P variant cost: point 0.95717, CI 0.93390-0.98335, share of resamples < 1 1.0000, pass (margin guard) no, pass (strict guard) no
- P variant perview: point 0.97580, CI 0.95812-0.99044, share of resamples < 1 1.0000, pass (margin guard) no, pass (strict guard) no
- P variant median: point 0.97242, CI 0.92059-0.99505, share of resamples < 1 0.9987, pass (margin guard) no, pass (strict guard) no
- fragile to weighting: no; fragile to statistic: no
- leave-one-mesh-out (k): pass holds for every drop: no; drop high_depth_complexity: 0.97071 (CI upper 0.98862) FAIL; drop elongated_diagonal: 0.95873 (CI upper 0.98169) FAIL; drop ellipsoid_cluster: 0.96403 (CI upper 0.98785) FAIL; drop curved_torus: 0.95758 (CI upper 0.97939) PASS; drop suzane_lvl_1: 0.96488 (CI upper 0.98770) FAIL; drop bunny: 0.95868 (CI upper 0.98178) FAIL; drop dragon_res4: 0.96145 (CI upper 0.98583) FAIL; drop dragon_res3: 0.95987 (CI upper 0.98345) FAIL; drop crytek_sponza: 0.96811 (CI upper 0.98885) FAIL
- gate C: high_depth_complexity: p 0.00010, Holm 0.00090, reject H0; elongated_diagonal: p 0.00010, Holm 0.00090, reject H0; ellipsoid_cluster: p 0.00010, Holm 0.00090, reject H0; curved_torus: p 0.98010, Holm 0.98010, keep H0; suzane_lvl_1: p 0.00010, Holm 0.00090, reject H0; bunny: p 0.00010, Holm 0.00090, reject H0; dragon_res4: p 0.00010, Holm 0.00090, reject H0; dragon_res3: p 0.00010, Holm 0.00090, reject H0; crytek_sponza: p 0.00010, Holm 0.00090, reject H0; uncorrected pass no
- proxy rule (r): v1 proxy-only PASS no, v2 proxy-only PASS no, smallest gain 3.733 %
- shaped the rules (t): loss-guard margin 1.002 chosen after seeing 76 / 74 / 69; its demotion does not count as independent

- **bucket: ceiling-limited** (every failing unit: ceiling)
  - cap_holdout/high_depth_complexity: pass (passes its threshold); value 0.89838 < 1.0, CI 0.88242-0.91419, seeds [0.90535, 0.87935, 0.91045], oracle 0.84642, same 0.0000, nodes -
  - cap_holdout/elongated_diagonal: pass (passes its threshold); value 0.99423 < 1.0, CI 0.99206-0.99633, seeds [0.99425, 0.99398, 0.99446], oracle 0.99280, same 0.4938, nodes -
  - cap_holdout/ellipsoid_cluster: pass (passes its threshold); value 0.95178 < 1.0, CI 0.94987-0.95366, seeds [0.95185, 0.95177, 0.95173], oracle 0.95105, same 0.0031, nodes -
  - cap_holdout/curved_torus: ceiling (oracle ratio 0.99590: the perfect pick cannot clear 1 or room < 0.5 %); value 1.00337 < 1.0, CI 1.00013-1.00680, seeds [1.00295, 1.00347, 1.00369], oracle 0.99590, same 0.3719, nodes -
  - cap_holdout/suzane_lvl_1: pass (passes its threshold); value 0.94503 < 1.0, CI 0.93918-0.95073, seeds [0.94407, 0.9465, 0.94453], oracle 0.94057, same 0.0015, nodes -
  - cap_holdout/bunny: pass (passes its threshold); value 0.99457 < 1.0, CI 0.99279-0.99636, seeds [0.99458, 0.99401, 0.99511], oracle 0.98657, same 0.0093, nodes -
  - cap_holdout/dragon_res4: pass (passes its threshold); value 0.97242 < 1.0, CI 0.96655-0.97820, seeds [0.97248, 0.97148, 0.9733], oracle 0.96862, same 0.0031, nodes -
  - cap_holdout/dragon_res3: pass (passes its threshold); value 0.98508 < 1.0, CI 0.98181-0.98823, seeds [0.98489, 0.98505, 0.98531], oracle 0.98006, same 0.0062, nodes -
  - cap_holdout/crytek_sponza: pass (passes its threshold); value 0.91917 < 1.0, CI 0.91553-0.92278, seeds [0.91909, 0.91921, 0.91921], oracle 0.91742, same 0.0000, nodes -

## Idea 43 (43_recursive_node_wise_rollback)

- claim: learned rollback beats no rollback at depth 3; baseline: no-rollback arm
- v1 gate (recorded): for every seed: pooled learned-rollback cost / pooled no-rollback cost at depth 3 on the held-out views <= 0.99
- v1 verdict (recorded): PASS: every seed must satisfy ratio_vs_no_rollback <= 0.99: 3/3 pass; PROVISIONAL: the gate's thresholds await owner confirmation
- data: ok

### headroom (ceiling vs baseline, rule p)

- heldout/bunny: ceiling not recorded

### group heldout: P PASS (strict PASS), C PASS

- measure counted; guard margin applied: counted-cost margin 0.002; baseline used: declared; selection / inference charged: no

| mesh | pooled ratio | CI lower | CI upper | per-view mean | seeds | worst seed | seed median | consistent (n) | oracle | headroom | captured | same answer | nodes | guard strict | guard margin | on boundary | degenerate | clusters |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bunny | 0.97709 | 0.974456 | 0.979597 | 0.97733 | 1337 0.97557, 7 0.97659, 42 0.97911 | 42 0.97911 | 0.97659 | yes below | - | - | - | 0.0000 | - | no | no | no | - | 60 view (directions not recorded: CI treats each view as a direction) |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {}, "same_answer_proxy": "learned cost equal to the baseline cost on the view"} |||||||||||||||||| |

- P variant equal: point 0.97709, CI 0.97446-0.97960, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- P variant cost: point 0.97709, CI 0.97446-0.97960, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- P variant perview: point 0.97733, CI 0.97460-0.97991, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- P variant median: point 0.97709, CI 0.97446-0.97960, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- fragile to weighting: no; fragile to statistic: no
- gate C: bunny: p 0.00010, Holm 0.00010, reject H0; uncorrected pass yes
- proxy rule (r): v1 proxy-only PASS no, v2 proxy-only PASS no, smallest gain 2.291 %

- **bucket: pass** (every unit passes)
  - heldout/bunny: pass (passes its threshold); value 0.97709 <= 0.99, CI 0.97446-0.97960, seeds [0.97557, 0.97659, 0.97911], oracle -, same 0.0000, nodes -

## Idea 47 (47_hybrid_global_local_split)

- claim: H1 (fixed root + node-wise) is no worse than H0 (fully node-wise); baseline: H0 arm
- v1 gate (recorded): for every seed: pooled H1 (fixed root + node-wise below) cost / pooled H0 (fully node-wise) cost on the held-out views <= 1.0, and pooled H1 cost / pooled depth-2 heuristic cost < 1.0
- v1 verdict (recorded): PASS: every seed must satisfy ratio_vs_node_wise <= 1 and ratio_vs_heuristic < 1: 3/3 pass; H1 / SAH (reported, not gated): seed 1337 1.0111, seed 7 1.0090, seed 42 1.0084; PROVISIONAL: the gate's thresholds await owner confirmation
- data: ok

### headroom (ceiling vs baseline, rule p)

- heldout/bunny: ceiling not recorded

### group heldout: P PASS (strict PASS), C PASS

- measure counted; guard margin applied: counted-cost margin 0.002; baseline used: declared; selection / inference charged: no

| mesh | pooled ratio | CI lower | CI upper | per-view mean | seeds | worst seed | seed median | consistent (n) | oracle | headroom | captured | same answer | nodes | guard strict | guard margin | on boundary | degenerate | clusters |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bunny | 0.99045 | 0.987745 | 0.993130 | 0.99070 | 1337 0.99001, 7 0.99198, 42 0.98935 | 7 0.99198 | 0.99001 | yes below | - | - | - | 0.0000 | - | no | no | no | - | 60 view (directions not recorded: CI treats each view as a direction) |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {}, "same_answer_proxy": "learned cost equal to the baseline cost on the view"} |||||||||||||||||| |

- P variant equal: point 0.99045, CI 0.98774-0.99313, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- P variant cost: point 0.99045, CI 0.98774-0.99313, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- P variant perview: point 0.99070, CI 0.98793-0.99348, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- P variant median: point 0.99045, CI 0.98774-0.99313, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- fragile to weighting: no; fragile to statistic: no
- gate C: bunny: p 0.00010, Holm 0.00010, reject H0; uncorrected pass yes
- proxy rule (r): v1 proxy-only PASS yes, v2 proxy-only PASS yes, smallest gain 0.955 %

- **bucket: pass** (every unit passes)
  - heldout/bunny: pass (passes its threshold); value 0.99045 <= 1.0, CI 0.98774-0.99313, seeds [0.99001, 0.99198, 0.98935], oracle -, same 0.0000, nodes -

## Idea 61 (61_hybrid_root_confirm)

- claim: H1 (fixed root + node-wise) is no worse than H0 (fully node-wise); baseline: H0 arm
- v1 gate (recorded): for every seed: pooled H1 (fixed root + node-wise below) cost / pooled H0 (fully node-wise) cost on the held-out views <= 1.0, and pooled H1 cost / pooled depth-2 heuristic cost < 1.0
- v1 verdict (recorded): PASS: every seed must satisfy ratio_vs_node_wise <= 1 and ratio_vs_heuristic < 1: 3/3 pass; H1 / SAH (reported, not gated): seed 1337 1.0102, seed 7 1.0111, seed 42 1.0112; gate declared under owner round 7 (owner_decisions.md, round 7 confirmation-idea gates, item 3)
- data: ok

### headroom (ceiling vs baseline, rule p)

- heldout/bunny: ceiling not recorded

### group heldout: P PASS (strict PASS), C PASS

- measure counted; guard margin applied: counted-cost margin 0.002; baseline used: declared; selection / inference charged: no

| mesh | pooled ratio | CI lower | CI upper | per-view mean | seeds | worst seed | seed median | consistent (n) | oracle | headroom | captured | same answer | nodes | guard strict | guard margin | on boundary | degenerate | clusters |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bunny | 0.99082 | 0.989265 | 0.992321 | 0.99081 | 1337 0.98987, 7 0.99177, 42 0.99081 | 7 0.99177 | 0.99081 | yes below | - | - | - | 0.0000 | - | no | no | no | - | 256 view (directions not recorded: CI treats each view as a direction) |
| | recorded: {"sah_dataset_vs_rebuilt_mismatches": 0, "costRatio_check": {}, "same_answer_proxy": "learned cost equal to the baseline cost on the view"} |||||||||||||||||| |

- P variant equal: point 0.99082, CI 0.98927-0.99232, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- P variant cost: point 0.99082, CI 0.98927-0.99232, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- P variant perview: point 0.99081, CI 0.98923-0.99234, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- P variant median: point 0.99082, CI 0.98927-0.99232, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- fragile to weighting: no; fragile to statistic: no
- gate C: bunny: p 0.00010, Holm 0.00010, reject H0; uncorrected pass yes
- proxy rule (r): v1 proxy-only PASS yes, v2 proxy-only PASS yes, smallest gain 0.918 %

- **bucket: pass** (every unit passes)
  - heldout/bunny: pass (passes its threshold); value 0.99082 <= 1.0, CI 0.98927-0.99232, seeds [0.98987, 0.99177, 0.99081], oracle -, same 0.0000, nodes -

## Idea 76 (76_fair_knn_lookup)

- claim: the fair k-NN lookup beats default SAH on unseen directions; baseline: default SAH
- v1 gate (recorded): for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the measured panel members on that mesh, on the same views and rays.
- v1 verdict (recorded): FAIL: every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and panel_beaten_fraction > 0.5: 8/9 pass; Gate declared before any code or run (plan_enhance_top_ideas.md section 2, the same sentence for ideas 73 to 76)
- data: ok
- note: no seeds: CI covers direction sampling only (the lookup is deterministic)

### headroom (ceiling vs baseline, rule p)

- cap_holdout/high_depth_complexity: ceiling / baseline pooled 0.84642 (CI 0.82156-0.87227, room 15.358 %), mean of per-view 0.90261 (room 9.739 %); seeds: no seeds
- cap_holdout/elongated_diagonal: ceiling / baseline pooled 0.99280 (CI 0.99075-0.99472, room 0.720 %), mean of per-view 0.99438 (room 0.562 %); seeds: no seeds
- cap_holdout/ellipsoid_cluster: ceiling / baseline pooled 0.95105 (CI 0.94915-0.95289, room 4.895 %), mean of per-view 0.96805 (room 3.195 %); seeds: no seeds
- cap_holdout/curved_torus: ceiling / baseline pooled 0.99590 (CI 0.99449-0.99720, room 0.410 %), mean of per-view 0.99568 (room 0.432 %); seeds: no seeds
- cap_holdout/suzane_lvl_1: ceiling / baseline pooled 0.94057 (CI 0.93541-0.94570, room 5.943 %), mean of per-view 0.96729 (room 3.271 %); seeds: no seeds
- cap_holdout/bunny: ceiling / baseline pooled 0.98657 (CI 0.98393-0.98905, room 1.343 %), mean of per-view 0.98684 (room 1.316 %); seeds: no seeds
- cap_holdout/dragon_res4: ceiling / baseline pooled 0.96862 (CI 0.96274-0.97431, room 3.138 %), mean of per-view 0.97701 (room 2.299 %); seeds: no seeds
- cap_holdout/dragon_res3: ceiling / baseline pooled 0.98006 (CI 0.97690-0.98304, room 1.994 %), mean of per-view 0.98399 (room 1.601 %); seeds: no seeds
- cap_holdout/crytek_sponza: ceiling / baseline pooled 0.91742 (CI 0.91397-0.92092, room 8.258 %), mean of per-view 0.94291 (room 5.709 %); seeds: no seeds

### group cap_holdout: P FAIL (strict PASS), C FAIL

- measure counted; guard margin applied: counted-cost margin 0.002; baseline used: constant plane; selection / inference charged: no
- beside: {"vs_declared_baseline": {"high_depth_complexity": {"point": 0.9694471818243667, "ci_lower": 0.9636390117211938, "ci_upper": 0.975056706061014}, "elongated_diagonal": {"point": 0.9949741521000683, "ci_lower": 0.9926372615788414, "ci_upper": 0.9970121868472565}, "ellipsoid_cluster": {"point": 0.9547143506245264, "ci_lower": 0.9520397092536447, "ci_upper": 0.9575720958022474}, "curved_torus": {"point": 1.0020163880903892, "ci_lower": 0.9989746602315474, "ci_upper": 1.00517554520337}, "suzane_lvl_1": {"point": 0.9476742228416218, "ci_lower": 0.9409792000211381, "ci_upper": 0.9544345042416473}, "b

| mesh | pooled ratio | CI lower | CI upper | per-view mean | seeds | worst seed | seed median | consistent (n) | oracle | headroom | captured | same answer | nodes | guard strict | guard margin | on boundary | degenerate | clusters |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| high_depth_complexity | 0.91197 | 0.902383 | 0.921475 | 0.92775 | no seeds: CI covers direction sampling only | - | - | -  | 0.79624 | 0.20376 | 0.432 | 0.0694 | - | no | no | no | - | 36 direction |
| | recorded: {"recorded_ratio_vs_sah": 0.9694471818243667, "recorded_ci_upper": 0.9750179847605405, "recorded_ci_lower": 0.9635456613554962} |||||||||||||||||| |
| elongated_diagonal | 0.99497 | 0.992763 | 0.997069 | 0.99676 | no seeds: CI covers direction sampling only | - | - | -  | 0.99280 | 0.00720 | 0.698 | 0.5417 | - | no | no | no | - | 36 direction |
| | recorded: {"recorded_ratio_vs_sah": 0.9949741521000683, "recorded_ci_upper": 0.9970344533279767, "recorded_ci_lower": 0.9927267717625189} |||||||||||||||||| |
| ellipsoid_cluster | 0.96133 | 0.958050 | 0.964859 | 0.97693 | no seeds: CI covers direction sampling only | - | - | -  | 0.95764 | 0.04236 | 0.913 | 0.0000 | - | no | no | no | - | 36 direction |
| | recorded: {"recorded_ratio_vs_sah": 0.9547143506245264, "recorded_ci_upper": 0.957606558013158, "recorded_ci_lower": 0.9521061273909462} |||||||||||||||||| |
| curved_torus | 1.00196 | 0.998864 | 1.005391 | 1.00120 | no seeds: CI covers direction sampling only | - | - | -  | 0.99584 | 0.00416 | -0.471 | 0.4352 | - | no | no | yes | - | 36 direction |
| | recorded: {"recorded_ratio_vs_sah": 1.0020163880903892, "recorded_ci_upper": 1.0052397246140607, "recorded_ci_lower": 0.9990391731870985} |||||||||||||||||| |
| suzane_lvl_1 | 0.95787 | 0.951403 | 0.964385 | 0.98354 | no seeds: CI covers direction sampling only | - | - | -  | 0.95069 | 0.04931 | 0.854 | 0.0046 | - | no | no | no | - | 36 direction |
| | recorded: {"recorded_ratio_vs_sah": 0.9476742228416218, "recorded_ci_upper": 0.9543046203644188, "recorded_ci_lower": 0.9411602536616211} |||||||||||||||||| |
| bunny | 0.99490 | 0.993237 | 0.996384 | 0.99707 | no seeds: CI covers direction sampling only | - | - | -  | 0.98657 | 0.01343 | 0.379 | 0.0046 | - | no | no | no | - | 36 direction |
| | recorded: {"recorded_ratio_vs_sah": 0.9949031626507504, "recorded_ci_upper": 0.9963893045956947, "recorded_ci_lower": 0.9932361185217976} |||||||||||||||||| |
| dragon_res4 | 0.99622 | 0.993748 | 0.998628 | 0.99861 | no seeds: CI covers direction sampling only | - | - | -  | 0.99252 | 0.00748 | 0.506 | 0.0000 | - | no | no | no | - | 36 direction |
| | recorded: {"recorded_ratio_vs_sah": 0.9722328340229248, "recorded_ci_upper": 0.977902908503722, "recorded_ci_lower": 0.9664368257117284} |||||||||||||||||| |
| dragon_res3 | 1.00222 | 0.999588 | 1.005412 | 1.00206 | no seeds: CI covers direction sampling only | - | - | -  | 0.99535 | 0.00465 | -0.478 | 0.0000 | - | no | yes | yes | - | 36 direction |
| | recorded: {"recorded_ratio_vs_sah": 0.9868314298133156, "recorded_ci_upper": 0.9900220255004892, "recorded_ci_lower": 0.9835705292478211} |||||||||||||||||| |
| crytek_sponza | 0.99853 | 0.996898 | 0.999833 | 0.99993 | no seeds: CI covers direction sampling only | - | - | -  | 0.99806 | 0.00194 | 0.757 | 0.0000 | - | no | no | no | - | 36 direction |
| | recorded: {"recorded_ratio_vs_sah": 0.9178587935075297, "recorded_ci_upper": 0.921320454305415, "recorded_ci_lower": 0.9143706206442991} |||||||||||||||||| |

- P variant equal: point 0.98000, CI 0.95890-0.99657, share of resamples < 1 0.9987, pass (margin guard) no, pass (strict guard) yes
- P variant cost: point 0.98337, CI 0.96236-0.99724, share of resamples < 1 0.9982, pass (margin guard) no, pass (strict guard) yes
- P variant perview: point 0.98710, CI 0.97013-0.99861, share of resamples < 1 0.9956, pass (margin guard) no, pass (strict guard) yes
- P variant median: point 0.99497, CI 0.95872-1.00001, share of resamples < 1 0.9748, pass (margin guard) no, pass (strict guard) no
- fragile to weighting: no; fragile to statistic: no
- leave-one-mesh-out (k): pass holds for every drop: no; drop high_depth_complexity: 0.98850 (CI upper 0.99891) FAIL; drop elongated_diagonal: 0.97813 (CI upper 0.99630) FAIL; drop ellipsoid_cluster: 0.98233 (CI upper 0.99885) FAIL; drop curved_torus: 0.97725 (CI upper 0.99522) FAIL; drop suzane_lvl_1: 0.98276 (CI upper 0.99896) FAIL; drop bunny: 0.97813 (CI upper 0.99607) FAIL; drop dragon_res4: 0.97797 (CI upper 0.99564) FAIL; drop dragon_res3: 0.97722 (CI upper 0.99513) PASS; drop crytek_sponza: 0.97768 (CI upper 0.99606) FAIL
- gate C: high_depth_complexity: p 0.00010, Holm 0.00090, reject H0; elongated_diagonal: p 0.00010, Holm 0.00090, reject H0; ellipsoid_cluster: p 0.00010, Holm 0.00090, reject H0; curved_torus: p 0.88501, Holm 1.00000, keep H0; suzane_lvl_1: p 0.00010, Holm 0.00090, reject H0; bunny: p 0.00010, Holm 0.00090, reject H0; dragon_res4: p 0.00120, Holm 0.00480, reject H0; dragon_res3: p 0.94511, Holm 1.00000, keep H0; crytek_sponza: p 0.00160, Holm 0.00480, reject H0; uncorrected pass no
- proxy rule (r): v1 proxy-only PASS no, v2 proxy-only PASS no, smallest gain 2.000 %
- shaped the rules (t): loss-guard margin 1.002 chosen after seeing 76 / 74 / 69; its demotion does not count as independent

- **bucket: ceiling-limited** (every failing unit: ceiling)
  - cap_holdout/high_depth_complexity: pass (passes its threshold); value 0.91197 < 1.0, CI 0.90238-0.92148, seeds [], oracle 0.79624, same 0.0694, nodes -
  - cap_holdout/elongated_diagonal: pass (passes its threshold); value 0.99497 < 1.0, CI 0.99276-0.99707, seeds [], oracle 0.99280, same 0.5417, nodes -
  - cap_holdout/ellipsoid_cluster: pass (passes its threshold); value 0.96133 < 1.0, CI 0.95805-0.96486, seeds [], oracle 0.95764, same 0.0000, nodes -
  - cap_holdout/curved_torus: ceiling (oracle ratio 0.99584: the perfect pick cannot clear 1 or room < 0.5 %); value 1.00196 < 1.0, CI 0.99886-1.00539, seeds [], oracle 0.99584, same 0.4352, nodes -
  - cap_holdout/suzane_lvl_1: pass (passes its threshold); value 0.95787 < 1.0, CI 0.95140-0.96438, seeds [], oracle 0.95069, same 0.0046, nodes -
  - cap_holdout/bunny: pass (passes its threshold); value 0.99490 < 1.0, CI 0.99324-0.99638, seeds [], oracle 0.98657, same 0.0046, nodes -
  - cap_holdout/dragon_res4: pass (passes its threshold); value 0.99622 < 1.0, CI 0.99375-0.99863, seeds [], oracle 0.99252, same 0.0000, nodes -
  - cap_holdout/dragon_res3: ceiling (oracle ratio 0.99535: the perfect pick cannot clear 1 or room < 0.5 %); value 1.00222 < 1.0, CI 0.99959-1.00541, seeds [], oracle 0.99535, same 0.0000, nodes -
  - cap_holdout/crytek_sponza: pass (passes its threshold); value 0.99853 < 1.0, CI 0.99690-0.99983, seeds [], oracle 0.99806, same 0.0000, nodes -

## Idea 102 (102_occlusion_node_lod)

- claim: the network's level per node draws faster than the distance rule; baseline: distance-only level rule
- v1 gate (recorded): for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU draw time (N = 512 draws per timer query) of the mesh with the network's level per node / that with the distance-only level rule fitted on the training views, < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, where a view whose image is below 40 dB PSNR against the full-detail render counts at the full mesh's time for that arm. Per tier, a pooled A/A control (two uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. PSNR per view is reported.
- v1 verdict (recorded): FAIL: every tier must satisfy median_ratio_vs_distance < 1 and ci_upper_vs_distance < 1: 0/3 pass; Gate declared 2026-11-13 by the owner in the goal (round 50), before any run (plan_occlusion_node_lod.md section 2)
- data: ok
- note: 102: worst-seed ratio recorded by the idea is printed beside the pooled one; A/A rows (full_b) are not scored

### headroom (ceiling vs baseline, rule p)

- T100k/T100k_1: ceiling not recorded
- T100k/T100k_2: ceiling not recorded
- T100k/T100k_3: ceiling not recorded
- T250k/T250k_1: ceiling not recorded
- T250k/T250k_2: ceiling not recorded
- T250k/T250k_3: ceiling not recorded
- T500k/T500k_1: ceiling not recorded
- T500k/T500k_2: ceiling not recorded
- T500k/T500k_3: ceiling not recorded

### group T100k: P DEGENERATE (strict DEGENERATE), C DEGENERATE

- measure timed; guard margin applied: timed: A/A half-width 0.000508; baseline used: declared; selection / inference charged: no; CI half-width 0.01365 exceeds the gain: UNRESOLVABLE

| mesh | pooled ratio | CI lower | CI upper | per-view mean | seeds | worst seed | seed median | consistent (n) | oracle | headroom | captured | same answer | nodes | guard strict | guard margin | on boundary | degenerate | clusters |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| T100k_1 | 1.00000 | 1.000000 | 1.000000 | 1.00000 | 1337 1.00000, 2024 1.00000, 7 1.00000 | 1337 1.00000 | 1.00000 | no both | - | - | - | 1.0000 | 1.000 | no | no | yes | nodes visited 1.000 < 2; same answer as baseline on 100.00 % of views; ratio exactly 1.0000 with zero spread across seeds and resamples | 108 view (each far cap view is one direction in idea 89's set; no pose file here) |
| | recorded: {"recorded_worst_seed_ratio": 1.0} |||||||||||||||||| |
| T100k_2 | 1.00055 | 0.972508 | 1.029464 | 1.00160 | 1337 1.01017, 2024 1.00316, 7 0.98833 | 1337 1.01017 | 1.00316 | no both | - | - | - | 0.6667 | 51.679 | no | yes | yes | - | 108 view (each far cap view is one direction in idea 89's set; no pose file here) |
| | recorded: {"recorded_worst_seed_ratio": 1.0101689354431518} |||||||||||||||||| |
| T100k_3 | 1.00000 | 1.000000 | 1.000000 | 1.00000 | 1337 1.00000, 2024 1.00000, 7 1.00000 | 1337 1.00000 | 1.00000 | no both | - | - | - | 1.0000 | 1.000 | no | no | yes | nodes visited 1.000 < 2; same answer as baseline on 100.00 % of views; ratio exactly 1.0000 with zero spread across seeds and resamples | 108 view (each far cap view is one direction in idea 89's set; no pose file here) |
| | recorded: {"recorded_worst_seed_ratio": 1.0} |||||||||||||||||| |

- P variant equal: point 1.00018, CI 0.98681-1.01411, share of resamples < 1 0.3410, pass (margin guard) no, pass (strict guard) no
- P variant cost: point 1.00027, CI 0.98368-1.01748, share of resamples < 1 0.3410, pass (margin guard) no, pass (strict guard) no
- P variant perview: point 1.00053, CI 0.99436-1.00806, share of resamples < 1 0.2937, pass (margin guard) no, pass (strict guard) no
- P variant median: point 1.00000, CI 0.98142-1.01973, share of resamples < 1 0.1239, pass (margin guard) no, pass (strict guard) no
- fragile to weighting: no; fragile to statistic: no
- leave-one-mesh-out (k): pass holds for every drop: no; drop T100k_1: 1.00028 (CI upper 1.01994) FAIL; drop T100k_2: 1.00000 (CI upper 1.00000) FAIL; drop T100k_3: 1.00028 (CI upper 1.01901) FAIL
- gate C: T100k_1: p 1.00000, Holm 1.00000, keep H0; T100k_2: p 0.51305, Holm 1.00000, keep H0; T100k_3: p 1.00000, Holm 1.00000, keep H0; uncorrected pass no

### group T250k: P DEGENERATE (strict DEGENERATE), C DEGENERATE

- measure timed; guard margin applied: timed: A/A half-width 0.000542; baseline used: declared; selection / inference charged: no; CI half-width 0.05494 exceeds the gain: UNRESOLVABLE

| mesh | pooled ratio | CI lower | CI upper | per-view mean | seeds | worst seed | seed median | consistent (n) | oracle | headroom | captured | same answer | nodes | guard strict | guard margin | on boundary | degenerate | clusters |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| T250k_1 | 1.00000 | 1.000000 | 1.000000 | 1.00000 | 1337 1.00000, 2024 1.00000, 7 1.00000 | 1337 1.00000 | 1.00000 | no both | - | - | - | 1.0000 | 1.000 | no | no | yes | nodes visited 1.000 < 2; same answer as baseline on 100.00 % of views; ratio exactly 1.0000 with zero spread across seeds and resamples | 108 view (each far cap view is one direction in idea 89's set; no pose file here) |
| | recorded: {"recorded_worst_seed_ratio": 1.0} |||||||||||||||||| |
| T250k_2 | 0.93229 | 0.834330 | 1.040254 | 0.95971 | 1337 0.92627, 2024 0.94161, 7 0.92901 | 2024 0.94161 | 0.92901 | yes below | - | - | - | 0.6821 | 1.000 | no | no | no | nodes visited 1.000 < 2 | 108 view (each far cap view is one direction in idea 89's set; no pose file here) |
| | recorded: {"recorded_worst_seed_ratio": 0.9416071011191981} |||||||||||||||||| |
| T250k_3 | 0.98104 | 0.958085 | 0.997703 | 0.98888 | 1337 0.97166, 2024 0.98572, 7 0.98572 | 2024 0.98572 | 0.98572 | yes below | - | - | - | 0.9753 | 1.000 | no | no | no | nodes visited 1.000 < 2 | 108 view (each far cap view is one direction in idea 89's set; no pose file here) |
| | recorded: {"recorded_worst_seed_ratio": 0.9857236299519381} |||||||||||||||||| |

- P variant equal: point 0.97111, CI 0.89952-1.00939, share of resamples < 1 0.9049, pass (margin guard) no, pass (strict guard) no
- P variant cost: point 0.97256, CI 0.90064-1.00920, share of resamples < 1 0.9050, pass (margin guard) no, pass (strict guard) no
- P variant perview: point 0.98286, CI 0.94065-1.00499, share of resamples < 1 0.9079, pass (margin guard) no, pass (strict guard) no
- P variant median: point 0.98104, CI 0.86489-1.00372, share of resamples < 1 0.6867, pass (margin guard) no, pass (strict guard) no
- fragile to weighting: no; fragile to statistic: no
- leave-one-mesh-out (k): pass holds for every drop: no; drop T250k_1: 0.95667 (CI upper 1.01618) FAIL; drop T250k_2: 0.99052 (CI upper 1.00000) FAIL; drop T250k_3: 0.96615 (CI upper 1.02118) FAIL
- gate C: T250k_1: p 1.00000, Holm 1.00000, keep H0; T250k_2: p 0.10239, Holm 0.20478, keep H0; T250k_3: p 0.01880, Holm 0.05639, keep H0; uncorrected pass no

### group T500k: P DEGENERATE (strict DEGENERATE), C DEGENERATE

- measure timed; guard margin applied: timed: A/A half-width 0.000541; baseline used: declared; selection / inference charged: no; CI half-width 0.03029 exceeds the gain: UNRESOLVABLE

| mesh | pooled ratio | CI lower | CI upper | per-view mean | seeds | worst seed | seed median | consistent (n) | oracle | headroom | captured | same answer | nodes | guard strict | guard margin | on boundary | degenerate | clusters |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| T500k_1 | 1.05846 | 1.028306 | 1.095570 | 1.08738 | 1337 1.10657, 2024 1.05348, 7 1.01532 | 1337 1.10657 | 1.05348 | yes above | - | - | - | 0.9290 | 1.000 | yes | yes | no | nodes visited 1.000 < 2 | 108 view (each far cap view is one direction in idea 89's set; no pose file here) |
| | recorded: {"recorded_worst_seed_ratio": 1.1065676889129958} |||||||||||||||||| |
| T500k_2 | 1.00000 | 1.000000 | 1.000000 | 1.00000 | 1337 1.00000, 2024 1.00000, 7 1.00000 | 1337 1.00000 | 1.00000 | no both | - | - | - | 1.0000 | 1.025 | no | no | yes | nodes visited 1.025 < 2; same answer as baseline on 100.00 % of views; ratio exactly 1.0000 with zero spread across seeds and resamples | 108 view (each far cap view is one direction in idea 89's set; no pose file here) |
| | recorded: {"recorded_worst_seed_ratio": 1.0} |||||||||||||||||| |
| T500k_3 | 1.00000 | 1.000000 | 1.000000 | 1.00000 | 1337 1.00000, 2024 1.00000, 7 1.00000 | 1337 1.00000 | 1.00000 | no both | - | - | - | 1.0000 | 1.000 | no | no | yes | nodes visited 1.000 < 2; same answer as baseline on 100.00 % of views; ratio exactly 1.0000 with zero spread across seeds and resamples | 108 view (each far cap view is one direction in idea 89's set; no pose file here) |
| | recorded: {"recorded_worst_seed_ratio": 1.0} |||||||||||||||||| |

- P variant equal: point 1.01949, CI 1.00000-1.06059, share of resamples < 1 0.0000, pass (margin guard) no, pass (strict guard) no
- P variant cost: point 1.01922, CI 1.00000-1.05956, share of resamples < 1 0.0000, pass (margin guard) no, pass (strict guard) no
- P variant perview: point 1.02913, CI 1.00000-1.08792, share of resamples < 1 0.0000, pass (margin guard) no, pass (strict guard) no
- P variant median: point 1.00000, CI 1.00000-1.08226, share of resamples < 1 0.0000, pass (margin guard) no, pass (strict guard) no
- fragile to weighting: no; fragile to statistic: no
- leave-one-mesh-out (k): pass holds for every drop: no; drop T500k_1: 1.00000 (CI upper 1.00000) FAIL; drop T500k_2: 1.02923 (CI upper 1.08180) FAIL; drop T500k_3: 1.02923 (CI upper 1.08151) FAIL
- gate C: T500k_1: p 1.00000, Holm 1.00000, keep H0; T500k_2: p 1.00000, Holm 1.00000, keep H0; T500k_3: p 1.00000, Holm 1.00000, keep H0; uncorrected pass no
- proxy rule (r): v1 proxy-only PASS no, v2 proxy-only PASS no, smallest gain -1.949 %
- shaped the rules (t): control (structural tie); its demotion does not count as independent

- **bucket: structural tie** (more than half of the units tie)
  - T100k/T100k_1: tie (nodes < 2, or same answer on >= 90 % of views, or an exact 1.0000); value 1.00000 < 1.0, CI 1.00000-1.00000, seeds [1.0, 1.0, 1.0], oracle -, same 1.0000, nodes 1.000
  - T100k/T100k_2: near (value 1.00055 within 1 % of 1, not significantly worse); value 1.00055 < 1.0, CI 0.97251-1.02946, seeds [1.01017, 1.00316, 0.98833], oracle -, same 0.6667, nodes 51.679
  - T100k/T100k_3: tie (nodes < 2, or same answer on >= 90 % of views, or an exact 1.0000); value 1.00000 < 1.0, CI 1.00000-1.00000, seeds [1.0, 1.0, 1.0], oracle -, same 1.0000, nodes 1.000
  - T250k/T250k_1: tie (nodes < 2, or same answer on >= 90 % of views, or an exact 1.0000); value 1.00000 < 1.0, CI 1.00000-1.00000, seeds [1.0, 1.0, 1.0], oracle -, same 1.0000, nodes 1.000
  - T250k/T250k_2: tie (nodes < 2, or same answer on >= 90 % of views, or an exact 1.0000); value 0.93229 < 1.0, CI 0.83433-1.04025, seeds [0.92627, 0.94161, 0.92901], oracle -, same 0.6821, nodes 1.000
  - T250k/T250k_3: tie (nodes < 2, or same answer on >= 90 % of views, or an exact 1.0000); value 0.98104 < 1.0, CI 0.95808-0.99770, seeds [0.97166, 0.98572, 0.98572], oracle -, same 0.9753, nodes 1.000
  - T500k/T500k_1: tie (nodes < 2, or same answer on >= 90 % of views, or an exact 1.0000); value 1.05846 < 1.0, CI 1.02831-1.09557, seeds [1.10657, 1.05348, 1.01532], oracle -, same 0.9290, nodes 1.000
  - T500k/T500k_2: tie (nodes < 2, or same answer on >= 90 % of views, or an exact 1.0000); value 1.00000 < 1.0, CI 1.00000-1.00000, seeds [1.0, 1.0, 1.0], oracle -, same 1.0000, nodes 1.025
  - T500k/T500k_3: tie (nodes < 2, or same answer on >= 90 % of views, or an exact 1.0000); value 1.00000 < 1.0, CI 1.00000-1.00000, seeds [1.0, 1.0, 1.0], oracle -, same 1.0000, nodes 1.000

## Idea 46 (46_per_view_selection_regret_loss)

- claim: the regret-trained selector beats the one global-best structure; baseline: global-best structure
- v1 gate (recorded): for every seed x split: pooled regret-arm cost / pooled global-best cost on the held-out views <= 0.985, and pooled regret-arm cost / pooled CE-arm cost <= 1.0
- v1 verdict (recorded): FAIL: every seed x split must satisfy ratio_vs_global_best <= 0.985 and ratio_vs_ce <= 1: 0/6 pass; PROVISIONAL: the gate's thresholds await owner confirmation
- data: ok

### headroom (ceiling vs baseline, rule p)

- interleaved/bunny: ceiling / baseline pooled 0.94294 (CI 0.93118-0.95383, room 5.706 %), mean of per-view 0.97385 (room 2.615 %); seeds: no seeds
- cap_holdout/bunny: ceiling / baseline pooled 0.99997 (CI 0.99995-0.99998, room 0.003 %), mean of per-view 0.99969 (room 0.031 %); seeds: no seeds

### group interleaved: P PASS (strict PASS), C PASS

- measure counted; guard margin applied: counted-cost margin 0.002; baseline used: declared; selection / inference charged: no

| mesh | pooled ratio | CI lower | CI upper | per-view mean | seeds | worst seed | seed median | consistent (n) | oracle | headroom | captured | same answer | nodes | guard strict | guard margin | on boundary | degenerate | clusters |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bunny | 0.94546 | 0.934069 | 0.956482 | 0.97550 | 1337 0.94514, 7 0.94588, 42 0.94538 | 7 0.94588 | 0.94538 | yes below | 0.94294 | 0.05706 | 0.956 | 0.6814 | - | no | no | no | - | 200 direction |
| | recorded: {"global_best": "tinybvh"} |||||||||||||||||| |

- P variant equal: point 0.94546, CI 0.93407-0.95648, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- P variant cost: point 0.94546, CI 0.93407-0.95648, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- P variant perview: point 0.97550, CI 0.97005-0.98073, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- P variant median: point 0.94546, CI 0.93407-0.95648, share of resamples < 1 1.0000, pass (margin guard) yes, pass (strict guard) yes
- fragile to weighting: no; fragile to statistic: no
- gate C: bunny: p 0.00010, Holm 0.00010, reject H0; uncorrected pass yes

### group cap_holdout: P DEGENERATE (strict DEGENERATE), C DEGENERATE

- measure counted; guard margin applied: counted-cost margin 0.002; baseline used: declared; selection / inference charged: no

| mesh | pooled ratio | CI lower | CI upper | per-view mean | seeds | worst seed | seed median | consistent (n) | oracle | headroom | captured | same answer | nodes | guard strict | guard margin | on boundary | degenerate | clusters |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bunny | 1.00000 | 1.000000 | 1.000000 | 1.00000 | 1337 1.00000, 7 1.00000, 42 1.00000 | 1337 1.00000 | 1.00000 | no both | 0.99997 | 0.00003 | 0.000 | 1.0000 | - | no | no | yes | same answer as baseline on 100.00 % of views; ratio exactly 1.0000 with zero spread across seeds and resamples | 150 direction |
| | recorded: {"global_best": "tinybvh"} |||||||||||||||||| |

- P variant equal: point 1.00000, CI 1.00000-1.00000, share of resamples < 1 0.0000, pass (margin guard) no, pass (strict guard) no
- P variant cost: point 1.00000, CI 1.00000-1.00000, share of resamples < 1 0.0000, pass (margin guard) no, pass (strict guard) no
- P variant perview: point 1.00000, CI 1.00000-1.00000, share of resamples < 1 0.0000, pass (margin guard) no, pass (strict guard) no
- P variant median: point 1.00000, CI 1.00000-1.00000, share of resamples < 1 0.0000, pass (margin guard) no, pass (strict guard) no
- fragile to weighting: no; fragile to statistic: no
- gate C: bunny: p 1.00000, Holm 1.00000, keep H0; uncorrected pass no
- proxy rule (r): v1 proxy-only PASS no, v2 proxy-only PASS no, smallest gain 0.000 %
- shaped the rules (t): control (unseen cap); its demotion does not count as independent

- **bucket: degenerate** (a degenerate rule fired)
  - interleaved/bunny: pass (passes its threshold); value 0.94546 <= 0.985, CI 0.93407-0.95648, seeds [0.94514, 0.94588, 0.94538], oracle 0.94294, same 0.6814, nodes -
  - cap_holdout/bunny: tie (nodes < 2, or same answer on >= 90 % of views, or an exact 1.0000); value 1.00000 <= 0.985, CI 1.00000-1.00000, seeds [1.0, 1.0, 1.0], oracle 0.99997, same 1.0000, nodes -

## Idea 65 (65_structure_bucket_table)

- claim: the structure bucket table beats the best single structure; baseline: best single structure
- v1 gate (recorded): for every mesh (bunny, dragon_res4, dragon_res3) and every split (interleaved, cap_holdout): pooled table cost / pooled best-single-structure cost on the held-out views <= 0.97
- v1 verdict (recorded): FAIL: every mesh x split must satisfy ratio_vs_best_single <= 0.97: 2/6 pass; Gate declared by the owner on 2026-11-08 (owner_decisions.md, round 10), before any code or run
- data: no per-direction data: the table's per-view picks are not recorded (scores.json keeps pick counts only); per-structure costs exist in structures.nospstruct but the table would have to be re-fitted

### headroom (ceiling vs baseline, rule p)

- shaped the rules (t): listed near miss; its demotion does not count as independent

- **bucket: unclassified** (no per-direction data and no unit evidence)

## Idea 21 (21_axis_split_model1_hdc_3bands_8seeds)

- claim: Model 1 clears eta on every seed; baseline: nosp_eval eta
- v1 gate (recorded): for every seed: interleaved passes nosp_eval (mean eta >= 0.85) and cap_holdout pooled eta > 0.514
- v1 verdict (recorded): FAIL: every seed must satisfy interleaved_pass >= 1 and cap_holdout_eta_pooled > 0.514: 7/8 pass; seed 1337: interleaved pass 0, cap eta 0.3892; seed 2024: interleaved pass 1, cap eta 0.7851; seed 7: interleaved pass 1, cap eta 0.6367; seed 11: interleaved pass 1, cap eta 0.8090; seed 23: interleaved pass 1, cap eta 0.8480; seed 42: interleaved pass 1, cap eta 0.7001; seed 99: interleaved pass 1, cap eta 0.6757; seed 314: interleaved pass 1, cap eta 0.7002
- data: no per-direction data: per-view costs are not recorded (predictions only; the dataset is a binary cache outside the output folder); per-seed etas from verdict.json are used for the bucket

### headroom (ceiling vs baseline, rule p)

- shaped the rules (t): listed near miss; its demotion does not count as independent

- **bucket: seed variance** (every failing unit: seed-split)
  - interleaved eta (per seed, >= 0.85): seed-split (seeds on both sides; the seed median passes, the deciding value fails); value 0.84600 >= 0.85, CI ---, seeds [0.8792, 0.846, 0.8538, 0.8804, 0.8613, 0.8721, 0.8726, 0.8759], oracle -, same -, nodes -
  - cap_holdout eta (per seed, > 0.514): seed-split (seeds on both sides; the seed median passes, the deciding value fails); value 0.38920 > 0.514, CI ---, seeds [0.809, 0.3892, 0.7851, 0.848, 0.7002, 0.7001, 0.6367, 0.6757], oracle -, same -, nodes -

## Idea 73 (73_direction_distance_table)

- claim: the direction-distance table beats default SAH; baseline: default SAH
- v1 gate (recorded): for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the measured panel members on that mesh, on the same views and rays.
- v1 verdict (recorded): FAIL: every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and panel_beaten_fraction > 0.5: 8/9 pass; Gate declared before any code or run (plan_enhance_top_ideas.md, section 2; owner rounds 14 and 15)
- data: no per-direction data: only aggregate scores.json is recorded (no per-view costs); no seeds: deterministic

### headroom (ceiling vs baseline, rule p)

- shaped the rules (t): listed near miss; its demotion does not count as independent

- **bucket: unclassified** (no per-direction data and no unit evidence)

## Idea 04 (04_free_oriented_split_family)

- claim: free-oriented headroom >= 1 % over SAH (G1: mean of per-view); baseline: SAH
- v1 gate (recorded): free-oriented headroom >= 1 % over SAH (audit), then a trained free-oriented predictor clearing mean eta >= 0.85 on all 3 seeds x 2 splits (finalized in stage 'summary')
- v1 verdict (recorded): FAIL: stopped early: G1: mean free-oriented headroom 0.969 % < 1.0 %; nothing to learn
- data: stopped at pre-check
- note: idea 04 containment puzzle (backlog 10a) is NOT resolved here: the axis family's per-view oracle is not in this folder

### headroom (ceiling vs baseline, rule p)

- all/bunny: ceiling / baseline pooled 0.98785 (CI 0.98706-0.98860, room 1.215 %), mean of per-view 0.99031 (room 0.969 %); seeds: no seeds
- shaped the rules (t): listed near miss / pre-check; its demotion does not count as independent

- **bucket: ceiling-limited** (every failing unit: ceiling)
  - all/bunny ceiling (mean): ceiling (oracle ratio 0.99031: the perfect pick cannot clear 0.99 or room < 0.5 %); value 0.99031 <= 0.99, CI ---, seeds [], oracle 0.99031, same -, nodes -

## Idea 41 (41_recursive_node_wise_with_memory)

- claim: M2 beats M0 at depth 3 (pre-check: the M3 bound must reach 0.99); baseline: M0 arm
- v1 gate (recorded): for every seed: pooled M2 (parent prediction + geometric residual) cost / pooled M0 (hidden state only) cost at depth 3 on the held-out views <= 0.99
- v1 verdict (recorded): FAIL: stopped early: the measured-residual upper bound does not reach 0.99: seed 1337 0.99576, seed 7 0.99956, seed 42 0.99509; PROVISIONAL: the gate's thresholds await owner confirmation
- data: stopped at pre-check

### headroom (ceiling vs baseline, rule p)

- heldout/bunny: ceiling / baseline pooled 0.99681 (CI 0.99390-0.99971, room 0.319 %), mean of per-view 0.99673 (room 0.327 %); seeds: 1337 0.99576, 7 0.99956, 42 0.99509; best seed 42 0.99509
- shaped the rules (t): pre-check example of rule (o); its demotion does not count as independent

- **bucket: ceiling-limited** (every failing unit: ceiling)
  - heldout/bunny ceiling (pooled): ceiling (oracle ratio 0.99681: the perfect pick cannot clear 0.99 or room < 0.5 %); value 0.99681 <= 0.99, CI ---, seeds [0.99576, 0.99956, 0.99509], oracle 0.99681, same -, nodes -
