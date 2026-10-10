// 2D azimuth x elevation page view: rendering, click selection, hover.

// ------------------------------------------------------------------------
// 2D Equirectangular Page View (Canvas)
// ------------------------------------------------------------------------
const mapCanvas = document.getElementById("map-canvas");
const mapCtx = mapCanvas.getContext("2d");

function render2DMap() {
  const rect = mapCanvas.parentElement.getBoundingClientRect();
  mapCanvas.width = rect.width * window.devicePixelRatio;
  mapCanvas.height = rect.height * window.devicePixelRatio;
  const w = mapCanvas.width;
  const h = mapCanvas.height;

  mapCtx.clearRect(0, 0, w, h);

  const axisColor = cssVar("--canvas-axis");
  const accentColor = cssVar("--accent");

  // Background grid
  mapCtx.fillStyle = cssVar("--canvas-bg");
  mapCtx.fillRect(0, 0, w, h);

  const marginX = 40 * window.devicePixelRatio;
  const marginY = 30 * window.devicePixelRatio;
  const plotW = w - marginX * 2;
  const plotH = h - marginY * 2;

  // Draw Grid Lines (Azimuth 0 to 360, Elevation -90 to +90)
  mapCtx.strokeStyle = cssVar("--canvas-grid");
  mapCtx.lineWidth = 1 * window.devicePixelRatio;

  for (let az = 0; az <= 360; az += 45) {
    const x = marginX + (az / 360) * plotW;
    mapCtx.beginPath();
    mapCtx.moveTo(x, marginY);
    mapCtx.lineTo(x, marginY + plotH);
    mapCtx.stroke();

    mapCtx.fillStyle = axisColor;
    mapCtx.font = `${10 * window.devicePixelRatio}px JetBrains Mono`;
    mapCtx.fillText(`${az}°`, x - 10 * window.devicePixelRatio, h - 10 * window.devicePixelRatio);
  }

  for (let el = -90; el <= 90; el += 30) {
    const y = marginY + ((90 - el) / 180) * plotH;
    mapCtx.beginPath();
    mapCtx.moveTo(marginX, y);
    mapCtx.lineTo(marginX + plotW, y);
    mapCtx.stroke();

    mapCtx.fillStyle = axisColor;
    mapCtx.font = `${10 * window.devicePixelRatio}px JetBrains Mono`;
    mapCtx.fillText(`${el}°`, 8 * window.devicePixelRatio, y + 4 * window.devicePixelRatio);
  }

  // Draw active shell anchors
  const currentShell = g_shellsData[g_currentShellIndex];
  if (!currentShell) return;

  currentShell.anchors.forEach(a => {
    // Wrap azimuth into [0, 360)
    let azNorm = a.az % 360;
    if (azNorm < 0) azNorm += 360;

    const x = marginX + (azNorm / 360) * plotW;
    const y = marginY + ((90 - a.el) / 180) * plotH;

    const colorNorm = Math.min(1.0, a.rStar / 0.05);
    const rgb = viridis(colorNorm);

    // Marker glow aura and hover highlight
    const isHovered = (g_hoveredAnchor && g_hoveredAnchor.id === a.id);
    const isSelected = (g_selectedAnchor && g_selectedAnchor.id === a.id);
    const ptRadius = (isHovered ? 11 : isSelected ? 9.5 : 7) * window.devicePixelRatio;

    if (isHovered) {
      mapCtx.save();
      mapCtx.beginPath();
      mapCtx.arc(x, y, ptRadius + 6 * window.devicePixelRatio, 0, Math.PI * 2);
      mapCtx.strokeStyle = accentColor;
      mapCtx.lineWidth = 2.5 * window.devicePixelRatio;
      mapCtx.shadowColor = accentColor;
      mapCtx.shadowBlur = 12 * window.devicePixelRatio;
      mapCtx.stroke();
      mapCtx.restore();
    }

    mapCtx.beginPath();
    mapCtx.arc(x, y, ptRadius + 4 * window.devicePixelRatio, 0, Math.PI * 2);
    mapCtx.fillStyle = `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${isHovered ? 0.6 : isSelected ? 0.45 : 0.15})`;
    mapCtx.fill();

    // Main dot
    mapCtx.beginPath();
    mapCtx.arc(x, y, ptRadius, 0, Math.PI * 2);
    mapCtx.fillStyle = rgbStr(rgb);
    mapCtx.fill();
    mapCtx.strokeStyle = isHovered ? accentColor : isSelected ? cssVar("--canvas-selected") : cssVar("--canvas-ring");
    mapCtx.lineWidth = (isHovered ? 3 : isSelected ? 2.5 : 1) * window.devicePixelRatio;
    mapCtx.stroke();

    // Noise Limited dashed ring
    if (a.noiseLimited) {
      mapCtx.save();
      mapCtx.beginPath();
      mapCtx.arc(x, y, ptRadius + 5 * window.devicePixelRatio, 0, Math.PI * 2);
      mapCtx.strokeStyle = cssVar("--accent-rose");
      mapCtx.lineWidth = 1.8 * window.devicePixelRatio;
      mapCtx.setLineDash([4 * window.devicePixelRatio, 3 * window.devicePixelRatio]);
      mapCtx.stroke();
      mapCtx.restore();
    }

    // Labels
    if (g_showLabels) {
      mapCtx.fillStyle = cssVar("--canvas-label");
      mapCtx.font = `bold ${10 * window.devicePixelRatio}px JetBrains Mono`;
      mapCtx.fillText(`#${a.id}`, x + ptRadius + 3 * window.devicePixelRatio, y - 3 * window.devicePixelRatio);
    }
  });
}

