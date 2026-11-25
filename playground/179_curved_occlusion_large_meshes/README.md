# Idea 179: curved occlusion field on large meshes (a variant of idea 27)

Status: **BUILT, NOT RUN** (2026-11-24). The tool, the trainers, the flow, the configs, the pins and the tests exist.
No mesh was labelled, no model was trained, no flow was run, nothing was timed. There is no result and no speed claim.
Plan: `.ignore/implementation/plan_179_curved_occlusion_large_meshes.md`. Parent: idea 27
(`playground/27_svm_curved_occlusion_split/`), read only; its FAIL verdict stays as it is.

## Card

- **What.** A mesh is cut into units of 64 triangles. For each camera position a curved surface says which units to
  draw and which to skip. The surface is idea 27's field (256 random Fourier features).
- **What is new.** Idea 27 never reached a frame time: its fits ran on the CPU one view at a time, and its one small
  formula for every view fitted badly. Here the model is an **atlas**: one weight set per anchor view (the per-view
  fit, the part that worked), all fitted at once on the GPU. At run time the weights of the 3 nearest anchors are
  blended for the camera and the coefficients follow in closed form. No network is called.
- **Question.** Is the frame faster than drawing the whole mesh, with every cost counted, on large meshes?
- **Gate (option A, CONFIRMED by the owner 2026-11-24, `configs/gate.yaml`).** PASS when arm `field` is faster than the
  whole-mesh draw on at least 8 of the 12 large meshes. One mesh passes when, for the worst of the seeds 1337, 2024, 7,
  the median over its 108 held-out views of field / whole is below 1 and the 95 % bootstrap upper end is below 1.
  The A/A twin must hold within 0.25 % of 1 (half-width at most 0.5 %), else INCOMPLETE. The renderer must be the
  RTX 3080, else INCOMPLETE. Winner 145's table is reported beside the field on the 9 tier meshes, not gated.
  bunny and dragon_res4 are reported only: small meshes with little to hide are the stated limitation.
  Holes (wrongly hidden pixels) are reported only, never a criterion.

## What one frame of the gated arm does (`field`)

