# NOSP Sub-Task: Visual Confirmation of Graphical Runnables (`todo_visual_confirmation.md`)
> Part of [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) | Related: [todo_raylib_integration.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_raylib_integration.md) (`feature-example-demos`, `pipeline-stage-examples`, `gizmo-depth-plane-visual-verification`)

---

## Protocol

Headless tests (`smoke_*`, `verify_*`) prove that a demo runs and that its invariants hold. They do not prove that the window **shows** what the code draws, or that what the code draws is what the task asked for. This file checks both, with a human in the loop.

**Where "Expect" comes from:** the demo's **source code**, meaning its draw calls, colours, on-screen strings and key handlers, each cited as `file:line`. CMake `TITLE`/`SUMMARY`/`KEYS` and file-header comments are *not* a source. Where they disagree with the code, the disagreement is listed under **Code ≠ docs**.

Each entry has:
- **Expect (from code):** what the drawing code renders. If the window differs → `MISMATCH`, a rendering/runtime bug.
- **Keys (from code):** the key handlers that actually exist.
- **Code ≠ docs:** places where the CMake card or header comment claims something the code does not do (doc bugs, found by reading).
- **Gap vs task:** places where the code honestly draws something that falls short of what the linked todo task wants (stand-in data, a missing feature). Known before running, so the user judges whether it is acceptable.

Steps:
1. **Agent runs it** from the repo root with the entry's command (Release build, AC power, see memory `check-power-before-timing`).
2. **User looks:** checks every Expect item and tries every key.
3. **User gives a verdict:** `MATCH`, `MISMATCH: <item # and what differs>` or `PARTIAL: <items>`. For Gap/Code≠docs rows, also `accept` or `file bug`.
4. **Agent records it** on the **Verdict** line, with the date and `git rev-parse --short HEAD`, and ticks the box **only on `MATCH`**. Each `MISMATCH` or `file bug` becomes a new entry in the owning sub-category file, and its id is written here.

Rules: the agent never ticks from screenshots or `--smoke` alone. ESC closes each window before the next run, and no `nosp_*` process may be left running.

Build state (2026-10-15): 30/31 targets are built. `nosp_example_framework_selftest` (V-E00) has no exe in `build/`.
Build state (2026-10-16): 31/31 built. The loop is driven from [visual_confirmation_session_log.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/visual_confirmation_session_log.md). The E00–E12 shell changed during stage 3 (see V-E02 and [session_2026-10-16_visual_confirmation_e02.md](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/session_2026-10-16_visual_confirmation_e02.md)): `done` state, always-on key hint, `- slower / + faster`, resizable + F11. HUD UI scale added (the HUD grows with the window; fixed and guarded 2026-10-16, `example-hud-ui-scale`).

---

## Group A: Step-player examples E00–E12 (`pipeline-stage-examples`)

