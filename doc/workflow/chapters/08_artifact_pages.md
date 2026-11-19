# Chapter 8: The interactive artifact pages

Status of the sources: everything below was read from the repository on 2026-11-18 and checked line by line again on 2026-11-19 (line numbers, the hub list, the folder list and pages 146 and 149-160 were updated then). Nothing was run, built, served or opened in a browser for this chapter. Where a claim comes from a file, the file is named beside it. Where a rule exists only in a todo line, an owner decision or a design note, the chapter says so.

## 1. Purpose

The artifact pages are the browser demos of the NOSP ideas. They sit in `.dsh/artifacts/`, one folder per example, and they are plain static files: HTML, JavaScript modules and CSS, with Babylon.js loaded from a CDN at run time. A reader who is not a developer opens a page, reads one sentence, and steps through a three-step tour. The viewer then moves the camera or a slider and sees which parts of a mesh are skipped, and what that costs.

The pages show recorded numbers. They do not time anything in the browser, and they do not run any network. Every number on a page is copied from the idea's recorded files, and the page says which parts are recorded and which parts are illustration.

Who reads them: the owner, and anyone the owner sends a link to. Later, after the Vercel steps in section 3.6, the same pages may be read by the public. The owner's standing test is that a first-time viewer must be able to answer "is it using a network?" from the page alone.

## 2. The map

### 2.1 What a page is, who builds it, who checks it

```mermaid
flowchart TD
  A["Idea has a result worth showing (winner or earned PASS)"] --> B["Main session chooses the idea and writes the brief"]
  B --> C["Worker builds the page folder only (no server, no browser)"]
  C --> D["Main session checks the page in the browser"]
  D --> E{"Checks pass?"}
  E -- "no" --> C
  E -- "yes" --> F["Page linked from .dsh/artifacts/index.html"]
  F --> G["Owner's own look (the owner decides it is easy to understand)"]
  G --> H["Publishing: Vercel preparation, privacy review, owner logs in and deploys"]
```

### 2.2 Folder layout of one page

```mermaid
flowchart LR
  P["nosp-NNN-name/ (one page)"] --> I["index.html (markup, one sentence, tour, controls)"]
  P --> J["js/main.js (wiring: state, tour, scene, counters)"]
  P --> C["config/ (constants.js, dataset.js: recorded numbers)"]
  P --> K["core/ (engine, scene, loop, theme: Babylon set-up)"]
  P --> S["systems/ (logic without Babylon: masks, tables, cache)"]
  P --> U["ui/ (panel, guide, readout, format helpers)"]
  P --> W["world/ (scene objects and generated data files)"]
  P --> Q["css/style.css (layout and two palettes)"]
```

### 2.3 Data flow of a reworked page (idea 145 as the example)

```mermaid
flowchart TD
  D1["world/masks.js (base64 masks, generated)"] --> A1["systems/arms.js (decode bit masks, keeps(arm, view, group))"]
  D2["world/views.js (108 recorded views, generated)"] --> T1["systems/table.js (36 directions, one row per distinct mask)"]
  A1 --> T1
  D3["world/mesh_verts.js and world/mesh_faces.js (base64)"] --> M1["world/mesh.js (welded mesh, normals, 5 layers)"]
  G1["ui/guide.js (tour, buttons, counter, strip, Details)"] --> MA["js/main.js (state, refresh, setDir, setArm, setThrough)"]
  A1 --> MA
  T1 --> MA
  M1 --> MA
  MA --> R1["Babylon scene (core/scene.js, core/loop.js)"]
  C1["config/constants.js (CONFIG, STEPS, palette)"] --> MA
  C2["config/dataset.js (RUN, TIERS, MESHES, CAVEATS)"] --> G1
  G1 --> DOM["index.html elements (ids such as tourTitle, countDrawn)"]
```

### 2.4 The tour and the scene: one step, what changes

```mermaid
stateDiagram-v2
  [*] --> Step1
  Step1: Step 1, The problem (arm whole, camera not through, no play)
  Step2: Step 2, What we do (arm ours, camera not through, play on)
  Step3: Step 3, The result (arm ours, camera through, play off)
  Step1 --> Step2: Next
  Step2 --> Step1: Back
  Step2 --> Step3: Next
  Step3 --> Step2: Back
  Step3 --> Step1: Start again
```

The three steps are the `STEPS` array in `config/constants.js` (idea 145). Each step carries `arm`, `through` and `play`. `js/main.js` applies them through `onStep` (the `setThrough`, `setArm` and `setPlay` calls). Keyboard arrows also move the tour (`onKey` in `ui/guide.js`).

### 2.5 Build, check and publish: the sequence of calls

```mermaid
sequenceDiagram
  participant MS as Main session
  participant WK as Worker
  participant FS as Repository files
  participant PV as Local server (port 8765)
  participant BR as Browser pane
  MS->>WK: Brief (idea, folder, data files, rules in chapter 8)
  WK->>FS: Writes only .dsh/artifacts/<its page folder>
  WK->>FS: node --check on each .js file (the only check allowed to a worker)
  WK-->>MS: Report (what changed, measured versus illustration)
  MS->>PV: preview_start nosp-artifacts (launch.json)
  MS->>BR: Open each page, step the tour, read console
  MS->>PV: Stop the server
  MS->>FS: Link from .dsh/artifacts/index.html (main session)
```

The worker rule (no server, no browser) and the "node --check only" rule come from the UI brief files `.ignore/context/artifact_briefs/UI_ROUND_2.md` and `.ignore/context/artifact_briefs/UI_ROUND_3.md` (section "Rules"). The reworked pages were rebuilt from 2026-11-18 under the owner's items recorded in `.ignore/todo/todo.md` (see section 6).

## 3. Step by step

### 3.1 Choose the idea

1. Only an idea with a result worth showing gets a page. Winners come first. Source: `.ignore/todo/todo.md`, entry `winning-ideas-interactive-examples` (line 193): the pages cover graduated winners and today's earned passes.
2. The current hub (`.dsh/artifacts/index.html`) lists 12 entries: `nosp-winning-ideas` (ideas 75 and 81), `nosp-09-recursive-node-wise` (09 and 59), `nosp-14-per-view-structure` (14), `nosp-47-hybrid-split` (47 and 61), `nosp-56-classifier-vs-sah` (56 and 62), `nosp-106-tiled-light-lists` (106), `nosp-119-reflection-probes` (119), `nosp-125-live-cache-rebuilt` (125), `nosp-134-136-node-pruning` (134, 135, 136), `nosp-145-table-vs-live-occlusion` (145), `nosp-146-shadow-caster-table` (146), `nosp-149-160-gpu-visibility-caches` (149, 160, 165). The last one holds the tuned run whose hardware records are not final; idea 165 waits for the owner.
3. A page for a losing idea is not in the hub. No file records a rule that forbids one; the list above is what exists (see Open points, O-16).
4. Winners are read-only. Source: todo `babylon-pages-rework` (line 35): "Winners are read-only." A page reads the winner's recorded files. It never edits the winner's own folder or its numbers.

### 3.2 Write the brief for the builder

Put these in the brief, in plain words (from the UI briefs and the todo entries):

1. The page folder name and the one folder the worker may touch. Stay inside it. Never edit another page, the hub `index.html` or `serve.bat`. Source: `.ignore/context/artifact_briefs/UI_ROUND_3.md`, "Rules".
2. The idea's recorded folder: `playground/_output/<idea>/full/`, and the verdict file. Numbers come only from these. Source: comments at the top of `config/dataset.js` in each page.
3. The one plain sentence, the three tour steps (problem, what we do, result), the "Network at run time" sentence, the controls, and the Details contents (section 4.7).
4. The rule that no number is invented or recomputed outside the data files. Source: `.ignore/context/artifact_briefs/UI_ROUND_3.md` section 2, "Take the verdict and numbers ONLY from data already on the page".
5. Measured versus illustration labels for every scene element (section 5.3).
6. No timed run, no server, no browser, no git command, only `node --check` on `.js` files. Source: `.ignore/context/artifact_briefs/UI_ROUND_2.md` and `UI_ROUND_3.md` "Rules"; todo `babylon-pages-rework` (line 35): "No timed run while the browser renders."

### 3.3 Build the page folder (worker)

1. Copy the layout of section 2.2. Start from the page of the closest idea (for example `nosp-145-table-vs-live-occlusion` for a table or mask idea, `nosp-125-live-cache-rebuilt` for a cache idea).
2. Write `config/dataset.js` first: each recorded number, with its file and key named in a comment. Use the same pattern as `nosp-145-table-vs-live-occlusion/config/dataset.js` (lines 1 to 6 explain the source; `RUN`, `TIERS`, `MESHES`, `COUNTED`, `CAVEATS`, `SOURCES`).
3. Write `config/constants.js`: `CONFIG` with `babylonVersion: '8.56.2'` (same value on all 12 pages), the camera, the colours in `THEMES` (`dark` and `light`), `palette(name)`, and `STEPS` (three steps with `title`, `text`, `tryIt`, `arm`, `through`, `play`).
4. Write `systems/` and `world/` files that hold the logic and the generated data. Keep logic free of Babylon.js where the file name says so (`systems/cache.js`: "No Babylon in this file").
5. Write `core/engine.js`, `core/scene.js`, `core/loop.js`, `core/theme.js`. Copy them from a reworked page and change only what the idea needs. `core/engine.js` is byte-for-byte the same in pages 125 and 145 (checked with `diff`, see section 4.4).
6. Write `ui/` (the guide or panel, format helpers) and `index.html`. The `index.html` carries the one sentence, the "Network at run time" line, the tour section, the controls, the headline and the folded Details block. The ids must match the ids that `ui/guide.js` reads (`byId('tourTitle')`, `byId('countDrawn')` and so on). A missing id stops the page with the message "the page is missing the element #<id>".
7. Write `js/main.js` as the wiring only: load Babylon, build the data, build the scene, create the guide, connect its callbacks, start the loop, and dispose on `beforeunload`.
8. Run `node --check` on every `.js` file (worker allowed). Re-read every `import` and check the name exists in its file (UI_ROUND_3 Rules).
9. Report to the main session: what changed, what is measured, what is illustration, anything unsure.

