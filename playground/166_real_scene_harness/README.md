# 166 Real scene harness: many instances, one camera walk, the per-object baselines

**Status (2026-11-19).** Built: the scene layout, the camera paths, the scene text files, the native tool (steps 1 to
4 below), the flow (`scripts/run_flow.py`, stages source, tool, scene, paths, estimate, timing, score, summary) and the
launcher. Not run yet: no quick run and no full run exist, so there is no full-run estimate and no gate decision. A
hand-run of the tool (short, indicative) and its selfchecks are reported below. The gate is PROPOSED, not declared.

**Family:** the harness (root: a new test set). **Plan:** `.ignore/implementation/plan_real_scene_harness.md`.
**Variants:** 167 to 170 (plan section 4) run on this scene.

## What the scene is

Many copies of the nine merged meshes of idea 95 (`T100k_1..3`, `T250k_1..3`, `T500k_1..3`), placed once per size:

| size | objects | triangles (about) |
|---|---:|---:|
| S10 | 10 | 2.26 M |
| S40 | 40 | 9.17 M |
| S160 | 160 | 38.1 M |

The layout is seeded (seed 20261119): per object the mesh, a 4 x 4 transform, a bounding sphere and boxes. Objects
sit on a grid (2 x 5, 4 x 10, 8 x 20) with a seeded jitter and yaw about the up axis; no two bounding spheres overlap.
Each size is pinned by sha256. The random draws use a SHA-256 counter stream (`scripts/seeded.py`), as idea 163 does.

Camera paths: nine per size, 600 frames each: four walk-through mixes (slow turns, 1-degree orbits, jump runs), two
slow-only (orbits at 0.125 degrees per frame), two fast-only (1-degree orbits, a teleport every 16 frames), and one
in-place turn. Every frame stays in the walk area and outside every object's sphere (0.2 R); teleports are 2 R clear.

## The arms (exact)

- `draw_all`: every object, one draw call per object with its model matrix. No decision.
- `obj_frustum`: each object's world box against the six frustum planes on the CPU (the positive-vertex test); the kept
  objects are drawn. The host decision time counts in the frame.
- `obj_frustum_pyr`: the frustum test, then, for each object that was drawn in the previous frame, a test of its box
  against a max-depth pyramid. The pyramid is built on the GPU (the 149 pyramid pass, 4 levels, base 512 x 512) from the
  arm's OWN depth buffer of the previous frame, then read back to the CPU (`glGetTexImage`) every frame. The box is
  hidden when its nearest corner depth is greater than the largest stored depth over its screen rectangle (plus
  1e-5). An object NOT drawn in the previous frame is never tested, so a newly visible object is drawn. Each sample
  starts with no history (its first frame draws the whole frustum). The pyramid build, the readback and the tests are
  counted in the frame. The test is not reprojected: a camera move between frames can make it drop an object.
- `obj_frustum_pyr_b`: the same code with its own buffers (the A/A twin). It runs adjacent to its twin in each round,
  its order alternating from round to round.

Frame rule: `draw_all` and `obj_frustum`: max(GPU, submit) + decide. The pyramid arms: max(GPU, submit + decide),
because their decisions are interleaved with the submits (the readback waits for the GPU).

## Selfchecks (numbers from this session)

- `--mode selfcheck` (the copied 149 tool, unchanged): ok on the RTX 3080, GL 4.3.
- `--mode scene_selfcheck`: one identity object draws 6 primitives in the whole-mesh arm and 6 in the scene arm
  (GL_PRIMITIVES_GENERATED). Frustum: 200 poses x 40 boxes, 0 differences from an independent corner-based reference;
  0 boxes with a sampled inside point dropped.
- `--mode pyr_selfcheck --scene S10 --path <path> --frames 300` (512 x 512, untimed reference: a depth prepass, then one
  occlusion query per object at EQUAL depth): wrongly dropped object-frames, by path:

| path | object-frames visible in the reference | wrongly dropped by the pyramid arm |
|---|---:|---:|
| mix_1 | 1030 | 0 |
| slow_5 | 0 | 0 |
| fast_7 | 379 | 0 |
| inplace_9 | 489 | 0 |

