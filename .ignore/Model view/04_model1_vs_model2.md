# Panel ④ — Model 2 vs. Model 1

> **Source:** separate image 4 / bottom-left region of `Untitled.png` (≈ x 16–1144, y 1260–1780)
> **Focus:** this panel only. It shows the two neural formulations that replace the per-view search at runtime.

> **Intent status: ✅ Authoritative.** Both goals are intended as drawn, **including** Model 2's "hopefully generalize the missing view". That hope is part of the intent and must be measured, not dismissed (row 1 of §3). See [design_intent.md](../design_intent.md).

---

## 1. Element Inventory (Exactly as Drawn)

Two structurally **identical** panels side by side. **`model 2` is on the left and `model 1` is on the right**, the reverse of numeric order.

### 1.1 Shared structure (each panel)
- **Tab header** above the panel frame: `model 2` / `model 1`.
- **Input box** (full width, top): `input camera view +angle position + rotation` (verbatim, including the spacing around "+").
- Hollow **down arrow ⇓**
- **Square box** in the center: `NN`
- Hollow **down arrow ⇓**
- **Output box:** `inferred spatial split`
- **Goal callout:** a **dark-red bordered box** to the left of `NN`, joined to the NN's left edge by a short dark-red line. The text is dark red, beginning with `goal :`.

### 1.2 Goal texts (verbatim)
| Panel | Callout |
|---|---|
| **model 2** (left) | `goal : overfit the network to serve as a look up table + hopefully generalize the missing view` |
| **model 1** (right) | `goal : model generalize the optimal config for each view point` |

The two panels differ **only** in the header and the goal callout. Inputs, the network box, and the output are drawn identically, which signals **the same interface with a different training objective**.

---

## 2. Interpretation

| Aspect | Model 2 (left) | Model 1 (right) |
|---|---|---|
| Training intent | **Overfit / memorize** the sampled viewpoints | **Generalize** across all viewpoints |
| Behavior on training views | Exact recall, acting as a learned **lookup table** | Approximate, smooth |
| Behavior on unseen views | "hopefully" interpolates the **missing views**, a secondary, uncertain hope | The primary objective |
| What it replaces | The stored table of `(view → slice)` from panel ① | The brute-force per-view search entirely |

- **Same I/O contract:** input = camera pose (view, angle/position, rotation); output = one spatial split (in NOSP terms: axis plus offset `t`). This interchangeability is what lets the runtime switch models live.
- **"NN" is deliberately unspecified.** The architecture is not part of this diagram.

---

## 3. Discrepancies & Ambiguities vs. NOSP Specs

| # | Item | Drawing | Spec | Note |
|---|---|---|---|---|
| 1 | Model 2 on unseen views | "hopefully generalize the missing view" | `nosp_architecture_model_view.md` §2.1 and `todo_models_ml.md`: zero-error memorization, with reduced quality off-orbit | **The drawing is the intent**; the spec under-states it. Make it measurable: `model2-learned-lut` → `off-trajectory-probe` must report the gap-filling accuracy between memorized views, not just the degradation. |
| 2 | Input definition | "camera view + angle position + rotation" | 7D `[p, q]`, 8D with FOV, or sin/cos yaw-pitch, in three different docs | "camera view" is ambiguous: view direction? FOV? A rendered image? Resolve it in `spec-contract-reconciliation` → `feature-vector-contract`. |
| 3 | Output | "inferred spatial split" | `axis_logits[3]` + `split_offset` (+ confidence) | ✅ Consistent at this level of abstraction. |
| 4 | Panel order | Model 2 left, Model 1 right | Specs always list Model 1 first | A layout quirk. Swapping the panels would match the reading order. |
| 5 | Grammar | "model generalize", "look up table" | — | Cosmetic: "Model generalizes…", "lookup table". |

---

## 4. Mapping to NOSP Tasks (`.ignore/todo/todo.md`)

| Drawn element | Task id(s) |
|---|---|
| Input box | `feature-encoding-module`, `pose-tensor-encoder`, `dataset-preprocessor` |
| `NN` (model 1) | `model1-generalizer`, `cost-aware-loss` |
| `NN` (model 2) | `model2-learned-lut` (incl. `off-trajectory-probe`) |
| `inferred spatial split` | `onnx-exporter-validator` (tensor names), `dynamic-partition-controller` → `split-parameter-decoder` |
| Choosing between the two at runtime | `dynamic-partition-controller` → `model-switch-handler` |
| Judging whether either beats the baseline | `offline-headroom-evaluator`, `ablation-study-matrix` |

## 5. Alt Text

> Two identical flow diagrams side by side. In each, an input box "input camera view + angle position + rotation" feeds a box labeled "NN", which outputs an "inferred spatial split". Left, "model 2": its goal is to overfit the network into a lookup table and hopefully generalize to missing views. Right, "model 1": its goal is to generalize the optimal configuration to every viewpoint.
