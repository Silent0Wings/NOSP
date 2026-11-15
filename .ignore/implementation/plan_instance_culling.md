# Plan: per-instance culling of many copies of one mesh (idea 111, extends idea 37)

**Plan Status:** DONE 2026-11-15: PASS (cull 61 % faster), unearned as a saving (inference 14 x the gain). Was: REDESIGNED 2026-11-13 after the pre-run audit (owner round 51, item 5: time only what differs between the arms). Gate in section 2 tagged [ambigious] [need revision]; the owner confirms it before any run. Folder: `playground/111_instance_culling/`.

**Source:** the main session's list of 2026-11-13 (spatial structures plus views from the camera, or object motion, to optimise X): pick 6, "per-instance culling for many copies of one mesh (extends idea 37)", cuts instances drawn. Owner line: "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X".

## 1. Why

When one mesh is drawn many times (trees, rocks, crowds), the engine either sends every instance to the GPU or runs a CPU bounding-sphere test on each instance against the view frustum every frame. The test costs CPU time for every instance, even the ones far outside the view. A small network that reads the camera position can say, per instance, that the instance is surely in view (draw it with no test) or surely out of view (drop it with no test); only the unsure instances are tested. The win is fewer tests and fewer instances in the instanced draw.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])

Owner answer (round 51, item 5): a draw that is identical in both arms swamps the measurement; time only what differs between the arms. The timed region is the CPU cull pass only. The instanced draw is outside the timed region (it is reported only). The network-must-decide guard and the constant and distance ablations are added (owner round 51, item 3).

Wiring round (2026-11-13, coordinator): each mesh has its own instance scene, so the 3 meshes of a tier are 3 different measurements; the evaluated views are idea 89's held-out far cap views (idea 96's cap_far_rows); each mesh's network is idea 100's trainer, trained on idea 79's training poses.

Re-audit round (2026-11-13, coordinator): all cap rows (three far shells per direction) are pooled per direction with idea 93's direction_sums before the joint CI; the network's inference is timed per view and reported beside the saving; wrong drops are counted; the unearned marks are set in the summary.

> for every size tier of idea 95 (T100k, T250k, T500k) where the meshes apply, on idea 96's 9 merged meshes, each with its own instance scene (split_scene: 1024 instances placed from the mesh's own bounds, rig centre and unit radius, drawn from a per-mesh seed, so the 3 meshes of a tier are 3 different measurements), on idea 89's held-out far cap views (all of idea 96's cap_far_rows, three far shells per direction, pooled per direction before the joint CI), each mesh's network trained on idea 79's training poses, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time of the cull pass of the per-instance culling network (instances with keep_prob at or above tau_hi kept without a test, below tau_lo dropped without a test, the rest tested against the six frustum planes by their bounding spheres; the kept transforms written) / the same sum for the baseline (a CPU bounding-sphere test of every instance against the six frustum planes; the kept transforms written) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Only the cull pass is timed: the instanced draw lies outside the timed region and is reported only. The network's inference is timed per view and reported beside the saving (inference_ns and gap_ns); a PASS whose inference exceeds the saving is marked unearned as a saving. Per tier, a pooled A/A control (the baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the machine is not the RTX 3080 laptop on AC power, or the network's output is degenerate (the network-must-decide guard). Image quality, correctness (instances wrongly dropped, hole share, measurable only as the frustum-level wrong-drop share here), the instances drawn and the constant and distance ablations are reported only; an ablation at least as fast as the baseline is marked unearned.

Network-must-decide guard (owner round 51, item 3; BLOCKED, never PASS): per mesh and seed, the run ends INCOMPLETE "BLOCKED: degenerate network output" when the band collapses (tau_lo >= tau_hi), the output is the same on every view, it keeps or drops everything on every view, every instance is tested on every view (no decision), or no instance is tested on any view. Equal drawn counts with the baseline are not a fault and are not a rule (re-audit S1-2). The baseline guard: INCOMPLETE "BLOCKED" when the baseline culls nothing on every timed view.

Ablations (reported; unearned when at least as fast as the baseline, i.e. ratio <= 1): `constant` (keep_prob 0.5 everywhere with band (0, 1): every instance tested, a no-decision reference) and `distance` (keep_prob = 1 - d / d_max per view, band calibrated on the same held far poses as the network's, with the same seed as that network's split).

Unearned saving (re-audit S1-3): the network's inference time (per view, median of 5 ONNX calls, warm-up not timed, summed over the views) is reported beside the cull-time gap (baseline minus learned, summed over the views, worst seed). A PASS whose inference exceeds the gap is marked "unearned as a saving"; the verdict itself is not changed by the mark.

