// Settings of the demo scene and the guided tour. The numbers the page prints come from config/dataset.js
// (the recorded runs); nothing here is a measurement.
export const CONFIG = {
  babylonVersion: '8.56.2',
  // The mesh is a hill of 6 x 6 parts. The camera orbits its centre.
  target: [0, 1.6, 0],
  camera: { alpha: -2.0, beta: 1.05, radius: 15, fov: 0.8 },
  mesh: { cols: 6, rows: 6, spacing: 1.6, seed: 149 },
  // The viewer's sliders. The tool allows more anchors and zones; the page keeps to the range it explains.
  anchors: { min: 1, max: 16, start: 4 },
  // Zone size: the half-angle of the zone around each stored camera spot, in degrees.
  zone: { min: 1, max: 8, start: 4 },
  // Camera speed in degrees per frame (the camera turns around the hill).
  speed: { min: 0, max: 2, step: 0.05, start: 0.3 },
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
// cached: drawn from a stored answer (a hit). fresh: drawn from an answer the network gave this frame (a miss).
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    ground: '#161922',
    cached: '#7fb2ff',
    fresh: '#ffb84d',
    skipped: '#3b4152',
    cone: '#ffe66b'
  },
  light: {
    clear: '#eef1f6',
    ground: '#d9deea',
    cached: '#2456c4',
    fresh: '#c27a10',
    skipped: '#b4bccb',
    cone: '#b8860b'
  }
}

// Unknown theme names fall back to the dark palette, so a bad value cannot crash the scene.
export function palette(name) {
  return THEMES[name] || THEMES.dark
}

// The guided tour. Each step sets the sliders and the jump switch; the viewer can change them afterwards.
// jump: what happens to the stored answers when Teleport moves the camera ('keep' or 'clear').
export const STEPS = [
  {
    title: 'One stored answer',
    text:
      'The cache keeps one answer, made where the camera was. While the camera stays inside the zone around that spot, the stored answer is reused (a hit). When it leaves the zone, the network runs (a miss) and its answer becomes the new one.',
    tryIt: 'Press Play and watch the misses come only when the camera leaves the zone.',
    anchors: 1,
    zone: 4,
    speed: 0.3,
    jump: 'clear'
  },
  {
    title: 'More stored answers',
    text:
      'Now the cache keeps four answers, each with its own zone. A camera spot inside any one of the zones is a hit. The oldest answer is dropped when a fifth one is needed.',
    tryIt: 'Set the speed to 0, keep anchors on jump, and press Teleport four times, then four times again. The second round is all hits.',
    anchors: 4,
    zone: 4,
    speed: 0,
    jump: 'keep'
  },
  {
    title: 'Zone size',
    text:
      'A wider zone turns more camera spots into hits, so the network runs less often. The record found that a wider zone also reuses more parts wrongly: a part the camera can see may be skipped. Those parts are counted and reported, never a pass or fail.',
    tryIt: 'Change the zone with the slider while the camera moves. Watch the hits and the wrongly skipped count.',
    anchors: 4,
    zone: 1,
    speed: 0.3,
    jump: 'clear'
  },
  {
    title: 'The limit: a fast camera',
    text:
      'When the camera turns fast it leaves each zone quickly, and the network runs on most frames. The recorded gains hold for a slow camera. This demo does not show a measured speed where the gain stops.',
    tryIt: 'Push the speed up to about 1.5 degrees per frame and watch the misses rise.',
    anchors: 4,
    zone: 4,
    speed: 1.5,
    jump: 'clear'
  }
]
