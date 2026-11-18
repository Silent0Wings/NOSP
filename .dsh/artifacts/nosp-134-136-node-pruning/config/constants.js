export const CONFIG = {
  babylonVersion: '8.56.2',
  // Close-up and overview orbit radii (scene units = the mesh's own units; the mesh is about 2 units wide).
  camera: { alpha: 1.1, beta: 1.05, closeRadius: 5.2, overviewRadius: 62, maxRadius: 90, wheelPrecision: 25 },
  // Group categories drawn in the scene. Index = category code used by systems/state.js.
  categories: [
    { key: 'visKept', label: 'Sent to draw, marked visible', color: '#58d68d', css: '--c-vis' },
    { key: 'hidKept', label: 'Sent to draw, not marked visible', color: '#6f7d99', css: '--c-hid' },
    { key: 'removed', label: 'Removed by the network', color: '#ff6b6b', css: '--c-rem' },
    { key: 'hole', label: 'Removed though marked visible (hole)', color: '#ffd24a', css: '--c-hole' },
    { key: 'whole', label: 'Whole mesh, no test', color: '#7fb2ff', css: '--c-all' }
  ],
  dots: { none: '#5a6377', few: '#ff9c8a', some: '#ff6b6b', many: '#d81e3f', selected: '#7fb2ff' }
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