### 3.4 Check the page (main session only)

The checker is the main session. A worker does not check in the browser.

1. Start the local server. Use the preview entry in `.claude/launch.json`: name `nosp-artifacts`, runtime `tools/training/.venv/Scripts/python.exe`, arguments `-m http.server 8765 --bind 127.0.0.1 --directory .dsh/artifacts`, port 8765. Equivalent launcher: `.dsh/artifacts/serve.bat` (same port, same server, opens the browser at `http://127.0.0.1:8765/index.html`; it falls back to `python` if the venv Python is missing).
2. Never start the server or open a page during a timed run. Source: todo `babylon-pages-rework` (line 35, "No timed run while the browser renders") and the memory rule `no-git-or-agents-during-timing` (see Rule R-14).
3. Open each page: first the hub, then each reworked page by its URL `http://127.0.0.1:8765/<folder>/index.html`.
4. Read the console for errors. A clean page logs `[scene3d] Babylon.js loaded from ...`, `[scene3d] engine: ...` and `[scene3d] ready (...)`. A failed start logs `[scene3d] failed to start: ...` and shows a red box in the stage.
5. Step through the tour: Next, Back, Next, Start again. At each step check that the scene changes (arm, camera, play).
6. Check the counters against the recorded numbers (section 6, checklist B).
7. Check a narrow window (about 380 px), a phone width, and the light theme (the `Dark` / `Light` button). The todo says these were not yet checked on the reworked pages (Open points, O-1 and O-2).
8. Stop the server when done (close the window, or use the preview_stop tool; never kill a run queue process).
9. Record the result in the todo entry, with the words "checked in the browser" only if the steps above were done.

### 3.5 Link the page from the hub

1. Add one `<li>` to `.dsh/artifacts/index.html` inside `ul.examples`. Copy the existing structure (lines 127 to 132 for one entry): a link to `nosp-<folder>/index.html`, a tag span with the idea numbers (class `ideas`), and one line of description (class `what`). Source: `.dsh/artifacts/index.html` lines 126 to 199.
2. Keep the description to the verdict and the headline number, copied from the page's own data. Example from the hub, line 173: "Live occlusion mask cache (PASS, graduated; 13-25 % faster than the whole mesh, every cost counted)."
3. Check that the link is relative (`nosp-...`) with no leading slash. Rule R-9.

### 3.6 Publish (owner only, after the privacy review)

1. The Vercel preparation is done: `.dsh/artifacts/vercel.json` and `.dsh/artifacts/DEPLOY_VERCEL.md` (written 2026-11-18). Source: todo `vercel-artifact-prep` (line 42).
2. Before the first public deploy, the owner decides: keep or remove `verify-imports.mjs` and `serve.bat`. The two internal briefs were already moved out of the folder on 2026-11-18, and the page code comments were already reworded. Source: `DEPLOY_VERCEL.md` lines 40 to 55 (the doc calls both files harmless, so the choice is still open).
3. Option (a), the recommended CLI route (`DEPLOY_VERCEL.md` lines 7 to 20): `cd <repo>\.dsh\artifacts`, `npm i -g vercel`, `vercel login` (in the browser, by the owner), `vercel` (test deploy), `vercel --prod` (public). The first run creates `.vercel/` in that folder. Do not commit it by hand.
4. Option (b), a Git-connected project with Root Directory `.dsh/artifacts` (`DEPLOY_VERCEL.md` lines 22 to 30). Not tested: whether Vercel accepts a folder whose name starts with a dot.
5. Fallback, if option (b) is refused (`DEPLOY_VERCEL.md` lines 32 to 38): from the repository root, `rm -rf site && mkdir site && cp -r .dsh/artifacts/. site/`, then Root Directory `site`. Re-run the copy before each deploy. Add `site/` to `.gitignore` if it should not be committed. Written, not run.
6. Updates: edit, then `vercel --prod` from the same folder (or push, for option b). `.js` and `.css` may be cached for 60 seconds (`vercel.json` headers). Rollback: Vercel dashboard, Deployments, Promote to Production.
7. The login and the deploy are the owner's. Source: todo `vercel-artifact-prep` and owner item 122 (g), "the owner does the login and the deploy".

## 4. Reference tables

### 4.1 Files of the hub and the launchers

| Path | What it is | Source |
|---|---|---|
| `.dsh/artifacts/index.html` | Hub page: title "NOSP · examples hub", 12 example entries, a dark/light button (`#themeBtn`, key `nosp-theme`) | file, lines 1 to 223 |
| `.dsh/artifacts/common/nav.js` | Shared script for every page: "All examples" back link, tooltips on controls, "How it runs" card (only for the older pages, keys in `RUNS`), scrollbar theme, collapse buttons on floating cards | file, lines 1 to 248 |
| `.dsh/artifacts/serve.bat` | Local launcher: port 8765, opens the browser, runs `python -m http.server` on `.dsh/artifacts` | file, lines 1 to 12 |
| `.claude/launch.json` | Preview entry `nosp-artifacts` (same server, same port) | file |
| `.dsh/artifacts/vercel.json` | `buildCommand` null, `outputDirectory` ".", no framework, `cleanUrls` false, header `Cache-Control: public, max-age=60, must-revalidate` for `.js` and `.css` | file, lines 1 to 14 |
| `.dsh/artifacts/DEPLOY_VERCEL.md` | Deploy steps, public-file list, checks made 2026-11-18, not-verified list | file, 77 lines |
| `.ignore/context/artifact_briefs/UI_ROUND_2.md` | Design brief of 2026-11-16 (theme button, cells toggle, graph, UI advancement), design history | file, 33 lines |
| `.ignore/context/artifact_briefs/UI_ROUND_3.md` | Design brief of 2026-11-16 (less text, conclusion box, stage stepper, interactions), design history | file, 46 lines |
| `.dsh/artifacts/nosp-winning-ideas/verify-imports.mjs` | Dev check script for that page (public after deploy) | DEPLOY_VERCEL.md line 47 |

### 4.2 Pages in the hub and their state

| Folder | Ideas | Built or reworked | Headline text in the hub | Source |
|---|---|---|---|---|
| `nosp-winning-ideas/` | 75, 81 | older style (2026-11-16, todo `enhance-winning-ideas-examples`) | per view root split, bunny data | `index.html` line 129 to 131 |
| `nosp-09-recursive-node-wise/` | 09, 59 | older style (2026-11-16) | "Recursive node-wise predictor." | `index.html` line 135 to 137 |
| `nosp-14-per-view-structure/` | 14 | older style (2026-11-16) | "Per-view structure selection." | line 141 to 143 |
| `nosp-47-hybrid-split/` | 47, 61 | older style (2026-11-16) | "Hybrid global/local split." | line 147 to 149 |
| `nosp-56-classifier-vs-sah/` | 56, 62 | older style (2026-11-16) | "Classifier vs SAH." | line 153 to 155 |
| `nosp-106-tiled-light-lists/` | 106 | older style (2026-11-16) | "PASS earned, 59-62 % faster" | line 161 |
| `nosp-119-reflection-probes/` | 119 | older style (2026-11-16) | "PASS earned, 10-14 % lower image error" | line 167 |
| `nosp-125-live-cache-rebuilt/` | 125 | reworked 2026-11-18 (guided tour) | "PASS, graduated; 13-25 % faster than the whole mesh, every cost counted" | line 173 |
| `nosp-134-136-node-pruning/` | 134, 135, 136 | reworked 2026-11-18 (guided tour) | "PASS 3/3 each; about 3 %, 10 % and 18 % less GPU time than back-face culling" | line 179 |
| `nosp-145-table-vs-live-occlusion/` | 145 | reworked 2026-11-18 (guided tour) | "PASS, graduated; 99 % faster than live culling, 16-29 % faster than the whole mesh" | line 185 |
| `nosp-146-shadow-caster-table/` | 146 | reworked style (guided tour), folder dated 2026-11-18 | "Shadow caster table with the light frustum (PASS, graduated; 49-55 % faster than plain light-frustum culling, 67-81 % faster than box-tree culling)." | hub line 191; numbers not checked against the record |
| `nosp-149-160-gpu-visibility-caches/` | 149, 160 (165 named in the text) | reworked style (guided tour, variants), folder dated 2026-11-19 | "GPU visibility caches: network every frame, onion cache, table + network on a miss, tuned onion (table 37-52 % faster and tuned onion 40-52 % faster than the whole mesh; hardware records of the tuned run not yet final)." | hub line 197; numbers not checked against the record |

