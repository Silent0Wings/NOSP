// Writes the recorded numbers into the page. Every percentage is (1 - ratio) x 100, rounded to a whole number; the
// ratios and the frame times come from js/results.js only.
import { SIZES, SHARES, PYRAMID_UNTIMED, ONSCREEN_CHECK, SRC_SUMMARY, SRC_README, SRC_DECISIONS } from './results.js'

// Plain percentage that a ratio stands for: 0.6021 gives 40.
const faster = (ratio) => Math.round((1 - ratio) * 100)

// "32 to 48" from a list of whole numbers (the smallest and the largest).
function span(values) {
  const lo = Math.min(...values)
  const hi = Math.max(...values)
  return lo === hi ? String(lo) : lo + ' to ' + hi
}

// Whole numbers with a thousands separator: 3420 gives "3,420".
function grouped(n) {
  return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ',')
}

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

// The three sizes as a list of [frustum, pyramid] rows, the frame times and the ratios of each size.
const bySize = (arm) => SIZES.map((s) => s.rows.find((r) => r.arm === arm))
const frustumRows = () => bySize('Per-object frustum culling')
const pyramidRows = () => bySize('Frustum + pyramid')

export function renderHeadlines(root) {
  const f = frustumRows()
  const p = pyramidRows()
  const costs = SIZES.map((s, i) => s.rows[2].us - s.rows[1].us)

  root.appendChild(
    card(
      f.map((r) => faster(r.ratio)).join(' %, ') + ' %',
      'faster than drawing everything, with per-object frustum culling, at 10, 40 and 160 objects',
      'The strongest baseline at every size. Mean over the nine camera paths; the 95 % range over the paths runs from ' +
        Math.min(...f.map((r) => faster(r.hi))) + ' to ' + Math.max(...f.map((r) => faster(r.lo))) + ' %.'
    )
  )
  root.appendChild(
    card(
      p.map((r) => faster(r.ratio)).join(' %, ') + ' %',
      'faster than drawing everything with frustum culling plus the depth pyramid',
      'Slower than frustum culling alone at every size.'
    )
  )
  root.appendChild(
    card(
      Math.min(...costs).toFixed(0) + ' to ' + Math.max(...costs).toFixed(0) + ' µs',
      'more per frame than frustum culling alone: what the pyramid costs',
      'It removed only a few objects: about ' + faster(PYRAMID_UNTIMED.walkPath.pyramid / PYRAMID_UNTIMED.walkPath.frustum) + ' to ' +
        faster(PYRAMID_UNTIMED.slowPath.pyramid / PYRAMID_UNTIMED.slowPath.frustum) + ' % fewer than the frustum test, and never a visible one.'
    )
  )
}

