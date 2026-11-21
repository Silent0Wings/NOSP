# Plan: runnable scene winners in the app (todo `app-runnable-winners`, item 230)

Owner, 2026-11-21: port the winners into the engine as clean features of `nosp_app`; playground/ and winning_ideas/
untouched; first batch the scene winners 171, 168, 169, 174, 175; each shown beside its baseline, live.
Status: PLAN, waiting for the owner's OK. Facts from a read-only survey of the five winners (file:line in the
survey notes); the two key facts re-checked by the main session.

## What the five winners do at run time

| winner | per frame | precomputed input | GL needs | recorded gain (worst size) |
|---|---|---|---|---|
| 168 stored tables | key from the eye in each object's frame (96 cube cells x 3 bands = 288 keys) -> row of the mesh's table -> prebuilt group draws, one multi-draw per object | 27 tables (288 x 64), files | indirect multi-draw with count | 18 % faster than per-object frustum culling |
| 171 visibility caches | per object a small cache of 4 recent eyes; hit = reuse the part list, miss = idea 149's network on the GPU writes the draws | 27 network files (idea 149) | compute shader, SSBO, indirect multi-draw | 35 % faster |
| 169 sun shadow table | the sun's direction in each object's frame -> 256-cell row -> prebuilt caster draws into a 4096 shadow map | 9 sun tables (filled once on the GPU, 47 min, files exist) | depth FBO, indirect multi-draw | shadow pass 27-29 % faster than drawing all casters |
| 174 GPU bins | 168's row, then normal bins inside the kept groups in one compute pass | 168's tables + a bin store built at load | compute, SSBO, barrier, indirect | conditional: 12 % slower at 10 objects, 5 % faster at 160 |
| 175 combined | 169's sun pass + 171's camera pass, shaded with the shadow map | all of the above | all of the above + shadow sampler | whole frame 30 % faster than the plain pipeline |

The scene: 10 / 40 / 160 copies of nine meshes (100k, 250k, 500k triangles; 64 groups each) laid out by a seeded
grid (idea 166's `scene_layout.py`, seed 20261119); camera paths by `camera_paths.py` (600 frames, eye at 1 mesh
radius, 45 degrees).

## Two facts that shape the plan

1. **OpenGL version.** The engine's raylib is built for OpenGL 3.3 (CMake `OPENGL_VERSION` OFF -> raylib default).
   Every winner needs 4.3 (compute shaders, SSBOs, indirect multi-draw with count). The idea tools each rebuilt raylib
   at 4.3. -> The engine's raylib moves to 4.3 (`OPENGL_VERSION 4.3`, one CMake line). The RTX 3080 and the AMD chip both
   support 4.6. This changes the build of every engine target, so the full test suite is re-run after it.
2. **Scene meshes are not in git.** The nine meshes are idea 95's generated files under
   `playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/` (126 MB, only the manifest is tracked). The app
   reads them read-only from there, checks them against that manifest's hashes, and stops with a clear message if
   they are missing (no stand-in geometry). Same for the networks and tables: read from the winners' pinned files,
   never copied or changed.

## Where the code goes (engine, new folders; no existing engine file changes except main.cpp and CMake)

- `src/render/gl/` + `include/nosp/render/gl/`: the GL 4.3 plumbing the winners share (entry-point loader, buffers,
  textures, FBOs, program build, GPU timer queries). Ported from the winners' `x149_gl` (~200 lines), cleaned.
- `src/scene/` + `include/nosp/scene/`: the nine-mesh scene. Mesh + groups (port of idea 79's group builder, ~500
  lines), the seeded layout (C++ port of `scene_layout.py`; checked to give the same placements as the scene files
  the winners used), camera paths (port of `camera_paths.py`).
