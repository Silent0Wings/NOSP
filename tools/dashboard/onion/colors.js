// Colormap and theme-token helpers.

// Colormap Viridis approximation
function viridis(t) {
  t = Math.max(0, Math.min(1, t));
  const c0 = [68, 1, 84];
  const c1 = [59, 82, 139];
  const c2 = [33, 145, 140];
  const c3 = [94, 201, 98];
  const c4 = [253, 231, 37];
  if (t < 0.25) return interpolateColor(c0, c1, t / 0.25);
  if (t < 0.50) return interpolateColor(c1, c2, (t - 0.25) / 0.25);
  if (t < 0.75) return interpolateColor(c2, c3, (t - 0.50) / 0.25);
  return interpolateColor(c3, c4, (t - 0.75) / 0.25);
}

function interpolateColor(a, b, f) {
  return [
    Math.round(a[0] + (b[0] - a[0]) * f),
    Math.round(a[1] + (b[1] - a[1]) * f),
    Math.round(a[2] + (b[2] - a[2]) * f)
  ];
}

function rgbStr(c, a = 1) {
  return `rgba(${c[0]}, ${c[1]}, ${c[2]}, ${a})`;
}

// Theme colour tokens live in the stylesheet; canvases and the 3D scene read them here.
function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}