The older pages (rows 1 to 7) were made under UI round 2 and round 3 (2026-11-16). Their structure differs (`b3d-` classes, a "How it runs" card from `common/nav.js`). They are the contrast case in section 5.

### 4.3 The reworked pages: the one sentence and the network line

| Page | Lead sentence (top of the panel) | "Network at run time" line | Source |
|---|---|---|---|
| 125 | "We remember which parts of a mesh are hidden from where the camera is, and skip drawing them." | "Network at run time: only on a cache miss, about 0.6 % of frames. The cache is filled while running." | `nosp-125-live-cache-rebuilt/index.html` lines 17 and 18 |
| 134-136 | "A small network looks at where the camera is and tells the GPU which parts of a mesh it can skip, because they cannot be seen from there." | "Network at run time: yes, once per camera view." followed by "It reads the camera position and marks the tree nodes of the mesh to skip; then the GPU draws the rest. It ran on the CPU, before the timed draw, and its time is not in the result. The rule (134 / 135 / 136) never runs at run time: after training, it only decides if a network is kept or trained again." | `nosp-134-136-node-pruning/index.html` lines 15 and 16 |
| 145 | "A table tells the GPU which parts of the mesh to draw from where the camera is, so hidden parts are skipped." | "Network at run time: none." followed by "The network filled the table before the run." | `nosp-145-table-vs-live-occlusion/index.html` lines 16 and 17 |
| 146 | "When a light draws its shadows, a small table lists which groups can cast a shadow from there, so only those are tested and drawn." | none: the page has no "Network at run time" line (checked 2026-11-19) | `nosp-146-shadow-caster-table/index.html` line 16 |
| 149-160 | "A small network picks the parts to draw, and its answer is kept while the camera barely moves." | none: the page has no "Network at run time" line (checked 2026-11-19) | `nosp-149-160-gpu-visibility-caches/index.html` line 16 |

### 4.4 Shared engine code (the same on the reworked pages)

| Item | Value or behaviour | Source |
|---|---|---|
| Babylon.js version | `8.56.2` (`CONFIG.babylonVersion`) | `config/constants.js` line 2 on 125, 134, 145 |
| CDN order | `https://cdn.babylonjs.com/v{v}/babylon.js`, then `https://cdn.jsdelivr.net/npm/babylonjs@{v}/babylon.js`, then `https://unpkg.com/babylonjs@{v}/babylon.js`; the first that defines `window.BABYLON` wins | `core/engine.js` lines 4 to 8 and 21 to 35 |
| Engine choice | WebGPU if `navigator.gpu` and `BABYLON.WebGPUEngine.IsSupportedAsync` say yes; otherwise WebGL2 (`engine.webGLVersion === 2`) or WebGL1 | `core/engine.js` lines 37 to 55 |
| Render loop | `engine.runRenderLoop(() => scene.render())`, `ResizeObserver` on the canvas parent, lost and restored WebGL context handled | `core/loop.js` lines 1 to 26 |
| Theme storage key | `nosp-theme`, values `dark` or `light`; storage access in try/catch; without a stored value the choice follows `prefers-color-scheme: light` | `core/theme.js` lines 3 to 27 (145); the hub uses the same key (`index.html` line 203) |
| Theme attribute | `document.documentElement.dataset.theme` set to `dark` or `light` | `core/theme.js` line 30 |
| Engine file 125 vs 145 | identical (checked by `diff`) | this chapter's check |
| Scene file 125 vs 145 | differ (125 takes `extent` and `meshRadius`; 145 takes only `target`) | this chapter's check; `core/scene.js` on each page |

### 4.5 Tuning constants of the reworked pages

| Constant | 145 value | 125 value | 134 value | Meaning | Source |
|---|---|---|---|---|---|
| Babylon version | 8.56.2 | 8.56.2 | 8.56.2 | CDN version | `config/constants.js` |
| Camera alpha, beta | -2.2, 1.15 | -PI/2.6, 1.0 | (not read) | start pose | 145 `CONFIG.camera`; 125 `CONFIG.camera` |
| Camera radius, fov | 4.6, 0.8 rad | (set from extent) | fov 0.42 | start distance and lens | 145 `CONFIG.camera`; 134 `CONFIG.camera` |
| `snapFill` | 0.8 | - | - | "through the camera" lens fills 80 % of the view | 145 `constants.js` line 7 |
| `markerRadius` | 2.3 | - | - | run camera marker distance (display only) | 145 `constants.js` line 9 |
| `path` | fromAngle 0.1, toAngle 0.74, turns 3 | - | - | spiral over the cap of recorded directions | 145 `constants.js` line 11 |
| `capAngle` | 0.78 | - | - | orbit limit inside the cap when seen through the camera | 145 `constants.js` line 13 |
| `playSeconds` | 40 | - | - | one automatic pass along the path | 145 `constants.js` line 15 |
| `cellGrid` | - | 6 | - | illustration: bunny cut into 6 x 6 x 6 cells | 125 `constants.js` line 5 |
| `playFps` | - | 24 | - | declared, but not referenced in `js/main.js` or `ui/*.js` (Open points O-7) | 125 `constants.js` line 7 |
| `PLAY_RATE` | - | 96 frames per second of recorded time | - | playback speed; 1920 frames take 20 s | 125 `js/main.js` line 15 |
| `MISS_HOLD_S` | - | 0.9 s | - | playback stops this long on a miss | 125 `js/main.js` line 17 |
| `treeDepth` | - | - | 4 | depth of the recorded tree at which boxes are drawn | 134 `constants.js` line 17 |
| `shellRadius` | - | - | 6, 10, 16 | the three camera distances (the page uses them as stand-ins for the recorded distances 2, 4, 8) | 134 `constants.js` line 13 |
| `shellSplit` | - | - | 7.75, 12.65 | thresholds between the three distances | 134 `constants.js` line 14 |
| `DIR_COUNT` | 36 | - | - | directions used (the nearest of 3 distances) | 145 `js/main.js` line 15 |
| `FLASH_MS` | - | 700 ms | - | MISS flash length in the readout | 125 `ui/readout.js` line 3 |

### 4.6 Colour tokens

| Name | Dark | Light | Used for | Source |
|---|---|---|---|---|
| 145 `clear` | `#0b0c10` | `#eef1f6` | scene background | `config/constants.js` THEMES |
| 145 `drawn` | `#9fb4d6` | `#6f84ab` | parts sent to the GPU | same |
| 145 `skipped` | `#565d70` | `#a3acbf` | parts the table leaves out (faint) | same |
| 145 `onlyLive` | `#ff7a59` | `#d9482b` | drawn although hidden from the camera (whole mesh mode) | same |
| 145 `dot` / `dotOn` | `#4d5567` / `#58d68d` | `#9aa3b5` / `#1d7a4a` | direction dots / the dots of the row in use | same |
| 145 `marker` / `picked` | `#ffe66b` | `#b8860b` | run camera marker, picked part | same |
| 125 `hit` / `miss` / `skipped` / `accent` | `#58d68d` / `#ffb454` / `#ff6b6b` / `#7fb2ff` | (same in both themes, CONFIG.colors) | cache hit, cache miss, skipped wire, accent | `nosp-125.../config/constants.js` lines 8 to 13 |
| 125 `clear` / `path` / `pathOn` / `ball` | `#0b0c10` / `#5a6478` / `#7fb2ff` / `#7fb2ff` | `#eef1f6` / `#9099ab` / `#2456c4` / `#2456c4` | scene colours | `config/constants.js` lines 18 and 19 |
| 134 categories | visKept `#58d68d`, hidKept `#6f7d99`, removed `#ff6b6b`, hole `#ffd24a` | (CSS tokens `--c-vis`, `--c-hid`, `--c-rem`, `--c-hole`) | the four group categories | `config/constants.js` lines 19 to 24 |
| 134 scene | dark: clear `#0b0c10`, line `#7fb2ff`, tree `#9aa3b5` | light: clear `#eef1f6`, line `#2456c4`, tree `#4a5366` | background, lines, tree boxes | `config/constants.js` lines 27 to 30 |

Unknown theme names fall back to the dark palette (`palette(name)` in each `config/constants.js`).

### 4.7 Dataset modules: what each export holds

