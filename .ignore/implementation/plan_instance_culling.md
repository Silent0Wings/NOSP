# Plan: per-instance culling of many copies of one mesh (idea 111, extends idea 37)

**Plan Status:** PLANNED 2026-11-13. Implementation only; the gate in section 2 is PROPOSED and must be confirmed by the owner before any run. Folder: `playground/111_instance_culling/`. Backlog: not yet added (speculative, to be confirmed before any coding).

**Source:** the main session's list of 2026-11-13 (spatial structures plus views from the camera, or object motion, to optimise X): pick 6, "per-instance culling for many copies of one mesh (extends idea 37)", cuts instances drawn. Owner line: "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X".

## 1. Why

When one mesh is drawn many times (trees, rocks, crowds), the engine either sends every instance to the GPU or runs a CPU bounding-sphere test on each instance against the view frustum every frame. The test costs CPU time for every instance, even the ones far outside the view. A small network that reads the camera position can say, per instance, that the instance is surely in view (draw it with no test) or surely out of view (drop it with no test); only the unsure instances are tested. The win is fewer tests and fewer instances in the instanced draw.

## 2. Gate (PROPOSED; the owner confirms or changes it by multiple choice before any run)

Proposed in the main session's list of 2026-11-13, written here for the owner to confirm. Not declared yet. The gate follows the pattern of the reference gates (ideas 96, 97, 100): per size tier, worst of 3 seeds, pooled median ratio learned / a named baseline < 1 with the 95 % whole-direction bootstrap CI upper < 1, and a pooled A/A control.

> for every size tier of idea 95 (T100k, T250k, T500k) where the meshes apply, on idea 96's 9 merged meshes with the instance layout of split_instances, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the GPU plus CPU time of the draw pass of the per-instance culling network (instances with keep_prob at or above tau_hi drawn without a test, below tau_lo dropped without a test, the rest tested against the six frustum planes by their bounding spheres; then one instanced draw of the kept instances) / the same sum for the baseline (a CPU bounding-sphere test of every instance against the six frustum planes, then the same instanced draw of the survivors) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. Image quality and correctness (instances wrongly dropped, hole share) are reported only.

Baseline choice: the usual engine technique for this job, a CPU bounding-sphere frustum test of every instance, then one instanced draw. It is named in the gate so the comparison is fair: the learned arm keeps the same draw and changes only which instances are tested.

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their poses through idea 96's flow, loaded by path as idea 97 does; the instance layout is synthetic and deterministic (`split_instances`, seed 20261113, 1024 instances per scene, each mesh drawn as one instanced batch); the views are idea 89's held-out far cap views (cap_holdout, shells 2, 4, 8); the RTX 3080 with the power, renderer and order-rule checks of idea 92 and idea 97. Lights, probes, textures and moving objects are not used by this idea.

Frustum convention (frozen, math convention, column vectors): view = look_at(eye, target, up), projection = perspective(fovy, aspect, near, far) with OpenGL depth range; clip matrix P·V; six planes from its rows (r3 ± r0, r3 ± r1, r3 ± r2), each normalised on its xyz part; a point p is inside a plane when n·p + d >= 0. The C++ tool builds the same planes from raylib's matrices and must match the Python reference in `instance_culling_core.frustum_planes` on the self-check.

Sphere test (frozen): instance i is visible when for all six planes, n·c_i + d >= -r_i.

Network (frozen): the same family as idea 100's trainer (`train_nodes.py`, not retrained here by this plan), with ONNX input "camera" (batch, 5) from idea 100's `camera_features`, output "keep_prob" (batch, I), one value per instance in the scene. Trained with seeds 1337, 2024, 7 (one model per seed).

Thresholds (frozen): per seed, on the calibration poses, `choose_band(probs, labels, budget_visible_lo=0.001, budget_hidden_hi=0.01)`: tau_lo is the 0.1 % quantile of keep_prob over the visible instances (at most 0.1 % of visible instances fall below it); tau_hi is the 99 % quantile of keep_prob over the hidden instances (at most 1 % of hidden instances rise above it). Labels: an instance is visible on a pose when its bounding sphere passes the frustum test and its centre is not occluded by the view's depth buffer (the labels are written offline by the tool's `--labels` mode, TODO(main session): the mode is not in the C++ draft yet).

