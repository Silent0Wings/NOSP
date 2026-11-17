// Scene, camera and theme settings only. No result numbers live here: those are in config/dataset.js.
export const CONFIG = {
  babylonVersion: '8.56.2',
  camera: { alpha: -Math.PI / 2.4, beta: 1.05, radius: 3.1, wheelPrecision: 60 },
  clearColor: '#0b0c10',
  fogColor: '#0b0c10',
  groundY: -0.42,
  shade: {
    key: [0.72, 0.74, 0.82],
    rim: [0.3, 0.52, 0.78]
  },
  // Stage colours per theme (the light values match the light tokens in css/recursion.css).
  stageTheme: {
    dark: { clear: '#0b0c10', ground: [0.055, 0.06, 0.08], grid: [0.16, 0.18, 0.24] },
    light: { clear: '#f4f6fa', ground: [0.86, 0.88, 0.92], grid: [0.62, 0.66, 0.74] }
  }
}
