import { RECORD, TIERS } from './numbers.js'
import { loadBabylon } from './babylon.js'
import { buildShape, binSkipped, nearestIndex, TABLE_DIRS } from './shape.js'

const THEMES = {
  dark: { clear: '#0b0c10', drawn: '#9fb4d6', marker: '#ffe66b' },
  light: { clear: '#eef1f6', drawn: '#6f84ab', marker: '#b8860b' }
}
const STORE_KEY = 'nosp-theme'

// The three steps of the guide. "{headline}" is replaced below with the recorded range.
const STEPS = [
  {
    title: 'The problem',
    text:
      'A mesh is many small triangles. From one spot, many of them face away from the camera. Drawing the whole mesh still sends every triangle to the GPU, and the GPU then throws the away-facing ones out.',
    tryIt: 'Drag the scene to orbit. The counter shows how many triangles are sent.',
    mode: 'whole',
    play: false
  },
  {
    title: 'What we do',
    text:
      'A table, built before the run, lists for each camera region which groups can be seen from there. Inside those groups, each bin of triangles that all face away is skipped. The check runs every frame, and the GPU still draws what is left.',
    tryIt: 'Watch the table row and the counter change as the camera moves. Click a cell in the strip to jump there.',
    mode: 'ours',
    play: true
  },
  {
    title: 'The result',
    text:
      'On the recorded runs this is {headline} faster than the whole mesh, in the three size tiers, counted with the GPU and CPU time per draw. Counted the other way, with GPU and host time added, it is slower. The details say which is which.',
    tryIt: 'Switch to Whole mesh: the picture hardly changes, but the counter does.',
    mode: 'ours',
    play: false
  }
]

const pct = (x) => (x >= 0 ? x.toFixed(1) + ' % faster' : Math.abs(x).toFixed(1) + ' % slower')
const $ = (id) => {
  const node = document.getElementById(id)
  if (!node) throw new Error('the page is missing the element #' + id)
  return node
}

function fail(message) {
  const note = document.createElement('div')
  note.className = 'scene-error'
  note.textContent = message
  $('stage').appendChild(note)
}

function readStoredTheme() {
  try {
    const v = window.localStorage.getItem(STORE_KEY)
    return v === 'light' || v === 'dark' ? v : null
  } catch (error) {
    return null
  }
}

function storeTheme(name) {
  try {
    window.localStorage.setItem(STORE_KEY, name)
  } catch (error) {
    // Storage blocked: the theme still applies for this view.
  }
}

function initialTheme() {
  const stored = readStoredTheme()
  if (stored) return stored
  const light = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches
  return light ? 'light' : 'dark'
}

