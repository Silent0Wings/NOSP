# Ambiguity & Design Decision Task Tracker

Master list of design ambiguities and architectural decisions across the NOSP project. All 5 core architectural ambiguities have been fully aligned, decided, and documented.

---

## Decision Tasks & Linked Documents

- [x] **[`ambiguity_interactive_demos.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_interactive_demos.md)** — **Resolved:** 3 specialized viewer presets (`OrbitInspectionViewer`, `SpatialPartitionViewer`, `TelemetryHUDViewer`), single-key (`M`) manual/animation toggle, pose-delta hysteresis ($\Delta d > 0.05R$ / $\Delta \theta > 2.5^\circ$), and 64–128 entry bounded flushing cache.
- [x] **[`ambiguity_model1_architecture.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_model1_architecture.md)** — **Resolved:** Hybrid training strategy (multi-task CE + SmoothL1 warmup $\to$ cost-aware $\mathbb{E}[C]$ fine-tuning) with a single global Sigmoid offset head ($t \in [0.0, 1.0]$) matching C++ `OnnxRuntimeBridge` contract.
- [x] **[`ambiguity_model2_lut_generalization.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_model2_lut_generalization.md)** — **Resolved:** Uncapped capacity with $2\text{ MB}$ monitoring/quantization threshold; $C_{\text{pred}} / C_{\text{best}} \le 1.20$ traversal efficiency ratio and spatial gate ($\Delta d > 0.25R$ or $\Delta \theta > 15^\circ$) routing fallback to Model 1 / Binned SAH BVH.
- [x] **[`ambiguity_hierarchical_recursion.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_hierarchical_recursion.md)** — **Resolved:** Clamped dynamic tree depth $[D_{\min}=1, D_{\max}=3]$ with greedy recursive ray filtering ($O(\text{rays} \times \text{candidates})$) per child sub-volume.
- [x] **[`ambiguity_oriented_split_strategy.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_oriented_split_strategy.md)** — **Resolved:** OBVH mode (primitive splitting with zero geometry duplication, no dynamic allocations) with $\le 20\%$ volume inflation tolerance triggering PCA refit.