export function renderDetails(root) {
  root.appendChild(el('h4', {}, 'How the numbers were made'))
  const maxErr = Math.max(...SIZES.map((s) => s.control.error))
  root.appendChild(el('p', { class: 'details-lead' },
    'Frame time is all the work of one frame, every cost inside it, timed on a graphics card (RTX 3080). Each size was timed on nine camera paths. ' +
      'The table shows the mean over the nine paths and, in brackets, the 95 % range of the ratio. ' +
      'The pyramid arm was timed twice, as a control: the two stayed within ' + (maxErr * 100).toFixed(2) + ' % of each other, inside the limit of 0.25 %. ' +
      'The usability check passed at all three sizes (3 of 3). It is a measurement: it decides no winner.'))

  for (const s of SIZES) {
    root.appendChild(el('h4', {}, s.size + ' objects (' + s.triangles + ' triangles)'))
    root.appendChild(el('p', { class: 'details-note' },
      'Summary lines ' + s.rows[0].line + ' to ' + s.rows[2].line + '. Objects removed by frustum culling: ' + s.removedByFrustum + ' %.'))
    root.appendChild(table(
      ['Arm', 'Frame time (µs)', 'Faster than draw everything', 'Objects drawn'],
      s.rows.map((r) => {
        const pct = r.ratio === 1 ? '-' : faster(r.ratio) + ' (' + faster(r.hi) + ' to ' + faster(r.lo) + ')'
        const drawn = r.arm === 'Frustum + pyramid' ? r.drawn.toFixed(2) + ' *' : r.drawn.toFixed(2)
        return [r.arm, grouped(r.us), pct, drawn]
      })
    ))
  }
  root.appendChild(el('p', { class: 'details-note' },
    '* The pyramid arm decides on the graphics card and reads nothing back in the timed frame, so its column shows the frustum count, not what the card drew. The untimed check below has the drawn counts.'))

  root.appendChild(el('h4', {}, 'What a camera path set is'))
  root.appendChild(el('p', { class: 'details-lead' },
    'Nine camera paths per size, 600 frames each, in four sets. The walk-through mix moves slowly, turns about one degree a frame in some blocks, and has three jump blocks (a jump every 16 frames). ' +
      'The slow set has no jumps and turns more gently; the fast set jumps every 16 frames; the in-place set stays in one place. ' +
      'Each path keeps the camera looking into the scene. The table gives the mean share of objects in view on each set.'))
  root.appendChild(table(
    ['Size', 'Walk-through mix', 'Slow', 'Fast', 'In place'],
    SHARES.map((r) => [
      r.size + ' objects',
      r.mix.toFixed(1) + ' %',
      r.slow.toFixed(1) + ' %',
      r.fast.toFixed(1) + ' %',
      r.inplace.toFixed(1) + ' % (' + r.empty[3].toFixed(1) + ' % of frames with none in view)'
    ])
  ))
  root.appendChild(el('p', { class: 'details-note' },
    'The limits set for the scene: a mean share of 25 to 70 % and at most 5 % empty frames. Two cells miss the 25 %: 10 objects in place and 160 objects slow. They are reported, not changed. The timings above are over all nine paths, not per set.'))

  root.appendChild(el('h4', {}, 'The depth pyramid, checked'))
  root.appendChild(el('p', { class: 'details-lead' },
    'In an untimed check of the run (300 frames per path, 10 objects), the pyramid drew about ' +
      faster(PYRAMID_UNTIMED.walkPath.pyramid / PYRAMID_UNTIMED.walkPath.frustum) + ' % fewer objects than the frustum test kept on the walk-through path, and about ' +
      faster(PYRAMID_UNTIMED.slowPath.pyramid / PYRAMID_UNTIMED.slowPath.frustum) + ' % fewer on the slow path. Visible objects dropped: ' + PYRAMID_UNTIMED.visibleDropped + '. ' +
      'In a second check in a copy (128 frames, 10 objects, three paths) the pyramid removed no object beyond the frustum test. ' +
      'Its cost is what the timings show: ' + span(SIZES.map((s) => Math.round(s.rows[2].us - s.rows[1].us))) + ' µs more per frame than frustum culling alone.'))
  root.appendChild(el('p', { class: 'details-note' },
    'Frustum culling drew the right objects in the same copy check: no wrong mesh, and its picture matched draw-everything exactly (' +
      ONSCREEN_CHECK.differingPixels + ' pixels different). That check used 10 objects only.'))

  root.appendChild(el('h4', {}, 'Limits'))
  const list = el('ul', { class: 'plain-list' })
  for (const text of [
    'The 3D scene is an illustration: boxes on a grid, a simple walk and a simple test. The counters follow the illustration; they are not timings.',
    'No timing is taken on this page. Every frame time shown is from the recorded run.',
    'The baselines are the three of the test: draw everything, per-object frustum culling, and frustum culling plus a depth pyramid. Nothing here is a winner.',
    'The pyramid uses the depth of the previous frame, not a reprojected one, so under camera motion it is not conservative. The untimed reference reports what it dropped.',
    'The table gives the nine paths pooled. The record has no table per path set, so a winner\'s result on one set cannot be read from it.',
    'Two cells miss the share limits (see the camera path table). Results were not tuned to fit.'
  ]) {
    list.appendChild(el('li', {}, text))
  }
  root.appendChild(list)

  root.appendChild(el('h4', {}, 'Sources'))
  const dl = el('dl', { class: 'sources' })
  dl.appendChild(el('dt', {}, 'Run summary (lines are cited in the tables)'))
  dl.appendChild(el('dd', {}, SRC_SUMMARY))
  dl.appendChild(el('dt', {}, 'Method and camera path sets'))
  dl.appendChild(el('dd', {}, SRC_README))
  dl.appendChild(el('dt', {}, 'Owner decisions: the run, the pyramid, the checks'))
  dl.appendChild(el('dd', {}, SRC_DECISIONS))
  root.appendChild(dl)
}
