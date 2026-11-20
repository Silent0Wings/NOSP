// Settings of the demo. The numbers the page prints come from js/results.js (the recorded measurements); these
// values only drive the illustration.
export const CONFIG = {
  babylonVersion: '8.56.2',
  // One part is a cube of this size; parts sit on a grid of this step (a small gap shows the parts apart).
  partSize: 0.96,
  partStep: 1.0,
  // Distance between the objects of the grid.
  spacing: 4.0,
  shadowMapSize: 1024,
  // Sun: direction (compass angle, degrees) and height (degrees above the ground).
  sunDistance: 150,
  sunHeightMin: 10,
  sunHeightMax: 85,
  // Slow day: the sun turns this many degrees per second.
  slowDayDegPerSecond: 6,
  slowDayBaseHeight: 42,
  slowDayHeightSwing: 22
}

// Camera distance from the middle of the grid, for each scene size.
export const CAMERA_RADIUS = { 10: 46, 40: 82, 160: 150 }

// Scene colours per theme. The CSS tokens of the page live in css/style.css (same two palettes).
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    ground: '#2a2f3c',
    drawn: '#7fb2ff',
    skipped: '#4a5163'
  },
  light: {
    clear: '#eef1f6',
    ground: '#d4dae6',
    drawn: '#2456c4',
    skipped: '#aab3c4'
  }
}

export function palette(name) {
  return THEMES[name] || THEMES.dark
}

// The guided steps: each sets the switch. Plain sentences.
export const STEPS = [
  {
    title: 'All casters',
    text:
      'Every part of every object is drawn into the shadow map (blue). This is the usual way: the sun pass draws everything.',
    mode: 'all'
  },
  {
    title: 'Table',
    text:
      'Each object now reads its table for the sun. Grey parts are the ones the sun cannot see, so they are not drawn into the shadow map. Look at the ground: the shadows are the same as before.',
    mode: 'table'
  },
  {
    title: 'Turn the sun',
    text:
      'Move the sun with the two sliders, or press Slow day. The table is read again only when the sun moves into another row.',
    mode: 'table'
  }
]
