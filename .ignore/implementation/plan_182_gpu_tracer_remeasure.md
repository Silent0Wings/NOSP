# Plan: idea 182, a GPU compute-shader tracer for our own trees + the tree winners re-measured on the GPU

Date: 2026-11-25. Status: PLAN ONLY. Nothing built, nothing run. Gate PROPOSED, not confirmed.
Folder (to create at build time): `playground/182_gpu_tracer_remeasure/`. Outputs: `playground/_output/182_gpu_tracer_remeasure/`.
Tool: `nosp_x182_gpu_trace`, built into `build-variants/x182/`. A measurement idea: no winner is edited or re-judged.
Build order: 182 first. Idea 181 (orientation trees) calls this tool and does not copy the tracer.
Plain English. Every time below is an estimate until the quick run measures it.

## Goal

Owner, 2026-11-25: camera rays belong on the GPU, where the picture is made. Hardware ray tracing builds its own hidden
tree, so our trees can only run on the GPU through our own compute-shader traversal. This idea builds that traversal, proves
it gives the CPU tracer's picture, then traces each tree winner's trees on it and says, per winner, whether the recorded gain
holds on the GPU, shrinks, or reverses.

## Premise check (read in the repo, 2026-11-25)

Every tree winner was measured on the CPU. None was measured on the GPU. None gates on build time.

| winner | what its gate measured | device | tracing tool | source |
|---|---|---|---|---|
| 09 | counted cost (1.0 x box tests + 1.2 x triangle tests), depth-2 model / depth-2 heuristic, bunny | CPU | `nosp_recursive_eval` | `winning_ideas/09_.../README.md:58-64`, `GRADUATION.md:11` |
| 59 | the same, 1024 views (confirms 09) | CPU | 09's tool, called | `winning_ideas/59_.../GRADUATION.md:8,11` |
| 47 | counted cost, fixed root + node-wise below (H1) / fully node-wise (H0) and / heuristic; SAH below | CPU | `nosp_pred_eval` tree mode | `winning_ideas/47_.../README.md:53,68-69` |
| 61 | the same, 1024 views (confirms 47) | CPU | 47's tools, called | `winning_ideas/61_.../GRADUATION.md:8,11` |
| 56 | counted cost, classifier's root plane / SAH (0.2 to 0.5 % better) | CPU | `nosp_pred_eval` root mode | `winning_ideas/56_.../README.md:25,72,108` |
| 62 | the same on fresh ray jitters (confirms 56) | CPU | its own `rjr_scorer` | `winning_ideas/62_.../README.md:25,47` |
| 14 | structural: 7 of 10 structures counted and a report written; counted cost per view | CPU | `nosp_structsel` (`StructureSelector.cpp:134`) | `winning_ideas/14_.../README.md:15,73` |
| 75 | counted cost, per-view root-plane pick / default SAH, 9 meshes; "Nothing is timed" | CPU | `nosp_x75_root_bvh` (line 313) | `winning_ideas/75_.../README.md:38,60,66` |
| 81 | CPU wall time, one thread, median of timed passes, pick / default SAH, 26 meshes | CPU | idea 80's `nosp_x80_timer` | `playground/80_root_bvh_retime/cpp/src/nosp_x80_timer.cpp:21,34,900` |

Side facts: idea 58 timed 56's trees on the CPU and found no wall-clock gain (`winning_ideas/56_.../README.md:108`). Idea 178
measured ray traversal at 95.9 % of a path's time, one thread, counted traversal (its quick decision report, lines 15 and 25).

Is there a GPU tracer in the repo? No.
- No shader in `src/`, `playground/` or `winning_ideas/` walks a tree or tests a ray (searched every `.comp`, `.glsl`,
  `.frag` for bvh, traverse, intersect, ray direction). The compute shaders that exist (149, 160, 165, 179, 180) cull parts.
