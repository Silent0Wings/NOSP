# Plan: a wide CPU BVH against the default SAH tree (idea 86)

**Plan Status:** DONE 2026-11-10: PASS 9/9.

**Source:** owner rounds 25 and 28. Backlog: `compressed-wide-bvh`. Folder, once built: `playground/86_wide_bvh_cpu/`.

## 1. Why

Every root-split result so far gains 1-5 % over plain bvh-index, and up to about 20 % over the default SAH on cluttered scenes. Others report wide, compressed BVHs at about 1.9-2.1 x on incoherent GPU traversal. Those are not our numbers. This idea asks the cheapest version of that question on this machine: does an 8-wide CPU BVH beat our default SAH tree, view-independently, in single-thread traversal time?

The vendored tinybvh (version 1.9.0) already builds and traverses BVH8_CPU with AVX2, so no new tree code is needed. Its traversal code is not ours, so tinybvh's own binary BVH, traced by its own code, is timed in the same rounds to tell layout from code quality.

## 2. Gate (declared before any code or run)

Chosen by the owner by multiple choice on 2026-11-10 (round 28).

for every mesh (bunny, dragon_res4, dragon_res3, high_depth_complexity, ellipsoid_cluster, suzane_lvl_1, curved_torus, elongated_diagonal, crytek_sponza), on the held-out unseen directions (cap_holdout): pooled median traversal time of tinybvh's BVH8_CPU / pooled median traversal time of the default SAH tree < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1, with every arm traced from its own tree object and two arms of one tree never timed back to back. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: every `mesh`, 9 units, `model_scored=False`. Row criteria: `ratio_vs_sah < 1`, `ci_upper_vs_sah < 1`.

## 3. Recipe (fixed before any run)

- **Views and rays:** idea 72's poses and cap split, 216 cap views per mesh (the bunny and the eight others), 64 x 64 rays per view from the engine's `GenerateRayGrid`, jitter 0, closest hit.
- **Arms:**
  - `sah` and `sah_b`: two copies of our default SAH tree, traced by our kernel, `TraverseCountedTree<false>`. The A/A control.
  - `plain`: plain bvh-index, our kernel. Reported.
  - `tb_bvh`: tinybvh's binary BVH, built with `BVH::Build` and traced by tinybvh's `Intersect`. Reported.
  - `tb_bvh8`: tinybvh's BVH8_CPU, built with `BVH8_CPU::Build` and traced by its `Intersect`. Gated.
- **Tree objects:** each arm has its own separately built object, because tinybvh's trees cannot be copied. The two SAH arms are deep copies of one build, as in idea 80.
- **Order:** idea 80's rule. Each round is a shuffle from one `std::mt19937` stream, order seed 20261117, redrawn until no two arms of one tree are adjacent, across rounds too. 20 warm-up and 50 timed rounds per view; the statistic is the median pass.
- **Correctness:** every arm's closest-hit distance must equal the default SAH tree's on every ray, within 1e-4 relative, a miss being a miss. Any difference stops the run with `StepFailed`.
- **Timing:** one thread, `std::chrono::steady_clock`, AC power checked at the start and end. Run through `playground\run_measured.bat`.
- **CI:** idea 56's whole-direction bootstrap, 10000 resamples, seed 20261109, level 0.95.

Quick mode: the bunny only, 5 timed rounds, never a verdict.

## 4. Reported, not gated

- BVH8_CPU / tinybvh's binary BVH: the layout gain with the code held fixed.
- tinybvh's binary BVH / default SAH: how much is code, not layout.
- BVH8_CPU / plain bvh-index, and against idea 83's 8-tree pick taken from idea 83's recorded table (a different session, so a number beside it, never a ratio in the same rounds).
- Build time and memory of every tree.

## 5. Code

A new folder that calls existing code and edits no other idea, the engine or `playground/_shared`.

- `cpp/`: a standalone CMake project built into `build-variants/x86/`, tool `nosp_x86_wide_timer`. It includes tinybvh's header with its implementation define and AVX2 enabled, and copies idea 80's order rule, because C++ cannot be imported. It links `build/nosp_core.lib` like idea 80's tool.
- `scripts/run_flow.py`: a `Pipeline` reusing idea 80's views, idea 77's CSV readers, idea 80's A/A rules and idea 56's bootstrap, pinned by sha256.
- An independent read-only audit before the full run.

## 6. Limits

One laptop, one thread, AVX2 on a Ryzen 9 5900HS. The two kernels differ in code quality, which the `tb_bvh` arm measures but cannot remove. CPU only: the reported GPU gains of compressed wide BVHs are not tested here.

## 7. Execution log

2026-11-10, full run 2: PASS 9/9 (full run 2026-11-10, foreign load 0.3-0.9 %). Time of tinybvh's BVH8_CPU / our default SAH tree: 0.23 (crytek_sponza) to 0.40 (elongated_diagonal), every CI upper below 1, A/A 0.9988-1.0006 with half-widths at most 0.27 %. Reported: tinybvh's own binary BVH / default SAH is 0.53-0.72, so about half of the gain is tinybvh's faster code; BVH8_CPU / tinybvh's binary BVH is 0.40-0.75, the gain of the wide layout with the code held fixed, larger on bigger meshes. BVH8_CPU / plain bvh-index is 0.27-0.39. Differing rays: 1 on suzane_lvl_1 and 2 on crytek_sponza for BVH8_CPU, of 884736 per mesh, within round 33's rule; none for any other arm. For comparison only (other sessions' runs, not the same rounds): idea 75's root split reads 0.82-0.99 of the default SAH, so this view-independent wide tree is a much bigger jump.

2026-11-10, full run 1: ERROR on suzane_lvl_1 (the fifth mesh): one ray differed from the default SAH tree, a graze of the edge between triangles 2670 and 2671 that BVH8_CPU's non-watertight triangle test misses; diagnosed with an off-by-default dump (`NOSP_X86_MISMATCH_DUMP`). Owner round 33 replaced the strict rule: at most 1 in 10,000 rays per arm and mesh and one per view, every one reported in the summary. The run is repeated.

2026-11-10: written by a worker, compiled by the main session (the tinybvh interface was changed to plain float arrays, because tinybvh's <windows.h> clashes with raylib's names; one scope error fixed). An independent read-only audit found no S0 and one S1, fixed before any run: the `sah` arm was the builder's own allocation and `sah_b` one copy kept for the whole run, while idea 80 gives both fresh copies per view in a shuffled order; it now does the same. Also fixed: tinybvh build times now exclude the vertex copy and run single-threaded like ours; BVH8_CPU's bytes are its 64-byte blocks (interior nodes and 4-triangle leaves with the triangles embedded); the self-check traces all three cameras (3072 rays, 0 failures); an unused pin on idea 80's tool was removed. Not done: idea 83's recorded pick beside the result (plan section 4), left to the summary's notes. Self-check exit 0, 19 unit tests pass, static integrity OK. Not run.

2026-11-10: gate chosen by the owner by multiple choice and recorded in `.ignore/owner_decisions.md`, round 28.
