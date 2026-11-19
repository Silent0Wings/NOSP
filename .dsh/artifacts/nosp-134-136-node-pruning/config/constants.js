export const CONFIG = {
  babylonVersion: '8.56.2',
  // The page camera. The recorded test cameras all look from above (within about 44 degrees of straight up), so the
  // page camera is kept in that cap. Its own distance is small (the mesh is about 2 units wide); the three radii
  // below stand for the three recorded distances, split at the two thresholds.
  camera: {
    fov: 0.42,
    startDir: [0.45, 0.8, 0.4],
    minBeta: 0.03,
    maxBeta: 0.8,
    minRadius: 4.5,
    maxRadius: 19,
    shellRadius: [6, 10, 16],
    shellSplit: [7.75, 12.65],
    wheelDeltaPercentage: 0.04
  },
  treeDepth: 4,
  // Group categories drawn in the scene. Index = category code used by systems/state.js.
  categories: [
    { key: 'visKept', label: 'Drawn, can be seen', color: '#58d68d', css: '--c-vis' },
    { key: 'hidKept', label: 'Drawn, cannot be seen', color: '#6f7d99', css: '--c-hid' },
    { key: 'removed', label: 'Skipped by the network', color: '#ff6b6b', css: '--c-rem' },
    { key: 'hole', label: 'Skipped by mistake (could be seen)', color: '#ffd24a', css: '--c-hole' }
  ]
}
// Scene colours per theme. The CSS tokens for the panel live in css/style.css.
export const THEMES = {
  dark: { clear: '#0b0c10', line: '#7fb2ff', tree: '#9aa3b5' },
  light: { clear: '#eef1f6', line: '#2456c4', tree: '#4a5366' }
}

// Unknown theme names fall back to the dark palette, so a bad value cannot crash the scene.
export function palette(name) {
  return THEMES[name] || THEMES.dark
}
