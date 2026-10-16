# Idea 27 — SVM curved occlusion split

Plan: [`.ignore/implementation/plan_svm_curved_occlusion_split.md`](../../.ignore/implementation/plan_svm_curved_occlusion_split.md) ·
Backlog: `todo.md` → `svm-curved-occlusion-split` · Rules: [`../PLAYGROUND_RULES.md`](../PLAYGROUND_RULES.md)

## Idea

A plane cannot follow a concave visibility boundary: the bunny's ears and body interleave in depth.
This idea replaces idea 19's planar near/far cut with a **curved** surface. A single conditional
kernel SVM, implemented as random Fourier features plus a linear depth term, gives

    f(x, p) = a·η + b0 + Σ_k w_k cos(g_k·x̃ + h_k·ω + s_k ρ + φ_k)

For the camera position p, the units with f ≥ τ are drawn and the rest are skipped. With
w = 0 this is exactly idea 19's planar depth cut, so the curved family contains the planar one.
The quaternion is ignored by construction: whether a point is occluded depends only on where the
eye is, not on how the camera is rotated.

## Gate (declared before any full result; values PROPOSED until the Stage 0 smoke)

- **G1c (02_audit, early stop):** on every mesh (**bunny and dragon_res4**), the per-view curved fit must beat
  the planar depth oracle by ≥ 10 pp median S_ff at B = 0.25 %, with median P ≤ B, p95 ≤ 2 %,
  p99 ≤ 5 % and median S_ff ≥ 15 %. Otherwise FAIL (exit 4, nothing to learn over a plane).
  A PASS stops the full flow INCOMPLETE until the owner sets `owner_go_u1b: true` in
  `configs/gate.yaml` (plan §5 hard stop).
- **G2c (10_summary):** PASS when every mesh × split (cap, 60° wedge) × seed (3) run of the
  **deployed ONNX** field meets, at the global τ: median P ≤ B, p95 ≤ 2 %, p99 ≤ 5 %,
  median S_ff ≥ 15 %, median S_ff ≥ the planar oracle's and ≥ both kNN visibility lookups'.
- The flow verdict is decided by G2c alone at 10_summary. The U2–U4 gates (G-Q, G3c, G-U3, G-U4) are reported per phase as context in the summary table, each PASS, FAIL or NOT_REACHED (with reason), and do not change the flow verdict.
- **Decision A2 (2026-10-16, PROPOSED), G3c baseline:** both lossless arms are gated against (d): (a) - (d) and (b) - (d) must each have a 95 % CI lower bound above 0, where (a) is the unsorted single draw and (b) the frustum-culled, cluster-sorted front-to-back multi-draw. This is gated against both lossless arms, which implies beating the faster one; there is no same-run selection. The faster arm by `median_ms` is a reporting label only. A missing arm makes the row NOT_REACHED with its reason.
- **Decision A3 (2026-10-16, PROPOSED), G-U3 margin:** on W_cold and W_jump the curved margin must capture ≥ 0.5 of the oracle margin (capture = curved margin / oracle margin). An oracle margin missing or below 0.01 (1 pp, decision 2026-10-16, PROPOSED) makes the row NOT_REACHED: too small to grade a capture share. The absolute 5 pp margin is retired.
- **Decision G-U3 GPU (2026-10-16, PROPOSED):** the W_jump GPU saving (curved or hybrid, Bonferroni best-of-two) is gated on the larger of the two arms' 97.5 % CI lower bounds (`ci975_low_ms`), which must lie above 0; a missing 97.5 % CI makes the row NOT_REACHED, never a fall back to the 95 % CI.
- **Decision A4 (2026-10-16, PROPOSED), G-Q:** the parity half gates on the NodeDeviation bound (the report's shared `set_mismatches` key, which covers that arm). The time half is context only and never a PASS/FAIL contributor; the speed claim is carried by G-U4.

Not implemented yet in U1: G2c-5 (temporal popping on rings; the labels tool has no ring mode)
and S_lossless (it needs U3's CPU Hi-Z).

## Stages

`01_labels` → `02_audit` (G1c) → `03_train` → `04_export` → `05_eval` → `06_query` (U2) →
`07_bench` (U2) → `08_occluders` (U3) → `09_envelope` (U4) → `10_summary` (decides).

`10_summary` decides on G2c alone. The U2–U4 gates are reported next to it as context
(PASS, FAIL or NOT_REACHED with the reason) and never change the verdict. A phase that
cannot run, or runs only in quick mode, is NOT_REACHED with its reason.

U2–U4 views overlap the cap field's training region, because `04_export` hands them the
cap_holdout field of the first seed. That overlap matters when reading the G-U3 counts.

Binary: `build/bin/nosp_svm_surface.exe`. `NOSP_SVM_SURFACE_EXE` overrides it for isolated
build trees.

## Status

Not run in full. Smoke runs only (wiring; never a verdict, rule 5). See the backlog entry.
