// A procedural hill split into parts (one box per part). Generated here; no files are loaded.
// Each part is an axis-aligned box: { min: [x, y, z], max: [x, y, z], centre: [x, y, z] }.

// A fixed pseudo-random number in 0..1 for a grid cell, so the hill is the same on every load.
function noise(i, j, seed) {
  const s = Math.sin(i * 12.9898 + j * 78.233 + seed * 37.719) * 43758.5453
  return s - Math.floor(s)
}

export function buildParts(cfg) {
  const parts = []
  const half = (cfg.cols - 1) / 2
  for (let i = 0; i < cfg.cols; i++) {
    for (let j = 0; j < cfg.rows; j++) {
      const x = (i - half) * cfg.spacing
      const z = (j - half) * cfg.spacing
      // A hump in the middle with some rough edges.
      const hump = 3.4 * Math.exp(-(x * x + z * z) / 12)
      const height = 0.7 + hump + 0.9 * noise(i, j, cfg.seed)
      const w = cfg.spacing * 0.9
      parts.push({
        id: parts.length,
        x,
        z,
        height,
        size: w,
        min: [x - w / 2, 0, z - w / 2],
        max: [x + w / 2, height, z + w / 2],
        centre: [x, height / 2, z]
      })
    }
  }
  return parts
}
