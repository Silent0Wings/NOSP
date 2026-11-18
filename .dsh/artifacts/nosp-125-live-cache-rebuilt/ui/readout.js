import { el, button, pct, count } from './dom.js'

const FLASH_MS = 700

// Over the 3D scene: the HIT / MISS lamps, the counter, and a short legend.
export function createReadout(container) {
  const root = el('div', 'b3d-hud')

  // Two lamps; one lights up per frame.
  const lamps = el('div', 'b3d-lamps')
  const hitLamp = el('span', 'b3d-lamp b3d-lamp-hit', 'HIT')
  const missLamp = el('span', 'b3d-lamp b3d-lamp-miss', 'MISS')
  const lampText = el('span', 'b3d-lamp-text', '')
  lamps.appendChild(hitLamp)
  lamps.appendChild(missLamp)
  lamps.appendChild(lampText)
  root.appendChild(lamps)

  // The counter.
  const counter = el('div', 'b3d-counter')
  const cells = {}
  for (const [key, label] of [
    ['hits', 'Hits'],
    ['misses', 'Misses'],
    ['net', 'of frames ran the network'],
    ['drawn', 'of the mesh drawn']
  ]) {
    const cell = el('div', 'b3d-count b3d-count-' + key)
    const value = el('span', 'b3d-count-value', '-')
    cell.appendChild(value)
    cell.appendChild(el('span', 'b3d-count-label', label))
    counter.appendChild(cell)
    cells[key] = value
  }
  const bar = el('div', 'b3d-drawn-bar')
  const barFill = el('span', 'b3d-drawn-fill')
  bar.appendChild(barFill)
  counter.appendChild(bar)
  root.appendChild(counter)

  const legend = el('div', 'b3d-legend')
  for (const [cls, text] of [
    ['b3d-dot-ball', 'ball = a stored answer'],
    ['b3d-dot-hit', 'green = the ball in use'],
    ['b3d-dot-miss', 'orange = the network ran here'],
    ['b3d-dot-skip', 'red wire = parts not drawn']
  ]) {
    const item = el('span', 'b3d-legend-item')
    item.appendChild(el('span', 'b3d-dot ' + cls))
    item.appendChild(document.createTextNode(text))
    legend.appendChild(item)
  }
  legend.appendChild(el('span', 'b3d-legend-note', 'The bunny is a stand-in mesh. The path, the hits and the misses are from the recorded run.'))
  root.appendChild(legend)

  container.appendChild(root)

  let last = null
  let flashUntil = 0
  let flashTimer = 0

  function paint() {
    const d = last
    if (!d) return
    const live = d.arm === 'live'
    // A miss lasts one frame; while the flash runs the MISS lamp stays lit so it can be seen.
    const flashing = live && performance.now() < flashUntil
    const miss = live && (!d.hit || flashing)
    hitLamp.classList.toggle('b3d-lamp-on', live && !miss)
    missLamp.classList.toggle('b3d-lamp-on', miss)
    lamps.classList.toggle('b3d-lamps-off', !live)
    lampText.textContent = !live
      ? 'No cache: everything is drawn'
      : miss
        ? 'Network runs once, a ball is stored'
        : 'Answer reused, no network'
    cells.hits.textContent = live ? count(d.hits) : '-'
    cells.misses.textContent = live ? count(d.frames - d.hits) : '-'
    cells.net.textContent = live ? pct((d.frames - d.hits) / d.frames) : 'none'
    cells.drawn.textContent = pct(d.drawnShare, 0)
    barFill.style.width = (d.drawnShare * 100).toFixed(1) + '%'
    legend.classList.toggle('b3d-legend-off', !live)
  }

  return {
    // d: { arm, hit, hits, frames, drawnShare }
    update(d) {
      last = d
      paint()
    },
    // The camera passed over a miss without stopping on it: light the MISS lamp for a moment.
    flashMiss() {
      flashUntil = performance.now() + FLASH_MS
      window.clearTimeout(flashTimer)
      flashTimer = window.setTimeout(paint, FLASH_MS + 20)
      paint()
    },
    clearFlash() {
      flashUntil = 0
      window.clearTimeout(flashTimer)
      paint()
    },
    dispose() {
      window.clearTimeout(flashTimer)
      root.remove()
    }
  }
}

export function createStatusBar(container, onTheme) {
  const root = el('div', 'b3d-status')
  const engineNode = el('span', 'b3d-status-item', 'engine -')
  const fpsNode = el('span', 'b3d-status-item', '- fps')
  const hint = el('span', 'b3d-status-hint', 'Left / Right: tour · Space: play · drag the view to look around')
  const themeBtn = button('Light theme', 'Switch between the dark and the light theme (remembered).', onTheme)
  themeBtn.classList.add('b3d-theme-btn')
  root.appendChild(engineNode)
  root.appendChild(fpsNode)
  root.appendChild(hint)
  root.appendChild(themeBtn)
  container.appendChild(root)

  let frames = 0
  let last = performance.now()

  return {
    setEngine(text) {
      engineNode.textContent = 'engine ' + text
    },
    setTheme(name) {
      themeBtn.textContent = name === 'dark' ? 'Light theme' : 'Dark theme'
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
