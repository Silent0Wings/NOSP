# Plan: texture mip residency predicted from the camera path (idea 113)

**Plan Status:** REDESIGNED 2026-11-13 after the pre-run audit (owner round 51, items 5 and 6). Implementation only; the gate in section 2 is tagged [ambigious] [need revision] and must be read and confirmed by the owner before any run. Backlog: to be added by the main session as `mip-residency-prefetch`. Folder: `playground/113_mip_residency_prefetch/`.

**Source:** the owner's line of 2026-11-13: a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X. Here X is texture memory and streaming stalls (mipmapping), and the data are the camera views.

## 1. Why

A renderer keeps a texture's mip levels in video memory and streams the rest. A view that needs a mip which is not resident stalls on a synchronous upload. The usual technique, previous-frame feedback (as sampler feedback or virtual textures do), loads the next view's set from the view just drawn, so every change of view can cost a stall. A network that reads the camera path can say which texture mips the next view will need, and those can be uploaded before the view is drawn under the same byte budget.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])

> for every size tier of idea 95 (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8) visited as one ordered camera path per mesh (the greedy nearest-neighbour walk over the views' poses, from the lowest view row), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over the path's views from the third view on, excluding views where every arm uploads nothing, of the synchronous mip upload stall per view (the time, timed by idea 113's tool, of the mip levels the view needs that are not resident after the residency plan made from the two previous poses on the path with the learned scores at the same byte budget as the baseline) / the same pooled sum for the previous-frame feedback residency (the plan made from the previous view's needed mips, filled with the previous residency and then with the coarse mips, at the same byte budget) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; a learned arm that is degenerate on any mesh and seed (its output the same on every view, its plan keeping or dropping every entry, its plan equal to the baseline's on every view, or no needed mip missed on any view), or a byte budget that holds every mip any view needs, ends the run BLOCKED (degenerate); if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. The constant (keep the coarse mips) and distance-rule ablations, image quality and missed texels are reported only.

What changed from the proposed gate (2026-11-13, pre-run audit):

- The baseline fills the byte budget: the previous view's needed mips first, then the previous residency, then the coarse mips. Before, it left most of the budget empty.
- The held-out views are visited as one ordered camera path (the greedy nearest-neighbour walk over the cap views' poses). The learned arm and the distance rule see the two previous poses; the baseline sees the previous view's needs.
- The network must decide something: a learned arm that is degenerate on any mesh and seed, or a budget that holds every needed mip, ends the run BLOCKED before any ratio is read.
- A timed sample replays one view's uploads 64 times (inner repeats) before the glFinish, so a sample is long enough to time. Views where the baseline uploads nothing are not ratioed.
- The size tiers differ in content: the texture count is the triangle count times 0.001 (80 to 150 textures at T100k, 200 to 300 at T250k, 400 to 600 at T500k).
- The constant (keep the coarse mips) and distance-rule ablations are timed and reported, never gated.
- The common rules are kept: worst of 3 seeds, the 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), the pooled A/A control (half-width at most 0.5 %, ratio within 0.25 % of 1) or INCOMPLETE, and image quality and missed texels reported only.

## 3. Design (frozen interfaces for the workers)

**Shared basis (reused by path, never copied):** idea 96's 9 merged meshes (T100k, T250k, T500k), their poses, `cap_far_rows` and direction ids through idea 96's flow, loaded by path as idea 97 does; idea 93's `pooled_core` (P); idea 92's `write_rows` and idea 56's bootstrap draws (K); idea 73's CI constants (BAR); idea 87's `gpu_core` renderer check (G); idea 92's power check and timing recipe; the RTX 3080 laptop on AC power. The tree of idea 100 is not used.

**Poses (checked by the flow, not assumed):** idea 95's `poses.csv` has a leading `#` line, then `index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius`. The position is `p`, the target `t` is the mesh's rig centre, and the forward is the unit vector from `p` to `t`. The shell radius is the largest of idea 96's distances; on T100k_3 the far cap views' pose radii are exactly 7.94, 15.89 and 31.77, the recorded distances. The flow stops INCOMPLETE if a held-out view sits at none of the recorded distances.

**Synthetic content (`split_*` functions, fixed seeds, repo rule 9):**
- `textures_for(triangles, 0.001)`: texture count per mesh, tied to its triangle count, floored at 16 (the quick pair has one small mesh).
- `split_textures(seed, count, box_min, box_max, size_range)`: patch centres inside the rig box (rig centre plus or minus the shell radius) and world sizes in `patch_size_range` times the radius. Each texture has base side 512 texels, 8 mip levels, RGBA8 (4 bytes per texel). Per mesh the seed is `texture_seed` plus the mesh index in the order.
- `split_camera_path(seed=20261313, views=2000, rig, radius)`: an orbit around the rig with the held-out walk's statistics: angular step N(0.24, 0.06) rad per view (about 13.6 degrees), elevation amplitude 1.5 rad over both hemispheres, and the distance jumping between the three held-out shells (a quarter, a half, the full radius) with a switch on about one view in 25. Used only to train the model.
- The byte budget is `budget_share` (0.02) of all mip bytes of all textures of the mesh, the same for every arm. The budget guard checks that the scored views need more than the budget.

**Held-out path:** the cap far views of idea 96, ordered by `path_order` (start at the lowest view row, then the nearest unvisited pose each step). The first two views are cold (no two past poses for the learned arm) and are not scored; every arm plans them empty.

**Need and visibility (pure, `mip_residency_prefetch_core.py`):** a texture is visible when its centre lies in front of the camera within 1.25 times the half field of view (a centre test, not a rasterisation; square images). Its needed mip is `round(log2(pixel footprint / texel size))` clipped to 0 to 7, where the pixel footprint is `distance * 2 * tan(fovy / 2) / height` and the texel size is `patch size / 512`. One needed mip per visible texture per view.

**Model (numpy, pure):** input 16 floats: the pose features of view v-1 (unit offset from the rig, log distance over the radius, the forward vector, a bias 1) and their change from view v-2 (the same 8 numbers, differenced); output `textures * 8` sigmoid units (texture by mip); one hidden layer of 64 tanh units; BCE summed over outputs and averaged over samples; full-batch gradient descent, learning rate 0.05, 300 epochs; seeds 1337, 2024, 7. Trained on (inputs of view v from the training path, needs of view v), v from 2 on. Not retrained on the held-out views.

**Arms (per scored view v, in path order):**
- `baseline`, the fair named baseline (previous-frame feedback that fills the budget): score = 3 * need(v-1) + 2 * resident(v-1) + the coarse weight (`(m+1)/8`, so every entry is positive and the budget is always filled). Sequential: each view's plan feeds the next.
- `baseline_b`: the same plan timed again, for the A/A control.
- `learned_seedS`: score = the model's sigmoid output for the inputs of view v.
- `static_coarse` (ablation, a constant): score = the coarse weight, the same plan on every view. Reported, never gated.
- `distance_rule` (ablation, no network): the mip predicted for each texture from the constant-velocity extrapolated pose of view v (from v-1 and v-2) scores 2, then the coarse weight. Reported, never gated.
- Residency plan (pure, `plan_residency`): greedy by score, descending; ties go to the coarser mip first, then the lower texture index; scores of zero or less are skipped; an entry is kept when it fits the byte budget.
- Missing uploads of view v: need(v) and not in the plan for v. These are the only uploads that are timed.

**Network-must-decide guard (schedule stage, before any timing):** the run ends `Incomplete("BLOCKED: degenerate ...")` when, on any mesh and seed, the learned output is the same on every scored view, the learned plan is the same on every view, the learned plan keeps every entry or drops every entry on every view, the learned plan equals the baseline's plan on every view, or no needed mip is missed on any view. It also ends BLOCKED when the budget holds every mip the scored views need (no arm has a choice). The ablations are reported; they are never a reason for a verdict.

**Tool `nosp_x113_mip_residency_prefetch` (build-variants/x113, a standalone project):** per arm and per scored view, one timed sample replays the view's missing uploads `--inner` times (at least 64) with `glTexSubImage2D`, then one `glFinish`; the sample is the steady_clock time. Warm-up 5 rounds and 20 timed rounds; order seed 20261313; idea 80's round order (one `std::mt19937` stream, no arm timed twice in a row across rounds). Inputs: `--view-rows FILE`, `--textures N --mips M --base-side S` (N per mesh), `--arm NAME=UPLOADS.csv` (repeatable; seven arms), `--out PREFIX`, `--width W --height H`, `--warmup W --repeats R --inner 64 --order-seed S`, `--self-check`. Uploads file: header `view,tex,mip,side`, then one row per upload; bytes are side times side times 4. Output `PREFIX_stall.csv`, columns `view,arm,uploads,bytes,stall_ns_median,stall_ns_min`, with `#` header lines (renderer, vendor, power, order seed, warm-up, repeats, inner, sizes). Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without `--allow-battery`.

**Flow (`scripts/run_flow.py`) stages:** `source` (pins; idea 96's recorded inputs and direction ids; an empty pin is INCOMPLETE, a changed file is ERROR), `tool` (pin, then `--self-check`), `data` (synthetic textures, the ordered path, need masks, training pairs from the camera path), `train` (3 seeds), `schedule` (the arms' plans per scored view, the uploads CSVs, the missed shares, the guards, the timing estimate), `stall` (the tool times each arm's uploads per scored view), `score` (per tier, idea 93's pooled_core: the pooled worst-seed median of learned over baseline with its joint CI; the pooled A/A of `baseline` against `baseline_b`; the ablations reported), `summary` (GateSpec decides, one row per tier). Config `configs/mip_residency_prefetch.json`, with empty pins and an empty `tool_sha256`.

**Cost and memory (estimate, to be checked by the schedule stage before timing):** 108 cap views per mesh, 7 timed arms, 25 rounds (5 warm-up, 20 timed), 64 inner replays per sample. The schedule stage adds up the uploaded bytes of every arm and multiplies by 64 and by 25 rounds, at an assumed 2 GB/s upload rate; it ends BLOCKED above 5.5 hours. The texture pool is textures times 1.37 MB: about 0.1 GB at T100k, 0.4 GB at T250k and 0.8 GB at T500k, under the 6 GB limit (checked per mesh). Not measured; the expected run is well under the 6 hours if the misses are on the order of a megabyte per view.

**Reported, never gated:** the missed share per arm (missing needs over all needs on the scored views), the bytes prefetched per view (asynchronous, not timed), the constant and distance-rule ablations, the model's first and last loss, and the pooled ratio of learned over baseline without the gate's worst-seed rule.

## 4. Work split

The implementation is one pass by the main session's workers, with no build, run, training, test or git step: `cpp/` (the tool, CMake, build script), `scripts/` (core and flow), `configs/`, `tests/`, `run_all.bat`, `README.md`, all under `playground/113_mip_residency_prefetch/`.

## 5. Limits

- The gate counts synchronous stalls only. In a real engine the prefetch uploads are asynchronous; their bytes are reported, not timed.
- The textures are synthetic: idea 96's meshes carry no texture data in this flow. The visibility test is a centre test, and each texture has one needed mip per view.
- The learned arm and the distance rule see the two previous poses; the baseline sees the previous view's needs. No arm sees the current view's pose.
- The held-out order is a greedy nearest-neighbour walk over the cap views, not a recorded trajectory. Consecutive views can still jump.
- The upload timing is hot (one texture pool, no disk, no decode). It is a floor on a real stall, not a frame time.
- The constant and distance-rule ablations are reported, not gated. A PASS of the gate does not by itself say that the learned arm beats the constant ablation; the summary shows that number.
- Image quality and missed texels are reported only.

## 6. Execution log

2026-11-13: re-audit fixes (worker, owner-coordinator message after the fixes). Gate text changed: the view rule is now "excluding views where every arm uploads nothing" (the baseline-only mask is dropped; it understated the learned cost on views where only the learned arm uploads). Also: the training path uses the held-out walk's statistics (S1-2); the texture count is floored at 16 so the quick pair has content (S2-3); the summary marks a PASS as unearned when the constant or the distance-rule ablation is at least as fast as the learned arm, and prints the constant's missed share (S3-6). The gate sentence in section 2 is the new one, tagged [ambigious] [need revision] for the owner.

2026-11-13: planned; implementation only (no build, no run, no training). The gate in section 2 is proposed and waits for the owner.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Idea 113 is written. Nothing was built, run, tested, or committed.
>
> **Files**
> - `.ignore/implementation/plan_mip_residency_prefetch.md`
> - `playground/113_mip_residency_prefetch/`: `cpp/src/nosp_x113_mip_residency_prefetch.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat`, `scripts/mip_residency_prefetch_core.py`, `scripts/run_flow.py`, `configs/mip_residency_prefetch.json`, `tests/test_mip_residency_prefetch.py`, `run_all.bat`, `README.md`
>
> **Gate (PROPOSED):** learned mip-upload stall over a fair baseline, previous-frame feedback residency at the same byte budget, pooled median below 1 with the joint CI upper below 1 per size tier, with the A/A control checked. The plan text and the core string match byte for byte.
>
> **TODOs for the main session**
> - Confirm idea 95's `poses.csv` column names (`px,py,pz`, `fx,fy,fz`) and that poses are indexed by view row.
> - Confirm the shell radius is the largest of idea 96's distances.
> - Confirm idea 100's `build_tree` signature and wire the tree in (not in the flow yet).
> - Confirm `PowerStatusWin.cpp` needs no `nosp_core` symbol.
> - Owner confirms the gate; fill `tool_sha256` and the source pins after build and run setup.

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Audit: idea 113 mip residency prefetch (read-only)**
>
> **S0 — verdict would be unearned**
>
> 1. `scripts/run_flow.py:244,251-260` + `core.py:132-149`. The baseline scores only need(v-1) (at most 64 entries, mostly tiny coarse mips at shells 2/4/8), so it leaves most of the 0.30 budget (~6.7 MB) empty. The learned arm scores all 512 entries > 0 and fills the budget. At far shells every mip >= 2 of all 64 textures is ~5.6 MB, under budget, so the learned plan can hold every mip any held-out view needs: zero misses, "stall" = a bare glFinish. A static "keep all coarse mips" arm with no model does the same. Fix: make the baseline fill the budget (need(v-1) first, then previous residency / coarser mips), add a non-learned `static_coarse` control arm, and require learned < static too.
> 2. `run_flow.py:202-203,252`. `cap_far_rows` are sorted panel row indices (gpu_core.far_rows), not a camera path; view v-1 is an unrelated direction. Neither "previous frame" has meaning on these views, and the model trained on a smooth orbit (`split_camera_path`) is evaluated on jumps. Fix: evaluate on an ordered path through held-out poses (e.g. sort by azimuth within shell) or on a held-out synthetic path; state it in the gate.
> 3. No degenerate guard. If baseline uploads 0 (ratio NaN/inf) or the learned plan is identical on every view / misses nothing, the run still reaches a verdict. Fix: in `schedule_stage` raise Incomplete when any arm's `uploads == 0`, when learned plans are identical across views, or when learned missed_share == 0 for every view.
>
> **S1 — must fix before any run**
>
> 4. `run_flow.py:126-137` read_poses crashes. poses.csv (bucket_core POSE_COLUMNS) has `index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,...` with a leading `#` comment line; there are no `fx,fy,fz`, and DictReader takes the comment as the header, so even `px` is missing. Fix: filter `#` lines (as bar_core.key_poses does), read tx..tz, `fwd = normalize(t - p)`. This resolves the worker's TODO.
> 5. Timing validity, `cpp/src/...cpp:438-450`. One sample = one view's uploads (often 0 to a handful of 1-64 KB mips) + glFinish, ~10-100 us, dominated by API overhead. Violates the N >= 64 work-per-sample rule; the 0.5 % A/A half-width will almost surely fail and BLOCK. Fix: repeat each view's upload list N (>= 64) times inside one timed sample, or time the whole arm's view list as one block and report per-view sums.
> 6. Same file: the tool decides nothing, but `stall_ns` for empty views still counts glFinish latency equally in both arms, diluting the ratio toward 1. Fix: subtract an empty-pass reference or exclude zero-upload views from the pooled sums (report count).
>
> **S2**
>
> 7. Size tiers are meaningless here: the mesh is never touched (only rig, radius, fovy); three gate rows per tier measure the same synthetic textures. Fix: gate on one pooled unit over the 9 rigs, or tie texture count/size to triangle count.
> 8. `run_flow.py:195` radius = max(distances) is unconfirmed; `core.py:117` uses 0.625*fovy as half-FOV cone with no aspect; fine for 1024x1024 only — assert width == height.
> 9. Config comment says an empty source pin ends INCOMPLETE; `_pin_problems` raises StepFailed (ERROR) (`run_flow.py:85-95,156`). Align one way.
>
> **S3**
>
> 10. `CMakeLists.txt:8` TODO: PowerStatusWin.cpp includes only windows.h and PowerStatus.hpp; no nosp_core symbol. Delete the TODO.
> 11. Plan 3 says the tree node count is reported; nothing builds it. Remove from the plan or wire it.
> 12. `tests:160` asserts a stale substring of STAGES; harmless but brittle.
>
> Checks passed: gate string matches plan section 2; GateSpec consistent (to_dict/spec_consistency_errors exist); pooled_core, write_rows, split_bootstrap_draws, renderer_problem, header keys (renderer, power_start/end, allow_battery, order_seed, warmup, repeats) all match; tool CSV header/uploads format matches the flow; no held-out leakage; GPU memory ~90 MB; run time minutes (training 1999x8->64->512, 300 epochs; timing seconds per mesh); quick mode uses quick_seeds; no compile blockers found.
>
> NEEDS REDESIGN: the baseline does not use the budget, the held-out order is not a camera path, and one-view samples are too short to time; the learned arm would pass by filling the budget with coarse mips, not by prediction.

2026-11-13: fixes after the pre-run audit (worker). Redesign per owner round 51 item 5, applied as the audit asked:

- S0 1: the baseline now fills the budget (need of the previous view, then the previous residency, then the coarse mips); a constant arm `static_coarse` is added and timed, reported only (the owner asked for the constant ablation as a report; the audit's "learned < static" as a gate criterion was not adopted, and the summary shows the number).
- S0 2: the held-out views are one ordered path (greedy nearest-neighbour over the poses); the learned arm and the distance rule use the two previous poses (the model's inputs are now 16 numbers); the first two views are cold and not scored.
- S0 3: the network-must-decide guard in the schedule stage: learned output the same on every view, plan the same on every view, keeps or drops everything, equal to the baseline plan, or no needed mip missed, each ends `BLOCKED: degenerate`; a budget that holds every needed mip also ends BLOCKED.
- S1 4: `read_poses` skips the `#` line, reads the `index` column, reads `tx..tz` and normalises `t - p`; data_stage checks that the held-out views sit at the recorded shell distances.
- S1 5: one timed sample replays the view's uploads 64 times (`--inner`, at least 64, checked in the tool and the flow) before the glFinish.
- S1 6: views where the baseline uploads nothing are excluded from the pooled sums (counted in the summary).
- S2 7: the texture count is the triangle count times 0.001, so the tiers differ in content.
- S2 8: the shell radius is confirmed (the pose radii equal the recorded distances on T100k_3); square images are required (checked).
- S2 9: an empty pin is INCOMPLETE (not set up), a changed file is ERROR; the config comment says the same.
- S3 10: the CMake TODO is resolved (no nosp_core symbol) and the comment says so.
- S3 11: the tree is removed from the plan and the flow (not used).
- S3 12: the test checks the stage list and the arm names, not a stale substring.

Gate changed: the sentence in section 2 is new and is written into the plan and the core's GATE string before any run; tagged [ambigious] [need revision] for the owner.

Open for the main session: the owner confirms the gate; the tool's pin and the source pins are filled after the build and the run setup; the first run's stall estimate comes from the schedule stage.

2026-11-15 (main session): built into build-variants/x113, pinned, 40 tests; fixes inside the idea: the train stage creates its folder; the source stage read idea 95's state instead of idea 96's (full run 1 INCOMPLETE). Quick run INCOMPLETE (the quick pair needs 0.9 % of mip bytes, under the 2 % budget). BLOCKED 2026-11-15 (full re-run after a fix inside the idea, the one re-run of its INCOMPLETE; no timing ran): the degenerate-budget guard stopped the run at the schedule stage: on T100k_3 (and four other meshes) the union of the mips the scored views need fits the byte budget (2 % of all mip bytes), so no arm has a choice; the needed share per mesh is 1.24-3.71 % (5 of 9 meshes at or under 2 %). Owner option: a smaller budget (e.g. 1 %), confirmed on fresh seeds.
