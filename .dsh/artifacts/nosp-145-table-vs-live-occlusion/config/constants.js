export const CONFIG = {
  babylonVersion: '8.56.2',
  // Free camera at start: distance from the mesh centre in mesh units, and the field of view in radians.
  camera: { alpha: -2.2, beta: 1.15, radius: 4.6, fov: 0.8 },
  // The recorded cameras sit 7.9 to 31.8 mesh units away. "Snap" goes to the real position and narrows the lens so the
  // mesh fills this share of the view (same viewpoint as the run, only magnified).
  snapFill: 0.8,
  // The 36 recorded directions are drawn as dots this far from the mesh centre (display only).
  dotRadius: 2.3,
  playMs: 1500
}

// The arms of the run, plus one display mode (diff). `mask` names the recorded per-view group mask the arm draws.
export const ARMS = [
  {
    key: 'table',
    label: 'Table (ours)',
    short: 'table',
    text: 'One table row says which groups to keep for this view. They are drawn in one call. No GPU question is asked.'
  },
  {
    key: 'live16',
    label: 'Live, per 16 groups',
    short: 'live ×16',
    text: 'Baseline used by the gate. Every frame: a depth pre-pass, then one box query per 16 groups. A passed box draws all 16.'
  },
  {
    key: 'live',
    label: 'Live, per group',
    short: 'live ×1',
    text: 'Every frame: a depth pre-pass, then one box query per group. Draws the fewest groups, costs the most time.'
  },
  {
    key: 'full',
    label: 'Whole mesh',
    short: 'whole',
    text: 'Everything is sent in one call. Only the GPU’s back-face culling removes triangles.'
  },
  {
    key: 'diff',
    label: 'Compare',
    short: 'compare',
    text: 'Display mode: table against live per group, group by group, for this view.'
  }
]

// Scene colours per theme. The CSS tokens for the panel live in css/style.css (same two palettes).
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    drawn: '#9fb4d6',
    skipped: '#ff7a59',
    onlyTable: '#58d68d',
    onlyLive: '#ffb454',
    picked: '#ffe66b',
    boxPass: '#7fb2ff',
    boxFail: '#5a6072',
    dot: '#6b7488',
    dotOn: '#7fb2ff'
  },
  light: {
    clear: '#eef1f6',
    drawn: '#6f84ab',
    skipped: '#d9482b',
    onlyTable: '#1d7a4a',
    onlyLive: '#b36a00',
    picked: '#b8860b',
    boxPass: '#2456c4',
    boxFail: '#9aa3b5',
    dot: '#8b93a6',
    dotOn: '#2456c4'
  }
}

// Unknown theme names fall back to the dark palette, so a bad value cannot crash the scene.
export function palette(name) {
  return THEMES[name] || THEMES.dark
}
