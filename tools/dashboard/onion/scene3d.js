// Three.js 3D onion shells: scene, anchors, hover highlight, tooltip.

// ------------------------------------------------------------------------
// Three.js 3D Onion Shell Visualizer
// ------------------------------------------------------------------------
let scene, camera, renderer, controls;
let shellMeshes = [];
let anchorObjects = [];
let highlightGroup, highlightRing, pulseSphere, highlightSightLine;
let g_hoveredAnchor = null;
const raycaster = new THREE.Raycaster();
const mouseVec = new THREE.Vector2();
const threeContainer = document.getElementById("three-viewport");

function initThree() {
  scene = new THREE.Scene();
  scene.background = new THREE.Color(cssVar("--scene-bg"));

  camera = new THREE.PerspectiveCamera(45, threeContainer.clientWidth / threeContainer.clientHeight, 0.1, 1000);
  camera.position.set(18, 14, 22);

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setSize(threeContainer.clientWidth, threeContainer.clientHeight);
  renderer.setPixelRatio(window.devicePixelRatio);
  threeContainer.appendChild(renderer.domElement);

  controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.05;

  // Lights
  const ambientLight = new THREE.AmbientLight(0xffffff, 0.7);
  scene.add(ambientLight);
  const dirLight = new THREE.DirectionalLight(0x38bdf8, 1.2);
  dirLight.position.set(20, 30, 20);
  scene.add(dirLight);

  // Center Object Bounding Box wireframe (representing mesh bounds)
  const boxGeo = new THREE.BoxGeometry(2, 2, 2);
  const boxEdges = new THREE.EdgesGeometry(boxGeo);
  const boxMat = new THREE.LineBasicMaterial({ color: 0x38bdf8, linewidth: 2 });
  const centerCube = new THREE.LineSegments(boxEdges, boxMat);
  scene.add(centerCube);

  // Center object glow core
  const coreGeo = new THREE.SphereGeometry(0.8, 16, 16);
  const coreMat = new THREE.MeshBasicMaterial({ color: 0x10b981, wireframe: true });
  scene.add(new THREE.Mesh(coreGeo, coreMat));

  // 3D Anchor Hover Highlight Group (Beacon ring + pulsing halo)
  highlightGroup = new THREE.Group();
  highlightGroup.visible = false;
  scene.add(highlightGroup);

  const reticleGeo = new THREE.RingGeometry(0.4, 0.65, 32);
  const reticleMat = new THREE.MeshBasicMaterial({
    color: 0x38bdf8,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.95
  });
  highlightRing = new THREE.Mesh(reticleGeo, reticleMat);
  highlightGroup.add(highlightRing);

  const pulseGeo = new THREE.SphereGeometry(0.7, 16, 16);
  const pulseMat = new THREE.MeshBasicMaterial({
    color: 0x38bdf8,
    wireframe: true,
    transparent: true,
    opacity: 0.45
  });
  pulseSphere = new THREE.Mesh(pulseGeo, pulseMat);
  highlightGroup.add(pulseSphere);

  // Sightline ray from center origin to hovered anchor
  const lineGeo = new THREE.BufferGeometry().setFromPoints([
    new THREE.Vector3(0, 0, 0),
    new THREE.Vector3(0, 0, 0)
  ]);
  const lineMat = new THREE.LineDashedMaterial({
    color: 0x38bdf8,
    dashSize: 0.5,
    gapSize: 0.25,
    transparent: true,
    opacity: 0.85
  });
  highlightSightLine = new THREE.Line(lineGeo, lineMat);
  highlightSightLine.computeLineDistances();
  scene.add(highlightSightLine);
  highlightSightLine.visible = false;

  buildOnionShells();

  window.addEventListener("resize", onWindowResize);
  setupThreeViewportEvents();
  animate();
}

