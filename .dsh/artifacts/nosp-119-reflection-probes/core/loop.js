// Starts the render loop and keeps the canvas sized to its parent. Returns a stop function.
export function startLoop(engine, scene, canvas) {
  const handleLost = (event) => {
    event.preventDefault()
    engine.stopRenderLoop()
    console.warn('[scene3d] webgl context lost, render loop paused')
  }
  const handleRestored = () => {
    engine.resize()
    engine.runRenderLoop(() => scene.render())
    console.info('[scene3d] webgl context restored')
  }
  canvas.addEventListener('webglcontextlost', handleLost, false)
  canvas.addEventListener('webglcontextrestored', handleRestored, false)

  const observer = new ResizeObserver(() => engine.resize())
  observer.observe(canvas.parentElement || canvas)
  engine.runRenderLoop(() => scene.render())

  return function dispose() {
    canvas.removeEventListener('webglcontextlost', handleLost, false)
    canvas.removeEventListener('webglcontextrestored', handleRestored, false)
    observer.disconnect()
    engine.stopRenderLoop()
  }
}
