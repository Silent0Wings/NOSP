// Scene settings and colours only. No measured numbers live here; those are in config/dataset.js
// and config/winners.js.
export const CONFIG = {
  babylonVersion: '8.56.2',
  camera: { alpha: -Math.PI / 2.4, beta: 1.05, radius: 3.1, wheelPrecision: 60 },
  clearColor: '#0b0c10',
  fogColor: '#0b0c10',
  groundY: -0.42,
  // Radius of the sphere on which the recorded pose directions are drawn (illustration scale).
  poseRadius: 1.2,
  shade: {
    ambient: [0.26, 0.28, 0.34],
    key: [0.72, 0.74, 0.82],
    rim: [0.30, 0.52, 0.78]
  }
}

// Scene clear colour per theme (UI colour choice, not data).
export const SCENE_CLEAR = { dark: '#0b0c10', light: '#eef1f7' }

// Colour per recorded winner, indexed by entrant id (order of ENTRANTS in config/winners.js).
export const WINNER_COLORS = [
  '#9aa3b5', // 0 bruteforce
  '#ffd479', // 1 bvh-index
  '#7fb2ff', // 2 tinybvh
  '#ff9eb5', // 3 flatbvh-sah
  '#8a8f9c', // 4 octree
  '#9ee493', // 5 uniform-grid
  '#6b7080', // 6 kdtree
  '#c3a6ff', // 7 rtree
  '#7fe3e0', // 8 pca-oriented
  '#ffb454', // 9 nosp-oracle
  '#5b6172'  // 10 quadtree
]
