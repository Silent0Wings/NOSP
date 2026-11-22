import { el, pct, count } from './dom.js'

const FLASH_MS = 700

// Over the 3D scene: the HIT / MISS lamps (top left) and the counter (the shared .hud, top right). The short legend
// goes into legendHost, in the guide.
export function createReadout(container, legendHost) {
  const root = el('div', 'readout')

  // Two lamps; one lights up per frame.
  const lamps = el('div', 'lamps')
  const hitLamp = el('span', 'lamp lamp-hit', 'HIT')
  const missLamp = el('span', 'lamp lamp-miss', 'MISS')
  lamps.appendChild(hitLamp)
  lamps.appendChild(missLamp)
  root.appendChild(lamps)

  // The counter, with the plain sentence for the lamp under it.
  const counter = el('div', 'hud')
  const grid = el('div', 'count-grid')
  const cells = {}
  for (const [key, label] of [
    ['hits', 'Hits'],
    ['misses', 'Misses'],
    ['net', 'of frames ran the network'],
    ['drawn', 'of the mesh drawn']
  ]) {
    const cell = el('div', 'count count-' + key)
    const value = el('span', 'count-value', '-')
    cell.appendChild(value)
    cell.appendChild(el('span', 'count-label', label))
    grid.appendChild(cell)
    cells[key] = value
  }
  counter.appendChild(grid)
  const bar = el('div', 'hud-bar')
  bar.setAttribute('aria-hidden', 'true')
  const barFill = el('span', '')
  bar.appendChild(barFill)
  counter.appendChild(bar)
  const lampText = el('div', 'hud-note', '')
  lampText.setAttribute('aria-live', 'polite')
  counter.appendChild(lampText)
  root.appendChild(counter)

  const legend = el('div', 'legend-items')
  for (const [cls, text] of [
    ['dot-ball', 'ball = a stored answer'],
    ['dot-hit', 'green = the ball in use'],
    ['dot-miss', 'orange = the network ran here'],
    ['dot-skip', 'red wire = parts not drawn']
  ]) {
    const item = el('span', 'legend-item')
    item.appendChild(el('span', 'dot ' + cls))
    item.appendChild(document.createTextNode(text))
    legend.appendChild(item)
  }
  legendHost.appendChild(legend)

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
    hitLamp.classList.toggle('lamp-on', live && !miss)
    missLamp.classList.toggle('lamp-on', miss)
    lamps.classList.toggle('lamps-off', !live)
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
    legend.classList.toggle('legend-off', !live)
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
      legend.remove()
    }
  }
}

// The small line at the foot of the guide: engine, frame rate and the keys. The theme button is in the page head.
export function createStatusBar(container, themeBtn, onTheme) {
  const engineNode = el('span', 'status-item', 'engine -')
  const fpsNode = el('span', 'status-item', '- fps')
  const hint = el('span', 'status-hint', 'Left / Right: tour · Space: play · drag the view to look around')
  container.appendChild(engineNode)
  container.appendChild(fpsNode)
  container.appendChild(hint)
  themeBtn.addEventListener('click', onTheme)

  let frames = 0
  let last = performance.now()

  return {
    setEngine(text) {
      engineNode.textContent = 'engine ' + text
    },
    setTheme(name) {
      themeBtn.textContent = name === 'dark' ? 'Light' : 'Dark'
      themeBtn.setAttribute('aria-pressed', String(name === 'light'))
      themeBtn.setAttribute('aria-label', 'Dark or light theme, now ' + name)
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
      engineNode.remove()
      fpsNode.remove()
      hint.remove()
    }
  }
}
