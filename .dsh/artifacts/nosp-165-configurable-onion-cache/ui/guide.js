import { STEPS } from '../config/constants.js'
import { SIZES, HEADLINE, DEMO_NOTE, RECORDED_ROWS, CONDITION, PRECHECK, HOW, RECORD_STATUS, LIMITS } from '../config/dataset.js'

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

function table(head, rows) {
  const wrap = el('div', { class: 'tbl-wrap' })
  const t = el('table', { class: 'tbl' })
  const tr = el('tr')
  for (const h of head) tr.appendChild(el('th', { scope: 'col' }, h))
  t.appendChild(el('thead')).appendChild(tr)
  const body = el('tbody')
  for (const row of rows) {
    const r = el('tr')
    for (const cell of row) r.appendChild(el('td', null, cell))
    body.appendChild(r)
  }
  t.appendChild(body)
  wrap.appendChild(t)
  return wrap
}

// The folded details: the demo's note, the recorded numbers, the condition, the pre-check, how they were made,
// the record's status and the limits.
function fillDetails(body) {
  body.appendChild(el('p', { class: 'details-lead' }, DEMO_NOTE))

  body.appendChild(el('h4', null, 'Recorded numbers (full run 2026-11-19, PASS 3/3)'))
  body.appendChild(table(['Measure', '100k', '250k', '500k'], RECORDED_ROWS))
  body.appendChild(
    el('p', { class: 'details-note' }, 'Tuned settings: four stored answers and a 4-degree zone, found on separate tuning views and frozen before the timing.')
  )

  body.appendChild(el('h4', null, 'The condition'))
  body.appendChild(list(CONDITION))

  body.appendChild(el('h4', null, 'Pre-check by simulation (indicative, not measured)'))
  body.appendChild(list(PRECHECK))

  body.appendChild(el('h4', null, 'The graduation and the hardware record'))
  body.appendChild(list(RECORD_STATUS))

  body.appendChild(el('h4', null, 'How the numbers were made'))
  body.appendChild(list(HOW))

  body.appendChild(el('h4', null, 'Limits'))
  body.appendChild(list(LIMITS))
}

// Builds the tour, the controls' text and the details. The handlers receive the viewer's choices.
export function createGuide(handlers) {
  const $ = (id) => document.getElementById(id)
  let step = 0

  const dots = $('tourDots')
  STEPS.forEach((s, i) => {
    const b = el('button', { type: 'button', class: 'tour-dot', 'aria-label': 'Step ' + (i + 1) + ': ' + s.title, title: 'Go to step ' + (i + 1) + ': ' + s.title }, String(i + 1))
    b.addEventListener('click', () => handlers.onStep(i))
    dots.appendChild(b)
  })
  $('backBtn').addEventListener('click', () => handlers.onStep(Math.max(0, step - 1)))
  $('nextBtn').addEventListener('click', () => handlers.onStep(Math.min(STEPS.length - 1, step + 1)))

  $('anchorSlider').addEventListener('input', (e) => handlers.onAnchors(Number(e.target.value)))
  $('zoneSlider').addEventListener('input', (e) => handlers.onZone(Number(e.target.value)))
  $('speedSlider').addEventListener('input', (e) => handlers.onSpeed(Number(e.target.value)))
  $('teleportBtn').addEventListener('click', () => handlers.onTeleport())
  $('playBtn').addEventListener('click', () => handlers.onPlay())
  $('keepBtn').addEventListener('click', () => handlers.onJump('keep'))
  $('clearBtn').addEventListener('click', () => handlers.onJump('clear'))
  $('themeBtn').addEventListener('click', () => handlers.onTheme())

  const sizeBox = $('sizeSwitch')
  SIZES.forEach((s, i) => {
    const b = el('button', { type: 'button', 'aria-pressed': 'false', title: 'Show the recorded numbers for ' + s + ' triangles.' }, s)
    b.addEventListener('click', () => handlers.onSize(i))
    sizeBox.appendChild(b)
  })

  const protoBox = $('protoSwitch')
  for (const id of Object.keys(HEADLINE)) {
    const b = el('button', { type: 'button', 'aria-pressed': 'false', 'data-proto': id, title: 'Show the recorded figure for ' + HEADLINE[id].label + '.' }, id === 'per_view' ? 'One view at a time' : 'Kept while travelling')
    b.addEventListener('click', () => handlers.onProtocol(id))
    protoBox.appendChild(b)
  }

  $('statusText').textContent = 'Graduated by the owner’s decision. The hardware record is invalid (see Details).'
  fillDetails($('detailsBody'))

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
    // st: { anchors, zone, speed }
    setSliders(st) {
      $('anchorSlider').value = String(st.anchors)
      $('anchorValue').textContent = st.anchors + (st.anchors === 1 ? ' stored answer' : ' stored answers')
      $('zoneSlider').value = String(st.zone)
      $('zoneValue').textContent = st.zone + (st.zone === 1 ? ' degree' : ' degrees')
      $('speedSlider').value = String(st.speed)
      $('speedValue').textContent = st.speed.toFixed(2) + ' degrees per frame'
    },
    setJump(mode) {
      $('keepBtn').setAttribute('aria-pressed', String(mode === 'keep'))
      $('clearBtn').setAttribute('aria-pressed', String(mode === 'clear'))
    },
    setPlay(on) {
      const b = $('playBtn')
      b.textContent = on ? 'Pause camera' : 'Play camera'
      b.setAttribute('aria-pressed', String(on))
    },
    setTheme(name) {
      $('themeBtn').textContent = name === 'dark' ? 'Light' : 'Dark'
    },
    setSize(i) {
      const kids = sizeBox.children
      for (let k = 0; k < kids.length; k++) kids[k].setAttribute('aria-pressed', String(k === i))
    },
    setProtocol(id) {
      const kids = protoBox.children
      for (let k = 0; k < kids.length; k++) kids[k].setAttribute('aria-pressed', String(kids[k].getAttribute('data-proto') === id))
    },
    // proto: a HEADLINE key. sizeIdx: 0, 1 or 2.
    setHeadline(proto, sizeIdx) {
      const h = HEADLINE[proto]
      $('headlineNum').textContent = h.pct[sizeIdx] + ' %'
      $('headlineText').textContent =
        'faster than drawing the whole mesh, with four stored answers and a 4-degree zone (' + h.label + ', ' + SIZES[sizeIdx] + ' triangles). Measured, not simulated.'
    },
    // s: { hitPct, hits, misses, fresh, drawn, total, holes, stored, max }
    update(s) {
      $('hudHits').textContent = String(s.hitPct)
      $('hudFill').style.width = s.hitPct + '%'
      const frame = $('hudFrame')
      frame.textContent = s.fresh ? 'This frame: a miss, the network ran.' : 'This frame: a hit, a stored answer was reused.'
      frame.classList.toggle('miss', s.fresh)
      $('hudHitN').textContent = String(s.hits)
      $('hudMissN').textContent = String(s.misses)
      $('hudStored').textContent = s.stored + ' of ' + s.max
      $('hudDrawn').textContent = String(s.drawn)
      $('hudTotal').textContent = String(s.total)
      $('hudHoles').textContent = String(s.holes)
    }
  }
}
