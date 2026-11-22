// Settings of the demo scene. The numbers the page prints come from config/dataset.js (the recorded run);
// the values here only drive the demo.
export const CONFIG = {
  babylonVersion: '8.56.2',
  target: [0, 1, 0],
  camera: { alpha: -2.0, beta: 1.0, radius: 30, fov: 0.8 },
  // Eight by eight blocks. Each block is one box of the tree's leaves.
  mesh: { cols: 8, rows: 8, spacing: 2.0, minHeight: 0.6, maxHeight: 4.0, seed: 75 },
  // Parallel rays: 16 x 16 across the scene, from a source far along the chosen direction.
  rays: { perSide: 16, span: 9, distance: 40, tMax: 80 },
  // Ray direction at the start: azimuth and elevation in degrees.
  rayAz: 40,
  rayEl: 25,
  // Seconds for one turn of the ray direction when Play is pressed.
  playSeconds: 30
}

// Scene colours per theme. The CSS tokens of the page live in css/style.css (same two palettes).
// sideA / sideB: blocks of the two halves of the root split, when that half is entered by a ray.
// skipped: blocks of a half that no ray enters (never tested).
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    ground: '#161922',
    sideA: '#7fb2ff',
    sideB: '#ffb84d',
    skipped: '#3b4152',
    plane: '#ffe66b',
    source: '#ffe66b'
  },
  light: {
    clear: '#eef1f6',
    ground: '#d9deea',
    sideA: '#2456c4',
    sideB: '#c27a10',
    skipped: '#b4bccb',
    plane: '#b8860b',
    source: '#b8860b'
  }
}

// Unknown theme names fall back to the dark palette, so a bad value cannot crash the scene.
export function palette(name) {
  return THEMES[name] || THEMES.dark
}

// The three steps of the guided tour. `mode` is the toggle state when the step opens.
export const STEPS = [
  {
    title: 'One split at the root',
    text:
      'A search tree cuts the scene in two with one plane, then boxes each half. A ray first checks the two boxes, then walks into the half it enters. Blue and amber blocks are the two halves when a ray enters them; grey blocks are never tested.',
    tryIt: 'Drag the scene to look around. Move the ray direction with the sliders.',
    mode: 'middle'
  },
  {
    title: 'The best plane depends on the view',
    text:
      'Rays from another direction cross the scene in another way, so another plane is cheaper. This demo tries 14 planes for the direction you set and keeps the one with the fewest tests. The recorded run tried 153 planes for each mesh and used a nearest-neighbour lookup to pick one.',
    tryIt: 'Compare the two counts. Press Play to turn the rays around.',
    mode: 'picked'
  },
  {
    title: 'The recorded result',
    text:
      'Over nine meshes, the picked root costs 2 % to 7 % less than plain bvh-index at the median. It passed the gate on every mesh: cheaper than the default tree, and cheaper than at least 7 of the 8 panel members. These are counted costs, not timings.',
    tryIt: 'Open Details for the numbers and the limits. Press "Recorded bunny" under the scene to see the real lookup on the bunny.',
    mode: 'picked'
  }
]
