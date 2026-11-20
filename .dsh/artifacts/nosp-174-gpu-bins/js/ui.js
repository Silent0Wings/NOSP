// Writes the recorded numbers into the page. Every percentage is computed from a recorded ratio (or a ratio of two
// recorded medians) by one rule here: below 1 is "faster", above 1 is "slower". Values come from js/results.js only.
import {
  FRAME,
  GATE,
  WORTH,
  VS_FRUSTUM_WALK,
  PASS_WORK,
  RANGES,
  BOUND_173,
  SLOW_S10,
  HIDDEN_PIXELS_S10,
  SRC_174,
  SRC_173,
  SRC_GRAD,
  SRC_OWNER,
  SRC_185
} from './results.js'

const SIZES = [10, 40, 160]

// Whole percent of a ratio: 0.8995 -> 10 (faster), 1.1176 -> 12 (slower). Plain words, no ratios shown.
const faster = (ratio) => Math.round((1 - ratio) * 100)
function compare(ratio) {
  if (ratio === null || ratio === undefined) return '-'
  if (ratio < 1) return faster(ratio) + ' % faster'
  if (ratio > 1) return Math.round((ratio - 1) * 100) + ' % slower'
  return 'level'
}

// "10 % to 24 %" from a list of whole numbers (the smallest and the largest).
function span(values) {
  const lo = Math.min(...values)
  const hi = Math.max(...values)
  return lo === hi ? String(lo) : lo + ' % to ' + hi
}

const us = (x) => Math.round(x).toLocaleString('en-US')

function el(tag, attrs, text) {
  const node = document.createElement(tag)
  for (const k of Object.keys(attrs || {})) node.setAttribute(k, attrs[k])
  if (text !== undefined) node.textContent = text
  return node
}

function card(big, lead, extra) {
  const box = el('div', { class: 'headline-card' })
  box.appendChild(el('div', { class: 'headline-num' }, big))
  box.appendChild(el('div', { class: 'headline-text' }, lead))
  if (extra) box.appendChild(el('div', { class: 'headline-extra' }, extra))
  return box
}

function table(headers, rows) {
  const wrap = el('div', { class: 'tbl-wrap' })
  const t = el('table', { class: 'tbl' })
  const thead = el('thead')
  const hr = el('tr')
  for (const h of headers) hr.appendChild(el('th', { scope: 'col' }, h))
  thead.appendChild(hr)
  t.appendChild(thead)
  const tbody = el('tbody')
  for (const row of rows) {
    const tr = el('tr')
    for (const cell of row) tr.appendChild(el('td', {}, cell))
    tbody.appendChild(tr)
  }
  t.appendChild(tbody)
  wrap.appendChild(t)
  return wrap
}

export function renderHeadlines(root) {
  const freeFrustum = SIZES.map((s) => faster(GATE[s].medFrustum))
  const carefulFrustum = SIZES.map((s) => faster(GATE[s].upFrustum))
  const vsTable = SIZES.map((s) => WORTH[s].vsTable)
  root.appendChild(
    card(
      span(freeFrustum),
      'faster than per-object frustum culling, at 10, 40 and 160 objects',
      'Careful end of the range: ' + span(carefulFrustum)
    )
  )
  root.appendChild(
    card(
      compare(vsTable[0]) + ' to ' + compare(vsTable[2]),
      'than the stored table alone: slower at 10 objects, about level at 40 (' +
        compare(vsTable[1]) + ', not certain), faster at 160 objects'
    )
  )
}

// The meter: four recorded frame times at the chosen size (five with the processor version when it is chosen).
// The bars share one scale per size; the dashed line is the upper limit (a bound, not a method).
export function buildMeter(root) {
  const rows = {}
  const defs = [
    ['frustum', 'Frustum culling'],
    ['table', 'Table alone'],
    ['gpu', 'Bins in one GPU pass'],
    ['processor', 'Bins on the processor (failed in the scene)']
  ]
  for (const [key, label] of defs) {
    const row = el('div', { class: 'meter-row', 'data-row': key })
    const name = el('div', { class: 'meter-name' }, label)
    const val = el('div', { class: 'meter-val' }, '-')
    const track = el('div', { class: 'meter-track', role: 'img', 'aria-label': label })
    const fill = el('div', { class: 'meter-fill' })
    const marker = el('div', { class: 'meter-marker', title: 'Upper limit (a bound, not a method)' })
    track.appendChild(fill)
    track.appendChild(marker)
    row.appendChild(name)
    row.appendChild(val)
    row.appendChild(track)
    root.appendChild(row)
    rows[key] = { row, name, val, fill, marker }
  }
  return rows
}

