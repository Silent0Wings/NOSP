# Panel ① — Pipeline: "system spatial partitioning" vs. "our solution" → "compare"

> **Source:** separate image 1 / top-left region of `Untitled.png` (≈ x 30–1230, y 20–1230)
> **Focus:** this panel only. It defines the experiment: one classical pipeline, one NOSP pipeline, and a comparison between them.

> **Intent status: ✅ Authoritative.** This panel is the author's intended experiment design. Its implications are binding on NOSP: one static slice vs. one slice per viewpoint, a **shared** `test`, and a single `compare`. See [design_intent.md](../design_intent.md).

---

## 1. Element Inventory (Exactly as Drawn)

All text is reproduced verbatim, including lowercase and spacing.

### 1.1 Top block — baseline
- **Outer rectangle** (thick black border) with a **title box** inside its top edge: `system spatial partitioning`.
- Three boxes in a single row, from left to right, joined by **hollow double-line "⇒" arrows**:
  1. `3d object` (small font)
  2. `slice`
  3. `test`
- **Port:** a large **green filled circle** sits on the right edge of the outer rectangle, level with the `test` box.

### 1.2 Right — comparison
- A standalone rectangle labeled `compare` (the largest font in the panel).
- **Two small blue filled circles** on it:
  - one on its **left edge**, receiving a straight black line from the baseline's green port;
  - one on its **bottom edge**, receiving a long, nearly vertical black line from "our solution"'s green port.

### 1.3 Bottom block — our solution
- A **tab-style header** above the block: `our solution` (drawn as a separate rectangle sitting on the block's top edge, like a folder tab).
- Inside the block:
  - `3d object` box (top-left), with a "⇒" arrow to `slice1`.
  - A **vertical bus line** runs down from the `3d object` box's lower-left corner. Short horizontal ticks branch from it into a **column of slice boxes**:
    `slice1`, `slice2`, `slice3`, `slice4`, `- - - -` (dashed ellipsis, no box), `slicen`.
  - **Under the column:** a horizontal curly brace `⏟` pointing down to a boxed caption `1 slice for each camera view point`, followed by the unboxed text `n camera view point => n slices`.
  - **To the right of the column:** a tall hand-drawn **right curly brace** spanning slice1…slicen. Its tip carries a "⇒" arrow into:
    - `train models` (rectangle) ⇒ `inference` (**ellipse**, the only non-rectangular node) ⇒ `test` (rectangle).
- **Port:** a large **green filled circle** on the right edge of the block, level with `test`, wired to the bottom blue port of `compare`.

---

## 2. Flow Semantics

```mermaid
flowchart LR
    subgraph Baseline["system spatial partitioning"]
        A1[3d object] ==> A2[slice] ==> A3[test]
    end
    subgraph Ours["our solution"]
        B1[3d object] ==> S1[slice1] & S2[slice2] & S3[slice3] & S4[slice4] & Sn[slicen]
        S1 & S2 & S3 & S4 & Sn ==> T[train models] ==> I([inference]) ==> B3[test]
    end
    A3 -- green ● → blue ● --> C[compare]
    B3 -- green ● → blue ● --> C
```

| Visual cue | Meaning |
|---|---|
| Hollow "⇒" arrows | Data/processing flow *within* a pipeline |
| Green ● on a block's edge | **Output port**: the block's measured results |
| Blue ● on `compare` | **Input port**: receives one pipeline's results |
| Plain black line | Results transport between blocks (not processing) |
| Ellipse (`inference`) | A runtime operation, unlike the offline steps drawn as rectangles |
| Bus + brace | Fan-out (one object → many slices), then fan-in (all slices → one training set) |

---

## 3. Interpretation

- **Baseline:** a view-agnostic partitioner produces **one** slice of the object, and that slice is tested.
- **Our solution:** the object is sliced **n times, once per camera viewpoint** (the caption says this explicitly). All n `(view, slice)` results become training data for the models. At test time the trained model **infers** the slice for the current view, and that inferred slice is tested.
- **Compare:** both `test` outputs go to one comparison. The comparison is fair only if both `test` boxes measure the same thing on the same views.

### What the panel does *not* specify
1. **What `test` measures.** The panel doesn't say; in the NOSP specs it is traversal/culling cost and latency.
2. **Whether `test` in the solution uses inferred slices for unseen views.** This is the crucial generalization question (see Model 1 in panel ④).
3. **How a slice is chosen per view.** That is panel ②'s job ("collects metrics … figures out a optimal spatial partitioning").
4. The two `test` boxes are drawn identically, which implies **one shared test harness**, but nothing enforces it.

---

## 4. Mapping to NOSP Tasks (`.ignore/todo/todo.md`)

| Drawn element | Task id(s) |
|---|---|
| Baseline `slice` | `baseline-static-partitioner`, `split-constrained-bvh-builder` (default SAH) |
| `slice1 … slicen` | `camera-orbit-generator` → `viewpoint-metric-profiler` → `optimal-slice-evaluator` → `batch-data-collector` |
| `train models` | `dataset-preprocessor`, `model1-generalizer`, `model2-learned-lut` |
| `inference` | `onnx-exporter-validator`, `onnxruntime-runtime-bridge`, `dynamic-partition-controller` |
| Both `test` boxes + `compare` | `comparison-harness`, `offline-headroom-evaluator`, `automated-report-exporter` |

## 5. Alt Text

> Two pipelines feed a "compare" box. Top: "system spatial partitioning" turns a 3D object into one slice and tests it. Bottom: "our solution" turns the 3D object into n slices (one per camera viewpoint), uses them to train models, runs inference, and tests the result. Green output ports on both pipelines connect to blue input ports on "compare".