// 2D Map Click Selection
mapCanvas.addEventListener("click", (e) => {
  const rect = mapCanvas.getBoundingClientRect();
  const clickX = (e.clientX - rect.left) * window.devicePixelRatio;
  const clickY = (e.clientY - rect.top) * window.devicePixelRatio;

  const w = mapCanvas.width;
  const h = mapCanvas.height;
  const marginX = 40 * window.devicePixelRatio;
  const marginY = 30 * window.devicePixelRatio;
  const plotW = w - marginX * 2;
  const plotH = h - marginY * 2;

  const currentShell = g_shellsData[g_currentShellIndex];
  let closest = null;
  let minDist = 25 * window.devicePixelRatio;

  currentShell.anchors.forEach(a => {
    let azNorm = a.az % 360;
    if (azNorm < 0) azNorm += 360;
    const x = marginX + (azNorm / 360) * plotW;
    const y = marginY + ((90 - a.el) / 180) * plotH;
    const dist = Math.hypot(clickX - x, clickY - y);
    if (dist < minDist) {
      minDist = dist;
      closest = a;
    }
  });

  if (closest) {
    g_selectedAnchor = closest;
    updateDashboard();
  }
});

// 2D Map Hover Tooltip
const tooltip = document.getElementById("tooltip");
mapCanvas.addEventListener("mousemove", (e) => {
  const rect = mapCanvas.getBoundingClientRect();
  const clickX = (e.clientX - rect.left) * window.devicePixelRatio;
  const clickY = (e.clientY - rect.top) * window.devicePixelRatio;

  const w = mapCanvas.width;
  const h = mapCanvas.height;
  const marginX = 40 * window.devicePixelRatio;
  const marginY = 30 * window.devicePixelRatio;
  const plotW = w - marginX * 2;
  const plotH = h - marginY * 2;

  const currentShell = g_shellsData[g_currentShellIndex];
  let hoverAnchor = null;
  let minDist = 22 * window.devicePixelRatio;

  currentShell.anchors.forEach(a => {
    let azNorm = a.az % 360;
    if (azNorm < 0) azNorm += 360;
    const x = marginX + (azNorm / 360) * plotW;
    const y = marginY + ((90 - a.el) / 180) * plotH;
    const dist = Math.hypot(clickX - x, clickY - y);
    if (dist < minDist) {
      minDist = dist;
      hoverAnchor = a;
    }
  });

  if (hoverAnchor) {
    setHoveredAnchor(hoverAnchor, e.clientX, e.clientY);
  } else {
    if (g_hoveredAnchor) {
      setHoveredAnchor(null);
    }
  }
});

mapCanvas.addEventListener("mouseleave", () => {
  setHoveredAnchor(null);
});