// Shows the meter for one size and the selected method. Returns the sentence about the selected method.
export function updateMeter(rows, size, method) {
  const f = FRAME[size]
  const scale = Math.max(f.frustum, f.table, f.gpu, f.processor, f.upper, f.drawAll)
  const shown = { frustum: true, table: true, gpu: true, processor: method === 'processor' }
  const value = { frustum: f.frustum, table: f.table, gpu: f.gpu, processor: f.processor }
  for (const key of Object.keys(rows)) {
    const r = rows[key]
    r.row.hidden = !shown[key]
    r.row.classList.toggle('on', key === method)
    r.row.classList.toggle('proc', key === 'processor')
    r.name.classList.toggle('on', key === method)
    r.val.textContent = us(value[key]) + ' µs'
    r.fill.style.width = ((value[key] / scale) * 100).toFixed(2) + '%'
    r.marker.style.left = ((f.upper / scale) * 100).toFixed(2) + '%'
  }
  return methodSentence(size, method)
}

// One plain sentence about the selected method at this size, from the recorded ratios.
export function methodSentence(size, method) {
  const f = FRAME[size]
  const g = GATE[size]
  const w = WORTH[size]
  if (method === 'table') {
    return {
      text:
        'Table alone: ' + us(f.table) + ' µs. ' + compare(VS_FRUSTUM_WALK.table[size].r) +
        ' than frustum culling. No bin test on the processor or the graphics card.',
      bad: false
    }
  }
  if (method === 'processor') {
    return {
      text:
        'Bins on the processor: ' + us(f.processor) + ' µs. ' + compare(VS_FRUSTUM_WALK.processor[size].r) +
        ' than frustum culling. This was the failed arm in the scene test.',
      bad: true
    }
  }
  const unsure = w.vsTableUp > 1 ? ' (not certain: its careful end is ' + compare(w.vsTableUp) + ' than the table alone)' : ''
  return {
    text:
      'Bins in one GPU pass: ' + us(f.gpu) + ' µs. ' + compare(g.medFrustum) + ' than frustum culling, and ' +
      compare(w.vsTable) + ' than the table alone' + unsure + '.',
    bad: w.vsTable > 1
  }
}