Per-view walk (frozen, `keep_split` and `learned_draw` in the core): p >= tau_hi drawn without a test; p < tau_lo dropped without a test; otherwise the sphere test decides. Tested count is reported.

Tool `nosp_x111_instance_culling` (a standalone raylib tool, a copy of idea 97's build pattern, target `nosp_x111_instance_culling`, output `build-variants/x111`). Per view, per round, each arm: cull on the CPU (the arm's rule), write the kept transforms into a preallocated buffer, one `DrawMeshInstanced` of the kept transforms, timed. Arms: `baseline`, `allsend` (no culling, every instance drawn: reported only), `learned:PROBSNAME:TAULO:TAUHI` (the network's keep_prob file for the seed, taken from `--probs NAME=PATH`, a float32 views×I file, row-major). Warm-up and repeats as idea 97; rounds ordered by idea 80's rule (one std::mt19937 stream seeded by `--order-seed`, redrawn until no arm is timed twice in a row, including across rounds).

Output `PREFIX_instancing.csv`, columns: `view,arm,instances_drawn,draw_calls,gpu_ns_median,gpu_ns_min,cpu_ns_median` (GPU via GL_TIME_ELAPSED around the pass, CPU via steady_clock; `#` header lines carry the renderer, power and order seed). The GPU column is -1 in the draft until the GL timer is wired (TODO(main session)).

Flow (`scripts/run_flow.py`): stages `source` (pins and idea 96's recorded outputs), `tool` (pin, `--self-check`), `data` (`split_instances` and the view poses, written as CSV), `train` (idea 100's trainer by path; TODO(main session)), `timing` (the tool per mesh per seed), `score` (per tier: pooled ratio and joint CI, A/A control), `summary` (the gate, one row per tier, GateSpec decision). Config `configs/instance_culling.json` with empty `pins` and empty `tool_sha256`, so the run ends INCOMPLETE until they are filled after a build and a review. Pure tests only in `tests/`.

Reuse by path, never copied: idea 96's flow (`playground/96_occlusion_size_tiers_all_meshes/scripts/run_flow.py`), idea 100's `camera_features` and trainer, idea 93's pooled core (the joint CI; the draft uses its own numpy version until the names are read, TODO(main session)), idea 92's tool and timing recipe, idea 80's order rule, the engine's `gate_spec` in `playground/_shared`.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/111_instance_culling/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x111_instance_culling.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/instance_culling_core.py`, `scripts/run_flow.py`, `configs/instance_culling.json`, `tests/test_instance_culling.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Limits

- The C++ draft is not built. The GPU timer, the `--labels` mode, the OBJ loader (idea 92's) and the discrete-GPU exports are TODO(main session).
- The network is idea 100's family; its per-instance output size (I = 1024) is a choice made here and must be checked against idea 100's trainer before training.
- The baseline is a per-instance sphere test; a stronger engine baseline (a grid or BVH over instances) is not in the gate. Adding one would be a new gate.
- Only one instanced batch per mesh. Many distinct meshes are out of scope.
- Correctness is not gated: a dropped visible instance shows up as a hole share, reported only.

## 6. Execution log

2026-11-13: planned and implemented as a draft by one worker (Python and C++ in one pass). Nothing built, run, trained or tested. Open items are the TODO(main session) markers in the files above, and the owner's confirmation of the gate in section 2.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Files written (nothing built, run or tested):
> 
> - `C:/Users/Gica/Github_Clones/NOSP-/.ignore/implementation/plan_instance_culling.md`
> - `C:/Users/Gica/Github_Clones/NOSP-/playground/111_instance_culling/` containing `cpp/src/nosp_x111_instance_culling.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat`, `scripts/instance_culling_core.py`, `scripts/run_flow.py`, `configs/instance_culling.json`, `tests/test_instance_culling.py`, `run_all.bat`, `README.md`
> 
> Gate (PROPOSED): learned per-instance culling / sphere-test baseline, per size tier, worst of 3 seeds, pooled median ratio < 1 with 95 % whole-direction CI upper < 1, and an A/A control.
> 
> TODOs (main session):
> - GPU timer (gpu_ns is -1 in the draft)
> - OBJ loader (unit cube for now)
> - `--labels` mode
> - wiring idea 100's trainer
> - idea 89 cap views in place of the synthetic orbit
> - switching the joint CI to idea 93's pooled_core
> - renderer string in the CSV header
> - check that the gate sentence in the Python core matches the plan verbatim (the test checks this)
