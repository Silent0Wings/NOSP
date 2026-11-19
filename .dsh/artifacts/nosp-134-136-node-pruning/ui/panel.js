import { CONFIG } from '../config/constants.js'
import {
  IDEAS, IDEA_ORDER, SEEDS, TIER_ORDER, SETUP, MESH_TRIANGLES, COUNTED, CAVEATS, SOURCES,
  RULE_CHECKS, RULE_COUNT, RULE_RESULT, TOUR, OTHER_PAGES, PAGE_NOTES
} from '../config/dataset.js'
import { MESH } from '../world/data_groups.js'
import { VIEWS } from '../world/data_views.js'
import { el, segmented, table, lessPct, num } from './dom.js'

const TIER_NAME = { T100k: '100k triangles', T250k: '250k triangles', T500k: '500k triangles' }
const SHELL_NAME = ['Near', 'Middle', 'Far']
const $ = (id) => document.getElementById(id)

// Wires the static markup of index.html: the tour, the controls, the counter, the headline and the folded details.
// handlers: onStep, onIdea, onArm, onShell, onSeed, onBoxes, onTheme.
export function createPanel(handlers) {
  // ---- tour ----
  $('tourBack').addEventListener('click', () => handlers.onStep(-1))
  $('tourNext').addEventListener('click', () => handlers.onStep(1))

  // ---- controls ----
  const ideaSeg = segmented(
    IDEA_ORDER.map((id) => ({
      value: id,
      label: id,
      title: 'Idea ' + id + ': a network must decide something on ' + RULE_COUNT[id] + ' of the 3 sets of views.'
    })),
    handlers.onIdea
  )
  $('ideaSeg').replaceWith(ideaSeg.node)
  const ruleItems = RULE_CHECKS.map((text) => {
    const li = el('li', 'g-rule-item', text)
    $('ruleList').appendChild(li)
    return li
  })

  const armSeg = segmented(
    [
      { value: 'ours', label: 'Ours', title: 'The network marks tree leaves to skip; the rest is drawn.' },
      { value: 'whole', label: 'Whole mesh', title: 'Nothing is skipped: every tree leaf is drawn.' }
    ],
    handlers.onArm
  )
  $('armSeg').replaceWith(armSeg.node)

  const shellSeg = segmented(
    SHELL_NAME.map((name, i) => ({
      value: i,
      label: name,
      title: 'Move the camera to the ' + name.toLowerCase() + ' distance (same as scrolling).'
    })),
    handlers.onShell
  )
  $('shellSeg').replaceWith(shellSeg.node)

  const seedSeg = segmented(
    SEEDS.map((s, i) => ({
      value: s,
      label: 'Network ' + (i + 1),
      title: 'The network trained with seed ' + s + '. The pass / fail test takes the weakest of the three.'
    })),
    handlers.onSeed
  )
  $('seedSeg').replaceWith(seedSeg.node)

  const boxes = $('boxesBox')
  boxes.addEventListener('change', () => handlers.onBoxes(boxes.checked))
  $('themeBtn').addEventListener('click', () => handlers.onTheme())

  // ---- legend over the scene ----
  const legendItems = CONFIG.categories.map((c) => {
    const li = el('li', 'g-legend-item')
    const sw = el('span', 'g-swatch')
    sw.style.background = 'var(' + c.css + ')'
    li.appendChild(sw)
    li.appendChild(el('span', '', c.label))
    $('legend').appendChild(li)
    return li
  })

  // ---- details (folded) ----
  const body = $('detailsBody')
  const h = (text) => body.appendChild(el('h3', 'g-h3', text))
  const note = (text) => body.appendChild(el('p', 'g-note', text))
  const list = (items) => {
    const ul = el('ul', 'g-list')
    items.forEach((t) => ul.appendChild(el('li', '', t)))
    body.appendChild(ul)
    return ul
  }

  h('Where the network is')
  const netNote = note('')
  const otherTable = el('table', 'b3d-table g-pages')
  OTHER_PAGES.forEach((p) => {
    const tr = el('tr')
    const name = el('td')
    if (p.href) {
      const a = el('a', '', p.name)
      a.href = p.href
      a.title = 'Open the page of ' + p.name + '.'
      name.appendChild(a)
    } else name.textContent = p.name
    tr.appendChild(name)
    tr.appendChild(el('td', '', p.text))
    otherTable.appendChild(tr)
  })
  body.appendChild(otherTable)

  const tierHead = h('')
  const tierTable = table(['Mesh size', 'Less GPU time', 'Low end (95 %)', 'Control'])
  body.appendChild(tierTable.node)
  note(
    'Less GPU time than back-face culling alone. To pass, the value and the low end of its 95 % range must both be above 0 on every size. ' +
      'Control = the whole mesh timed against itself (should be about 0 %). ' +
      SETUP.meshes + ' meshes (3 per size), ' + SETUP.viewsPerMesh + ' test views per mesh (' + SETUP.directions + ' directions x ' +
      SETUP.shells + ' distances), ' + SETUP.seeds + ' networks per mesh, the weakest counts.'
  )
  const reportedTable = table(['Mesh size', 'Ours vs whole mesh', 'Back-face vs whole mesh'])
  body.appendChild(reportedTable.node)
  note('Less GPU time than drawing the whole mesh with no test. Reported beside the pass / fail test, not part of it.')

  h('The three ideas side by side')
  const compareTable = table(['', '134', '135', '136'])
  body.appendChild(compareTable.node)
  note('The networks are the same in the three runs except one: network 1 of mesh T100k_1 in idea 136.')

  const meshHead = h('')
  const meshTable = table(['Mesh', 'Triangles', 'Less GPU time'])
  body.appendChild(meshTable.node)
  note('Per mesh, weakest of its 3 networks. Reported only. ' + MESH.mesh + ' is the mesh in the scene.')

  const ruleHead = h('')
  const attemptTable = table(['Training seed', 'Threshold', 'Result'])
  body.appendChild(attemptTable.node)
  const seedTable = table(['Network', 'Leaves kept (mean)', 'Skipped by mistake', 'Network time'])
  body.appendChild(seedTable.node)
  note(
    'Mesh ' + MESH.mesh + ', 108 test views. Leaves kept of ' + num(MESH.groups) +
      '. Skipped by mistake = share of the visible leaves that were skipped (reported, never pass / fail). Network time = median per view, reported only.'
  )

  h('What is counted')
  list(COUNTED)
  h('What this page shows')
  list(PAGE_NOTES)
  h('Limits')
  list(CAVEATS)
  h('Sources')
  const src = el('ul', 'g-list')
  SOURCES.forEach((t) => {
    const li = el('li')
    li.appendChild(el('code', '', t))
    src.appendChild(li)
  })
  body.appendChild(src)

  function fillIdea(id, seed, wholeUs) {
    const d = IDEAS[id]
    const pct = TIER_ORDER.map((t) => lessPct(d.tiers[t].ratio))

    // rule strip
    ruleItems.forEach((li, i) => li.classList.toggle('g-rule-on', i < RULE_COUNT[id]))
    $('ruleResult').textContent = RULE_RESULT[id]

    // headline: the weakest size, because the test needs every size to pass
    const pill = $('verdictPill')
    pill.textContent = d.verdict + ' · ' + d.passed + ' of ' + d.total + ' mesh sizes'
    pill.className = 'g-pill ' + (d.verdict === 'PASS' ? 'g-pill-pass' : 'g-pill-fail')
    $('resultIdea').textContent = 'Idea ' + id
    $('headNum').textContent = pct[0]
    $('headText').textContent =
      'less GPU time than back-face culling alone on the smallest meshes (100k triangles). ' + pct[1] + ' at 250k, ' + pct[2] + ' at 500k.'
    const warn = $('headWarn')
    warn.hidden = d.hardware === 'VALID'
    warn.textContent =
      d.hardware === 'VALID' ? '' : 'Hardware record of this run: INVALID (other programs loaded the machine; recorded before the timing).'
    const netUs = d.t100k1[seed].inferenceUs
    $('headNote').textContent =
      'On the mesh shown the gain is ' + lessPct(d.meshes[MESH.mesh]) + '. Not counted: the network\'s own time, about ' +
      netUs.toFixed(0) + ' µs per view here, against about ' + wholeUs.toFixed(0) + ' µs to draw this whole mesh.'

    // details
    netNote.textContent =
      'Idea ' + id + ': the network ran once per test view on the CPU (ONNX Runtime from Python), ' + d.inferenceUs[0] + ' to ' +
      d.inferenceUs[1] + ' µs per view (median, over the 9 meshes and 3 networks). This time is reported only; it is not in the GPU time. ' +
      'The rule runs once, after training, and only chooses which trained network is used.'
    tierHead.textContent = 'Idea ' + id + ' by mesh size · ' + d.verdict + ' ' + d.passed + ' of ' + d.total
    tierTable.setRows(
      TIER_ORDER.map((t) => {
        const x = d.tiers[t]
        return { cells: [TIER_NAME[t], lessPct(x.ratio), lessPct(x.ciUpper), ((x.aa - 1) * 100).toFixed(2) + ' %'], strong: 1 }
      })
    )
    reportedTable.setRows(
      TIER_ORDER.map((t) => ({ cells: [TIER_NAME[t], lessPct(d.tiers[t].netFull), lessPct(d.tiers[t].bfFull)] }))
    )
    compareTable.setRows(
      TIER_ORDER.map((t) => ({ cells: [TIER_NAME[t]].concat(IDEA_ORDER.map((k) => lessPct(IDEAS[k].tiers[t].ratio))) })).concat([
        { cells: ['Verdict'].concat(IDEA_ORDER.map((k) => IDEAS[k].verdict + ' ' + IDEAS[k].passed + '/' + IDEAS[k].total)) },
        { cells: ['Hardware record'].concat(IDEA_ORDER.map((k) => IDEAS[k].hardware)) },
        { cells: ['Trained again'].concat(IDEA_ORDER.map((k) => (IDEAS[k].retries === 'none' ? 'none' : '1 network'))) }
      ])
    )
    meshHead.textContent = 'Idea ' + id + ' per mesh'
    meshTable.setRows(
      Object.keys(d.meshes).map((m) => ({ cells: [m, num(MESH_TRIANGLES[m]), lessPct(d.meshes[m])], on: m === MESH.mesh }))
    )
    ruleHead.textContent = 'Idea ' + id + ': the rule on network 1 of ' + MESH.mesh
    attemptTable.setRows(d.attempts.map((a) => ({ cells: [String(a.seed), a.tau, a.result] })))
    seedTable.setRows(
      SEEDS.map((s, i) => {
        const x = d.t100k1[s]
        return {
          cells: [i + 1 + ' (seed ' + s + ')', x.keptGroups.toFixed(1), (x.holePooled * 100).toFixed(2) + ' %', x.inferenceUs.toFixed(0) + ' µs']
        }
      })
    )
  }

  let shownIdea = null
  let shownSeed = null

  // data: { state, step, counts, shell, perView, wholeUs }
  function update(data) {
    const s = data.state
    const t = TOUR[data.step]
    $('tourStep').textContent = 'Step ' + (data.step + 1) + ' of ' + TOUR.length
    $('tourTitle').textContent = t.title
    $('tourText').textContent = t.text
    $('tourTry').textContent = 'Try it: ' + t.tryIt
    $('tourBack').disabled = data.step === 0
    $('tourNext').disabled = data.step === TOUR.length - 1

    ideaSeg.set(s.idea)
    armSeg.set(s.arm)
    shellSeg.set(data.shell)
    seedSeg.set(s.seed)
    boxes.checked = s.boxes

    const c = data.counts
    const skipped = c[2] + c[3]
    const all = MESH.groups
    $('countDrawn').textContent = num(all - skipped)
    $('countAll').textContent = num(all)
    const skipLine = $('countSkipped')
    if (s.arm === 'whole') skipLine.textContent = 'Nothing skipped: the whole mesh'
    else if (skipped === 0) skipLine.textContent = 'The network skips nothing from here'
    else {
      skipLine.textContent =
        num(skipped) + ' skipped by the network (' + ((skipped / all) * 100).toFixed(1) + ' %)' + (c[3] ? ', ' + c[3] + ' by mistake' : '')
    }
    skipLine.classList.toggle('g-skip-on', s.arm === 'ours' && skipped > 0)
    $('countSeen').textContent =
      num(c[0] + c[3]) + ' can be seen from this camera · ' + SHELL_NAME[data.shell].toLowerCase() + ' · recorded camera ' +
      (s.view + 1) + ' of ' + VIEWS.length
    legendItems.forEach((li, i) => {
      li.hidden = i >= 2 && (s.arm === 'whole' || (i === 3 && c[3] === 0))
    })

    const n = SEEDS.indexOf(s.seed) + 1
    const p = data.perView
    $('seedNote').textContent =
      p.total === 0
        ? 'In idea ' + s.idea + ', network ' + n + ' skips nothing from any of the ' + VIEWS.length + ' test cameras.'
        : 'In idea ' + s.idea + ', network ' + n + ' skips leaves from ' + p.viewsWithAny + ' of the ' + VIEWS.length + ' test cameras.'

    // The idea blocks change only with the idea or the network, not with every camera move.
    if (shownIdea !== s.idea || shownSeed !== s.seed) {
      fillIdea(s.idea, s.seed, data.wholeUs)
      shownIdea = s.idea
      shownSeed = s.seed
    }
  }

  function setTheme(name) {
    $('themeBtn').textContent = name === 'dark' ? '☀ Light' : '☾ Dark'
  }

  return { update, setTheme }
}
