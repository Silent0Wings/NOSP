# Example P/F/A counts (measured, `example-pfa-counts-pinned-all`)

Producer: `python tools/measure_example_pfa.py`; each example run as CTest runs it: `<exe> --verify-all-levels`, cwd = repository root. Every number below is parsed from program output.

| example | verdict | steps | checks | pass | red | n/a | levels |
|---|---|---|---|---|---|---|---|
| `verify_nosp_ex_camera_rays` | OK (rc 0) | 272 | 2720 | 2720 | 0 | 0 | 2 |
| `verify_nosp_ex_candidate_sweep` | OK (rc 0) | 2768 | 13840 | 13840 | 0 | 0 | 2 |
| `verify_nosp_ex_collection_loop` | OK (rc 0) | 40 | 200 | 169 | 0 | 31 | 2 |
| `verify_nosp_ex_compare_backends` | OK (rc 0) | 60 | 600 | 600 | 0 | 0 | 2 |
| `verify_nosp_ex_fibonacci_orbit` | OK (rc 0) | 179 | 1074 | 959 | 0 | 115 | 3 |
| `verify_nosp_ex_forced_build_and_traverse` | OK (rc 0) | 60 | 240 | 240 | 0 | 0 | 2 |
| `verify_nosp_ex_headroom_audit` | OK (rc 0) | 5006 | 30036 | 15036 | 0 | 15000 | 2 |
| `verify_nosp_ex_inference_rebuild` | OK (rc 0) | 42 | 504 | 469 | 0 | 35 | 2 |
| `verify_nosp_ex_instance_culling` | OK (rc 0) | 36 | 432 | 432 | 0 | 0 | 2 |
| `verify_nosp_ex_mesh_asset` | OK (rc 0) | 6 | 30 | 30 | 0 | 0 | 2 |
| `verify_nosp_ex_split_gallery` | OK (rc 0) | 21 | 105 | 73 | 0 | 32 | 2 |
| `verify_nosp_ex_training_replay` | OK (rc 0) | 4 | 24 | 24 | 0 | 0 | 2 |
| `verify_nosp_example_framework_selftest` | OK (rc 0) | 28 | 140 | 140 | 0 | 0 | 2 |

## Invariants reporting n/a (per example, count of n/a results)

| example | invariant | n/a results |
|---|---|---|
| `verify_nosp_ex_collection_loop` | running CRC equals the file CRC | 31 |
| `verify_nosp_ex_fibonacci_orbit` | tour visits the final poses in order | 115 |
| `verify_nosp_ex_headroom_audit` | e08_running_means_match_prefix_audit | 5002 |
| `verify_nosp_ex_headroom_audit` | e08_running_means_reach_full_audit | 4999 |
| `verify_nosp_ex_headroom_audit` | e08_verdict_matches_audit | 4999 |
| `verify_nosp_ex_inference_rebuild` | revisit reproduces the slow-orbit poses | 35 |
| `verify_nosp_ex_split_gallery` | family ranking is sorted, unavailable last | 16 |
| `verify_nosp_ex_split_gallery` | family tiles are the registry's results | 16 |

## n/a justification (every invariant with n/a > 0 on the CTest configuration)

| example | invariant | n/a | why it is legitimately not applicable |
|---|---|---|---|
| E06 collection loop | running CRC equals the file CRC | 31 | The running CRC is only comparable to the file CRC once the record chain is complete; every earlier step has no file CRC to compare yet (31 = all non-final steps over the two levels). |
| E02 Fibonacci orbit | tour visits the final poses in order | 115 | Defined only during the tour phase: 179 steps minus the 64 tour steps = 115 non-tour steps. |
| E08 headroom audit | e08_running_means_match_prefix_audit | 5002 | The prefix comparison needs the accumulated audit to be completed at that step; n/a on every step where it is not. |
| E08 headroom audit | e08_running_means_reach_full_audit | 4999 | Only the final accumulated step can reach the full audit. |
| E08 headroom audit | e08_verdict_matches_audit | 4999 | The verdict exists only once the audit is complete (final step). |
| E10 inference rebuild | revisit reproduces the slow-orbit poses | 35 | Defined only inside the revisit phase. |
| E07 split gallery | family tiles are the registry's results | 16 | The family tiles exist only at level 1 (one step per registry family); n/a on the 16 level-0 steps (21 steps = 16 + 5). Added 2026-10-16 with the family gallery. |
| E07 split gallery | family ranking is sorted, unavailable last | 16 | Same: the ranking is a level-1 property. |

Re-generated 2026-10-16 (E07 grew from 17 steps / 68 checks to 21 / 105 / 73 pass / 32 n/a when the family tiles landed; its model test already pinned the new line). Mutation evidence: `example_pfa_mutation_check.md`.

