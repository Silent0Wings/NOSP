import { STEPS } from '../config/constants.js'
import { TIERS, STATUS, DEMO_NOTE, BOUNDS, GATE, HOW, REPORTED, CAVEATS } from '../config/dataset.js'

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

// The folded details: the demo's note, the status, the recorded numbers, the gate, how they were made, the
// reported arms and the limits.
function fillDetails(body) {
  body.appendChild(el('p', { class: 'details-lead' }, DEMO_NOTE))
  body.appendChild(el('p', { class: 'details-status' }, STATUS))

  body.appendChild(el('h4', null, 'Recorded numbers (faster, rounded)'))
  const wrap = el('div', { class: 'tbl-wrap' })
  const table = el('table', { class: 'tbl' })
  const head = el('tr')
  for (const h of ['Mesh size', 'Faster than binned lists', 'Faster than no tiling', 'Views the table serves', 'Table lists vs exact pairs']) {
    head.appendChild(el('th', { scope: 'col' }, h))
  }
  table.appendChild(el('thead')).appendChild(head)
  const rows = el('tbody')
  for (const t of TIERS) {
    const tr = el('tr')
    tr.appendChild(el('td', null, t.triangles + ' triangles'))
    tr.appendChild(el('td', null, t.vsBinned))
    tr.appendChild(el('td', null, t.vsPlain))
    tr.appendChild(el('td', null, t.served))
    tr.appendChild(el('td', null, t.listsMore + ' more'))
    rows.appendChild(tr)
  }
  table.appendChild(rows)
  wrap.appendChild(table)
  body.appendChild(wrap)
  body.appendChild(el('p', { class: 'details-note' }, 'Missed light-tile pairs: 0 at every size.'))
  body.appendChild(el('p', { class: 'details-note' }, BOUNDS))

  body.appendChild(el('h4', null, 'The gate, as declared'))
  body.appendChild(list(GATE))

  body.appendChild(el('h4', null, 'How the numbers were made'))
  body.appendChild(list(HOW))

  body.appendChild(el('h4', null, 'Reported, not the method'))
  body.appendChild(list(REPORTED))

  body.appendChild(el('h4', null, 'Limits'))
  body.appendChild(list(CAVEATS))
}

// Builds the tour, the tile map, the details and the controls. The handlers receive the user's choices.
export function createGuide(handlers, info) {
  const $ = (id) => document.getElementById(id)
  let step = 0
  let arm = 'plain'

  const dots = $('tourDots')
  STEPS.forEach((s, i) => {
    const b = el('button', { type: 'button', class: 'tour-dot', title: 'Go to step ' + (i + 1) + ': ' + s.title }, String(i + 1))
    b.addEventListener('click', () => handlers.onStep(i))
    dots.appendChild(b)
  })
  $('backBtn').addEventListener('click', () => handlers.onStep(Math.max(0, step - 1)))
  $('nextBtn').addEventListener('click', () => handlers.onStep(Math.min(STEPS.length - 1, step + 1)))
  $('armPlain').addEventListener('click', () => handlers.onArm('plain'))
  $('armBinned').addEventListener('click', () => handlers.onArm('binned'))
  $('armTable').addEventListener('click', () => handlers.onArm('table'))
  $('yawSlider').addEventListener('input', (e) => handlers.onYaw(Number(e.target.value)))
  $('pitchSlider').addEventListener('input', (e) => handlers.onPitch(Number(e.target.value)))
  $('playBtn').addEventListener('click', () => handlers.onPlay())
  $('themeBtn').addEventListener('click', () => handlers.onTheme())

  // The tile map: one button per tile, shaded by how many lights are on its list.
  const map = $('tileMap')
  map.style.setProperty('--grid', String(info.grid))
  const tiles = []
  for (let t = 0; t < info.grid * info.grid; t++) {
    const b = el('button', { type: 'button', class: 'tile', title: 'Tile ' + (t + 1) })
    const fill = el('span', { class: 'tile-fill' })
    b.appendChild(fill)
    b.addEventListener('click', () => handlers.onTile(t))
    map.appendChild(b)
    tiles.push({ button: b, fill })
  }

  fillDetails($('detailsBody'))
  $('headlineNum').textContent = '42 % to 44 %'
  $('headlineText').textContent =
    'faster than the binned lists at 100k to 500k triangles, and about 87 % faster than no tiling (recorded run; its lists are looser than exact ones, see Details).'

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
    setArm(a) {
      arm = a
      $('armPlain').setAttribute('aria-pressed', String(a === 'plain'))
      $('armBinned').setAttribute('aria-pressed', String(a === 'binned'))
      $('armTable').setAttribute('aria-pressed', String(a === 'table'))
      $('dockHint').textContent = 'Drag the scene to look around. Turn and tilt the view with the sliders, or press Play.'
    },
    setPose(yaw, pitch) {
      $('yawSlider').value = String(Math.round(yaw))
      $('pitchSlider').value = String(Math.round(pitch))
    },
    setPlay(on) {
      const b = $('playBtn')
      b.textContent = on ? 'Pause' : 'Play'
      b.setAttribute('aria-pressed', String(on))
    },
    setTheme(name) {
      $('themeBtn').textContent = name === 'dark' ? 'Light' : 'Dark'
    },
    // tileCounts: lights on each tile's list for the current arm. selected: tile index or -1.
    updateTiles(tileCounts, selected, n) {
      for (let t = 0; t < tiles.length; t++) {
        const c = tileCounts[t]
        tiles[t].fill.style.opacity = String(n > 0 ? c / n : 0)
        tiles[t].button.classList.toggle('sel', t === selected)
        tiles[t].button.title = 'Tile ' + (t + 1) + ': ' + c + ' lights on its list'
      }
    },
    // d: { checks, plainChecks, missed, served, outside, selected, selectedCount, listsMore }
    update(d) {
      const pct = d.plainChecks > 0 ? Math.round((d.checks / d.plainChecks) * 100) : 0
      $('hudPct').textContent = pct + ' %'
      $('hudFill').style.width = pct + '%'
      if (arm === 'plain') {
        $('hudNote').textContent =
          'Demo: no tiling makes ' + d.checks + ' checks, every tile against every light.'
      } else if (arm === 'binned') {
        $('hudNote').textContent =
          'Demo: the binned lists make ' + d.checks + ' list checks for this view. The build that makes them is not counted here.'
      } else if (d.outside) {
        $('hudNote').textContent =
          'Outside the table\'s range (past 30 degrees of turn or 12 of tilt): the binned lists are used for this view.'
        $('hudNote').classList.add('hud-outside')
      } else {
        $('hudNote').textContent =
          'Demo: the table reads ' + d.checks + ' list checks for this view, ' + d.listsMore + ' more pairs than the exact lists. The build it skips is not counted here. Missed pairs (demo check): ' + d.missed + ' (the recorded run: 0).'
      }
      if (arm !== 'table' || !d.outside) $('hudNote').classList.remove('hud-outside')
      if (d.selected >= 0) {
        $('tileNote').textContent =
          'Tile ' + (d.selected + 1) + ' has ' + d.selectedCount + ' lights on its list. Click it again to clear.'
      } else {
        $('tileNote').textContent = 'Click a tile to light the lights on its list.'
      }
    }
  }
}