function fillDetails(shape) {
  const body = $('detailsBody')
  const rec = RECORD
  const rows = TIERS.map(
    (t) =>
      '<tr><td>' +
      t.name +
      '</td><td>' +
      pct(t.fasterPct) +
      '</td><td>' +
      t.slowEndPct.toFixed(1) +
      ' %</td><td>' +
      pct(t.addedPct) +
      '</td><td>' +
      pct(t.table145Pct) +
      '</td></tr>'
  ).join('')
  body.innerHTML =
    '<p class="details-lead">Full run of ' +
    rec.finished +
    ': ' +
    rec.verdict +
    ' (the three size tiers). ' +
    rec.meshes +
    ' meshes, ' +
    rec.viewsPerMesh +
    ' camera views each, ' +
    rec.seeds +
    ' seeds, worst seed per mesh. Hardware record ' +
    rec.hardware +
    ', renderer ' +
    rec.renderer +
    ' (required).</p>' +
    '<h4>The recorded numbers</h4>' +
    '<div class="tbl-wrap"><table class="tbl"><tr><th>Tier</th><th>Gated: this version</th><th>Slow end of the 95 % interval</th><th>Reported: GPU and host time added</th><th>Reported: idea 145, plain table</th></tr>' +
    rows +
    '</table></div>' +
    '<p class="details-note">Gate: every tier must be faster than the whole mesh, and the slow end of its 95 % interval must be faster too. The whole mesh is drawn in one call with the GPU\'s own back-face culling, on the same views and in the same rounds. The control (the whole mesh drawn twice) comes out at ' +
    rec.aaRatio +
    ' with a half-width of ' +
    rec.aaHalfWidth +
    ', so the timing is steady.</p>' +
    '<h4>What a frame counts</h4>' +
    '<ul class="plain-list"><li>The cost of a frame is the longer of GPU time and CPU time on the render thread, per draw.</li>' +
    '<li>The table lookup is added: about ' +
    rec.lookupNs +
    ' ns (recorded).</li>' +
    '<li>Under the frame rule above, this version wins in every tier. With the GPU and host time added together instead, it is slower in every tier (reported, not gated).</li></ul>' +
    '<h4>Why the earlier idea failed</h4>' +
    '<p class="details-note">Idea 121 (its parent) lost 0 of 3: its baseline removed back faces on the CPU for free, sent back-facing triangles of kept cells, and paid ' +
    rec.parentNetworkUs +
    ' us of network inference per view. Here the table replaces the network, and the baseline is the whole mesh with the GPU\'s culling.</p>' +
    '<h4>Limits</h4>' +
    '<ul class="plain-list"><li>The scene is the T100k mesh the idea ran on, reduced from ' + shape.sourceTriangles.toLocaleString('en-US') + ' to ' + shape.tris.length.toLocaleString('en-US') + ' triangles for the browser. The counter counts the reduced mesh, not the recorded one.</li>' +
    '<li>Holes (groups wrongly hidden) are reported in the record and are not a pass or fail rule. No hole count is shown here.</li>' +
    '<li>The result holds for these size tiers under the frame rule above. The record does not give a result for other GPUs.</li></ul>' +
    '<h4>Sources</h4>' +
    '<dl class="sources"><dt>Record and gate</dt><dd>winning_ideas/147_one_mesh_table_normal_bins/GRADUATION.md</dd>' +
    '<dt>Numbers in the README</dt><dd>winning_ideas/147_one_mesh_table_normal_bins/README.md</dd>' +
    '<dt>Catalog entry</dt><dd>doc/ideas/catalog.json (id 147_one_mesh_table_normal_bins)</dd>' +
    '<dt>Renderer rule</dt><dd>winning_ideas/147_one_mesh_table_normal_bins/configs/table_normal_bins.json</dd></dl>'
}