function buildOnionShells() {
  // Clear previous
  shellMeshes.forEach(m => scene.remove(m));
  anchorObjects.forEach(m => scene.remove(m));
  shellMeshes = [];
  anchorObjects = [];

  const baseR = 5.0;

  g_shellsData.forEach((shell, sIdx) => {
    const shellR = baseR * shell.scale;

    // Translucent sphere mesh
    const sphereGeo = new THREE.SphereGeometry(shellR, 32, 24);
    const isActive = (sIdx === g_currentShellIndex);

    const sphereMat = new THREE.MeshPhongMaterial({
      color: new THREE.Color(cssVar(isActive ? "--accent" : "--scene-shell-idle")),
      transparent: true,
      opacity: isActive ? 0.22 : 0.06,
      wireframe: false,
      side: THREE.DoubleSide
    });
    const shellMesh = new THREE.Mesh(sphereGeo, sphereMat);
    scene.add(shellMesh);
    shellMeshes.push(shellMesh);

    // Latitude / Longitude wireframe rings
    const wireGeo = new THREE.WireframeGeometry(sphereGeo);
    const wireMat = new THREE.LineBasicMaterial({
      color: new THREE.Color(cssVar(isActive ? "--accent" : "--scene-wire-idle")),
      transparent: true,
      opacity: isActive ? 0.35 : 0.12
    });
    const wireLines = new THREE.LineSegments(wireGeo, wireMat);
    shellMesh.add(wireLines);

    // Add 3D camera anchor points on this shell
    shell.anchors.forEach(a => {
      const azRad = THREE.MathUtils.degToRad(a.az);
      const elRad = THREE.MathUtils.degToRad(a.el);

      // Convert spherical to Cartesian
      const x = shellR * Math.cos(elRad) * Math.sin(azRad);
      const y = shellR * Math.sin(elRad);
      const z = shellR * Math.cos(elRad) * Math.cos(azRad);

      const ptGeo = new THREE.SphereGeometry(isActive ? 0.35 : 0.20, 16, 16);
      const colorNorm = Math.min(1.0, a.rStar / 0.05);
      const rgb = viridis(colorNorm);
      const ptMat = new THREE.MeshStandardMaterial({
        color: new THREE.Color(`rgb(${rgb[0]},${rgb[1]},${rgb[2]})`),
        emissive: new THREE.Color(`rgb(${rgb[0]},${rgb[1]},${rgb[2]})`),
        emissiveIntensity: isActive ? 0.6 : 0.2
      });

      const ptMesh = new THREE.Mesh(ptGeo, ptMat);
      ptMesh.position.set(x, y, z);
      ptMesh.userData = { anchor: a, shellIndex: sIdx };
      scene.add(ptMesh);
      anchorObjects.push(ptMesh);
    });
  });
}

function updateThreeActiveShell() {
  const baseR = 5.0;
  shellMeshes.forEach((mesh, idx) => {
    const isActive = (idx === g_currentShellIndex);
    mesh.material.color.set(cssVar(isActive ? "--accent" : "--scene-shell-idle"));
    mesh.material.opacity = isActive ? 0.22 : 0.06;
  });

  anchorObjects.forEach(pt => {
    const isCurrentShell = (pt.userData.shellIndex === g_currentShellIndex);
    const isHovered = (g_hoveredAnchor && pt.userData.anchor.id === g_hoveredAnchor.id);
    if (isHovered) {
      pt.scale.setScalar(2.6);
      pt.material.emissive.setHex(0x38bdf8);
      pt.material.emissiveIntensity = 2.0;
    } else {
      pt.scale.setScalar(isCurrentShell ? 1.4 : 0.8);
      const colorNorm = Math.min(1.0, pt.userData.anchor.rStar / 0.05);
      const rgb = viridis(colorNorm);
      pt.material.emissive.set(new THREE.Color(`rgb(${rgb[0]},${rgb[1]},${rgb[2]})`));
      pt.material.emissiveIntensity = isCurrentShell ? 0.7 : 0.15;
    }
  });
}

function onWindowResize() {
  if (!camera || !renderer) return;
  camera.aspect = threeContainer.clientWidth / threeContainer.clientHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(threeContainer.clientWidth, threeContainer.clientHeight);
  render2DMap();
}

function animate() {
  requestAnimationFrame(animate);
  if (controls) controls.update();
  if (highlightRing && camera) {
    highlightRing.quaternion.copy(camera.quaternion);
  }
  if (pulseSphere) {
    const s = 1.0 + 0.18 * Math.sin(Date.now() * 0.007);
    pulseSphere.scale.setScalar(s);
  }
  if (renderer && scene && camera) renderer.render(scene, camera);
}

function setupThreeViewportEvents() {
  threeContainer.addEventListener("mousemove", (e) => {
    const rect = threeContainer.getBoundingClientRect();
    mouseVec.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    mouseVec.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

    raycaster.setFromCamera(mouseVec, camera);
    const intersects = raycaster.intersectObjects(anchorObjects);
    if (intersects.length > 0) {
      const hit = intersects[0].object;
      setHoveredAnchor(hit.userData.anchor, e.clientX, e.clientY);
    } else {
      if (g_hoveredAnchor) {
        setHoveredAnchor(null);
      }
    }
  });

  threeContainer.addEventListener("mouseleave", () => {
    setHoveredAnchor(null);
  });

  threeContainer.addEventListener("click", (e) => {
    const rect = threeContainer.getBoundingClientRect();
    mouseVec.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    mouseVec.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

    raycaster.setFromCamera(mouseVec, camera);
    const intersects = raycaster.intersectObjects(anchorObjects);
    if (intersects.length > 0) {
      const hit = intersects[0].object;
      g_selectedAnchor = hit.userData.anchor;
      if (hit.userData.shellIndex !== g_currentShellIndex) {
        g_currentShellIndex = hit.userData.shellIndex;
      }
      updateDashboard();
    }
  });
}