- Idea 176 (`ray_scene_shadow_count`) is CPU only, count only, at rest (`playground/176_.../README.md:17,36`).
- The vendored tinybvh header has GPU node layouts (`BVH_GPU`, `BVH4_GPU`, `BVH8_CWBVH`, `external/tinybvh/tiny_bvh.h:397-403`)
  and a builder with spatial splits (`BuildHQ`, lines 65 and 181), but the GPU traversal code (tinybvh's OpenCL files) was not
  vendored: only 6 headers are in `external/tinybvh/`. Licences: tinybvh MIT, madmann91/bvh MIT (`external/dependency.md:16,19`).
- Idea 86 timed tinybvh's 8-wide tree on the CPU only (0.23 to 0.40 x the default SAH).

## Design of the tracer

Input: any binary `CountedTree` (`include/nosp/spatial/CountedTree.hpp:47-66`: 40-byte nodes in preorder, a triangle-id list).
The tool links the prebuilt `build/nosp_core.lib` (as idea 75's tool does) and never edits the engine.

- Node layout on the GPU (arm `n32`, the default): 32 bytes, box min + first child or first triangle, box max + count. The
  two children sit side by side, so one index reaches both. Triangles: one shared buffer of 3 corners (48 bytes with padding)
  plus the tree's id list. Ids are kept, so several trees can share one triangle buffer (181 needs this).
- Arm `n64` (reported): each node stores both children's boxes (the Aila-Laine layout, tinybvh's `BVH_GPU`), one fetch per step.
- Arm `wide4` (reported, optional, last): the binary tree collapsed to 4 children per node (converted by tinybvh, by call).
- Traversal: front to back, closest hit, a fixed 32-entry stack in the shader. The near child is chosen exactly as the CPU
  kernel does (`NearIsFirstChild`, the node's axis and the ray's sign, `CountedTree.hpp:99-105`). A stackless arm (restart
  trail) is reported only if the stack shows up in the cost breakdown.
- Rays: primary rays first, made in the shader from the camera (no ray upload). Output: triangle id and distance per pixel
  into an image. A shading pass (flat normal colour) exists for screenshots and is not timed.
- Counting mode (a second shader build, never timed): box tests and triangle tests per pixel, summed on the GPU.
- Sizes: the winners' 64 x 64 grid (for the exact check) and 1920 x 1080 (the timed size). At 4,096 rays a dispatch's fixed
  cost (several microseconds) would hide the trees, so 64 x 64 times are reported, not used for the verdict table.

Checks before any timing (small cases, seconds):
1. Same picture as the CPU: triangle id per pixel equal to `TraverseCountedTree<true>` on bunny and dragon_res4, 3 trees
   (default SAH, plain bvh-index, one joined tree), 12 views, 64 x 64. Distance equal within 1 float step. Ties listed.
2. Same counts: box and triangle test totals equal to the CPU counted kernel on the same cases (`precise` maths in the shader).
3. Every triangle appears once; parent boxes hold child boxes (the CPU validator, by call) before upload.
4. `n64` and `wide4` give the same picture as `n32`.

## What is reused

By copy into the new folder (never edited in place):
- GL plumbing from winner 149 (`winning_ideas/149_gpu_resident_visibility/cpp/src/x149_gl.hpp`, `.cpp`): context, shader
  build, buffers, timer queries, as ideas 179 and 180 copied it.
- Winner 75's joining code (`winning_ideas/75_.../cpp/src/nosp_x75_root_bvh.cpp`: classify, build both sides with
  `BuildCountedBvhIndex`, join under the root plane), to rebuild its trees. No winner stores its trees on disk; they store
  costs, picks and model answers. So every tree is rebuilt the winner's way and proved equal by its recorded counted cost.
- Idea 80's rules for fair timing (`retime_core.py`: shuffled arm order, no tree timed twice in a row, A/A control), pinned.
By call or read only (pinned sha256):
- Engine builders through `nosp_core.lib`: `BuildCountedSahTree`, `BuildCountedBvhIndex`, the split-constrained builder.
- Recorded inputs: 75's `x75_costs.bin` and `x75_plain.csv`, idea 80's `picks.npz`, idea 72's and 78's poses and meshes,
  56's picks and 62's jittered grids, 47's and 09's recorded predictions (hierarchy files), 14's sidecar `structures.nospstruct`.
- tinybvh (MIT, vendored) for the `wide4` conversion and as the outside reference tree.