1. Host: zone test (2 degrees, winner 160's validity ball). Inside the zone the stored command list is drawn again.
2. On leaving the zone: the host finds the 3 nearest anchors, blends their weights, computes the 516 coefficients
   (256 sin and 256 cos) and uploads them (2 KB).
3. GPU: one scoring pass over every unit. It reads the unit's row of the FP16 cos/sin table and writes one indirect
   draw command per unit (count 0 when the unit is skipped). Nothing is read back.
4. One `glMultiDrawElementsIndirect`.

Frame time = max(GPU, submit) + decide (idea 145's rule, the same for every arm). The uploads and the scoring pass are
inside the GPU timer query; the zone test, the nearest search, the blend and the coefficients are the decide time.

Fallbacks (the whole mesh is drawn and counted as it is): no model file, a model made for other units or another
frame, a model that fails its load-time check on the GPU, a camera outside the trained distance shells. The flow's
timing guard refuses a run in which the gated arm fell back.

## Where each piece runs

| piece | device | why |
|---|---|---|
| labels | GPU (unit-id picture, counted by a compute pass) | exact, and seconds per mesh |
| per-view fits, `one_set`, `hyper` training | GPU, CUDA only | a CPU device is an error, also with `NOSP_ALLOW_CPU_TRAIN` |
| nearest anchors, blend, coefficients | CPU (host) | tiny, and the host holds the camera; only on leaving a zone |
| scoring | GPU pass, FP16 table | its answer is used by the GPU draw; no upload of a command list |
| `hyper` network at run time | GPU (three small passes) | no network runs on the CPU in a timed path |
| `field_cpu` | CPU, AVX2, then an upload | reported only: the cost of doing GPU work on the CPU |

## Arms

| arm | what | role |
|---|---|---|
| `whole` | the whole mesh, one draw, unit order | the baseline |
| `whole_b` | the same again | A/A twin, not a method |
| `whole_orig` | the whole mesh in the OBJ's own triangle order | check of the baseline (the summary warns if it is more than 1 % faster) |
| `field` | atlas, zone cache, GPU scoring | **the gated arm** |
| `field_vs` | the same, scoring pass in the vertex stage of a point draw | reported |
| `field_nocache` | the same, rescoring every frame | reported: the uncached cost, shown openly |
| `field_cpu` | the same, scored on the CPU with AVX2 | reported |
| `one_set` | idea 27's single weight set | reported |
| `hyper` | a small network, camera to weights | reported |
| `field_d64`, `field_d128` | the atlas at D = 64 and 128 (first seed) | reported |
| `stored_mask` | the mask of the nearest training view, no model | reported: the plain lookup the field must beat |
| `table145` | winner 145's stored table (9 tier meshes) | reported, not gated |

## Early stops (the plan's checks, kept)

An early stop ends the run INCOMPLETE with its reason and waits for the owner. It is never a verdict on the gate,
because the gate (field against whole) was not timed. To go on as measurement only, the owner sets
`owner_go_after_early_stop: true` in `configs/gate.yaml`.

1. **No headroom** (stage `headroom`, no timing): the per-view curved fit does not beat the planar cut by 10 points
   on at least 8 of the 12 large meshes.
2. **A table already does this** (stage `headroom`): the nearest-view stored mask skips as much as the curved fit, at
   equal holes, on most large meshes.
3. **Cannot win on time** (stage `probe`, a short timed check): at the smallest D an uncached rescoring costs more
   than the whole-mesh draw on most large meshes, and the zone cache hit rate is under 50 %.
4. **Quick run**: `field` is slower than `whole` on both quick meshes by more than 10 %. The full run then refuses.

## Commands (owner-run; none of these was run)

    playground\179_curved_occlusion_large_meshes\cpp\build_tool.bat          build the tool (done; about 15 s)
    python -m pytest playground\179_curved_occlusion_large_meshes -q         the tests (about 35 s)
    playground\check_integrity.bat playground\179_curved_occlusion_large_meshes --static
    playground\179_curved_occlusion_large_meshes\run_all.bat --quick         QUICK run
    playground\179_curved_occlusion_large_meshes\run_all.bat                 FULL run (only after the quick run)

- **Quick run**: dragon_res3 and T100k_1, 256 training views, 12 held-out views, seed 1337, D = 256, every arm,
  pictures. Estimate 10 to 15 minutes. Timeout 30 minutes; stall watch: 5 minutes without a new log line.
  It checks the wiring, measures the rates for the full run and reads early stop 4. It ends INCOMPLETE on purpose and
  is never a result.
- **Full run**: 12 large meshes and the 2 small ones, 3 seeds, 2048 training views and 108 held-out views per mesh,
  5 warm-up and 20 timed rounds, arm order shuffled per round. Rough estimate 2.5 to 3 hours (labels 15 minutes,
  training about 70, timing about 60, checks 15). The flow computes its own estimate from the quick run's rates and
  refuses a run above 180 minutes. Timeout: 2 times that estimate; stall watch 10 minutes. One 50 minute cooldown
  after about 2 hours of heavy work unless the GPU is below 47 C.
- Both need a quiet machine (timing), AC power and the RTX 3080. Both wait for the owner's OK.
- Pictures: every arm on every mesh at 3 fixed views, in `<run>/pictures/` with `pictures.json`. A result counts
  only after they are read and confirmed.

## Files

- `configs/gate.yaml` (the confirmed gate, the early stops), `configs/field.yaml` (field, training, timing, arms,
  meshes, quick run), `configs/pins.json` (128 pins: inputs, this tool, its sources), `configs/mesh_sizes.json`
  (triangles and units of the 14 meshes, read with the tool's `info` mode).
- `scripts/field_core.py` (field maths, blend, thresholds, file formats), `scripts/field_train_gpu.py` (CUDA
  trainers), `scripts/stored_mask.py`, `scripts/headroom.py`, `scripts/table_export.py` (copy of idea 174's),
  `scripts/flow_math.py` (gate, early stops, estimate), `scripts/run_flow.py` (the 11 stages).
- `cpp/src/nosp_x179_curved_field.cpp` (the tool), `cpp/src/x179_field.hpp` (the field on the CPU: model file,
  blend, coefficients, scalar and AVX2 scorers), `cpp/src/x179_table.hpp` (winner 145's table reader, copied),
  `cpp/src/x149_*` (idea 149's GL helpers, copied unchanged), `cpp/shaders/score.comp`, `cpp/shaders/misc.glsl`.
- `tests/` (74 tests): the field against idea 27's formulas, the blend, the thresholds, the files, the gate maths,
  the early stops, the CUDA-only rule, the tool's self-check, a tiny end-to-end case, the pins, and the flow's stages
  wired end to end on a synthetic sphere (a wiring test, never a measurement).

The tool is built into `build-variants\x179` (a folder of its own). The root `CMakeLists.txt` is not touched.
Outputs go to `playground/_output/179_curved_occlusion_large_meshes/<quick|full>/`. Label, model, mask and table
files end in `.bin`, so the repo's ignore rule for heavy run data covers them.

## The tool's checks (`--mode`)

| mode | checks | must read |
|---|---|---|
| `selfcheck` | synthetic mesh and models, no file: half floats, crc32, GPU scores against the CPU reference for the three model kinds, drawn sets, the AVX2 scorer, the hyper network on the GPU, the blend, the zone cache, the cached / uncached / CPU / compute / vertex lists equal, the two fallbacks, the stored mask, the table rule | `SELFCHECK_RESULT failures=0` |
| `check` | a real model on its mesh: GPU scores against the CPU reference (tolerance 1e-3), drawn sets equal away from the threshold, the vertex-stage pass equal to the compute pass, teeth (a wrong coefficient is detected) | `FIELD_CHECK ... differing_units=0 teeth=1 ok=1` (flow: ERROR otherwise) |
| `shots` | pictures of every arm at 3 views; pixels that differ from the whole mesh | `SHOT ...` lines (reported; the whole-mesh arms must read 0) |

## What this must beat, and the honest risk

Winner 145's table answers the same question with a lookup of about 55 nanoseconds and is 15 to 29 % faster than
the whole mesh. The field cannot win on lookup cost. The summary reports the three things that could earn its
place: it skips more work than the table at the same or fewer holes; it needs less memory or build time; it works
where no table exists (the dragons).

Seen while building (a tiny synthetic sphere at 256 x 256, a wiring test, **not a result**): one rescoring cost
about 50 to 90 microseconds of GPU time even for 15 units, with either scoring pass. That is a fixed cost of the
upload, the pass and the barrier, not of the arithmetic. The whole-mesh draw of the tier meshes takes 11 to 62
microseconds (idea 163). With one rescoring per 8 frames the field starts about 6 to 11 microseconds behind per
frame. Early stop 3 and the quick run exist to measure this on real meshes before the full run is spent.

## Deviations from the plan

1. **Labels come from this tool, not from `nosp_svm_surface.exe`.** That tool cannot take a list of views (the
   held-out views are idea 149's rows) or distance shells, and it also writes per-triangle labels: about 9 GB for
   dragon_res1. This tool draws a unit-id picture on the GPU and counts pixels per unit (the same units: the
   engine's `TriangleClusterSet`, 64 triangles).
2. **The field's frame is the mesh bounds for every mesh** (idea 27's frame). Winner 145's table keeps its own key
   frame (idea 101's rig centre and unit radius).
3. **Shells.** Tier meshes: idea 101's recorded rig and its three distances. Dragons and bunny: 3, 6 and 12 bounding
   radii, so the whole mesh is in view and the field is not paid for off-screen units.
4. **The table arm is rebuilt from idea 174's reader**, not winner 145's own draw code: one indirect multi-draw of
   the row's merged runs, the same key rule.
5. **Added arms**: `whole_orig` (check of the baseline) and `field_vs` (the scoring pass in the vertex stage).
6. **Early stops end INCOMPLETE, not FAIL**: the gate was not timed when they fire.
7. **GPU-against-CPU tolerance**: the 1e-3 check compares the GPU with a CPU scorer on the same FP16 table. The cost
   of FP16 against the exact evaluation is reported beside it (`half_vs_exact_max`).
8. **Held-out views are not a held-out region.** Anchors cover the whole sphere; the angle from each held-out view to
   its nearest anchor is reported, and the density check flags a loss that grows with it.
9. **Model files end in `.bin`** (the repo's ignore rule), not `.nospfield`.
