// Pure logic of the illustration. No Babylon here: js/main.js draws what this file decides.
//
// An object is a solid block of 3 x 2 x 3 parts. A part is KEPT (drawn into the shadow map) when one of its faces
// on the outside of the block faces the sun. A ray from the ground towards the sun that meets the block leaves it
// through such a face, so the kept parts cast the same shadow as all the parts together. The other parts are
// SKIPPED: the sun cannot see them.
//
// The table has one row per 22.5 degrees of sun direction around the object. A row holds the kept parts for every
// sun in its span. This is an illustration of the mechanism; the recorded numbers come from the idea's own tool.

export const PX = 3
export const PY = 2
export const PZ = 3
export const PARTS = PX * PY * PZ
export const ROWS = 16
export const ROW_DEG = 360 / ROWS
export const COUNTS = [10, 40, 160]
// Grid of objects (columns along x, rows along z) for each scene size.
export const LAYOUT = { 10: [5, 2], 40: [8, 5], 160: [20, 8] }

export function partCell(p) {
  const k = p % PZ
  const j = Math.floor(p / PZ) % PY
  const i = Math.floor(p / (PY * PZ))
  return [i, j, k]
}

// Part centres relative to the object's centre on the ground: x, y (up), z.
export function partOffset(p, step) {
  const [i, j, k] = partCell(p)
  return [(i - 1) * step, (j + 0.5) * step, (k - 1) * step]
}

// Unit vector from the object towards the sun: compass angle az (degrees) and height el (degrees).
export function sunVector(azDeg, elDeg) {
  const az = (azDeg * Math.PI) / 180
  const el = (elDeg * Math.PI) / 180
  return [Math.cos(el) * Math.sin(az), Math.sin(el), Math.cos(el) * Math.cos(az)]
}

// The kept parts for one sun direction (1 = kept, 0 = skipped).
export function keptFor(d) {
  const [dx, dy, dz] = d
  const out = new Uint8Array(PARTS)
  for (let p = 0; p < PARTS; p++) {
    const [i, j, k] = partCell(p)
    const faces =
      (i === PX - 1 && dx > 0) ||
      (i === 0 && dx < 0) ||
      (j === PY - 1 && dy > 0) ||
      (j === 0 && dy < 0) ||
      (k === PZ - 1 && dz > 0) ||
      (k === 0 && dz < 0)
    out[p] = faces ? 1 : 0
  }
  return out
}

// The table: ROWS rows of PARTS flags. Each row is the union over four sample suns inside its 22.5 degree span,
// so a sun in that span never loses a part it can see.
export function buildTable() {
  const rows = []
  for (let r = 0; r < ROWS; r++) {
    const row = new Uint8Array(PARTS)
    for (let s = 0; s < 4; s++) {
      const az = (r + (s + 0.5) / 4) * ROW_DEG
      const kept = keptFor(sunVector(az, 35))
      for (let p = 0; p < PARTS; p++) row[p] |= kept[p]
    }
    rows.push(row)
  }
  return rows
}

// Row of the table for a sun at compass angle az (degrees).
export function rowFor(azDeg) {
  const a = ((azDeg % 360) + 360) % 360
  return Math.min(ROWS - 1, Math.floor(a / ROW_DEG))
}

// Centres of the objects for a scene size, on the ground, centred on the origin.
export function objectsFor(count, spacing) {
  const [cols, rows] = LAYOUT[count]
  const out = []
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      out.push([(c - (cols - 1) / 2) * spacing, 0, (r - (rows - 1) / 2) * spacing])
    }
  }
  return out
}
