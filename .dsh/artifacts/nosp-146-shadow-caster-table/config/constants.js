// Settings of the demo scene. The numbers the page prints come from config/dataset.js (the recorded run);
// the values here only drive the demo.
export const CONFIG = {
  babylonVersion: '8.56.2',
  target: [0, 1, 0],
  camera: { alpha: -2.0, beta: 1.0, radius: 30, fov: 0.8 },
  // Eight by eight blocks. Each block is one group.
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
// drawn: kept by the table and drawn. skipped: inside the light frustum, not listed by the table.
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

// The three steps of the guided tour. `mode` is the toggle state when the step opens.
export const STEPS = [
  {
    title: 'Plain frustum culling',
    text:
      'The light looks through a pyramid of space, drawn here as wire. Every block inside it is drawn (blue). Blocks outside it are skipped (grey). Each block is one group.',
    tryIt: 'Drag the scene to look around. Move the light with the sliders.',
    mode: 'plain'
  },
  {
    title: 'Add the table',
    text:
      'The table also lists the groups that can cast a shadow from this light spot. Amber blocks are inside the pyramid, but the table has not listed them: other blocks stand in front of them from nearby light spots. Fewer groups are tested and drawn.',
    tryIt: 'Compare the two counters. Press Play to move the light around.',
    mode: 'table'
  },
  {
    title: 'The result',
    text:
      'In the recorded run, this was 49 %, 51 % and 55 % faster than plain light-frustum culling at 100k, 250k and 500k triangles. It skipped 0.2 % to 0.8 % of the groups that should cast a shadow.',
    tryIt: 'Open Details for the limits and the numbers by mesh size.',
    mode: 'table'
  }
]