| Page | Export | Holds | Source (file, lines) |
|---|---|---|---|
| 145 | `RUN` | verdict PASS, passed 3, total 3, mode full, finished 2026-11-17T18:17:01+00:00, hardware VALID, CPU AMD Ryzen 9 5900HS with Radeon Graphics, GPU NVIDIA GeForce RTX 3080 Laptop GPU, seeds 1337, 2024, 7, 9 meshes, 108 views per mesh, 36 directions | `config/dataset.js` lines 7 to 25 |
| 145 | `TIERS` | 3 tiers (T100k, T250k, T500k): `ratio`, `ciLower`, `ciUpper`, `aa`, `aaHalfWidth`, `baseline` (live16), `tableVsFull` (0.82129, 0.84462, 0.7141), `fullVsLive`, `netVsLive`, `live16VsLive` | `config/dataset.js` lines 34 to 89 |
| 145 | `MESHES` | 9 meshes: `triangles`, `groups`, `fullNs`, `liveNs`, `live16Ns`, `tableNs` (per seed), `netNs`, `drawnLive`, `drawnLive16`, `drawnTable` (per seed), `holes` (per seed), `lookupNs` (per seed) | `config/dataset.js` lines 94 to 430 |
| 145 | `COUNTED`, `CAVEATS`, `SOURCES` | what the frame cost includes (5 items); limits (9 items); source file list (9 rows) | `config/dataset.js` lines 431 to 462 |
| 125 | `RUN` | verdict PASS, passed 3, total 3, `unearned: true`, graduated 2026-11-17, integrity "BROKEN, owner override", `hitShare` 0.9943 | `config/dataset.js` lines 7 to 21 |
| 125 | `SHAPE` | 9 meshes, 8 paths per mesh, 240 frames per path, 3 seeds, step 0.03 rad, warmup 5, repeats 20, 64 draws per query, 512 cache slots, bootstrap 10000, image 1024 x 1024 | `config/dataset.js` lines 23 to 36 |
| 125 | `TIERS` | ratio (0.8431, 0.8708, 0.7471), `ciLower`, `ciUpper`, `gpuOnly`, `cpuShare`, `constant`, `allCells`, `aa`, `aaHalf`, `fallback` | `config/dataset.js` lines 38 to 84 |
| 125 | `MESHES` | 9 meshes with `triangles`, `engine` (FP16 or INT8), `hit`, `fallback`, `inferNs`, `walkNs`, `worst` | `config/dataset.js` lines 86 to 97 |
| 125 | `COUNTED`, `NOT_COUNTED`, `CAVEATS`, `SOURCES` | what counts; what does not count; 9 limits; 6 source rows | `config/dataset.js` lines 99 to 130 |
| 134 | `IDEAS` (keys 134, 135, 136) | per idea: `folder`, `verdict`, `passed`, `total`, `finished`, `hardware`, `hardwareNote`, `rule`, `retries`, `outcome`, `inferenceUs` (61.8 to 338.4 µs), `tiers` (ratio, ciLower, ciUpper, aa, aaHalf, netFull, bfFull), `meshes`, `t100k1` (per seed), `attempts` | `config/dataset.js` lines 34 to 125 |
| 134 | `SETUP` | 9 meshes, 108 views per mesh, 36 directions, 3 shells, 3 seeds, 512 draws per query, 20 timed rounds, 5 warm-up rounds, 1024 x 1024, RTX 3080 Laptop, bootstrap 10000, gate declared 2026-11-13 | `config/dataset.js` lines 12 to 32 |
| 134 | `MESH_TRIANGLES`, `COUNTED`, `CAVEATS`, `SOURCES`, `RULE_CHECKS`, `RULE_COUNT`, `RULE_RESULT`, `TOUR`, `OTHER_PAGES`, `PAGE_NOTES` | triangle counts per mesh; what counts; 8 limits; source list; the three view sets the rule can test; rule results per idea; the three tour steps; the comparison block rows; four notes about the discs | `config/dataset.js` lines 126 to 217 |
| 145 | `STEPS` (in `config/constants.js`) | the three tour texts; `{headline}` is replaced by the headline number | `config/constants.js` lines 51 to 82 |

### 4.8 Scene and logic files: what each does

| File | Job | Key facts | Source |
|---|---|---|---|
| 145 `systems/arms.js` | Decodes the bit-packed masks (table, live, live16, and a removable mask) once; `keeps(arm, v, g)` returns 1 or 0; `LAYER` = drawn 0, skipped 1, onlyTable 2, onlyLive 3 | the function `classify` has a `diff` arm this page does not use; masks checked for the right byte length | `systems/arms.js` lines 19 to 70 |
| 145 `systems/table.js` | Builds the table from the 36 directions; identical masks share one row; `kept` per row; `nearest(d)` picks the recorded direction closest to the camera | row numbers are the page's own (order of first use) | `systems/table.js` lines 1 to 45 |
| 145 `world/views.js` (generated, do not edit) | 108 recorded views (3 distances x 36 directions), `TARGET`, `MESH_NAME` "T100k_3", `TABLE_SEED` 1337, `LOOKUP_NS` 43.75 | the generator is "a one-off extract script"; the source is the run's `run_draw.csv` and `state.json` | `world/views.js` lines 1 to 8 and the data lines |
| 145 `world/masks.js` (generated) | base64 masks and sizes: `GROUP_COUNT`, `VIEW_COUNT`, `ROW_BYTES`, `GROUP_TRIS_B64`, `REMOVABLE_B64`, `TABLE_B64`, `LIVE_B64`, `LIVE16_B64` | very long single lines; not read in full | `world/masks.js` |
| 145 `world/mesh.js` | Decodes the welded mesh (16-bit positions), computes area-weighted normals, first triangle and bounding box per group, and builds 5 layer meshes: drawn, skipped (alpha 0.2), onlyTable, onlyLive, picked | the same vertex trick as the run: one index list per layer | `world/mesh.js` lines 1 to 81 (of 172) |
| 145 `world/mesh_verts.js`, `world/mesh_faces.js` | base64 vertex and face data: `VERT_COUNT`, `VERT_LO`, `VERT_EXTENT`, `VERTS_B64`, `TRI_COUNT`, `INDEX_BYTES`, `FACES_B64` | 86,431 triangles | `world/mesh.js` lines 1 and 2 |
| 145 `world/cameras.js` | The run camera as a ball and sight line, plus one dot per recorded direction; the dots of the row in use are enlarged (scale 1.8) and coloured | display only; drawn close to the mesh | `world/cameras.js` lines 1 to 77 |
| 145 `core/scene.js` | Right-handed scene; ArcRotateCamera with `minZ` 0.05, `maxZ` 200, radius limits 1.2 to 40, `panningSensibility` 0; key light follows the camera; hemispheric fill | the recorded data is right-handed, y up | `core/scene.js` lines 1 to 39 |
| 145 `js/main.js` | The state object `{ arm, through, play, t, dir, view }`; `refresh()` rebuilds the layers and the counter; `setDir`, `setArm`, `setPlay`, `setThrough`, `setTheme`; `onBeforeRenderObservable` plays the path or follows the camera through it; a click on a dot moves the run camera | the headline number is computed here: `Math.round((1 - worst) * 100) + ' %'`, where `worst` is the largest tier ratio | `js/main.js` lines 14 to 238 |
| 145 `ui/guide.js` | Writes the tour, the controls, the counter, the 36-cell strip, the Details block (tables, limits, sources), and handles arrow keys | builds Details from `RUN`, `TIERS`, `MESHES`, `COUNTED`, `CAVEATS`, `SOURCES` | `ui/guide.js` lines 1 to 260 |
| 145 `ui/format.js` | `el`, `faster(ratio)` (for example 0.0105 gives "98.9 % faster"), `micros`, `int`, `pct` | rounding to one decimal | `ui/format.js` lines 1 to 27 |
| 145 `index.html` | Markup: side column (`#side`) and stage (`#stage`); ids used by the code | see section 4.9 | `index.html` |
| 145 `css/style.css` | Layout, both palettes, the two-part picture, the strip, the HUD | 299 lines; not read line by line (Open points, O-18) | `css/style.css` |
| 125 `systems/cache.js` | Replays the cache rule from the record. A stored entry is a ball around a camera that missed; its radius is `scale x 2 x distance x sin(covering radius / 2) x (1 + margin)`; a later camera inside a stored ball is a hit; `soFar(g)` gives the running ratio; `agree` counts how many recorded frames the replay gets right | no Babylon in the file | `systems/cache.js` lines 1 to 87 |
| 125 `systems/mask.js` | ILLUSTRATION: cuts the bunny into grid cells; keeps the cells that face the camera until the kept share of triangles reaches the recorded share | the share is recorded; which cells are skipped is a stand-in | `systems/mask.js` lines 1 to 77 |
| 125 `js/main.js` | Three-step `TOUR`; playback at `PLAY_RATE` 96; `show(g, quiet)` sets frame, hit flag, readout, scene | the tour steps set arm and frame (`first` or `last`) and `play` | `js/main.js` lines 1 to 80 (of 292) |
| 125 `ui/panel.js` | Headline, tour text, controls (Play, slider, Ours / Whole mesh, Outside / The camera), the comparison block, the Details block | the range "lo-hi %" is the min and max of the per-tier gains, rounded to whole numbers (`panel.js` lines 60 to 61) | `ui/panel.js` lines 1 to 301 (partly read) |
| 125 `ui/readout.js` | HIT and MISS lamps, counter, legend; `FLASH_MS` 700 | over the 3D scene | `ui/readout.js` lines 1 to 146 (header read) |
| 125 `world/bunny.js`, `bunny_verts.js`, `bunny_faces.js` | ILLUSTRATION: the Stanford bunny, bundled as JavaScript, never fetched (a fetch failure would blank the canvas) | `bunny_verts.js` 63,410 bytes, `bunny_faces.js` 67,920 bytes, one line each | `world/bunny.js` lines 1 to 146; file sizes from `ls -la` |
| 125 `world/pathviz.js` | REAL positions of the 8 recorded camera paths for mesh T100k_2, scaled so the run's unit radius equals the bunny's radius; REAL balls, one per recorded miss; the marker is the current recorded camera | | `world/pathviz.js` lines 1 to 101 |
| 125 `world/path_data.js` | REAL recorded data: `PATH` with per-frame arrays (1920 frames: 8 paths x 240), `fullGpu`, `netGpu`, `constGpu`, `netCpu`, `netKept`, `netRanges`, `netHit`, `misses`, and header values | "Check: (sum netGpu + sum netCpu) / sum fullGpu = 0.8431" | `world/path_data.js` lines 1 to 11 |
| 134 `systems/state.js` | Pure data logic: `GROUP_COUNT = GROUPS.length / 9`, `VIEW_COUNT = VISIBLE.length`; the removed and kept groups per view and idea and seed | "no Babylon.js here" | `systems/state.js` (header read; 116 lines) |
| 134 `world/data_groups.js`, `world/data_views.js` | GENERATED extracts of the recorded files for mesh T100k_1: group centres, normals, areas, tree levels (`MESH`, `GROUPS`, `TREE_LEVELS`); views, visible groups, mask sets, draw data (`VIEWS`, `VISIBLE`, `MASK_SETS`, `MASK_OF`, `DRAW`) | "read-only copy" | `world/data_groups.js` (6 lines), `world/data_views.js` (11 lines) |
| 134 `world/groups.js` | One disc per recorded group (about 64 triangles), placed at its recorded centre with its normal and area; one base disc per category drawn as thin instances | the triangles are not on the page | `world/groups.js` lines 1 to 92 |
| 134 `world/tree.js` | The recorded tree's inner nodes at one depth as wire boxes; the network gives one keep score per node; a node below the threshold drops its subtree | | `world/tree.js` lines 1 to 50 |
| 134 `ui/panel.js` | Writes the page: idea switch (134, 135, 136), mesh-size choice, rule strip, verdict pill, headline number, Details, comparison block | the headline is `pct[0]`, the gain of the smallest tier (T100k), with a warning box when the hardware record is not VALID | `ui/panel.js` lines 160 to 180 (partly read) |
| 134 `js/main.js` | `enterStep(index)` sets arm, seed, boxes and the camera for each tour step; `flyTo` moves the camera to the shell radius | 187 lines; the rest not read line by line | `js/main.js` lines 117 to 129 |