**Shared shell, in every A entry** ([ExampleShell.cpp](file:///c:/Users/silent/Github/NOSP-/src/render/example/ExampleShell.cpp)):
- S1. A pipeline strip across the top; the current stage cell is blue `(46,86,140)`, passed stages green-dark `(34,58,44)` (`PipelineStrip.cpp:60-64`).
- S2. A status line: `step k / N   level L '<name>'   delay X ms   running|PAUSED   stage '<stage>'` (`ExampleShell.cpp:272`).
- S3. A narration column on the left and an invariant column on the right (upper part only); TAB hides both. `[n/a]` rows are grey.
- S4. On a red invariant: a banner `RED INVARIANT '<name>' at step k -- auto-advance paused: …` and auto-pause. **Expected: never appears.**
- S5. A bottom hint `H keys   TAB panels` and a footer `S -> <id>_step<k>.json + .png`.
- S6. `H` shows a help card listing: Space pause/resume · N or → step forward · B or ← step back · +/− halve/double delay · [ / ] step level · Home restart · End run to completion · S snapshot · H help · TAB hide panels · ESC quit (`ExampleShell.cpp:233-236`).
- S7. No text overlaps other text or a panel (`example-hud-overlay-layout`).
- **Shell Code ≠ docs:** the CMake `KEYS` strings omit `Home`, `End`, `TAB` and the arrow-key aliases.

- [x] **V-E00 framework self-test**: `build/examples/render_engine/nosp_example_framework_selftest.exe`
  - **Source:** [FrameworkSelftestExample.cpp](file:///c:/Users/silent/Github/NOSP-/src/render/example/FrameworkSelftestExample.cpp)
  - **Confirms:** `example-step-player-framework`, `invariant-not-applicable-status`, `example-panel-text-fitting`
  - **Expect (from code):**
    1. The bunny is split by an X plane at t=(k+1)/(N+1). Triangles are tinted blue `(120,200,255)` on one side and orange `(255,170,110)` on the other (`:455`).
    2. A yellow plane quad `(255,226,120)` and two green child boxes `(90,220,150)` (`:471-483`).
    3. A camera frustum wireframe plus a faint cyan ray fan (`:485-488`).
    4. Levels: `per-candidate` = 24 steps; `per-pass` = 4 steps of 6 candidates. `[`/`]` keeps the same candidate (`:10-14`).
  - **Verdict:** MATCH (user, 2026-10-16, HEAD `edcf889`, Release, battery 51%)

- [x] **V-E01 mesh asset load**: `build/examples/data_collection/nosp_ex_mesh_asset.exe`
  - **Source:** [MeshAssetExample.cpp](file:///c:/Users/silent/Github/NOSP-/src/examples/data_collection/MeshAssetExample.cpp) · levels `per-stage` / `whole-load`
  - **Confirms:** `pipeline-stage-examples` → `e01-e03-camera-and-rays`
  - **Expect (from code):**
    1. A white bunny on a fine grid (`:93-95`).
    2. Stages advance `read → parse → triangles → bounds → bounding sphere`. A green AABB `(110,220,160)` appears only from `bounds` on, and a sphere wireframe only from `bounding sphere` on (`:98-101`).
    3. A bottom-right badge with the lines `SHA-256 MATCHES kBunnyAssetSha256`, `stage k/N  <name>`, `sha256 <hex>`, `<V> vertices / <T> triangles  <B> bytes`, `radius <r>` (`:126-146`).
  - **Verdict:** MATCH (user, 2026-10-16, HEAD `edcf889`, Release, battery)

- [x] **V-E02 Fibonacci orbit sampling**: `build/examples/camera_rig/nosp_ex_fibonacci_orbit.exe`
  - **Source:** [FibonacciOrbitExample.cpp](file:///c:/Users/silent/Github/NOSP-/src/examples/camera_rig/FibonacciOrbitExample.cpp) · levels `per-pose` / `per-relax-iteration` / `per-pose-tour`
  - **Confirms:** E02, `camera-orbit-generator`, `orbit-repulsion-relaxation`
  - **Expect (from code):**
    1. A bunny inside a blue orbit-sphere wireframe `(70,96,130)` (`:122-129`).
    2. `per-pose`: poses appear one per step as spheres, each with a line to the centre (`:139-145`).
    3. Raw golden-angle poses stay visible as small brown dots `(150,110,90)`, the reference lattice (`:132-135`).
    4. `per-relax-iteration`: ~~yellow displacement lines from each grey previous position to the new one~~ (**changed 2026-10-16**: that single step is ~0.009 R and was invisible). Now yellow `(255,226,120)` lines trace each pose's path through iterations 0..k, from its brown raw seed to its cyan current position (drift up to 0.22 R). The narration adds `yellow lines` and `max drift from raw / R`.
    5. A spacing-graph panel titled `min nearest-neighbour spacing (deg) vs relaxation iteration`: a cyan curve, a raw-spacing reference line, and a yellow dot on the current iteration (`:298-351`). **Corrected 2026-10-16:** the curve does **not** stay above the reference. Relaxation first lowers the min spacing (21.05° at iteration 2 vs raw 22.78°), then ends above it (24.49°): the V-dip at the start. The code never claimed otherwise; the old wording here was wrong.
    6. `per-pose-tour`: the current pose is a large pink sphere `(255,120,160)` with a look line and a frustum; a 420×236 inset with a pink border captioned `inset: view through tour pose` shows the bunny through that pose (`:157-162`, `:274-287`).
    7. A red panel `unavailable: multi-distance-orbit-sampling`; **no shell geometry** is drawn (`:258-266`).
    8. A level readout `level '<name>'  R <r>  poses <n>  relaxSeed <s>` in the bottom centre (`:226`).
  - **Verdict:** **MATCH** (user: "ALL GOOD NOW", 2026-10-16, Release, AC power; final checks on work-tree changes on top of HEAD `8776b99`). Level 1 and level 2 (yellow paths) confirmed in maximized 2880×1704 screenshots; level 3 confirmed after moving the inset off the scene (the pink pose was hidden on 48/64 steps), the bigger marker, the readable badge and the `checked on level 3/3 only` wording. **F11 not explicitly confirmed** (tracked in `example-window-resizable-fullscreen`). History of this verdict below.
  - *Earlier verdict:* PARTIAL (user, 2026-10-16, HEAD `edcf889`, Release, battery). Four runs plus the owner's screenshots. Level 1 `per-pose` and level 2 `per-relax-iteration` match after the shell fixes. Level 3 `per-pose-tour` matched before the fix but wasn't re-shot after it. The run exposed shell bugs, now fixed (delay dead end at 0 ms, `running` at the end, keys hidden behind H, not resizable, tour-pose off-by-one) and two more, both fixed in code since (invisible relax lines; HUD UI scale: shell double-scaled above 1920×1080, fixed and guarded) and awaiting a live look. Details: [session_2026-10-16_visual_confirmation_e02.md](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/session_2026-10-16_visual_confirmation_e02.md); bugs: `todo_raylib_integration.md` → "Visual-confirmation findings (2026-10-16)".
  - *Closed 2026-10-16:* every item above confirmed by the owner except F11.

- [x] **V-E03 camera ray generation**: `build/examples/camera_rig/nosp_ex_camera_rays.exe`
  - **Source:** [CameraRaysExample.cpp](file:///c:/Users/silent/Github/NOSP-/src/examples/camera_rig/CameraRaysExample.cpp) · levels `per-ray` / `per-row`
  - **Confirms:** E03, `viewpoint-metric-profiler`
  - **Expect (from code):**
    1. Basis arrows at the profiled eye: forward blue `(120,200,255)`, right red `(255,130,130)`, up green `(130,255,150)` (`:124-127`).
    2. The frustum wireframe, a yellow eye dot and a grey target dot (`:130-133`).
    3. Rays revealed row by row / ray by ray: green rays hit and get green hit-point spheres, grey rays miss (`:141-143`). At `per-row`, the row being emitted is highlighted (`:147-155`).
    4. The mouse orbits the observer camera while the ray grid stays fixed in place (`:9-10`).
    5. A panel: `M x M = … rays   revealed … (row …)` / `revealed hits …   total hits … / misses …` / `hit set == brute-force oracle: yes   == camera-origin rays: yes` / `BVH … nodes   cost …   oracle-visible triangles …` (`:184-199`).
  - **Verdict:** **MATCH** (user: "ALL GOOD", 2026-10-16, Release, AC power, work tree on top of `8776b99`). Both levels, the panel, mouse orbit; F11/maximize was part of the request. Pre-check by the agent found and fixed the shell-wide `[n/a] +5 more` row (`invariant-more-row-tagged-na`) before the run.

- [x] **V-E04 candidate sweep**: `build/examples/spatial_indexing/nosp_ex_candidate_sweep.exe`
  - **Source:** [CandidateSweepExample.cpp](file:///c:/Users/silent/Github/NOSP-/src/examples/spatial_indexing/CandidateSweepExample.cpp) · levels `per-candidate` / `per-pose`
  - **Confirms:** E04, `optimal-slice-evaluator`
  - **Expect (from code):**
    1. The bunny side-coloured by the current candidate plane; a yellow plane quad (`:257-264`).
    2. Two child boxes for axis candidates; **none** for view-depth candidates (`:266-290`). **Changed 2026-10-17:** the boxes are blue-grey; green now means the best plane so far.
    2b. **Added 2026-10-17:** a **green plane** marks the best split so far and jumps on every new best. A result panel at the top of the scene reads `best so far: axis Y  t = …` / `cost … = …% below SAH …  (#k)`, and turns gold `WINNER p/16: …` when the pose's 172 candidates are scored. The cost curve is split into labelled `X | Y | Z | depth` sections. The `unavailable: split-family-registry` panel (item 6) is gone: the registry exists, and E04 sweeps its default families (checked plane-for-plane).
    3. The pose frustum (`:293`).
    4. On a guard-rejected candidate: a full-screen translucent red flash and a top banner `guard rejected: +infinity (child below the 5% balance threshold)` (`:91`, `:297-306`).
    5. A bottom cost-curve panel (420 px wide) labelled `cost curve: a/N candidates   max …   SAH …`: a blue curve growing point by point, rejected points dropped to the floor in red, a SAH reference line, and a green circle on the current best (`:115-179`, `:371`).
    6. A red panel naming `split-family-registry` as unavailable; no substitute family is drawn (`:183-193`).
  - **Verdict:** **MATCH** (owner: "consider it good", 2026-10-17, Release, AC, work tree on top of `8776b99`). Before the verdict: removed the false `unavailable: split-family-registry` claim and put a real registry plane check in its place (which led to the `AxisFamily` offset fix in production), made the cost curve readable (min..max range, red reject ticks, section labels), and added the green best-so-far plane and the gold WINNER panel at the owner's request. See the session file §11–§12.

- [x] **V-E05 forced build & traverse**: `build/examples/spatial_indexing/nosp_ex_forced_build_and_traverse.exe`
  - **Redesigned 2026-10-17** (`e05-whole-view-redesign`). The Expect list below is the OLD demo and is kept for history. Current Expect:
    1. Level 1/4 `whole-view` (1024 steps = 16 poses x 64 rows): the current row's 64 rays from the pose camera (blue frustum and dot), revealed hits painted on the bunny blue→yellow→red by cost, the heat map `pose p/16: cost of each ray` filling row by row, status rows `cost so far … of …` and green `4096 rays sum == scorer: …`.
    2. Level 2/4 `sah-vs-best` (16 steps): three maps `SAH | best | diff` (shared scale; diff green = best saves, red = costs more), yellow SAH root plane and green best plane in 3D, hits painted green/red, `saving x% of SAH (E04's winner)`, `best tree's rays sum == scorer`, `root plane only; deeper levels = SAH`.
    3. Level 3/4 walk (109 steps): pose 1's costliest ray (#2661); the path accumulates (green entered, red skipped); at the end the cyan ray ends in the yellow ball inside the green ring.
    4. Level 4/4 build (15 steps): the tree revealed by depth; yellow SAH root plane.
    5. All 6 checks green (n/a rows say where they apply); the view follows the pose camera until you drag.
  - **Source:** [ForcedBuildTraverseExample.cpp](file:///c:/Users/silent/Github/NOSP-/src/examples/spatial_indexing/ForcedBuildTraverseExample.cpp) · levels `per-build-level` / `per-traversal-step`
  - **Confirms:** E05, `split-constrained-bvh-builder`, `instrumented-traversal-kernel`
  - **Expect (from code):**
    1. The tree is revealed one depth at a time: internal nodes blue `(120,170,230)`, leaves green `(90,220,150)` (`:183-202`).
    2. The visited node is yellow if its box test passed and red if it was pruned (`:199-201`).
    3. At internal visits, the near child is bright green `(90,255,160)` and the far child purple `(200,120,255)` (`:205-212`).
    4. The forced SAH root plane is a yellow quad (`:216-223`); the ray is a cyan line, with a small yellow sphere at the walk hit and a larger one at the brute-force hit (`:226-245`).
    5. A status panel: `sah root plane: axis a d=…` / `SAH parity: n/n nodes, r/r rays` / `near = lower side: 0 bad of n nodes` / `build level … / …, revealed … nodes` / `walk … box + … tri tests (kernel … + …)` / `BuildDefaultSAH+BuildWithSplit+TraverseRay` (rows shortened 2026-10-17 so none is cut; the narration's `build level` now equals the panel's).
  - **Verdict:** **MATCH** (owner: "its good", 2026-10-17, Release, AC, work tree on top of `8776b99`), on the REDESIGNED demo (`e05-whole-view-redesign`). Before it: fixes to the build-level narration, the cut rows, the collapsing traversal tree and the invisible ray/hit; then the redesign at the owner's request. Open follow-ups: `pick-walk-ray`, `e05-plane-fixed-by-design` (multi-level forcing).

- [x] **V-E06 collection loop**: `build/examples/data_collection/nosp_ex_collection_loop.exe`
  - **Source:** [CollectionLoopExample.cpp](file:///c:/Users/silent/Github/NOSP-/src/examples/data_collection/CollectionLoopExample.cpp) · levels `per-sub-step` / `per-pose`
  - **Confirms:** E06, `batch-data-collector`, `e06-ray-fan-single-column`
  - **Expect (from code):**
    1. Every orbit pose is a blue marker; the current pose is yellow (`:200-206`).
    2. The current pose's ray fan is an **8×8 sample spread over the whole image**, not a single column/plane (`:209-225`).
    3. A record panel that fills in: `pose p/P   sub-step s/S`, `rays`, `sah baseline`, `candidates  v / n valid`, then `record axis … t … best …` and `record sah … headroom …% nearTie …`. Grey `record (fields not written yet)` shows before those lines appear (`:297-313`).
    4. `live == collector: k/k byte-identical`, `running CRC 0x…   file 0x…`, `pose reconstruction error …`, `written by BatchDataCollector::Collect -> <path>` (`:318-326`).
    5. A parity strip of 18×18 numbered cells: green = byte-identical, red = differs, dark = not reached; the current pose has a yellow ring (`:123-146`).
  - **Verdict:** **MATCH** (owner: "i validate this step", 2026-10-17, Release, AC), on the REDESIGNED readable view (`e06-readability-redesign`) after the history-dependence fix (`e06-state-depends-on-history`), the test-race lock (`e06-live-dataset-test-race`) and the cosmetic fixes. The old Expect items 2 (8x8 ray fan), 3–5 (record panel, hex lines, parity strip) describe the replaced view. Owner asked what [ / ] do here: level 1 = 4 sub-steps per camera (Collect <-> EvaluateViewpointWithCachedRays, rays generated once and reused for SAH + all 172 planes), level 2 = one camera per step.

- [x] **V-E07 split gallery**: `build/examples/spatial_indexing/nosp_ex_split_gallery.exe`
  - **Source:** [SplitGalleryExample.cpp](file:///c:/Users/silent/Github/NOSP-/src/examples/spatial_indexing/SplitGalleryExample.cpp) · levels `families` / `candidates` (redesigned 2026-10-17, see `e07-no-conclusion-redesign`)
  - **Confirms:** E07 (`split-gallery-viewer`)
  - **Keys (example-local):** `,` / `.` scrub the ranking (level 2 only)
  - **Expect (rewritten 2026-10-17 for the redesign):**
    1. Level 1/2 `families`, 16 steps, one per camera; the camera climbs from 70 deg below the bunny (camera 1) to 70 deg above (camera 16): teal dot + short teal frustum; the title says `camera k/16, N deg below|above`.
    2. Five planes on the bunny, one colour per family (axis yellow, view_depth cyan, camera_frame magenta, free_oriented green, pca orange); the cheapest is filled. The cyan view-depth plane visibly turns to face each camera.
    3. The family table: a swatch, the family name, a bar from the middle zero line (right = cheaper than the SAH tree, left = dearer), saving %, wins so far, average so far; the winner's row is highlighted.
    4. Under it: `winner: <family>, x% below SAH` (or `tie: a = b`), `so far: <family> cheapest on w of k cameras`, `best avg: ...`; on camera 16 the line reads `VERDICT: axis cheapest on 14 of 16 cameras (2 ties)` and `best avg: axis +0.68%, 2nd free_oriented +0.43%`.
    5. Level 2/2 `candidates`: the old view, per camera: bunny tinted by the scrubbed plane, `candidates, cheapest first` (rows that fit the box, no overflow onto the key bar), the view-depth forward slide, `,`/`.` scrub, green child boxes for axis candidates.
    6. Invariants 5 ok at level 1; 3 ok + 2 n/a (`checked on level 1/2 'families' only`) at level 2.
  - **Verdict:** **MATCH** (owner: "mark this as done", 2026-10-17, Release, AC, work tree on top of `17919ff`; confirmed on the owner's maximized 2880x1704 screenshot of camera 16: numbers equal the test output, `on bunny: axis cheapest on 14 of 16 cameras (2 ties)`, 5 ok / 0 red). On the REDESIGNED view (`e07-no-conclusion-redesign`, `e07-cameras-all-under-mesh`, `e07-ranking-rows-overflow`). Owner: a family winning on one mesh decides nothing (the end line names the mesh; 4 other meshes measured). Open: `e07-ties-credited-to-axis`, `e07-free-oriented-contains-axis`, bunny framing small in a maximized window (asked, not answered).

- [x] **V-E08 headroom audit**: `build/examples/training_evaluation/nosp_ex_headroom_audit.exe`
  - **Source:** [HeadroomAuditExample.cpp](file:///c:/Users/silent/Github/NOSP-/src/examples/training_evaluation/HeadroomAuditExample.cpp) · levels `views` / `distance shells` (redesigned 2026-10-17, see `e08-readability-redesign`)
  - **Confirms:** E08, `headroom-ceiling-precheck`
  - **Expect (rewritten 2026-10-17):** one panel, no 3D scene.
    1. Level 1/2 `views`, 50 steps of 100 views: title "Before training: is there anything to learn?" and the rule in words.
    2. 4 rows with a colour swatch, name and a short description (oracle = best split per view, best constant = one fixed split for all views, spatial median = longest axis cut in half, random = a random split per view) and a bar of "% better than SAH" from a middle zero line (right = better), a dashed yellow mark at +1% on the oracle row, and the value.
    3. `views audited: k / 5000` with a progress bar.
    4. The two tests, red/green: `oracle beats SAH by x% (needs 1.00%) NO|YES`, `oracle beats one fixed split by y% (needs 1.00%) NO|YES`.
    5. The verdict: `so far (k views): ...` while running, then yellow `on bunny_dataset_5000: NOTHING TO LEARN` (oracle +0.69% vs SAH, +0.70% vs the fixed split; both under 1%). Proof line `matches the audit tool's CSV` in green.
    6. Level 2/2 `distance shells`, 6 steps: the same panel for one shell (`camera distance 0.6x: anything to learn?`), real bars from that shell's report (never zeros), a strip of 6 cells 0.4x .. 8.0x (green = worth training: 0.4x, 2.0x, 4.0x, 8.0x; current outlined) and `at <s> distance: LEARNABLE|NOTHING TO LEARN`.
    7. Invariants: views level 5 ok + 1 n/a at the end; shells level 3 ok + 3 n/a (`checked on level 1/2 'views' only`).
  - **Verdict:** **MATCH** (owner: "ok mark it done", 2026-10-17, Release, AC, work tree on top of `17919ff`), on the REDESIGNED view (`e08-5000-steps-unwatchable`, `e08-shell-level-history`, `e08-readability-redesign`). Owner checked both levels (views: oracle +0.69% / +0.70%, NOTHING TO LEARN on bunny_dataset_5000; 8.0x shell +1.08% / +1.07%, LEARNABLE, borderline). Owner questions answered: the audit covers only the 153 root X/Y/Z planes (no view-depth, no deeper splits, one dataset); oracle = a perfect network (upper bound, no network runs), best constant / SAH = static; the 1% is the threshold, not a measurement. Open: `e08-say-axis-planes`.

- [x] **V-E09 training replay**: `build/examples/training_evaluation/nosp_ex_training_replay.exe` (optionally `--run-dir <path>`)
  - **Source:** [TrainingReplayExample.cpp](file:///c:/Users/silent/Github/NOSP-/src/examples/training_evaluation/TrainingReplayExample.cpp) · levels `per-epoch` / `per-held-out-view`
  - **Pre-run note (2026-10-16):** `--verify-all-levels` is VERIFY FAILED (4 red) on the default run, a **data** problem (no dataset hash in the manifest, no per-epoch metrics). Expect a red provenance badge and red invariants until `e09-default-run-unbound` is decided.
  - **Run for the owner (2026-10-17, decided):** `--run-dir .ignore/training_runs/model1_generalizer_20261002-211128` (the real M2 run: 49 epochs, 500 held-out predictions; UNBOUND, so the badge and `e09_fingerprint_chain` are honestly red). The green path is CTest's bound fixture (`build/fixtures/e09/bound_run`: 12 epochs, 40 predictions, all green).
  - **Expect after the 2026-10-17 fixes:** level 1 `per-epoch`: `val_loss per epoch (49)` growing one epoch per step, radar empty with `after training: level 2`; level 2 `per-held-out-view`: the full curve stays, dots appear one view per step, green = predicted axis equals the label, red = not, legend `green right N, red wrong M` (at 500: 412 / 88); red banner fitted inside the window; red badge `PROVENANCE UNBOUND`.
  - **Confirms:** E09, `e09-held-out-absence-invariant`
  - **Expect (from code):**
    1. A curve panel `<metric> over N epochs (metrics.csv)`: a blue polyline growing one epoch per step, with a yellow head dot and max/min labels (`:87-130`, `:276`). Or, with no per-epoch rows, a red panel: `no curve is drawn: the run has no per-epoch metrics rows` (`:280`).
    2. A radar panel `Lambert viewpoint radar (predictions vs labels)`: two rings and a crosshair; small green dots where the axis matches, larger red dots where it doesn't; the legend `k / N held-out views shown   axis matches m / k` (`:134-162`, `:289-291`). Or a red panel: `no predictions are drawn: no exported CSV names this run's checkpoint` (`:296`).
    3. A provenance badge `PROVENANCE <status>   dataset -> run -> ONNX` with `dataset … run echo … onnx …` (or `(unresolved)`). Green border/text only when bound; **red** otherwise (`:232-242`, `:303-310`).
  - **Verdict:** **MATCH** (owner: "clean work mark as done", 2026-10-17, Release, AC, work tree on top of `17919ff`), on the BOUND demo run `.ignore/training_runs/model1_generalizer_20261018-004539` (24 epochs, 500 held-out predictions, 473 right, MATCH_RECORDED, VERIFY 3144/3144). Fixed before the verdict: `e09-default-run-unbound` (decided; newest run by timestamp), `e09-red-banner-unfitted`, `e09-levels-wipe-each-other`, `e09-radar-never-shown`, `e09-text-cut`, `e09-narration-oddities`, `shell-red-repauses-every-step` (shell-wide), `e09-bound-demo-run`. Open observation: `e09-heldout-vs-val-accuracy` (old M2 run).

- [x] **V-E10 inference & rebuild loop**: `build/examples/neural_runtime/nosp_ex_inference_rebuild.exe`
  - **Source:** [InferenceRebuildExample.cpp](file:///c:/Users/silent/Github/NOSP-/src/examples/neural_runtime/InferenceRebuildExample.cpp) · levels `per-frame` / `per-phase`
  - **Confirms:** E10, `dynamic-partition-controller`, `cache-interpolation-and-hysteresis`
  - **Expect (rewritten 2026-10-17 after the timeline redesign, see `e10-timeline-redesign`):**
    1. Green badge `bound Model 1: model1_bunny.onnx (dataset 6fd9d151...)` (`--no-model`: red `no model: ...`).
    2. The timeline panel: phase names (static | slow | fast | jitter | revisit | teleport) over 36 columns; rows camera moved / from cache / network asked / tree rebuilt / tree kept filling in frame by frame; the white outline = the current frame.
    3. Expected pattern: "network asked" filled on almost every gated frame, "tree rebuilt" only at frame 1, "tree kept" everywhere after; 2 cache hits in the revisit phase.
    4. Cost strip: per frame a red bar up (tree dearer than SAH) or a green bar down (cheaper); at the end `network asked 15, cache 2 -> rebuilt 1, kept 16` and `answer always X @ 0.30-0.36 -> tree 1.6% dearer than SAH` (default seed).
    5. 3D: the scripted camera orbiting the bunny, the tree boxes, the yellow split plane and a faint magenta plane for a refused proposal. Invariants 13: 12 ok + 1 n/a.
  - **Verdict:** **MATCH** (owner: "ok update todo and all that needs to be updated", 2026-10-17, Release, battery 75% (no timing involved), HEAD `186f149` + work tree), on the timeline view wired to the bound runtime model, after `e10-stale-unavailable-claim`, `e10-timeline-redesign`, `e10-stage-labels-and-wording`. Owner questions answered: per-frame vs per-phase = same chain, different step size; SAH = the static standard tree, "tree" = the NOSP view-adaptive tree (network picks the root cut, SAH below). Measured on the bunny with this model: network asked 15x, cache 2x, rebuilt once, kept 16x; NOSP tree 1.6% dearer than static SAH (default seed). Open: `e10-default-model-reproducible`, `model1-single-distance-out-of-range`.

- [ ] **V-E11 culling stand-in**: `build/examples/spatial_indexing/nosp_ex_instance_culling.exe`
  - **Source:** [InstanceCullingExample.cpp](file:///c:/Users/silent/Github/NOSP-/src/examples/spatial_indexing/InstanceCullingExample.cpp) · levels `per-sub-volume` / `per-view`
  - **Confirms:** E11
  - **Expect (from code):**
    1. A faint bunny; the scene box; per-triangle AABBs drawn at a fixed stride, culled ones dim red `(120,90,90)` and visible ones green `(120,235,150)` (`:68-69`, `:122-131`).
    2. Dominant-axis sub-volume boxes in blue `(150,190,255)` and view-depth sub-volume boxes in orange `(255,200,120)` (`:133-139`).
    3. The tested sub-volume is highlighted green if accepted and red if rejected (`:141-144`).
    4. All view cameras are grey dots, the current one yellow; a blue frustum (`:146-153`).
    5. HUD: `instances …   visible …   culled …   axis mismatches 0   view-depth mismatches 0` / `view v/V   sub-volume accepted|rejected   frustum corners outside planes …` / `oracle parity (BruteForceIndex): EXACT [0 / V views]` in green (`:216-234`, `:282-286`).
    6. A badge `unavailable: test-scene-generator   unavailable: neural-index-real-predictor` (`:242`).
  - **Code ≠ docs:** the word `STAND-IN` appears only in the narration `object set` field (`InstanceCullingModel.cpp:379`), not in the 3D view or HUD.
  - **Gap vs task:** E11 is specified as "instance culling on **bunny instances**". The code culls per-triangle AABBs instead.
  - **Verdict:** _pending_

- [ ] **V-E12 backend comparison**: `build/examples/benchmark/nosp_ex_compare_backends.exe`
  - **Source:** [CompareBackendsExample.cpp](file:///c:/Users/silent/Github/NOSP-/src/examples/benchmark/CompareBackendsExample.cpp) · levels `per-backend` / `per-view`
  - **Confirms:** E12, `e12-backend-table-column-layout`, `example-top-edge-garbled-label`
  - **Expect (from code):**
    1. A faint bunny; strided per-triangle AABBs (faint grey); oracle-visible ones green; view-camera dots with the current one yellow; one blue frustum (`:146-174`).
    2. A table titled `view v/V   instances …   oracle visible …   frustum fed … times` (`:239`), with one row per backend (BruteForce / UniformGrid / Octree / BVH). Row text is grey for the oracle row and **green** for parity-exact rows (red otherwise) (`:361-373`).
    3. In each row, a blue memory bar and an amber **live latency bar**. Both sit after the numeric columns and never cover a digit (`:380-387`).
    4. A summary `oracle parity over every view so far: EXACT` in green (`:247`, `:397`).
    5. A badge `unavailable: comparison-harness (no scenario catalogue)` (`:319`); no garbled text along the top edge.
  - **Code ≠ docs:** `STAND-IN` appears only in the narration (`CompareBackendsModel.cpp:375`).
  - **Verdict:** _pending_

---

## Group B: Legacy feature demos (`feature-example-demos`)

- [ ] **V-L01 orbit rig**: `build/examples/camera_rig/nosp_orbit_demo.exe` (also `--path great_circle|helix`)
  - **Source:** [OrbitRigDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/camera/OrbitRigDemo.cpp)
  - **Confirms:** `camera-orbit-generator`, `orbit-demo-hud-elev-in-path-modes`, `orbit-generator-reconciliation`
  - **Keys (from code):** ←/→ or N/P pose · ↑/↓ or +/− pose count · R auto/manual radius · T layout · **X raw spiral ↔ relaxed** · mouse drag/wheel moves the *active pose's* camera (`:149-175`)
  - **Expect (from code):**
    1. The view is **through the active pose's camera** (`BeginMode3D(pose.camera)`, `:196`), on a white background.
    2. A light-blue bunny with dark wireframe, a grey AABB and a grid (`:200-203`).
    3. Pose markers are skyblue wire spheres; the active one is larger and **red**. Each pose has a line to its target, orange for the active one and faint grey otherwise (`:206-211`).
    4. In path modes, a magenta polyline through consecutive poses, closed for the great circle (`:213-221`).
    5. The active frustum and a maroon target sphere (`:224-227`).
    6. A HUD with `layout: raw Fibonacci spiral | relaxed (n steps) | PATH great circle (incl 30 deg) | PATH helix (4 turns, +/-75 deg)   min spacing … mean NN … min/mean …`, a gold line `pose i / N   azimuth …   elevation …   radius …   auto-fit|manual`, and `N=… (density) fovy=… elev=[…, …]`, where path modes show the actual elevation span (`:232-263`).
  - **Code ≠ docs:** the CMake `KEYS` omit `X` and `↑/↓/+/−`, and the mouse orbits the active pose camera, not a free camera.
  - **Verdict:** _pending_

- [ ] **V-L02 optimal slice evaluator**: `build/examples/spatial_indexing/nosp_evaluator_demo.exe`
  - **Source:** [OptimalSliceEvaluatorDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/spatial/OptimalSliceEvaluatorDemo.cpp)
  - **Confirms:** `optimal-slice-evaluator` → `runnable-evaluator-demo`
  - **Keys (from code):** ←/→ pose · 1/2/3 axis · `,` `.` or `−` `=` t ±0.02 · SPACE jump to best · TAB ray overlay (`:512-541`)
  - **Expect (from code):**
    1. The view is through the active orbit pose (`:556`): the bunny, plus an orbit loop of pose wire spheres with the active one red (`:157-171`).
    2. TAB: 256 of 4096 rays (every N-th row and column); misses dim blue, hits bright green up to the hit point (`:176-200`, `:393`).
    3. A translucent blue plane quad with cyan edges at the current axis/t; a green left child box and an orange right child box (`:205-240`).
    4. A bottom-right plot `cost sweep  t in [0,1]   (X red  Y green  Z blue)`: three curves, broken at +inf, with a white dot at the current (axis,t) and a gold dot at bestSplit (`:247-328`).
    5. A top HUD with pose/timing, axis buttons X/Y/Z (the selected one filled), a t slider, and `ray overlay ON (256 of 4096)` / `OFF (TAB)` (`:333-393`).
  - **Code ≠ docs:** the header comment says "flat-shaded cluster geometry" (`:146`), but the scene is the bunny; `DrawSceneGeometry` is unused.
  - **Verdict:** _pending_

- [ ] **V-L03 mesh viewer**: `build/examples/render_engine/nosp_mesh_viewer.exe` (also `--mesh dragon`, `--list`)
  - **Source:** [MeshViewerDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/render/MeshViewerDemo.cpp)
  - **Confirms:** `mesh-asset-pipeline`, `examples-category-folders`
  - **Keys (from code):** drag orbit · wheel zoom · N/P mesh · W wireframe · B bbox · SPACE pause auto-orbit (`:273-287`)
  - **Expect (from code):**
    1. The mesh is normalised to the unit sphere and flat-shaded by baked face normals; W switches to a mint wireframe `(120,230,180)` (`:300-304`).
    2. B shows an amber AABB (`:306`).
    3. A top line `<name>  |  V vertices  T triangles  |  R = … (shown at unit radius)  [i/n]` and a controls line (`:308-313`).
    4. N/P cycle every `*.obj`/`*.obj.txt` in `external/3d/` and `assets/models/`. A bad mesh is an error (exit 2), never a fallback.
  - **Verdict:** _pending_

- [ ] **V-L04 mesh slicing & clipping**: `build/examples/spatial_indexing/nosp_slice_demo.exe`
  - **Source:** [MeshSplitterDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/spatial/MeshSplitterDemo.cpp)
  - **Confirms:** `mesh-slicing-engine`, `bunny-loader-duplication-in-demos`
  - **Keys (from code):** 1/2/3 axis · `,` `.` or `−` `=` t · TAB clip view · mouse orbit (`:307-319`)
  - **Expect (from code):**
    1. The **bunny** (`LoadDemoBunnyNormalized`, `:233`), with triangles coloured by centroid side: green `(90,230,140)` for h≥0 and orange `(255,170,70)` for h<0, plus a dark wire overlay (`:61-62`, `:334-335`).
    2. A translucent blue plane quad with cyan edges; green and orange child AABBs that update with the axis and t (`:337-339`).
    3. TAB: straddling triangles drawn as **magenta** Sutherland–Hodgman pieces (`:140-150`); the HUD reads `clip view ON (straddlers magenta)` (`:207`).
    4. The HUD shows axis buttons, a t slider and stats (child SAH areas, straddle count) (`:167-205`).
  - **Code ≠ docs:** the CMake summary and header (`:2`) say "two-cluster triangle scene", but the code loads the bunny.
  - **Verdict:** _pending_

- [ ] **V-L05 partition gizmo**: `build/examples/render_engine/nosp_partition_gizmo_demo.exe`
  - **Source:** [PartitionGizmoDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/render/PartitionGizmoDemo.cpp), [PartitionGizmoVisualizer.cpp](file:///c:/Users/silent/Github/NOSP-/src/render/PartitionGizmoVisualizer.cpp)
  - **Confirms:** `partition-gizmo-vs-visualizer-name-collision`, `render-demo-link-graph-latent-gap`
  - **Keys (from code):** B boxes · P planes · F frustum · T trajectory · mouse orbit (`:192-198`)
  - **Expect (from code):**
    1. A light-blue bunny with wireframe (`:216-217`); one box per bunny triangle (`:86`), coloured green when inside the camera frustum and red when culled.
    2. Split planes, frustum wireframe and trajectory spline, each toggled by its key.
    3. A HUD `PartitionGizmo Demo  |  visible v / n  (x% culled)` and a gold toggle-state line (`:108-120`).
  - **Gap vs task:** this demo **cannot** close `gizmo-depth-plane-visual-verification`. No runnable enables the view-depth plane: `ToggleViewDepthPlane`/`SetViewDepthPlane`/`HandleViewDepthKey` are called only from `tests/render/test_partition_gizmo.cpp`, and `showViewDepthPlane` defaults to `false` (`PartitionGizmo.hpp:43`). Mark that task **blocked: no runnable wires the view-depth gizmo**; it needs a demo hook first.
  - **Verdict:** _pending_

- [ ] **V-L06 neural runtime & controller**: `build/examples/neural_runtime/nosp_neural_runtime_demo.exe`
  - **Source:** [NeuralRuntimeDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/neural/NeuralRuntimeDemo.cpp)
  - **Confirms:** `pose-tensor-encoder`, `dynamic-partition-controller`
  - **Keys (from code):** ←/→ pose · TAB Model1 (stub) ↔ BaselineSAH · mouse orbits the active pose camera (`:296-313`)
  - **Expect (from code):**
    1. A bunny and an orbit loop with the active pose highlighted (`:136-144`, `:329-332`).
    2. **Blue** translucent quad = SAH ground-truth plane; **orange** quad = "neural" predicted plane; green/orange child boxes (`:90-93`, `:337-345`).
    3. A HUD with pose, encoder/prediction and backend lines; errors in red (`:149-189`). The bottom legend reads `blue = SAH ground-truth plane      orange = neural predicted plane` (`:197`).
  - **Gap vs task:** the "neural" prediction is a **deterministic STUB** derived from the camera features, not ONNX (`:4-7`, `:96-99`). The encode → sanitize → forced-root build path is real.
  - **Verdict:** _pending_

- [ ] **V-L07 telemetry HUD**: `build/examples/render_engine/nosp_telemetry_hud_demo.exe`
  - **Source:** [TelemetryHudDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/render/TelemetryHudDemo.cpp)
  - **Confirms:** `telemetry-overlay-hud`
  - **Keys (from code):** F1/H HUD card · G graphs · TAB backend name · mouse orbit (`:167-172`)
  - **Expect (from code):**
    1. A bunny with dim instance AABBs on a dark background (`:208-214`).
    2. The telemetry card (TelemetryOverlayHUD).
    3. Five sparklines: `FPS` lime, `Frame time (ms)` yellow, `Query latency (us)` skyblue, `Neural latency (us)` orange, `Headroom %` magenta (`:223-227`).
  - **Gap vs task:** only **FPS, frame time and headroom %** are measured. **Query latency** (`9+4·sin`), **neural latency** (`38+10·sin`), **visible count** (`120+40·sin`), **box/tri tests** (time × constant) and **memory** (constant per backend) are formulas (`:176-190`). TAB changes only the name.
  - **Verdict:** _pending_

- [ ] **V-L08 oriented split & PCA**: `build/examples/spatial_indexing/nosp_oriented_split_demo.exe`
  - **Source:** [OrientedSplitDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/spatial/OrientedSplitDemo.cpp)
  - **Confirms:** `oriented-coordinate-transform`, `pca-oriented-partitioner` (pending `oriented-demo-retirement`)
  - **Keys (from code):** TAB PCA ↔ oriented · **B boxes** · Q/E yaw (held) · W/S pitch (held) · R reset · mouse orbit (`:350-361`)
  - **Expect (from code):**
    1. PCA view: depth-coloured node boxes (6-colour palette) with split-axis hint lines; boxes coloured by frustum visibility (`:60`, `:403-428`).
    2. Oriented view: basis axes at the centre (tangent **red**, bitangent **green**, normal **blue**, yellow centre sphere); a non-axis-aligned split plane; a yellow overall OBB plus a blue −side box and an orange +side box (`:145-151`, `:435-442`).
    3. Holding Q/E/W/S rotates the normal smoothly; R returns it to +Z.
    4. A HUD with the mode, the normal vector, yaw/pitch, and gold diagnostics (`:241-271`).
  - **Code ≠ docs:** the CMake `KEYS` omit `B`.
  - **Verdict:** _pending_

- [ ] **V-L09 viewpoint profiler & heatmap**: `build/examples/camera_rig/nosp_viewpoint_profiler_demo.exe`
  - **Source:** [ViewpointProfilerDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/camera/ViewpointProfilerDemo.cpp)
  - **Confirms:** `viewpoint-metric-profiler`, `viewpoint-profiler-demo-private-bvh`
  - **Keys (from code):** R new jitter seed · SPACE toggle auto-orbit · G grid 16→32→64 · ↑/↓ orbit density ±8 (16..256) · mouse orbit (`:659-681`)
  - **Expect (from code):**
    1. The bunny with a subsampled ray grid, hits and misses in different colours (`:306+`).
    2. Orbit sample points coloured by their winning split axis (`:521+`).
    3. A panel `Split-plane cost curve  Ct*box + Ci*tri`: per-axis curves over t ∈ [0.1, 0.9] with a best-split marker (`:362`).
    4. A panel `Hit heat map` over the M×M grid, whose resolution changes with G (`:433`).
  - **Gap vs task (STALE since 2026-10-16):** the private median-split BVH is gone; the curve now scores `SplitConstrainedBuilder` trees (binned SAH; smoke frame primaryCost 8935 -> 7137, best split still X @ 0.65). **REOPENED for a fresh in-window look** (owner): confirm the reshaped curve and HUD numbers.
  - **Verdict:** _pending_

- [ ] **V-L10 trajectory smoother**: `build/examples/camera_rig/nosp_trajectory_smoother_demo.exe`
  - **Source:** [TrajectorySmootherDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/camera/TrajectorySmootherDemo.cpp)
  - **Confirms:** `culling-camera-paths` (TrajectorySmoother)
  - **Keys (from code):** SPACE pause · ←/→ t ±0.02 (`:114-116`). No mouse.
  - **Expect (from code):**
    1. The view is **from the animated camera** riding the path, on a dark background (`:120-127`).
    2. A light-grey AABB, a **maroon target sphere at the origin**, **skyblue waypoint spheres** and a **yellow** smoothed polyline (`:132-140`). **There is no bunny.**
    3. t loops 0→1 continuously.
    4. A HUD `t = …   arc = … / …   segment s / S   waypoints n   …` (`:150-155`).
  - **Verdict:** _pending_

- [ ] **V-L11 benchmark GUI**: `build/examples/benchmark/nosp_benchmark_gui_demo.exe`
  - **Source:** [BenchmarkGuiDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/benchmark/BenchmarkGuiDemo.cpp)
  - **Confirms:** `benchmark-gui-demo-fragile-exclusion`
  - **Keys (from code):** 1..5 toggle backends (on-screen checkboxes are clickable too) · TAB free ↔ auto orbit · +/− instances 500..20000 · P pause · R reset stats · H HUD · mouse orbit (`:733-775`)
  - **Expect (from code):**
    1. A box scene: a few dense clusters plus a scattered background (`:168-172`).
    2. A panel `BACKEND COMPARISON (best highlighted)` with the columns `mean/p95 us`, `speedup`, `parity`, `memory`; `[PAUSED]` in red when paused (`:407-421`).
    3. Rolling frame-time and per-backend latency graphs, memory bars and a culling meter.
    4. A bottom status line `1-5 toggle backends | TAB orbit … | +/- instances (n) | P … | R reset | H HUD …` (`:517`).
  - **Gap vs task:** the scene is **synthetic boxes**, not bunny instances. The timings and parity are real (steady_clock, BruteForce oracle).
  - **Verdict:** _pending_

- [ ] **V-L12 viewpoint radar**: `build/examples/camera_rig/nosp_viewpoint_radar_demo.exe`
  - **Source:** [ViewpointRadarDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/render/ViewpointRadarDemo.cpp)
  - **Confirms:** `feature-example-demos` (radar)
  - **Keys (from code):** SPACE pause auto-orbit · H HUD+radar · G orbit-range rings/wireframe · TAB layers (both → points → grid → blip only) · R reset · mouse drag/wheel (`:294-308`)
  - **Expect (from code):**
    1. The target is a **torus knot** (`GenMeshKnot`, `:288`), not the bunny.
    2. A radar disc with 256 Fibonacci viewpoints, the camera blip and a heading cone. TAB cycles the layers.
    3. Zooming out of the trained range shows a flashing `OUT OF BOUNDS` badge with the distance (`:227-236`).
    4. A telemetry readout: heading, distance vs trained range, FPS (`:188`).
  - **Gap vs task:** the viewpoint **scores** are a golden-ratio `fmod` pattern (`:117`), not real metrics.
  - **Verdict:** _pending_

- [ ] **V-L13 instanced renderer stress**: `build/examples/render_engine/nosp_instanced_renderer_demo.exe` (also `--instances N`)
  - **Source:** [InstancedRendererDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/render/InstancedRendererDemo.cpp)
  - **Confirms:** `feature-example-demos` (instanced renderer), `shared-no-alloc-test-harness`
  - **Keys (from code):** SPACE pause sweep · H HUD · G AABB gizmos (first 256 only) · TAB render mode (solid / tint / culling debug) · R reset · WASD pan · **arrows rotate** · mouse orbit (`:9-17`)
  - **Expect (from code):**
    1. 10,000 randomly placed, scaled and rotated **cubes** in a 100³ volume (`:152-154`, `:349`).
    2. A slow automatic sweep that keeps changing the visible set.
    3. HUD telemetry with the visible count and the batch count (≤ 8192 per batch).
  - **Verdict:** _pending_

- [ ] **V-L14 viewer presets**: `build/examples/render_engine/nosp_viewer_presets_demo.exe`
  - **Source:** [ViewerPresetsDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/render/ViewerPresetsDemo.cpp)
  - **Confirms:** `viewerpresets-orbit-adapter-unification`
  - **Keys (from code):** 1/2/3 preset · TAB cycle · SPACE pause evolution · H guide · G gizmos (all in `ViewerController`) · R reset · mouse orbit (`:10-20`, `:294-298`)
  - **Expect (from code):**
    1. The target is a **sphere** (`GenMeshSphere`, `:277`).
    2. A guide card `NOSP VIEWER PRESETS DEMO`, with one highlighted row for the active preset and the hotkey legend (`:196-229`). With H off, a small `[H] control guide` hint appears (`:189`).
    3. Switching presets keeps the same camera, with no jump.
  - **Gap vs task:** the telemetry is **synthetic**: latency comes from GetFrameTime plus an LCG, and the split axis/offset and backend name cycle on timers (`:4-6`, `:155`).
  - **Verdict:** _pending_

- [ ] **V-L15 neural spatial index**: `build/examples/spatial_indexing/nosp_neural_index_demo.exe` (also `--instances 10000`, `--path flythrough|pan`, `--view-depth on`)
  - **Source:** [NOSPNeuralIndexDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/spatial/NOSPNeuralIndexDemo.cpp)
  - **Confirms:** `neural-index-demo-bunny-instances`, `neural-index-demo-frame-time-evidence`
  - **Keys (from code):** SPACE pause · H help · G wireframe (culled = dim AABBs) · TAB view-depth mode · **D cycle distribution** · **C 1k↔10k** · `[`/`]` view-depth t · R reset (`:9-17`)
  - **Expect (from code):**
    1. Real bunny instances placed by `GenerateScene` (`:1-7`), drawn up to the draw cap; G shows the culled instances as dim grey AABBs (`:729-754`).
    2. In view-depth mode, a **cyan NEAR** and **magenta FAR** sub-volume (`:255`, `:760-763`).
    3. HUD: `NOSP Neural Index Demo` / `instances: …  dist: …  seed: …` / `visible: index n  oracle n` / `partitioner: dominant-axis heuristic (no network)` or `…view-aligned depth slicing (no network)` / `t: …  Split Dist: …` / **`parity |A^B| = 0`** / `mesh SHA: …` / `drawing k of n visible` (`:346-380`).
  - **Code ≠ docs:** the CMake `KEYS` omit `D` and `C`.
  - **Gap vs task:** there is no network; the HUD says so honestly (see `neural-index-real-predictor`).
  - **Verdict:** _pending_

- [ ] **V-L16 TinyBVH backend**: `build/examples/spatial_indexing/nosp_tinybvh_demo.exe`
  - **Source:** [TinyBVHDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/spatial/TinyBVHDemo.cpp)
  - **Confirms:** `spatial-feature-example-demos` (tinybvh)
  - **Keys (from code):** ↑/↓ depth · R reset · mouse orbit (`:155-167`)
  - **Expect (from code):**
    1. 1000 random boxes in ±50, sizes 0.5–2 (`:34`, `:74-77`); visible ones translucent green (`:192`).
    2. TinyBVH node boxes at the selected depth (`:198`).
    3. A HUD panel: `TinyBVH Depth: d / D`, `Visible`, `Nodes Visited`, `Leaves Visited`, `Prims Tested`, and `ORACLE PARITY: OK` (`:204-212`).
  - **Code ≠ docs:** the CMake summary promises "benchmarked against native NOSP partitions for build time and query latency". The code shows **no timing and no comparison**; only TinyBVH vs the BruteForce oracle.
  - **Verdict:** _pending_

- [ ] **V-L17 headroom evaluator**: `build/examples/training_evaluation/nosp_headroom_evaluator_demo.exe`
  - **Source:** [HeadroomEvaluatorDemo.cpp](file:///c:/Users/silent/Github/NOSP-/src/spatial/HeadroomEvaluatorDemo.cpp)
  - **Confirms:** `offline-headroom-evaluator` (`spatial-feature-example-demos`)
  - **Keys (from code):** SPACE next view · TAB axis plot · R re-seed · H help (`:302-313`)
  - **Expect (from code):**
    1. A cost-vs-t plot with a red `C_SAH` line, a green `C_opt` marker and an orange `C_pred` marker (`:140-187`).
    2. A panel `Headroom Evaluation Metrics` and an `M2 EXIT GATE` badge reading PASS or FAIL (`:200-240`).
    3. A panel `Current View Detail`, and a `CONTROLS` card (`:244-279`).
  - **Gap vs task:** **all data is synthesized**: 32 fixed-seed fake views with smooth cost curves (`:27-51`, `:293`). None of it comes from real PredictionRecords or GroundTruthViewRecords, so the PASS/FAIL gate is not evidence.
  - **Verdict:** _pending_

---

## Group C: Main application

- [ ] **V-APP nosp_app**: `build/bin/nosp_app.exe`
  - **Source:** [main.cpp](file:///c:/Users/silent/Github/NOSP-/src/main.cpp) (105 lines)
  - **Confirms:** `run-app-launcher-path-defect`
  - **Keys (from code):** H HUD · G gizmos · TAB backend name (6 names) · F9 RenderDoc capture, or the console message `[F9] pressed but RenderDoc API is not attached.` (`:48-58`)
  - **Expect (from code):**
    1. A camera that **rotates automatically** (`CAMERA_ORBITAL`, `:61`), a grid, a green 3×3×3 box and an orange flat split slab (`:70-81`). There is no mesh.
    2. A HUD `NOSP SPATIAL PARTITION BENCHMARK`, `Active Backend [TAB]: …`, and a real `FPS: … (Frame Time: … ms)` (`:90-92`).
  - **Code ≠ docs:** the HUD claims `Mouse: Left Click Drag to Orbit | Scroll to Zoom` (`:96`), but `CAMERA_ORBITAL` auto-rotates.
  - **Gap vs task:** this is a **mock**. `Query Latency: < 12.4 us | Inference: < 42.1 us` and `Visible Instances: 1,420 / 2,048 (Culled: 30.7%)` are **hard-coded string literals** (`:93-94`), and TAB changes only the label. Candidate for `playground-fake-data-purge`-style cleanup.
  - **Verdict:** _pending_

---

## Findings from reading the code (before any run)

| # | Target | Kind | Finding |
|---|---|---|---|
| F1 | V-L05 | blocked task | No runnable enables the view-depth gizmo, so `gizmo-depth-plane-visual-verification` can't be visually closed |
| F2 | V-APP | fake data | HUD numbers are string literals; the mouse-orbit claim is false |
| F3 | V-L17 | fake data | All 32 views are synthesized; the M2 EXIT GATE shown is not evidence |
| F4 | V-L07 | fake data | Query/neural latency, visible count, tests and memory are formulas |
| F5 | V-L14, V-L12 | fake data | Synthetic telemetry (presets) and synthetic viewpoint scores (radar) |
| F6 | V-L06 | stub | The "neural" plane comes from a deterministic stub, not ONNX |
| F7 | V-L16 | doc | Promised timing/NOSP comparison is not implemented |
| F8 | V-L04, V-L02 | doc | Headers/summary say "two-cluster scene"; the code uses the bunny |
| F9 | V-L01, V-L08, V-L15, shell | doc | CMake `KEYS` omit real keys (X, ↑/↓, B, D, C, Home/End/TAB) |
| F10 | V-E11, V-E12 | doc | `STAND-IN` appears only in narration, not in the view |
| F11 | shell (E00–E12) | bug, fixed 2026-10-16 | `-` could not leave 0 ms; `running` shown at the last step; keys only behind H (`example-shell-delay-zero-deadend`, `example-shell-level-discoverability`) |
| F12 | all windows | request, partly done | Not resizable/fullscreen: shell fixed; 22 other windows open (`example-window-resizable-fullscreen`) |
| F13 | shell (E00–E12) | bug, fixed 2026-10-16 | HUD UI scale: the shell HUD was double-scaled above 1920×1080; fixed, with a leak guard + 14 `hud_scale_*` CTests (`example-hud-ui-scale`) |
| F16 | V-E09 | bug, fixed 2026-10-17 | Red-invariant banner overflows the window width (`e09-red-banner-unfitted`): now fitted with `FitText` |
| F14 | V-E02 | bug, fixed in code | Relax lines invisible; tour-pose off-by-one (`e02-relax-lines-invisible`, `e02-tour-pose-off-by-one`) |
| F15 | V-E09 | data, decided 2026-10-17 | Default run UNBOUND, verify 4 red (`e09-default-run-unbound`): every checked-in run is unbound by design; visual check done on a new bound run (`e09-bound-demo-run`) |
| F17 | V-E07 | bug, fixed 2026-10-17 | The 16 "cameras" were the orbit's first 16 poses, all under the bunny (`e07-cameras-all-under-mesh`); no visible conclusion (`e07-no-conclusion-redesign`) |
| F18 | V-E08 | bug, fixed 2026-10-17 | 5000 one-view steps (~42 min); shells level history-dependent (zeros, "gain 100 %") (`e08-5000-steps-unwatchable`, `e08-shell-level-history`) |
| F19 | V-E09 | bug, fixed 2026-10-17 | Levels wiped each other (spurious red); radar never shown on a green run (`e09-levels-wipe-each-other`, `e09-radar-never-shown`) |
| F20 | shell (E00-E12) | bug, fixed 2026-10-17 | A red invariant re-paused on every step, so a by-design red made a level unplayable (`shell-red-repauses-every-step`) |

## Progress

| Group | Total | MATCH | MISMATCH | Pending |
|---|---|---|---|---|
| A: E00–E12 | 13 | 11 (E00–E10) | 0 | 2 |
| B: legacy demos | 17 | 0 | 0 | 17 |
| C: app | 1 | 0 | 0 | 1 |
