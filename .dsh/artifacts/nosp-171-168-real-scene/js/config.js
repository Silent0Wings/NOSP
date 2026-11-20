// Settings of the demo. The numbers the page prints come from js/results.js (the recorded runs); these values only
// drive the illustration.
export const CONFIG = {
  babylonVersion: '8.56.2',
  // Vertical field of view of the camera, in radians (the same in the culling test).
  fov: 0.8,
  // Seconds for one walk through the grid when Play is pressed.
  pathSeconds: 40,
  partSize: 0.8,
  dragRadiansPerPixel: 0.004,
  maxYaw: 1.2
}

// Scene colours per theme. The CSS tokens of the page live in css/style.css (same two palettes).
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    ground: '#161922',
    drawn: '#7fb2ff',
    frustum: '#3b4152',
    cache: '#ffb84d'
  },
  light: {
    clear: '#eef1f6',
    ground: '#d9deea',
    drawn: '#2456c4',
    frustum: '#b4bccb',
    cache: '#c27a10'
  }
}

export function palette(name) {
  return THEMES[name] || THEMES.dark
}

// The guided walk: each step sets the switch. Plain sentences.
export const STEPS = [
  {
    title: 'Draw everything',
    text:
      'Every object and every part is drawn, whether the camera can see it or not. This is the slowest case.',
    mode: 'all'
  },
  {
    title: 'Frustum culling',
    text:
      'The camera has a view pyramid. Objects outside it are skipped (grey). Objects inside are drawn whole.',
    mode: 'frustum'
  },
  {
    title: 'Frustum + cache',
    text:
      'Inside the view, each object also keeps a stored answer for each direction it is seen from. Amber parts are the ones that answer says are hidden, so they are skipped too. A first look from a new direction is a miss: the real method runs its small network there on the GPU. This page only counts the misses.',
    mode: 'cache'
  }
]
