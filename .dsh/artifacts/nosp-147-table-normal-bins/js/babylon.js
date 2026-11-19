// The artifact host serves module files only, so Babylon.js is loaded as a classic script from a CDN.
// The sources are tried in order until window.BABYLON exists.
const VERSION = '8.56.2'
const SOURCES = [
  'https://cdn.babylonjs.com/v' + VERSION + '/babylon.js',
  'https://cdn.jsdelivr.net/npm/babylonjs@' + VERSION + '/babylon.js',
  'https://unpkg.com/babylonjs@' + VERSION + '/babylon.js'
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
  const failures = []
  for (const src of SOURCES) {
    try {
      return await inject(src)
    } catch (error) {
      failures.push(error.message)
    }
  }
  throw new Error('Babylon.js could not be loaded from any source: ' + failures.join(' | '))
}
