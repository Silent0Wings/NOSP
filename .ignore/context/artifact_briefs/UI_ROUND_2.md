# UI round 2 (owner, 2026-11-16): shared brief for every example page

Owner request: "dark mode buttons, ui advancement and other consideration like viewing the spatial cells toggle and how it changes per view, maybe a graph when needed".

Each worker changes ONLY its own page folder. Keep the main session's bunny winding fix (`flipped` index array in the bunny builder) and every measured number exactly as it is (numbers are verified against the recorded runs).

## 1. Theme button (same on every page)

- A small button in the panel header: "Dark / Light" (sun / moon icon is fine, text label for accessibility, `aria-pressed`).
- Implement with CSS custom properties: keep the current dark palette as the default `:root` tokens and add a light palette under `:root[data-theme="light"]` (background, surface, border, text, muted, accent, pass, gate colours; all text must stay readable: contrast >= 4.5:1).
- The button toggles `document.documentElement.dataset.theme` between `dark` and `light`, remembered in `localStorage` key `nosp-theme` (wrap every localStorage access in try/catch; default to `prefers-color-scheme` when nothing is stored).
- The 3D scene follows the theme: set `scene.clearColor` (and the ground grid / line colours) from the theme on toggle.

## 2. UI advancement

- Collapsible panel sections (`<details>` or buttons), a clear title + one-line summary at the top, consistent spacing, keyboard focus outlines, buttons with `:hover`/`:focus-visible` states.
- A "Reset view" button (camera back to its start pose).
- The page must still work at phone width (panel stacks above the stage, no horizontal scroll).

## 3. Spatial cells toggle ("show cells")

- A toggle "Show cells" that draws the spatial partition the idea is about, as translucent boxes / planes over the mesh, and REDRAWS it when the camera moves so the user sees how the cells change per view.
- Measured vs illustrated: draw from recorded per-view data when the run recorded it (say "measured: nearest recorded view #N"); otherwise compute the cells in the page from the mesh (e.g. the split rule applied to the bunny's own triangles) and label them "illustration".
- Colour cells by something meaningful (e.g. triangles per cell, or which side of the split the camera is on), with a small legend.

## 4. A graph where it helps

- One small inline SVG chart (no new library) when the recorded data supports it, for example: the measured ratio per seed / per tier / per mesh as bars with the gate line at 1.0, or a per-view cost curve against view azimuth from recorded per-view data, with a marker at the current camera view.
- Axis labels, units, the gate line labelled, colours from the theme tokens.

## Rules

No builds, tests or python; only `node --check` on your .js files. No git state changes. Stay inside your page folder. Report: what changed, what is measured vs illustration in the cells view and the graph.
