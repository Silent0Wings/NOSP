import { RUN } from '../config/dataset.js'
import { ARMS } from '../config/constants.js'
import { MESH_NAME, TABLE_SEED, LOOKUP_NS } from '../world/views.js'
import { el, faster, micros, int, pct } from './format.js'

const BAR_ARMS = ['table', 'full', 'live16', 'live']
const STATE_NAMES = ['drawn', 'skipped', 'only table draws', 'only live draws']

// Bar length on a log scale from 1 µs to 10 000 µs (the arms differ by a factor of several hundred).
function barWidth(ns) {
  const w = (Math.log10(ns / 1000) / 4) * 100
  return Math.max(3, Math.min(100, w)) + '%'
}

// Right-hand overlay: what the chosen arm draws on the chosen recorded view, and the measured frame cost of that view.
export function createReadout(container, handlers = {}) {
  const root = el('aside', 'b3d-readout b3d-readout-wide')
  const title = el('div', 'b3d-readout-title', '')
  root.appendChild(title)
  const sub = el('p', 'b3d-readout-sub', '')
  root.appendChild(sub)

  const dl = el('dl', 'b3d-kv')
  const rows = {}
  for (const key of ['a', 'b', 'c', 'd']) {
    const dt = el('dt', '', '')
    const dd = el('dd', '', '')
    dl.appendChild(dt)
    dl.appendChild(dd)
    rows[key] = { dt, dd }
  }
  root.appendChild(dl)

  root.appendChild(el('div', 'b3d-readout-title b3d-readout-gap', 'Measured frame cost, this view'))
  const bars = {}
  const barList = el('ul', 'b3d-bars')
  for (const key of BAR_ARMS) {
    const arm = ARMS.find((a) => a.key === key)
    const li = el('li', 'b3d-bar-row')
    li.appendChild(el('span', 'b3d-bar-name', arm.short))
    const track = el('span', 'b3d-track')
    const fill = el('span', 'b3d-fill b3d-fill-' + key)
    track.appendChild(fill)
    li.appendChild(track)
    const value = el('span', 'b3d-bar-value', '')
    li.appendChild(value)
    barList.appendChild(li)
    bars[key] = { li, fill, value }
  }
  root.appendChild(barList)
  const versus = el('p', 'b3d-versus', '')
  root.appendChild(versus)
  root.appendChild(
    el(
      'p',
      'b3d-caveat',
      'Bars use a log scale. Times were measured in the run on the ' +
        RUN.gpu +
        ' (mesh ' +
        MESH_NAME +
        ', table seed ' +
        TABLE_SEED +
        '); this page does no timing.'
    )
  )

  // Inspector for a group clicked in the scene (hidden until one is picked).
  const inspector = el('div', 'b3d-inspect')
  inspector.hidden = true
  const inspectHead = el('div', 'b3d-inspect-head')
  const inspectTitle = el('span', 'b3d-inspect-title', '')
  inspectHead.appendChild(inspectTitle)
  const clearBtn = el('button', 'b3d-btn b3d-inspect-clear', 'Clear')
  clearBtn.type = 'button'
  clearBtn.addEventListener('click', () => handlers.onClear && handlers.onClear())
  inspectHead.appendChild(clearBtn)
  inspector.appendChild(inspectHead)
  const inspectDl = el('dl', 'b3d-kv')
  const inspectRows = {}
  for (const [key, label] of [
    ['tris', 'Triangles'],
    ['table', 'Table'],
    ['live', 'Live, per group'],
    ['live16', 'Live, per 16 groups'],
    ['removable', 'May be removed']
  ]) {
    inspectDl.appendChild(el('dt', '', label))
    const dd = el('dd', '', '-')
    inspectDl.appendChild(dd)
    inspectRows[key] = dd
  }
  inspector.appendChild(inspectDl)
  root.appendChild(inspector)

  root.appendChild(el('p', 'b3d-verdict-line', 'Recorded run: ' + RUN.verdict + ' ' + RUN.passed + '/' + RUN.total + ' tiers'))
  container.appendChild(root)

  function setRow(key, label, value) {
    rows[key].dt.textContent = label
    rows[key].dd.textContent = value
  }

  // data: { index, total, view, arm, count, groupCount, triCount, picked }
  function update(data) {
    const v = data.view
    const arm = ARMS.find((a) => a.key === data.arm)
    title.textContent = arm.label
    sub.textContent =
      'Recorded view ' +
      (data.index + 1) +
      ' of ' +
      data.total +
      ' · direction ' +
      v.dir +
      ' · camera ' +
      v.radius.toFixed(1) +
      ' units away'

    if (data.arm === 'diff') {
      const g = data.count.groups
      setRow('a', 'Both draw', int(g[0]) + ' groups')
      setRow('b', 'Only the table draws', int(g[2]) + ' groups')
      setRow('c', 'Only live draws', int(g[3]) + ' groups')
      setRow('d', 'Both skip', int(g[1]) + ' groups')
    } else {
      const rec = v[data.arm]
      setRow('a', 'Groups drawn', int(rec.groups) + ' of ' + int(data.groupCount) + ' (' + pct(rec.groups / data.groupCount) + ')')
      setRow('b', 'Triangles sent', int(rec.tris) + ' of ' + int(data.triCount))
      setRow('c', 'Box queries this frame', int(rec.queries))
      setRow(
        'd',
        data.arm === 'table' ? 'Merged draw ranges (1 call)' : 'Table lookup',
        data.arm === 'table' ? int(rec.ranges) + ' · lookup ' + LOOKUP_NS.toFixed(0) + ' ns' : 'none'
      )
    }

    for (const key of BAR_ARMS) {
      bars[key].fill.style.width = barWidth(v[key].ns)
      bars[key].value.textContent = micros(v[key].ns)
      bars[key].li.classList.toggle('b3d-bar-on', key === data.arm || (data.arm === 'diff' && (key === 'table' || key === 'live')))
      bars[key].li.title = 'GPU ' + micros(v[key].gpu) + ', CPU ' + micros(v[key].cpu) + '; the frame cost is the larger one'
    }
    versus.textContent =
      'Table here: ' +
      faster(v.table.ns / v.live16.ns) +
      ' than live ×16, ' +
      faster(v.table.ns / v.full.ns) +
      ' than the whole mesh.'

    if (data.picked) {
      const p = data.picked
      inspector.hidden = false
      inspectTitle.textContent = 'Group ' + p.group + ' (' + STATE_NAMES[p.layer] + ')'
      inspectRows.tris.textContent = String(p.tris)
      inspectRows.table.textContent = p.table ? 'draws it' : 'skips it'
      inspectRows.live.textContent = p.live ? 'box passed, drawn' : 'box hidden, skipped'
      inspectRows.live16.textContent = p.live16 ? 'box passed, drawn' : 'box hidden, skipped'
      inspectRows.removable.textContent = p.removable ? 'yes (closed surface)' : 'no (open surface)'
    } else {
      inspector.hidden = true
    }
  }

  function dispose() {
    root.remove()
  }

  return { update, dispose }
}

export function createStatusBar(container) {
  const root = el('div', 'b3d-status')
  const engineNode = el('span', 'b3d-status-item', 'engine -')
  const fpsNode = el('span', 'b3d-status-item', '- fps')
  const hint = el(
    'span',
    'b3d-status-hint',
    'drag to orbit · scroll to zoom · click the mesh to inspect a group · click a dot to pick a direction'
  )
  root.appendChild(engineNode)
  root.appendChild(fpsNode)
  root.appendChild(hint)
  container.appendChild(root)

  let frames = 0
  let last = performance.now()

  function tick() {
    frames += 1
    const now = performance.now()
    if (now - last >= 1000) {
      fpsNode.textContent = Math.round((frames * 1000) / (now - last)) + ' fps (display only)'
      frames = 0
      last = now
    }
  }

  return {
    setEngine(text) {
      engineNode.textContent = 'engine ' + text
    },
    tick,
    dispose() {
      root.remove()
    }
  }
}
