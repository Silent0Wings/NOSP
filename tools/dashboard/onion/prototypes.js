// kNN prototype overlay: loads the prototypes CSV written by
//   nosp_knn_prototype condense --prototypes-csv C.csv
// (columns proto,record_id,bin,axis,offset_index,ux,uy,uz,log_r,unremovable) and draws, on one
// sphere in the 3D onion view, the prototypes as points coloured by plane bin plus the Voronoi
// cells approximated by colouring a fine sphere mesh with its nearest prototype (by direction;
// log_r is not part of the cell colouring). Self-contained: no files or libraries beyond the
// Three.js already loaded by the page. Loaded after scene3d.js (needs the global `scene`).

const PROTO_SPHERE_RADIUS = 4.0;   // inside the innermost shell (5.0 * scale >= 5.0)
const PROTO_MESH_DETAIL = 24;      // icosahedron subdivision: 20 * 25^2 = 12500 faces
const PROTO_NO_BIN = 65535;

let g_protoGroup = null;
let g_protoData = [];
let g_protoVoronoiOn = true;

// Splits the CSV into prototype records; throws Error with a readable message on a bad header or row.
function parsePrototypeCsv(text) {
  const lines = text.split(/\r?\n/).filter(l => l.trim().length > 0);
  if (lines.length < 2) throw new Error("no data rows");
  const head = lines[0].split(",").map(h => h.trim());
  const col = {};
  ["proto", "bin", "ux", "uy", "uz", "log_r"].forEach(name => {
    col[name] = head.indexOf(name);
    if (col[name] < 0) throw new Error("missing column " + name);
  });
  const unremIdx = head.indexOf("unremovable");
  const out = [];
  for (let i = 1; i < lines.length; ++i) {
    const p = lines[i].split(",");
    const ux = parseFloat(p[col.ux]), uy = parseFloat(p[col.uy]), uz = parseFloat(p[col.uz]);
    const len = Math.hypot(ux, uy, uz);
    if (!(len > 0) || !isFinite(len)) throw new Error("row " + i + ": bad direction");
    out.push({
      id: parseInt(p[col.proto], 10),
      bin: parseInt(p[col.bin], 10),
      u: [ux / len, uy / len, uz / len],
      logR: parseFloat(p[col.log_r]),
      unremovable: unremIdx >= 0 && parseInt(p[unremIdx], 10) === 1
    });
  }
  return out;
}

// Golden-ratio hue per plane bin so neighbouring bin ids get distinct colours; no bin = grey.
function protoBinColor(bin) {
  if (bin === PROTO_NO_BIN || !(bin >= 0)) return [0.5, 0.5, 0.5];
  const h = (bin * 0.6180339887) % 1;
  const s = 0.65, l = 0.5;
  const f = (n) => {
    const k = (n + h * 12) % 12;
    return l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1));
  };
  return [f(0), f(8), f(4)];
}

// Index of the prototype with the largest dot product with the unit vector (x, y, z).
function nearestPrototype(protos, x, y, z) {
  let best = 0, bestDot = -Infinity;
  for (let i = 0; i < protos.length; ++i) {
    const u = protos[i].u;
    const d = u[0] * x + u[1] * y + u[2] * z;
    if (d > bestDot) { bestDot = d; best = i; }
  }
  return best;
}

function clearPrototypeOverlay() {
  if (!g_protoGroup) return;
  if (typeof scene !== "undefined" && scene) scene.remove(g_protoGroup);
  g_protoGroup.traverse(o => {
    if (o.geometry) o.geometry.dispose();
    if (o.material) o.material.dispose();
  });
  g_protoGroup = null;
}

function buildPrototypeOverlay(protos) {
  clearPrototypeOverlay();
  g_protoData = protos;
  g_protoGroup = new THREE.Group();

  // Voronoi cells: colour every face of a fine sphere by the prototype nearest its centroid.
  const geo = new THREE.IcosahedronGeometry(PROTO_SPHERE_RADIUS, PROTO_MESH_DETAIL);
  const pos = geo.attributes.position;
  const colors = new Float32Array(pos.count * 3);
  for (let f = 0; f + 2 < pos.count; f += 3) {
    let cx = 0, cy = 0, cz = 0;
    for (let v = 0; v < 3; ++v) {
      cx += pos.getX(f + v); cy += pos.getY(f + v); cz += pos.getZ(f + v);
    }
    const len = Math.hypot(cx, cy, cz) || 1;
    const rgb = protoBinColor(protos[nearestPrototype(protos, cx / len, cy / len, cz / len)].bin);
    for (let v = 0; v < 3; ++v) {
      colors[(f + v) * 3] = rgb[0]; colors[(f + v) * 3 + 1] = rgb[1]; colors[(f + v) * 3 + 2] = rgb[2];
    }
  }
  geo.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  const cells = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({
    vertexColors: true, transparent: true, opacity: 0.45, side: THREE.DoubleSide, depthWrite: false
  }));
  cells.name = "proto-cells";
  cells.visible = g_protoVoronoiOn;
  g_protoGroup.add(cells);

  // Prototype points (unremovable ones larger), same colour as their cell.
  protos.forEach(p => {
    const rgb = protoBinColor(p.bin);
    const r = PROTO_SPHERE_RADIUS * 1.01;
    const m = new THREE.Mesh(
      new THREE.SphereGeometry(p.unremovable ? 0.14 : 0.09, 10, 10),
      new THREE.MeshBasicMaterial({ color: new THREE.Color(rgb[0], rgb[1], rgb[2]) }));
    m.position.set(p.u[0] * r, p.u[1] * r, p.u[2] * r);
    m.userData = { prototype: p };
    g_protoGroup.add(m);
  });

  scene.add(g_protoGroup);
}

function setPrototypeStatus(text, isError) {
  const el = document.getElementById("proto-status");
  if (!el) return;
  el.textContent = text;
  el.style.color = isError ? "var(--accent-rose)" : "";
}

function loadPrototypeText(text) {
  try {
    const protos = parsePrototypeCsv(text);
    if (typeof scene === "undefined" || !scene) throw new Error("3D scene not ready");
    buildPrototypeOverlay(protos);
    const bins = new Set(protos.map(p => p.bin)).size;
    setPrototypeStatus(protos.length + " prototypes, " + bins + " bins", false);
    const btn = document.getElementById("btn-proto-cells");
    if (btn) btn.style.display = "";
  } catch (err) {
    setPrototypeStatus("prototypes: " + err.message, true);
  }
}

if (typeof document !== "undefined") {
  const protoInput = document.getElementById("proto-input");
  if (protoInput) {
    protoInput.addEventListener("change", (e) => {
      const file = e.target.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = (evt) => loadPrototypeText(evt.target.result);
      reader.readAsText(file);
    });
  }
  const protoBtn = document.getElementById("btn-proto-cells");
  if (protoBtn) {
    protoBtn.addEventListener("click", () => {
      g_protoVoronoiOn = !g_protoVoronoiOn;
      if (g_protoGroup) {
        const cells = g_protoGroup.getObjectByName("proto-cells");
        if (cells) cells.visible = g_protoVoronoiOn;
      }
    });
  }
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { parsePrototypeCsv, protoBinColor, nearestPrototype };
}
