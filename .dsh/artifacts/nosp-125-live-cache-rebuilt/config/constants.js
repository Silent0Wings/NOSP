export const CONFIG = {
  babylonVersion: '8.56.2',
  camera: { alpha: -Math.PI / 2.6, beta: 1.0 },
  // ILLUSTRATION: the bunny is cut into grid x grid x grid cells, standing in for the measured mesh's groups.
  cellGrid: 6,
  // Playback rate of the recorded frames (frames per second at speed x1).
  playFps: 24,
  colors: {
    hit: '#58d68d', // a cache hit, and the ball in use
    miss: '#ffb454', // a cache miss (the network runs)
    skipped: '#ff6b6b', // cells the mask skips (wire outline)
    accent: '#7fb2ff'
  }
}

// Scene colours per theme. The CSS tokens for the panel live in css/style.css (same two palettes).
export const THEMES = {
  dark: { clear: '#0b0c10', path: '#5a6478', pathOn: '#7fb2ff', ball: '#7fb2ff', mesh: [0.92, 0.92, 0.96] },
  light: { clear: '#eef1f6', path: '#9099ab', pathOn: '#2456c4', ball: '#2456c4', mesh: [0.8, 0.82, 0.88] }
}

// Unknown theme names fall back to the dark palette, so a bad value cannot crash the scene.
export function palette(name) {
  return THEMES[name] || THEMES.dark
}
