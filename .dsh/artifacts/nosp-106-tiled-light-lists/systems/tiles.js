// Tile frusta and the exact per-tile light test, in view space of a square image with the
// camera's vertical field of view. A tile's frustum is four side planes through the camera
// origin; the near and far limits are depth checks. A light touches a tile when its bounding
// sphere meets that frustum. This is the exact test of the usual tiled light culling pass.
// The learned list only decides which of these tests run at all (see illustrationLists).

function cross(a, b) {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}

function dot(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

export function buildTileFrusta(grid, fov, near, far) {
  const t = Math.tan(fov / 2)
  const frusta = []
  for (let j = 0; j < grid; j++) {
    for (let i = 0; i < grid; i++) {
      // NDC bounds; row 0 is the top of the image.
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
      frusta.push({ index: j * grid + i, i, j, planes, near, far })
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

// points: view-space sphere centres, radii: sphere radii (same units). Tests every light against
// every tile, the exact pass, and returns both directions of the kept pairs.
export function exactLists(points, radii, frusta) {
  const perLight = points.map(() => [])
  const perTile = frusta.map(() => [])
  let pairs = 0
  for (let l = 0; l < points.length; l++) {
    for (let t = 0; t < frusta.length; t++) {
      pairs += 1
      if (sphereTouchesTile(points[l], radii[l], frusta[t])) {
        perLight[l].push(t)
        perTile[t].push(l)
      }
    }
  }
  return { perLight, perTile, pairs }
}

// STAND-IN, not the trained network: the tiles a light is tested on are its exact footprint plus
// `ring` rings of neighbouring tiles (the panel slider sets ring). It only shows what a list that
// errs on the side of neighbours looks like on the tile map. The measured learned lists are not
// in the run outputs.
export function illustrationLists(perLight, grid, ring = 1) {
  return perLight.map((tiles) => {
    const set = new Set()
    for (const t of tiles) {
      const i = t % grid
      const j = Math.floor(t / grid)
      for (let dj = -ring; dj <= ring; dj++) {
        for (let di = -ring; di <= ring; di++) {
          const ii = i + di
          const jj = j + dj
          if (ii >= 0 && ii < grid && jj >= 0 && jj < grid) set.add(jj * grid + ii)
        }
      }
    }
    return [...set].sort((a, b) => a - b)
  })
}
