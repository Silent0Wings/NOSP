// Pure logic of the illustration. No Babylon here: js/main.js draws what this file decides.
// Three simple objects, each made of parts: a cube (27 parts), a sphere (33 parts) and a torus (16 parts).
// Each object has a list of the part ids it draws. The fault of idea 167: every object draws with the list of
// the LAST object (here the torus). The parts whose ids the last list does not name go missing.

const STEP = 0.8

// Part offsets of one shape, centred on the origin. Each entry: { id, x, y, z }.
function cubeParts() {
  const out = []
  for (let i = -1; i <= 1; i++) {
    for (let j = -1; j <= 1; j++) {
      for (let k = -1; k <= 1; k++) {
        out.push({ x: i * STEP, y: j * STEP, z: k * STEP })
      }
    }
  }
  return out
}

function sphereParts() {
  const out = []
  for (let i = -2; i <= 2; i++) {
    for (let j = -2; j <= 2; j++) {
      for (let k = -2; k <= 2; k++) {
        if (i * i + j * j + k * k <= 4) out.push({ x: i * STEP, y: j * STEP, z: k * STEP })
      }
    }
  }
  return out
}

function torusParts() {
  const out = []
  const n = 16
  const radius = 2.0
  for (let t = 0; t < n; t++) {
    const a = (2 * Math.PI * t) / n
    out.push({ x: radius * Math.cos(a), y: 0, z: radius * Math.sin(a) })
  }
  return out
}

// The three objects, in the order of the row. Part ids are the indices in each list.
// Each object is lifted so that its lowest part stands on the ground.
export function buildShapes() {
  const raw = [
    { name: 'cube', parts: cubeParts() },
    { name: 'sphere', parts: sphereParts() },
    { name: 'torus', parts: torusParts() }
  ]
  return raw.map((shape, index) => {
    const half = 0.36
    const lowest = Math.min(...shape.parts.map((p) => p.y)) - half
    const parts = shape.parts.map((p, id) => ({ id, x: p.x, y: p.y - lowest, z: p.z }))
    return { index, name: shape.name, parts, count: parts.length }
  })
}

// Ids of the parts that the last object's list names (the fault uses this list everywhere).
export function lastListIds(shapes) {
  return new Set(shapes[shapes.length - 1].parts.map((p) => p.id))
}

// Ids an object draws in the given list mode.
// 'own': all its own parts. 'last': its own parts that the last object's list names.
export function drawnIds(shapes, objIndex, listMode) {
  const own = shapes[objIndex].parts.map((p) => p.id)
  if (listMode === 'last') {
    const named = lastListIds(shapes)
    return own.filter((id) => named.has(id))
  }
  return own
}

// Parts an object should draw (its full list) that the current mode leaves out.
export function missingIds(shapes, objIndex, listMode) {
  const drawn = new Set(drawnIds(shapes, objIndex, listMode))
  return shapes[objIndex].parts.map((p) => p.id).filter((id) => !drawn.has(id))
}

// The self-check. With one object there is only one mesh in the scene, so the one buffer is always that object's
// own table: it reports 0 differing parts whatever the list mode. With all objects it compares every object's
// drawn parts with its full list, so the fault shows as differing parts.
export function checkDifferences(shapes, scope, listMode) {
  if (scope === 'one') {
    return { differing: 0, perObject: [0] }
  }
  const perObject = shapes.map((_, i) => missingIds(shapes, i, listMode).length)
  return { differing: perObject.reduce((a, b) => a + b, 0), perObject }
}

// Whether the check, as set up by its scope, can see the fault at all (a fact about the check, not the live count).
export function scopeCatchesFault(scope) {
  return scope === 'all'
}

// Totals for the counters.
export function totals(shapes, listMode) {
  let all = 0
  let drawn = 0
  const perObject = shapes.map((shape, i) => {
    const d = drawnIds(shapes, i, listMode).length
    all += shape.count
    drawn += d
    return { name: shape.name, count: shape.count, drawn: d, missing: shape.count - d }
  })
  return { all, drawn, missing: all - drawn, perObject }
}