async function main() {
  const canvas = $('renderCanvas')
  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)

  const engine = new BABYLON.Engine(canvas, true, { preserveDrawingBuffer: false, stencil: true })
  const scene = new BABYLON.Scene(engine)
  scene.useRightHandedSystem = true

  const camera = new BABYLON.ArcRotateCamera('camera', 0.8, 1.1, 4.6, BABYLON.Vector3.Zero(), scene)
  camera.fov = 0.8
  camera.minZ = 0.05
  camera.maxZ = 100
  camera.lowerRadiusLimit = 2.6
  camera.upperRadiusLimit = 9
  camera.lowerBetaLimit = 0.05
  camera.upperBetaLimit = Math.PI - 0.05
  camera.wheelDeltaPercentage = 0.02
  camera.panningSensibility = 0
  camera.attachControl(canvas, true)

  const fill = new BABYLON.HemisphericLight('fill', new BABYLON.Vector3(0, 1, 0), scene)
  fill.intensity = 0.9
  const key = new BABYLON.DirectionalLight('key', new BABYLON.Vector3(-0.4, -1, -0.3), scene)
  key.intensity = 0.6

  // Back faces are not culled here: the surface is open, and the triangles that face away are the ones the bins skip.
  const mat = new BABYLON.StandardMaterial('shape', scene)
  mat.backFaceCulling = false
  mat.specularColor = new BABYLON.Color3(0.12, 0.12, 0.12)

  const shape = buildShape(scene)
  shape.mesh.material = mat
  const marker = BABYLON.MeshBuilder.CreateSphere('marker', { diameter: 0.16 }, scene)
  marker.isPickable = false
  const markerMat = new BABYLON.StandardMaterial('markerMat', scene)
  markerMat.emissiveColor = new BABYLON.Color3(1, 0.9, 0.42)
  marker.material = markerMat

  const state = { mode: 'ours', play: false, row: -1, sent: -1, bins: -1, missed: -1, slider: -1 }
  let theme = initialTheme()

  function applyTheme(name) {
    theme = name
    document.documentElement.dataset.theme = name
    const pal = THEMES[name] || THEMES.dark
    scene.clearColor = BABYLON.Color4.FromHexString(pal.clear + 'ff')
    mat.diffuseColor = BABYLON.Color3.FromHexString(pal.drawn)
    markerMat.emissiveColor = BABYLON.Color3.FromHexString(pal.marker)
    $('themeBtn').textContent = name === 'dark' ? 'Light' : 'Dark'
    storeTheme(name)
  }

  const total = shape.tris.length

  // Once per frame: the table row for the camera's direction, the bins that are drawn, and the counts.
  function frame() {
    const P = camera.position
    const p = [P.x, P.y, P.z]
    const len = Math.hypot(p[0], p[1], p[2]) || 1
    const u = [p[0] / len, p[1] / len, p[2] / len]
    const row = nearestIndex(shape.dirs, u)
    const keep = shape.rows[row]
    const ours = state.mode === 'ours'

    let sent = 0
    let binsOn = 0
    for (const bin of shape.bins) {
      const on = !ours || (keep[bin.group] === 1 && !binSkipped(bin, p))
      shape.setOn(bin, on)
      if (on) {
        sent += bin.tris.length
        binsOn += 1
      }
    }

    shape.flush()

    // Check against the exact per-triangle test: a triangle that faces the camera but whose bin is not drawn is missed.
    let missed = 0
    for (const tr of shape.tris) {
      const toCam = [p[0] - tr.g[0], p[1] - tr.g[1], p[2] - tr.g[2]]
      if (tr.n[0] * toCam[0] + tr.n[1] * toCam[1] + tr.n[2] * toCam[2] > 0 && !tr.owner.on) missed += 1
    }

    marker.position.set(u[0] * 2.3, u[1] * 2.3, u[2] * 2.3)
    const turn = (Math.atan2(p[2], p[0]) + 2 * Math.PI) % (2 * Math.PI)
    $('camSlider').value = String(Math.round((turn / (2 * Math.PI)) * 1000))

    if (row !== state.row) {
      state.row = row
      const cells = document.querySelectorAll('#strip .strip-cell')
      cells.forEach((c, i) => c.classList.toggle('on', i === row))
      $('hudRow').textContent = 'Table row ' + (row + 1) + ' of ' + TABLE_DIRS + ' (the camera\'s region)'
    }
    if (sent !== state.sent || binsOn !== state.bins || missed !== state.missed || state.mode !== state.shown) {
      state.sent = sent
      state.bins = binsOn
      state.missed = missed
      state.shown = state.mode
      $('hudSent').textContent = sent.toLocaleString('en-US')
      $('hudOf').textContent = 'of ' + total.toLocaleString('en-US') + ' triangles sent to the GPU'
      $('hudFill').style.width = ((sent / total) * 100).toFixed(1) + '%'
      $('hudNote').textContent =
        (ours
          ? 'Bins skipped: ' + (shape.bins.length - binsOn) + ' of ' + shape.bins.length + '. '
          : 'Whole mesh: every bin is sent. ') +
        'Visible triangles not sent: ' + missed + ' (checked every frame).'
    }
  }

  function setMode(mode) {
    state.mode = mode
    $('armOurs').setAttribute('aria-pressed', String(mode === 'ours'))
    $('armWhole').setAttribute('aria-pressed', String(mode === 'whole'))
    $('dockHint').textContent =
      mode === 'ours'
        ? 'Drag to orbit, wheel to zoom. Only the bins the table and the bin test keep are sent.'
        : 'Drag to orbit, wheel to zoom. Every bin of the mesh is sent; the GPU culls the back faces.'
  }

  function setPlay(on) {
    state.play = on
    $('playBtn').textContent = on ? 'Pause' : 'Play'
    $('playBtn').setAttribute('aria-pressed', String(on))
  }

  function aimAt(d) {
    camera.alpha = Math.atan2(d[2], d[0])
    camera.beta = Math.acos(Math.max(-1, Math.min(1, d[1])))
  }

  // Guide.
  let step = 0
  function showStep(i) {
    step = Math.max(0, Math.min(STEPS.length - 1, i))
    const s = STEPS[step]
    $('tourTitle').textContent = s.title
    $('tourText').textContent = s.text.replace('{headline}', headlineText)
    $('tourTry').textContent = s.tryIt
    $('tourDots').innerHTML = ''
    STEPS.forEach((_, k) => {
      const b = document.createElement('button')
      b.type = 'button'
      b.className = 'tour-dot' + (k === step ? ' on' : '')
      b.textContent = String(k + 1)
      b.title = 'Go to step ' + (k + 1) + ' of the guide.'
      b.addEventListener('click', () => showStep(k))
      $('tourDots').appendChild(b)
    })
    $('backBtn').disabled = step === 0
    $('nextBtn').disabled = step === STEPS.length - 1
    setMode(s.mode)
    setPlay(s.play)
  }

  const lo = Math.min(...TIERS.map((t) => t.fasterPct))
  const hi = Math.max(...TIERS.map((t) => t.fasterPct))
  const headlineText = Math.round(lo) + ' % to ' + Math.round(hi) + ' %'
  $('headlineNum').textContent = headlineText
  $('tierChips').innerHTML = TIERS.map(
    (t) => '<span class="chip">' + t.name + ' <b>' + t.fasterPct.toFixed(1) + ' %</b></span>'
  ).join('')

  // Table strip: one cell per table row; a click moves the camera to that region.
  const strip = $('strip')
  shape.dirs.forEach((d, i) => {
    const cell = document.createElement('button')
    cell.type = 'button'
    cell.className = 'strip-cell'
    cell.title = 'Row ' + (i + 1) + ': move the camera to this region.'
    cell.setAttribute('aria-label', 'Table row ' + (i + 1) + ': move the camera to this region')
    cell.addEventListener('click', () => {
      setPlay(false)
      aimAt(d)
    })
    strip.appendChild(cell)
  })

  $('armOurs').addEventListener('click', () => setMode('ours'))
  $('armWhole').addEventListener('click', () => setMode('whole'))
  $('playBtn').addEventListener('click', () => setPlay(!state.play))
  $('camSlider').addEventListener('input', (e) => {
    setPlay(false)
    const a = (Number(e.target.value) / 1000) * 2 * Math.PI
    camera.alpha = a
  })
  $('backBtn').addEventListener('click', () => showStep(step - 1))
  $('nextBtn').addEventListener('click', () => showStep(step + 1))
  $('themeBtn').addEventListener('click', () => applyTheme(theme === 'dark' ? 'light' : 'dark'))
  window.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowLeft') showStep(step - 1)
    if (e.key === 'ArrowRight') showStep(step + 1)
  })

  scene.onBeforeRenderObservable.add(() => {
    if (state.play) {
      camera.alpha += (engine.getDeltaTime() / 1000) * 0.2
    }
    frame()
  })

  fillDetails(shape)
  applyTheme(theme)
  showStep(0)
  console.info('[scene3d] ready: ' + total + ' triangles in ' + shape.bins.length + ' bins, ' + shape.groupCount + ' groups, reduced from ' + shape.sourceTriangles + ' triangles')

  engine.runRenderLoop(() => scene.render())
  window.addEventListener('resize', () => engine.resize())
}

main().catch((error) => {
  const detail = error && error.message ? error.message : String(error)
  console.error('[scene3d] failed to start: ' + detail)
  fail('3D scene failed to start: ' + detail)
})
