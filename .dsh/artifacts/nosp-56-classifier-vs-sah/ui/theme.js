// Dark / Light theme. The page's CSS tokens switch on <html data-theme>; the scene colours are
// pushed from here through onTheme(). Every localStorage access is wrapped in try/catch.
const KEY = 'nosp-theme'
const listeners = []

// Colours for the Babylon scene, per theme (ground and grid are set on the meshes, not in CSS).
export const SCENE = {
  dark: { clear: '#0b0c10', fog: '#0b0c10', ground: [0.055, 0.06, 0.08], grid: [0.16, 0.18, 0.24] },
  light: { clear: '#e8ecf4', fog: '#e8ecf4', ground: [0.86, 0.88, 0.92], grid: [0.66, 0.7, 0.8] }
}

function systemTheme() {
  try {
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
  } catch (e) {
    return 'dark'
  }
}

function stored() {
  try {
    const v = window.localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : null
  } catch (e) {
    return null
  }
}

function remember(name) {
  try {
    window.localStorage.setItem(KEY, name)
  } catch (e) {
    // storage blocked: the choice still applies for this view
  }
}

export function currentTheme() {
  return document.documentElement.dataset.theme === 'light' ? 'light' : 'dark'
}

// Stored choice first, then the system preference. The inline script in index.html applies this
// before first paint; this call only makes sure the attribute is set.
export function initTheme() {
  const t = stored() || systemTheme()
  document.documentElement.dataset.theme = t
  return t
}

export function onTheme(fn) {
  listeners.push(fn)
}

export function setTheme(name) {
  document.documentElement.dataset.theme = name
  remember(name)
  for (const fn of listeners) fn(name)
}

export function bindThemeButton(btn) {
  const sync = () => {
    const t = currentTheme()
    btn.textContent = t === 'dark' ? 'Light' : 'Dark'
    btn.setAttribute('aria-pressed', String(t === 'light'))
    btn.setAttribute('aria-label', 'Dark / Light theme, now ' + t)
  }
  btn.addEventListener('click', () => setTheme(currentTheme() === 'dark' ? 'light' : 'dark'))
  onTheme(sync)
  sync()
}
