# Plan: GPU draw time of view-culled kept meshes, batched per timer query (idea 92)

**Plan Status:** BLOCKED 2026-11-11: INCOMPLETE three times; the A/A control keeps failing on the smallest lowpoly meshes (a steady 0.3 % between two uploads).

**Source:** owner rounds 37, 38 and 41. Backlog: `gpu-draw-batched`. Folder: `playground/92_gpu_draw_batched/`.

## 1. Why

Idea 87 asked whether idea 89's network kept meshes draw faster on the GPU than the exact back-face kept meshes, and ended BLOCKED. One draw per `GL_TIME_ELAPSED` query lasts 2 to 25 microseconds, so the A/A control failed on 33 of 35 meshes, with half-widths up to 5.6 %. This idea times N repeated draws per query.

## 2. Gate (declared before any code or run)

Declared by the owner in the goal of 2026-11-11 (round 41), with round 40's share (31 of 35 meshes).

for at least 31 of idea 89's 35 gated meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking the worst of 3 seeds: pooled median GPU time on the RTX 3080 of N repeated draws per timer query of the kept mesh of idea 89's network arm / pooled median GPU time of N repeated draws per timer query of the kept mesh of its exact back-face arm < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1, with two draws of one mesh never timed back to back. N is fixed before the run so that the smallest mesh's full-mesh query lasts at least 1 ms. An A/A control of two separate uploads of the full mesh must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every gated mesh; if it does not, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: `at_least` 31 `mesh`, 35 units expected, `model_scored=True`. Row criteria, the worst of 3 seeds: `ratio_vs_backface < 1`, `ci_upper_vs_backface < 1`.

## 3. Recipe (fixed before any run)

Idea 87's recipe and inputs (idea 89's full run, round 37), with these changes:
- **N = 512 draws per timer query.** Idea 87's recorded full run puts the smallest meshes' full-mesh draw at 2048 ns (an A/A figure, not the gated ratio), and 512 x 2048 ns is 1.05 ms. N is fixed here, before any run of this idea.
- **5 warm-up and 20 timed rounds** (idea 87: 20 and 50). One round over the 35 meshes costs about 108 s at N = 512 (idea 87's medians x 512 x 6 arms), so 25 rounds take about 45 minutes. The order rule is unchanged; order seed 20261122.
- **The query brackets the N draws of one arm.** The result is read after `glFinish`, outside the timed region. The statistic per view and arm is the median over rounds of the query time divided by N.
- **No `--no-discrete` pass.** Idea 87 showed that the one build keeps the discrete-GPU exports, so it cannot measure the iGPU.

Quick mode: idea 89's cheapest gated mesh, one seed, 3 timed rounds, never a verdict.

## 4. Reported, not gated

Network and back-face arms against the full mesh, kept triangles, upload time, views served by the full mesh.

## 5. Interfaces (frozen for the workers)

Tool `nosp_x92_gpu_batched`, built into `build-variants/x92/` by `cpp/build_tool.bat`. It is idea 87's tool (`playground/87_gpu_draw_culled_buckets/cpp/`), copied, with only these changes:
- a required `--draws N` option: N draws of the arm's mesh inside one `GL_TIME_ELAPSED` query;
- the header line `draws=N`;
- `median_ns` and `min_ns` per draw (query time / N).

Its arguments and outputs are otherwise idea 87's (section 5 of `plan_gpu_draw_culled_buckets.md`). It compiles idea 79's sources by path, pinned.

## 6. Limits

As idea 87: one GPU model, the default material, a fixed resolution and a trivial shader. Repeating one mesh's draw keeps its buffers hot, which a frame would not.

## 7. Execution log

2026-11-11, full run 3 (owner round 42, Performance plan restored, watcher limit 1.5 cores so the IDE's steady core is the baseline): the watcher reported QUIET for the first time, power PASS. INCOMPLETE, recorded BLOCKED. The A/A control failed on 3 of 35 meshes, all tiny lowpoly meshes (lowpoly_9750bf60 half-width 0.528 %, ratio 1.0033; lowpoly_c789ae27; lowpoly_da4100e5). lowpoly_9750bf60 failed in all three runs by about the same amount, so on the smallest meshes (a 512-draw query lasts about 1 ms) the two full-mesh uploads differ steadily by about 0.3 %: a property of this setup, which another run here will not change. Reported, not a verdict: net / back-face median 0.984, below 1 on 33 of 35, CI upper below 1 on 26. A leftover watcher of a stopped chain sampled process lists during this run (no second timed run); it was stopped. Run 2's output is kept as `full_run2`.

2026-11-11, full run 2 (the one re-run, after the fresh-uploads fix): INCOMPLETE, recorded BLOCKED. Fix: every mesh a view draws is uploaded again before the view, untimed, in an order shuffled from its own stream (audited: no S0, no S1). The watcher again reached its limit 4 times, so the run went ahead under load; the owner switched the laptop's thermal mode to manual near the end (31 of 35 meshes drawn). The A/A control failed on 1 of 35 meshes (run 1: 9): lowpoly_9750bf60 (576 triangles, timed early), half-width 0.513 % against 0.5 % and ratio 1.0032. No gate is read. Reported, not a verdict: network kept mesh / exact back-face kept mesh, GPU time, worst of 3 seeds, median 0.986 (0.154 to 1.0005), below 1 on 32 of 35 meshes, CI upper below 1 on 25 (the gate needs 31 on both). Run 1's output is kept in `_output/92_gpu_draw_batched/full_run1/`. Left open from the fix's audit (S3, comments only): three stale comments in the tool's source say a mesh is uploaded once; they are not changed now, because a rebuild would no longer match the recorded run's pin.

2026-11-11, full run: INCOMPLETE, recorded BLOCKED. The quiet watcher reached its limit 4 times (Antigravity IDE), so the run went ahead under load; the draws took about 25 minutes. Batching worked as intended: the A/A control of two full-mesh uploads failed on 9 of 35 meshes (idea 87: 33 of 35), by small margins (ratios about 0.3 % from 1, e.g. lowpoly_9750bf60 1.0028, lowpoly_da4100e5 0.9970). No mesh was submission-bound: GPU time per draw was 13.7 to 16.7 x the CPU's submission time, so the figures measure the GPU. No gate is read. Reported, not a verdict: the network kept mesh against the exact back-face kept mesh, GPU time, worst of 3 seeds, median 0.985 (0.154 on the best mesh to 1.004), below 1 on 32 of 35 meshes, CI upper below 1 on 26; back-face kept mesh against the full mesh, median 0.984 (0.798 to 1.001). [ambigious] [need revision] Not re-run within the six-hour session: the likely fix is fresh uploads per view in a shuffled order (fresh tree copies removed most of idea 90's A/A bias), which needs a tool change, an audit and a quiet machine; it is left as the next step.

2026-11-11, quick run: every stage ran on the RTX 3080 (smallest mesh: 2369 ns GPU against 178 ns CPU per draw), never a verdict. Before it: an independent read-only audit found no S0 and one S1, fixed: for small meshes the query could have timed CPU submission instead of GPU drawing, so the tool now also writes the CPU time per draw and the summary flags a submission-bound mesh (reported only). The unit name was fixed to the gate's word ('meshes'). Tool rebuilt and re-pinned, self-check ok, 14 unit tests pass.

2026-11-11: gate declared by the owner (round 41). N, the rounds and the order seed are fixed above, before any code.