### 4.9 Element ids the code reads (must exist in `index.html`)

| Page | Ids | Read by |
|---|---|---|
| 145 | `stage`, `renderCanvas`, `tourDots`, `tourTitle`, `tourText`, `tourTry`, `backBtn`, `nextBtn`, `twoPart`, `headline`, `headlineNum`, `themeBtn`, `camSlider`, `playBtn`, `armOurs`, `armWhole`, `throughBtn`, `strip`, `hudDrawn`, `hudOf`, `hudFill`, `hudNote`, `hudRow`, `partLive`, `dockHint`, `detailsBody`, `side` | `ui/guide.js` lines 129 to 147 (`byId`) |
| 134 | `renderCanvas`, `counter`, `countDrawn`, `countAll`, `countSkipped`, `countSeen`, `legend`, `hint`, `tourStep`, `tourTitle`, `tourText`, `tourTry`, `tourBack`, `tourNext`, `ideaSeg`, `ruleList`, `ruleResult`, `armSeg`, `shellSeg`, `seedSeg`, `seedNote`, `boxesBox`, `verdictPill`, `resultIdea`, `headNum`, `headText`, `headWarn`, `headNote`, `details`, `detailsBody`, `netLine`, `themeBtn` | `index.html` (read); `ui/panel.js` and `js/main.js` (partly read) |
| 125 | `renderCanvas`, `panelHost`, `stage`, `statusHost` | `js/main.js` lines 1 to 40 (read) |

If an id is missing, the code throws `the page is missing the element #<id>` (145, `ui/guide.js` line 8) and the page does not start.

### 4.10 The "Details" block: what it always holds (reworked pages)

| Block | 145 | 125 | 134 |
|---|---|---|---|
| Run line | "Full run of <date>: PASS 3/3 size tiers, 9 meshes, 108 views each, 3 training seeds, on the RTX 3080 Laptop GPU." (`ui/guide.js` lines 45 to 63) | "Result = worst of 3 seeds, every cost counted." (`ui/panel.js` line 232) | the verdict line per idea (`ui/panel.js` line 188 to 200) |
| Table | per tier: table vs live culling, table vs whole mesh, whole mesh vs live culling, network every frame vs live culling | per tier: ratio, CI, GPU only, CPU share, constant, all cells, A/A, fallback | per idea and tier |
| Per mesh | parts, parts the table draws, wrongly missing parts per view, row lookup (ns) | per mesh: triangles, engine, hit share, fallback share, mean inference, walk time, worst ratio | per mesh ratio |
| Where it comes from | the table's origin (idea 100's network, idea 132's merge, one table per seed) | the cache rule | the usable-network rule and retries |
| What counts | `COUNTED` | `COUNTED` and `NOT_COUNTED` | `COUNTED` |
| Limits | `CAVEATS` | `CAVEATS` | `CAVEATS` |
| Sources | `SOURCES` | `SOURCES` | `SOURCES` |

### 4.11 Gains quoted on the reworked pages (computed from the recorded ratios)

Gain = (1 - ratio) x 100, the rule the dataset comments state (`config/dataset.js` line 3 on 145, line 3 on 134).

| Page | Tier | Ratio (recorded) | Gain shown | Source of the ratio |
|---|---|---|---|---|
| 145 | T100k | 0.010543034 (vs live culling) | 98.9 % | `config/dataset.js` TIERS |
| 145 | T250k | 0.010169901 | 99.0 % | same |
| 145 | T500k | 0.009726024 | 99.0 % | same |
| 145 | (headline) | worst = largest ratio = T100k | "99 %" | `js/main.js` line 61 to 62 |
| 145 | table vs whole mesh | 0.82129, 0.84462, 0.7141 | 17.9 %, 15.5 %, 28.6 % | `TIERS.tableVsFull`; the CAVEATS text says 15.5 to 28.6 % |
| 125 | T100k | 0.843137622 | 15.7 % | `config/dataset.js` TIERS |
| 125 | T250k | 0.870777573 | 12.9 % | same |
| 125 | T500k | 0.747118085 | 25.3 % | same |
| 134 | T100k | 0.968832385 (idea 134) | 3.1 % | `config/dataset.js` IDEAS[134].tiers |
| 134 | T250k | 0.900233566 | 10.0 % | same |
| 134 | T500k | 0.819272491 | 18.1 % | same |

The hub says "13-25 %" for 125 and "about 3 %, 10 % and 18 %" for 134-136. Both match these numbers when rounded.

### 4.12 Colours, fonts and sizes of the panel (CSS tokens)

The CSS files were not read line by line (Open points, O-18). The token names are listed where the code writes them: `--c-vis`, `--c-hid`, `--c-rem`, `--c-hole` (134, `config/constants.js` lines 20 to 23). The hub's tokens are on `:root` and `:root[data-theme="light"]` (`index.html` lines 8 to 35), with a dark default and `color-scheme` set per theme.

## 5. The design rules

These are the owner's rules for the reworked pages. Source for each is given. The "Status" column says whether the rule is in the code, in a brief, or only in the todo text.

