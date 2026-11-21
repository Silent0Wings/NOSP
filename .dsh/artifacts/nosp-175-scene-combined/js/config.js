// Settings of the demo. The numbers the page prints come from js/results.js (the recorded run); these values only
// drive the illustration.
export const CONFIG = {
  babylonVersion: '8.56.2',
  fov: 0.8,
  // Seconds for one walk through the grid when Play is pressed.
  pathSeconds: 40,
  partSize: 0.8,
  dragRadiansPerPixel: 0.004,
  maxYaw: 1.2,
  shadowMapSize: 2048,
  sunDistance: 150,
  sunHeight: 45,
  sunStartAz: 215,
  // Margin around the grid for the sun's shadow window.
  shadowMargin: 6
}

// Scene colours per theme. The CSS tokens of the page live in css/style.css (same palettes).
export const THEMES = {
  dark: { clear: '#0b0c10', ground: '#2a2f3c', drawn: '#7fb2ff', sunskip: '#ffb84d', camskip: '#3b4152', both: '#b58cd6' },
  light: { clear: '#eef1f6', ground: '#d4dae6', drawn: '#2456c4', sunskip: '#c27a10', camskip: '#b4bccb', both: '#7a4aa6' }
}

export function palette(name) {
  return THEMES[name] || THEMES.dark
}

// The four arms of the switch: whether the sun table is on (shadow pass) and whether the cache is on (camera pass),
// and the arm of the recorded run each stands for.
export const ARMS = {
  plain: { sunTable: false, cache: false, recorded: 'plain' },
  sun: { sunTable: true, cache: false, recorded: 'only_169' },
  cache: { sunTable: false, cache: true, recorded: 'only_171' },
  both: { sunTable: true, cache: true, recorded: 'comb_a' }
}

export const STEPS = [
  {
    title: 'Plain',
    text:
      'The usual way. The sun pass draws every part into the shadow map. The camera pass skips only the objects outside the view (grey). Look at the shadows on the ground.',
    mode: 'plain'
  },
  {
    title: 'Sun table only',
    text:
      'Each object keeps a short list of the parts the sun can see. Only those are drawn into the shadow map; the amber parts are skipped there. The shadows on the ground have not changed.',
    mode: 'sun'
  },
  {
    title: 'Cache only',
    text:
      'The camera pass now also skips the parts a stored answer says are hidden from the camera (grey). The sun pass is back to drawing everything. The shadows are the same again.',
    mode: 'cache'
  },
  {
    title: 'Both',
    text:
      'Both savings in one frame: amber parts are skipped in the sun pass, grey parts in the camera pass, purple parts in both. The two lists are independent, so a part the camera does not see can still cast its shadow. The shadows are still the same.',
    mode: 'both'
  }
]
