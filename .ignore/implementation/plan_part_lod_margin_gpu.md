# Plan: idea 154, part level of detail with margin labels and the network on the GPU

Folder: `playground/154_part_lod_margin_gpu/`. Tool output: `build-variants/x154/`. Written 2026-11-18.
Status: BUILT, NOT RUN. The gate below is PROPOSED, not declared: the owner confirms it before a full run.

## 1. What it is

A variant of idea 124 (`playground/124_occlusion_visible_part_lod/`, FAIL 1/3, owner_decisions items 120 and 121). Not a
root: its parent is idea 124. It covers two todo entries in one build: `part-lod-margin-variant` and `gpu-infer-rerun-124`.

Idea 124: a network reads the camera position and picks a level of detail for every mesh part (idea 79 group): 0 full,
1 about 50 %, 2 about 20 % of the triangles, 3 not drawn. It was gated on GPU draw time against a per-part distance rule.
A view under 40 dB PSNR is charged the whole mesh's time.

It failed for two reasons, and this variant fixes both.

1. Image quality. The network's levels were under 40 dB on 50-78 % of the views of the larger meshes. Fixes:
   - labels fitted to 45 dB, inside the 43-46 dB margin (they used to spend the whole 40 dB budget);
   - a label never drops a part that is visible from the pose (the network dropped 5.8 % of visible parts);
   - the finer level when unsure: two thresholds, `tau` and `tau_drop`, fitted on held-out poses at 43.5 dB so that at
     most 2 % of those poses are over the budget and at most 0.1 % of visible parts are dropped;
   - more training poses: idea 95's 1224 per mesh plus 3257 new ones (a lattice of 640 directions on each of
     the 6 shells, never closer than 6 degrees to a held-out direction);
   - a BEST-CASE arm, measured first: the margin labels of the held-out views themselves, drawn. If the best case has
     no room, the flow stops there with FAIL and that finding.
2. Inference. 124 ran the network on the CPU (0.79 ms per view on the largest meshes) and left it out of the gate. Here
   the network runs on the GPU inside the timed frame: weights in a GPU buffer, one compute pass per hidden layer, then
   one pass that computes each part's level and writes its indirect draw command. One indirect multi-draw draws the
   parts. The levels never leave the GPU. The distance rule is evaluated the same way. Training is on the GPU too.

## 2. The gate, as PROPOSED (not declared)

> for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out cap views at all of idea 95's distance shells, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU frame time (N = 512 frames per timer query; a frame is the level network evaluated on the GPU by compute passes, its level per idea 79 group (0 full, 1 about 50 %, 2 about 20 % of the group's triangles, 3 dropped) written to indirect draw commands on the GPU, and the indirect multi-draw) / that of the per-group distance rule evaluated and drawn the same way on the GPU (level by the camera's distance to the group's centre, thresholds fitted on the training views), < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, and the same median against the whole mesh in one draw call, < 1, where a view whose image is below 40 dB PSNR against the full-detail render counts at the whole mesh's time for that arm. Per tier, a pooled A/A control (two uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the renderer is not the RTX 3080, the network decides nothing (on any mesh and seed: one level for every group on more than 90 % of views, the same levels on every view, or levels equal to the distance rule's on more than 90 % of group-views), or the levels chosen on the GPU at run time differ from the build-time evaluation on more than 0.1 % of group-views. The best case (the margin labels themselves, drawn on the same views) is measured first: if on any tier it is not faster than the distance rule, or more than 10 % of its views are below 40 dB, the flow stops with FAIL. PSNR, holes and the time per decision (p50 / p95 / p99) are reported only.

Reasons for the three criteria: the distance rule drawn by the same GPU path is the like-for-like baseline; the whole
mesh in one draw call is the strong baseline (the indirect multi-draw has its own cost, and a method slower than
drawing everything is not a win).

Counted inside the gated time: the camera uniform, the hidden-layer passes, the select pass (last layer, level rule,
draw commands), the indirect multi-draw. Nothing is prepared per view outside the timer for the network arm or the
distance rule.

Reported, never gated: holes (visible parts dropped), PSNR per view, the time per decision as p50 / p95 / p99 (the
compute passes alone, timed in the same rounds), the best-case arm, a constant level map (a PASS is marked unearned if
the constant map is at least as fast as the network).

## 3. What is built

- `cpp/` : the tool `nosp_x154_part_lod_gpu`. Modes: `--self-check` (CPU), `--gpu-check` (the compute shaders against the
  CPU reference, the indirect draw against the whole draw), `--mode labels` (idea 124's error table per part and level,
  and the visible pixels per part), `--mode draw` (the timed arms). Every part's triangles at levels 0, 1, 2 sit once in
  one vertex buffer. Idea 79's groups, idea 124's vertex clustering and idea 123's GL helpers are compiled by path.