## What is feasible per winner

| winner | on the GPU tracer | note |
|---|---|---|
| 75 / 81 | YES, in full. The pick, default SAH, plain bvh-index, A/A, on 81's 26 meshes and 216 held-out views each | the strongest claim; first to run |
| 56 / 62 | YES. Classifier root + SAH below, SAH, best constant plane | recorded gain 0.2 to 0.5 %: likely inside GPU noise; reported with its range |
| 47 / 61 | YES. H1, H0, heuristic, SAH, all with SAH below as `nosp_pred_eval` scores them | H1 / SAH was 1.01 on the CPU count; shown beside |
| 09 / 59 | PARTLY. The gate's tree stops at depth 2 (4 leaves of about 1,200 bunny triangles). Traced as recorded, and with SAH below | a 2-level tree is not a renderer's tree; the "SAH below" row is the useful one |
| 14 | PARTLY. Only the binary-tree entrants (`flatbvh-sah`, `bvh-index`, `tinybvh`, `nosp-oracle`) | grid, R-tree and oriented boxes need other shaders: out of scope, said so |

Not measured here: build time (no gate claims it); the cost of building 153 trees per mesh (75's "not charged" row, repeated).
Tree choice at run time: all picked trees stay resident in one buffer, a switch is one offset change; measured and reported.
If 153 trees do not fit in 8 GB for a mesh, idea 83's 8-tree library is used for that mesh and the row says so.

## New files (all inside `playground/182_gpu_tracer_remeasure/`)

- `README.md`, `run_all.bat`, `configs/gate.yaml` (status: PROPOSED), `configs/remeasure.json` (winners, inputs, pins)
- `cpp/` (`nosp_x182_gpu_trace.cpp`, `x182_layout.hpp`, `x182_rebuild.hpp`, copied GL files, `shaders/trace.comp`,
  `shaders/trace_count.comp`, `shaders/shade.frag`); modes `--self-check`, `--verify`, `--time`, `--count`, `--shot`
- `scripts/run_flow.py`, `scripts/rebuild_rule.py` (which trees per winner, parity targets), `scripts/timing_rule.py`,
  `scripts/report.py` (ratios, ranges, cost breakdown, verdict table), `scripts/gate_math.py`
- `tests/` (layout round trip, parity targets, verdict-table rules on made-up numbers, pins, static integrity)

## Steps

1. Tool skeleton, GL copy, node layout and upload; the four checks above on bunny. Stop here if the picture differs.
2. Timing mode: warm-up, one GL timer query per dispatch, shuffled arms, A/A control; p50, p95, p99 per arm and view.
3. Rebuild per winner, cheapest first (75/81, 56/62, 47/61, 09/59, 14). Each rebuilt tree must reproduce the winner's recorded
   counted cost on the recorded views (within 1e-6, as 75's own parity rule). A tree that fails is not timed; the row says why.
4. Cost breakdown per arm: box tests and triangle tests (counting mode), node and triangle buffer sizes, upload time, tree
   switch time, CPU time of the pick, GPU time per megaray. Mandatory in the report.
5. `n64` and `wide4` arms. Reported columns only.
6. Flow, tests, pins, README, screenshots stage. Stop: runs are queued for the owner's OK.

## Fair timing rules

- RTX 3080 laptop GPU (8 GB), AC power, else INCOMPLETE. Quiet machine; no git, agents or session turns during timing (a
  silent watcher only). Cooldown: 50 minutes idle after about 2 h of heavy GPU work, skipped when the GPU is below 47 C.
- Per view: 5 warm-up rounds, 20 timed rounds, one dispatch per arm per round, arm order shuffled, no tree twice in a row.
  `glFinish` before each query starts; the timer query brackets the trace dispatch only; read-back outside the timed part.
- Statistic: median per view and arm; pooled median per mesh; ratio with a 95 % bootstrap range over whole directions.
- A/A control (two separate copies of the default SAH tree) within 0.25 % of 1, half-width at most 0.5 %, else INCOMPLETE.
- Every run has a timeout (about 2 x the estimate) and a stall watch; the watcher re-arms on expiry.

## Report and verdict table

Per winner and mesh: recorded ratio (cost or CPU time, from the winner's own record, untouched) beside the GPU frame-time
ratio with its range, at 1080p; 64 x 64 beside it. Then one plain table, one row per winner:
- "holds": the GPU ratio's upper end is below 1. "shrinks": it holds, but the gain is under half the recorded one.
- "gone": the range contains 1. "reverses": the lower end is above 1. "not feasible": with the reason.
Screenshots: every arm on 3 views per mesh class, shaded, plus a difference image against the CPU picture; read before accepting.

## Training and inference: where, and time estimates

| piece | device | estimate |
|---|---|---|
| training | none | 0 |
| winners' models | not re-run where the picks or predictions are recorded; else the winner's tool, called unchanged | minutes, untimed |
| tree build and upload | CPU build, one upload per tree, outside the timed part | reported per tree |
| tree pick (75/81) | CPU, recorded picks replayed; the lookup time is idea 83's measured figure, quoted | under 1 microsecond |
| trace | GPU compute | rough guess 0.3 to 3 ms per 1080p frame at 5k to 1M triangles |

## Quick and full runs (not started; queued for the owner)

- Quick (`run_all.bat --quick`, about 10 min, timeout 20 min, stall watch 5 min): bunny and dragon_res4, winner 75's arms, 12
  views, checks 1 to 4, 5 timed rounds, screenshots. Wiring and the full-run estimate. Never a verdict.
- Full (`run_all.bat`, rough estimate 2 to 3 h: about 1.5 h of CPU tree rebuilding, about 40 min of GPU timing for 26 meshes
  x 216 views x 4 arms x 25 rounds, the other winners about 20 min; timeout 2 x the quick run's projection, stall watch 10
  min). One cooldown if the GPU part passes 2 h.

## Proposed gate (PROPOSED; the owner picks one)

- (A) RECOMMENDED: "Measurement only". No pass or fail. The run is VALID when the four picture checks pass, every timed tree
  reproduced its winner's recorded cost, and the A/A control is clean; else INCOMPLETE. The verdict table is the result.
- (B) "Tracer proven". PASS when the tracer gives the CPU picture on every check case and the A/A control is clean on every
  mesh. The winners' table is reported beside it.
- (C) "The root-split gain holds on the GPU". (B), and on at least 20 of 81's 26 meshes the pick / default SAH GPU frame-time
  ratio has its upper end below 1. The other winners are reported only.
- (D) "The family holds". (C), and 56/62 and 47/61 also have their upper end below 1.

Why (A): the question is "what happens on the GPU", and the winners' verdicts stay as recorded. A gate on a winner's GPU
ratio would be a new claim; the owner can declare it after seeing the table.

## Risks

- Wrong model, thin data, slow format, CPU inference (the four sources): no model is trained or run in a timed path.
- A GPU runs thousands of rays side by side; a tree that saves a few tests per ray may save nothing if one slow ray in a
  group sets the pace. This is the thing being measured, and a likely reason for "shrinks".
- Float maths differs between the CPU and the shader; a tie can pick another triangle. Ties are listed, not hidden.
- Small gains (56/62, 0.2 to 0.5 %) sit under the GPU's noise floor. The row will likely read "gone"; that is a finding.
- Rebuilding a winner's tree may not reproduce its cost (builder version drift). Then that winner's row is "not feasible".
- Laptop heat changes GPU clocks over a long run: shuffled arms and the A/A control are the guard.

## What would make me stop early

- Step 1: the GPU picture differs from the CPU picture beyond listed ties. Fix before anything else.
- Step 2: the A/A control cannot get within 0.25 % at 1080p on a quiet machine. Raise rounds once; if still noisy, stop and ask.
- Step 3: winner 75's rebuilt trees do not reproduce the recorded costs. Stop: the main comparison has no basis.

## Build effort

About 2 worker days: tracer, layouts and checks (1 day), timing mode and rebuild per winner (half to one day), flow, report,
tests, pins, README (half a day). Then the quick run (10 min) and, on the owner's OK, the full run (2 to 3 h).
