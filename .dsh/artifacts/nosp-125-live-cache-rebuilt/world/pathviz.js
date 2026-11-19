import { CONFIG, palette } from '../config/constants.js'

// REAL positions: the 8 recorded camera paths of mesh T100k_2 (world/path_data.js `pos`), scaled so that the run's
// unit radius equals the bunny's radius. REAL balls: one per recorded miss, centre and radius from the cache rule
// (systems/cache.js). The marker is the recorded camera of the current frame.
export function buildPathViz(scene, P, replay, toScene, scale, meshRadius) {
  const perPath = P.framesPerPath
  const points = []
  for (let g = 0; g < replay.frames; g++) points.push(toScene(P.pos[g * 3], P.pos[g * 3 + 1], P.pos[g * 3 + 2]))

  const lines = []
  for (let p = 0; p < P.paths; p++) {
    const line = BABYLON.MeshBuilder.CreateLines('path' + p, { points: points.slice(p * perPath, (p + 1) * perPath) }, scene)
    line.isPickable = false
    lines.push(line)
  }

  function flatMat(name, hex, alpha) {
    const m = new BABYLON.StandardMaterial(name, scene)
    m.disableLighting = true
    m.emissiveColor = BABYLON.Color3.FromHexString(hex)
    m.specularColor = BABYLON.Color3.Black()
    if (alpha < 1) {
      m.alpha = alpha
      m.backFaceCulling = false
      m.disableDepthWrite = true
    }
    return m
  }

  const hitMat = flatMat('markerHit', CONFIG.colors.hit, 1)
  const missMat = flatMat('markerMiss', CONFIG.colors.miss, 1)
  const plainMat = flatMat('markerPlain', CONFIG.colors.accent, 1)
  const ballIdle = flatMat('ballIdle', CONFIG.colors.accent, 0.06)
  const ballOn = flatMat('ballOn', CONFIG.colors.hit, 0.16)

  const marker = BABYLON.MeshBuilder.CreateSphere('camMarker', { diameter: meshRadius * 0.34, segments: 12 }, scene)
  marker.isPickable = false
  marker.material = hitMat

  const centre = toScene(P.target[0], P.target[1], P.target[2])
  let sight = null

  const balls = replay.balls.map((b) => {
    const at = toScene(b.centre[0], b.centre[1], b.centre[2])
    const shell = BABYLON.MeshBuilder.CreateSphere('ball' + b.index, { diameter: 2 * b.radius * scale, segments: 24 }, scene)
    shell.position = at
    shell.material = ballIdle
    shell.isPickable = false
    shell.alphaIndex = 2
    const dot = BABYLON.MeshBuilder.CreateSphere('ballDot' + b.index, { diameter: meshRadius * 0.2, segments: 8 }, scene)
    dot.position = at.clone()
    dot.material = missMat
    dot.isPickable = false
    shell.setEnabled(false)
    dot.setEnabled(false)
    return { shell, dot }
  })

  let theme = 'dark'
  let lastPath = -1

  function paintLines(current) {
    const pal = palette(theme)
    lines.forEach((line, p) => {
      line.color = BABYLON.Color3.FromHexString(p === current ? pal.pathOn : pal.path)
      line.alpha = p === current ? 1 : 0.45
    })
    lastPath = current
  }
  paintLines(0)

  return {
    position: (g) => points[g],
    // state: { showCache, showBalls, hit, slot, stored }
    update(g, state) {
      const at = points[g]
      marker.position.copyFrom(at)
      marker.material = !state.showCache ? plainMat : state.hit ? hitMat : missMat
      sight = BABYLON.MeshBuilder.CreateLines('sight', { points: [at, centre], instance: sight || undefined, updatable: true }, scene)
      sight.color = marker.material.emissiveColor
      sight.isPickable = false
      const path = Math.floor(g / perPath)
      if (path !== lastPath) paintLines(path)
      balls.forEach((b, i) => {
        const here = state.showCache && i < state.stored
        b.dot.setEnabled(here)
        b.shell.setEnabled(here && state.showBalls)
        b.shell.material = i === state.slot ? ballOn : ballIdle
      })
    },
    setMarkerVisible(on) {
      marker.setEnabled(!!on)
    },
    setTheme(name) {
      theme = name
      ballIdle.emissiveColor = BABYLON.Color3.FromHexString(palette(name).ball)
      paintLines(lastPath)
    }
  }
}
