export const CONFIG = {
  babylonVersion: '8.56.2',
  camera: { alpha: -Math.PI / 2.4, beta: 1.05, radius: 3.1, wheelPrecision: 60 },
  clearColor: '#0b0c10',
  fogColor: '#0b0c10',
  groundY: -0.42,
  shade: {
    ambient: [0.26, 0.28, 0.34],
    key: [0.72, 0.74, 0.82],
    rim: [0.30, 0.52, 0.78]
  },
  colors: {
    global: '#ff7a59',
    near: '#7fb2ff',
    far: '#ffd479',
    local: '#9ee493'
  }
}

// Pipeline stages shown by the stage stepper, in order.
export const STAGE_NAMES = ['Input', 'Structure', 'Decision', 'Result']
