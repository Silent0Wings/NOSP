import { BUCKETS, MESHES, DERIVED } from './config/dataset.js'

const ROWS = MESHES.map((m) => ({ ...m }))

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

function fmt(v) {
  return v.toFixed(3)
}

// Left panel: the recorded view panel, sorted by counted ratio. Bars right of the gate line
// mean the per-view pick was cheaper than the default SAH on that mesh.
export function createViewPanel(container, { onSelect, onToggleDepth }) {
  const state = { selected: null, depth: 1 }
  const root = el('div', 'b3d-panel')

  const header = el('div', 'b3d-panel-head')
  header.appendChild(el('h2', 'b3d-title', 'Idea 75 · per-view root split'))
  header.appendChild(
    el('p', 'b3d-sub', 'Counted cost of the picked root split ÷ default SAH, on held-out views. Every mesh below 1.000 passed its gate.')
  )
  root.appendChild(header)

  const controls = el('div', 'b3d-controls')
  const depthBtn = el('button', 'b3d-btn', 'Depth 1')
  depthBtn.type = 'button'
  depthBtn.addEventListener('click', () => {
    state.depth = state.depth === 1 ? 2 : 1
    depthBtn.textContent = 'Depth ' + state.depth
    onToggleDepth(state.depth)
  })
  controls.appendChild(depthBtn)

  const bestBtn = el('button', 'b3d-btn b3d-btn-ghost', 'Pick best mesh')
  bestBtn.type = 'button'
  bestBtn.addEventListener('click', () => {
    const best = ROWS.filter((r) => !r.timed).sort((a, b) => a.counted - b.counted)[0]
    select(best.key)
  })
  controls.appendChild(bestBtn)
  root.appendChild(controls)

  const list = el('ul', 'b3d-rows')
  const rowNodes = new Map()

  for (const row of ROWS) {
    const li = el('li', 'b3d-row')
    li.tabIndex = 0
    li.dataset.key = row.key
    const name = el('span', 'b3d-row-name', row.label)
    const track = el('span', 'b3d-track')
    const fill = el('span', 'b3d-fill')
    const gate = el('span', 'b3d-gate')
    gate.style.left = '0%'
    fill.style.width = Math.max(4, Math.min(100, ((1 - row.counted) / 0.35) * 100)) + '%'
    track.appendChild(fill)
    track.appendChild(gate)
    const value = el('span', 'b3d-row-value', fmt(row.counted))
    li.appendChild(name)
    li.appendChild(track)
    li.appendChild(value)
    if (row.timed) li.classList.add('b3d-row-timed')

    li.addEventListener('click', () => select(row.key))
    li.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault()
        select(row.key)
      }
    })
    list.appendChild(li)
    rowNodes.set(row.key, { li, fill, value })
  }
  root.appendChild(list)

  const footer = el('div', 'b3d-footer')
  footer.appendChild(el('span', 'b3d-stat', 'counted median ' + fmt(DERIVED.countedMedian)))
  footer.appendChild(el('span', 'b3d-stat', 'best ' + fmt(DERIVED.worst) + ' (crytek_sponza)'))
  footer.appendChild(el('span', 'b3d-note', 'Timed rows come from idea 81; counted rows from idea 75.'))
  root.appendChild(footer)

  const section = el('div', 'b3d-section')
  section.appendChild(el('h3', 'b3d-h3', 'View buckets'))
  const buckets = el('div', 'b3d-buckets')
  for (const b of BUCKETS) {
    const pill = el('span', 'b3d-pill', b.label)
    pill.dataset.bucket = String(b.id)
    buckets.appendChild(pill)
  }
  section.appendChild(buckets)
  root.appendChild(section)

  container.appendChild(root)

  function select(key) {
    state.selected = key
    for (const [k, ref] of rowNodes) ref.li.classList.toggle('b3d-row-selected', k === key)
    const row = ROWS.find((r) => r.key === key)
    onSelect(row, state.depth)
  }

  function highlightBucket(id) {
    for (const pill of buckets.children) pill.classList.toggle('b3d-pill-active', pill.dataset.bucket === String(id))
  }

  function getDepth() {
    return state.depth
  }

  function dispose() {
    root.remove()
  }

  return { select, highlightBucket, getDepth, dispose }
}
