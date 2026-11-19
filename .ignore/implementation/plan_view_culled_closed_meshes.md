# Plan: view-culled imposter buckets on closed meshes (idea 89)

**Plan Status:** DONE 2026-11-11: FAIL 24/35.

**Source:** owner rounds 32, 34 and 35. Backlog: `view-culled-closed-meshes`, and `x79-far-shell-ray-grid`, which closes on this idea's measure run. Folder: `playground/89_view_culled_closed_meshes/`.

## 1. Why

Idea 79 builds view culling into the partition: for each ball of camera positions it leaves out the triangles the ball cannot see, so a ray never meets their boxes. A network predicts which groups of triangles each ball may leave out, on top of exact back-face culling. Its full run ended INCOMPLETE at `prepare`, because only 3 of idea 72's 9 meshes have at least half their triangles in closed components, against a floor of 5. That is a fact about those meshes. This idea runs idea 79's recipe, unchanged, on a larger pool of meshes already on disk, so the network arm finally meets the back-face arm.

This idea changes no verdict of another idea. Idea 79 stays INCOMPLETE.

## 2. Gate (declared before any code or run)

Chosen by the owner by multiple choice on 2026-11-10 (round 35): idea 79's gate without the panel criterion, on the meshes already on disk.

for every gated mesh among idea 72's 9 meshes and the 72 Objaverse meshes of ideas 78 and 85, at least 5 gated meshes, taking the worst of 3 seeds: on the held-out unseen directions (cap_holdout) at distance shells 2, 4 and 8: pooled cost of the network arm (the exact back-face triangles plus the groups the network calls hidden) / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, pooled cost below bvh-index, below the better of the two fixed-plane arms (the best constant over SAH trees and the best static root over bvh-index, each chosen on training views only) and below the exact back-face arm, and on every one of those views at most 10 % of the rays that hit the full mesh, on a 64 x 64 grid aimed at the mesh's bounding disc, land on a removed triangle. A mesh is gated when at least 50 % of its triangles are in closed components, read before any label run; a gated mesh whose exact back-face arm has holes above the larger of 0.1 % and one ray on a view is treated as open; every other mesh is reported beside the gate, and fewer than 5 gated meshes ends the run INCOMPLETE.

GateSpec: every `mesh`, minimum 5 units, `model_scored=True`. Row criteria, each the worst of 3 seeds: `ratio_vs_sah < 1`, `ci_upper < 1`, `ratio_vs_bvh_index < 1`, `ratio_vs_best_fixed < 1`, `ratio_vs_backface < 1`, `worst_view_hole_share <= 0.10`.

The pre-check of idea 79 stays: on training views only, the measured-label oracle must cost less than plain bvh-index on every gated mesh, or the flow ends FAIL "NOTHING TO LEARN" before any training.

## 3. Recipe (fixed before any run)

- **Everything of idea 79's recipe** (its plan sections 3 to 6 and 12, `configs/buckets.json`): 32 bucket directions x shells 2, 4, 8, groups of at most 64 triangles, margin 0.01, 64 label poses per ball, budget 0.1, the residual MLP and its training settings, seeds 1337, 2024 and 7, the conformal threshold, the stress poses and paths, the hole grid and its tolerance, and its built tool `nosp_x79_buckets`, pinned by sha256. Idea 79's stage code is called by path and never edited.
- **Meshes:** idea 72's 9 meshes (idea 72's datasets and poses, idea 75's cost matrices) and the 72 Objaverse meshes measured by ideas 78 (24) and 85 (48), each with that idea's recorded dataset, poses and cost matrix from idea 75's tool. All share idea 72's recipe: 240 directions x 6 shells, seed 1337, 64 x 64 rays, the cap_holdout split. Idea 78's `uneven_detail_scene` is not in the pool. Every mesh file is checked by sha256.
- **Sources stage:** before `prepare`, each mesh's cost matrix (the 153 joined planes and plain bvh-index) is copied into this idea's own output, `sources/<mesh>/joined.npz`, after a sha256 check against a pin list in `configs/closed.json`; its dataset and poses are checked the same way and read where they are. A missing or changed file ends the flow INCOMPLETE or StepFailed.
- **The panel:** an Objaverse mesh has no measured panel. Where idea 79 reads the panel, this idea uses a two-member stand-in, the per-view counted cost of plain bvh-index from idea 75's tool and the default SAH cost from the dataset, for the parity checks and for the rank figures, which are reported only. Idea 72's meshes keep their real panel, reported only.
- **Order:** meshes cheapest first, as in idea 79. Idea 79's skip rule on projected label time stays, and a skipped gated mesh still ends the run INCOMPLETE.

Quick mode: idea 79's quick setting (curved_torus, 16 directions, one seed, 50 training steps), plus one Objaverse mesh, the one with the fewest triangles, to prove the adapter's path. Never a verdict. The full run's `prepare` reads every closed share before any label run, so a pool with fewer than 5 gated meshes ends there.

