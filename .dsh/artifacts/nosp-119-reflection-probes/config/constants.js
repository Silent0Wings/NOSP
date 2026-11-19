export const CONFIG = {
  babylonVersion: '8.56.2',
  camera: { alpha: -Math.PI / 2.4, beta: 1.05, radius: 2.6, wheelPrecision: 60 },
  // Probe markers sit this many bunny radii from the bunny centre (near and far end of the recorded layout).
  probeRadii: { near: 1.5, far: 2.5 },
  colors: {
    nearest: '#ffb454', // the nearest-to-camera rule (live, computed from the camera position)
    learned: '#58d68d', // the learned-rule stand-in (illustration only)
    accent: '#7fb2ff'
  },
  shade: {
    ambient: [0.26, 0.28, 0.34],
    key: [0.72, 0.74, 0.82],
    rim: [0.30, 0.52, 0.78]
  }
}

// Scene colours per theme. The CSS tokens for the panel live in css/style.css (same two palettes).
export const THEMES = {
  dark: { clear: '#0b0c10', other: '#4a5366', cellHi: 0.62, cellLo: 0.12 },
  light: { clear: '#eef1f6', other: '#7d8699', cellHi: 0.6, cellLo: 0.16 }
}

// Unknown theme names fall back to the dark palette, so a bad value cannot crash the scene.
export function palette(name) {
  return THEMES[name] || THEMES.dark
}