| # | Rule | Source | Status |
|---|---|---|---|
| D1 | A guided demo: a three-step tour, problem, what we do, result, with large Back and Next buttons. | todo `babylon-pages-rework` (line 35); memory note `babylon-pages-simple-interactive` (paraphrase) | in code: `STEPS` (145), `TOUR` (134), `TOUR` (125 `js/main.js` lines 19 to 23) |
| D2 | One plain sentence at the top, saying what the idea does. | todo `babylon-pages-rework`; owner item 122 (m) | in code: lead paragraph of each `index.html` |
| D3 | Directly under the sentence, a "Network at run time: ..." line: whether and when a network runs, and on which device or where it runs. | todo `babylon-pages-say-where-the-network-is`; owner item 122 (m) | in code on 125, 134-136 and 145; not on 146 and 149-160 (section 4.3) |
| D4 | A two-part picture for 145: "Before the run: the network fills the table" and "Each frame: look up one row, draw". | todo `babylon-pages-say-where-the-network-is` | in code: `index.html` lines 19 to 56 |
| D5 | The comparison block of three kinds of caching: table (145, filled before the run, no network at run time), live cache (125, filled on a miss, network on a miss about 0.6 % of frames), onion (stored answers with a safe zone). | todo `babylon-pages-say-where-the-network-is` | in code: 145 `index.html` lines 74 to 81; 125 `ui/panel.js` lines 165 to 167 (wording differs, O-9) |
| D6 | The viewer drives the scene: the camera (drag, scroll, click a dot), a slider for the camera position, the switch "Ours / Whole mesh", and "See through the camera". | todo `babylon-pages-rework`; `UI_ROUND_3.md` section 4 | in code (145, 125, 134) |
| D7 | Each tour step changes the scene (what is drawn, where the camera is, whether it flies). | `UI_ROUND_3.md` section 3 ("Each stage changes what the scene shows") | in code: section 2.4 |
| D8 | Live counters: how many parts are drawn of how many; how many are skipped; how many are hidden from the camera. | `ui/guide.js` `update()` (145); `countDrawn` ids (134); HIT/MISS counter (125) | in code |
| D9 | One headline number, in %, computed from the recorded data, not typed in. | todo `babylon-pages-rework`; code: `js/main.js` line 61 to 62 (145); `ui/panel.js` line 171 (134) | in code |
| D10 | Tables, per-tier numbers and sources are folded behind "Details". | todo `babylon-pages-rework`; `index.html` `<details>` blocks (145 line 83, 134 line 82, 125) | in code |
| D11 | Few and large controls. | todo `babylon-pages-rework`; class `btn-big` and `g-big` in the markup | in code |
| D12 | Little text; plain words; percentages, not ratios (ratios are only in the data tables). | `UI_ROUND_3.md` section 1 (rule carried over); todo `babylon-pages-rework` | in code in the panels; the Details tables use ratios in names only |
| D13 | Honest statement of the weak points and limits: an INVALID hardware record, costs outside the gate, a faster reported arm, wrongly hidden parts. | todo `babylon-pages-rework` ("holes"); `CAVEATS` of each page; `UI_ROUND_3.md` section 1 (Limits) | in code: `CAVEATS` lists (section 6.4) |
| D14 | Measured versus illustration labels, on every scene element and in the Details. | `UI_ROUND_2.md` section 3 ("Measured vs illustrated"); `UI_ROUND_3.md` Rules | in code: 125 `world/bunny.js` header, 125 `systems/mask.js` header, 134 `PAGE_NOTES` |
| D15 | Plain colour names for the scene (drawn, skipped, hidden, the run camera) with a legend or a hint. | code: `THEMES` (145), `categories` (134), `hint` (134), `hudNote` (145) | in code |
| D16 | Theme: a dark and a light palette, remembered; the choice follows the system setting at first visit. | `UI_ROUND_2.md` section 1; `core/theme.js` | in code on the three pages (manual check still wanted for light theme, O-2) |
| D17 | The page works at phone width (panel above the stage; no horizontal scroll). | `UI_ROUND_2.md` section 2 ("must still work at phone width"); todo `babylon-pages-rework` ("Not checked: phone width") | not yet checked (O-1) |
| D18 | Every number comes from a recorded file; no number is invented. | `UI_ROUND_3.md` section 2; each `config/dataset.js` header | in code as comments; manual check |
| D19 | The one sentence, the network line and the verdict use the owner's terms: "PASS", "graduated", "BROKEN, owner override" are shown as recorded. | todo `babylon-pages-rework`; `config/dataset.js` (125 `RUN`) | in code |
| D20 | The page never times anything in the browser. "This page does no timing. The browser draw only displays the recorded masks." | 145 `config/dataset.js` CAVEATS | in code (text) |

## 6. Rules: numbered, with source and enforcement

The "Enforcement" column names a guard by file or test name where one exists. Where none exists, the word is "manual check". No lint or test in the repository covers `.dsh/artifacts/` (a grep of `tests/`, `tools/docs/` and `tools/runq/` for `dsh` and `artifacts` found no check of the pages. The first matches were C++ tests and the examples manifest lint, `tests/lint/test_examples_manifest.py`, which checks the C++ examples).

| # | Rule | Source | Enforcement |
|---|---|---|---|
| R-1 | Pages are static files: HTML, JavaScript modules and CSS. No build step. | `DEPLOY_VERCEL.md` line 3 ("There is no build step"); `vercel.json` `buildCommand: null` | manual check |
| R-2 | Babylon.js is loaded from the CDN at run time, in the order given in section 4.4. | `core/engine.js` lines 4 to 8 | manual check |
| R-3 | Links and imports are relative, with no leading slash and no `file:`, `C:\`, `localhost` or `../` out of `.dsh/artifacts/`. | `DEPLOY_VERCEL.md` lines 65 to 70 (check made 2026-11-18) | manual check (no script in the repository; the check was made by a worker and is recorded only in the document) |
| R-4 | The page works from a plain static server, and from a sub-path (`/site/nosp-.../index.html`). | `DEPLOY_VERCEL.md` line 67 | manual check |
| R-5 | ES modules need a server. A page opened from disk (`file://`) shows a blank scene. | `serve.bat` lines 2 to 4 (comment); todo `winning-ideas-interactive-examples` (line 193, "module pages are blank from file://") | manual check (the reworked pages were opened through the server, per todo line 35) |
| R-6 | The shared back link: each page links back to the hub (`../index.html`) with the label "All examples". `common/nav.js` adds one if the page has none. | `common/nav.js` lines 54 to 88; 125 `index.html` line 15 (own link, kept); 134 and 145 have no link in markup, so `nav.js` adds one above the title | manual check |
| R-7 | The reworked pages do not get the "How it runs" card. That card is keyed to the older pages' folder names in `RUNS`. | `common/nav.js` lines 90 to 134 (no key for 125, 134, 145) | code; the absence is intentional only by inference (O-14) |
| R-8 | Theme button: `aria-pressed`, the `nosp-theme` key, try/catch on storage. | `core/theme.js` lines 3 to 27; `index.html` line 122 (hub) | manual check |
| R-9 | The hub links to each page with a relative path (`nosp-<folder>/index.html`). | `.dsh/artifacts/index.html` lines 129 to 185 | manual check |
| R-10 | A page's numbers are read from its own `config/dataset.js`, which names the source file and key for each number. | comments at the top of each `config/dataset.js` | manual check |
| R-11 | A verdict that is not VALID on the hardware record is shown with a warning. | 134 `ui/panel.js` lines 175 to 178 (`headWarn`); 134 `CAVEATS` (135 and 136 INVALID) | code; manual check that every reworked page with an INVALID record shows the warning |
| R-12 | The headline number is the weakest case the test needs to pass, or the smallest gain (the code says which). | 145 `js/main.js` lines 60 to 62 (largest ratio); 134 `ui/panel.js` lines 166 to 171 (smallest tier) | code; the choice is recorded in comments only (O-11) |
| R-13 | Winners are read-only: a page never changes a winner's folder, numbers or verdict. | todo `babylon-pages-rework` line 35 ("Winners are read-only"); owner item 119 (the pages are built and not run) | manual check |
| R-14 | No timed run while a browser renders; no git command, agent or session turn during a timing. | todo `babylon-pages-rework` line 35; memory rule `no-git-or-agents-during-timing` (in the notes folder) | manual check; the run queue's own guards are in `tools/runq/lanes.py` |
| R-15 | Workers build only their own page folder, without a server, a browser or any run. Only `node --check` is allowed. | `.ignore/context/artifact_briefs/UI_ROUND_2.md` and `UI_ROUND_3.md` "Rules"; owner item 119 ("build only, no flow run, no training, no timing") | manual check |
| R-16 | Each page is checked in the browser by the main session before it is called done. | todo `babylon-pages-rework` line 35 ("Checked in the browser as a first-time viewer before it is called done") | manual check |
| R-17 | A page is "done" only when the owner's own look says it is easy to understand. | todo `babylon-pages-rework` line 42 (`babylon-node-pruning-page`, "The owner's look is still wanted") and line 35 | manual check (owner) |
| R-18 | Publishing: the owner does the login and the deploy. The main session prepares only. | owner item 122 (g); todo `vercel-artifact-prep` (line 42) | manual check |
| R-19 | Before publishing, the owner decides on the internal briefs and on the owner quotes inside the code comments. | `DEPLOY_VERCEL.md` lines 40 to 55 | manual check (owner) |
| R-20 | A page is linked from `.dsh/artifacts/index.html` only after its checks pass. | todo `babylon-pages-rework` (the three pages are linked from the hub, owner item 119) | manual check |
| R-21 | Only an idea with a result worth showing gets a page; winners first. | todo `winning-ideas-interactive-examples` (line 193) | manual check |
| R-22 | Visible things must not claim more than the record: a "PASS" with an "unearned" flag or a BROKEN integrity mark is shown with its flag. | `config/dataset.js` (125 `RUN.unearned`, `RUN.integrity`); 125 `ui/panel.js` line 217 (verdict line) | code (text); manual check |
| R-23 | Nothing on the public pages names a person, an e-mail address, a token or a user path. | `DEPLOY_VERCEL.md` lines 65 to 70 ("Privacy search: no personal names ...") | manual check; the check was made 2026-11-18 and recorded in the document |
| R-24 | Scene data are generated extracts, not live reads. A generated file says "do not edit" or "GENERATED". | 145 `world/views.js` line 1 ("Generated by a one-off extract script ... do not edit"); 134 `world/data_views.js` line 1 | manual check |

## 7. Worked examples (from files in the repo)

### 7.1 A hub entry (the 125 page), `.dsh/artifacts/index.html` lines 169 to 174

```html
    <li>
      <div>
        <a href="nosp-125-live-cache-rebuilt/index.html">nosp-125-live-cache-rebuilt/</a><span class="ideas">idea 125</span>
      </div>
      <div class="what">Live occlusion mask cache (PASS, graduated; 13-25 % faster than the whole mesh, every cost counted).</div>
    </li>
```