## 4. Reported, not gated

As idea 79: the closed share of every mesh, the beside-gate meshes with their back-face and view-exact costs, the lookup and margin arms, the measured arm, the interleaved split, arm bytes, stress and path rows, and the panel rank (idea 72's meshes only). Also, for `x79-far-shell-ray-grid`: per far shell, the mean and lowest hit rays per view of the hole grid on every gated mesh, and the margin arm against the network arm.

## 5. Code

A new folder that calls existing code by path, pinned by sha256, and edits no other idea, the engine or `playground/_shared`. No new C++.

- `scripts/closed_source.py`: the mesh pool and a mesh-source adapter with idea 73 `bar_core`'s interface (`load_mesh`, `PANEL_DIR / mesh / "poses.csv"`, `panel_on`, `bar_row`, `interleaved_rows`, `VIEWS`, `UNIT_SHELL`, `DIRECTIONS`, `MESHES`) that routes idea 72's meshes to `bar_core` and the Objaverse meshes to idea 78's `load_wider_mesh` with their own datasets.
- `scripts/run_flow.py`: loads idea 79's flow by path, points its module-level mesh source, config, gate and GateSpec at this idea's, and assembles a `Pipeline` of a `sources` stage, idea 79's nine stages and a `shells` report.
- Pure rules with unit tests in `tests/`.
- An independent read-only audit before the full run.

## 6. Limits

As idea 79: counted cost only, nothing timed, one machine. The Objaverse meshes' categories come from tags; their closed share decides which are gated, so the gated set is chosen by topology, not by any result. Rebinding idea 79's module-level names is a way to reuse its stages without editing them; a change to idea 79's flow changes this idea, which the pins catch.

## 7. Execution log

2026-11-11, full run: FAIL 24/35 (90 minutes, counted cost only; `run_measured.bat` marked the run INVALID for foreign load, which records timing conditions and does not affect counted cost). Of 81 meshes, 39 have at least half their triangles in closed components; 4 of them (clutter_cbc1a574, organic_296e93b2, organic_5b4bf076, organic_8a417059) were demoted for back-face holes above the tolerance, so 35 are gated and 46 reported beside the gate. The pre-check passed on every gated mesh. Worst of 3 seeds, medians over the 35: network arm / default SAH 0.961 (0.646 to 1.017), / bvh-index 0.965, / best fixed 0.978, / exact back-face 0.983 (0.905 to 1.055), worst-view hole share 0.040. The 11 failures: best fixed arm cheaper on 5 (architecture_845816d6, architecture_e5b1cdbc, interior_660b7c00, interior_8160094e, interior_f910a53a); hole share above 10 % on 4 (high_depth_complexity 0.141, architecture_31ef4e67 0.125, lowpoly_9668b200 0.115, lowpoly_da4100e5 0.103); not below the back-face arm on 4 (interior_660b7c00, interior_8160094e, and a tie at 1.0000 on lowpoly_c789ae27 and organic_6fb9ded6); above bvh-index on 2; above the default SAH on 1 (interior_f910a53a 1.017). Reading: removing what a ball of cameras cannot see beats the default SAH on 34 of 35 closed meshes in counted cost, but the network's groups beyond exact back-face culling earn 1.7 % at the median and lose on large interiors, where a fixed plane does as well or better.

`x79-far-shell-ray-grid`, closed: on the 64 x 64 grid aimed at the bounding disc, the median gated mesh has about 1000 hit rays per view at each of shells 2, 4 and 8 (the lowest mean 111); the worst single view has 58 hit rays, so one ray is at most 1.7 % of a view, well inside the 10 % hole limit. The hit count does not fall with distance. Margin arm (back-face plus the geometric margin rule, no network) against the worst net seed, pooled over the cap far views: median 1.004 (0.942 to 1.068); the margin arm is no costlier on 9 of 35 meshes and within 0.5 % on 15. The margin arm comes close but does not tie: the network is worth about 0.4 % at the median. Per shell, margin / net is 1.008 at shell 2, 1.004 at 4 and 1.001 at 8.

2026-11-10, quick run: every stage ran on curved_torus and the smallest Objaverse mesh (379 triangles, treated as gated in quick mode); never a verdict.

2026-11-10: written by a worker, then an independent read-only audit found no S0 and one S1, fixed before any run: a resumed run could skip the pin check onto changed idea 79 code; the pinned digests are now part of the run's fingerprint. Also: the dataset cache is capped at 4 meshes, the shells report names the radius scales, and the README records the audit's reporting notes. Owner round 36 kept idea 79's pre-check as declared. 15 unit tests pass, static integrity OK.

2026-11-10: gate chosen by the owner by multiple choice, recorded as round 35.