- `src/features/` + `include/nosp/features/`: one class per winner with one interface: `Load(scene, inputs)`,
  `Decide(camera, sun)` (CPU part), `Submit()` (GPU part), and a name. `PlainPipeline` (per-object frustum culling,
  every group drawn) is the baseline and uses the same interface. `StoredTable` (168), `VisibilityCache` (171),
  `SunShadowTable` (169, plus a `PlainShadow` baseline: all casters), `GpuBins` (174), `CombinedFrame` (175 = 171's
  camera pass + 169's sun pass + shading). Only the winning arm's logic is ported (about 250 / 900 / 330 / 500 / 330
  lines); the winners' self-checks, timing and command-line code stay behind.
- `src/main.cpp`: a "winners" mode beside today's bunny/dragon mode.

## What the app shows

- Scene picker: 10 / 40 / 160 objects; camera: one of the recorded walk-through paths, or free.
- Feature picker: plain, 168, 171, 169 (shadow pass), 174, 175.
- **Side by side, live:** each frame runs BOTH the chosen winner and the plain pipeline on the same camera (into
  off-screen targets), times each on the GPU with timer queries (plus the CPU decide time), and shows the chosen
  one's picture with both costs on the panel ("plain 6.5 ms | 175 4.5 ms | 30 % faster"). A key swaps which
  picture is shown; a split view (left plain, right winner) is a key too. Shown, never recorded.
- Each winner's limit on the panel in one line (e.g. 171: "may hide up to 0.4 % of visible pixels"; 174: "pays
  only in large scenes"; 175: "shadow bias untuned").

## Checks per step (a step is not done until all pass)

- Builds; the existing test suite passes (after the GL 4.3 switch: the full suite).
- **Same answers as the winner:** for fixed cameras, the ported feature's decisions (drawn groups per object, caster
  lists) equal the winner's. Reference lists come from running the winner's own program read-only where it can print
  them; where it cannot, from its recorded counts. Any difference stops the step.
- Pictures: window grab + RenderDoc capture per feature at each scene size; opened and checked by the main session
  (objects present, shadows where expected, no black frame); the plain and winner pictures compared (pixel diff;
  the winners' recorded hidden-pixel % is the allowed amount).
- The live numbers point the same way as the recorded result (e.g. 175 faster than plain at 160 objects). They are
  not a measurement: different conditions (other work in the frame, both pipelines in one frame).

## Order (each step committed on its own)

1. GL 4.3 switch + `gl/` plumbing; full suite.
2. Scene: meshes, groups, layout, camera paths; the plain pipeline drawing the 10/40/160 scenes; pictures.
3. 168 stored tables (simplest; no compute); side-by-side panel.
4. 171 visibility caches (compute + network).
5. 169 sun shadow table + `PlainShadow` + shading.
6. 175 combined (171 + 169 + shading).
7. 174 GPU bins (conditional; the panel shows where it pays).
8. Record (owner_decisions), page if wanted, todo/queue ticked.

## Not in this plan

- Re-measuring or re-gating anything (the recorded results stay the reference).
- Filling new tables (the 169 sun tables are used as filled; a moving sun is not supported: the winner is a fixed-sun win).
- The other 19 winners (a later batch).
- Editing playground/ or winning_ideas/ (read only).

## Cost

Roughly 3,000 to 4,000 new engine lines over the seven steps; several working sessions. No training, no timed runs.
The heavy parts are 171 (network on the GPU) and the scene port.

## Questions for the owner

1. The GL 4.3 switch for the whole engine build (recommended) or only for the app (a second raylib copy, as the idea
   tools did).
2. The meshes read from `playground/_output/95...` where they are (recommended), or copied into a tracked asset folder
   (126 MB in git).

## Added 2026-11-21 08:40: the app is the project's GUI (owner, item 232)

Owner: "this will be a gui of the project to see the wining idea in real scene scenario ? entry menu ->[picked menu] -> load scene".
- Entry menu: plain pipeline, 168, 171, 169, 175, 174 (each with its one-line meaning), and the bunny/dragon viewer.
- Options screen: scene size 10 / 40 / 160, camera (a recorded walk-through path or free).
- Loading screen: what is loaded (meshes, groups, tables, networks) with a progress bar; a missing input is shown there, not a crash.
- Running scene with the live side-by-side panel; Esc back to the menu.
- Drawn with raygui (raylib's single-header GUI), added to external/dependency.md.
- Order: the menu is step 2b, right after the scene and the plain pipeline; each winner (steps 3-7) is then one more menu entry.
- The bunny viewer's start options (--scenario, --backend, --smoke) stay, for the screenshot check and tests.
