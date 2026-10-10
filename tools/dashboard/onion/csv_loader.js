// anchors.csv loader: groups anchors by orbit radius into shells.

// ------------------------------------------------------------------------
// CSV File Loader for Custom Runs
// ------------------------------------------------------------------------
document.getElementById("file-input").addEventListener("change", (e) => {
  const file = e.target.files[0];
  if (!file) return;

  const reader = new FileReader();
  reader.onload = (evt) => {
    parseCustomCsv(evt.target.result);
  };
  reader.readAsText(file);
});

function parseCustomCsv(csvText) {
  const lines = csvText.trim().split("\n");
  if (lines.length < 2) return;

  // Group anchors by orbit_radius_R to form onion shells
  const shellMap = new Map();
  for (let i = 1; i < lines.length; ++i) {
    const parts = lines[i].split(",");
    if (parts.length < 5) continue;
    const id = parseInt(parts[0], 10);
    const az = parseFloat(parts[1]);
    const el = parseFloat(parts[2]);
    const orbitR = parseFloat(parts[3]);
    const rStar = parseFloat(parts[4]);
    const betaStar = parseFloat(parts[5] || 0);
    const noiseFloor = parseFloat(parts[6] || 0);
    const noiseLimited = (parseInt(parts[7] || 0, 10) === 1);

    const key = orbitR.toFixed(3);
    if (!shellMap.has(key)) {
      shellMap.set(key, {
        scale: 1.0,
        radiusStr: `${key} R₀`,
        orbitR: orbitR,
        anchors: []
      });
    }
    shellMap.get(key).anchors.push({ id, az, el, rStar, betaStar, noiseFloor, noiseLimited });
  }

  if (shellMap.size > 0) {
    const sortedShells = Array.from(shellMap.values()).sort((a, b) => a.orbitR - b.orbitR);
    const minR = sortedShells[0].orbitR;
    sortedShells.forEach(s => {
      s.scale = s.orbitR / minR;
    });
    g_shellsData = sortedShells;
    slider.max = g_shellsData.length - 1;
    g_currentShellIndex = 0;
    buildOnionShells();
    updateDashboard();
  }
}