Wrong drops (re-audit S2-6): the share of visible instances the network arm drops (keep_prob below tau_lo, or a tested instance failing the sphere test), pooled over the views, reported only. The hole share on an image is not measurable by this idea (no image is rendered).

## 3. Design (frozen interfaces for the workers; REDESIGNED 2026-11-13)

Per-mesh scene (frozen): `split_scene(rig_centre, unit_radius, seed, 1024, extent 4.0)` places 1024 instances around the mesh's own rig centre (idea 96's rig_centre, idea 95's unit_radius): horizontal offsets within 4 unit radii, vertical within 2, scale in [0.5, 1.5], bounding-sphere radius sqrt(3)/2 x scale x unit radius. The seed is `mesh_seed(20261113, mesh name)` (base plus a CRC of the name), so each mesh has its own scene.

Evaluated views (frozen): idea 89's held-out far cap views = all of idea 96's `cap_far_rows` per mesh (three far shells per direction). Each row keeps its direction id. The tool's timed views are these rows in order; the flow pools the per-view cull times per direction with idea 93's `direction_sums` over the shared direction ids (sorted), so the 9 meshes align for the joint CI. The joint CI, the worst seed per mesh and the A/A control are idea 93's `pooled_median_ci` and `pooled_control`, loaded by path. Resamples: idea 56's rule (`bootstrap_draws`, 10000, seed 20261109), shared by all meshes of a tier. The timed poses look at the rig centre with fovy from idea 96 (aspect 1, as idea 100's tool); assumption to check: idea 100's orbit cameras look at the rig centre.

Training (frozen): idea 79's training split of each mesh (`MS.load_mesh(m).train_rows`) gives the training poses; labels are the frustum visibility of the mesh's scene from each training pose (frustum only, no occlusion); features are idea 100's `camera_features` (5 values); idea 100's `train_node_net` (hidden 256 x 3, Adam 0.001, up to 3000 steps, patience 300, 10 % held out, 8 threads) trains one network per mesh and seed, exported to ONNX (input "camera", output "keep_prob", one value per instance). Seeds 1337, 2024, 7.

Bands (frozen): per mesh and seed, on the held-out tenth of that seed's split (`split_holdout(rows, seed, 0.1)`), restricted to its far shells as idea 100 does: `choose_band` gives the network's tau_lo (0.1 % quantile over the visible instances) and tau_hi (99 % quantile over the hidden ones), float32-exact; the distance ablation's band comes from the same held poses with the same seed.

Sphere test (frozen): instance i is visible when for all six planes, n·c_i + d >= -r_i. Frustum convention (frozen): view = look_at(eye, rig, up (0,1,0)), projection = perspective(fovy, aspect 1, near 0.1, far 500), clip P·V, six planes from its rows, each normalised. The C++ tool has its own row-major matrix code and matches `instance_culling_core.pose_planes` in double precision.

Per-view walk (frozen, `keep_split` and `learned_draw`): p >= tau_hi kept without a test; p < tau_lo dropped without a test; otherwise the sphere test decides. Tests run are counted. `wrong_drops` counts the visible instances the walk drops.

Tool `nosp_x111_instance_culling` (standalone C++, MSVC, Windows API only: no raylib, no GPU, output `build-variants/x111`). Per view and per round, each arm culls the instance list on the CPU, writes the kept transforms into a buffer reserved once, and the pass repeats `--batch` times (at least 64) per timed sample; the sample is the time per pass. A checksum of the kept transforms is folded into a volatile sink so the writes are observable. The instanced draw is not issued. Arms: `baseline`, `baseline_b` (the A/A twin), `allsend` (reported only), `learned:NAME:TAULO:TAUHI` (a float32 file per mesh and seed from `--probs`), and the two ablations as learned arms. Rounds: warm-up then timed; one std::mt19937 stream seeded by `--order-seed`, redrawn until no arm is timed twice in a row, including across rounds (idea 80's rule). Probability rows are the view index; the tool requires view ids 0..V-1.

Output `PREFIX_instancing.csv`: a `#` header line (`ac_power, cpu, order_seed, warmup, repeats, batch, near, far, aspect, instances, views`), then `view,arm,instances_drawn,tests_run,cull_ns_median,cull_ns_min`. The flow checks the header and columns, requires AC power, and cross-checks the learned counts against the Python reference (tolerance max(2, 0.5 % of I)).

Flow (`scripts/run_flow.py`): stages `source` (pins of idea 96, idea 95, idea 100 and idea 93 code and state files, idea 96's inputs and check, idea 95's prepare and costs, the RTX 3080 check), `tool` (pin, `--self-check`), `data` (per mesh: the scene, every cap row with its direction, the training labels, the constant probs), `train` (per mesh and seed: idea 100's trainer by path, the bands, the timed probabilities; per mesh: the distance probabilities), `timing` (per mesh and seed: the tool, the CSV checks, the reference cross-check, the guards, the wrong drops, the per-view inference time), `score` (per tier: idea 93's pooled statistic, A/A control, ablations, inference against the saving), `summary` (GateSpec, one row per tier, the marks, gate_summary.md). Config `configs/instance_culling.json` with empty `pins`, `source_runs` roots and `tool_sha256`, so the run ends INCOMPLETE until they are filled after a build and a review.

Reuse by path, never copied: idea 96's flow (idea 95's mesh source, the tiers), idea 100's `node_core.camera_features` and `train_nodes` (trainer, split, ONNX inference), idea 93's `pooled_core` (direction sums, joint CI, A/A control), idea 80's order rule, the engine's `gate_spec`.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/111_instance_culling/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x111_instance_culling.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/instance_culling_core.py`, `scripts/run_flow.py`, `configs/instance_culling.json`, `tests/test_instance_culling.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Limits

- The tool is not built (CPU only; a few seconds per run). The flow is wired end to end but has never run: the pins, the source runs and the tool digest are empty, so it ends INCOMPLETE.
- Idea 100's trainer runs on 8 CPU threads: 27 trainings (9 meshes x 3 seeds), each up to 3000 full-batch steps on the training poses, estimated about 0.5 to 1 hour in total on this laptop (not measured).
- The network's inference is timed per view and reported beside the saving; it is not part of the gated statistic. A PASS whose inference exceeds the saving is marked unearned.
- The GPU draw saving (fewer instances in the draw) is reported as instances drawn, not timed.
- The baseline is a per-instance sphere test; a stronger engine baseline (grid or BVH over instances) is not in the gate.
- Correctness is not gated: wrong drops are reported only; the image hole share is not measurable here.
- The look target of idea 100's orbit cameras is assumed to be the rig centre (to check against idea 100's tool before the run).
- Cost estimate: timing about 27 tool runs of a few seconds each plus about 27 x 5 ONNX calls per view, about 5 to 10 minutes; no GPU memory; RAM not measured.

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

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Idea 111 audit (playground/111_instance_culling)**
> 
> **S0 – verdict would be unearned or wrong**
> 1. Statistic cannot measure the claimed effect. Gate = GPU+CPU time of the whole pass. With 1024 instances of 86k–440k-tri meshes each instanced draw is 90M–450M triangles (~50–200 ms), while the thing the learned arm saves is ~1024 sphere tests (~3–5 µs). Ratio ≈ 1.0000 by construction; CI upper < 1 can only come from the learned arm drawing fewer instances. Labels (plan §3 l.29) add depth-buffer occlusion, so the net is trained to drop instances the frustum baseline keeps: a PASS would reward occlusion culling / wrong drops, both "reported only". Fix: either gate on CPU cull time alone with the draw excluded, or give the baseline the same occlusion information; put wrong-drop share in the gate.
> 2. No degenerate-arm guard. Nothing ends INCOMPLETE when tau_lo==tau_hi, when the learned arm tests 0 or all instances, or when drawn counts equal the baseline on every view (instance_culling_core.py, run_flow.py score/summary stubs l.162–171). Add `tests_run` and `instances_drawn` per arm to the CSV check and an INCOMPLETE rule.
> 3. Baseline is not fitted/calibrated on any data; calibration poses for `choose_band` are undefined (plan l.29). If the 64 `split_views` poses (the timing views) are used, that is leakage. Define a separate calibration pose set.
> 
> **S1 – must fix before a run**
> 4. nosp_x111_instance_culling.cpp:237 `const bool far = …` — `<windows.h>` defines `far`/`near` as empty macros; does not compile. Rename `beyondFar`.
> 5. nosp_x111_instance_culling.cpp:94–100 `RowOf` reads `f[r], f[4+r], f[8+r], f[12+r]` from `&m.m0`, but raylib stores `m0,m4,m8,m12` contiguously, so this returns column r, not row r. All six planes are wrong; the self-check will fail (near/far planes). Fix: `out[k] = f[4*r + k]`.
> 6. Four stages are `raise Incomplete` stubs (run_flow.py:148–171); no GPU timer (gpu_ns=-1, rejected by check_csv), no renderer/power header check (`renderer=TODO` l.426; gate requires RTX 3080 check), no `--labels` mode, no trainer wiring, no idea 89 views, no A/A arm. The flow cannot reach a verdict.
> 7. Cost: timing as designed = 9 meshes × 3 seeds × 108 views × 25 rounds × 4 arms × ~0.15 s ≈ 16 h. Reduce instances or cap triangles; gate on cull time (see 1) makes it minutes.
> 8. Timing validity: one draw per CPU sample, no `glFinish`, no GL query (l.406–410); raylib `DrawMeshInstanced` allocates and uploads a fresh instance VBO on every call, so the timed region includes an upload proportional to drawn count. Batch N≥64 passes per sample and wire GL_TIME_ELAPSED as idea 92.
> 9. l.403 `pose.view * I` indexes the probs file by view id without checking `view < poses.size()`; a non-contiguous id reads past the buffer (nullptr for an unmatched name is also dereferenced). Validate ids 0..V-1.
> 
> **S2**
> 10. tests/test_instance_culling.py:49–51 asserts pins and tool_sha256 are empty — fails the moment the run is pinned. Drop or invert.
> 11. Default raylib material shader has no `instanceTransform` attribute; `DrawMeshInstanced` with `LoadMaterialDefault()` (l.358) renders every instance at the identity, so hole/wrong-drop reporting is impossible. Load raylib's instancing shader.
> 12. Config `views: 64` synthetic orbit vs plan's 108 cap views; `quick` uses idea 95's `quick_seeds`, which are idea 95's, not this idea's network seeds.
> 13. Header `#` lines (order seed, power) are written but never parsed by the flow.
> 
> **S3**
> 14. Cube bounding radius is 0.866·scale, not 0.5 (core l.79) — placeholder mesh only.
> 15. near/far 0.1/500 hard-coded in C++ (l.382); Python reference has no shared constant.
> 16. `glu32.lib`, `/external:W0` without `/external:I` in CMakeLists are unneeded.
> 
> **NEEDS REDESIGN** — the gate's statistic is dominated by an instanced draw identical in both arms, so the measured ratio cannot reflect the culling saving and a PASS could only come from wrongly dropped instances; two compile/math bugs and four stub stages on top.

