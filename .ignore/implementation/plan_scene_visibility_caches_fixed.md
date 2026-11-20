# Plan: scene visibility caches, fixed (idea 171)

Date: 2026-11-19. Status: BUILT (tool, self-checks, flow, tests). Quick run and full run NOT RUN. No timed claim.
Folder: `playground/171_scene_visibility_caches_fixed/`. Outputs: `playground/_output/171_scene_visibility_caches_fixed/`.
Parent: idea 167 (scene visibility caches), whose tool fault is in `.ignore/audit/audit_171_drawn_list_order_2026-11-19.md`.
Plain English. Percentages are % of the frame or of the visible parts or pixels.

## What it is

The owner's decision of 2026-11-19: idea 171 = idea 167's three visibility caches in the scene with the tool fault fixed.
No retraining. Idea 149's networks as they are (27 networks: 9 meshes x seeds 1337, 2024, 7). Same gate as 167.

- `v3`: idea 149's table by camera cell (zone 2 degrees), the network on a miss.
- `v2`: idea 160's onion, one stored answer, zone 2 degrees.
- `onion4`: idea 165's tuned setting: 4 anchors, a 4-degree zone, linear search, ring store.

Each object decides its visible parts with the camera in its own frame (eye_o = R^T (eye - t)). The mesh's network and
part table are read only and shared by the objects of that mesh. The cache state is per object. A miss runs the network
on the GPU inside the cull compute pass (one dispatch per missing object). Nothing is read back in the timed path.

## The fault and the fix

`Scene::RunCull` did not bind the object's own part table to SSBO binding 0, but the cull shader reads its parts from
binding 0. The table came from whichever mesh bound binding 0 last. The fix binds `partsBuf` in `RunCull` before the
dispatch (tool line ~571). Audit numbers are in the audit file; they are untimed.

## Binding audit (every buffer, texture, uniform and program that a per-object or per-mesh pass reads)

The tool: `cpp/src/nosp_x171_scene_visibility_caches_fixed.cpp`; shaders `cpp/shaders/cull.comp`, `cpp/shaders/misc.glsl`.

| Shader and binding | Where bound (inside the pass) |
|---|---|
| cull.comp b0 Parts (per mesh) | `Scene::RunCull`, line ~571 (the fix) |
| cull.comp b1 Commands, b2 Counter (per object list) | `Scene::RunCull`, lines ~558-559 |
| cull.comp b3 Weights, b4 Emb (per mesh network) | `Runner::BindNet`, lines ~693-694; called before every network cull |
| cull.comp uniform zcut (per network) | `Runner::BindNet`, line ~698 |
| cull.comp uniforms view, planes, eye, fwd, proj, bfMargin, cmdBase, counterSlot | `Scene::RunCull`, per pass |
| cull.comp uniforms partCount, rig, unit, hizSize, hizTop, verifyMod, fallbackLimit | `Scene::Cull()` at program compile, one program per mesh (its own settings: rig and unit from the mesh table) |
| cull.comp texture hiz (unit 0) | `Scene::RunCull`, pyramid bound (not read by the cache arms) |
| cull.comp b5 Cache, b6 Stats, cacheBase, keyTag, v4Flags, frameIdx (V4 only) | `Runner::SubmitV4`; not in the scene cache arms |
| misc.glsl DRAW (mvp, no buffers) | `DrawListMvp`, `DrawSceneIds` via the mesh's own program |
| misc.glsl ID_OUT b0 partOfTri (per mesh) | `DrawSceneIds` line ~3047, `CountWithNeighbours` line ~3073, `ExactCounts` line ~585 |
| misc.glsl PART_ID (new, no buffers; base instance) | `ArmPartPixels`, the arm's own command list |
| COUNT b0 counts, sampler ids (unit 1) | `ExactCounts` 590, `CountWithNeighbours` 3080, `ArmPartPixels` 3017; ids texture bound before each dispatch |

Result: one fault of this class (the fix above). No other per-object or per-mesh binding was missing in the scene
passes. The restores of binding 0 after each pass (lines ~599, 2991, 3026, 3089) are the scene's own table.

