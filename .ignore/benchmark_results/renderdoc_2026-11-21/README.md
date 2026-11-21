# RenderDoc captures, 2026-11-21 (RenderDoc 1.47, OpenGL)

## What was captured
- App: `build/bin/nosp_app.exe` (raylib, OpenGL 3.3, window 1280x720, RTX 3080 Laptop). It has no flags for backend or scenario (only `--smoke N`). "Backend" = the 9 spatial indexes from `RegisterDefaultBackends()` (BruteForce, UniformGrid, Octree, BVH, PCAOriented, DominantAxis, IndexiconKDTree, IndexiconQuadtree, IndexiconRTreeMBR), cycled with TAB. The neural backends named in `capture_checklist.md` are NOT registered in the app. The app only draws the grid, two wire boxes and the HUD: it never uses `InstancedRenderer`, and the backend changes only the HUD label. The app reports no draw or instance counts anywhere (no log line, no stats file).
- Scenario id: `default_scenario` (the archive name already used by the repo).
- No capture file is over 50 MB (all about 0.45-0.5 MB, PNGs about 90-125 KB). Nothing to ignore in git.

## How (exact)
1. `renderdoccmd capture --help` has no frame trigger. `renderdoccmd capture --wait-for-exit -c <path> -d <dir> nosp_app.exe` launches the app with the hook attached; one try with it (script `capture_one.ps1`, F9 sent to the window): the app log says `RenderDoc API connected` and `Triggering RenderDoc capture`, but NO .rdc was written (see hook result).
2. Capture that worked: `qrenderdoc.exe --python rd_capture.py` (env `RD_JOBS`): `ExecuteAndInject` of `nosp_app.exe` (same injection as renderdoccmd), TAB x index posted to the window, F9 (in-app hook), then `TargetControl.TriggerCapture(1)` and `CopyCapture`. The Python module `renderdoc` exists only inside qrenderdoc (no `renderdoc.pyd` file in the install, so plain `python` cannot import it). Replay and action walk: `rd_capture.py`; PNG export: `rd_png.py` (last draw's colour target 0, 1280x720 R8G8B8A8_SRGB). Scripts are in `C:\Users\Gica\AppData\Local\Temp\claude\a6b8ec732ca27106\ee711c67-63be-4980-a173-79cb51cd70d4\scratchpad\renderdoc`.
3. Time per capture run: 22-26 s.

## In-app hook (`in-app-api-hook`): FAILS, bug found
- The hook finds the API: `[NOSP] RenderDoc API connected. Press [F9] to capture frame.` and F9 logs `[NOSP] Triggering RenderDoc capture for backend: BruteForce`.
- But no capture is ever written (0 NewCapture messages after F9 in all 9 runs; no file in the capture directory). Cause: the `RENDERDOC_API_1_5_0` struct in `src/benchmark/RenderDocHook.cpp` is wrong. The real table (`renderdoc_app.h`) starts GetAPIVersion, SetCaptureOptionU32, SetCaptureOptionF32, GetCaptureOptionU32, GetCaptureOptionF32, SetFocusToggleKeys, SetCaptureKeys, GetOverlayBits, MaskOverlayBits, RemoveHooks, UnloadCrashHandler, SetCaptureFilePathTemplate, ... TriggerCapture. The hook's table skips the 9 entries between GetAPIVersion and SetCaptureFilePathTemplate (and later ones), so its `SetCaptureFilePathTemplate` call lands on `SetCaptureOptionU32`, its `TriggerCapture` call lands on `SetFocusToggleKeys`, and so on. Fix (not done, out of scope): use the real struct from `renderdoc_app.h`. Not edited per the rules.

## Captures
App counts: the app reports none. From `src/main.cpp`, one frame issues: clear, DrawGrid, DrawBoundingBox, DrawCubeWires, DrawRectangle, DrawRectangleLines, 6 + 8 = 14 DrawText = 19 raylib calls (plus the clear), all batched by rlgl into few GL draws. Instances per draw: 1 (no instancing in this app).

| # | Backend | Capture | Screenshot | App count (derived) | RenderDoc draw calls | Indices in last draw |
|:-:|:--|:--|:--|:--|:--|:-:|
| 0 | BruteForce | `default_scenario_BruteForce_frame319.rdc` (456 KB) | `default_scenario_BruteForce_frame319.png` (115 KB) | 19 raylib calls, no GL count | 4 (2 indexed, 0 instanced, 0 indirect) | 2060 |
| 1 | UniformGrid | `default_scenario_UniformGrid_frame382.rdc` (482 KB) | `default_scenario_UniformGrid_frame382.png` (121 KB) | 19 raylib calls, no GL count | 4 (2 indexed, 0 instanced, 0 indirect) | 2066 |
| 2 | Octree | `default_scenario_Octree_frame407.rdc` (472 KB) | `default_scenario_Octree_frame407.png` (119 KB) | 19 raylib calls, no GL count | 4 (2 indexed, 0 instanced, 0 indirect) | 2036 |
| 3 | BVH | `default_scenario_BVH_frame429.rdc` (469 KB) | `default_scenario_BVH_frame429.png` (115 KB) | 19 raylib calls, no GL count | 4 (2 indexed, 0 instanced, 0 indirect) | 2018 |
| 4 | PCAOriented | `default_scenario_PCAOriented_frame451.rdc` (460 KB) | `default_scenario_PCAOriented_frame451.png` (105 KB) | 19 raylib calls, no GL count | 4 (2 indexed, 0 instanced, 0 indirect) | 2066 |
| 5 | DominantAxis | `default_scenario_DominantAxis_frame473.rdc` (440 KB) | `default_scenario_DominantAxis_frame473.png` (90 KB) | 19 raylib calls, no GL count | 4 (2 indexed, 0 instanced, 0 indirect) | 2072 |
| 6 | IndexiconKDTree | `default_scenario_IndexiconKDTree_frame495.rdc` (457 KB) | `default_scenario_IndexiconKDTree_frame495.png` (106 KB) | 19 raylib calls, no GL count | 4 (2 indexed, 0 instanced, 0 indirect) | 2096 |
| 7 | IndexiconQuadtree | `default_scenario_IndexiconQuadtree_frame502.rdc` (473 KB) | `default_scenario_IndexiconQuadtree_frame502.png` (120 KB) | 19 raylib calls, no GL count | 4 (2 indexed, 0 instanced, 0 indirect) | 2108 |
| 8 | IndexiconRTreeMBR | `default_scenario_IndexiconRTreeMBR_frame542.rdc` (477 KB) | `default_scenario_IndexiconRTreeMBR_frame542.png` (119 KB) | 19 raylib calls, no GL count | 4 (2 indexed, 0 instanced, 0 indirect) | 2108 |

Every capture has 6 actions: 1 clear, 4 draws (`glDrawArrays` 132 vertices, `glDrawElements` 6 indices, `glDrawArrays` 8 vertices, `glDrawElements` 1872-1962 indices), 1 more non-draw action. Instance count per draw is 1, total instances 4, 0 instanced draws, 0 indirect draws. All 9 captures have the same shape; only the last draw's index count changes (HUD text length changes with the backend name and the counters).

Match with the app: there is no app-reported number to compare. Against the source-derived 19 raylib calls RenderDoc sees 4 GL draws: it DIFFERS by 15, because rlgl merges calls into batches (a draw is issued only when the primitive mode or texture changes). Against the checklist's claim (12 or 14 draw calls, 1,420 instances in chunks of 1024 and 396) it DIFFERS: 4 draws, 1 instance each. Verdict for all 9: no match.

## Screenshots (back buffer, full resolution 1280x720; the app has no screenshot flag or hotkey, so no `_app.png` exists)
Opened and viewed: Octree and DominantAxis (the label matches the backend TAB selected). The other seven were exported the same way, sizes 92-125 KB, not opened one by one.
- Each PNG shows: dark grey background, white 20x20 ground grid in perspective, green wire box, orange wire split plane, a semi-transparent HUD panel at the top left (title, `Backend: <name>`, FPS 60 / 16.67 ms, camera Free orbit, animate on, re-inference counters, window size, key list). The camera orbits, so the angle differs per capture. Nothing looks broken in the two viewed: no black frame, no missing geometry, colours as coded.
- `default_scenario_Octree_frame407.png`: label Octree, re-inference 82 fired / 325 skipped.
- `default_scenario_DominantAxis_frame473.png`: label DominantAxis, 95 fired / 378 skipped.
- The other seven PNGs (BruteForce, UniformGrid, BVH, PCAOriented, IndexiconKDTree, IndexiconQuadtree, IndexiconRTreeMBR): same exported layout, not individually inspected.

## Checklist (`.ignore/benchmark_results/capture_checklist.md`), 10 points
1. Background clear: VERIFIED (1 clear action per capture).
2. 1x DrawGrid: NOT VERIFIED as a separate draw: merged into one batch; the 132-vertex `glDrawArrays` is a line batch.
3. 1x DrawBoundingBox: NOT VERIFIED separately (box visible in the PNGs).
4. 1x DrawCubeWires: NOT VERIFIED separately (orange plane visible in the PNGs).
5. Instanced pass (ceil(N/1024) `DrawMeshInstanced`): NOT APPLICABLE: the app has no instanced pass; 0 instanced draws.
6. HUD "2 rect + 7 DrawText": NOT VERIFIED, claim wrong: source has 14 DrawText.
7. 12 (or 14) draw calls per frame: NOT VERIFIED: 4 observed.
8. 1,420 instances per draw (1024 + 396): NOT VERIFIED: 1 instance per draw.
9. Six backend rows incl. NOSP Neural Model 1/2: NOT VERIFIED: the app has 9 other backends; neural ones are not registered; GL draw structure is identical for all 9.
10. Procedure (`renderdoccmd ... --dir`, TAB, F9): PARTLY: `--dir` is not a renderdoccmd option (use `-c`/`-d`); TAB works; F9 reaches the hook but writes no capture (hook bug above).
Result: 1 of 10 verified, 1 partly, 1 not applicable, 7 not verified (claims disagree with the captures). The checklist file was NOT edited (not allowed); it needs rewriting from these numbers.

## Other files here
`rd_capture_log.txt`, `rd_results_*.json`, `rd_png_results.json`, `log_*.txt`, `err_*.txt` (first renderdoccmd try), empty `work_*` dirs (can be deleted).