2026-11-13: fixes after the pre-run audit (worker). Owner round 51 answer applied: only the cull pass is timed, the draw is outside the timed region, the gate is REDESIGNED and tagged [ambigious] [need revision].
- S0 1: gate now times the CPU cull pass only; the tool does not issue the draw; labels are frustum-only (no occlusion).
- S0 2: network-must-decide guard (`network_guard`: band collapse, same on every view, keeps or drops everything, no choice, nothing beyond the baseline) and `baseline_guard`; both end BLOCKED in the timing stage, on the CSV columns instances_drawn and tests_run.
- S0 3: calibration poses are a separate set (`split_views` seed 20261114), never the timed views.
- S1 4: the identifiers near and far are gone (windows.h makes them empty macros): the self-check uses `beyondFar`, the options use `zNear` and `zFar`; NOMINMAX before windows.h. A test fails on any bare near or far identifier in the tool.
- S1 5: the tool has its own row-major matrix code (no raylib), with the Python reference's convention; the RowOf bug is gone with raylib.
- S1 6: stubs: timing, score, summary implemented against the new CSV contract; the GPU timer, the labels mode, the OBJ loader and the discrete-GPU exports are removed by design (the draw is outside the timed region); train stays a stub with a reason (trainer not wired).
- S1 7: cost: about 2 to 5 minutes of timing, no GPU memory; the trainer's time is not estimated.
- S1 8: batched samples (at least 64 passes per timed sample); no GPU query needed.
- S1 9: probability rows are checked: view ids must be 0..V-1 in order (tool and flow).
- S2 10: the pin-empty test is dropped; tests check the redesigned behaviour.
- S2 11: no raylib draw, so no default shader issue (the draw is not issued).
- S2 12: 64 timed poses, 64 calibration poses (another seed); the quick mode uses this idea's repeats.
- S2 13: the tool's `#` header is parsed and checked by the flow (AC power, instances, views).
- S3 14: radius is sqrt(3)/2 scale (unit cube's bounding sphere), documented.
- S3 15: near, far and aspect are passed on the command line from the config; one source of truth.
- S3 16: CMake no longer links raylib, glu32 or the external flags.
- Gate sentence changed (see section 2). Ambiguous items for the owner: the tier meaning (the pass does not depend on the mesh), the untimed network inference, the untimed GPU draw saving.
- Open: the train stage (idea 100's trainer), idea 89's cap views, the joint CI still in this idea's numpy version (idea 93's core not read here), the build (CMake/MSVC not run), the tool pin.

2026-11-13: wiring round (worker, coordinator's request). Done without build or run.
- Item 1, train stage: idea 100's `node_core` and `train_nodes` loaded by path (as idea 101 and idea 103 do); per mesh and seed `train_node_net` on idea 79's training poses (features `camera_features`, labels = frustum visibility of the mesh's own scene), the band on the held-out far tenth (as idea 100), the timed probabilities as float32 files. No stub remains in the train stage.
- Item 2, held-out cap views: the evaluated views are idea 96's `cap_far_rows` per mesh (idea 89's held-out far cap views), in the shared cap-direction order so the joint bootstrap aligns across meshes. The synthetic orbit and the synthetic calibration poses are removed.
- Item 3, per-mesh scenes: each mesh's 1024 instances are placed from its own rig centre and unit radius with a per-mesh seed (`mesh_seed`); the three meshes of a tier are now three different measurements. The gate sentence says so.
- Band and distance ablation now come from idea 79's held-out far training poses, not the orbit.
- Config: `source_runs` now name idea 95's root too; pins unchanged (empty).
- Tests updated (scene bounds, per-mesh seeds, shared directions); the gate test checks the new sentence in the plan.
- Open: pins and roots empty (INCOMPLETE); tool not built; the rig-centre look target to check against idea 100's tool; the trainer's time is an estimate; the joint CI still this idea's numpy version.

2026-11-13: re-audit fixes (worker, coordinator's round). Done without build or run.
- S1-1: all cap rows kept (three far shells per direction); per-view cull times pooled per direction with idea 93's `direction_sums` before the joint CI; the joint CI, worst seed and A/A control are idea 93's `pooled_median_ci` and `pooled_control` (loaded by path); the bootstrap draws follow idea 56's rule (seed 20261109).
- S1-2: the "drawn counts equal the baseline's" rule is removed from `network_guard`; "every instance tested on every view" covers no-decision.
- S1-3: the network's inference is timed per view (warm-up, median of 5 calls) and reported as inference_ns beside the cull-time gap (baseline minus learned); a PASS whose inference exceeds the gap is marked "unearned as a saving" in the summary (verdict unchanged).
- S2-4: ablation ratios per tier use the worst seed per mesh (pooled core).
- S2-5: an ablation at least as fast as the baseline (ratio <= 1) is marked unearned in the summary.
- S2-6: wrong-drop share (visible instances the walk drops) computed and reported; the hole share is stated as not measurable (no image).
- S3-7: the distance band uses the same held poses and seed as that seed's network; documented here and in the flow.
- S3-8: a kept-transform checksum is folded into the timing sink in the tool.
- S3-9: idea 93's pooled_core is loaded by path; the core's own joint CI is removed.
- Gate sentence updated (cap rows pooled per direction; inference reported beside the saving). Tags unchanged.
- Open: pins and roots empty (INCOMPLETE); tool not built; rig-centre look target to check against idea 100's tool; trainer time is an estimate.

2026-11-14: unearned fix (open item from the last audit): an ablation is marked unearned when it is at least as fast as the learned arm (the gate's worst-seed ratio), not when it is at least as fast as the baseline (`run_flow.py` score stage); 64 pure tests pass; not built or run.

2026-11-15 (main session): built into build-variants/x111 with the discrete-GPU exports added; the config's source roots were empty: set to idea 96's and idea 95's full and quick runs, pins filled (9); --self-check ok; 64 tests pass. Quick run (never a verdict): every stage through timing ran on the RTX 3080; the score stage has no quick tier (INCOMPLETE: 'tier T100k has 0 meshes measured'), expected for a quick run. Full run next (plan: minutes).

2026-11-15: PASS 2026-11-15 (full run, hardware record VALID): CPU cull pass, learned / baseline (pooled, worst seed) 0.3878 (CI upper 0.3933) at T100k, 0.3878 (0.3926) at T250k, 0.3924 (0.3967) at T500k, about 61 % faster than the baseline cull; the constant (1.32-1.36) and distance (1.32-1.35) ablations are slower than the baseline, so the PASS is earned against them; but it is marked UNEARNED AS A SAVING in every tier: the network's inference costs about 4.3 ms per pass over the views against a cull-time gap of about 0.31 ms (inference about 14 x the saving), so end to end it is a net loss; the gate times the cull pass only, as declared. Wrong-drop share (visible instances dropped) 1.4 %; pooled A/A 0.9994-1.0000, half-width 0.05-0.09 %.
