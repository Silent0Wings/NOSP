# 166 Real scene harness: many instances, one camera walk, the per-object baselines

**Status (2026-11-19).** Built: the scene layout, the camera paths (rebuilt: the camera looks into the scene), the scene
text files, the native tool (steps 1 to 4 below, the pyramid arm rebuilt on the GPU), the flow
(`scripts/run_flow.py`: source, tool, scene, paths, estimate, timing, score, summary) and the launcher. Not run by the
author: the quick run and the full run belong to the main session. The gate is PROPOSED, not declared.

**Family:** the harness (root: a new test set). **Plan:** `.ignore/implementation/plan_real_scene_harness.md`.
**Variants:** 167 to 170 (plan section 4) run on this scene.

## What the scene is

Many copies of the nine merged meshes of idea 95 (`T100k_1..3`, `T250k_1..3`, `T500k_1..3`), placed once per size:

| size | objects | triangles (about) |
|---|---:|---:|
| S10 | 10 | 2.26 M |
| S40 | 40 | 9.17 M |
| S160 | 160 | 38.1 M |

The layout is seeded (seed 20261119): per object the mesh, a 4 x 4 transform, a bounding sphere and boxes. Objects sit
on a grid (2 x 5, 4 x 10, 8 x 20) with a seeded jitter and yaw about the up axis; no two bounding spheres overlap. Each
size is pinned by sha256. The random draws use a SHA-256 counter stream (`scripts/seeded.py`), as idea 163 does.

## Camera paths (rebuilt 2026-11-19)

Nine per size, 600 frames each. The eye walks between and around the objects (waypoints outside every bounding sphere
by 0.2 R, inside the walk area) at 0.01 R per frame. The view is level and turns towards a look-at target: one of the
eight object centres nearest in angle to the current view; it changes every 60 frames, or when it leaves a 20-degree
cone, so the view stays on the scene. The turn is rate-limited: 0.25 degree per frame in the mix's slow blocks,
1 degree per frame in its turn blocks, 0.125 in the slow set, 1 in the fast set and the in-place set. Jumps: the mix has
three jump blocks (a teleport every 16 frames); the fast set teleports every 16 frames and faces the camera at a seeded
object on each jump; the slow and in-place sets have no jumps. The in-place eye stands in the walk margin, outside the
object box, and the view turns in from there.

Shares in view (sphere against the 45-degree frustum, the tool's near and far planes; mean over all frames of a set;
share of frames with no object in view). Owner's limits: mean 25 to 70 %, no more than 5 % empty frames:

| size | mix | slow | fast | in place |
|---|---|---|---|---|
| S10 | 57.9 % (0 %) | 27.8 % (0 %) | 58.7 % (0 %) | **19.6 % (2.3 %)** |
| S40 | 44.3 % (0 %) | 39.8 % (0 %) | 39.8 % (0 %) | 40.5 % (0 %) |
| S160 | 33.5 % (0 %) | **18.9 % (0 %)** | 31.5 % (0 %) | 30.6 % (0 %) |

Two combinations miss the 25 % floor: S10 in place (19.6 %) and S160 slow (18.9 %). They are reported, not tuned. The
test `test_real_scene_shares_meet_the_owner_limits_strict` is an expected failure with that reason.

## The arms (exact)

- `draw_all`: every object, one draw call per object with its model matrix. No decision.
- `obj_frustum`: each object's world box against the six frustum planes on the CPU (the positive-vertex test); the kept
  objects are drawn. The host decision time counts in the frame.
- `obj_frustum_pyr` (GPU; the twin `obj_frustum_pyr_b` is the same code with its own buffers). NOTHING is read back in
  the timed path. Per frame: (1) the max-depth pyramid (4 levels, base 512 x 512, the 149 pyramid pass) of the arm's own
  depth buffer as it stands, i.e. the depth drawn in the previous frame (a sample starts with the depth cleared, so
  nothing is hidden); (2) a compute pass, one thread per object: the world box against the six frustum planes, then,
  for an object inside, the box against the pyramid over its screen rectangle (hidden when its nearest corner depth
  exceeds the largest stored depth in the covering texels by more than 1e-5); the pass writes the object's indirect
  command (index count 3 x triangles when drawn, 0 when not); (3) one multi-draw indirect of all objects, each object's
  model matrix read by `gl_BaseInstanceARB` from a shader storage buffer (the nine meshes share one vertex and one index
  buffer, with base vertices). The arm's depth receives the drawn objects. Rule for newly visible objects: none. Every
  object inside the frustum is tested. The test uses the previous frame's depth, which is not conservative under camera
  motion; the untimed reference reports the object-frames it drops. Visible-object and triangle counts are summed by
  atomics in the compute pass and read after the timer query.
- `obj_frustum_pyr_b`: the twin. It runs adjacent to its partner in each round, its order alternating from round to round.

Frame rule (every arm): max(GPU, submit) + decide. For the pyramid arms the decide part is the view-projection matrix
only: nothing waits on the GPU on the host.

## Selfchecks (this session)

- `--mode selfcheck` (the copied 149 tool, unchanged): ok on the RTX 3080, GL 4.3.
- `--mode scene_selfcheck`: one identity object draws 6 primitives in the whole-mesh arm and 6 in the scene arm
  (GL_PRIMITIVES_GENERATED). Frustum (CPU): 200 poses x 40 boxes, 0 differences from an independent corner-based
  reference; 0 boxes with a sampled inside point dropped.
