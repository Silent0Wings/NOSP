# 07_asymmetric_split_depth

**Status: IMPLEMENTED.** Pipeline declared on shared engine; obeys `PLAYGROUND_RULES.md`.

**Gate:** Asymmetric split depth headroom $\ge 1.0\%$ over SAH and $\ge 0.5\%$ gain over equal-budget symmetric reference, then trained allocator clearing pooled efficiency $\eta_{\text{pooled}} \ge 0.85$ and cost ratio $< 1.0$ across 3 seeds $\times$ 2 splits.

**Idea:** Measure whether refining the near-camera side and the far side to different depths beats symmetric refinement at equal budget. Two meanings of depth are swept: (A) view-optimized plane levels per side, $d_{\text{near}} \times d_{\text{far}} \in \{0..3\}^2$; (B) SAH granularity per side, leafSize $\{1..32\}^2$ and maxDepth $\{4..48\}^2$. Swept over 6 distance shells $\times \ge 256$ directions $\times$ 3 meshes $\times$ every available root family, with a computed go/no-go verdict.

- todo.md entry: `asymmetric-split-depth-experiment`
- Plan: `.ignore/implementation/plan_asymmetric_split_depth_experiment.md`

## Layout

```
run_all.bat          A-to-Z entry point (executes scripts/run_flow.py)
scripts/run_flow.py  the flow: dataset -> audit -> reaudit -> train -> eval -> summary
```

