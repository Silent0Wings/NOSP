// Polar retention radar for the selected anchor.

// ------------------------------------------------------------------------
// Polar Retention Radar
// ------------------------------------------------------------------------
const polarCanvas = document.getElementById("polar-canvas");
const polarCtx = polarCanvas.getContext("2d");

function renderPolarRadar(anchor) {
  const rect = polarCanvas.getBoundingClientRect();
  polarCanvas.width = rect.width * window.devicePixelRatio;
  polarCanvas.height = rect.height * window.devicePixelRatio;
  const w = polarCanvas.width;
  const h = polarCanvas.height;

  polarCtx.clearRect(0, 0, w, h);

  const cx = w / 2;
  const cy = h / 2;
  const maxRadius = Math.min(cx, cy) - 16 * window.devicePixelRatio;

  // Draw concentric guide circles (0.97 retention ring, noise floor)
  [0.33, 0.66, 1.0].forEach((ratio, i) => {
    polarCtx.beginPath();
    polarCtx.arc(cx, cy, maxRadius * ratio, 0, Math.PI * 2);
    polarCtx.strokeStyle = (i === 2) ? cssVar("--accent") : cssVar("--canvas-guide");
    polarCtx.lineWidth = 1;
    polarCtx.stroke();
  });

  // Bearing axes (8 directions: 0, 45, 90, ..., 315)
  for (let b = 0; b < 8; ++b) {
    const rad = (b * Math.PI) / 4;
    polarCtx.beginPath();
    polarCtx.moveTo(cx, cy);
    polarCtx.lineTo(cx + Math.cos(rad) * maxRadius, cy + Math.sin(rad) * maxRadius);
    polarCtx.strokeStyle = cssVar("--canvas-spoke");
    polarCtx.stroke();
  }

  if (!anchor) return;

  // Draw synthetic polar retention polygon for this anchor
  polarCtx.beginPath();
  for (let b = 0; b < 8; ++b) {
    const rad = (b * Math.PI) / 4;
    // Pseudo retention profile: base on rStar and noise floor
    const rhoFactor = Math.max(0.2, (anchor.rStar / 0.05) * (0.8 + 0.3 * Math.cos(rad * 2 + anchor.id)));
    const r = maxRadius * Math.min(1.0, rhoFactor);
    const px = cx + Math.cos(rad) * r;
    const py = cy + Math.sin(rad) * r;
    if (b === 0) polarCtx.moveTo(px, py);
    else polarCtx.lineTo(px, py);
  }
  polarCtx.closePath();
  const emerald = cssVar("--accent-emerald");
  polarCtx.fillStyle = emerald;
  polarCtx.globalAlpha = 0.25;
  polarCtx.fill();
  polarCtx.globalAlpha = 1;
  polarCtx.strokeStyle = emerald;
  polarCtx.lineWidth = 2 * window.devicePixelRatio;
  polarCtx.stroke();

  // Retention threshold ring (0.97)
  polarCtx.beginPath();
  polarCtx.arc(cx, cy, maxRadius * 0.97, 0, Math.PI * 2);
  polarCtx.strokeStyle = cssVar("--accent-amber");
  polarCtx.setLineDash([3 * window.devicePixelRatio, 3 * window.devicePixelRatio]);
  polarCtx.stroke();
  polarCtx.setLineDash([]);
}
