# Ambiguity & Design Decision Task Tracker

Master list of design ambiguities and architectural decisions across the NOSP project. All 5 core architectural ambiguities have been fully aligned, decided, and documented.

---

## Decision Tasks & Linked Documents

- [x] **[`ambiguity_interactive_demos.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_interactive_demos.md)** — **Resolved:** 3 specialized viewer presets (`OrbitInspectionViewer`, `SpatialPartitionViewer`, `TelemetryHUDViewer`), single-key (`M`) manual/animation toggle, pose-delta hysteresis ($\Delta d > 0.05R$ / $\Delta \theta > 2.5^\circ$), and 64–128 entry bounded flushing cache.
- [x] **[`ambiguity_model1_architecture.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_model1_architecture.md)** — **Resolved:** Hybrid training strategy (multi-task CE + SmoothL1 warmup $\to$ cost-aware $\mathbb{E}[C]$ fine-tuning) with a single global Sigmoid offset head ($t \in [0.0, 1.0]$) matching C++ `OnnxRuntimeBridge` contract.
- [x] **[`ambiguity_model2_lut_generalization.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_model2_lut_generalization.md)** — **Resolved:** Uncapped capacity with $2\text{ MB}$ monitoring/quantization threshold; $C_{\text{pred}} / C_{\text{best}} \le 1.20$ traversal efficiency ratio and spatial gate ($\Delta d > 0.25R$ or $\Delta \theta > 15^\circ$) routing fallback to Model 1 / Binned SAH BVH.
- [x] **[`ambiguity_hierarchical_recursion.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_hierarchical_recursion.md)** — **Resolved:** Clamped dynamic tree depth $[D_{\min}=1, D_{\max}=3]$ with greedy recursive ray filtering ($O(\text{rays} \times \text{candidates})$) per child sub-volume.
- [x] **[`ambiguity_oriented_split_strategy.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_oriented_split_strategy.md)** — **Resolved:** OBVH mode (primitive splitting with zero geometry duplication, no dynamic allocations) with $\le 20\%$ volume inflation tolerance triggering PCA refit.


## Open ambiguities raised 2026-10-16 (see [session_2026-10-16_findings.md](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/session_2026-10-16_findings.md))

- **Which static baseline do headroom claims use?** The project's binned SAH, or the strongest view-agnostic tree (tinybvh SBVH, 1.08 % cheaper on the bunny)? Entry `baseline-strength-sbvh`.
- **Is the bunny still the target mesh?** Three independent measurements show < 0.5 % per-view headroom. Entry `bunny-headroom-exhausted`.
- **What does "P99 inference latency" include?** The first (cold) ORT run dominates small samples (5.0 ms vs 0.03-0.18 ms warm). Warm-up policy and sample size are undecided. Entry `gate-p99-cold-start`.
- **Wall-clock gates under load or battery:** the idea-15 latency and the hot-reload frame-time gate both flip with machine state. Entries `idea15-latency-criterion-load-sensitive`, `hot-reload-perf-swap-window-gate`.
- **Gates of ideas 10 and 12** ("at least one level / workload") are cherry-pick-prone. Re-declaring them is a rule-4 owner decision. Entries `playground-full-rerun-idea-10`, `playground-full-rerun-idea-12`.

- **Predictions on rejected candidates (2026-10-17):** a model output that lands on a +inf (rejected) grid slot gets eta = -inf, and then any pooled or mean eta is -inf. Is that the intended penalty, or should a rejected candidate fall back to the SAH tree's cost (what a deployed builder does) or be clamped? This decides ideas 01 / 17 style gates. Related: `cost-vector-degenerate-candidates-policy`, `idea17-grid-lookup-scoring`.
- **Run-time estimates:** a stage's cost depends on whether its cache is valid. A changed binary or shared hash forces fresh collection or labelling (idea 04: 43 s cached vs 1308 s fresh; idea 06's label regeneration > 83 min). Estimates must say which case they assume.