The twin kept the same objects in every frame of every check. Two caveats the main session must weigh: (1) slow_5
sees no object at all in its first 300 frames, so the slow set is empty as a test on S10 (a path-design issue: its
orbit centres are free space); (2) the check is one resolution and 300 frames; S40 and S160 were not checked.

## Indicative timing (one short call, NOT a benchmark)

S10, mix_1, 128 frames per sample, 2 warm-up and 6 timed rounds, RTX 3080: draw_all about 192 us per frame (10 objects,
2.26 M triangles), obj_frustum about 60 us (2.6 objects kept), each pyramid arm about 640 us. The pyramid arms are
dominated by the per-frame readback and the sync it forces; that cost is real under this scheme.

## The flow

`run_all.bat` (integrity check first, then `scripts/run_flow.py`). Quick mode: S10, the mix and slow sets (paths
mix_1 and slow_5), seed 1337, 25 rounds (5 warm-up). Full mode: S10, S40, S160; four sets; every path; seeds 1337,
2024, 7 (the round order); 25 rounds. The estimate stage refuses a full run without a measured rate (the quick
run's `quick_rates.json`), applies the shrink order when the estimate is over 180 minutes (S160 rounds 10 then 5,
then S160 paths, then S160 frames 16) and prints what it did. The rate for another size is the quick rate times the
triangle ratio (rough: an upper bound for the culling arms). Score: ratios against draw_all, bootstrap 95 % ranges over
paths (counter-based, 10,000 resamples), the A/A control per size, objects and triangles drawn, shares removed,
rows missing, the strongest baseline per size. Guards (renderer, scene objects and triangles) go through
`tools/runq/guard_report.py`. Gate: MEASUREMENT, usable when, for every scene size, the A/A control is within
0.25 % of 1 with a half-width of at most 0.5 % and every row is present.

## Native tool (`cpp/`)

A copy of idea 149's tool source (`playground/149_gpu_resident_visibility/cpp/`, frozen, read and copied only) under
the binary name `nosp_x166_scene_harness`, built into `build-variants/x166`. Added: the scene mode (before the closing
namespace line of `src/nosp_x166_scene_harness.cpp`), the pyramid arms, the selfchecks; the loader gained
`DeleteQueries` and `GetTexImage`. The existing modes are unchanged. The frozen 149 binary is pinned in the config.

Options: `--mode scene --scene S10.scene.txt --path S10.<path>.path.txt --arms draw_all,obj_frustum,obj_frustum_pyr,obj_frustum_pyr_b --frames N --warmup W --repeats R --order-seed S --out OUT.csv [--width W --height H --allow-battery]`.
`--mode scene_selfcheck`; `--mode pyr_selfcheck --scene F --path F [--frames N]`. A variant adds an arm name in
`DecideKept` (its kept list) and its own draw code in the scene section.

## Files

- `scripts/scene_layout.py`, `scripts/camera_paths.py`, `scripts/seeded.py`, `scripts/make_scene.py`, `scripts/scene_text.py`.
- `scripts/flow_math.py`: bootstrap, medians, the A/A control, shares, the estimate and the shrink order.
- `scripts/run_flow.py`: the flow on the shared pipeline. `scripts/cpu_network_rule.py`: copied from idea 163 (no network).
- `configs/real_scene_harness.json`: the pool, seeds, timing settings, pins (`pin_config.py`, including the tool).
- `tests/`: 37 tests (layout, paths, flow arithmetic).
- `cpp/`: the native tool. `run_all.bat`: the launcher.

## Verify

```
tools/training/.venv/Scripts/python.exe -m pytest playground/166_real_scene_harness/tests -q
tools/training/.venv/Scripts/python.exe .ignore/context/tools/pin_config.py playground/166_real_scene_harness/configs/real_scene_harness.json --check
tools/training/.venv/Scripts/python.exe playground/_shared/integrity.py --static 166_real_scene_harness
build-variants\x166\bin\nosp_x166_scene_harness.exe --mode scene_selfcheck
```
