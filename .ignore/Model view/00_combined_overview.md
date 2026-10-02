# Combined Figure — `Untitled.png` (NOSP Model / View Overview)

> **File:** `Untitled.png` · 2710 × 1837 px · RGBA · stored in the COMP490 repository at `COMP490/model view/Untitled.png` (not copied into NOSP)
> **Scope of this document:** the *composite* figure only: its layout, how the four panels relate, and the properties of the file itself. Each panel has its own document with the full details:
>
> | Panel | Region in `Untitled.png` (x, y px, approx.) | Detail document |
> |---|---|---|
> | ① Pipeline: baseline vs. our solution → compare | top-left, x 30–1230, y 20–1230 | [01_pipeline_baseline_vs_solution.md](01_pipeline_baseline_vs_solution.md) |
> | ② Orbit camera rig & viewpoint sampling | top-right, x 1260–2690, y 24–736 | [02_orbit_camera_viewpoint_sampling.md](02_orbit_camera_viewpoint_sampling.md) |
> | ③ "Different slices example" (Stanford Bunny) | bottom-right, x 1350–2664, y 750–1830 | [03_bunny_view_dependent_splits.md](03_bunny_view_dependent_splits.md) |
> | ④ Model 2 vs. Model 1 | bottom-left, x 16–1144, y 1260–1780 | [04_model1_vs_model2.md](04_model1_vs_model2.md) |

---

## 0. Status: This Figure Is the Author's Design Intent

**This figure and the five description documents are the authoritative statement of what NOSP is meant to do.** Specifications, plans, and code in this repository must stay consistent with them. Canonical record: [design_intent.md](../design_intent.md).

| Panel | Intent status |
|---|---|
| ① Pipeline | ✅ Authoritative |
| ② Orbit camera rig | ⚠ **Concept authoritative; viewpoint layout superseded.** The latitude-ring ✕ pattern was upgraded to a **Fibonacci lattice + repulsion relaxation**. See [02](02_orbit_camera_viewpoint_sampling.md) §0. |
| ③ Bunny splits | ✅ Authoritative (with the label corrections listed in [03](03_bunny_view_dependent_splits.md) §3) |
| ④ Model 2 vs. Model 1 | ✅ Authoritative |

**Precedence:** concept and flow in a panel > a conflicting spec. A correction flagged in a description document > the drawing slip it corrects. Specs fill in details the figure leaves open (metrics, tensor shapes, ranges).

**Target mesh:** the bunny shown in ③ is the actual project asset, taken from <https://graphics.stanford.edu/~mdfisher/Data/Meshes/bunny.obj> and stored at `external/3d/bunny.obj.txt` (details in [03](03_bunny_view_dependent_splits.md) §5).

---

## 1. File Properties (Important for Reuse)

- **Transparent background.** About 79% of the pixels (3,935,471 of 4,785,672) have alpha = 0. All line art and most text are **black strokes on transparency**.
  - On a dark viewer (VS Code dark theme, GitHub dark mode, dark slide templates) **the boxes, arrows, and text disappear**. Only the colored elements stay visible: green/blue port circles, red/green orbit rings, camera photos, bunny renders, and dark-red goal callouts.
  - **Recommendation:** export a flattened copy on a white background before embedding the figure anywhere (`Untitled_white.png`).
- The panels are composited at different native scales: ① and ④ are hand-drawn (Paint-style) line art, ② mixes line art with photographic camera icons, and ③ is a glowing 3D render on a black plate.

---

## 2. Layout (Reading Order)

```
┌──────────────────────────────┬─────────────────────────────────────────────┐
│ ① system spatial partitioning│ ② orbit sphere + cameras + legend          │
│    (baseline)   ●───────●    │    "collects metrics and data from each     │
│                     compare  │     view and figures out a optimal spatial  │
│ ① our solution           ●   │     partitioning for that view"             │
│    3d object → slice1..n →   │                                             │
│    train models → inference  ├─────────────────────────────────────────────┤
│    → test               ●────┤ ③ "different slices example"               │
├──────────────────────────────┤    Bunny: Split A (horizontal, green)       │
│ ④ model 2      │ model 1     │           Split B (vertical, red)           │
│   NN → split   │ NN → split  │                                             │
└──────────────────────────────┴─────────────────────────────────────────────┘
```

The figure reads as one narrative:

1. **Left column = the *what*.** ① defines the experiment: a classical one-slice pipeline vs. the NOSP pipeline, both ending in `test` and feeding `compare`. ④ zooms into the "train models / inference" step of ① and shows the two network variants.
2. **Right column = the *why/how* of the data.** ② explains where the *n* slices of ① come from (one per camera viewpoint on an orbit sphere). ③ shows why one slice per view is needed: the same mesh admits different valid splits, and the best one depends on the view.

There are **no drawn connectors between panels**. The links are implied by shared vocabulary: "slice" (①, ③), "camera view point" (①, ②, ④), and "inferred spatial split" (④ ↔ the slices in ①/③).

---

## 3. Cross-Panel Consistency Notes

| Concept | ① | ② | ③ | ④ | Consistent? |
|---|---|---|---|---|---|
| Input object | "3d object" box | grey cube | Stanford Bunny | — | ⚠ The cube in ② and the bunny in ③ are different stand-ins for the same "3d object" |
| One split per view | "1 slice for each camera view point" | "optimal spatial partitioning for that view" | two alternative splits shown | "inferred spatial split" | ✅ |
| Number of example splits | — | — | Title says **"Three"**, but **two** are drawn | — | ❌ See doc 03 |
| Model order | — | — | — | Model **2** drawn left, Model **1** right | ⚠ The order is reversed from reading convention |

---

## 4. One-Paragraph Alt Text

> A four-panel overview of Neural Optimal Spatial Partitioning. Top-left: a baseline pipeline (3D object → one slice → test) and the proposed pipeline (3D object → n slices, one per camera viewpoint → train models → inference → test) both feed a "compare" block. Top-right: cameras on an orbit sphere around a cube; each red ✕ is a camera viewpoint where metrics are collected to find that view's optimal partition. Bottom-right: the Stanford Bunny split two ways, once by a horizontal plane (top/bottom boxes) and once by a vertical plane (left/right boxes), showing that the same mesh has several valid splits. Bottom-left: Model 2 (an overfit lookup table that may also fill in missing views) and Model 1 (generalizes to any view) both map a camera pose to an inferred spatial split.
