# Plan: a small tree library for idea 75's root split (idea 83)

**Plan Status:** DONE 2026-11-10: PASS 4/4.

**Source:** the owner's goal of 2026-11-09 (`doc/NEXT_SESSION.md` section 1, work item 1). Backlog: `root-bvh-practical` and `run-per-frame-budget`. Folder, once built: `playground/83_root_bvh_tree_library/`.

## 1. Why

Idea 75 picks one of 153 joined trees per view. Ideas 80 and 81 showed the gain holds in time, but they assume all 153 trees are prebuilt (17-564 MB per mesh on idea 80's four meshes), while the cap views picked only 2-33 distinct trees. The question: does a small fixed set of trees, chosen on training views only, keep the gain at a fraction of the memory? And what do the pick and a tree swap cost per frame in C++?

This idea changes no verdict of another idea.

## 2. Gate (declared before any code or run)

Chosen by the owner by multiple choice on 2026-11-09: idea 80's bar, K = 8 gated, four meshes gated, the per-frame budget reported.

for every mesh (bunny, dragon_res4, dragon_res3, crytek_sponza), on the held-out unseen directions (cap_holdout): pooled median traversal time of the per-view pick from a library of 8 joined trees chosen on training views only / pooled median traversal time of the default SAH tree < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the same two conditions against plain bvh-index, with every arm traced from its own copy of its tree and two arms of one tree never timed back to back. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: every `mesh`, 4 units, `model_scored=False`. Row criteria: `ratio_vs_sah < 1`, `ci_upper_vs_sah < 1`, `ratio_vs_plain < 1`, `ci_upper_vs_plain < 1`, all for the K = 8 arm.

## 3. Recipe (fixed before any run)

**Library choice, per mesh, on training rows only.** Take the recorded 64-ray cost matrix (idea 75's `joined.npz`, or idea 78's `costs.npz`), with a rejected plane priced as plain bvh-index. Start from plain bvh-index alone, which is always kept as the fallback and is not counted in K. Repeat: add the plane that most lowers the pooled training cost of "best tree in the library, per view". Ties go to the lowest plane index. Stop at K planes, or earlier when no plane lowers the cost. Because the choice is greedy, the K = 4 library is inside the K = 8 library, which is inside the K = 16 library.

**Pick.** Idea 76's kNN lookup, tuned and fitted on training rows only, over a cost matrix with one column per library plane and a last column for plain bvh-index. The grid is the source idea's `knn_grid`. No cap row is read before the picks are fixed.

**Arms, on each cap view:** `sah`, `sah_b` (the A/A copy), `plain`, `pick` (the full 153-tree pick, recomputed and checked against the recorded ratio within 1e-9), `lib4`, `lib8`, `lib16`. Each distinct tree of a view is timed once, in the same rounds as the others: when two arms use the same tree on a view, both take that one time. So a pick that is plain bvh-index (a library fallback, or a rejected plane of the full pick) reads exactly 1 against plain on that view. Idea 80 timed a rejected pick as a second copy of plain; this idea does not, which removes idea 80's unexplained 0.8 % gap between two copies of one tree from the comparison.

**Timing.** Idea 80's method: every arm on a fresh tree copy, two arms of one tree never adjacent, 216 cap views per mesh, 64 rays per side, 20 warm-up and 50 timed rounds, idea 56's bootstrap (10000 resamples, seed 20261109, level 0.95), bucket 4, bins 16, Ct 1.0, Ci 1.2. Order seed 20261114. Counted parity of every arm against the recorded matrix.

**Meshes.** Gated: idea 80's four. Reported: idea 81's 26, timed after the gated four, cheapest first. A reported mesh whose A/A control fails is flagged in the summary and does not block the verdict.

Quick mode: the bunny only, 5 timed rounds, never a verdict.

## 4. Reported, not gated

- `lib4` and `lib16` against the default SAH and plain bvh-index, with CIs, on every mesh.
- Each library arm against the full pick timed in the same rounds, with a CI: how much of the gain the library keeps.
- Library memory in MB against the 153 trees, the distinct trees picked, and rejected picks.
- All four criteria for `lib8` on the 26 reported meshes, and medians by scene type.
- **Per-frame budget (`run-per-frame-budget`), on the four gated meshes, for the K = 8 library:** the C++ kNN pick in ns per view, with the number of cap views on which it agrees with the Python pick; the cost of a swap; and the rays per frame at which the pick plus a swap is paid back against the default SAH and against plain bvh-index. With the library resident, a swap is a pointer change, so its cost is the cold start of the new tree. It is measured per cap view as the time of a pass over the view's picked tree right after a pass over another library tree, minus the time of a pass right after the same tree (20 warm-up and 50 timed rounds, medians). The other tree is the most picked library tree on the cap that differs from the view's own.
- Counted cost of each library arm on the cap, and the training-cost curve of the greedy choice for K = 1 to 16.

## 5. Code

A new folder that calls existing code by path, pinned by sha256, and edits no other idea, the engine or `playground/_shared`.

- `scripts/library_core.py`: the greedy choice and the restricted pick, as pure functions with unit tests in `tests/`.
- `scripts/run_flow.py`: a `Pipeline` reusing idea 81's `sweep_core.py` where its stages fit, with its own stages for the library, the seven-arm timing and the scoring. The gate is decided in this folder through `ctx.decide_gate`.
- Traversal timing uses idea 80's built tool as it is, pinned by sha256: it accepts any arm names and any number of arms per view.
- `cpp/`: a standalone CMake project built into `build-variants/x83/`, `nosp_x83_frame`, for the per-frame budget only: the C++ pick and the swap measurement. It copies idea 80's tree builders, because C++ cannot be imported. Idea 80's source is never edited.
- An independent read-only audit before the full run.

## 6. Limits

Traversal only, single thread, one laptop. The library is chosen per mesh, so it does not transfer between meshes. The swap cost is a cache effect measured on one machine. The picks come from 64-ray costs. Four gated meshes is a small sample, and the 26 reported meshes are a selected set: those where counted cost predicted a gain.

## 7. Execution log

2026-11-10, full run 2 (`--from time`, 1796 s): PASS 4/4 under a clean control (full run 2026-11-10). Time of the 8-tree pick / default SAH: bunny 0.980, dragon_res4 0.977, dragon_res3 0.986, crytek_sponza 0.815; / plain bvh-index: 0.981, 0.988, 0.997, 0.967; every CI upper below 1; A/A ratio 1.0003-1.0011, half-width at most 0.21 %. Against the full 153-tree pick the 8-tree library reads 0.998-1.001 on these four, at 7-11 % of the memory (bunny 1.30 of 17.59 MB, sponza 63.47 of 571.43 MB, plain bvh-index counted in both). A first run the same day ended INCOMPLETE because other projects' jobs ran during it. The wrapper recorded foreign load of 0.9-3.5 % for the first 12 samples, and 7.4 % and 15.1 % for the last two, which is why `hardware_run.md` is marked LOAD_INVALID; the four gated meshes were timed in the first five minutes. Reported meshes with a failed control: uneven_detail_scene, interior_64566aa3, architecture_c0fb4f8d.

2026-11-10, full run 1: INCOMPLETE, recorded BLOCKED, so no result. It took 2121 s, under `playground\run_measured.bat`. The machine read quiet at the start, then other projects' builds and tests ran during it (up to 88.5 % foreign CPU load at one sample, `hardware_run.md`, marked LOAD_INVALID). The A/A control failed on the bunny (half-width 1.363 %, ratio 1.0104) and dragon_res4 (0.908 %, 1.0069), and on 6 reported meshes. An INCOMPLETE may be run again; it needs `run_all.bat --from time` on a machine with nothing else running.

2026-11-10: built. An independent read-only audit, before any run, found one blocker and no leakage, and all of its findings were fixed before any run:

- **Blocker:** on a view where every arm traces plain bvh-index, the arms file held only `sah`, `sah_b` and `plain`, and idea 80's tool has no order that keeps the two SAH copies apart from the second round on, so it would have stopped. Such a view now gets a second plain line whose time no arm reads.
- A failure on a reported mesh could have blocked the gated verdict. The gated meshes are now timed in their own stage, and a reported mesh that fails is flagged. Low disk or lost AC power still stops the run.
- Five files of other ideas that the flow loads were not pinned, including the two configs that hold the kNN grid. They are pinned now.
- The memory comparison counted plain bvh-index in the library but not in the 153-tree figure. Both count it now.
- The summary gained the counted cost of every arm, the full pick's views on plain, and the training curve for K = 1 to 16.

After the fixes: 30 unit tests pass, both tools' self-checks pass, the static integrity check is OK and 16 pins match. No flow has been run.

2026-11-09: gate chosen by the owner by multiple choice and recorded in `.ignore/owner_decisions.md`, round 22. Before any code, the recipe was made exact in three places: plain bvh-index is a column of the library matrix, a tree shared by two arms on a view is timed once, and the swap measurement is defined.
