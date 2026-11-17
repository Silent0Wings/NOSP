// Theme choice: 'dark' or 'light'. Stored in localStorage under nosp-theme; every storage access is
// wrapped, so a blocked or private window falls back to the system preference for this visit.
const KEY = 'nosp-theme'

export function storedTheme() {
  try {
    const v = window.localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : null
  } catch (error) {
    return null
  }
}

export function saveTheme(theme) {
  try {
    window.localStorage.setItem(KEY, theme)
  } catch (error) {
    // storage blocked: the choice lasts only for this visit
  }
}

export function systemTheme() {
  try {
    return window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
  } catch (error) {
    return 'dark'
  }
}

export function currentTheme() {
  return storedTheme() || systemTheme()
}

export function applyTheme(theme) {
  document.documentElement.dataset.theme = theme
  return theme
}