function setHoveredAnchor(anchor, clientX, clientY) {
  if (!anchor) {
    if (!g_hoveredAnchor) return;
    g_hoveredAnchor = null;
    if (highlightGroup) highlightGroup.visible = false;
    if (highlightSightLine) highlightSightLine.visible = false;
    const tt = document.getElementById("tooltip");
    if (tt) tt.style.display = "none";
    updateThreeActiveShell();
    render2DMap();
    return;
  }

  g_hoveredAnchor = anchor;

  // 1. Highlight in 3D scene (Scale up mesh, snap reticle beacon & sightline)
  let targetMesh = null;
  anchorObjects.forEach(pt => {
    const isCurrentShell = (pt.userData.shellIndex === g_currentShellIndex);
    if (pt.userData.anchor.id === anchor.id) {
      targetMesh = pt;
      pt.scale.setScalar(2.6);
      pt.material.emissive.setHex(0x38bdf8);
      pt.material.emissiveIntensity = 2.0;
    } else {
      pt.scale.setScalar(isCurrentShell ? 1.4 : 0.8);
      const colorNorm = Math.min(1.0, pt.userData.anchor.rStar / 0.05);
      const rgb = viridis(colorNorm);
      pt.material.emissive.set(new THREE.Color(`rgb(${rgb[0]},${rgb[1]},${rgb[2]})`));
      pt.material.emissiveIntensity = isCurrentShell ? 0.7 : 0.15;
    }
  });

  if (targetMesh && highlightGroup && highlightSightLine) {
    highlightGroup.position.copy(targetMesh.position);
    highlightGroup.visible = true;

    const positions = highlightSightLine.geometry.attributes.position;
    positions.setXYZ(0, 0, 0, 0);
    positions.setXYZ(1, targetMesh.position.x, targetMesh.position.y, targetMesh.position.z);
    positions.needsUpdate = true;
    highlightSightLine.computeLineDistances();
    highlightSightLine.visible = true;
  }

  // 2. Redraw 2D Map with highlighted anchor halo ring
  render2DMap();

  // 3. Update Floating Tooltip
  const tt = document.getElementById("tooltip");
  if (tt && clientX !== undefined && clientY !== undefined) {
    tt.style.display = "block";
    tt.style.left = `${clientX + 16}px`;
    tt.style.top = `${clientY - 20}px`;

    const rPercent = (anchor.rStar * 100).toFixed(1);
    let statusTag = "Fragile (Re-infer often)";
    let statusColor = "var(--accent-purple)";
    if (anchor.rStar >= 0.04) {
      statusTag = "Ultra-Stable (Aggressive Cache)";
      statusColor = "var(--accent-emerald)";
    } else if (anchor.rStar >= 0.01) {
      statusTag = "Moderate Stability";
      statusColor = "var(--accent)";
    }

    tt.innerHTML = `
      <h4>
        <span>Camera Anchor #${anchor.id}</span>
        <span style="color:${statusColor}; font-size:10px; font-weight:600;">${statusTag}</span>
      </h4>
      <div class="row"><span>Angles (Az / El):</span><strong>${anchor.az.toFixed(1)}° / ${anchor.el.toFixed(1)}°</strong></div>
      <div class="row"><span>Valid Radius r*:</span><strong>${anchor.rStar.toFixed(3)} R</strong></div>
      <div class="row"><span>Safe 3D Travel:</span><strong>~${rPercent}% of object size</strong></div>
      <div class="row"><span>Look Tilt Tolerance β*:</span><strong>${anchor.betaStar.toFixed(1)}°</strong></div>
      <div class="row"><span>Noise Floor:</span><strong>${anchor.noiseFloor !== undefined ? anchor.noiseFloor.toFixed(2) : "N/A"}</strong></div>
      <div class="human-note">
        💡 <strong>Plain English:</strong> Camera can move up to <strong>${rPercent}%</strong> of the object's radius before this viewpoint's spatial partition plane must be recomputed.
      </div>
    `;
  }
}
