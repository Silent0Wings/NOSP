import { STEPS } from '../config/constants.js'
import { DEMO_NOTE, RECORDED, HOW, CAVEATS, SOURCES } from '../config/dataset.js'

// Small DOM helper: text is always set with textContent, never as HTML.
function el(tag, attrs, text) {
  const node = document.createElement(tag)
  if (attrs) for (const k of Object.keys(attrs)) node.setAttribute(k, attrs[k])
  if (text !== undefined) node.textContent = text
  return node
}

function list(items) {
  const ul = el('ul', { class: 'plain-list' })
  for (const item of items) ul.appendChild(el('li', null, item))
  return ul
}

// The folded details: the demo's own note, the recorded numbers, how they were made, the limits and the sources.
function fillDetails(body) {
  body.appendChild(el('p', { class: 'details-lead' }, DEMO_NOTE))

  body.appendChild(el('h4', null, 'Recorded numbers (cost as a share of the baseline; lower is cheaper)'))
  const wrap = el('div', { class: 'tbl-wrap' })
  const table = el('table', { class: 'tbl' })
  const head = el('tr')
  for (const h of ['Measure', 'Result', 'Scope']) head.appendChild(el('th', { scope: 'col' }, h))
  table.appendChild(el('thead')).appendChild(head)
  const rows = el('tbody')
  for (const r of RECORDED) {
    const tr = el('tr')
    tr.appendChild(el('td', null, r.what))
    tr.appendChild(el('td', null, r.range))
    tr.appendChild(el('td', null, r.meshes))
    rows.appendChild(tr)
  }
  table.appendChild(rows)
  wrap.appendChild(table)
  body.appendChild(wrap)

  body.appendChild(el('h4', null, 'How the numbers were made'))
  body.appendChild(list(HOW))

  body.appendChild(el('h4', null, 'Limits'))
  body.appendChild(list(CAVEATS))

  body.appendChild(el('h4', null, 'Sources (repository files)'))
  body.appendChild(list(SOURCES))
}

// Plain description of the plane in use, for the note under the counters.
function planeText(plane, cols) {
  const first = plane.k
  const second = cols - plane.k
  if (plane.axis === 'x') {
    return 'a cut between columns: ' + first + ' columns on one side, ' + second + ' on the other'
  }
  return 'a cut between rows: ' + first + ' rows on one side, ' + second + ' on the other'
}

// Builds the tour, the details and the controls' text. The handlers receive the user's choices.
export function createGuide(handlers, info) {
  const $ = (id) => document.getElementById(id)
  let step = 0
  let mode = 'middle'

  const dots = $('tourDots')
  STEPS.forEach((s, i) => {
    const b = el('button', { type: 'button', class: 'tour-dot', title: 'Go to step ' + (i + 1) + ': ' + s.title }, String(i + 1))
    b.addEventListener('click', () => handlers.onStep(i))
    dots.appendChild(b)
  })
  $('backBtn').addEventListener('click', () => handlers.onStep(Math.max(0, step - 1)))
  $('nextBtn').addEventListener('click', () => handlers.onStep(Math.min(STEPS.length - 1, step + 1)))
  $('modeMiddle').addEventListener('click', () => handlers.onMode('middle'))
  $('modePicked').addEventListener('click', () => handlers.onMode('picked'))
  $('azSlider').addEventListener('input', (e) => handlers.onAz(Number(e.target.value)))
  $('elSlider').addEventListener('input', (e) => handlers.onEl(Number(e.target.value)))
  $('playBtn').addEventListener('click', () => handlers.onPlay())
  $('themeBtn').addEventListener('click', () => handlers.onTheme())

  fillDetails($('detailsBody'))
  $('hudTotal').textContent = String(info.blocks)
  $('headlineText').textContent =
    'less counted cost than plain bvh-index at the median, across 9 recorded meshes. Counted, not timed.'

  return {
    setStep(i) {
      step = i
      const s = STEPS[i]
      $('tourTitle').textContent = s.title
      $('tourText').textContent = s.text
      $('tourTry').textContent = s.tryIt
      $('backBtn').disabled = i === 0
      $('nextBtn').disabled = i === STEPS.length - 1
      for (let k = 0; k < dots.children.length; k++) {
        dots.children[k].classList.toggle('on', k === i)
      }
    },
    setMode(m) {
      mode = m
      $('modeMiddle').setAttribute('aria-pressed', String(m === 'middle'))
      $('modePicked').setAttribute('aria-pressed', String(m === 'picked'))
      $('dockHint').textContent = 'Drag the scene to look around. Turn the rays with the sliders or Play.'
    },
    setRays(az, elev) {
      $('azSlider').value = String(Math.round(az) % 360)
      $('elSlider').value = String(Math.round(elev))
    },
    setPlay(on) {
      const b = $('playBtn')
      b.textContent = on ? 'Pause' : 'Play'
      b.setAttribute('aria-pressed', String(on))
    },
    setTheme(name) {
      $('themeBtn').textContent = name === 'dark' ? 'Light' : 'Dark'
    },
    // d: { tests, skipped, middleTests, pickedTests, plane } for the current ray direction and mode.
    update(d) {
      const tested = info.blocks - d.skipped
      $('hudTests').textContent = d.tests.toLocaleString('en-US')
      $('hudSkipped').textContent = String(d.skipped)
      $('hudFill').style.width = Math.round((tested / info.blocks) * 100) + '%'
      $('hudCompare').textContent =
        'Middle split: ' + d.middleTests.toLocaleString('en-US') + ' tests. Picked for this view: ' +
        d.pickedTests.toLocaleString('en-US') + ' tests.'
      if (mode === 'middle') {
        $('hudNote').textContent = 'The plane is ' + planeText(d.plane, info.cols) + '. Demo counts, not measurements.'
      } else {
        $('hudNote').textContent =
          'The demo tried 14 planes for these rays and kept the one with the fewest tests: ' +
          planeText(d.plane, info.cols) + '. Demo counts, not measurements.'
      }
    }
  }
}
