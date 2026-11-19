// The tiles of the view, the exact light lists and the demo's stand-in table.
// A tile's frustum is four side planes through the eye; a light touches a tile when its bounding sphere meets
// that frustum (the exact test). The table keeps, per pose cell, a list per tile that covers the exact lists of
// sample poses in the cell and one ring of neighbouring tiles. It is a stand-in, not the recorded table.

function cross(a, b) {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}

function dot(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

function normalise(a) {
  const l = Math.hypot(a[0], a[1], a[2])
  return [a[0] / l, a[1] / l, a[2] / l]
}

// The view's axes for a turn (yaw) and a tilt (pitch), in degrees. f looks forward, r right, u up.
export function poseBasis(yawDeg, pitchDeg) {
  const y = (yawDeg * Math.PI) / 180
  const p = (pitchDeg * Math.PI) / 180
  const f = [Math.sin(y) * Math.cos(p), Math.sin(p), Math.cos(y) * Math.cos(p)]
  const r = normalise(cross([0, 1, 0], f))
  const u = cross(f, r)
  return { f, r, u }
}

// grid x grid tiles, row 0 at the top. fov is the vertical field of view in radians; the image is square.
export function buildTileFrusta(grid, fov, near, far) {
  const t = Math.tan(fov / 2)
  const frusta = []
  for (let j = 0; j < grid; j++) {
    for (let i = 0; i < grid; i++) {
      const x0 = -1 + (2 * i) / grid
      const x1 = -1 + (2 * (i + 1)) / grid
      const y0 = 1 - (2 * (j + 1)) / grid
      const y1 = 1 - (2 * j) / grid
      const corners = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(([x, y]) => [x * t, y * t, 1])
      const centre = [((x0 + x1) / 2) * t, ((y0 + y1) / 2) * t, 1]
      const planes = []
      for (let k = 0; k < 4; k++) {
        const n = cross(corners[k], corners[(k + 1) % 4])
        const s = dot(n, centre) < 0 ? -1 : 1
        const nn = [n[0] * s, n[1] * s, n[2] * s]
        planes.push({ n: nn, len: Math.hypot(nn[0], nn[1], nn[2]) })
      }
      frusta.push({ index: j * grid + i, planes, near, far })
    }
  }
  return frusta
}

export function sphereTouchesTile(p, r, f) {
  if (p[2] + r < f.near || p[2] - r > f.far) return false
  for (const pl of f.planes) {
    if (dot(pl.n, p) < -r * pl.len) return false
  }
  return true
}

// Light centres in the view's own frame (x right, y up, z forward) for one pose.
export function viewPoints(pos, eye, basis) {
  return pos.map((L) => {
    const d = [L[0] - eye[0], L[1] - eye[1], L[2] - eye[2]]
    return [dot(d, basis.r), dot(d, basis.u), dot(d, basis.f)]
  })
}

// The exact pass: every light against every tile. perTile[t] lists the lights that touch tile t.
export function exactLists(points, radius, frusta) {
  const perTile = frusta.map(() => [])
  let pairs = 0
  for (let l = 0; l < points.length; l++) {
    for (let t = 0; t < frusta.length; t++) {
      if (sphereTouchesTile(points[l], radius, frusta[t])) {
        perTile[t].push(l)
        pairs += 1
      }
    }
  }
  return { perTile, pairs }
}

// Exact lists for one pose, from the light positions.
export function exactForPose(pos, eye, radius, frusta, yawDeg, pitchDeg) {
  return exactLists(viewPoints(pos, eye, poseBasis(yawDeg, pitchDeg)), radius, frusta)
}

// The stand-in table. For each cell (yaw and pitch index), a mask per tile over the lights: 1 when the light is
// listed for that tile. Built once, before any view is drawn.
export function buildTable(pos, radius, frusta, eye, cfg) {
  const n = pos.length
  const tiles = frusta.length
  const grid = Math.round(Math.sqrt(tiles))
  const half = cfg.cellDeg / 2
  const cells = new Map()
  const nY = Math.round(cfg.yawMax / cfg.cellDeg)
  const nP = Math.round(cfg.pitchMax / cfg.cellDeg)
  for (let iy = -nY; iy <= nY; iy++) {
    for (let ip = -nP; ip <= nP; ip++) {
      const yc = iy * cfg.cellDeg
      const pc = ip * cfg.cellDeg
      const mask = new Uint8Array(tiles * n)
      for (const dy of [-half, 0, half]) {
        for (const dp of [-half, 0, half]) {
          const ex = exactForPose(pos, eye, radius, frusta, yc + dy, pc + dp)
          for (let t = 0; t < tiles; t++) {
            for (const l of ex.perTile[t]) mask[t * n + l] = 1
          }
        }
      }
      // Grow each tile's list by one ring of neighbouring tiles.
      const grown = mask.slice()
      for (let t = 0; t < tiles; t++) {
        const ti = t % grid
        const tj = Math.floor(t / grid)
        for (let dj = -cfg.ring; dj <= cfg.ring; dj++) {
          for (let di = -cfg.ring; di <= cfg.ring; di++) {
            const ii = ti + di
            const jj = tj + dj
            if (ii < 0 || jj < 0 || ii >= grid || jj >= grid) continue
            const u = jj * grid + ii
            for (let l = 0; l < n; l++) {
              if (mask[t * n + l]) grown[u * n + l] = 1
            }
          }
        }
      }
      let total = 0
      for (let k = 0; k < grown.length; k++) total += grown[k]
      cells.set(iy + ',' + ip, { mask: grown, total })
    }
  }
  return { cells, cellDeg: cfg.cellDeg, yawMax: cfg.yawMax, pitchMax: cfg.pitchMax, n, tiles }
}

// The cell a pose reads, or null when the table does not cover the pose.
export function tableLookup(table, yawDeg, pitchDeg) {
  if (Math.abs(yawDeg) > table.yawMax || Math.abs(pitchDeg) > table.pitchMax) return null
  const iy = Math.round(yawDeg / table.cellDeg)
  const ip = Math.round(pitchDeg / table.cellDeg)
  return table.cells.get(iy + ',' + ip) || null
}

// Corner and grid lines of the view's pyramid at a depth, for drawing. Each line is a pair of [x, y, z] points.
export function frustumLines(eye, basis, fovDeg, grid, depth) {
  const h = depth * Math.tan((fovDeg * Math.PI) / 360)
  const at = (sx, sy) => {
    const p = [0, 0, 0]
    for (let k = 0; k < 3; k++) {
      p[k] = eye[k] + basis.f[k] * depth + basis.r[k] * sx * h + basis.u[k] * sy * h
    }
    return p
  }
  const corners = [at(-1, -1), at(1, -1), at(1, 1), at(-1, 1)]
  const lines = []
  for (const c of corners) lines.push([eye, c])
  for (let k = 0; k < 4; k++) lines.push([corners[k], corners[(k + 1) % 4]])
  for (let g = 1; g < grid; g++) {
    const v = -1 + (2 * g) / grid
    lines.push([at(v, -1), at(v, 1)])
    lines.push([at(-1, v), at(1, v)])
  }
  return lines
}
