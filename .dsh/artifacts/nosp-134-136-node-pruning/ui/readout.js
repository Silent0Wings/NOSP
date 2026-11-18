import { IDEAS } from '../config/dataset.js'
import { MESH } from '../world/data_groups.js'
import { VIEWS } from '../world/data_views.js'
import { el, lessPct, num } from './dom.js'

function kv(root, fields) {
  const dl = el('dl', 'b3d-kv')
  const rows = {}
  for (const [key, label] of fields) {
    dl.appendChild(el('dt', '', label))
    const dd = el('dd', '', '-')
    dl.appendChild(dd)
    rows[key] = dd
  }
  root.appendChild(dl)
  return rows
}

// Right-hand overlay: the recorded numbers of the chosen camera, network and arm, and the inspector of a clicked group.
export function createReadout(container, handlers = {}) {
  const root = el('aside', 'b3d-readout')
  const title = el('div', 'b3d-readout-title', '')
  root.appendChild(title)

  const view = kv(root, [
    ['row', 'Camera (recorded row)'],
    ['dist', 'Distance from the mesh centre'],
    ['visible', 'Groups marked visible'],
    ['removed', 'Groups the network removes'],
    ['holes', 'Of these, marked visible (holes)']
  ])

  root.appendChild(el('div', 'b3d-h3', 'Triangles drawn, this camera'))
  const tris = kv(root, [
    ['full', 'Whole mesh'],
    ['backface', 'Back-face only (baseline)'],
    ['net', 'Network + back-face (ours)']
  ])
  root.appendChild(el('div', 'b3d-h3', 'GPU time per draw, this camera'))
  const time = kv(root, [
    ['full', 'Whole mesh'],
    ['backface', 'Back-face only (baseline)'],
    ['net', 'Network + back-face (ours)'],
    ['gain', 'Ours vs baseline']
  ])

  root.appendChild(el('div', 'b3d-h3', 'This network, all 108 cameras'))
  const all = kv(root, [
    ['views', 'Cameras where it removes groups'],
    ['total', 'Group removals in total']
  ])
  const note = el('p', 'b3d-caveat', '')
  root.appendChild(note)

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
  const inspect = kv(inspector, [
    ['tris', 'Triangles'],
    ['area', 'Area (mesh units)'],
    ['removable', 'May be removed'],
    ['state', 'In this view']
  ])
  root.appendChild(inspector)

  root.appendChild(el('p', 'b3d-verdict-line', 'Sources: run_draw.csv (median_ns), viewmask_seed<S>.bin, labels_cap_visible.bin, mesh ' + MESH.mesh + '.'))
  container.appendChild(root)

  const us = (ns) => (ns / 1000).toFixed(2) + ' µs'

  // data: { state, counts, draw, perView, picked }
  function update(data) {
    const s = data.state
    const v = VIEWS[s.view]
    title.textContent = 'Idea ' + s.idea + ' · seed ' + s.seed + ' · camera #' + (s.view + 1)
    view.row.textContent = v.row + ' (direction ' + v.dir + ')'
    view.dist.textContent = v.dist.toFixed(1)
    view.visible.textContent = num(data.visible) + ' of ' + num(MESH.groups)
    view.removed.textContent = num(data.removed)
    view.holes.textContent = num(data.holes)

    const d = data.draw
    const pct = (n) => ' (' + ((n / MESH.triangles) * 100).toFixed(1) + ' %)'
    tris.full.textContent = num(d.full.tris)
    tris.backface.textContent = num(d.backface.tris) + pct(d.backface.tris)
    tris.net.textContent = num(d.net.tris) + pct(d.net.tris)
    time.full.textContent = us(d.full.ns)
    time.backface.textContent = us(d.backface.ns)
    time.net.textContent = us(d.net.ns)
    time.gain.textContent = d.net.tris === d.backface.tris ? 'same draw, 0.0 %' : lessPct(d.net.ns / d.backface.ns) + ' less'
    for (const key of ['full', 'backface', 'net']) {
      tris[key].classList.toggle('b3d-on', key === s.arm)
      time[key].classList.toggle('b3d-on', key === s.arm)
    }

    all.views.textContent = data.perView.viewsWithAny + ' of ' + VIEWS.length
    all.total.textContent = num(data.perView.total)
    if (data.perView.total === 0) {
      note.textContent =
        'This network removes nothing on any of the 108 held-out cameras: ours and the baseline draw the same triangles. ' +
        'Idea ' + s.idea + ' still records ' + IDEAS[s.idea].verdict + ' because the gate pools 3 meshes per tier.'
    } else if (data.removed === 0) {
      note.textContent = 'Nothing is removed from this camera. Use "Most removed" to jump to a camera where the network decides.'
    } else {
      note.textContent = 'When the kept triangles are the same as the baseline\'s, the run timed one shared draw.'
    }

    if (data.picked) {
      const p = data.picked
      inspector.hidden = false
      inspectTitle.textContent = 'Group ' + p.id
      inspect.tris.textContent = String(p.triangles)
      inspect.area.textContent = p.area.toFixed(4)
      inspect.removable.textContent = p.removable ? 'yes' : 'no (always drawn)'
      inspect.state.textContent = p.stateLabel
    } else {
      inspector.hidden = true
    }
  }

  return { update, dispose: () => root.remove() }
}

export function createStatusBar(container) {
  const root = el('div', 'b3d-status')
  const engineNode = el('span', 'b3d-status-item', 'engine -')
  const fpsNode = el('span', 'b3d-status-item', '- fps')
  const hint = el('span', 'b3d-status-hint', 'drag to orbit · scroll to zoom · click a disc or a camera sphere')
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
      fpsNode.textContent = Math.round((frames * 1000) / (now - last)) + ' fps'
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
