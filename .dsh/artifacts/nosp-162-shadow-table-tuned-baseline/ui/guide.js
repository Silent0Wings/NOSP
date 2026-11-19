import { STEPS } from '../config/constants.js'
import { TIERS, OTHER_ARMS, DEMO_NOTE, WHAT_CHANGED, HOW, CAVEATS } from '../config/dataset.js'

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

// The folded details: the demo's own note, what changed from idea 146, the recorded numbers, the other arms,
// how they were made, and the limits.
function fillDetails(body) {
  body.appendChild(el('p', { class: 'details-lead' }, DEMO_NOTE))

  body.appendChild(el('h4', null, 'What changed from idea 146'))
  body.appendChild(el('p', { class: 'details-lead' }, WHAT_CHANGED))

  body.appendChild(el('h4', null, 'Recorded numbers (faster, one decimal)'))
  const wrap = el('div', { class: 'tbl-wrap' })
  const table = el('table', { class: 'tbl' })
  const head = el('tr')
  for (const h of ['Mesh size', 'Against the tuned flat test', 'Against the whole-mesh draw']) {
    head.appendChild(el('th', { scope: 'col' }, h))
  }
  table.appendChild(el('thead')).appendChild(head)
  const rows = el('tbody')
  for (const t of TIERS) {
    const tr = el('tr')
    tr.appendChild(el('td', null, t.triangles + ' triangles'))
    tr.appendChild(el('td', null, t.vsTuned))
    tr.appendChild(el('td', null, t.vsWhole))
    rows.appendChild(tr)
  }
  table.appendChild(rows)
  wrap.appendChild(table)
  body.appendChild(wrap)
  body.appendChild(
    el(
      'p',
      { class: 'details-note' },
      'In every size, the upper end of the 95 % range of each comparison is still below 1 (the table is still faster).'
    )
  )

  body.appendChild(el('h4', null, 'Other arms of the same run (reported only)'))
  const otherWrap = el('div', { class: 'tbl-wrap' })
  const other = el('table', { class: 'tbl' })
  const oh = el('tr')
  oh.appendChild(el('th', { scope: 'col' }, 'Arm'))
  oh.appendChild(el('th', { scope: 'col' }, 'Result'))
  other.appendChild(el('thead')).appendChild(oh)
  const orows = el('tbody')
  for (const a of OTHER_ARMS) {
    const tr = el('tr')
    tr.appendChild(el('td', null, a.name))
    tr.appendChild(el('td', null, a.value))
    orows.appendChild(tr)
  }
  other.appendChild(orows)
  otherWrap.appendChild(other)
  body.appendChild(otherWrap)

  body.appendChild(el('h4', null, 'How the numbers were made'))
  body.appendChild(list(HOW))

  body.appendChild(el('h4', null, 'Limits'))
  body.appendChild(list(CAVEATS))
}

// Builds the tour, the details and the controls' text. The handlers receive the user's choices.
export function createGuide(handlers, info) {
  const $ = (id) => document.getElementById(id)
  let step = 0
  let mode = 'whole'

  const dots = $('tourDots')
  STEPS.forEach((s, i) => {
    const b = el('button', { type: 'button', class: 'tour-dot', title: 'Go to step ' + (i + 1) + ': ' + s.title }, String(i + 1))
    b.addEventListener('click', () => handlers.onStep(i))
    dots.appendChild(b)
  })
  $('backBtn').addEventListener('click', () => handlers.onStep(Math.max(0, step - 1)))
  $('nextBtn').addEventListener('click', () => handlers.onStep(Math.min(STEPS.length - 1, step + 1)))
  $('modeWhole').addEventListener('click', () => handlers.onMode('whole'))
  $('modeTuned').addEventListener('click', () => handlers.onMode('tuned'))
  $('modeTable').addEventListener('click', () => handlers.onMode('table'))
  $('azSlider').addEventListener('input', (e) => handlers.onAz(Number(e.target.value)))
  $('elSlider').addEventListener('input', (e) => handlers.onEl(Number(e.target.value)))
  $('playBtn').addEventListener('click', () => handlers.onPlay())
  $('themeBtn').addEventListener('click', () => handlers.onTheme())

  fillDetails($('detailsBody'))
  $('hudTotal').textContent = String(info.total)
  $('hudTotal2').textContent = String(info.total)
  $('headlineText').textContent =
    'faster than a tuned light-frustum test at 100k triangles, in the recorded run (38.7 % at 250k, 46.3 % at 500k).'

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
      $('modeWhole').setAttribute('aria-pressed', String(m === 'whole'))
      $('modeTuned').setAttribute('aria-pressed', String(m === 'tuned'))
      $('modeTable').setAttribute('aria-pressed', String(m === 'table'))
      $('dockHint').textContent = 'Drag the scene to look around. Move the light with the sliders or Play.'
    },
    setLight(az, elev) {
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
    // d: { tested, drawn, missed, inside } for the current light spot.
    update(d) {
      $('hudTested').textContent = String(d.tested)
      $('hudDrawn').textContent = String(d.drawn)
      $('hudFill').style.width = Math.round((d.tested / info.total) * 100) + '%'
      if (mode === 'whole') {
        $('hudNote').textContent = 'Whole mesh: nothing is tested, so every group is drawn.'
      } else if (mode === 'tuned') {
        $('hudNote').textContent =
          'The tuned test checks every group against the light pyramid. ' + d.inside + ' are inside it, and those are drawn.'
      } else {
        $('hudNote').textContent =
          'The table tests only the groups it lists. Groups it missed from this spot (demo count): ' + d.missed + '.'
      }
    }
  }
}
