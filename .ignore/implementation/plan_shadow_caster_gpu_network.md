# Plan: idea 150, shadow-caster culling with the live network on the GPU

Folder: `playground/150_shadow_caster_gpu_network/`. Tool output: `build-variants/x150/`. Todo: `gpu-infer-rerun-109`.
Built 2026-11-18. NOT RUN. This idea is a VARIANT of idea 109 (not a root); idea 146 is its sibling (a table, no network).

## 1. What it is

Idea 109 asked: can a network that reads the light pose say which groups cast into the shadow map, and beat the usual
light-frustum test? It failed 0/3 (network / frustum GPU time 1.33, 0.99, 1.19 per tier). This variant keeps the live
network and fixes how it runs and what it is compared with:

- The network is evaluated on the GPU itself, every frame: a compute shader, weights in a GPU buffer.
- Its answer stays on the GPU: a cull compute pass writes the kept groups as indirect draw commands, and one indirect
  multi-draw reads them and their count from GPU buffers. No read-back, no ONNX Runtime, no Python in the frame.
- The keep list is the network's answer AND the light frustum, in the same pass.
- Training on the GPU; build-time inference on the GPU in batches, a sample checked against the CPU path.
- The inference is inside the gated frame cost. Time per decision is reported as p50 / p95 / p99.
- Two baselines, both must be beaten: light-frustum culling on the CPU (idea 109's and 146's) and on the GPU.

A finding from idea 109's record, stated plainly: its recorded inference was 5 to 28 microseconds per pose (ONNX, CPU,
batched, not in the gate) against a frustum pass of 617 to 3787 microseconds. Its measured loss came from the keep list:
it kept 31 to 76 % of the groups where the frustum kept 45 to 78 %, and 4 to 33 % of what it drew was outside the
frustum. So the GPU path removes the CPU hop and makes the cost honest, but the win must come from a better keep list
(the frustum AND, 8 times the training poses). The room for that is large (section 5).

## 2. Gate (PROPOSED, not declared; the owner confirms it before the full run)

