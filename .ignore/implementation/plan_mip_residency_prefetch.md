# Plan: texture mip residency predicted from the camera path (idea 113)

**Plan Status:** PLANNED 2026-11-13. Implementation only; the gate in section 2 is PROPOSED and must be confirmed by the owner before any run. Backlog: to be added by the main session as `mip-residency-prefetch`. Folder: `playground/113_mip_residency_prefetch/`.

**Source:** the owner's line of 2026-11-13: a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X. Here X is texture memory and streaming stalls (mipmapping), and the data are the camera views.

## 1. Why

A renderer keeps a texture's mip levels in video memory and streams the rest. A view that needs a mip which is not resident stalls on a synchronous upload. The usual technique, previous-frame feedback (as sampler feedback or virtual textures do), loads the next view's set from the view just drawn, so every change of view can cost a stall. A network that reads the camera path can say which texture mips the next view will need, and those can be uploaded before the view is drawn under the same byte budget.

## 2. Gate (PROPOSED; to be confirmed by the owner before any run)

Proposed by the main session on 2026-11-13 in the format of the reference gates. Not yet declared by the owner; the owner must confirm or change it before any run.

> for every size tier of idea 95 (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the synchronous mip upload stall per view (the time, timed by idea 113's tool, of the mip levels the view needs that are not resident after the residency plan made from the camera path with the learned scores at the same byte budget as the baseline) / the same pooled sum for the previous-frame feedback residency (the plan made from the previous view's needed mips) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image quality and missed texels are reported only.

## 3. Design (frozen interfaces for the workers)

**Shared basis (reused by path, never copied):** idea 96's 9 merged meshes (T100k, T250k, T500k), their poses, `cap_far_rows` and direction ids through idea 96's flow, loaded by path as idea 97 does; idea 93's `pooled_core` (P); idea 92's `write_rows` and idea 56's bootstrap draws (K); idea 73's CI constants (BAR); idea 87's `gpu_core` renderer check (G); idea 92's power check and timing recipe; idea 100's tree, built once per mesh over the texture patch centres by idea 100's `build_tree` (its signature is to be confirmed; the tree's node count is reported only); the RTX 3080 laptop on AC power.

**Synthetic content (`split_*` functions, fixed seeds, repo rule 9):**
- `split_textures(seed, count=64, box_min, box_max, size_range)`: patch centres inside the rig box (rig centre plus or minus the shell radius) and world sizes in `patch_size_range` times the radius. Each texture has base side 512 texels, 8 mip levels, RGBA8 (4 bytes per texel). Per mesh the seed is `texture_seed` plus the mesh index in the order.
- `split_camera_path(seed=20261313, views=2000, rig, radius)`: an orbit around the rig with a slow random walk in angle, used only to train the model.
- The byte budget is `budget_share` (0.30) of all mip bytes of all textures, the same for every arm.

**Need and visibility (pure, `mip_residency_prefetch_core.py`):** a texture is visible when its centre lies in front of the camera within 1.25 times the half field of view (a centre test, not a rasterisation). Its needed mip is `round(log2(pixel footprint / texel size))` clipped to 0 to 7, where the pixel footprint is `distance * 2 * tan(fovy / 2) / height` and the texel size is `patch size / 512`. One needed mip per visible texture per view.

**Model (numpy, pure):** input 8 floats of the pose of view v-1 (unit offset from the rig, log distance over the radius, the forward vector, a bias 1); output 512 sigmoid units (texture by mip); one hidden layer of 64 tanh units; BCE summed over outputs and averaged over samples; full-batch gradient descent, learning rate 0.05, 300 epochs; seeds 1337, 2024, 7. Trained on (pose v-1 of the training path, needs of view v). Not retrained on the held-out views.

**Arms (per held-out view v, in idea 96's `cap_far_rows` order):**
- `baseline`, the fair named baseline (previous-frame feedback): the score of view v is the need mask of view v-1; view 0 has an empty plan.
- `baseline_b`: the same plan timed again, for the A/A control.
- `learned_seedS`: the score of view v is the model's sigmoid output for the pose of view v-1.
- Residency plan (pure, `plan_residency`): greedy by score, descending; ties go to the coarser mip first, then the lower texture index; scores of zero or less are skipped; an entry is kept when it fits the byte budget.
- Missing uploads of view v: need(v) and not in the plan for v. These are the only uploads that are timed.

**Tool `nosp_x113_mip_residency_prefetch` (build-variants/x113, a standalone project):** per arm and per view, times the synchronous `glTexSubImage2D` calls of that view's missing uploads, followed by `glFinish`. Warm-up 5 rounds and 20 timed rounds; order seed 20261313; idea 80's round order (one `std::mt19937` stream, no arm timed twice in a row across rounds). Inputs: `--view-rows FILE`, `--textures N --mips M --base-side S`, `--arm NAME=UPLOADS.csv` (repeatable), `--out PREFIX`, `--width W --height H`, `--warmup W --repeats R --order-seed S`, `--self-check`. Uploads file: header `view,tex,mip,side`, then one row per upload; bytes are side times side times 4. Output `PREFIX_stall.csv`, columns `view,arm,uploads,bytes,stall_ns_median,stall_ns_min`, with `#` header lines (renderer, vendor, power, order seed, warm-up, repeats, sizes).

**Flow (`scripts/run_flow.py`) stages:** `source` (pins; idea 96's recorded inputs and direction ids), `tool` (pin, then `--self-check`), `data` (synthetic textures, need masks, training pairs from the camera path), `train` (3 seeds), `schedule` (residency plans per view and arm, the uploads CSVs, missed shares written), `stall` (the tool times each arm's uploads), `score` (per tier, idea 93's pooled_core: the pooled worst-seed median of learned over baseline with its joint CI; the pooled A/A of `baseline` against `baseline_b`), `summary` (GateSpec decides, one row per tier). Config `configs/mip_residency_prefetch.json` with empty pins and an empty `tool_sha256`. Pure tests only in `tests/`.

**Reported, never gated:** the missed share per arm (missing needs over all needs), the bytes prefetched per view (asynchronous, not timed), the model's first and last loss, the tree's node count (TODO(main session): not wired into the flow yet), and the pooled ratio of learned over baseline without the gate's worst-seed rule.

## 4. Work split

The implementation is one pass by the main session's workers, with no build, run, training, test or git step: `cpp/` (the tool, CMake, build script), `scripts/` (core and flow), `configs/`, `tests/`, `run_all.bat`, `README.md`, all under `playground/113_mip_residency_prefetch/`.

## 5. Limits

- The gate counts synchronous stalls only. In a real engine the prefetch uploads are asynchronous; their bytes are reported, not timed.
- The textures are synthetic: idea 96's meshes carry no texture data in this flow. The visibility test is a centre test, and each texture has one needed mip per view.
- The learned arm sees pose v-1 and the baseline sees need v-1: both use only past information, and neither extrapolates the camera.
- The upload timing is hot (one texture pool, no disk, no decode). It is a floor on a real stall, not a frame time.
- Image quality and missed texels are reported only.

## 6. Execution log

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
