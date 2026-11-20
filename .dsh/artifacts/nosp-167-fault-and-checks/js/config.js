// Settings of the illustration. The numbers the page prints are the recorded measurements (index.html, details).
export const CONFIG = {
  babylonVersion: '8.56.2',
  partSize: 0.72,
  partStep: 0.8,
  spacing: 5,
  // Lists: 'own' = each object uses its own part list; 'last' = every object uses the last object's list (the fault).
  // Checks: 'one' = the self-check looks at one object; 'all' = it looks at all objects together.
  defaultList: 'own',
  defaultScope: 'one'
}

// Scene colours per theme. The CSS tokens of the page live in css/style.css (same two palettes).
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    ground: '#161922',
    drawn: '#7fb2ff',
    missing: '#8a93a8',
    cube: '#7fb2ff',
    sphere: '#7fb2ff',
    torus: '#7fb2ff'
  },
  light: {
    clear: '#eef1f6',
    ground: '#d9deea',
    drawn: '#2456c4',
    missing: '#5c657a',
    cube: '#2456c4',
    sphere: '#2456c4',
    torus: '#2456c4'
  }
}