for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 109's held-out light poses (split_light_poses, seed 20261114, 64 directions at distance shells 1.25 and 1.75 times the mesh's bounding radius R about its rig centre, field of view 30 degrees), taking each mesh's worst of 3 seeds (a seed sets the network's initial weights and its calibration split): the median over the tier's meshes of the pooled sum over light poses of the frame cost of the shadow-map pass with the GPU keep network (per frame the light position is sent as one uniform; one compute pass per network layer evaluates the network from weights held in a GPU buffer; a cull compute pass keeps a group when its keep probability is at least tau AND its box meets the light frustum, and writes the kept groups as indirect draw commands; one indirect multi-draw reads the commands and their count from GPU buffers; nothing is read back to the CPU) / the same sum for light-frustum culling on the CPU (every group's box tested exactly against the light's view frustum at the pose, the kept groups merged into ranges, one multi-draw call; the usual engine technique for shadow casters) < 1, and the upper end of its 95 % bootstrap CI over whole light directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1; and the same two conditions against light-frustum culling on the GPU (the same cull compute pass and the same indirect multi-draw with the network switched off). The frame cost of a pose counts everything on every side: the GPU time of the frame (the network's compute passes, the cull pass and one depth-only pass of the kept groups from one resident vertex buffer) plus the CPU time of the decision (a CPU arm's planes, box tests and range merging) and the CPU time of the hand-off (issuing the uniforms, the dispatches and the draw call), all measured natively in the same rounds; the inference is inside the frame cost, and no ONNX Runtime and no Python runs in it. Per tier, a pooled A/A control (the whole mesh drawn from two uploads, in the same rounds) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if the renderer is not the RTX 3080, if the context is below OpenGL 4.3, if a network changes nothing beyond the light frustum on a mesh and seed, if the GPU's keep probabilities differ from the CPU reference, or if the room pre-check (the frame cost of the exact visible groups, the oracle, against the CPU light frustum's, timed before the long stages) finds under 2 % of room in a tier, the verdict is INCOMPLETE. A PASS is unearned, and recorded with the PASS verdict kept, when a constant keep list (the groups visible from any training pose, tested against the light frustum on the GPU the same way) is at least as fast as the network. The light-visible groups the network drops on the held-out poses (holes), the kept shares, the time per decision (p50, p95, p99), the oracle, the network size ladder and the split of the frame cost are reported only, never a reason to stop the run.

GateSpec: every tier, at least 3 units, four criteria: `median_ratio_vs_frustum < 1`, `ci_upper_vs_frustum < 1`,
`median_ratio_vs_frustum_gpu < 1`, `ci_upper_vs_frustum_gpu < 1`. Model-scored: the weight files, their sha256 and the
keep lists that were drawn go into the verdict's provenance.

Open choices for the owner: (a) both baselines gated (proposed) or the CPU frustum only; (b) the hole budget of tau,
0.1 % as in idea 109 (holes are reported, never gated); (c) the gated network size 128-128.

## 3. Design

### 3.1 Baselines and arms

| arm | decision | draw | role |
|---|---|---|---|
| full, full_b | none | whole mesh, two uploads | A/A control |
| frustum | CPU: planes, every box, merged ranges | one multi-draw | baseline 1 (idea 109 / 146) |
| frustum_gpu | GPU: the cull pass, network off | one indirect multi-draw | baseline 2 |
| oracle | CPU: a precomputed row (visible AND frustum) | one multi-draw | the room, reported |
| net_seed S | GPU: 3 network dispatches, then the cull pass | one indirect multi-draw | gated |
| const_gpu | GPU: a fixed list, then the cull pass | one indirect multi-draw | ablation; a PASS it matches is UNEARNED |

### 3.2 The network, right-sized

- Inputs: idea 109's 5 light features (unit direction, log distance / R, 1).
- Output: one keep probability per GROUP. Idea 109 predicted tree nodes and walked the tree on the CPU to save tests;
  on the GPU every group is tested in parallel, so the walk and the node outputs are dropped.
- Size: 5-128-128-G. Idea 109 used 5-256-256-256-N. Is 3x256 needed? On the GPU the cost of a frame is the number of
  dispatches (layers), not the width: two hidden layers = three dispatches. The last layer is G x 128 multiply-adds
  (0.9 million at G = 6889), small for the RTX 3080. Whether 128 is enough is measured, not assumed: the ladder
  (32-32, 64-64, 256-256-256) is trained on the first seed and its kept share and holes are reported.
- tau: the largest threshold that drops at most 0.1 % of the visible groups on the calibration poses (the held tenth).

### 3.3 Stages that run a network

| stage | network rows (full run) | device |
|---|---|---|
| train | 3686 fit poses x 34029 groups (9 meshes) x 6 models x up to 4000 steps | GPU, CUDA, `_shared/gpu_train.py` |
| masks | 538 poses x 34029 groups x 6 models = 110 million | GPU, CUDA batches; 64 poses per network checked on the CPU |
| draw | per timed frame, G outputs per network arm | GPU, compute shader, inside the timed frame |

### 3.4 Checks built in

- Tool `--gpu-self-check`: the compute network equals the CPU reference (measured: 4.5e-7), the GPU keep list equals
  (probability >= tau) AND frustum, the GPU counter equals the flags, and the indirect draw covers exactly the samples
  of a CPU draw of the same groups.
- Flow: the GPU's probabilities against the reference (limit 1e-4, else INCOMPLETE); the drawn groups exactly
  (own probability >= tau) AND (GPU frustum); never a group outside the frustum; GPU frustum against CPU frustum
  (99.9 %); this tool's held-out labels against idea 109's (99.9 %).

## 4. Pre-check of the four failure sources

1. **Model fits the data?** A group's visibility from a light is a smooth function of direction with sharp edges; an MLP
   on the direction fits it when there are enough poses. Idea 109 had 461 fit rows for 840 000 or more
   parameters (its first mesh stopped at best step 58 to 150). Here: 3686 fit rows, 129 last-layer weights per group. The ladder reports
   whether a larger or smaller network does better. Risk: sharp occlusion edges need more poses than 4096; then holes
   or the kept share rise, and both are reported.
2. **Data dense and good enough?** 4096 poses per mesh (8 times idea 109's), about 4.5 degrees apart per shell against a
   30 degree field of view. Labels are measured (occlusion queries), with the held-out definition checked against idea
   109's record. One pool per mesh, shared by the seeds, so the labels stage is about 19 min (idea 109: 172.6 s for
   640 poses x 9 meshes), under the 30 min rule.
3. **Inference format fast?** A compute shader with float32 weights in a storage buffer; fixed shapes; three dispatches
   and one cull dispatch per frame; no ONNX Runtime, no Python, no per-call set-up. Lower precision is not used: the
   cost is dispatch overhead, not arithmetic. The decision is timed alone as well (p50 / p95 / p99).
4. **No CPU inference for GPU work, hand-off included?** Yes. The CPU sends two uniforms. The keep list, the draw
   commands and their count are written and read on the GPU. Read-backs happen once per light pose outside the timed
   regions, for the record only.

Speed checklist applied to the run-time path: latency split measured per part (GPU time, decision, hand-off), warm-up
rounds excluded, p50 / p95 / p99 reported, inference inside the gated number, the model right-sized, batches for the
build-time inference.

## 5. Room to win (numbers from idea 109's recorded full run)

- The exact visible set (visible AND frustum) keeps 8 to 27 % of the groups per mesh; the light frustum keeps 45 to
  78 %. Over the 9 meshes the oracle draws 28 % of the triangles the frustum draws, so about 72 % of the frustum's
  triangles are room.
- Idea 109's network kept 31 to 76 % and drew outside the frustum; that is why it lost.
- The frustum pass costs 617 to 3787 microseconds of GPU time per frame. The network's decision must stay well under
  the saving; it is expected in the tens of microseconds, NOT measured yet.
- What can still lose: one draw command per kept group instead of merged ranges; a kept share far above the oracle's
  at a 0.1 % hole budget.

## 6. What is built and what is not

Built: the tool (compiled, pinned, both self-checks pass on the RTX 3080, GL 4.3, indirect count available), the flow
(11 stages), the config (45 pins), the tests, the README. Not done: any flow run (quick or full), any timing, any
training on real labels. The draw and labels modes of the tool are not exercised end to end; the quick run does that.

Run order: `run_all.bat --quick` (wiring, and the rates for the estimate), then the owner confirms the gate, then
`run_all.bat`.