export function renderDetails(root) {
  root.appendChild(el('h4', {}, 'How the frame is measured'))
  root.appendChild(el('p', { class: 'details-lead' },
    'Frame time is all the work of one frame, every cost inside it: the per-frame upload, the compute pass, the barrier, ' +
    'the draws and the host decision. Each size is measured on the walk-through mix (four paths). The gate: at 10, 40 ' +
    'and 160 objects the GPU-bins arm must be below frustum culling and below drawing everything, median and 95 % ' +
    'careful end, worst of three seeds. Result: PASS 3 of 3 (idea 174, full run, 2026-11-20). The owner graduated it as a ' +
    'conditional win (item 204): it pays only in large scenes.'))

  root.appendChild(el('h4', {}, 'The gate: GPU bins against frustum culling and drawing everything'))
  root.appendChild(table(
    ['Size', 'vs frustum culling', 'careful end', 'vs draw everything', 'careful end'],
    SIZES.map((s) => [
      s + ' objects',
      compare(GATE[s].medFrustum),
      compare(GATE[s].upFrustum),
      compare(GATE[s].medDraw),
      compare(GATE[s].upDraw)
    ])
  ))
  root.appendChild(el('p', { class: 'details-note' }, 'Source: ' + SRC_174 + ', lines 13 to 15.'))

  root.appendChild(el('h4', {}, 'Is the bin test in one GPU pass worth it?'))
  root.appendChild(table(
    ['Size', 'vs table alone', 'careful end', 'vs bins on the processor', 'vs upper limit'],
    SIZES.map((s) => [
      s + ' objects',
      compare(WORTH[s].vsTable),
      compare(WORTH[s].vsTableUp),
      compare(WORTH[s].vsProcessor),
      compare(WORTH[s].vsUpper)
    ])
  ))
  root.appendChild(el('p', { class: 'details-note' }, 'Source: ' + SRC_174 + ', lines 23 to 25. The upper limit is idea 174\'s own bound (t147_oracle): it knows the camera path in advance, so it is a limit, not a method.'))

  root.appendChild(el('h4', {}, 'Frame time per size (walk-through mix, microseconds, median)'))
  root.appendChild(table(
    ['Size', 'Draw everything', 'Frustum culling', 'Table alone', 'GPU bins', 'Upper limit', 'Processor bins'],
    SIZES.map((s) => [
      String(s),
      us(FRAME[s].drawAll),
      us(FRAME[s].frustum),
      us(FRAME[s].table),
      us(FRAME[s].gpu),
      us(FRAME[s].upper),
      us(FRAME[s].processor)
    ])
  ))
  root.appendChild(el('p', { class: 'details-note' },
    'Source: ' + SRC_174 + ', summary lines 47 to 67 (the walk-through rows). ' +
    'The bars use these medians; the percentages are medians of the per-run ratios, so they can differ from the bars by about a point.'))

  root.appendChild(el('h4', {}, 'Work per frame: what the GPU pass does'))
  root.appendChild(table(
    ['Size', 'Entries the pass writes', 'Draw commands with a count', 'Processor index ranges (idea 173)', 'Table ranges (idea 173)'],
    SIZES.map((s) => [
      String(s),
      PASS_WORK[s].touched.toLocaleString('en-US'),
      PASS_WORK[s].drawn.toLocaleString('en-US'),
      RANGES[s].processor.toLocaleString('en-US', { maximumFractionDigits: 0 }),
      RANGES[s].table.toLocaleString('en-US', { maximumFractionDigits: 0 })
    ])
  ))
  root.appendChild(el('p', { class: 'details-note' },
    'Sources: ' + SRC_174 + ', lines 53, 60 and 67 (pass work); ' + SRC_173 + ', lines 26 to 27, 32 to 33 and 38 to 39 (ranges). ' +
    'The pass writes one command for every bin entry of every kept object, zero counts included, and does not merge them. ' +
    'The processor version merges neighbouring bins into ranges. That fixed cost pays only when the scene is large.'))

  root.appendChild(el('h4', {}, 'The first try: bins on the processor'))
  root.appendChild(el('p', { class: 'details-lead' },
    'In idea 174\'s run the processor version is ' + compare(VS_FRUSTUM_WALK.processor[10].r) + ' at 10 objects, ' +
    compare(VS_FRUSTUM_WALK.processor[40].r) + ' at 40 and ' + compare(VS_FRUSTUM_WALK.processor[160].r) +
    ' at 160 (walk-through rows, summary lines 51, 58 and 65). ' + SRC_185))

  root.appendChild(el('h4', {}, 'Bound from idea 173 (a measurement)'))
  root.appendChild(el('p', { class: 'details-lead' },
    'With the bin test taken out of the clock, the upper limit was about ' +
    compare(BOUND_173[10].vsTable) + ' than the table alone and about ' + compare(BOUND_173[10].vsFrustum) +
    ' than frustum culling, at all three sizes (' + SRC_173 + ', lines 15 to 17). The one-pass version stays behind it.'))

  root.appendChild(el('h4', {}, 'Limits'))
  const list = el('ul', { class: 'plain-list' })
  for (const text of [
    'The 3D scene is an illustration: one faceted ball of 320 triangles per object, not the real meshes. The counts follow the picture; they are not timings.',
    'No timing is taken on this page. Every frame time shown is from the recorded full run (renderer RTX 3080). Other machines will give other times.',
    'The meter shows the walk-through mix only. On the slow path set at 10 objects the table alone is faster than the GPU bins: ' +
      us(SLOW_S10.table) + ' µs against ' + us(SLOW_S10.gpu) + ' µs (' + SRC_174 + ', summary lines 76 and 79).',
    'The bin test in one GPU pass gains at most about 10 % over the table alone (the upper limit); it loses at 10 objects, where the fixed cost of the pass is larger than what the bins save.',
    'Wrongly hidden groups and pixels are reported only; they decide nothing. At 10 objects ' + HIDDEN_PIXELS_S10.pixels + ' % of the visible pixels are hidden by the table arm (line ' + HIDDEN_PIXELS_S10.line + ').',
    'The condition of the win is the first line of this page: it pays only in large scenes.'
  ]) {
    list.appendChild(el('li', {}, text))
  }
  root.appendChild(list)

  root.appendChild(el('h4', {}, 'Sources'))
  const dl = el('dl', { class: 'sources' })
  dl.appendChild(el('dt', {}, 'Idea 174: record and gate'))
  dl.appendChild(el('dd', {}, SRC_174))
  dl.appendChild(el('dt', {}, 'Idea 174: graduation'))
  dl.appendChild(el('dd', {}, SRC_GRAD))
  dl.appendChild(el('dt', {}, 'Idea 173: the measured upper limit'))
  dl.appendChild(el('dd', {}, SRC_173))
  dl.appendChild(el('dt', {}, 'Owner decisions'))
  dl.appendChild(el('dd', {}, SRC_OWNER))
  root.appendChild(dl)
}
