# Plan: free-view predictive cell masks with a bucket fallback (idea 126)

**Plan Status:** PLANNED 2026-11-15 (owner request). Gate in section 2 is PROPOSED and tagged [ambigious] [need revision]: the owner confirms it by multiple choice before any run. Folder: `playground/126_free_view_predictive_masks/`. Backlog: `free-view-predictive-masks`. Coded by haiku workers, never run by them; only the main session builds and runs.

## 1. Idea (owner's words, cleaned up)

A free-moving camera (any position and rotation, like an editor's fly mode) over one mesh split into spatial cells (idea 79's groups, idea 100's tree). A small network reads the camera **position and rotation** and predicts a 1/0 keep mask per cell. Three parts make it interactive without the GPU ever waiting:

1. **Bucket fallback (always ready).** Many training views are grouped into K view buckets (position and view direction). Each bucket stores a conservative mask (the union of its views' visible cells) as a **precomputed range list, resident on the GPU** at load. Any frame can draw the nearest bucket's list at once.
2. **Velocity prediction (ahead of time).** From the camera's recent motion (linear and angular velocity), the render thread extrapolates the pose H frames ahead; a worker computes the network's exact mask for that predicted pose and uploads its range list ahead of time into a double-buffered, persistently mapped buffer.
3. **The frame draws the best ready mask:** the predicted exact mask when it is ready and its predicted pose is within a tolerance of the real pose, otherwise the nearest bucket's mask. The frame never waits for inference.

Optional (a separate arm): the network on the GPU as a compute shader (idea 123's path), so prediction needs no CPU inference.

What is new against the family: idea 100 and its children read the position only (the camera always looks at the rig centre); idea 99/125 cache answers for the current pose; idea 122 infers the next frame's mask asynchronously without motion prediction; idea 123 runs the network on the GPU without buckets or prediction. Idea 126 adds rotation (free view), motion-predicted prefetch of the mask, and a bucket fallback, together.

## 2. Gate (PROPOSED, [ambigious] [need revision])

> for every size tier of idea 95, on idea 96's 9 merged meshes, on 8 free-view camera paths per mesh (position and rotation, a fixed speed of 0.03 rad of orbit and 0.02 rad of rotation per frame, seeds drawn by `split_*`), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled per-frame cost of the predictive arm, max(render-thread CPU time of the frame: pose read, mask choice, range hand-over, submission; GPU draw time), over that of back-face culling at the camera with its own per-frame cull and index upload timed the same way, < 1, and the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (two identical back-face arms) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the renderer is not the RTX 3080, or the network decides nothing (on any mesh and seed, on the calibration poses before any timing: the same mask everywhere, every removable cell kept, or every one dropped). A PASS where the bucket-only arm or the constant mask is at least as fast as the predictive arm (worst seed) is recorded unearned with the verdict kept. Holes (visible cells missing from the drawn mask, including from a stale prediction) are reported only.

Notes for the owner: the baseline's own per-frame work is timed (audit 2026-11-15, idea 122's unequal accounting); the guard runs before timing (idea 122 lost 3 h); the network is trained here, not reused from idea 100 (whose seed-1337 network blocked 103, 121, 122).

## 3. Design and stages (`scripts/run_flow.py`, a `Pipeline`)

| Stage | What it does | Main outputs |
|---|---|---|
| `source` | pins: idea 96's and idea 95's states, the 9 groups.csv, idea 100's tree code (reused by path), configs, this idea's code | checked pins |
| `tool` | this idea's tool at its pin, `--self-check` | self-check log |
| `tree` | idea 100's `build_tree` over idea 79's groups (same as 121/123); the triangle index buffer ordered by tree order so a kept subtree is one contiguous range (audit 121b) | `tree.npz`, `tri_order.bin` |
| `poses` | free-view training poses (`split_free_poses`: positions on idea 95's shells around the rig centre, view directions within 45 degrees of the centre), calibration poses, and 8 timed camera paths per mesh (`split_free_paths`: idea 99's orbit paths plus a smooth rotation walk) | `poses_*.csv`, `paths.csv` |
| `labels` | the tool's `labels` mode: exact visible cells per pose by a cell-ID render (one draw per pose, read back, 1024 x 1024, back-face as in the baseline) | `labels_*.bin` (bits, poses x cells) |
| `buckets` | k-means (`train_buckets`, seeded) over (position, view direction) of the training poses into K = 64 buckets; each bucket's mask = union of its poses' visible cells; its range list | `buckets.bin`, `bucket_ranges.bin` |
| `train` | per seed (1337, 2024, 7) a small MLP (features: position relative to the rig centre / unit radius, view direction, up vector = 9 inputs; 2 x 128 hidden; one sigmoid per cell), weighted BCE, early stop on held-out poses; export ONNX; tau per seed on the calibration poses so the hole share is at most 0.1 % with a floor of 1e-4 (audit TEST-02) | `net_seedS.onnx`, `tau.json` |
| `guard` | network-must-decide on the calibration poses, every mesh and seed collected first, written to `guard_report.json`, then INCOMPLETE if any fails (audit TEST-05) | `guard_report.json` |
| `estimate` | timing estimate from the quick run's measured seconds scaled by meshes, arms and frames; BLOCKED above 6 h | `estimate.json` |
| `timing` | the tool's `time` mode per mesh, arms below, interleaved rounds (idea 80's order rule), 512 draws per timer query, power check | `frames.csv`, `phases.csv` |
| `score` | pooled frame-cost ratios per tier (idea 93's pooled core), A/A, unearned marks, holes, oracle headroom, failure breakdown | `scores.json` |
| `summary` | `gate_summary.md` with the failure-breakdown section (plan `plan_failure_breakdown_standard.md` 2.3) and the verdict | `gate_summary.md`, verdict |

Arms (all on one shared mesh, one index buffer in tree order, uploaded once):
- `backface`, `backface_b`: per-frame back-face cull at the camera + index upload, timed (the baseline and its A/A twin).
- `bucket_only`: the nearest bucket's precomputed range list, intersected with a per-cell back-face cone test.
- `predictive_seedS`: the frame rule of section 1 (predicted exact mask if ready and within tolerance, else bucket), per-cell back-face cone, CPU worker inference (ONNX Runtime C++, one session per seed, preallocated tensors, created before timing).
- `predictive_gpu_seedS` (optional, if the GPU MLP compiles): the network as a compute shader evaluated for the predicted pose, mask and indirect draw list built on the GPU.
- `constant`: one mask (cells visible in at least half the training poses), no prediction.
- `oracle`: the exact mask at the true pose (computed untimed): the headroom; reported only.

Motion prediction: pose(t + H) = pose(t) + H x velocity, velocity from the last 3 frames; H = 4 frames; tolerance: position within 0.05 unit radii and direction within 3 degrees of the predicted pose, else bucket fallback. H and the tolerance are config values; the gate uses H = 4.

Free-view paths: idea 99's `split_camera_paths` is copied into this idea's core with the speeds as parameters and a rotation walk added (yaw and pitch, 0.02 rad per frame, pitch clamped to 60 degrees); 240 frames per path.

## 4. Interfaces (the two workers code against these)

Tool `build-variants/x126/bin/nosp_x126_free_view.exe`:
- `--self-check`: unit checks (range building over tree-ordered cells, bucket nearest lookup, motion extrapolation, tolerance rule, back-face cone, CSV writers, the GPU MLP against a CPU reference when built).
- `--mode labels --mesh M.obj --groups groups.csv --tree tree.npz-derived binary --tri-order tri_order.bin --poses poses.csv --out PREFIX`: writes `PREFIX_labels.bin` (uint8 bits, poses x cells, row-major), `PREFIX_labels_header.txt` (`poses=`, `cells=`, `width=`, `height=`, `renderer=`).
- `--mode time --mesh M.obj --groups groups.csv --tri-order tri_order.bin --buckets buckets.bin --bucket-ranges bucket_ranges.bin --paths paths.csv --net seedS=net.onnx:TAU ... --arms LIST --draws 512 --warmup 5 --repeats 20 --order-seed 20261126 --horizon 4 --tol-pos 0.05 --tol-deg 3 --out PREFIX`: writes `PREFIX_frames.csv` and `PREFIX_phases.csv`.
- `frames.csv` columns: `frame,path,arm,source,cells_drawn,triangles_drawn,ranges,pred_age,pred_hit,cpu_frame_ns,gpu_ns_median,gpu_ns_min,holes_cells,resident_bytes` (`source` = exact | bucket | constant | backface | oracle; per-frame values stored per row, never read from the arm's last state, audit 122 bug).
- `phases.csv` (plan_failure_breakdown_standard 2.1): `mesh,seed,arm,event,n_events,lookup_ns,traverse_ns,features_ns,infer_ns,decide_ns,upload_ns,sync_ns,gpu_draw_ns,gpu_compute_ns,cpu_total_ns,gpu_total_ns,n_infer_calls,n_draw_calls,bytes_uploaded,alloc_count`, timed in a separate profile pass after the gated rounds; `event` = all | hit | fallback.
- Header lines (`#`) on every CSV: `tool, mode, renderer, power_start, power_end, order_seed, warmup, repeats, draws, horizon, tol_pos, tol_deg, triangles, cells, seconds`.
- Must: no allocation in the timed loop; persistent mapped, double-buffered range/indirect buffers with fences; no `glFinish` inside the timed frame; NvOptimusEnablement and AmdPowerXpressRequestHighPerformance exports; worker thread hand-over lock-free (single-slot atomic), never a mutex in the timed decision (audit 122); range count written per frame.

Python (`scripts/free_view_core.py`, pure): GATE, DECLARED (PROPOSED), GATE_SPEC; `split_free_poses`, `split_free_paths`, `train_buckets`, `train_mask_net` (the only random draws, rule 9); `bucket_masks`, `nearest_bucket`, `extrapolate_pose`, `within_tolerance`, `choose_tau` (with the floor), `network_problems`, `unearned`, `frame_cost`, `estimate_hours`, readers and checkers of the tool's files.

## 5. What this does not say

- One mesh resident, hot caches, timer queries of 512 draws: a floor on a real frame's cost.
- The paths are synthetic; a real user's motion (sudden turns) would raise the fallback share.
- Holes are reported, never gated; a stale prediction within tolerance can still miss cells.
- The GPU-MLP arm depends on the GL 4.3 compute path (idea 123's raylib sub-build).

## 6. Cost and memory (estimate, not measured)

Labels: 9 meshes x about 1500 poses, one cell-ID render each: minutes. Training: 27 small MLPs on CPU: under an hour. Timing: 9 meshes x 8 paths x 240 frames x about 9 arms x 25 rounds: about 2-4 h; the `estimate` stage blocks above 6 h. GPU memory: one mesh plus 64 bucket range lists plus small buffers, well under 1 GB.

## 7. Execution log

2026-11-15: planned by the main session from the owner's description, applying the 2026-11-15 failure audit; handed to two haiku workers (C++ tool, Python flow) to code; nothing built or run.
2026-11-15: coded (worker A: C++ tool with modes tree, labels, time and --self-check; worker B: flow with 12 stages, core, config, tests, README); interfaces aligned by the main session (tree.csv, --mode tree writes tri_order.bin, bucket_centres.csv, cpu and renderer headers); the gate sentence in the core matched to section 2; 62 pure tests pass, rule-9 clean. Open before a build: pins, the GL 4.4 persistent mapping falls back to fenced glBufferSubData on raylib's 3.3 context, the GPU-MLP arm is not built, the marked [ambigious] spots, a fable audit, the owner's gate confirmation.

2026-11-15 (main session): gate declared by the owner (owner_decisions item 40b) with the A/A half-width limit loosened from 0.5 % to 1 % for this idea only; the gate sentence above keeps the plan's original wording, the code carries 1 %.
