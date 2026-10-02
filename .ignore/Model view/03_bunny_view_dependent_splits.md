# Panel ③ — "different slices example" (Stanford Bunny Splits)

> **Source:** separate image 3 / bottom-right region of `Untitled.png` (≈ x 1350–2664, y 750–1830)
> **Focus:** this panel only. It shows that one mesh admits several valid partitions, which is the motivation for view-dependent splitting.
> **Note:** the separate image 3 shows **only the renders and color swatches**; its legend text is black-on-black and invisible. The title and legend text below come from the composite `Untitled.png` (flattened on white).

> **Intent status: ✅ Authoritative.** The concept (one mesh, several valid splits, the best one depending on the view) is the author's intent. Where §3 lists a labeling error, the **correction** is the intent. The bunny is the project's real target mesh (§5). See [design_intent.md](../design_intent.md).

---

## 1. Element Inventory (Exactly as Drawn)

### 1.1 Frame and titles
- **Tab header** above the frame: `different slices example`.
- **Headline** inside the frame: `Same mesh + Same split algorithm = Three different valid splits`.

### 1.2 Left render — Split A
- The **Stanford Bunny** as a glowing **wireframe mesh** (quad-dominant tessellation), facing **left** (head and ears at the left, tail at the right), inside a **perspective 3D bounding box**.
- A **green, semi-transparent horizontal plane** spans the full box, slightly **below the vertical midpoint**, cutting the bunny around the chest/neck line.
- **Above the plane** (box region + mesh): **orange**. This includes the ears, head, and upper back.
- **Below the plane:** **blue**. This includes the front paws, haunches, and belly.
- Box edges carry the same color as the region they bound (orange top half, blue bottom half).
- **Legend** under the render:
  - `Split A: X-axis`
  - 🟩 `Splitting plane (XY plane, horizontal)`
  - 🟧 `Sub-bounding box 1 (top)`
  - 🟦 `Sub-bounding box 2 (bottom)`

### 1.3 Right render — Split B
- The same bunny, same pose, same box.
- A **red, semi-transparent vertical plane** perpendicular to the bunny's facing direction, placed **left of center** (about 40% from the left), cutting through the base of the ears and the shoulder.
- **Left of the plane:** **blue**. This includes the face, ears, and front paws.
- **Right of the plane:** **orange**. This includes the body, haunch, and tail.
- **Legend:**
  - `Split B: Y-axis`
  - 🟥 `Splitting plane (YZ plane, vertical)`
  - 🟦 `Sub-bounding box 1 (left)`
  - 🟧 `Sub-bounding box 2 (right)`

### 1.4 Color semantics
| Color | Split A | Split B |
|---|---|---|
| Plane color | green | red |
| Orange | sub-box 1 (top) | sub-box 2 (right) |
| Blue | sub-box 2 (bottom) | sub-box 1 (left) |

Orange and blue swap their *index* between the two splits, but **orange always marks the larger/rear-upper part of the body**.

---

## 2. Interpretation

- **The core NOSP claim in one picture:** with the mesh fixed and the algorithm fixed, the *choice* of plane changes the partition, and both partitions are geometrically valid.
- **Pairing with camera motion** (from `nosp_architecture_model_view.md` §3.3):
  - **Split A (horizontal)** suits a camera moving **vertically** (pitch changes): one half can be culled from above or below.
  - **Split B (vertical)** suits a camera moving **laterally** (orbiting around the side): the left or right half can be culled.
- **Non-midpoint planes:** neither plane sits at the box center. That illustrates the **continuous offset `t`**, not just a choice of axis.

---

## 3. Errors & Inconsistencies in the Panel (Should Be Fixed)

| # | Issue | Detail | Suggested fix |
|---|---|---|---|
| 1 | **"Three" vs. two** | The headline promises three splits; only two are drawn | Add a third split (the depth axis, a front/back cut) or change the headline to "Two" |
| 2 | **Axis label ≠ plane label (Split A)** | "X-axis" with an "XY plane, horizontal". An XY plane has normal **Z**; a split *along X* produces a **YZ** plane (vertical) | In a Y-up frame (Raylib): label it "Y-axis · XZ plane (horizontal)" |
| 3 | **Axis label ≠ plane label (Split B)** | "Y-axis" with a "YZ plane, vertical". A YZ plane has normal **X** | Label it "X-axis · YZ plane (vertical)" |
| 4 | **Convention unstated** | Neither Y-up nor Z-up is declared. Under Z-up, "horizontal" = XY, which may be the origin of #2 | Add a small axis gizmo to the render; NOSP code uses Raylib **Y-up** |
| 5 | **Child boxes are not tight** | Each sub-box is drawn as the parent box cut in two. The spec (`MeshSplitter`) recomputes **tight child AABBs** around the triangles assigned to each side | Optionally draw the tight child AABBs as thinner inner wireframes, since tightness is where culling gains come from |
| 6 | **Triangle assignment unclear** | The coloring follows the plane exactly, as if triangles were clipped. The spec assigns whole triangles by centroid, with clipping only as an optional mode | Caption it "(coloring by plane side; the spec assigns by triangle centroid)" |

The same plane-naming slip (#2) appears in `.ignore/nosp_architecture_model_view.md` §3.3 ("XY Plane" for the horizontal cut) and should be corrected there too (`spec-contract-reconciliation`).

---

## 4. Mapping to NOSP Tasks (`.ignore/todo/todo.md`)

| Drawn element | Task id(s) |
|---|---|
| Plane through bounding box at offset t | `mesh-slicing-engine` → `plane-equation-definition` |
| Orange/blue sub-boxes | `sub-aabb-bounds-computation` |
| "Different valid splits" | `optimal-slice-evaluator` → `full-cost-vector-export`, near-tie flag; `cost-aware-loss` |
| Colored plane overlay | `partition-gizmo-visualizer` → `slice-plane-drawer`, `ground-truth-overlay` |

## 5. The Actual Bunny Asset

| Property | Value |
|---|---|
| Source | <https://graphics.stanford.edu/~mdfisher/Data/Meshes/bunny.obj> (Matthew Fisher's decimated copy of the Stanford scan) |
| Local path | `external/3d/bunny.obj.txt` (`.txt` because the repository's `.gitignore` ignores `*.obj`) |
| Geometry | 2,503 vertices · 4,968 triangles · positions only (no normals or UVs) |
| Up axis | **+Y**. With this frame, Split A = **XZ plane (normal +Y)** and Split B = **YZ plane (normal +X)**; head-to-tail runs along X (the longest horizontal extent, 0.155) |
| Bounds | extents 0.1552 × 0.1537 × 0.1204; center (−0.0168, 0.1102, −0.0015); bounding radius 0.1247 |

The render in this panel is an illustration; its wireframe is a quad-dominant remesh and does **not** show this asset's actual triangle tessellation.

## 6. Alt Text

> Two renders of the wireframe Stanford Bunny inside the same bounding box, titled "Same mesh + Same split algorithm = Three different valid splits". Left: a green horizontal plane splits the box into an orange top part and a blue bottom part. Right: a red vertical plane splits it into a blue left part (head) and an orange right part (body). Only two of the three promised splits are shown.