- `cpp/shaders/` : `hidden.comp` (one hidden layer), `select.comp` (last layer + level rule, or the distance rule, or
  given levels; writes the draw commands), `draw.vert`, `draw.frag`.
- `scripts/margin_core.py` : the gate, the margin labels, the distance rule, the level rule and its calibration, the
  extra poses, the trainer and build-time inference (GPU), the weight file, the estimate.
- `scripts/run_flow.py` : the flow on the shared pipeline. Stages: source, tool, poses, estimate, labels, best_case,
  train, calibrate, draw, score, summary.
- `tests/` : the rules above, a tiny training run, the tool's self-check.

## 4. Where a network runs

| where | device | note |
|---|---|---|
| training | GPU (CUDA, `_shared/gpu_train.py`) | full batch, held-out early stop |
| build time: calibration poses, predicted levels of the held-out views | GPU, batches of 1024 | checked against a numpy path on 16 views |
| run time (timed) | GPU, the tool's compute shaders | camera position up as one uniform; levels stay on the GPU as draw commands |
| numpy path | CPU | only the 16-view check: cheap, not live, used on the CPU |

No ONNX Runtime is called. No value is read back from the GPU in a timed frame. The levels the GPU chose are read back
after each view's timing, for the report and to compare with the build-time prediction (more than 0.1 % different:
BLOCKED).

## 5. Pre-check of the four failure sources

1. Does the model fit the data? Same kind of network as 124 (camera position in, 4 scores per part out). 124 overfit
   (loss 0.32 on training, 0.64 held-out). Changed: about 3.7 times the poses (4481 per mesh), two hidden layers instead of three, a
   separate calibration set. Risk left: MEDIUM. The output is still 4 scores for up to 6889 parts from 5 inputs. The
   calibration report (share of held-out poses over the budget at each tau) shows it before any timed draw.
2. Is the data dense and good enough? Poses per mesh: 1224 -> 4481. Labels: 45 dB, no visible part dropped.
   Weak point: the label budget adds up one error number per part, and real images do not add exactly. The best-case
   arm measures that first, on the real views.
3. Is the inference format fast? Compute shaders, weights in a storage buffer, 2 hidden passes + 1 select pass per
   frame. Correctness is checked (`--gpu-check`: 2436 part decisions equal to the CPU reference). Its TIME IS NOT
   MEASURED YET: the quick run reports it. This is the main open risk (see section 6).
4. CPU inference for GPU work, hand-off included? None at run time. Build-time inference is on the GPU.

Network rows and time per stage come from the flow's `estimate` stage (scaled from this idea's quick run once it
exists; before that from idea 124's recorded run for labels and draws). First figures for the full run: labels about
42300 views (124: 12960 views in 247 s, so about 13 min); training 27 networks, about 30200 fit poses x up to 4000
steps x 3 seeds = about 363 million network rows on the GPU; two timed stages, about 1.1 h (best case) and 2.5 h
(final draw) at idea 124's rate per view and unit. A network stage estimated above 30 min blocks the run.

## 6. Room to win (numbers from idea 124's recorded full run)

Median GPU time per draw, one mesh per tier (124's `07_draw`):

| mesh | whole mesh | distance rule | network's levels (draw only) | room per frame |
|---|---:|---:|---:|---:|
| T100k_1 | 26.7 us | 17.2 us | 8.8 us | 8.4 us |
| T250k_1 | 54.7 us | 43.9 us | 15.8 us | 28.1 us |
| T500k_2 | 109.9 us | 72.0 us | 31.9 us | 40.1 us |

So the network's levels drew 49-64 % faster than the distance rule when the image floor is ignored. That room has to
pay for three things:
- the GPU inference per frame (124's CPU inference was 99-822 us per view; it must come down to a few us to tens of us);
- finer levels (45 dB labels, no visible part dropped, the finer level when unsure);
- nothing else: the select pass and the indirect multi-draw are paid by the distance rule too.

Honest reading: T500k and T250k have room for a pass if the two hidden passes cost under about 20 us; T100k has only
about 8 us and is the tier most likely to fail. 124's numbers are for one merged mesh per view; this tool draws one
command per part, so the absolute times will differ. The third criterion (against the whole mesh) guards that.

## 7. Open points for the owner

- Confirm the gate (section 2), or change it.
- The todo entry `part-lod-margin-variant` says "answers cached in a table". This build evaluates the network live on
  the GPU instead, as the task and `gpu-infer-rerun-124` ask. A table form would be another variant.
- Stop rule of the best case: "not faster than the distance rule on any tier, or more than 10 % of its views under
  40 dB". The 10 % is a proposal.

## 8. Run

    playground\154_part_lod_margin_gpu\cpp\build_tool.bat
    playground\154_part_lod_margin_gpu\run_all.bat --quick
    playground\154_part_lod_margin_gpu\run_all.bat
