# Panel ② — Orbit Camera Rig & Viewpoint Sampling

> **Source:** separate image 2 / top-right region of `Untitled.png` (≈ x 1260–2690, y 24–736)
> **Focus:** this panel only. It shows where the per-view data comes from: cameras placed on a sphere around the object.

---

## 0. Intent Status: ⚠ Concept Kept, Sampling Layout Superseded

This panel is the **one exception** to "the figure is the design intent" ([design_intent.md](../design_intent.md) §2). The drawing below is preserved as a historical sketch; NOSP has **upgraded the viewpoint layout to a better method**.

| Aspect | As drawn (sketch) | **As implemented (intended)** |
|---|---|---|
| Where the ✕ viewpoints go | On discrete latitude rings plus the two poles | **Fibonacci sphere lattice**: `θ_i = arccos(1 − (2i+1)/N)`, `φ_i = π(1+√5)·i` |
| Refinement | None | **50–100 annealed repulsion steps** (Thomson/Tammes) to maximize the minimum spacing |
| Why the upgrade | Latitude grids over-sample the poles and put points on circular paths, so a network can overfit the rings | Near-uniform area per sample; non-collinear, so the network must interpolate in every direction |
| Count | ≈ 12 drawn for illustration | N = 64–4096 |
| Spec | — | `.ignore/Camera sampling/camera_viewpoint_sampling.md` §2–§3 |

**Still authoritative from this panel:** one bounding sphere around the object; every camera aims at the object's center; viewpoints cover both hemispheres and the poles; **metrics are collected at every viewpoint** to choose that view's optimal partition (the caption). The **rings survive in a different role**: as continuous *orbit paths* for trajectory replay and Model 2 training, not as the sampled viewpoint set.

Read §3 (the discrepancy table) with this in mind: the "Sampling pattern" row is **resolved in favor of the spec**.

---

## 1. Element Inventory (Exactly as Drawn)

### 1.1 Caption (top-left, boxed)
> `collects metrics and data from each view and figures out a optimal spatial partitioning for that view`

(Verbatim, including "a optimal".)

### 1.2 The sphere (center)
- **Black outline circle**: the orbit sphere's silhouette.
- **Black equator ellipse**, through the middle of the sphere.
- **Two red ellipses** in the upper hemisphere: latitude rings above the equator. The upper one is smaller.
- **Two green ellipses** in the lower hemisphere: latitude rings below the equator, mirroring the red ones.
- **Blue straight lines** all crossing at the sphere's center: one **vertical** (pole to pole), one **horizontal**, and **two diagonals**, forming a radial star. They read as the coordinate axes / lines of sight through the target center.

### 1.3 The object
- A **grey shaded cube**, drawn in isometric view, at the center of the sphere, partially occluding the equator and the rings behind it. The blue lines pass through it.

### 1.4 Viewpoint markers
- **Dark-red "✕" marks** (≈ 12) placed **on the rings and at the poles**:
  - top pole; bottom pole
  - left and right ends of the upper red ring and of the lower red ring
  - left and right ends of the black equator
  - left and right ends of the green rings (including one at the lower-left of the bottom green ring)
  - two on the front face of the cube along the vertical blue line. These are front-facing viewpoints projected onto the drawing plane, not points on the cube.

### 1.5 Cameras
- **Two photographic security-camera icons**: top-left (lens pointing right/down toward the sphere) and top-right (lens pointing left/down).
- Each camera has a **dark-red wire** (an L-shaped polyline) running from its mount to a ✕ on the **upper red ring**: the left camera to the ring's left ✕, the right camera to the ring's right ✕.
- **Meaning:** the camera "occupies" that viewpoint; the cameras are illustrations of what sits at each ✕.

### 1.6 Legend (right, boxed, title `legend` in bold italic underline)

| Swatch | Label |
|---|---|
| dark-red ✕ | `camera view point` |
| grey cube | `3d object` |
| miniature sphere with red/black/green rings and blue axes | `camera path orbit` |
| security camera | `camera` |

---

## 2. Interpretation

1. A **3D object** sits at the center of a **bounding sphere**.
2. **Camera viewpoints (✕)** are distributed **over the whole sphere**: both poles, the equator, and rings in both hemispheres. Every camera looks **inward at the center** (implied by the blue radial lines and the camera orientation).
3. The **rings are the "camera path orbit"**: cameras can travel along latitude circles, so the sampled ✕ points double as **positions on continuous trajectories** (useful for Model 2's trajectory memorization and for smoothness).
4. At **each viewpoint** the system **measures** (rays, traversal, overdraw) and determines **that view's optimal partition**: the caption is a one-line description of the ground-truth generation loop.
5. **Color coding of rings:** red = upper hemisphere, black = equator, green = lower hemisphere. This is purely a hemisphere cue, not a data class.

---

## 3. Discrepancies & Ambiguities vs. NOSP Specs

| Item | In the drawing | In the specs | Note |
|---|---|---|---|
| Sampling pattern | ✕ on **discrete latitude rings** (a lat/long grid) | **Fibonacci lattice + repulsion relaxation** (`camera_viewpoint_sampling.md`) | ✅ **Resolved:** the spec's method is the intended one; the rings are superseded (§0). |
| Pole axis | Vertical in the image | Arch formula puts the poles on ±Z; Raylib is Y-up | Matches Y-up if "vertical" = Y; see `spec-contract-reconciliation` → `quaternion-convention`. |
| Object | Cube | Stanford Bunny (panel ③) | The cube is a neutral placeholder; the real target is `external/3d/bunny.obj.txt`. |
| Camera distance | Every ✕ is on one sphere | `R_orbit = R × distanceMultiplier` (1.5–2.0) | ✅ Consistent: single radius |
| Only 2 cameras drawn | Illustrative | N = 64–4096 viewpoints | The cameras are examples, not the count. |
| "metrics and data" | Unspecified | `Ct·boxTests + Ci·triTests` (+ auxiliary terms) | The caption doesn't name the metric. |

---

## 4. Mapping to NOSP Tasks (`.ignore/todo/todo.md`)

| Drawn element | Task id(s) |
|---|---|
| Sphere fit around object | `camera-orbit-generator` → `bounding-sphere-fit` |
| ✕ distribution | `fibonacci-sphere-sampler`, `repulsion-relaxation-optimizer` |
| Rings as paths | `camera-orbit-generator` → `trajectory-mode` |
| Camera looking at center | `raylib-camera-builder`, `pole-safe-up-vector` |
| Caption "collects metrics … optimal partitioning" | `viewpoint-metric-profiler`, `optimal-slice-evaluator` |
| Legend's 2D view of viewpoints (conceptually) | `viewpoint-coverage-radar` |

## 5. Alt Text

> A grey cube sits at the center of a sphere whose latitude rings are drawn in red (upper hemisphere), black (equator), and green (lower hemisphere), with blue axes through the center. Dark-red ✕ marks on the rings and poles are camera viewpoints; two security cameras are wired to viewpoints on the upper ring. The caption reads: "collects metrics and data from each view and figures out a optimal spatial partitioning for that view."
