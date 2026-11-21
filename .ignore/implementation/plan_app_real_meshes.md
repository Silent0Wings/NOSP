# Plan: real meshes in the demo app (todo `app-real-meshes`), then RenderDoc again

Owner, 2026-11-21: "it has to be in queue" / "Yes, plan it" / "and continue render doc after that".
Status: PLAN, waiting for the owner's OK. Engine code (`src/main.cpp`) changes only after that OK.

## Today

`src/main.cpp` (157 lines) loads no mesh. It draws a floor grid, a fixed green box (comment: "representing
Stanford Bunny") and a fixed "simulated" orange plane. TAB changes only the backend name on the panel.
Nothing is built, queried or culled. So every backend's picture is identical.

## What already exists (reused, not rewritten)

- Mesh loading: `nosp::render::LoadBunnyMesh`, `LoadObjMesh`, `ResolveAssetPath` (include/nosp/render/MeshAsset.hpp).
  Meshes: `external/3d/bunny.obj.txt`, `dragon_res1..4.obj.txt`.
- Scenes: `nosp::benchmark::Scenario` (ScenarioConfig: mesh, instance count, distribution, seed, extent;
  `GenerateInstances`, `GenerateTrajectory`; scenario list in src/benchmark/Scenario.cpp, e.g. `bunny_equatorial_1k`).
- Backends: `RegisterDefaultBackends()` (9 backends), each a `SpatialIndex` with `Build(boxes)` and
  `Query(frustum, visible)`.
- Frustum from camera: `nosp::render::MakeFrustumFromCamera` (used by the comparison harness).

## Steps

1. **Load a real scene at start.** `--scenario <id>` (default `bunny_equatorial_1k`); load the mesh through
   LoadObjMesh/ResolveAssetPath (no synthetic fallback: a missing mesh stops the app with a message, as the
   asset rules say). Upload it once as a raylib Model.
2. **Build every backend once** on the scene's instance boxes (build time printed per backend).
3. **Each frame, cull with the active backend:** frustum from the camera -> `Query` -> draw only the
   returned instances (instanced draw of the one mesh). TAB now changes the picture's work, not only the name.
4. **Panel shows real numbers:** visible / total instances, query time (us), draw count, the mesh and scenario.
5. **Gizmos (G):** instance boxes (green = drawn, grey = culled) instead of the fixed box; the fixed orange
   "simulated" plane is removed.
6. **Scenario keys:** a key to step through 1k / 10k bunny scenarios and the dragon; the 10/40/160-object
   nine-mesh scenes of the scene ideas are a later step (their builder lives in idea tools, not the engine;
   copying it would need its own OK).
7. **NVIDIA:** add the two hybrid-graphics lines (`NvOptimusEnablement`, `AmdPowerXpressRequestHighPerformance`),
   as the idea tools have, so the app picks the RTX 3080 without the Windows setting.
8. **Checks:** build; `--smoke 120` exits 0 for each scenario; pictures for 3 backends by the new screenshot
   check (window grab + RenderDoc), opened and checked by the main session (mesh visible, culled count
   changes with backend/camera, no black frame); the existing app tests pass.

## Not in this plan

- Drawing each backend's own split planes / nodes: `SpatialIndex` has no way to list its nodes; adding one is
  a change to the shared interface and all 9 backends. Separate question to the owner if wanted.
- Timing: the app is a viewer; its numbers are shown, not recorded. No timed run.

## After it: RenderDoc again (owner: "continue render doc after that")

- Re-take the 9 backend captures (`renderdoccmd capture`) on the real scene, export the back buffers, a
  new contact sheet, opened and checked.
- Re-read the RenderDoc checklist against the real captures (draw count, instancing; the old checklist said
  12-14 draws / 1,420 instances, which the old app could not show) and record what matches.
- Record in owner_decisions; queue and todo ticked; commit and push.

## Cost

About 1-2 hours of untimed work (build + smoke + pictures). No training, no timed runs.