## Gate (declared by the owner; the same as 167)

Each cache arm is its own verdict unit. At S10, S40 and S160, on the walk-through mix (4 paths), the whole frame time
(every cost inside: cull, decision, lookup, network, upkeep, hand-off, draw) is below `obj_frustum` AND below `draw_all`:
median over paths below 1 and the 95 % bootstrap upper end below 1 against each, worst of 3 seeds (1337, 2024, 7).
A/A twin within 0.25 % of 1, half-width at most 0.5 %, else INCOMPLETE. RTX 3080, else ERROR. Holes (wrongly hidden parts
and pixels) reported only. Slow, fast and in-place paths: conditional results, one line per arm and cell.

## Reported arms (new in this rebuild)

The gated arm of `reported_arms.json` is the fastest cache arm that passes the gate (lowest worst median against
`obj_frustum`); `v3` when none passes. Every other arm is listed as its ratio against the gated arm, per size, from the
run's own frame times. The A/A twin is `real_method: false`. A cache arm names its idea's graduated folder as winner
(`149_gpu_resident_visibility`, `160_gpu_visibility_onion_cache`, `165_configurable_onion_cache`).

## The checks added to the tool stage (rule "from one mesh to many", PLAYGROUND_RULES section 17)

- Mixed-scene check (`--mode scene_mixed_selfcheck`): S10 (10 objects, 9 meshes), walk-through mix 1, 128 frames. Each
  object kept in at least 32 frames is compared, in each kept frame, with the same object alone (its own one-object scene
  of its mesh, the same arm, the same object-frame cameras, empty caches at start). A failure is an ERROR.
- Drawn-pixel check (`--mode drawn_pixels_selfcheck`): the arm's own indirect draw (part ids in the draw, depth test)
  against the exact per-object reference. Reported only.

## Pre-check: the four failure sources

1. Model fits the data: 149's networks, not retrained. Their hides in a scene are reported with the pixel check.
2. Data dense and good enough: 149's training poses; not retrained here.
3. Inference format fast: one compute dispatch per miss (about 27 microseconds per network run, idea 163's measurement).
   Not measured again here.
4. No CPU inference for GPU work: the network runs in the cull compute pass on the GPU; the decisions are host work and
   are counted in the frame time. Nothing is read back in the timed path (the checks read back, untimed).

## Room to win

Not measured in this rebuild (no timed run). Idea 167's numbers are invalid (wrong part table). The untimed audit
figures (fixed build) are the only ones: at S10, walk-through mix 1, the arms' wrongly hidden parts are 1.4 % to 4.0 % and
hidden pixels 0.1 % to 0.4 % (4 untimed runs; the pixel share moved by about 0.04 to 0.05 points between runs with equal depths).
The room to win is "unknown" until the quick run measures it.

## What is not done

- The quick run and the full run (not started; the estimate of a full run comes only from a completed quick run).
- Timed effect of the fault on 167 (needs a timed run of the fixed tool; not run, owner's decision).
- The catalog entry, todo and queue lines (main session).
- Batched miss dispatch; a float64 object-frame transform (both as in 167).
- v2's hole report was not in the audit; it is in the drawn-pixel check now.

## Change log

- 2026-11-19: renamed from 171_scene_caches_retrained (copy of 167) to 171_scene_visibility_caches_fixed; tool name and
  pins follow. Fix kept. Two checks added (mixed, drawn-pixel). Flow: reported arms, conditional table per cell and arm,
  projection triangles from idea 166's layouts (exact: 9174383 and 38146919; the brief's rounded 9174380 and 38146900
  differ by 3 and 19 triangles), pixel check and mixed check in the tool stage, limit status helper. Tests: 51.

## Execution log

- 2026-11-19 (tools/runq/record_verdict.py): full run PASS 3/3: aa_abs_error_max 0.000627, aa_halfwidth_max 0.0018, v3_med_draw_all 0.4484, v3_med_obj_frustum 0.6675, v2_med_draw_all 0.4569, v2_med_obj_frustum 0.6864. Hardware record VALID. owner_decisions item 181.
