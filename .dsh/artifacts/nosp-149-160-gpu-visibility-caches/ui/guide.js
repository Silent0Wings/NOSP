import { STEPS, VARIANTS, SIZES } from '../config/constants.js'
import { HEADLINE, LIMIT, DEMO_NOTE, VARIANT_ROWS, SPEED_ROWS, HOW, EXTRA, CAVEATS } from '../config/dataset.js'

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

// The folded details: the demo's note, the recorded numbers, the speed limit, how they were made and the limits.
function fillDetails(body) {
  body.appendChild(el('p', { class: 'details-lead' }, DEMO_NOTE))

  body.appendChild(el('h4', null, 'Recorded numbers, faster than the whole mesh'))
  body.appendChild(table(['Variant', '100k', '250k', '500k'], VARIANT_ROWS))

  body.appendChild(el('h4', null, 'The camera-speed limit (table against the whole mesh, 100k / 250k / 500k)'))
  body.appendChild(table(['Camera speed', '100k', '250k', '500k'], SPEED_ROWS))
  body.appendChild(
    el(
      'p',
      { class: 'details-note' },
      'The table pays only below about 0.3 degrees per frame on the small mesh, 0.7 on the medium one and 1.8 on the large one. ' +
        'At 60 frames per second that is turns of about 17, 41 and 106 degrees per second. One network run costs about 27 microseconds.'
    )
  )

  body.appendChild(el('h4', null, 'More numbers'))
  body.appendChild(list(EXTRA))

  body.appendChild(el('h4', null, 'How the numbers were made'))
  body.appendChild(list(HOW))

  body.appendChild(el('h4', null, 'Limits'))
  body.appendChild(list(CAVEATS))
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

  const sel = $('variantSel')
  for (const v of VARIANTS) sel.appendChild(el('option', { value: v.id }, v.label))
  sel.addEventListener('change', () => handlers.onVariant(sel.value))

  $('speedSlider').addEventListener('input', (e) => handlers.onSpeed(Number(e.target.value)))
  $('teleportBtn').addEventListener('click', () => handlers.onTeleport())
  $('playBtn').addEventListener('click', () => handlers.onPlay())
  $('themeBtn').addEventListener('click', () => handlers.onTheme())

  const sizeBox = $('sizeSwitch')
  SIZES.forEach((s, i) => {
    const b = el('button', { type: 'button', 'aria-pressed': 'false', title: 'Show the recorded numbers for ' + s + ' triangles.' }, s)
    b.addEventListener('click', () => handlers.onSize(i))
    sizeBox.appendChild(b)
  })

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
    setVariant(id) {
      sel.value = id
    },
    setSize(i) {
      const kids = sizeBox.children
      for (let k = 0; k < kids.length; k++) kids[k].setAttribute('aria-pressed', String(k === i))
      const lim = LIMIT[i]
      $('limitText').textContent =
        'The table pays only below about ' + lim.degFrame + ' degrees per frame on the ' + SIZES[i] + ' mesh (about ' +
        lim.degSecond + ' degrees per second at 60 frames per second).'
    },
    // variant: a VARIANTS id. sizeIdx: 0, 1 or 2.
    setHeadline(variant, sizeIdx) {
      const key = variant === 'table' || variant === 'onion' || variant === 'tuned' ? variant : 'every'
      const h = HEADLINE[key]
      const num = $('headlineNum')
      if (h.slower) {
        num.textContent = 'Slower'
        num.classList.add('bad')
        $('headlineText').textContent =
          'than drawing the whole mesh, at every size. This variant is shown to teach the cost, not to win.'
      } else {
        num.textContent = h.pct[sizeIdx] + ' %'
        num.classList.remove('bad')
        const name = VARIANTS.find((v) => v.id === variant).label.toLowerCase()
        $('headlineText').textContent = 'faster than drawing the whole mesh (' + name + ', ' + SIZES[sizeIdx] + ' triangles).'
      }
    },
    setSpeed(v) {
      $('speedSlider').value = String(Math.round(v / 0.025))
      $('speedValue').textContent = v.toFixed(3) + ' degrees per frame'
    },
    setPlay(on) {
      const b = $('playBtn')
      b.textContent = on ? 'Pause camera' : 'Move camera'
      b.setAttribute('aria-pressed', String(on))
    },
    setTheme(name) {
      $('themeBtn').textContent = name === 'dark' ? 'Light' : 'Dark'
    },
    // s: { runPct, fresh, drawn, total, holes, stored, variant }
    update(s) {
      $('hudRuns').textContent = String(s.runPct)
      $('hudFill').style.width = s.runPct + '%'
      const frame = $('hudFrame')
      frame.textContent = s.fresh ? 'This frame: the network ran (a miss).' : 'This frame: a stored answer was reused.'
      frame.classList.toggle('miss', s.fresh)
      $('hudDrawn').textContent = String(s.drawn)
      $('hudTotal').textContent = String(s.total)
      $('hudHoles').textContent = String(s.holes)
      $('hudStored').textContent = s.stored
      $('hudStoredLabel').textContent = s.storedLabel
    }
  }
}
