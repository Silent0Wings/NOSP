// Settings of the demo scene. The numbers the page prints come from config/dataset.js (the recorded run);
// the values here only drive the illustration, and nothing in the demo is timed.
export const CONFIG = {
  babylonVersion: '8.56.2',
  camera: { alpha: -1.2, beta: 1.0, radius: 56, fov: 0.8 },
  // The view the tiles are cut from: the eye, a square image of 8 x 8 tiles, a 50 degree field of view.
  view: { eye: [0, 3, -26], fovDeg: 50, grid: 8, near: 0.5, far: 80, pyramidDepth: 36 },
  // The lights: seeded positions in front of the eye. 40 here; the recorded run uses 128.
  lights: { count: 40, radius: 2.2, seed: 164, xMax: 9, yMin: 0.5, yMax: 7, zMin: -8, zMax: 8 },
  // The table is a stand-in built here: cells of 6 degrees over turns up to 30 degrees and tilts up to 12 degrees.
  // A cell's lists are the exact lists of a 3 x 3 grid of sample poses in it, grown by one ring of tiles.
  table: { yawMax: 30, pitchMax: 12, cellDeg: 6, ring: 1 },
  // The view's pose, in degrees: the sliders run over these ranges. Play turns the view between -yawMax and yawMax.
  pose: { yawMax: 40, pitchMax: 12, yawDefault: 0, pitchDefault: 0 },
  // Seconds for one back-and-forth turn when Play is pressed.
  playSeconds: 24
}

// Scene colours per theme. The CSS tokens of the page live in css/style.css (same two palettes).
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    ground: '#161922',
    base: '#4a5164',
    hot: '#7fb2ff',
    frustum: '#ffb84d',
    eye: '#ffe66b'
  },
  light: {
    clear: '#eef1f6',
    ground: '#d9deea',
    base: '#9aa3b5',
    hot: '#2456c4',
    frustum: '#b8860b',
    eye: '#8a5300'
  }
}

// Unknown theme names fall back to the dark palette, so a bad value cannot crash the scene.
export function palette(name) {
  return THEMES[name] || THEMES.dark
}

// The guided tour. `arm` is the setting of the tiles' list when the step opens.
export const STEPS = [
  {
    title: 'No tiling',
    text:
      'The screen is cut into 8 by 8 tiles. With no tiling, every tile checks every light, so all lights are lit. Click a tile to see what it checks.',
    tryIt: 'Turn the view with the slider. Every tile still checks every light.',
    arm: 'plain'
  },
  {
    title: 'Binned lists',
    text:
      'Each view builds a list for every tile: only the lights that reach that tile. Fewer checks than no tiling, but the lists are built again for every view.',
    tryIt: 'Click a tile. Its list is the lit lights. Turn the view and watch the lists change.',
    arm: 'binned'
  },
  {
    title: 'A wide table',
    text:
      'The table holds lists for many camera poses, built before the run, and a view reads the list for its pose. These lists are longer than the binned ones, but none leaves out a light that reaches its tile. Past 30 degrees of turn the table does not cover the view, so the binned lists are used.',
    tryIt: 'Turn the view past 30 degrees and watch the note under the counter.',
    arm: 'table'
  },
  {
    title: 'The result',
    text:
      'In the recorded run, the wide table was 42 % to 44 % faster than the binned lists, and about 87 % faster than no tiling, at 100k, 250k and 500k triangles. The timing counts the longer lists. The record still marks the pass as unearned, because the lists hold 359 % to 379 % more pairs than the exact lists.',
    tryIt: 'Open Details for the numbers, the checks and the limits.',
    arm: 'table'
  }
]
