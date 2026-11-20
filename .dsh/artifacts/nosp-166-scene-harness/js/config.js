// Settings of the demo. The numbers the page prints come from js/results.js (the recorded run); these values only
// drive the illustration.
export const CONFIG = {
  babylonVersion: '8.56.2',
  // Vertical field of view of the camera, in radians.
  fov: 0.8,
  // Seconds for one walk through the grid when Play is pressed.
  pathSeconds: 40,
  dragRadiansPerPixel: 0.004,
  maxYaw: 1.2
}

// Scene colours per theme. The CSS tokens of the page live in css/style.css (same two palettes).
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    ground: '#161922',
    drawn: '#7fb2ff',
    outside: '#3b4152',
    hidden: '#ffb84d'
  },
  light: {
    clear: '#eef1f6',
    ground: '#d9deea',
    drawn: '#2456c4',
    outside: '#b4bccb',
    hidden: '#c27a10'
  }
}

export function palette(name) {
  return THEMES[name] || THEMES.dark
}

// The guided walk: each step sets the switch. Plain sentences.
export const STEPS = [
  {
    title: 'Draw everything',
    text: 'Every object is drawn, in view or not. This is the slowest of the three baselines.',
    mode: 'all'
  },
  {
    title: 'Frustum culling',
    text:
      'The camera sees a pyramid-shaped volume. Objects outside it are skipped (grey). This is the baseline every winner had to beat: the strongest of the three at every size.',
    mode: 'frustum'
  },
  {
    title: 'Frustum + pyramid',
    text:
      'An object that a nearer object hides completely is skipped too (amber). In the recorded runs this removed only a few objects, and its own cost made it slower than frustum culling alone. Here the objects stand apart, so no amber shows.',
    mode: 'pyr'
  }
]
