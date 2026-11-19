// Theme state: dark or light. The choice is remembered in localStorage; when nothing is stored (or storage is
// blocked) the system preference decides. Every storage access is wrapped in try/catch.
const KEY = 'nosp-theme'

function readStored() {
  try {
    const v = window.localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : null
  } catch (error) {
    return null
  }
}

export function storeTheme(name) {
  try {
    window.localStorage.setItem(KEY, name)
  } catch (error) {
    // Storage blocked: the theme still applies for this view.
  }
}

export function initialTheme() {
  const stored = readStored()
  if (stored) return stored
  const prefersLight = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches
  return prefersLight ? 'light' : 'dark'
}

export function applyTheme(name) {
  document.documentElement.dataset.theme = name
}
