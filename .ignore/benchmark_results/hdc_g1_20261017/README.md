# G1 pre-checks on `high_depth_complexity` (2026-10-17)

Owner decision: run the per-view ideas' G1 pre-checks on the mesh with the most root-split headroom, without touching the playground flows or their bunny verdicts.

**Method.** The datasets are collected at the flows' full size: 1000 directions × 6 shells = 6000 views, 64² rays, seed 1337.
- Family datasets: `nosp_datagen --mesh assets/models/high_depth_complexity.obj.txt --families camera_frame,free_oriented,pca` (492 s).
- View depth, with idea 02's arguments `--view-depth-range camera_to_far --view-depth-steps 64` (141 s).
- Depth plane: `nosp_depthplane_datagen --max-budget 3` (243 s).
- G1 for the family ideas comes from `tools/bench/g1_family_on_mesh.py`, which uses the flows' own `family_root.load_labels`. Check: on the bunny caches it reproduces the flows' G1 exactly (−0.8118, 0.9691, −2.0516, −2.2443).
- Idea 08: `nosp_headroom_audit --depthplane --group-by-radius --min-headroom-pct 1.0`, the flow's own command.

| idea (family) | G1 here | G1 on the bunny | verdict here |
|---|---:|---:|---|
| 03 camera_frame | −0.191 % (pooled −0.107 %) | −0.812 % | NOTHING TO LEARN |
| 04 free_oriented | **4.081 %** (pooled 6.125 %) | 0.969 % | LEARNABLE |
| 05 PCA | **4.014 %** (pooled 5.996 %) | −2.052 % | LEARNABLE |
| 02 view_depth | −4.446 % (pooled −4.698 %) | −2.244 % | NOTHING TO LEARN |
| 08 depth plane | pooled gain 0.536 %, 0 / 2 shells | 0.318 % | NOTHING TO LEARN |
| axis root split (reference, `nosp_headroom_audit`) | 4.015 % vs SAH, 3.941 % vs best constant | 1.267 % / 1.279 % | LEARNABLE |

**Reading.**
- The two families that pass, free_oriented and PCA, reach essentially the **axis family's own headroom** (4.081 % / 4.014 % vs 4.015 %). On this mesh the per-view opportunity is the root axis split itself (idea 01's model). A new family adds at most 0.07 pp.
- **Baseline caveat:** on this mesh tinybvh's static binned SAH is 10.7 % cheaper than the project's SAH (`../contrasting_mesh_headroom_20261017/README.md`). Every number above is relative to the project's SAH. Against the stronger static tree the per-view gain may be negative; see `project-sah-weak-on-hdc`.

Files: `g1_*.md` (per family), `g1_depthplane.md`, `g1_axis_root.md`, the logs, and the datasets `hdc_v1000*.nospds` / `.nospdp`.
