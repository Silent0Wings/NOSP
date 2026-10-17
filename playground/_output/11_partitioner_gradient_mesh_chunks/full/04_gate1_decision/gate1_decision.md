# Gate 1 Decision — Partitioner Gradient Variant B (Mesh Chunks)

- **Gate:** Gate 1 (variant B rows): for every K in {2,3,4} and both workloads, net oracle gain with the chunk-box dispatch overhead charged >= 1 % on at least one depth level
- **Rows complete:** Yes
- **Variants evaluated:** k2, k3, k4
- **Workloads evaluated:** W_cull, W_ray
- **Surviving pairs (cleared >= 1% net gain):** 2 (k2/W_cull, k4/W_cull)
- **All Nothing To Learn:** No
- **Recommendation:** W_cull

## Outcomes

- **k2 / W_ray**: pooled net gain 0.0072% — NOTHING TO LEARN
- **k2 / W_cull**: pooled net gain 0.8274% — KEPT
- **k3 / W_ray**: pooled net gain 0.0144% — NOTHING TO LEARN
- **k3 / W_cull**: pooled net gain 0.8039% — DROPPED
- **k4 / W_ray**: pooled net gain 0.0151% — NOTHING TO LEARN
- **k4 / W_cull**: pooled net gain 0.8101% — KEPT
