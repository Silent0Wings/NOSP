import { CONFIG } from '../config/constants.js'
import { IDEAS, IDEA_ORDER, SEEDS, TIER_ORDER, SETUP, MESH_TRIANGLES, COUNTED, CAVEATS, SOURCES } from '../config/dataset.js'
import { MESH } from '../world/data_groups.js'
import { VIEWS } from '../world/data_views.js'
import { el, section, segmented, table, lessPct, num } from './dom.js'

// Left panel: the recorded verdict of the chosen idea, the controls, the measured tables and the limits.
// handlers: onIdea, onSeed, onArm, onView, onMostRemoved, onStand, onClose, onOverview, onShow, onDepth, onTheme.
export function createPanel(container, handlers, treeMaxDepth) {
  // The panel root and its title are in index.html (see the note there); everything else is built here.
  const root = container.querySelector('#panelRoot')
  const head = container.querySelector('#panelHead')
  head.appendChild(
    el(
      'p',
      'b3d-sub',
      'A small network reads the camera position and switches off whole tree nodes of a mesh before it is drawn. ' +
        'The three ideas share one gate and differ only in the test that decides if a trained network is usable.'
    )
  )

  // ---- idea picker + recorded verdict ----
  const ideaSeg = segmented(
    IDEA_ORDER.map((id) => ({ value: id, label: 'Idea ' + id, title: IDEAS[id].folder })),
    handlers.onIdea
  )
  root.appendChild(ideaSeg.node)

  const conclusion = el('div', 'b3d-conclusion')
  const pills = el('div', 'b3d-pills')
  const verdictPill = el('span', 'b3d-pill b3d-pill-pass', '')
  const hardwarePill = el('span', 'b3d-pill', '')
  pills.appendChild(verdictPill)
  pills.appendChild(hardwarePill)
  conclusion.appendChild(pills)
  const headline = el('p', 'b3d-conclusion-line', '')
  const ruleText = el('p', 'b3d-conclusion-text', '')
  const outcomeText = el('p', 'b3d-conclusion-text', '')
  const hardwareText = el('p', 'b3d-conclusion-warn', '')
  const verdictSrc = el('p', 'b3d-src', '')
  for (const n of [headline, ruleText, outcomeText, hardwareText, verdictSrc]) conclusion.appendChild(n)
  root.appendChild(conclusion)

  // ---- scene controls ----
  const controls = el('div', 'b3d-stages')
  controls.appendChild(el('h2', 'b3d-h3', 'Scene: mesh ' + MESH.mesh + ' (' + num(MESH.triangles) + ' triangles, ' + num(MESH.groups) + ' groups)'))

  const armField = el('div', 'b3d-field')
  armField.appendChild(el('span', 'b3d-field-label', 'What is drawn'))
  const armSeg = segmented(
    [
      { value: 'net', label: 'Network + back-face', title: 'Ours: the network removes groups, then back-face culling.' },
      { value: 'backface', label: 'Back-face only', title: 'Baseline: every group is sent; the GPU culls back-facing triangles.' },
      { value: 'full', label: 'Whole mesh', title: 'No test at all: all triangles are drawn.' }
    ],
    handlers.onArm
  )
  armField.appendChild(armSeg.node)
  controls.appendChild(armField)

  const seedField = el('div', 'b3d-field')
  seedField.appendChild(el('span', 'b3d-field-label', 'Network seed (3 per mesh; the gate takes the worst)'))
  const seedSeg = segmented(
    SEEDS.map((s) => ({ value: s, label: 'Seed ' + s, title: 'The network trained with seed ' + s + '.' })),
    handlers.onSeed
  )
  seedField.appendChild(seedSeg.node)
  controls.appendChild(seedField)

  const viewField = el('div', 'b3d-field')
  viewField.appendChild(el('span', 'b3d-field-label', 'Recorded camera (108 held-out views)'))
  const viewRow = el('div', 'b3d-slider-row')
  const prev = el('button', 'b3d-btn', '‹')
  prev.type = 'button'
  prev.title = 'Previous recorded camera.'
  const next = el('button', 'b3d-btn', '›')
  next.type = 'button'
  next.title = 'Next recorded camera.'
  const slider = el('input')
  slider.type = 'range'
  slider.min = '0'
  slider.max = String(VIEWS.length - 1)
  slider.step = '1'
  slider.title = 'Choose one of the 108 recorded cameras.'
  slider.setAttribute('aria-label', 'Recorded camera')
  const viewValue = el('span', 'b3d-slider-value', '')
  viewRow.appendChild(prev)
  viewRow.appendChild(slider)
  viewRow.appendChild(next)
  viewRow.appendChild(viewValue)
  viewField.appendChild(viewRow)
  const viewButtons = el('div', 'b3d-seg')
  const mk = (label, title, fn) => {
    const b = el('button', 'b3d-btn', label)
    b.type = 'button'
    b.title = title
    b.addEventListener('click', fn)
    viewButtons.appendChild(b)
    return b
  }
  mk('Most removed', 'Jump to the camera where this network removes the most groups.', () => handlers.onMostRemoved())
  mk('Stand here', 'Move your camera to the recorded camera position.', () => handlers.onStand())
  mk('Close-up', 'Look at the mesh from close by.', () => handlers.onClose())
  mk('Overview', 'Zoom out to see all 108 recorded cameras around the mesh.', () => handlers.onOverview())
  viewField.appendChild(viewButtons)
  controls.appendChild(viewField)
  let currentView = 0
  slider.addEventListener('input', () => handlers.onView(Number(slider.value)))
  prev.addEventListener('click', () => handlers.onView((currentView + VIEWS.length - 1) % VIEWS.length))
  next.addEventListener('click', () => handlers.onView((currentView + 1) % VIEWS.length))

  // legend with show / hide boxes and live counts
  const legend = el('ul', 'b3d-legend-row')
  const legendCounts = []
  CONFIG.categories.forEach((c, i) => {
    const li = el('li', 'b3d-legend-item')
    const label = el('label')
    const box = el('input')
    box.type = 'checkbox'
    box.checked = true
    box.title = 'Show or hide these groups.'
    box.addEventListener('change', () => handlers.onShow(i, box.checked))
    const sw = el('span', 'b3d-swatch')
    sw.style.background = 'var(' + c.css + ')'
    label.appendChild(box)
    label.appendChild(sw)
    label.appendChild(el('span', '', c.label))
    li.appendChild(label)
    const count = el('span', 'b3d-legend-count', '0')
    li.appendChild(count)
    legendCounts.push(count)
    legend.appendChild(li)
  })
  controls.appendChild(legend)
  controls.appendChild(
    el('p', 'b3d-note', 'One disc = one group of about 64 triangles (recorded centre, normal, area). Small spheres far out = the recorded cameras; red ones are cameras where this network removes groups.')
  )

  const depthField = el('div', 'b3d-field')
  depthField.appendChild(el('span', 'b3d-field-label', 'Tree boxes (recorded tree, ' + num(MESH.nodes) + ' nodes)'))
  const depthRow = el('div', 'b3d-slider-row')
  const depth = el('input')
  depth.type = 'range'
  depth.min = '0'
  depth.max = String(treeMaxDepth)
  depth.step = '1'
  depth.value = '0'
  depth.title = 'Show the tree nodes at one depth as boxes. 0 = off.'
  depth.setAttribute('aria-label', 'Tree depth')
  const depthValue = el('span', 'b3d-slider-value', 'off')
  depth.addEventListener('input', () => {
    const boxes = handlers.onDepth(Number(depth.value))
    depthValue.textContent = Number(depth.value) === 0 ? 'off' : 'depth ' + depth.value + ' · ' + boxes
  })
  depthRow.appendChild(depth)
  depthRow.appendChild(depthValue)
  depthField.appendChild(depthRow)
  controls.appendChild(depthField)

  const themeRow = el('div', 'b3d-controls')
  const themeBtn = el('button', 'b3d-btn', '')
  themeBtn.type = 'button'
  themeBtn.addEventListener('click', () => handlers.onTheme())
  themeRow.appendChild(themeBtn)
  controls.appendChild(themeRow)
  root.appendChild(controls)

  // ---- measured: tiers of the chosen idea ----
  const tiers = section('Measured result', '', true)
  const tierTable = table(['Tier', 'GPU time vs back-face', 'Less time', 'CI upper', 'A/A'])
  tiers.body.appendChild(tierTable.node)
  tiers.body.appendChild(
    el('p', 'b3d-note', 'Gate: ratio and CI upper must both be below 1 on every tier. A/A = the whole mesh timed against itself (noise control). ' +
      SETUP.meshes + ' meshes (3 per tier), ' + SETUP.viewsPerMesh + ' held-out views per mesh (' + SETUP.directions + ' directions x ' + SETUP.shells +
      ' distances), ' + SETUP.seeds + ' seeds, worst seed per mesh.')
  )
  const reportedTable = table(['Tier', 'Ours vs whole mesh', 'Back-face vs whole mesh'])
  tiers.body.appendChild(el('h3', 'b3d-h3', 'Reported beside the gate (not gated)'))
  tiers.body.appendChild(reportedTable.node)
  const tierSrc = el('p', 'b3d-src', '')
  tiers.body.appendChild(tierSrc)
  root.appendChild(tiers.node)

  // ---- the three ideas side by side ----
  const compare = section('The three ideas side by side', 'Same gate, almost the same numbers', false)
  const compareTable = table(['', '134', '135', '136'])
  compare.body.appendChild(compareTable.node)
  compare.body.appendChild(
    el('p', 'b3d-note', 'Less GPU time than back-face culling alone, per tier, as recorded. The networks are the same in the three runs except one (T100k_1 seed 1337 in idea 136).')
  )
  root.appendChild(compare.node)

  // ---- per mesh ----
  const meshes = section('Per mesh (worst seed)', '', false)
  const meshTable = table(['Mesh', 'Triangles', 'Ours / back-face', 'Less time'])
  meshes.body.appendChild(meshTable.node)
  meshes.body.appendChild(el('p', 'b3d-note', 'Reported per mesh, never gated on its own. T100k_1 is the mesh in the scene.'))
  root.appendChild(meshes.node)

  // ---- the rule ----
  const rule = section('The usable-network rule', '', false)
  const attemptTable = table(['Train seed', 'Threshold', 'Result'])
  rule.body.appendChild(el('p', 'b3d-note', 'Network T100k_1 seed 1337, the one that removes nothing in ideas 100, 134 and 135:'))
  rule.body.appendChild(attemptTable.node)
  const seedTable = table(['Seed', 'Groups kept (mean)', 'Holes', 'Network time'])
  rule.body.appendChild(el('h3', 'b3d-h3', 'T100k_1, the three seeds, 108 views'))
  rule.body.appendChild(seedTable.node)
  rule.body.appendChild(el('p', 'b3d-note', 'Groups kept of ' + num(MESH.groups) + ' before back-face culling. Holes = share of visible groups removed. Network time = median per view, reported only.'))
  root.appendChild(rule.node)

  // ---- counted ----
  const counted = section('What is counted', 'GPU draw time only', false)
  const countedList = el('ul', 'b3d-caveat-list')
  COUNTED.forEach((t) => countedList.appendChild(el('li', '', t)))
  counted.body.appendChild(countedList)
  const inferenceNote = el('p', 'b3d-note', '')
  counted.body.appendChild(inferenceNote)
  root.appendChild(counted.node)

  // ---- limits ----
  const limits = section('What this page does not show', 'Limits', false)
  limits.node.classList.add('b3d-limits')
  const limitList = el('ul', 'b3d-caveat-list')
  CAVEATS.forEach((t) => limitList.appendChild(el('li', '', t)))
  limits.body.appendChild(limitList)
  root.appendChild(limits.node)

  // ---- sources ----
  const sources = section('Sources', 'Recorded files behind every number', false)
  const sourceList = el('ul', 'b3d-caveat-list')
  SOURCES.forEach((t) => {
    const li = el('li')
    li.appendChild(el('code', '', t))
    sourceList.appendChild(li)
  })
  sources.body.appendChild(sourceList)
  sources.body.appendChild(el('p', 'b3d-note', 'Real: all numbers, the group discs, the removed / visible marks, the camera positions, the tree boxes. Nothing in the scene is an illustration; the discs are a down-sampled extract of the mesh.'))
  root.appendChild(sources.node)


  function fillIdea(id) {
    const d = IDEAS[id]
    verdictPill.textContent = 'Recorded verdict: ' + d.verdict + ' ' + d.passed + '/' + d.total + ' tiers'
    hardwarePill.textContent = 'Hardware record: ' + d.hardware
    hardwarePill.className = 'b3d-pill ' + (d.hardware === 'VALID' ? 'b3d-pill-ok' : 'b3d-pill-warn')
    const pct = TIER_ORDER.map((t) => lessPct(d.tiers[t].ratio))
    headline.textContent = pct.join(' / ') + ' less GPU time than back-face culling alone (T100k / T250k / T500k).'
    ruleText.textContent = 'Rule of idea ' + id + ': ' + d.rule
    outcomeText.textContent = 'What happened: ' + d.outcome
    hardwareText.textContent = d.hardware === 'VALID' ? '' : d.hardwareNote
    hardwareText.hidden = d.hardware === 'VALID'
    verdictSrc.textContent = 'Source: playground/_output/' + d.folder + '/full/verdict.json, hardware_run.md; doc/ideas/catalog.json. Finished ' + d.finished + '.'

    tiers.line.textContent = 'Idea ' + id + ': ' + d.verdict + ' ' + d.passed + '/' + d.total
    tierTable.setRows(
      TIER_ORDER.map((t) => {
        const x = d.tiers[t]
        return { cells: [t, x.ratio.toFixed(4), lessPct(x.ratio), x.ciUpper.toFixed(4), x.aa.toFixed(4)], strong: 2 }
      })
    )
    reportedTable.setRows(
      TIER_ORDER.map((t) => {
        const x = d.tiers[t]
        return { cells: [t, lessPct(x.netFull) + ' less', lessPct(x.bfFull) + ' less'] }
      })
    )
    tierSrc.textContent = 'Source: verdict.json key_metrics; gate_summary.md; scores.json units.<tier>.reported.'

    compareTable.setRows(
      TIER_ORDER.map((t) => ({ cells: [t].concat(IDEA_ORDER.map((k) => lessPct(IDEAS[k].tiers[t].ratio))) }))
        .concat([
          { cells: ['Verdict'].concat(IDEA_ORDER.map((k) => IDEAS[k].verdict + ' ' + IDEAS[k].passed + '/' + IDEAS[k].total)) },
          { cells: ['Hardware'].concat(IDEA_ORDER.map((k) => IDEAS[k].hardware)) },
          { cells: ['Retrained'].concat(IDEA_ORDER.map((k) => (IDEAS[k].retries === 'none' ? 'none' : '1 network'))) }
        ])
    )

    meshes.line.textContent = 'Idea ' + id + ', 9 meshes'
    meshTable.setRows(
      Object.keys(d.meshes).map((m) => ({
        cells: [m, num(MESH_TRIANGLES[m]), d.meshes[m].toFixed(4), lessPct(d.meshes[m])],
        on: m === MESH.mesh
      }))
    )

    rule.line.textContent = 'Idea ' + id + ': retries ' + (d.retries === 'none' ? 'none' : '3, on one network')
    attemptTable.setRows(d.attempts.map((a) => ({ cells: [String(a.seed), a.tau, a.result] })))
    seedTable.setRows(
      SEEDS.map((s) => {
        const x = d.t100k1[s]
        return { cells: [s, x.keptGroups.toFixed(1), (x.holePooled * 100).toFixed(2) + ' %', x.inferenceUs.toFixed(0) + ' µs'] }
      })
    )
    inferenceNote.textContent =
      'Network time in idea ' + id + ': ' + d.inferenceUs[0] + ' to ' + d.inferenceUs[1] +
      ' microseconds per view (median, over the 9 meshes and 3 seeds). It is not added to the GPU time.'
  }

  function update(state, counts) {
    currentView = state.view
    ideaSeg.set(state.idea)
    armSeg.set(state.arm)
    seedSeg.set(state.seed)
    slider.value = String(state.view)
    const v = VIEWS[state.view]
    viewValue.textContent = '#' + (state.view + 1) + ' · row ' + v.row
    counts.forEach((c, i) => {
      legendCounts[i].textContent = num(c)
    })
    fillIdea(state.idea)
  }

  function setTheme(name) {
    themeBtn.textContent = name === 'dark' ? '☀ Light theme' : '☾ Dark theme'
    themeBtn.title = 'Switch between the dark and the light theme (remembered).'
  }

  return { update, setTheme, dispose: () => root.remove() }
}
