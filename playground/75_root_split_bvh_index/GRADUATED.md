# Graduated: 75_root_split_bvh_index

This idea graduated to the winning ideas on 2026-11-10 (commit `1716a58459a1ffe523402347bc86dc7dc33b2a09`).

- **Frozen copy:** [`winning_ideas/75_root_split_bvh_index/`](../../winning_ideas/75_root_split_bvh_index/GRADUATION.md), with its full-run data in `winning_ideas/_output/75_root_split_bvh_index/full/`
- **Verdict:** PASS 9/9; integrity OK
- **Confirmed by:** `81_root_bvh_time_wider` (`winning_ideas/81_root_bvh_time_wider/`)
- **Evidence:** Per-view root split over bvh-index, limited claim (owner round 36): counted cost PASS 9/9 on idea 72's meshes; held in time by idea 80 (PASS 4/4) and idea 81 (PASS 26/26, idea 78's meshes, 64 rays). Also passed: idea 83 (an 8-tree library keeps the gain at 7-11 % of the memory, PASS 4/4) and idea 84 (idea 82's FAIL 17/20 at 32 rays came from the measurement's asymmetry, PASS 3/3). Not shown: idea 82 at other seeds failed at 32 rays; scene types do not gain more than single objects on new meshes (idea 88 FAIL 0/3, though the pick beats the default SAH on every type at the median, 0.926-0.985); idea 85 INCOMPLETE. The gain is 2-7 % at the median, small beside idea 86's view-independent 8-wide BVH (0.23-0.40 x the default SAH).

This folder stays the runnable one: re-run the idea here. Nothing was removed.
