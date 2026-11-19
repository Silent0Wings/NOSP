// Settings of the demo. The numbers the page prints come from config/dataset.js (the recorded runs);
// the values here only drive the demo scene.
export const CONFIG = {
  babylonVersion: '8.56.2',
  // The mesh is a hill of 6 x 6 parts. The camera orbits its centre.
  target: [0, 1.6, 0],
  camera: { alpha: -2.0, beta: 1.05, radius: 15, fov: 0.8 },
  mesh: { cols: 6, rows: 6, spacing: 1.6, seed: 149 },
  // Half-width of the validity zone around an anchor, in degrees of camera angle (the recorded tuned run used 4).
  zoneDeg: 4,
  // Onion: the number of anchors kept (tuned: 4). Table: the cell size in degrees and the stored answers kept.
  tunedAnchors: 4,
  table: { cellDeg: 4, capacity: 16 },
  // Camera speed slider: steps of 0.025 degrees per frame, from 0 to 4.
  speedStep: 0.025,
  speedMax: 4,
  speedStart: 0.125,
  // Views the Teleport button cycles through (degrees, camera angle and height).
  views: [
    { a: -115, b: 60 },
    { a: 25, b: 40 },
    { a: 150, b: 70 },
    { a: 240, b: 50 }
  ],
  // Read-out window, in frames.
  window: 100
}

// Scene colours per theme. The CSS tokens of the page live in css/style.css (same two palettes).
// cached: drawn from a stored answer. fresh: drawn from an answer the network gave this frame. skipped: not drawn.
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    ground: '#161922',
    cached: '#7fb2ff',
    fresh: '#ffb84d',
    skipped: '#3b4152',
    cone: '#ffe66b',
    light: '#ffe66b'
  },
  light: {
    clear: '#eef1f6',
    ground: '#d9deea',
    cached: '#2456c4',
    fresh: '#c27a10',
    skipped: '#b4bccb',
    cone: '#b8860b',
    light: '#b8860b'
  }
}

// Unknown theme names fall back to the dark palette, so a bad value cannot crash the scene.
export function palette(name) {
  return THEMES[name] || THEMES.dark
}

// The guided tour. `variant` and `speed` are what the controls show when the step opens.
// The viewer can change both afterwards.
export const STEPS = [
  {
    title: 'The network every frame',
    text:
      'A small network on the graphics card decides which parts to draw. Here it runs on every frame. Amber parts are drawn from a fresh answer. Grey parts are skipped.',
    tryIt: 'Drag the scene to look around. The read-out says the network ran on every frame.',
    variant: 'every',
    speed: 0.125
  },
  {
    title: 'Reuse the answer',
    text:
      'The onion keeps the answer. While the camera stays inside the cone around the spot where it was worked out, the stored answer is reused. Blue parts come from that stored answer.',
    tryIt: 'Watch the network run only when the camera leaves the cone.',
    variant: 'onion',
    speed: 0.125
  },
  {
    title: 'A table of answers',
    text:
      'The table keeps answers for many spots. The network runs only on a miss, when the spot is not in the table.',
    tryIt: 'Press Teleport a few times with the speed at 0. Each new view is a miss.',
    variant: 'table',
    speed: 0.125
  },
  {
    title: 'Tuned onion, 4 anchors',
    text:
      'The tuned onion keeps four anchors, each with its own cone. Teleport goes back to views the camera has seen, so the stored answers are reused.',
    tryIt: 'Set the speed to 0 and press Teleport four times, then again. The network stops running.',
    variant: 'tuned',
    speed: 0
  },
  {
    title: 'The limit: a fast camera',
    text:
      'Above about 0.3 degrees per frame on the small mesh, the table costs more than it saves. The cache only helps while the camera moves slowly.',
    tryIt: 'Push the speed to 2 degrees per frame. The network now runs on about every second frame.',
    variant: 'table',
    speed: 2
  }
]

// The four variants of the selector, with their names as the page shows them.
export const VARIANTS = [
  { id: 'every', label: 'Network every frame' },
  { id: 'onion', label: 'Onion cache' },
  { id: 'table', label: 'Table + network on a miss' },
  { id: 'tuned', label: 'Tuned onion, 4 anchors' }
]

// Mesh sizes of the recorded runs.
export const SIZES = ['100k', '250k', '500k']
