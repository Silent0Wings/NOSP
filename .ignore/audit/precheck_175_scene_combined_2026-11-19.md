# Pre-check 175: combine the scene winners (171 + 168 + 169) in one frame

Date: 2026-11-19. Read-only. Stored rows and code reading only. No tool, flow, benchmark or training was run.
Scratch scripts and outputs: `C:\Users\Gica\AppData\Local\Temp\claude\a6b8ec732ca27106\ee711c67-63be-4980-a173-79cb51cd70d4\scratchpad\precheck175\` (`combine.py`, `mem.py`, `parts.py`).
Winners were read only. Nothing else in the repo changed.

## Verdict

**precheck_175: ROOM (estimated from stored rows; not measured as one frame).**

- Expected whole-frame gain against the plain pipeline (per-frame addition of stored medians, walk-through mix):
  - Arm A (171 onion4 camera cache + 169 sun table): about 31 % at S10, 31 % at S40, 29 % at S160.
  - Arm B (168 t145 camera table + 169 sun table): about 26 % at S10, 25 % at S40, 26 % at S160.
- The gain is far above the 2 % floor. The estimate is only a sum of separately measured passes. The real combined arm must still be built and timed.

## Sample sizes behind the numbers

- 171 and 168, walk-through mix: 4 mixes (mix_1..mix_4) x 3 seeds (1337, 2024, 7) x 15 timed rounds per arm (20 rounds, 5 warm-up). That is 180 timed rounds per arm per size, pooled in the summaries.
- 169 shadow pass: one fixed sun, 3 seeds x 15 timed rounds per arm per size = 45 rounds per arm per size. The sun pass does not depend on the camera path, so the mixes do not apply to it.
- Source rows: `winning_ideas/_output/171_scene_visibility_caches_fixed/full/04_timing/runs/`, `winning_ideas/_output/168_scene_stored_tables/full/04_timing/runs/`, `winning_ideas/_output/169_scene_shadow_tables/full/05_timing/runs/`. Summaries: `.../171.../full/06_summary/gate_summary.md`, `.../168.../full/06_summary/gate_summary.md`, `.../169.../full/07_summary/gate_summary.md`.

## 1. What one frame is in each tool

### Plain pipeline (the baseline for the combined gate)

- Shadow pass: every caster drawn into the sun map. This is 169's `shadow_all` (`winning_ideas/169_scene_shadow_tables/cpp/src/nosp_x169_scene_shadow_tables.cpp:2052-2066`).
- Camera pass: per-object frustum culling on the CPU, kept objects drawn whole. This is 171's `obj_frustum` (`winning_ideas/171_scene_visibility_caches_fixed/cpp/src/nosp_x171_scene_visibility_caches_fixed.cpp:1956` `DecideKept`; the timed branch at `:2836-2851`).
- Weaker "draw everything" in both passes: 171 `draw_all` for the camera (`:2836-2851`, no kept test) plus 169 `shadow_all` for the sun.
- The strongest shadow baseline is `shadow_all`. 169's `grp_frustum_tuned` is slower (about 1.26 x `shadow_all`, gate summary table), so it is not the baseline.

### Camera pass in each tool (what is drawn, and how)

| tool | target | depth state | cull | shader | what is drawn |
|---|---|---|---|---|---|
| 171 | RGBA8 colour 1024 x 1024 + Depth32F (`cpp:1896-1897`); blend off (`:1899`) | test LESS, write on (`SceneRig::Init`, `:1900-1902`) | back face, CCW (`:1903-1905`) | `misc.glsl:37` flat white, no shadow, no light | per-object `DrawElements` (`Draw`, `:1941-1953`), or per-object indirect multi-draw of part lists from the cache (`DrawListMvp` `:2544`, `SubmitObject` `:2556`) |
| 168 | RGBA8 + Depth32F (`cpp:852-853`); `BeginFrame` `:889-893` | test LESS (`:857`), write on | back face (`:859`) | same `misc.glsl` flat white | t145: per kept object one `MultiDrawElementsIndirectCount` of the row's stored commands (`DrawListMvp` `cpp:1321`, used at `:1894`) |
| 169 | none (no camera pass) | | | | |

Notes:
- The camera passes do not sample any shadow map. They write flat white. Real shading is not in any of the three tools.
- 171's `SceneRig::BeginFrame` clears colour and depth (`:1933-1937`). 168 does the same (`:889-893`).

### Shadow pass in each tool

- Only 169 has a shadow pass. It is depth only (`cpp:1276-1285` `MakeDepthTarget`: Depth32F texture, FBO with depth attachment and no colour attachment). The viewport is 4096 x 4096 (`BeginDepthPass`, `cpp:1299-1310`).
- State in `BeginDepthPass` (`cpp:1299-1310`): depth test on, LESS, depth write on, back-face cull, CCW, clear depth. There is no polygon offset (none found in the file).
- The shader is `misc.glsl`'s DRAW_FRAG (`misc.glsl:37`). It writes a colour that has no attachment, so the output is dropped.
- Timed loop (`RunSunScene`, `cpp:2181`): per arm, `BeginDepthPass` once (`:2248`), then per frame `DecideSunFrame` (`:2015`) and `SubmitSunFrame` (`:2052`). `SubmitSunFrame` clears depth inside the timed loop, so the 64 MiB clear is in every arm's time.
- `shadow_all` draws each object's whole mesh (`:2058-2061`). `t_sun` draws, per object, the row of its own table for the sun's octa cell (`:2061-2079`, cell from `ObjectDirOf` at `:2032`).

### Combined frame in one picture (what the new tool would do)

1. Shadow pass: depth only into the 4096 sun map, sun-only lists (169).
2. Camera pass: colour and depth at 1024 with camera-only lists (171 or 168). Today's tools write flat white, so no shadow sample in either.
3. Per frame: camera decide (CPU) + GPU camera submit; sun decide (CPU) + GPU sun submit.

## 2. Expected frame times from the stored rows (simple addition)

Summary p50 values, microseconds, walk-through mix (`gate_summary.md` tables):

| size | camera obj_frustum (171) | camera onion4 (171) | camera t145 (168) | camera draw_all (171) | sun shadow_all (169) | sun t_sun (169) |
|---|---:|---:|---:|---:|---:|---:|
| S10 | 149.0 | 97.0 | 119.5 | 228.9 | 309.4 | 217.8 |
| S40 | 453.1 | 260.6 | 363.9 | 872.9 | 1256.2 | 911.3 |
| S160 | 1512.3 | 959.5 | 1216.3 | 3475.6 | 5225.3 | 3797.7 |

Results (frame = camera + sun, microseconds, and % against plain):

| size | plain | draw-all both | A (onion4 + t_sun) | B (t145 + t_sun) | A vs plain | B vs plain | A vs draw-all both | B vs draw-all both |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | 458.4 | 538.3 | 314.8 | 337.3 | -31.3 % | -26.4 % | -41.5 % | -37.3 % |
| S40 | 1709.3 | 2129.1 | 1171.9 | 1275.2 | -31.4 % | -25.4 % | -45.0 % | -40.1 % |
| S160 | 6737.6 | 8700.9 | 4757.2 | 5014.0 | -29.4 % | -25.6 % | -45.3 % | -42.4 % |

Per-cell check (each mix and seed pair, same 12 cells per size, median of the cell gains):
- A: -31.7 % (S10, range -29.2 to -35.2), -31.2 % (S40, range -28.5 to -34.7), -29.2 % (S160, range -25.7 to -31.3).
- B: -26.1 % (S10, range -25.5 to -28.9), -25.3 % (S40, range -23.7 to -26.9), -25.6 % (S160, range -23.8 to -27.4).
- The sums agree with the pooled summaries within about 1 point.

Which pass dominates the frame:
- The sun pass is the bigger part in every size. Share of the plain frame: 67.5 % (S10), 73.5 % (S40), 77.6 % (S160). It draws all objects, while the camera pass draws only the frustum-kept ones.
- Plain camera pass: 149.0 / 453.1 / 1512.3 us. Plain sun pass: 309.4 / 1256.2 / 5225.3 us.
- Arm A after combining: sun share about 69 % (S10) to 80 % (S160). The sun pass decides the frame again.
- Camera pass variance: S160 camera time ranges from 349 us (mix_2) to 2060 us (mix_3) per cell. The total gain still stays in the 26 to 31 % band.

### Single winners alone (second comparison, the owner's "is the whole more than the best part?")

Each winner applied alone, with the other pass left at plain. Gains against plain:

| size | 171 alone (onion4 + shadow_all) | 168 alone (t145 + shadow_all) | 169 alone (obj_frustum + t_sun) | A (both) |
|---|---:|---:|---:|---:|
| S10 | -11.3 % | -6.4 % | -20.0 % | -31.3 % |
| S40 | -11.3 % | -5.2 % | -20.2 % | -31.4 % |
| S160 | -8.2 % | -4.4 % | -21.2 % | -29.4 % |

- The whole is about 11 points more than the best single part (169) at each size, for arm A. Arm B adds about 6 points over 169.
- Additivity holds by construction: 171 alone + 169 alone gives 31.3 % at S10, the same as A.
- The owner's question "is the whole more than the best part?" is answered yes, on paper. The measured combined arm must confirm it.

### Addition ignores (what could break it)

- GPU state changes between passes: FBO switch (sun to camera), viewport switch (4096 to 1024), shader switch, depth clear for each pass. Not measured. The clears are already inside 169's timed number, and the camera clears are inside 171's and 168's.
- Shared buffers: 171 and 168 keep one vertex/index set per mesh. 169 keeps its own group-ordered index buffer per mesh (`UploadShadowMesh`, `cpp:1331`). In one tool these can be shared if the group order matches (see section 4). That would save memory and a little time; it is not counted.
- Cache compute dispatches: 171 onion4 runs its network as a compute dispatch on a cache miss (`SubmitObject` `cpp:2556-2569`, `RunCull`). The dispatch shares the GPU queue with the sun pass. Times are summed, which assumes no overlap. The GPU is the bottleneck in both (see below), so sums are a fair first order.
- Submit and decide: in these rows the frame is GPU bound. For example, S10 walk mix_1 seed 1337: camera obj_frustum GPU 127.0 us, submit 1.9 us. Sun shadow_all GPU 307.6 us, submit 3.6 us. S160: camera obj_frustum GPU 1865.0 us, shadow_all GPU 5207.7 us. Submit and decide are small, so summing the two frames' max(GPU, submit) + decide is close to the true sum. Onion4 at S160 has 155 us submit (`parts.py` output) and 17 us decide. These are still small against 1141 us GPU.
- Memory and cache pressure (not timed): the 4096 sun map and the two tables sit in L2 and VRAM, and they can evict each other. Not measured.

### Memory (estimated, from file sizes and buffer formulas)

- Sun shadow map, Depth32F 4096 x 4096: 67.1 MB (64 MiB). This is in both arms.
- Camera colour RGBA8 1024 x 1024 plus depth: 4.2 + 4.2 = 8.4 MB. In both arms.
- 171 onion4 caches (4 lists x partCount x 20 bytes per object, plus 16 bytes of counter): S10 2.8 MB, S40 11.5 MB, S160 47.9 MB.
  - Formula: `Runner` allocates `20 * partCount * lists` for V3 and Onion (`winning_ideas/171.../cpp/src/...cpp:675-681`). The cache is per object. partCount is the group count of the mesh (`:406`). The summed group counts give the totals.
- 171 v3 with 64 slots (not used in A): S10 45 MB, S40 185 MB, S160 767 MB. This is why onion4 is the camera arm for the combined tool.
- 168 table command lists (all 9 meshes, 288 rows each, one command per kept run, 20 bytes): 590,026 commands = 11.8 MB. The file is 9.8 MB (magic, K=288, G, rows, constant row).
- 169 sun table command lists (all 9 meshes, 256 cells): 503,372 commands = 10.1 MB. The file is 8.7 MB (24-byte header plus 256 x groups).
- Total added beyond the shared mesh buffers:
  - Arm A: S10 88 MB, S40 97 MB, S160 134 MB.
  - Arm B: about 97 MB at every size (the table lists are per mesh, not per object).
- An 8 GB card has room for all of these. The whole addition is under 0.2 GB. Per-mesh geometry is already in 171 and is not added.

## 3. Interactions that could break additivity or correctness

- Independence of the lists (answered from code):
  - 169's sun decision reads only the sun direction and the object's model (`DecideSunFrame` `cpp:2015-2041`; `t_sun` key from `ObjectDirOf(o.model, sunDir)` at `:2032`). It never reads the camera. The sun planes for `grp_frustum_tuned` come from the sun's view-projection (`PlanesOfVp(d.frame.vp)` `:2017`).
  - 171 and 168 decide with the camera's frustum planes (`DecideKept` `cpp:1956`; `ViewProj` from the camera path). Neither runs a shadow pass. Neither touches the sun map.
  - So no part is removed from the shadow pass by the camera result. In a combined tool, the shadow pass must take its list from the sun decision only. A naive tool that reuses the camera's kept list for the sun would drop casters that are outside the view but cast shadows into view. This is the main correctness risk. It must be checked (section 4).
- The 169 check that guards this: `wrongly_dropped` and the fill check. In the summary, wrongly dropped groups are 0.00 for every arm and size at the fixed sun. At the moving sun, S160 `t_sun` shows 0.25 wrongly dropped groups per frame (moving_1p0). These are reported only.
- The camera's hole measure (reported only): 171 hidden parts 1.4 % (onion4) to 4.0 % (v3), and hidden pixels 0.09 % to 0.39 % (S10 mix_1 seed 1337). 168 hidden groups 2.5 % to 2.8 % in the drawn-group check (2.7 % to 3.1 % on the walk-through rows). Camera-side holes do not change the shadow pass.
- Does the camera pass need the shadow map as a texture? The three tools do not sample it (flat white). A real combined camera pass would sample the 4096 depth map once per fragment. That cost is not measured in any tool. It is the same cost in plain and combined if both arms shade. Recommendation: both arms shade (owner decision O1). A depth-map read after a depth-only write also needs a memory barrier (framebuffer to texture). The cost of the barrier is not measured.
- Moving sun (169, reported only): at 0.1 deg per frame, `t_sun` is 219.5 us against 217.8 us fixed at S10 (+0.8 %). The gain stays at about 29 % (S10) and 27 % (S160) against `shadow_all`. At 1.0 deg per frame it is about 27 % and 27 %. The lookup cost rises a little. The gate stays on the fixed sun, as 169 did.

## 4. Starting code, self-checks and reuse

- Code base: start from 171's tool (`cpp/src/nosp_x171_scene_visibility_caches_fixed.cpp`). It already has the per-object onion4 camera cache, the GPU network, the scene mode (`RunScene` `:2740`), and the mixed-scene check. Add 169's sun path: `MakeDepthTarget` (`:1276`), `MakeDepthProgram` (`:1288`), `BeginDepthPass` (`:1299`), `UploadShadowMesh` (`:1331`) or the 171 Scene's index buffer, `LoadSunWorld` (`:1973`), `DecideSunFrame` (`:2015`), `SubmitSunFrame` (`:2052`), and the t_sun table reader and command builder (`BuildSunCommands` `:1899`). 168's t145 is the same kind of multi-draw from stored rows, so arm B needs only the 168 table reader (`cpp:1036-1062`) and row build (`BuildTableRows` `:1749`).
- Cheapest correct way: copy the code into the new folder (rule: winners are read and copy only). Pin the source sha256 of each file copied (owner rule: a new variant calls the winner by pinned sha256; here code is copied, so pin the copied source). Share one mesh set per mesh, and check that the 169 group order equals 171's `BuildMesh` order (both come from `BuildGroups`, max group 64). That is a self-check, not an assumption.
- Frame order: sun pass first (depth only), then `BeginFrame` for the camera (it resets the viewport, FBO and clears), then camera submit. Restore state after the sun pass. This prevents viewport and FBO leaks.
- Self-checks (must pass before any timed run):
  1. Shadow map equality: the combined tool's sun depth for each arm equals 169's `SHADOW_CHECK` (0 differing texels). The sun map from `shadow_all` and `t_sun` are equal to each other (already 0 in 169).
  2. Camera equality: with shading off, the combined camera image equals 171's camera image for the same kept list (pixel compare). This checks the state restore after the shadow pass.
  3. Different meshes in one frame: 171's `MIXED` check (0 differing object-frames) and 169's `MIXED_CHECK` (differing=0) must pass on the combined scene (9 meshes, 10/40/160 objects).
  4. Per-mesh buffers: each draw binds its own mesh's VAO and command buffer. The 169 inject-other-mesh check (`gSunInjectOtherMesh`, `cpp:2049`) must fail when wrong buffers are bound, and must pass when right. Run the same for the camera side.
  5. Draw counts: the sun draws per frame equal the number of objects (shadow_all) or the number of non-empty rows (t_sun). The camera draws per frame equal the kept objects (or kept runs). Compare each with the list's own count, not with a formula.
  6. Shadow coverage: an off-screen caster must still appear in the sun map when it shadows the view (hidden-only-by-another-object report from 169 is reported, not gated).
  7. Holes (wrongly hidden camera parts, wrongly dropped casters): reported only.

## 5. Gate proposal (owner's standard form, PROPOSED, not declared)

- Whole combined frame time (camera pass + sun pass + every decide and cache cost, inside the timed number) must be:
  - below the plain pipeline (camera obj_frustum + sun shadow_all), AND
  - below draw-everything in both passes (camera draw_all + sun shadow_all),
  - at S10, S40 and S160, on the walk-through mix (mix_1..mix_4),
  - worst of 3 seeds, median below 1, and the 95 % upper end below 1 against each baseline.
- Same device path for every arm (GPU, RTX 3080; the flow checks the renderer). The A/A control: obj_frustum against its twin, steady as in 171.
- Holes: wrongly hidden camera parts and wrongly dropped casters are reported only.
- Second comparison (reported, not gating): combined against each single winner applied alone (171 alone, 168 alone, 169 alone), per size. Is the whole more than the best single part? Expected: yes, by about 11 points for A.
- Declared gate: none. The owner confirms. The rule of the table/cache idea applies: the gate is NOT model-scored, so the integrity check passes (as idea 147).

## 6. Four failure sources (owner's standard pre-check)

1. Model fits the data: the onion4 camera network is the 171 network (live, GPU). The sun path has no network. It is a table.
2. Data dense and good enough: 12 cells per size for the camera, 3 seeds for the sun. Enough for this pre-check; the full run needs the same counts.
3. Inference format fast: the network is a GPU compute dispatch, no ONNX and no CPU read-back in the timed path (`SubmitObject` `cpp:2556-2569`). The decide step is host cache and table lookup (17 us onion4 at S160 p50). Not counted as inference.
4. No CPU inference for GPU work: grep for CPU network evaluation in 171 found none in the decide path. The decide step is key lookup and cache upkeep only. The table lookup for the sun (4.8 us at S160) is host arithmetic, also not inference. Hand-off: the camera cache's decision goes to the GPU as a command list; the sun's as a command list. Both stay on the GPU.

## Owner decisions (each with a recommendation)

- O1. Shading on or off? Recommendation: on, in both plain and combined arms, with the same shader. Cost: one shadow map sample per fragment plus a depth barrier. Without it, the gate measures only the flat-white case that no real renderer uses.
- O2. Which camera arm: onion4 (A) or t145 (B)? Recommendation: run both A and B as arms. A is the faster one. B has no cache upkeep, uses no network, and its memory is fixed. Keep v3 out (767 MB at S160).
- O3. Copy the winners' code into the new folder, with pinned hashes? Recommendation: yes. A combined tool needs both passes in one process. Calling two winner tools per frame would not be one frame.
- O4. Sun: fixed sun at the gate, moving sun reported only. Recommendation: as 169 did.
- O5. Arms to time: plain, draw-all both, A, B, and the three single winners (171 alone, 168 alone, 169 alone) for the second comparison. Recommendation: all of them, plus two A/A twins.
- O6. Walk-through only for the gate. Fast, slow and in_place as conditional rows (reported). Recommendation: as 171 and 168 did.

## Not verified

- No combined frame has been built or timed. The numbers are sums of separately measured passes.
- The GPU overlap of the two passes (or the lack of it) is not measured. The sums assume none.
- The camera pass with shading (shadow sample and barrier) is not measured in any tool.
- The 171 partCount equals the mesh group count: taken from `mesh.parts.size()` (`:406`) and the matching 169 group counts (1464 to 6889 per mesh). Not checked at run time.
- 169's seeds: the sun rows carry seeds 1337, 2024, 7 in their file names. The sun tables are one fixed set (`meshes_sun_tables.txt`). The seeds appear to change only the round order. Not confirmed in `run_flow.py`.
- The camera mix_2 at S160 (349 us for obj_frustum) against mix_1 (1866 us): the path is taken as given. Not checked against the path file.
- Memory on the GPU was estimated from buffer formulas and file sizes, not read from the driver. The table command lists are the sizes of the arrays, not the allocated GPU buffers.
- Estimated run times below are from the 171 estimate (about 8.6 s per run for 81 runs) scaled to the new arm count. Not measured.

## Run shape (estimate, for the plan)

- Quick run: S10, walk-through mix_1, one seed, all arms, 20 rounds: about 5 minutes.
- Full run: 3 sizes x 4 walk-through mixes x 3 seeds, plus the conditional sets: about 15 to 20 minutes (estimate, to be checked by the estimate stage).