What to notice: the link is relative; the tag names the idea; the description carries the verdict and the headline range, and each number matches `config/dataset.js` TIERS (section 4.11).

### 7.2 The 145 tour, step 3, `config/constants.js` lines 72 to 81

```js
  {
    title: 'The result',
    text:
      '{headline} faster than live GPU culling. You now look through the camera: the picture should look the same, with far fewer parts drawn. The catch: 0 to 1.3 parts per view are wrongly missing. Those are the network’s mistakes, replayed from the table.',
    tryIt: 'Flip between Ours and Whole mesh: the counter changes, the picture barely does.',
    arm: 'ours',
    through: true,
    play: false
  }
```

What to notice: `{headline}` is replaced by `ui/guide.js` (`s.text.replace('{headline}', info.headline)`, line 166). The number "0 to 1.3" is typed in the text, not computed. The file's own comment says it comes from `README.md` and `GRADUATION.md` of the idea. A checker must compare it with `MESHES[].holes` (section 6, checklist B, item 9). Open point O-8 covers the lookup-time numbers in the comment ("43 to 95 ns").

### 7.3 A real verdict excerpt, as copied into the 145 page

From `playground/_output/145_table_vs_live_occlusion/full/verdict.json`, as the page copies it into `config/dataset.js` lines 7 to 16 (`hardwareRecord` comes from the run's provenance and `hardware_run.md`, per the dataset header):

```text
"verdict": "PASS",
"passed": 3,
"total": 3,
"mode": "full",
"finished_utc": "2026-11-17T18:17:01+00:00",
"gate": "for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes ... (truncated)"
```

What to notice: the page copies the run's own fields, and the `gate` text is the full rule in the file. Any change to the gate of a run must be copied again into the page's `config/dataset.js`.

### 7.4 The 134 headline logic, `ui/panel.js` lines 166 to 171

```text
    // headline: the weakest size, because the test needs every size to pass
    ...
    $('headNum').textContent = pct[0]
    $('headText').textContent =
      'less GPU time than back-face culling alone on the smallest meshes (100k triangles). ' + pct[1] + ' at 250k, ' + pct[2] + ' at 500k.'
```

What to notice: the comment says "the weakest size"; the value shown is the smallest gain (tier T100k, 3.1 % for idea 134, section 4.11). The text under the number names the size, so the reader is not misled. The 145 page uses the same idea in another form: its headline is the largest ratio (the smallest gain against live culling).

### 7.5 A todo line, `.ignore/todo/todo.md` line 35 (shortened, with the done text)

```text
- [x] 🔥 **HIGH PRIORITY** 🆕 **babylon-pages-rework** (owner, 2026-11-17 night: ...): rework the three pages in `.dsh/artifacts/` as guided demos: ... Checked in the browser as a first-time viewer before it is called done. Winners are read-only. No timed run while the browser renders. DONE 2026-11-18: the three pages (125, 145, 134-136) rebuilt ... Not checked: phone width, light theme. Weak point: the 134-136 mesh is drawn as discs per leaf. The owner's look is still wanted.
```

What to notice: the todo line is the record. It lists what is not checked. A todo line may be marked DONE while items are still open.

### 7.6 A queue line for the Vercel step (`.ignore/todo/queue.md` line 175)

```text
- [x] Vercel preparation of `.dsh/artifacts` (owner deploys; privacy points to decide) (todo: vercel-artifact-prep)
```

## 8. Checklists

### 8.A Builder checklist (worker, one page folder)

1. [ ] Read the brief. Note the folder name, the idea number, the recorded folder under `playground/_output/`, and the verdict file.
2. [ ] Stay inside the one page folder. Do not touch the hub, `serve.bat`, another page, or `common/`.
3. [ ] Start from the closest reworked page. Copy `core/`, `css/`, `js/` layout and `ui/` helpers, then change only what the idea needs.
4. [ ] Write `config/dataset.js` first. Put the source file and key in a comment for each number. Copy numbers exactly. Compute percentages as (1 - ratio) x 100 in code, never by hand.
5. [ ] Write `config/constants.js`: `CONFIG.babylonVersion` is `8.56.2` (or the version the run names), the camera, `THEMES` for dark and light, `palette()`, and `STEPS` (three steps).
6. [ ] Write the tour texts in plain words: one step per idea of the problem, what we do, the result. Each step changes the scene.
7. [ ] Write the one plain sentence and the "Network at run time" line in `index.html`, directly under the title. Say whether a network runs, when, and on which device. Use the sentences of section 4.3 as models.
8. [ ] Give the page two or more viewer controls (camera, slider, switch) that change the scene.
9. [ ] Add one headline number in %, computed from the data. Name the tier or the mesh it refers to.
10. [ ] Put tables, per-tier numbers, limits and sources behind `<details>` ("Details").
11. [ ] Label every illustration as illustration (bunny, cell grid, disc per leaf). Label every recorded element as recorded.
12. [ ] Write the limits (`CAVEATS`) in full, including the weak points: an INVALID record, a faster reported arm, costs outside the gate, a mesh with no gain, holes.
13. [ ] Put the theme button (`#themeBtn`) and the `nosp-theme` storage key in place, with try/catch.
14. [ ] Make sure each `id` the code reads exists in `index.html` (section 4.9).
15. [ ] Run `node --check` on each `.js` file. Re-read every `import` and check the name exists in the file it comes from.
16. [ ] Do not run the page, do not start a server, do not open a browser, do not run any timed or training job.
17. [ ] Report to the main session: what changed, per section; which interactions were added; what is measured and what is illustration; anything unsure.

### 8.B Checker checklist (main session, in the browser)

1. [ ] No timed run is in progress. The run queue is not timing. No git command or agent runs during the check.
2. [ ] Start the server from `.claude/launch.json` (`nosp-artifacts`) or `.dsh/artifacts/serve.bat`. Port 8765.
3. [ ] Open the hub `http://127.0.0.1:8765/index.html`. The new entry is there; its link opens the page; its description matches the page's headline.
4. [ ] Open the page. Read the console: no red errors. Expect `[scene3d] Babylon.js loaded from ...`, `[scene3d] engine: ...` and `[scene3d] ready (...)`.
5. [ ] The panel shows the one sentence, the "Network at run time" line, and the tour at step 1. The scene is visible; no red error box.
6. [ ] Click Next and Back through all three steps. Each step changes the scene (what is drawn, camera position, play state). Keyboard arrows also move the tour.
7. [ ] Use each control at least once: the camera drag, the slider, the switch, the Play button, the "See through the camera" button, the strip or dots if present.
8. [ ] Compare the counters with the recorded numbers. For 145 (scene mesh T100k_3, 86,431 triangles, `world/views.js` and `world/mesh_faces.js`): the "parts drawn" count and the "% of the mesh left out" come from the masks, so compare them with the per-view values of the recorded run (the group total is `GROUP_COUNT` in `world/masks.js`, not read for this chapter). For 125: the miss count and the miss share against `MESHES[]` for the scene mesh T100k_2 (its own `hit` value was not read; 0.9943 is the hit share on 7 of 9 meshes, which would give about 0.6 % misses). For 134 (scene mesh T100k_1): the leaf counts against `MESH_TRIANGLES` and the recorded `kept` values in `world/data_views.js`.
9. [ ] Check the numbers in the tour text against `config/dataset.js`: the headline, the ranges, the holes text (145 "0 to 1.3 parts"), the lookup time in the comment (145 "43 to 95 ns", see O-8).
10. [ ] Open Details. Tables fill in; no `NaN`, no `undefined`, no `Infinity` in any cell; the sources list is complete.
11. [ ] Narrow window, about 380 px wide: the panel stacks, no horizontal scroll, buttons are reachable. Phone width: the same test in the emulated mobile preset (open in a separate step).
12. [ ] Light theme: toggle the theme button. Text is readable (contrast at least 4.5:1, per `UI_ROUND_2.md` section 1). The scene background changes.
13. [ ] Reload the page. The stored theme is remembered. With storage blocked, the page still works.
14. [ ] Check the "How it runs" card is absent (intentional, O-14) and the back link "All examples" is present once, above the title.
15. [ ] Check that every measured/illustration label is present on the page (bunny, discs, cells).
16. [ ] Check that the limits and the weak points are visible in Details (INVALID record, unearned flag, integrity mark, a mesh with no gain, holes).
17. [ ] Stop the server. Record in the todo entry what was checked and what was not checked. Use the words "checked in the browser" only for the steps done.

## 9. Common mistakes and their fix

| Mistake | What the files record | Fix | Source |
|---|---|---|---|
| The page is opened from disk by double click and shows blank | Module pages need a server; the launcher says so | Start `serve.bat` or the `nosp-artifacts` preview | `serve.bat` lines 2 to 4; todo `winning-ideas-interactive-examples` line 193 |
| A worker starts a server, a browser or a run | Owner rule: build only | Worker stops after `node --check`; the main session checks | `UI_ROUND_3.md` Rules; owner item 119 |
| A worker edits another page or the hub | Brief rule: stay in your own folder | Revert the edit; ask the main session to route it | `UI_ROUND_2.md` and `UI_ROUND_3.md` Rules |
| A number is typed in from memory | Rule: every number from a recorded file | Copy from the file, name the file and key in a comment | `UI_ROUND_3.md` section 2; each `config/dataset.js` header |
| A number is in the text but not in the data (for example the "about 55 ns" that the 145 tour used to carry; see O-8) | Open point O-8 | Compute the text from the data or name the source of the number | `config/constants.js` (145) lines 53 and 67; `ui/guide.js` line 86 |
| The bunny rendered inside out | Winding fixed in the bunny builder (`flipped` index array) | Keep the fix when the bunny is copied to another page | `UI_ROUND_2.md` section 1 and 3 (kept winding fix, brief); todo `winning-ideas-interactive-examples` line 193 |
| A layout fault on the 125 page | Fixed by the main session when the page was opened | Check the layout in a narrow window before the call "done" | todo `babylon-pages-rework` line 35 ("one layout fault on 125 fixed") |
| A hidden weak point is not shown | The 145 headline is against live culling; the harder comparison is in Details | Show the harder comparison next to the headline, or name it in the sentence | 145 `CAVEATS` line 3; `index.html` line 71 |
| A 134 mesh with no gain is used as the scene mesh without saying so | T100k_1 has a worst-seed ratio of 1.0000 (134, 135) and 0.9998 (136) | Say so in the scene caption and in Details (done on the page) | 134 `config/dataset.js` CAVEATS line 1 |
| The "PASS" is shown without its flags | 125 is "unearned" and its integrity mark is BROKEN with an owner override | Show the flags in Details and in the run line (done on 125) | 125 `config/dataset.js` RUN; `ui/panel.js` line 217 |
| The invalid hardware record is hidden | 135 and 136 hardware records are INVALID | Show a warning box (134 `headWarn`) | 134 `ui/panel.js` lines 175 to 178; 134 CAVEATS |
| Holes are presented as a pass or fail | Holes are reported, never gated (145 CAVEATS line 4; 134 COUNTED line 5) | Name them as reported only | 145 `CAVEATS`; 134 `COUNTED` |
| A timed run is disturbed by a browser | Todo rule | Check the page only when no timing runs; use a silent watcher during timing | todo `babylon-pages-rework` line 35; memory rule `no-git-or-agents-during-timing` |
| The hub's link to a page is wrong after a rename | The link is relative | Check each link after a folder rename | `DEPLOY_VERCEL.md` lines 65 to 70 |
| The build uses the wrong engine version | Each page pins `babylon: 8.56.2` | Keep one version on all pages unless the brief names another | `config/constants.js` on 125, 134, 145 |
| A page is called done before the owner's look | Todo: "The owner's look is still wanted" | Keep the todo open until the owner has seen it | todo `babylon-pages-rework` and `babylon-node-pruning-page` |
| The root hygiene lint flags `.dsh` | `.dsh` is not in `tests/lint/root_allowlist.txt`; not run here (O-6) | Decide: allow `.dsh` or move the folder; do not change the allowlist without the owner | `tests/lint/root_allowlist.txt`; `.agents/AGENTS.md` rule 10 |

## 10. Open points

Each point says what is missing or conflicting, and where it is.

| # | Open point | Where |
|---|---|---|
| O-1 | Phone width not checked on the three reworked pages. | todo `babylon-pages-rework` line 35 ("Not checked: phone width, light theme") |
| O-2 | Light theme not checked on the three reworked pages. | same |
| O-3 | The owner's look is still wanted before the three pages are called done. | todo `babylon-pages-rework` and `babylon-pages-say-where-the-network-is` (line 35 and 36) |
| O-4 | The mesh of 134-136 is drawn as discs, one per leaf; the triangles are not on the page. | todo line 35 ("Weak point"); 134 `CAVEATS` line 2 |
| O-5 | The todo `babylon-node-pruning-page` is still open (`- [ ]`) while the queue line 159 records the page as DONE. | `.ignore/todo/todo.md` line 30; `.ignore/todo/queue.md` line 159 |
| O-6 | `.dsh/` is not in `tests/lint/root_allowlist.txt` (checked 2026-11-19). `.agents/AGENTS.md` line 244 (under rule 10) says `.ignore/archive/` holds retired root content (`PDF`) and that `.dsh/artifacts/` holds the interactive pages. So AGENTS.md names the folder as live, but the root lint allowlist does not list it. Not run here. | `tests/lint/root_allowlist.txt`; `.agents/AGENTS.md` line 244; `.ignore/archive/` |
| O-7 | `CONFIG.playFps` (24) in 125 `config/constants.js` line 7 is not referenced in `js/main.js` or `ui/*.js`; `PLAY_RATE` (96) is used instead. The comment on `playFps` and the code disagree. | 125 `config/constants.js` line 6 to 7; `js/main.js` line 15 |
| O-8 | Resolved in the step texts on 2026-11-19: the 145 tour no longer gives a lookup time (the old "about 55 ns" is not in the page). The comment in `config/constants.js` line 53 still gives "43 to 95 ns" and "0 to 1.3 parts" from README.md and GRADUATION.md, which were not opened for this review. The `MESHES` lookup range was not checked (unverified). | 145 `config/constants.js` lines 53 and 76; `config/dataset.js` MESHES `lookupNs`; `world/views.js` line 5 |
| O-9 | The three-kinds comparison is worded differently on 125 (panel) and 145 (`index.html`). | 125 `ui/panel.js` lines 165 to 167; 145 `index.html` lines 77 to 79 |
| O-10 | The 125 hub entry says "PASS, graduated" and the page says "unearned" and "integrity BROKEN, owner override". The hub does not show the flags; Details does. Whether the hub should show them is not recorded. | 125 `index.html` line 173; `config/dataset.js` RUN |
| O-11 | Headline choice is in comments only: 145 uses the largest ratio (weakest gain, T100k, 98.9 % against live culling); 134 uses the smallest gain (T100k, 3.1 %). The rule is not written as a rule anywhere. | 145 `js/main.js` lines 60 to 62; 134 `ui/panel.js` lines 166 to 171 |
| O-12 | The 145 headline (99 %) is against live culling. The harder comparison (table vs whole mesh, 15.5 to 28.6 %) is in CAVEATS and Details, not next to the headline. The owner's decision on which comparison is the headline is not recorded. | 145 `index.html` line 71; `config/dataset.js` CAVEATS line 3 |
| O-13 | The vercel todo says "about 500 links checked"; `DEPLOY_VERCEL.md` line 67 says every reference in 190 files was checked. Both can be true; the counts were not reconciled. The check script is not in the repository (a grep of `tests/`, `tools/docs/`, `tools/runq/` found none). | `.ignore/todo/todo.md` line 42; `DEPLOY_VERCEL.md` lines 65 to 70 |
| O-14 | `common/nav.js` gives the "How it runs" card only to the older pages (keys in `RUNS`, lines 90 to 134). The three reworked pages have their own network line and no card. Whether this is meant is not recorded. | `common/nav.js` lines 90 to 134, 136 to 163 |
| O-15 | The reworked pages use the older `nav.js` back link logic: 125 keeps its own link; 134 and 145 get one from `nav.js`. Nothing records this as a choice. | `common/nav.js` lines 54 to 88; the three `index.html` files |
| O-16 | There is no written rule on whether a page may be made for an idea that is not a winner or an earned PASS. The hub lists winners and earned passes only. | `.ignore/todo/todo.md` line 193; hub `index.html` |
| O-17 | The owner's design rules exist in four places (the todo text, the two UI briefs, the notes file) and in the three pages' own comments. There is no single rules file for pages. This chapter collects them in section 5. | `.ignore/todo/todo.md` lines 35 and 36; `UI_ROUND_2.md`; `UI_ROUND_3.md` |
| O-18 | Not read line by line in this chapter: all CSS files (`css/style.css` on 125, 134, 145); `js/main.js` of 134 after line 129; `systems/state.js` and `world/groups.js` and `world/tree.js` of 134 (headers only); `ui/panel.js` of 125 (partly); `core/scene.js`, `core/loop.js` and `core/theme.js` of 125 (headers and diff only); the generated data files of 145 and 125 (`world/masks.js`, `world/mesh_verts.js`, `world/mesh_faces.js`, `world/bunny_verts.js`, `world/bunny_faces.js`, `world/path_data.js`) except their headers. | this chapter's read list |
| O-19 | The launcher `.claude/launch.json` uses `tools/training/.venv/Scripts/python.exe` as a relative path. The venv exists in this checkout (checked 2026-11-19). `serve.bat` falls back to `python`. | `.claude/launch.json` line 6; `serve.bat` line 9 |
| O-20 | The older pages (`nosp-winning-ideas`, `nosp-09` to `nosp-119`) are not reworked. Their "How it runs" card carries the inference audit date 2026-11-16 (`common/nav.js` line 154). Whether they are to be reworked the same way is not recorded. | `common/nav.js` line 154; todo `babylon-pages-rework` covers only 125, 145, 134-136 |
| O-21 | `DEPLOY_VERCEL.md` says `nosp-winning-ideas/verify-imports.mjs` is a dev check and public. Its use is not described anywhere in this chapter's sources. | `DEPLOY_VERCEL.md` line 47 |
| O-22 | The memory note on the pages is outside the repository. The rules in this chapter paraphrase it. | notes folder, file `babylon-pages-simple-interactive` |
