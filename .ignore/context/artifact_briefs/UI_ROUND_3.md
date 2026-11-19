# UI round 3 (owner, 2026-11-16): shared brief for every example page

Owner feedback: "some of them good some of them bad, they are either too verbose, they dont have a field that just state what is the current conclusion, a general description, and dont show multiple stages, they lack some interactivity".

Each worker changes ONLY its own page folder under `.dsh/artifacts/`. Keep: the bunny winding fix (`flipped` index array), every measured number exactly as it is (verified against the recorded runs), the theme button, the "show cells" toggle, the graphs, the "illustration" labels, `serve.bat` loading (ES modules served over http; the 75 page also loads from file://, keep that).

## 1. Less text

- Cut every paragraph to its point. Panel text: at most one short sentence per item; no paragraph longer than 3 lines at 380 px width.
- Move long caveats into one collapsed `<details>` "Limits of this page" at the bottom of the panel.
- Plain words; numbers as simple % ("18 % faster"), not ratios, except in the data tables.

## 2. A fixed header: Conclusion + description

At the top of the panel, always visible (not collapsible), in this order:

- **Conclusion** (a highlighted box): the verdict word (PASS / FAIL / BLOCKED) as a badge, then ONE line with the measured headline number from the page's own verified data (e.g. "PASS: 3-18 % faster than back-face culling on all 3 size tiers").
- **What it is** (2-3 sentences max): what the idea does, in plain words, for someone who never saw the project.

Take the verdict and numbers ONLY from data already on the page (its config/data files). Do not invent or recompute numbers.

## 3. Stages, one after another

Add a stage stepper (buttons "1 2 3 4" plus Prev / Next, keyboard arrows, and a "Play" that steps every ~2.5 s) that walks through the idea's pipeline on the 3-D scene, one stage per step, each with a one-line caption:

1. Input: the mesh alone.
2. Structure: the split / cells / tree / probes the idea builds (draw them).
3. Decision: what the network or rule picks for the current view (highlight it).
4. Result: the outcome against the baseline (the graph or numbers, the winning part highlighted).

Adapt the stage names to the idea (e.g. 106: lights -> tiles -> per-tile lists -> shading cost; 119: probes -> per-view choice -> image error vs blend). Each stage changes what the scene shows. The free orbit still works in every stage. Measured vs illustration labels stay per stage.

## 4. More interactivity

At least two of:

- a slider for the idea's main parameter (split depth, tile size, cell size, probe count, tau...) that redraws the illustration live (illustration only: label it; measured numbers do not change with it);
- click (pick) a cell / node / tile / probe in the scene to show its details in a small inspector (triangle count, cost, which side, etc.);
- a "play recorded views" button that animates the camera through the recorded view directions and updates the per-view readout and the graph marker (only on pages with per-view recorded data: 14, 75);
- hover tooltips on the graph's bars or points showing the exact value.

## Rules

No builds, tests or python; only `node --check` on your .js files. No git commands. Stay inside your page folder; never edit another page, the hub `index.html` or `serve.bat`. If the page works from a local server only, keep it that way. After editing, re-read your files for broken imports (a missing export or a renamed symbol blanks the page), and check every `import` names an existing export.

Report: what changed per section (1-4), which interactions you added, what is measured vs illustration, and anything unsure.
