// Controls, metrics, theme toggle, and startup. Loaded last.

// ------------------------------------------------------------------------
// UI Event Handlers & Slider Control
// ------------------------------------------------------------------------
const slider = document.getElementById("shell-slider");
const radiusDisplay = document.getElementById("radius-val");
const metricLayer = document.getElementById("metric-layer");
const metricRStar = document.getElementById("metric-rstar");
const metricBeta = document.getElementById("metric-betastar");
const metricNoise = document.getElementById("metric-noiselim");
const metricAnchors = document.getElementById("metric-anchors");
const pageTitle = document.getElementById("page-title");

function updateDashboard() {
  const shell = g_shellsData[g_currentShellIndex];
  if (!shell) return;

  slider.value = g_currentShellIndex;
  radiusDisplay.textContent = `R = ${shell.radiusStr}`;
  metricLayer.textContent = `${g_currentShellIndex + 1} / ${g_shellsData.length}`;
  pageTitle.textContent = `Page View: Slice at R = ${shell.radiusStr}`;

  // Calculate shell statistics
  let sumR = 0, sumBeta = 0, noiseCount = 0;
  shell.anchors.forEach(a => {
    sumR += a.rStar;
    sumBeta += a.betaStar;
    if (a.noiseLimited) noiseCount++;
  });
  const n = shell.anchors.length;
  metricRStar.textContent = (sumR / n).toFixed(3) + " R";
  metricBeta.textContent = (sumBeta / n).toFixed(1) + "°";
  metricNoise.textContent = ((noiseCount / n) * 100).toFixed(0) + "%";
  metricAnchors.textContent = n;

  if (!shell.anchors.some(a => a.id === g_selectedAnchor.id)) {
    g_selectedAnchor = shell.anchors[0];
  }

  document.getElementById("radar-anchor-label").textContent = `Anchor #${g_selectedAnchor.id} Radar`;
  document.getElementById("radar-metric-rho").textContent = `r*=${g_selectedAnchor.rStar.toFixed(3)}R`;

  updateThreeActiveShell();
  render2DMap();
  renderPolarRadar(g_selectedAnchor);
}

slider.addEventListener("input", (e) => {
  g_currentShellIndex = parseInt(e.target.value, 10);
  updateDashboard();
});

document.getElementById("btn-prev").addEventListener("click", () => {
  if (g_currentShellIndex > 0) {
    g_currentShellIndex--;
    updateDashboard();
  }
});

document.getElementById("btn-next").addEventListener("click", () => {
  if (g_currentShellIndex < g_shellsData.length - 1) {
    g_currentShellIndex++;
    updateDashboard();
  }
});

const btnPlay = document.getElementById("btn-play");
btnPlay.addEventListener("click", () => {
  if (g_autoSweepTimer) {
    clearInterval(g_autoSweepTimer);
    g_autoSweepTimer = null;
    btnPlay.textContent = "▶ Auto-Sweep";
  } else {
    btnPlay.textContent = "⏸ Pause Sweep";
    g_autoSweepTimer = setInterval(() => {
      g_currentShellIndex = (g_currentShellIndex + 1) % g_shellsData.length;
      updateDashboard();
    }, 1200);
  }
});

document.getElementById("btn-toggle-labels").addEventListener("click", () => {
  g_showLabels = !g_showLabels;
  render2DMap();
});

// Light / dark theme toggle: swap the token set, then redraw everything painted from JS.
const themeToggle = document.getElementById("theme-toggle");
function syncThemeToggle() {
  const isLight = document.documentElement.getAttribute("data-theme") === "light";
  themeToggle.textContent = isLight ? "Dark" : "Light";
  themeToggle.title = isLight ? "Switch to dark theme" : "Switch to light theme";
}
themeToggle.addEventListener("click", () => {
  const next = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", next);
  try { localStorage.setItem("nosp-theme", next); } catch (e) {}
  syncThemeToggle();
  if (scene) {
    scene.background = new THREE.Color(cssVar("--scene-bg"));
    buildOnionShells();
  }
  updateDashboard();
});
syncThemeToggle();

function initApp() {
  slider.max = g_shellsData.length - 1;
  initThree();
  updateDashboard();
  const totalAnchors = g_shellsData.reduce((acc, s) => acc + s.anchors.length, 0);
  const hud = document.getElementById("hud-stats");
  if (hud) hud.textContent = `Showing ${g_shellsData.length} Concentric Layers (${totalAnchors} Anchors)`;
}

if (document.readyState === "loading") {
  window.addEventListener("DOMContentLoaded", initApp);
} else {
  initApp();
}
