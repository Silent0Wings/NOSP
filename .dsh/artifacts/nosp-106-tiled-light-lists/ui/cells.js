// Cells overlay: the 16 x 16 screen-tile grid drawn over the 3D view, coloured by the exact number
// of lights per tile. The counts are measured by the page from the exact test for the current
// camera (not from the trained network), and the overlay is redrawn when the camera moves.
// The grid is the square image the tile model uses, centred on the stage with the same vertical
// field of view as the camera.

export function createCellsOverlay(stage) {
  const canvas = document.createElement('canvas')
  canvas.className = 'b3d-cells'
  canvas.hidden = true
  canvas.setAttribute('aria-hidden', 'true')
  stage.appendChild(canvas)
  const ctx = canvas.getContext('2d')

  let visible = false
  let last = null
  let palette = { bg: '#0b0c10', text: '#eef1f7', line: '#262a36' }

  function fit() {
    const w = stage.clientWidth
    const h = stage.clientHeight
    const dpr = window.devicePixelRatio || 1
    canvas.width = Math.round(w * dpr)
    canvas.height = Math.round(h * dpr)
    canvas.style.width = w + 'px'
    canvas.style.height = h + 'px'
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    return { w, h }
  }

  function draw() {
    if (!visible || !last) return
    const { w, h } = fit()
    ctx.clearRect(0, 0, w, h)
    const side = Math.min(w, h) * 0.9
    const x0 = (w - side) / 2
    const y0 = (h - side) / 2
    const grid = last.grid
    const cell = side / grid

    for (let t = 0; t < grid * grid; t++) {
      const i = t % grid
      const j = Math.floor(t / grid)
      const n = last.counts[t]
      const x = x0 + i * cell
      const y = y0 + j * cell
      ctx.fillStyle = n > 0 ? 'rgba(255, 212, 121, ' + Math.min(0.6, 0.14 + 0.1 * n).toFixed(2) + ')' : 'rgba(127, 178, 255, 0.04)'
      ctx.fillRect(x, y, cell, cell)
      ctx.strokeStyle = palette.line
      ctx.lineWidth = 1
      ctx.strokeRect(x + 0.5, y + 0.5, cell - 1, cell - 1)
      if (n > 0 && cell >= 16) {
        ctx.fillStyle = palette.text
        ctx.font = '10px -apple-system, Segoe UI, Roboto, sans-serif'
        ctx.textAlign = 'center'
        ctx.textBaseline = 'middle'
        ctx.fillText(String(n), x + cell / 2, y + cell / 2)
      }
    }

    ctx.strokeStyle = palette.text
    ctx.lineWidth = 1.5
    ctx.strokeRect(x0, y0, side, side)

    const label = 'Measured by the page: exact lights per tile, this view'
    ctx.font = '11px -apple-system, Segoe UI, Roboto, sans-serif'
    const textW = ctx.measureText(label).width + 12
    ctx.fillStyle = palette.bg
    ctx.globalAlpha = 0.85
    ctx.fillRect(x0, Math.max(0, y0 - 22), textW, 18)
    ctx.globalAlpha = 1
    ctx.fillStyle = palette.text
    ctx.textAlign = 'left'
    ctx.textBaseline = 'middle'
    ctx.fillText(label, x0 + 6, Math.max(0, y0 - 22) + 9)
  }

  return {
    setVisible(on) {
      visible = on
      canvas.hidden = !on
      draw()
    },
    update(grid, counts) {
      last = { grid, counts }
      draw()
    },
    setPalette(p) {
      palette = p
      draw()
    },
    redraw: draw,
    dispose() {
      canvas.remove()
    }
  }
}
