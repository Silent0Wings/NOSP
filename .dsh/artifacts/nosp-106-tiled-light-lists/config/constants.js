export const CONFIG = {
  babylonVersion: '8.56.2',
  camera: { alpha: -Math.PI / 2.4, beta: 1.05, radius: 3.1, wheelPrecision: 60, fov: 0.8 },
  clearColor: '#0b0c10',
  fogColor: '#0b0c10',
  groundY: -0.42,
  // Tile model. The gate (plan_tiled_light_lists.md, section 2) cuts a 1024 x 1024 image into
  // 256 tiles of 64 px (a 16 x 16 grid) and tests 128 lights, so 32 768 light-tile pairs.
  // seed, ballScale, lightRadiusFrac, near and far are this page's own choices, not measured values.
  tiles: {
    grid: 16,
    imagePx: 1024,
    tilePx: 64,
    lights: 128,
    near: 0.05,
    far: 100,
    seed: 106,
    ballScale: 0.9,
    lightRadiusFrac: 0.06
  },
  shade: {
    ambient: [0.26, 0.28, 0.34],
    key: [0.72, 0.74, 0.82]
  }
}

// Theme palettes. The dark values are the page default; the CSS tokens in css/style.css mirror them.
export const THEMES = {
  dark: {
    clearColor: '#0b0c10',
    ground: '#0e1015',
    grid: '#262e3d',
    bg: '#0b0c10',
    line: '#262a36',
    text: '#eef1f7',
    accent: '#7fb2ff',
    gate: '#ffb454'
  },
  light: {
    clearColor: '#eef1f6',
    ground: '#dfe4ec',
    grid: '#aab3c4',
    bg: '#f4f6fa',
    line: '#c9d0dc',
    text: '#141a26',
    accent: '#1f5fbf',
    gate: '#8a5300'
  }
}
