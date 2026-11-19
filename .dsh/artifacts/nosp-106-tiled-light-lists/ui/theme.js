// Dark / Light theme. The choice is remembered in localStorage (key nosp-theme). Every storage
// access is wrapped, because storage can be blocked; without a stored choice the page follows
// prefers-color-scheme.
const KEY = 'nosp-theme'

function readStored() {
  try {
    const v = window.localStorage.getItem(KEY)
    return v === 'dark' || v === 'light' ? v : null
  } catch (error) {
    return null
  }
}

function writeStored(value) {
  try {
    window.localStorage.setItem(KEY, value)
  } catch (error) {
    // storage blocked: the choice simply lasts for this visit
  }
}

function systemTheme() {
  try {
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
  } catch (error) {
    return 'dark'
  }
}

export function currentTheme() {
  return readStored() || systemTheme()
}

export function applyTheme(name) {
  document.documentElement.dataset.theme = name
}

export function createThemeButton(onChange) {
  let theme = currentTheme()
  const node = document.createElement('button')
  node.type = 'button'
  node.className = 'b3d-btn b3d-btn-ghost b3d-theme-btn'
  node.textContent = 'Dark / Light'
  const sync = () => {
    node.setAttribute('aria-pressed', String(theme === 'light'))
    node.title = 'Theme: ' + theme
  }
  node.addEventListener('click', () => {
    theme = theme === 'light' ? 'dark' : 'light'
    writeStored(theme)
    applyTheme(theme)
    sync()
    onChange(theme)
  })
  applyTheme(theme)
  sync()
  return { node, theme: () => theme }
}
