import { RUN } from '../config/dataset.js'
import { el, fasterText, pct, micro, count } from './dom.js'

const ARM_TITLE = {
  live: 'This frame · ours (live cache)',
  whole: 'This frame · whole mesh',
  fixed: 'This frame · fixed mask'
}

// Right-hand overlay: the recorded numbers of the current frame for the chosen arm.
export function createReadout(container) {
  const root = el('aside', 'b3d-readout b3d-readout-wide')
  const title = el('div', 'b3d-readout-title', ARM_TITLE.live)
  root.appendChild(title)

  const badge = el('div', 'b3d-cache-badge', '-')
  root.appendChild(badge)

  const rows = {}
  const dl = el('dl', 'b3d-kv')
  for (const [key, label] of [
    ['where', 'Path · frame'],
    ['kept', 'Triangles drawn'],
    ['ranges', 'Draw ranges'],
    ['cpu', 'CPU cache work'],
    ['gpu', 'GPU draw'],
    ['full', 'Whole mesh GPU draw'],
    ['frame', 'This frame'],
    ['sofar', 'All frames so far'],
    ['hits', 'Cache hits so far'],
    ['bunny', 'Bunny triangles shown']
  ]) {
    dl.appendChild(el('dt', '', label))
    const dd = el('dd', '', '-')
    dl.appendChild(dd)
    rows[key] = dd
  }
  root.appendChild(dl)

  // Phase times of a miss (shown on a miss frame only).
  const missBox = el('div', 'b3d-inspect')
  missBox.hidden = true
  missBox.appendChild(el('div', 'b3d-inspect-title', 'What this miss cost (recorded)'))
  const missDl = el('dl', 'b3d-kv')
  const missRows = {}
  for (const [key, label] of [
    ['lookup', 'Lookup'],
    ['features', 'Camera inputs'],
    ['infer', 'Network (INT8)'],
    ['walk', 'Tree walk and mask'],
    ['ranges', 'Draw ranges'],
    ['upload', 'Upload'],
    ['units', 'Output units evaluated']
  ]) {
    missDl.appendChild(el('dt', '', label))
    const dd = el('dd', '', '-')
    missDl.appendChild(dd)
    missRows[key] = dd
  }
  missBox.appendChild(missDl)
  root.appendChild(missBox)

  root.appendChild(el('p', 'b3d-caveat', 'Recorded: path, hits, counts, times (mesh T100k_2, seed 7). Illustration: the bunny and which of its cells are skipped.'))
  root.appendChild(el('p', 'b3d-verdict-line', 'Recorded run: ' + RUN.verdict + ' ' + RUN.passed + '/' + RUN.total + ' tiers'))
  container.appendChild(root)

  function update(d) {
    title.textContent = ARM_TITLE[d.arm]
    badge.className = 'b3d-cache-badge ' + (d.arm !== 'live' ? 'b3d-cache-none' : d.hit ? 'b3d-cache-hit' : 'b3d-cache-miss')
    badge.textContent =
      d.arm === 'whole'
        ? 'No cache: everything is drawn'
        : d.arm === 'fixed'
          ? 'No cache: one mask for every camera'
          : d.hit
            ? 'HIT · inside ball ' + (d.slot + 1) + ' of ' + d.stored
            : 'MISS · network runs, ball ' + (d.slot + 1) + ' stored'
    rows.where.textContent = d.path + 1 + ' of ' + d.paths + ' · ' + (d.frame + 1) + ' of ' + d.framesPerPath
    rows.kept.textContent = count(d.kept) + ' of ' + count(d.triangles) + ' (' + pct(d.kept / d.triangles) + ')'
    rows.ranges.textContent = String(d.ranges)
    rows.cpu.textContent = d.arm === 'live' ? micro(d.cpuNs) : 'none'
    rows.gpu.textContent = micro(d.gpuNs)
    rows.full.textContent = micro(d.fullNs)
    rows.frame.textContent = d.arm === 'whole' ? 'the reference' : fasterText((d.cpuNs + d.gpuNs) / d.fullNs)
    rows.sofar.textContent = d.arm === 'whole' ? 'the reference' : fasterText(d.soFar)
    rows.hits.textContent = d.arm === 'live' ? count(d.hits) + ' of ' + count(d.frames) + ' (' + pct(d.hits / d.frames) + ')' : 'no cache'
    rows.bunny.textContent = count(d.bunnyKept) + ' of ' + count(d.bunnyTris)
    const m = d.arm === 'live' && !d.hit ? d.phases : null
    missBox.hidden = !m
    if (m) {
      for (const key of ['lookup', 'features', 'infer', 'walk', 'ranges', 'upload']) missRows[key].textContent = micro(m[key])
      missRows.units.textContent = count(m.units)
    }
  }

  return { update, dispose: () => root.remove() }
}

export function createStatusBar(container) {
  const root = el('div', 'b3d-status')
  const engineNode = el('span', 'b3d-status-item', 'engine -')
  const fpsNode = el('span', 'b3d-status-item', '- fps')
  const hint = el('span', 'b3d-status-hint', 'drag to orbit · scroll to zoom · Space plays · arrow keys step a frame')
  root.appendChild(engineNode)
  root.appendChild(fpsNode)
  root.appendChild(hint)
  container.appendChild(root)

  let frames = 0
  let last = performance.now()

  return {
    setEngine(text) {
      engineNode.textContent = 'engine ' + text
    },
    tick() {
      frames += 1
      const now = performance.now()
      if (now - last >= 1000) {
        fpsNode.textContent = Math.round((frames * 1000) / (now - last)) + ' fps'
        frames = 0
        last = now
      }
    },
    dispose() {
      root.remove()
    }
  }
}
