// Settings of the demo scene. The numbers the page prints come from config/dataset.js (the recorded run);
// the values here only drive the demo.
export const CONFIG = {
  babylonVersion: '8.56.2',
  target: [0, 1, 0],
  camera: { alpha: -2.0, beta: 1.0, radius: 30, fov: 0.8 },
  // Eight by eight blocks. Each block is one group. The illustration is made of simple boxes only.
  mesh: { cols: 8, rows: 8, spacing: 2.0, minHeight: 0.6, maxHeight: 4.6, seed: 146 },
  // The light sits on a ring around the mesh and looks at its centre. Its view is a perspective frustum
  // with a 30 degree field of view, as in the recorded run.
  light: { distance: 14, fovDeg: 30, near: 4, far: 22, minEl: 15, maxEl: 70, azimuthDeg: 40, elevationDeg: 40 },
  // The demo's own table: 16 directions around the mesh x 3 height bands, 6 sampled light spots per cell,
  // 20 x 20 rays per spot.
  table: { azBuckets: 16, elBands: 3, posesPerCell: 6, rays: 20, seed: 146 },
  // Seconds for one turn of the light when Play is pressed.
  playSeconds: 30
}

// Scene colours per theme. The CSS tokens of the page live in css/style.css (same two palettes).
// drawn: kept and drawn. skipped: inside the light frustum, not listed by the table.
// outside: outside the light frustum.
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    ground: '#161922',
    drawn: '#7fb2ff',
    skipped: '#ffb84d',
    outside: '#3b4152',
    frustum: '#ffe66b',
    light: '#ffe66b'
  },
  light: {
    clear: '#eef1f6',
    ground: '#d9deea',
    drawn: '#2456c4',
    skipped: '#c27a10',
    outside: '#b4bccb',
    frustum: '#b8860b',
    light: '#b8860b'
  }
}

// Unknown theme names fall back to the dark palette, so a bad value cannot crash the scene.
export function palette(name) {
  return THEMES[name] || THEMES.dark
}

// The three steps of the guided tour. `mode` is the toggle state when the step opens:
// whole = draw every group, tuned = the tuned flat light-frustum test, table = the table, then the tuned test.
export const STEPS = [
  {
    title: 'Whole mesh, no test',
    text:
      'The simplest way: draw every block, with no test at all. Each block is one group. Nothing is skipped, so the counter shows all of them drawn.',
    tryIt: 'Drag the scene to look around. Then press Next.',
    mode: 'whole'
  },
  {
    title: 'A tuned frustum test',
    text:
      'The light looks through a pyramid of space, drawn here as wire. Each block is tested against it: blocks inside are drawn (blue), blocks outside are skipped (grey). This is the stronger baseline. Its test is written to run fast, on every block at once.',
    tryIt: 'Move the light with the sliders. Watch the counters.',
    mode: 'tuned'
  },
  {
    title: 'Add the table',
    text:
      'The table lists the groups that can cast a shadow from this light spot, and only those are tested and drawn. Amber blocks are inside the pyramid, but the table has not listed them, so they are skipped. Compare the two counters, or press Play.',
    tryIt: 'Switch between the two tested modes and compare the counters.',
    mode: 'table'
  },
  {
    title: 'The result',
    text:
      'In the recorded run, the table was 32.7 %, 38.7 % and 46.3 % faster than the tuned test at 100k, 250k and 500k triangles, and 45.8 %, 50.6 % and 58.3 % faster than drawing the whole mesh.',
    tryIt: 'Open Details for the method, the other arms and the limits.',
    mode: 'table'
  }
]