- `--mode pyr_selfcheck --scene <size>.scene.txt --path <path>.path.txt --frames 300` (512 x 512; untimed reference: a
  depth prepass, then one occlusion query per object at EQUAL depth; the arm's kept objects are read from its indirect
  commands after each frame):

| size | path | object-frames visible in the reference | wrongly dropped by the GPU arm | twin differences |
|---|---|---:|---:|---:|
| S10 | mix_1 | 1274 | 0 | 0 |
| S10 | slow_5 | 651 | 0 | 0 |
| S10 | fast_7 | 1682 | 0 | 0 |
| S10 | inplace_9 | 539 | 0 | 0 |
| S40 | mix_1 | 7376 | 0 | 0 |

These checks compare drawn flags with the reference, not pixels. The GPU frustum agrees with the CPU frustum on the
indicative call (5.41 objects drawn in both arms).

## Indicative timing (one short call, NOT a benchmark)

S10, mix_1, 128 frames per sample, 2 warm-up and 8 timed rounds, RTX 3080: draw_all about 215 us per frame (10 objects,
2.26 M triangles); obj_frustum (CPU frustum, CPU kept list) about 127 us (5.41 objects drawn); obj_frustum_pyr (GPU
frustum and pyramid) about 188 us, its twin about 188 us. The GPU arm costs about 60 us more than obj_frustum: the
pyramid build, the cull dispatch, the full memory barriers and the GPU test. It is not optimised, and it is not a few
microseconds. In this window the pyramid removed no object (5.41 both).

## The flow

`run_all.bat` (integrity check first, then `scripts/run_flow.py`). Quick mode: S10, all four mix paths and both slow
paths, seed 1337, 25 rounds (5 warm-up), 128 frames per sample (about 27 ms). Full mode: S10, S40, S160; four sets; every
path; seeds 1337, 2024, 7 (the round order); 25 rounds. Within each round the twin pair runs adjacent, alternating.
The estimate stage refuses a full run without a measured rate (the quick run's `quick_rates.json`), applies the shrink
order when the estimate is over 180 minutes (S160 rounds 10 then 5, then S160 paths, then S160 frames 16) and prints
what it did. The quick summary always writes its rates and a full-run projection over every arm, size, set, path and
seed (`estimate_projection.json`). The rate for another size is the quick rate times the triangle ratio (rough: an upper
bound for the culling arms). Score: ratios against draw_all, bootstrap 95 % ranges over paths (counter-based, 10,000
resamples), the A/A control per size, objects and triangles drawn, shares removed, rows missing, the strongest baseline
per size, the wrongly dropped counts. Guards (renderer, scene objects and triangles) go through
`tools/runq/guard_report.py`. Gate: MEASUREMENT, usable when, for every scene size, the A/A control is within 0.25 % of
1 with a half-width of at most 0.5 % and every row is present.

## Native tool (`cpp/`)

A copy of idea 149's tool source (`playground/149_gpu_resident_visibility/cpp/`, frozen, read and copied only) under the
binary name `nosp_x166_scene_harness`, built into `build-variants/x166`. Added: the scene mode, the GPU pyramid arms, the
selfchecks (in `src/nosp_x166_scene_harness.cpp`, before the closing namespace line); the loader gained `DeleteQueries`,
`GetTexImage` (unused now), and the existing buffer calls. The existing modes are unchanged. The frozen 149 binary is
pinned in the config.

Options: `--mode scene --scene S10.scene.txt --path S10.<path>.path.txt --arms draw_all,obj_frustum,obj_frustum_pyr,obj_frustum_pyr_b --frames N --warmup W --repeats R --order-seed S --out OUT.csv [--width W --height H --allow-battery]`.
`--mode scene_selfcheck`; `--mode pyr_selfcheck --scene F --path F [--frames N]`. A variant adds an arm name in
`DecideKept` (its kept list) or a GPU arm in the scene section.

## Files

- `scripts/scene_layout.py`, `scripts/camera_paths.py`, `scripts/seeded.py`, `scripts/make_scene.py`, `scripts/scene_text.py`.
- `scripts/flow_math.py`: bootstrap, medians, the A/A control, shares, the estimate and the shrink order.
- `scripts/run_flow.py`: the flow on the shared pipeline. `scripts/cpu_network_rule.py`: copied from idea 163 (no network).
- `configs/real_scene_harness.json`: the pool, seeds, timing settings, pins (`pin_config.py`, including the tool).
- `tests/`: layout, path, share and flow arithmetic tests (40 pass, 1 expected failure).
- `cpp/`: the native tool. `run_all.bat`: the launcher.

## Verify

```
tools/training/.venv/Scripts/python.exe -m pytest playground/166_real_scene_harness/tests -q
tools/training/.venv/Scripts/python.exe .ignore/context/tools/pin_config.py playground/166_real_scene_harness/configs/real_scene_harness.json --check
tools/training/.venv/Scripts/python.exe playground/_shared/integrity.py --static 166_real_scene_harness
build-variants\x166\bin\nosp_x166_scene_harness.exe --mode scene_selfcheck
```
