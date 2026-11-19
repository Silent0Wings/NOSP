# Check 78: room against the best fixed arm (read-only, 2026-11-19)

Source: `playground/_output/78_root_bvh_wider_meshes/full/` (verdict.json, 04_score/scores.json, 03_measure/*/costs.npz). No run, no build, no timing. Script and output: `.ignore/audit/scratch_check_78/room.py`, `room_out.json`.

## 1. What idea 78 is

- **Idea:** root split over bvh-index. One root plane cuts the mesh into two subtrees. Each plane gives one "joined" tree (153 planes per mesh). Per view, a kNN lookup (idea 76) picks one joined tree; if the plane is rejected, plain bvh-index is used.
- **Arms:** plain bvh-index (the baseline); default SAH tree; constant plane over SAH trees (best on training views); static root over joined trees (best on training views); oracle (per-view best joined tree); gated kNN pick.
- **Gate (declared 2026-11-09 before any run):** on 25 meshes, cap_holdout views, pooled cost below SAH, CI upper end below 1, beats more than half the panel, beats bvh-index and the best fixed arm.
- **Recorded result:** FAIL 20/25 (full run 2026-11-09). Counted cost only, nothing timed. Five misses: lowpoly_100ca2e9 (1.0023 vs SAH), and lowpoly_08f98aac, thin_de99909c, interior_64566aa3, uneven_detail_scene (0.1 to 0.3 % behind the best fixed arm). The picker rejected 0 % of views on the gated mesh; its gain over the fixed arms is about zero.

## 2. Room against the best fixed arm

Room = 1 - (oracle cost / best fixed cost), in %. Sample: 25 meshes, 1440 views each (240 directions x 6 shells); the gate's cap is 216 of them.

| Baseline | Views | Median | Mean | Worst mesh | Best mesh |
|---|---|---|---|---|---|
| A. best fixed arm of each mesh (stored, cap rows, oracle over joined trees) | 216 | 1.6 % | 2.4 % | 0.0 % (uneven_detail_scene) | 10.0 % (interior_3791a3b9) |
| B. best fixed arm of each mesh (costs.npz, all views, joined trees plus plain) | 1440 | 1.7 % | 2.4 % | 0.4 % (thin_718f759b) | 7.7 % (interior_3791a3b9) |
| C. one setting for all meshes (plain bvh-index is the best single setting) | 1440 | 3.4 % | 5.0 % | 0.7 % (lowpoly_c789ae27) | 16.4 % (interior_8160094e) |

Notes:
- A and B use the in-hindsight best fixed arm, the strongest possible fixed choice, so they do not overstate room.
- A floors room at 0 where the joined-only oracle is worse than plain.
- C: no single joined plane beats plain bvh-index on average over meshes (equal weight per mesh).
- The SAH-constant arm has no per-cell output, so B and C leave it out.

## 3. Counted or timed

These are counted operations only. Idea 78 is a per-view choice of a build parameter (the root plane): the same kind of choice as the structure selection of idea 156. Idea 156 found that a 5.7 % counted gain became about 0.2 to 0.34 % in measured time. Scaling C's 3.4 % by that ratio gives about 0.1 to 0.2 % in time. The gated picker captured none of the room in this run.

## 4. Verdict

under 2 %: close (counted room 3.4 % median against one global setting, about 0.1 to 0.2 % expected in time; the counted room is not a timed gain).
