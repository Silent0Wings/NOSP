import { CONFIG } from './config.js'

// The artifact host serves module files only. CDNs are tried in order until BABYLON exists.
const SOURCES = [
  'https://cdn.babylonjs.com/v{v}/babylon.js',
  'https://cdn.jsdelivr.net/npm/babylonjs@{v}/babylon.js',
  'https://unpkg.com/babylonjs@{v}/babylon.js'
]

function inject(src) {
  return new Promise((resolve, reject) => {
    const s = document.createElement('script')
    s.src = src
    s.async = true
    s.onload = () => (window.BABYLON ? resolve(src) : reject(new Error(src + ' loaded but BABYLON is undefined')))
    s.onerror = () => reject(new Error('could not load ' + src))
    document.head.appendChild(s)
  })
}

export async function loadBabylon() {
  if (window.BABYLON) return 'already-present'
  const v = CONFIG.babylonVersion
  const failures = []
  for (const template of SOURCES) {
    const src = template.replace('{v}', v)
    try {
      return await inject(src)
    } catch (error) {
      failures.push(error.message)
      console.warn('[scene3d] ' + error.message)
    }
  }
  throw new Error('Babylon.js ' + v + ' could not be loaded from any source: ' + failures.join(' | '))
}

export async function createEngine(canvas) {
  // The scene only needs plain WebGL; WebGPU is not used here.
  const engine = new BABYLON.Engine(canvas, true, { preserveDrawingBuffer: false, stencil: true })
  const kind = engine.webGLVersion === 2 ? 'WebGL2' : 'WebGL1'
  console.info('[scene3d] engine: ' + kind)
  return { engine, kind }
}
