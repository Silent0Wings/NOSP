// Theme: dark by default, light on request. The choice is remembered in localStorage when the
// browser allows it; otherwise the page follows prefers-color-scheme. Every storage access is guarded.
const KEY = 'nosp-theme'

export function initialTheme() {
  try {
    const saved = localStorage.getItem(KEY)
    if (saved === 'light' || saved === 'dark') return saved
  } catch (error) {
    // storage blocked: fall through to the system preference
  }
  try {
    if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) return 'light'
  } catch (error) {
    // matchMedia unavailable
  }
  return 'dark'
}

export function applyTheme(theme) {
  document.documentElement.dataset.theme = theme
  try {
    localStorage.setItem(KEY, theme)
  } catch (error) {
    // storage blocked: the theme still applies for this page view
  }
}
